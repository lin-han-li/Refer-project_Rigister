# mac_packaging_handoff

这个目录现在是主项目三平台发布链的一个薄包装层，不再单独维护一套源码副本。

要点：

- 主源码与正式打包入口在上级目录。
- 这里的 `ncs_register.py`、`auto_scheduler.py`、`requirements.txt`、`config.json` 等文件由 `npm run sync:handoff` 自动同步或生成。
- macOS 打包脚本只是转调主项目的 `scripts/build-desktop.mjs`，避免 handoff 和主项目分叉。

在 macOS 上使用：

```bash
chmod +x build_macos.sh build_macos_dmg.sh
./build_macos.sh
```

执行后会：

1. 安装主项目所需的 Node/Python 打包依赖。
2. 调用主项目统一的 `dist:mac` 流程。
3. 把生成的 macOS 产物镜像到当前目录的 `dist/` 下。

主要产物：

- `dist/NCS_Register_macOS/`
- `dist/*.dmg`

正式发布和 GitHub Actions 用法请以主项目根目录的 `README.md` 和 `.github/workflows/build-desktop.yml` 为准。
