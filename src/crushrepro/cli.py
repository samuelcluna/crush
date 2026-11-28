"""Linha de comando.

``python -m crushrepro run <exp> --params ... --out ...`` e
``python -m crushrepro plot <exp> --results ...``.
"""

import argparse
from pathlib import Path

from crushrepro import config, e1, e2a, e2a_pos, e2b, e2c, e3a, e3b, harness, manifest, plots

RUNNERS = {"e1": e1.run, "e2a": e2a.run, "e2b": e2b.run, "e2c": e2c.run, "e2a_pos": e2a_pos.run, "e3a": e3a.run, "e3b": e3b.run}
PLOTTERS = {"e1": plots.plot_e1, "e2a": plots.plot_e2a, "e2b": plots.plot_e2b, "e2c": plots.plot_e2c,
            "e3a": plots.plot_e3a, "e3b": plots.plot_e3b}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="crushrepro")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="roda um experimento e grava CSVs e meta.json")
    run.add_argument("experiment", choices=sorted(RUNNERS))
    run.add_argument("--params", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    plot = sub.add_parser("plot", help="gera os PNGs a partir dos CSVs de um experimento")
    plot.add_argument("experiment", choices=sorted(PLOTTERS))
    plot.add_argument("--results", type=Path, required=True)
    sub.add_parser("harness", help="compila build/crush_bench na imagem pinada do Ceph")
    man = sub.add_parser("manifest", help="manifesto dos PNGs de results/ (sha256, pixels, dpi)")
    man.add_argument("--results", type=Path, default=config.REPO_ROOT / "results")
    man.add_argument("--out", type=Path, required=True)
    inv = sub.add_parser("inventory", help="gera o inventário do Ansible a partir de terraform output -json")
    inv.add_argument("--tf-output", type=Path, required=True)
    inv.add_argument("--out", type=Path, required=True)
    e4 = sub.add_parser("e4", help="E4 no cluster real (precisa da infra de pé)")
    e4_sub = e4.add_subparsers(dest="e4_command", required=True)
    cycle = e4_sub.add_parser("cycle", help="ciclos adição → remoção → restauração")
    cycle.add_argument("--session", required=True)
    cycle.add_argument("--reps", type=int, default=3, help="padrão 3; menos só por decisão do usuário (D-26)")
    cycle.add_argument("--inventory", type=Path, default=config.REPO_ROOT / "infra" / "ansible" / "inventory.ini")
    e4c = e4_sub.add_parser("e4c", help="E4(c): straw e straw2 nos hosts com reweight do osd.2 (desejável)")
    e4c.add_argument("--session", required=True)
    e4c.add_argument("--inventory", type=Path, default=config.REPO_ROOT / "infra" / "ansible" / "inventory.ini")
    an = e4_sub.add_parser("analyze", help="CSVs, meta.json e gráficos de uma sessão do E4")
    an.add_argument("--session", required=True)
    an.add_argument("--params", type=Path, default=config.REPO_ROOT / "params" / "e4.yaml")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    if args.command == "run":
        RUNNERS[args.experiment](args.params, args.out)
    elif args.command == "plot":
        PLOTTERS[args.experiment](args.results)
    elif args.command == "harness":
        print(harness.build_harness(config.REPO_ROOT))
    elif args.command == "manifest":
        print(manifest.write_manifest(args.results, args.out))
    elif args.command == "inventory":
        from crushrepro.e4 import inventory

        print(inventory.write_inventory(args.tf_output, args.out))
    elif args.command == "e4" and args.e4_command == "cycle":
        from crushrepro.e4 import remote, run

        session_dir = config.REPO_ROOT / "results" / "e4" / "raw" / args.session
        node1 = remote.SshRemote.from_inventory(args.inventory, log_path=session_dir / "ssh_retries.log")
        run.record_versions(node1, session_dir)
        run.run_session(node1, session_dir, reps=args.reps)
    elif args.command == "e4" and args.e4_command == "e4c":
        from crushrepro.e4 import remote, run

        session_dir = config.REPO_ROOT / "results" / "e4" / "raw" / args.session
        run.run_e4c(remote.SshRemote.from_inventory(args.inventory, log_path=session_dir / "ssh_retries.log"),
                    session_dir)
    elif args.command == "e4" and args.e4_command == "analyze":
        import matplotlib.pyplot as plt

        from crushrepro.e4 import analyze

        results = config.REPO_ROOT / "results" / "e4"
        session_dir = results / "raw" / args.session
        analyze.write_session_outputs(session_dir, results)
        crush_text = next(session_dir.glob("add-*/crushmap_before.txt")).read_text()
        analyze.write_session_meta(session_dir, config.load_params(args.params), args.params,
                                   analyze.tunables_from_crushmap_text(crush_text))
        for fig in plots.plot_e4(results):
            plt.close(fig)
        e4c_fig = plots.plot_e4c(results)
        if e4c_fig is not None:
            plt.close(e4c_fig)
