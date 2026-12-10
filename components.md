# 纸墨构件库（yb-paperflow 配套 CSS）

用法：新图先选构件组合，再从下面抄对应片段。**红色额度见 SKILL 命门**（品牌红不占额度）——多个构件都带红边时，自己数清楚。

通用底座（每张图都要）：

```css
*{margin:0;padding:0;box-sizing:border-box}
html,body{background:#FAF8F2}
body{width:2400px;height:1700px;position:relative;overflow:hidden;
  font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:#191814;
  padding:80px 120px;display:flex;flex-direction:column}
.head h1{font-family:"Noto Serif SC","Songti SC",serif;font-size:88px;font-weight:600;line-height:1.1}
.head .tag{margin-top:24px;font-size:33px;color:#6B675B}
.sec{font-size:38px;font-weight:600;margin:0 0 40px}
.sec .no{font-family:"Noto Serif SC",serif;color:#A0432A;margin-right:18px}
.sec .side{font-weight:400;font-size:28px;color:#6B675B;margin-left:22px}
.foot{margin-top:auto;display:flex;gap:24px;padding-top:72px}
.rule{height:1px;background:#DCD6C7;margin:56px 0 0}
.note{margin-top:20px;font-size:23px;color:#6B675B}
```

## 1. 主线卡 + 箭头（顺序、步骤）

```css
.row{display:flex;gap:0;align-items:stretch}
.card{flex:1;background:#F3EFE3;border:1px solid #D8D2C2;border-radius:6px;
  padding:44px 24px 40px;display:flex;flex-direction:column;position:relative}
.card h3{font-size:29px;font-weight:600;margin-bottom:18px}
.card p{font-size:23px;line-height:1.66;color:#3d3a33}
.card p + p{margin-top:12px}
.card .sub{font-size:20px;color:#6B675B;margin-top:auto;padding-top:28px}  /* 卡底浅色副标 */
.arrow{width:44px;display:flex;align-items:center;justify-content:center;flex:none}
.arrow svg{width:42px;height:20px}
```

箭头内联 SVG：`<path d="M2 13h56M46 4l12 9-12 9" fill="none" stroke="#8a8274" stroke-width="3"/>`
卡数 3~6；超过 6 张要么合并站，要么拆第二张。**卡宽／字数换算见下表**（画布 2400、body 左右 padding 120 → 内容宽 2160；箭头 44px×（N−1）；卡横内边距 24×2）：

| 卡数 N | 卡宽 | 卡内宽 | 纯中文几何上限/行 | 风格行宽（272px≈11 全角） | h3 上限（29px） |
|---:|---:|---:|---:|---|---:|
| 3 | 690.7 | 642.7 | 26 | 11 | 21 |
| 4 | 507.0 | 459.0 | 18 | 11 | 15 |
| 5 | 396.8 | 348.8 | 14 | 11 | 11 |
| 6 | 323.3 | 275.3 | 10 | 11（贴边；混排 ASCII 按像素扣） | 8 |

- 几何公式：卡宽＝（2160−44(N−1)）÷N；卡内宽＝卡宽−48。
- **常用 N=5 速查**：卡宽 396.8／卡内宽 348.8／每行≤14 字（几何上限；风格行宽见 272px 窄栏口径）。
- **短稿紧凑档 `mainline-compact-cn`（2400×1200）**：3~4 卡，正文 32px／1.58（50.6px/行），卡宽同表（N=3 690.7／N=4 507.0），每行全角 19~20／13~14；4 卡 5 行实量 1190（余量 10），空壳 1088（余量 112）；3 行卡按 100 闸会红——补内容，不缩字号。5 卡（N=5）用 `mainline-compact5-cn`（2400×1200）：卡宽 396.8px、内容宽约 344.8px、32px 全角约 10 字/行；每卡正文建议 2~3 行，塞不下回 1700 主线，不缩字号（空壳实量 1139／余量 61，2026-12-08 Edge 158）。
- 每行 ≈38.18px（23px×1.66）、frame≈1414 是"主线全构件版"的锚；换构图以 `probe` 实量为准。
- **最高卡 5～7 行**：4 行 slack≈133（太空，闸拦），8 行溢出 1700。
- 容量：每卡 ≈55～77 字（11 字/行 × 5～7 行）；整排 ≈N×55～77 字。
- 6 卡是贴边工况：混排 ASCII 按"全角 23px＋半角约 11.5px，一行 ≤264px"扣（卡内 275.3 只余 3.3px）。
- 2026-11-27 刀三核对：片段已改回母版实值（`.arrow` 44px、卡横内边距 24×2、`line-height` 1.66）；上表数值按 2160−44(N−1)、卡内宽−48 重算，**与改前相同**（表本来就用的 44／24／1.66）。

