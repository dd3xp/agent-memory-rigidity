"""Check a clean public v18 replay from the repository root, without a network."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise RuntimeError("Offline replay")


def checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected hash for {path.name}")
    return data


def main():
    sys.addaudithook(offline)
    source = Path(__file__).resolve().parent
    sys.path.insert(0, str(source.parents[2]))
    from rigidity_benchmark.review_audit import export
    from rigidity_benchmark.review_figure import render
    from rigidity_benchmark.review_public import derive

    origins = {"v17": source.parent / "release-v17-withdrawal", "v18": source}
    manifest = json.loads((source / "reproduction.json").read_bytes())
    with TemporaryDirectory() as td:
        root = Path(td)
        for label in origins:
            (root / label).mkdir()
        for relative, digest in manifest["public_inputs"].items():
            label, name = Path(relative).parts
            (root / label / name).write_bytes(checked(origins[label] / name, digest))
        current = root / "v18"
        derive(root / "v17", current, current / "analysis")
        export(current, current / "audit/check.json")
        render(current, current / "figures")
        for name, digest in manifest["outputs"].items():
            checked(current / name, digest)
            checked(source / name, digest)
    print("Verified public v18 inputs, traces, scores, independent audit and figures")


if __name__ == "__main__":
    main()
