"""T34: higiene do histórico do git e de paper/ (AC-8.4, AC-14.1, AC-13.6)."""

import subprocess
from pathlib import Path

from crushrepro import config, hygiene

# padrões montados por partes, para este arquivo não plantar um falso positivo no histórico
PRIVATE_KEY = "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nabc\n-----END " + "OPENSSH PRIVATE KEY-----\n"
API_KEY_LINE = "api" + "_key = " + '"chave-plantada-123"\n'


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _repo(tmp_path, files):
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "ok.txt").write_text("nada\n")
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    return repo


def test_detector_finds_planted_secrets(tmp_path):
    repo = _repo(tmp_path, {"k.txt": PRIVATE_KEY, "main.tf": API_KEY_LINE, "infra/terraform.tfstate": "{}",
                            "x.tfvars": "a = 1\n", "ok.tfvars.example": "a = 1\n"})
    findings = hygiene.secret_findings(repo)
    kinds = sorted({f.split(":")[0] for f in findings})
    assert kinds == ["api_key literal", "arquivo proibido", "chave privada"]
    assert any("terraform.tfstate" in f for f in findings) and any("x.tfvars" in f for f in findings)
    assert not any("ok.tfvars.example" in f for f in findings)
    assert hygiene.secret_findings(_repo(tmp_path / "limpo", {"main.tf": "api_key = var.api_key\n"})) == []


def test_detector_finds_draft_and_tcc_files(tmp_path):
    repo = _repo(tmp_path, {"docs/rascunho_spec.md": "x", "_tcc__Samuel__PFPr.zip": "x", "tcc/source.tex": "x"})
    assert sorted(hygiene.forbidden_material(repo)) == ["_tcc__Samuel__PFPr.zip", "docs/rascunho_spec.md",
                                                        "tcc/source.tex"]


def test_no_secrets_in_git_history():
    assert hygiene.secret_findings(config.REPO_ROOT) == []


def test_history_has_no_draft_or_tcc_files():
    assert hygiene.forbidden_material(config.REPO_ROOT) == []


def test_paper_dir_only_pdf(tmp_path):
    assert hygiene.paper_violations(config.REPO_ROOT / "paper") == []      # paper/ pode nem existir antes da entrega
    paper = tmp_path / "paper"
    paper.mkdir()
    (paper / "artigo.pdf").write_bytes(b"%PDF-1.7")
    assert hygiene.paper_violations(paper) == []
    (paper / "main.tex").write_text("x")
    (paper / "fig").mkdir()
    assert hygiene.paper_violations(paper) == ["fig", "main.tex"]


def test_makefile_check_secrets_target():
    dry = subprocess.run(["make", "-n", "check-secrets"], cwd=config.REPO_ROOT, capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    assert "tests/unit/test_history_hygiene.py" in dry.stdout
    assert Path(config.REPO_ROOT / "Makefile").read_text().count("check-secrets") >= 2
