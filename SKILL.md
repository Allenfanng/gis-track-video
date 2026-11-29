---
name: gis-track-video
description: |
  把 GPS 轨迹（GPX/KML，两步路/Strava/佳明等导出）做成电影级 3D 地形路线动画视频：
  真实 DEM 高程地形 + Esri 卫星影像贴图 + 大气雾 + 发光轨迹线逐渐画出 + 高德地名标注，
  大标题由 ffmpeg 后期合成（2D 覆盖层，零抖动），输出 4K/1080p MP4。
  默认高空环绕运镜，也支持俯冲沿线飞越和手绘简笔画风格。
  触发词：轨迹视频、轨迹动画、GPS/GPX/KML 做视频、徒步/骑行/越野路线动画、GIS 视频、
  3D 地形动画、路线片头、卫星影像轨迹、轨迹环绕镜头。
version: 2.0.0
metadata:
  author: Allenfanng
  homepage: https://github.com/Allenfanng
  repository: https://github.com/Allenfanng/gis-track-video
---

# GIS 轨迹 → 3D 地形动画视频

把一条 GPS 轨迹变成"卫星影像 3D 地形 + 发光轨迹线"的电影级动画（公众号"半夏的蜗牛"
风格的动态版）。已在阿勒泰 7 天徒步轨迹（两步路 KML，合计 ~100km）上完整验证并交付。

最终效果：高空俯瞰真实山地（垂直夸张、谷地雾、暖色低角度阳光），红色发光轨迹随镜头
环绕逐渐画出，3D 地名标注（圆点+指示线+悬浮文字/湖面平铺楷体），左下角 "Day X｜地名
· 里程 · 爬升 · 用时" 大标题带微发光（ffmpeg 后期合成）。

## 依赖

| 工具 | 用途 | 检查 |
|---|---|---|
| Blender 4.2+ / 5.x | 3D 场景与渲染 | `blender --version`（脚本自动适配 EEVEE 引擎名） |
| Python 3.10+（numpy、Pillow、scipy） | 数据准备 | `python -c "import numpy, PIL, scipy"` |
| ffmpeg | PNG 序列 → MP4、标题后期合成 | `ffmpeg -version` |

无需 API key：高程用 AWS terrarium 瓦片（免费），影像用 Esri World Imagery（免费）。
国内网络实测均可直连。地名坐标可用高德 MCP 查询（见"地名标注"节）。

## 快速开始（单条轨迹，4 步）

```bash
SKILL=<本skill的scripts目录>
WORK=<数据工作目录>; OUT=<视频产出目录>
mkdir -p "$WORK" "$OUT"

# ① 数据准备：解析轨迹 + 下载高程/卫星瓦片拼接（约3-5分钟）
python "$SKILL/prep_track.py" 轨迹.kml day1 --day 1 --name 地点 --work "$WORK"

# ② 3D 渲染：241 帧 4K PNG 序列（RTX 4070 约 10-40 分钟，不含 3D 标题）
GIS_VIDEO_WORK="$WORK" GIS_VIDEO_OUT="$OUT" \
  blender -b --python "$SKILL/run_day.py" -- day1 --render4k

# ③ 后期合成大标题（2D 覆盖层，秒级，零抖动）
python "$SKILL/make_title_overlay.py" "$OUT/frames_day1_4k" "$OUT/day1_3d_4k.mp4" \
  "$WORK/day1/meta.json"

# ④ 地名标注（可选，需要交互式迭代）
#    编辑 "$SKILL/make_labels.py" 顶部 DAYS 规格（POI 坐标用高德 MCP 查询）后：
python "$SKILL/make_labels.py" && 重跑 ②
```

GPX 同样支持：`python "$SKILL/prep_track.py" track.gpx day1 --work "$WORK"`。

## 迭代模式（改参数秒级-分钟级验证）

**⚠️ 请始终用 skill 目录下的脚本原位运行，不要把脚本复制到项目里再用**——旧副本会导致
运镜退回旧版。自检方法：构建日志第一行必须是
`gis-track-video v2.0.0 | CAM_MODE=orbit | ORBIT_AUTO=True`；
若显示 `CAM_MODE=fly`（俯冲跟随，旧版）或没有版本号 → 用的是旧副本，改用 skill 目录脚本。

