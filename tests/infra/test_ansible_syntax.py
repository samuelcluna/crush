"""T26: `ansible-playbook --syntax-check` do site.yml (não acessa a nuvem)."""

import json
import subprocess
from pathlib import Path

import pytest

from crushrepro import config
from crushrepro.e4 import inventory

pytestmark = pytest.mark.infra

ANSIBLE = config.REPO_ROOT / "infra" / "ansible"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "tf_output.json"


def test_ansible_syntax_check(tmp_path):
    inv = tmp_path / "inventory.ini"
    inv.write_text(inventory.render_inventory(json.loads(FIXTURE.read_text())))
    assert (ANSIBLE / "site.yml").is_file()
    result = subprocess.run(["uv", "run", "--group", "infra", "ansible-playbook", "--syntax-check", "-i", str(inv),
                             "site.yml"], cwd=ANSIBLE, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
