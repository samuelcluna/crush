"""Constantes do projeto e carga de parâmetros."""

from pathlib import Path

import yaml

CEPH_IMAGE = (
    "quay.io/ceph/ceph:v19.2.7-20261009"
    "@sha256:3fc0a79f1c671f0e75be24ba77a4ab32227e5ea080e16dfc0840a1dc6c30bf7e"
)
CEPH_VERSION_STRING = (
    "ceph version 19.2.7 (9ec952b9f9668e9fa97e29a4c2b51e951674df2a) squid (stable)"
)

REPO_ROOT = Path(__file__).resolve().parents[2]

COMMON_KEYS: tuple[str, ...] = ("experiment", "n_entries", "replicas", "x_min")
REQUIRED_KEYS: dict[str, tuple[str, ...]] = {
    "e1": COMMON_KEYS + ("scenarios", "weights_profiles", "alpha"),
    "e2a": COMMON_KEYS + ("configs", "ops", "points"),
    "e2b": COMMON_KEYS + ("sizes", "series"),
    "e2c": COMMON_KEYS + ("series", "scenarios", "factors", "device"),
    "e2a_pos": COMMON_KEYS + ("q1", "q2"),
    "e3a": COMMON_KEYS + ("series", "depths", "rush_t_shapes", "warmup", "reps", "equivalence_n"),
    "e3b": COMMON_KEYS + ("algs", "sizes", "warmup", "reps", "equivalence_n"),
}


def load_params(path: Path) -> dict:
    """Lê um ``params/<exp>.yaml`` com ``yaml.safe_load`` (S-37) e confere as chaves obrigatórias."""
    try:
        params = yaml.safe_load(Path(path).read_text())
    except yaml.YAMLError as exc:
        raise ValueError(f"{path}: YAML inválido ou não seguro: {exc}") from exc
    if not isinstance(params, dict):
        raise ValueError(f"{path}: esperado um mapeamento no topo do arquivo")
    required = REQUIRED_KEYS.get(params.get("experiment"), COMMON_KEYS)
    missing = [key for key in required if key not in params]
    if missing:
        raise ValueError(f"{path}: chaves obrigatórias ausentes: {', '.join(missing)}")
    return params


def load_common(path: Path | None = None) -> dict:
    """Lê ``params/common.yaml`` (imagem, seed e tamanho das figuras)."""
    path = Path(path) if path is not None else REPO_ROOT / "params" / "common.yaml"
    try:
        return yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise ValueError(f"{path}: YAML inválido ou não seguro: {exc}") from exc
