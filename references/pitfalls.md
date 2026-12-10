# references/pitfalls.md · 坑库全量（0.9.2 沿用，013 自 SKILL 移入）

> 每一条都是真金换来的。SKILL 正文只留最常踩的 10 条＋指针；这里收全量，**不许为字节数删**。

## 渲图与探针

- **探针匹配 body 规则要连着 `height` 一起匹配**：`re.search(r"body\s*\{[^}]*\}")` 会先命中 `html,body{background:#FAF8F2}`（无 height），替换不生效，探针回来的"自然高"其实还是画布高——数字看着正常，实际全错。写 `body\s*\{[^}]*height\s*:\s*\d+px[^}]*\}`。
- **Edge headless 的输出通道按宿主分**（225 实测，Edge 158）：stdout（dump-dom）在 Git Bash／Python subprocess 管道下**静默 0 字节**，仅 PowerShell 等控制台宿主直接启动可达；文件通道（screenshot）在 python 管道下**可用但会被默认 profile 的后台占用搅动**。所以产线统一走 `_run_edge`（PowerShell -EncodedCommand 中转）＋独立 `--user-data-dir`，别绕过它直调。
- `--screenshot` 必须**绝对 Windows 路径**；URL 用正斜杠；多张别用 bash 循环拼变量（常被吞），逐条显式写。
- **中文路径别写进命令行字面量**：`图书馆` 经命令行传到 Python 已变乱码，连 Write 落的 .py 经命令行执行同样中招。路径一律 `os.listdir` 逐级取真名拼接，或写进脚本用工具直接执行；报错先怀疑转码，别怀疑盘符。
- **字体先验后用**：渲染机若无 Noto Serif SC，衬线标题会静默落到宋体/系统 serif，风格就变了——现在 `doctor` 会验（Regular＋SemiBold 600），别再手搓 PowerShell 字体枚举当第一道闸。
- **SVG 母版生成器分词正则** `[!-~]+[ ]*|[ ]+|[^\x00-\x7f]`（历史三连虫：标点吞、整串原子、段边界空格吞）。
- **逐段 `<text>` 会吞空格**（SVG 老坑，2026-11-17 记进档案）：段首／段尾半角空格被渲染器吃掉。**一个语义单元写一个 `<text>`**，错位用 `dx`/`dy`，别拆段。

## 布局与余量

- **手绘排布的间距必须量，不能目测**：同一版式英文天生比中文高 25~30px。凡改文案先 `probe` 量自然高，用数字决定收哪一档。
- **实测参照（OxViz 整机图 2400 宽，中英两张）**：中文 v1 自然高 2109 → 收间距后 rev1 2106、rev2 2106（画布 2160，余量 54）；英文 2179 → 2133（余量 27）。文字增行挤爆画布时，收的是 `gap 44→36`、`body padding 80→62`、`motto/rule 上边距 56→38`、`sec 下边距 40→34` 这一档，字号一位没动。
- **新构件首版几乎必溢出**（泳道第一次超了 108px）：先收间距，别先动字号——字号有下限，缩下去窄栏就糊。
- **判“缩略糊不糊”必须走 Edge 真渲一张看像素**，不许拿字号×系数当定论：视觉复核 0.9.2 看图用真像素推翻了 0.9.0“正文 9.6px 偏糊”的保守估算；模型目视与字号换算只作旁证。
- 泳道行高的主导者未必是看起来最高的元素：`.who` 的 `<small>` 职责折行、`.act` 正文折行都可能被同行其他格子吸收——**调 swimlane 余量优先用 note 补充行（复用已有类新增内容行）**，别跟格子行高搏斗（012A 五轮实录）。

## 中英对

**字号档实测对照**（2400 画布、同一版式，OxViz 中英对 2026-11-22）：

| 元素 | 中文 | 英文 | 为什么降 |
|---|---|---|---|
| 卡片正文 | 23px / 行高 1.66 | **22px / 行高 1.5** | 英文同句字符数多约三成 |
| 分族栏正文 | 24px | 23px | 同上 |
| 胶囊 | 24px | **22px** | 英文短式仍 41 字符，24px 放不下会折行 |
| 题眼红框 | 36px | 34px | 保持一行 |
| 卡内边距 | 32/24/28 | 32/**22**/28 | 让出横向空间 |

