# 第一张图 10 分钟 walkthrough

> 照抄可跑通，命令以本包 README／实际 CLI 为准。

**目录**：[① 准备与冷启动](#p1)｜[② 素材计划与文字稿](#p2)｜[③ 骨架与预检](#p3)｜[④ 连线与渲染](#p4)｜[⑤ 过闸与交付](#p5)

## <a id="p1"></a>① 准备与冷启动

**三个前提先记住**：① HTML／PNG／pair **同目录**（pair 内路径字段保持裸文件名，跨目录放中间件 deliver 末步会拒收）；② 产物写**包外** workdir（Temp 即可，别把包当工作区）；③ 一律 `py -B`（`python` 可能落到商店占位别名）。

```powershell
# Windows 先确认解释器（python 落到 WindowsApps 别名就改用 py）
py -0p

# 冷启动一页＋完整体检（doctor 在包根执行：含 paperflow.py 的目录）
py -B paperflow.py cold-start
py -B paperflow.py doctor --json
```

doctor rc=0（11 项全 True）才开工；缺件按包内文档停下记录，不装依赖。开发工作期 manifest 项可能 stale（rc=1、10/11，报 `E_PAIR_MISMATCH detail=manifest`）——封版包应 rc=0；工作期开工以 doctor 其余 10 项全 True 为准。

## <a id="p2"></a>② 素材计划与文字稿

**纯主线（最短路径）**：用户文字稿就是 `--draft`，直接进③。**素材混指令**（文字稿里混着“红笔圈这里／页脚写那句”这类制作指令）才多一步 material-plan：

```powershell
# 混排素材：先出计划（approved=false），人看 plan.json 逐行确认 content／action
py -B paperflow.py material-plan 素材.md --out plan.json
# 人看后显式批准才写摘录（content 行逐行原文；stderr 的待复核行必须人看）
py -B paperflow.py material-plan 素材.md --out plan.json --approve --excerpt 摘录.md
```

快速预检（可选）：`py -B paperflow.py draft-check 文字稿.md fig.html`——不启 Edge，最终判据仍是 gate 的可见 DOM。

## <a id="p3"></a>③ 骨架与预检

```powershell
$work = Join-Path $env:TEMP 'ybpf-walk'
New-Item -ItemType Directory -Force $work | Out-Null
Copy-Item templates\mainline-cn.html "$work\first.html"
# 填空：全文搜 TODO 逐处替换；中文卡内手工 <br>（宽度上限见 components.md §11）
```

量高（三次采样取最大；给画布可同时回 slack）：

```powershell
py -B paperflow.py probe "$work\first.html" --canvas=2400x1700
```

## <a id="p4"></a>④ 连线与渲染

**泳道型多一步**（改版面后必须重跑）：

```powershell
py -B paperflow.py link "$work\swim.html" --apply
```

渲染＋指纹（--canvas 必填；pair 落 PNG 同目录）：

```powershell
py -B paperflow.py render "$work\first.html" "$work\first.png" --canvas=2400x1700 --template=mainline-cn --pair
```

## <a id="p5"></a>⑤ 过闸与交付

```powershell
# 绿了才谈交付；红件修复顺序：改 HTML → probe → render --pair → gate → deliver
py -B paperflow.py gate "$work\first.png" "$work\first.html" --lang=cn --canvas=2400x1700 --pair="$work\first.png.pair.json" --report="$work\gate.json" --redact

gate 报告默认带 workdir 等绝对路径，deliver 会以 E_DELIVER_GATE_REPORT_UNREDACTED 拒收；一律带 --redact 出报告。

# 交付（--to 目录先建；绿件报告 next 前有一行 # 注释：在产物目录执行）
mkdir "$work\out"
py -B paperflow.py deliver "$work\first.html" "$work\first.png" "$work\gate.json" --to "$work\out" --name first
```

红件：读报告 `fails`／`fails_view`（`advice`／`pitfalls` 两栏是修法指针），按「红件修复顺序」小节走；细节见 `references/gate-codes.md`。混排稿过闸要带同一份计划：`--draft 摘录.md --material-plan plan.json`。
