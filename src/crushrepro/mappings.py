"""Mapeamentos x → lista de OSDs.

``parse_mappings`` lê a saída de ``crushtool --test --show-mappings``, uma linha por
x no formato ``CRUSH rule 0 x 7 [3,5,1]``. Linha fora do formato, x repetido ou x
faltando no intervalo levantam ``ValueError``.
"""

import re
from pathlib import Path
from typing import Mapping

from crushrepro.crushrun import run_script
from crushrepro.mapgen import RULE_ID, CrushMap, render

LINE_RE = re.compile(r"CRUSH rule \d+ x (\d+) \[([0-9,]*)\]")


def parse_mappings(stdout: str) -> dict[int, tuple[int, ...]]:
    result: dict[int, tuple[int, ...]] = {}
    for line in stdout.splitlines():
        if not line.strip():
            continue
        match = LINE_RE.fullmatch(line.strip())
        if match is None:
            raise ValueError(f"linha fora do formato de --show-mappings: {line!r}")
        x = int(match.group(1))
        if x in result:
            raise ValueError(f"x {x} repetido na saída")
        osds = match.group(2)
        result[x] = tuple(int(o) for o in osds.split(",")) if osds else ()
    if result:
        lo, hi = min(result), max(result)
        if len(result) != hi - lo + 1:
            missing = sorted(set(range(lo, hi + 1)) - set(result))
            raise ValueError(f"x faltando no intervalo {lo}..{hi}: {missing[:10]}")
    return result


def check_range(result: Mapping[int, tuple[int, ...]], x_min: int, n_entries: int) -> None:
    """Exige exatamente um mapeamento para cada x em x_min..x_min + n_entries − 1."""
    expected = range(x_min, x_min + n_entries)
    if len(result) != n_entries or set(result) != set(expected):
        raise ValueError(
            f"esperados x de {expected.start} a {expected.stop - 1}; "
            f"recebidos {len(result)} x de {min(result, default=None)} a {max(result, default=None)}"
        )


def compute_mappings(m: CrushMap, replicas: int, n_entries: int, workdir: Path, *, x_min: int = 0,
                     name: str = "map") -> dict[int, tuple[int, ...]]:
    """Compila o mapa e roda ``crushtool --test --show-mappings`` num único container.

    Deixa ``<name>.txt`` e ``<name>.bin`` em ``workdir``.
    """
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / f"{name}.txt").write_text(render(m))
    result = run_script(
        [
            ["crushtool", "-c", f"{name}.txt", "-o", f"{name}.bin"],
            ["crushtool", "-i", f"{name}.bin", "--test", "--rule", str(RULE_ID), "--num-rep", str(replicas),
             "--min-x", str(x_min), "--max-x", str(x_min + n_entries - 1), "--show-mappings"],
        ],
        workdir,
    )
    parsed = parse_mappings(result.stdout)
    check_range(parsed, x_min, n_entries)
    return parsed