- **术语表先锁死，润色稿必须拿表逐条对拍**——外部润色（哪怕过了两个模型）会把口径磨偏而句子更顺，顺不等于对。实抓两类：`flag`（旗标）被润成 `prompt`；`summaryBand` 字号档 `14/16` 被润成 "14 or 16 **items**"（读者当成总结条数）。拿到润色稿先逐条 grep，对不上的打回。表里注明"故意两式"的不许"统一"。

## 闸与回归

- **闸必须被故意做坏验证过**：假绿全靠坏件现形（2026-11-22 一轮抓出四条——胶囊等高掩盖折行、判红误报彩边、探针匹配错规则、余量根本没人管）。只跑好图的闸，等于没跑。回归套件在 `regression/`。
- **判红别用"偏暖就算红"**：ClearType 亚像素彩边把墨字边缘染成 `(144,66,20)` 这类 b=20 的假红，一张干净图能报十几段红。锁 `#A0432A±(30,18,14)` 且 `b≥28`。
- **flex 等分会掩盖折行**：`.foot i{flex:1}` 下一颗折行＝五颗一起变高，"高度是否一致"这条闸失效。判折行数**每颗内部文字行数**。
- **数文字行数时，下伸字母会被当成第二行**：`g/y/p` 尾巴与正文行断 4~6px，合并间隔取 4px 把单行判成两行；取 10px 才对。
- **做胶囊折行 fixture 别打错靶**：overview 的 `<i>` 有 9 颗——分族栏提醒（黑字非红）也在其中；必须定位 `.foot` 区段内第一颗（红描边胶囊）。长胶囊 30 字折 2 行即触发；40 字折 3 行会**复合命中"溢出"**——缩 30，不硬凑 3 行（012A 实录）。
- **自审不能与被审共用实现**：PIL 量过之后，尺寸/哈希再用 PowerShell（`Get-FileHash`、System.Drawing）对一遍；两套不一致就是发现。
- **闸要自报覆盖面**：行 2px／列 4px 采样，小面积红可能低于阈值不计入；下伸字母合并间隔 10px。报"全绿"时把这几句一起报出去。
- **回归脚本别把渲染产物写回源目录**：母版只该有 `.html`，补渲 PNG 落 workdir。（011 起 ensure_png 落 workdir＋独立 profile。）
- **回归套件不许依赖会话工作区**：坏件收进包 `regression/cases/`，闸脚本按 `__file__` 就近找；外部现场件用环境变量指根，缺失只 SKIP 不算过。

## 工具与环境

- heredoc 吃反斜杠（`\\1` 变 `'\1'`＝八进制＝控制字符）；Git Bash 把 `/c` 改写成 `C:/`；控制台输出中文常 GBK 乱码 → **结果落 JSON/文件再读**，别在终端里认字。
- **改文件一律走 Edit/Write 工具**：别在 shell 里跑"正则回引用替换"；非要在 shell 写脚本改，落成 `.py` 再执行，替换串用 `chr()` 或 `\g<1>` 显式写，改完必扫控制字符。
- **长文本别在命令行里拼**：反引号会被 bash 当命令替换执行。写文件一律走 Write／Edit 工具。（同一天连踩两次。）
- **改自己的生成器要整文件重写**：原地切片拼接会造出重复定义、后一份覆盖前一份，白跑一轮。
- `Edit` 前必须 `Read` 过该文件；改档案要整段补回，别把上下文吞了。
- **安全闸会拦"写文件后立即删除"与"明文变量拼进命令行"**（011/012 实录）：可写性探针改覆盖式（写后不删）；CLI 传参用分离形式列表元素，不做 `--flag=` + var 拼接。
- 卡片系统读不到 E:/D: 路径 → 交付在会话输出目录放逐字节一致的预览副本，正件留原位。

## 流程与口径

