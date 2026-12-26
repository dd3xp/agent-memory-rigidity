"""Compare the finite visibility bounds to the tables, optionally rebuilding physical routes."""

import argparse
import csv
import io
from pathlib import Path

from .fragment_worlds import balance, channels, supports

ROOT = Path(__file__).resolve().parents[2]
TABLES = ROOT / "research" / "benchmark-results" / "identification-controls" / "fragment-necessity"


def encode(rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("ascii")


def tables(physical=False):
    data = {"channels": channels(), "supports": supports(), "balance": balance()}
    if physical:
        from .fragment_routes import routes
        data["routes"] = routes()
    return data


def compare(data, folder=TABLES):
    for name, rows in data.items():
        if (folder / (name + ".csv")).read_bytes() != encode(rows):
            raise ValueError("Table mismatch in " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physical", action="store_true", help="Check all ten simulator layouts")
    args = parser.parse_args()
    data = tables(args.physical)
    compare(data)
    print("Checked 17 information conditions, 15 supports and 81 weighting controls.")
    if args.physical:
        print(sum(r["submissions"] for r in data["routes"]), "synthetic submissions checked.")


if __name__ == "__main__":
    main()
