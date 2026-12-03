"""T23: nomes confirmados do catálogo em params/e4.yaml, iguais aos defaults do Terraform (S-17, S-19, S-60)."""

import re

from crushrepro import config

PARAMS = config.REPO_ROOT / "params" / "e4.yaml"
VARIABLES = config.REPO_ROOT / "infra" / "terraform" / "variables.tf"


def _tf_default(name: str) -> str:
    match = re.search(rf'variable "{name}" \{{[^}}]*?default\s*=\s*"([^"]+)"', VARIABLES.read_text(), re.S)
    assert match, name
    return match.group(1)


def test_e4_params_record_confirmed_catalog_names():
    params = config.load_params(PARAMS)
    catalog = params["catalog"]
    assert catalog == {"region": "br-se1", "availability_zone": "br-se1-a", "machine_type": "BV2-4-20",
                       "image": "cloud-ubuntu-24.04 LTS", "volume_type": "cloud_nvme1k", "vpc_name": "vpc_default"}
    for key in ("region", "availability_zone", "machine_type", "image", "volume_type", "vpc_name"):
        assert catalog[key] == _tf_default(key), key


def test_e4_params_match_spec_design():
    params = config.load_params(PARAMS)
    assert (params["experiment"], params["n_entries"], params["replicas"], params["x_min"]) == ("e4", 128, 3, 0)
    assert params["pool"] == {"name": "rbd", "pg_num": 128, "size": 3, "min_size": 2, "data_gib": 5}
    assert params["reps"] == 3 and params["poll_interval_s"] == 5 and params["timeout_s"] == 7200
    assert params["actions"] == {"add_osd": 5, "remove_osd": 0}
    assert params["e4c"] == {"osd": 2, "factor": 0.5}


def test_e4_params_have_no_account_ids():
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", PARAMS.read_text())
