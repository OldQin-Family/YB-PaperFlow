# regression/ 回归套件（0.9.4 版：10 正件＋10 坏件，全部包内）

`run.py` 一条命令跑完：**该过的必须过、该拦的必须拦、坏件必须命中自己的 token**，任一条不符就是闸坏了。

> 口径：**30 套 `*_checks.py`＋`run.py`（正件 10/10＋坏件 10/10＝静态 BAD 9＋`bad_pair` 1）＋`regen_samples.py`（维护动作，不进调度）**；不再使用「26 套／27 套」旧称。`link_210_checks.py` 是**慢套**（约 90 次 Edge 渲染，单跑 ~876s）：批跑须单列 ≥900s，不接受 300s 批跑被杀。

## 10 个正件（判据：ok=true ＋ natural_height 非 None ＋ rc=0；natural=None 直接 FAIL）

| id | 来源 | 画布／slack | 说明 |
|---|---|---|---|
| `pos_mainline_full` | **`examples/success_main/fig.html`**（004 成品文字稿，555 内容字） | 2400×1700／100 | natural≈1682、余量≈18 |
| `pos_mainline_3cards` | **`regression/cases/pos_mainline_3cards.html`**（3 卡最小主线，标题"一条主线，三个停留点"） | 2400×1700／100 | natural≈1605～1644、余量 56～95 |
| `pos_pill_long` | **`regression/cases/pos_pill_long.html`**（3 卡＋5 颗长短不一胶囊，D 布局） | 2400×1700／100 | natural=1644、余量 56、5 颗全 1 行、行宽≈2159 |
| `pos_overview_min` | `regression/cases/pos_overview_min.html`（母版填空最小整机） | 2400×2160／100 | natural≈2102、余量≈58 |
| `pos_swimlane_min` | `regression/cases/pos_swimlane_min.html`（母版填空 4 道×5 列） | 2400×1700／100 | natural≈1670、余量≈30 |
| `pos_mainline_shell` | `templates/mainline-cn.html` 空壳 | 2400×1700／500 | natural=1234 |
| `pos_overview_shell` | `templates/overview-cn.html` 空壳 | 2400×2160／500 | natural=1913 |
| `pos_swimlane_shell` | `templates/swimlane-cn.html` 空壳 | 2400×1700／500 | natural=1390 |
| `pos_compact_short` | **`regression/cases/pos_compact_short.html`**（276 字卡内，4 卡） | 2400×1200／100 | natural=1190、余量 10 |
| `pos_compact5_short` | **`regression/cases/pos_compact5_short.html`**（回归占位 5 卡，每行 ≤10 全角字） | 2400×1200／100 | natural=1139、余量 61（0.9 C1 新增） |

- `pos_overview_min`／`pos_swimlane_min` 只填文字＋按母版注释调间距（swimlane 加了 2 个 note 补充行），不改母版样式、不新增类。

## 10 个坏件（判据：ok=false ＋ rc≠0 ＋ fails 里含自己的 expect token；只 ok=false 不算过）

| id | 只坏这一处 | base | expect token |
|---|---|---|---|
| `bad_ctrl` | HTML 注释里一个 `\x01` | examples/success_main/fig.html | `HTML 控制字符` |
| `bad_lang` | EN 正文混 7 个汉字 | 旧 badA 改造（删 \x01、画布 2160） | `EN 闸` |
| `bad_bleed` | 左上角 4×4px 墨点贴边 | examples/success_main/fig.html | `外 6px 环墨点` |
| `bad_canvas` | PNG 1700 却声明 2160（CLI） | examples/success_main/fig.html | `≠ 声明画布` |
| `bad_pill` | 胶囊行五颗合计超宽（行宽 2,259 > 内容宽 2,160），由 gate 行宽判据拦下 | **examples/fail_pillwrap/fig.html** | `有胶囊折行` |
| `bad_slack` | 空壳留 466px 空洞（CLI slack=100） | templates/mainline-cn | `画布空洞` |
| `bad_quote` | 正文 h1 恰 1 处直双引号（title/head 不算正文） | examples/success_main/fig.html | `直双引号` |
| `bad_class` | 追加裸 `.cell`＋作用域 `.soul .cell` | examples/success_main/fig.html | `CSS 同名类` |
| `bad_slack_compact` | `templates/mainline-compact-cn.html` 空壳（余量 112） | 2400×1200／100 | `画布空洞` |
| `bad_pair` | pair 现场生成（workdir 闭环）后实件加注释 | examples/success_main/fig.html | `html.sha256_16` |

