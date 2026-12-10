# success_main · 六站主线成功样例

minicharts 六站流程的主线型示例。模板 `mainline-cn`，画布 2400×1700，中文正文。

![主线型成品](fig.png)

## 实测读数

以下来自同目录 `gate-report.json`：

| 读数 | 值 |
|---|---|
| gate | 44 项通过，0 项失败 |
| 自然高 / 余量 | 1682 / 18 |
| 三次自然高 | 1682 / 1682 / 1682 |
| 源稿内容字 | 555 |
| HTML 可见文字 | 575 |
| 源稿对拍 | `missing=[]` |
| 术语 | 5 条已检查 |
| 冻稿 | `checked=true` |

Edge 与字体栈变化可能改变渲染字节；复跑以当前 PNG、pair 与报告同批为准。

## 文件

- `fig.html`：可编辑单文件 HTML；
- `fig.png`：真实渲染成品；
- `pair.json`：同批画布、自然高与 PNG 指纹；
- `gate-report.json`：44 项检查与源稿对拍结果；
- `文字稿.md`、`terms.json`：源稿与五条术语；
- `draft-lock.json`、`确认来源.json`：演示冻稿与确认来源。

## 怎么复跑

**样例目录只读，产物全部落临时目录**——不要把 `--pair`／`--report`／`--out` 指回 `examples\`，否则样例件会被你机器上的结果重写，上面的读数与索引当场作废。

在**包根目录**执行（`$tmp` 为包外临时目录，命令可整段复制）：

```powershell
$tmp = Join-Path $env:TEMP ('ybpf-examples-' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Force $tmp | Out-Null

# 1) 术语预检（只读文字稿；报告落临时并脱敏）
py -B paperflow.py terms-check examples/success_main/文字稿.md --terms=examples/success_main/terms.json --report="$tmp/terms-check.json" --redact

# 2) 冻稿（锁写临时；确认来源须与锁同目录，先只读复制一份）
Copy-Item examples/success_main/确认来源.json "$tmp/确认来源.json"
py -B paperflow.py draft-lock examples/success_main/文字稿.md --out="$tmp/draft-lock.json" --by="样例客户（演示）" --confirm="$tmp/确认来源.json"

# 3) 渲图＋指纹（先把 HTML 复制到 $tmp，保证 HTML／PNG／pair 同盘同目录；PNG 与 pair 都落临时）
Copy-Item examples/success_main/fig.html "$tmp/fig.html"
py -B paperflow.py render "$tmp/fig.html" "$tmp/fig.png" --canvas=2400x1700 --template=mainline-cn --pair="$tmp/fig.png.pair.json"

# 4) 过闸（报告落临时；--redact 把路径脱敏成 <workdir>／<path>）
py -B paperflow.py gate "$tmp/fig.png" "$tmp/fig.html" --lang=cn --canvas=2400x1700 --slack-max=100 --pair="$tmp/fig.png.pair.json" --draft=examples/success_main/文字稿.md --draft-lock="$tmp/draft-lock.json" --terms=examples/success_main/terms.json --report="$tmp/gate-report.json" --redact
```

各步期望退出码 0；gate 报告读数以本目录 `gate-report.json` 为准。一例到底的补充读法见 [端到端示例](../端到端示例.md)。

## 指纹

逐件 SHA256 与字节统一查 [`examples/README.md`](../README.md) 和包根 `MANIFEST.sha256`，本页不再维护一份容易过期的手写指纹表。
