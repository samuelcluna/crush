"""meta.json de cada execução (FR-11, AC-11.1).

Os CSVs não têm timestamp (AC-12.2); horário, commit, versão do Ceph, tunables e
hardware ficam aqui.
"""

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from crushrepro import crushrun
from crushrepro.config import CEPH_IMAGE, REPO_ROOT

REQUIRED_FIELDS: tuple[str, ...] = (
    "experiment", "created_utc", "git_commit", "git_dirty", "ceph_image", "ceph_version",
    "tunables", "n_entries", "replicas", "x_min", "x_max", "seed", "params_file",
    "params_sha256", "hardware", "extra",
)
HARDWARE_FIELDS: tuple[str, ...] = ("cpu_model", "cpu_count", "ram_gb", "os", "kernel", "docker_version")


def _git(*args: str, repo: Path = REPO_ROOT) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True,
                          check=True).stdout.strip()


def git_dirty(repo: Path = REPO_ROOT) -> bool:
    """Árvore com alteração em relação ao commit, desconsiderando ``results/`` (saídas; S-56)."""
    return bool(_git("status", "--porcelain", "--", ".", ":(exclude)results", repo=repo))


def _docker_version() -> str:
    return subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                          capture_output=True, text=True, check=True).stdout.strip()


def _os_pretty_name(os_release: Path) -> str:
    for line in os_release.read_text().splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    raise ValueError(f"PRETTY_NAME ausente em {os_release}")


def hardware_info(proc_dir: Path = Path("/proc"), os_release: Path = Path("/etc/os-release"),
                  docker_version: str | None = None) -> dict:
    cpuinfo = (proc_dir / "cpuinfo").read_text().splitlines()
    models = [line.split(":", 1)[1].strip() for line in cpuinfo if line.startswith("model name")]
    cpu_count = sum(1 for line in cpuinfo if line.startswith("processor"))
    mem_kb = next(int(line.split()[1]) for line in (proc_dir / "meminfo").read_text().splitlines()
                  if line.startswith("MemTotal:"))
    return {
        "cpu_model": models[0] if models else "desconhecido",
        "cpu_count": cpu_count,
        "ram_gb": round(mem_kb / 1024**2, 1),
        "os": _os_pretty_name(os_release),
        "kernel": (proc_dir / "sys" / "kernel" / "osrelease").read_text().strip(),
        "docker_version": docker_version if docker_version is not None else _docker_version(),
    }


def _params_file_label(params_path: Path) -> str:
    resolved = Path(params_path).resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT))
    except ValueError:
        return str(resolved)


def build_meta(experiment: str, params: dict, params_path: Path, tunables: dict,
               extra: dict | None = None, *, ceph_version: str | None = None,
               hardware: dict | None = None) -> dict:
    """Monta o meta.json. ``ceph_version`` e ``hardware`` são consultados se não vierem prontos."""
    n_entries = params["n_entries"]
    x_min = params["x_min"]
    return {
        "experiment": experiment,
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": git_dirty(),
        "ceph_image": CEPH_IMAGE,
        "ceph_version": ceph_version if ceph_version is not None else crushrun.ceph_version(),
        "tunables": tunables,
        "n_entries": n_entries,
        "replicas": params["replicas"],
        "x_min": x_min,
        "x_max": x_min + n_entries - 1,
        "seed": params.get("seed"),
        "params_file": _params_file_label(params_path),
        "params_sha256": hashlib.sha256(Path(params_path).read_bytes()).hexdigest(),
        "hardware": hardware if hardware is not None else hardware_info(),
        "extra": extra or {},
    }


def write_meta(path: Path, meta: dict) -> None:
    missing = [f for f in REQUIRED_FIELDS if f not in meta]
    missing += [f"hardware.{f}" for f in HARDWARE_FIELDS if f not in meta.get("hardware", {})]
    if missing:
        raise ValueError(f"meta.json incompleto, faltam: {', '.join(missing)}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)
