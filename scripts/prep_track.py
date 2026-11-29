# -*- coding: utf-8 -*-
"""徒步/骑行/越野 GPS 轨迹 -> Blender 3D 动画数据准备（通用脚本）

支持输入: 两步路 KML (gx:Track)、标准 GPX (<trkpt>)
用法:
  python prep_track.py <轨迹文件> <slug> [选项]
  python prep_track.py day1.kml day1 --day 1 --name 托勒海特 --work ./work

产出 (<work>/<slug>/):
  meta.json      统计信息 + 地理参考
  track.json     本地米制坐标轨迹点 [[x,y], ...]
  dem.npy        高程网格 (N x N, 米)
  texture.jpg    卫星影像拼接图
"""
import datetime
import io
import json
import math
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image  # noqa: F401  (mosaic 用)

R_EQ = 6378137.0
TILE_PX = 256

# ---- 可调参数 ----
DEM_Z = 14           # 高程瓦片级别 (AWS terrarium, 最高15)
IMG_Z = 16           # 卫星瓦片级别 (Esri World Imagery)
MARGIN = 0.75        # AOI 外扩比例(相对轨迹范围) — 环绕运镜建议 ≥0.75 防边界穿帮
MARGIN_MIN = 5000.0  # 至少外扩(米)
DEM_GRID = 1024      # 高程网格分辨率
TEXTURE_MAX = 12288  # 纹理最长边
N_THREADS = 12

NS = {
    "kml": "http://www.opengis.net/kml/2.2",
    "gx": "http://www.google.com/kml/ext/2.2",
}


def log(*a):
    print("[prep]", *a)


# ---------------- 轨迹解析 ----------------

def _iso_to_epoch(t):
    t = t.strip()
    try:
        return datetime.datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()
    except ValueError:
        m = re.match(r"(\d+)-(\d+)-(\d+)T(\d+):(\d+):([\d.]+)Z", t)
        if not m:
            return None
        y, mo, d, h, mi, s = m.groups()
        return datetime.datetime(int(y), int(mo), int(d), int(h), int(mi), int(float(s)),
                                 tzinfo=datetime.timezone.utc).timestamp()


def parse_kml(path):
    tree = ET.parse(path)
    doc = tree.getroot().find("kml:Document", NS)

    def cdata(el):
        return (el.text or "").strip() if el is not None else ""

    name = cdata(doc.find("kml:name", NS))
    desc = cdata(doc.find("kml:description", NS))
    meta = {}
    for data in doc.findall("kml:ExtendedData/kml:Data", NS):
        meta[data.get("name")] = cdata(data.find("kml:value", NS))
    track = doc.find(".//gx:Track", NS)
    whens = [cdata(w) for w in track.findall("kml:when", NS)]
    coords = [cdata(c) for c in track.findall("gx:coord", NS)]
    points = []
    for i, c in enumerate(coords):
        parts = c.split()
        if len(parts) < 2:
            continue
        lon, lat = float(parts[0]), float(parts[1])
        ele = float(parts[2]) if len(parts) > 2 else 0.0
        t = _iso_to_epoch(whens[i]) if i < len(whens) else None
        points.append([lon, lat, ele, t])
    return name, desc, meta, points


def parse_gpx(path):
    tree = ET.parse(path)
    root = tree.getroot()
    name_el = root.find(".//trk/name")
    name = name_el.text.strip() if name_el is not None else path.stem
    points = []
    for pt in root.iter():
        if pt.tag.rsplit("}", 1)[-1] != "trkpt":
            continue
        lat = float(pt.get("lat"))
        lon = float(pt.get("lon"))
        ele = 0.0
        t = None
        for child in pt:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "ele" and child.text:
                ele = float(child.text)
            elif tag == "time" and child.text:
                t = _iso_to_epoch(child.text)
        points.append([lon, lat, ele, t])
    return name, "", {}, points


def parse_track(path):
    if path.suffix.lower() == ".kml":
        return parse_kml(path)
    return parse_gpx(path)


