"""Independent downloaded-archive verification using an operator-pinned key."""
import hashlib
import hmac
from pathlib import Path
import zipfile
from .admin_management import _verify_package_manifest


def verify(path,public_key,expected_digest):
    if len(expected_digest)!=64 or any(c not in '0123456789abcdef' for c in expected_digest):
        raise ValueError('Invalid transport digest')
    with Path(path).open('rb') as stream:
        if not hmac.compare_digest(hashlib.file_digest(stream,'sha256').hexdigest(),expected_digest):
            raise ValueError('Transport digest mismatch')
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            if sum(item.file_size for item in archive.infolist())>4*1024**3:
                raise ValueError('Expanded archive exceeds supported limit')
            manifest,root=_verify_package_manifest(archive)
            from .release_trust import verify_manifest
            verify_manifest(archive, root, public_key, expected_digest)
            if root+'SKILL.md' not in archive.namelist():
                raise ValueError('Skill entrypoint is unavailable')
    from .product_identity import release_product
    product = release_product(manifest)
    return {'verified':True,'received_digest':expected_digest,'package_version':manifest['version'],
            'edition':manifest['edition'],'database':manifest['database']['key'],
            'databases':product['databases'],'product_key':product['product_key']}
