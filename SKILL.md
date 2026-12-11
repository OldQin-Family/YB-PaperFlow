---
name: yb-paperflow
name_en: YB PaperFlow
name_zh: 余白·纸墨示意图产线
description: Production line for paper-ink editorial diagrams — flowcharts (mainline), full-machine overviews, and swimlanes built as single-file HTML and rendered by headless Edge, with on-the-spot number re-computation, unified canvas, machine self-check gates and fingerprint delivery. Use when the user hands over a write-up and asks for 流程图/示意图/整机图/泳道图/中英对/重渲/插图落包, or mentions ShipGo, 浅浅拼词器, Breeze TTS, 端口扳手, 来料检验 style diagrams. NOT for data visualization (pie, bar, line, scatter, charts with axes or data series) — those belong to OxViz / minicharts.
description_en: Production line for paper-style release flowcharts (mainline / overview / swimlane, Chinese and English pairs) built as single-file HTML rendered by headless Edge, with on-the-spot number re-computation, unified canvas, machine self-check gates and fingerprint delivery. Use when the user hands over a project write-up and asks for release flowcharts, an English pair, a re-render, or figure placement in a package.
description_zh: 纸墨风示意图产线：文字稿→（有发布包就现场复算数字，没有就稿内一致性审计）→构件组合→单文件 HTML→Edge 无头渲图→机器自查闸→中英对→指纹落位。支持主线型／整机型／泳道型三型。用于项目负责人给出流程或说明文字稿，要求出流程图、示意图、整机型图、泳道图、中英对、统一画布重渲或插图落包时。不接数据可视化（饼图、柱状图、折线图、散点、带坐标轴或数据系列的图）——那些归 OxViz / minicharts。
argument-hint: Project write-up path + release package path (+ target folder for delivery)
argument-hint-en: Project write-up path + release package path (+ target folder for delivery)
argument-hint-zh: 给出文字稿路径、发布包路径（数字要现场复算），落位交付时再给目标目录
version: 0.9.4
user-invocable: true
---

# 余白·纸墨示意图产线（YB PaperFlow）
把“给项目出说明性示意图”这件重复劳动固定下来。**图的口径不在本产线里定义**——验收标准引用家版《发布流程图规范》（github-release 分册④），本产线只管怎么把它做出来、怎么自查、怎么落位。

## 一页速查卡

先看这一屏（第一次用）：
- 这是什么：文字稿 → 单文件 HTML → Edge 无头渲图 → 机器闸 → 指纹交付。
- 先读 5 节：边界／命门／命令可用状态表／冷启动 P0 八条／九步管线（合计 7,520 字符，读完就能开第一张）。
- 判型先于选命令：主线 3~6 站／整机型三段／泳道 ≥3 角色（九步 §0；判错型整单返工）。
- 报错先查 `references/pitfalls.md`「错误码总表」；gate 入口码另见 `references/gate-codes.md`。
- 交付红线：只出图，不动 README／.git，不点发布（九步 §8）。

| 要做的事 | 命令 |
|---|---|
| 开工体检 | `py -B paperflow.py cold-start`；`py -B paperflow.py doctor --json` |
| 量高 | `py -B paperflow.py probe <fig.html> [--canvas=WxH]` |
| 渲图 | `py -B paperflow.py render <fig.html> <fig.png> --canvas=WxH --template=<name> --pair` |
| 过闸 | `py -B paperflow.py gate <fig.png> <fig.html> --lang=cn --canvas=WxH --pair <png>.pair.json` |
| 布线（泳道） | `py -B paperflow.py link <fig.html> --apply`（改版面后必重跑） |
| 一条龙 | `py -B paperflow.py build <fig.html> <fig.png> --canvas=WxH --template=<name>` |
| 交付 | `py -B paperflow.py deliver <html> <png> <gate-report.json> --to <dir> --name <slug>`（gate 绿报告 `next` 里有现成命令，填报告名／`--to`／`--name` 三个占位符即可） |
| 交付复核 | `py -B paperflow.py report <delivery>/delivery.json --verify` |
| 稿预检 | `py -B paperflow.py draft-check <稿.md> <fig.html>` |
| PNG 体检 | `py -B paperflow.py png-meta <fig.png>` |

三个最容易错的：

