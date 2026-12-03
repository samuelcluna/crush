"""T30: alvos de infra do Makefile com um `terraform` falso no PATH (AC-8.1, AC-8.3). Nada acessa a nuvem."""

import os
import subprocess

import pytest

from crushrepro import config

FAKE = """#!/bin/sh
echo "$@" >> "$FAKE_TF_LOG"
case "$*" in
  *"state list"*) cat "$FAKE_TF_STATE" 2>/dev/null ;;
esac
exit 0
"""


def _make(tmp_path, target, env_extra=None, args=(), state_lines=None):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    fake = bin_dir / "terraform"
    fake.write_text(FAKE)
    fake.chmod(0o755)
    log = tmp_path / "calls.log"
    state = tmp_path / "state.txt"
    if state_lines is not None:
        state.write_text("".join(f"{line}\n" for line in state_lines))
    env = {k: v for k, v in os.environ.items() if not k.startswith("TF_VAR_")}
    env.update({"PATH": f"{bin_dir}:{env['PATH']}", "FAKE_TF_LOG": str(log), "FAKE_TF_STATE": str(state),
                **(env_extra or {})})
    result = subprocess.run(["make", target, *args], cwd=config.REPO_ROOT, env=env, capture_output=True, text=True)
    calls = log.read_text().splitlines() if log.exists() else []
    return result, calls


KEY = {"TF_VAR_api_key": "chave-falsa-de-teste"}


def test_infra_up_refuses_without_confirm(tmp_path):
    result, calls = _make(tmp_path, "infra-up", KEY)
    assert result.returncode != 0 and "CONFIRM=yes" in result.stdout + result.stderr
    assert calls == []
    result, calls = _make(tmp_path, "infra-up", KEY, ["CONFIRM=sim"])
    assert result.returncode != 0 and calls == []


def test_infra_up_refuses_without_api_key_env(tmp_path):
    result, calls = _make(tmp_path, "infra-up", {}, ["CONFIRM=yes"])
    assert result.returncode != 0 and "TF_VAR_api_key" in result.stdout + result.stderr
    assert calls == []


def test_infra_up_with_confirm_runs_init_apply_and_shows_ips(tmp_path):
    result, calls = _make(tmp_path, "infra-up", KEY, ["CONFIRM=yes"])
    assert result.returncode == 0, result.stderr
    assert [c.split()[1] for c in calls] == ["init", "apply", "output"]
    assert all(c.startswith("-chdir=infra/terraform ") for c in calls)
    assert "nodes" in calls[-1]
    assert "chave-falsa-de-teste" not in result.stdout + result.stderr


def test_infra_down_refuses_without_confirm(tmp_path):
    result, calls = _make(tmp_path, "infra-down", KEY)
    assert result.returncode != 0 and "CONFIRM=yes" in result.stdout + result.stderr
    assert calls == []
    result, calls = _make(tmp_path, "infra-down", KEY, ["CONFIRM=yes"])
    assert result.returncode == 0 and [c.split()[1] for c in calls] == ["destroy"]


def test_infra_check_fails_when_state_not_empty(tmp_path):
    (tmp_path / "cheio").mkdir()
    (tmp_path / "vazio").mkdir()
    result, _ = _make(tmp_path / "cheio", "infra-check", state_lines=["mgc_virtual_machine_instances.node[0]"])
    assert result.returncode != 0 and "mgc_virtual_machine_instances.node[0]" in result.stdout
    result, calls = _make(tmp_path / "vazio", "infra-check", state_lines=[])
    assert result.returncode == 0 and [c.split()[1:3] for c in calls] == [["state", "list"]]


@pytest.mark.parametrize("target,needle", [
    ("ceph-install", "ansible-playbook -i inventory.ini site.yml"),
    ("e4", "e4 cycle --session s1 --reps 3"),
    ("e4-analyze", "e4 analyze --session s1"),
])
def test_e4_targets(target, needle):
    dry = subprocess.run(["make", "-n", target, "SESSION=s1"], cwd=config.REPO_ROOT, capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    assert needle in dry.stdout
    if target == "ceph-install":
        assert "--group infra" in dry.stdout


def test_e4_reps_overridable_and_session_required():
    dry = subprocess.run(["make", "-n", "e4", "SESSION=s1", "REPS=1"], cwd=config.REPO_ROOT, capture_output=True,
                         text=True)
    assert "--reps 1" in dry.stdout
    real = subprocess.run(["make", "e4"], cwd=config.REPO_ROOT, capture_output=True, text=True)
    assert real.returncode != 0 and "SESSION" in real.stdout + real.stderr
