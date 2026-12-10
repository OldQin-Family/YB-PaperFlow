# gate 入口码与判词分册

> 主文档：[../SKILL.md](../SKILL.md)；其余错误码见 [pitfalls.md](pitfalls.md)。

## 报告里的 fails_view（#21 起）

gate 报告在 `fails` 非空时会多带一个只读视图 `fails_view`：每条含 `raw`（判词原文，与 `fails` 同序）、`code`（`E_` 码；**纯中文判词为 null，不是缺码**——修法看 `advice` 与 `pitfalls` 两栏，别盯着 `code`）、`detail`、`advice`（中文修法）、`pitfalls`（`references/pitfalls.md#章节名`）。
`fails` 本身格式不变；rc 与判定不受影响。

**`next`（0.8 第四刀 F-3）**：绿件（`fails` 空）顶层 `next` 是一条可复制的 `deliver` 命令（PowerShell 单引号；只含 basename 与三个占位符——报告名 `<gate-report.json>`、`--to`、`--name`；附件与 `--confirm` 按本次 gate 入参补齐；报告名不写 `basename(report)`，报告内容不随 `--report` 文件名变化）；红件 `next=[]`；未带 `--report` 时给一句「先落报告再交付」的提示。`next` 是惰性提示键：不进 `verdict_digest`、deliver 不消费，经工单留档入 gate/2 顶层键白名单（47 键）——判据／判定字段变更才须升 gate/3。

**`quote_map`（0.9 C2）**：`.src` 行级 `data-quote-for` 的只读映射（`src_index`／`quote_for`／`line`／`resolved`；`line`＝`.src` 承载行 `<p>` 在源 HTML 的 1-based 行号）；未命中只在 `notes` 写 `quote_for_unresolved: <name>`，**不进 `fails`、不改 `ok`**、不进 `verdict_digest`。

**`E_DELIVER_REPORT_UNKNOWN_FIELDS` 两层判词（0.8 第四刀 4B-1）**：deliver 收报告先过 gate/2 顶层键白名单（`_GATE2_REPORT_KEYS`；名单＝允许出现，名单键只增不减），名单外的键一律 rc=2、同一个码，判词分两层——`detail=keys`：**真夹带**，白名单之外的字段一律拒收（G10 夹带 `canvas`／`lang` 仍是这层）；`detail=inert_lag`：**名单滞后**，未知键全部落在惰性集 `_GATE2_INERT_KEYS`（恰三键 `notes`／`fails_view`／`next`；惰性集＝允许被忽略——不进 `_verdict_payload`、不被 `_deliver_selfcontradiction` 读、不被 `_gate_fails_view`／gate 复跑读）而名单尚未收录，按工单扩名单，不是夹带。两层同报时（既有夹带又有滞后键）以 `detail=keys` 为准并追加「另有名单滞后键」。扩惰性名单不升 schema；判据／判定字段变更才升 gate/3。

**gate 的入口码**（以 `paperflow.py` 为准，2026-11-26 逐个 grep 核过；码后 `detail=` 说明是哪一项）：

