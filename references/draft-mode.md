# 可选人味模式（0.4.0）

**默认关。** 客户没明确允许 AI 起草时，照旧走“客户给文字稿→`draft-check`→渲图→`gate --draft`”；不要主动改写任何原文。

## 1. 什么时候开

三个条件都满足才开：

1. 客户明确说“可以让 AI 先起草”；
2. 客户给了目的、读者、必须保留的事实／数字／禁区；
3. 客户接受“先冻结文字稿、再进 gate”，不接受边渲边改。

## 2. 六步

1. **brief**：把目的、读者、必须保留的事实／数字、禁区写成一页 `brief.md`；
2. **AI draft**：按 brief 出第一版，落 `draft-ai.md`；
3. **humanize**：按下面的检查表改表达，落 `draft-humanized.md`；**事实、数字、条件、例外、谁批准，不加不减**；
4. **customer lock**：客户确认 `文字稿.md` 后，先跑 `terms-check`，再跑 `draft-lock --confirm 确认来源.json`，落 `draft-lock.json`；
5. **draft-check**：`draft-check 文字稿.md fig.html`（包内源码级预检，不开 Edge、不渲图；`missing=[]` 再往下走）；
6. **render → gate**：先渲图，再 `gate --draft 文字稿.md --draft-lock draft-lock.json --terms terms.json`——gate 需要 PNG，**不许写成先 gate 后 render**。

## 3. 术语锁定（可选，`terms.json`）

术语表是客户和产线共同认的“叫法表”。没有术语表就跳过；有就放在文字稿旁边，不塞进包。

```json
{
  "schema": "yb-paperflow-terms/1",
  "terms": [
    {"preferred": "收数", "forbidden": ["收集数据"], "required": true},
    {"preferred": "验收", "forbidden": ["检验"], "required": true}
  ]
}
```

- `preferred`：唯一正确叫法，必填；
- `forbidden`：明确不许用的旧叫法／别称，可选；
- `required`：默认 `false`；为 `true` 时，文字稿和 HTML 可见文字都必须出现至少一次。

`terms-check` 只查文字稿，适合渲图前预检；`gate --terms` 同时查文字稿和 HTML 可见文字。匹配前统一剥 Markdown 反引号（裸 `gate` 与反引号包住的 `gate` 同词）；`terms.json` 的 preferred／forbidden 也按裸词去重、查重叠。命中禁用写法，或 `required` 术语缺位，报 `E_TERMS`。它只管叫法，不判断术语解释对不对。

## 4. humanize 检查表

这层借 `dsh-fish-tone` 的判断方法，但**不借评论腔**；目标文体是“正式说明”，不是 B 站评论。

### 4.1 先保护

- 代码块、行内代码、URL、路径、命令行参数、标题、列表、表格：整行不动；
- 数字、单位、日期、版本号、条件、例外、责任人：原样保留；
- 术语：以 `terms.json` 为准；没锁的术语先问客户，不临时换叫法。

### 4.2 再挑“结构腔”

在 100 字窗口里看这些句式是否扎堆：

- `不是 X 而是 Y`
- `最…的是`
- `先…再…`
- `不仅…更`
- 三段并列
- 破折号
- `首先／其次／综上`

规则：**同一种重复不算病；不同种扎堆才是 AI 指纹。** 命中 ≥3 种时只标出来，交给人判断删不删；不自动全局替换。

### 4.3 再看“微标记”

`也／还／好像／根本／全都／特别` 这类词不加信息，只加关系或留白。

规则：一句最多一个；只在语法上挂得住的位置补；代码、路径、数字行跳过；不补梗、不补可爱尾。

### 4.4 最后看“像不像人”

- 有没有空转套话（赋能／闭环／抓手／全面提升）；
- 有没有每段都收一个小结论；
- 有没有“总结报告”腔；
- 有没有突然变口语、变梗、变评论体；
- 读完能不能一句话说出“这段在说什么”。

### 4.5 不借

- 不借评论体尾巴（啊／啦／嘛／吧）；
- 不借故意留错别字／语病；
- 不借热梗、可爱、抽象性格包；
- 不做整段“全局润色”；只做逐句判断，改不动就留。

## 5. `draft-lock` 冻结

`draft-lock` 做四件事：算内容字、记 SHA256、记确认人、记可核验的确认来源；它不判断文风。

确认来源是一份独立小文件（`确认来源.json`），记确认渠道与来源标识：

```json
{
  "schema": "yb-paperflow-confirmation/1",
  "kind": "chat",
  "ref": "demo:client-confirm-20261123",
  "text": "样例客户（演示）确认：这就是我要说的。"
}
```

- `kind` 只允许 `chat`／`email`／`meeting`／`ticket`／`file`／`other`；
- `ref` 写消息 ID／邮件 Message-ID／会议 ID／工单号／文件标识；
- `text` 可选，只做人读，不写进锁（避免把确认原文复制进锁）。

```bash
python -B paperflow.py draft-lock 文字稿.md --out draft-lock.json --by "客户名" --confirm 确认来源.json
```

`/2` 锁（0.4.2 起；`--confirm` 必填）：

```json
{
  "schema": "yb-paperflow-draft-lock/2",
  "path": "文字稿.md",
  "sha256": "…",
  "bytes": 1234,
  "content_chars": 367,
  "locked_at": "2026-11-23T15:00:00+08:00",
  "confirmed_by": "客户名",
  "confirmation": {
    "kind": "chat",
    "ref": "demo:client-confirm-20261123",
    "source": "确认来源.json",
    "sha256": "…",
    "bytes": 176
  },
  "package_version": "0.7.0"
}
```

- `source` 写相对锁文件目录的路径（如 `确认来源.json`），不写本机绝对路径；
- 旧 `/1` 锁保持 0.4.1 行为：`gate --draft-lock` 只核稿子的 SHA256／字节／内容字，不核对来源、不报错。

`gate` 带 `--draft-lock` 时，先核对稿子的 SHA256／字节／内容字；`/2` 锁另按锁目录重读确认来源，核 `kind`／`ref`／`source`／`sha256`／`bytes`——来源缺失或哈希不符都报 `E_DRAFT_LOCK` 拦下，不渲图。不传 `--draft-lock` 时保持 0.3 的旧行为。

## 6. 非目标

- 不内置模型调用；起草与润色由使用这个 skill 的 AI 做；
- 不自动改写客户原文；不替客户拍板；
- 不保证“更像人”就一定“更好”；人味是表达层，事实层仍归 gate 和人眼；
- 不把 `dsh-fish-tone` 的代码搬进 Python 包；只借判断方法。

## 7. 参考

- `dsh-fish-tone` 0.3.0（MIT）：结构腔密度、微标记、判断层、硬保护；
- 本项目早期参考资料（去 AI 味口径资料）：借什么、不借什么。
