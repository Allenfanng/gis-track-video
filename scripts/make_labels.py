# -*- coding: utf-8 -*-
"""地名标注锚点解析模板 —— 按项目修改下方 DAYS 规格后运行。

产出 <work>/<slug>/labels.json, 由 scene_lib.build_place_labels 消费。
锚定策略(可组合):
  {"poi": "名称"}          高德POI(GCJ-02, 坐标填入本文件 AMAP 表)→转WGS-84→吸附最近轨迹点
  {"track_pt": 0.0~1.0}    轨迹弧长比例位置(0=起点, 1=终点)
  {"peak": True}           轨迹 0.4-2.5km 环带内 DEM 最高点(山峰)
  {"lake": True}           最大连通平坦水域质心(湖面)
  可选: off:[东,北]米 偏移 / style:"callout"|"flat" / font:"kai"|"hei" /
        dz 悬浮高度 / fade_start 淡入帧 / rot 平面旋转角
运行前先跑 prep_track.py(需要 dem.npy/track.json/meta.json), 高德坐标用
maps_text_search(列表无坐标)→maps_search_detail(取坐标) 查询, 注意 QPS 串行。
"""
import json
import math
from pathlib import Path

import numpy as np

WORK = Path(__file__).parent
R_EQ = 6378137.0


def gcj_to_wgs(lon, lat):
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


def merc(lon, lat):
    x = math.radians(lon) * R_EQ
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R_EQ
    return x, y


def inv_merc(x, y, cx, cy, coslat):
    mx = x / coslat + cx
    my = y / coslat + cy
    lon = math.degrees(mx / R_EQ)
    lat = math.degrees(2 * math.atan(math.exp(my / R_EQ)) - math.pi / 2)
    return lon, lat


def nearest_track_pt(lon, lat, track):
    """高德POI(GCJ已转WGS) → 最近轨迹点(吸附), 超过3km用原坐标"""
    best = None
    for p in track:
        d = math.hypot(p[0] - lon, p[1] - lat) * 111000 * math.cos(math.radians(lat))
        if best is None or d < best[0]:
            best = (d, p[0], p[1])
    if best and best[0] < 3000:
        return best[1], best[2]
    return lon, lat


def local_to_lonlat(x, y, meta):
    return inv_merc(x, y, meta["center_merc"][0], meta["center_merc"][1], meta["coslat"])


def dem_max_near_track(dem, track, meta, band=(400, 2500)):
    """轨迹周边环带内的DEM最高点(=美丽峰峰顶): 距轨迹 band[0]~band[1] 米"""
    H, W = dem.shape
    ext_x, ext_y = meta["ext_x"], meta["ext_y"]
    best = None
    for j in range(0, H, 2):
        for i in range(0, W, 2):
            x = -ext_x + i / (W - 1) * 2 * ext_x
            y = ext_y - j / (H - 1) * 2 * ext_y
            dmin = 1e18
            for p in track[::12]:
                d = math.hypot(p[0] - x, p[1] - y)
                if d < dmin:
                    dmin = d
            if dmin < band[0] or dmin > band[1]:
                continue
            if best is None or dem[j, i] > best[0]:
                best = (dem[j, i], x, y)
    return best  # (海拔, x, y)


