#!/usr/bin/env python3
"""
Snake Digest 交付前自检

用法:
  python verify_pdf.py 输出.pdf [--title "标题"] [--render-dir 检查图目录]

检查项：
  1. 页数、文件大小
  2. 封面四边是否露出纸色底（有封面图时）
  3. 正文每页是否都有页眉
  4. 有没有空白页
  5. 有没有“图片缺失”框、漏出来的 Markdown 符号
加 --render-dir 时会输出 cover.png（封面）和 sheet.png（全书缩略图），交付前用眼睛看一遍。
任何一项不通过，退出码为 1。

依赖: poppler-utils（pdftoppm/pdftotext）或 pypdfium2；Pillow、numpy
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

PAPER = (0xFA, 0xF6, 0xEE)
MM = 1 / 25.4


def render_pages(pdf, dpi, first=None, last=None):
    """返回 PIL 图像列表。优先用 pdftoppm，没有就用 pypdfium2。"""
    from PIL import Image
    if shutil.which("pdftoppm"):
        with tempfile.TemporaryDirectory() as td:
            cmd = ["pdftoppm", "-r", str(dpi), "-png"]
            if first:
                cmd += ["-f", str(first)]
            if last:
                cmd += ["-l", str(last)]
            subprocess.run(cmd + [pdf, os.path.join(td, "p")], check=True)
            files = sorted(os.listdir(td), key=lambda n: int(re.findall(r"(\d+)\.png$", n)[0]))
            return [Image.open(os.path.join(td, f)).convert("RGB") for f in files]
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf)
    idx = range((first or 1) - 1, (last or len(doc)))
    return [doc[i].render(scale=dpi / 72).to_pil().convert("RGB") for i in idx]


def page_texts(pdf):
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout
        return out.split("\f")[:-1] if out.endswith("\f") else out.split("\f")
    from pypdf import PdfReader
    return [(p.extract_text() or "") for p in PdfReader(pdf).pages]


def paper_fraction(arr):
    import numpy as np
    d = np.abs(arr.astype(np.int16) - np.array(PAPER)).max(axis=2)
    return float((d < 12).mean())


def edge_gap(side):
    """
    side：从某条边往里看的像素阵列（第 0 行贴着边）。
    露底 = 贴边一段是纯纸色，然后“硬切”进画面；浅色遮罩或浅色画面是渐变过去的，不算。
    返回 "ok" / "gap" / "unsure"。
    """
    import numpy as np
    a = side.astype(np.int16)
    limit = int(a.shape[0] * 0.35)
    exact = (np.abs(a[:limit] - np.array(PAPER)).max(axis=2) <= 3).mean(axis=1)
    d = 0
    while d < limit and exact[d] >= 0.9:
        d += 1
    if d == 0:
        return "ok"
    if d >= limit:
        return "unsure"
    before = a[d - 1].reshape(-1, 3).mean(0)
    after = a[d: d + 3].reshape(-1, 3).mean(0)
    return "gap" if np.abs(after - before).max() > 12 else "ok"


def main():
    ap = argparse.ArgumentParser(description="Snake Digest PDF 自检")
    ap.add_argument("pdf")
    ap.add_argument("--title", default=None, help="文章标题（用于核对页眉）")
    ap.add_argument("--render-dir", default=None, help="输出 cover.png 和 sheet.png 的目录")
    args = ap.parse_args()

    import numpy as np
    from PIL import Image

    fails, warns, oks = [], [], []
    pdf = args.pdf
    if not os.path.isfile(pdf):
        sys.exit(f"[ERROR] 找不到 PDF：{pdf}")
    size_kb = os.path.getsize(pdf) / 1024
    texts = page_texts(pdf)
    n = len(texts)
    (oks if n >= 2 else fails).append(f"页数 {n}")
    if size_kb > 15 * 1024:
        warns.append(f"文件 {size_kb / 1024:.1f} MB，偏大（图片是否没压缩？）")
    else:
        oks.append(f"文件大小 {size_kb / 1024:.1f} MB")

    dpi = 40
    pages = render_pages(pdf, dpi)

    # 2) 封面露底
    cover = np.asarray(pages[0])
    H, W, _ = cover.shape
    center = cover[H // 4: 3 * H // 4, W // 4: 3 * W // 4]
    if paper_fraction(center) < 0.6:  # 有封面图
        bad, unsure = [], []
        for name, side in (("上", cover), ("下", cover[::-1]), ("左", cover.transpose(1, 0, 2)),
                           ("右", cover.transpose(1, 0, 2)[::-1])):
            verdict = edge_gap(side)
            if verdict == "gap":
                bad.append(name)
            elif verdict == "unsure":
                unsure.append(name)
        if bad:
            fails.append(f"封面{'、'.join(bad)}边露出纸色底（满版没铺满）")
        else:
            oks.append("封面满版，四边无露底")
        if unsure:
            warns.append(f"封面{'、'.join(unsure)}边大面积接近纸色，请目视确认")
    else:
        oks.append("无图封面")

    # 3) 页眉
    missing_header = [i + 1 for i in range(1, n) if "Snake Digest" not in texts[i]]
    if missing_header:
        fails.append(f"第 {missing_header[:8]} 页缺页眉（标题里的特殊字符？）")
    else:
        oks.append("正文每页都有页眉")
    if args.title and n > 1:
        key = re.sub(r"\s|\|", "", args.title)[:8]
        if key and key not in re.sub(r"\s", "", texts[1]):
            fails.append("第 2 页页眉里没有找到标题")

    # 4) 空白页（只看正文区，避开页眉页脚）
    blank = []
    for i, im in enumerate(pages[1:], start=2):
        a = np.asarray(im)
        h = a.shape[0]
        body = a[int(h * 0.09): int(h * 0.91)]
        if paper_fraction(body) > 0.998:
            blank.append(i)
    if blank:
        fails.append(f"第 {blank} 页是空白页")
    else:
        oks.append("没有空白页")

    # 5) 缺图、Markdown 泄漏
    full = "\n".join(texts)
    if "图片缺失" in full:
        fails.append("有“图片缺失”框")
    leaks = re.findall(r"\*\*[^*\n]{1,20}|^\s*#{2,6}\s|\]\(https?://", full, flags=re.M)
    if leaks:
        warns.append(f"疑似漏出 Markdown 符号：{leaks[:3]}")

    # 检查图
    if args.render_dir:
        os.makedirs(args.render_dir, exist_ok=True)
        render_pages(pdf, 80, 1, 1)[0].save(os.path.join(args.render_dir, "cover.png"))
        thumbs = [p.copy() for p in pages]
        tw, th = thumbs[0].size
        cols = min(6, len(thumbs))
        rows = (len(thumbs) + cols - 1) // cols
        gap = 6
        sheet = Image.new("RGB", (cols * tw + (cols + 1) * gap, rows * th + (rows + 1) * gap), (120, 112, 100))
        for i, t in enumerate(thumbs):
            sheet.paste(t, (gap + (i % cols) * (tw + gap), gap + (i // cols) * (th + gap)))
        sheet.save(os.path.join(args.render_dir, "sheet.png"))
        oks.append(f"检查图已输出到 {args.render_dir}/cover.png、sheet.png")

    for m in oks:
        print(f"  ✓ {m}")
    for m in warns:
        print(f"  ! {m}")
    for m in fails:
        print(f"  ✗ {m}")
    print("[自检] " + ("通过" if not fails else f"未通过（{len(fails)} 项）"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