| 入口码 | 什么时候报 | 常见 `detail` |
|---|---|---|
| `E_PAIR_MISMATCH` | `--pair` 缺失／读不出／与实件不符；`--canvas` 与 pair、模板画布对不上；文字稿读不出或为空 | `pair_required`、`canvas_cli`、`canvas_png`、`template_cli`、`html_sha256_16`、`png_bytes`、`package_version`、`draft_unreadable`、`draft_empty` |
| `E_DRAFT_LOCK` | `--draft-lock` 与冻结稿、确认来源对不上（来源带子目录时判词里会提 deliver 侧的对应码 `E_DELIVER_CONFIRM_SUBDIR`） | `lock_unreadable`、`lock_schema`、`draft_unreadable`、`confirmation_source_subdir`、`confirmation_sha256` |
| `E_TERMS` | `--terms` 读不出／结构不对，或术语禁用写法命中、required 术语缺 | `terms_unreadable`、`terms_schema`、`forbidden`、`required_missing` |
| `E_PILL_WRAP` | 胶囊文字折行（`item_lines`：每颗须 1 行）或整行超出内容宽（`row_width`：**行宽超限，不是文字折行**）——判词带固定 token **"有胶囊折行"**（`row_width` 判词中该 token 仅兼容检索） | `item_lines`、`row_width` |
| `E_PILL_STRUCTURE` | HTML 里没有 `.foot`、块内 0 颗、解析异常，或 DOM 与 HTML 的 `.foot` 结构对不上 | `foot_missing`、`foot_empty`、`parse_error`、`structure` |
| `E_DOM_SNAPSHOT` | 可见 DOM 快照拿不到（Edge 起不来、超时、没探针值、解析失败）——闸 fail closed，不回退源码正则 | `edge_rc`、`timeout`、`no_payload`、`parse` |
| `E_DOM_UNSTABLE` | 同一份 HTML 连跑两次可见文本 SHA256 不同。**本工具只支持静态页面**：页面含动画／`setInterval`／`requestAnimationFrame`／会变的文字时必然触发（不是偶发故障） | — |
| `E_BODY_HEIGHT_MISSING` | 量不到自然高，或三次探针极差 >2px | `probe_file_changed`、`unstable_probe` |
| `E_LANG_INVALID` | `--lang` 不是 `cn`／`en` | — |
| `E_CHECK_SKIPPED` | 必检项没跑成（比如快照失败后文字稿对拍没执行）——记不过，不许 `ok=true` | — |
| `E_DRAFT_MATERIAL_MIXED` | `--draft` 里混着制作指令却没给 `--material-plan` | — |
| `E_MATERIAL_PLAN_UNAPPROVED` | 计划 `approved=false` | — |
| `E_MATERIAL_PLAN_MISMATCH` | 计划没有摘录记录，或摘录指纹与 `--draft` 不符；或计划里的 segments 与生成摘录时不一致 | `segments_stale` |
| `E_MATERIAL_PLAN_SCHEMA` | 计划不是合法 JSON、schema 不对、缺字段 | `unsupported_feature:<值>`、`segments_out_of_range`、`segments_order`、`segments_gap`、`segments_first_start`、`segments_last_end`、`segments_bad_role`、`segments_single`、`segments_zero_width`、`segments_on_content`、`segments_undeclared`、`segments_report_structure`、`segments_draft_preview` |
| `E_MATERIAL_PLAN_UNREADABLE` | `--material-plan` 文件读不到 | — |
| `E_MATERIAL_PLAN_DRIFT` | `--approve` 沿用旧计划时，行数／行文本／role 与当前素材对不上（人工改判不能静默回落；rc=2、两件不写） | — |
| `E_MATERIAL_EXCERPT_EMPTY` | `--approve` 后 content 行为 0、摘录 0 字节（两件不写；`E_MATERIAL_SOURCE_CHANGED` 优先） | — |
| `E_MATERIAL_PATH_ALIAS` | 素材／计划／草案路径别名或落点非法（指向素材本身、同一文件、交付位） | `segments_draft_name`、`segments_draft_in_delivery`、`segments_draft_alias` |
| `E_NATURAL_MANUAL_NOT_ALLOWED` | 生产闸传了 `--natural` 手工值 | — |
| `E_OUTPUT_PATH_ALIAS` | `--report` 与任一输入指向同一文件 | — |
| `E_PAIR_LANG_MISMATCH` | pair 的 template 要求的语言与 `--lang` 不符 | — |
| `E_GATE_INPUT` | 输入件不可用；PNG／HTML 缺件、输入件取指纹失败，或 gate 主件超过 32 MiB（4C-4：html／png／pair 单件上限；超限 fail-closed，不启 Edge） | `png_missing`、`html_missing`、`html_encoding`、`html_read`、`png_read`、`single_file` |
| `E_GATE_EARLY_EXIT` | **不是闸判出来的**：闸没跑完时留在报告里的失败占位标记，看到它说明上一次 gate 中途退出了 | — |
| `E_LINK_BAD_REF` | 泳道连接声明：`.swim-link` 的 data-from／to 指向的 data-node 不在 GEOM 里，或 from==to（自环），或端点不在泳道结构内 | `missing`、`self_loop`、`structure` |
| `E_LINK_DUP_NODE` | data-node 全图不唯一（重名会连错卡） | — |
| `E_LINK_STALE` | `data-link-sig` 与现算不符，或声明缺 sig（不设白名单）——重跑 `link --apply` 刷新；另 detail=endpoint_drift：path 首末点仍落在声明卡锚点边线上、沿边偏离当前锚点超 0.5px（改版面未重跑 link；离边位移归 `endpoint_off_card`）。 | — |
| `E_LINK_OVERLAP` | 连接线段压卡（非端点卡：rect 外扩 2px＋笔宽半宽判相交；**端点卡按槽位局部豁免**：只裁 P0／P1 圆域 R＝half＋BAND_PAD，圈外命中报 `detail=endpoint_path`）。`E_LINK_MARKER_OVERFLOW` 走 **marker 真实墨迹**：内容轮廓（path 全命令＋line／polyline／polygon／rect／circle／ellipse）× 完整 `preserveAspectRatio`（meet／slice／none×九档 align）×markerUnits／ref／orient 仿射链；描边消费 linecap／linejoin／miterlimit，填充隐式闭合并集；屏幕卡 rect（∩overflow 视口）逆变换回内容坐标判**正面积**（eps＝0.01px²）；失败记录带 slot／target／hit 区间／`approx`（保守外扩来源）。start 槽只豁免 from 卡、end 槽只豁免 to 卡，其它卡（含另一端卡）真判；`.lane` 分隔线是约定通道不判 | `d_parse`／`endpoint_path`／`multi_subpath`／`corners_empty`／`container_stray` |
| `E_LINK_KIND_MISMATCH` | kind 与几何真矛盾：parallel 跨列、handoff 同 lane／跨列后退／同列向上、back 指向 to.col≥from.col | — |
| `E_LINK_KIND_REDUNDANT` | 同 lane 且 to.col>from.col——列序已隐含，修法删线，不是改 kind | — |
| `E_LINK_NO_ROUTE` | **link 命令侧（非 gate）**：全部候选槽碰撞或越界，fail closed 一个字节不写——看 link 报告的 `no_route`（带可转述话术） | — |

