# 白银图鉴 / Silver Atlas

《白银之城》非官方 Windows 本机地图查看工具。支持离线地图、点位筛选与笔记、截图识别预览、进度导入导出，以及可选的 Gucia Library 原站窗口联动。

在「点位」筛选图标后，可到「路线」按当前楼层或视野规划未获得点位。标记后自动推进，路线只表示访问顺序。副屏箭头根据小地图估算朝向。图层开启点击时，左键查看详情，右键快捷标记，重叠点先选择编号。实时识别默认关闭，游戏账号风险无法排除。

本项目基于五号（Hyperlayer）的 [Gucia Library · 白银之城全收集地图](https://github.com/Mercynuonuo/gucia-library-map) 制作。上游项目的原创程序代码采用 [MulanPSL-1.0](LICENSE) 许可；点位、图片、游戏素材等不在该代码许可范围内。

「指引」会在小地图定位成功时锁定最近的未获得目标。移动只更新箭头与距离。默认用 `Ctrl + Alt + G` 确认获得，`Ctrl + Alt + H` 跳过。可自定义按键、拖动预览调整位置，或开启路线联动和目标照片。指引快捷键只在目标显示期间注册。

> 本项目未获游戏官方或地图作者背书。使用前请阅读 [使用说明.txt](使用说明.txt)、[来源与许可.txt](来源与许可.txt) 和 [验证记录.txt](验证记录.txt)。

## 来源与署名

- 上游项目：Gucia Library · 白银之城全收集地图
- 作者：五号（Hyperlayer，GitHub [@Mercynuonuo](https://github.com/Mercynuonuo)）
- 上游源码：https://github.com/Mercynuonuo/gucia-library-map
- 上游原站：https://gucia-library.pages.dev/
- 参考版本：v1.0.3（commit `dcf0e7e`，2026-12-25）
- 版权声明：Copyright (c) 2026 Hyperlayer
- 上游原创程序代码许可：[MulanPSL-1.0](LICENSE)，原文亦见 [assets/MulanPSL-1.0.txt](assets/MulanPSL-1.0.txt)

本项目是独立的非官方 Windows 本机衍生工具：使用上游项目的公开点位、室内数据和地图素材，并将原站网页作为可选的联动窗口；Windows 本机地图、截图识别预览、进度读写及相关桌面实现为本项目新增。上游作者与游戏官方均未对本项目背书。详细说明与许可范围见 [UPSTREAM.md](UPSTREAM.md)。

## 运行

- 系统：Windows x64
- 运行环境：本机已安装 Python 3.14（默认路径 `C:\Python314\pythonw.exe`）、NumPy 和 OpenCV
- 界面依赖：`runtime/` 中随项目提供 PySide6 Essentials 与 shiboken6；`web/` 中随项目提供 WebView2 组件和 `AtlasWeb.exe`

双击根目录的 `白银图鉴.exe` 启动。实时识别默认关闭，首次运行会在本地创建 `state/` 等数据目录。完整操作步骤见 [使用说明.txt](使用说明.txt)。

## 目录

| 路径 | 用途 |
| --- | --- |
| `main.py`、`screen.py`、`vision.py`、`views.py`、`routes.py`、`guidance.py` 等 | 主程序、识别、视图、路线规划与探索指引 |
| `assets/` | 图标、底图、特征文件、点位数据及许可文本 |
| `research/` | 构建数据所用的原站公开快照 |
| `runtime/` | PySide6 / shiboken6 运行时依赖 |
| `web/` | 原站联动窗口的源码、可执行文件和 WebView2 依赖 |
| `tests/` | 开发验证脚本 |
| `build_*.ps1`、`build_data.py`、`indexer.py` | 启动器、网页窗口及数据构建脚本 |

`state/`、`存档/`、`预览/` 属于本机进度、备份和截图，已在 `.gitignore` 中排除，不会随仓库上传。

## 数据与许可

上游 Gucia Library 的原创程序代码采用 MulanPSL-1.0，许可原文见根目录 [LICENSE](LICENSE) 与 [assets/MulanPSL-1.0.txt](assets/MulanPSL-1.0.txt)。按上游 README 的说明，该许可仅覆盖其列明的原创程序代码，不覆盖点位、路线、多语言数据、游戏底图、图标、截图、攻略和第三方组件。

本项目使用的地图、图标、点位、截图和攻略等内容来自 Gucia Library（© 2026 Hyperlayer），相关声明及第三方许可文本见 [来源与许可.txt](来源与许可.txt)、[web/LICENSE.txt](web/LICENSE.txt) 和 [web/NOTICE.txt](web/NOTICE.txt)。本项目不额外声明对应用新增代码或第三方素材的再分发许可。
