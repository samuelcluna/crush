"""T2: execução real na imagem pinada (AC-1.3, AC-11.2 parcial)."""

import os

import pytest

from crushrepro import config, crushrun

pytestmark = pytest.mark.docker


def test_ceph_version_in_container():
    assert crushrun.ceph_version() == config.CEPH_VERSION_STRING


def test_output_files_owned_by_user(tmp_path):
    crushrun.run_script([["touch", "criado.txt"]], tmp_path)
    created = tmp_path / "criado.txt"
    assert created.exists()
    assert created.stat().st_uid == os.getuid()
    assert created.stat().st_gid == os.getgid()
