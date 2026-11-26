"""T28: orquestrador do E4 com Remote falso, ferramentas locais falsas e relógio injetável (AC-9.1, AC-9.4, AC-9.6)."""

import copy
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from crushrepro import config
from crushrepro.e4 import collect, predict, run

E4 = Path(__file__).resolve().parents[1] / "fixtures" / "e4"
W_VOL = 0.0194854736328125


def _j(rel):
    return json.loads((E4 / rel).read_text())


def _dump_all_text(pgs: dict) -> str:
    lines = ["pool 2 pg_num 128"]
    for pg in pgs["pg_stats"]:
        if pg["pgid"].startswith("2."):
            up = ",".join(map(str, pg["up"]))
            lines.append(f"{pg['pgid']} raw ([{up}], p{pg['up'][0]}) up ([{up}], p{pg['up'][0]}) "
                         f"acting ([{up}], p{pg['up'][0]})")
    return "\n".join(lines) + "\n"


class FakeClock:
    def __init__(self):
        self.t = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)
        self.sleeps = []

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += timedelta(seconds=seconds)


class FakeTools:
    """osdmaptool e crushtool locais: respondem pelo conteúdo do osdmap baixado."""

    def __init__(self, fake):
        self.fake = fake
        self.calls = []

    def dump_all(self, osdmap: Path, pool_id: int, adjust):
        args = predict.osdmaptool_args(osdmap.name, pool_id, adjust)
        self.calls.append(args)
        state = osdmap.read_bytes().decode()
        if adjust is not None:
            return (E4 / self.fake.action / "predicted.txt").read_text()
        return _dump_all_text(self.fake.pgs_for_map(state))

    def decompile(self, crushmap: Path) -> str:
        return "# crushmap decompilado (falso)\n"


class FakeRemote:
    """Cluster do mini cluster: antes e depois de uma ação, com estados intermediários programáveis."""

    def __init__(self, action="add", samples=None, balancer=None, osd_dump_extra=None, unadjusted_ok=True,
                 reweight_bumps_epoch=True):
        self.action = action
        self.reweight_bumps_epoch = reweight_bumps_epoch
        self.commands = []
        self.epoch = 40
        self.after = False
        self.balancer = balancer or _j("balancer_status.json")
        self.osd_dump_extra = osd_dump_extra or {}
        self.samples = list(samples or [])      # cada amostra: ("before"|"after"|"peering", epoch_bump)
        self.unadjusted_ok = unadjusted_ok
        self.current_map = "before"
        self.poll_count = 0

    def pgs_for_map(self, state):
        if state == "before" and not self.unadjusted_ok:
            pgs = copy.deepcopy(_j(f"{self.action}/pgs_after.json"))
            return pgs
        return _j(f"{self.action}/pgs_{state}.json")

    def _pgs_now(self):
        if not self.after:
            return _j(f"{self.action}/pgs_before.json")
        if self.samples:
            kind, bump = self.samples.pop(0)
            self.epoch += bump
            # "before" = estatísticas atrasadas: o osdmap já é o novo, o pgs_brief ainda não
            pgs = copy.deepcopy(_j(f"{self.action}/pgs_{'before' if kind == 'before' else 'after'}.json"))
            if kind == "peering":
                pgs["pg_stats"][3]["state"] = "peering"
            return pgs
        self.current_map = "after"
        return _j(f"{self.action}/pgs_after.json")

    def run(self, command: str, timeout_s: int = 600) -> str:
        self.commands.append(command)
        if "crush reweight" in command:
            self.after = True
            self.epoch += 1 if self.reweight_bumps_epoch else 0
            self.current_map = "after"
            return "reweighted"
        if "pg dump pgs_brief" in command:
            return json.dumps(self._pgs_now())
        if "osd dump -f json" in command:
            return json.dumps({**_j("osd_dump.json"), "epoch": self.epoch, **self.osd_dump_extra})
        if "balancer status" in command:
            return json.dumps(self.balancer)
        if "osd df -f json" in command:
            return (E4 / self.action / f"osd_df_{'after' if self.after else 'before'}.json").read_text()
        if " -s -f json" in command:
            return (E4 / "status.json").read_text()
        if "osd pool ls detail" in command:
            return (E4 / "pool_ls_detail.json").read_text()
        if "osd tree" in command:
            return "ID CLASS WEIGHT TYPE NAME\n"
        return ""

    def fetch(self, remote_path: str, local_path: Path) -> None:
        name = Path(remote_path).name
        Path(local_path).parent.mkdir(parents=True, exist_ok=True)
        if name.startswith("osdmap"):
            Path(local_path).write_bytes(("before" if not self.after else self.current_map).encode())
        else:
            Path(local_path).write_bytes(b"crushmap")