**内容溢出画布时的收放顺序（静态速查）**：probe 回的 slack < 0（溢出）时，按软→硬先收，给方向不是公式；收完重跑 probe 看 slack，回正即停：

| 溢出量 \|slack\| | 先收哪档 |
|---|---|
| 0 ～ 100 px | 轻微溢出：看 probe 单段建议，先收最近一段显式间距；收完重跑 probe |
| [100, 200) px | 段落间距（sec 下边距 40→34） |
| [200, 400) px | 卡内纵向 padding（44/40→36/32） |
| ≥ 400 px | 整版 gap／body padding（gap 44→36、body padding 80→62） |

> 实际以 `probe` 重量为准；本表只管**溢出总量**的分档方向（上面这句"给方向不是公式"说的就是总量）；**单段空白**的判据与目标值见 §1.1（probe 动态建议成对给值）。
> **不触发本表的两个区间**：`0 ≤ slack ≤ slack_max`（默认 100）既不溢出也不空洞，别收也别补，单段空白看 §1.1；`slack > slack_max` 是画布空洞，方向相反（补内容／增显式间距），**不要**收间距——收间距只会让洞更大。

表中数值对应 components 片段与 overview 整机 gap 场景；主线模板 `.card` 现值已是 `36/24/32`、且无 `.gap` 类，照表改主线前先核对模板现值，别按表空收一档。

### 1.1 单段空白判据（body 层；probe 动态建议）

总 slack 只看总量、不看分布——"总量合格但中间某两块间大段空洞"归本节判（gate 判据名 `gap.max`，与 slack 并存互不替代）。

- **边界写死 body 直接子块**：容器内的"贴底对齐"间距（如 `.card .sub{margin-top:auto}` 把卡底副标顶到卡底）是版面语言，**不判空洞**——实测正常成品卡内最大段距 114.5px，若把判据扩到嵌套按 100 判会立即误伤（166 §二.3）。
- **阈值 100 的理由**＝17 件现语料 body 顶层**显式**段距最大 64px＋56% 余量（64～100 之间无任何样本）；不是"与 slack-max 同口径"——slack-max 的 100 是总量分档边界，两者数值巧合、语义无关。
- **零高块合并**：`.gap` 这类零高显式间距容器不产生新分隔、也不许跳过——跳过会把前后拆成两段、各变小，`max_gap` 失真成假绿；gap 恰为 0.0 是真事（overview 顶层有 6 段紧贴），保留不丢。
- **亚像素容差**：判红 `gap > 100＋0.5`，报告 `round(…,1)`；真实段距带小数（465.9）。
- **gate 只看同次快照数值**：`max_gap = max(gaps)`，超限判词固定含「单段空白」token（grep 它查这条，无 `E_` 入口码，与 slack 的「画布空洞」同风格）；旧件无 GAP 段整体跳过（notes 记一句、报告形态不变）。gate 不做来源二次采样、不新增 Edge。
- **来源只服务 probe 话术、不参与判红**（`source_probe:"delta"`）：画布 +200px 复测看 Δgap——Δ≈200 → `flex_auto`（贴底 auto 吃余量）；Δ≈0 → `explicit`；其余 `unknown` 不硬猜。恒等式：auto 段 >100 时 slack 必已超限，不可能是唯一触发者。0.8 第四刀 O-3 起另带只读分因：`gap_sources_detail`（逐段 `between`／`source`／`delta`／`why`）与 `gap_sources_summary`；`why` 五枚举＝`delta_0`／`delta_200`／`delta_not_0_or_200`／`key_missing_in_second`／`delta_200_shared`（多 auto 段平分 +200）；`gap_sources` 原数组不变。
- **三支话术**（probe `suggestions`）：
  - 溢出态首条（slack < 0）：**先给收间距方向**——「内容超画布约 N px：先按 components §1 收间距（软→硬），收完重跑 probe 再看单段建议」。
  - explicit 段超限：**目标值成对给**——「收到 ≤88 需同步补 Y＝X−88 内容，否则余量会从 S 涨到 S+X−88、可能撞 slack-max」（显式段距是内容，收洞自然高同量变小、余量同量变大；class 复用会牵动母版，改定值前先核对模板现值）。不许只给一个数字。
  - flex_auto 段：**给方向＋数值区间**——补内容／降画布高（**仅自由画布；固定画布模板不可降，见下注**；给「降画布高约 N–N+12 px」，N 为收进 ≤88 所需最小下调量）／把 `margin-top:auto` 改定值（改变贴底版面语言须设计确认）；有 `--canvas` 时另给「降后余量约 X–Y」，降满会把余量压成负值则明示先补内容或同步收紧其他段；**收窄前面间距只会让洞更大（余量反而变多），别那么做**。话术尾标注「不重复判红，仅给处置方向」。话术尾注明「若用固定画布模板（--template），降画布高不可用，改补内容或调显式间距」。