- 两份并存必喂错料：改完覆盖同名，废件进回收站，别留 v3/v4 混排。
- "齐平"是过头话：报差值。
- 审核意见也要过证据关：先实测再回盘；视觉题转文本题派给轻量模型。
- 文字稿的数字要复算，不能当权威。
- **先问一句"哪个版本的包"**（2026-11-22 真栽过）：拿 1.1.0 实测去质疑 1.2.0 稿，数字没错、基线拿错了。跨版本对数前先报清手里的包版本。
- **素材真伪不由产线判断**：产线只管把素材讲清楚，不替它背书、不替它修流程；发现不合理在交付说明里列出，图上仍按原文措辞画。
- **命名闸要覆盖母版**：`.html`／`.svg` 母版与 `.png` 成品用同一套 ASCII 名，别只洗成品。
- **多轮审阅收口**：审阅期 `_rev1`/`_rev2` 并存；放行后立刻把最后一代 `cp` 成干净名，`_rev*` 全部送回收站，目录只留一套。
- **品牌标志入图**：viewBox 收到内容实际外接框（A2 实测 `82 82 348 348`），图形坐标一个不动；标志 ≤ 标题块高。

## 冷启动 P0（2026-11-23 C/D 实录）

- **首遍 gate 不过不算过**：A 首遍 `draft_missing` 缺 69 字、D 缺 26 字；终版修绿也不能追认首遍。先做文字稿→HTML 全量预检，看到 `draft_ok <n>` 再 render；首个 gate 必须是绿的。
- **站名不许合并、不许补重复卡**：C 把“站二核对”和“站三交付”合成一张“核对与交付”，又补一张“交付站”，交付段重复；四卡不是四站，正确结构是“站一／自动段／站二／站三”。先抄文字稿表格的站名，再落卡。
- **标题不写“四站”**：站＝用户拍板的站，自动段不算站；正文可以四张卡，标题仍写“三站式”。D 的标题“四站走通”就是口径噪音。
- **预检用包内 `draft-check`**：命令与口径见 SKILL 冷启动 P0-2；不要为对拍 import 包内脚本。历史：054 前用包外 `_tmp/check_draft.py`（已退役）。
- **不要用 shell 改 HTML**：D 一次 `Set-Content` 引入 BOM＋1 个 CR；改文件走 Edit/Write，控制字符要归 0；BOM 在 `<meta charset=utf-8>` 下虽不炸，也别主动制造。
- **包只读是硬线**：规则见 SKILL 冷启动 P0-1；历史证据：D 一次 `import paperflow` 写 `0.3_dev/__pycache__` 已删还原、C 无写包；冷窗收工必须包面无差异、无 `__pycache__`。

## 错误码总表

> 口径：本节收「产品文档此前查不到」的码；`gate` 的 20 个入口码见 [gate-codes.md](gate-codes.md)「gate 的入口码」，`doctor` 的 11 项失败码见本节「doctor 检查项与码表」。两者合起来覆盖 `paperflow.py` 里全部 `E_` 码。
> 退出码按命令实际返回：`2`＝用法／输入／环境错误（不产出成品）；`1`＝成品或校验不通过。**没有自动重试**：所有码都要先修因再重跑；`E_DELIVER_EXISTS` 换 `--rev`。

### 交付 `deliver`／`report`

