"""T19: saída dos modos de tempo do harness e estatísticas (AC-6.1, AC-6.2, AC-7.1)."""

import statistics

import pytest

from crushrepro import harness

OUTPUT = """rep 0 warmup 1 n 1000 elapsed_ns 9000000 chk 77
rep 1 warmup 0 n 1000 elapsed_ns 2000000 chk 77
rep 2 warmup 0 n 1000 elapsed_ns 3000000 chk 77
rep 3 warmup 0 n 1000 elapsed_ns 4000000 chk 77
"""


def test_parse_bench_output_lines():
    lines = harness.parse_bench_output(OUTPUT)
    assert lines[0] == harness.BenchLine(rep=0, warmup=True, n=1000, elapsed_ns=9000000, chk=77)
    assert [l.rep for l in lines] == [0, 1, 2, 3]
    assert lines[1].us_per_mapping == pytest.approx(2.0)   # 2 ms / 1000 chamadas


def test_parse_rejects_bad_line_and_inconsistent_checksum():
    with pytest.raises(ValueError):
        harness.parse_bench_output("rep 0 warmup 0 n 10\n")
    with pytest.raises(ValueError, match="chk"):
        harness.parse_bench_output(OUTPUT.replace("chk 77\nrep 3", "chk 78\nrep 3"))


def test_bench_stats_exclude_warmup_and_use_ddof1():
    result = harness.bench_stats(harness.parse_bench_output(OUTPUT))
    assert result.reps == 3
    assert result.per_rep_us == (2.0, 3.0, 4.0)
    assert result.mean_us == pytest.approx(3.0)
    assert result.std_us == pytest.approx(statistics.stdev([2.0, 3.0, 4.0]))   # ddof = 1
    assert (result.min_us, result.max_us) == (2.0, 4.0)


def test_bench_result_fields():
    assert [f for f in harness.BenchResult.__dataclass_fields__] == [
        "mean_us", "std_us", "min_us", "max_us", "reps", "per_rep_us"]
