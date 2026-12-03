"""T1: higiene do repositório (AC-14.1, AC-8.4 parcial)."""

import subprocess
import tomllib
from pathlib import Path

from packaging.specifiers import SpecifierSet

REPO = Path(__file__).resolve().parents[2]

MUST_BE_IGNORED = [
    "infra/terraform/terraform.tfstate",
    "x.tfvars",
    "rascunho_spec.md",
    "_tcc__Samuel__PFPr.zip",
    "source.tex",
    "infra/ansible/inventory.ini",
    ".env",
]

MUST_NOT_BE_IGNORED = [
    "infra/terraform/terraform.tfvars.example",
    "infra/terraform/.terraform.lock.hcl",
    "paper/final.pdf",
]


def _is_ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", path],
        cwd=REPO,
        capture_output=True,
    )
    return result.returncode == 0


def _pyproject() -> dict:
    path = REPO / "pyproject.toml"
    assert path.is_file(), "pyproject.toml ausente"
    return tomllib.loads(path.read_text())


def test_gitignore_ignores_secrets_and_drafts():
    assert (REPO / ".gitignore").is_file(), ".gitignore ausente"
    not_ignored = [p for p in MUST_BE_IGNORED if not _is_ignored(p)]
    assert not_ignored == []
    wrongly_ignored = [p for p in MUST_NOT_BE_IGNORED if _is_ignored(p)]
    assert wrongly_ignored == []


def test_pyproject_requires_python_312():
    spec = SpecifierSet(_pyproject()["project"]["requires-python"])
    assert "3.12.3" in spec
    assert "3.12.0" in spec
    assert "3.13.0" not in spec
    assert "3.11.9" not in spec


def test_pytest_markers_declared():
    markers = _pyproject()["tool"]["pytest"]["ini_options"]["markers"]
    names = {m.split(":")[0].strip() for m in markers}
    assert {"docker", "infra"} <= names
