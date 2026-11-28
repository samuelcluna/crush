"""Gerador de mapas CRUSH em texto.

O texto segue o formato do ``crushtool -c``. Regras na seção "Gerador de mapas"
da spec: tunables jewel explícitos, devices ``osd.<id>`` sequenciais, buckets com
ids negativos na ordem de definição, ``hash 0`` e pesos com 5 casas decimais.
"""

import copy
from dataclasses import dataclass, field, replace
from typing import Callable, Literal, Sequence, get_args

import numpy as np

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



@dataclass(frozen=True)
class _Level:
    """Um nível de uma hierarquia regular, de cima para baixo."""

    type_name: str
    alg: Alg
    fanout: int
    name: Callable[[tuple[int, ...]], str]   # caminho de índices até o bucket → nome


def _regular_hierarchy(levels: Sequence[_Level], leaf_type: str, straw_calc_version: int = 1) -> CrushMap:
    """Monta uma hierarquia regular de pesos 1,0 por device.

    Os devices são numerados em ordem DFS (no E2a, isso dá
    ((r × 9 + c) × 9 + s) × 10 + d). Os buckets são definidos filhos antes dos pais,
    com ids −1, −2, ... nessa ordem.
    """
    devices: dict[int, float] = {}
    buckets: list[Bucket] = []

    def build(depth: int, path: tuple[int, ...]) -> Item:
        level = levels[depth]
        if depth == len(levels) - 1:
            items = []
            for _ in range(level.fanout):
                device_id = len(devices)
                devices[device_id] = 1.0
                items.append(Item(device_name(device_id), 1.0))
        else:
            items = [build(depth + 1, path + (i,)) for i in range(level.fanout)]
        bucket = Bucket(level.name(path), level.type_name, level.alg, -(len(buckets) + 1), items)
        _check_bucket(bucket)
        buckets.append(bucket)
        return Item(bucket.name, sum(item.weight for item in items))

    build(0, ())
    types = ["osd"] + [level.type_name for level in reversed(levels)]
    return CrushMap(types, devices, buckets, Rule(levels[0].name(()), "chooseleaf", leaf_type),
                    jewel_tunables(straw_calc_version))


def fig5_base(alg: Alg, straw_calc_version: int = 1) -> CrushMap:
    """Fig. 5: 9 rows × 9 cabinets × 9 shelves × 10 devices, todos os buckets do tipo testado."""
    return _regular_hierarchy([
        _Level("root", alg, 9, lambda p: "root"),
        _Level("row", alg, 9, lambda p: f"row{p[0]}"),
        _Level("cabinet", alg, 9, lambda p: f"cab{p[0]}-{p[1]}"),
        _Level("shelf", alg, 10, lambda p: f"shelf{p[0]}-{p[1]}-{p[2]}"),
    ], "shelf", straw_calc_version)


def rush_p_emulation(n_leaves: int, leaf_size: int, leaf_type: str) -> CrushMap:
    """RUSH_P: root list com ``n_leaves`` folhas uniform de ``leaf_size`` devices (Seção 4.2)."""
    return _regular_hierarchy([
        _Level("root", "list", n_leaves, lambda p: "root"),
        _Level(leaf_type, "uniform", leaf_size, lambda p: f"{leaf_type}{p[0]}"),
    ], leaf_type)


def rush_t_emulation(groups: int, leaves_per_group: int, leaf_size: int, leaf_type: str) -> CrushMap:
    """RUSH_T em dois níveis: root tree → subárvores tree → folhas uniform (S-40, S-42)."""
    return _regular_hierarchy([
        _Level("root", "tree", groups, lambda p: "root"),
        _Level("subtree", "tree", leaves_per_group, lambda p: f"subtree{p[0]}"),
        _Level(leaf_type, "uniform", leaf_size, lambda p: f"{leaf_type}{p[0]}-{p[1]}"),
    ], leaf_type)


def e3a_hierarchy(alg: Alg, depth: int) -> CrushMap:
    """Fig. 7: ``depth`` níveis de buckets com 8 itens; folhas uniform, internos do tipo testado."""
    levels = [_Level("root", alg, 8, lambda p: "root")]
    for level in range(depth - 1, 1, -1):
        levels.append(_Level(f"level{level}", alg, 8, lambda p, l=level: f"level{l}-" + "-".join(map(str, p))))
    levels.append(_Level("leaf", "uniform", 8, lambda p: "leaf" + "-".join(map(str, p))))
    return _regular_hierarchy(levels, "leaf")



