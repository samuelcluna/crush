"""Orquestrador do E4: ciclo adição → remoção → restauração (S-17, S-18, S-25, S-31).

Cada ação medida faz pré-checagem, captura "antes", checa a previsão sem ajuste, prevê com o
osdmaptool local, roda o `ceph osd crush reweight`, espera o fim do rebalanceamento com a
verificação tripla e captura "depois". O dono das decisões é a spec; nada aqui sobe ou derruba infra.
"""

import csv
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from crushrepro.crushrun import run_tool
from crushrepro.e4 import analyze, collect, predict, strawswitch
from crushrepro.e4.remote import Remote, RemoteError

POOL_NAME = "rbd"
ADD_OSD, REMOVE_OSD, VOLUME_OSD = 5, 0, 4
UPMAP_FIELDS = ("pg_upmap", "pg_upmap_items", "pg_upmap_primaries", "pg_temp")


class E4ActionError(RuntimeError):
    def __init__(self, status: str, message: str = ""):
        super().__init__(f"{status}: {message}")
        self.status = status


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class LocalTools:
    """osdmaptool e crushtool da imagem pinada, rodando localmente (nunca no cluster)."""

    def dump_all(self, osdmap: Path, pool_id: int, adjust: tuple[int, float] | None,
                 import_crush: Path | None = None) -> str:
        osdmap = Path(osdmap)
        crush = None
        if import_crush is not None:
            crush = Path(import_crush)
            if crush.parent.resolve() != osdmap.parent.resolve():
                raise ValueError("o crushmap importado precisa estar na pasta do osdmap (um único volume)")
            crush = crush.name
        args = predict.osdmaptool_args(osdmap.name, pool_id, adjust, import_crush=crush)
        return run_tool("osdmaptool", args, osdmap.parent).stdout

    def compile(self, crush_text: str, out_bin: Path) -> Path:
        out_bin = Path(out_bin)
        source = out_bin.with_suffix(".txt")
        source.write_text(crush_text)
        run_tool("crushtool", ["-c", source.name, "-o", out_bin.name], out_bin.parent)
        return out_bin

    def decompile(self, crushmap: Path) -> str:
        crushmap = Path(crushmap)
        return run_tool("crushtool", ["-d", crushmap.name], crushmap.parent).stdout