- `gate` 位置参数是 `<png> <html>`，传反报 `E_GATE_INPUT`；
- 样例 HTML 名是 `fig.html`，不是 `index.html`；
- 命令一律在包根执行、写全 `paperflow.py <子命令>`（漏脚本名 rc=2）。

错误码去哪查：`references/gate-codes.md`（gate 入口码全表）与 `references/pitfalls.md`（错误码总表）。

## 第一张图只看这 5 节

赶时间就只读这 5 节，其余等第一张图过闸再补（按标题名在本页搜）：

1. **边界（先读这条）**——先确认这活归不归产线；
2. **命门（比任何构件都重要）**——四条铁律，错了整张图白做；
3. **命令可用状态表**——哪条命令能用、文档在哪；
4. **冷启动 P0 八条（开箱先照做）**——环境与纪律；
5. **九步管线**——只做 0–6 步就能出第一张过闸的图；7–9 步等交付再做。

读完这 5 节就可以开工，其余章节等你撞到再回来查。

素材混指令留到第二张图再读；环境体检、最小验收开工前顺带看；人味模式、窄栏可读性、Pitfalls、Verification、文档索引按需再查。

## 边界（先读这条）

| | 家版分册④《发布流程图规范》 | 本产线 |
|---|---|---|
| 身份 | 验收方：该有哪些图、图要满足什么口径 | 生产方：怎么做出满足口径的图 |
| 内容 | 六段骨架、禁用词表、免责脚注、中英对、指纹口径 | 判型、复算、HTML 骨架、渲图命令、自查闸、命名落位 |

**只引不抄**：验收优先读本页“最小验收”兜底；有分册④时以分册④为准，不复制其条文。改口径改分册④，改做法改这里。

## 缺核心数据怎么办（先问人类）
> 【按需】
- 唯一判据：**补错了，读者会不会接收到错误事实？** 会→问；不会→AI 自定。
- 事实层归人类（数字、名称、口径、结论），表达层归 AI（措辞、排版、构件选择）；灰区标注「拟写」并在交付说明申报。
- 一次问清，不挤牙膏；这条只进文档，不写进 gate 代码。

## 最小验收（包内兜底；冲突以分册④为准——本节只供冷窗开工，不替代/不复制分册④）
> 【开工前顺带看】
1. 头部不挂版本号；版本只进文件名。
2. 主线卡按文字稿站名逐行抄，不合并、不补造；3～6 卡按 `components.md §1` 换算。
3. 终点条落“用户主场”，交付段全图只出现一次。
4. 题眼红框／灵魂对比栏讲立场，不抢主线；强调红额度见命门。
5. 页脚胶囊单行铺满，不折行、不超 body 内容宽。
6. 脚注固定“图据 XX 绘制 · 不替代正文”。
7. 中英对与指纹落位按门面 README「第一张图：五步跑通」与「命令地图」；`gate` 必带项以该处命令与 `examples/端到端示例.md` 为准。
8. 语义、字形、术语跨张、观看距离归人眼；机器闸只报它看得见的。
## 不做什么（守住特点）
> 【按需】
- **数据可视化不做**：饼图、柱状图、折线、散点、漏斗、任何带坐标轴或数据系列的图——归 OxViz／minicharts。
- **甘特图、组织架构图不做**：能做但失色；改画“里程碑主线图／分层栅栏图”，别半做。
- 一句话判据：**这图靠文字和框线讲清楚 → 纸墨；靠刻度和比例讲清楚 → 交出去。**

## 命门（比任何构件都重要）
一支红笔——**决策强调红全图只许 1~2 处**。**两类红分清**：强调红＝替读者指路的那一两处（占额度）；品牌红／收口红＝标志的点、节号、描边（体统，不占额度）。判据一句话：**“这张图的重点红在哪一处？”答得出来就不花，答不出来就是花。** 闸只报横带数与跨度，裁不裁由人判。**题眼红框（`.motto`）一律属品牌红/收口红，不占强调红额度。** **gate notes 报的「红色横带 N 段」不是强调红处数**——横带把节号、描边、motto 框、胶囊边一起算进去；泳道实测报 5 段而强调红只 2 处，拿段数去比「≤2 处」会误判超标。（题眼＝图顶那句立场红框，样式见九步 2／3）

## 命令可用状态表
**这张表是选完型之后用的**：先做九步 §0 判型（主线／整机型／泳道），判错型整单返工。