| 命令（blender -b --python run_day.py -- slug ...） | 用途 |
|---|---|
| `--preview` | 720p 渲 5 关键帧到 `$WORK/preview_<slug>_f*.png`（约 30 秒） |
| `--still N` | 单帧 1080p |
| `--render` | 1080p 全片 |
| `--render4k [tag]` | 4K 全片（目录 `frames_<slug>_4k[tag]`） |

**改标题文字/字号/位置 → 只重跑 ③（秒级）**；改运镜/地形 → 重跑 ②；改标注 → 重跑 ②。
渲完先 `--preview` 或抽帧自检，再上 4K。

## 运镜/风格配置

**scene_lib.py 顶部 CONFIG 区**（含全部默认值）：

- `CAM_MODE`：`"orbit"`（默认，高空环绕）| `"fly"`（俯冲沿线飞越）
- `ORBIT_AUTO=True`：按每天轨迹尺寸/地形起伏自动推算——
  `R ≈ 7.2×轨迹外接半径`（限 4.5-18km）、俯角约 13°（山景+路线占画面 ≥2/3）、
  注视点 ≤0.55×相对起伏；轨迹管半径随 R 缩放（R/900）
- `ORBIT_TH0_DEG=92.75`（起始方位角，北偏西，阳光正面）、`ORBIT_ARC_DEG=28`（总转角，轻微移动感）
- `EXAG=2.0` 垂直夸张；平坦地形（相对起伏<600m）自动升 `EXAG_FLAT_BOOST=4.0`
- `FOG_DENSITY_HI/LO` 谷地雾；`ROUTE_EMISSION/ROUTE_COLOR/ROUTE_RADIUS`（半径随 R 缩放）

**逐天微调 `<work>/<slug>/orbit.json`**（任意子集覆盖自动值）：
`{"th0":-87, "arc":28, "r":14000, "look_z":700, "z_cam":9450}`
——典型场景：环线被前山遮挡 → 减 r 或压低 look_z；相机在 DEM 外出现"云海孤岛"→
加大 prep 的 `--margin-min`（DEM 半宽必须大于相机 R）。

**大标题（ffmpeg 后期合成，`make_title_overlay.py`）**：
`--fs-title 100 --fs-stats 58 --y-title 1470 --y-stats 1638 --x/--scale`
——左下角、微软雅黑粗体、微发光（模糊副本+screen 混合）、alpha 表达式淡入 0.3-1.2s。
2D 覆盖层不经过 3D 管线 → **构造上零抖动**；改文字/字号/位置秒级重出。

**手绘简笔画风（可选）**：`blender -b <work>/<slug>.blend -P sketch_style.py -- <slug>`

## 地名标注（labels.json）

规格文件 `<work>/<slug>/labels.json`，由 `make_labels.py` 模板生成（按项目改 DAYS 规格）：

```json
[{"name":"观鱼台","lon":86.99,"lat":48.72,"dz":500},
 {"name":"喀纳斯湖","style":"flat","lon":87.01,"lat":48.74,"dz":200}]
```

- `style:"callout"`（默认）：地面圆点 + 垂直指示线 + 悬浮文字（Track-To 面向相机）
- `style:"flat"`：平铺在地形/水面上（向量法构造朝向：面微倾向起始机位、顶边指向远端，
  任何欧拉角手写组合都会镜像/倒置——勿改）
- 字体：`font:"hei"`（默认雅黑粗体）| `"kai"`（楷体）；`dz` 悬浮高度；`fade_start` 淡入帧
- 坐标 `gcj:true` 表示高德坐标（自动转 WGS-84）；锚定到**轨迹实际经过点**比 POI 原始
  坐标更准（高德 POI 常打在道路/入口而非地标本体）
- **注意与后期标题的屏幕位置避让**：先渲一帧 f241 检查标注与标题覆盖层是否重叠，
  重叠则调 labels.json 的 lon/lat 或 dz

## 批量（多天）

每天顺序执行 ①②③（换 slug/--day/--name），`make_labels.py` 的 DAYS 规格逐天列出。
所有天共享同一套 CONFIG，风格统一；逐天差异用 orbit.json 微调。

## 数据规格（prep_track 产出）

`<work>/<slug>/`：`meta.json`（统计+AOI 地理参考）、`track.json`（本地米制坐标，每 8m）、
`dem.npy`（1024² 高程网格，米）、`texture.jpg`（卫星影像，与 DEM 网格一一对应）。
高程 AWS terrarium z14（**水体处有极端负值，脚本已自动最近邻填充+clip**）；
影像 Esri z16（长边上限 12288px；`IMG_Z=17` 更清晰但瓦片数×4）。