- 旧 `badA`／`badB`／`badE` 是**历史件，不进 BAD 列表**（badA 为复合坏件，已拆）。
- `bad_pill` 是胶囊行五颗合计超宽（行宽 2,259 > 内容宽 2,160），由 gate 行宽判据拦下；expect token 仍 `有胶囊折行`，不是字数折行机制。
- `bad_pair` 的 base HTML/PNG、pair、篡改 HTML 全在 **workdir 内闭环**生成、跑完逐个删；examples 成功件只读不重渲。

## 备用夹具（0.8 第五刀 4C-2 已清理 · 2026-12-07）

五件 kind 夹具的语义均已由 `gate_link_checks.py` 内联构造件覆盖（`parallel` 跨列反例随本刀补入），且原夹具首条 `data-link-sig` 陈旧（实测先报 `E_LINK_STALE`），已删除：`neg_kind_back_forward.html`／`neg_kind_illegal_cross_lane.html`／`neg_kind_illegal_same_lane_fwd.html`／`neg_kind_parallel_cross_col.html`／`pos_kind_handoff_same_lane_fwd.html`。`gap_two_auto_overflow.html` 的「溢出＋段数相等＋unknown」组合没有独立断言：第 6 组锁溢出＋unknown、第 7 组锁非溢出＋unknown，两者组合未锁；为避免保留无引用件，一并删除，后续如需该组合可在 `gap_checks.py` 内联构造。kind 判定顺序仍由内联构造件承担（`#30 P0-1`，L338-360）。

## 文字稿对拍（gate --draft，手动件不进 8/9）

- 正样本＝`examples/success_main/文字稿.md`（004 原稿，555 内容字，`missing=[]`）。
- 负样本＝`regression/cases/draft_bad_extra.md`（原稿＋末尾一个 `驫`，`E_PAIR_MISMATCH detail=draft_missing`）——手动跑验证，不进 8/9。
- 内容字口径：字母/汉字（L*）＋十进制数字（Nd）；圈号 ①-⑥（No）不计；取词只算正文（`_visible_text` 删 head，title 不算）。

## 0.4 文本层（独立脚本，不并入 8/9）

`python -B regression/text_checks.py`，6/6 过：

- `draft-lock` 记 SHA256／字节／内容字＋确认来源（/2）；
- `gate` 带冻稿＋术语全绿；
- 改字节但内容字不变（CRLF）→ `E_DRAFT_LOCK`；
- 术语禁用写法命中→ `E_TERMS`；
- `required` 术语缺位→ `E_TERMS`；
- `gate --draft-lock` 缺 `--draft`→ exit 2。

## 0.4.1 报告检查（独立脚本，不并入 8/9）

`python -B regression/report_checks.py`，5＋3（4A F-3）＋1（_psq）＝9/9；4C-4 增 gate 超限 1 条＝10/10 过：

- `probe --redact` 报告 `workdir=<workdir>`、`probe_file=null`（None）、`probe_file_removed=true`、无绝对路径；
- `gate --redact` 报告 `ok=true`／`fails=[]`，且无绝对路径；
- 不加 `--redact` 时 `probe` 报告仍写实际 `workdir`，旧行为兼容；
- `probe --canvas=2400x1700` 回 `canvas` 与 `slack=18`（自然高 1682）。
- `fails_view` 分层：红件 5 列齐、码／纯中文两类 advice 正确、绿件不带、--redact 无绝对路径。

## 0.4.1 术语归一化（独立脚本，不并入 8/9）

`python -B regression/terms_checks.py`，3/3 过：

- 稿里 `` `gate` ``／`` `--pair` `` 对裸 preferred，`terms-check` 过；
- terms 里反引号包住的 preferred 对裸稿，`terms-check` 过；
- terms 里反引号包住的 forbidden 命中裸稿，报 `E_TERMS`。

## 0.4.2 控制台检查（独立脚本，不并入 8/9）

`python -B regression/console_checks.py`，21/21 过（#30 起：14 模式公共开关 6＋gate 早退写真错 8＋redact 早退 1＋直双引号 CN hint 1＋#32 脱敏四组 4＋#33 脱敏收尾 1）：

- 默认 `gate` stdout 仍做 `\uXXXX` 转义（旧行为）；
- `gate --no-ascii` stdout 直出中文原字，不含该字转义；
- 同参数默认／`--no-ascii`：解析后对象相等，两份 `--report` 逐字节相同；
- `probe --no-ascii/--json` 的 JSON 与 stdout 与基线一致；`--redact` 只脱敏 `workdir`；14 模式公共开关均不报“未知参数”，未知参数仍拒。
- `--redact` 下 #32 四函数之外的 stderr 失败出口与报告写失败出口零路径（gate 缺件、link／render／png-meta／report、报告写不进、过程日志落盘失败、`--trace` 落点检查），rc 不变；不带 `--redact` 时原路径仍在。

## 0.4.2 确认来源（独立脚本，不并入 8/9）

`python -B regression/confirm_checks.py`，5/5 过：