| 码 | 触发 | `detail` 取值 | 退出码 |
|---|---|---|---:|
| `E_DELIVER_BAD_NAME` | 缺 `--name` 或不是 ASCII slug | — | 2 |
| `E_DELIVER_SOURCE_MISSING` | 源件／`gate-report.json` 缺失或读不了 | `gate_report_parse`／`gate_report_encoding`／`gate_report_shape`（report 命令） | 2（部分校验分支 1） |
| `E_DELIVER_REPORT_NOT_GREEN` | 报告 `ok!=true` 或 `fails` 非空 | — | 1 |
| `E_DELIVER_REPORT_SCHEMA` | 报告不是 `yb-paperflow-gate/2` | — | 1 |
| `E_DELIVER_VERSION_MISMATCH` | 报告 `package_version` 与当前包不符 | — | 1 |
| `E_DELIVER_INPUT_NOT_CHECKED` | 报告无 `inputs`；或 `not_checked`／`notes` 不是字符串数组 | — | 1 |
| `E_DELIVER_INPUT_MISMATCH` | 报告 `inputs` 的 SHA256／字节与实传附件不符；或初核后源件被改写／读失败（4B-2 持有式交付：交付字节只认初核后持有那份，不再交付新字节） | `source_changed`／`source_unreadable` | 1 |
| `E_DELIVER_INPUT_TOO_LARGE` | 交付链单件超过 32 MiB 上限（4C-3 起有界读取：报告／html／png／pair／draft／terms／draft-lock／confirmation／material-plan 同一上限；pair 校验前的 pre-read 也走 capped）；4C-4 起 `report --verify` 主链的 delivery.json／逐件交付件／gate-report／SHA256SUMS 也走同一上限（role=delivery.json／SHA256SUMS 为控制件）；draft-lock 与 draft 的二次读见 4C-5 | `single_file` | 2 |
| `E_DELIVER_FIELD_INVALID` | `delivery.json` 字段非法（name／rev／gate／`slack_max`／canvas／files.bytes／not_delivered） | — | 1 |
| `E_DELIVER_REPORT_STALE` | 报告与本批 HTML／PNG 不同批（哈希／字节不符） | — | 1 |
| `E_DELIVER_TEMPLATE_MISMATCH` | 报告 `template` 与 pair 不符 | — | 1 |
| `E_DELIVER_LANG_MISMATCH` | 报告 `checked_lang` 与 pair 模板推导的 lang 不符 | — | 1 |
| `E_DELIVER_LOCK_READ` | draft-lock 读不了 | — | 1 |
| `E_DELIVER_LOCK_PATH` | 锁内 `path` 与交付 draft 的 basename 不一致（4B-2 补件起 C06 解析 held 里的锁字节，不读磁盘锁） | — | 1 |
| `E_DELIVER_CONFIRM_MISSING` | 锁引用了 `confirmation.source`，但没传 `--confirm` | — | 1 |
| `E_DELIVER_CONFIRM_NAME` | 锁内 `source` 与交付 confirm 的文件名不一致 | — | 1 |
| `E_DELIVER_CONFIRM_UNUSED` | 传了 `--confirm` 但没传 `--draft-lock` | — | 1 |
| `E_DELIVER_DUPLICATE_NAME` | 交付件文件名折叠后重名（含大小写／尾随点） | — | 2 |
| `E_DELIVER_SUMS` | 写交付件／`os.rename` 失败，或 SHA256SUMS 落位复算不符 | — | 2 |
| `E_DELIVER_MANUAL_NATURAL` | **别名**：提示串里出现；实际拒收码是 `E_DELIVER_NATURAL_SOURCE`（`--natural` 手工值） | — | 1 |
| `E_DELIVER_REPORT_SELFCONTRADICTORY` | 报告 `ok=true` 但判词自相矛盾（`fails`／`checks_failed`／`status=fail`／计数不齐） | — | 2 |
| `E_DELIVER_VERDICT_MISMATCH` | 同进程重跑 gate 的判词 digest 与提交报告不等；或参数绑定不符 | `slack_max`／`canvas` | 2 |
| `E_DELIVER_RECHECK_FAILED` | 重跑产不出可解析 gate/2 报告（Edge／输入／写报告失败）；后缀 `<原码>` | — | 2 |
| `E_DELIVER_VERDICT_ALTERED` | `report --verify` 复算交付位 `gate-report.json` 的 `verdict_digest` 与 `delivery.json` 不符 | — | 2 |
| `E_DELIVER_RECHECK_REPORT_INVALID` | 重跑 gate 写出的报告顶层不是对象（区分「没给对象」与「给了红」） | — | 2 |
| `E_DELIVER_REPORT_UNKNOWN_FIELDS` | 报告顶层出现 gate/2 白名单（47 键）之外的键，一律拒收；判词两层：真夹带 `detail=keys`，未知键全在惰性集（`notes`／`fails_view`／`next`）而名单未收录 `detail=inert_lag`（名单滞后，按工单扩名单）；扩惰性名单不升 schema，判据／判定字段变更才升 gate/3 | `keys`／`inert_lag` | 2 |
| `E_DELIVER_INTERNAL` | deliver 外层兜底：未预期异常转结构化 JSON；`KeyboardInterrupt` 显式重抛、不吞 Ctrl-C | — | 2 |

4C-4 起本限制覆盖 gate 的 html／png／pair 与 `report --verify` 主链（delivery.json／逐件／gate-report／SHA256SUMS）；gate 可选附件与 draft-lock／draft 二次读另记 4C-5。

> 219 告警：`--no-recheck` 交付件在 `report --verify` 时 rc=0，但输出 `warnings:["W_DELIVER_RECHECK_SKIPPED"]`；`edge_version` 漂移不入 digest，重跑一致时只打 `W_DELIVER_EDGE_VERSION_DRIFT` 告警、不阻断。

