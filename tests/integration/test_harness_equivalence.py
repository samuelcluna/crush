"""T18: harness C compilado na imagem pinada e equivalência com o crushtool (AC-1.3 conforme S-12, AC-6.2).

O modo `map` do harness precisa reproduzir exatamente `crushtool --test --show-mappings`.
"""

import os

import pytest

from crushrepro import config, harness, mapgen, mappings

pytestmark = pytest.mark.docker

X = 1000


@pytest.fixture(scope="module")
def binary():
    return harness.build_harness(config.REPO_ROOT)


def _assert_equivalent(m, replicas, workdir, name):
    input_path = harness.prepare_input(m, workdir, name)
    ours = harness.harness_mappings(input_path, replicas, 0, X - 1)
    ref = mappings.compute_mappings(m, replicas, X, workdir, name=f"{name}-ref")
    assert ours == ref, name


def test_harness_builds_in_pinned_image(binary):
    assert binary == config.REPO_ROOT / "build" / "crush_bench"
    assert binary.is_file() and os.access(binary, os.X_OK)
    assert binary.read_bytes()[:4] == b"\x7fELF"


@pytest.mark.parametrize("alg", ["uniform", "list", "tree", "straw", "straw2"])
def test_harness_map_equals_crushtool_flat(binary, tmp_path, alg):
    for n in (4, 8, 40):
        weights = [1.0] * n if alg == "uniform" else [1.0 if i % 2 == 0 else 2.0 for i in range(n)]
        for replicas in (1, 3):
            _assert_equivalent(mapgen.flat_map(alg, weights), replicas, tmp_path, f"{alg}-{n}-r{replicas}")


@pytest.mark.parametrize("depth", [2, 3])
def test_harness_map_equals_crushtool_e3a(binary, tmp_path, depth):
    shapes = {2: (2, 4), 3: (8, 8)}
    maps = {f"crush-{alg}": mapgen.e3a_hierarchy(alg, depth) for alg in ("tree", "list", "straw", "straw2")}
    maps["rush_t"] = mapgen.rush_t_emulation(*shapes[depth], 8, "leaf")
    maps["rush_p"] = mapgen.rush_p_emulation(8 ** (depth - 1), 8, "leaf")
    for series, m in maps.items():
        _assert_equivalent(m, 3, tmp_path, f"{series}-d{depth}")


@pytest.mark.parametrize("shape", [(16, 32), (64, 64)])
def test_harness_map_equals_crushtool_rush_t_large(binary, tmp_path, shape):
    _assert_equivalent(mapgen.rush_t_emulation(*shape, 8, "leaf"), 3, tmp_path, f"rush_t-{shape[0]}x{shape[1]}")


def test_harness_map_equals_crushtool_straw_v0(binary, tmp_path):
    base = mapgen.flat_map("straw", [1.0, 2.0] * 8, straw_calc_version=0)
    _assert_equivalent(base, 3, tmp_path, "straw-v0")
    _assert_equivalent(mapgen.reweight(base, 0, 1.5), 3, tmp_path, "straw-v0-rw")   # três pesos distintos


def test_equivalence_check_raises_on_mismatch(binary, tmp_path):
    m = mapgen.flat_map("straw2", [1.0] * 8)
    harness.check_equivalence(m, 3, tmp_path, "ok", n=200)
    other = mapgen.flat_map("straw2", [1.0] * 7 + [2.0])
    input_path = harness.prepare_input(other, tmp_path, "other")
    with pytest.raises(harness.HarnessMismatch):
        harness.check_equivalence(m, 3, tmp_path, "ok", n=200, input_path=input_path)
