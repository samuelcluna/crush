"""Execução das ferramentas do Ceph na imagem pinada.

Toda chamada ao Ceph passa por aqui e vira um ``docker run`` da imagem fixada
pelo digest (AC-1.3). Nenhum binário do Ceph instalado no host é usado.
"""

import os
import shlex
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

from crushrepro.config import CEPH_IMAGE

SETUP_HINT = "Rode `make setup` para instalar as dependências e baixar a imagem pinada do Ceph."
DOCKER_ERROR_EXIT = 125


class CephToolError(RuntimeError):
    """Falha de uma ferramenta do Ceph (ou do próprio Docker)."""

    def __init__(self, message: str, argv: Sequence[str], returncode: int | None = None,
                 stdout: str = "", stderr: str = ""):
        super().__init__(message)
        self.argv = list(argv)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def docker_argv(tool: str, args: Sequence[str], workdir: Path) -> list[str]:
    return [
        "docker", "run", "--rm", "--network", "none",
        "-u", f"{os.getuid()}:{os.getgid()}",
        "-v", f"{Path(workdir).resolve()}:/w", "-w", "/w",
        "--entrypoint", tool,
        CEPH_IMAGE,
        *args,
    ]


def _execute(argv: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(argv, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise CephToolError(f"Docker não encontrado ({exc}). {SETUP_HINT}", argv) from exc
    if result.returncode != 0:
        message = f"{shlex.join(argv)} saiu com código {result.returncode}: {result.stderr.strip()}"
        if result.returncode == DOCKER_ERROR_EXIT:
            message += f" {SETUP_HINT}"
        raise CephToolError(message, argv, result.returncode, result.stdout, result.stderr)
    return result


def run_tool(tool: str, args: Sequence[str], workdir: Path) -> subprocess.CompletedProcess[str]:
    return _execute(docker_argv(tool, args, workdir))


def run_script(commands: Sequence[Sequence[str]], workdir: Path) -> subprocess.CompletedProcess[str]:
    script = " && ".join(shlex.join(command) for command in commands)
    return _execute(docker_argv("bash", ["-c", script], workdir))


def ceph_version() -> str:
    with tempfile.TemporaryDirectory() as workdir:
        return run_tool("ceph", ["--version"], Path(workdir)).stdout.strip()
