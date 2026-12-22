"""Verify the compiled Enterprise module inventory before service start."""
import hashlib
import json
import platform
from pathlib import Path
import sysconfig


def verify(package):
    package = Path(package).resolve()
    record = json.loads((package / "enterprise-extensions.json").read_text())
    identity = json.loads((package / "build-manifest.json").read_text())
    suffix = sysconfig.get_config_var("EXT_SUFFIX")
    if (record.get("schema") != "chuanxu-enterprise-extensions/v1"
            or record.get("product_version") != identity.get("version")
            or identity.get("version") not in {"5.1.2", "5.1.3"}
            or identity.get("edition") != "Enterprise"
            or record.get("product") != identity["delivery_product"]["key"]
            or record.get("source_revision") != identity["source_commit"]
            or record.get("python") != platform.python_version()
            or record.get("architecture") != platform.machine()):
        raise ValueError("Incompatible Enterprise extension manifest")
    modules = record.get("modules")
    if not isinstance(modules, dict) or len(modules) < 180:
        raise ValueError("Enterprise compiled module inventory is incomplete")
    lib = package / "scripts/lib"
    for name, row in modules.items():
        if not name.replace("_", "").isalnum() or row.get("file") != name + suffix:
            raise ValueError("Unexpected Enterprise module identity")
        extension = lib / row["file"]
        if (extension.is_symlink() or not extension.is_file()
                or (lib / (name + ".py")).exists()
                or not extension.read_bytes().startswith(b"\x7fELF")
                or hashlib.sha256(extension.read_bytes()).hexdigest() != row.get("sha256")):
            raise ValueError("Enterprise module is missing, changed, or still ships source")
    entry = record.get("entrypoint") or {}
    app = package / "scripts" / entry.get("file", "")
    if (entry.get("file") != "web_app" + suffix or not app.is_file() or app.is_symlink()
            or (package / "scripts/web_app.py").exists()
            or hashlib.sha256(app.read_bytes()).hexdigest() != entry.get("sha256")):
        raise ValueError("Enterprise ASGI entrypoint is missing, changed, or ships source")
    return dict(verified=True, product=record["product"], modules=len(modules),
                source_revision=record["source_revision"], python=record["python"],
                architecture=record["architecture"])


if __name__ == "__main__":
    try:
        print(json.dumps(verify(Path(__file__).resolve().parents[1])))
    except Exception as exc:
        raise SystemExit(f"Enterprise extension verification failed: {type(exc).__name__}")