# --- Mutações (semântica do builder do Ceph, seção "Gerador de mapas", regra 7) ---

ADDED_PREFIX = "added"


class _Index:
    """Índices de uma mutação: nome → bucket e filho → pai, mantidos em dia a cada passo."""

    def __init__(self, m: CrushMap):
        self.m = m
        self.buckets = {b.name: b for b in m.buckets}
        self.parent = {item.name: b.name for b in m.buckets for item in b.items}

    def bucket(self, name: str) -> Bucket:
        if name not in self.buckets:
            raise ValueError(f"bucket {name!r} não existe")
        return self.buckets[name]

    def set_weight(self, bucket: Bucket, index: int, weight: float) -> None:
        """Troca o peso de um item e propaga a diferença para os ancestrais."""
        item = bucket.items[index]
        delta = weight - item.weight
        bucket.items[index] = replace(item, weight=weight)
        child = bucket.name
        while child in self.parent:
            parent = self.buckets[self.parent[child]]
            i = next(k for k, it in enumerate(parent.items) if it.name == child)
            parent.items[i] = replace(parent.items[i], weight=parent.items[i].weight + delta)
            child = parent.name

    def add_bucket(self, bucket: Bucket) -> None:
        self.m.buckets.insert(0, bucket)   # definido antes de qualquer pai
        self.buckets[bucket.name] = bucket
        for item in bucket.items:
            self.parent[item.name] = bucket.name

    def append(self, bucket: Bucket, item: Item) -> None:
        """Adiciona no fim da lista (cabeça no list; ``pos`` novo no tree) e propaga o peso."""
        _explicit_pos(bucket)
        pos = len(bucket.items) if bucket.alg == "tree" else None
        bucket.items.append(replace(item, weight=0.0, pos=pos))
        self.parent[item.name] = bucket.name
        self.set_weight(bucket, len(bucket.items) - 1, item.weight)
        _check_bucket(bucket)

    def drop_subtree(self, name: str) -> None:
        """Apaga do texto um bucket e tudo abaixo dele (devices incluídos)."""
        self.parent.pop(name, None)
        if name.startswith("osd."):
            self.m.devices.pop(int(name.split(".", 1)[1]), None)
            return
        bucket = self.buckets.pop(name)
        for item in bucket.items:
            self.drop_subtree(item.name)
        self.m.buckets.remove(bucket)

    def remove(self, bucket_name: str, index: int) -> None:
        bucket = self.bucket(bucket_name)
        name = bucket.items[index].name
        if bucket.alg == "tree":
            # o builder do Ceph zera o peso e mantém a posição
            _explicit_pos(bucket)
            self.set_weight(bucket, index, 0.0)
            if name.startswith("osd."):
                self.m.devices[int(name.split(".", 1)[1])] = 0.0
            return
        self.set_weight(bucket, index, 0.0)
        del bucket.items[index]
        self.drop_subtree(name)


def _explicit_pos(bucket: Bucket) -> None:
    if bucket.alg == "tree":
        bucket.items[:] = [replace(it, pos=k if it.pos is None else it.pos) for k, it in enumerate(bucket.items)]


def remove_at(m: CrushMap, bucket: str, index: int) -> CrushMap:
    """Cópia de ``m`` sem o item na posição ``index`` de ``bucket``."""
    out = copy.deepcopy(m)
    _Index(out).remove(bucket, index)
    return out


_remove_at = remove_at  # nome antigo, ainda usado pelos testes de integração


def add_item(m: CrushMap, bucket: str, weight: float) -> CrushMap:
    """Novo device (id = maior id + 1) no fim do bucket."""
    out = copy.deepcopy(m)
    device_id = max(out.devices, default=-1) + 1
    out.devices[device_id] = float(weight)
    index = _Index(out)
    index.append(index.bucket(bucket), Item(device_name(device_id), float(weight)))
    return out


def remove_item(m: CrushMap, bucket: str, which: Literal["head", "tail"]) -> CrushMap:
    """Remove a cabeça (último item do texto, o mais novo) ou a cauda (primeiro, o mais antigo)."""
    if which not in ("head", "tail"):
        raise ValueError(f"which deve ser 'head' ou 'tail', não {which!r}")
    size = len(_Index(m).bucket(bucket).items)
    return _remove_at(m, bucket, size - 1 if which == "head" else 0)


def reweight(m: CrushMap, device: int, new_weight: float) -> CrushMap:
    out = copy.deepcopy(m)
    name = device_name(device)
    idx = _Index(out)
    parent = idx.bucket(idx.parent[name])
    index = next(k for k, it in enumerate(parent.items) if it.name == name)
    idx.set_weight(parent, index, float(new_weight))
    out.devices[device] = float(new_weight)
    _check_bucket(parent)
    return out


