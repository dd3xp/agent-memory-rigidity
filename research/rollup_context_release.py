"""Rebuild the v68 table and figure offline from anonymous counts."""

from argparse import ArgumentParser
from pathlib import Path

from .rollup_context_public import decode
from .rollup_context_tables import render


def artifacts(raw, *, synthetic, tables_only=False):
    packet = decode(raw, synthetic=synthetic)
    out = {"TABLES.zh-CN.md": render(packet, synthetic=synthetic).encode("utf8")}
    if not tables_only:
        from .rollup_context_figure import render as figure
        out["CHOICES.png"] = figure(packet, synthetic=synthetic)
    return out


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
    out = artifacts(args.summary.read_bytes(), synthetic=args.synthetic, tables_only=args.tables_only)
    if args.write_new:
        args.write_new.mkdir(exist_ok=False)
        for name, data in out.items():
            with (args.write_new/name).open("xb") as file:
                file.write(data)
    else:
        for name, data in out.items():
            if data != (args.check/name).read_bytes():
                raise ValueError("Reproduction mismatch in " + name)
    print("Synthetic aggregate checked." if args.synthetic else "Settled aggregate checked.")


if __name__ == "__main__":
    main()
