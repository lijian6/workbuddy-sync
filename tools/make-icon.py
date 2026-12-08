#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 exe 用的多尺寸图标 assets/workbuddy-sync.ico。

设计
    底：圆角方块，左上蓝(#3B82F6)到右下紫(#7C3AED)的对角渐变 —— 与常见的
        「同步/云」类工具保持同一视觉语汇，深底上白色图形对比度足够。
    形：一圈断开的环形箭头（两段圆弧各自带箭头，顺时针首尾相接），
        表达「双向同步」而不是单向上传。
    小尺寸友好：线宽取画布的 10.7%、环半径 23.4%，16×16 下仍有约 1.7px 线宽，
        箭头also 单独放大，缩到任务栏图标也认得出来。所以不做任何细线描边、
        不做文字 —— 文字在 16px 必然糊成一团。

为什么用 Pillow 画而不是让 AI 出图
    图标要在 16/32/48/64/128/256 六个尺寸都清晰，AI 出图在 16px 基本报废；
    几何图形用 4× 超采样 + LANCZOS 下采样，边缘锐利且完全可复现。

依赖：Pillow（只在生成图标时用，不进运行时依赖，也不进 requirements-exe.txt）

    .build\\venv\\Scripts\\python.exe tools\\make-icon.py
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    sys.exit("need Pillow: .build\\venv\\Scripts\\python.exe -m pip install pillow")

ROOT = Path(__file__).resolve().parent.parent
OUT_ICO = ROOT / "assets" / "workbuddy-sync.ico"
OUT_PNG = ROOT / "assets" / "workbuddy-sync-256.png"

MASTER = 4096          # 4x 超采样画布
SS = MASTER / 1024.0   # 相对设计稿（1024）的比例

# 配色：对角渐变
C_TOPLEFT = (0x3B, 0x82, 0xF6)      # blue-500
C_BOTTOMRIGHT = (0x7C, 0x3A, 0xED)  # violet-600

SIZES = [256, 128, 64, 48, 32, 16]


def lerp(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient(size: int) -> Image.Image:
    """对角渐变。先在小画布上逐像素算，再放大 —— 放大后过渡仍然平滑。"""
    small = 256
    g = Image.new("RGB", (small, small))
    px = g.load()
    for y in range(small):
        for x in range(small):
            px[x, y] = lerp(C_TOPLEFT, C_BOTTOMRIGHT, (x + y) / (2.0 * (small - 1)))
    return g.resize((size, size), Image.LANCZOS)


def rounded_mask(size: int, radius_ratio: float = 0.225) -> Image.Image:
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    r = int(size * radius_ratio)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=255)
    return m


def annulus(cx: float, cy: float, r_in: float, r_out: float, a0: float, a1: float,
            n: int = 260):
    """环形扇区的多边形顶点（角度制，y 向下，角度增大 = 顺时针）。

    为什么不用 draw.line(bufsize=W)：Pillow 的粗线在长弧上会出现明显的锯齿毛边，
    而「外弧正着走 + 内弧倒着走」拼成的多边形边界干净，超采样后边缘锐利。
    """
    import math
    outer, inner = [], []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        ca, sa = math.cos(a), math.sin(a)
        outer.append((cx + r_out * ca, cy + r_out * sa))
        inner.append((cx + r_in * ca, cy + r_in * sa))
    return outer + inner[::-1]


def draw_glyph(img: Image.Image) -> None:
    """白色环形双箭头。坐标按 1024 设计稿写，再整体乘 SS。"""
    import math
    layer = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(layer)

    cx = cy = 512 * SS
    R = 252 * SS              # 环中线半径
    W = 100 * SS              # 线宽（约画布 9.8%，16px 下仍有 1.6px）
    r_in, r_out = R - W / 2, R + W / 2

    # 两段弧：A 从右下起、到右上止；B 从左下起、到左下止。
    # 每段只在「起点」加圆头，终点留给箭头，保证箭头根部与弧身齐平。
    span = 140
    arcs = [(192, 192 + span), (12, 12 + span)]
    for a0, a1 in arcs:
        d.polygon(annulus(cx, cy, r_in, r_out, a0, a1), fill=255)
        a = math.radians(a0)
        px, py = cx + R * math.cos(a), cy + R * math.sin(a)
        r = W / 2
        d.ellipse([px - r, py - r, px + r, py + r], fill=255)

    # 箭头：等腰三角形，底边垂直于切线、略宽于线宽，尖端沿切线伸出。
    # 太宽（>0.9W）在大尺寸下会显得笨重，太窄在小尺寸下又看不出来，取 0.76W。
    head_len = 1.20 * W
    head_half = 0.95 * W
    for _, end_deg in arcs:
        a = math.radians(end_deg)
        ex, ey = cx + R * math.cos(a), cy + R * math.sin(a)
        tx, ty = -math.sin(a), math.cos(a)        # 顺时针切线
        nx, ny = -ty, tx                          # 法线
        bx, by = ex - tx * 0.06 * W, ey - ty * 0.06 * W   # 底边略回缩，与弧身叠住不留缝
        tip = (ex + tx * head_len, ey + ty * head_len)
        p1 = (bx + nx * head_half, by + ny * head_half)
        p2 = (bx - nx * head_half, by - ny * head_half)
        d.polygon([tip, p1, p2], fill=255)

    img.paste((255, 255, 255), (0, 0), layer)


def build_master() -> Image.Image:
    bg = gradient(MASTER)
    img = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    img.paste(bg, (0, 0), rounded_mask(MASTER))
    draw_glyph(img)
    return img


def write_ico(base: Image.Image, path: Path, sizes: list) -> None:
    """自己拼 ICO 容器，不用 Pillow 的 save(sizes=...)。

    Pillow 存 ICO 时对每个尺寸用默认重采样（BICUBIC）从给定图缩，小尺寸会糊；
    这里每个尺寸都从 1024 母版按 LANCZOS 单独缩，再用 PNG 条目打包
    （Vista 以后 ICO 允许直接存 PNG 流，Win7+ 全部支持 32 位带 alpha）。
    """
    import io
    import struct

    blobs = []
    for s in sizes:
        im = base.resize((s, s), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        blobs.append((s, buf.getvalue()))

    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries, body = b"", b""
    for s, data in blobs:
        dim = 0 if s >= 256 else s          # ICO 里 256 记作 0
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        body += data

    path.write_bytes(header + entries + body)


def main() -> None:
    master = build_master()
    base = master.resize((1024, 1024), Image.LANCZOS)

    OUT_ICO.parent.mkdir(parents=True, exist_ok=True)
    write_ico(base, OUT_ICO, SIZES)
    base.resize((256, 256), Image.LANCZOS).save(OUT_PNG, format="PNG")

    print("ico:", OUT_ICO, OUT_ICO.stat().st_size, "bytes")
    print("png:", OUT_PNG, OUT_PNG.stat().st_size, "bytes")
    for s in SIZES:
        print(f"  {s}x{s}")


if __name__ == "__main__":
    main()
