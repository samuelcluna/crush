"""T32: ferramentas offline do E4(c), troca de alg dos buckets host e plano do reweight (AC-10.1, FR-10)."""

from pathlib import Path

import pytest

from crushrepro.e4 import run, strawswitch

E4 = Path(__file__).resolve().parents[1] / "fixtures" / "e4"
CRUSH = (E4 / "crushmap.txt").read_text()
W_VOL = 0.0194854736328125


def test_switch_host_buckets_to_straw_only_changes_host_alg():
    assert strawswitch.bucket_algs(CRUSH) == {"h1": "straw2", "h2": "straw2", "h3": "straw2", "default": "straw2"}
    switched = strawswitch.set_host_alg(CRUSH, "straw")
    assert strawswitch.bucket_algs(switched) == {"h1": "straw", "h2": "straw", "h3": "straw", "default": "straw2"}
    changed = [(a, b) for a, b in zip(CRUSH.splitlines(), switched.splitlines()) if a != b]
    assert len(CRUSH.splitlines()) == len(switched.splitlines())
    assert changed == [("\talg straw2", "\talg straw")] * 3


def test_switch_back_to_straw2():
    back = strawswitch.set_host_alg(strawswitch.set_host_alg(CRUSH, "straw"), "straw2")
    assert back == CRUSH


def test_switch_rejects_unknown_alg():
    with pytest.raises(ValueError):
        strawswitch.set_host_alg(CRUSH, "tree")


def test_e4c_plan_reweight_osd2_half_and_restore():
    plan = strawswitch.e4c_plan(W_VOL)
    assert [(s.kind, s.name) for s in plan] == [
        ("switch", "switch-straw-1"), ("reweight", "reweight-straw-1"), ("reweight", "restore-osd2-straw-1"),
        ("switch", "switch-straw2-1"), ("reweight", "reweight-straw2-1"), ("reweight", "restore-osd2-straw2-1")]
    reweights = [s for s in plan if s.kind == "reweight"]
    assert [(s.action, s.osd, s.weight, s.measure) for s in reweights] == [
        ("reweight-straw", 2, W_VOL * 0.5, True), ("restore", 2, W_VOL, False),
        ("reweight-straw2", 2, W_VOL * 0.5, True), ("restore", 2, W_VOL, False)]
    assert [s.alg for s in plan if s.kind == "switch"] == ["straw", "straw2"]


def test_run_e4c_follows_plan(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(run, "run_crush_switch",
                        lambda remote, alg, d, **kw: calls.append(("switch", alg, Path(d).name)) or {"status": "ok"})
    monkeypatch.setattr(run, "run_action",
                        lambda remote, action, osd, w, d, measure, **kw:
                        calls.append((action, osd, w, Path(d).name, measure)) or {"status": "ok"})

    class R:
        def run(self, command, timeout_s=600):
            assert "osd df -f json" in command
            return (E4 / "add" / "osd_df_after.json").read_text()

    results = run.run_e4c(R(), tmp_path, tools=None, clock=None)
    assert len(results) == 6
    assert calls == [("switch", "straw", "switch-straw-1"), ("reweight-straw", 2, W_VOL * 0.5, "reweight-straw-1", True),
                     ("restore", 2, W_VOL, "restore-osd2-straw-1", False), ("switch", "straw2", "switch-straw2-1"),
                     ("reweight-straw2", 2, W_VOL * 0.5, "reweight-straw2-1", True),
                     ("restore", 2, W_VOL, "restore-osd2-straw2-1", False)]


def test_upload_uses_base64_inside_command(tmp_path):
    from crushrepro.e4 import collect

    class R:
        def __init__(self):
            self.commands = []

        def run(self, command, timeout_s=600):
            self.commands.append(command)
            return ""

    local = tmp_path / "crush_straw.bin"
    local.write_bytes(b"\x00\x01binario")
    r = R()
    collect.upload_binary(r, local)
    [cmd] = r.commands
    assert "base64 -d" in cmd and f"{collect.REMOTE_DIR}/crush_straw.bin" in cmd
    assert "AAFiaW5hcmlv" in cmd                      # base64 de b"\x00\x01binario"


def test_makefile_e4c_target():
    import subprocess

    from crushrepro import config

    dry = subprocess.run(["make", "-n", "e4c", "SESSION=s1"], cwd=config.REPO_ROOT, capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    assert "e4 e4c --session s1" in dry.stdout
