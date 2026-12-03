"""Falha passageira de SSH no E4 (sessão 2026-11-26): retry limitado só em leituras, nunca em mudanças."""

import json
import subprocess
from pathlib import Path

import pytest

from crushrepro.e4 import remote as remote_mod
from crushrepro.e4 import run


class Runner:
    def __init__(self, codes):
        self.codes = list(codes)
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        code = self.codes.pop(0)
        err = "ssh: connect to host x port 22: Connection timed out" if code == 255 else "erro"
        return subprocess.CompletedProcess(argv, code, "ok" if code == 0 else "", "" if code == 0 else err)


def _remote(tmp_path, codes):
    sleeps = []
    r = remote_mod.SshRemote("198.51.100.21", runner=Runner(codes), sleep=sleeps.append,
                             log_path=tmp_path / "ssh_retries.log")
    return r, sleeps


def test_read_retries_connection_failure_with_backoff_and_logs(tmp_path):
    r, sleeps = _remote(tmp_path, [255, 255, 0])
    assert r.run("sudo cephadm shell -- ceph osd dump -f json") == "ok"
    assert len(r.runner.calls) == 3 and sleeps == [5, 10]
    log = (tmp_path / "ssh_retries.log").read_text().splitlines()
    assert len(log) == 2 and "Connection timed out" in log[0] and "osd dump" in log[0]


def test_read_gives_up_after_max_attempts(tmp_path):
    r, sleeps = _remote(tmp_path, [255] * 4)
    with pytest.raises(remote_mod.RemoteError):
        r.run("ceph -s")
    assert len(r.runner.calls) == 4 and sleeps == [5, 10, 20]


def test_command_errors_are_not_retried(tmp_path):
    r, sleeps = _remote(tmp_path, [1])
    with pytest.raises(remote_mod.RemoteError):
        r.run("ceph -s")
    assert len(r.runner.calls) == 1 and sleeps == []


@pytest.mark.parametrize("command", ["sudo cephadm shell -- ceph osd crush reweight osd.0 0",
                                     "sudo cephadm shell --mount a:b -- ceph osd setcrushmap -i /mnt/e4/x.bin",
                                     "echo QUJD | base64 -d | sudo tee /var/tmp/e4/x.bin >/dev/null"])
def test_changes_are_never_retried(tmp_path, command):
    r, sleeps = _remote(tmp_path, [255, 0])
    with pytest.raises(remote_mod.RemoteError):
        r.run(command)
    assert len(r.runner.calls) == 1 and sleeps == []


def test_fetch_retries(tmp_path):
    r, sleeps = _remote(tmp_path, [1, 0])
    r.fetch("/var/tmp/e4/osdmap.bin", tmp_path / "osdmap.bin")
    assert len(r.runner.calls) == 2 and r.runner.calls[0][0] == "scp" and sleeps == [5]


def test_remote_failure_marks_action_and_stops(tmp_path):
    class Broken:
        def run(self, command, timeout_s=600):
            raise remote_mod.RemoteError("ssh: connect to host x port 22: Connection timed out")

        def fetch(self, remote_path, local_path):
            raise AssertionError("não deveria chegar aqui")

    with pytest.raises(run.E4ActionError, match="remote_error"):
        run.run_action(Broken(), "remove", 0, 0.0, tmp_path / "remove-1", True, tools=object(), clock=run.SystemClock())
    record = json.loads((tmp_path / "remove-1" / "action.json").read_text())
    assert record["status"] == "remote_error" and "Connection timed out" in record["error"]
    assert Path(tmp_path / "remove-1").is_dir()


def test_permission_denied_is_not_retried(tmp_path):
    """Falha de autenticação (agente sem chave) não é passageira: não repete."""
    calls = []

    def runner(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 255, "", "ubuntu@x: Permission denied (publickey).")

    sleeps = []
    r = remote_mod.SshRemote("198.51.100.21", runner=runner, sleep=sleeps.append, log_path=tmp_path / "l.log")
    with pytest.raises(remote_mod.RemoteError, match="Permission denied"):
        r.run("ceph -s")
    assert len(calls) == 1 and sleeps == []


@pytest.mark.parametrize("stderr", ["ubuntu@x: Permission denied (publickey).",
                                    "scp: /var/tmp/e4/osdmap.bin: No such file or directory"])
def test_fetch_does_not_retry_permanent_failures(tmp_path, stderr):
    """R2-4: o scp segue a regra do 23bab26; autenticação e arquivo ausente não passam sozinhos."""
    calls = []

    def runner(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 255 if "Permission" in stderr else 1, "", stderr)

    sleeps = []
    r = remote_mod.SshRemote("198.51.100.21", runner=runner, sleep=sleeps.append, log_path=tmp_path / "l.log")
    with pytest.raises(remote_mod.RemoteError):
        r.fetch("/var/tmp/e4/osdmap.bin", tmp_path / "osdmap.bin")
    assert len(calls) == 1 and sleeps == []
