"""T5: metadados de execução (AC-11.1)."""

import hashlib
import json
from pathlib import Path

import pytest

from crushrepro import config, meta

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
HARDWARE = {"cpu_model": "cpu", "cpu_count": 4, "ram_gb": 15.5, "os": "Ubuntu", "kernel": "6.8",
            "docker_version": "29.10.0"}
TUNABLES = {"profile": "jewel", "choose_total_tries": 50, "straw_calc_version": 1}
PARAMS = {"experiment": "e1", "n_entries": 1000, "replicas": 3, "x_min": 0}


def _params_file(tmp_path: Path) -> Path:
    path = tmp_path / "e1.yaml"
    path.write_text("experiment: e1\nn_entries: 1000\n")
    return path


def _build(tmp_path, **kwargs):
    return meta.build_meta("e1", PARAMS, _params_file(tmp_path), TUNABLES,
                           ceph_version="ceph version X", hardware=HARDWARE, **kwargs)


def test_meta_has_all_required_fields(tmp_path):
    m = _build(tmp_path, extra={"k": 1})
    assert set(m) == set(meta.REQUIRED_FIELDS)
    assert m["experiment"] == "e1"
    assert m["ceph_image"] == config.CEPH_IMAGE
    assert m["ceph_version"] == "ceph version X"
    assert m["tunables"] == TUNABLES
    assert (m["n_entries"], m["replicas"], m["x_min"], m["x_max"]) == (1000, 3, 0, 999)
    assert m["seed"] is None
    assert m["extra"] == {"k": 1}
    assert m["hardware"] == HARDWARE
    assert len(m["git_commit"]) == 40 and isinstance(m["git_dirty"], bool)
    assert m["created_utc"].endswith("Z")


def test_seed_taken_from_params(tmp_path):
    m = meta.build_meta("e2a", {**PARAMS, "seed": 20061111}, _params_file(tmp_path), TUNABLES,
                        ceph_version="v", hardware=HARDWARE)
    assert m["seed"] == 20061111


def test_params_file_relative_to_repo():
    path = config.REPO_ROOT / "pyproject.toml"
    m = meta.build_meta("e1", PARAMS, path, TUNABLES, ceph_version="v", hardware=HARDWARE)
    assert m["params_file"] == "pyproject.toml"


def test_write_meta_round_trip(tmp_path):
    m = _build(tmp_path)
    out = tmp_path / "out" / "meta.json"
    meta.write_meta(out, m)
    assert json.loads(out.read_text()) == m


@pytest.mark.parametrize("field", ["tunables", "ceph_version", "hardware", "seed"])
def test_write_meta_rejects_missing_field(tmp_path, field):
    m = _build(tmp_path)
    del m[field]
    out = tmp_path / "meta.json"
    with pytest.raises(ValueError, match=field):
        meta.write_meta(out, m)
    assert not out.exists()


def test_write_meta_rejects_missing_hardware_field(tmp_path):
    m = _build(tmp_path)
    del m["hardware"]["ram_gb"]
    with pytest.raises(ValueError, match="ram_gb"):
        meta.write_meta(tmp_path / "meta.json", m)


def test_params_sha256_recorded(tmp_path):
    m = _build(tmp_path)
    expected = hashlib.sha256((tmp_path / "e1.yaml").read_bytes()).hexdigest()
    assert m["params_sha256"] == expected


def test_hardware_fields_from_proc():
    hw = meta.hardware_info(proc_dir=FIXTURES / "proc", os_release=FIXTURES / "os-release",
                            docker_version="29.10.0")
    assert hw == {
        "cpu_model": "Intel(R) Core(TM) i7-1265U",
        "cpu_count": 3,
        "ram_gb": 15.5,
        "os": "Ubuntu 24.04.1 LTS",
        "kernel": "6.8.0-48-generic",
        "docker_version": "29.10.0",
    }


def _git(repo, *args):
    import subprocess
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def test_git_dirty_ignores_results_dir(tmp_path):
    repo = tmp_path / "repo"
    (repo / "results" / "e1").mkdir(parents=True)
    (repo / "src.py").write_text("x = 1\n")
    (repo / "results" / "e1" / "old.csv").write_text("a\n")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    assert meta.git_dirty(repo) is False
    # saídas dos experimentos (novas ou regeneradas) não sujam a árvore (S-56)
    (repo / "results" / "e2a").mkdir()
    (repo / "results" / "e2a" / "e2a.csv").write_text("b\n")
    (repo / "results" / "e1" / "old.csv").write_text("mudou\n")
    assert meta.git_dirty(repo) is False
    # código não commitado continua sujando
    (repo / "novo.py").write_text("y = 2\n")
    assert meta.git_dirty(repo) is True
    (repo / "novo.py").unlink()
    (repo / "src.py").write_text("x = 3\n")
    assert meta.git_dirty(repo) is True
