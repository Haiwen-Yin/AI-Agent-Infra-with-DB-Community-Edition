"""Independently verify downloaded release bytes using a locally pinned key."""
import argparse
import json
import os
from pathlib import Path
import sys

scripts = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(scripts))
if scripts.name == "shared" and (scripts.parent / "product_delivery.py").is_file():
    sys.path.insert(1, str(scripts.parent))
from lib.release_archive_verification import verify


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',type=Path,required=True)
    pins=parser.add_mutually_exclusive_group()
    pins.add_argument('--public-key-file',type=Path,help='Locally pinned URL-safe Base64 Ed25519 public key')
    pins.add_argument('--trust-file',type=Path,help='Operator-managed release trust policy')
    parser.add_argument('--expected-digest',required=True)
    args=parser.parse_args()
    try:
        from lib.release_trust import ENV
        if args.trust_file:
            if ENV in os.environ and os.environ[ENV] != str(args.trust_file.absolute()):
                raise ValueError("Conflicting trust configuration")
            os.environ[ENV] = str(args.trust_file.absolute())
        if args.public_key_file and ENV in os.environ:
            raise ValueError("Managed verification required")
        result=verify(args.input,args.public_key_file.read_text().strip() if args.public_key_file else '',args.expected_digest)
    except Exception:
        print(json.dumps({'verified':False,'error':'RELEASE_VERIFICATION_FAILED'}))
        return 1
    print(json.dumps(result))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
