"""Inventário do Ansible a partir de ``terraform output -json`` (T25, S-21).

Os nós ficam em ordem de nome (crush-ceph-1, -2, -3 → node1, node2, node3). O node1 é o
nó de administração (bootstrap do cephadm). O arquivo gerado tem IPs e não é versionado.
"""

import json
from pathlib import Path

from crushrepro.config import REPO_ROOT

DEFAULT_PATH = REPO_ROOT / "infra" / "ansible" / "inventory.ini"
N_NODES = 3


def render_inventory(tf_output: dict) -> str:
    nodes = sorted(tf_output["nodes"]["value"], key=lambda n: n["name"])
    if len(nodes) != N_NODES:
        raise ValueError(f"esperados {N_NODES} nós no output do Terraform, recebidos {len(nodes)}")
    lines = ["# Gerado por `make inventory` a partir de `terraform output -json`. Não versionar.", "[ceph]"]
    for i, node in enumerate(nodes, start=1):
        lines.append(f"node{i} ansible_host={node['public_ip']} private_ip={node['private_ip']} vm_name={node['name']}")
    lines += ["", "[admin]", "node1", ""]
    return "\n".join(lines)


def write_inventory(tf_output_path: Path, out_path: Path = DEFAULT_PATH) -> Path:
    tf_output = json.loads(Path(tf_output_path).read_text())
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_inventory(tf_output))
    return out_path
