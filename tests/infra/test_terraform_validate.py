"""T24: `terraform init -backend=false` e `terraform validate` (sem API key, sem criar recursos)."""

import shutil
import subprocess

import pytest

from crushrepro import config

pytestmark = pytest.mark.infra

TF = config.REPO_ROOT / "infra" / "terraform"


def test_terraform_validate(tmp_path):
    work = tmp_path / "terraform"
    shutil.copytree(TF, work, ignore=shutil.ignore_patterns(".terraform", "*.tfstate*", "catalog"))
    for name in ("versions.tf", "providers.tf", "variables.tf", "network.tf", "main.tf", "outputs.tf"):
        assert (work / name).is_file(), f"{name} ausente"   # pasta vazia também "valida"
    env_cmd = ["env", "-u", "TF_VAR_api_key"]
    init = subprocess.run([*env_cmd, "terraform", "init", "-backend=false", "-input=false", "-lockfile=readonly"],
                          cwd=work, capture_output=True, text=True)
    assert init.returncode == 0, init.stdout + init.stderr
    validate = subprocess.run([*env_cmd, "terraform", "validate", "-no-color"], cwd=work, capture_output=True,
                              text=True)
    assert validate.returncode == 0, validate.stdout + validate.stderr
    assert "Success" in validate.stdout
    assert not list(work.glob("*.tfstate"))
