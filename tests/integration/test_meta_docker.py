"""T5: a versão do Ceph no meta.json vem do container (AC-11.1, AC-11.2)."""

import pytest

from crushrepro import config, meta

pytestmark = pytest.mark.docker


def test_meta_ceph_version_comes_from_container(tmp_path):
    params_path = tmp_path / "p.yaml"
    params_path.write_text("experiment: e1\n")
    m = meta.build_meta("e1", {"n_entries": 10, "replicas": 3, "x_min": 0}, params_path, {})
    assert m["ceph_version"] == config.CEPH_VERSION_STRING
    assert m["hardware"]["docker_version"]
    assert m["hardware"]["cpu_count"] >= 1