- 有效来源 → 锁 `/2`（kind／ref／source／sha256／bytes 齐），gate 绿；
- 缺 `--confirm` → exit 2、`confirm_source_required`、不落锁；
- `kind` 非法 → exit 2、`confirm_kind`、不落锁；
- 改锁里 `confirmation.sha256`（非法值／全零）→ gate 报 `E_DRAFT_LOCK`；
- 旧 `/1` 锁副本 → gate 仍绿，`draft_lock` 不带 confirmation。

## 0.4.2 build 一条龙（独立脚本，不并入 8+9）

`python -B regression/build_checks.py`，8/8 过：

- 成功整跑：build 的 `--report` 与同参数 `gate` 报告逐字节相同；与包内样例按 JSON 对拍除 `pair` 路径外全等，`<png>.pair.json` 生成；
- probe 早停：shell 母版余量 466px → rc=1、不渲图、build 报告 `stage=probe`；
- `--draft-lock` 缺 `--draft`：rc=2，无 PNG／报告痕迹；
- 脏稿：rc=1、gate 报告含 `draft_missing`、PNG 与 pair 保留；
- `--redact`：gate 报告与 build 报告均无个人绝对路径；
- `--no-ascii`：stdout 中文直出；默认全 `\uXXXX`。
- 缺 HTML：probe 结构化早失败 rc=2；
- 坏 UTF-8：probe 结构化早失败 rc=2。

## 0.4.4 交付层（独立脚本，不并入 8+9）

`python -B regression/deliver_checks.py`，27/27 过：

- 成功交付：树／`SHA256SUMS` 逐件复核／双单七段／pair 原字节一致；
- 同名再交付自动 `rev+1`；显式 `--rev` 撞已有 exit 2；
- 红报告拒收（`E_DELIVER_REPORT_NOT_GREEN`）；篡改 HTML 拒收（报告过期或 pair 不符）；
- 缺 gate-report exit 2；中文／空格目标目录可交付；
- `--redact` 双单无绝对路径；可选件缺省写 `not_delivered`；
- `report --out` 拒绝覆盖受保护件（`delivery.json`／`fig.png` 哈希不变，`delivery-report.md` 可重生成）；硬链接别名同样拒写；
- pair 缺 `bytes` → `E_PAIR_MISMATCH`、交付位不生成；
- slack 超上限伪绿：`E_PAIR_MISMATCH` 拒收。
- 交付单复跑落实际值（`template`／`canvas`／`lang`，无 `<WxH>`／`<name>` 占位）；
- 反斜杠相对路径不误报未脱敏；同一字段改盘符绝对路径仍拒收。
- `report --verify` 抓改字节（`E_DELIVER_COPY`）且可重生成。
- 单件超限拒收：32 MiB；report／html／png／pair／draft 分角色；尺寸闸先于 `REPORT_STALE`；G18 边界、G19 report、G20 pair raw＋draft／pair、G21 html／png。
- 4C-4 新增：gate html／png／pair 32 MiB 超限（`E_GATE_INPUT detail=single_file`）；report --verify 主链的 delivery.json／SHA256SUMS 控制件与 gate-report／png 交付件超限（`E_DELIVER_INPUT_TOO_LARGE detail=single_file`）。draft-lock／draft 二次读见 4C-5。

## T3 专项（独立脚本，不并入 8/9）

`python -B regression/material_checks.py`，12＋6（F-2）＋11（3B O-1）＝29/29 过：

- `material-plan` 任务一：action 行 `[13,15,16,17]`（13 为 `section_header`），15 为 `meta_requirement_review:一眼知道`；
- `material-plan` 任务二：action 行 `[17,19,20,21,22]`（17 为 `section_header`），19/20/21 为 `meta_requirement_review`；
- 成功样例反例：`action_lines=[]`、`mixed=false`（纯正文不误判）；
- `draft-check` 缺字件：出现 `missing_lines`（含 line/text/missing_chars/missing_sample）与 `missing_groups`（han/latin/digit＋counts）、`missing_verdict`（kind=block/scattered＋text），rc=1、码仍 `draft_missing`；报错尾部带“判定：…”与数字／字母说明。
- `draft-check` 缺数字件：`missing_groups.counts.digit=5`、error 带“数字 5 个”、`missing_verdict.kind=block`；rc=1、码仍 `draft_missing`。
- **F-2 预切六例**：草案形状（A/B/K/N2/N3＋`时间：十二月` 不进草案）／命名守卫／交付位守卫／apply→approve 摘录字节对平／计划变更 stale／gate `segments_report` info 两行只记不判红。
- **3B O-1 十一例**：小节头／块头紧邻顶层列表继承（P1 无序／P2 有序／D-1 block 头第二项）／不继承负例（P3 空行、P4 段落、N1 举例＋空行、N2 嵌套跳过）／N3 显式保留／空摘录闸 `E_MATERIAL_EXCERPT_EMPTY`（旧件字节不动）／SOURCE_CHANGED 优先／旧计划沿用优先（不自动套继承）；改前／改后语料探针随回件。

