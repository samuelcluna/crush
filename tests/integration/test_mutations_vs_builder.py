"""T10: mutações no texto contra o builder do Ceph (crushtool), x de 0 a 9999 (grupo C, item 5)."""

import pytest

from crushrepro import crushrun, mapgen, mappings

pytestmark = pytest.mark.docker

N = 10000
SEED = 20061111
TEST = ["--test", "--rule", "0", "--num-rep", "3", "--min-x", "0", "--max-x", str(N - 1), "--show-mappings"]


def _ours(tmp_path, m, name):
    return mappings.compute_mappings(m, 3, N, tmp_path, name=name)


def _builder(tmp_path, base, steps, name):
    """Compila ``base`` e aplica ``steps`` (argumentos do crushtool) em sequência, como o Ceph faria."""
    (tmp_path / f"{name}-0.txt").write_text(mapgen.render(base))
    commands = [["crushtool", "-c", f"{name}-0.txt", "-o", f"{name}-0.bin"]]
    for i, step in enumerate(steps):
        commands.append(["crushtool", "-i", f"{name}-{i}.bin", *step, "-o", f"{name}-{i + 1}.bin"])
    commands.append(["crushtool", "-i", f"{name}-{len(steps)}.bin", *TEST])
    out = crushrun.run_script(commands, tmp_path).stdout
    # as mutações do crushtool também escrevem no stdout ("crushtool removing item ...")
    return mappings.parse_mappings("\n".join(l for l in out.splitlines() if l.startswith("CRUSH rule ")))


@pytest.mark.parametrize("alg", ["uniform", "list", "tree", "straw", "straw2"])
def test_text_mutations_match_crushtool_builder(tmp_path, alg):
    weights = [1.0] * 8 if alg == "uniform" else [1.0, 2.0] * 4
    base = mapgen.flat_map(alg, weights)
    add_step = ["--add-item", "8", f"{weights[0]:.5f}", "osd.8", "--loc", "root", "root"]
    cases = {
        "mid": (mapgen._remove_at(base, "root", 3), [["--remove-item", "osd.3"]]),
        "last": (mapgen.remove_item(base, "root", "head"), [["--remove-item", "osd.7"]]),
        "first": (mapgen.remove_item(base, "root", "tail"), [["--remove-item", "osd.0"]]),
    }
    if alg == "uniform":
        # O Ceph 19.2.7 não faz adição incremental em uniform: insert_item insere com peso 0
        # e o crushtool aborta em CrushWrapper.cc:1192. A adição fica como reconstrução (S-47).
        with pytest.raises(crushrun.CephToolError):
            _builder(tmp_path, base, [add_step], "b-add")
        assert len(_ours(tmp_path, mapgen.add_item(base, "root", 1.0), "add")) == N
    else:
        cases["add"] = (mapgen.add_item(base, "root", weights[0]), [add_step])
        cases["reweight"] = (mapgen.reweight(base, 2, 1.5), [["--reweight-item", "osd.2", "1.5"]])
    for case, (ours, steps) in cases.items():
        assert _ours(tmp_path, ours, case) == _builder(tmp_path, base, steps, f"b-{case}"), case


def _shelf_removal_cases():
    for alg in ("tree", "list", "straw", "straw2"):
        yield f"crush-{alg}-mid", (lambda a=alg: mapgen.fig5_base(a)), "cab3-5", 4
        yield f"crush-{alg}-last", (lambda a=alg: mapgen.fig5_base(a)), "cab3-5", 8
    yield "rush_t-mid", (lambda: mapgen.rush_t_emulation(27, 27, 10, "shelf")), "subtree5", 13
    yield "rush_t-last", (lambda: mapgen.rush_t_emulation(27, 27, 10, "shelf")), "subtree5", 26
    yield "rush_p-mid", (lambda: mapgen.rush_p_emulation(729, 10, "shelf")), "root", 400
    yield "rush_p-last", (lambda: mapgen.rush_p_emulation(729, 10, "shelf")), "root", 728


@pytest.mark.parametrize("case,factory,parent,index", list(_shelf_removal_cases()),
                         ids=[c[0] for c in _shelf_removal_cases()])
def test_shelf_removal_matches_device_then_bucket_removal(tmp_path, case, factory, parent, index):
    base = factory()
    parent_bucket = next(b for b in base.buckets if b.name == parent)
    shelf_name = parent_bucket.items[index].name
    shelf = next(b for b in base.buckets if b.name == shelf_name)
    if case.startswith("crush-tree"):
        # Esvaziar uma shelf tree quebra o crushtool 19.2.7 (double free em crush_destroy_bucket_tree,
        # código 134). Compara com o caminho nativo que não quebra: peso 0 nos devices (S-48).
        steps = [["--reweight-item", item.name, "0"] for item in shelf.items]
    else:
        steps = [["--remove-item", item.name] for item in shelf.items] + [["--remove-item", shelf_name]]
    ours = mapgen._remove_at(base, parent, index)
    assert _ours(tmp_path, ours, "ours") == _builder(tmp_path, base, steps, "builder"), case
