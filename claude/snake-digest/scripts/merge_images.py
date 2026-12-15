#!/usr/bin/env python3
"""
Snake Digest 图片合成脚本

用法:
  python merge_images.py 文章.md 图片目录/ 输出.pdf [--cover-image 封面] [其余选项同 md_to_pdf.py]

功能：
1. 读取文章 MD 里的占位符 <!--IMG:img_01:图片说明-->
2. 在图片目录里找同名图片（img_01.png / .jpg / .jpeg / .webp，不区分大小写）
3. 自动裁掉四周浅色纸边、长边缩到 2000px、转成 q88 JPG 后嵌入（--no-trim / --no-compress 可关）
4. 调用 md_to_pdf 的排版生成最终 PDF

依赖: pip install weasyprint markdown pillow --break-system-packages
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from md_to_pdf import (__version__, add_common_args, check_update, esc, md_to_html,  # noqa: E402
                       prepare_image, render_pdf)

IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def find_image(image_dir, img_id):
    """在目录中查找与占位符 ID 同名的图片，支持多种格式、不区分大小写。"""
    for ext in IMG_EXTS:
        p = os.path.join(image_dir, img_id + ext)
        if os.path.isfile(p):
            return p
    for f in sorted(os.listdir(image_dir)):
        stem, ext = os.path.splitext(f)
        if stem.lower() == img_id.lower() and ext.lower() in IMG_EXTS:
            return os.path.join(image_dir, f)
    return None


def merge_images_into_md(md_text, image_dir, trim=True, compress=True, log=print):
    """把占位符替换成内嵌图片；找不到的图片留一个醒目的缺图框，不会中断出图。"""
    pattern = r"<!--IMG:(\w+):(.*?)-->"
    found, missing = 0, []

    def replacer(match):
        nonlocal found
        img_id, caption = match.group(1), match.group(2).strip()
        path = find_image(image_dir, img_id)
        cap = f'<span class="caption">{esc(caption)}</span>' if caption else ""
        if not path:
            missing.append(img_id)
            return f'<div class="article-img"><div class="img-missing">图片缺失：{img_id}</div>{cap}</div>'
        found += 1
        uri, note, _ = prepare_image(path, max_edge=2000, trim=trim, compress=compress)
        log(f"[图] {img_id} ← {os.path.basename(path)}（{note}）")
        return f'<div class="article-img" id="fig-{img_id}"><img src="{uri}" alt="{esc(caption)}"/>{cap}</div>'

    result = re.sub(pattern, replacer, md_text)
    log(f"[INFO] 找到 {found} 张图片")
    if missing:
        log(f"[WARN] 以下图片未找到: {', '.join(missing)}")
    return result


def main():
    parser = argparse.ArgumentParser(description="Snake Digest 图片合成 → PDF")
    parser.add_argument("input", help="文章 Markdown 文件路径")
    parser.add_argument("image_dir", help="图片文件夹路径")
    parser.add_argument("output", help="输出 PDF 文件路径")
    add_common_args(parser)
    args = parser.parse_args()

    print(f"[snake-digest {__version__}]")
    if not args.no_update_check:
        check_update()
    if not os.path.isfile(args.input):
        sys.exit(f"[ERROR] 找不到文件: {args.input}")
    if not os.path.isdir(args.image_dir):
        sys.exit(f"[ERROR] 找不到图片目录: {args.image_dir}")

    with open(args.input, "r", encoding="utf-8") as f:
        md_text = f.read()

    merged = merge_images_into_md(md_text, args.image_dir,
                                  trim=not args.no_trim, compress=not args.no_compress)
    html = md_to_html(
        merged, title=args.title, subtitle=args.subtitle, meta_line=args.meta,
        author=args.author, qr_data=args.qr, qr_image=args.qr_image,
        cover_image=args.cover_image, cover_layout=args.cover_layout,
        cover_tone=args.cover_tone, trim=not args.no_trim, compress=not args.no_compress,
    )
    render_pdf(html, args.output, fit_figures=not args.no_fit)


if __name__ == "__main__":
    main()