def _run_action(tmp_path, remote, action="add", osd=5, weight=W_VOL, measure=True, **kw):
    clock = FakeClock()
    tools = FakeTools(remote)
    result = run.run_action(remote, action, osd, weight, tmp_path / f"{action}-1", measure,
                            tools=tools, clock=clock, **kw)
    return result, clock, tools


def _command_index(remote, needle):
    hits = [i for i, c in enumerate(remote.commands) if needle in c]
    assert hits, needle
    return hits[0]


def test_action_sequence(tmp_path):
    remote = FakeRemote()
    result, clock, tools = _run_action(tmp_path, remote)
    assert result["status"] == "ok" and result["measured"] is True
    order = [_command_index(remote, n) for n in (" -s -f json", "balancer status",
                                                  "osd dump -f json", "osd getmap", "osd getcrushmap",
                                                  "pg dump pgs_brief", "crush reweight osd.5")]
    assert order == sorted(order)
    # previsão sem ajuste antes da previsão com ajuste, as duas antes do reweight
    assert tools.calls[0][1:] == ["--test-map-pgs-dump-all", "--pool", "2"]
    assert tools.calls[1][1:3] == ["--adjust-crush-weight", f"5:{W_VOL}"]
    ceph_commands = [c for c in remote.commands if "ceph " in c]
    assert ceph_commands and all("sudo cephadm --image " + config.CEPH_IMAGE + " shell" in c for c in ceph_commands)


def test_predict_never_uses_mark_up_in_or_mark_in(tmp_path):
    remote = FakeRemote()
    _, _, tools = _run_action(tmp_path, remote)
    for call in tools.calls:
        assert "--mark-up-in" not in call and "--mark-in" not in call
    assert "--mark-up-in" not in " ".join(remote.commands)
    assert set(predict.FORBIDDEN_FLAGS) == {"--mark-up-in", "--mark-in"}

@pytest.mark.parametrize("field", ["pg_upmap", "pg_upmap_items", "pg_upmap_primaries", "pg_temp"])
def test_precheck_aborts_on_upmap_or_pg_temp(tmp_path, field):
    remote = FakeRemote(osd_dump_extra={field: [{"pgid": "2.0", "osds": [1, 3, 4]}]})
    with pytest.raises(run.E4ActionError, match=field):
        _run_action(tmp_path, remote)
    assert not any("crush reweight" in c for c in remote.commands)
    assert json.loads((tmp_path / "add-1" / "action.json").read_text())["status"] == "precheck_failed"


def test_precheck_fails_when_balancer_active(tmp_path):
    remote = FakeRemote(balancer=_j("balancer_status_active.json"))
    with pytest.raises(run.E4ActionError, match="balancer"):
        _run_action(tmp_path, remote)
    assert not any("crush reweight" in c for c in remote.commands)


def test_unadjusted_prediction_must_match_current_state(tmp_path):
    remote = FakeRemote(unadjusted_ok=False)
    with pytest.raises(run.E4ActionError, match="sem ajuste"):
        _run_action(tmp_path, remote)
    assert not any("crush reweight" in c for c in remote.commands)
    assert json.loads((tmp_path / "add-1" / "action.json").read_text())["status"] == "prediction_mismatch"


def test_poll_requires_epoch_change_all_clean_and_up_sets_match_current_osdmap(tmp_path):
    # 1: tudo limpo e igual ao osdmap, mas o epoch ainda é o de antes → não
    # 2: epoch novo, mas pgs_brief atrasado (up sets de antes) → não
    # 3: um PG em peering → não; 4: limpo, epoch novo e up sets iguais aos do osdmap → sim
    remote = FakeRemote(samples=[("after", 0), ("before", 1), ("peering", 0), ("after", 0)],
                        reweight_bumps_epoch=False)
    result, clock, _ = _run_action(tmp_path, remote)
    assert result["status"] == "ok"
    rows = list(csv.DictReader((tmp_path / "add-1" / "poll.csv").open()))
    assert len(rows) == 4
    assert rows[2]["states"].startswith("active+clean:127") and "peering:1" in rows[2]["states"]
    assert result["time_to_clean_s"] == pytest.approx(4 * 5)
    assert clock.sleeps == [5, 5, 5, 5]
    assert result["epoch_after"] > result["epoch_before"]


def test_poll_timeout_marks_action_and_stops(tmp_path):
    remote = FakeRemote(samples=[("peering", 0)] * 50)
    with pytest.raises(run.E4ActionError, match="timeout"):
        _run_action(tmp_path, remote, timeout_s=60)
    action = json.loads((tmp_path / "add-1" / "action.json").read_text())
    assert action["status"] == "timeout"