- **`notes` 字段**：传 `--canvas` 且有 unknown 段时按因分句（只提示，不改判据）——有二次采样无同键段：「N 段来源未判：M 段二次采样无同键，K 段 Δgap 不贴 0／200」；否则「N 段来源未判：Δgap 不贴 0／200」；有多 auto 段平分时追加「其中 X 段为 +200 由多个 auto 段平分」。检索词「未判」「Δgap」保留。

## 2. 栅栏（并列的 N 条规矩）

```css
.fence{display:flex;gap:18px;align-items:flex-end}
.post{flex:1;display:flex;flex-direction:column;align-items:center;gap:10px}
.post .bar{width:26px;border-radius:13px;background:#A0432A}   /* 高度 120~156px 错落 */
.post .num{font-family:"Noto Serif SC",serif;font-size:21px;color:#A0432A;font-weight:600}
.post .cap{font-size:19px;line-height:1.45;color:#3d3a33;text-align:center}
```

柱子高低错落是故意的（表示"条目不等权、但都立着"）；外层套 `border:2px solid #A0432A` 的 `.gate` 框并浮一个 `.glabel` 标题时，整组算**一处红**。

## 3. 拱门（必须逐一通过的关卡）

```css
.gates3{display:flex;gap:36px}
.g3{flex:1;text-align:center;border:1.5px solid #A0432A;border-bottom:none;
  border-radius:120px 120px 0 0;padding:44px 24px 20px;background:#FDFBF5}
.g3 .idx{font-family:"Noto Serif SC",serif;font-size:34px;color:#191814;display:block;margin-bottom:8px}
.g3 b{display:block;font-family:"Noto Serif SC",serif;font-size:27px;color:#A0432A;margin-bottom:12px}
.g3 span{font-size:24px;color:#3d3a33;line-height:1.5}
```

门数 2~4；每门"一问一答"（b＝问，span＝答）。

## 4. 对比栏（A 还是 B、几种脾气）

```css
.soul{display:flex;gap:48px}
.soul .cell{flex:1;border-left:6px solid #191814;padding:24px 0 24px 30px}
.soul .cell.red{border-left-color:#A0432A}
.soul .cell b{display:block;font-family:"Noto Serif SC",serif;font-size:33px;font-weight:600;margin-bottom:18px}
.soul .cell span{font-size:25px;line-height:1.68;color:#4a463d}
```

2~4 栏；**只挑一栏**用 `.red`（那就是全图的一处红）。

## 5. 题眼红框（立场与金句）

```css
.motto{margin:34px 0 0;border:2px solid #A0432A;border-radius:10px;padding:22px 40px;background:#FDFBF5;
  font-family:"Noto Serif SC",serif;font-size:36px;color:#A0432A;text-align:center}
```

一张图最多一个；放了它，其他构件就该收敛成黑线。

## 5.5 骨架承载默认规则（同管线多张图要长得像一套）

- **题眼红框（§5）**：承载用户点名的核心结论/金句，全图最多一个。
- **页脚胶囊（§6）**：稿里写"图底下写一句总结"时默认落这里，不另放题眼。
- **对比栏（§4）**：需要并列比较立场时才用，不与题眼抢同一句。
- **终点条（§7）**：只表达交付结果，不另补"交付站"。
- 以上是默认值，人可按稿子改；但同一项目各张图须用同一套口径，别临场各拍各的。

