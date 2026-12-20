"""Offline signing of an existing canonical Graph export."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib import graph_supply_chain as chain, release_trust
from lib.crypto_policy import _unique
from lib.graph_definition_api import GRAPH_EXPORT_FORMAT, GRAPH_EXPORT_VERSION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--product",required=True)
    parser.add_argument("--trust-file",required=True,type=Path)
    parser.add_argument("--private-key",type=Path)
    parser.add_argument("--ml-dsa-key",type=Path)
    args = parser.parse_args()
    doc = json.loads(args.input.read_bytes(),object_pairs_hook=_unique)
    if (doc.get("format") != GRAPH_EXPORT_FORMAT or doc.get("format_version") != GRAPH_EXPORT_VERSION
            or (doc.get("supply_chain") or {}).get("signature")
            or doc.get("export_digest") != chain.digest(chain._signature_payload(doc))):
        parser.error("A valid unsigned Graph export is required")
    scope,policy,mode,public = chain.export_policy(doc,args.trust_file.absolute(),args.product)
    private = {name:release_trust.private_key(path) for name,path in
               (("Ed25519",args.private_key),("ML-DSA-65",args.ml_dsa_key)) if path}
    if set(private)!=set(public):
        parser.error("Private key selection does not match policy")
    options = dict(scope=scope,policy=policy,mode=mode)
    result = chain.sign_scoped_document(doc,private_keys=private,**options)
    if not chain.verify_document(result,public,**options)["trusted"]:
        parser.error("Graph signature verification failed")
    encoded = chain.canonical_json(result).encode("ascii")
    if len(encoded)>1048576:
        parser.error("Signed Graph exceeds import limit")
    with os.fdopen(os.open(args.output,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as stream:
        stream.write(encoded)


if __name__=="__main__":
    main()