## S03 单段空白与 probe 建议（独立脚本，不并入 8/9）

`python -B regression/gap_checks.py`，33＋3（4A O-3）＝36/36 过（#30 起：含第 6 组溢出态 6 check、第 7 组非溢出 unknown 4 check；4A 起第 8 组分因 3 check）：

- 正样本（显式 130px／slack≈33≤100）：probe `max_gap≈130` 判红、explicit 话术成对给值（≤88＋补 42＋余量 33→75）；gate 命中「单段空白」、rc≠0 且 slack 闸不红（判据独立生效）；
- 正常成功件：`max_gap≤64.5`、`suggestions=[]`、来源全 explicit、render+gate 全闸 rc=0；
- 反样本 mainline：465.9 段来源 `flex_auto`（Δ200）、auto 话术含方向＋数值区间（「降后余量约」类）；gate「画布空洞」「单段空白」并存、各 1 次；
- 旧件跳过与 fail closed（单元级）：无 GAP 段 → `gap=None`；GAP JSON 坏／canvas_delta 复测无 body height 规则 → `E_DOM_SNAPSHOT` 不静默；
- 零高合并：`.zg`（margin 60/60）合并后单段 ≈120 判红（拆段会假绿成 60）；紧贴 gap 0.0 保留；
- 来源判定：explicit 件 Δ0、auto 件 Δ200，外层 `source_probe="delta"`。

### render 同目录警告（5/5）

`python -B regression/render_checks.py`，5/5 过：跨目录 render 出 `warnings`＋stderr `[warn]`、同目录不报、pair 落第三目录报 pair 条目、build 跨目录在 render stage 透传、模板不符判词含「各模板高」（`swimlane4-cn=1700`）。

## 方案 B 连接判据（独立脚本，不并入 8/9；196 §五 授权新增，包面 55→56）

`python -B regression/parser_b_checks.py`，27/27 过：

- 九类容器藏假 path（textarea／xmp／CDATA／畸形注释 --!>／title／template／defs／noscript／metadata）＋真 path 删除 → rc=1（token＝stray_element：容器是声明 g 的直接子级，stray 判据先于 no_path——196 §三.1 顺序，工单 §五-1 的 no_path 期望以此为准）；
- N1 嵌套 g 藏压卡线 → stray_element；N2 style d、N3 transform → unsupported_attr；N5 use → stray_element；
- 防遮蔽：script 藏无害 path＋真 path 改压卡线 → E_LINK_OVERLAP、不报 multi_path；
- 两个直接 path → multi_path(2)；普通元素（image）直接子级 → stray_element；
- E4：单引号 d → rc=0 放行（parser 认单引号；190 C7 的 no_path 期望作废，注明原因）；
- E6：foreign-content（`<svg><p><g class=swim-link>`）实测记录——parser 照常采成第 7 条声明 → 容器 data-link-count 不齐 → count_mismatch 判红（fail closed）；
- data-link-count：link --apply 写回容器计数（幂等：连跑两次字节相等）／篡改 → count_mismatch／无属性旧成品跳过不比对（存量兼容）；
- 白名单：正件形状零误伤；g/path 上白名单外属性 → unsupported_attr。

## 155–208 连接段七件独立登记（2026-12-01 P2-03 补齐；命令＋实跑计数＋覆盖点）

## 155 gate 泳道七码（独立脚本，不并入 8/9）

`python -B regression/gate_link_checks.py`，27/27 过（3A O-2 起：+3 同列跨道用例）：

- 正例：handoff／parallel／back 成品 gate rc=0、fails 无 `E_LINK*`、checks 含 `link.*`；
- 反例逐码：`E_LINK_BAD_REF`（missing／self_loop）／`E_LINK_DUP_NODE`／`E_LINK_STALE`（错 sig／缺 sig）／`E_LINK_OVERLAP`（横穿线）／`E_LINK_KIND_MISMATCH`／`E_LINK_KIND_REDUNDANT`／基准反例（视口坐标当局部坐标写→判红）；
- 旧件跳过：删声明容器的同页自渲自 pair → rc=0、无 `E_LINK*`；
- NO_ROUTE：8 条同 pair 同道回走占满槽位 → `link --apply` rc=1、fail closed 不写回；
- 199 C0 三补丁负件 8a–8f：VIS 可见性×3／大 marker／stroke_too_wide／marker_unresolved。

## 160 link 报告事务（独立脚本，不并入 8/9）