### trace 落点（221 刀1）

| 码 | 触发 | `detail` 取值 | 退出码 |
|---|---|---|---:|
| `E_TRACE_IN_PACKAGE` | `--trace` 落点在包目录内，或与包内件是**同一 inode**（包外硬链接别名） | `path`／`hardlink` | 2 |

- **硬链接判定**：路径前缀之外再按 `(st_dev, st_ino)` 比对包内文件集；件数以 `MANIFEST.sha256` 的条目数为准（0.9.2 为 148 条）；目标不存在（stat 失败）回退路径前缀结论。
- **纵深**：trace 先写同目录 `.tmp` 再 `os.replace`——即使别名判定被绕过，替换目录项也不污染包内原 inode。

### 221 三条家规

1. **占位别顶真因**：`E_GATE_EARLY_EXIT` 只是「闸没跑完」的占位标记。解析层明拒（如 `detail=self_closing`）后必须把半成品归一为空集合，gate 跑完写真报告（rc=1）；否则后续 `len(None)` 崩成 Traceback，真因被占位盖掉。
2. **catch 面家规**：凡调 `gate`／`render`／`probe`（及经它们的 `_edge`／`_ps_exe`）的 catch 面，必须含 `SystemExit`——`SystemExit` 是 `BaseException`，`except Exception` 接不住。
3. **未知键硬拒**：gate/2 报告顶层白名单 47 键（46 代码可产＋legacy `link_geometry_source`）；惰性集三键 `notes`／`fails_view`／`next` 允许出现、判定链不读；`canvas`／`lang`／`recheck`／`slack`／`note` 等不在名单，交付一律 `E_DELIVER_REPORT_UNKNOWN_FIELDS`（`detail=keys` 真夹带；全在惰性集而名单未收录 `detail=inert_lag`）。

### 222 家规：可预测名不许直接 `open("w")`

- 写穿根因＝**可预测路径名＋截断 open**：目标若是指向包内件的硬链接，`open("w")` 会直接截断包内原文件。临时件一律 `tempfile.mkstemp` 随机独占名＋`os.replace`；固定名写点（`.write_test`／`.owner`／report `--out`／回滚 `_restore`）写前必须 `_same_entity_in_package()` 守卫，命中 `E_WRITE_HARDLINK detail=<role>`（`report_out`／`staging_owner`／`rollback`）或 `E_WORKDIR_PROBE_UNSAFE` fail closed。
- 同实体判定单一实现 `_same_entity_in_package(path)`：按 `(st_dev, st_ino)` 扫包内文件集；件数以 `MANIFEST.sha256` 的条目数为准（0.9.2 为 148 条）；路径不存在／stat 失败不算命中（不存在的路径不可能是硬链接）。
- **（222 时口径，已被 229 替代）** `.write_test` 当时语义：先同实体判定（命中**不 unlink**），否则存在即 remove、`O_EXCL` 独占创建 2 字节（0600）；EEXIST 竞态同判 `E_WORKDIR_PROBE_UNSAFE`。229 起改为 `mkstemp` 随机名、写完即删（best-effort）、不再 remove 旧固定名；旧固定名仅作只读同实体守卫。
- trace 临时件运行期被换成包内件硬链接：`_trace_dump` 返回 2，main 的 finally 把成功 rc 升为 2，报 `E_TRACE_IN_PACKAGE detail=hardlink_tmp`。

### `build`／CLI／素材