| 命令 | 本版 | 文档指针 |
|---|---|---|
| cold-start | 可用 | README.md / SKILL 本节 |
| doctor | 可用 | pitfalls.md |
| probe / render | 可用 | SKILL 第 4、5 步 |
| gate | 可用 | references/gate-codes.md |
| link | 可用 | components.md 第 8 节 |
| build | 可用 | README.md |
| deliver / report | 可用 | README.md |
| terms-check / draft-lock / material-plan / draft-check | 可用 | README.md |
| png-meta | 可用 | pitfalls.md |

- **公共布尔开关**：所有子命令都接受 `--redact`／`--no-ascii`／`--json`；不适用时忽略，不改变语义；`--report`／`--workdir`／`--edge` 仍按各命令签名。

## 环境体检（开工先跑，给 AI 看的）
> 【开工前顺带看】
```powershell
py -B paperflow.py cold-start
py -B paperflow.py doctor --json
```

- `cold-start` 只做静态汇总：解释器／Pillow／PowerShell／Edge 路径与版本／字体／包面指纹／五份母版；`ok=true` 只代表静态件齐，**不代表 Edge 无头通道、截图、workdir 过**。
- 开工许可以 `doctor --json` 的 11 项为准（`build_templates` 给 6 个模板的 build 预填命令，占位符替换即可）；`cold-start` 的 `fails` 非空先按项修，修完再跑 doctor。
- Windows 若 `py` 也不可用，先 `py -0p` 找真解释器；`python` 可能是 WindowsApps 占位别名（exit 49／无输出），改用 `py -B ...`。POSIX 用 `python -B ...`。
- 需要 Python 3.10+、Pillow、Edge、Noto Serif SC（Regular＋SemiBold 600）；`ok=true` 开工；`ok=true` 后按图型走：主线／整机型三棒，泳道型先 `link --apply` 再渲（四步）；`fails` 非空时问：**“需要 X，当前缺 Y；我可以装吗？装完重跑 doctor。”** 得到同意才装；冷窗考生不装，只记缺件。
- doctor 不联网、不自动装。11 项码表见 [pitfalls](references/pitfalls.md)「doctor 检查项与码表」。

## 冷启动 P0 八条（开箱先照做）
1. **包只读＋不写字节码**：包目录只读；命令用 `py -B`＋`PYTHONDONTWRITEBYTECODE=1`；中间件只落 `产物/` 或包外 `_tmp/`；不为对拍 import 包内脚本（预检也须 `-B`）。
2. **先预检再渲图**：内容字先落 HTML；`py -B paperflow.py draft-check <稿.md> <fig.html>` 看到 `draft_ok <n>` 才 render。**首遍 gate 必须过；终版不能追认。**缺字报错会按汉字／字母／数字分组，并附一句判定（“疑似整段没上图”或“个别字分散缺失”）；数字与字母同样算内容字；编号怎么算以第 7 条为准（编号风格从原稿，改成圈号仍按原稿数字逐字对拍）。
3. **站名先抄表**：站＝用户拍板的站，自动段不算；不合并两站、不补重复交付卡、不硬造第五张。
4. **交付段只出现一次**：终点条／交付卡／胶囊各管一层；别再补“交付站”；标题不写“四站”。
5. **gate 盲区归人**：语义、字形、术语跨张归人眼；先亲读顺序、交付段、题眼、胶囊，再谈 gate。
6. **产物四件套＋日志**：HTML／PNG／pair.json／gate-report.json＋过程日志／commands／sha256；结束前回读 `gate-report` 的 `ok/fails/draft/missing`。
7. **编号口径**：编号风格从原稿——原稿用什么编号（ASCII 数字、全角数字或圈号）就照什么，母版里的圈号仅示例、不是家规；分族/并列项不用顺序编号，全图不混用两套。
8. **先数骨架再排版**：空壳母版先 `probe` 量空高（`--canvas` 只回 slack；`--slack-max` 是 gate 参数，probe 不接受），按母版骨架填，别先写满再挤。

