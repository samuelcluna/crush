"""T27: previsão com osdmaptool na imagem pinada (AC-9.2, S-18).

O osdmap "sintético" é o do mini cluster offline (3 hosts × 2 OSDs, osd.5 com peso CRUSH 0, todos up/in).
Um osdmap de `osdmaptool --createsimple` não serve: os OSDs nascem down, e `--mark-up-in` troca o peso
CRUSH 0 por 1,0 (osdmaptool.cc:398-406), o que torna a previsão trivial.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from crushrepro import config, crushrun, mapgen
from crushrepro.e4 import analyze, predict

pytestmark = pytest.mark.docker

E4 = Path(__file__).resolve().parents[1] / "fixtures" / "e4"
SCRIPT = config.REPO_ROOT / "scripts" / "capture_minicluster_fixtures.sh"
POOL = 2


def test_prediction_on_synthetic_osdmap(tmp_path):
    shutil.copy(E4 / "add" / "osdmap_before.bin", tmp_path / "om.bin")
    w = json.loads((E4 / "add" / "action.json").read_text())["w_after"]
    base = predict.predict_up_sets(tmp_path / "om.bin", POOL, None)
    adjusted = predict.predict_up_sets(tmp_path / "om.bin", POOL, (5, w))
    assert len(base) == 128 and 5 not in {o for up in base.values() for o in up}    # osd.5 em peso 0
    assert 5 in {o for up in adjusted.values() for o in up}
    # --adjust-crush-weight é igual a --import-crush de um mapa com o peso final
    crushrun.run_script([["osdmaptool", "om.bin", "--export-crush", "c0.bin"],
                         ["crushtool", "-i", "c0.bin", "--reweight-item", "osd.5", str(w), "-o", "c1.bin"],
                         ["cp", "om.bin", "final.bin"],
                         ["osdmaptool", "final.bin", "--import-crush", "c1.bin", "--save"]], tmp_path)
    assert predict.predict_up_sets(tmp_path / "final.bin", POOL, None) == adjusted


def test_minicluster_prediction_matches_observed(tmp_path):
    out = tmp_path / "mc"
    run = subprocess.run([str(SCRIPT), str(out)], capture_output=True, text=True, timeout=900)
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-3000:]
    for action in ("add", "remove"):
        d = out / action
        before = {k: v["up"] for k, v in analyze.parse_pgs_brief(json.loads((d / "pgs_before.json").read_text()),
                                                                 POOL).items()}
        after = {k: v["up"] for k, v in analyze.parse_pgs_brief(json.loads((d / "pgs_after.json").read_text()),
                                                                POOL).items()}
        unadjusted = {k: v["up"] for k, v in predict.parse_dump_all((d / "unadjusted.txt").read_text()).items()}
        predicted = {k: v["up"] for k, v in predict.parse_dump_all((d / "predicted.txt").read_text()).items()}
        assert unadjusted == before, action                      # a previsão sem ajuste reproduz o estado
        rows = analyze.per_pg_rows(before, predicted, after)
        summary = analyze.summarize(rows)
        assert summary["n_pgs"] == 128 and summary["n_divergent"] == 0, (action, summary)
        assert summary["frac_remapped_obs"] > 0, action
    assert not json.loads((out / "balancer_status.json").read_text())["active"]
    assert json.loads((out / "balancer_status_active.json").read_text())["active"]