## 6. 胶囊行（要点收口）

```css
.foot i{flex:1 1 auto;min-width:max-content;white-space:nowrap;font-style:normal;text-align:center;font-size:24px;
  color:#A0432A;border:2px solid #A0432A;border-radius:999px;padding:16px 8px;background:#FDFBF5}
```

3~5 颗。**正常 3～5 颗必须单行**（`min-width:max-content` 保证内容不被压折）；**行宽 ≤ 内容宽（2160）**，超宽 gate 红（精简文案或收 gap）。别缩字号到下限以下；`white-space:nowrap` 只保证单行，超宽仍靠 gate 行宽判据拦。

## 7. 终点条（结果长什么样）

```css
.endline{display:flex;align-items:center;justify-content:center}
.endline .step{background:#F3EFE3;border:1px solid #D8D2C2;border-radius:8px;padding:14px 30px;font-size:25px;color:#3d3a33}
.endline .arr{width:44px;text-align:center;color:#8a8274;font-size:28px}
.endline .final{border:2px solid #A0432A;color:#A0432A;font-family:Consolas,monospace;background:#FDFBF5}
```

最后一格 `.final` 是"用户主场"（如 `remaining=[]`）。

## 8. 泳道（谁在什么时候做什么、谁与谁同时）

纵向＝角色轨道，横向＝阶段推进；**并行是真信息时才用泳道**，只是交接顺序就用主线型。

```css
.lanes{border:1px solid #D8D2C2;border-radius:8px;overflow:hidden}
.lane{display:flex;border-top:1px solid #DCD6C7}
.lane:first-child{border-top:none}
.lane .who{width:210px;flex:none;background:#EDE7D8;display:flex;flex-direction:column;align-items:center;justify-content:center;
  font-family:"Noto Serif SC",serif;font-size:29px;color:#191814;border-right:1px solid #D8D2C2;padding:14px;text-align:center}
.lane .who small{font-family:"Segoe UI","Microsoft YaHei",sans-serif;font-size:19px;color:#6B675B;margin-top:8px}
.lane .cells{flex:1;display:flex}
.lcell{flex:1;display:flex;align-items:center;justify-content:center;padding:12px 14px;
  border-left:1px dashed #DCD6C7}
.lcell:first-child{border-left:none}
.act{background:#F3EFE3;border:1px solid #D8D2C2;border-radius:6px;padding:12px 16px;
  font-size:23px;line-height:1.5;color:#3d3a33;text-align:center}
.act b{display:block;font-size:24px;color:#191814;font-weight:600;margin-bottom:4px}
.act.stop{border:2px solid #191814}
.act.key{border:2px solid #A0432A;color:#A0432A;font-weight:600}
.act.key b{color:#A0432A}
.lcell .none{color:#C9C3B4;font-size:22px}               /* 该角色此阶段无事＝留白，别硬填 */
.phase{display:flex;margin:0 0 14px;padding-left:210px}
.phase .ph{flex:1;text-align:center;font-size:26px;color:#6B675B;letter-spacing:.03em}
.phase .ph .n{font-family:"Noto Serif SC",serif;color:#191814;margin-right:10px}
.phase .ph.hot{color:#A0432A;font-weight:600}
```

**类名必须带构件前缀（这条是踩出来的）**：泳道单元当年写成裸 `.cell`，与对比栏的 `.soul .cell` 撞名——同页一放，泳道格子继承了 `border-left:6px` 和 `padding:24px 0`，整张错位；来料检验那张临时把对比栏改名 `.cell2` 才绕过。**规矩：每个构件的类带自己的前缀（`.lcell/.act/.who`、`.soul .cell2`、`.gate/.post`、`.g3`、`.endline .step`），抄片段时先检查同名类是否已存在。**

