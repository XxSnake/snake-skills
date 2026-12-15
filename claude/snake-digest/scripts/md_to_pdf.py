#!/usr/bin/env python3
"""
Snake Digest：Markdown → 杂志风 PDF（WeasyPrint）

用法:
  python md_to_pdf.py 文章.md 输出.pdf [选项]

常用选项:
  --title "前半句，|后半句"   封面标题，| 处手动换行（不传则取文中第一个 # 标题）
  --subtitle "一口气搞懂XXX"  封面副标题
  --meta "领域：…｜类型：…｜日期：…"  元信息（不传则取 # 标题下紧挨着的引用块）
  --cover-image 封面图        满版封面背景（建议 2:3 竖图）
  --cover-layout auto|top|bottom   标题放画面上方还是下方，auto 按画面自动选
  --cover-tone auto|light|dark     浅色遮罩配深色字，或深色遮罩配白字
  --qr-image 二维码图片       封面右下角 + 文末版权页
  --no-trim                   不自动裁掉图片四周的浅色纸边
  --no-compress               不压缩图片（默认长边≤2000px，JPG q88）
  --no-update-check           不检查 GitHub 上是否有新版本

依赖: pip install weasyprint markdown pillow --break-system-packages
"""

from __future__ import annotations

import argparse
import base64
import html as htmllib
import io
import os
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REMOTE_VERSION_URL = (
    "https://raw.githubusercontent.com/XxSnake/snake-skills/main/claude/snake-digest/VERSION"
)


