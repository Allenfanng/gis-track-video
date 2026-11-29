# -*- coding: utf-8 -*-
"""阿勒泰徒步每日路线 3D 动画 —— Blender 场景构建库 (Blender 5.x)

坐标系: Z 轴向上, X=东, Y=北, 单位米, 原点在 AOI 中心。
地形 Z = (海拔 - min_ele) * EXAG (垂直夸张)。
"""
import json
import math
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

import os
WORK = Path(os.environ.get("GIS_VIDEO_WORK", Path(__file__).resolve().parent / "gis_video_work"))
OUT = Path(os.environ.get("GIS_VIDEO_OUT", Path(__file__).resolve().parent / "gis_video_out"))

GRID = 768            # 地形网格分辨率 (GRID x GRID)
FPS = 30
FRAME_END = 241       # 240 帧 = 8s
SKILL_VERSION = "2.0.0"   # 构建日志会打印; 若与 SKILL.md 版本不符说明用了旧副本

FONT_TITLE = "C:/Windows/Fonts/msyhbd.ttc"
FONT_SUB = "C:/Windows/Fonts/msyh.ttc"

# ---- 风格参数 ----
CAM_MODE = "orbit"    # "orbit"=高空环绕 | "fly"=俯冲沿线飞越(旧版)
# 环绕运镜: ORBIT_AUTO=True 按每天轨迹尺寸/地形起伏自动推算(比例系数取自已确认的
# Day1 版式: R≈7.2×轨迹外接半径, 俯角约13°→山景+路线占画面≥2/3); False 用下面的显式值
ORBIT_AUTO = True
ORBIT_TH0_DEG = 92.75   # 起始方位角(0=东, 90=北, 逆时针为正)
ORBIT_ARC_DEG = 28.0    # 环绕总角度(度, 正=向西转), 越小移动感越轻微
ORBIT_R = 12300.0       # 水平环绕半径(米)
ORBIT_Z_CAM = 3900.0    # 相机绝对高度(米)
ORBIT_LOOK_Z = 1000.0   # 注视点高度(米) — 压低视角, 天空≤1/3, 山景+路线≥2/3
EXAG = 2.0            # 垂直夸张倍数
EXAG_FLAT_BOOST = 4.0  # 平坦地形(相对起伏<FLAT_THRESHOLD)自动改用此值
FLAT_THRESHOLD = 600.0
SUN_ELEV = 20.0       # 太阳高度角(度)
SUN_AZIM = 118.0      # 太阳方位角(度, 北=0 顺时针)
SUN_ENERGY = 3.6
SUN_COLOR = (1.0, 0.78, 0.58)
SKY_STRENGTH = 0.55
FOG_DENSITY_HI = 1.9e-5   # 谷底雾密度
FOG_DENSITY_LO = 2.0e-6
ROUTE_COLOR = (0.95, 0.06, 0.02, 1.0)
ROUTE_EMISSION = 8.0
ROUTE_RADIUS = 14.0       # 轨迹管半径(米)
CAM_LENS = 32.0
CLEARANCE_CAM = 320.0     # 相机离地最小间距
CLEARANCE_TGT = 55.0
TEXT_FADE_END = 35
_ORBIT_R = 12300.0


def log(*a):
    print("[scene]", *a)


def set_input(node, names, value):
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return n
    return None


def load_data(slug):
    d = WORK / slug
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    track = np.array(json.loads((d / "track.json").read_text(encoding="utf-8"))["xy"])
    dem = np.load(d / "dem.npy")
    return meta, track, dem


def resize_np(a, nh, nw):
    """纯 numpy 双线性缩放 (H,W) -> (nh,nw)"""
    H, W = a.shape
    gy = np.clip((np.arange(nh) + 0.5) * H / nh - 0.5, 0, H - 1.001)
    gx = np.clip((np.arange(nw) + 0.5) * W / nw - 0.5, 0, W - 1.001)
    j0 = gy.astype(int); i0 = gx.astype(int)
    j1 = np.minimum(j0 + 1, H - 1); i1 = np.minimum(i0 + 1, W - 1)
    fy = (gy - j0)[:, None]; fx = (gx - i0)[None, :]
    a = a.astype(np.float64)
    top = a[np.ix_(j0, i0)] * (1 - fx) + a[np.ix_(j0, i1)] * fx
    bot = a[np.ix_(j1, i0)] * (1 - fx) + a[np.ix_(j1, i1)] * fx
    return top * (1 - fy) + bot * fy


class Dem:
    """DEM 双线性采样器 (本地米制坐标 -> 原始海拔米)"""

    def __init__(self, dem, ext_x, ext_y):
        self.dem = dem
        self.H, self.W = dem.shape
        self.ext_x, self.ext_y = ext_x, ext_y

    def z(self, x, y):
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64)
        gx = (x + self.ext_x) / (2 * self.ext_x) * (self.W - 1)
        gy = (self.ext_y - y) / (2 * self.ext_y) * (self.H - 1)
        gx = np.clip(gx, 0, self.W - 1.001)
        gy = np.clip(gy, 0, self.H - 1.001)
        i0 = gx.astype(int); j0 = gy.astype(int)
        fx = gx - i0; fy = gy - j0
        d = self.dem
        z = (d[j0, i0] * (1 - fx) * (1 - fy) + d[j0, i0 + 1] * fx * (1 - fy)
             + d[j0 + 1, i0] * (1 - fx) * fy + d[j0 + 1, i0 + 1] * fx * fy)
        return z