泳道连接闸的触发（208 起三选一）：源码含 `.swim-link` 声明 ∨ 源码含 `.swim-links` 容器 ∨ 浏览器 payload 有 links ∨ 容器出现未声明绘制元素——任一即参与判定。**三者全空（真零连接，含旧手工件）才整体跳过、不判任何 `E_LINK*`**；零声明而浏览器有 links（运行时造线）判 `E_LINK_DECL detail=count_mismatch`；**子文档判据（210 起 HTMLParser 语义扫描）**：`srcdoc` 值经实体解码后（递归限深 3）含 `svg.swim-links`／`g.swim-link` → `E_LINK_DECL detail=subdocument` 红；`iframe/frame` 外部 `src`、`object` 外部 `data` → 一律 subdocument 红（内容不可见）；嵌套超深／解析异常 → 红（fail closed）；无连接语义的静态 srcdoc／纯文本注释／script 字符串里的字样 → 绿；**容器准入**：`svg.swim-links` 直接子级只允许 `defs`（子树不记）／带 `swim-link` token 的 `g`／注释与空白，其余绘制元素（path/line/polyline/polygon/rect/circle/ellipse/use/image/text/foreignObject／未声明 g／嵌套 svg 里的裸几何）逐处 `E_LINK_DECL detail=container_stray`（源码侧事实，不停其它声明的几何判定）；**端点绑定**：P0 必须落 from 卡 rect 外扩（BAND_PAD＋half）内、P1 落 to 卡，不满足 `E_LINK_DECL detail=endpoint_off_card`（其它几何照判）；**marker 不可判**：嵌套 g／transform／dash／vector-effect／image／text／use／解析失败 → `E_LINK_DECL detail=marker_unresolved`（fail closed），近似只在失败记录的 `approx` 字段披露，**不得作 ok=true 的标签**；有声明而无 sig 视为 `E_LINK_STALE`（先跑 `link` 再 gate）。

## 红件修复顺序（0.8.1 A5）

红件（gate `fails` 非空）按固定顺序修，跳步会拿旧件过闸：

**改 HTML → probe → render --pair → gate → deliver**

- 只改 HTML 不重跑 render：PNG 还是旧的（gate 的 pair 与 PNG 同批才过闸）。
- 不 probe 直接渲：余量可能被文案变化带跑——改字后 natural_height 会变，先量再渲。
- 修复先读报告 `fails_view` 的 `advice`（中文修法）与 `pitfalls`（`references/pitfalls.md` 章节）两栏；纯中文判词没有 `E_` 码，修法就在这两栏；没有对应条目时回本册对应入口码段。

