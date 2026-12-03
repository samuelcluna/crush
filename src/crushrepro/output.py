"""Saídas dos experimentos: CSV determinístico, gravação atômica e tunables do ``--dump``."""

import csv
import io
import json
import os
from pathlib import Path

from crushrepro import crushrun, mapgen

STRICT_TUNABLES = frozenset(name for name, _ in mapgen.JEWEL_TUNABLES) | {"profile"}


def csv_text(columns: list[str], rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def write_all(out_dir: Path, files: dict[str, str]) -> None:
    """Grava tudo em .tmp e só renomeia no fim, para não deixar CSV parcial."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out_dir / f"{name}.tmp").write_text(text)
    for name in files:
        os.replace(out_dir / f"{name}.tmp", out_dir / name)


def merge_tunables(per_scenario: dict[str, dict]) -> tuple[dict, dict]:
    """Separa os campos de ``--dump`` iguais em todos os cenários dos que variam.

    Os tunables da spec e o ``profile`` precisam ser iguais em todos. Os indicadores
    derivados do conteúdo do mapa (por exemplo ``has_v4_buckets``, 1 só com straw2)
    podem variar e voltam por cenário.
    """
    keys = sorted(set().union(*per_scenario.values()))
    common, varying = {}, {}
    for key in keys:
        values = {sid: tunables.get(key) for sid, tunables in per_scenario.items()}
        if len({json.dumps(v) for v in values.values()}) == 1:
            common[key] = next(iter(values.values()))
        elif key in STRICT_TUNABLES:
            raise ValueError(f"tunable {key} diferente entre cenários: {values}")
        else:
            varying[key] = values
    return common, varying


def dump_tunables(workdir: Path, name: str) -> dict:
    dump = crushrun.run_tool("crushtool", ["-i", f"{name}.bin", "--dump"], workdir).stdout
    return json.loads(dump)["tunables"]
