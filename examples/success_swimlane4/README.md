# success_swimlane4 · 四列泳道成功样例

四个阶段、四条泳道的协作流程示例。模板 `swimlane4-cn`，画布 2400×1700，中文正文。

![四列泳道成品](fig.png)

## 实测读数

以下来自同目录 `gate-report.json`：

| 读数 | 值 |
|---|---|
| gate | 49 项通过，0 项失败 |
| 自然高 / 余量 | 1631 / 69 |
| 三次自然高 | 1631 / 1631 / 1631 |
| 源稿内容字 | 545 |
| HTML 可见文字 | 578 |
| 源稿对拍 | `missing=[]` |
| 术语 | 5 条已检查 |
| 冻稿 | `checked=true` |

## 文件

- `fig.html`、`fig.png`、`pair.json`：源 HTML、成品与同批信息；
- `gate-report.json`：49 项检查与源稿对拍结果；
- `文字稿.md`、`terms.json`：源稿与术语；
- `draft-lock.json`、`确认来源.json`：演示冻稿与确认来源。

泳道改版面后必须重新执行 `link --apply`、probe、render --pair 与 gate；不能只重跑 gate。

## 怎么复跑

**样例目录只读，产物全部落临时目录**——不要把 `--pair`／`--report`／`--out` 指回 `examples\`，否则样例件会被你机器上的结果重写，上面的读数与索引当场作废。

在**包根目录**执行（`$tmp` 为包外临时目录，命令可整段复制）：

```powershell
$tmp = Join-Path $env:TEMP ('ybpf-examples-' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Force $tmp | Out-Null

# 0) 布线证明（只读；--apply 写包内会被 E_WRITE_IN_PACKAGE 拒，样例只看报告）
py -B paperflow.py link examples/success_swimlane4/fig.html --report="$tmp/link.json" --redact

# 1) 量高（先把 HTML 复制到临时目录，后续 render／gate 的 pair 才能扁平）
Copy-Item examples/success_swimlane4/fig.html "$tmp/fig.html"
py -B paperflow.py probe "$tmp/fig.html" --canvas=2400x1700

# 2) 渲图＋指纹（PNG 与 pair 都落临时）
py -B paperflow.py render "$tmp/fig.html" "$tmp/fig.png" --canvas=2400x1700 --template=swimlane4-cn --pair="$tmp/pair.json"

# 3) 冻稿（锁要求「确认来源与锁同目录」，先把样例的确认来源只读复制过去）
Copy-Item examples/success_swimlane4/确认来源.json "$tmp/确认来源.json"
py -B paperflow.py draft-lock examples/success_swimlane4/文字稿.md --out="$tmp/draft-lock.json" --by="样例客户（演示）" --confirm="$tmp/确认来源.json"

# 4) 过闸（报告落临时；--redact 把路径脱敏成 <workdir>／<path>）
py -B paperflow.py gate "$tmp/fig.png" "$tmp/fig.html" --lang=cn --canvas=2400x1700 --slack-max=100 --pair="$tmp/pair.json" --draft=examples/success_swimlane4/文字稿.md --draft-lock="$tmp/draft-lock.json" --terms=examples/success_swimlane4/terms.json --report="$tmp/gate-report.json" --redact
```

各步期望退出码 0；gate 报告读数以本目录 `gate-report.json` 为准。一例到底的补充读法见 [端到端示例](../端到端示例.md)。

## 指纹

逐件 SHA256 与字节统一查 [`examples/README.md`](../README.md) 和包根 `MANIFEST.sha256`，本页不再维护一份容易过期的手写指纹表。
