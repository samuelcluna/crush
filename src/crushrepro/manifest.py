"""Manifesto de figuras (T35; AC-13.3).

Lista todo PNG sob ``results/`` com sha256, tamanho em pixels e dpi. O PNG é lido
com a stdlib (IHDR e pHYs), sem depender do Pillow em runtime.
"""

import csv
import hashlib
import struct
from pathlib import Path

COLUMNS = ["path", "sha256", "width_px", "height_px", "dpi"]
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
METERS_PER_INCH = 0.0254


def png_info(data: bytes) -> tuple[int, int, int | None]:
    """(largura, altura, dpi) de um PNG; dpi é None sem chunk pHYs em metros."""
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("não é PNG")
    width = height = None
    dpi = None
    pos = len(PNG_SIGNATURE)
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, height = struct.unpack(">II", body[:8])
        elif kind == b"pHYs":
            ppm_x, _ppm_y, unit = struct.unpack(">IIB", body[:9])
            if unit == 1:
                dpi = round(ppm_x * METERS_PER_INCH)
        elif kind in (b"IDAT", b"IEND"):
            break
        pos += 12 + length
    return width, height, dpi


def manifest_rows(results_dir) -> list[dict]:
    results_dir = Path(results_dir).resolve()
    base = results_dir.parent
    rows = []
    for png in results_dir.rglob("*.png"):
        data = png.read_bytes()
        width, height, dpi = png_info(data)
        rows.append({"path": png.relative_to(base).as_posix(), "sha256": hashlib.sha256(data).hexdigest(),
                     "width_px": width, "height_px": height, "dpi": "" if dpi is None else dpi})
    return sorted(rows, key=lambda r: r["path"])


def write_manifest(results_dir, out) -> Path:
    out = Path(out)
    rows = manifest_rows(results_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return out
