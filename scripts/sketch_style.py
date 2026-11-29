# -*- coding: utf-8 -*-
"""手绘简笔画风格: 打开已建好的 .blend, 覆盖材质/天空/雾/描边, 渲染 PNG 序列。

用法: blender -b <slug>.blend -P sketch_style.py -- <slug>
"""
import sys
import time
from pathlib import Path

import bpy

import os
OUT = Path(os.environ.get("GIS_VIDEO_OUT", Path(__file__).resolve().parent / "gis_video_out"))
INK = (0.16, 0.13, 0.10, 1.0)
PAPER = (1.0, 0.985, 0.955, 1.0)
ROUTE_SKETCH = (0.85, 0.10, 0.04, 1.0)


def set_input(node, names, value):
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return
    print("[sketch] missing input:", names)


def flat_mat(name, color, emission=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    outn = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    bsdf.inputs["Color"].default_value = color
    nt.links.new(bsdf.outputs["BSDF"], outn.inputs["Surface"])
    return mat


def main():
    slug = sys.argv[sys.argv.index("--") + 1]
    sc = bpy.context.scene
    # 手绘风: 关闭胶片色调映射, 颜色按字面输出
    try:
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.look = "NONE"
        sc.view_settings.exposure = 0.0
    except Exception as e:
        print("[sketch] view transform:", e)

    # ---- 地形: 纸色 + 高程微染色 ----
    terr = bpy.data.objects["TERRAIN"]
    mat = bpy.data.materials.new("MAT_SKETCH_TERRAIN")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    outn = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    co = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.93, 0.885, 0.80, 1.0)    # 谷底 暖纸色
    ramp.color_ramp.elements[1].color = (1.0, 0.995, 0.975, 1.0)    # 山顶 亮纸色
    e = ramp.color_ramp.elements.new(0.55)
    e.color = (0.975, 0.95, 0.90, 1.0)
    nt.links.new(co.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Color"])
    nt.links.new(bsdf.outputs["BSDF"], outn.inputs["Surface"])
    terr.data.materials.clear()
    terr.data.materials.append(mat)

    # ---- 轨迹: 平涂红 ----
    route = bpy.data.objects["T_ROUTE"]
    rmat = bpy.data.materials.new("MAT_SKETCH_ROUTE")
    rmat.use_nodes = True
    nt = rmat.node_tree
    nt.nodes.clear()
    outn = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = ROUTE_SKETCH
    em.inputs["Strength"].default_value = 1.35
    nt.links.new(em.outputs["Emission"], outn.inputs["Surface"])
    route.modifiers[0].node_group.nodes["Set Material"].inputs["Material"].default_value = rmat

    # ---- 天空: 平涂纸色 (压暗让阳光塑形) ----
    world = bpy.context.scene.world
    nt = world.node_tree
    nt.nodes.clear()
    outw = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = PAPER
    bg.inputs["Strength"].default_value = 0.5
    nt.links.new(bg.outputs["Background"], outw.inputs["Surface"])

    # ---- 阳光: 白色柔和加强 ----
    sun = bpy.data.objects["SUN"]
    sun.data.color = (1.0, 0.99, 0.96)
    sun.data.energy = 12.0

    # ---- 删除雾盒 (会被 freestyle 描边且压暗画面) ----
    fog = bpy.data.objects.get("FOGBOX")
    if fog:
        bpy.data.objects.remove(fog, do_unlink=True)

    # ---- 字幕: 墨色 ----
    for name in ("TXT_TITLE", "TXT_SUB"):
        t = bpy.data.objects.get(name)
        if not t:
            continue
        tm = t.data.materials[0]
        tnt = tm.node_tree
        for n in tnt.nodes:
            if n.type == "BSDF_PRINCIPLED":
                n.inputs["Base Color"].default_value = INK
                set_input(n, ["Emission Strength"], 0.0)

    # ---- 关闭泛光合成 ----
    try:
        sc.compositing_node_group = None
    except Exception:
        pass

    # ---- Freestyle 墨线 ----
    sc.render.use_freestyle = True
    vl = bpy.context.view_layer
    fs = vl.freestyle_settings
    while fs.linesets:
        fs.linesets.remove(fs.linesets[0])
    ls = bpy.data.linestyles.new("INK")
    ls.color = INK[:3]
    ls.thickness = 3.2
    lineset = fs.linesets.new("Ink")
    lineset.linestyle = ls
    for attr in ("select_silhouette", "select_crease", "select_border",
                 "select_ridge", "select_valley", "select_contour",
                 "select_suggestive_contour", "select_edge_mark"):
        try:
            setattr(lineset, attr, attr in ("select_silhouette", "select_crease", "select_border"))
        except AttributeError:
            pass

    # ---- 渲染设置 ----
    sc.render.filepath = str(OUT / f"frames_{slug}_sketch" / "f")
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    print(f"[sketch] rendered {time.time()-t0:.0f}s -> {sc.render.filepath}")


main()
