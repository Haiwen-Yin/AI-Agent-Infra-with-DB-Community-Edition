import copy
from dataclasses import replace
import os

import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa
from lib import crypto_service as service
from lib import graph_state as state
from lib import graph_supply_chain as chain


SCOPE = service.Scope("enterprise", "research", "agent-2", "graph-state", "run-1", "1")
POLICY = service.Policy("local-test", "k1", 1)


@pytest.mark.parametrize("field", list(service.Scope.__annotations__))
def test_envelope_binds_expected_identity(field):
    key = os.urandom(32)
    blob = service.seal(b"private", SCOPE, POLICY, key)
    assert service.unseal(blob, SCOPE, POLICY, key) == b"private"
    assert service.seal(b"private", SCOPE, POLICY, key) != blob
    with pytest.raises(ValueError, match="authentication"):
        service.unseal(blob, replace(SCOPE, **{field:"another"}), POLICY, key)


def test_graph_read_transition_and_retirement():
    old = os.urandom(32)
    new = os.urandom(32)
    legacy = state.StateKeyring({"a":old}, "a")
    current = state.StateKeyring({"a":old,"b":new}, "b", scope=SCOPE, write_v2=True)
    clear = {"items":[{"password":"synthetic"}]}
    original = state.encode_secret_state(clear, keyring=legacy)
    rotated = state.rotate_secret_state(original, current, current)
    item = rotated["items"][0]["password"]
    assert item.startswith("aigstate:v2:")
    assert state.decode_secret_state(rotated, current)["items"][0]["password"] == "[REDACTED]"
    assert state.decode_secret_state(rotated, current, allow_secrets=True) == clear
    with pytest.raises(ValueError):
        current.decode(item, aad="items[1].password")
    with pytest.raises(ValueError):
        state.rotate_secret_state(rotated, current, legacy)
    current.remove_key("a")
    with pytest.raises(KeyError):
        state.decode_secret_state(original, current, allow_secrets=True)
    assert state.decode_secret_state(rotated, current, allow_secrets=True) == clear


@pytest.mark.parametrize("mode", ["traditional","hybrid","post-quantum"])
def test_graph_signature(mode):
    keys = {"Ed25519":ed25519.Ed25519PrivateKey.generate(),
            "ML-DSA-65":mldsa.MLDSA65PrivateKey.generate()}
    trusted = {k:v.public_key() for k,v in keys.items()}
    options = dict(scope=replace(SCOPE,purpose="graph-export"), policy=POLICY, mode=mode)
    signed = chain.sign_scoped_document({"definition":{"name":"采购"}}, private_keys=keys, **options)
    assert chain.verify_document(signed, trusted, **options)["trusted"]
    assert not chain.verify_document(signed, trusted)["trusted"]
    assert not chain.verify_document(signed, {}, **options)["trusted"]
    for algorithm in service.MODES[mode]:
        partial = copy.deepcopy(signed)
        del partial["supply_chain"]["signature"]["signatures"][algorithm]
        assert not chain.verify_document(partial, trusted, **options)["trusted"]
    options["policy"] = replace(POLICY, policy_version=2)
    assert not chain.verify_document(signed, trusted, **options)["verified"]
