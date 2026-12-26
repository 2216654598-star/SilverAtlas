# 上游项目与署名

《白银图鉴 / Silver Atlas》是基于以下已开源项目制作的非官方 Windows 本机衍生工具，不是上游官方发行版。

| 项目 | 内容 |
| --- | --- |
| 上游项目 | Gucia Library · 白银之城全收集地图 |
| 作者 | 五号（Hyperlayer，GitHub [@Mercynuonuo](https://github.com/Mercynuonuo)） |
| 上游源码 | https://github.com/Mercynuonuo/gucia-library-map |
| 上游原站 | https://gucia-library.pages.dev/ |
| 参考版本 | v1.0.3，commit `dcf0e7e87e89793ce8ba7c2fa4d2e11be8b2d69c`（2026-12-25） |
| 版权声明 | Copyright (c) 2026 Hyperlayer |
| 上游代码许可 | [木兰宽松许可证第 1 版（MulanPSL-1.0）](LICENSE) |

## 本项目如何使用上游成果

- `research/data.js.txt` 与 `research/indoor-data.js.txt` 是上游公开点位数据和室内数据的快照；2026-12-26 核对时，本地 `data.js` 快照与上游 `main` 分支一致。
- `assets/points.json`、各层底图、图标及 `*.npz` 视觉特征由上游公开数据与地图素材转换生成，转换脚本为 `build_data.py` 和 `indexer.py`。
- 可选的副屏窗口由 `web/` 中的自建 WebView2 外壳打开上游原站，并通过 `web/link.js` 发送位置与已获得标记；上游页面和脚本仍由原站提供。
- Windows 本机地图界面、截图识别预览、图层定位、校准、本地进度读写及相关测试为本项目新增功能。

本项目未获游戏官方或上游作者背书。上游项目名称、站点内容与游戏素材的相关权利归各权利人所有。

## 许可范围

根目录 [LICENSE](LICENSE) 与 [assets/MulanPSL-1.0.txt](assets/MulanPSL-1.0.txt) 为上游 MulanPSL-1.0 许可原文，用于保留上游要求的许可副本与版权声明。

按上游 README 的说明，MulanPSL-1.0 仅覆盖上游列明的原创程序代码。上游的点位、室内、路线、多语言等数据，以及游戏底图、角色图、点位截图、视频、名称、标志、图标和其他美术素材，均不在该代码许可范围内。Leaflet、Remix Icon 等第三方组件使用各自许可证，详见上游的 [THIRD_PARTY_NOTICES.md](https://github.com/Mercynuonuo/gucia-library-map/blob/main/THIRD_PARTY_NOTICES.md)。

本项目新增的 Windows 桌面代码未另行声明开源许可证；本项目也不对第三方数据或素材授予超出其原权利范围的许可。

