"""Validate an extracted runtime before selected offline setup or startup."""
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
import platform
import sys

DRIVERS = {"pg": "psycopg2", "oracle": "oracledb", "yashandb": "yaspy"}


def verify(root, selected):
    metadata = json.loads((root / "runtime.json").read_text(encoding="utf-8"))
    manifest = (root.parent / "build-manifest.json").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != metadata["build_manifest_sha256"]:
        raise ValueError("Runtime does not match the product manifest")
    product = json.loads(manifest)
    if (product["version"] != metadata["product_version"] or
            product["delivery_product"]["key"] != metadata["product"] or
            product["delivery_product"]["databases"] != metadata["databases"]):
        raise ValueError("Incompatible runtime product or version")
    machine = {"aarch64": "arm64"}.get(platform.machine(), platform.machine())
    if (root != Path(sys.prefix).resolve() or metadata["os"] != sys.platform or
            metadata["architecture"] != machine or metadata["python"] != platform.python_version()):
        raise ValueError("Incompatible bundled Python runtime")
    if selected not in DRIVERS or selected not in metadata["databases"]:
        raise ValueError("Unsupported database profile")
    expected = metadata["files"]
    observed = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Unexpected link in runtime")
        if path.is_dir() or path == root / "runtime.json":
            continue
        key = path.relative_to(root).as_posix()
        if key not in expected or not path.is_file():
            raise ValueError("Unexpected runtime file: " + key)
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if expected[key] != actual:
            raise ValueError("Changed runtime file: " + key)
        observed.add(key)
    if observed != set(expected):
        raise ValueError("Incomplete runtime files")
    profile = root / "profiles" / selected
    sys.path[:0] = [str(root / "common"), str(profile)]
    driver = importlib.import_module(DRIVERS[selected])
    if selected == "yashandb":
        import ctypes
        ctypes.CDLL(str(profile / "lib/libyascli.so"))
        ctypes.CDLL("libyascli.so")
    if not Path(driver.__file__).resolve().is_relative_to(profile):
        raise ValueError("Wrong driver origin")
    if any(importlib.util.find_spec(module) for db, module in DRIVERS.items() if db != selected):
        raise ValueError("Unselected database driver visible")
    for module in ("fastapi", "uvicorn", "cryptography", "mcp"):
        importlib.import_module(module)


if __name__ == "__main__":
    try:
        verify(Path(__file__).resolve().parent, sys.argv[1])
    except (IndexError, KeyError, OSError, ValueError, ImportError) as exc:
        raise SystemExit(f"Runtime verification failed: {exc}") from None
    print(f"Bundled runtime verified ({sys.argv[1]})")
