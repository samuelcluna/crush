"""Execução de comandos no node1 do cluster do E4 (Protocol e implementação por ssh/scp).

Falhas passageiras de conexão (ssh sai com 255, como o "Connection timed out" da sessão
2026-11-26) são repetidas com backoff, só em comandos de leitura e no scp. Comandos que mudam
o cluster nunca são repetidos: a falha sobe, e o estado real é conferido antes de qualquer reenvio.
"""

import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol

SSH_OPTIONS = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=20"]
SSH_CONNECTION_ERROR = 255
MUTATING_MARKERS = ("crush reweight", "setcrushmap", "base64 -d")
ATTEMPTS = 4
BACKOFF_S = 5


class Remote(Protocol):
    def run(self, command: str, timeout_s: int = 600) -> str: ...

    def fetch(self, remote_path: str, local_path: Path) -> None: ...


class RemoteError(RuntimeError):
    pass


def _transient_ssh_failure(result) -> bool:
    """Saída 255 é erro de conexão do ssh; "Permission denied" é autenticação e não passa sozinho."""
    return result.returncode == SSH_CONNECTION_ERROR and "Permission denied" not in result.stderr


PERMANENT_SCP_ERRORS = ("Permission denied", "No such file or directory")


def _transient_scp_failure(result) -> bool:
    """O scp sai com 1 também em falha de conexão; autenticação e arquivo ausente não passam sozinhos."""
    return not any(marker in result.stderr for marker in PERMANENT_SCP_ERRORS)


def is_mutating(command: str) -> bool:
    return any(marker in command for marker in MUTATING_MARKERS)


class SshRemote:
    """ssh/scp para o node1 do inventário gerado (`make inventory`), com o usuário ubuntu."""

    def __init__(self, host: str, user: str = "ubuntu", *, attempts: int = ATTEMPTS, backoff_s: float = BACKOFF_S,
                 runner: Callable = subprocess.run, sleep: Callable[[float], None] = time.sleep,
                 log_path: Path | None = None):
        self.host = host
        self.user = user
        self.attempts = attempts
        self.backoff_s = backoff_s
        self.runner = runner
        self.sleep = sleep
        self.log_path = Path(log_path) if log_path else None

    @classmethod
    def from_inventory(cls, inventory: Path, node: str = "node1", **kwargs) -> "SshRemote":
        for line in Path(inventory).read_text().splitlines():
            fields = line.split()
            if fields and fields[0] == node:
                attrs = dict(f.split("=", 1) for f in fields[1:] if "=" in f)
                return cls(attrs["ansible_host"], **kwargs)
        raise RemoteError(f"{node} não está em {inventory}")

    def ssh_argv(self, command: str) -> list[str]:
        return ["ssh", *SSH_OPTIONS, f"{self.user}@{self.host}", command]

    def scp_argv(self, remote_path: str, local_path: Path) -> list[str]:
        return ["scp", "-q", *SSH_OPTIONS, f"{self.user}@{self.host}:{remote_path}", str(local_path)]

    def _log(self, attempt: int, what: str, stderr: str) -> None:
        if self.log_path is None:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.log_path.open("a") as f:
            f.write(f"{stamp}\ttentativa {attempt}\t{what}\t{stderr.strip()}\n")

    def _with_retry(self, argv: list[str], what: str, timeout_s: int, retryable) -> subprocess.CompletedProcess:
        for attempt in range(1, self.attempts + 1):
            result = self.runner(argv, capture_output=True, text=True, timeout=timeout_s)
            if result.returncode == 0 or not retryable(result) or attempt == self.attempts:
                return result
            self._log(attempt, what, result.stderr)
            self.sleep(self.backoff_s * 2 ** (attempt - 1))
        return result

    def run(self, command: str, timeout_s: int = 600) -> str:
        if is_mutating(command):
            result = self.runner(self.ssh_argv(command), capture_output=True, text=True, timeout=timeout_s)
        else:
            result = self._with_retry(self.ssh_argv(command), command, timeout_s, _transient_ssh_failure)
        if result.returncode != 0:
            raise RemoteError(f"ssh {command!r} saiu com {result.returncode}: {result.stderr.strip()}")
        return result.stdout

    def fetch(self, remote_path: str, local_path: Path) -> None:
        Path(local_path).parent.mkdir(parents=True, exist_ok=True)
        result = self._with_retry(self.scp_argv(remote_path, local_path), f"scp {remote_path}", 600,
                                  _transient_scp_failure)
        if result.returncode != 0:
            raise RemoteError(f"scp {remote_path} saiu com {result.returncode}: {result.stderr.strip()}")
