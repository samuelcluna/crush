"""E4(c), desejável (FR-10): troca de alg dos buckets host entre straw e straw2, e o plano do reweight.

O mapa vem decompilado (``crushtool -d``). Só as linhas ``alg`` dos buckets de tipo ``host`` mudam;
a root e o resto do texto ficam iguais.
"""

import re
from dataclasses import dataclass

HOST_ALGS = ("straw", "straw2")
BUCKET_START = re.compile(r"^(\w+)\s+(\S+)\s*\{\s*$")
ALG_LINE = re.compile(r"^(\s*alg\s+)(\S+)(.*)$")


def bucket_algs(crush_text: str) -> dict[str, str]:
    """Nome do bucket → alg, para todos os buckets do mapa (sem as regras)."""
    algs, current = {}, None
    for line in crush_text.splitlines():
        start = BUCKET_START.match(line)
        if start and start.group(1) != "rule":
            current = start.group(2)
            continue
        if line.strip() == "}":
            current = None
            continue
        alg = ALG_LINE.match(line)
        if current and alg:
            algs[current] = alg.group(2)
    return algs


def set_host_alg(crush_text: str, alg: str) -> str:
    if alg not in HOST_ALGS:
        raise ValueError(f"alg dos hosts deve ser straw ou straw2, não {alg!r}")
    out, in_host = [], False
    for line in crush_text.splitlines(keepends=True):
        start = BUCKET_START.match(line.rstrip("\n"))
        if start:
            in_host = start.group(1) == "host"
        elif line.strip() == "}":
            in_host = False
        elif in_host:
            match = ALG_LINE.match(line.rstrip("\n"))
            if match:
                newline = "\n" if line.endswith("\n") else ""
                line = f"{match.group(1)}{alg}{match.group(3)}{newline}"
        out.append(line)
    return "".join(out)


@dataclass(frozen=True)
class Step:
    kind: str                 # "switch" ou "reweight"
    name: str                 # pasta da ação na sessão
    action: str
    alg: str | None = None
    osd: int | None = None
    weight: float | None = None
    measure: bool = True


def e4c_plan(w_vol: float, osd: int = 2, factor: float = 0.5, rep: int = 1) -> list[Step]:
    """Hosts em straw, reweight do osd.2 para 0,5 × w_vol e restauração; depois o mesmo em straw2."""
    steps = []
    for alg in HOST_ALGS:
        steps += [
            Step("switch", f"switch-{alg}-{rep}", f"switch-{alg}", alg=alg),
            Step("reweight", f"reweight-{alg}-{rep}", f"reweight-{alg}", osd=osd, weight=w_vol * factor),
            Step("reweight", f"restore-osd{osd}-{alg}-{rep}", "restore", osd=osd, weight=w_vol, measure=False),
        ]
    return steps