def haversine(lon1, lat1, lon2, lat2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


# ---------------- 瓦片下载 ----------------

def merc(lon, lat):
    x = math.radians(lon) * R_EQ
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R_EQ
    return x, y


def tile_range(x0, y0, x1, y1, z):
    ts = 2 * math.pi * R_EQ / (2 ** z)
    tx0 = int(math.floor((x0 + math.pi * R_EQ) / ts))
    tx1 = int(math.floor((x1 + math.pi * R_EQ) / ts))
    ty0 = int(math.floor((math.pi * R_EQ - y1) / ts))
    ty1 = int(math.floor((math.pi * R_EQ - y0) / ts))
    return tx0, ty0, tx1, ty1, ts


def fetch(url):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def fetch_with_fallback(url, fallback_url):
    try:
        return fetch(url)
    except Exception:
        if fallback_url:
            try:
                return fetch(fallback_url)
            except Exception:
                return None
        return None


def download_mosaic(z, x0, y0, x1, y1, ts, url_fn, fb_z):
    nx, ny = x1 - x0 + 1, y1 - y0 + 1
    log(f"下载 z{z} 瓦片 {nx}x{ny}={nx*ny} 张 ...")
    from concurrent.futures import ThreadPoolExecutor
    canvas = np.zeros((ny * TILE_PX, nx * TILE_PX, 3), np.uint8)
    got = 0
    with ThreadPoolExecutor(N_THREADS) as ex:
        jobs = []
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                fb = url_fn(fb_z, tx // 2, ty // 2) if fb_z else None
                jobs.append((tx, ty, ex.submit(fetch_with_fallback, url_fn(z, tx, ty), fb)))
        for tx, ty, fut in jobs:
            data = fut.result()
            if data is None:
                continue
            img = Image.open(io.BytesIO(data)).convert("RGB")
            px, py = (tx - x0) * TILE_PX, (ty - y0) * TILE_PX
            canvas[py:py + TILE_PX, px:px + TILE_PX] = np.asarray(img)
            got += 1
    log(f"成功 {got}/{nx*ny} 张")
    return canvas


def crop_to_aoi(canvas, full_x0, full_y0, tile_size, mx0, mx1, my0, my1):
    ih, iw = canvas.shape[:2]
    cx0 = int(max((mx0 - full_x0) / tile_size * TILE_PX, 0))
    cx1 = int((mx1 - full_x0) / tile_size * TILE_PX)
    cy0 = int(max((full_y0 + ih / TILE_PX * tile_size - my1) / tile_size * TILE_PX, 0))
    cy1 = int((full_y0 + ih / TILE_PX * tile_size - my0) / tile_size * TILE_PX)
    return canvas[cy0:cy1, cx0:cx1]


def resize_np(a, nh, nw):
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


# ---------------- 主流程 ----------------

def main():
    argv = sys.argv[1:]
    if len(argv) < 2:
        print(__doc__)
        sys.exit(1)
    src = Path(argv[0])
    slug = argv[1]
    opts = argv[2:]
    def opt(name, default):
        return opts[opts.index(name) + 1] if name in opts else default
    work = Path(opt("--work", "./gis_video_work"))
    day = opt("--day", "1")
    day_name = opt("--name", slug)
    global MARGIN_MIN
    if "--margin-min" in opts:
        MARGIN_MIN = float(opt("--margin-min", MARGIN_MIN))
    out = work / slug
    out.mkdir(parents=True, exist_ok=True)

    # ---- 1. 解析轨迹 ----
    name, desc, kml_meta, points = parse_track(src)
    lons = np.array([p[0] for p in points])
    lats = np.array([p[1] for p in points])
    eles = np.array([p[2] for p in points])
    times = [p[3] for p in points]
    cum = [0.0]
    for i in range(1, len(points)):
        cum.append(cum[-1] + haversine(points[i-1][0], points[i-1][1], points[i][0], points[i][1]))
    cum = np.array(cum)
    # 高程坏点(<=0) 前后向填充
    last = None
    for i in range(len(eles)):
        if eles[i] > 0:
            last = eles[i]
        elif last is not None:
            eles[i] = last
    nxt = None
    for i in range(len(eles) - 1, -1, -1):
        if eles[i] > 0:
            nxt = eles[i]
        elif nxt is not None:
            eles[i] = nxt
    # 爬升/下降 (KML 自带 ElevationGain/Loss 时优先采用)
    gain = loss = 0.0
    for i in range(1, len(eles)):
        d = eles[i] - eles[i-1]
        if d > 0:
            gain += d
        else:
            loss -= d
    if kml_meta.get("ElevationGain"):
        gain = float(kml_meta["ElevationGain"])
    if kml_meta.get("ElevationLoss"):
        loss = float(kml_meta["ElevationLoss"])
    duration_h = 0.0
    valid_t = [t for t in times if t]
    if len(valid_t) >= 2:
        duration_h = (valid_t[-1] - valid_t[0]) / 3600.0
    log(f"轨迹: {len(points)} 点, {cum[-1]/1000:.2f} km, 海拔 {eles.min():.0f}-{eles.max():.0f} m")

    # 按距离重采样(每 ~8m), 供曲线用
    step = 8.0
    keep = [0]
    for i in range(1, len(points)):
        if cum[i] - cum[keep[-1]] >= step:
            keep.append(i)
    keep.append(len(points) - 1)
    keep = sorted(set(keep))

    # ---- 2. AOI (web mercator) ----
    mx0, mx1 = merc(lons.min(), 0)[0], merc(lons.max(), 0)[0]
    my0, my1 = merc(0, lats.min())[1], merc(0, lats.max())[1]
    coslat = math.cos(math.radians(0.5 * (lats.min() + lats.max())))
    wx, wy = mx1 - mx0, my1 - my0
    pad_x = max(wx * MARGIN, MARGIN_MIN / coslat)
    pad_y = max(wy * MARGIN, MARGIN_MIN / coslat)
    mx0, mx1, my0, my1 = mx0 - pad_x, mx1 + pad_x, my0 - pad_y, my1 + pad_y
    log(f"AOI: {wx/1000*coslat:.1f}x{wy/1000*coslat:.1f} km (+边距)")

    # ---- 3. DEM (AWS terrarium) ----
    dx0, dy0, dx1, dy1, dts = tile_range(mx0, my0, mx1, my1, DEM_Z)
    dem_url = lambda z, tx, ty: f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx}/{ty}.png"
    canvas = download_mosaic(DEM_Z, dx0, dy0, dx1, dy1, dts, dem_url, None)
    h = canvas[..., 0].astype(np.float64) * 256 + canvas[..., 1] + canvas[..., 2] / 256 - 32768
    full_x0 = dx0 * dts - math.pi * R_EQ
    full_y0 = math.pi * R_EQ - (dy0 + canvas.shape[0] / TILE_PX) * dts
    h = crop_to_aoi(h, full_x0, full_y0, dts, mx0, mx1, my0, my1)
    # 水体/无数据区域在 terrarium 里可能是极端无效值(实测低至 -5675m), 用邻近有效高程填充
    bad = h < -100.0
    if bad.any():
        from scipy.ndimage import distance_transform_edt
        idx = distance_transform_edt(bad, return_distances=False, return_indices=True)
        h = h[tuple(idx)]
        log(f"填充无效高程点 {int(bad.sum())} 个")
    h = np.clip(h, -100.0, 9000.0)
    dem = resize_np(h, DEM_GRID, DEM_GRID)
    np.save(out / "dem.npy", dem)
    log(f"DEM: {dem.shape}, {dem.min():.0f}-{dem.max():.0f} m")

    # ---- 4. 卫星影像 (Esri World Imagery) ----
    ix0, iy0, ix1, iy1, its = tile_range(mx0, my0, mx1, my1, IMG_Z)
    img_url = lambda z, tx, ty: f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{ty}/{tx}"
    canvas = download_mosaic(IMG_Z, ix0, iy0, ix1, iy1, its, img_url, IMG_Z - 2)
    full_x0 = ix0 * its - math.pi * R_EQ
    full_y0 = math.pi * R_EQ - (iy0 + canvas.shape[0] / TILE_PX) * its
    crop = crop_to_aoi(canvas, full_x0, full_y0, its, mx0, mx1, my0, my1)
    long_edge = max(crop.shape[:2])
    if long_edge > TEXTURE_MAX:
        s = TEXTURE_MAX / long_edge
        crop = np.asarray(Image.fromarray(crop).resize(
            (int(crop.shape[1] * s), int(crop.shape[0] * s)), Image.LANCZOS))
    Image.fromarray(crop).save(out / "texture.jpg", quality=92)
    log(f"纹理: {crop.shape[1]}x{crop.shape[0]}")

    # ---- 5. 本地米制坐标 + 元数据 ----
    cx, cy = 0.5 * (mx0 + mx1), 0.5 * (my0 + my1)
    ext_x = (mx1 - mx0) * coslat / 2
    ext_y = (my1 - my0) * coslat / 2

    def to_local(lon, lat):
        x, y = merc(lon, lat)
        return (x - cx) * coslat, (y - cy) * coslat

    track_xy = [list(to_local(points[i][0], points[i][1])) for i in keep]
    date_str = ""
    m = re.search(r"(\d{4}-\d{2}-\d{2})", src.name)
    if m:
        date_str = m.group(1)[5:]
    meta = {
        "slug": slug, "day": int(day), "name": day_name,
        "date": date_str,
        "distance_km": round(float(cum[-1]) / 1000, 2),
        "gain_m": int(round(gain)), "loss_m": int(round(loss)),
        "min_ele": round(float(eles.min())), "max_ele": round(float(eles.max())),
        "duration_h": round(duration_h, 2),
        "desc": desc,
        "center_merc": [cx, cy], "coslat": coslat,
        "ext_x": ext_x, "ext_y": ext_y, "dem_grid": DEM_GRID,
        "img_size": [int(crop.shape[1]), int(crop.shape[0])],
        "start_name": kml_meta.get("PosStartName", ""), "end_name": kml_meta.get("PosEndName", ""),
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "track.json").write_text(json.dumps({"xy": track_xy}, ensure_ascii=False), encoding="utf-8")
    log(f"完成 -> {out}")


if __name__ == "__main__":
    main()
