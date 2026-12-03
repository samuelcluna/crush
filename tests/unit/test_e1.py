"""T6: plano do E1 e leitura de parâmetros (AC-2.1, S-36, S-37)."""

from collections import Counter
from pathlib import Path

import pytest

from crushrepro import config, e1, mappings

PARAMS = config.REPO_ROOT / "params" / "e1.yaml"


def test_e1_expands_13_scenarios():
    scenarios = e1.expand_scenarios(config.load_params(PARAMS))
    assert len(scenarios) == 13
    assert [s.scenario_id for s in scenarios if s.alg == "uniform"] == ["uniform-n100-hom"]
    sizes = Counter((s.alg, s.n_osds) for s in scenarios)
    assert sizes == {
        ("uniform", 100): 1,
        ("list", 100): 2,
        ("tree", 64): 2,
        ("straw", 100): 2,
        ("straw2", 100): 2,
        ("straw2", 10): 2,
        ("straw2", 1000): 2,
    }
    for alg, n in sizes:
        if alg != "uniform":
            profiles = {s.weights_profile for s in scenarios if (s.alg, s.n_osds) == (alg, n)}
            assert profiles == {"homogeneous", "heterogeneous"}
    assert len({s.scenario_id for s in scenarios}) == 13


def test_e1_params_values():
    params = config.load_params(PARAMS)
    assert (params["n_entries"], params["replicas"], params["x_min"], params["alpha"]) == (100000, 3, 0, 0.05)


def test_load_params_uses_safe_load(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("experiment: e1\nobj: !!python/object/apply:os.system ['echo pwned']\n")
    with pytest.raises(ValueError):
        config.load_params(bad)


def test_load_params_rejects_missing_key(tmp_path):
    path = tmp_path / "e1.yaml"
    path.write_text("experiment: e1\nn_entries: 10\nreplicas: 3\nx_min: 0\n")
    with pytest.raises(ValueError, match="scenarios"):
        config.load_params(path)


def test_heterogeneous_profile_odd_ids_weight_2():
    params = config.load_params(PARAMS)
    [s] = [s for s in e1.expand_scenarios(params) if s.scenario_id == "straw2-n10-het"]
    assert s.weights == (1.0, 2.0, 1.0, 2.0, 1.0, 2.0, 1.0, 2.0, 1.0, 2.0)
    [h] = [s for s in e1.expand_scenarios(params) if s.scenario_id == "straw2-n10-hom"]
    assert h.weights == (1.0,) * 10


def test_scenario_id_format():
    params = config.load_params(PARAMS)
    ids = [s.scenario_id for s in e1.expand_scenarios(params)]
    assert "straw2-n100-het" in ids
    assert "tree-n64-hom" in ids and "tree-n64-het" in ids
    assert all(Path(i).name == i for i in ids)


def test_expand_rejects_unknown_profile_and_uniform_het():
    base = {"weights_profiles": {"homogeneous": {"all": 1.0}, "heterogeneous": {"even_ids": 1.0, "odd_ids": 2.0}}}
    with pytest.raises(ValueError):
        e1.expand_scenarios({**base, "scenarios": [{"alg": "list", "n_osds": 4, "weights": "mixed"}]})
    with pytest.raises(ValueError):
        e1.expand_scenarios({**base, "scenarios": [{"alg": "uniform", "n_osds": 4, "weights": "heterogeneous"}]})


def test_check_range_requires_every_x():
    full = {0: (1,), 1: (2,), 2: (3,)}
    mappings.check_range(full, x_min=0, n_entries=3)
    with pytest.raises(ValueError, match="x"):
        mappings.check_range({1: (2,), 2: (3,)}, x_min=0, n_entries=3)
    with pytest.raises(ValueError, match="x"):
        mappings.check_range({**full, 3: (1,)}, x_min=0, n_entries=3)


def test_merge_tunables_keeps_common_and_reports_derived_flags():
    base = {"choose_total_tries": 50, "straw_calc_version": 1, "profile": "jewel", "has_v4_buckets": 0}
    common, varying = e1.merge_tunables({"list-n4-hom": base, "straw2-n4-hom": {**base, "has_v4_buckets": 1}})
    assert common == {"choose_total_tries": 50, "straw_calc_version": 1, "profile": "jewel"}
    assert varying == {"has_v4_buckets": {"list-n4-hom": 0, "straw2-n4-hom": 1}}


def test_merge_tunables_rejects_different_real_tunables():
    base = {"choose_total_tries": 50, "straw_calc_version": 1, "profile": "jewel"}
    with pytest.raises(ValueError, match="straw_calc_version"):
        e1.merge_tunables({"a": base, "b": {**base, "straw_calc_version": 0}})
    with pytest.raises(ValueError, match="profile"):
        e1.merge_tunables({"a": base, "b": {**base, "profile": "argonaut"}})
