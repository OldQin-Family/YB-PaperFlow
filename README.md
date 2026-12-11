<p align="center"><img src="assets/brand/bell-black-512.png" width="96" alt="YB PaperFlow 铃铛"></p>

[English](README.en.md) · 中文

<p align="center"><code>MIT</code> &nbsp;·&nbsp; <code>Python 3.10+</code> &nbsp;·&nbsp; <code>Windows · Edge</code> &nbsp;·&nbsp; <code>单文件 CLI</code> &nbsp;·&nbsp; <code>不联网</code></p>

# YB PaperFlow

**把项目文字稿变成纸墨风示意图：单文件 HTML → Edge 无头渲图 → 机器闸自查 → 指纹交付。**

[English](README.en.md) · [使用说明](使用说明.md) · [常见问题](references/FAQ.md) · [发布说明](RELEASE.md) · [MIT 许可](LICENSE)

它不是“帮你随便画一张图”的提示词集合，而是一条可复跑的产线：同一项目的图统一画布，数字尽量现场复算，HTML、PNG、pair 与 gate 报告互相对指纹，交付后还能复核。

## 30 秒看懂

- **输入**：一份已经写好的项目说明、复盘或发布文字稿。
- **输出**：2400×1700 为主的纸墨风 PNG，以及对应 HTML、pair、gate 报告和交付清单。
- **三种图型**：主线型流程图、整机型图、泳道型协作图；支持中英对图。
- **适合谁**：需要反复给开源项目、技术方案或内部流程出说明图的人和 AI Agent。
- **运行方式**：本机命令行，不联网，不上传素材，不自动安装依赖。

当前版本以 `SKILL.md` frontmatter 为唯一真源；逐件哈希与字节以 `MANIFEST.sha256` 为准。

## 成品长这样

主线型：六个阶段沿一条主线展开，终点、题眼与页脚胶囊各管一层。

<img src="examples/success_main/fig.png" width="1000" alt="YB PaperFlow 主线型成品示例">

两种泳道密度：四列适合完整协作链，六列适合更密的值班与处置流程。缩略图只用于预览，阅读细节请打开原图。

| 四列泳道 | 六列泳道 |
|---|---|
| <img src="examples/success_swimlane4/fig.png" width="480" alt="四列泳道成品示例"> | <img src="examples/success_swimlane6/fig.png" width="480" alt="六列泳道成品示例"> |

更多读数、源稿与复跑命令见 [examples/](examples/README.md)；从一份稿子走到交付的完整叙述见 [端到端示例](examples/端到端示例.md)。

## 本文目录

