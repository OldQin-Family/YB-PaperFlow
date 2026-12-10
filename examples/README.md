# examples/ 样例目录

四个样例，三正一反，都给"第一次拿到这个包的 AI 或人"当对照物。


## 目录改名对照（0.7 起）

| 0.6 及以前 | 0.7 起 |
|---|---|
| `成功_主线/` | `success_main/` |
| `成功_泳道四列/` | `success_swimlane4/` |
| `失败_胶囊折行/` | `fail_pillwrap/` |

> 只改目录名，样例内容字节一字未动；旧话术里的中文路径按上表换名即可。`CHANGELOG.md` 保留旧名作历史记录。
## success_main（怎么读、怎么复跑）

- 先读 `success_main/文字稿.md`（555 个内容字的真实说明稿），再看 `fig.html`／`fig.png`（六站主线＋胶囊收口＋题眼红框）；
- `pair.json`＝PNG↔HTML 指纹；`gate-report.json`＝现行 `/2` 机器闸报告（`schema=yb-paperflow-gate/2`、`ok=true`、`fails=[]`、`natural_source=probe`），2026-11-27 样例重生成时现跑，可直接交付；
- `terms.json`／`draft-lock.json`／`确认来源.json`＝0.4 文本层样例：5 条术语锁定、555 字冻稿记录（/2 锁带确认来源）；`confirmed_by` 与 `ref` 均为演示样例；
- 复跑四条命令见 `success_main/README.md`——terms-check／draft-lock／render／gate，产物全落临时目录，期望全绿。

## success_swimlane4（怎么读、怎么复跑）

- 先读 `success_swimlane4/文字稿.md`（545 个内容字的真实说明稿），再看 `fig.html`／`fig.png`（4 道×4 列：文档组／模板组／回归组／发布组 × 基线／落码／独立验证／收口）；
- 三条跨道连接均由 `link` 声明式布线（文档→回归、模板→回归、回归→发布），没有手工绝对坐标；`pair.json`＝PNG↔HTML 指纹（`template=swimlane4-cn`、`canvas={2400,1700}`）；
- `gate-report.json`＝现行 `/2` 报告（`schema=yb-paperflow-gate/2`、`ok=true`、`fails=[]`、`natural_source=probe`、49 项检查全过），2026-12-03 样例生成时现跑；
- `terms.json`／`draft-lock.json`／`确认来源.json`＝5 条术语锁定、545 字冻稿记录（`/2` 锁带确认来源）；`confirmed_by` 与 `ref` 均为演示样例；
- 复跑五条命令见 `success_swimlane4/README.md`——link／probe／render／draft-lock／gate，产物全落临时目录，期望全绿。

## success_swimlane6（怎么读、怎么复跑）

- 先读 `success_swimlane6/文字稿.md`（340 个内容字的真实说明稿，稿 ⊆ 图），再看 `fig.html`／`fig.png`（4 道×6 列：值班工程师／后端开发／测试工程师／值班负责人 × 告警／定级／止血／修复／验证／复盘；22 卡 2 空格；格内 `—`＝该角色在该阶段无动作，有意留空，不是漏格）；
- 两条同列向下 handoff 由 `link` 声明式布线（`dev-rollback`→`ic-approve`、`onc-watch`→`ic-signoff`）；`pair.json`＝PNG↔HTML 指纹（`template=swimlane-cn`、`canvas={2400,1700}`）；
- `gate-report.json`＝现行 `/2` 报告（`schema=yb-paperflow-gate/2`、`ok=true`、`fails=[]`、`natural_source=probe`、48 项检查全过），生成时现跑；
- `terms.json`／`draft-lock.json`／`确认来源.json`＝5 条术语锁定、340 字冻稿记录（`/2` 锁带确认来源）；`confirmed_by` 与 `ref` 均为演示样例；
- 复跑五条命令见 `success_swimlane6/README.md`——link／probe／render／draft-lock／gate，产物全落临时目录，期望全绿。

## fail_pillwrap（怎么读、怎么复跑）

- `fig.html` 只坏一处：胶囊行五颗合计超宽（DOM 行宽 2260 > 内容宽 2160）——0.4.3 起由 gate 行宽判据拦下；`expected-error.json` 是坏件身份证（E_PILL_WRAP）；`gate-report.json` 是随包版本重生的红件报告（0.9.1 起，`ok=false`、fails 含"有胶囊折行"）；
- 复跑两条命令见 `fail_pillwrap/README.md`——render／gate，产物全落临时目录，期望 gate exit 1。

