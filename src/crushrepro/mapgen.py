"""Gerador de mapas CRUSH em texto.

O texto segue o formato do ``crushtool -c``. Regras na seção "Gerador de mapas"
da spec: tunables jewel explícitos, devices ``osd.<id>`` sequenciais, buckets com
ids negativos na ordem de definição, ``hash 0`` e pesos com 5 casas decimais.
"""

from dataclasses import dataclass, field
from typing import Literal, Sequence, get_args

Alg = Literal["uniform", "list", "tree", "straw", "straw2"]
ALGS: tuple[str, ...] = get_args(Alg)

JEWEL_TUNABLES: tuple[tuple[str, int], ...] = (
    ("choose_local_tries", 0),
    ("choose_local_fallback_tries", 0),
    ("choose_total_tries", 50),
    ("chooseleaf_descend_once", 1),
    ("chooseleaf_vary_r", 1),
    ("chooseleaf_stable", 1),
    ("straw_calc_version", 1),
    ("allowed_bucket_algs", 54),
)

# struct crush_bucket_tree guarda num_nodes em __u8 (crush.h:324, v19.2.7): com mais
# de 64 itens, 1 << calc_depth(size) estoura e o builder aborta (S-36).
TREE_MAX_ITEMS = 64

RULE_ID = 0
RULE_NAME = "replicated_rule"


@dataclass(frozen=True)
class Item:
    name: str
    weight: float
    pos: int | None = None


@dataclass
class Bucket:
    name: str
    type_name: str
    alg: Alg
    id: int
    items: list[Item]


@dataclass(frozen=True)
class Rule:
    root: str
    mode: Literal["choose", "chooseleaf"]
    type_name: str


@dataclass
class CrushMap:
    types: list[str]
    devices: dict[int, float]
    buckets: list[Bucket]
    rule: Rule
    tunables: dict[str, int] = field(default_factory=lambda: dict(JEWEL_TUNABLES))


def device_name(device_id: int) -> str:
    return f"osd.{device_id}"


def jewel_tunables(straw_calc_version: int = 1) -> dict[str, int]:
    tunables = dict(JEWEL_TUNABLES)
    tunables["straw_calc_version"] = straw_calc_version
    return tunables


def _check_bucket(bucket: Bucket) -> None:
    if bucket.alg not in ALGS:
        raise ValueError(f"tipo de bucket desconhecido: {bucket.alg!r}")
    if bucket.alg == "uniform" and len({item.weight for item in bucket.items}) > 1:
        raise ValueError(f"bucket uniform {bucket.name!r} com pesos diferentes")
    if bucket.alg == "tree" and len(bucket.items) > TREE_MAX_ITEMS:
        raise ValueError(
            f"bucket tree {bucket.name!r} com {len(bucket.items)} itens; "
            f"o Ceph 19.2.7 aceita no máximo {TREE_MAX_ITEMS}"
        )


def _render_item(item: Item) -> str:
    line = f"\titem {item.name} weight {item.weight:.5f}"
    if item.pos is not None:
        line += f" pos {item.pos}"
    return line


def _render_bucket(bucket: Bucket) -> list[str]:
    _check_bucket(bucket)
    return [
        f"{bucket.type_name} {bucket.name} {{",
        f"\tid {bucket.id}",
        f"\talg {bucket.alg}",
        "\thash 0",
        *(_render_item(item) for item in bucket.items),
        "}",
    ]


def render(m: CrushMap) -> str:
    lines = [f"tunable {name} {m.tunables[name]}" for name, _ in JEWEL_TUNABLES]
    lines.append("")
    lines += [f"device {i} {device_name(i)}" for i in sorted(m.devices)]
    lines.append("")
    lines += [f"type {i} {name}" for i, name in enumerate(m.types)]
    lines.append("")
    for bucket in m.buckets:
        lines += _render_bucket(bucket)
        lines.append("")
    lines += [
        f"rule {RULE_NAME} {{",
        f"\tid {RULE_ID}",
        "\ttype replicated",
        f"\tstep take {m.rule.root}",
        f"\tstep {m.rule.mode} firstn 0 type {m.rule.type_name}",
        "\tstep emit",
        "}",
    ]
    return "\n".join(lines) + "\n"


def flat_map(alg: Alg, weights: Sequence[float], straw_calc_version: int = 1) -> CrushMap:
    """Um único bucket ``root`` com um device por peso (E1, E2b, E2c plano, E3b)."""
    devices = {i: float(w) for i, w in enumerate(weights)}
    root = Bucket("root", "root", alg, -1, [Item(device_name(i), w) for i, w in devices.items()])
    _check_bucket(root)
    return CrushMap(
        types=["osd", "root"],
        devices=devices,
        buckets=[root],
        rule=Rule("root", "choose", "osd"),
        tunables=jewel_tunables(straw_calc_version),
    )