`python -B regression/link_checks.py`，35/35 过（3A O-2 起：+6 同列跨道用例）：

- 三类 report 预检负件（父目录不存在／目标是目录／目标只读）→ rc=2、HTML sha 不变；
- report 提交失败（目标被独占打开）→ rc=2、HTML 回滚为提交前原字节；
- 正件 `--apply`＋report → rc=0、`status=ok`、routable/blocked 摘要一致、报告可解析；连跑幂等；
- 无 report 的 `--apply` 与默认不写行为不变；
- 217 刀三注入：第二次 `_read_bytes` 抛 OSError → HTML 回滚＋旧 report 恢复／新 report 撤销、无临时件残留。
- #15：同列跨道候选 `same_col`／`same_col_count`——基础夹具 4 对；加同列 `parallel` 后 4→3（已声明对被排除）、`routable=3`；无声明件 0 对。0.7 起候选带道名（.who 文本），link_checks 29 例。
- **3A O-2（0.8 第三刀）**：同列向下 `handoff` 单箭头合法（同列向上仍红）；`same_col` 候选带 `suggest_kind="parallel"`＋`kind_hint`。`link_checks` 增 6 例、`gate_link_checks` 增 3 例（同列向下绿／同列向上红／同列 parallel 绿）；当时代套数为 26＋run（现 30 套见文首口径）。

## 200 C1 快照 LINK 段（独立脚本，不并入 8/9）

`python -B regression/link_c1_checks.py`，27/27 过：

- 正件字段齐全：`link_source`、caps 含 link、native 四项 true、`user_script_count` 一致、逐 path 几何有限数、markers 键齐、`probe_js_sha` 对拍；
- foreign-content 破出件不报废：`not_svg=true`、同页正常连接仍产出、无 `E_DOM_SNAPSHOT`、rc=0；
- native 伪造：页内 hook `getScreenCTM` → native 项 false、`native_ok=false`，gate 接红 `E_DOM_TAMPER`；
- 旧件不新增红：无 swim-link 件 rc=0、`link_source` 缺席、checks 数与正件差恰为 `link.*`；
- LINK 稳定性：两跑间 LINK 变化 → `E_DOM_UNSTABLE detail=link`；
- 真母版端到端：`templates/swimlane-cn` link→render→gate rc=0、`fails=[]`、link_source 六线齐、checks=53（200 C1 基线）。

## 201 C2→202 C3 几何改读 LINK（独立脚本，不并入 8/9）

`python -B regression/link_c2_checks.py`，52/52 过：

- 白盒：`_normalize_d`／`_c2_strip_d_shell`／`_c3_parse_px`／`_c3_marker_ink_boxes`；
- 正件（dom 模式）：rc=0、`link_mode="dom"`、`link_source` 带出、corners 与 attr_d 拐点数对、points 仍在；
- d 异常：前缀垃圾 `d_invalid`／尾悬 L `d_repaired`（不与 `d_degenerate` 同报）／合法零长 `d_degenerate`；
- foreign-content → `E_LINK_NOT_SVG`，同页正常连接照常；
- 页内 hook native → `E_DOM_TAMPER`（fails 恰一条、无 count_mismatch 连报）；
- 线本体穿卡 → rc=1 恰一条 `E_LINK_OVERLAP`（判词带「几何权威＝浏览器 LINK corners」）；
- caps 摘除 → `E_LINK_CAPS_MISSING`（206 刀 3 起禁静默降级 legacy）；探针缺 links → `E_LINK_PROBE_ABSENT`；
- 真母版端到端：rc=0、`link_mode=dom`、check 总数 53；
- 同源 marker：大 marker 盒压卡 → `E_LINK_MARKER_OVERFLOW`；引用失效 → `marker_unresolved`。

## 204 fail-open 修复攻击面（独立脚本，不并入 8/9）

`python -B regression/link_204_checks.py`，21/21 过：

- 刀1 真相交：斜线穿卡红／同线交换起止仍红／段在卡外 1px 绿／卡内 1px 红／竖直段卡外绿／stroke-width 30 粗笔红；
- 刀2 遍历基准：静态同四元组红（`E_LINK_DUP_LINK`）／运行时新增红（数量对平）／运行时删除红／运行时改顺序红（顺序对平）／`data-link-count` 次容器不符红；
- 刀3 同源盒 refX/refY：refY 大偏移红／正件小 refX/refY 绿／strokeWidth 单位大 marker 红；
- 刀4 哨兵＋对照：`JSON.stringify` hook 红／实例自有属性 hook 红／运行时一增一删（数量守恒）剥脚本对照红／无害脚本件绿；
- P1-①：多子路径（M…Z M…Z）fail closed → `E_LINK_DECL detail=multi_subpath`。

## 206 连接段修复四刀（独立脚本，不并入 8/9）

