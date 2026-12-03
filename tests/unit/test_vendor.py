"""T16: CRUSH do Ceph v19.2.7 vendorizado para o harness do E3 (AC-1.3 conforme S-12, NFR-1)."""

import hashlib

from crushrepro import config

VENDOR = config.REPO_ROOT / "third_party" / "ceph-crush"
COMMIT = "9ec952b9f9668e9fa97e29a4c2b51e951674df2a"
EXPECTED = {
    "crush/crush.c", "crush/crush.h", "crush/mapper.c", "crush/mapper.h", "crush/hash.c", "crush/hash.h",
    "crush/builder.c", "crush/builder.h", "crush/crush_compat.h", "crush/crush_ln_table.h",
    "include/int_types.h", "include/acconfig.h",
}


def _sums() -> dict[str, str]:
    path = VENDOR / "SHA256SUMS"
    assert path.is_file(), "SHA256SUMS ausente"
    sums = {}
    for line in path.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        sums[name.lstrip("*")] = digest
    return sums


def test_vendored_files_match_sha256sums():
    sums = _sums()
    assert EXPECTED <= set(sums)
    for name, digest in sums.items():
        assert hashlib.sha256((VENDOR / name).read_bytes()).hexdigest() == digest, name
    assert (VENDOR / "include" / "acconfig.h").read_bytes() == b""


def test_source_records_tag_and_commit_9ec952b9():
    source = (VENDOR / "SOURCE").read_text()
    assert "v19.2.7" in source
    assert COMMIT in source
    assert "https://github.com/ceph/ceph" in source


def test_lgpl_notice_present():
    text = (VENDOR / "COPYING.LGPL-2.1").read_text()
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in text and "Version 2.1" in text
    assert (VENDOR / "crush" / "crush.h").read_text()   # arquivos não vazios
