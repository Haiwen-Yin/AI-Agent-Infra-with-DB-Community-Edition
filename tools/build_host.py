"""Build independent Linux host and portable Skill artifacts from one revision."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import platform
import shutil
import sys
import sysconfig
import tempfile
import tarfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from agent_host.portable_skill import CONTRACT, DOMAIN, verify

VERSION = "5.1.5"

def copy_transport(root):
    package = root / 'lib'
    package.mkdir(exist_ok=True)
    (package / '__init__.py').touch()
    shutil.copy2(ROOT / 'scripts/lib/transport_policy.py', package)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')


def member(z, name, content, executable=False):
    info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (33261 if executable else 33188) << 16
    z.writestr(info, content, compress_type=ZIP_DEFLATED)


def build_skill(path, revision, key):
    content = (ROOT / 'skills/task_lineage/SKILL.md').read_bytes()
    data = encode(dict(CONTRACT, version=VERSION, source_revision=revision, sha256=hashlib.sha256(content).hexdigest()))
    with ZipFile(path, 'x') as z:
        member(z, 'manifest.json', data)
        member(z, 'signature.ed25519', key.sign(DOMAIN + data))
        member(z, 'SKILL.md', content)
    verify(path, key.public_key().public_bytes_raw())
    write_sidecar(path, digest(path))


def build_host(path, row, key):
    arch = {'aarch64': 'arm64'}.get(platform.machine(), platform.machine())
    if (row['os'], row['architecture']) != (sys.platform, arch) or sys.platform != 'linux' or sys.version_info[:2] != (3, 14):
        raise ValueError('Requires a matching native Linux CPython 3.14 runner')
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        root = Path(staging)
        lib = root / sys.platlibdir
        (root / 'bin').mkdir()
        shutil.copy2(sys.executable, root / 'bin/python')
        shutil.copytree(sysconfig.get_path('stdlib'), lib / 'python3.14', ignore=shutil.ignore_patterns('site-packages', '__pycache__', 'ensurepip', 'test', 'idlelib', 'config-3.14-*'))
        shutil.copy2(Path(sysconfig.get_config_var('LIBDIR')) / sysconfig.get_config_var('INSTSONAME'), lib)
        shutil.copy2(ROOT / 'scripts/agent_gateway_session.py', root)
        copy_transport(root)
        shutil.copy2(ROOT / 'agent_host/portable_skill.py', root)
        copy_certificates(root)
        shutil.copy2(ROOT / 'agent_host/agent-host', root)
        (root / 'agent-host').chmod(493)
        files = {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob('*')) if p.is_file()}
        manifest = encode(dict(row, schema='chuanxu-agent-host/v1', python=platform.python_version(), files=files, offline=True))
        with ZipFile(path, 'x') as z:
            for name in files:
                member(z, name, (root / name).read_bytes(), name in {'agent-host', 'bin/python'})
            member(z, 'host.json', manifest)
            member(z, 'host.ed25519', key.sign(b'chuanxu-agent-host/v1\n' + manifest))
    write_sidecar(path, digest(path))


def prune_host_runtime(runtime, target_os):
    """Remove build/development payload and duplicate interpreter aliases."""
    for relative in ('include', 'lib/pkgconfig', 'share/man', 'share/doc', 'Lib/site-packages', 'lib/python3.14/site-packages'):
        path = runtime / relative
        if path.is_dir() and (not path.is_symlink()):
            shutil.rmtree(path)
    if target_os == 'windows':
        return
    bin_dir = runtime / 'bin'
    if not bin_dir.is_dir():
        return
    keep = {'python3.14'}
    for path in tuple(bin_dir.iterdir()):
        if path.name not in keep:
            if path.is_dir() and (not path.is_symlink()):
                shutil.rmtree(path)
            else:
                path.unlink()


def build_host_from_standalone(path, row, key, asset, revision):
    expected = asset['digest'].split(':', 1)[1]
    source = ROOT / asset['output']
    if source.stat().st_size != asset['bytes'] or digest(source) != expected:
        raise ValueError('Standalone Python archive is not verified against its release manifest')
    python_version = asset['name'].split('+', 1)[0].removeprefix('cpython-')
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        stage = Path(staging)
        with tarfile.open(source, 'r:gz') as archive:
            for item in archive.getmembers():
                member_path = Path(item.name)
                if member_path.is_absolute() or '..' in member_path.parts:
                    raise ValueError('Unsafe standalone Python archive path')
            archive.extractall(stage, filter='data')
        runtime_source = stage / 'python'
        if not runtime_source.is_dir():
            raise ValueError('Unexpected standalone Python archive layout')
        exe_relative = 'python.exe' if row['os'] == 'windows' else 'bin/python3.14'
        executable = runtime_source / exe_relative
        if not executable.is_file():
            raise ValueError('Standalone Python interpreter is missing')
        header = executable.read_bytes()[:4096]
        if row['os'] == 'windows':
            if header[:2] != b'MZ':
                raise ValueError('Standalone Windows interpreter is not a PE image')
            offset = int.from_bytes(header[60:64], 'little')
            actual = int.from_bytes(executable.read_bytes()[offset + 4:offset + 6], 'little')
            if actual != (43620 if row['architecture'] == 'arm64' else 34404):
                raise ValueError('Standalone Windows CPU architecture mismatch')
        elif row['os'] == 'linux':
            if header[:4] != b'\x7fELF' or int.from_bytes(header[18:20], 'little') != 183:
                raise ValueError('Standalone Linux interpreter is not AArch64 ELF')
        elif row['os'] == 'macos':
            magic = header[:4]
            if magic in {b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf'}:
                if len(header) < 8 or int.from_bytes(header[4:8], 'little') != 16777228:
                    raise ValueError('Standalone macOS interpreter is not ARM64')
            elif magic in {b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'}:
                byteorder = 'big' if magic == b'\xca\xfe\xba\xbe' else 'little'
                count = int.from_bytes(header[4:8], byteorder)
                if count < 1 or count > 32 or len(header) < 8 + count * 20:
                    raise ValueError('Invalid standalone macOS universal binary')
                architectures = [int.from_bytes(header[8 + i * 20:12 + i * 20], byteorder) for i in range(count)]
                if 16777228 not in architectures:
                    raise ValueError('Standalone macOS universal binary has no ARM64 slice')
            else:
                raise ValueError('Standalone macOS interpreter is not a Mach-O image')
        root = stage / 'host'
        root.mkdir()
        runtime = root / 'runtime/python'
        shutil.copytree(runtime_source, runtime, symlinks=False, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'test', 'tests', 'idlelib', 'ensurepip', 'tkinter', 'turtledemo'))
        prune_host_runtime(runtime, row['os'])
        if row['os'] == 'windows':
            launcher = root / 'agent-host.cmd'
            launcher.write_text('@echo off\r\nsetlocal\r\nset "ROOT=%~dp0"\r\nset "PYTHONHOME=%ROOT%runtime\\python"\r\nset "PYTHONPATH=%ROOT%"\r\nset "PYTHONNOUSERSITE=1"\r\nset "SSL_CERT_FILE=%ROOT%certificates\\roots.pem"\r\n"%ROOT%runtime\\python\\python.exe" -B "%ROOT%portable_skill.py" %*\r\n', encoding='ascii')
            executable = runtime / 'python.exe'
        else:
            launcher = root / 'agent-host'
            launcher.write_text('#!/bin/sh\nset -eu\nROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\nexport PYTHONHOME="$ROOT/runtime/python" PYTHONPATH="$ROOT"\nexport PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONSAFEPATH=1\nexport SSL_CERT_FILE="$ROOT/certificates/roots.pem"\nexport LD_LIBRARY_PATH="$PYTHONHOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"\nexport DYLD_FALLBACK_LIBRARY_PATH="$PYTHONHOME/lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"\nexec "$PYTHONHOME/bin/python3.14" -BS "$ROOT/portable_skill.py" "$@"\n', encoding='ascii')
            launcher.chmod(493)
            executable = runtime / 'bin/python3.14'
        if not executable.is_file():
            raise ValueError('Standalone Python interpreter is missing')
        shutil.copy2(ROOT / 'scripts/agent_gateway_session.py', root)
        copy_transport(root)
        shutil.copy2(ROOT / 'agent_host/portable_skill.py', root)
        copy_certificates(root)
        files = {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob('*')) if p.is_file() and (not p.is_symlink())}
        manifest = encode(dict(row, schema='chuanxu-agent-host/v1', python=python_version, source_revision=revision, runtime_source=dict(provider='astral-sh/python-build-standalone', release='20261215', archive=asset['name'], sha256=expected), files=files, offline=True))
        with ZipFile(path, 'x') as output:
            for name in files:
                output.write(root / name, name)
            member(output, 'host.json', manifest)
            member(output, 'host.ed25519', key.sign(b'chuanxu-agent-host/v1\n' + manifest))
    write_sidecar(path, digest(path))


def copy_certificates(root):
    import certifi
    target = root / "certificates/roots.pem"
    target.parent.mkdir()
    shutil.copyfile(certifi.where(), target)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_sidecar(path, value):
    path.with_name(path.name + ".sha256").write_text(value + "  " + path.name + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, help="Directory of four pinned standalone Python archives")
    inputs = parser.parse_args().inputs
    key = Ed25519PrivateKey.generate()
    out = ROOT / "runtime/host"
    out.mkdir(parents=True)
    pub = out / "agent-host.pub"
    pub.write_bytes(base64.urlsafe_b64encode(key.public_key().public_bytes_raw()) + b"\n")
    write_sidecar(pub, digest(pub))
    sources = ["agent_host/portable_skill.py", "agent_host/agent-host", "scripts/agent_gateway_session.py",
               "scripts/lib/transport_policy.py", "skills/task_lineage/SKILL.md", "tools/build_host.py"]
    revision = hashlib.sha256("".join(digest(ROOT / f) for f in sources).encode()).hexdigest()[:40]
    build_skill(out / "Skill-dev.zip", revision, key)

    def row(target):
        system, arch = target.split("-")
        return dict(family="agent-host", api_level=1, version=VERSION, product=None,
                    source_revision=revision, os=system, architecture=arch,
                    filename=f"Host-dev-{target}.zip")

    native = row("linux-x86_64")
    build_host(out / native["filename"], native, key)
    if inputs:
        assets = json.loads((ROOT / "tools/standalone-python-inputs.json").read_text())["assets"]
        for target, triplet in {
            "linux-arm64": "aarch64-unknown-linux-gnu",
            "macos-arm64": "aarch64-apple-darwin",
            "windows-arm64": "aarch64-pc-windows-msvc",
            "windows-x86_64": "x86_64-pc-windows-msvc",
        }.items():
            asset, = [item for item in assets if triplet in item["name"]]
            record = row(target)
            asset = dict(asset, digest="sha256:" + asset["sha256"],
                         output=inputs.resolve() / asset["name"])
            build_host_from_standalone(out / record["filename"], record, key, asset, revision)


if __name__ == "__main__":
    main()
