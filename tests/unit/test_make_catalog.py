"""T23: alvo `make infra-catalog` com um `terraform` falso no PATH (sem rede, sem API key real)."""

import os
import subprocess

from crushrepro import config

FAKE = """#!/bin/sh
echo "$@" >> "$FAKE_TF_LOG"
"""


def _run(tmp_path, env_extra):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "terraform"
    fake.write_text(FAKE)
    fake.chmod(0o755)
    log = tmp_path / "calls.log"
    env = {k: v for k, v in os.environ.items() if k != "TF_VAR_api_key"}
    env.update({"PATH": f"{bin_dir}:{env['PATH']}", "FAKE_TF_LOG": str(log), **env_extra})
    result = subprocess.run(["make", "infra-catalog"], cwd=config.REPO_ROOT, env=env, capture_output=True, text=True)
    calls = log.read_text().splitlines() if log.exists() else []
    return result, calls


def test_infra_catalog_refuses_without_api_key(tmp_path):
    result, calls = _run(tmp_path, {})
    assert result.returncode != 0
    assert "TF_VAR_api_key" in result.stdout + result.stderr
    assert calls == []


def test_infra_catalog_runs_init_and_plan_in_catalog_dir(tmp_path):
    result, calls = _run(tmp_path, {"TF_VAR_api_key": "chave-falsa-de-teste"})
    assert result.returncode == 0, result.stderr
    assert [c.split()[0] for c in calls] == ["-chdir=infra/terraform/catalog"] * 2
    assert [c.split()[1] for c in calls] == ["init", "plan"]
    assert not any("apply" in c or "destroy" in c for c in calls)
    assert "chave-falsa-de-teste" not in result.stdout + result.stderr


def test_catalog_has_only_data_sources_and_pinned_provider():
    text = (config.REPO_ROOT / "infra" / "terraform" / "catalog" / "main.tf").read_text()
    assert 'version = "= 0.56.0"' in text and 'source  = "magalucloud/mgc"' in text
    assert "resource " not in text
    for ds in ("mgc_virtual_machine_types", "mgc_virtual_machine_images", "mgc_block_storage_volume_types",
               "mgc_availability_zones", "mgc_network_vpcs", "mgc_network_security_groups",
               "mgc_network_security_group"):
        assert f'data "{ds}"' in text
    assert "sensitive = true" in text and 'default = "br-se1"' in text.replace("  ", " ")
