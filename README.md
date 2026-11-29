<sub>🌐 中文 · <a href="README.en.md">English</a></sub>

<div align="center">

# GIS 轨迹 → 3D 地形动画视频

**一条轨迹。三行命令。一部 4K 卫星地形大片。**

*A GPS track in. Three commands. A 4K satellite terrain film.*

![License](https://img.shields.io/badge/License-MIT-green) ![Blender](https://img.shields.io/badge/Blender-4.2%2B%20%2F%205.x-orange) ![Python](https://img.shields.io/badge/Python-3.10%2B-blue) ![ffmpeg](https://img.shields.io/badge/ffmpeg-required-9cf) ![API Key](https://img.shields.io/badge/API%20Key-none-lightgrey)

</div>

把一条 GPS 轨迹（**GPX / KML**，两步路、Strava、佳明导出均可）变成**电影级 3D 地形路线动画**：真实 DEM 高程地形 + Esri 卫星影像贴图 + 谷地大气雾 + 发光轨迹线逐渐画出 + 高德地名标注，左下角 "Day X｜地名 · 里程 · 爬升 · 用时" 大标题由 ffmpeg 后期合成（2D 覆盖层，零抖动），直接输出 4K MP4。

**没有 GUI、没有面板、不需要任何 API Key。** 一个 skill + 三行命令。装给任何 coding agent（Claude Code / Cursor / ZCode…），然后只需一句：

> 「帮我把这条轨迹做成 3D 轨迹视频」

**为什么是 Blender 而不是 web 地图？** Web 地图（Leaflet / MapLibre）只能做平面轨迹动画——这个 skill 用真实高程数据在 Blender 里建出**立体地形**，像拍电影一样给轨迹运镜。它诞生于一个真实的交付项目：新疆阿勒泰 7 天 100km 徒步视频，7 集全部用它直出。这不是 demo，是生产管线。

<div align="center">
<br>

## 展示案例 · 新疆阿勒泰 Day 5 白哈巴

<img src="assets/demo_baihaba_preview.gif" width="86%" alt="GIS 轨迹 3D 地形动画预览"></img>

<sub>▲ 241 帧 / 8 秒环绕镜头，4K 渲染直出 ｜ <a href="https://github.com/Allenfanng/gis-track-video/blob/main/assets/demo_baihaba_1080p.mp4">▶ 播放 1080p 完整版</a> · <a href="https://github.com/Allenfanng/gis-track-video/releases/download/v1.0.0/day5_baihaba_3d_4k.mp4">⬇ 下载 4K 原片（Release）</a></sub>

<br><br>

| **真实 DEM 地形 + 卫星影像** | **发光轨迹 + 3D 地名标注** |
|:---:|:---:|
| ![真实 DEM 地形 + 卫星影像](assets/demo_baihaba_poster.jpg) | ![发光轨迹 + 3D 地名标注](assets/demo_baihaba_still.jpg) |

</div>

---

**目录**：[装上就能用](#装上就能用) · [30 秒上手](#30-秒上手用仓库自带的-day5-示例轨迹) · [能做什么](#能做什么) · [核心机制](#核心机制) · [踩坑清单精选](#踩坑清单精选) · [Limitations](#limitations) · [仓库结构](#仓库结构) · [起源](#起源) · [License](#license)

---

## 装上就能用

### 方式一 · skills CLI

```bash
npx skills add Allenfanng/gis-track-video
```

### 方式二 · git clone

```bash
git clone https://github.com/Allenfanng/gis-track-video.git
```

clone 后把整个目录放进你的 agent skills 目录（`~/.agents/skills/` 或 `~/.claude/skills/`）即可。

### 依赖（无 API Key，全部免费、国内直连实测可用）

| 工具 | 用途 | 检查命令 |
|---|---|---|
| Blender 4.2+ / 5.x | 3D 场景与渲染 | `blender --version` |
| Python 3.10+（numpy / Pillow / scipy） | 数据准备 | `python -c "import numpy, PIL, scipy"` |
| ffmpeg | PNG 序列 → MP4、标题后期合成 | `ffmpeg -version` |

## 30 秒上手（用仓库自带的 Day5 示例轨迹）

```bash
# ① 数据准备：解析轨迹 + 下载高程/卫星瓦片拼接（约 3-5 分钟）
python scripts/prep_track.py example/day5_baihaba.kml day5 --day 5 --name 白哈巴 --work ./work

# ② 3D 渲染：241 帧（先 --preview 30 秒看 5 关键帧，确认后换 --render4k）
GIS_VIDEO_WORK=./work GIS_VIDEO_OUT=./output \
  blender -b --python scripts/run_day.py -- day5 --render4k

# ③ 后期合成大标题（ffmpeg 2D 覆盖层，秒级，零抖动）
python scripts/make_title_overlay.py output/frames_day5_4k output/day5_baihaba_4k.mp4 ./work/day5/meta.json

# ④ 可选：地名标注（编辑 scripts/make_labels.py 顶部 DAYS 规格后重跑 ②）
```

更多玩法（俯冲运镜、单帧、1080p、逐天相机微调 orbit.json、批量多天）见 [SKILL.md](SKILL.md)。

---

## 能做什么

| 能力 | 说明 |
|---|---|
| 🎥 两种运镜 | `orbit` 高空环绕（默认，ORBIT_AUTO 按轨迹自动推算半径/俯角）· `fly` 俯冲沿线飞越 |
| 🎨 手绘简笔画风 | `sketch_style.py` 一键把场景改成墨线纸面风（可选） |
| 📍 地名标注 | 圆点+指示线+悬浮文字（callout）/ 湖面平铺楷体（flat）；高德 POI 自动转换 GCJ-02→WGS-84 并吸附到轨迹 |
| 🎬 大标题 | "Day X｜地名 · 里程 · 爬升 · 用时"，ffmpeg 后期合成，改文字秒级重出 |
| 🌍 数据全自动 | AWS terrarium 高程瓦片 + Esri World Imagery 卫星影像，免 API key，国内网络直连实测可用 |
| 📦 批量多天 | 所有多天共享同一套 CONFIG 保证风格统一，逐天差异用 orbit.json 微调 |
| 4K / 1080p | 4K 2.5–11s/帧（RTX 4070 实测），1080p 约 1.5s/帧 |

## 核心机制

```text
KML / GPX
   │  prep_track.py
   │  · 两步路 KML / 标准 GPX 解析
   │  · AWS terrarium 高程瓦片拼接（1024² DEM）
   │  · Esri World Imagery 卫星影像拼接
   │  · 水体高程无效值自动修复（关键！见踩坑 #1）
   ▼
<work>/<slug>/ : meta.json · track.json · dem.npy · texture.jpg
   │  run_day.py → scene_lib.py
   │  · Blender 5.x 无头渲染：地形 + 发光轨迹管 + 大气雾 + 阳光
   │  · ORBIT_AUTO 自动环绕运镜 / fly 俯冲 / sketch 手绘
   │  · 3D 地名标注（callout / flat）
   ▼
frames_<slug>_<tag>/ PNG 序列
   │  make_title_overlay.py
   │  · ffmpeg drawtext 合成左下角大标题（2D 覆盖层 → 构造上零抖动）
   ▼
day5_baihaba_4k.mp4
```

三个关键设计：

1. **大标题为什么放 ffmpeg 后期，不放 3D 场景** —— 3D 文字的笔画边缘每帧与移动中的地形做抗锯齿混合，高频闪烁是 3D 管线的固有属性；2D 覆盖层构造上零抖动（实测 30 帧差异率 0.1%）。改标题文字/字号/位置只需重跑 ③，秒级。
2. **水体 DEM 修复**：轨迹沿河/湖时，terrarium 高程在水体处是极端负值（实测 −5675m），会把相对起伏撑到 1.6 万米、相机推到 3 万米高空、画面全屏白雾。prep_track 内置最近邻填充+clip，勿破坏。
3. **ORBIT_AUTO**：按轨迹外接半径与地形起伏自动推算环绕半径（R ≈ 7.2×轨迹外接半径，限 4.5–18km）、俯角（约 13°）、注视点高度——不同尺寸的轨迹无需手调都能得到合格构图。

## 踩坑清单精选（全部实战踩过，改代码前先读）

1. **轨迹管必须抬升地形上方约 60m**：贴地 +12m 在高空浅俯角下会被地形自身完全遮挡（近景可见、远景消失，极难排查）。
2. **AOI 必须外扩**：环绕运镜下 DEM 矩形边界会像"垂布"一样穿帮；相机半径可能超出 DEM 半宽 → 画面呈"云海孤岛"沙盘感——用 `--margin-min` 加大。
3. **大标题别放 3D 场景**：见上文核心机制。
4. **Blender 5.x API 坑**：GN 修改器输入要用 `mod.properties.inputs.Socket_X.value`；无头模式无 FFMPEG 输出 → PNG 序列 + 外部 ffmpeg；`bpy.ops.wm.open_mainfile` 在部分后台脚本中静默失败 → 用 CLI 参数打开 .blend。完整清单见 [SKILL.md](SKILL.md)。

## Limitations

- **字体**：标注与标题使用 Windows 字体（雅黑/楷体/黑体，路径硬编码于 `scripts/scene_lib.py` 与 `scripts/make_title_overlay.py`）。macOS/Linux 需改这两个文件里的字体路径。
- **Blender 版本**：脚本按 Blender 5.x API 编写（兼容 4.2+），更老版本不保证。
- **默认镜头**：241 帧 / 8 秒环绕（30fps）。想要更长镜头需改 `scene_lib.py` CONFIG。
- **示例轨迹**：`example/day5_baihaba.kml` 来自作者 2026 年 9 月的真实徒步，欢迎用它复现，也欢迎换成你自己的轨迹。

## 仓库结构

```text
gis-track-video/
├── README.md                  # 中文文档（本文件）
├── README.en.md               # English
├── SKILL.md                   # agent 用的完整 skill 文档（触发词、迭代模式、踩坑清单全量版）
├── scripts/                   # 管线全部代码（6 个脚本）
│   ├── prep_track.py          #   轨迹解析 + DEM/卫星瓦片下载拼接
│   ├── run_day.py             #   Blender 无头渲染入口
│   ├── scene_lib.py           #   场景构建库（CONFIG 全部默认值在此）
│   ├── make_title_overlay.py  #   ffmpeg 后期大标题
│   ├── make_labels.py         #   地名标注模板（含阿勒泰 7 天实战规格作示例）
│   └── sketch_style.py        #   可选手绘简笔画风渲染
├── example/
│   └── day5_baihaba.kml       # Day 5 白哈巴真实轨迹（两步路导出），可直接复现案例
└── assets/
    ├── demo_baihaba_preview.gif # README 内嵌动图（自动播放）
    ├── demo_baihaba_1080p.mp4   # 展示视频（1080p 预览，4K 原片在 Release）
    ├── demo_baihaba_poster.jpg  # 案例海报帧
    └── demo_baihaba_still.jpg   # 案例过程帧
```

## 起源

这个 skill 诞生于 2026 年 9 月的新疆阿勒泰 9 天徒步视频项目。作者在出发前想把 GPS 轨迹做成"卫星影像 3D 地形 + 发光轨迹线"的动画（灵感来自公众号「半夏的蜗牛」的地图视频），本来先做了一个 Leaflet/MapLibre web 地图原型，很快确认 web 地图做不出立体感，于是转向 Blender 全 3D 管线。7 个徒步日的轨迹动画全部由本管线直出并交付，途中踩过的每个坑都沉淀进了 SKILL.md 的踩坑清单——**这个仓库本身就是它自己的最佳案例。**

## License

MIT © 2026 Allenfanng。欢迎自由使用、修改、分发；如果它帮你出过片，欢迎回贴 issue 分享你的作品。