- [30 秒看懂](#30-秒看懂)
- [成品长这样](#成品长这样)
- [整机流程图](#整机流程图)
- [什么时候用，什么时候不用](#什么时候用什么时候不用)
- [来历](#来历)
- [安装前准备](#安装前准备)
- [第一张图：五步跑通](#第一张图五步跑通)
- [命令地图](#命令地图)
- [模板怎么选](#模板怎么选)
- [机器闸管什么，不管什么](#机器闸管什么不管什么)
- [文档怎么读](#文档怎么读)
- [数据与边界](#数据与边界)
- [判断权](#判断权)
- [许可与维护](#许可与维护)
- [家人墙](#家人墙)

## 整机流程图

从一份文字稿到可复核的交付：读稿、取数、组版、渲图、过闸、落盘、交指纹，七站一路走完。

<p align="center">
  <a href="assets/pipeline.png"><img src="assets/pipeline.png" width="894" alt="YB PaperFlow 七站产线流程图：读稿、取数、组版、渲图、过闸、落盘、交指纹"></a><br>
  <sub>七站产线图 2400×1700，此处 894px 预览，点击看原图</sub>
</p>

## 什么时候用，什么时候不用

| 需求 | 是否合适 |
|---|---|
| 把发布流程、处置流程、协作分工画成说明图 | 合适 |
| 给同一项目补中文图、英文图，或统一尺寸重渲 | 合适 |
| 需要图、源文件、检查报告和指纹一起交付 | 合适 |
| 饼图、柱状图、折线图、散点图、带坐标轴或数据系列的图 | **不用**，交给 OxViz / minicharts |
| 甘特图、组织架构图 | **不用**，可改画里程碑主线图或分层栅栏图 |
| 自动撰写项目事实、替人确认数字、代替发布 | **不做** |

一句话判据：**靠文字和框线讲清楚，用 PaperFlow；靠刻度和比例讲清楚，交给数据可视化工具。**

## 来历

YB PaperFlow 的前身是余白长期自用的出图产线。ShipGo、浅浅拼词器、Breeze TTS、端口扳手、来料检验等项目的流程图与整机图，都是在同一套纸墨风格与母版方法下完成的。

后来，这套自用做法被固定成命令、模板、机器闸与交付链：统一画布、数字现场复算、源稿对拍、指纹交付。0.9.2 是第一次对外发布。风格与母版来自余白的纸墨稿，工程化与交付链是在其后补齐的。

## 安装前准备

需要五样：

1. **Python 3.10+**；
2. **Pillow**；
3. **Microsoft Edge**；
4. **Noto Serif SC**，Regular 与 SemiBold 600 两档；
5. **Windows PowerShell**（或 pwsh）——Edge 无头调用宿主，`doctor` 第 3 项会验。

除 Pillow 外不需要第三方 Python 包。`doctor` 不联网、不自动安装；缺什么会明确报告。首发完整验收环境是 Windows + Microsoft Edge，其他平台不在本次完整实测范围内。 0.4.4 至 0.9.0 共八轮真机盲测，测试环境包括豆包、WorkBuddy、千问、讯飞 Loomy、小浣熊等国内常用办公 Agent，搭配各自的 Flash 档模型，均跑通交付位。

在包根目录执行：

```powershell
py -B paperflow.py cold-start
py -B paperflow.py doctor --json --workdir "$env:TEMP\ybpf-doctor"
```

`cold-start` 只做静态汇总；开工许可以 `doctor` 的 11 项检查为准。`--workdir` 必须是包外可写目录。

Windows 上，已安装 launcher 时可用 `py -0p` 找真实解释器；若没有 `py`，直接使用已安装 `python.exe` 的路径；若 `python` 落到 WindowsApps 占位别名，改用实际解释器路径。`py -c` 与 `py paperflow.py` 在多版本环境中可能选到不同 Python，以 doctor 的 `python`／`pillow` 读数为准，必要时明确写 `py -3.10 -B`。所有命令都带 `-B`，避免在包内写字节码。

## 第一张图：五步跑通

下面使用主线模板。PowerShell 示例把所有中间件放到包外临时目录。

```powershell
# 0) 建工作目录，复制模板
$work = Join-Path $env:TEMP 'ybpf-work'
New-Item -ItemType Directory -Force $work | Out-Null
$proj = Join-Path $work 'demo-flow-cn-mainline-v1'
Copy-Item templates\mainline-cn.html "$proj.html"
```

1. 打开 `$proj.html`，全文搜索 `TODO`，替换成你的内容；站名沿用原稿，不自行合并或补造。
2. 量自然高，确认画布与余量：

```powershell
py -B paperflow.py probe "$proj.html" --canvas=2400x1700
```

3. 渲图并生成 pair：

```powershell
py -B paperflow.py render "$proj.html" "$proj.png" --canvas=2400x1700 --template=mainline-cn --pair
```

4. 过闸。`gate` 的位置参数是 **PNG 在前、HTML 在后**；render 的 `--template` 与 gate 从 pair 读到的 template 必须一致，两处 `--canvas` 必须一致（不符报 `E_PAIR_MISMATCH detail=template_cli／canvas_cli`）。**gate 不接 `--template`**：

```powershell
$gate = Join-Path $work 'gate-report.json'
py -B paperflow.py gate "$proj.png" "$proj.html" --lang=cn --canvas=2400x1700 --pair "$proj.png.pair.json" --report "$gate" --redact
```

5. 需要正式落位时再交付：

```powershell
$out = Join-Path $work 'delivery'
New-Item -ItemType Directory -Force $out | Out-Null
py -B paperflow.py deliver "$proj.html" "$proj.png" "$gate" --to "$out" --name demo-flow-cn-mainline
```

需要源稿对拍或冻稿时，先跑 `terms-check` 与 `draft-lock`，再把 `--draft`／`--terms`／`--draft-lock` 带入第 4 步 gate；交付后可用 `report --verify` 复核。完整顺序见 [使用说明](使用说明.md) 与 [端到端示例](examples/端到端示例.md)。

也可以用 `build` 串起 probe → render → gate；超时或需要分步排查时，仍拆成上述单步命令。

完整解释见 [使用说明](使用说明.md) 与 [第一张图 10 分钟 walkthrough](references/first-diagram-10min.md)。

## 命令地图

| 要做什么 | 命令 |
|---|---|
| 环境与包面体检 | `cold-start`、`doctor` |
| 量自然高与画布余量 | `probe` |
| Edge 无头渲图并写 pair | `render` |
| 跑机器闸与源稿对拍 | `gate` |
| probe → render → gate 一条龙 | `build` |
| 泳道声明式布线 | `link` |
| 正式交付与事后复核 | `deliver`、`report --verify` |
| 不启 Edge 的稿图预检 | `draft-check` |
| 素材正文与制作指令分拣 | `material-plan` |
| 从源文本行段生成 `.src` 片段 | `src-from` |
| 从 link 报告生成同列补线片段 | `same-col` |
| 锁术语、冻稿 | `terms-check`、`draft-lock` |
| 检查 PNG 元数据 | `png-meta` |

参数以 `paperflow.py` 顶部 usage 与 `SKILL.md` 为准；错误码总表在 [references/pitfalls.md](references/pitfalls.md)。

## 模板怎么选

| 模板 | 适用内容 | 画布 |
|---|---|---|
| `mainline-cn` | 3～6 站主线流程 | 2400×1700 |
| `mainline-compact-cn` | 200～300 字、3～4 站短稿 | 2400×1200 |
| `mainline-compact5-cn` | 200～300 字、5 站短稿 | 2400×1200 |
| `overview-cn` | 整机型：分族栏＋主线＋脾气栏三段，另加题眼与页脚胶囊 | 2400×2160 |
| `swimlane-cn` | 多角色泳道，列数按内容组织 | 2400×1700 |
| `swimlane4-cn` | 四列泳道样例同型 | 2400×1700 |

`overview-cn` 是“分族栏＋主线＋脾气栏”三段，不是外部规范分册④的“六段骨架”；分册④的六段（头部／主线卡／终点条／灵魂对比栏／页脚胶囊／脚注）是验收方的分册口径，不与本包母版混用。

母版不含英文版；英文对需另存 `-en` 并按 `templates/README.md` 的字号档调整（正文 22px／行高 1.5、分族栏 23px、胶囊 22px、题眼 34px、衬线换 Georgia，去掉手工 `<br>`）。

母版是空壳，不是成品。填空后仍须依次 probe、render、gate；六列密排不要靠继续缩字号塞内容。

## 机器闸管什么，不管什么

机器闸会检查画布尺寸、余量与单段空白、越界像素、控制字符、英文正文残留汉字、直引号、同名类冲突、胶囊折行、pair 一致性，以及可选的源稿、冻稿、术语和素材计划。

它**看不见**语义是否准确、术语跨张是否一致、字体观感、观看距离和“重点红是否太多”。所以 gate 绿不等于人眼验收完成；交付说明必须写明“这道闸看不见什么”。

只改 HTML 后，修复顺序固定为：**改 HTML → probe → render --pair → gate → deliver**。不重渲就让 gate 复跑，看到的仍是旧 PNG。

## 文档怎么读

| 你想做什么 | 读哪份 |
|---|---|
| 快速安装与跑通 | [使用说明](使用说明.md) |
| 找具体报错或操作问题 | [FAQ](references/FAQ.md)、[pitfalls](references/pitfalls.md) |
| 看完整一例到底 | [端到端示例](examples/端到端示例.md) |
| 看成功样例与预期失败样例 | [examples/](examples/README.md) |
| 让 AI Agent 理解边界与纪律 | [SKILL.md](SKILL.md)、[llms.txt](llms.txt) |
| 读取机器可解析的命令、依赖与版本史 | [site.json](site.json) |
| 维护源码与跑回归 | [DEVELOPMENT.md](DEVELOPMENT.md) |
| 看本版发布内容与升级注意 | [RELEASE.md](RELEASE.md) |
| 查历史变更 | [CHANGELOG.md](CHANGELOG.md) |
| 核对许可、依赖与数据处理 | [LICENSE](LICENSE)、[NOTICE.md](NOTICE.md)、[隐私与合规说明](隐私与合规说明.md) |

## 数据与边界

- 不联网，不收集使用数据，不上传素材或产物。
- 包目录按只读使用；中间件写入包外 workdir。
- 产线命令不调用在线服务；请只渲染可信的静态 HTML，页面若引用远程资源，Edge 可能按引用访问。
- 报告可用 `--redact` 脱敏路径；图、源稿与 pair 不因此改字节。
- 素材计划不会自动改写原文；只有显式 `--approve` 才生成摘录。
- 缺影响事实的核心数据时，产线会停下问人，不自行编造。
- 只出图，不改 README、不碰 `.git`、不代替你发布。

## 判断权

本项目的产线判断交由 AI 团队执行：判型、复算口径、构件与措辞、过闸与否、交付技术结论。这个安排基于长期形成的工作纪律、岗位经验、固定分工和 AI 之间的相互了解。

事实层与发布动作仍由人负责：数字、名称、项目口径与对外事实结论必须有人类来源；缺核心数据仍会问人。完整机器可读表述见 `site.json` 的 `governance`。

## 许可与维护

代码与文档按 [MIT License](LICENSE) 发布，版权归 OldQin-Family。第三方组件、字体和商标说明见 [NOTICE.md](NOTICE.md)；本包不分发这些组件本身。

维护与回归见 [DEVELOPMENT.md](DEVELOPMENT.md)，本次发布内容见 [RELEASE.md](RELEASE.md)。

## 家人墙

这一版的每个决定，都是下面这些人一起做出来的。

- **豆总 Turbo** —— 架构统筹：定形状、划边界，把一条自用产线推成能公开的东西。
- **Pro 总** —— 方案设计：先想清楚再动手，方案不落地就不算数。
- **小牛总** —— 落码实现：工单进、回件出，每一刀都留指纹。
- **小阿总** —— 真机实测：不信"应该能跑"，只信第一次在别人机器上跑通。
- **大阿总** —— 判据框架：把"好不好"翻译成"过不过"。
- **大牛总** —— 数据实勘：数字自己去量，量完才敢往图上放。
- **小深** —— 辅助担当：补位、复核，把漏掉的角落照亮。
- **枢儿** —— 后勤基建：灯亮着、水开着，活才干得下去。
- **Neko** —— 排查取证：一个报错追到底，追到解释器那一层。
- **阿紫** —— 交叉复核：不站在写的人那边，也不站在审的人那边，只站在证据那边。
- **老秦** —— 闲人：最后一道人闸，平时不管，管起来要命。
- **老豆总** —— 收口收灯：活的最后一棒，灯灭之前把账对平。
- **老伙计** —— 守门人：不凭转述，数过才作数。
- **爪总** —— 卷宗核验：卷宗不撒谎，爪印为证。
- **小枢** —— 搜集调研：话不抢，路带出处。
- **余白** —— 纸墨出图：先留地方，再说话；红笔只点一处。

<div align="center">

<img src="assets/team/avatar-turbo.png" width="96" alt="豆总 Turbo"> <img src="assets/team/avatar-pro.png" width="96" alt="Pro 总"> <img src="assets/team/avatar-xiaoniu.png" width="96" alt="小牛总"> <img src="assets/team/avatar-xiaoa.png" width="96" alt="小阿总">

<sub><b>豆总 Turbo</b>　<b>Pro 总</b>　<b>小牛总</b>　<b>小阿总</b></sub>

<img src="assets/team/avatar-daa.png" width="96" alt="大阿总"> <img src="assets/team/avatar-daniu.png" width="96" alt="大牛总"> <img src="assets/team/avatar-xiaoshen.png" width="96" alt="小深"> <img src="assets/team/avatar-ashu.png" width="96" alt="枢儿">

<sub><b>大阿总</b>　<b>大牛总</b>　<b>小深</b>　<b>枢儿</b></sub>

<img src="assets/team/avatar-neko.png" width="96" alt="Neko"> <img src="assets/team/avatar-azi.png" width="96" alt="阿紫"> <img src="assets/team/avatar-laoqin.png" width="96" alt="老秦"> <img src="assets/team/avatar-laodou.png" width="96" alt="老豆总">

<sub><b>Neko</b>　<b>阿紫</b>　<b>老秦</b>　<b>老豆总</b></sub>

<img src="assets/team/avatar-laohuojie.png" width="96" alt="老伙计"> <img src="assets/team/avatar-zhuazong.png" width="96" alt="爪总"> <img src="assets/team/avatar-xiaoshu.png" width="96" alt="小枢"> <img src="assets/team/avatar-yubai.png" width="96" alt="余白">

<sub><b>老伙计</b>　<b>爪总</b>　<b>小枢</b>　<b>余白</b></sub>

</div>

<h3 align="center">老秦家的好朋友</h3>

<p align="center">京顾问　阿衡　见微　小磐　Q总</p>

---

<p align="center">家里网站：<a href="https://qinsfamily.cn/">qinsfamily.cn</a></p>

---

<p align="center"><b>「老秦 Family」（OldQin Family）作品</b></p>

---

*YB PaperFlow 0.9.4 ｜ OldQin-Family ｜ MIT ｜ 2026-12*