`python -B regression/link_206_checks.py`，18/18 过：

- 刀1 路径命令：C 曲线／H／V 简写／A 弧——弧身穿卡而 M/L 头在卡外 → `E_LINK_OVERLAP`（points 采样弧身）；相对小写 q／未知 X → `E_LINK_CMD_UNSUPPORTED`；
- 刀2 篡改：`toJSON` 把 payload `user_script_count` 写 0 → `E_DOM_TAMPER`（uc 三源对平）；合法 onclick 件绿（三源平、不误伤）；
- 刀3 caps：容器平移＋caps 保留 → 保持红；同件摘 caps → `E_LINK_CAPS_MISSING`；真旧件 → 绿＋`link_mode=legacy_source`＋notes 出 `E_LINK_LEGACY_MODE`；
- 刀4 marker 墨迹：dom 墨迹外溢 → `E_LINK_MARKER_OVERFLOW`；真旧件偏移 marker → 同码；`marker-end="none"`／缺省 markerWidth/Height／带单位 → 全绿；
- 归：B0 正件 → rc=0 绿。

## 208 连接段四刀（独立脚本，不并入 8/9）

`python -B regression/link_208_checks.py`，22/22 过：

- 刀1 簇A：B0 → 绿（210 刀4 勘误后真实几何＋局部豁免）；原型层 `getScreenCTM` 平移＋`toString` 伪造 → `geom_self_inconsistent` 恰 1 条；`getPointAtLength` 恒返同码；`native_ok=False` 且 `native.clean_realm=True`；无攻击 onload 件绿；
- 刀2 簇C：零高内容 marker → `MARKER_OVERFLOW` 压 b2；溢出盒／偏移 ref → 红；居中 → 绿；白盒 `_marker_ink_box` 零宽顺序；像素差逐节点归属（总墨迹>0、b1=b2=0）；
- 刀3 簇D/B/E：真零连接绿／零声明＋运行时 links 红／注释内 script 绿／未闭合注释绿／`--!>` 绿／script 内 `<!--` 绿／iframe+srcdoc 静态件 → `subdocument`／`JSON.stringify` hook＋真压卡线 → 恰 1 条 TAMPER／摘 caps＋偏移 marker → 恰 1 条 CAPS_MISSING／白盒 `_parse_swim_decls`（8 元组）与 `_strip_on_attrs`。

## 210 连接段六簇回归（独立脚本，不并入 8/9；210 工单授权新增，包面 61→62）

`python -B regression/link_210_checks.py`：

- **容器准入（刀3A）**：裸几何换皮 12 件（path／circle／polyline／polygon／rect／use／未声明 g／data-decor／image／text／line／嵌套 svg 藏 path）逐件 `E_LINK_DECL detail=container_stray`；容器内 `defs` 子树 → 绿；
- **子文档（刀3D）**：实体拆词／二次实体／嵌套三层／超深／外部 iframe／frame／object → subdocument 红；无连接 srcdoc／纯文本注释／script 字符串 → 绿；
- **端点绑定（刀2）**：正常入卡短段 → 绿／深穿端点卡 → `detail=endpoint_path`／起点卡外 300px → 红／首末端 off-card → `detail=endpoint_off_card`／40×40 大箭头只落关联端点卡 → 绿（证伪 24px 上限）／同形状落非端点卡 → 红 target 正确；
- **marker 真实几何（刀1）**：PAR 11 组 × 红绿＝22 件（meet／slice／none×三档 align＋缺省＋非法；none 组含非等比笔宽＋圆帽）× 期望由独立闭式 PAR 公式先签；内容形状 15 种（C/S/Q/T／多 path／多子路径／fill-only／fill+stroke／circle／ellipse／rect／polyline／polygon／line／pathtri）＋cap／join 6 种各一对红绿；unresolved 5 件（use／image／text／transform／dash）逐件 `marker_unresolved`；
- 白盒三条：规范三角在 b1 上沿带 0 墨（F 簇真值）／同一 marker 压 b3 本体正面积／PAR `none` 非等比墨宽 54.1px（不是 sx=sy 假实现）。

**210 刀4 勘误**：`link_208_checks` 的 B0 期望由「红恰两处」改为**绿**（207 的 154px 属卡面色计数、未按节点矩形归属；210 真实几何＋局部豁免后非端点卡 b1/b2 实测 0 墨），像素差通道改为逐节点归属（总墨迹>0、b1=b2=0）；正确逐节点像素审计由本文件承担。

## 217 P1 代码刀（三件独立脚本，不并入 8/9；217 工单授权新增，包面 62→65）

