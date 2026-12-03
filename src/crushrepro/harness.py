"""Harness do E3: conversão do ``crushtool --dump`` para a entrada do ``crush_bench``.

Formato (seção "Harness C" da spec), pesos em 16.16 inteiros:

    tunables <choose_local_tries> <choose_local_fallback_tries> <choose_total_tries>
             <chooseleaf_descend_once> <chooseleaf_vary_r> <chooseleaf_stable>
             <straw_calc_version> <allowed_bucket_algs>
    max_devices <n>
    bucket <id> <alg> <hash> <type_id> <size> <item_id>:<weight16> ...   (filhos antes dos pais)
    rule <id> <n_steps>
    step <op> <arg1> <arg2>
"""

import hashlib
import json
import tempfile
from dataclasses import dataclass
import re
import shutil
import statistics
from pathlib import Path

from crushrepro.config import REPO_ROOT
from crushrepro.crushrun import CephToolError, run_script, run_tool
from crushrepro.mapgen import CrushMap, render
from crushrepro.mappings import check_range, compute_mappings

TUNABLE_ORDER = ("choose_local_tries", "choose_local_fallback_tries", "choose_total_tries",
                 "chooseleaf_descend_once", "chooseleaf_vary_r", "chooseleaf_stable",
                 "straw_calc_version", "allowed_bucket_algs")
ALG_CODES = {"uniform": 1, "list": 2, "tree": 3, "straw": 4, "straw2": 5}            # crush.h
HASH_CODES = {"rjenkins1": 0}
STEP_CODES = {"take": 1, "choose_firstn": 2, "emit": 4, "chooseleaf_firstn": 6}       # crush.h


def _code(table: dict[str, int], name: str, what: str) -> int:
    if name not in table:
        raise ValueError(f"{what} sem suporte no harness: {name!r}")
    return table[name]


def _ordered_buckets(buckets: list[dict]) -> list[dict]:
    """Ordem topológica: todo bucket depois dos buckets que ele contém."""
    by_id = {b["id"]: b for b in buckets}
    done: set[int] = set()
    ordered: list[dict] = []

    def visit(bucket_id: int) -> None:
        if bucket_id in done:
            return
        for item in by_id[bucket_id]["items"]:
            if item["id"] < 0:
                visit(item["id"])
        done.add(bucket_id)
        ordered.append(by_id[bucket_id])

    for b in sorted(buckets, key=lambda b: -b["id"]):
        visit(b["id"])
    return ordered


def _bucket_line(b: dict) -> str:
    items = b["items"]
    if b["alg"] == "tree":
        items = sorted(items, key=lambda it: it["pos"])
    fields = ["bucket", b["id"], _code(ALG_CODES, b["alg"], "alg"), _code(HASH_CODES, b["hash"], "hash"),
              b["type_id"], len(items)] + [f"{it['id']}:{it['weight']}" for it in items]
    return " ".join(map(str, fields))


def _step_line(step: dict, type_ids: dict[str, int]) -> str:
    op = _code(STEP_CODES, step["op"], "passo de regra")
    if step["op"] == "take":
        args = (step["item"], 0)
    elif step["op"] == "emit":
        args = (0, 0)
    else:
        args = (step["num"], type_ids[step["type"]])
    return f"step {op} {args[0]} {args[1]}"


def dump_to_input(dump_json: dict) -> str:
    tunables = dump_json["tunables"]
    type_ids = {t["name"]: t["type_id"] for t in dump_json["types"]}
    lines = ["tunables " + " ".join(str(tunables[name]) for name in TUNABLE_ORDER),
             f"max_devices {max((d['id'] for d in dump_json['devices']), default=-1) + 1}"]
    lines += [_bucket_line(b) for b in _ordered_buckets(dump_json["buckets"])]
    for rule in dump_json["rules"]:
        lines.append(f"rule {rule['rule_id']} {len(rule['steps'])}")
        lines += [_step_line(step, type_ids) for step in rule["steps"]]
    return "\n".join(lines) + "\n"



class HarnessMismatch(RuntimeError):
    """O modo ``map`` do harness não reproduziu o ``crushtool --test``: o E3 não roda."""


CFLAGS = ["-O2", "-std=gnu99"]
VENDOR = "third_party/ceph-crush"
BINARY_NAME = "crush_bench"


def _default_binary() -> Path:
    return REPO_ROOT / "build" / BINARY_NAME


def build_harness(repo: Path) -> Path:
    """Compila ``build/crush_bench`` com o gcc da imagem pinada, sem rede (S-12)."""
    repo = Path(repo)
    (repo / "build").mkdir(exist_ok=True)
    sources = [f"{VENDOR}/crush/{name}.c" for name in ("crush", "hash", "builder")]
    run_tool("gcc", [*CFLAGS, f"-I{VENDOR}", f"-I{VENDOR}/include", f"-I{VENDOR}/crush",
                     "-o", f"build/{BINARY_NAME}", "harness/crush_bench.c", *sources, "-lm"], repo)
    return repo / "build" / BINARY_NAME


def prepare_input(m: CrushMap, workdir: Path, name: str) -> Path:
    """Gerador → ``crushtool -c`` → ``crushtool --dump`` → entrada do harness (S-12)."""
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / f"{name}.txt").write_text(render(m))
    dump = run_script([["crushtool", "-c", f"{name}.txt", "-o", f"{name}.bin"],
                       ["crushtool", "-i", f"{name}.bin", "--dump"]], workdir).stdout
    (workdir / f"{name}.dump.json").write_text(dump)
    input_path = workdir / f"{name}.input"
    input_path.write_text(dump_to_input(json.loads(dump)))
    return input_path