## 素材混指令（0.5／C09；不自动改原文）
> 【第二张图再读】
1. `material-plan 素材.md --out plan.json`——只出计划（`approved=false`），逐行标 `content`／`action`。首遍仍向 stderr 打一行「待复核」清单（role=content 且含制作指令词的行），**同时把同一份标记落进 `plan.json`**：每行增 `needs_review`（布尔）与 `review_reason`（字符串）——role=content 且含制作指令词 → `needs_review=true`、`review_reason="含制作指令词但判 content"`；其余 `false`／空串。旧计划没有这两个键 → 按 `false`／`""` 兼容，不报错。**stderr 的待复核行必须人看**，不自动改 role、不动 plan 字节（0.8.1 A1）。
   限定取材行（0.9.2 刀1）：`--lines 3,7-9` 只让这些行（1 起闭区间，半角逗号分隔 `N` 或 `N-M`）参与取材——区间外一律 `role=action`、`reason="out_of_lines:<原 spec>"`、不进摘录；plan 仍全量行（行号与源一一对应）。不给 `--lines` 与旧行为逐字节相同；不能与 `--segments-draft`／`--apply-segments` 同用（`E_CLI_ARITY`）；语法／倒置／越界／空值报 `E_MATERIAL_LINES_RANGE`（detail=syntax／order／range／empty，rc=2、不写件）。
2. 人看 `plan.json` 确认正文／指令；可直接改 `role`／`reason`（`text` 不动）。产线不判素材真伪。小节头（`要求：`／`说明：`）或块级短标题后**紧邻**的顶层列表项自动继承 action（reason=`section_inherit:<头原文>`）；被继承的行人工改回 `content` 即可，`--approve` 沿用旧计划优先。
3. `material-plan ... --approve --excerpt 摘录.md`——**显式 `--approve` 才写摘录**：只取 content 行、逐行原文、保留换行。计划里有待复核行（`needs_review=true`）时**须加 `--reviewed`**，否则 rc=2 `E_MATERIAL_NEEDS_REVIEW`（报错只列待复核行号，不写摘录）；`--reviewed` 表示「已人工确认」——放行，并把该行 `needs_review` 置 `false`、`review_reason` 追加「；已人工确认」。`--reviewed` 只能与 `--approve` 同用，单独给 → rc=2 `E_MATERIAL_REVIEWED_REQUIRES_APPROVE`。批准后 content 行为 0（摘录 0 字节）报 `E_MATERIAL_EXCERPT_EMPTY`（rc=2、两件不写；`E_MATERIAL_SOURCE_CHANGED` 优先）。
4. `gate ... --draft 摘录.md --material-plan plan.json`——报告增 `material` 字段（指纹与 action 行号）。细节见 `examples/端到端示例.md` 与 `references/pitfalls.md`。
5. 自动预切（可选）：先按第 1 步出计划并复核，再跑 `material-plan 素材.md --out plan.json --segments-draft 草案目录/`——只出草案，不改计划（目录须先存在，工具自动拼 `<plan 名>.<source sha8>.segments-draft.json`）；人看 `text`／`marked` 两列后，再 `--apply-segments 草案目录/<该文件名>` 落计划；随后照旧 `--approve --excerpt`。草案禁放交付位。

切段：混排行可在 `plan.json` 里给该行加 `segments`（0 基／左闭右开／末段 `end==len(text)`；仅 `action` 行，段 role 仅 `content`／`action`），顶层同时 `"features":["segments"]`；机器只校验并按 `content` 段拼摘录，不改字、不 lstrip。改判沿用对不上（行数／文本／role）报 `E_MATERIAL_PLAN_DRIFT`、rc=2、两件不写。块级短标题（如“注意：”＋空行＋action 行）兜底判 action，reason=`block_header:`；预防性规则，现网 0 命中。3B O-1 继承：小节头与块级标题后紧邻的顶层列表项（含有序 `1.`／`1、`／`1)`）继承 action，reason=`section_inherit:<头原文>`——section 头首项前空行即中断，块级标题允许首项前空行；嵌套子项跳过不继承、不中断父级；显式 action 不覆盖；首项后任何空行或非列表行中断；gate／build 的无计划 raw draft 同套判行（混排稿预期收紧）。

计划长这样（下列只列行级与 `features` 相关键；实际计划另带 `source`／`content_lines`／`action_lines`／`mixed`／`mixed_lines`／`approved`／`excerpt`）：