`python -B regression/png_meta_checks.py`：EXIF 有理数 JSON 安全（P1-02）
- Pillow 现写 PNG，eXIf 的 XResolution／YResolution＝`IFDRational(72,1)`；
- `png-meta --json`：rc=0、JSON 可解析、`has_exif=true`、两值为数值 `72.0`、无 TypeError／Traceback；
- `png-meta --report`：rc=0、report 可解析。只关 P1-02 最小回归，不关 P1-06。

`python -B regression/trace_checks.py`：trace 包内别名与 redact 脱敏（P0-02／P1-03）
- `0.6_dev→0.6_DEV` 大写别名、`..` 别名、正斜杠别名 → 均 `E_TRACE_IN_PACKAGE`、rc=2、文件不建；
- 包外 trace 正常落盘（`paperflow-trace/1`）；
- `gate --redact --trace`：整个 trace JSON 无盘符／UNC／Users／home 绝对路径；不带 `--redact` 时真实路径保留。

`python -B regression/doctor_checks.py`：PowerShell SystemExit 捕获（P1-04）
- 注入「第一次真、第二次（版本探测点）抛」→ 无逃逸、`edge_version=unknown`、无 Traceback；
- 注入「`_ps_exe` 始终抛」→ doctor 体面 rc=1、fails 含 `doctor:ps` 与 `E_EDGE_HOST_PIPE`／`E_EDGE_SCREENSHOT`。

同刀增量：`build_checks` 6→8（缺 HTML／坏 UTF-8 的 probe 结构化早失败）；`deliver_checks` 15→16（slack 超 `slack_max` 伪绿拒收）；`link_checks` 增旧 report 存在／不存在两组事务回滚注入。

## 219 判词复算（独立脚本，不并入 8/9；219 工单授权新增，包面 65→66）

`python -B regression/deliver_verdict_checks.py`：N1–N13

- **闸 B 自洽**：N1（红报告只改 ok/fails，fail 条目仍在）／N4（计数改 0 但仍留 status=fail）→ `E_DELIVER_REPORT_SELFCONTRADICTORY`、rc=2、不启 Edge、无交付位；
- **闸 A 重跑**：N2（红报告全字段改齐绿）／N7（`slack_max=9999` 但 real slack≤100，`detail=slack_max`）／N8（checks 删一条并改齐计数）→ `E_DELIVER_VERDICT_MISMATCH`、rc=2、无交付位；
- **现有绑定不动**：N3（fails 非空 → NOT_GREEN rc=1）／N5、N6（html／png 改字节 → STALE rc=1）；
- **正件与留痕**：N9（正件全绿 → 交付位生成、`report_sha256`／`verdict_digest`／`recheck{}` 三字段齐、两 digest 相等）／N10（`--no-recheck` → skipped=true＋交付单顶部警示）；
- **事后复验**：N11（换交付位 gate-report 一字节 → `E_DELIVER_VERDICT_ALTERED` rc=2）／N12（旧格式 delivery.json 无 digest → rc=0 不误伤）／N13（skipped 件 → rc=0＋`W_DELIVER_RECHECK_SKIPPED`）。

## 221 四项修复（独立脚本，不并入 8/9；221 工单授权新增，包面 66→67）

`python -B regression/guard_checks.py`：G0–G13＋G2b

- **trace 硬链接**：同盘硬链接指向包内件 → rc=2 `E_TRACE_IN_PACKAGE detail=hardlink`、包内件哈希不变；junction／symlink 仍拒；包外 trace rc=0 且无 `.tmp` 残留；
- **G2b 强制补证**：本机无 symlink 特权（WinError 1314）、junction 可建；在无 symlink 特权且 `mklink /J` 失败的机器上，G2 会以 PASS 标注 `[skip-branch]` 跳过。测试通过 monkeypatch 使 `os.symlink` 抛 OSError、`mklink /J` 返回 rc=1，并调用真实跳过分支；该结果不表示 symlink 已验。审计可 grep `skip-branch` 数跳过次数。
- **自闭合声明**：夹具现渲现 gate → rc=1、fails 含 `E_LINK_DECL detail=self_closing`、无 `E_GATE_EARLY_EXIT`／Traceback、真报告 checks 非空；
- **重跑注入**（子进程 monkeypatch，不碰 live）：gate 抛 SystemExit → `RECHECK_FAILED:sysexit`；RuntimeError → `:exception`；重跑报告为 list → `E_DELIVER_RECHECK_REPORT_INVALID`；deliver 内部异常 → `E_DELIVER_INTERNAL`；Ctrl-C 穿透不吞；
- **未知键硬拒**：夹带 `canvas`／`lang` → `E_DELIVER_REPORT_UNKNOWN_FIELDS detail=keys` rc=2；41 键真绿与合法可选键（`link_mode`／`user_script_count`／`material`／legacy `link_geometry_source`）照常 rc=0。
- **惰性分类＋判词（0.8 第四刀 4B-1）**：G10b——进程内临时把 `notes` 移出 `_GATE2_REPORT_KEYS`（模拟名单滞后，测完还原）→ `_deliver_unknown_fields` 返 `{"keys": [], "inert": ["notes"]}`、`_deliver_unknown_msg` 判 `detail=inert_lag`（不是夹带）；
- **名单反向校验**：G12c——`_GATE2_REPORT_KEYS` ⊆ 真绿报告键 ∪ 条件追加键（`fails_view`／`material`／`link_source`／`link_mode`／`user_script_count`）∪ legacy（`link_geometry_source`）；
- **惰性集自检**：G12d——`_GATE2_INERT_KEYS` ⊆ `_GATE2_REPORT_KEYS` 且恰三键（`notes`／`fails_view`／`next`）。