规矩：
- 阶段表头 `.phase` 与 `.cells` 同宽（都用等分 flex），列对不齐就白画；
- **无事可做的格子留白**（`.empty` 或干脆空着），填假动作是泳道最常见的谎；
- **旧规矩（0.5 及以前）**：跨道交接用一条细线或 `↓` 字符，不画满屏箭头（0.6 起改用 8.1 标准连接构件，本句保留作历史口径）；现行 link 已上线，见 SKILL 命令表与本节 8.1。
- 角色 3~5 条、阶段 4~6 列；再多就分图。
- 一处红给"卡住全局的那一步"，别给每条道都上色。
- **表头必须与列对齐**：`.phase{padding-left:210px}` 里的 210 必须等于 `.lane .who` 的 width，改一处必改另一处（对不齐＝整张图错位）。
- **改列数（5 列母版改 4 段；4 段稿直接用 `templates/swimlane4-cn.html`）**：删列必须同步删 `.phase` 里对应一个 `.ph`，以及每条 `.lane` 里对应一个 `.lcell`，漏一处整张歪；表头列数与每条道的格子数始终相等。
- **断行按列实宽，不按 272px 窄栏**：泳道卡宽按列实宽（§1 换算表；N=5 卡内宽 348.8），272px／11 全角是中文窄栏口径（§11），不适用泳道；照 11 全角断行会把卡内字挤成多行。
- 实测基线（2026-11-17 来料检验）：4 道 × 5 列、卡内三行字，自然高 1642 / 画布 1700（余量 58），与同项目主线型 58／55 一致；若加到 6 道或卡内四行，先探针量高再决定收哪一档间距。

### 8.1 标准连接构件（跨道交接／往回走／并行）

**（1）声明式结构**：只声明“从哪张卡到哪张卡、什么类型”，坐标交给 `link` 命令算。

```html
<!-- 动作卡：需要作为端点的加唯一 data-node -->
<div class="act" data-node="exec-find">……</div>
<!-- 连接容器：放在 .lanes 内、与 .lane 同级、置于末尾 -->
<svg class="swim-links" aria-hidden="true">
  <defs><!-- 箭头 marker，见（3） --></defs>
  <g class="swim-link" data-from="exec-find" data-to="need-confirm"
     data-kind="back" data-link-sig="……"></g>
</svg>
```

`data-link-sig` 由 `link` 命令写入（0.6 已上线，见 SKILL 命令表）；`data-node` 全图必须唯一，重名会连错卡（0.6 单 C 起由 `E_LINK_DUP_NODE` 拦）。

**（2）构件 CSS**：覆盖层定位＋三 kind 线型，色板只用 `#191814`／`#8a8274`。

```css
.lanes{position:relative}                                  /* 覆盖层的定位上下文，只加这一条 */
.swim-links{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3}
.swim-link path{fill:none;stroke:#191814;stroke-width:3}
.swim-link[data-kind="back"] path{stroke-dasharray:10 8}   /* 回退：虚线 */
.swim-link[data-kind="handoff"] path{stroke:#8a8274}       /* 交接：灰墨 */
/* parallel 实线、双向箭头；具体配色以全节视觉统一为准，不得引入色板外颜色 */
```

实测口径（154/155 落码后现量，link 与 gate 同源共用，不另写数）：

- **12px 量法**：卡片上下留白取窄者 12px（上 13／下 12 的 1px 差来自 `.lane` 的 1px border-top，不是抖动）；分隔线水平段的 y 分层槽位按“离卡 ≥2px”收放。
- **可用 y 通道＝道数−1**：最外两条 lane 边界距 `.lanes` 边缘不足 8px 会被边界带滤掉（4 道→3 条），每条 ×5 个偏移位（0／±4／±8，±12 被留白拒）＝15 个 y 位。
- **阈值 2·4·8**：线↔卡 2px（`_LINK_BAND_PAD`）、线↔线 4px（`_LINK_GAP`）、线↔`.lanes` 边界 8px（`_LINK_EDGE_MARGIN`），link 与 gate 读同一组常量。
- **#23 拥挤提示（只提示，不改坐标）**：|`x_offset`|／|`y_offset`| ≥8px（同槽第 4 条起）或水平段距上下卡 <6px 时，link 报告该条 `crowding:true`＋`crowding_hint`；不改布线、不挡 `--apply`。x 向单槽 7 档（0／±4／±8／±12），第 8 条起才是“槽占满”；y 向 ±12 多被卡留白拒（本版实测）。

**（3）箭头 marker**：单向／双向复用同一 marker。

