"""Exercise both release tools and the Dashboard verifier on real ZIP bytes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa
from lib import admin_management as admin, crypto_service, release_archive_verification, release_trust
from product_delivery import PRODUCTS

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def fixture(folder, product, mode):
    manifest = dict(schema="ai-agent-infra-build/v1", version="5.1.2", edition=product.edition,
                    license=product.license, delivery_product=product.manifest(),
                    database=dict(key="selectable" if len(product.databases)>1 else product.databases[0]))
    files = {"build-manifest.json":json.dumps(manifest).encode(),"SKILL.md":b"synthetic"}
    files["package-files.sha256"] = "".join(hashlib.sha256(v).hexdigest()+"  "+k+"\n"
                                            for k,v in files.items()).encode()
    src, dst, policy = (folder/name for name in ("input.zip","output.zip","policy.json"))
    with zipfile.ZipFile(src,"x") as package:
        for name,data in files.items():
            package.writestr("product/"+name,data)
    args = [sys.executable,"-E",TOOLS/"sign_release_archive.py","--input",src,"--output",dst,"--trust-file",policy]
    doc = dict(schema="chuanxu-release-trust/v1", purpose="software-release", product=product.key,
               domain="test", key_ref="publisher", key_version="first", policy_version=1, mode=mode,
               status="ACTIVE",valid_from="2020-01-01T00:00:00Z",expires_at="2099-01-01T00:00:00Z",public_keys={})
    for name in crypto_service.MODES[mode]:
        key = (ed25519.Ed25519PrivateKey if name=="Ed25519" else mldsa.MLDSA65PrivateKey).generate()
        doc["public_keys"][name]=key.public_key().public_bytes(pem.Encoding.PEM,pem.PublicFormat.SubjectPublicKeyInfo).decode()
        path = folder/(name+".pem")
        path.touch(mode=0o600)
        path.write_bytes(key.private_bytes(pem.Encoding.PEM,pem.PrivateFormat.PKCS8,pem.NoEncryption()))
        args.extend(["--private-key" if name=="Ed25519" else "--ml-dsa-key",path])
    policy.write_text(json.dumps(doc))
    subprocess.run(args,check=True)
    for key_file in folder.glob("*.pem"):
        key_file.unlink()
    return src,dst,policy,doc


@pytest.mark.parametrize("product",PRODUCTS,ids=lambda p:p.key)
@pytest.mark.parametrize("mode",crypto_service.MODES)
def test_sign_verify_and_recheck(tmp_path,monkeypatch,product,mode):
    monkeypatch.delenv(release_trust.ENV,raising=False)
    src,path,policy,doc = fixture(tmp_path,product,mode)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    result = subprocess.check_output([sys.executable,"-E",TOOLS/"verify_release_archive.py","--input",path,
                                      "--expected-digest",digest,"--trust-file",policy])
    assert json.loads(result)["product_key"]==product.key
    monkeypatch.setenv(release_trust.ENV,str(policy))
    monkeypatch.setattr(admin,"_require_manage",lambda actor:None)
    with pytest.raises(admin.ManagementError,match="trust policy"):
        admin.stage_upgrade_archive("tester",src.name,src.read_bytes(),"unsigned")
    with zipfile.ZipFile(path) as package:
        assert admin._verify_release_signature(package,"product/",digest)==("VERIFIED","publisher")
        assert all(b"PRIVATE KEY" not in package.read(n) for n in package.namelist())
        for mutation in [dict(status="REVOKED"),dict(purpose="skill"),dict(product="unrelated"),
                         dict(expires_at="2021-01-01T00:00:00Z"),dict(key_version="other"),
                         dict(policy_version=2),dict(public_keys={}),dict(mode="unknown")]:
            policy.write_text(json.dumps(dict(doc,**mutation)))
            assert admin._verify_release_signature(package,"product/",digest)[0]=="UNTRUSTED"
            with pytest.raises(ValueError):
                release_archive_verification.verify(path,"",digest)
    with pytest.raises(admin.ManagementError,match="trust policy"):
        admin.stage_upgrade_archive("tester",path.name,path.read_bytes(),"invalid policy")


def test_hybrid_requires_both_signatures(tmp_path,monkeypatch):
    monkeypatch.delenv(release_trust.ENV,raising=False)
    _,path,policy,_ = fixture(tmp_path,PRODUCTS[0],"hybrid")
    monkeypatch.setenv(release_trust.ENV,str(policy))
    with zipfile.ZipFile(path) as original:
        for missing in crypto_service.MODES["hybrid"]:
            target = tmp_path/(missing+".zip")
            with zipfile.ZipFile(target,"x") as changed:
                for name in original.namelist():
                    data = original.read(name)
                    if name.endswith("/release-signature.json"):
                        doc = json.loads(data)
                        del doc["signatures"][missing]
                        data = json.dumps(doc).encode()
                    changed.writestr(name,data)
            with pytest.raises(ValueError):
                release_archive_verification.verify(target,"",hashlib.sha256(target.read_bytes()).hexdigest())
