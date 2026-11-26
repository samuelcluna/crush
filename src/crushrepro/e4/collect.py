"""Captura de estado do cluster do E4 (comandos `ceph` pelo cephadm shell no node1)."""

import base64
import json
from pathlib import Path

from crushrepro.config import CEPH_IMAGE
from crushrepro.e4.remote import Remote

CEPH_SHELL = f"sudo cephadm --image {CEPH_IMAGE} shell"
CEPH = f"{CEPH_SHELL} -- ceph"
REMOTE_DIR = "/var/tmp/e4"


def ceph(args: str) -> str:
    return f"{CEPH} {args}"


def ceph_json(remote: Remote, args: str) -> dict:
    return json.loads(remote.run(ceph(f"{args} -f json")))


def fetch_binary(remote: Remote, args: str, local_path: Path) -> None:
    """`ceph <args> -o <arquivo>` dentro do shell, com o diretório do host montado, e scp de volta."""
    name = Path(local_path).name
    remote.run(f"sudo mkdir -p {REMOTE_DIR} && {CEPH_SHELL} --mount {REMOTE_DIR}:/mnt/e4 -- "
               f"ceph {args} -o /mnt/e4/{name} && sudo chmod -R a+rX {REMOTE_DIR}")
    remote.fetch(f"{REMOTE_DIR}/{name}", local_path)


def pool_info(remote: Remote, pool_name: str) -> tuple[int, int]:
    for pool in ceph_json(remote, "osd pool ls detail"):
        if pool["pool_name"] == pool_name:
            return pool["pool_id"], pool["pg_num"]
    raise ValueError(f"pool {pool_name!r} não existe")


def crush_weight(osd_df: dict, osd_id: int) -> float:
    return next(node["crush_weight"] for node in osd_df["nodes"] if node["id"] == osd_id)


def capture_state(remote: Remote, action_dir: Path, suffix: str) -> dict:
    """pgs_brief, osd df, status e osd tree, gravados como <nome>_<suffix>.<ext>."""
    action_dir = Path(action_dir)
    raw = {
        "pgs": remote.run(ceph("pg dump pgs_brief -f json")),
        "osd_df": remote.run(ceph("osd df -f json")),
        "status": remote.run(ceph("-s -f json")),
    }
    for name, text in raw.items():
        (action_dir / f"{name}_{suffix}.json").write_text(text)
    (action_dir / f"osd_tree_{suffix}.txt").write_text(remote.run(ceph("osd tree")))
    return {name: json.loads(text) for name, text in raw.items()}


def upload_binary(remote: Remote, local_path: Path) -> str:
    """Envia um arquivo pequeno (KB) para REMOTE_DIR em base64, dentro do próprio comando."""
    local_path = Path(local_path)
    encoded = base64.b64encode(local_path.read_bytes()).decode()
    target = f"{REMOTE_DIR}/{local_path.name}"
    remote.run(f"sudo mkdir -p {REMOTE_DIR} && echo {encoded} | base64 -d | sudo tee {target} >/dev/null")
    return target