## 纯中文判词组（code=null）一览

以下 9 个检查项的判词是纯中文（10 条形态），`fails_view.code` 为 null 属设计（#30 P2-5），**不是缺码**；`advice` 由 `_GATE_FAIL_CN_HINTS` 兜底，`pitfalls` 指对应章节。按码找修法的人直接看本表：

| 检查项 | 判词开头（grep token） | 兜底章节 |
|---|---|---|
| `html.control_chars` | HTML 控制字符 | 闸与回归 |
| `lang.cjk` | EN 闸：正文残留汉字 | 闸与回归 |
| `html.straight_quotes` | 正文里有…处直双引号 | 闸与回归 |
| `css.class_dupes` | CSS 同名类 | 闸与回归 |
| `canvas.dims` | PNG （带尾空格） | 闸与回归 |
| `slack` | 内容溢出画布 ／ 画布空洞 | 布局与余量 |
| `gap.max` | 单段空白 | 布局与余量 |
| `pixel.ring` | 外 6px 环墨点 | 布局与余量 |
| `pill.count` | 有胶囊折行 | 闸与回归 |


**余量这条没有入口码**：`slack` 超限（空洞）或为负（溢出）时，`fails` 里是一句纯中文判词——"画布空洞 Npx（>slack-max N）：把差值分进行距、卡内边距、段落间距，别留空洞"／"内容溢出画布：自然高 N > 画布 N（收 gap／padding／段落间距，别先缩字号）"。按 `E_` 码 grep 会扑空；要查这条，grep `画布空洞` 或 `内容溢出画布`。

**单段空白同理没有入口码**：body 层某两块间段距 >100（阈值＝实测显式最大 64＋56% 余量，**联动 `--slack-max`**：总量闸放宽时分布闸同标，空壳母版 `--slack-max 500` 下 auto 大段不重复报）时，判词固定含「单段空白」——"单段空白 Npx（>100）：空洞集中在第 a→b 块之间；显式间距收到 ≤100 须同步补内容，auto 贴底间距改补内容或降画布，别只收前面间距"。grep `单段空白` 查这条；报告对象另给 `max_gap`／`max_gap_ok`／`threshold` 三元组（threshold 为当次生效阈值）。旧件（探针 dump 无 GAP 段）整体跳过，notes 记「旧件无单段采样，跳过」、不产生 fail。

> 表里**不列** `E_EDGE_NOT_FOUND`／`E_FONT_MISSING`：它们是 `doctor` 的码（见 [pitfalls.md](pitfalls.md)「doctor 检查项与码表」），gate 不发——Edge 起不来时 gate 报的是 `E_DOM_SNAPSHOT detail=edge_rc`。
>
> 完整码表（deliver／CLI／素材／build 早退／render 读件）：[pitfalls.md](pitfalls.md)「错误码总表」。

```bash
py -B paperflow.py gate <png> <html> --lang=cn|en --canvas=2400x1700 [--slack-max 100] --pair <json> [--draft <文字稿>] [--draft-lock <json>] [--terms <json>] [--no-ascii] [--report out.json]
py -B paperflow.py build <html> <png> --canvas WxH --template T [--draft ...]（详见 README）
```

`--pair` 核对 HTML/PNG 的 sha256_16、字节、canvas、package_version（任一不符 `E_PAIR_MISMATCH`）；`--draft` 多重集对拍（文字稿每个内容字 HTML 至少同次，HTML 多出不罚；缺字报 `draft_missing`；**逐字多重集，不是提炼／概括**——别拿摘要稿当文字稿对拍，要概括先由人确认正文／制作指令并生成摘录；产线（material-plan）只做行级分离、不自动概括）；`--draft-lock` 先核对冻结稿的 SHA256／字节／内容字与确认来源，改稿报 `E_DRAFT_LOCK`；`--terms` 查禁用写法与 required 术语，报 `E_TERMS`；`--natural` 只作调试参数，生产 gate 直接拒收（`E_NATURAL_MANUAL_NOT_ALLOWED`）。stdout/stderr 已固定 UTF-8；重定向日志若在 cp936 宿主乱码，应在 runner 设置 `[Console]::OutputEncoding=UTF8`，报告 JSON 不受影响。
