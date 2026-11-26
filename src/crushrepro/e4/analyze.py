"""Análise do E4: tabela por PG, frações remapeadas, divergências e bytes movidos (S-18, D-14)."""

import json
from pathlib import Path

from crushrepro import meta
from crushrepro.config import CEPH_VERSION_STRING
from crushrepro.e4.predict import parse_dump_all
from crushrepro.output import csv_text, write_all


def _pg_key(pgid: str) -> tuple[int, int]:
    pool, seed = pgid.split(".")
    return int(pool), int(seed, 16)


def parse_pgs_brief(data: dict, pool_id: int) -> dict[str, dict]:
    """``ceph pg dump pgs_brief -f json`` → pgid → {"up", "acting", "state"}, só do pool do experimento."""
    prefix = f"{pool_id}."
    return {pg["pgid"]: {"up": tuple(pg["up"]), "acting": tuple(pg["acting"]), "state": pg["state"]}
            for pg in data["pg_stats"] if pg["pgid"].startswith(prefix)}


def _fmt(up: tuple[int, ...]) -> str:
    return "[" + ",".join(map(str, up)) + "]"


def per_pg_rows(before: dict[str, tuple], predicted: dict[str, tuple], observed: dict[str, tuple]) -> list[dict]:
    """Uma linha por PG. Remapeado = conjunto mudou; só ordem = conjunto igual e lista diferente;
    previsão correta = up set previsto igual ao observado, com a ordem (D-14)."""
    if not (before.keys() == predicted.keys() == observed.keys()):
        raise ValueError("os três mapas de PGs precisam ter os mesmos pgids")
    rows = []
    for pgid in sorted(before, key=_pg_key):
        b, p, o = before[pgid], predicted[pgid], observed[pgid]
        rows.append({
            "pgid": pgid, "up_before": _fmt(b), "up_pred": _fmt(p), "up_obs": _fmt(o),
            "remapped_pred": set(p) != set(b), "remapped_obs": set(o) != set(b),
            "order_only_pred": set(p) == set(b) and p != b, "order_only_obs": set(o) == set(b) and o != b,
            "pred_correct": p == o,
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "n_pgs": n,
        "frac_remapped_pred": sum(r["remapped_pred"] for r in rows) / n,
        "frac_remapped_obs": sum(r["remapped_obs"] for r in rows) / n,
        "n_order_only_obs": sum(r["order_only_obs"] for r in rows),
        "n_divergent": sum(not r["pred_correct"] for r in rows),
    }


def bytes_moved(df_before: dict, df_after: dict) -> int:
    """1024 × Σᵢ max(0, kb_usedᵢ depois − kb_usedᵢ antes), com ``nodes[].kb_used`` de ``ceph osd df``."""
    before = {node["id"]: node["kb_used"] for node in df_before["nodes"]}
    return 1024 * sum(max(0, node["kb_used"] - before.get(node["id"], 0)) for node in df_after["nodes"])


def ceph_versions_match(versions: dict, expected: str = CEPH_VERSION_STRING) -> bool:
    """Todos os daemons de ``ceph versions -f json`` na mesma versão do container local (AC-11.2)."""
    found = {version for daemons in versions.values() for version in daemons}
    return found == {expected}



ACTIONS_COLUMNS = ["session", "action", "rep", "osd_id", "w_before", "w_after", "pool_id", "pg_num",
                   "frac_remapped_pred", "frac_remapped_obs", "n_order_only_obs", "n_divergent", "time_to_clean_s",
                   "poll_interval_s", "bytes_moved", "epoch_before", "epoch_after", "t_start_utc", "t_clean_utc"]
PGS_COLUMNS = ["session", "action", "rep", "pgid", "up_before", "up_pred", "up_obs", "remapped_pred",
               "remapped_obs", "order_only_pred", "order_only_obs", "pred_correct"]
ACTION_ORDER = ("add", "remove", "reweight-straw", "reweight-straw2")


def _measured_actions(session_dir: Path) -> list[tuple[int, str, Path, dict]]:
    found = []
    for d in Path(session_dir).iterdir():
        action_file = d / "action.json"
        if not d.is_dir() or not action_file.is_file():
            continue
        record = json.loads(action_file.read_text())
        if not record.get("measured") or record.get("status") != "ok":
            continue
        rep = int(d.name.rsplit("-", 1)[1])
        found.append((rep, record["action"], d, record))
    order = {name: i for i, name in enumerate(ACTION_ORDER)}
    return sorted(found, key=lambda t: (t[0], order.get(t[1], len(order)), t[1]))


def session_rows(session_dir: Path) -> tuple[list[dict], list[dict]]:
    """Linhas de e4_pgs.csv e e4_actions.csv das ações medidas e concluídas de uma sessão."""
    session = Path(session_dir).name
    pg_rows, action_rows = [], []
    for rep, action, d, record in _measured_actions(session_dir):
        pool_id = record["pool_id"]
        before = {k: v["up"] for k, v in parse_pgs_brief(json.loads((d / "pgs_before.json").read_text()), pool_id).items()}
        after = {k: v["up"] for k, v in parse_pgs_brief(json.loads((d / "pgs_after.json").read_text()), pool_id).items()}
        predicted = {k: v["up"] for k, v in parse_dump_all((d / "predicted.txt").read_text()).items()}
        rows = per_pg_rows(before, predicted, after)
        summary = summarize(rows)
        pg_rows += [{"session": session, "action": action, "rep": rep, **row} for row in rows]
        action_rows.append({
            "session": session, "action": action, "rep": rep, "osd_id": record["osd_id"],
            "w_before": record["w_before"], "w_after": record["w_after"], "pool_id": pool_id,
            "pg_num": record["pg_num"], "frac_remapped_pred": summary["frac_remapped_pred"],
            "frac_remapped_obs": summary["frac_remapped_obs"], "n_order_only_obs": summary["n_order_only_obs"],
            "n_divergent": summary["n_divergent"], "time_to_clean_s": record["time_to_clean_s"],
            "poll_interval_s": record["poll_interval_s"],
            "bytes_moved": bytes_moved(json.loads((d / "osd_df_before.json").read_text()),
                                       json.loads((d / "osd_df_after.json").read_text())),
            "epoch_before": record["epoch_before"], "epoch_after": record["epoch_after"],
            "t_start_utc": record["t_start_utc"], "t_clean_utc": record["t_clean_utc"],
        })
    return pg_rows, action_rows


def write_session_outputs(session_dir: Path, out_dir: Path) -> tuple[list[dict], list[dict]]:
    pg_rows, action_rows = session_rows(session_dir)
    write_all(Path(out_dir), {"e4_pgs.csv": csv_text(PGS_COLUMNS, pg_rows),
                              "e4_actions.csv": csv_text(ACTIONS_COLUMNS, action_rows)})
    return pg_rows, action_rows


def tunables_from_crushmap_text(text: str) -> dict:
    return {line.split()[1]: int(line.split()[2]) for line in text.splitlines() if line.startswith("tunable ")}


def write_session_meta(session_dir: Path, params: dict, params_path: Path, tunables: dict, *,
                       ceph_version: str | None = None, hardware: dict | None = None) -> dict:
    """meta.json da sessão (FR-11): no E4, n_entries = pg_num e x de 0 a pg_num − 1."""
    session_dir = Path(session_dir)
    versions = json.loads((session_dir / "versions.json").read_text())
    measured = _measured_actions(session_dir)
    first = measured[0][3] if measured else {}
    catalog = params.get("catalog", {})
    extra = {"region": catalog.get("region"), "machine_type": catalog.get("machine_type"),
             "volume_type": catalog.get("volume_type"), "ceph_versions_cluster": versions,
             "versions_match_local_image": ceph_versions_match(versions),
             "pool_id": first.get("pool_id"), "pg_num": first.get("pg_num")}
    m = meta.build_meta("e4", params, params_path, tunables, extra, ceph_version=ceph_version, hardware=hardware)
    meta.write_meta(session_dir / "meta.json", m)
    return m
