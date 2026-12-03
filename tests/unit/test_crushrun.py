"""T2: wrapper da imagem pinada do Ceph (AC-1.3)."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from crushrepro import config, crushrun

REPO = Path(__file__).resolve().parents[2]
DIGEST = "sha256:3fc0a79f1c671f0e75be24ba77a4ab32227e5ea080e16dfc0840a1dc6c30bf7e"


class FakeRun:
    def __init__(self, returncode=0, stdout="", stderr="", exc=None):
        self.calls = []
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.exc = exc

    def __call__(self, argv, **kwargs):
        self.calls.append(list(argv))
        if self.exc is not None:
            raise self.exc
        return subprocess.CompletedProcess(argv, self.returncode, self.stdout, self.stderr)


def test_docker_argv_uses_pinned_digest(tmp_path):
    argv = crushrun.docker_argv("crushtool", ["-c", "m.txt", "-o", "m.bin"], tmp_path)
    assert argv[:5] == ["docker", "run", "--rm", "--network", "none"]
    assert config.CEPH_IMAGE in argv
    assert config.CEPH_IMAGE.endswith("@" + DIGEST)
    assert argv[argv.index("-u") + 1] == f"{os.getuid()}:{os.getgid()}"
    assert argv[argv.index("-v") + 1] == f"{tmp_path.resolve()}:/w"
    assert argv[argv.index("-w") + 1] == "/w"
    assert argv[argv.index("--entrypoint") + 1] == "crushtool"
    image_at = argv.index(config.CEPH_IMAGE)
    assert argv[image_at + 1 :] == ["-c", "m.txt", "-o", "m.bin"]


def test_never_resolves_host_ceph_binaries(tmp_path, monkeypatch):
    def sabotaged_which(*args, **kwargs):
        raise AssertionError("shutil.which não pode ser usado")

    monkeypatch.setattr(shutil, "which", sabotaged_which)
    fake = FakeRun(stdout="ok")
    monkeypatch.setattr(subprocess, "run", fake)
    crushrun.run_tool("crushtool", ["--help"], tmp_path)
    crushrun.run_tool("osdmaptool", ["--help"], tmp_path)
    assert len(fake.calls) == 2
    assert all(call[0] == "docker" for call in fake.calls)


def test_nonzero_exit_raises_ceph_tool_error(tmp_path, monkeypatch):
    fake = FakeRun(returncode=1, stdout="parcial", stderr="erro de compilação")
    monkeypatch.setattr(subprocess, "run", fake)
    with pytest.raises(crushrun.CephToolError) as info:
        crushrun.run_tool("crushtool", ["-c", "ruim.txt"], tmp_path)
    err = info.value
    assert err.argv == fake.calls[0]
    assert err.returncode == 1
    assert err.stdout == "parcial"
    assert err.stderr == "erro de compilação"


def test_missing_docker_raises_with_make_setup_hint(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", FakeRun(exc=FileNotFoundError("docker")))
    with pytest.raises(crushrun.CephToolError, match="make setup"):
        crushrun.run_tool("crushtool", ["--help"], tmp_path)


def test_docker_error_exit_125_mentions_make_setup(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", FakeRun(returncode=125, stderr="No such image"))
    with pytest.raises(crushrun.CephToolError, match="make setup"):
        crushrun.run_tool("crushtool", ["--help"], tmp_path)


def test_run_script_executes_commands_in_one_container(tmp_path, monkeypatch):
    fake = FakeRun(stdout="saida")
    monkeypatch.setattr(subprocess, "run", fake)
    result = crushrun.run_script(
        [["crushtool", "-c", "a map.txt", "-o", "m.bin"], ["crushtool", "-i", "m.bin", "--test"]],
        tmp_path,
    )
    assert result.stdout == "saida"
    assert len(fake.calls) == 1
    argv = fake.calls[0]
    assert argv[:5] == ["docker", "run", "--rm", "--network", "none"]
    assert argv[argv.index("--entrypoint") + 1] == "bash"
    image_at = argv.index(config.CEPH_IMAGE)
    assert argv[image_at + 1] == "-c"
    assert argv[image_at + 2] == "crushtool -c 'a map.txt' -o m.bin && crushtool -i m.bin --test"


def test_makefile_setup_pins_same_image():
    makefile = (REPO / "Makefile").read_text()
    match = re.search(r"^CEPH_IMAGE\s*:?=\s*(\S+)\s*$", makefile, re.M)
    assert match, "CEPH_IMAGE não definido no Makefile"
    assert match.group(1) == config.CEPH_IMAGE
    dry = subprocess.run(["make", "-n", "setup"], cwd=REPO, capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    assert "uv sync --frozen" in dry.stdout
    assert f"docker pull {config.CEPH_IMAGE}" in dry.stdout
    assert "ceph_version" in dry.stdout


def test_makefile_test_targets():
    for target, expected in [("test", 'uv run pytest -m "not docker and not infra"'),
                             ("test-docker", "uv run pytest -m docker"),
                             ("test-infra", "uv run pytest -m infra")]:
        dry = subprocess.run(["make", "-n", target], cwd=REPO, capture_output=True, text=True)
        assert dry.returncode == 0, dry.stderr
        assert expected in dry.stdout


def test_makefile_e2_runs_three_experiments_and_plots():
    dry = subprocess.run(["make", "-n", "e2", "PARAMS_DIR=p", "RESULTS_DIR=r"], cwd=REPO, capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    for exp in ("e2a", "e2b", "e2c"):
        assert f"run {exp} --params p/{exp}.yaml --out r/{exp}" in dry.stdout
        assert f"plot {exp} --results r/{exp}" in dry.stdout


def test_makefile_harness_target_builds_in_pinned_image():
    dry = subprocess.run(["make", "-n", "harness"], cwd=REPO, capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    assert "uv run python -m crushrepro harness" in dry.stdout


def test_makefile_e3_and_reproduce_targets():
    dry = subprocess.run(["make", "-n", "e3", "PARAMS_DIR=p", "RESULTS_DIR=r"], cwd=REPO, capture_output=True,
                         text=True)
    assert dry.returncode == 0, dry.stderr
    assert dry.stdout.index("crushrepro harness") < dry.stdout.index("run e3a --params p/e3a.yaml --out r/e3a")
    assert "run e3b --params p/e3b.yaml --out r/e3b" in dry.stdout and "plot e3b --results r/e3b" in dry.stdout
    dry = subprocess.run(["make", "-n", "reproduce", "PARAMS_DIR=p", "RESULTS_DIR=r"], cwd=REPO,
                         capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    order = [dry.stdout.index(s) for s in ("uv sync --frozen", "run e1 ", "run e2a ", "run e2c ", "run e3a ",
                                           "run e3b ")]
    assert order == sorted(order)
