# auto_cpa_register

这是一个基于 Python 的 ChatGPT 账号自动注册与补量项目，当前发布链已经按“Windows 本地可打包、Linux/macOS 走 GitHub Actions 原生 runner”整理为稳定的三平台桌面发布流程。

专属仓库：

- `https://github.com/lin-han-li/Refer-project_Rigister.git`

## 项目结构

- `ncs_register.py`：主注册脚本，负责注册、OAuth、token 保存与 CPA 上传。
- `auto_scheduler.py`：自动调度器，定时检测账号数量，不足时触发注册。
- `config.json`：运行配置模板。
- `zhuce5_cfmail_accounts.json`：CF 自建邮箱模板。
- `package.json`：统一版本号、作者、发布元数据与打包命令入口。
- `scripts/`：三平台构建、校验、handoff 同步、发布辅助脚本。
- `mac_packaging_handoff/`：由主项目自动同步的 macOS handoff 目录，不再单独维护源码副本。

## 环境要求

- Python 3.11+
- Node.js 24+
- 依赖：`curl_cffi`
- Windows 本地安装包构建额外需要 Inno Setup 6
- Linux `.deb/.rpm` 构建需要 `nfpm`

安装 Python 依赖：

```bash
python -m pip install -r requirements.txt pyinstaller
```

安装 Node.js 依赖：

```bash
npm ci
```

## 日常运行

手动注册：

```bash
python ncs_register.py
```

自动调度：

```bash
python auto_scheduler.py
```

`config.json` 常用字段：

- `mail_provider`：`tempmail_lol` / `duckmail` / `cfmail`
- `proxy`：默认 `http://127.0.0.1:7890`
- `enable_oauth`：是否执行 OAuth 获取 Token
- `oauth_required`：OAuth 失败是否判定注册失败
- `upload_api_url` / `upload_api_token`：CPA 上传接口
- `cpa_upload_every_n`：每成功 N 个账号触发一次 CPA 上传

## 统一发布命令

- `npm run verify:desktop`：最小回归检查
- `npm run dist:win`：只允许在 Windows 主机上构建 Windows 安装包
- `npm run dist:linux`：只允许在 Linux 主机上构建 Linux 产物
- `npm run dist:mac`：只允许在 macOS 主机上构建 macOS 产物
- `npm run sync:handoff`：同步 `mac_packaging_handoff/` 中的关键源码与脱敏模板
- `npm run release:cross-platform`：Windows 本地完成校验与 Windows 打包，然后 push 分支并 push tag，触发 GitHub Actions 原生 runner 构建 Linux/macOS

## 最小回归检查

`npm run verify:desktop` 会执行：

1. `scripts/*.mjs` 的类型检查
2. Python / JSON / PowerShell / shell / Node 脚本语法检查
3. 真实页面文件动态发现式 web 语法检查
4. 纯本地 smoke test：import、配置读取、调度器 stdin 拼装
5. workflow 结构与产物路径检查
6. `mac_packaging_handoff/` 同步状态检查

说明：

- 当前项目没有真实前端页面，所以 web 语法检查会在找不到源页面文件时直接跳过并成功退出。
- 当前项目没有独立的本地 server/helper 源码，但 `curl_cffi` 和 PyInstaller 产物本身就是平台相关原生二进制，所以必须在目标平台原生主机上重新构建。

## Windows 本地打包

Windows 本地是唯一允许直接出 Windows 安装包的主机。

```powershell
npm ci
python -m pip install -r requirements.txt pyinstaller
npm run verify:desktop
npm run dist:win
```

产物输出到：

- `artifacts/windows/*.exe`

兼容旧入口：

- `build_exe.bat`
- `build_installer.bat`

这两个批处理现在都只是转调统一的 `scripts/build-desktop.mjs`。

## 为什么 Linux/macOS 必须走原生 runner

不要在 Windows 上强行交叉构建 Linux/macOS，原因有三点：

