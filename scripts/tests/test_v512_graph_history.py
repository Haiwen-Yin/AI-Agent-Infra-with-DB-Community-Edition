import json
import shutil
from pathlib import Path
import subprocess
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa
import pytest
import cryptography
import _cffi_backend

from lib import graph_supply_chain as chain, crypto_service as crypto


@pytest.mark.parametrize("mode", crypto.MODES)
def test_retained_workflow(tmp_path, mode):
    pin = tmp_path/"policy.json"
    path = tmp_path/"workflow.json"
    keys = {k: (ed25519.Ed25519PrivateKey if k == "Ed25519" else mldsa.MLDSA65PrivateKey).generate()
            for k in crypto.MODES[mode]}
    policy = dict(schema="chuanxu-release-trust/v1", purpose="graph-export", product="pg-enterprise",
                  domain="example", key_ref="publisher", key_version="first", policy_version=1,
                  status="ACTIVE", valid_from="2020-01-01T00:00:00Z", expires_at="2099-01-01T00:00:00Z",
                  mode=mode, public_keys={k:v.public_key().public_bytes(serialization.Encoding.PEM,
                      serialization.PublicFormat.SubjectPublicKeyInfo).decode() for k,v in keys.items()})
    pin.write_text(json.dumps(policy))
    doc = dict(format="chuanxu-graph-definition", format_version="1",
               source=dict(graph_id="purchase", graph_version_id="revision1"),
               definition=dict(version=dict(nodes=[dict(name="审批")], edges=[])))
    scope, revision, _, _ = chain.export_policy(doc, pin, "pg-enterprise")
    signed = chain.sign_scoped_document(doc, scope=scope, policy=revision, mode=mode, private_keys=keys)
    path.write_text(json.dumps(signed))
    shared = Path(__file__).resolve().parents[1]
    scripts_dir = shared if shared.name == "scripts" else shared/"scripts"
    cmd = [sys.executable, "-B", scripts_dir/"verify_graph_evidence.py",
           path, "--trust", pin, "--product", "pg-enterprise"]
    assert subprocess.run(cmd, capture_output=True, timeout=10).returncode == 0
    scripts = tmp_path/"installed"/"scripts"
    scripts.mkdir(parents=True)
    (scripts/"lib").symlink_to(shared/"lib", target_is_directory=True)
    (scripts/"cryptography").symlink_to(Path(cryptography.__file__).parent, target_is_directory=True)
    backend = Path(_cffi_backend.__file__)
    (scripts/backend.name).symlink_to(backend)
    installed = scripts/"verify_graph_evidence.py"
    shutil.copyfile(cmd[2], installed)
    run = subprocess.run([sys.executable,"-I","-B",installed,*cmd[3:]], cwd=tmp_path,
                         capture_output=True, timeout=10, check=True)
    assert json.loads(run.stdout)["export_digest"] == signed["export_digest"]
    pin.write_text(json.dumps(dict(policy, status="RETIRED")))
    result = subprocess.run(cmd, capture_output=True, timeout=10)
    assert result.returncode == 3
    report = json.loads(result.stdout)
    assert report["signature_valid"] and not report["grants_authority"] and report["issued_at"]
    with pytest.raises(ValueError):
        chain.export_policy(signed, pin, "pg-enterprise")
    with pytest.raises(ValueError):
        chain.inspect_history(signed, pin, "oracle-enterprise")
    signed["supply_chain"].pop("issued_at")
    with pytest.raises(ValueError):
        chain.inspect_history(signed, pin, "pg-enterprise")
    payload = chain._signature_payload(signed)
    signed["export_digest"] = chain.digest(payload)
    signed["supply_chain"]["signature"] = crypto.sign(chain.canonical_json(payload).encode(),
                                                        scope, revision, mode, keys)
    historical = chain.inspect_history(signed, pin, "pg-enterprise")
    assert historical["signing_window"] == "UNKNOWN" and historical["issued_at"] is None
    signed["source"]["graph_version_id"] = "revision2"
    with pytest.raises(ValueError):
        chain.inspect_history(signed, pin, "pg-enterprise")
