# 失败样例 README · 胶囊行超宽（E_PILL_WRAP）

## 为什么坏

`fig.html` 的页脚胶囊行五颗合计 **2260px**，超出内容宽 **2160px** 100px——0.4.3 起胶囊行改 D 布局后每颗都能保持单行，但**整行横向溢出**，"要点收口扫一眼记住"的节奏就没了（行宽判据就是为这种"不折行但溢出"的新形态加的）。

`gate` 会拦下它：exit 1，`fails` 是 **`E_PILL_WRAP detail=row_width：胶囊行宽超限（不是文字折行；入口 token「有胶囊折行」仅兼容检索）：DOM 行宽 2260px 超出内容宽 2160px（容差 2px）；逐颗（序号｜首6字｜宽）：#1「回归占位内容」644px／…`**——入口码是 `E_PILL_WRAP`，判词里带固定 token **"有胶囊折行"**。`expected-error.json` 记的是这条坏件的**入口身份证**；`gate-report.json` 的 `fails` 原文才是闸的判词——两套口径都写在这里，别混。

> **本目录 `gate-report.json` 自 0.9.1 起随包版本重生**（不再是 0.5 历史档案）：`fails` 主判词按现行 DOM 量法写 2260px，像素红带 2259px 仅人眼提示；`package_version` 随封版升，0.9.2 封版后为 0.9.2。

## 怎么改好

把五颗文案的合计宽度收进 **2160px**（精简文案或收 gap）。本件五颗是 1 颗 27 字＋4 颗 16 字；精简到合计 ≤2160px 即过。**别靠缩字号**——闸里没有字号下限这条判据，拦不住你缩；这是产线的排版纪律（见 SKILL「画布纪律」：先收间距，别先动字号），缩了字号过闸，缩略图里也糊。

## 怎么复跑

**样例目录只读，产物全部落临时目录。** 在**包根目录**执行（`<临时>` 换成包外的任意可写目录；下面用带随机后缀的 `%TEMP%\ybpf-examples-<8位>`，避免并发撞同一目录）：

```powershell
$tmp = Join-Path $env:TEMP ('ybpf-examples-' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Force $tmp | Out-Null

# 渲图＋指纹（PNG 与 pair 落临时）
Copy-Item examples/fail_pillwrap/fig.html "$tmp/fig.html"
py -B paperflow.py render "$tmp/fig.html" "$tmp/fail.png" --canvas=2400x2160 --template=overview-cn --pair="$tmp/fail.png.pair.json"

# 过闸（报告落临时；这是坏件，期望退出码 1）
py -B paperflow.py gate "$tmp/fail.png" "$tmp/fig.html" --lang=cn --canvas=2400x2160 --slack-max=500 --pair="$tmp/fail.png.pair.json" --report="$tmp/fail-gate-report.json" --redact
```

**期望**（0.9.2 封版随包报告读数；HTML／PNG／pair 须同盘同目录，否则 `E_PAIR_MISMATCH detail=pair_cross_drive`）：

| 步 | 退出码 | 关键读数 |
|---|---|---|
| `render` | 0 | `png_dims=[2400,2160]`、`natural_height=2102` |
| `gate` | **1** | `ok=false`、`fails` 含"有胶囊折行"（`E_PILL_WRAP detail=row_width：…DOM 行宽 2260px 超出内容宽 2160px（容差 2px）`）、`natural_height=2102`、`natural_source=probe`、`pill.lines=[1,1,1,1,1]` |

- `--canvas=2400x2160`／`--template=overview-cn`：这件用**整机型**画布，不是主线的 2400×1700；`--slack-max=500` 是为了不让余量抢戏（余量 58px，本来也合格），坏点只留胶囊行宽一处；
- 五颗都是单行（`lines` 全 1），这件坏在**行宽**、不在折行——token 仍叫"有胶囊折行"，是这个闸最初的坏法，后来扩到行宽没改名；
- 这件**不带** `--draft`：它是坏件演示，文字稿与画布对拍不适用；
- 跑完 `examples\fail_pillwrap\` 下 4 个数据件指纹应一字不变。

## expected-error.json 怎么读

| 字段 | 读法 |
|---|---|
| `entry_code` | 坏件身份证（E_PILL_WRAP） |
| `gate_expect_token` | gate fails 里必须出现的原文 token（"有胶囊折行"） |
| `gate_exit` | gate 应退出 1 |