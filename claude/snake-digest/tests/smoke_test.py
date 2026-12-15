#!/usr/bin/env python3
"""
snake-digest 冒烟测试：生成测试图 → 出无图版、浅色有图版、深色有图版三份 PDF → 跑自检。

用法: python tests/smoke_test.py [输出目录]   （默认 /tmp/snake_digest_smoke）
测试图由程序画出，不依赖外部文件：
  cover_light.png  带一圈水彩白纸边、上方是安静天空 → 应裁掉纸边、标题放上方、深色字
  cover_dark.png   上方繁忙、下方暗 → 应标题放下方、白字
"""

import math
import os
import random
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
QR = os.path.join(os.path.dirname(HERE), "references", "wechat_qr.jpg")


def ridge(w, base, amp, seed, freq=3):
    rnd = random.Random(seed)
    ph = [rnd.random() * 6.28 for _ in range(4)]
    return [base - amp * (0.55 * math.sin(x / w * freq * 6.28 + ph[0])
                          + 0.3 * math.sin(x / w * freq * 2.1 * 6.28 + ph[1])
                          + 0.15 * math.sin(x / w * freq * 5.3 * 6.28 + ph[2])) for x in range(w)]


def landscape(w, h, sky_top, sky_bot, layers, seed=1):
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(sky_top[i] + (sky_bot[i] - sky_top[i]) * t) for i in range(3)))
    for i, (base, amp, col) in enumerate(layers):
        ys = ridge(w, base * h, amp * h, seed + i)
        d.polygon([(0, h)] + [(x, ys[x]) for x in range(w)] + [(w, h)], fill=col)
    return im.filter(ImageFilter.GaussianBlur(1.2))


def paper_border(im, frac=0.06, seed=3):
    """模拟水彩画四周的白纸边：毛边、不规则。"""
    w, h = im.size
    rnd = random.Random(seed)
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    m = int(min(w, h) * frac)
    pts = []
    for x in range(m, w - m, 12):
        pts.append((x, m + rnd.randint(-10, 14)))
    for y in range(m, h - m, 12):
        pts.append((w - m + rnd.randint(-14, 10), y))
    for x in range(w - m, m, -12):
        pts.append((x, h - m + rnd.randint(-14, 10)))
    for y in range(h - m, m, -12):
        pts.append((m + rnd.randint(-10, 14), y))
    md.polygon(pts, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(4))
    paper = Image.new("RGB", (w, h), (250, 249, 245))
    return Image.composite(im, paper, mask)


def make_images(out):
    light = landscape(1024, 1536, (243, 232, 210), (236, 214, 178),
                      [(0.62, 0.05, (176, 160, 140)), (0.70, 0.06, (140, 126, 108)),
                       (0.80, 0.04, (104, 92, 80)), (0.90, 0.03, (80, 70, 60))])
    paper_border(light).save(os.path.join(out, "cover_light.png"))

    dark = landscape(1024, 1536, (40, 52, 74), (120, 100, 90),
                     [(0.30, 0.10, (70, 80, 96)), (0.42, 0.08, (52, 60, 74)),
                      (0.75, 0.03, (34, 30, 30)), (0.88, 0.02, (24, 20, 20))], seed=7)
    d = ImageDraw.Draw(dark)
    rnd = random.Random(5)
    for _ in range(260):  # 上方加“星点/细节”，让上方更繁忙
        x, y = rnd.randint(0, 1023), rnd.randint(0, 520)
        r = rnd.randint(1, 4)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(230, 220, 200))
    dark.save(os.path.join(out, "cover_dark.png"))

    os.makedirs(os.path.join(out, "imgs"), exist_ok=True)
    body = landscape(1536, 1024, (242, 230, 206), (232, 210, 172),
                     [(0.55, 0.06, (190, 150, 110)), (0.72, 0.05, (150, 110, 80)), (0.88, 0.03, (110, 80, 60))], seed=11)
    paper_border(body, 0.05).save(os.path.join(out, "imgs", "img_01.png"))


def run(cmd):
    print("$", " ".join(cmd[1:3]), "…")
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode:
        print(r.stderr.strip())
    return r.returncode


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/snake_digest_smoke"
    os.makedirs(out, exist_ok=True)
    make_images(out)
    md = os.path.join(HERE, "sample_digest.md")
    py = sys.executable
    env_flag = ["--no-update-check"]
    title = ["--title", '期货到底是什么？|一份"关于未来价格的约定"', "--subtitle", "一口气搞懂期货"]
    codes = []
    # 无图版不传 --title：取文中 # 标题，顺便测自动断行
    codes.append(run([py, os.path.join(SCRIPTS, "md_to_pdf.py"), md, os.path.join(out, "no_image.pdf"),
                      "--subtitle", "一口气搞懂期货", "--qr-image", QR, *env_flag]))
    for tone in ("light", "dark"):
        codes.append(run([py, os.path.join(SCRIPTS, "merge_images.py"), md, os.path.join(out, "imgs"),
                          os.path.join(out, f"cover_{tone}.pdf"), *title,
                          "--cover-image", os.path.join(out, f"cover_{tone}.png"), "--qr-image", QR, *env_flag]))
    for name in ("no_image", "cover_light", "cover_dark"):
        codes.append(run([py, os.path.join(SCRIPTS, "verify_pdf.py"), os.path.join(out, f"{name}.pdf"),
                          "--title", title[1], "--render-dir", os.path.join(out, f"check_{name}")]))
    print("\n冒烟测试", "通过" if not any(codes) else "未通过", "→", out)
    sys.exit(1 if any(codes) else 0)


if __name__ == "__main__":
    main()