def purge_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for blocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials,
                   bpy.data.lights, bpy.data.node_groups, bpy.data.cameras, bpy.data.texts):
        for b in list(blocks):
            if b.users == 0:
                blocks.remove(b)


def build_terrain(dem, meta, tex_path):
    ext_x, ext_y = meta["ext_x"], meta["ext_y"]
    # 降到 GRID 分辨率
    if dem.shape[0] != GRID:
        dem = resize_np(dem, GRID, GRID)
    dem = dem.astype(np.float64)
    zmin = float(dem.min())
    zw = (dem - zmin) * EXAG
    dem_obj = Dem(dem, ext_x, ext_y)

    H = W = GRID
    xs = np.linspace(-ext_x, ext_x, W)
    ys = np.linspace(ext_y, -ext_y, H)          # 行0 = 北
    t0 = time.time()
    verts = np.empty((H * W, 3))
    for j in range(H):
        verts[j * W:(j + 1) * W, 0] = xs
        verts[j * W:(j + 1) * W, 1] = ys[j]
        verts[j * W:(j + 1) * W, 2] = zw[j]
    faces = []
    for j in range(H - 1):
        r0, r1 = j * W, (j + 1) * W
        for i in range(W - 1):
            faces.append((r0 + i, r1 + i, r1 + i + 1, r0 + i + 1))
    mesh = bpy.data.meshes.new("TERRAIN_M")
    mesh.from_pydata(verts.tolist(), [], faces)
    mesh.update()
    mesh.validate()
    obj = bpy.data.objects.new("TERRAIN", mesh)
    bpy.context.scene.collection.objects.link(obj)
    log(f"terrain mesh {H}x{W} in {time.time()-t0:.1f}s, z 0..{zw.max():.0f}m")

    # 材质: 卫星纹理 (Generated 坐标恰好等于网格归一化 XY)
    mat = bpy.data.materials.new("MAT_TERRAIN")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(tex_path))
    tex.interpolation = "Smart"
    tex.extension = "EXTEND"
    co = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(co.outputs["Generated"], tex.inputs["Vector"])
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(tex.outputs["Color"], p.inputs["Base Color"])
    set_input(p, ["Roughness"], 0.96)
    set_input(p, ["Specular IOR Level", "Specular"], 0.12)
    nt.links.new(p.outputs["BSDF"], out.inputs["Surface"])
    obj.data.materials.append(mat)
    return obj, dem_obj, zmin


