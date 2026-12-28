"""Assemble a local Linux x86-64 development package from this checkout."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from package_guard import file_digest, write_manifest, verify_manifest, verify_archive


def finish_frontend(web):
    # Product styling must follow the compiled application stylesheet.
    index = web / "dist/index.html"
    html = index.read_text()
    start = html.index('<style id="cx-prepaint">')
    end = html.index('  <script type="module"', start)
    html = html[:start] + html[end:].replace("</head>", html[start:end] + "</head>", 1)
    index.write_text(html)
    provenance = web / "dist/source-manifest.json"
    data = json.loads(provenance.read_text())
    data["assets"]["index.html"] = file_digest(index)
    provenance.write_text(json.dumps(data, indent=2) + "\n")


def build(archive):
    lock = json.loads((ROOT / "tools/product.json").read_text())
    if file_digest(archive) != lock["sha256"]:
        raise ValueError("Expected verified dependency input " + lock["file"])
    name = lock["repository"].split("/")[-1]
    out = ROOT / "runtime/platform"
    stage = out / name
    web = ROOT / "web"
    for command in (["npm", "ci", "--no-audit", "--no-fund"], ["npm", "run", "build"]):
        subprocess.run(command, cwd=web, check=True)
    finish_frontend(web)
    stage.mkdir(parents=True)
    candidates = []
    for entry in lock["platform_entries"]:
        source = ROOT / entry
        if source.is_file():
            candidates.append(source)
        else:
            for folder, dirs, names in source.walk():
                dirs[:] = [d for d in dirs if d not in {"node_modules", "__pycache__"}]
                candidates.extend(folder / f for f in names)
    for path in sorted(candidates):
        rel = path.relative_to(ROOT)
        if "__pycache__" in rel.parts or path.suffix in {".pyc", ".log"}:
            continue
        if path.is_symlink():
            raise ValueError(rel)
        if path.is_file():
            if path.suffix == ".py":
                compile(path.read_bytes(), str(rel), "exec")
            (stage / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(path, stage / rel)
    for doc in ("README.md", "README_zh.md"):
        path = stage / doc
        if path.read_text().startswith("> ") and "(BUILD.md)" in path.read_text().splitlines()[0]:
            path.write_bytes(path.read_bytes().split(b"\n\n", 1)[1])
    with ZipFile(archive) as package:
        for info in package.infolist():
            rel = Path(info.filename).relative_to(name)
            if rel.parts[0] not in {"vendor", "platform-runtime"} or info.is_dir():
                continue
            target = stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(package.read(info))
            target.chmod(0o755 if (info.external_attr >> 16) & 0o111 else 0o644)
    manifest = stage / "build-manifest.json"
    runtime = stage / "platform-runtime/runtime.json"
    changes = hashlib.sha256()
    for path in sorted(stage.rglob("*")):
        if path.is_file() and path.relative_to(stage).parts[0] in lock["platform_entries"]:
            changes.update((str(path.relative_to(stage)) + "\0" + file_digest(path)).encode())
    revision = changes.hexdigest()[:40]
    for path, fields in (
        (manifest, dict(source_commit=revision, development_build=True)),
        (runtime, dict(source_revision=revision)),
    ):
        if path == runtime:
            fields["build_manifest_sha256"] = file_digest(manifest)
        path.write_text(json.dumps(dict(json.loads(path.read_text()), **fields),
                                   indent=2, ensure_ascii=False) + "\n")
    write_manifest(stage)
    result = out / (name + "-dev.zip")
    with ZipFile(result, "x", ZIP_DEFLATED) as package:
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                package.write(path, path.relative_to(out))
    errors = verify_manifest(stage) + verify_archive(stage, result)
    if errors:
        raise ValueError(errors[:5])
    print(file_digest(result), result.name)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