```json
{
  "schema": "yb-paperflow-material-plan/1",
  "features": ["segments"],
  "lines": [
    {"no": 3, "text": "客户七月中提出三项整改，逐条对表。", "role": "content", "reason": "",
     "needs_review": false, "review_reason": ""},
    {"no": 7, "text": "图上要能看出三段关系。", "role": "content", "reason": "",
     "needs_review": true, "review_reason": "含制作指令词但判 content"},
    {"no": 11, "text": "图底下写一句：流程到此收口。", "role": "action", "reason": "图底下写",
     "needs_review": false, "review_reason": "",
     "segments": [
       {"start": 0, "end": 7, "role": "action", "reason": "制作指令"},
       {"start": 7, "end": 14, "role": "content", "reason": "正文"}
     ]}
  ]
}
```

`segments` 0 基／左闭右开／末段 `end==len(text)`；仅 action 行；段 role 仅 content／action；逐字不改、不 lstrip。

**轻量引用（src-from，0.9.2 刀2）**：`src-from 源文本.md --lines 3,7-9 --quote-for <data-node> [--fig <fig.html>]`——从源文本行段生成可粘贴的 `.src` 片段（每非空源行一个 `<p data-quote-for="…">`，`&`／`<`／`>` 转义，不改字、不 trim、不补标点；空行跳过并计入头注释）；`--fig` 只校验该节点名在目标 HTML 的 `data-node` 集合里（读不到／解析错报 `E_SRC_FROM_FIG_*`）；`--material-out` 另把行段原文逐字节写成素材 md。**只生成、不自动改源**：片段自己粘进现有 `<div class="src">`（无容器就外裹一层），素材照旧 `material-plan --approve --excerpt` → 摘录 → `gate --draft`。gate 报告 `quote_map` 每条另带 `line`（源 HTML 1-based 行号）。

**补线片段（same-col，0.9.2 刀3）**：泳道图里 `link` 报告会用 `same_col` 列出「同列相邻、未声明」的节点对——`link fig.html --report r.json` → `same-col r.json [--col <1起列号>] [--kind parallel|handoff]` 把它们转成可粘贴的空开闭 `<g class="swim-link" data-from="…" data-to="…" data-kind="…"></g>` 片段（不带 sig／path）；粘进现有 `<svg class="swim-links">` 后照旧 `link --apply` 布线，再 render→gate。**只生成、不自动改源**：不插片段、不动既有声明；`--kind handoff` 只出同列向下候选（向上跳过并计入头注释），同列向上仍留 back 后续单。

## 可选人味模式（0.4.0，默认关）
> 【按需】
只在客户明确允许 AI 起草时开；brief→AI 初稿→人味润色→客户确认→`terms-check` 锁术语→`draft-lock` 冻稿→`gate --draft --draft-lock --terms`。默认路径不变，绝不静默改写原文。详见 `references/draft-mode.md`。

## 九步管线
### 0. 判型先行（判错型整单返工）
先选构件组合，再给图型起名。**主线型**：一条流程 3~6 站；**整机型**：分族栏＋主线＋脾气栏三段，另加题眼与页脚胶囊（分册④的「六段骨架」是外部规范口径，不与本包母版混用）；**泳道型**：≥3 角色且并行是真信息（只是交接顺序仍用主线）。泳道连接用 [components.md §8](components.md) 标准构件，坐标由 `link --apply` 现算（本版已上线，见命令可用状态表与 components.md 第 8 节）。分支／回退多就单开一张。**六列密排每格正文 23px／每行约 11.5 字是这套窄格的合理上限，不要再提字号——提字号会把每行字数挤少、反而更易顶边；要更清晰只能减每格字数。**

**短稿档**：200~300 字、3~4 站用 `templates/mainline-compact-cn.html`（2400×1200、正文 32px、余量闸仍 100）；**5 站用 `templates/mainline-compact5-cn.html`（2400×1200、5 卡、正文 32px）**；6 站以上回主线 1700。

### 1. 数字现场复算（禁止照抄文字稿）
**有发布包**：逐条现算（单测数、验收步数、规则数、键数、字节数）；先问“哪个版本的包”，跨版本先报清。**没有发布包**：改稿内一致性审计（编号自洽、计数口径、条件完备）；**逮到矛盾先报项目负责人，图上按原文措辞画，不替稿子圆场。** 多文件单测数用 `grep -oE "def test_[A-Za-z0-9_]+" tests/*.py | wc -l`（`grep -c` 按文件分行，不能当总数）。中文路径别进命令行字面量。**铁律**：算出来与稿不一致 → 报项目负责人，不改口径、不改数、不圆场。

