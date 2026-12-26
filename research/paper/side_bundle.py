"""Build a standalone aggregate check with synthetic, freely replaceable examples."""

import hashlib
import io
import json
import zipfile
from pathlib import Path

from .side_pairs import collect
from .side_review import TABLES, compare

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "research" / "benchmark-results" / "identification-controls" / "stale-sides"

RUNNER = """import json
import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
import test_execution
from side_review import compare

suite = unittest.defaultTestLoader.loadTestsFromModule(test_execution)
if not suite.countTestCases() or not unittest.TextTestRunner().run(suite).wasSuccessful():
    raise SystemExit("Synthetic checks failed")
compare(json.loads((root / "counts.json").read_bytes()), root)
print("Aggregate arithmetic and synthetic actions checked. No original decisions included.")
"""


def build():
    raw = collect()
    compare(raw, RESULTS)
    data = {"counts.json": json.dumps(raw, indent=2).encode("ascii") + b"\n",
            "verify.py": RUNNER.encode("ascii")}
    for key in TABLES:
        name = key + ".csv"
        data[name] = (RESULTS / name).read_bytes()
    for name in ("side_execution.py", "side_review.py"):
        data[name] = Path(__file__).with_name(name).read_text(encoding="utf8").encode("ascii")
    test = (ROOT / "tests" / "test_side_inputs.py").read_text(encoding="utf8")
    needle = "from research.paper.side_execution import"
    if test.count(needle) != 1:
        raise ValueError("Unexpected synthetic test imports")
    data["test_execution.py"] = test.replace(needle, "from side_execution import").encode("ascii")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, payload in sorted(data.items()):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, payload, compress_type=zipfile.ZIP_STORED)
    return buffer.getvalue()


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Optional new zip for offline checking")
    args = parser.parse_args()
    data = build()
    if args.out:
        if args.out.suffix != ".zip":
            raise ValueError("Expected zip output")
        with args.out.open("xb") as f:
            f.write(data)
    print(len(data), hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