1. PyInstaller 产物绑定宿主平台。
2. `curl_cffi` 会把目标平台对应的原生库打进包里。
3. 各平台最终打包工具不同：Windows 用 Inno Setup，Linux 用 `nfpm`，macOS 用 `hdiutil`。

因此发布策略固定为：

- Windows 包：Windows build host / runner
- Linux 包：Linux build host / runner
- macOS 包：macOS build host / runner

## GitHub Actions 触发方式

正式 workflow 位于：

- `.github/workflows/build-desktop.yml`

说明：

- 上面这个路径是“专属仓库根目录”视角。
- 如果你当前还在一个更大的本地父仓库里开发，请先把本项目单独放进 `Refer-project_Rigister` 仓库根目录，再使用发布脚本。

触发方式：

- 手动 `workflow_dispatch`
- push tag：`v*`

推荐从 Windows 发起完整三平台发布：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\release-cross-platform.ps1
```

首次切到专属仓库后，确认远端：

```powershell
git remote set-url origin https://github.com/lin-han-li/Refer-project_Rigister.git
```

这个脚本会：

1. 检查 git 工作区是否干净
2. 检查当前目录本身就是专属仓库根，而不是外层聚合仓库子目录
3. 本地执行 `verify:desktop`
4. 本地构建 Windows 安装包
5. push 当前分支
6. push `v<package.json version>` tag

tag 推上去以后，GitHub Actions 会在原生 runner 上分别构建：

- Windows：便携 `exe` + 安装包 `Setup.exe`
- Linux：便携 `tar.gz` + `.deb` + `.rpm`
- macOS：便携目录镜像 + unsigned `.dmg`

然后自动把它们挂到对应的 GitHub Release。

专属仓库地址：

- `https://github.com/lin-han-li/Refer-project_Rigister.git`

如果你仍然在外层聚合仓库里开发，这个脚本会直接拒绝 push/tag，避免误发到旧仓库。

## 最终用户安装方式

Windows：

- 下载 `artifacts/windows` 对应的 `Setup.exe`
- 运行安装包
- 默认安装到当前用户的本地应用目录

Linux：

- 便携方式：下载 `tar.gz`，解压后执行 `Run_NCS_Register.sh`
- 系统安装方式：安装 `.deb` 或 `.rpm`，然后执行 `ncs-register`
- Linux 系统包的启动器会把运行期数据写到用户目录，而不是写进 `/opt/...` 安装目录

macOS：

- 下载 `.dmg`
- 打开后运行 `NCS_Register_macOS/Run_NCS_Register.command`
- 当前默认是 unsigned / 未公证发布，首次运行需要在系统安全提示中手动放行

## 运行期数据目录

为了兼容 Linux 系统包，发布版现在支持通过环境变量 `NCS_REGISTER_RUNTIME_DIR` 指定运行期输出目录。

- Windows 安装版默认写入 `%LOCALAPPDATA%\\NCS Register`
- macOS 发布版默认写入 `~/Library/Application Support/NCS Register`
- Linux 系统包启动器默认写入 `${XDG_DATA_HOME:-$HOME/.local/share}/ncs-register`

未打包的源码运行仍然保持按源码目录运行，不影响日常调试。

## 安全提醒

- 不要把真实 `upload_api_token`、`duckmail_bearer` 等敏感值提交到仓库
- 发布链会自动生成脱敏后的 `config.json` / `zhuce5_cfmail_accounts.json`
- `mac_packaging_handoff/` 中的配置模板也会同步为脱敏版本

## 当前仍未覆盖的后续能力

- Windows 代码签名
- macOS 签名与 notarization
- 自动更新
- 原生 GUI 外壳

当前阶段优先级是“稳定可发布”，不是“花哨自动化”。现有链路已经保证：

- Windows 本机能直接生成安装包
- Linux/macOS 不在 Windows 上硬打
- tag 发布后能自动把三平台产物挂到 Release
- 打包前有最小回归检查