def device_weights(m: CrushMap) -> dict[int, float]:
    """Peso dos devices alcançáveis a partir da root da regra por itens de peso > 0."""
    buckets = {b.name: b for b in m.buckets}
    weights: dict[int, float] = {}

    def walk(name: str) -> None:
        for item in buckets[name].items:
            if item.weight <= 0:
                continue
            if item.name.startswith("osd."):
                weights[int(item.name.split(".", 1)[1])] = item.weight
            else:
                walk(item.name)

    walk(m.rule.root)
    return weights


def _shelf_parents(m: CrushMap) -> list[Bucket]:
    """Ordem do rodízio: cabinets intercalando rows (S-24), subárvores do RUSH_T ou a root do RUSH_P."""
    by_name = {b.name: b for b in m.buckets}
    if "cabinet" in m.types:
        return [by_name[f"cab{j % 9}-{(j // 9) % 9}"] for j in range(81)]
    if "subtree" in m.types:
        subtrees = [b for b in m.buckets if b.type_name == "subtree"]
        return sorted(subtrees, key=lambda b: int(b.name.removeprefix("subtree")))
    return [by_name[m.rule.root]]


def add_shelves(m: CrushMap, n: int) -> CrushMap:
    """Adiciona ``n`` shelves novas, de pesos 1,0, em rodízio, no fim da lista do pai."""
    return _add_shelves(m, n, None)


def add_shelves_to(m: CrushMap, parent: str, n: int) -> CrushMap:
    """Adiciona ``n`` shelves novas no fim de um pai fixo (sub-experimento de posição, S-67)."""
    return _add_shelves(m, n, parent)


def _add_shelves(m: CrushMap, n: int, parent: str | None) -> CrushMap:
    out = copy.deepcopy(m)
    idx = _Index(out)
    parents = _shelf_parents(out) if parent is None else [idx.bucket(parent)]
    leaf_type = out.rule.type_name
    template = next(b for b in out.buckets if b.type_name == leaf_type)
    already = sum(b.name.startswith(ADDED_PREFIX) for b in out.buckets)
    next_id = min(b.id for b in out.buckets) - 1
    for i in range(n):
        j = already + i
        first = max(out.devices, default=-1) + 1
        items = [Item(device_name(d), 1.0) for d in range(first, first + len(template.items))]
        out.devices.update({d: 1.0 for d in range(first, first + len(template.items))})
        shelf = Bucket(f"{ADDED_PREFIX}{j}", leaf_type, template.alg, next_id - i, items)
        _check_bucket(shelf)
        idx.add_bucket(shelf)
        idx.append(parents[j % len(parents)], Item(shelf.name, float(len(items))))
    return out


def remove_shelves(m: CrushMap, n: int, seed: int, originals_only: bool = False) -> CrushMap:
    """Remove ``n`` shelves com ``numpy.random.default_rng(seed)``.

    Na hierarquia CRUSH e no RUSH_T, a j-ésima sai do pai j do rodízio, sorteada entre as
    restantes dele. No RUSH_P, as ``n`` saem de uma permutação das restantes da root.
    ``originals_only`` restringe o sorteio às shelves da base (não ``added``).
    """
    out = copy.deepcopy(m)
    idx = _Index(out)
    rng = np.random.default_rng(seed)
    parents = _shelf_parents(out)

    def candidates(bucket: Bucket) -> list[str]:
        return [it.name for it in bucket.items if it.weight > 0
                and not (originals_only and it.name.startswith(ADDED_PREFIX))]

    if len(parents) == 1:
        pool = candidates(parents[0])
        if n > len(pool):
            raise ValueError(f"só há {len(pool)} shelves para remover, pedidas {n}")
        chosen = [(parents[0].name, pool[k]) for k in rng.permutation(len(pool))[:n]]
    else:
        chosen, taken = [], set()
        for j in range(n):
            parent = parents[j % len(parents)]
            pool = [name for name in candidates(parent) if name not in taken]
            if not pool:
                raise ValueError(f"{parent.name} não tem mais shelves para remover")
            name = pool[int(rng.integers(len(pool)))]
            taken.add(name)
            chosen.append((parent.name, name))
    for parent_name, shelf_name in chosen:
        parent = idx.bucket(parent_name)
        idx.remove(parent_name, next(k for k, it in enumerate(parent.items) if it.name == shelf_name))
    return out
