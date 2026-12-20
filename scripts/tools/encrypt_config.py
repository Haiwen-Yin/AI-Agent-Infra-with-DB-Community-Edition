#!/usr/bin/env python3.14
"""AI Agent Infra v5.1.2 - Config Encryption CLI Tool

Encrypts/decrypts/rotates/verifies sensitive sections in config.json.
Supports database, security, llm, embedding and model_routing sections.

Usage:
    python -m tools.encrypt_config encrypt   [--config PATH]
    python -m tools.encrypt_config decrypt   [--config PATH] [--output PATH]
    python -m tools.encrypt_config rotate    [--config PATH]
    python -m tools.encrypt_config verify    [--config PATH]
    python -m tools.encrypt_config auto      [--config PATH]
    python -m tools.encrypt_config rewrap    [--config PATH] [--apply]
"""

import argparse
import base64
import json
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from lib.connection_crypto import (
    rotate_key, auto_encrypt_config, get_master_key, CONFIG_SECTIONS as _ALL_SECTIONS,
    local_policy, read_scoped, write_private_json, rewrap_config,
)


def cmd_encrypt(args):
    if not auto_encrypt_config(Path(args.config)):
        raise SystemExit("No plaintext fields encrypted. Check configuration and permissions.")
    print("Configuration encrypted.")


def cmd_rewrap(args):
    print(json.dumps(rewrap_config(Path(args.config), apply=args.apply)))


def cmd_decrypt(args):
    config_path = Path(args.config)
    with open(config_path, "r") as f:
        raw = json.load(f)

    decrypted_any = False
    for section_name in _ALL_SECTIONS:
        section = raw.get(section_name, {})
        encrypted_blob = section.get("_encrypted")
        if not encrypted_blob:
            continue
        decrypted = read_scoped(encrypted_blob, "config", section_name, local_policy())
        new_section = dict(section)
        del new_section["_encrypted"]
        new_section.pop("_key_source", None)
        new_section.update(decrypted)
        raw[section_name] = new_section
        print(f"  Decrypted {section_name}: {list(decrypted.keys())}")
        decrypted_any = True

    if not decrypted_any:
        print("No encrypted data found in any section.")
        sys.exit(1)

    output_path = Path(args.output) if args.output else config_path
    write_private_json(output_path, raw)
    print(f"Done. Decrypted config written to {output_path}")
    print("WARNING: Sensitive credentials are now stored in plaintext!")


def cmd_rotate(args):
    config_path = Path(args.config)
    with open(config_path, "r") as f:
        raw = json.load(f)

    if local_policy() or any(str((raw.get(s) or {}).get("_encrypted", "")).startswith("aigcm:v2:")
                             for s in _ALL_SECTIONS):
        raise SystemExit("Use rewrap with an active host policy.")
    from getpass import getpass
    old_key = get_master_key()
    new_key = base64.b64decode(getpass("New master key (base64, saved separately): "), validate=True)
    if len(new_key) != 32:
        raise SystemExit("A 32-byte master key is required.")

    rotated_any = False
    for section_name in _ALL_SECTIONS:
        section = raw.get(section_name, {})
        encrypted_blob = section.get("_encrypted")
        if not encrypted_blob:
            continue
        new_blob = rotate_key(old_key, new_key, encrypted_blob)
        raw[section_name]["_encrypted"] = new_blob
        print(f"  Rotated {section_name}")
        rotated_any = True

    if not rotated_any:
        print("No encrypted data found. Use 'encrypt' first.")
        sys.exit(1)

    write_private_json(config_path, raw)
    print(f"Done. Rotated encryption key in {config_path}")


def cmd_verify(args):
    config_path = Path(args.config)
    with open(config_path, "r") as f:
        raw = json.load(f)

    found_any = False
    failed = False
    for section_name in _ALL_SECTIONS:
        section = raw.get(section_name, {})
        encrypted_blob = section.get("_encrypted")
        if not encrypted_blob:
            continue
        found_any = True
        try:
            decrypted = read_scoped(encrypted_blob, "config", section_name, local_policy())
            keys = list(decrypted.keys())
            masked = {
                k: "****" for k in keys
            }
            print(f"  {section_name}: OK ({keys}) -> {masked}")
        except ValueError:
            failed = True
            print(f"  {section_name}: FAILED")

    if failed:
        raise SystemExit(1)
    if not found_any:
        print("No encrypted sections found.")


def cmd_auto(args):
    config_path = Path(args.config)
    if auto_encrypt_config(config_path):
        print(f"Auto-encrypted sensitive sections in {config_path}")
    else:
        print(f"No changes needed (already encrypted or no sensitive fields) in {config_path}")


def main():
    parser = argparse.ArgumentParser(description="Config Encryption CLI Tool")
    parser.add_argument("command", choices=["encrypt", "decrypt", "rotate", "verify", "auto", "rewrap"],
                        help="Command to execute")
    parser.add_argument("--config", default=str(Path(__file__).resolve().parent.parent.parent / "config.json"),
                        help="Path to config.json")
    parser.add_argument("--output", help="Output path for decrypt command")
    parser.add_argument("--apply", action="store_true", help="Commit verified rewrap of all sections")
    args = parser.parse_args()
    if args.apply and args.command != "rewrap":
        parser.error("--apply is only for rewrap")

    commands = {
        "encrypt": cmd_encrypt,
        "rewrap": cmd_rewrap,
        "decrypt": cmd_decrypt,
        "rotate": cmd_rotate,
        "verify": cmd_verify,
        "auto": cmd_auto,
    }
    commands[args.command](args)


if __name__ == "__main__":
    main()