def make_route_material():
    mat = bpy.data.materials.new("MAT_ROUTE")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = ROUTE_COLOR
    em.inputs["Strength"].default_value = ROUTE_EMISSION
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def build_route(track_xy, dem_obj, zmin, draw_f0, draw_f1):
    """发光轨迹管 + GN 逐渐画出动画"""
    n = len(track_xy)
    xs = track_xy[:, 0]
    ys = track_xy[:, 1]
    zs = dem_obj.z(xs, ys) - zmin
    zs = zs * EXAG + 6.0 * EXAG
    cu = bpy.data.curves.new("ROUTE_C", "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = 1
    sp = cu.splines.new("POLY")
    sp.points.add(n - 1)
    co = np.empty((n, 4))
    co[:, 0] = xs; co[:, 1] = ys; co[:, 2] = zs; co[:, 3] = 1.0
    sp.points.foreach_set("co", co.ravel())
    obj = bpy.data.objects.new("T_ROUTE", cu)
    bpy.context.scene.collection.objects.link(obj)

    # GN: GroupIn -> Trim(End) -> CurveToMesh(Circle) -> SetMaterial -> Out
    ng = bpy.data.node_groups.new("GN_ROUTE", "GeometryNodeTree")
    gin = ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    end_s = ng.interface.new_socket("End", in_out='INPUT', socket_type='NodeSocketFloat')
    end_s.default_value = 1.0
    end_s.min_value = 0.0
    end_s.max_value = 1.0
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    ngon = ng.nodes.new("NodeGroupInput"); ngon.location = (-600, 0)
    ngout = ng.nodes.new("NodeGroupOutput"); ngout.location = (600, 0)
    trim = ng.nodes.new("GeometryNodeTrimCurve"); trim.location = (-350, 0)
    circ = ng.nodes.new("GeometryNodeCurvePrimitiveCircle"); circ.location = (-350, -220)
    c2m = ng.nodes.new("GeometryNodeCurveToMesh"); c2m.location = (-80, 0)
    smat = ng.nodes.new("GeometryNodeSetMaterial"); smat.location = (200, 0)
    circ.inputs["Resolution"].default_value = 12
    circ.inputs["Radius"].default_value = ROUTE_RADIUS
    smat.inputs["Material"].default_value = make_route_material()
    ng.links.new(ngon.outputs["Geometry"], trim.inputs[0])
    ng.links.new(ngon.outputs["End"], trim.inputs[3])      # End (factor)
    ng.links.new(trim.outputs[0], c2m.inputs["Curve"])
    ng.links.new(circ.outputs["Curve"], c2m.inputs["Profile Curve"])
    ng.links.new(c2m.outputs["Mesh"], smat.inputs["Geometry"])
    ng.links.new(smat.outputs["Geometry"], ngout.inputs[0])

    mod = obj.modifiers.new("RouteDraw", "NODES")
    mod.node_group = ng
    ident = end_s.identifier
    sock = getattr(mod.properties.inputs, ident)
    kf_path = f'modifiers["{mod.name}"].properties.inputs.{ident}.value'
    sock.value = 0.0
    obj.keyframe_insert(kf_path, frame=draw_f0)
    sock.value = 1.0
    obj.keyframe_insert(kf_path, frame=draw_f1)
    return obj


def resample(pts, spacing=50.0):
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = cum[-1]
    n = max(int(total / spacing), 8)
    s = np.linspace(0, total, n)
    out = np.stack([np.interp(s, cum, pts[:, k]) for k in range(3)], axis=1)
    return out


def smooth_z(pts, k=13):
    z = pts[:, 2].copy()
    pad = np.pad(z, k // 2, mode="edge")
    z = np.convolve(pad, np.ones(k) / k, mode="valid")
    pts[:, 2] = z
    return pts


def clamp_clearance(pts, dem_obj, zmin, clearance):
    """把每个点抬到离地 clearance 以上"""
    zt = (dem_obj.z(pts[:, 0], pts[:, 1]) - zmin) * EXAG
    pts[:, 2] = np.maximum(pts[:, 2], zt + clearance)
    return pts


def curve_obj_from_points(name, pts):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    co = np.concatenate([pts, np.ones((len(pts), 1))], axis=1)
    sp.points.foreach_set("co", co.ravel())
    obj = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def arc_frac(dense, idx):
    seg = np.linalg.norm(np.diff(dense, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    return float(cum[min(idx, len(cum) - 1)] / cum[-1])


def load_orbit_overrides(slug):
    """可选: <work>/<slug>/orbit.json 覆盖环绕参数, 键: th0/arc/r/z_cam/look_z (度/米)"""
    f = WORK / slug / "orbit.json"
    if f.exists():
        try:
            ov = json.loads(f.read_text(encoding="utf-8"))
            log(f"orbit overrides: {ov}")
            return ov
        except Exception as e:
            log(f"orbit.json 解析失败: {e}")
    return {}


def build_camera_rig_orbit(track_xyz, dem_obj, zmin, meta, dem, R):
    """全程高空全景: 以轨迹中心为圆心做慢速圆周运镜, 恒定高度与距离。
    ORBIT_AUTO=True: 按轨迹尺寸/地形起伏自动推算(R 由 build_all 按同公式算出并传
      给轨迹管半径): 俯角固定 13° → 山景+路线占画面≥2/3; 注视点不超过 0.55×相对起伏
      (否则小轨迹+大山时镜头会看向山顶上方的天空)。
    False: 使用 ORBIT_R/Z_CAM/LOOK_Z 显式值。"""
    if ORBIT_AUTO:
        relief = float(dem.max() - dem.min()) * EXAG
        z_cam = max(2.07 * relief, math.tan(math.radians(13.0)) * R + 0.10 * relief, 500.0)
        look_z = min(max(z_cam - math.tan(math.radians(13.0)) * R, 0.0), 0.55 * relief)
        log(f"orbit auto: R={R:.0f} z_cam={z_cam:.0f} look_z={look_z:.0f} relief={relief:.0f}")
    else:
        R, z_cam, look_z = ORBIT_R, ORBIT_Z_CAM, ORBIT_LOOK_Z
    global _LOOK_Z
    _LOOK_Z = look_z
    ov = load_orbit_overrides(meta["slug"])
    R = ov.get("r", R)
    z_cam = ov.get("z_cam", z_cam)
    look_z = ov.get("look_z", look_z)
    dz = z_cam - look_z

    center = bpy.data.objects.new("ORBIT_CENTER", None)
    center.location = (0.0, 0.0, look_z)
    bpy.context.scene.collection.objects.link(center)

    pivot = bpy.data.objects.new("ORBIT_PIVOT", None)
    pivot.location = (0.0, 0.0, look_z)
    bpy.context.scene.collection.objects.link(pivot)

    cam_data = bpy.data.cameras.new("CAM")
    cam_data.lens = CAM_LENS
    cam_data.clip_start = 1.0
    cam_data.clip_end = 80000
    cam = bpy.data.objects.new("CAMERA", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.parent = pivot                # parent_inverse 单位阵 => 相机局部坐标即 pivot 局部坐标
    cam.location = (R, 0.0, dz)

    # 圆周运镜: 从起始方位角慢速转过总转角
    global _TH0_DEG
    _TH0_DEG = ov.get("th0", ORBIT_TH0_DEG)
    th0 = math.radians(_TH0_DEG)
    arc = math.radians(ov.get("arc", ORBIT_ARC_DEG))
    pivot.rotation_euler = (0.0, 0.0, th0)
    pivot.keyframe_insert("rotation_euler", frame=1, index=2)
    pivot.rotation_euler = (0.0, 0.0, th0 + arc)
    pivot.keyframe_insert("rotation_euler", frame=FRAME_END, index=2)

    tt = cam.constraints.new("TRACK_TO")
    tt.target = center
    tt.track_axis = "TRACK_NEGATIVE_Z"
    tt.up_axis = "UP_Y"
    return cam, center


def build_camera_rig(track_xyz, dem_obj, zmin, meta):
    ext_x, ext_y = meta["ext_x"], meta["ext_y"]
    P = track_xyz                       # (n,3) 世界坐标(含轨迹抬升)
    W, H = ext_x * 2, ext_y * 2
    mid = P.mean(axis=0)
    gx, gy = np.meshgrid(np.linspace(-ext_x, ext_x, 256), np.linspace(ext_y, -ext_y, 256))
    top_z = float(((dem_obj.z(gx.ravel(), gy.ravel()) - zmin) * EXAG).max())
    start, end = P[0], P[-1]
    dir0 = P[min(35, len(P) - 1)] - P[0]
    dir0 = np.array([dir0[0], dir0[1]])
    dir0 /= (np.linalg.norm(dir0) + 1e-9)

    def perp(i, m=30):
        d = P[min(i + m, len(P) - 1)] - P[max(i - m, 0)]
        d = np.array([d[0], d[1]])
        n = np.linalg.norm(d)
        return np.array([-d[1], d[0]]) / (n + 1e-9)

    def at(f):
        return P[int(f * (len(P) - 1))]

    # 相机路径: 高空全景 -> 一路俯冲沿线渐进降高 -> 拉升收尾 (无悬停, 线随镜头画)
    cam_pts = [np.array([mid[0] - 0.10 * W, mid[1] - 1.25 * H, top_z * 1.55 + 450])]
    for f, out_off, up in ((0.10, 700, 850), (0.28, 620, 700), (0.46, 560, 560),
                           (0.64, 520, 470), (0.82, 520, 420)):
        p = at(f)
        pr = perp(int(f * (len(P) - 1)))
        cam_pts.append(p + np.array([pr[0] * out_off, pr[1] * out_off, up]))
    cam_pts.append(end + np.array([500, 700, 950]))
    cam_pts.append(np.array([mid[0] - 0.05 * W, mid[1] + 1.25 * H, top_z * 1.7 + 450]))
    cam_pts = np.array(cam_pts)
    cam_dense = []
    for i in range(len(cam_pts) - 1):
        for t in np.linspace(0, 1, 60, endpoint=(i == len(cam_pts) - 2)):
            cam_dense.append(cam_pts[i] * (1 - t) + cam_pts[i + 1] * t)
    cam_dense = np.array(cam_dense)
    cam_dense = clamp_clearance(cam_dense, dem_obj, zmin, CLEARANCE_CAM)
    cam_dense = smooth_z(cam_dense, 25)
    cam_path = curve_obj_from_points("CAM_PATH", resample(cam_dense, 40))
    frac_b = arc_frac(cam_dense, 60)          # 俯冲结束(到达起点附近)
    frac_c = arc_frac(cam_dense, 60 + 240)    # 拉升开始

    # 注视路径: 场景中心 -> 起点方向 -> 沿线超前注视 -> 收尾中心高空
    tgt_pts = [np.array([0, 0, top_z * 0.9])]
    tgt_pts.append(start + np.array([dir0[0] * 300, dir0[1] * 300, 100]))
    for f in (0.16, 0.34, 0.52, 0.70, 0.88):   # 比相机超前 ~6%, 看向前进方向
        tgt_pts.append(at(f) + np.array([0, 0, 55]))
    tgt_pts.append(end + np.array([0, 0, 70]))
    tgt_pts.append(np.array([0, 0, top_z * 1.05]))
    tgt_pts = np.array(tgt_pts)
    tgt_dense = []
    for i in range(len(tgt_pts) - 1):
        for t in np.linspace(0, 1, 40, endpoint=(i == len(tgt_pts) - 2)):
            tgt_dense.append(tgt_pts[i] * (1 - t) + tgt_pts[i + 1] * t)
    tgt_dense = np.array(tgt_dense)
    tgt_dense = clamp_clearance(tgt_dense, dem_obj, zmin, CLEARANCE_TGT)
    tgt_dense = smooth_z(tgt_dense, 15)
    tgt_path = curve_obj_from_points("TGT_PATH", resample(tgt_dense, 40))
    tf_b = arc_frac(tgt_dense, 40)
    tf_c = arc_frac(tgt_dense, 40 + 160)

    cam_data = bpy.data.cameras.new("CAM")
    cam_data.lens = CAM_LENS
    cam_data.clip_start = 1.0
    cam_data.clip_end = 80000
    cam = bpy.data.objects.new("CAMERA", cam_data)
    bpy.context.scene.collection.objects.link(cam)

    # 分段时间: 1-30 全景俯冲到沿线入口, 30-208 沿线飞越, 208-241 拉升
    fp = cam.constraints.new("FOLLOW_PATH")
    fp.target = cam_path
    fp.use_fixed_location = True     # 5.2: offset_factor 仅在 fixed_location 下生效
    fp.use_curve_follow = False
    for f, v in ((1, 0.0), (30, frac_b), (208, frac_c), (241, 1.0)):
        fp.offset_factor = v
        fp.keyframe_insert("offset_factor", frame=f)

    tgt = bpy.data.objects.new("TGT", None)
    bpy.context.scene.collection.objects.link(tgt)
    ftp = tgt.constraints.new("FOLLOW_PATH")
    ftp.target = tgt_path
    ftp.use_fixed_location = True
    ftp.use_curve_follow = False
    for f, v in ((1, 0.0), (30, tf_b), (208, tf_c), (241, 1.0)):
        ftp.offset_factor = v
        ftp.keyframe_insert("offset_factor", frame=f)

    tt = cam.constraints.new("TRACK_TO")
    tt.target = tgt
    tt.track_axis = "TRACK_NEGATIVE_Z"
    tt.up_axis = "UP_Y"
    return cam, tgt


def sun_vector(elev_deg, azim_deg):
    el, az = math.radians(elev_deg), math.radians(azim_deg)
    return Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))


def build_environment():
    # 阳光
    ld = bpy.data.lights.new("SUN", "SUN")
    ld.energy = SUN_ENERGY
    ld.color = SUN_COLOR
    ld.angle = math.radians(1.2)
    sun = bpy.data.objects.new("SUN", ld)
    sun.rotation_euler = sun_vector(SUN_ELEV, SUN_AZIM).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(sun)

    # 天空
    world = bpy.data.worlds.new("WORLD")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "NISHITA"
    except Exception:
        pass
    sky.sun_elevation = math.radians(SUN_ELEV)
    sky.sun_rotation = math.radians(SUN_AZIM)
    sky.sun_disc = False
    try:
        sky.altitude = 1600
        sky.air_density = 1.0
        sky.dust_density = 2.2
        sky.ozone_density = 1.0
    except Exception:
        pass
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = SKY_STRENGTH
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # 体积雾(随高度衰减)
    ext_x = bpy.context.scene.get("_ext_x", 3000)
    ext_y = bpy.context.scene.get("_ext_y", 3000)
    top = bpy.context.scene.get("_top_z", 1500)
    h = top * 2.8 + 1600
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    me = bpy.data.meshes.new("FOGBOX_M")
    bm.to_mesh(me)
    bm.free()
    fog = bpy.data.objects.new("FOGBOX", me)
    fog.scale = (ext_x * 2 + 9000, ext_y * 2 + 9000, h)
    fog.location = (0, 0, h / 2 - 700)
    bpy.context.scene.collection.objects.link(fog)
    mat = bpy.data.materials.new("MAT_FOG")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    set_input(vol, ["Color"], (0.93, 0.96, 1.0, 1.0))
    set_input(vol, ["Anisotropy"], 0.28)
    co = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(co.outputs["Object"], sep.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -h / 2
    mr.inputs["From Max"].default_value = h / 2
    mr.inputs["To Min"].default_value = FOG_DENSITY_HI
    mr.inputs["To Max"].default_value = FOG_DENSITY_LO
    mr.clamp = True
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    fog.data.materials.append(mat)


def _gcj02_to_wgs84(lon, lat):
    """高德/腾讯坐标(GCJ-02) → GPS(WGS-84), 标准逆变换, 精度~1m"""
    a = 6378245.0
    ee = 0.00669342162296594323

    def tlat(x, y):
        r = -100.0 + 2.0*x + 3.0*y + 0.2*y*y + 0.1*x*y + 0.2*math.sqrt(abs(x))
        r += (20.0*math.sin(6.0*x*math.pi) + 20.0*math.sin(2.0*x*math.pi)) * 2.0/3.0
        r += (20.0*math.sin(y*math.pi) + 40.0*math.sin(y/3.0*math.pi)) * 2.0/3.0
        r += (160.0*math.sin(y/12.0*math.pi) + 320.0*math.sin(y*math.pi/30.0)) * 2.0/3.0
        return r

    def tlon(x, y):
        r = 300.0 + x + 2.0*y + 0.1*x*x + 0.1*x*y + 0.1*math.sqrt(abs(x))
        r += (20.0*math.sin(6.0*x*math.pi) + 20.0*math.sin(2.0*x*math.pi)) * 2.0/3.0
        r += (20.0*math.sin(x*math.pi) + 40.0*math.sin(x/3.0*math.pi)) * 2.0/3.0
        r += (150.0*math.sin(x/12.0*math.pi) + 300.0*math.sin(x/30.0*math.pi)) * 2.0/3.0
        return r

    dlat = tlat(lon - 105.0, lat - 35.0)
    dlon = tlon(lon - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1 - ee * magic * magic
    sq = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((a * (1 - ee)) / (magic * sq) * math.pi)
    dlon = (dlon * 180.0) / (a / sq * math.cos(radlat) * math.pi)
    return lon - dlon, lat - dlat


def _label_mat(name, color, strength=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    set_input(p, ["Emission Color"], (color[0], color[1], color[2], 1.0))
    set_input(p, ["Emission Strength"], strength)
    nt.links.new(p.outputs["BSDF"], out.inputs["Surface"])
    try:
        mat.surface_render_method = "BLENDED"
    except Exception:
        pass
    return mat, p


def _fade_keys(mat, f0, dur=25):
    a = None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            a = n.inputs["Alpha"]
    a.default_value = 0.0
    a.keyframe_insert("default_value", frame=max(1, f0))
    a.default_value = 1.0
    a.keyframe_insert("default_value", frame=max(2, f0 + dur))


def build_place_labels(meta, dem_obj, zmin, cam):
    """地名标注: <work>/<slug>/labels.json
    [{name, lon, lat, style:"callout"|"flat", gcj:bool, dz, font:"kai", fade_start}]
    callout = 地面圆点+垂直指示线+悬浮文字(始终面向相机); flat = 平铺在地形/水面上。
    文字尺寸随环绕半径缩放; 材质纯自发光; 逐个错峰淡入。"""
    lf = WORK / meta["slug"] / "labels.json"
    if not lf.exists():
        log("无 labels.json, 跳过地名标注")
        return
    labels = json.loads(lf.read_text(encoding="utf-8"))
    coslat, (cx, cy) = meta["coslat"], meta["center_merc"]

    def to_local(lon, lat):
        mx = math.radians(lon) * 6378137.0
        my = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137.0
        return (mx - cx) * coslat, (my - cy) * coslat

    size = _ORBIT_R / 70.0           # 单字高(米)
    white = (0.97, 0.99, 1.0)
    fonts = {
        "kai": ["C:/Windows/Fonts/simkai.ttf", "C:/Windows/Fonts/STKAITI.TTF"],
        "hei": [FONT_TITLE, "C:/Windows/Fonts/simhei.ttf"],
    }
    for i, lb in enumerate(labels):
        lon, lat = lb["lon"], lb["lat"]
        if lb.get("gcj"):
            lon, lat = _gcj02_to_wgs84(lon, lat)
        x, y = to_local(lon, lat)
        zt = (dem_obj.z(x, y) - zmin) * EXAG
        style = lb.get("style", "callout")
        fade0 = int(lb.get("fade_start", 55 + 18 * i))
        fkey = lb.get("font", "hei")
        mat, princ = _label_mat(f"MAT_LB_{i}", white if fkey != "kai" else (0.90, 0.99, 1.0), 3.0)
        _fade_keys(mat, fade0)

        cu = bpy.data.curves.new(f"LB_{i}", "FONT")
        cu.body = lb["name"]
        cu.size = size * (1.35 if style == "flat" else 1.0)
        cu.align_x = "CENTER"
        for cand in fonts.get(fkey, fonts["hei"]):
            try:
                cu.font = bpy.data.fonts.load(cand)
                break
            except Exception:
                continue
        ob = bpy.data.objects.new(f"LB_{i}", cu)
        bpy.context.scene.collection.objects.link(ob)
        ob.data.materials.append(mat)
        ob.visible_shadow = False
        ob.rotation_mode = "QUATERNION"
        if style != "flat":
            # 深色描边副本(稍大、稍远离相机), 把文字与移动背景隔离开
            om, op = _label_mat(f"MAT_LB_{i}_ol", (0.03, 0.045, 0.07), 0.5)
            _fade_keys(om, fade0)
            oc = bpy.data.curves.new(f"LB_{i}_ol", "FONT")
            oc.body = lb["name"]
            oc.size = cu.size
            oc.align_x = "CENTER"
            oc.offset = cu.size * 0.09
            for cand in fonts.get(fkey, fonts["hei"]):
                try:
                    oc.font = bpy.data.fonts.load(cand)
                    break
                except Exception:
                    continue
            oob = bpy.data.objects.new(f"LB_{i}_ol", oc)
            bpy.context.scene.collection.objects.link(oob)
            oob.data.materials.append(om)
            oob.visible_shadow = False
            oob.rotation_mode = "QUATERNION"
            oob.parent = ob
            oob.location = (0.0, 0.0, -size * 0.22)   # 本地 -Z = 远离相机

        if style == "flat":
            # 平铺文字: 面朝上微倾向起始机位, 顶边指向远离机位方向(读向正确)
            # 直接用向量构造旋转, 不依赖欧拉角约定
            import mathutils
            cd = mathutils.Vector((math.cos(math.radians(_TH0_DEG)),
                                   math.sin(math.radians(_TH0_DEG)), 0.0))
            f_des = mathutils.Vector((cd.x * 0.42, cd.y * 0.42, 0.91)).normalized()
            t_des = mathutils.Vector((-cd.x * 0.9, -cd.y * 0.9, 0.35)).normalized()
            t_des = (t_des - f_des * t_des.dot(f_des)).normalized()
            r_vec = t_des.cross(f_des)       # right = top × face
            M = mathutils.Matrix(((r_vec.x, t_des.x, f_des.x),
                                  (r_vec.y, t_des.y, f_des.y),
                                  (r_vec.z, t_des.z, f_des.z)))
            ob.rotation_mode = "QUATERNION"
            ob.rotation_quaternion = M.to_quaternion()
            ob.location = (x, y, zt + lb.get("dz", 25.0))
        else:
            # 悬浮文字始终面向相机 + 地面圆点 + 垂直指示线
            hover = zt + lb.get("dz", _ORBIT_R / 28.0)
            ob.location = (x, y, hover)
            tt = ob.constraints.new("TRACK_TO")
            tt.target = cam
            tt.track_axis = "TRACK_Z"      # 文字可读面(+Z)朝向相机, 否则看到镜像
            tt.up_axis = "UP_Y"
            bpy.ops.mesh.primitive_uv_sphere_add(radius=size * 0.16, segments=16, ring_count=8,
                                                 location=(x, y, zt + 6.0))
            dot = bpy.context.active_object
            dot.name = f"LB_{i}_dot"
            dmat, _ = _label_mat(f"MAT_LB_{i}_dot", white, 1.1)
            dot.data.materials.append(dmat)
            dot.visible_shadow = False
            cu2 = bpy.data.curves.new(f"LB_{i}_line", "CURVE")
            cu2.dimensions = "3D"
            sp = cu2.splines.new("POLY")
            sp.points.add(1)
            sp.points[0].co = (x, y, zt + 10.0, 1.0)
            sp.points[1].co = (x, y, hover - size * 0.8, 1.0)
            cu2.bevel_depth = size * 0.05
            lobj = bpy.data.objects.new(f"LB_{i}_line", cu2)
            bpy.context.scene.collection.objects.link(lobj)
            lmat, _ = _label_mat(f"MAT_LB_{i}_lm", white, 0.9)
            cu2.materials.append(lmat)
            lobj.visible_shadow = False


def bake_camera(cam, attached, f0, f1):
    """逐帧烘焙相机及挂载物(字幕)的世界变换, 解除约束/父级。
    字幕由此变成与地点标注同类的世界空间关键帧物体 → 消除父级求值微差导致的抖动。"""
    sc = bpy.context.scene
    cam_mats, att_mats = [], {o.name: [] for o in attached}
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        cam_mats.append(cam.evaluated_get(dg).matrix_world.copy())
        for o in attached:
            att_mats[o.name].append(o.evaluated_get(dg).matrix_world.copy())
    cam.parent = None
    for c in list(cam.constraints):
        cam.constraints.remove(c)
    cam.rotation_mode = "QUATERNION"
    for o in attached:
        o.parent = None
        o.rotation_mode = "QUATERNION"
    sc.frame_set(f0)
    for i, f in enumerate(range(f0, f1 + 1)):
        cam.location = cam_mats[i].to_translation()
        cam.rotation_quaternion = cam_mats[i].to_quaternion()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        for o in attached:
            m = att_mats[o.name][i]
            o.location = m.to_translation()
            o.rotation_quaternion = m.to_quaternion()
            o.keyframe_insert("location", frame=f)
            o.keyframe_insert("rotation_quaternion", frame=f)
    log(f"相机+字幕已逐帧烘焙 {f1-f0+1} 帧(约束/父子已移除)")


def build_texts(meta, cam, dem_obj, zmin):
    """大标题+统计行: 世界空间固定于轨迹中心上空, 朝向固定(起始机位方向)。
    镜头环绕时标题不动 → 自然视差动效; 求值路径与地点标注一致 → 不抖。"""
    size = _ORBIT_R / 45.0
    sub_size = _ORBIT_R / 100.0
    h = int(meta["duration_h"])
    m = int(round((meta["duration_h"] - h) * 60))
    if m == 60:
        h, m = h + 1, 0
    sub = f"{meta['distance_km']:.1f} km · 爬升 {meta['gain_m']} m · {h}小时{m:02d}分"

    tx, ty = 0.0, 0.0
    top_z = (float(dem_obj.dem.max()) - zmin) * EXAG
    title_z = max(_LOOK_Z + _ORBIT_R * 0.15, top_z * 0.62)
    sub_z = title_z - size * 1.6

    # 固定朝向: 面向起始机位方向(直立牌匾式), 镜头环绕 28° 时产生轻微视差
    import mathutils
    yaw = math.radians(_TH0_DEG + 90.0)
    rot = mathutils.Euler((math.radians(90.0), 0.0, yaw), "XYZ").to_quaternion()

    def make_text(name, body, char_h, loc, strength):
        cu = bpy.data.curves.new(name, "FONT")
        cu.body = body
        cu.size = char_h
        cu.align_x = "CENTER"
        for cand in (FONT_TITLE, "C:/Windows/Fonts/simhei.ttf",
                     "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
                     "/System/Library/Fonts/PingFang.ttc"):
            try:
                cu.font = bpy.data.fonts.load(cand)
                break
            except Exception:
                continue
        ob = bpy.data.objects.new(name, cu)
        bpy.context.scene.collection.objects.link(ob)
        mat, princ = _label_mat(f"MAT_{name}", (1.0, 1.0, 1.0), strength)
        _fade_keys(mat, 1, TEXT_FADE_END)
        ob.data.materials.append(mat)
        ob.visible_shadow = False
        ob.location = loc
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = rot
        om, _ = _label_mat(f"MAT_{name}_ol", (0.03, 0.045, 0.07), 0.6)
        _fade_keys(om, 1, TEXT_FADE_END)
        oc = bpy.data.curves.new(f"{name}_ol", "FONT")
        oc.body = body
        oc.size = char_h
        oc.align_x = "CENTER"
        oc.offset = char_h * 0.10
        for cand in (FONT_TITLE, "C:/Windows/Fonts/simhei.ttf"):
            try:
                oc.font = bpy.data.fonts.load(cand)
                break
            except Exception:
                continue
        oob = bpy.data.objects.new(f"{name}_ol", oc)
        bpy.context.scene.collection.objects.link(oob)
        oob.data.materials.append(om)
        oob.visible_shadow = False
        oob.parent = ob
        oob.location = (0.0, 0.0, -char_h * 0.3)   # 沿视线法向略靠后
        return ob

    # 标题: 微微发光(自发光略高于泛光阈值 3.5 → 纯白柔光)
    make_text("TXT_TITLE", f"Day {meta['day']}｜{meta['name']}", size,
              (tx, ty, title_z), 3.8)
    make_text("TXT_SUB", sub, sub_size,
              (tx, ty, sub_z), 3.0)


def setup_render(out_path, preview=False, res=None):
    sc = bpy.context.scene
    try:
        sc.render.engine = "BLENDER_EEVEE"
    except TypeError:
        sc.render.engine = "BLENDER_EEVEE_NEXT"  # Blender 4.2-4.4
    sc.render.resolution_x = 1920 if res is None else res[0]
    sc.render.resolution_y = 1080 if res is None else res[1]
    sc.render.resolution_percentage = 100
    sc.render.fps = FPS
    sc.frame_start = 1
    sc.frame_end = FRAME_END
    sc.render.film_transparent = False
    ee = sc.eevee
    for attr, val in (("taa_render_samples", 64), ("use_raytracing", True),
                      ("use_shadows", True), ("volumetric_end", 30000.0),
                      ("volumetric_samples", 96), ("use_volumetric_shadows", True)):
        try:
            setattr(ee, attr, val)
        except Exception:
            pass
    try:
        ee.volumetric_tile_size = "8"
    except Exception:
        pass
    # 色彩管理
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Punchy"
        sc.view_settings.exposure = 0.35
    except Exception as e:
        log("color mgmt fallback:", e)
    # 合成: 泛光 (5.x: 场景合成节点组, 输出即 Group Output)
    try:
        nt = bpy.data.node_groups.new("COMP_GLOW", "CompositorNodeTree")
        nt.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
        ngout = nt.nodes.new("NodeGroupOutput"); ngout.location = (400, 0)
        rl = nt.nodes.new("CompositorNodeRLayers"); rl.location = (-400, 0)
        gl = nt.nodes.new("CompositorNodeGlare"); gl.location = (0, 0)
        if hasattr(gl, "glare_type"):
            gl.glare_type = "FOG_GLOW"
            gl.quality = "MEDIUM"
        for name, val in (("Threshold", 3.5), ("Strength", 0.3), ("Size", 6), ("Mix", 0.0)):
            if name in gl.inputs:
                gl.inputs[name].default_value = val
        for prop, val in (("threshold", 3.5), ("size", 6), ("mix", 0.0)):
            if hasattr(gl, prop):
                try:
                    setattr(gl, prop, val)
                except Exception:
                    pass
        nt.links.new(rl.outputs["Image"], gl.inputs["Image"])
        nt.links.new(gl.outputs["Image"], ngout.inputs[0])
        sc.compositing_node_group = nt
    except Exception as e:
        log("glare skipped:", e)
    # 输出: PNG 序列 (无头模式不支持 FFMPEG, 由外部 ffmpeg 合成 MP4)
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.compression = 15
    sc.render.filepath = str(OUT / f"frames_{out_path.stem}" / "f")


def build_all(slug, preview=False, still=None, render=False, out_slug=None, res=None):
    t0 = time.time()
    log(f"gis-track-video v{SKILL_VERSION} | CAM_MODE={CAM_MODE} | ORBIT_AUTO={ORBIT_AUTO}"
        f" | (fly=旧版跟随视角, orbit=高空环绕; 若非 v{SKILL_VERSION} 请更新 skill 脚本)")
    out_slug = out_slug or slug
    meta, track_xy, dem = load_data(slug)
    sc = bpy.context.scene
    purge_scene()
    # 平坦地形(沙漠/河谷等)自动加大垂直夸张, 否则起伏不可见
    global EXAG
    raw_relief = float(dem.max() - dem.min())
    if raw_relief * EXAG < FLAT_THRESHOLD:
        EXAG = EXAG_FLAT_BOOST
        log(f"平坦地形(相对起伏 {raw_relief:.0f}m) -> EXAG 提升至 {EXAG}")
    terrain, dem_obj, zmin = build_terrain(dem, meta, WORK / slug / "texture.jpg")
    # 轨迹点(世界坐标, 抬升 60m 悬浮于地形之上 — 高空视角下避免被地形遮挡)
    zs = (dem_obj.z(track_xy[:, 0], track_xy[:, 1]) - zmin) * EXAG + 30 * EXAG
    track_xyz = np.concatenate([track_xy, zs[:, None]], axis=1)

    # 环绕半径与轨迹管半径: 大轨迹用大半径, 管径随距离缩放保证可见
    global ROUTE_RADIUS
    global _ORBIT_R
    orbit_ov = load_orbit_overrides(slug)
    if CAM_MODE == "orbit" and ORBIT_AUTO:
        half_max = float(np.max(np.abs(track_xy[:, :2])))
        orbit_R = min(max(7.2 * half_max, 4500.0), 18000.0)
    else:
        orbit_R = ORBIT_R
    orbit_R = orbit_ov.get("r", orbit_R)
    _ORBIT_R = orbit_R
    ROUTE_RADIUS = max(14.0, orbit_R / 900.0)

    import os
    if os.environ.get("ROUTE_FULL"):
        draw_f0, draw_f1 = 0, 1
    else:
        draw_f0, draw_f1 = 8, 212
    build_route(track_xy, dem_obj, zmin, draw_f0, draw_f1)
    if CAM_MODE == "orbit":
        cam, tgt = build_camera_rig_orbit(track_xyz, dem_obj, zmin, meta, dem, orbit_R)
    else:
        cam, tgt = build_camera_rig(track_xyz, dem_obj, zmin, meta)
    # 环境需要场景尺寸信息
    sc["_ext_x"] = meta["ext_x"]; sc["_ext_y"] = meta["ext_y"]
    gx, gy = np.meshgrid(np.linspace(-meta["ext_x"], meta["ext_x"], 256),
                         np.linspace(meta["ext_y"], -meta["ext_y"], 256))
    sc["_top_z"] = float(((dem_obj.z(gx.ravel(), gy.ravel()) - zmin) * EXAG).max())
    build_environment()
    if os.environ.get("GIS_3D_TITLE"):
        build_texts(meta, cam, dem_obj, zmin)   # 旧式3D标题(默认停用: 大标题改由 ffmpeg drawtext 后期合成, 2D覆盖层构造上零抖动)
    build_place_labels(meta, dem_obj, zmin, cam)
    setup_render(OUT / f"{out_slug}.mp4", preview=preview, res=res)
    sc.camera = cam
    if CAM_MODE == "orbit":
        bake_camera(cam, [], 1, FRAME_END)
        sc.frame_set(1)
    log(f"build done in {time.time()-t0:.1f}s")
    bpy.ops.wm.save_as_mainfile(filepath=str(WORK / f"{out_slug}.blend"))

    if still is not None:
        preview_frames = [int(still)]
        res = (1920, 1080)
    elif preview:
        preview_frames = [1, 48, 120, 190, 241]
        res = (1280, 720)
    else:
        preview_frames, res = None, None

    if preview_frames:
        old = (sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage)
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = "PNG"
        for f in preview_frames:
            sc.frame_set(f)
            sc.render.filepath = str(WORK / f"preview_{slug}_f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
            log(f"preview frame {f} done")
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = old
    if render:
        bpy.ops.render.render(animation=True)
        log("animation rendered ->", OUT / f"{slug}.mp4")