def _utc(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


# Avisos que não mexem no posicionamento: tolerados por nome e registrados no action.json.
# BLUESTORE_SLOW_OP_ALERT aparece com volumes de rede de 1000 IOPS e fica ativo depois das operações lentas.
TOLERATED_HEALTH_CHECKS = frozenset({"BLUESTORE_SLOW_OP_ALERT"})


def precheck(remote: Remote) -> list[str]:
    """Confere o cluster antes de uma ação; devolve os avisos de saúde tolerados."""
    status = collect.ceph_json(remote, "-s")
    health = status["health"]
    checks = sorted(health.get("checks", {}))
    if health["status"] != "HEALTH_OK":
        blocking = [c for c in checks if c not in TOLERATED_HEALTH_CHECKS]
        if health["status"] != "HEALTH_WARN" or blocking or not checks:
            raise E4ActionError("precheck_failed", f"health {health['status']} {blocking or checks}")
    not_clean = [s for s in status["pgmap"]["pgs_by_state"] if s["state_name"] != "active+clean"]
    if not_clean:
        raise E4ActionError("precheck_failed", f"PGs fora de active+clean: {not_clean}")
    if collect.ceph_json(remote, "balancer status")["active"]:
        raise E4ActionError("precheck_failed", "balancer ativo")
    dump = collect.ceph_json(remote, "osd dump")
    for field in UPMAP_FIELDS:
        if dump.get(field):
            raise E4ActionError("precheck_failed", f"{field} não está vazio")
    return [c for c in checks if c in TOLERATED_HEALTH_CHECKS]


def _ups(pgs_json: dict, pool_id: int) -> dict[str, tuple[int, ...]]:
    return {pgid: pg["up"] for pgid, pg in analyze.parse_pgs_brief(pgs_json, pool_id).items()}


def poll_until_clean(remote: Remote, action_dir: Path, pool_id: int, epoch_before: int, tools, clock,
                     poll_interval_s: int, timeout_s: int) -> tuple[datetime, int]:
    """Verificação tripla de S-31: epoch novo, todos os PGs do pool active+clean e up sets do
    pgs_brief iguais aos calculados do osdmap atual. Grava cada amostra no poll.csv."""
    start = clock.now()
    current = Path(action_dir) / "osdmap_poll.bin"
    with (Path(action_dir) / "poll.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["t_utc", "epoch", "n_active_clean", "n_pgs", "states"])
        while True:
            clock.sleep(poll_interval_s)
            now = clock.now()
            pgs = collect.ceph_json(remote, "pg dump pgs_brief")
            epoch = collect.ceph_json(remote, "osd dump")["epoch"]
            collect.fetch_binary(remote, "osd getmap", current)
            computed = {k: v["up"] for k, v in predict.parse_dump_all(tools.dump_all(current, pool_id, None)).items()}
            pool_pgs = analyze.parse_pgs_brief(pgs, pool_id)
            states = Counter(pg["state"] for pg in pool_pgs.values())
            writer.writerow([_utc(now), epoch, states.get("active+clean", 0), len(pool_pgs),
                             ";".join(f"{k}:{v}" for k, v in sorted(states.items(), key=lambda kv: -kv[1]))])
            f.flush()
            clean = all(pg["state"] == "active+clean" for pg in pool_pgs.values())
            if epoch > epoch_before and clean and {k: v["up"] for k, v in pool_pgs.items()} == computed:
                current.unlink(missing_ok=True)
                return now, epoch
            if (now - start).total_seconds() >= timeout_s:
                raise E4ActionError("timeout", f"sem active+clean em {timeout_s} s")


def _execute_change(remote: Remote, d: Path, record: dict, command: str, measure: bool, tools, clock,
                    poll_interval_s: int, timeout_s: int, *, osd_id: int | None = None,
                    adjust: tuple[int, float] | None = None, new_crush=None) -> dict:
    """Miolo comum das ações: pré-checagem, captura, previsão, mudança, polling e captura final.

    ``new_crush`` (texto do mapa decompilado → texto novo) é usado pela troca de alg do E4(c).
    """
    d.mkdir(parents=True, exist_ok=True)
    record.update(command=command, measured=measure, status="running", poll_interval_s=poll_interval_s)
    try:
        record["health_warnings_tolerated"] = precheck(remote)
        pool_id, pg_num = collect.pool_info(remote, POOL_NAME)
        record.update(pool_id=pool_id, pg_num=pg_num)
        osdmap = d / "osdmap_before.bin"
        collect.fetch_binary(remote, "osd getmap", osdmap)
        crushmap = d / "crushmap_before.bin"
        collect.fetch_binary(remote, "osd getcrushmap", crushmap)
        crush_text = tools.decompile(crushmap)
        (d / "crushmap_before.txt").write_text(crush_text)
        before = collect.capture_state(remote, d, "before")
        if osd_id is not None:
            record["w_before"] = collect.crush_weight(before["osd_df"], osd_id)
        epoch_before = collect.ceph_json(remote, "osd dump")["epoch"]
        record["epoch_before"] = epoch_before
        new_bin = None
        if new_crush is not None:
            new_bin = tools.compile(new_crush(crush_text), d / "crushmap_new.bin")
        if measure:
            unadjusted = {k: v["up"] for k, v in predict.parse_dump_all(tools.dump_all(osdmap, pool_id, None)).items()}
            if unadjusted != _ups(before["pgs"], pool_id):
                raise E4ActionError("prediction_mismatch",
                                    "a previsão sem ajuste não reproduz o estado atual (algo fora do CRUSH; R-8)")
            extra = {"import_crush": new_bin} if new_bin is not None else {}
            (d / "predicted.txt").write_text(tools.dump_all(osdmap, pool_id, adjust, **extra))
        if new_bin is not None:
            collect.upload_binary(remote, new_bin)
        t_start = clock.now()
        record["t_start_utc"] = _utc(t_start)
        remote.run(command)
        t_clean, epoch_after = poll_until_clean(remote, d, pool_id, epoch_before, tools, clock, poll_interval_s,
                                                timeout_s)
        collect.capture_state(remote, d, "after")
        record.update(status="ok", epoch_after=epoch_after, t_clean_utc=_utc(t_clean),
                      time_to_clean_s=(t_clean - t_start).total_seconds())
        return record
    except E4ActionError as exc:
        record["status"] = exc.status
        record["error"] = str(exc)
        raise
    except RemoteError as exc:
        # falha de ssh/scp depois das novas tentativas: o estado real precisa ser conferido antes de reenviar
        record["status"] = "remote_error"
        record["error"] = str(exc)
        raise E4ActionError("remote_error", str(exc)) from exc
    finally:
        (d / "action.json").write_text(json.dumps(record, indent=2) + "\n")


def run_action(remote: Remote, action: Literal["add", "remove", "restore"], osd_id: int, new_weight: float,
               session_dir: Path, measure: bool, poll_interval_s: int = 5, timeout_s: int = 7200, *,
               tools=None, clock=None) -> dict:
    """Executa uma ação de reweight e grava os dados brutos em ``session_dir`` (a pasta `<ação>-<rep>`)."""
    record = {"action": action, "osd_id": osd_id, "w_after": new_weight}
    command = collect.ceph(f"osd crush reweight osd.{osd_id} {new_weight}")
    return _execute_change(remote, Path(session_dir), record, command, measure, tools or LocalTools(),
                           clock or SystemClock(), poll_interval_s, timeout_s, osd_id=osd_id,
                           adjust=(osd_id, new_weight))


def run_crush_switch(remote: Remote, alg: str, action_dir: Path, poll_interval_s: int = 5, timeout_s: int = 7200,
                     *, tools=None, clock=None) -> dict:
    """E4(c): troca o alg dos buckets host (getcrushmap, decompilação, compilação local, setcrushmap).

    A previsão usa ``osdmaptool --import-crush`` do mapa novo; o movimento é medido e registrado.
    """
    record = {"action": f"switch-{alg}", "osd_id": None, "w_before": None, "w_after": None, "alg": alg}
    command = (f"{collect.CEPH_SHELL} --mount {collect.REMOTE_DIR}:/mnt/e4 -- "
               f"ceph osd setcrushmap -i /mnt/e4/crushmap_new.bin")
    return _execute_change(remote, Path(action_dir), record, command, True, tools or LocalTools(),
                           clock or SystemClock(), poll_interval_s, timeout_s,
                           new_crush=lambda text: strawswitch.set_host_alg(text, alg))


def run_cycle(remote: Remote, rep: int, session_dir: Path, *, tools=None, clock=None, poll_interval_s: int = 5,
              timeout_s: int = 7200) -> list[dict]:
    """(a) adição do osd.5 até w_vol, (b) remoção do osd.0 (peso 0), (c) restauração sem medir."""
    session_dir = Path(session_dir)
    w_vol = collect.crush_weight(collect.ceph_json(remote, "osd df"), VOLUME_OSD)
    steps = [("add", ADD_OSD, w_vol, f"add-{rep}", True),
             ("remove", REMOVE_OSD, 0.0, f"remove-{rep}", True),
             ("restore", REMOVE_OSD, w_vol, f"restore-osd{REMOVE_OSD}-{rep}", False),
             ("restore", ADD_OSD, 0.0, f"restore-osd{ADD_OSD}-{rep}", False)]
    results = []
    for action, osd, weight, name, measure in steps:
        results.append(run_action(remote, action, osd, weight, session_dir / name, measure,
                                  poll_interval_s=poll_interval_s, timeout_s=timeout_s, tools=tools, clock=clock))
    return results


def record_versions(remote: Remote, session_dir: Path) -> Path:
    """Grava `ceph versions -f json` da sessão, para o meta.json (AC-11.2)."""
    session_dir = Path(session_dir)
    session_dir.mkdir(parents=True, exist_ok=True)
    path = session_dir / "versions.json"
    path.write_text(remote.run(collect.ceph("versions -f json")))
    return path


def run_session(remote: Remote, session_dir: Path, reps: int = 3, *, tools=None, clock=None) -> list[dict]:
    """`reps` ciclos; menos de 3 só por decisão do usuário (D-26)."""
    results = []
    for rep in range(1, reps + 1):
        results += run_cycle(remote, rep, session_dir, tools=tools, clock=clock)
    return results


def run_e4c(remote: Remote, session_dir: Path, *, tools=None, clock=None, poll_interval_s: int = 5,
            timeout_s: int = 7200) -> list[dict]:
    """E4(c), desejável (FR-10): straw nos hosts, reweight do osd.2 e restauração; depois o mesmo em straw2."""
    session_dir = Path(session_dir)
    w_vol = collect.crush_weight(collect.ceph_json(remote, "osd df"), VOLUME_OSD)
    results = []
    for step in strawswitch.e4c_plan(w_vol):
        if step.kind == "switch":
            results.append(run_crush_switch(remote, step.alg, session_dir / step.name,
                                            poll_interval_s=poll_interval_s, timeout_s=timeout_s,
                                            tools=tools, clock=clock))
        else:
            results.append(run_action(remote, step.action, step.osd, step.weight, session_dir / step.name,
                                      step.measure, poll_interval_s=poll_interval_s, timeout_s=timeout_s,
                                      tools=tools, clock=clock))
    return results
