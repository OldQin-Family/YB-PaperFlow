# 常见问题（FAQ）

> 人机共读。命令一律 `py -B paperflow.py <子命令>`，在包根执行。错误码总表见 `references/pitfalls.md`。

## 装不上 / 跑不起来

**Q1 `py` 不存在，或 python 一跑就 exit 49 没输出？**
`py` 与 `python` 是两个入口。若 `py` 不存在，直接使用已安装 `python.exe` 的真实路径；若 `python` 跳到 WindowsApps 占位别名或 exit 49，且有 Python launcher，可用 `py -0p` 找真解释器。之后统一用实际解释器并保留 `-B`。

还有一种多版本陷阱：`py -c ...` 与 `py paperflow.py` 可能因脚本 shebang 选到不同 Python。以 doctor 的 `python` 与 `pillow` 读数为准；需要时明确指定已装好 Pillow 的版本，例如 `py -3.10 -B paperflow.py doctor --json`。

**Q2 doctor 报 workdir 不安全（`E_WORKDIR_PROBE_UNSAFE`）？**
doctor 的 `--workdir` 必须在**包外可写目录**；包内任何路径都会被拒，这道闸是防污染包面的。给包外临时目录即可：PowerShell 用 `$env:TEMP\pf`，cmd 用 `%TEMP%\pf`。

**Q3 缺 Noto Serif SC 会怎样？**
doctor 验 Regular 与 SemiBold 600 两档；缺字 **fail closed**，不会静默落宋体。按提示补字体后重跑。

**Q4 缺 Pillow 或 Edge，能不能自动装？**
不能。doctor 不联网、不自动装。它会明确报「需要 X，当前缺 Y」；你确认后自行安装，再重跑 doctor。

**Q5 Edge 装了但渲不出来？**
无头通道统一走 `_run_edge`（PowerShell 中转），不要绕过直调。先 `doctor --json` 看 Edge 路径与版本，再看 `render` 的 stderr。

若报 `pair_cross_drive`，是 HTML 与 PNG／pair 不在同一盘。把 HTML 复制到输出 workdir 后再 render，不要强行跨盘写 pair。若报 `png_decode`，先看 doctor 的 Pillow 是否真属于当前运行解释器。

## 出图

**Q6 画布该定多高？**
`probe` 量自然高（fonts.ready 后 3 次取最大，极差 >2 报 unstable）；画布＝最大自然高向上取整；各张余量 ≤100 且极差 ≤50。同一项目所有图统一长×宽。

**Q7 余量合格，但 gate 报「单段空白 >100px」？**
余量管总量，单段管分布。先补内容（题眼／终点条／卡内各补一句），或收行距／内边距／段距；**别先缩字号**。

**Q8 胶囊折行了怎么办？**
每颗必须 1 行、行宽 ≤ 内容宽。别量边框高度（`flex:1` 等高会掩盖折行），要量内部文字行数。

**Q9 稿里的字在图上找不到（draft-check 报 missing）？**
`draft-check <draft.md> <fig.html>` 要先看到 `draft_ok` 才 render。报错按汉字／字母／数字分组并给判定（整段没上图 / 个别字分散缺失）；数字与字母同样算内容字。

**Q10 素材里混着「图上画个箭头」这种制作指令怎么办？**
`material-plan material.md --out plan.json` 只出计划、不改原文；逐行看 `role`。`needs_review=true` 的行**必须人看**，确认后 `--approve --excerpt 摘录.md --reviewed` 才写摘录。

**Q11 只想取素材里的某几行？**
`material-plan ... --lines 3,7-9`（1 起、闭区间）。区间外一律 `role=action`、不进摘录，plan 仍全量行。语法错、倒置、越界报 `E_MATERIAL_LINES_RANGE`，rc=2 且不写件。

**Q12 泳道图连线稀稀拉拉？**
`link fig.html --report r.json` 会列出 `same_col` 同列相邻、未声明的候选；`same-col r.json --col N --kind parallel|handoff --out frag.html` 出可粘贴的空开闭片段，粘进现有 `swim-links` 后 `link --apply`，再 render → gate。

## 过闸与交付

**Q13 gate 绿了，图还是有毛病？**
闸只报它看得见的。语义、字形、术语跨张、观看距离归人眼：先亲读顺序、交付段、题眼、胶囊。交付说明必须写一句「这道闸看不见什么」。

**Q14 deliver 拒收？**
只收 gate 绿且已脱敏（`--redact`）的报告。它会同进程重跑 gate 比对 `verdict_digest`，不等报 `E_DELIVER_VERDICT_MISMATCH`；单件上限 32 MiB。

**Q15 版本怎么核？**
`doctor --json` 的 11 项 ＋ `MANIFEST.sha256` 逐条复算。三个真源分工：**版本**看 `SKILL.md` frontmatter，**件数与字节**看 `MANIFEST.sha256`，**索引与命令表**看 `site.json`。别信任何文档里手写的数字。

## 边界

**Q16 能画饼图、柱状图吗？**
不能，也不该。带坐标轴或数据系列的图归 OxViz / minicharts。判据：靠文字和框线讲清楚 → 纸墨；靠刻度和比例讲清楚 → 交出去。

**Q17 这个项目的判断权在谁手上？**
产线判断（判型、复算口径、构件与措辞、过闸与否、交付技术结论）归 AI 团队；事实层（数字、名称、项目口径与对外事实结论）与发布动作归人。依据见 `site.json` 的 `governance` 与 `llms.txt` §8。

## 回归

**Q18 回归里 src_from / material_lines 为什么跳过零变化对拍？**
这两套要和上一版开发包（0.9.1）做零变化对拍；对外包无此对照包，该对拍恒跳过并打印说明，rc 仍 0。`same_col` 不依赖旧包。要跑这两条对拍，把上一版开发包与本包放在同一父目录。

## 渲染边界

**Q20 放大看字形边缘有彩色镶边？**
产线固定用 Edge 的 LCD 次像素抗锯齿渲染，放大到约 200% 以上时字形边缘可见彩色镶边。这是渲染通道的既有属性，闸不检查此项，也不影响正文正常阅读；本包示例图的彩边占比低于包内样例。

## 渲染报错

**Q21 `render` 报 `E_RENDER_FAILED detail=png_decode`，但 Edge 明明写了 N bytes，怎么办？**

先跑 `py -B paperflow.py doctor --json --workdir <包外>`，看 `python` 与 `pillow` 两项。这两项才是产线实际运行环境；`py -c` 与 `py paperflow.py` 在多版本 Windows 上可能落到不同解释器。`pillow` 为红即装 Pillow，或用显式解释器重跑（如 `py -3.10 -B`）。**`png_decode` 目前不携带异常细节（0.9.3 会补），所以别先去怀疑 PNG 损坏或盘符。**

## 来历

**Q19 它和余白自用版是什么关系？**
前身是余白给自家项目出图的自用产线；后来固定成命令与机器闸，0.9.2 第一次对外。风格与母版来自余白的纸墨稿，工程化与交付链是后来加上的。版权归 OldQin-Family，MIT 许可。