```html
<defs>
  <marker id="linkMarker" viewBox="0 0 12 12" refX="10" refY="6"
          markerWidth="10" markerHeight="10" orient="auto-start-reverse">
    <path d="M1 1L11 6L1 11" fill="none" stroke="#191814" stroke-width="2"/>
  </marker>
</defs>
```

`refX=10`（viewBox 12）把锚点设在箭头中后段：markerWidth／Height=10 时箭头尖越过锚点约 0.8px、整枝沿切向不超约 8px，12px 卡内 padding 装得下，不会伸进字区；gate 判几何**消费 marker 真实墨迹轮廓**——内容轮廓（path 全命令 M/L/H/V/C/S/Q/T/A/Z＋line／polyline／polygon／rect／circle／ellipse）× 完整 `preserveAspectRatio`（meet／slice／none × 九档 align，缺省／非法按 xMidYMid meet）× `markerUnits`／ref／orient 仿射链；描边按 linecap／linejoin／miterlimit 生成矩形＋端帽＋join 多边形，填充按隐式闭合多边形；屏幕卡 rect（∩ overflow 视口）逆变换回内容坐标后判**正面积**相交。**端点卡按槽位局部豁免**：start 只豁免 from 卡、end 只豁免 to 卡，且只裁端点圆域（R＝half＋BAND_PAD）——不再整卡豁免，也不再只认 path 段。

**（4）三 kind 判据（合取式，互斥完备）**：

- `handoff`：`from.lane != to.lane` 且（`to.col > from.col`，或同列且 `to.lane > from.lane`——仅向下）（实线、单向、往前走）。
- `parallel`：`from.col == to.col` 且 `from.lane != to.lane`（实线、双向、同时不同人）。
- `back`：`to.col < from.col`（虚线、单向；同 lane／跨 lane 均可）。
- 同 lane 且 `to.col > from.col`：关系成立但列序已隐含 → **多余线**（0.6 单 C 起报 `E_LINK_KIND_REDUNDANT`），删线，不是新类型。
- **同列向下交接可用 handoff（单箭头）；同列向上仍不合法（留 back 后续单）；同列异道双箭头仍用 parallel**——不要硬画回环箭头，改用文字注释或拆图；`link` 报告会以 `same_col`／`same_col_count` 列出未画线的同列跨道候选（已排除已声明对），交付说明可直接引用；候选自 0.7 起带 lane_from_name／lane_to_name（该道 .who 角色名，按文档序＝lane_y 升序；取不齐为 null）；新 kind 列 0.7 议题。

**（5）用法**：母版已内置连接构件 CSS（`.swim-links`／`.swim-link`），需要连接时只从（1）复制 HTML 结构，连接坐标由 `link` 自动布线，不靠手工绝对坐标。需要补同列未声明线时，先用 `same-col <link报告.json>` 把报告 `same_col` 候选转成可粘贴的空开闭 `<g class="swim-link">` 片段（`--col` 1 起过滤、`--kind handoff` 只出同列向下），粘进 `<svg class="swim-links">` 后照旧 `link --apply` 布线——只生成片段，不自动改源。

## 9. 分族栏（并列同类项：是什么＋举几个＋一句提醒）

对比栏的变体，专门放"四个族／五种模式"这种**每项都带一小段例子和一句小字**的并列项。类名必须用 `.fam`，别跟 `.soul .cell` 抢。

```css
.fams{display:flex;gap:48px}
.fam{flex:1;border-left:6px solid #191814;padding:20px 0 20px 30px}
.fam b{display:block;font-family:"Noto Serif SC",serif;font-size:33px;font-weight:600;margin-bottom:16px}
.fam span{display:block;font-size:24px;line-height:1.62;color:#4a463d}
.fam span + span{margin-top:10px}
.fam i{display:block;font-style:normal;font-size:20px;color:#6B675B;margin-top:14px}
```

- `b`＝族名，`span` 第一段＝是什么，第二段＝举几个，`i`＝一句提醒（免责／口径／参数）。
- **并列不是顺序：分族栏不许加 ①②③④**（加了读者会以为是流程）。顺序感交给主线卡。
- 英文档：`b` 换 Georgia、`span` 23px、`i` 20px；`hyphens:auto; overflow-wrap:anywhere` 挂在 `.fam` 上。

## 10. 品牌标志入图（角落署名）

