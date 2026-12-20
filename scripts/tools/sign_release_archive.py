"""Sign a verified release manifest with operator-owned keys.

Creates a separate archive; never overwrites the input or an existing output.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import zipfile

scripts = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(scripts))
if scripts.name == "shared" and (scripts.parent / "product_delivery.py").is_file():
    sys.path.insert(1, str(scripts.parent))
from lib import release_trust
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from lib.admin_management import _verify_package_manifest


def _exclude_signing_material(archive,paths):
    markers = [release_trust._read(Path(path).absolute(), True).strip() for path in paths if path]
    if not markers or not all(markers):
        raise ValueError("Missing signing material")
    overlap = max(map(len,markers))
    for item in archive.infolist():
        previous = b''
        with archive.open(item) as stream:
            while chunk := stream.read(1024*1024):
                window = previous+chunk
                if any(marker in window for marker in markers):
                    raise ValueError("Signing material found in input")
                previous = window[-overlap:]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--private-key',type=Path,help='Operator-owned Ed25519 PEM')
    parser.add_argument('--ml-dsa-key',type=Path,help='Operator-owned ML-DSA-65 PEM')
    parser.add_argument('--key-id',help='Legacy v1 signing only')
    parser.add_argument('--trust-file',type=Path,help='Operator-managed v2 signing policy')
    args=parser.parse_args()
    if args.output.exists() or args.input.resolve()==args.output.resolve():
        raise ValueError('A new output path is required')
    trust=os.environ.get(release_trust.ENV)
    if args.trust_file:
        if trust is not None and trust != str(args.trust_file.absolute()):
            parser.error("Conflicting trust configuration")
        trust=str(args.trust_file.absolute())
    key=release_trust.private_key(args.private_key) if args.private_key else None
    with zipfile.ZipFile(args.input) as source:
        manifest,root=_verify_package_manifest(source)
        if root+'release-signature.json' in source.namelist():
            raise ValueError('Input is already signed; use the original unsigned package')
        _exclude_signing_material(source,[args.private_key,args.ml_dsa_key])
        data=source.read(root+'package-files.sha256')
        if trust is not None:
            if args.key_id:
                parser.error("Managed signing uses the policy key reference")
            keys={'Ed25519':key} if key else {}
            if args.ml_dsa_key:
                keys['ML-DSA-65']=release_trust.private_key(args.ml_dsa_key)
            envelope=release_trust.sign_manifest(data,manifest,trust,keys)
        else:
            if not isinstance(key,Ed25519PrivateKey) or not args.key_id or args.ml_dsa_key:
                parser.error("Legacy signing requires Ed25519 and --key-id. Use --trust-file for v2")
            digest=hashlib.sha256(data).hexdigest()
            envelope={'schema':'chuanxu-release-signature/v1','algorithm':'ED25519','signed_object':'package-files.sha256',
                      'digest':digest,'key_id':args.key_id,
                      'signature':base64.urlsafe_b64encode(key.sign(b'chuanxu-release-manifest/v1\n'+digest.encode('ascii'))).decode('ascii')}
        with zipfile.ZipFile(args.output,'x',compression=zipfile.ZIP_DEFLATED) as destination:
            for item in source.infolist():
                destination.writestr(item,source.read(item))
            destination.writestr(root+'release-signature.json',json.dumps(envelope,sort_keys=True).encode('ascii'))
    print('Signed archive created: '+str(args.output))


if __name__=='__main__':
    main()
