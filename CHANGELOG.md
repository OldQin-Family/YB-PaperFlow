# CHANGELOG · YB PaperFlow

> 对外版变更记录：只记对外可见的能力、修复与文档要点。
> 版本真源是 `SKILL.md` frontmatter；逐件哈希与字节以 `MANIFEST.sha256` 为准。

## 0.9.4（2026-12-11）· 机器面向文档分层 ＋ 两处修复

**机器面向文档分层（内容一条不删，只改阅读顺序与指路）**

- `SKILL.md` 顶部新增「一页速查卡」索引层：开工先看这一屏（是什么／先读哪 5 节／判型先于选命令／报错查哪两册／交付红线），命令表紧随其后。
- 其余章节加三档层标：【第二张图再读】（素材混指令）／【开工前顺带看】（环境体检、最小验收）／【按需】（其余七节）。
- 命门节补「题眼」定义半句；命令表下补一行「这张表是选完型之后用的」，避免先挑命令再判型。
- `cold-start` 的 `next` 增加一条发牌：点名必读 5 节与第一条命令。

**修复**

- 箭头标记兜底分支的切片下标笔误：探针未给 `marker_defs` 且 `children_d` 非空时不再抛 `NameError`，改为按 `children_d`／`children_sw` 退化成 path-only 子元素。
- `deliver` 的保留名／重名预检补入素材计划角色：撞交付保留名时直接报 `E_DELIVER_RESERVED_NAME`（行为仍是 fail-closed、不写坏文件，报错码更准、改法更明确）。

**文档口径**

- `README.en.md` 管线图 alt 与正文统一为 `extract the numbers`。
- `SKILL.md` 的 `name_en` 与 H1 统一为 `YB PaperFlow`。
- `references/FAQ.md` 去掉 `png_decode` 一句里的版本承诺。
- README 补一句实测口径（0.4.4 至 0.9.0 共八轮真机盲测，均跑通交付位）。

**渠道版本说明**

- 0.9.3 是 WorkBuddy 渠道抬版，内容等同 0.9.2（包内版本号未变）；本版 0.9.4 为内容版。

## 0.9.2（2026-12-10）· 首次公开发布

**四条新能力**

- **`--lines` 行号取材**：`material-plan --lines <spec>` 按 1 起闭区间（逗号分隔，`N` 或 `N-M`）限定参与取材的行；区间外一律标为动作行、不进摘录；计划只在给了 spec 时记 `lines_spec`，沿用旧计划先比对 spec。新增错误码 `E_MATERIAL_LINES_RANGE`。
- **`src-from` 轻量引用**：从源文本按行取段，产出可直接粘进页面的 `.src` 片段与素材，不改源文件；gate 报告 `quote_map` 增 `line` 字段（1 起源文件行号，只读，不进判词 digest）。
- **`same-col` 补线片段**：读取 `link` 报告的 `same_col` 候选，生成可粘贴的空开闭 `<g class="swim-link">` 声明；`--col` 从 1 起，`--kind parallel|handoff`。新增错误码族 `E_SAME_COL_*`。
- **六列泳道样例**：新增 `examples/success_swimlane6`（4 道×6 列、22 张卡、2 处有意留空、2 条同列 handoff、gate 48 项全绿），并补 `swimlane6_checks` 回归套件。

**修复与收尾**

- 修正 `examples/README.md` 索引两处：六列样例的 pair 实件名（`fig.png.pair.json`）与失败样例 README 的指纹/字节；索引全表 32 行与实物逐条对平。
- `regen_samples.py` 支持三样例并按各样例实际 pair 文件名回写；`fail_pillwrap` 随包报告按当前版本重生。
- 双 MANIFEST 重签（148 条）；`doctor --json` 11 项全绿，`148 条全符`。
- 文档补充：六列密排正文 23px 为窄格上限（要更清晰只能减字数）；格内 `—` 表示该角色在该阶段无动作；缩略可读性判断必须以真渲像素为准。

## 历史概要（0.4 → 0.9.1）

- **0.9.1（内部冻结基线）**：素材计划待复核标记与 `--reviewed` 闸门；gate 未命中引用进 `next`；交付单缩略预勾按可见 `.src`；探针文件写完即删；换行归一与 PNG 头有界读。
- **0.9.0**：五站紧凑母版；`.src` 行级 `quote_map`；六份母版节点名；doctor 输出 build 预填命令；模板索引与余量预算清账。
- **0.8.1**：提示层（待复核提示、gate 绿件 `next`、probe 话术、错误码速查）与手感层（第一张图走查、判词人话、缩略预勾、连接节点人话名、胶囊判词去歧义）。
- **0.8.0**：素材计划自动预切与计划继承；判词 digest 自洽校验；持有式交付与锁读；交付链与 gate 主链单件 32 MiB 上限。
- **0.7.0**：`--no-ascii` 覆盖补齐；纯中文判词兜底；同列候选带道名；样例目录 ASCII 改名；缩略可读性口径；样例产物版本解耦（`regen_samples.py`）。
- **0.6.0**：连接声明式布线七码校验；泳道母版；`cold-start` 只读汇总；公共布尔开关。
- **0.5.0 及更早**：交付层 `deliver`／`report`；术语与冻稿（`draft-lock`）；素材计划与摘录；gate 主链与判词体系；六模板（主线／整机／泳道）与统一画布。

细分版本以本包 `MANIFEST.sha256` 与 `site.json` 的版本史为准；内部开发流水与工单记录不随公开包分发。