```css
.head{display:flex;align-items:center;gap:40px}
.head .ht{flex:1}
.head .mark{flex:none;width:184px;height:184px;color:#191814}
```

```html
<svg class="mark" viewBox="82 82 348 348" fill="none" role="img" aria-label="…">
  <g stroke="currentColor" stroke-width="24.3" stroke-linecap="round" fill="none">…</g>
  <circle cx="220" cy="112" r="30" fill="#A0432A"/>
</svg>
```

- **先收画框再摆**：定稿 SVG 多是 512 方框、内容只占中间一块；直接放整框会右边空一截、压不住正文右缘。把 viewBox 收到内容实际外接框（A2 实测 `82 82 348 348`），**图形坐标一个不动**。
- 尺寸 ≤ 标题块高，否则把整张画布顶高，得回头收间距。
- 标志里那颗 accent 属**品牌红**，不占强调红额度（见 SKILL 命门的两类红）。

## 11. 中文窄栏的手工断行（英文不用）

中文文本块宽度 ÷ 字号 ≈ 每行全角字数（2400 画布、**文本块 ≤272px（≈11 全角）**、23px → **每行 ≤11 全角字**）。卡内宽度按 §1 换算表，**不要把 272px 当卡宽**；泳道卡按列实宽（§8），不是 272px 窄栏。自然折行会把"空值／默认／透明底／可编辑"从中间劈开，所以**逐行 `<br>` 钉死**，每行按上限手算。

- 英文**不要**照搬：断点只在空格／连字符／斜杠，自然折行不拆词。
- 改了文案必须重排一遍行，并 `probe` 重量自然高。
- 数"有没有折行"时，字母下伸部（g/y/p）与正文行之间会断 4~6px，合并间隔要用 **10px**，用 4px 会把单行判成两行。
- **缩略可读性（人工二选一，交付单已列两框，两框都空＝未填）**：按 41.7% 缩略判，**下列任一命中即勾“缩略不可读”，并在交付说明写一句“命中哪条”**：①**字号线**：最小字号 ×0.417 < 10px（23px→9.6、20px→8.3、19px→7.9；本包正文档位一律在线下）；②**形态线**：含 `.src` 对拍块、或存在 ≥2 行的连续长段落／密排字块——**不看字号，一律判糊**。两条都不命中才可勾“缩略可读”。这条归人、不进 gate 硬判据。**且字号是必要不充分**：同在下限之下，**19px 的短标签（泳道道名小注）仍认得出，20px 的长段落（`.src` 对拍块）直接成糊**；糊不糊还看排布密度与字块长度，**长段落／密排字块优先判糊**（视觉复核 2026-12-04 六张图两轮实测）。

## 中英字号档（同一版式，实测 2026-11-22）

| 元素 | 中文 | 英文 |
|---|---|---|
| 卡片正文 | 23px / 行高 1.66 | 22px / 行高 1.5 |
| 分族栏正文 | 24px | 23px |
| 胶囊 | 24px | 22px（英文短式仍 41 字符） |
| 题眼红框 | 36px | 34px |
| 卡内边距 | 32/24/28 | 32/22/28 |
| 标题衬线 | Noto Serif SC | Georgia |

同一套版式英文天生高 25~30px，做中英对前先算进余量。

## 12. 对拍正文块 `.src`（仅 `gate --draft` 用）

`--draft` 是逐字多重集对拍：文字稿里每个内容字都必须在可见 DOM 出现。原稿里"图底下写……"这类被引用句，进正文会顶爆版面，才需要一块独立承载。`.src` 就是这块，**不是正文第二份**。

- **只在用 `--draft` 时出现**；不用 `--draft` 的图不许挂 `.src`。
- **字号档**：20px 起、行高 1.45；优先 23px/1.66（与卡片正文同档）。**不许低于 20px**，更不许 12px 灰字凑数——41.7% 缩略下 20px 只剩约 8.3px，本来就判"缩略不可读"，靠原图兜底，不靠缩字。
- **样式（母版已带，业务件别再定义同名类）**：
  `.src{margin-top:28px;padding-top:18px;border-top:1px solid #DCD6C7;font-size:20px;line-height:1.45;color:#6B675B}`
