"""T3: mapas planos compilam no crushtool da imagem pinada (AC-1.1, AC-1.2)."""

import json

import pytest

from crushrepro import crushrun, mapgen

pytestmark = pytest.mark.docker

ALGS = ["uniform", "list", "tree", "straw", "straw2"]


def _weights(alg: str, n: int) -> list[float]:
    if alg == "uniform":
        return [1.0] * n
    return [1.0 if i % 2 == 0 else 2.0 for i in range(n)]


# tree: no máximo 64 itens no Ceph 19.2.7 (crush.h:324, S-36)
SIZES = {"uniform": 100, "list": 100, "tree": 64, "straw": 100, "straw2": 100}


@pytest.mark.parametrize("size", ["small", "large"])
def test_flat_maps_compile_for_all_algs(tmp_path, size):
    commands = []
    for alg in ALGS:
        n = 4 if size == "small" else SIZES[alg]
        (tmp_path / f"{alg}.txt").write_text(mapgen.render(mapgen.flat_map(alg, _weights(alg, n))))
        commands.append(["crushtool", "-c", f"{alg}.txt", "-o", f"{alg}.bin"])
        commands.append(["crushtool", "-i", f"{alg}.bin", "--test", "--rule", "0", "--num-rep", "3",
                         "--min-x", "0", "--max-x", "9", "--show-mappings"])
    out = crushrun.run_script(commands, tmp_path).stdout
    for alg in ALGS:
        assert (tmp_path / f"{alg}.bin").stat().st_size > 0
    assert out.count("CRUSH rule 0 x ") == 10 * len(ALGS)


@pytest.mark.parametrize("alg", ALGS)
def test_decompiled_flat_map_matches_params(tmp_path, alg):
    weights = _weights(alg, 6)
    (tmp_path / "m.txt").write_text(mapgen.render(mapgen.flat_map(alg, weights)))
    crushrun.run_tool("crushtool", ["-c", "m.txt", "-o", "m.bin"], tmp_path)

    dump = json.loads(crushrun.run_tool("crushtool", ["-i", "m.bin", "--dump"], tmp_path).stdout)
    assert dump["tunables"]["profile"] == "jewel"
    assert dump["tunables"]["straw_calc_version"] == 1
    assert dump["tunables"]["allowed_bucket_algs"] == 54
    [bucket] = dump["buckets"]
    assert bucket["name"] == "root" and bucket["alg"] == alg
    assert [item["id"] for item in bucket["items"]] == list(range(6))
    assert [item["weight"] / 0x10000 for item in bucket["items"]] == weights

    text = crushrun.run_tool("crushtool", ["-d", "m.bin"], tmp_path).stdout
    assert f"alg {alg}" in text
    for i, w in enumerate(weights):
        assert f"item osd.{i} weight {w:.5f}" in text
