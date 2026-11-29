# -*- coding: utf-8 -*-
"""Blender 渲染入口（在 Blender 内置 Python 中运行）

用法:
  blender -b --python run_day.py -- <slug> [模式] [参数]
  模式: --preview (720p 关键帧) | --still N (单帧1080p) | --render (1080p全片) | --render4k [tag] (4K全片)

工作目录/产出目录通过环境变量指定（默认在脚本目录下）:
  GIS_VIDEO_WORK  数据目录 (prep_track.py 的 --work)
  GIS_VIDEO_OUT   视频产出目录

示例:
  GIS_VIDEO_WORK=./work GIS_VIDEO_OUT=./out \
    blender -b --python run_day.py -- day1 --render4k
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scene_lib  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
slug = argv[0] if argv else "day1"
mode = argv[1] if len(argv) > 1 else "--preview"
extra = argv[2] if len(argv) > 2 else None

if mode == "--render4k":
    scene_lib.build_all(slug, render=True, out_slug=slug + "_4k" + (extra or ""),
                        res=(3840, 2160))
elif mode == "--still":
    scene_lib.build_all(slug, still=int(extra) if extra else 120)
else:
    scene_lib.build_all(slug, preview=(mode == "--preview"), render=(mode == "--render"))
