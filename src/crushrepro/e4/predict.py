"""Previsão dos up sets com o osdmaptool da imagem pinada (S-18).

Nunca usa ``--mark-up-in`` (troca o peso CRUSH 0 por 1,0; osdmaptool.cc:398-406) nem
``--mark-in`` (usa a variável errada; linhas 424-427).
"""

import re
from pathlib import Path

from crushrepro.crushrun import run_tool

FORBIDDEN_FLAGS = ("--mark-up-in", "--mark-in")
LINE = re.compile(r"^(\d+\.[0-9a-f]+) raw \(\[([\d,]*)\], p-?\d+\) up \(\[([\d,]*)\], p-?\d+\) "
                  r"acting \(\[([\d,]*)\], p-?\d+\)$")


def _osds(group: str) -> tuple[int, ...]:
    return tuple(int(o) for o in group.split(",") if o)


def parse_dump_all(stdout: str) -> dict[str, dict[str, tuple[int, ...]]]:
    """pgid → {"raw", "up", "acting"} a partir de ``--test-map-pgs-dump-all``; ignora os resumos."""
    result = {}
    for line in stdout.splitlines():
        match = LINE.match(line.strip())
        if match:
            pgid, raw, up, acting = match.groups()
            result[pgid] = {"raw": _osds(raw), "up": _osds(up), "acting": _osds(acting)}
    if not result:
        raise ValueError("nenhuma linha de PG na saída do osdmaptool")
    return result


def osdmaptool_args(osdmap_name: str, pool_id: int, adjust: tuple[int, float] | None,
                    import_crush: str | None = None) -> list[str]:
    args = [osdmap_name]
    if import_crush is not None:
        args += ["--import-crush", import_crush]
    if adjust is not None:
        osd, weight = adjust
        args += ["--adjust-crush-weight", f"{osd}:{weight}"]
    args += ["--test-map-pgs-dump-all", "--pool", str(pool_id)]
    assert not set(args) & set(FORBIDDEN_FLAGS)
    return args


def predict_up_sets(osdmap: Path, pool_id: int, adjust: tuple[int, float] | None) -> dict[str, tuple[int, ...]]:
    """Up set de cada PG do pool, com o peso CRUSH de um OSD ajustado (ou sem ajuste)."""
    osdmap = Path(osdmap)
    stdout = run_tool("osdmaptool", osdmaptool_args(osdmap.name, pool_id, adjust), osdmap.parent).stdout
    return {pgid: sets["up"] for pgid, sets in parse_dump_all(stdout).items()}