## 规矩

1. **不许把失败样例改成复合坏件**（一次只坏一处，才说得清是哪条闸拦的）；
2. **成功样例必须是真实文字稿的真实产物；除本单授权的泳道样例外，不另凑成功**；
3. **所有示例内文件路径相对**；`gate-report.json` 的 `workdir` 已脱敏为 `<workdir>`（实际跑由 `--workdir` 决定，不写个人绝对路径）；
4. **样例目录只读**——复跑时 `--pair`／`--report`／`--out` 一律指临时目录，不指回 `examples\`；跑完按下面索引对指纹，应一字不变。**唯一例外**：封版时 `regression/regen_samples.py` 重生成派生物会回写样例位——那是重生成，不是复跑；复跑永远只读。
5. **样例产物随封版重生成，不许手改**：`pair.json`／`gate-report.json`／`draft-lock.json` 的 `package_version` 由 `regression/regen_samples.py` 按当前版本真跑生成；手改版本号＝伪证（报告里的 `edge_version`／`checks`／`generated_at` 还是旧版）。`fail_pillwrap/gate-report.json` 自 0.9.1 起与其它样例一同随版本重生成（红件形态不变）。

## 33 件索引（32 件可录指纹；本文件不录自身）

| 件 | SHA256 前 16 | 字节 |
|---|---|---:|
| `success_main/文字稿.md` | `99249b329ffdf44b` | 1,811 |
| `success_main/fig.html` | `3d935d51d46110f4` | 6,581 |
| `success_main/fig.png` | `8ca33812ef505025` | 331,907 |
| `success_main/gate-report.json` | `e53bdc886a619f2f` | 12,787 |
| `success_main/pair.json` | `a69a8032b36da839` | 495 |
| `success_main/README.md` | `cc7d952c575bb0f5` | 3,011 |
| `success_main/terms.json` | `5726d1d6332838b3` | 444 |
| `success_main/draft-lock.json` | `5195b8891f0c0bfe` | 570 |
| `success_main/确认来源.json` | `d8ba36c2d3a109e0` | 176 |
| `success_swimlane4/文字稿.md` | `77e3391731070abc` | 1,646 |
| `success_swimlane4/fig.html` | `16af5479f410e741` | 8,550 |
| `success_swimlane4/fig.png` | `f789c702393fc7b2` | 342,834 |
| `success_swimlane4/gate-report.json` | `5d00c7e93b78fd8f` | 38,895 |
| `success_swimlane4/pair.json` | `34eff29ded948d22` | 496 |
| `success_swimlane4/README.md` | `ea01569e5c5a9d22` | 3,067 |
| `success_swimlane4/terms.json` | `1c0056fe3b2008e0` | 434 |
| `success_swimlane4/draft-lock.json` | `31deaa5c9f7abc64` | 575 |
| `success_swimlane4/确认来源.json` | `ef1ca6c5074657fe` | 197 |
| `success_swimlane6/文字稿.md` | `176d5a04e2d5bb99` | 1,203 |
| `success_swimlane6/fig.html` | `f9f53783c3ea74cf` | 8,388 |
| `success_swimlane6/fig.png` | `dd7a341725f25005` | 300,607 |
| `success_swimlane6/gate-report.json` | `e13e6b8a3d7d3d69` | 37,758 |
| `success_swimlane6/fig.png.pair.json` | `c815af41d4c31abd` | 495 |
| `success_swimlane6/README.md` | `28f324f0fb054ab1` | 3,172 |
| `success_swimlane6/terms.json` | `c3792991be4ac77c` | 417 |
| `success_swimlane6/draft-lock.json` | `2d9690e18f0d2774` | 575 |
| `success_swimlane6/确认来源.json` | `f4acc038fd38dda5` | 196 |
| `fail_pillwrap/文字稿.md` | `5397dacc35b7efa5` | 244 |
| `fail_pillwrap/expected-error.json` | `047675c7f93bb0ce` | 322 |
| `fail_pillwrap/fig.html` | `81a61067f276d493` | 11,354 |
| `fail_pillwrap/gate-report.json` | `02b8a83e5ea08e1b` | 12,062 |
| `fail_pillwrap/README.md` | `3ed8bc2161195d74` | 3,796 |
| examples/README.md（本件） | **本文件不录自身哈希** | — |

> 注：所有 HTML 指纹均为**原始文件字节**（CRLF 不归一），与 PowerShell Get-FileHash 可直接对拍。
