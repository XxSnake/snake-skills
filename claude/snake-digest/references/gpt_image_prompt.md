# Snake Digest 图片生成指令模板

> 本文件是给 Claude 写图片任务文件时参考的模板。Claude 在输出 `_图片任务.md` 时，应按照这个模板的格式来组织内容，让用户可以直接复制粘贴给 ChatGPT 使用。

## 输出格式

图片任务文件 `[主题名]_图片任务.md` 的结构如下：

```markdown
# 图片生成任务：[文章标题]

请按以下清单逐张生成图片。

## 统一风格要求

- 风格：暖色调水彩/淡彩插画风格（warm-toned watercolor editorial illustration）
- 色调：偏暖黄、米白、棕褐，与泛黄纸张的阅读背景协调
- 构图：简洁清晰，主体突出，画面铺满到四边，不要纸边、白边、画框
- 硬性规则：画面中不要出现任何文字、字母、数字
- 用途：嵌入PDF科普长文，配合正文辅助理解概念
- 比例：封面竖版 2:3，正文插图横版 3:2

## 图片清单

### 封面：img_cover.png

**画面描述**：[中文描述：氛围和核心意象；上方三分之一留白给标题，主体在中下部]

**英文Prompt**：
warm-toned watercolor editorial illustration, [概念性描述], grand cinematic composition, atmospheric, main subject in the lower two thirds, calm uncluttered upper third with soft sky or plain background, vertical 2:3 portrait format, full-bleed edge-to-edge, no white border, no paper margin, no frame, soft golden lighting, no text, no labels, no letters, no numbers in the image

---

### 第1张：img_01.png

**插入位置**：「[章节名]」章节，[简述上下文]

**画面描述**：
[中文描述，让用户看懂画的是什么]

**英文Prompt**：
warm-toned watercolor editorial illustration, [英文描述], soft golden lighting, clean composition, horizontal 3:2, full-bleed edge-to-edge, no white border, no frame, no text, no labels, no letters, no numbers in the image

---

### 第2张：img_02.png

...（以此类推）
```

## Prompt写作规范

### 图片类型及对应prompt策略

**场景图**（把类比场景画出来）：
- 描述具体的人物、环境、动作
- 强调日常感和生活气息
- 示例："warm-toned watercolor editorial illustration of a small bubble tea shop owner shaking hands with a supplier across a wooden counter, warm golden lighting, cozy atmosphere, full-bleed edge-to-edge, no white border, no text"

**机制示意图**（解释流程或关系）：
- 用视觉隐喻而非抽象图表
- 示例："warm-toned watercolor editorial illustration showing three connected scenes: a farmer in a wheat field, a trading floor building, a bakery, representing the futures market supply chain, full-bleed edge-to-edge, no text no labels"

**历史场景图**（给故事配画面）：
- 描述时代感、地点特征、氛围
- 示例："warm-toned watercolor editorial illustration of the London financial district in 1992, dark storm clouds over old stone buildings, traders rushing on the street, warm sepia tones, full-bleed edge-to-edge, no text"

**对比/概念图**（视觉化抽象概念）：
- 用具象物体隐喻抽象概念
- 示例："warm-toned watercolor editorial illustration, split composition: left side a shield protecting a small shop from rain, right side a surfer riding a big wave, warm tones, full-bleed edge-to-edge, no text"

**封面图**（满版背景）：
- 偏氛围和概念感，不要具体场景细节
- 上方三分之一安静留白，主体在中下部；脚本会把标题放到更安静的一侧
- 示例："warm-toned watercolor editorial illustration, a vast golden wheat field under a wide pale sky, a lone grain silo in the lower third, calm uncluttered upper third, vertical 2:3 portrait format, full-bleed edge-to-edge, no white border, no paper margin, no frame, no text"

### 硬性规则

1. 每张prompt开头都加风格锚定词 `warm-toned watercolor editorial illustration`
2. 每张prompt都加 `full-bleed edge-to-edge, no white border, no frame`。水彩风格很容易被画成带一圈白纸边的样子，铺到封面上就成了白边（脚本会自动裁掉浅色纸边，但从源头避免更干净）
3. 每张prompt末尾都加 `no text, no labels, no letters, no numbers in the image`
4. 中文描述和英文prompt都要写，中文让用户看懂画的是什么，英文给模型用
5. 文件名统一用 `img_01.png`、`img_02.png` 递增编号，封面图用 `img_cover.png`
6. 一篇文章通常 3-6 张正文图 + 1 张封面图
7. 封面图竖版 2:3（最接近 A4，铺满时裁切最少）；正文图横版 3:2

### 不要生成的图片类型

- 纯装饰性的配图（跟理解无关的）
- 数据图表（这个用HTML组件做，不用图片）
- 包含文字/标签的图（生图模型画出来的文字通常是乱码）
- 真实人物肖像（涉及版权和隐私）
