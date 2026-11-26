"""Execução de comandos no node1 do cluster do E4 (Protocol e implementação por ssh/scp)."""

import subprocess
from pathlib import Path
from typing import Protocol

SSH_OPTIONS = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=20"]


class Remote(Protocol):
    def run(self, command: str, timeout_s: int = 600) -> str: ...

    def fetch(self, remote_path: str, local_path: Path) -> None: ...


class RemoteError(RuntimeError):
    pass


class SshRemote:
    """ssh/scp para o node1 do inventário gerado (`make inventory`), com o usuário ubuntu."""

    def __init__(self, host: str, user: str = "ubuntu"):
        self.host = host
        self.user = user

    @classmethod
    def from_inventory(cls, inventory: Path, node: str = "node1") -> "SshRemote":
        for line in Path(inventory).read_text().splitlines():
            fields = line.split()
            if fields and fields[0] == node:
                attrs = dict(f.split("=", 1) for f in fields[1:] if "=" in f)
                return cls(attrs["ansible_host"])
        raise RemoteError(f"{node} não está em {inventory}")

    def ssh_argv(self, command: str) -> list[str]:
        return ["ssh", *SSH_OPTIONS, f"{self.user}@{self.host}", command]

    def scp_argv(self, remote_path: str, local_path: Path) -> list[str]:
        return ["scp", "-q", *SSH_OPTIONS, f"{self.user}@{self.host}:{remote_path}", str(local_path)]

    def run(self, command: str, timeout_s: int = 600) -> str:
        result = subprocess.run(self.ssh_argv(command), capture_output=True, text=True, timeout=timeout_s)
        if result.returncode != 0:
            raise RemoteError(f"ssh {command!r} saiu com {result.returncode}: {result.stderr.strip()}")
        return result.stdout

    def fetch(self, remote_path: str, local_path: Path) -> None:
        Path(local_path).parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(self.scp_argv(remote_path, local_path), capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            raise RemoteError(f"scp {remote_path} saiu com {result.returncode}: {result.stderr.strip()}")