| 码 | 触发 | `detail` 取值 | 退出码 |
|---|---|---|---:|
| `E_BUILD_EARLY_EXIT` | build 在 precheck／probe／render／gate 早退；失败对象同时写 `.build.json` 与 gate 占位 | `stage=precheck｜probe｜render｜gate` | 2（precheck）或该步 rc |
| `E_CLI_ARITY` | 位置参数个数不对 | 模式＋需要数＋实给数 | 2 |
| `E_CLI_INT` | 整数旗标非整数（`--slack-max`／`--width`／`--natural`） | 旗标名＋实值 | 2 |
| `E_DRAFT_HTML_UNREADABLE` | `draft-check` 读不了 HTML | — | 2 |
| `E_DRAFT_MISMATCH` | `draft-check` 文字稿缺字（由 `E_PAIR_MISMATCH` 改名） | `draft_missing` 等 | 1 |
| `E_MATERIAL_SOURCE_UNREADABLE` | 素材文件读不了 | — | 2 |
| `E_MATERIAL_SOURCE_ENCODING` | 素材不是 UTF-8 | — | 2 |
| `E_MATERIAL_SOURCE_EMPTY` | 素材内容字 0 个 | — | 2 |
| `E_MATERIAL_SOURCE_CHANGED` | 素材在处理期间被改写 | — | 2 |
| `E_MATERIAL_WRITE` | `material-plan` 写计划失败 | — | 2 |
| `E_MATERIAL_NEEDS_REVIEW` | `--approve` 时计划仍有 `needs_review=true` 的行且未给 `--reviewed`；报待复核行号，不写摘录 | —（行号在 error 文本） | 2 |
| `E_MATERIAL_REVIEWED_REQUIRES_APPROVE` | 只给 `--reviewed` 未给 `--approve` | — | 2 |
| `E_MATERIAL_PATH_ALIAS` | `--out`／`--excerpt` 指向素材本身或两者同址；segments 草案与素材／计划同址、目录像交付位、文件名不合规则 | `segments_draft_alias`｜`segments_draft_in_delivery`｜`<草案文件名规则>` | 2 |
| `E_MATERIAL_APPROVAL_REQUIRED` | 写摘录未显式 `--approve` | — | 2 |
| `E_MATERIAL_EXCERPT_REQUIRED` | `--approve` 未同时给 `--excerpt` | — | 2 |
| `E_MATERIAL_EXCERPT_EMPTY` | 批准后 content 行为 0（摘录 0 字节）；`E_MATERIAL_SOURCE_CHANGED` 优先 | — | 2 |
| `E_MATERIAL_PLAN_DRIFT` | `--approve` 沿用旧计划，但行数／行文本／role 与当前素材对不上 | — | 2 |
| `E_MATERIAL_PLAN_SCHEMA` | 计划／预切草案结构坏（JSON／schema／source／lines／features／segments 等） | `features_structure`｜`unsupported_feature:<v>`｜`segments_undeclared`｜`segments_*`（含 `segments_draft_preview`）｜`segments_report_structure`｜`needs_review_structure`｜`review_reason_structure` | 2（material-plan／segments；gate／build 带 `--material-plan` 时 rc=2 早退） |
| `E_MATERIAL_LINES_RANGE` | `--lines` 区间不合法：空值／语法／起止倒置／越界；不写任何件 | `syntax`｜`order`｜`range`｜`empty` | 2 |
| `E_SRC_FROM_SOURCE_UNREADABLE` | `src-from` 源文本读不了 | — | 2 |
| `E_SRC_FROM_SOURCE_ENCODING` | 源文本不是 UTF-8 | — | 2 |
| `E_SRC_FROM_SOURCE_EMPTY` | 源文本内容字 0 个 | — | 2 |
| `E_SRC_FROM_LINES_RANGE` | `--lines` 必填／不合法（空值／语法／起止倒置／越界）；不写任何件 | `syntax`｜`order`｜`range`｜`empty` | 2 |
| `E_SRC_FROM_QUOTE_FOR_MISSING` | 未给 `--quote-for` 或空值 | — | 2 |
| `E_SRC_FROM_QUOTE_FOR_BAD` | `--quote-for` 含空白／引号／`<`／`>`／`=`／控制字符 | — | 2 |
| `E_SRC_FROM_QUOTE_FOR_UNKNOWN` | `--fig` 校验时节点名不在 `data-node` 集合（报实测数与最多 10 个可用名） | — | 2 |
| `E_SRC_FROM_FIG_UNREADABLE` | `--fig` 目标 HTML 读不了 | — | 2 |
| `E_SRC_FROM_FIG_PARSE` | `--fig` 目标 HTML 非 UTF-8／解析抛错 | — | 2 |
| `E_SRC_FROM_WRITE` | `--out`／`--material-out` 目录不存在或写盘失败；包内拒写 | — | 2 |
| `E_SRC_FROM_PATH_ALIAS` | `--out`／`--material-out` 指向源本身或两者同址 | — | 2 |
| `E_SAME_COL_REPORT_UNREADABLE` | 报告读不到／非 UTF-8 | — | 2 |
| `E_SAME_COL_REPORT_INVALID` | 非 JSON／顶层非对象／`same_col` 不是数组 | — | 2 |
| `E_SAME_COL_COL_INVALID` | `--col` 非 1 起正整数 | — | 2 |
| `E_SAME_COL_KIND_INVALID` | `--kind` 不在 parallel／handoff | — | 2 |
| `E_SAME_COL_WRITE` | `--out` 包内拒写／目录不存在／写失败／指向报告本身 | — | 2 |
| `E_RENDER_FAILED` | `render` 读 HTML 失败（2026-11-27 起结构化，不裸 Traceback） | `html_read`／`html_encoding` | 2 |