- **宽度与折行**：宽度随正文（body 内容宽）；这里不是 §11 的窄栏，中文也允许自然折行，不用逐行 `<br>`。
- **容量**：整块高 ≤ 画布高 12%（2400×1700 → ≤204px）。超了先删正文里重复的话；仍超就换承载——拆第二张图，或把这句退回正文分栏。**不许缩字号**。
- **交付**：挂了 `.src` 的图，交付单"缩略可读性"必须勾"缩略不可读（靠原图兜底）"，交付说明写明"图底 `.src` 为逐字对拍承载"。
- **块首文案**：可写"文字稿原文（逐字保留供核对）："开头；这句是新增文字，不是原稿内容，别混进 `--draft` 的逐字口径里核对。

### 12.1 行级 `data-quote-for`（0.9 C2）

`.src` 内每个承载行（`<p>`）可带一个属性 `data-quote-for`，值是**目标卡的 `data-node`**（与 `link`／GEOM 同一套节点名）：

```html
<div class="src">
  <p data-quote-for="tech-visit">“原稿里被引用的那句话，逐字保留。”</p>
  <p data-quote-for="quote-review">“第二句引用，对应另一张卡。”</p>
</div>
```

- **只支持行级**：`.src` 容器本身不带该属性，多行分别声明。
- **不渲染可见文字**：属性只进 gate 报告 `quote_map`，图上不加“对应某某卡”标签——不动版面、不动缩略口径。
- gate 报告新增只读映射 `quote_map`：逐行 `{src_index, quote_for, line, resolved}`（`src_index` 按全文档 `.src` 承载行（跨块）顺序从 0 全局连续；`quote_for`＝属性值；`line`＝该承载行 `<p>` 在源 HTML 的 1-based 行号（CRLF 经通用换行归一后不漂）；`resolved`＝值在 `[data-node]` 集合内）。未命中**不判红**，只在 `notes` 写 `quote_for_unresolved: <name>`；不进 `fails`、不改 `ok`。
- 无 `.src`／无属性／不带 `--draft`：`quote_map: []`（字段恒在）。不改 `--draft` 逐字多重集口径（属性不渲染）。

6 个 CN 模板的卡/动作卡已预置 `data-node="node-N"` 占位（2026-12-08 C2b）。复制母版后先把占位改成语义名（全图唯一），`.src` 的 `data-quote-for` 填同名；仅做引用映射、不布线时也允许保留占位，但不得跨图复用同一业务名。

## 13. gate/2 顶层键白名单与惰性集（deliver 收报告的口径）

`deliver` 只收顶层键都在 `_GATE2_REPORT_KEYS`（gate/2 白名单，现 48 键；0.9 C2 增 `quote_map`——具名报告键、不参与判定）里的报告。**名单＝允许出现，惰性集＝允许被忽略**，两回事：

- **白名单**：名单外的键一律 `E_DELIVER_REPORT_UNKNOWN_FIELDS` rc=2；名单键**只增不减**，不删不改现有键。
- **惰性集** `_GATE2_INERT_KEYS`（恰三键 `notes`／`fails_view`／`next`）：允许出现、但判定链一律不读——不进 `_verdict_payload`（`verdict_digest`）、不被 `_deliver_selfcontradiction`（闸 B）读、不被 `_gate_fails_view`／gate 复跑读。`next` 是提示不是交付证据，`report --verify` 不校验它。**只收这三键，不搞开放集**：新增惰性键必须单独开单，不许用 `...` 或动态收集扩集。
- **判词两层**：名单外的键里有真夹带 → `detail=keys`（防夹带文案保留）；全部落在惰性集 → `detail=inert_lag`（名单滞后于生产端，按工单扩名单，不是夹带）。
- **扩名单政策**：新增键须 **producer 对平**（gate 真能产出）＋ **工单写产出点行号**。`guard_checks` 反向校验：G12c「名单键 ⊆ 真绿报告键 ∪ 条件追加键（`fails_view`／`material`／`link_source`／`link_mode`／`user_script_count`）∪ legacy」、G12d「惰性集 ⊆ 名单且恰三键」。
- **legacy 单列**：`link_geometry_source`（C3 已删，存量真报告 1 份仍带）只进 legacy，不许混进 producer 产出。
- **升版线**：扩惰性名单（提示键）不升 schema；判据／判定字段变更才升 gate/3。