### 2. 骨架落位
按分册④六段：头部**不挂版本号**（版本只进文件名）／主线卡／终点条=用户主场／灵魂对比栏／页脚胶囊／脚注“图据 XX 绘制 · 不替代正文”。

### 3. 风格 token（纸墨）
底 `#FAF8F2`／卡 `#F3EFE3`／字 `#191814`／次 `#6B675B`／红 `#A0432A`／线 `#DCD6C7`／卡边 `#D8D2C2`／代码底 `#EDE7D8`；标题衬线中文 "Noto Serif SC","Songti SC",serif、英文 Georgia,serif；正文 Segoe UI／Microsoft YaHei。**一支红笔**：accent 额度见命门；外部风格只客串不替换。完整 CSS 见 [components.md](components.md)。

### 4. 画布纪律（同项目所有图统一长乘宽）
`probe` 量自然高（fonts.ready 后 3 次取最大，极差>2 报 unstable；加 `--canvas` 回 slack 与单段空白）；画布＝最大自然高向上取整；各张余量 ≤100 且极差 ≤50。余量大分进行距／内边距／段距，别留空洞；也可先**补内容**（题眼补一句／终点条补一句／卡内补一句），补后重 `probe`；补内容与收间距二选一，先看画布预算，别先缩字号。总余量合格仍可能单段 >100 判红。新构件先收间距，别先动字号。加 `--canvas` 时另回 `slack_basis`（上限 100 的来源、画布高对应的母版名；自定画布为空表）——上限是 gate／build 默认，不由母版推导。加 `--canvas` 时另回单段空白来源分因：`gap_sources_detail`（逐段 `why`）与 `gap_sources_summary`（计数），只读不改判红。

```bash
py -B paperflow.py probe <fig.html> [--canvas=<WxH>]
py -B paperflow.py render <fig.html> <fig.png> --canvas=2400x1700 --template=mainline-cn --pair
py -B paperflow.py gate <fig.png> <fig.html> --lang=cn|en --canvas=2400x1700 --pair <png>.pair.json
py -B paperflow.py link <fig.html> --apply   # 现算坐标并写 data-link-sig；改版面后必须重跑
```

render 的 `--template` 与 gate 从 pair 读的 template 必须一致；两处 `--canvas` 也必须一致（不符 `E_PAIR_MISMATCH detail=template_cli`）。探针/中间件落 workdir（探针文件用后即删（best-effort））；报告写实际落点；可加 `--redact`。`link` 报告给每条已布线补 `crowding`／`crowding_hint`（偏移到 ±8px 或水平段贴卡 <6px 时置真），只提示不改坐标、不阻断 `--apply`；真正挤满仍是 `E_LINK_NO_ROUTE`。工作目录探针是 `mkstemp` 随机件（`.write_test-`，2 字节、写完即删（best-effort）、非产物；正常不留件）；旧 `.write_test` 只作只读同实体守卫，不再写入。　　　`link` 报告另给 `same_col`／`same_col_count`：同列内有节点的格子按道序相邻成对、且未被任何声明覆盖的候选（只提示、不阻断，交付说明可引用）；同列异道已布线与候选均带 `kind_hint`，候选另带 `suggest_kind="parallel"`（单箭头=handoff 仅向下，双箭头=parallel；只提示不判红）。

### 5. 渲图（Edge 无头）
`render` 先核对 body `height` 与声明画布一致再渲；Edge 经 PowerShell 中转；渲后校验 PNG 存在、字节>0、尺寸==画布。**字体由 doctor 验**（Regular＋SemiBold 600），缺字 fail closed，不静默落宋体。`render` 还会核 html／png／pair 是否同目录：不同目录时 stderr `[warn]`＋结果 `warnings` 带条目（交付位扁平无法保持，deliver 必拒），只提醒不阻断。

