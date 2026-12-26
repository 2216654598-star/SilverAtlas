# 白银图鉴 / Silver Atlas

《白银之城》非官方 Windows 本机地图查看工具。支持离线地图、点位筛选与笔记、截图识别预览、进度导入导出，以及可选的 Gucia Library 原站窗口联动。

> 本项目未获游戏官方或地图作者背书。使用前请阅读 [使用说明.txt](使用说明.txt)、[来源与许可.txt](来源与许可.txt) 和 [验证记录.txt](验证记录.txt)。

## 运行

- 系统：Windows x64
- 运行环境：本机已安装 Python 3.14（默认路径 `C:\Python314\pythonw.exe`）、NumPy 和 OpenCV
- 界面依赖：`runtime/` 中随项目提供 PySide6 Essentials 与 shiboken6；`web/` 中随项目提供 WebView2 组件和 `AtlasWeb.exe`

双击根目录的 `白银图鉴.exe` 启动。实时识别默认关闭，首次运行会在本地创建 `state/` 等数据目录。完整操作步骤见 [使用说明.txt](使用说明.txt)。

## 目录

| 路径 | 用途 |
| --- | --- |
| `main.py`、`screen.py`、`vision.py`、`views.py` 等 | 主程序、识别、视图与界面 |
| `assets/` | 图标、底图、特征文件、点位数据及许可文本 |
| `research/` | 构建数据所用的原站公开快照 |
| `runtime/` | PySide6 / shiboken6 运行时依赖 |
| `web/` | 原站联动窗口的源码、可执行文件和 WebView2 依赖 |
| `tests/` | 开发验证脚本 |
| `build_*.ps1`、`build_data.py`、`indexer.py` | 启动器、网页窗口及数据构建脚本 |

`state/`、`存档/`、`预览/` 属于本机进度、备份和截图，已在 `.gitignore` 中排除，不会随仓库上传。

## 数据与许可

地图、图标、点位、截图和攻略等内容主要来自 Gucia Library（© 2026 Hyperlayer），其声明及第三方许可文本见 [来源与许可.txt](来源与许可.txt)、[assets/MulanPSL-1.0.txt](assets/MulanPSL-1.0.txt)、[web/LICENSE.txt](web/LICENSE.txt) 和 [web/NOTICE.txt](web/NOTICE.txt)。本仓库不额外声明对应用代码或第三方素材的再分发许可。