def lake_centroid_near_track(dem, track, meta, ele_lo=1300, ele_hi=1460):
    """湖面识别: 高程在湖面范围内且局部极平坦的像素, 取离轨迹最近的连通中心"""
    from scipy.ndimage import uniform_filter
    sm = uniform_filter(dem, 25)
    flat = (np.abs(dem - sm) < 1.5) & (dem > ele_lo) & (dem < ele_hi)
    H, W = dem.shape
    ext_x, ext_y = meta["ext_x"], meta["ext_y"]
    mid = track[len(track) // 2]
    best = None
    ys, xs = np.where(flat)
    for j, i in zip(ys[::7], xs[::7]):
        x = -ext_x + i / (W - 1) * 2 * ext_x
        y = ext_y - j / (H - 1) * 2 * ext_y
        d = math.hypot(mid[0] - x, mid[1] - y)
        if best is None or d < best[0]:
            best = (d, x, y)
    return best


AMAP = {  # 高德POI (GCJ-02)
    "观鱼台": (86.994539, 48.719765),
    "神仙湾": (87.040845, 48.658992),
    "月亮湾": (87.045764, 48.640995),
    "卧龙湾": (87.054179, 48.621543),
    "禾木村": (87.441603, 48.578273),
}

DAYS = {
    "day2_meilifeng": [
        {"name": "禾木村", "poi": "禾木村"},
        {"name": "美丽峰", "peak": True, "dz": 900},
    ],
    "day3_kanasihu": [
        {"name": "观鱼台", "poi": "观鱼台", "dz": 500},
        {"name": "喀纳斯湖", "lake": True, "style": "flat", "font": "kai", "fade_start": 40},
    ],
    "day4_sanwan": [
        {"name": "神仙湾", "track_pt": 0.0},
        {"name": "月亮湾", "poi": "月亮湾"},
        {"name": "卧龙湾", "poi": "卧龙湾"},
        {"name": "喀纳斯图瓦村", "track_pt": 1.0, "fade_start": 100},
    ],
    "day5_baihaba": [
        {"name": "喀纳斯新村", "track_pt": 0.0},
        {"name": "白哈巴村", "track_pt": 1.0, "fade_start": 110},
    ],
    "day6_huashulin": [
        {"name": "齐巴尔希力克村", "track_pt": 0.0},
    ],
    "day7_eleqisi": [
        {"name": "G331 公路", "track_pt": 0.08, "off": [500, -700], "fade_start": 50},
        {"name": "额尔齐斯河", "track_pt": 0.66, "off": [600, 500], "fade_start": 90},
    ],
}


def main():
    for slug, spec in DAYS.items():
        d = WORK / slug
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        track = json.loads((d / "track.json").read_text(encoding="utf-8"))["xy"]
        dem = np.load(d / "dem.npy")
        out = []
        fi = 0
        for lb in spec:
            o = {"name": lb["name"], "style": lb.get("style", "callout")}
            if lb.get("font"):
                o["font"] = lb["font"]
            if lb.get("fade_start") is not None:
                o["fade_start"] = lb["fade_start"]
            if lb.get("dz") is not None:
                o["dz"] = lb["dz"]
            if "poi" in lb:
                wgs = gcj_to_wgs(*AMAP[lb["poi"]])
                lon, lat = nearest_track_pt(wgs[0], wgs[1], track)
            elif "track_pt" in lb:
                f = lb["track_pt"]
                i = min(int(f * (len(track) - 1)), len(track) - 1)
                lon, lat = local_to_lonlat(track[i][0], track[i][1], meta)
                if lb.get("off"):
                    # 沿轨迹法向偏移(近似: 东/北米制再转回经纬度)
                    mx, my = merc2(lon, lat)
                    mx += lb["off"][0] / meta["coslat"]
                    my += lb["off"][1] / meta["coslat"]
                    lon = math.degrees(mx / R_EQ)
                    lat = math.degrees(2 * math.atan(math.exp(my / R_EQ)) - math.pi / 2)
            elif lb.get("peak"):
                r = dem_max_near_track(dem, track, meta)
                lon, lat = local_to_lonlat(r[1], r[2], meta)
            elif lb.get("lake"):
                r = lake_centroid_near_track(dem, track, meta)
                if r is None:
                    print(f"{slug}: 湖面未识别, 跳过 {lb['name']}")
                    continue
                lon, lat = local_to_lonlat(r[1], r[2], meta)
                o["dz"] = 8
            o["lon"], o["lat"] = round(lon, 6), round(lat, 6)
            out.append(o)
            fi += 1
        (d / "labels.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(slug, "->", [(o["name"], o["lon"], o["lat"]) for o in out])


def merc2(lon, lat):
    x = math.radians(lon) * R_EQ
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R_EQ
    return x, y


if __name__ == "__main__":
    main()