### 6. 自查闸（每条都要跑出数字，不靠眼）
```
【机器闸已接管】gate 一条命令跑完，fails 非空即不过。判词两种形态：带入口码的（见 gate-codes）＋纯中文的
（如"画布空洞 Npx"、"外 6px 环墨点 N 个"）——都是 fails 原文，按原文 grep。红件修复顺序固定：**改 HTML → probe → render --pair → gate → deliver**（只改 HTML 不重跑 render，PNG 还是旧的；不 probe 余量可能被文案变化带跑）——详见 gate-codes「红件修复顺序」（0.8.1 A5）。
- [ ] 英文版正文残留汉字 = 0（取词只算正文，title/head 不算；`①②③·→「」` 不算）
- [ ] 控制字符扫描 = 0（heredoc 把 `\\1` 吃成 chr(1)，渲出来是一块「口」）
- [ ] 越界像素 0：外 6px 环 = 0
- [ ] 画布声明相符：PNG 实际尺寸 == 声明画布
- [ ] 余量 0 ≤ 画布−自然高 ≤ 100（gate 自动稳定 probe；空壳母版 `--slack-max 500` 放宽）
- [ ] 单段空白 ≤100（gate `gap.max`：body 层相邻块间距；余量合格仍可能单段超标；嵌套 `.card .sub` 贴底 auto 属版面语言不判；旧件无采样跳过）
- [ ] 句内直引号 = 0（母版自己被抓到过）
- [ ] 同名类冲突 = 0（`.cell` 与 `.soul .cell` 并存即报；`.card{}` 与 `.card h3{}` 不算）
- [ ] 胶囊折行 = 每颗 1 行且行宽 ≤ 内容宽（等宽会掩盖折行，不许量边框高度）
- [ ] 判红锁色：`#A0432A±(30,18,14)` 且 b≥28（ClearType 假红 b=20 必须排除）

【仍归人判】术语跨张一致（0.4 已做 --terms，管叫法不管解释）／互引按标题／最低内容行报差值／拼写一次定死／
数字与第 1 步一致／花不花（"重点红在哪一处"）
```

`py -B paperflow.py gate <png> <html> --lang=cn|en --canvas=2400x1700 [--slack-max 100] --pair <json> [--draft <文字稿>] [--draft-lock <json>] [--terms <json>] [--no-ascii] [--report out.json]`

入口码与判词见 [references/gate-codes.md](references/gate-codes.md)；`build` 一条龙见 README。

### 7. 中英对
同骨架同尺寸同标志，只换文字与字号档。英文加 `lang="en"` + `hyphens:auto` + `overflow-wrap:anywhere`；中文窄栏手工 `<br>` 钉死（宽度见 components §11），英文不手工断行。术语表先锁死、润色稿逐条对拍（匹配前剥反引号）。

### 8. 交付与落位
- `deliver` 只收 gate 绿且已脱敏的 `/2` 报告；先闸 B 判词自洽，再同进程重跑 `gate()` 比对 `verdict_digest`，不等即 `E_DELIVER_VERDICT_MISMATCH`。`--no-recheck` 跳过闸 A 并在交付单警示；`report --verify` 复算 digest（`E_DELIVER_VERDICT_ALTERED`）。gate 绿报告顶层 `next` 给一条可复制的 deliver 命令（命令前带一行 `#` 注释——**在产物目录执行；包根执行要把 html/png/附件路径改为相对包根**（0.8.1 A2）；命令只含 basename＋三个占位符：报告名 `<gate-report.json>`、`--to`、`--name`），填三个占位符即可执行。`next` 是提示，不是交付证据——随 `gate-report.json` 原样分发，`report --verify` 只复核文件哈希、不校验 `next`。名单外的顶层键分两层报 `E_DELIVER_REPORT_UNKNOWN_FIELDS`：惰性集（`notes`／`fails_view`／`next`）名单滞后报 `detail=inert_lag`（按工单扩名单，不是夹带），其余 `detail=keys`（夹带拒收）；`next` 仍不参与判定。重跑参数不取报告：canvas 取 PNG IHDR、template 取 pair、`--lang`／`--slack-max` 走 CLI；draft／draft-lock／terms 透传 CLI。`deliver` 接收 `--material-plan`（须与 `--draft` 同用）；报告有 `material` 段时必须给同一份计划，缺件即 `E_DELIVER_INPUT_NOT_CHECKED detail=material_plan_missing`。交付链单件读取上限 32 MiB；超限 `E_DELIVER_INPUT_TOO_LARGE detail=single_file` rc=2；尺寸闸先于 stale；4C-4 起 gate 的 html／png／pair 与 `report --verify` 主链的交付件均有 32 MiB 单件上限，超限分别报 `E_GATE_INPUT detail=single_file`／`E_DELIVER_INPUT_TOO_LARGE detail=single_file`，rc=2；gate 可选附件、draft-lock／draft 二次读、held 总上限另记 4C-5。新增码与 221／222 家规见 pitfalls。
- **发布红线**：只出图，不动 README／.git、不点发布；命名 `<proj>-flow-<lang>-<topic>-v<批次>.<ext>`；正件与归档 ASCII 名；`_rev*` 收口后只留干净一套；报全绿必须写“这道闸看不见什么”。