**222 写穿补例（同一 `guard_checks.py`）**：

- **T1** trace 目标运行期换成包内件硬链接 → `_trace_dump` 返回 2、报 `detail=hardlink_tmp`、包内件哈希不变、无 `.paperflow-trace-*` 残留；
- **T2** `.write_test` 预建成包内件硬链接 → `E_WORKDIR_PROBE_UNSAFE`、**不 unlink**、包内件不变；
- **T3** `report --out` 目标为包内件硬链接 → rc=2 `E_WRITE_HARDLINK detail=report_out`、包内件不变；
- **T4** 正常 trace 落盘后目录无 `.paperflow-*` 残留；
- **T5** owner／rollback 别名 `_same_entity_in_package` 均判 True（守卫原语）。

## 下一版 #23 拥挤提示（独立脚本，不并入 8/9；#23 工单授权新增，包面 69→70）

`python -B regression/link_crowd_checks.py`：C1–C6

- **正常件**：单条同列线 → `crowding_count=0`、无 `crowding` 字段、stderr 无 `[warn]`；
- **同槽 3 条（边界）**：前 3 条 `x_offset=0／+4／−4` → `crowding_count=0`、stderr 无 `[warn]`（§2：第 3 条仍 ±4）；
- **同槽 4 条（首挤）**：第 4 条 `x_offset=8` → `crowding=true`、hint 含 `+8`、`crowding_count=1`、stderr 一行 `[warn]`；
- **同槽 5 条**：`crowding_count=2`（+8／−8）；
- **同槽 8 条**：前 7 路由、第 8 条 `E_LINK_NO_ROUTE`（rc=1、status=no_route），result 仍含 `crowding`／`crowding_count`；
- **--apply 幂等**：撞槽件连跑两次字节一致、rc=0（crowding 不阻断）；
- **无声明件**：`routable=0`、`crowding_count=0`、字段存在。

## #25 cold-start 只读汇总（独立脚本，不并入 8/9）

`python -B regression/cold_start_checks.py`：八组 28 check（cold-start 只读汇总：python／pillow／powershell／edge／fonts／manifest／version／templates，含「文件集合不变／无新增 .mimosa／__pycache__」守卫）。

## 0.9.2 新增四套（刀1–刀4）

`python -B regression/material_lines_checks.py`：8/8 过（`material-plan --lines`：零变化对拍／单区间／多点顺序无关／错误面五态＋arity／needs_review 组合／沿用 spec 同异／gate 链 quote_map 同值／计划读取）。

`python -B regression/src_from_checks.py`：8/8 过（`src-from`：正例片段与素材／行号区间与错误面／`--fig` 节点校验／quote-for 字符校验／写盘与幂等／gate quote_map line 链／源文件不改）。

`python -B regression/same_col_checks.py`：8/8 过（`same-col`：报告只读与片段形状／`--col` 1 起／`--kind handoff` 跳过计数／空面只出头注释／报告坏面三码／写盘四态／Edge 闭环／两次报告零变化）。

`python -B regression/swimlane6_checks.py`：3/3 过（六列样例静态结构（4 道×6 列／22 卡 2 空格／pair 对平）／重放 PNG 逐字节同＋报告归一逐键／link apply 幂等＋probe natural 1662＋两条 handoff 端点）。

## 中间件与临时文件治理

落 **workdir**（`--workdir` ＞ `PAPERFLOW_WORKDIR` ＞ 系统临时目录），与 `paperflow.py` 共用同一解析器，import 期不建目录、不写包。

- Edge 公共参数统一由 `paperflow.py` 的 `_edge_common_args()` 生成；
- 无头测试禁用 first-run、默认浏览器检查、同步、后台网络、组件更新和扩展；
- 产品级 `probe`／`render` 仍使用独立 profile，并在 `finally` 清理；
- `run.py` 使用 `ybpf-run-*` 临时目录，成功后删除，失败才保留；
- 其他独立套件沿用 `ybpf-*` 临时目录和 `atexit` 清理。