### workdir 与包内写入守卫（222／229）

| 码 | 触发 | `detail` 取值 | 退出码 |
|---|---|---|---:|
| `E_WORKDIR_PROBE_UNSAFE` | workdir 归一后落在包目录内（junction／符号链接别名）；探针文件与包内件同实体；探针文件建不了 | 中文 detail（workdir 落点／探针同实体／探针建不了） | 2 |
| `E_WRITE_IN_PACKAGE` | 输出落点归一后在包目录内（junction／符号链接别名），拒写 | `report`／`link_html`／`link_report`／`render_png`／`render_pair`／`render_report`／`material`／`deliver_to`／`report_out` | 2 |

> 修法：换 `--workdir`／`PAPERFLOW_WORKDIR`，或把输出落点改到包外；不要对着报错硬写包内。

**包面复数怎么数（别自写判据）**：`cold-start` 现成就报 `files`／`total_bytes`／`pyc`／`mimosa` 四项，直接读它；`doctor` 的 `manifest.extra_files` 补包内文件全集。**自写脚本必须按路径匹配 `.mimosa`**——钩子落在隐藏目录 `.mimosa\` 里，文件名是 `sess_*.json`／`<sha>.source`，**名字里一个 "mimosa" 都没有**，按文件名匹配必然漏报（实测有人连报三次「mimosa 0」假绿，件数已从 91 涨到 121、字节涨到 3,258,851）。

### png-meta（S13 只读体检）

| 码 | 触发 | 退出码 |
|---|---|---:|
| `E_PNG_META_READ` | PNG 文件读不了（IO 层异常；错误串带 OSError 原文） | 2 |
| `E_PNG_META_BAD_SIGNATURE` | 前 8 字节不是 PNG 签名 `89 50 4E 47 0D 0A 1A 0A` | 2 |
| `E_PNG_META_TRUNCATED` | 块头不足 8 字节，或块体不足「声明长度＋4 字节 CRC」 | 2 |
| `E_PNG_META_BAD_CRC` | 块 CRC 实算与存储不符（错误串带块名／seq／存算值） | 2 |
| `E_PNG_META_BAD_TEXT` | 文本块违例：keyword 长度不在 1–79 字节／缺 `\0` 分隔或终止／缺 comp_flag／comp_method 字节／`comp_flag` 不在 {0,1}／`comp_method`≠0／zlib 解压失败／iTXt 文本不是合法 UTF-8 | 2 |

- 五个码全部出自 `png_meta_main`，rc 一律 2；`--report` 写失败也 rc=2（错误串「report 不可写」或「report 父目录不存在」，非 `E_PNG_META_*`）。
- `verdict` 三态：`clean`（无文本块、无 eXIf、无 private 块）／`stamped`（有文本块或 eXIf）／`suspicious`（出现 private 未登记块：块 type 4 字节且第 2 字母小写，优先于 stamped）。公开未登记块只进 `unknown_public`，信息级、不变红；文本解码后含 C1 控制区（0x80–0x9F）只打 `suspicious_encoding` 告警。
- Pillow 缺失不影响 rc（`exif.skipped=pillow_missing`）；eXIf 块按 TIFF 头直接解析，不加 JPEG 的 `Exif\0\0` 前缀。

### 机械扫描的伪码（不是错误码）

`grep E_[A-Z_]+` 会把这些变量名子串误收，**不要当码用**：`E_ATTRIBUTE_READONLY` ← `FILE_ATTRIBUTE_READONLY`；`E_CANVAS` ← `TEMPLATE_CANVAS`；`E_FLAGS` ← `VALUE_FLAGS`；`E_GROUP_GAP` ← `LINE_GROUP_GAP`；`E_RE` ← `_BODY_RULE_RE` 之类。

### DOM 稳定性（2026-11-27 时序审查 T2）

- **gate 的 DOM 稳定性不容忍动态页**（2026-11-27 时序审查 T2 实测，复验 20 次红 9）：`_visible_dom_snapshot` 对同一份 HTML 连跑两次，两次可见文本 SHA256 必须一致；页面只要有会变的可见文字（`setInterval` 改字、CSS 动画、`rAF`），两次必然可能落在不同毫秒 → `E_DOM_UNSTABLE` 拒交付。**静态页零触发**（62 次并发全绿）。修法是把动态内容移除或冻结，不是放宽阈值——取众数会让动态页 78% 蒙混过关，交出去的是某一瞬间的快照。

## doctor 检查项与码表

| 检查项 `name` | 查什么 | 失败时的 `code` |
|---|---|---|
| `python` | Python ≥ 3.10 | `doctor:python` |
| `pillow` | Pillow 能否 import | `doctor:pillow` |
| `powershell` | 找得到 PowerShell（Edge 的中转层） | `doctor:ps` |
| `edge_exe` | 找得到 Edge 可执行文件（存在且是 PE 可执行；2026-11-27 起假文件不再单项假绿） | `E_EDGE_NOT_FOUND`（不存在／不是 PE） |
| `workdir` | 工作目录能解析、可写 | `doctor:workdir` |
| `edge_host_pipe` | 无头 Edge 的 `--dump-dom` 通道可达 | `E_EDGE_HOST_PIPE`（Edge 在、通道哑）；Edge 未就绪时 `E_EDGE_NOT_FOUND` |
| `edge_render` | 最小渲染出 320×120 非空 PNG、有墨 | `E_EDGE_SCREENSHOT`（dump-dom 通、截图失败）；缺 Pillow 时 `doctor:pillow`；Edge 未就绪时 `E_EDGE_NOT_FOUND` |
| `fonts` | Noto Serif SC Regular＋SemiBold（600）都在 | `E_FONT_MISSING` |
| `output` | 产物落点（随 workdir）可写 | `doctor:output` |
| `version` | `SKILL.md` frontmatter 的 version 形如 `x.y.z` 或 `x.y.z-dev.n` | `doctor:version` |
| `manifest` | `MANIFEST.sha256` 与包内文件一致 | `E_PAIR_MISMATCH detail=manifest` |

- 失败项进顶层 `fails`（去重后的码）；`next` 按 `fail code` 分流——环境缺项才问“要不要装”，清单不符只提示重生成、不叫你装依赖。
- 缺 Pillow 时 `edge_render` 会跟着不过，但判词是“缺 Pillow，无法核尺寸与墨点”，**不记成 `E_EDGE_NOT_FOUND`**（环境缺件不冒充 Edge 故障）。
- `MANIFEST.sha256` 必须与包内文件一致。冻结包 fail closed；开发位只有显式 `--allow-dev-manifest`＋`-dev.`＋hash／size 内容漂移才降 warning，空清单／缺记录／多文件／条数不符／坏行／重复／路径越界仍 fail。

### Edge 三态分码（2026-11-27 T3·139 I17）

- `E_EDGE_NOT_FOUND`＝**找不到 Edge 本体**（路径不存在／不是 PE 可执行）。
- `E_EDGE_HOST_PIPE`＝Edge 在，但无头 `--dump-dom` 通道拿不到探针值：probe／gate 量不到可见文字与自然高，**不是渲染失败**，先查 Edge 能否正常启动、企业策略／安全软件是否拦截，再试 `--edge <其它 Chromium/headless-shell>`。
- `E_EDGE_SCREENSHOT`＝dump-dom 通了、截图出不了可用 PNG：render／build 出不了图，先手跑 `msedge --headless=new --screenshot=test.png data:text/html,hi` 复现，再换 `--edge`。
- 三码以前都被 `E_EDGE_NOT_FOUND` 掩盖，测试员把"通道哑"误当"没装 Edge"白跑多轮；现在 `detail`／`next` 直接写"缺什么、为什么、做什么、不做会怎样"，可原样转述给用户。
