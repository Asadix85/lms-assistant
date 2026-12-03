#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UImate — Icon Foundry.

آیکون‌های PWA، favicon و apple-touch را فقط با کتابخانهٔ استاندارد پایتون می‌سازد.
هیچ وابستگی خارجی لازم نیست (بدون cairosvg / Pillow / Inkscape).

    python scripts/build_icons.py            # ساخت همه
    python scripts/build_icons.py --force    # بازنویسی فایل‌های موجود
"""
from __future__ import annotations

import math
import re
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "img" / "icons"

# ---------------------------------------------------------------- geometry
ARCH = (
    "M 512 126 C 521 143 535 155 537 171 C 559 173 578 184 584 199 "
    "C 589 212 581 221 570 219 C 561 217 555 213 551 220 C 547 229 550 241 543 253 "
    "C 538 262 530 267 523 271 C 574 283 630 304 674 331 C 682 336 689 341 695 346 "
    "C 698 337 704 332 711 333 C 718 334 722 341 722 351 C 735 360 746 371 754 383 "
    "A 17 17 0 1 0 758 415 C 771 438 779 468 781 505 C 784 562 779 620 769 674 "
    "L 691 688 C 699 634 703 578 700 524 C 697 474 684 431 661 399 "
    "C 634 362 596 334 558 314 C 542 306 526 300 512 296 C 498 300 482 306 466 314 "
    "C 428 334 390 362 363 399 C 340 431 327 474 324 524 C 321 578 325 634 333 688 "
    "L 255 674 C 245 620 240 562 243 505 C 245 468 253 438 266 415 "
    "A 17 17 0 1 0 270 383 C 278 371 289 360 302 351 C 302 341 306 334 313 333 "
    "C 320 332 326 337 329 346 C 335 341 342 336 350 331 C 394 304 450 283 501 271 "
    "C 494 267 486 262 481 253 C 474 241 477 229 473 220 C 469 213 463 217 454 219 "
    "C 443 221 435 212 440 199 C 446 184 465 173 487 171 C 489 155 503 143 512 126 Z"
)
DROP = (
    "M 512 316 C 534 356 566 392 583 424 C 598 452 596 486 574 506 "
    "C 560 519 542 526 528 528 C 524 534 520 540 512 549 C 504 540 500 534 496 528 "
    "C 482 526 464 519 450 506 C 428 486 426 452 441 424 C 458 392 490 356 512 316 Z"
)
PAGE_L = "M 268 704 C 350 700 440 722 508 762 C 501 768 495 773 490 778 C 424 741 344 720 272 720 Z"
PAGE_R = "M 752 690 C 670 686 584 712 518 758 C 526 764 532 770 536 776 C 600 736 676 712 748 710 Z"
BOOK_L = "M 236 762 C 322 738 432 756 512 824 C 430 792 322 780 246 786 Z"
BOOK_R = "M 788 752 C 702 728 592 748 512 824 C 594 786 702 772 778 778 Z"
ORBIT = (
    "M 237 457 C 218.6 466.9 153.1 490 126.8 516.6 C 100.5 543.3 72.9 587.7 79.3 616.9 "
    "C 85.7 646.1 122 676.4 165.3 691.6 C 208.6 706.9 274 711.1 339.3 708.4 "
    "C 404.6 705.7 486.2 693 557.3 675.2 C 628.4 657.5 706.7 630.2 765.7 601.9 "
    "C 824.7 573.7 880.3 539.5 911.4 505.7 C 942.5 471.9 956.8 426.8 952.3 399.2 "
    "C 947.9 371.6 917.3 351 884.7 340 C 852.2 329 778.3 334.2 757 333 "
    "C 776.4 338.8 847.2 355.4 873.3 368 C 899.4 380.6 912.8 391.4 913.7 408.8 "
    "C 914.6 426.2 906.8 447.8 878.6 472.3 C 850.4 496.9 800 530.7 744.3 556.1 "
    "C 688.7 581.5 612.6 607.9 544.7 624.8 C 476.8 641.7 397.7 654 336.7 657.6 "
    "C 275.7 661.2 215 654.8 178.7 646.4 C 142.4 638 124 625.3 118.7 607.1 "
    "C 113.5 588.9 127.5 562.4 147.2 537.4 C 166.9 512.4 222 470.4 237 457 Z"
)
SHAPES = [
    (ARCH, "ink"), (DROP, "teal"), (PAGE_L, "teal"), (PAGE_R, "teal"),
    (BOOK_L, "ink"), (BOOK_R, "ink"), (ORBIT, "teal"),
]
# مرکز و اندازهٔ کادر محتوای نشان (برای وسط‌چینی دقیق روی کاشی)
CX, CY, SPAN = 516.0, 475.0, 876.0

PALETTES = {
    "brand": {"ink": (21, 58, 96), "teal": (51, 185, 199)},
    "tile": {"ink": (255, 255, 255), "teal": (79, 208, 221)},
}


# ---------------------------------------------------------------- path flatten
def _arc(p0, p1, rx, ry, rot, laf, sf, steps):
    x1, y1 = p0
    x2, y2 = p1
    if rx == 0 or ry == 0:
        return [p1]
    phi = math.radians(rot)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cp * dx + sp * dy
    y1p = -sp * dx + cp * dy
    rx, ry = abs(rx), abs(ry)
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    co = math.sqrt(max(0.0, num / den)) if den else 0.0
    if laf == sf:
        co = -co
    cxp = co * rx * y1p / ry
    cyp = -co * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2.0
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2.0
    a1 = math.atan2((y1p - cyp) / ry, (x1p - cxp) / rx)
    a2 = math.atan2((-y1p - cyp) / ry, (-x1p - cxp) / rx)
    da = a2 - a1
    if not sf and da > 0:
        da -= 2 * math.pi
    if sf and da < 0:
        da += 2 * math.pi
    n = max(6, int(steps * abs(da) / (math.pi / 2)))
    out = []
    for k in range(1, n + 1):
        t = a1 + da * k / n
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        out.append((cp * ex - sp * ey + cx, sp * ex + cp * ey + cy))
    return out


def flatten(d: str, steps: int = 26):
    toks = re.findall(r"[MLCAZ]|-?\d*\.?\d+", d)
    polys, pts = [], []
    cur = start = (0.0, 0.0)
    i = 0
    while i < len(toks):
        c = toks[i]
        if c == "M":
            if pts:
                polys.append(pts)
            cur = start = (float(toks[i + 1]), float(toks[i + 2]))
            pts = [cur]
            i += 3
        elif c == "L":
            cur = (float(toks[i + 1]), float(toks[i + 2]))
            pts.append(cur)
            i += 3
        elif c == "C":
            p0 = cur
            p1 = (float(toks[i + 1]), float(toks[i + 2]))
            p2 = (float(toks[i + 3]), float(toks[i + 4]))
            p3 = (float(toks[i + 5]), float(toks[i + 6]))
            for k in range(1, steps + 1):
                t = k / steps
                u = 1 - t
                a, b, cc, dd = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
                pts.append((a * p0[0] + b * p1[0] + cc * p2[0] + dd * p3[0],
                            a * p0[1] + b * p1[1] + cc * p2[1] + dd * p3[1]))
            cur = p3
            i += 7
        elif c == "A":
            rx, ry, rot = float(toks[i + 1]), float(toks[i + 2]), float(toks[i + 3])
            laf, sf = int(float(toks[i + 4])), int(float(toks[i + 5]))
            end = (float(toks[i + 6]), float(toks[i + 7]))
            pts.extend(_arc(cur, end, rx, ry, rot, laf, sf, steps))
            cur = end
            i += 8
        elif c == "Z":
            if pts:
                polys.append(pts)
                pts = []
            cur = start
            i += 1
        else:
            i += 1
    if pts:
        polys.append(pts)
    return polys


FLAT = [(flatten(d), role) for d, role in SHAPES]


# ---------------------------------------------------------------- raster
def _edges(polys, scale, ox, oy):
    e = []
    for poly in polys:
        n = len(poly)
        for k in range(n):
            x0, y0 = poly[k]
            x1, y1 = poly[(k + 1) % n]
            X0, Y0 = x0 * scale + ox, y0 * scale + oy
            X1, Y1 = x1 * scale + ox, y1 * scale + oy
            if Y0 == Y1:
                continue
            if Y0 > Y1:
                X0, Y0, X1, Y1 = X1, Y1, X0, Y0
            e.append((Y0, Y1, X0, (X1 - X0) / (Y1 - Y0)))
    e.sort(key=lambda t: t[0])
    return e


def _coverage(edges, W):
    cov = bytearray(W * W)
    active, ei, n = [], 0, len(edges)
    ceil = math.ceil
    for y in range(W):
        yc = y + 0.5
        while ei < n and edges[ei][0] <= yc:
            active.append(edges[ei])
            ei += 1
        if active:
            active = [e for e in active if e[1] > yc]
        if not active:
            continue
        xs = sorted(e[2] + (yc - e[0]) * e[3] for e in active)
        row = y * W
        for k in range(0, len(xs) - 1, 2):
            a = max(0, int(ceil(xs[k] - 0.5)))
            b = min(W, int(ceil(xs[k + 1] - 0.5)))
            if b > a:
                cov[row + a:row + b] = b"\x01" * (b - a)
    return cov


def _over(buf, size, ss, W, cov, rgb):
    r, g, b = rgb
    n = ss * ss
    for oy in range(size):
        base = oy * ss
        obase = oy * size * 4
        for ox in range(size):
            col = ox * ss
            s = 0
            for dy in range(ss):
                st = (base + dy) * W + col
                s += sum(cov[st:st + ss])
            if not s:
                continue
            a = s / n
            o = obase + ox * 4
            da = buf[o + 3] / 255.0
            keep = da * (1 - a)
            na = a + keep
            if na <= 0:
                continue
            buf[o] = int((r * a + buf[o] * keep) / na)
            buf[o + 1] = int((g * a + buf[o + 1] * keep) / na)
            buf[o + 2] = int((b * a + buf[o + 2] * keep) / na)
            buf[o + 3] = int(round(na * 255))


def _corner_alpha(x, y, size, rr):
    if rr <= 0:
        return 255
    inx = rr <= x + 1 and x <= size - rr
    iny = rr <= y + 1 and y <= size - rr
    if inx or iny:
        return 255
    hit = 0
    for sy in (0.2, 0.5, 0.8):
        for sx in (0.2, 0.5, 0.8):
            px, py = x + sx, y + sy
            cx = min(max(px, rr), size - rr)
            cy = min(max(py, rr), size - rr)
            if (px - cx) ** 2 + (py - cy) ** 2 <= rr * rr:
                hit += 1
    return int(255 * hit / 9)


def render(size, mode="tile", fit=0.78, radius=0.22, palette="tile"):
    """mode: tile (پس‌زمینهٔ سرمه‌ای) | mark (شفاف، رنگ برند)"""
    ss = 3 if size <= 256 else 2
    W = size * ss
    buf = bytearray(size * size * 4)
    if mode == "tile":
        rr = size * radius
        top, bot = (29, 81, 131), (7, 22, 44)
        for y in range(size):
            t = y / max(1, size - 1)
            r = int(top[0] + (bot[0] - top[0]) * t)
            g = int(top[1] + (bot[1] - top[1]) * t)
            b = int(top[2] + (bot[2] - top[2]) * t)
            row = y * size * 4
            for x in range(size):
                o = row + x * 4
                buf[o] = r
                buf[o + 1] = g
                buf[o + 2] = b
                buf[o + 3] = _corner_alpha(x, y, size, rr)
        scale = (size * fit / SPAN) * ss
        ox = (size / 2 - CX * (size * fit / SPAN)) * ss
        oy = (size / 2 - CY * (size * fit / SPAN)) * ss
    else:
        scale = W / 1024.0
        ox = oy = 0.0
    pal = PALETTES[palette if mode == "tile" else "brand"]
    for polys, role in FLAT:
        _over(buf, size, ss, W, _coverage(_edges(polys, scale, ox, oy), W), pal[role])
    return buf


# ---------------------------------------------------------------- writers
def _chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path: Path, size: int, rgba: bytearray):
    raw = bytearray()
    stride = size * 4
    for y in range(size):
        raw.append(0)
        raw += rgba[y * stride:(y + 1) * stride]
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    png += _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _chunk(b"IEND", b"")
    path.write_bytes(png)


def write_ico(path: Path, frames):
    blobs = []
    for size in frames:
        raw = bytearray()
        rgba = render(size, "tile", 0.80, 0.22)
        stride = size * 4
        for y in range(size):
            raw.append(0)
            raw += rgba[y * stride:(y + 1) * stride]
        p = b"\x89PNG\r\n\x1a\n"
        p += _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        p += _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        p += _chunk(b"IEND", b"")
        blobs.append((size, p))
    out = struct.pack("<HHH", 0, 1, len(blobs))
    off = 6 + 16 * len(blobs)
    body = b""
    for size, p in blobs:
        out += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(p), off)
        off += len(p)
        body += p
    path.write_bytes(out + body)


# ---------------------------------------------------------------- jobs
JOBS = [
    ("favicon-16.png", 16, "tile", 0.80, 0.22),
    ("favicon-32.png", 32, "tile", 0.80, 0.22),
    ("favicon-48.png", 48, "tile", 0.80, 0.22),
    ("icon-72.png", 72, "tile", 0.78, 0.22),
    ("icon-96.png", 96, "tile", 0.78, 0.22),
    ("icon-128.png", 128, "tile", 0.78, 0.22),
    ("icon-192.png", 192, "tile", 0.78, 0.22),
    ("icon-256.png", 256, "tile", 0.78, 0.22),
    ("icon-384.png", 384, "tile", 0.78, 0.22),
    ("icon-512.png", 512, "tile", 0.78, 0.22),
    ("maskable-192.png", 192, "tile", 0.60, 0.0),
    ("maskable-512.png", 512, "tile", 0.60, 0.0),
    ("apple-touch-icon.png", 180, "tile", 0.74, 0.0),
    ("apple-touch-icon-152.png", 152, "tile", 0.74, 0.0),
    ("apple-touch-icon-167.png", 167, "tile", 0.74, 0.0),
    ("mstile-150.png", 150, "tile", 0.70, 0.0),
    ("uimate-mark-1024.png", 1024, "mark", 1.0, 0.0),
]


def ensure_icons(force: bool = False, quiet: bool = False) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, mode, fit, radius in JOBS:
        dst = OUT / name
        if dst.exists() and not force:
            continue
        write_png(dst, size, render(size, mode, fit, radius))
        if not quiet:
            print(f"  ✓ {name:<28} {size}×{size}")
    ico = OUT / "favicon.ico"
    if force or not ico.exists():
        write_ico(ico, (16, 32, 48))
        if not quiet:
            print("  ✓ favicon.ico                16/32/48")
    return OUT


def main():
    force = "--force" in sys.argv
    print("UImate · Icon Foundry")
    print(f"→ {OUT}")
    ensure_icons(force=force)
    print("تمام شد. هیچ وابستگی خارجی نصب نشد.")


if __name__ == "__main__":
    main()