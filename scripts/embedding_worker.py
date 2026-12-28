#!/usr/bin/env python3.14
"""Run one bounded, lease-protected managed Embedding worker batch."""

from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path

SCRIPT_ROOT = Path(__file__).resolve().parent
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from lib.embedding_governance import reconcile_dispatch, run_managed_worker


def main() -> int:
    parser = argparse.ArgumentParser(description="Chuanxu managed Embedding worker")
    parser.add_argument("--worker-id", default=f"embedding-worker:{socket.gethostname()}")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--reconcile-job")
    parser.add_argument("--fencing-token", type=int)
    parser.add_argument("--confirmed-outcome", choices=("NOT_SENT", "FINISHED_WITHOUT_COMMIT"))
    parser.add_argument("--reason")
    args = parser.parse_args()
    selection = (args.reconcile_job, args.fencing_token, args.confirmed_outcome, args.reason)
    if any(value is not None for value in selection):
        if not all(selection):
            parser.error("Reconciliation requires job, fencing token, confirmed outcome and reason")
        result = reconcile_dispatch(args.worker_id, *selection)
    else:
        result = run_managed_worker(args.worker_id, limit=max(1, min(args.limit, 100)))
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
