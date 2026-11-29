# -*- coding: utf-8 -*-
"""大标题后期合成: 在渲染好的 PNG 序列上用 ffmpeg drawtext 叠加左下角标题(带微发光)。
2D 覆盖层不经过 3D 渲染管线 → 构造上零抖动; 改文字/位置/字号只需重跑本脚本(秒级)。

用法:
  python make_title_overlay.py <frames_dir> <out.mp4> <meta.json> [--scale 1.0]

依赖: ffmpeg, 字体 C:/Windows/Fonts/msyhbd.ttc + msyh.ttc
"""
import json
import subprocess
import sys
from pathlib import Path

FPS = 30
FRAME_END = 241


def fmt_duration(meta):
    h = int(meta["duration_h"])
    m = int(round((meta["duration_h"] - h) * 60))
    if m == 60:
        h, m = h + 1, 0
    return f"{h}小时{m:02d}分"


def main():
    frames_dir = Path(sys.argv[1])
    out_mp4 = Path(sys.argv[2])
    meta = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    scale = 1.0
    if "--scale" in sys.argv:
        scale = float(sys.argv[sys.argv.index("--scale") + 1])

    title = f"Day {meta['day']}｜{meta['name']}"
    stats = f"{meta['distance_km']:.1f} km · 爬升 {meta['gain_m']} m · {fmt_duration(meta)}"

    # 4K 下的排版(左下角); --fs-title / --fs-stats 可覆盖字号
    fs_title = int(100 * scale)
    fs_stats = int(58 * scale)
    if "--fs-title" in sys.argv:
        fs_title = int(float(sys.argv[sys.argv.index("--fs-title") + 1]) * scale)
    if "--fs-stats" in sys.argv:
        fs_stats = int(float(sys.argv[sys.argv.index("--fs-stats") + 1]) * scale)
    x = int(470 * scale)
    y_title = int(1470 * scale)
    y_stats = int(1638 * scale)
    if "--y-title" in sys.argv:
        y_title = int(float(sys.argv[sys.argv.index("--y-title") + 1]) * scale)
    if "--y-stats" in sys.argv:
        y_stats = int(float(sys.argv[sys.argv.index("--y-stats") + 1]) * scale)
    fade = "if(lt(t,0.3),0,min(1,(t-0.3)/0.9))"
    font_b = "C\\:/Windows/Fonts/msyhbd.ttc"
    font_r = "C\\:/Windows/Fonts/msyh.ttc"

    filt = (
        "color=c=black@0.0:s=3840x2160:r=30:d=8.0333[cb];"
        f"[cb]drawtext=fontfile='{font_b}':text='{title}':fontsize={fs_title}:"
        f"fontcolor=white:x={x}:y={y_title}:alpha='{fade}',"
        f"drawtext=fontfile='{font_r}':text='{stats}':fontsize={fs_stats}:"
        f"fontcolor=white:x={x}:y={y_stats}:alpha='{fade}'[txt];"
        "[txt]split=2[tg][ts];"
        "[tg]gblur=sigma=16:steps=2[glow];"
        "[0:v][glow]overlay=format=auto:shortest=1[b1];"
        "[b1][ts]overlay=format=auto[v];"
        "[v]format=yuv420p[out]"
    )
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-framerate", str(FPS), "-i", str(frames_dir / "f%04d.png"),
        "-filter_complex", filt,
        "-map", "[out]",
        "-c:v", "libx264", "-preset", "slow", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"[title-overlay] 完成 -> {out_mp4}")


if __name__ == "__main__":
    main()
