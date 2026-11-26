"""T29: CSVs e gráficos do E4 a partir dos dados brutos da sessão (AC-9.4, AC-9.5)."""

import csv
import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402
from PIL import Image  # noqa: E402

from crushrepro import plots  # noqa: E402
from crushrepro.e4 import analyze, run  # noqa: E402

E4 = Path(__file__).resolve().parents[1] / "fixtures" / "e4"
ACTIONS_COLUMNS = ["session", "action", "rep", "osd_id", "w_before", "w_after", "pool_id", "pg_num",
                   "frac_remapped_pred", "frac_remapped_obs", "n_order_only_obs", "n_divergent", "time_to_clean_s",
                   "poll_interval_s", "bytes_moved", "epoch_before", "epoch_after", "t_start_utc", "t_clean_utc"]
PGS_COLUMNS = ["session", "action", "rep", "pgid", "up_before", "up_pred", "up_obs", "remapped_pred", "remapped_obs",
               "order_only_pred", "order_only_obs", "pred_correct"]


def _session(tmp_path: Path, reps=(1, 2)) -> Path:
    """Sessão bruta montada com as capturas do mini cluster (add e remove), mais uma restauração não medida."""
    session = tmp_path / "raw" / "s1"
    for rep in reps:
        for action in ("add", "remove"):
            d = session / f"{action}-{rep}"
            d.mkdir(parents=True)
            for name in ("pgs_before.json", "pgs_after.json", "predicted.txt", "osd_df_before.json",
                         "osd_df_after.json"):
                shutil.copy(E4 / action / name, d / name)
            src = json.loads((E4 / action / "action.json").read_text())
            (d / "action.json").write_text(json.dumps({
                "action": action, "osd_id": src["osd"], "w_before": src["w_before"], "w_after": src["w_after"],
                "measured": True, "status": "ok", "pool_id": 2, "pg_num": 128, "poll_interval_s": 5,
                "epoch_before": 40 + rep, "epoch_after": 41 + rep, "t_start_utc": "2026-11-26T12:00:00Z",
                "t_clean_utc": "2026-11-26T12:01:00Z", "time_to_clean_s": 60.0 + rep}))
        restore = session / f"restore-osd0-{rep}"
        restore.mkdir()
        (restore / "action.json").write_text(json.dumps({"action": "restore", "measured": False, "status": "ok"}))
    (session / "versions.json").write_text((E4 / "versions.json").read_text())
    return session


def _rows(path):
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def test_e4_actions_csv_schema(tmp_path):
    out = tmp_path / "results"
    analyze.write_session_outputs(_session(tmp_path), out)
    header, rows = _rows(out / "e4_actions.csv")
    assert header == ACTIONS_COLUMNS
    assert [(r["action"], r["rep"]) for r in rows] == [("add", "1"), ("remove", "1"), ("add", "2"), ("remove", "2")]
    add = rows[0]
    assert add["session"] == "s1" and add["osd_id"] == "5" and add["pg_num"] == "128"
    assert float(add["frac_remapped_pred"]) == pytest.approx(75 / 128)
    assert float(add["frac_remapped_obs"]) == pytest.approx(75 / 128)
    assert (add["n_order_only_obs"], add["n_divergent"]) == ("7", "0")
    assert int(add["bytes_moved"]) > 0 and float(add["time_to_clean_s"]) == 61.0


def test_e4_pgs_csv_schema(tmp_path):
    out = tmp_path / "results"
    analyze.write_session_outputs(_session(tmp_path, reps=(1,)), out)
    header, rows = _rows(out / "e4_pgs.csv")
    assert header == PGS_COLUMNS
    assert len(rows) == 2 * 128
    assert rows[0]["pgid"] == "2.0" and rows[0]["up_before"].startswith("[")
    assert {r["pred_correct"] for r in rows} == {"True"}
    assert sum(r["remapped_obs"] == "True" for r in rows if r["action"] == "remove") == 69


