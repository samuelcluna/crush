"""Higiene do histórico do git e de paper/ (T34; AC-8.4, AC-14.1, AC-13.6)."""

import re
import subprocess
from pathlib import Path, PurePosixPath

API_KEY_LITERAL = re.compile(r"""api_key\s*=\s*["'][^"'\s]+["']""")
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
FORBIDDEN_NAMES = ("rascunho_spec.md", "_tcc__Samuel__PFPr.zip", "source.tex")


def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True,
                          errors="replace").stdout


def _all_paths(repo):
    """Todo path que já apareceu em algum commit de qualquer ref."""
    out = _git(repo, "log", "--all", "--name-only", "--pretty=format:")
    return sorted({line for line in out.splitlines() if line})


def _is_secret_file(path):
    name = PurePosixPath(path).name
    return (name.endswith(".tfstate") or ".tfstate." in name or name.endswith(".tfvars"))


def secret_findings(repo):
    """Achados de segredo em `git log -p --all`: api_key literal, chave privada, *.tfstate e *.tfvars."""
    findings = []
    patch = _git(repo, "log", "-p", "--all", "--pretty=format:commit %H")
    for line in patch.splitlines():
        if API_KEY_LITERAL.search(line):
            findings.append(f"api_key literal: {line.strip()[:80]}")
        if PRIVATE_KEY.search(line):
            findings.append(f"chave privada: {line.strip()[:80]}")
    findings += [f"arquivo proibido: {p}" for p in _all_paths(repo) if _is_secret_file(p)]
    return findings


def forbidden_material(repo):
    """Paths de rascunho ou do material do TCC que já estiveram em algum commit."""
    return [p for p in _all_paths(repo) if PurePosixPath(p).name in FORBIDDEN_NAMES]


def paper_violations(paper_dir):
    """Entradas de paper/ que não são PDF (a pasta pode não existir)."""
    paper_dir = Path(paper_dir)
    if not paper_dir.is_dir():
        return []
    return sorted(e.name for e in paper_dir.iterdir() if not (e.is_file() and e.suffix.lower() == ".pdf"))
