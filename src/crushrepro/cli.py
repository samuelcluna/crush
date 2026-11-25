"""Linha de comando.

``python -m crushrepro run <exp> --params ... --out ...`` e
``python -m crushrepro plot <exp> --results ...``.
"""

import argparse
from pathlib import Path

from crushrepro import e1, plots

RUNNERS = {"e1": e1.run}
PLOTTERS = {"e1": plots.plot_e1}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="crushrepro")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="roda um experimento e grava CSVs e meta.json")
    run.add_argument("experiment", choices=sorted(RUNNERS))
    run.add_argument("--params", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    plot = sub.add_parser("plot", help="gera os PNGs a partir dos CSVs de um experimento")
    plot.add_argument("experiment", choices=sorted(PLOTTERS))
    plot.add_argument("--results", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "run":
        RUNNERS[args.experiment](args.params, args.out)
    elif args.command == "plot":
        PLOTTERS[args.experiment](args.results)
