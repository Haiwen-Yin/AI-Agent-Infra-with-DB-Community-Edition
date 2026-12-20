import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import pytest
from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric import ed25519,mldsa
from lib import crypto_service as crypto, graph_definition_api as api, graph_supply_chain as chain
from lib import graph_inspection as inspection, product_identity


@pytest.mark.parametrize("mode",crypto.MODES)
def test_pinned_import_stays_draft(tmp_path,monkeypatch,mode):
    product="pg-enterprise"
    monkeypatch.setattr(product_identity,"identity",lambda:dict(product_key=product))
    trust=tmp_path/"trust.json"
    doc=dict(schema="chuanxu-release-trust/v1",purpose="graph-export",domain="test",product=product,
             key_ref="graph-publisher",key_version="test",policy_version=1,mode=mode,status="ACTIVE",
             valid_from="2020-01-01T00:00:00Z",expires_at="2099-01-01T00:00:00Z",public_keys={})
    original=chain.attach_envelope(dict(format=api.GRAPH_EXPORT_FORMAT,format_version=api.GRAPH_EXPORT_VERSION,
        source=dict(graph_id="graph-1",graph_version_id="v1",status="PUBLISHED"),
        definition=dict(graph=dict(name="Draft"),version=dict(nodes=[],edges=[]))))
    source=tmp_path/"source.json"
    source.write_text(json.dumps(original))
    output=tmp_path/"signed.json"
    args=[sys.executable,Path(__file__).resolve().parents[1]/"tools/sign_graph_export.py",
          "--input",source,"--output",output,"--product",product,"--trust-file",trust]
    for name in crypto.MODES[mode]:
        key=(ed25519.Ed25519PrivateKey if name=="Ed25519" else mldsa.MLDSA65PrivateKey).generate()
        doc["public_keys"][name]=key.public_key().public_bytes(pem.Encoding.PEM,pem.PublicFormat.SubjectPublicKeyInfo).decode()
        path=tmp_path/(name+".pem")
        path.touch(mode=0o600)
        path.write_bytes(key.private_bytes(pem.Encoding.PEM,pem.PrivateFormat.PKCS8,pem.NoEncryption()))
        args.extend(["--private-key" if name=="Ed25519" else "--ml-dsa-key",path])
    trust.write_text(json.dumps(doc))
    subprocess.run(args,check=True)
    for key_path in tmp_path.glob("*.pem"):
        key_path.unlink()
    original_bytes=output.read_bytes()
    signed=json.loads(original_bytes)
    shared=Path(__file__).resolve().parents[1]
    scripts_dir=shared if shared.name=="scripts" else shared/"scripts"
    inspect=[sys.executable,"-B",scripts_dir/"verify_graph_evidence.py",
             output,"--trust",trust,"--product",product]
    report=json.loads(subprocess.check_output(inspect,timeout=10))
    assert report["mode"]==mode and report["signature_valid"] and not report["grants_authority"]
    assert report["graph_version_id"]=="v1" and report["export_digest"]==signed["export_digest"]
    monkeypatch.delenv("CX_GRAPH_TRUST_FILE",raising=False)
    with pytest.raises(ValueError):
        chain.verify_import(signed)
    monkeypatch.setenv("CX_GRAPH_TRUST_FILE",str(trust))
    monkeypatch.setattr(inspection.effective_capabilities,"require",Mock())
    monkeypatch.setattr(inspection.graph_compiler,"compile_definition",Mock(return_value={"valid":True}))
    monkeypatch.setattr(api,"list_types",Mock(return_value=[]))
    monkeypatch.setattr(api,"create_graph",Mock(return_value="new"))
    monkeypatch.setattr(api,"create_version",Mock(return_value="draft"))
    monkeypatch.setattr(api,"get_version",Mock(return_value={}))
    monkeypatch.setattr(api,"_record_supply_chain_import",Mock())
    tx=Mock()
    monkeypatch.setattr(api.connection,"execute_transaction_callback",lambda perform:perform(tx))
    preview=inspection.manifest_preview("actor",signed)
    assert preview["verification"]["mode"]==mode
    imported=inspection.import_draft("actor",signed,preview["manifest_digest"])
    assert imported["status"]=="DRAFT" and imported["supply_chain"]["trust_state"]=="TRUSTED"
    for write in (api.create_graph,api.create_version,api._record_supply_chain_import):
        assert write.call_args.kwargs["transaction"] is tx
    with pytest.raises(ValueError):
        inspection.manifest_preview("actor",original)
    trust.write_text(json.dumps(dict(doc,status="REVOKED")))
    retired=subprocess.run(inspect,capture_output=True,timeout=10)
    assert retired.returncode==3
    retained=json.loads(retired.stdout)
    assert retained==dict(report,retained_status="REVOKED")
    assert output.read_bytes()==original_bytes
    with pytest.raises(ValueError):
        inspection.import_draft("actor",signed,preview["manifest_digest"])
    assert api.create_graph.call_count==1 and api.create_version.call_count==1