def test_e4_outputs_are_deterministic(tmp_path):
    session = _session(tmp_path)
    analyze.write_session_outputs(session, tmp_path / "a")
    analyze.write_session_outputs(session, tmp_path / "b")
    for name in ("e4_actions.csv", "e4_pgs.csv"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_session_meta_records_cluster_versions(tmp_path):
    session = _session(tmp_path)
    m = analyze.write_session_meta(session, params={"experiment": "e4", "n_entries": 128, "replicas": 3,
                                                    "x_min": 0, "catalog": {"region": "br-ne1",
                                                                            "machine_type": "BV2-4-20",
                                                                            "volume_type": "cloud_nvme1k"}},
                                   params_path=Path(__file__), tunables={"profile": "jewel"},
                                   ceph_version="v", hardware={"cpu_model": "c", "cpu_count": 1, "ram_gb": 1.0,
                                                               "os": "o", "kernel": "k", "docker_version": "d"})
    assert m["extra"]["ceph_versions_cluster"] == json.loads((E4 / "versions.json").read_text())
    assert m["extra"]["versions_match_local_image"] is True
    assert (m["extra"]["pool_id"], m["extra"]["pg_num"]) == (2, 128)
    assert (m["extra"]["region"], m["extra"]["machine_type"], m["extra"]["volume_type"]) == (
        "br-ne1", "BV2-4-20", "cloud_nvme1k")
    assert (m["x_min"], m["x_max"], m["n_entries"]) == (0, 127, 128)
    assert json.loads((session / "meta.json").read_text()) == m


def test_record_versions_writes_cluster_versions(tmp_path):
    class R:
        def run(self, command, timeout_s=600):
            assert "versions -f json" in command
            return (E4 / "versions.json").read_text()

    path = run.record_versions(R(), tmp_path / "s")
    assert path == tmp_path / "s" / "versions.json"
    assert json.loads(path.read_text())["overall"]


def test_plot_e4_fraction_time_bytes_png_300dpi(tmp_path):
    out = tmp_path / "results"
    analyze.write_session_outputs(_session(tmp_path), out)
    figs = plots.plot_e4(out)
    for name in ("fig_e4_fraction.png", "fig_e4_time.png", "fig_e4_bytes.png"):
        with Image.open(out / name) as img:
            assert img.info["dpi"] == pytest.approx((300, 300), abs=0.01) and img.size == (1020, 750)
    labels = " ".join(t.get_text() for fig in figs for ax in fig.axes if ax.get_legend()
                      for t in ax.get_legend().get_texts())
    assert "prevista" in labels and "observada" in labels
    for fig in figs:
        plt.close(fig)


def _e4c_session(tmp_path: Path) -> Path:
    """Sessão do E4(c) com reweight-straw e reweight-straw2 (dados do mini cluster como substitutos)."""
    session = tmp_path / "raw" / "s1"
    for i, alg in enumerate(("straw", "straw2")):
        d = session / f"reweight-{alg}-1"
        d.mkdir(parents=True)
        for name in ("pgs_before.json", "pgs_after.json", "predicted.txt", "osd_df_before.json", "osd_df_after.json"):
            shutil.copy(E4 / "remove" / name, d / name)
        (d / "action.json").write_text(json.dumps({
            "action": f"reweight-{alg}", "osd_id": 2, "w_before": 0.0195, "w_after": 0.0097, "measured": True,
            "status": "ok", "pool_id": 2, "pg_num": 128, "poll_interval_s": 5, "epoch_before": 50 + i,
            "epoch_after": 51 + i, "t_start_utc": "2026-11-26T13:00:00Z", "t_clean_utc": "2026-11-26T13:02:00Z",
            "time_to_clean_s": 120.0 + 10 * i}))
    return session


def test_plot_e4c_compares_straw_and_straw2(tmp_path):
    out = tmp_path / "results"
    analyze.write_session_outputs(_e4c_session(tmp_path), out)
    fig = plots.plot_e4c(out)
    with Image.open(out / "fig_e4c.png") as img:
        assert img.info["dpi"] == pytest.approx((300, 300), abs=0.01)
    frac_ax, time_ax = fig.axes
    assert [t.get_text() for t in frac_ax.get_xticklabels()] == ["straw", "straw2"]
    assert [t.get_text() for t in frac_ax.get_legend().get_texts()] == ["prevista", "observada"]
    assert "tempo" in time_ax.get_ylabel()
    plt.close(fig)
    assert plots.plot_e4c(tmp_path / "vazio") is None        # sem E4(c), nenhuma figura