### 9. 文字审阅与术语表锁死（中英都走这一环）
审阅意见分三档：**必须改**（术语／口径／数字含义错）照改，两候选选**与另一语言对齐**的；**口径偏移**改回原口径，两边同漏同步改并报备；**图上不展开**（精确边界／例外／字段口径）不加字，交付说明指回文档。三条铁律：**① 事实归内容方，表述归产线**；**② 图上每个断言都要能对回发布文书**；**③ 越清单改动必须自报**。

## 窄栏可读性（出图前就定）
> 【按需】
2400 宽进 README 窄栏 `<img width="1000">` = **41.7%**；最小字号乘 0.417 若 <10px 缩略必糊。口径：缩略插 + 可点开原图 + 图组上方一行引导；不另出屏幕尺寸版。

**`.src` 对拍正文块**（仅 `gate --draft` 用）：按 components §12，20px 起、优先 23px，宽度随正文、允许自然折行；挂了这块的图，交付单必须勾"缩略不可读"，别拿 12px 灰字凑对拍，也别为它缩正文。

## Pitfalls（最常踩的 10 条；完整坑库见 [pitfalls](references/pitfalls.md)）
> 【按需】
1. **探针匹配 body 规则要连 `height` 锚定**——否则量回来的是画布高不是自然高。
2. **Edge headless 输出通道按宿主分**——统一走 `_run_edge`（PowerShell 中转），别绕过直调。
3. **中文路径别进命令行字面量**（转码损坏）——`os.listdir` 取真名拼接。
4. **闸必须被故意做坏验证过**——只跑好图的闸等于没跑。
5. **判红锁色** `#A0432A±(30,18,14)` 且 b≥28——“偏暖就算红”一张干净图报十几段假红。
6. **flex:1 等高掩盖折行**——判折行数每颗内部文字行数；下伸字母合并间隔取 10px。
7. **改文件一律走 Edit/Write 工具**——shell 正则替换会把 `\\1` 吃成控制字符。
8. **结果落 JSON/文件再读**——控制台 cp936 中文会糊。
9. **长文本别在命令行里拼**——反引号会被 bash 当命令替换。
10. **手绘间距必须量**——改文案先 probe，用数字决定收哪一档。

## Verification
> 【按需】
三套互对：Python/PIL（像素与哈希）· PowerShell（Get-FileHash / System.Drawing）· 亲眼读成品图；三套都过才叫过，缺一套就说明缺哪套。**外加一套：反向验证。** 好图全过只证明“没报错”，不证明“会报错”；每改一次闸，至少故意做坏一件，确认每条硬闸都被抓到并点名。**闸不拦错＝假绿**。
**眼检二次核**：全图通读后，再按 1000px 缩略尺寸看一遍——检查裁切、胶囊与题眼在缩放下是否仍可读；两次都过才算眼检过。

交付报账最小集：`doctor` 全绿 ＋ `probe` 稳定 samples ＋ `gate` JSON（fails 空）＋ PowerShell 哈希对拍 ＋ 亲眼读 ＋ 坏件拦截记录 ＋ “这道闸看不见什么”一句。

## 文档索引
> 【按需】

| 文档 | 内容 |
|---|---|
| references/first-diagram-10min.md | 第一张图 10 分钟 walkthrough（五步锚点：冷启动→素材→骨架→连线渲染→过闸交付） |
| references/gate-codes.md | gate 入口码全表、连接闸触发、余量/单段空白判词 |
| references/pitfalls.md | 完整坑库、错误码总表、doctor 码表 |
| references/draft-mode.md | 可选人味模式流程与检查表 |
| components.md | 构件 CSS 片段、卡数换算、连接构件 |
| README.md | 30 秒看懂、第一张图：五步跑通、命令地图 |


