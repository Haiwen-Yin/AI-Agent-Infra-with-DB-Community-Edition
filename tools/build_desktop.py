"""Build and inspect the three development shells. No release promotion."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tarfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT/'runtime'
TOOLS = ROOT/'runtime/toolchain'
OUT = STATE/'desktop-dev'
LINUX = {
    'linux-x86_64': ('x86_64',62,'/lib64/ld-linux-x86-64.so.2'),
    'linux-arm64': ('aarch64',183,'/lib/ld-linux-aarch64.so.1'),
}


def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def validate_pe(path, *, dll=False):
    data = path.read_bytes()
    offset = struct.unpack_from('<I',data,60)[0]
    signature, machine = struct.unpack_from('<4sH',data,offset)
    flags, magic = struct.unpack_from('<HH',data,offset+22)
    if (data[:2]!=b'MZ' or signature!=b'PE\0\0' or machine!=0x8664 or magic!=0x20b
            or bool(flags & 0x2000)!=dll or not flags & 2):
        raise ValueError('Expected executable x86-64 PE32+')
    if not dll and struct.unpack_from('<H',data,offset+24+68)[0]!=2:
        raise ValueError('Expected Windows GUI subsystem')


def validate_linux(binary, machine, loader):
    data=binary.read_bytes()
    if (data[:6]!=b'\x7fELF\x02\x01' or struct.unpack_from('<HH',data,16)!=(3,machine)
            or not os.access(binary,os.X_OK)):
        raise ValueError('Expected executable little-endian ELF64 PIE for selected CPU')
    info=subprocess.check_output(['readelf','-lW','-d',binary],text=True,env=dict(os.environ,LC_ALL='C'))
    deps=sorted(re.findall(r'Shared library: \[([^\]]+)\]',info))
    if f'Requesting program interpreter: {loader}]' not in info or deps!=['libc.so.6','libdl.so.2','libpthread.so.0']:
        raise ValueError('Unexpected target loader or linked dependencies')
    if any(name in data for name in (b'libwebkit2gtk-4.0.so.37', b'libwebkit2gtk-4.1.so.0', b'WebView2')):
        raise ValueError('Browser engine reference remains in native client')
    return deps


def pack_linux(name, record, scripts_root, mark):
    folder = OUT/name
    (folder/'TARGET').write_text(name+'\n')
    (folder/'Desktop.profile').write_text('new\n')
    for script in ('install.sh','uninstall.sh'):
        (folder/script).write_bytes((scripts_root/script).read_bytes())
        (folder/script).chmod(0o700)
    (folder/mark.name).write_bytes(mark.read_bytes())
    items = ('TARGET', 'Desktop.profile', 'install.sh', 'uninstall.sh', mark.name, 'chuanxu-desktop')
    (folder/'SHA256SUMS').write_text(''.join(sha(folder/f)+'  '+f+'\n' for f in items))
    archive = OUT/f'Chuanxu-Desktop-dev-{name}.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        for f in (*items, 'SHA256SUMS'):
            tar.add(folder/f, arcname=name+'/'+f, recursive=False)
    with tarfile.open(archive) as tar:
        if tar.getnames() != [name+'/'+f for f in (*items,'SHA256SUMS')]:
            raise ValueError('Unexpected archive layout')
        for member in tar:
            f = Path(member.name).name
            if not member.isfile() or bool(member.mode & 0o111) != (f in ('install.sh','uninstall.sh','chuanxu-desktop')):
                raise ValueError('Invalid archive permissions')
            if tar.extractfile(member).read() != (folder/f).read_bytes():
                raise ValueError('Archived file mismatch')
    record['archive_sha256'] = sha(archive)
    archive.with_name(archive.name+'.sha256').write_text(record['archive_sha256']+'  '+archive.name+'\n')


def main(extra_flags=(), scripts_root=ROOT/'desktop', mark=None):
    mark = mark or ROOT/'desktop/chuanxu-mark.svg'
    os.umask(0o077)
    os.chdir(ROOT)
    os.environ.update(TMPDIR=str(ROOT/'runtime/tmp'), ZIG_GLOBAL_CACHE_DIR=str(STATE/'zig-cache'),
                      ZIG_LOCAL_CACHE_DIR=str(STATE/'zig-local'))
    zig='zig'
    if subprocess.check_output([zig,'version'],text=True).strip()!='0.14.1':
        raise ValueError('Use Zig 0.14.1')
    windows=OUT/'windows-x86_64'
    windows.mkdir(parents=True,exist_ok=True)
    resource_object = windows/'chuanxu-resources.res'
    resource = ROOT/'desktop/windows_resources.rc'
    icon = ROOT/'desktop/chuanxu.ico'
    if mark.name == 'opentenbase-mark.png':
        from PIL import Image
        with Image.open(mark) as image:
            image.thumbnail((256, 256))
            square = Image.new('RGBA', (256, 256))
            square.paste(image, ((256-image.width)//2, (256-image.height)//2))
            icon = OUT/'opentenbase.ico'
            square.save(icon, sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
        resource = OUT/'windows_resources.rc'
        resource.write_text('1 ICON "opentenbase.ico"\n')
    subprocess.run([zig,'rc','/:output-format','coff','/:target','X64','/fo',str(resource_object),
                    str(resource)],check=True)
    exe=windows/'ChuanxuDesktop.exe'
    win_flags=[*extra_flags, '-DCX_BUILD_ID="v515"']
    subprocess.run([zig,'cc',*win_flags,'-target','x86_64-windows-gnu','-Idesktop','-I'+str(TOOLS),'-O2','-s',
                    '-Wl,--subsystem,windows','-Wl,--stack,8388608','desktop/windows_native.c','desktop/windows_transport.c',str(resource_object),
                    '-lshell32','-lole32','-luuid','-luser32','-lcrypt32','-lsecur32','-lws2_32',
                    '-lwtsapi32','-lgdi32','-o',exe],check=True)
    validate_pe(exe)
    scripts = ('Install-Desktop.ps1', 'Uninstall-Desktop.ps1')
    for script in scripts:
        (windows/script).write_bytes((scripts_root/script).read_bytes())
    (windows/'Desktop.profile').write_bytes(b'new\n')
    winfiles = (exe.name, *scripts, 'Desktop.profile')
    winzip = OUT/'Chuanxu-Desktop-dev-windows-x86_64.zip'
    with ZipFile(winzip,'w') as archive:
        for item in winfiles:
            archive.write(windows/item, item)
    with ZipFile(winzip) as archive:
        if tuple(archive.namelist()) != winfiles or archive.testzip() is not None:
            raise ValueError('Unexpected Windows desktop archive')
    results={windows.name:dict(format='PE32+ GUI',runtime='Windows system libraries',native='pending-owner',
                              browser_engine=False,source={'windows_native.c':sha(ROOT/'desktop/windows_native.c'),
                              'windows_transport.c':sha(ROOT/'desktop/windows_transport.c'),
                              'windows_resources.rc':sha(resource),icon.name:sha(icon)})}
    linux_flags = [*extra_flags, '-DCX_MARK=' + chr(34) + mark.name + chr(34)]
    for name,(arch,machine,loader) in LINUX.items():
        folder=OUT/name
        folder.mkdir(parents=True,exist_ok=True)
        binary=folder/'chuanxu-desktop'
        subprocess.run([zig,'cc',*linux_flags,'-target',arch+'-linux-gnu.2.28','-Idesktop','-O2','-s','-Wall','-Werror',
                        '-Wno-unused-parameter','-Wno-unused-function','-fPIE','-pie','desktop/linux_native.c','-ldl','-o',binary],check=True)
        deps=validate_linux(binary,machine,loader)
        results[name]=dict(format='ELF64 PIE',loader=loader,needed=deps,runtime='GTK 3 and GIO loaded from system, with libc, libdl and pthread',
                           native='unverified-no-hardware' if arch=='aarch64' else 'separate-smoke-test',browser_engine=False,
                           source={'linux_native.c':sha(ROOT/'desktop/linux_native.c')})
        pack_linux(name, results[name], scripts_root, mark)
    for source in ('test_native_json.c','test_native_client.c'):
        binary=OUT/('test-'+source.removeprefix('test_').removesuffix('.c'))
        subprocess.run([zig,'cc','-Idesktop','-Wall','-Werror',f'desktop/{source}','-o',binary],check=True)
        subprocess.run([binary],check=True)
        binary.unlink()
    for name,record in results.items():
        directory=OUT/name
        files=sorted(p for p in directory.iterdir() if p.is_file() and p.name!='chuanxu-resources.res')
        if {p.name for p in files}!=(set(winfiles)
                if directory==windows else {'chuanxu-desktop','install.sh','uninstall.sh','TARGET','Desktop.profile','SHA256SUMS',mark.name}):
            raise ValueError('Unexpected development files')
        record['files']={p.name:sha(p) for p in files}
    results[windows.name]['archive_sha256'] = sha(winzip)


def build():
    TOOLS.mkdir(parents=True, exist_ok=True)
    (STATE / "tmp").mkdir(exist_ok=True)
    config = json.loads((ROOT / "tools/product.json").read_text())
    title = json.dumps(config["title"], ensure_ascii=False)
    app = json.dumps("\\" + config["profile"], ensure_ascii=True)
    header = TOOLS / "community.h"
    header.write_text(f"""#define COMMUNITY_PORTAL 1
#define CX_COMMUNITY_PRODUCT {title}
#define CX_COMMUNITY_TITLE L{title}
#define CX_COMMUNITY_APP {json.dumps(config["profile"])}
#define CX_COMMUNITY_APP_W L{app}
""")
    test = STATE / "test_site"
    subprocess.run(["cc", "-Wall", "-Werror", ROOT / "desktop/test_site.c", "-o", test], check=True)
    subprocess.run([test], check=True)
    main(["-include", str(header)], ROOT / "desktop", ROOT / "desktop" / config["icon"])


if __name__ == "__main__":
    build()