def test_raw_files_written_per_action(tmp_path):
    result, _, _ = _run_action(tmp_path, FakeRemote())
    names = {p.name for p in (tmp_path / "add-1").iterdir()}
    assert {"osdmap_before.bin", "crushmap_before.bin", "crushmap_before.txt", "pgs_before.json", "pgs_after.json",
            "osd_df_before.json", "osd_df_after.json", "status_before.json", "status_after.json",
            "osd_tree_before.txt", "osd_tree_after.txt", "predicted.txt", "poll.csv", "action.json"} <= names
    action = json.loads((tmp_path / "add-1" / "action.json").read_text())
    assert action["command"].endswith("osd crush reweight osd.5 0.0194854736328125")
    assert action["w_before"] == 0 and action["w_after"] == W_VOL and action["pool_id"] == 2
    assert action["t_start_utc"] < action["t_clean_utc"]


def test_restore_is_not_measured_but_logged(tmp_path):
    remote = FakeRemote()
    result, _, tools = _run_action(tmp_path, remote, action="restore", measure=False)
    assert result["measured"] is False and result["status"] == "ok"
    assert all("--adjust-crush-weight" not in c for c in tools.calls)       # sem previsão
    names = {p.name for p in (tmp_path / "restore-1").iterdir()}
    assert {"poll.csv", "pgs_before.json", "pgs_after.json", "action.json"} <= names
    assert "predicted.txt" not in names


def test_cycle_order_add_remove_restore(tmp_path, monkeypatch):
    calls = []

    def fake_action(remote, action, osd_id, new_weight, session_dir, measure, **kw):
        calls.append((action, osd_id, new_weight, Path(session_dir).name, measure))
        return {"action": action, "status": "ok"}

    monkeypatch.setattr(run, "run_action", fake_action)
    remote = FakeRemote()
    results = run.run_cycle(remote, 2, tmp_path, tools=FakeTools(remote), clock=FakeClock())
    assert calls == [("add", 5, W_VOL, "add-2", True), ("remove", 0, 0.0, "remove-2", True),
                     ("restore", 0, W_VOL, "restore-osd0-2", False), ("restore", 5, 0.0, "restore-osd5-2", False)]
    assert len(results) == 4


def test_cycle_stops_on_failed_action(tmp_path, monkeypatch):
    calls = []

    def failing(remote, action, *args, **kw):
        calls.append(action)
        raise run.E4ActionError("timeout")

    monkeypatch.setattr(run, "run_action", failing)
    remote = FakeRemote()
    with pytest.raises(run.E4ActionError):
        run.run_cycle(remote, 1, tmp_path, tools=FakeTools(remote), clock=FakeClock())
    assert calls == ["add"]


def test_reps_default_3_and_overridable(tmp_path, monkeypatch):
    from crushrepro import cli

    seen = []
    monkeypatch.setattr(run, "run_cycle", lambda remote, rep, session_dir, **kw: seen.append(rep) or [])
    assert run.run_session(object(), tmp_path, tools=None, clock=FakeClock()) is not None
    assert seen == [1, 2, 3]
    seen.clear()
    run.run_session(object(), tmp_path, reps=1, tools=None, clock=FakeClock())
    assert seen == [1]
    args = cli.build_parser().parse_args(["e4", "cycle", "--session", "s1"])
    assert args.reps == 3
    assert cli.build_parser().parse_args(["e4", "cycle", "--session", "s1", "--reps", "1"]).reps == 1


def test_ssh_remote_builds_commands_from_inventory(tmp_path):
    from crushrepro.e4 import remote as remote_mod

    inv = tmp_path / "inventory.ini"
    inv.write_text("[ceph]\nnode1 ansible_host=198.51.100.21 private_ip=172.18.0.11 vm_name=crush-ceph-1\n")
    r = remote_mod.SshRemote.from_inventory(inv)
    assert r.ssh_argv("ceph -s")[-2:] == ["ubuntu@198.51.100.21", "ceph -s"]
    assert "StrictHostKeyChecking=accept-new" in " ".join(r.ssh_argv("x"))
    assert r.scp_argv("/var/tmp/e4/a.bin", tmp_path / "a.bin")[-2:] == ["ubuntu@198.51.100.21:/var/tmp/e4/a.bin",
                                                                       str(tmp_path / "a.bin")]
    assert collect.CEPH.startswith("sudo cephadm --image " + config.CEPH_IMAGE + " shell")
