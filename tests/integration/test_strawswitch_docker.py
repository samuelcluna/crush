"""T32: o mapa com os hosts em straw compila e prevê no osdmap do mini cluster (AC-10.1).

O osdmap "sintético" é o do mini cluster offline (3 hosts × 2 OSDs), como na T27.
"""

import shutil
from pathlib import Path

import pytest

from crushrepro import crushrun
from crushrepro.e4 import predict, run, strawswitch

pytestmark = pytest.mark.docker

E4 = Path(__file__).resolve().parents[1] / "fixtures" / "e4"
POOL = 2


def test_switched_map_compiles_and_predicts(tmp_path):
    shutil.copy(E4 / "add" / "osdmap_before.bin", tmp_path / "om.bin")
    tools = run.LocalTools()
    crushrun.run_script([["osdmaptool", "om.bin", "--export-crush", "c.bin"],
                         ["crushtool", "-d", "c.bin", "-o", "c.txt"]], tmp_path)
    original = (tmp_path / "c.txt").read_text()
    straw_bin = tools.compile(strawswitch.set_host_alg(original, "straw"), tmp_path / "straw.bin")
    back_bin = tools.compile(strawswitch.set_host_alg(strawswitch.set_host_alg(original, "straw"), "straw2"),
                             tmp_path / "back.bin")
    base = predict.parse_dump_all(tools.dump_all(tmp_path / "om.bin", POOL, None))
    straw = predict.parse_dump_all(tools.dump_all(tmp_path / "om.bin", POOL, None, import_crush=straw_bin))
    back = predict.parse_dump_all(tools.dump_all(tmp_path / "om.bin", POOL, None, import_crush=back_bin))
    assert len(straw) == len(base) == 128
    assert {k: v["up"] for k, v in back.items()} == {k: v["up"] for k, v in base.items()}
    # o reweight do osd.2 também prevê sobre o mapa trocado
    adjusted = predict.parse_dump_all(tools.dump_all(tmp_path / "om.bin", POOL, (2, 0.0097),
                                                     import_crush=straw_bin))
    assert len(adjusted) == 128