def _read_version() -> str:
    try:
        return (SKILL_DIR / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


__version__ = _read_version()

BRAND = "@潇潇蛇"
SERIES = "Snake Digest"
SERIES_TAG = "一口气搞懂一件事"
QR_HINT = "微信扫码添加好友"

SERIF = '"Noto Serif CJK SC", "Source Han Serif SC", "Songti SC", "STSong", "SimSun", serif'
SANS = '"Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif'
LATIN = '"TeX Gyre Pagella", "Palatino Linotype", "Palatino", "Noto Serif CJK SC", serif'

SOURCES_TITLES = ("资料来源", "参考资料", "参考来源", "资料来源与延伸阅读", "延伸阅读", "信息来源")

# ── 样式 ─────────────────────────────────────────────────────────────
# 色板：纸 #faf6ee ｜ 墨 #2b241e ｜ 次墨 #4a3d30 ｜ 灰褐 #8c7b64 ｜ 线 #dccfb4 ｜ 浅底 #f2ebdc ｜ 朱批 #a5382a
# 朱批红只用在“批注”性质的地方：章节序号、加粗下划线、【划重点】、文末句号块。
CSS_TEMPLATE = r"""
@page {
    size: A4;
    /* 版心宽 155.2mm = 40 个 11pt 汉字，纯中文行左右都能对齐 */
    margin: 24mm 27.4mm 22mm 27.4mm;
    background: #faf6ee;
    @top-left {
        content: "Snake Digest";
        font-family: __LATIN__;
        font-style: italic;
        font-size: 8.5pt;
        color: #a8977b;
        vertical-align: bottom;
        padding-bottom: 5mm;
    }
    @top-right {
        content: "__HEADER__";
        font-family: __SANS__;
        font-size: 7pt;
        color: #a8977b;
        letter-spacing: 0.5pt;
        vertical-align: bottom;
        padding-bottom: 5.4mm;
    }
    @bottom-left {
        content: "@潇潇蛇";
        font-family: __SANS__;
        font-size: 7pt;
        color: #b3a386;
        letter-spacing: 1pt;
        vertical-align: top;
        padding-top: 6.5mm;
    }
    @bottom-right {
        content: counter(page);
        font-family: __LATIN__;
        font-size: 8.5pt;
        color: #8c7b64;
        vertical-align: top;
        padding-top: 6mm;
    }
}

@page :first {
    margin: 0;
    @top-left { content: none; }
    @top-right { content: none; }
    @bottom-left { content: none; }
    @bottom-right { content: none; }
}

html, body { margin: 0; padding: 0; }
body {
    font-family: __SERIF__;
    font-size: 11pt;
    line-height: 1.88;
    color: #2b241e;
    text-align: justify;
    counter-reset: fig;
    /* 不要给 html/body 设背景：WeasyPrint 会把它铺满整页，盖住封面的页面背景图。纸色由 @page 负责。 */
}

/* ══════ 封面 ══════ */
.cover {
    position: relative;
    height: 296mm;
    margin: 0;
    page-break-after: always;
    break-after: page;
    text-align: left;
}
.cover .series {
    display: block;
    font-family: __LATIN__;
    font-style: italic;
    font-size: 13pt;
    letter-spacing: 0.3pt;
    margin-bottom: 7mm;
}
.cover-block { position: absolute; left: 22mm; right: 22mm; }
.layout-top .cover-block { top: 26mm; }
.layout-bottom .cover-block { bottom: 26mm; right: 52mm; }
.cover-title {
    font-family: __SERIF__;
    font-size: 31pt;
    font-weight: 900;
    line-height: 1.3;
    letter-spacing: 0.8pt;
    margin: 0 0 5mm 0;
    padding: 0;
    border: none;
    text-align: left;
    page-break-before: avoid;
    break-before: avoid;
}
.cover-sub {
    font-family: __SANS__;
    font-weight: 300;
    font-size: 12.5pt;
    letter-spacing: 0.8pt;
    line-height: 1.6;
}
.cover-rule { width: 14mm; border-top: 1.2pt solid; margin: 7mm 0 4.5mm 0; }
.cover-meta {
    font-family: __SANS__;
    font-size: 8.4pt;
    letter-spacing: 0.4pt;
    line-height: 1.7;
}
.cover-brand {
    font-family: __SANS__;
    font-size: 9.5pt;
    letter-spacing: 1.5pt;
    margin-top: 1.6mm;
}
.tone-light .series, .tone-light .cover-meta { color: #6b5a45; }
.tone-light .cover-title { color: #241c15; }
.tone-light .cover-sub { color: #4b3d2f; }
.tone-light .cover-rule { border-color: #a5382a; }
.tone-light .cover-brand { color: #4b3d2f; }
.tone-dark .series { color: rgba(255,255,255,0.78); }
.tone-dark .cover-title { color: #ffffff; }
.tone-dark .cover-sub { color: rgba(255,255,255,0.88); }
.tone-dark .cover-rule { border-color: rgba(255,255,255,0.55); }
.tone-dark .cover-meta { color: rgba(255,255,255,0.72); }
.tone-dark .cover-brand { color: rgba(255,255,255,0.88); }

.cover-qr {
    position: absolute;
    right: 14mm;
    bottom: 14mm;
    background: rgba(250,246,238,0.94);
    padding: 2.2mm 2.2mm 1.5mm 2.2mm;
    border-radius: 1.5pt;
    text-align: center;
}
.cover-qr img { display: block; width: 19mm; height: 19mm; }
.cover-qr span {
    display: block;
    margin-top: 1.2mm;
    font-family: __SANS__;
    font-size: 5.8pt;
    color: #6b5a45;
    letter-spacing: 0.3pt;
}

/* 无图封面：纯排版 */
.no-image .ni-top {
    position: absolute;
    top: 26mm; left: 26mm; right: 26mm;
    padding-bottom: 3mm;
    border-bottom: 0.6pt solid #d6c8aa;
}
.no-image .ni-top .series { display: inline; margin: 0; color: #6b5a45; }
.no-image .ni-top .tag {
    float: right;
    font-family: __SANS__;
    font-size: 8pt;
    color: #8c7b64;
    letter-spacing: 1pt;
    padding-top: 1.6mm;
}
.no-image .cover-block { top: 88mm; left: 26mm; right: 30mm; }
.no-image .cover-title { font-size: 34pt; color: #241c15; }
.no-image .cover-sub { color: #5a4c3c; }
.no-image .cover-rule { border-color: #a5382a; }
.no-image .cover-meta { color: #8c7b64; }
.no-image .ni-foot {
    position: absolute;
    left: 26mm; bottom: 26mm;
    font-family: __SANS__;
    font-size: 9.5pt;
    letter-spacing: 1.5pt;
    color: #4b3d2f;
}
.no-image .cover-qr { right: 26mm; bottom: 22mm; background: none; padding: 0; }

/* ══════ 标题 ══════ */
h1:not(.cover-title) {
    font-size: 19pt;
    font-weight: 900;
    color: #241c15;
    margin: 0 0 8mm 0;
    page-break-before: always;
    break-after: avoid;
    line-height: 1.4;
}
h2 {
    font-size: 15pt;
    font-weight: 700;
    color: #241c15;
    margin: 12mm 0 4.5mm 0;
    line-height: 1.5;
    letter-spacing: 0.3pt;
    text-align: left;
    break-after: avoid;
    page-break-after: avoid;
}
h2 .sec-no { color: #a5382a; font-weight: 600; margin-right: 3mm; }
.lede + h2 { margin-top: 10mm; }
h3 {
    font-size: 12pt;
    font-weight: 700;
    color: #4a3d30;
    margin: 7.5mm 0 2.5mm 0;
    text-align: left;
    break-after: avoid;
    page-break-after: avoid;
}
h4 {
    font-size: 11pt;
    font-weight: 700;
    color: #5a4c3c;
    margin: 5mm 0 2mm 0;
    break-after: avoid;
    page-break-after: avoid;
}

/* ══════ 正文 ══════ */
p { margin: 0 0 2.8mm 0; orphans: 2; widows: 2; }
.lede {
    font-size: 12.94pt; /* 34 字一行，正好排满版心 */
    line-height: 1.82;
    color: #241c15;
    margin: 2mm 0 6mm 0;
}
strong, b { font-weight: 700; color: #1f1913; }
p strong, li strong, p b, li b {
    border-bottom: 0.8pt solid rgba(165,56,42,0.62);
    padding-bottom: 0.2pt;
}
em { font-style: normal; color: #5a4c3c; }
.nobr { white-space: nowrap; }
.endmark {
    display: inline-block;
    width: 2.1mm;
    height: 2.1mm;
    margin-left: 1.6mm;
    background: #a5382a;
}

blockquote {
    margin: 5mm 0;
    padding: 0.5mm 0 0.5mm 6mm;
    border-left: 1.4pt solid #cbb994;
    color: #5a4c3c;
    font-size: 10.3pt;
    line-height: 1.8;
}
blockquote p { margin: 1.2mm 0; }

code {
    font-family: "DejaVu Sans Mono", "Courier New", monospace;
    background: #f0e8d8;
    color: #6b4c2a;
    padding: 0.3mm 1.4mm;
    border-radius: 1.5pt;
    font-size: 9pt;
}

table {
    width: 100%;
    border-collapse: collapse;
    margin: 6mm 0;
    font-size: 9.6pt;
    line-height: 1.6;
    border-top: 1.1pt solid #3e3328;
    border-bottom: 1.1pt solid #3e3328;
    page-break-inside: avoid;
    text-align: left;
}
thead th {
    font-family: __SANS__;
    font-size: 8.6pt;
    font-weight: 700;
    color: #3e3328;
    text-align: left;
    padding: 2.4mm 3mm 2mm 3mm;
    border-bottom: 0.6pt solid #3e3328;
    letter-spacing: 0.4pt;
}
tbody td {
    padding: 2.2mm 3mm;
    border-bottom: 0.4pt solid #e3d8c1;
    vertical-align: top;
    color: #2b241e;
}
tbody tr:last-child td { border-bottom: none; }

hr { border: none; margin: 7mm 0; text-align: center; }
hr::after { content: "·  ·  ·"; color: #b9a67f; font-size: 12pt; letter-spacing: 5pt; }

ul, ol { margin: 2mm 0 3mm 0; padding-left: 7mm; }
li { margin-bottom: 1.4mm; }
li::marker { color: #a8977b; }

a { color: #6b4a2a; text-decoration: none; border-bottom: 0.4pt dotted #b8a88a; }

/* ╔═══════════════════ 可视化组件 ═══════════════════╗ */

/* 划重点 */
.key-point {
    margin: 7mm 0;
    padding: 4.2mm 1mm 4.6mm 1mm;
    border-top: 0.7pt solid #3e3328;
    border-bottom: 0.7pt solid #3e3328;
    text-align: left;
    page-break-inside: avoid;
}
.key-point .label {
    display: block;
    margin: 0 0 1.4mm -0.5em; /* 抵消“【”左侧留白，让标签和正文左对齐 */
    font-family: __SANS__;
    font-size: 8.5pt;
    font-weight: 700;
    color: #a5382a;
    letter-spacing: 0.4pt;
}
.key-point .label::before { content: "【"; }
.key-point .label::after { content: "】"; }
.key-point .content {
    font-size: 12pt;
    font-weight: 700;
    color: #241c15;
    line-height: 1.72;
}

/* 大数字 */
.big-number { margin: 8mm auto 7mm auto; text-align: center; page-break-inside: avoid; }
.big-number .number {
    display: block;
    font-family: __LATIN__;
    font-size: 38pt;
    font-weight: 700;
    color: #241c15;
    line-height: 1.05;
}
.big-number .unit {
    font-family: __SERIF__;
    font-size: 15pt;
    font-weight: 400;
    color: #8c7b64;
    margin-left: 0.6mm;
}
.big-number .desc {
    display: block;
    margin-top: 2.6mm;
    font-family: __SANS__;
    font-size: 8.5pt;
    color: #8c7b64;
    letter-spacing: 0.5pt;
}

/* 数字卡片行 */
.number-row {
    display: flex;
    margin: 7mm 0;
    border-top: 0.6pt solid #d6c8aa;
    border-bottom: 0.6pt solid #d6c8aa;
    page-break-inside: avoid;
}
.number-row .number-card {
    flex: 1;
    text-align: center;
    padding: 4.6mm 2mm 4.2mm 2mm;
    border-right: 0.5pt solid #e4dac5;
}
.number-row .number-card:last-child { border-right: none; }
.number-row .val {
    display: block;
    font-family: __LATIN__;
    font-size: 22pt;
    font-weight: 700;
    color: #241c15;
    line-height: 1.15;
}
.number-row .lbl {
    display: block;
    margin-top: 1.5mm;
    font-family: __SANS__;
    font-size: 8pt;
    color: #8c7b64;
    line-height: 1.45;
}

/* 类比框 */
.analogy-box {
    display: flex;
    margin: 7mm 0;
    border-radius: 2pt;
    overflow: hidden;
    page-break-inside: avoid;
}
.analogy-box .daily, .analogy-box .pro { flex: 1; padding: 4.6mm 5mm; }
.analogy-box .daily { background: #f2ebdc; }
.analogy-box .pro { background: #e9dfca; }
.analogy-box .arrow {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 7mm;
    background: #eee5d3;
    color: #a8977b;
    font-size: 12pt;
}
.analogy-box .side-label {
    display: block;
    margin-bottom: 2mm;
    font-family: __SANS__;
    font-size: 7.8pt;
    font-weight: 700;
    color: #8c7b64;
    letter-spacing: 0.8pt;
}
.analogy-box .side-content {
    font-size: 9.8pt;
    line-height: 1.72;
    color: #2b241e;
    text-align: left;
}

/* 对比卡片 */
.vs-box { display: flex; margin: 7mm 0; page-break-inside: avoid; }
.vs-box .vs-card {
    flex: 1;
    padding: 4.6mm 5mm 5mm 5mm;
    background: #f2ebdc;
    border-radius: 2pt;
}
.vs-box .vs-card:first-child { margin-right: 2.4mm; }
.vs-box .vs-title {
    display: block;
    font-size: 11.5pt;
    font-weight: 700;
    color: #241c15;
    padding-bottom: 2.2mm;
    margin-bottom: 2.6mm;
    border-bottom: 0.6pt solid #cdbd99;
}
.vs-box .vs-content { font-size: 9.8pt; line-height: 1.72; color: #2b241e; text-align: left; }

/* 时间线 */
.timeline {
    margin: 7mm 0 7mm 2mm;
    padding-left: 7mm;
    border-left: 0.8pt solid #cdbd99;
    page-break-inside: avoid;
}
.timeline .event { position: relative; margin-bottom: 4.2mm; }
.timeline .event:last-child { margin-bottom: 0; }
.timeline .event::before {
    content: "";
    position: absolute;
    left: -8.75mm;
    top: 1.5mm;
    width: 2.6mm;
    height: 2.6mm;
    border-radius: 50%;
    background: #faf6ee;
    border: 0.9pt solid #8c7b64;
}
.timeline .event .year {
    display: block;
    font-family: __LATIN__;
    font-size: 10.5pt;
    font-weight: 700;
    color: #4a3d30;
    line-height: 1.5;
}
.timeline .event .what { display: block; font-size: 10pt; line-height: 1.65; color: #2b241e; }

/* 流程步骤条 */
.flow-steps { display: flex; align-items: stretch; margin: 7mm 0; page-break-inside: avoid; }
.flow-steps .step {
    flex: 1;
    text-align: center;
    padding: 3.6mm 2mm;
    background: #f2ebdc;
    border-radius: 2pt;
    font-size: 9pt;
    line-height: 1.5;
    color: #2b241e;
}
.flow-steps .step .step-num {
    display: block;
    margin-bottom: 1.2mm;
    font-size: 13pt;
    font-weight: 600;
    color: #8c7b64;
}
.flow-steps .flow-arrow {
    display: flex;
    align-items: center;
    padding: 0 1.6mm;
    color: #b9a67f;
    font-size: 11pt;
}

/* 知识卡片 */
.info-card {
    margin: 6mm 0;
    padding: 4mm 5mm;
    background: #f2ebdc;
    border-radius: 2pt;
    font-size: 9.6pt;
    line-height: 1.75;
    color: #4a3d30;
    text-align: left;
    page-break-inside: avoid;
}
.info-card .info-label {
    display: block;
    margin-bottom: 1.6mm;
    font-family: __SANS__;
    font-size: 7.8pt;
    font-weight: 700;
    color: #8c7b64;
    letter-spacing: 0.8pt;
}

/* 自定义 SVG */
.diagram { margin: 7mm auto; text-align: center; page-break-inside: avoid; counter-increment: fig; }
.diagram svg { max-width: 100%; }
.diagram .caption {
    display: block;
    margin-top: 2.4mm;
    font-family: __SANS__;
    font-size: 8pt;
    color: #8c7b64;
    line-height: 1.55;
}
.diagram .caption::before { content: "图" counter(fig) "　"; color: #4a3d30; font-weight: 700; }

/* 文章插图 */
.article-img { margin: 7mm 0 6mm 0; page-break-inside: avoid; counter-increment: fig; }
.article-img img { display: block; width: 100%; border-radius: 1.5pt; }
.article-img .caption {
    display: block;
    margin-top: 2.4mm;
    font-family: __SANS__;
    font-size: 8pt;
    color: #8c7b64;
    line-height: 1.55;
    text-align: left;
}
.article-img .caption::before { content: "图" counter(fig) "　"; color: #4a3d30; font-weight: 700; }
.article-img .img-placeholder, .article-img .img-missing {
    padding: 14mm 10mm;
    border: 1pt dashed #c4b494;
    border-radius: 2pt;
    text-align: center;
    font-family: __SANS__;
    font-size: 9pt;
}
.article-img .img-placeholder { background: #f3ede0; color: #b8a88a; }
.article-img .img-missing { background: #f9f0e0; color: #b0703a; border-color: #d4a574; }

/* 资料来源 */
.sources {
    margin-top: 13mm;
    padding-top: 5mm;
    border-top: 0.6pt solid #d6c8aa;
    font-size: 8.4pt;
    line-height: 1.65;
    color: #6a5b48;
    text-align: left;
}
.sources h2.sources-title {
    font-family: __SANS__;
    font-size: 9pt;
    font-weight: 700;
    color: #4a3d30;
    letter-spacing: 1pt;
    margin: 0 0 3mm 0;
}
.sources ol, .sources ul { padding-left: 5mm; margin: 0; }
.sources li { margin-bottom: 1.3mm; page-break-inside: avoid; }
.sources h2.sources-title { page-break-after: avoid; break-after: avoid; }
.sources p { margin: 0 0 1.3mm 0; }
.sources strong { border-bottom: none; color: #4a3d30; }
.sources a { color: #6a5b48; border-bottom: none; word-break: break-all; }

/* 文末版权页 */
.colophon {
    display: flex;
    align-items: flex-end;
    margin-top: 14mm;
    padding-top: 5mm;
    border-top: 0.6pt solid #d6c8aa;
    page-break-inside: avoid;
}
.colophon .colo-text { flex: 1; }
.colophon .series {
    display: block;
    font-family: __LATIN__;
    font-style: italic;
    font-size: 14pt;
    color: #4a3d30;
}
.colophon .colo-line {
    display: block;
    margin-top: 1.2mm;
    font-family: __SANS__;
    font-size: 8pt;
    color: #8c7b64;
    letter-spacing: 0.6pt;
}
.colophon .colo-qr { text-align: center; }
.colophon .colo-qr img { display: block; width: 19mm; height: 19mm; }
.colophon .colo-qr span {
    display: block;
    margin-top: 1.2mm;
    font-family: __SANS__;
    font-size: 6pt;
    color: #8c7b64;
}
"""

# 封面遮罩：(位置, 色调) → 渐变
SCRIMS = {
    ("top", "light"): "linear-gradient(to bottom, rgba(250,246,238,0.93) 0%, rgba(250,246,238,0.80) 24%, rgba(250,246,238,0) 50%)",
    ("top", "dark"): "linear-gradient(to bottom, rgba(22,17,12,0.82) 0%, rgba(22,17,12,0.58) 26%, rgba(22,17,12,0) 52%)",
    ("bottom", "dark"): "linear-gradient(to top, rgba(22,17,12,0.86) 0%, rgba(22,17,12,0.62) 28%, rgba(22,17,12,0) 56%)",
    ("bottom", "light"): "linear-gradient(to top, rgba(250,246,238,0.94) 0%, rgba(250,246,238,0.80) 28%, rgba(250,246,238,0) 56%)",
}


# ── 小工具 ─────────────────────────────────────────────────────────
def esc(s: str) -> str:
    return htmllib.escape(s or "", quote=True)


def css_str(s: str) -> str:
    """放进 CSS content:"…" 的字符串必须转义，否则英文双引号会让整条规则失效。"""
    return (s or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def strip_md(s: str) -> str:
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"(\*\*|__|\*|`)", "", s)
    return re.sub(r"\s+", " ", s).strip()


def cjk_quotes(s: str) -> str:
    """标题等短文本里的英文直引号 "…" 换成中文弯引号 “…”。"""
    out, open_q = [], True
    for ch in s or "":
        if ch == '"':
            out.append("“" if open_q else "”")
            open_q = not open_q
        else:
            out.append(ch)
    return "".join(out)


def _units(text: str) -> float:
    """估算宽度：汉字和全角标点算 1，英文数字算 0.55。"""
    return sum(1.0 if (ord(c) >= 0x2E80 or c in "“”‘’") else 0.55 for c in text)


def auto_break(title: str, width_mm: float, size_pt: float) -> list:
    """没写 | 的长标题：一行放不下时，在最靠近中间的标点后断开。"""
    if "|" in title:
        return [p.strip() for p in title.split("|") if p.strip()]
    per_line = width_mm / (size_pt * 0.3528 + 0.28)
    if _units(title) <= per_line:
        return [title]
    marks = [i + 1 for i, c in enumerate(title[:-1]) if c in "，？！：；、—,?!:;"]
    if not marks:
        return [title]
    mid = len(title) / 2
    cut = min(marks, key=lambda i: abs(i - mid))
    return [title[:cut].strip(), title[cut:].strip()]


def fit_title(parts: list, width_mm: float, base_pt: float, min_pt: float = 22) -> float:
    """按最长的一行算字号，保证每行不再被挤出一个孤字。"""
    n = max(_units(p) for p in parts) * 1.03
    size = (width_mm / n - 0.28) / 0.3528
    return round(max(min_pt, min(base_pt, size)), 1)


BLOCK_TAG = re.compile(r"<(p|li|td|th|h[1-6]|blockquote|div|section)\b", re.I)
SKIP_OPEN = re.compile(r"<(svg|code|pre|style|script)\b", re.I)
SKIP_CLOSE = re.compile(r"</(svg|code|pre|style|script)\s*>", re.I)


def cjk_quotes_html(html_text: str) -> str:
    """正文里的英文直引号换成中文弯引号；只改文字，不碰标签属性、SVG 和代码。每个段落重新配对。"""
    out, open_q, skip = [], True, 0
    for tok in re.split(r"(<[^>]+>)", html_text):
        if tok.startswith("<"):
            if SKIP_OPEN.match(tok) and not tok.endswith("/>"):
                skip += 1
            elif SKIP_CLOSE.match(tok):
                skip = max(0, skip - 1)
            elif BLOCK_TAG.match(tok):
                open_q = True
            out.append(tok)
            continue
        if skip or '"' not in tok:
            out.append(tok)
            continue
        buf = []
        for ch in tok:
            if ch == '"':
                buf.append("“" if open_q else "”")
                open_q = not open_q
            else:
                buf.append(ch)
        out.append("".join(buf))
    return "".join(out)


def _bind_tail(inner: str, k0: int = 4) -> str:
    """把段落最后几个字包进不换行的 span，避免最后一行只剩一两个字；不拆开数字、英文单词和 HTML 实体。"""
    parts = re.split(r"(<[^>]+>)", inner)
    for i in range(len(parts) - 1, -1, -1):
        t = parts[i]
        if t.startswith("<"):
            if t.lower().startswith("<br"):
                return inner
            continue
        if not t.strip():
            continue
        text = t.rstrip()
        trail = t[len(text):]
        if len(text) < k0 + 2:
            return inner
        k = k0
        while k < len(text) - 1 and text[-k - 1].isascii() and text[-k - 1].isalnum() \
                and text[-k].isascii() and text[-k].isalnum():
            k += 1
        amp = text.rfind("&", 0, len(text) - k)
        if amp != -1 and ";" not in text[amp:len(text) - k] and ";" in text[len(text) - k:]:
            k = len(text) - amp
        if k >= len(text):
            return inner
        parts[i] = text[:-k] + '<span class="nobr">' + text[-k:] + "</span>" + trail
        return "".join(parts)
    return inner


def bind_tails(html_text: str) -> str:
    def para(m):
        return m.group(1) + _bind_tail(m.group(2)) + m.group(3)

    html_text = re.sub(r"(<p\b[^>]*>)(.*?)(</p>)", para, html_text, flags=re.S)
    html_text = re.sub(r"(<li\b[^>]*>)((?:(?!<li|<ul|<ol|<p).)*?)(</li>)", para, html_text, flags=re.S)
    html_text = re.sub(r'(<span class="(?:content|vs-content|side-content|what)">)((?:(?!<span).)*?)(</span>)',
                       para, html_text, flags=re.S)
    return html_text


def cn_num(n: int) -> str:
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n < 20:
        return "十" + (digits[n % 10] if n % 10 else "")
    if n < 100:
        return digits[n // 10] + "十" + (digits[n % 10] if n % 10 else "")
    return str(n)


def file_to_data_uri(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".webp": "image/webp", ".gif": "image/gif"}.get(ext, "image/jpeg")
    with open(path, "rb") as f:
        return f"data:{mime};base64,{base64.b64encode(f.read()).decode('ascii')}"


# ── 图片处理：裁纸边 + 压缩 ─────────────────────────────────────────
def trim_paper_border(im, max_frac: float = 0.15):
    """
    裁掉四周颜色一致的浅色纸边（水彩风插画经常自带一圈白纸边）。
    至少三条边都检测到纸边才裁，避免把单边的浅色天空误裁掉。
    返回 (图片, (左, 上, 右, 下) 像素) ；没裁时第二项为 None。
    """
    import numpy as np
    from PIL import Image

    rgb = im.convert("RGB")
    W, H = rgb.size
    scale = min(1.0, 480 / max(W, H))
    sm = rgb.resize((max(1, int(W * scale)), max(1, int(H * scale))), Image.BILINEAR) if scale < 1 else rgb
    a = np.asarray(sm).astype(np.int16)
    h, w, _ = a.shape
    k = max(2, min(h, w) // 60)
    corners = [a[:k, :k], a[:k, -k:], a[-k:, :k], a[-k:, -k:]]
    means = [c.reshape(-1, 3).mean(0) for c in corners]
    light = [m for m in means if m.mean() > 215]
    if len(light) < 3:
        return im, None
    ref = np.median(np.array(light), axis=0)
    near = np.abs(a - ref).max(axis=2) < 26
    rows, cols = near.mean(axis=1), near.mean(axis=0)

    def scan(fracs):
        solid = 0
        for f in fracs:
            if f >= 0.92:
                solid += 1
            else:
                break
        feather = solid
        if solid:
            for f in fracs[solid:]:  # 水彩边缘是毛的，再往里吃掉“半纸半画”的过渡带
                if f >= 0.40:
                    feather += 1
                else:
                    break
        return solid, feather

    lim_h, lim_w = int(h * max_frac), int(w * max_frac)
    found = {
        "t": scan(rows[: lim_h + 1]), "b": scan(rows[::-1][: lim_h + 1]),
        "l": scan(cols[: lim_w + 1]), "r": scan(cols[::-1][: lim_w + 1]),
    }
    hit = {s: v for s, v in found.items() if v[0] >= max(2, 0.008 * (h if s in "tb" else w))}
    if len(hit) < 3:
        return im, None

    def to_full(side, dim_sm, dim_full):
        if side not in hit:
            return 0
        px = (hit[side][1] + dim_sm * 0.015 + 1) / dim_sm * dim_full  # 多吃 1.5% 余量，清掉毛边残块
        return int(min(px, dim_full * max_frac))

    L, R = to_full("l", w, W), to_full("r", w, W)
    T, B = to_full("t", h, H), to_full("b", h, H)
    if W - L - R < W * 0.5 or H - T - B < H * 0.5:
        return im, None
    return im.crop((L, T, W - R, H - B)), (L, T, R, B)


def prepare_image(path: str, max_edge: int = 2000, trim: bool = True, compress: bool = True):
    """返回 (data_uri, 处理说明, PIL 图像或 None)。Pillow 不可用时原样嵌入。"""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return file_to_data_uri(path), "未安装 Pillow，原图嵌入", None

    im = ImageOps.exif_transpose(Image.open(path))
    notes, box = [], None
    if trim:
        try:
            im, box = trim_paper_border(im)
        except Exception as e:  # numpy 缺失等情况：跳过裁边，不影响出图
            notes.append(f"裁边跳过（{type(e).__name__}）")
        if box:
            notes.append("裁掉纸边 左{} 上{} 右{} 下{} px".format(*box))
    if not compress and not box:
        return file_to_data_uri(path), "；".join(notes) or "原图", im

    if compress and max(im.size) > max_edge:
        im.thumbnail((max_edge, max_edge), Image.LANCZOS)
        notes.append(f"缩放到 {im.size[0]}×{im.size[1]}")
    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    buf = io.BytesIO()
    if has_alpha:
        im.save(buf, "PNG")
        mime = "image/png"
    else:
        im.convert("RGB").save(buf, "JPEG", quality=88 if compress else 95, optimize=True, progressive=True)
        mime = "image/jpeg"
    data = buf.getvalue()
    notes.append(f"{len(data) // 1024} KB")
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}", "；".join(notes), im


def analyze_cover(im):
    """
    分别模拟“标题在上（画面贴底）”和“标题在下（画面贴顶）”两种裁法，
    比较标题那块区域哪个更安静（边缘少、明暗起伏小），标题就放那边；
    再按那块的亮度决定用浅色遮罩+深字，还是深色遮罩+白字。
    """
    from PIL import ImageFilter, ImageStat

    g0 = im.convert("L")
    W, H = g0.size
    target = 210 / 297

    def visible(anchor):
        if W / H > target:  # 比 A4 宽：裁左右，居中
            nw = int(H * target)
            return g0.crop(((W - nw) // 2, 0, (W - nw) // 2 + nw, H))
        nh = int(W / target)  # 比 A4 瘦：裁上下
        top = H - nh if anchor == "bottom" else 0
        return g0.crop((0, top, W, top + nh))

    def band_stats(g, where):
        g = g.copy()
        g.thumbnail((320, 320))
        w, h = g.size
        edges = g.filter(ImageFilter.FIND_EDGES).crop((2, 2, w - 2, h - 2))
        g = g.crop((2, 2, w - 2, h - 2))
        w, h = g.size
        band = int(h * 0.38)
        box = (0, 0, w, band) if where == "top" else (0, h - band, w, h)
        busy = ImageStat.Stat(edges.crop(box)).mean[0] + 0.25 * ImageStat.Stat(g.crop(box)).stddev[0]
        return busy, ImageStat.Stat(g.crop(box)).mean[0]

    bt, lt = band_stats(visible("bottom"), "top")   # 标题在上时，上方那块
    bb, lb = band_stats(visible("top"), "bottom")   # 标题在下时，下方那块
    layout = "top" if bt < bb * 0.85 else "bottom"
    lum = lt if layout == "top" else lb
    tone = "light" if lum >= 150 else "dark"
    return layout, tone, f"上方繁忙度 {bt:.1f}，下方 {bb:.1f}，标题区亮度 {lum:.0f}"


# ── Markdown 解析 ───────────────────────────────────────────────────
def split_front(md_text: str):
    """取出第一个 # 标题和它下面紧挨着的元信息引用块，返回 (标题, 元信息, 剩余正文)。"""
    lines = md_text.splitlines()
    title, meta = None, None
    h1 = None
    for i, line in enumerate(lines):
        if line.startswith("## "):
            break
        m = re.match(r"^#\s+(.+?)\s*#*\s*$", line)
        if m:
            title, h1 = strip_md(m.group(1)), i
            break
    if h1 is None:
        return None, None, md_text
    del lines[h1]
    j = h1
    while j < len(lines) and not lines[j].strip():
        j += 1
    k = j
    while k < len(lines) and lines[k].lstrip().startswith(">"):
        k += 1
    if k > j:
        text = strip_md(" ".join(l.lstrip()[1:].strip() for l in lines[j:k]))
        if re.search(r"领域|类型|日期", text):
            meta = text
            del lines[j:k]
    return title, meta, "\n".join(lines)


def enhance_body(html_body: str, endmark: bool = True) -> str:
    """导语、章节序号、资料来源区、文末句号块。"""
    # 1) 导语：开头连续的段落（合计约 160 字以内）排成大字导语，短句开场也能整体放大
    pos, total, first = 0, 0, True
    while True:
        m = re.match(r"\s*<p>(.*?)</p>", html_body[pos:], flags=re.S)
        if not m:
            break
        n = len(re.sub(r"<[^>]+>", "", m.group(1)))
        if not first and total + n > 160:
            break
        start = pos + m.start() + m.group(0).index("<p>")
        html_body = html_body[:start] + '<p class="lede">' + html_body[start + 3:]
        pos = start + len('<p class="lede">') + len(m.group(1)) + 4
        total += n
        first = False
        if total > 160:
            break

    # 图注：去掉手写的“图：”，统一由样式自动编号
    html_body = re.sub(r'(<span class="caption">)\s*图\s*[：:]\s*', r"\1", html_body)
    html_body = cjk_quotes_html(html_body)

    # 2) 资料来源：识别标题，把它到文末的内容包进 .sources
    src = None
    for m in re.finditer(r"<h2>(.*?)</h2>", html_body, flags=re.S):
        if strip_md(re.sub(r"<[^>]+>", "", m.group(1))) in SOURCES_TITLES:
            src = m
            break
    main, tail = (html_body[: src.start()], html_body[src.start():]) if src else (html_body, "")
    if src:
        tail = re.sub(r"^<h2>", '<h2 class="sources-title">', tail, count=1)
        tail = f'<section class="sources">{tail}</section>'

    # 3) 章节序号：一、二、三……
    counter = {"n": 0}

    def number(m):
        counter["n"] += 1
        return f'<h2><span class="sec-no">{cn_num(counter["n"])}</span>{m.group(1)}</h2>'

    main = re.sub(r"<h2>(.*?)</h2>", number, main, flags=re.S)

    # 4) 段末不留孤字
    main, tail = bind_tails(main), bind_tails(tail)

    # 5) 文末句号块（放进段末不换行的那一截里，免得小方块自己掉到下一行）
    if endmark:
        idx = main.rfind("</p>")
        if idx != -1:
            if main[:idx].endswith("</span>") and main.rfind('<span class="nobr">', 0, idx) > main.rfind("</span>", 0, idx - 7):
                idx -= len("</span>")
            main = main[:idx] + '<span class="endmark"></span>' + main[idx:]
    return main + tail


def lint_svg(html_body: str, log=print):
    """SVG 图表里的白色小字、居中/右对齐文字在部分阅读器里会发虚，出图时提醒。"""
    blocks = re.findall(r"<svg\b.*?</svg>", html_body, flags=re.S)
    anchored = sum(len(re.findall(r'text-anchor="(?:middle|end)"', b)) for b in blocks)
    white = sum(len(re.findall(r'<text\b[^>]*fill="(?:#fff(?:fff)?|white)"', b, flags=re.I)) for b in blocks)
    if anchored or white:
        log(f"[提醒] SVG 图表里有 {anchored} 处居中/右对齐文字、{white} 处白色文字，部分阅读器里会发虚。"
            f"建议把数值写在色块外、用深色字，并手动算 x 坐标左对齐。")


def build_qr_uri(qr_data=None, qr_image=None):
    if qr_image and os.path.isfile(qr_image):
        return file_to_data_uri(qr_image)
    if qr_data:
        try:
            import qrcode
            qr = qrcode.QRCode(version=1, box_size=6, border=2,
                               error_correction=qrcode.constants.ERROR_CORRECT_M)
            qr.add_data(qr_data)
            qr.make(fit=True)
            buf = io.BytesIO()
            qr.make_image(fill_color="#2b241e", back_color="#ffffff").save(buf, format="PNG")
            return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        except ImportError:
            print("[WARN] 未安装 qrcode，跳过二维码")
    return None


def md_to_html(md_text, title=None, subtitle="一口气搞懂", meta_line=None, author="Snake",
               qr_data=None, qr_image=None, cover_image=None, cover_layout="auto",
               cover_tone="auto", trim=True, compress=True, log=print):
    """Markdown → 带封面的完整 HTML。title 里的 | 表示封面上手动换行。"""
    import markdown

    md_title, md_meta, body_md = split_front(md_text)
    title = title if title and title != "Snake Digest" else (md_title or "Snake Digest")
    meta_line = meta_line if meta_line is not None else md_meta
    title, subtitle = cjk_quotes(title), cjk_quotes(subtitle)
    meta_line = cjk_quotes(meta_line) if meta_line else meta_line
    title_plain = "".join(p.strip() for p in title.split("|"))
    header = title_plain if len(title_plain) <= 28 else title_plain[:27] + "…"

    html_body = markdown.markdown(
        body_md, extensions=["tables", "fenced_code", "nl2br", "md_in_html"], output_format="html5"
    )
    html_body = enhance_body(html_body)
    lint_svg(html_body, log)

    css = (CSS_TEMPLATE.replace("__HEADER__", css_str(header)).replace("__SERIF__", SERIF)
           .replace("__SANS__", SANS).replace("__LATIN__", LATIN))

    qr_uri = build_qr_uri(qr_data, qr_image)
    meta_html = f'<div class="cover-meta">{esc(meta_line)}</div>' if meta_line else ""
    sub_html = f'<div class="cover-sub">{esc(subtitle)}</div>' if subtitle else ""

    cover_uri = None
    if cover_image:
        if os.path.isfile(cover_image):
            cover_uri, note, cim = prepare_image(cover_image, max_edge=2400, trim=trim, compress=compress)
            log(f"[封面] {note}")
            layout, tone = cover_layout, cover_tone
            if cim is not None and (layout == "auto" or tone == "auto"):
                a_layout, a_tone, why = analyze_cover(cim)
                layout = a_layout if layout == "auto" else layout
                tone = a_tone if tone == "auto" else tone
                log(f"[封面] 版式 {layout} / {tone}（{why}）")
            layout = "bottom" if layout == "auto" else layout
            tone = "dark" if tone == "auto" else tone
        else:
            log(f"[WARN] 找不到封面图：{cover_image}，改用无图封面")

    if cover_uri:
        width, base = (166, 31) if layout == "top" else (136, 31)
    else:
        width, base = 154, 34
    title_parts = auto_break(title, width, base)
    title_size = fit_title(title_parts, width, base)
    title_html = "<br/>".join(esc(p) for p in title_parts)
    title_style = f' style="font-size: {title_size}pt;"'

    if cover_uri:
        scrim = SCRIMS[(layout, tone)]
        # 图比 A4 瘦时要裁上下：标题在上就贴底对齐（裁掉上方留白、保住主体），反之贴顶
        anchor = "center bottom" if layout == "top" else "center top"
        css += f"""
@page :first {{
    background-color: #faf6ee;
    background-image: {scrim}, url("{cover_uri}");
    background-size: 100% 100%, cover;
    background-position: center, {anchor};
    background-repeat: no-repeat;
}}
"""
        qr_html = f'<div class="cover-qr"><img src="{qr_uri}"/><span>{QR_HINT}</span></div>' if qr_uri else ""
        cover_html = f"""
<section class="cover has-image layout-{layout} tone-{tone}">
  <div class="cover-block">
    <span class="series">{SERIES}</span>
    <h1 class="cover-title"{title_style}>{title_html}</h1>
    {sub_html}
    <div class="cover-rule"></div>
    {meta_html}
    <div class="cover-brand">{BRAND}</div>
  </div>
  {qr_html}
</section>"""
    else:
        qr_html = f'<div class="cover-qr"><img src="{qr_uri}"/><span>{QR_HINT}</span></div>' if qr_uri else ""
        cover_html = f"""
<section class="cover no-image">
  <div class="ni-top"><span class="series">{SERIES}</span><span class="tag">{SERIES_TAG}</span></div>
  <div class="cover-block">
    <h1 class="cover-title"{title_style}>{title_html}</h1>
    {sub_html}
    <div class="cover-rule"></div>
    {meta_html}
  </div>
  <div class="ni-foot">{BRAND}</div>
  {qr_html}
</section>"""

    if qr_uri:
        colophon = f"""
<div class="colophon">
  <div class="colo-text"><span class="series">{SERIES}</span><span class="colo-line">{SERIES_TAG}</span><span class="colo-line">{BRAND}</span></div>
  <div class="colo-qr"><img src="{qr_uri}"/><span>{QR_HINT}</span></div>
</div>"""
    else:
        colophon = f"""
<div class="colophon"><div class="colo-text"><span class="series">{SERIES}</span><span class="colo-line">{SERIES_TAG}　{BRAND}</span></div></div>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{esc(title_plain)}</title>
<style>{css}</style>
</head>
<body>
{cover_html}
{html_body}
{colophon}
</body>
</html>"""


def check_update(timeout: float = 4.0):
    """GitHub 是版本权威：发现更新的版本就提醒（联网失败时静默）。"""
    if os.environ.get("SNAKE_DIGEST_SKIP_UPDATE_CHECK"):
        return
    try:
        import urllib.request
        with urllib.request.urlopen(REMOTE_VERSION_URL, timeout=timeout) as r:
            remote = r.read().decode("utf-8").strip()
    except Exception:
        return
    if remote and __version__ != "unknown" and remote > __version__:
        print(f"[提醒] GitHub 上的 snake-digest 是 {remote}，当前运行的是 {__version__}。"
              f"请提醒用户在 claude.ai 重新保存最新版技能。")


def add_common_args(parser):
    parser.add_argument("--title", default=None, help="封面标题，| 处手动换行")
    parser.add_argument("--subtitle", default="一口气搞懂", help="副标题")
    parser.add_argument("--meta", default=None, help="元信息行，如：领域：…｜类型：…｜日期：…")
    parser.add_argument("--author", default="Snake", help="作者名（保留参数）")
    parser.add_argument("--qr", default=None, help="用链接生成二维码")
    parser.add_argument("--qr-image", default=None, help="二维码图片路径")
    parser.add_argument("--cover-image", default=None, help="封面图路径")
    parser.add_argument("--cover-layout", default="auto", choices=["auto", "top", "bottom"])
    parser.add_argument("--cover-tone", default="auto", choices=["auto", "light", "dark"])
    parser.add_argument("--no-trim", action="store_true", help="不裁图片纸边")
    parser.add_argument("--no-compress", action="store_true", help="不压缩图片")
    parser.add_argument("--no-update-check", action="store_true", help="不检查新版本")
    parser.add_argument("--no-fit", action="store_true", help="不自动缩小插图来填补页底空白")


def _walk(box):
    yield box
    for c in getattr(box, "children", None) or []:
        yield from _walk(c)


def _body_kids(page):
    pb = page._page_box
    roots = [c for c in pb.children if getattr(c, "element_tag", "") == "html"]
    if not roots or not roots[0].children:
        return pb, []
    return pb, list(roots[0].children[0].children)


def plan_figure_fit(doc, widths, min_pct=60):
    """
    找一张“差一点放不下、被推到下一页开头”的插图，算出缩到多宽能放回上一页的空白里。
    返回 (图片id, 新宽度百分比) 或 None。依赖 WeasyPrint 的排版结果，出错时返回 None。
    """
    mm = 96 / 25.4
    pages = doc.pages
    for j in range(2, len(pages)):
        pb, kids = _body_kids(pages[j])
        if not kids:
            continue
        first = kids[0]
        el = getattr(first, "element", None)
        if el is None or "article-img" not in (el.get("class") or "") or not el.get("id"):
            continue
        if abs(first.position_y - pb.content_box_y()) > mm:
            continue
        ppb, pkids = _body_kids(pages[j - 1])
        if not pkids:
            continue
        last = max(k.position_y + k.margin_height() for k in pkids)
        avail = ppb.content_box_y() + ppb.height - last
        imgs = [b for b in _walk(first) if getattr(b, "element_tag", "") == "img"]
        if not imgs:
            continue
        img_h = imgs[0].margin_height()
        fixed = first.margin_height() - img_h + 9 * mm  # 页首被吞掉的上边距 + 2mm 余量
        cur = widths.get(el.get("id"), 100)
        pct = int((avail - fixed) / img_h * cur)
        if min_pct <= pct < cur:
            return el.get("id"), pct
    return None


def render_pdf(html: str, output: str, fit_figures: bool = True, log=print):
    """出 PDF。fit_figures：插图因为差一点放不下被推到下一页时，等比缩小放回上一页，避免大块空白。"""
    from weasyprint import HTML
    doc = HTML(string=html).render()
    if fit_figures:
        widths = {}
        for _ in range(5):
            try:
                plan = plan_figure_fit(doc, widths)
            except Exception as e:  # WeasyPrint 内部结构变化时，退回普通排版
                log(f"[排版] 插图回填跳过（{type(e).__name__}）")
                break
            if not plan:
                break
            fid, pct = plan
            widths[fid] = pct
            html = re.sub(rf'(<div class="article-img" id="{re.escape(fid)}")(?: style="[^"]*")?',
                          rf'\1 style="width: {pct}%; margin-left: auto; margin-right: auto;"', html, count=1)
            log(f"[排版] {fid[4:]} 缩到 {pct}% 宽，放回上一页，免得留下大块空白")
            doc = HTML(string=html).render()
    html_path = os.path.splitext(output)[0] + ".html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"[OK] HTML 已生成: {html_path}")
    doc.write_pdf(output)
    print(f"[OK] PDF 已生成: {output} ({os.path.getsize(output) / 1024:.1f} KB)")


def main():
    parser = argparse.ArgumentParser(description="Snake Digest Markdown → PDF")
    parser.add_argument("input", help="输入的 Markdown 文件路径")
    parser.add_argument("output", help="输出的 PDF 文件路径")
    add_common_args(parser)
    args = parser.parse_args()

    print(f"[snake-digest {__version__}]")
    if not args.no_update_check:
        check_update()

    with open(args.input, "r", encoding="utf-8") as f:
        md_text = f.read()

    html = md_to_html(
        md_text, title=args.title, subtitle=args.subtitle, meta_line=args.meta,
        author=args.author, qr_data=args.qr, qr_image=args.qr_image,
        cover_image=args.cover_image, cover_layout=args.cover_layout,
        cover_tone=args.cover_tone, trim=not args.no_trim, compress=not args.no_compress,
    )
    render_pdf(html, args.output, fit_figures=not args.no_fit)


if __name__ == "__main__":
    main()
