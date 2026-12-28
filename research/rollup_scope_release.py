"""Reproduce v67 artifacts from one validated anonymous summary, offline."""

from argparse import ArgumentParser
from pathlib import Path

from .rollup_scope_public import decode
from .rollup_scope_tables import render


def artifacts(raw, *, synthetic, tables_only=False):
    packet = decode(raw, synthetic=synthetic)
    files = {"TABLES.zh-CN.md": render(packet, synthetic=synthetic).encode("utf8")}
    if not tables_only:
        from .rollup_scope_figure import render as graph
        files["CHOICES.png"] = graph(packet, synthetic=synthetic)
    return files


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--settled", action="store_true")
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--write-new", type=Path)
    destination.add_argument("--check", type=Path)
    parser.add_argument("--tables-only", action="store_true")
    args = parser.parse_args(argv)
    files = artifacts(args.summary.read_bytes(), synthetic=args.synthetic, tables_only=args.tables_only)
    if args.write_new:
        args.write_new.mkdir(exist_ok=False)
        for name, content in files.items():
            with (args.write_new/name).open("xb") as out:
                out.write(content)
    else:
        for name, content in files.items():
            if (args.check/name).read_bytes() != content:
                raise ValueError(f"Reproduction mismatch in {name}")
    print("Synthetic preview checked." if args.synthetic else "Settled aggregate checked.")


if __name__ == "__main__":
    main()
