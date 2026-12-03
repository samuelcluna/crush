"""T25: inventário do Ansible a partir de `terraform output -json` (AC-8.1)."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from crushrepro import config
from crushrepro.e4 import inventory

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "tf_output.json"


def test_inventory_from_terraform_output_json():
    text = inventory.render_inventory(json.loads(FIXTURE.read_text()))
    hosts = [line.split() for line in text.splitlines() if line.startswith("node")]
    assert hosts[:3] == [
        ["node1", "ansible_host=198.51.100.21", "private_ip=172.18.0.11", "vm_name=crush-ceph-1"],
        ["node2", "ansible_host=198.51.100.22", "private_ip=172.18.0.12", "vm_name=crush-ceph-2"],
        ["node3", "ansible_host=198.51.100.23", "private_ip=172.18.0.13", "vm_name=crush-ceph-3"],
    ]
    assert "[ceph]" in text


def test_inventory_marks_node1_as_admin():
    text = inventory.render_inventory(json.loads(FIXTURE.read_text()))
    sections = {}
    current = None
    for line in text.splitlines():
        if line.startswith("["):
            current = line.strip("[]")
            sections[current] = []
        elif line.strip() and current:
            sections[current].append(line.split()[0])
    assert sections["admin"] == ["node1"]
    assert sections["ceph"] == ["node1", "node2", "node3"]


def test_inventory_rejects_wrong_node_count():
    data = json.loads(FIXTURE.read_text())
    data["nodes"]["value"] = data["nodes"]["value"][:2]
    with pytest.raises(ValueError, match="3"):
        inventory.render_inventory(data)


def test_inventory_path_is_gitignored():
    result = subprocess.run(["git", "check-ignore", "-q", "--no-index", "infra/ansible/inventory.ini"],
                            cwd=config.REPO_ROOT)
    assert result.returncode == 0
    assert inventory.DEFAULT_PATH == config.REPO_ROOT / "infra" / "ansible" / "inventory.ini"


def test_make_inventory_uses_terraform_output(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "terraform"
    fake.write_text(f"#!/bin/sh\necho \"$@\" >> {tmp_path}/calls.log\ncat {FIXTURE}\n")
    fake.chmod(0o755)
    out = tmp_path / "inventory.ini"
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    result = subprocess.run(["make", "inventory", f"INVENTORY={out}"], cwd=config.REPO_ROOT, env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "calls.log").read_text().split() == ["-chdir=infra/terraform", "output", "-json"]
    assert "node1 ansible_host=198.51.100.21" in out.read_text()
