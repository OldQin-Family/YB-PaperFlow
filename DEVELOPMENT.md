# 维护与开发

本文面向要修改 `paperflow.py`、模板、样例或回归的人。只想使用产线，请读 [使用说明](使用说明.md)。

## 源码布局

```text
paperflow.py                 命令行与全部产线判据
SKILL.md                     Agent 行为契约；版本号唯一真源在 frontmatter
components.md                构件、样式与排版口径
templates/                   六份中文填空母版与索引
examples/                    三个成功样例、一个预期失败样例、端到端示例
references/                  坑库、错误码、FAQ、首张图与可选起草模式
regression/                  30 套 *_checks.py、run.py、夹具与维护脚本
MANIFEST.sha256              逐件 Path|SHA256|Bytes
MANIFEST.files.txt           文件索引
```

对外包也包含 `regression/`。WorkBuddy 子集可以去掉维护用回归，但 `references/` 与 `examples/` 必须完整保留，避免文档与样例索引断链。

## 开发环境

依赖与使用版相同：Python 3.10+、Pillow、Microsoft Edge、Windows PowerShell（或 pwsh，Edge 无头调用宿主）、Noto Serif SC Regular 与 SemiBold 600。

先在包根执行：

```powershell
py -B paperflow.py doctor --json --workdir "$env:TEMP\ybpf-dev"
```

开发纪律：

1. 包目录不当工作区，中间件全部放包外 workdir；
2. 所有 Python 调用带 `-B`；
3. 不用 shell 正则直接改代码或 HTML，避免控制字符与编码损伤；
4. 日志与 JSON 由 Python 以 UTF-8 写入，不依赖终端重定向；
5. 改判据必须同时准备“该过的正件”和“只坏一处的坏件”。

## 回归怎么跑

### 静态主套

```powershell
py -B regression/run.py
```

主套要求正件 10/10 通过、坏件 10/10 被各自预期 token 拦下。只返回“失败”不算坏件通过，必须命中对应判词。

### 独立专项

每个专项都可单独运行，例如：

```powershell
py -B regression/cold_start_checks.py
py -B regression/material_lines_checks.py
py -B regression/src_from_checks.py
py -B regression/same_col_checks.py
py -B regression/swimlane6_checks.py
```

完整命令与每套覆盖范围见 [regression/README.md](regression/README.md)。

`link_210_checks.py` 是慢套（多次 Edge 渲染＋gate DOM 快照）；维护批跑应单列充足超时（至少 900 秒），不拿 300 秒批跑超时冒充产品失败。

### 对照包说明

`material_lines_checks.py` 与 `src_from_checks.py` 各含一条与上一版开发包（0.9.1）的零变化对拍。对外包无此对照包，该对拍恒跳过并打印说明，rc 仍为 0；需要完整对拍时，把上一版开发包与本包放在同一父目录。`same_col_checks.py` 不依赖旧包。

## 文档级改动的最小验证

只改文档、注释或许可，不重跑全部慢速回归，但必须执行：

1. Python 编译或相关纯函数检查（若触及脚本）；
2. `doctor --json`；
3. 与改动面相关的专项回归；
4. 文档中的命令对照 `paperflow.py` usage；
5. 文档指纹、字节、样例读数对实物复算；
6. Markdown 相对链接、内部代号、旧包面数字与开发机路径扫描；
7. 重新生成 MANIFEST 后再复核包面。

验证结论必须写明实际跑了哪些，不把“未跑”写成“全绿”。

## 修改判据的验证

- 每个坏件只坏一处，能明确对应一条闸。
- 改闸后至少故意做坏一件，证明它会报错；好图全过只证明“没报错”。
- 报告 schema、白名单、`verdict_digest` 与交付复核必须一起考虑。
- 不用更新旧断言来掩盖行为变化；先判断变化是否是授权目标。
- 结论区分机器检查与人眼检查，不能用 gate 绿替代视觉验收。

## 样例维护

成功样例的 pair、gate-report 与 draft-lock 是真实运行派生物，不手改版本号、指纹或检查数。

封版需要重生成时：

```powershell
py -B regression/regen_samples.py --dry
py -B regression/regen_samples.py
```

先看 dry-run，再正式重生成。复跑样例则始终只读 `examples/`，所有输出落临时目录。

样例 README 不再维护重复的手写指纹表。统一索引在 `examples/README.md` 与 MANIFEST；派生读数从报告提取。

## 版本与封版顺序

1. 修改 `SKILL.md` frontmatter 版本；
2. 同步需要版本断言的回归；
3. 真跑重生成样例派生物；
4. 更新 CHANGELOG、RELEASE 与 `site.json` 的 `version_history`；
5. 执行相应回归、文档口径与链接检查；
6. 重新生成两个 MANIFEST；
7. 包外跑 doctor，复核文件集合、字节和指纹；
8. 冻结后不再写包，后续改动另起版本或补丁。

`MANIFEST.sha256` 的条目数不含两个 MANIFEST 自身；包总件数等于清单条目数加二。不要在其他文档手写另一套包面数字。

## 对外文书纪律

- 公开文档不写内部工单号、岗位花名、未公开协作过程或攻防细节。
- 事实与数字各有唯一真源，其他文档引用。
- 命令必须可复制执行，占位符统一 `<>`。
- 英文版保持同一事实与命令，不逐字硬译术语。
- 发布动作与渠道上传由人执行，产线不自行发布。

## 维护铁律

1. **改法不改口径**：验收口径由外部《发布流程图规范》分册④定义；要改口径先改分册④，本包只改实现。
2. **改闸必须反向验证**：每个坏件只坏一处；改闸必须跑回归，没跑不算改完。
3. **改完回写两处**：先在本包改，验过再同步回本机安装位置，两边逐字节对拍。
4. **母版是壳不是成品**：填空出的图必须走 probe＋gate，不能拿空壳或未过闸的图当成品。
5. **不碰发布**：产线只出图；插图进 README、上线、发包，都需人工授权。