## 踩坑清单（全部实战踩过，改代码前先读）

1. **轨迹管必须抬升地形上方约 60m**（`30*EXAG`）：贴地 +12m 在高空浅俯角下会被地形
   自身完全遮挡（近景可见、远景消失，极难排查）。
2. **AOI 外扩**：环绕运镜 `MARGIN≥0.75 / MARGIN_MIN≥5km`，否则斜方位时 DEM 矩形边界
   像"垂布"一样穿帮；**相机 R 可能超出 DEM 半宽**（大轨迹 hit 18k 上限时）→ 画面呈
   "云海孤岛"沙盘感，且会看到模型内侧镂空——用 `--margin-min` 加大（如 12000）。
3. **水体高程无效值（关键！）**：轨迹沿河/湖时 terrarium DEM 在水体处是极端负值
   （实测 −5675m），会把相对起伏撑到 1.6 万米、相机推到 3 万米高空、画面全屏白雾。
   prep_track 已内置修复（<−100m 标记 → 邻近有效值最近邻填充 → clip），勿破坏。
4. **大标题必须在后期合成（make_title_overlay.py），不要放回 3D 场景**：
   3D 文字无论挂相机、世界烘焙还是固定朝向，笔画边缘每帧与移动约 7px 的地形做
   抗锯齿混合 → 高频闪烁是 3D 管线固有属性；2D 覆盖层构造上零抖动（实测 30 帧
   差异率 0.1%）。微发光 = 文字模糊副本 + screen 混合；泛光阈值 3.5 让 3D 发光体
   （轨迹 8）保留光晕而文字级亮度不进 bloom。
5. **Blender 5.x API 坑**（4.x 写法会崩）：
   - GN 修改器输入 `mod.properties.inputs.Socket_X.value`（非 `mod["Socket_X"]`），
     关键帧路径 `modifiers["M"].properties.inputs.Socket_X.value`
   - FollowPath：`offset_factor` 仅在 `use_fixed_location=True` 时生效
   - 合成器：`scene.compositing_node_group` + Group Output（Composite 节点已删除）
   - 无头模式 `image_settings.file_format` 无 FFMPEG → PNG 序列 + 外部 ffmpeg
   - Trim 节点叫 `GeometryNodeTrimCurve`；Freestyle `select_ridge/crease_angle` 已移除，
     `suggestive_contour/contour` 大网格卡死禁用；5.x Action 无 `.fcurves`
   - **`bpy.ops.wm.open_mainfile` 在部分后台脚本中静默失败**（工厂场景+空 filepath）——
     读 .blend 数据用 CLI 参数打开：`blender -b xx.blend --python s.py`（可靠）
   - **重写函数体时若用 `s.index/build_all` 切片替换，会吞掉其后的函数**——替换后必须
     `grep -n "^def "` 核对函数清单完整
6. **轨迹海拔**：KML 海拔在 `gx:coord` 第三列；两步路有 ele=0 坏点（已前后向填充）。
   轨迹 Z 一律采样地形 DEM（与网格一致防 z-fighting），不用 GPS 原始海拔；
   爬升优先用 KML ExtendedData 的 ElevationGain/Loss。
7. **标注文字方向**：FONT 的 Track To 必须 `track_axis="TRACK_Z"`（+Z 可读面朝相机，
   否则镜像）；**平铺标注朝向必须用向量法构造**（face 朝上倾向机位 + top 指向远离
   机位 → 3×3 矩阵 to_quaternion），任何欧拉角手写组合都会镜像或倒置；描边用
   `curve.offset`（放大副本法在长行会行尾重影）。
8. **性能**：4K 渲染 2.5-11s/帧（随俯角/可见细节波动），1080p 约 1.5s/帧；
   `volumetric_end` 必须 ≥ 相机最大视距（默认 30000）。

## 版本记录

- v2.0.0（2026-10）：大标题改 ffmpeg 后期合成（根治抖动）；平铺标注向量法朝向；
  水体高程填充；ORBIT_AUTO 自动环绕参数；orbit.json 逐天覆盖；make_labels 模板；
  --margin-min。已交付阿勒泰 7 天全集（100km/7 天轨迹）。
- v1.x：管线初版（3D 标题、KML only）。
