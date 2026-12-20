"""Verify a signed Graph workflow against a retained public policy, offline."""
import argparse
import json
from pathlib import Path
import sys


def main():
    scripts = Path(__file__).resolve().parent
    sys.path.insert(0, str(scripts if (scripts/"lib").is_dir() else scripts.parent))
    from lib.crypto_policy import _unique
    from lib.graph_supply_chain import inspect_history
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    parser.add_argument("--trust", type=Path, required=True)
    parser.add_argument("--product", required=True)
    args = parser.parse_args()
    try:
        with args.document.open("rb") as stream:
            data = stream.read(1048577)
        if len(data) > 1048576:
            raise ValueError()
        report = inspect_history(json.loads(data, object_pairs_hook=_unique), args.trust.absolute(), args.product)
    except (OSError, ValueError, RecursionError):
        parser.error("Graph verification failed for the supplied document and public policy")
    print(json.dumps(report, indent=2))
    if (report["retained_status"] != "ACTIVE" or not report["within_window_now"]
            or report["signing_window"] == "UNKNOWN"):
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
