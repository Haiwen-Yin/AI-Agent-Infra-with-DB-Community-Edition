# v5.1.6 源码构建 / Building from source

这是社区版源码。直接安装请在本项目 Releases 下载对应运行包和校验文件，按 README 的部署步骤操作。Desktop 只打开已部署站点的员工 Portal，不能替代服务器。根目录 SKILL.md 是平台指南，独立 Skill 正文在 skills/task_lineage/SKILL.md。

This Community checkout contains platform sources, Portal-only Desktop and the shared Agent Host and Skill. For installation use the release archives. Desktop needs an existing HTTPS Portal. The repository-level SKILL.md describes the platform, not the standalone Skill.

## Linux x86-64

在仓库根目录运行。使用 CPython 3.14（含共享库）、Node.js 24、npm、GCC、binutils。各步骤独立，输出在 runtime/，重复构建前移走对应旧输出。请使用独立 Python 环境，正式签名密钥不随源码提供。

Run from the repository root on Linux x86-64 with shared-library CPython 3.14, Node.js 24, npm, GCC and binutils. Use an isolated Python environment. Each step builds independently under runtime/. Move previous outputs aside before rebuilding.

    python3.14 tools/build_platform.py /path/to/AI-Agent-Infra-with-DB-Community-Edition-v5.1.6.zip

平台构建会校验 tools/product.json 固定的同版 Release ZIP，仅提取 vendor/ 和 platform-runtime/ 中的依赖。前端按锁文件执行 npm ci 和 npm run build，服务端从本仓库源码组装。输出 runtime/platform/ 下的开发 ZIP 和展开目录。可用 scripts/package_guard.py 校验。源码仓库不含第三方运行库，离线构建需预备依赖包和 npm 缓存。

The platform builder requires this project's matching release ZIP for pinned offline dependencies only. It rebuilds the web UI and assembles the Python, SQL and other platform files from source. The development ZIP includes a new file inventory. The development revision is the first 40 hex digits of a SHA-256 input digest.

## Desktop

    zig version
    python3.14 tools/build_desktop.py

将 Zig 0.14.1 放入 PATH。构建使用 Win32 controls 与 Schannel TLS 编译 Windows x86-64，使用 GTK 3 与 GIO 编译 Linux x86-64 和 ARM64。构建会检查地址解析、PE/ELF 架构、依赖及签名输入，并在 runtime/desktop-dev/ 生成未签名开发包。Linux x86-64 的 GTK/GIO 需由目标系统提供。Windows x86-64 和 Linux ARM64 的交叉编译检查不代表实机验证。

Put Zig 0.14.1 on PATH. The build uses Win32 controls and Schannel TLS for Windows x86-64, and GTK 3 plus GIO for Linux x86-64 and ARM64. It checks site parsing, PE/ELF architecture, dependencies and signing inputs, then writes unsigned development packages under runtime/desktop-dev/. Linux GTK/GIO libraries are provided by the target system. Cross-compilation does not establish native Windows or Linux ARM64 execution. Use signed release bundles for deployment.

## Agent Host & Skill

    python3.14 -m pip install cryptography==49.0.0 certifi
    python3.14 tools/build_host.py --inputs /path/to/python-archives
    unzip runtime/host/Host-dev-linux-x86_64.zip -d runtime/local-host
    runtime/local-host/agent-host runtime/host/Skill-dev.zip --public-key-file runtime/host/agent-host.pub

只构建本机 Host 和 Skill 时去掉 --inputs 及其参数。全平台构建需按 tools/standalone-python-inputs.json 下载四个归档并保留文件名。构建使用内存中的临时签名密钥，开发公钥仅适用于本次输出。最后一条命令离线验签，不发起业务请求。两个社区项目共用 Chuanxu-Agent-Host 和 Chuanxu-Agent-Skill，发布包验签前请通过独立渠道确认公钥。

Omit --inputs for the native Host and Skill only. For all five Hosts, download the four named archives listed in tools/standalone-python-inputs.json. Each run creates an ephemeral signing key. The last command checks the development artifacts offline. Authenticate the release public key separately before trusting official downloads.
