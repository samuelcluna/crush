"""T19: modos de tempo do harness na imagem pinada (AC-6.1, AC-6.2, AC-7.1)."""

import pytest

from crushrepro import config, harness, mapgen

pytestmark = pytest.mark.docker


@pytest.fixture(scope="module")
def binary():
    return harness.build_harness(config.REPO_ROOT)


def test_bench_rule_smoke_positive(binary, tmp_path):
    input_path = harness.check_equivalence(mapgen.e3a_hierarchy("straw2", 2), 3, tmp_path, "e3a", n=200)
    lines = harness.run_bench(input_path, "rule", n=10_000, reps=2, warmup=1, replicas=3)
    assert [l.warmup for l in lines] == [True, False, False]
    result = harness.bench_stats(lines)
    assert result.reps == 2 and len(result.per_rep_us) == 2
    assert 0 < result.min_us <= result.mean_us <= result.max_us
    assert harness.bench_rule(input_path, 3, 10_000, 2, 1).reps == 2


def test_bench_bucket_smoke_positive(binary, tmp_path):
    input_path = harness.check_equivalence(mapgen.flat_map("list", [1.0] * 8), 1, tmp_path, "flat", n=200)
    result = harness.bench_bucket(input_path, -1, 10_000, 2, 1)
    assert result.reps == 2 and result.mean_us > 0
    with pytest.raises(Exception):
        harness.bench_bucket(input_path, -5, 100, 1, 0)   # bucket inexistente