def _run_binary(input_path: Path, args: list[str], binary: Path | None = None) -> str:
    """Roda o harness na imagem pinada; o binário é copiado para a pasta da entrada (único volume)."""
    binary = Path(binary or _default_binary())
    if not binary.is_file():
        raise CephToolError(f"{binary} não existe; rode `make harness`.", [str(binary)])
    workdir = Path(input_path).parent
    local = workdir / BINARY_NAME
    if local.resolve() != binary.resolve():
        shutil.copy2(binary, local)
    return run_tool(f"/w/{BINARY_NAME}", args, workdir).stdout


MAP_LINE = re.compile(r"x (\d+) \[([0-9,]*)\]")


def harness_mappings(input_path: Path, replicas: int, x_min: int, x_max: int) -> dict[int, tuple[int, ...]]:
    out = _run_binary(Path(input_path), ["map", Path(input_path).name, "--replicas", str(replicas),
                                         "--min-x", str(x_min), "--max-x", str(x_max)])
    result: dict[int, tuple[int, ...]] = {}
    for line in out.splitlines():
        match = MAP_LINE.fullmatch(line.strip())
        if match is None:
            raise ValueError(f"linha fora do formato do modo map: {line!r}")
        osds = match.group(2)
        result[int(match.group(1))] = tuple(int(o) for o in osds.split(",")) if osds else ()
    check_range(result, x_min, x_max - x_min + 1)
    return result


def check_equivalence(m: CrushMap, replicas: int, workdir: Path, name: str, n: int = 1000,
                      input_path: Path | None = None) -> Path:
    """Exige que o harness reproduza ``crushtool --test --show-mappings`` em x = 0..n−1."""
    input_path = Path(input_path or prepare_input(m, workdir, name))
    ours = harness_mappings(input_path, replicas, 0, n - 1)
    reference = compute_mappings(m, replicas, n, workdir, name=f"{name}-ref")
    if ours != reference:
        different = sum(ours[x] != reference[x] for x in reference)
        raise HarnessMismatch(f"{name}: {different} de {n} mapeamentos diferem do crushtool")
    return input_path


@dataclass(frozen=True)
class BenchLine:
    rep: int
    warmup: bool
    n: int
    elapsed_ns: int
    chk: int

    @property
    def us_per_mapping(self) -> float:
        """elapsed_ns / N / 1000 (seção "Fórmulas das métricas", E3)."""
        return self.elapsed_ns / self.n / 1000


@dataclass(frozen=True)
class BenchResult:
    mean_us: float
    std_us: float
    min_us: float
    max_us: float
    reps: int
    per_rep_us: tuple[float, ...]


BENCH_LINE = re.compile(r"rep (\d+) warmup ([01]) n (\d+) elapsed_ns (\d+) chk (\d+)")


def parse_bench_output(stdout: str) -> list[BenchLine]:
    """Lê as linhas dos modos de tempo. A soma de verificação precisa ser igual em todas."""
    lines = []
    for raw in stdout.splitlines():
        match = BENCH_LINE.fullmatch(raw.strip())
        if match is None:
            raise ValueError(f"linha fora do formato dos modos de tempo: {raw!r}")
        rep, warmup, n, elapsed, chk = match.groups()
        lines.append(BenchLine(int(rep), warmup == "1", int(n), int(elapsed), int(chk)))
    if len({line.chk for line in lines}) > 1:
        raise ValueError("chk diferente entre repetições: o resultado das chamadas mudou")
    return lines


def bench_stats(lines: list[BenchLine]) -> BenchResult:
    """Média e desvio (ddof = 1) sobre as repetições, sem as de aquecimento (S-12)."""
    per_rep = tuple(line.us_per_mapping for line in lines if not line.warmup)
    if not per_rep:
        raise ValueError("nenhuma repetição medida")
    std = statistics.stdev(per_rep) if len(per_rep) > 1 else 0.0
    return BenchResult(statistics.fmean(per_rep), std, min(per_rep), max(per_rep), len(per_rep), per_rep)


def run_bench(input_path: Path, kind: str, n: int, reps: int, warmup: int, replicas: int | None = None,
              bucket_id: int | None = None) -> list[BenchLine]:
    """Roda ``bench-rule`` (``kind="rule"``) ou ``bench-bucket`` (``kind="bucket"``) e devolve as linhas."""
    input_path = Path(input_path)
    common = ["--n", str(n), "--reps", str(reps), "--warmup", str(warmup)]
    if kind == "rule":
        args = ["bench-rule", input_path.name, "--replicas", str(replicas), *common]
    elif kind == "bucket":
        args = ["bench-bucket", input_path.name, "--bucket", str(bucket_id), *common]
    else:
        raise ValueError(f"modo de tempo desconhecido: {kind!r}")
    return parse_bench_output(_run_binary(input_path, args))


def bench_rule(input_path: Path, replicas: int, n: int, reps: int, warmup: int) -> BenchResult:
    return bench_stats(run_bench(input_path, "rule", n, reps, warmup, replicas=replicas))


def bench_bucket(input_path: Path, bucket_id: int, n: int, reps: int, warmup: int) -> BenchResult:
    return bench_stats(run_bench(input_path, "bucket", n, reps, warmup, bucket_id=bucket_id))


def harness_metadata(binary: Path | None = None) -> dict:
    """Campos do ``extra`` do meta.json do E3: versão do gcc, flags e sha256 do binário."""
    binary = Path(binary or _default_binary())
    with tempfile.TemporaryDirectory() as tmp:
        gcc = run_tool("gcc", ["--version"], Path(tmp)).stdout.splitlines()[0]
    return {"gcc_version": gcc, "cflags": list(CFLAGS),
            "harness_sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}
