"""T8: conteúdo do README (AC-12.3 parcial)."""

import re

from crushrepro import config

README = config.REPO_ROOT / "README.md"


def _section(text: str, heading_pattern: str) -> str:
    match = re.search(rf"^##+ .*{heading_pattern}.*$", text, re.M | re.I)
    assert match, f"seção {heading_pattern!r} ausente"
    rest = text[match.end():]
    nxt = re.search(r"^## ", rest, re.M)
    return rest[: nxt.start()] if nxt else rest


def test_readme_has_prerequisites_and_e1_section():
    text = README.read_text()
    prereq = _section(text, "Pré-requisitos")
    for tool in ("Docker", "GNU Make", "git", "uv"):
        assert tool in prereq, tool
    e1 = _section(text, "E1")
    assert "make e1" in e1
    assert "make setup" in text
    for output in ("e1_summary.csv", "e1_by_weight.csv", "meta.json", ".png"):
        assert output in e1, output


def test_readme_has_e2_section():
    text = README.read_text()
    e2 = _section(text, "E2")
    assert "make e2" in e2
    for output in ("e2a.csv", "e2b.csv", "e2c.csv", "e2c_diff.csv", "fig_e2a_fig5.png", "fig_e2b_fig6.png",
                   "fig_e2c.png", "movement factor"):
        assert output in e2, output
    for detail in ("RUSH_T", "dois níveis", "60", "uniform", "straw_calc_version", "20061111"):
        assert detail in e2, detail


def test_readme_describes_overhead_method():
    e3 = _section(README.read_text(), "E3")
    assert "make e3" in e3 and "make harness" in e3
    for phrase in ("dentro do harness", "container", "processo", "CLOCK_MONOTONIC", "aquecimento"):
        assert phrase in e3, phrase
    for output in ("e3a.csv", "e3a_reps.csv", "e3b.csv", "fig_e3a_fig7.png", "fig_e3b_fig8.png"):
        assert output in e3, output


def test_readme_has_single_reproduce_command():
    text = README.read_text()
    assert "make reproduce" in _section(text, "Reprodução")


def test_readme_covers_e4_commands_env_vars_and_destroy_warning():
    e4 = _section(README.read_text(), "E4")
    for needle in ("TF_VAR_api_key", "TF_VAR_admin_cidr", "TF_VAR_ssh_public_key_path", "Terraform", "ssh-add",
                   "br-se1"):
        assert needle in e4, needle
    for target in ("make infra-catalog", "make infra-up CONFIRM=yes", "make inventory", "make ceph-install",
                   "make e4 SESSION=", "make e4-analyze SESSION=", "make infra-down CONFIRM=yes", "make infra-check"):
        assert target in e4, target
    assert "ao fim de cada sessão" in e4 and "destru" in e4
    assert "R$" in e4                      # estimativa de custo por hora (NFR-2)


def test_readme_describes_e2a_position_subexperiment():
    e2 = _section(README.read_text(), "E2")
    for needle in ("make e2a-pos", "e2a_pos.csv", "cauda", "cab0-0", "cab8-8"):
        assert needle in e2, needle


def test_readme_covers_e4c_health_tolerance_and_poll_resolution():
    """R2-1 e R2-3: E4(c), aviso tolerado (S-71) e resolução efetiva do tempo."""
    e4 = _section(README.read_text(), "E4")
    for needle in ("make e4c SESSION=", "fig_e4c.png", "BLUESTORE_SLOW_OP_ALERT", "S-71", "14 a 16 s"):
        assert needle in e4, needle
    assert "a cada 5 s" not in e4


def test_readme_documents_br_se1_staged_apply_import_and_destroy():
    """Q1 (b): nota do 400 intermitente com os comandos do runbook (S-70, S-72); o Makefile não muda (S-73)."""
    e4 = _section(README.read_text(), "E4")
    for needle in ("400", "S-70", "S-72", "-parallelism=1 -target=", "terraform -chdir=infra/terraform import",
                   "destroy -input=false -parallelism=1 -refresh=false"):
        assert needle in e4, needle


def test_readme_documents_e4_code_provenance():
    """R2-5: o ciclo rodou em acfad77; o meta.json aponta para 15e3adb, com o mesmo código fora de results/."""
    e4 = _section(README.read_text(), "E4")
    assert "acfad77" in e4 and "15e3adb" in e4


def test_readme_reproduce_mentions_manifest():
    text = README.read_text()
    assert "make manifest" in text and "figures_manifest.csv" in text
