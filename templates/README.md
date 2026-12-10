# templates/ 填空母版索引

六份母版都是**空壳**：结构与样式已定稿，文字全是 `TODO`。复制改名再填，**别直接改母版**。

| 母版 | 什么时候用 | 画布 | 空壳自然高 | 构件 |
|---|---|---|---|---|
| `mainline-cn.html` | 一条流程 3~6 站，顺序就是主角 | 2400×1700 | 1234 | 主线卡＋箭头／终点条／题眼红框／胶囊行 |
| `mainline-compact-cn.html` | 200~300 字短稿，3~4 站 | 2400×1200 | 1088 | 主线卡＋箭头／终点条／题眼红框／胶囊行 |
| `mainline-compact5-cn.html` | 200~300 字短稿、正好 5 站（3~5 站） | 2400×1200 | 1139 | 主线卡＋箭头／终点条／题眼红框／胶囊行 |
| `overview-cn.html` | 一个系统的多侧面（分族＋主线＋脾气） | 2400×2160 | 1913 | 分族栏／主线卡／对比栏（脾气）／题眼／胶囊／品牌标志 |
| `swimlane-cn.html` | ≥3 个角色且**并行是真信息** | 2400×1700 | 1390 | 阶段表头＋泳道／题眼／胶囊 |
| `swimlane4-cn.html` | ≥3 个角色且正好 4 个阶段（并行是真信息） | 2400×1700 | 1390 | 阶段表头＋泳道／题眼／胶囊 |

**泳道母版（`swimlane-cn`／`swimlane4-cn`）**：六列密排每格正文 **23px／每行约 11.5 字是这套窄格的合理上限**，不要再提字号——提字号会把每行字数挤少、反而更易顶边；要更清晰只能**减每格字数**。

## 填空顺序（每次都走这五步，别跳）

```powershell
# 1) 复制改名（正件必须 ASCII 名，见 SKILL §8）
copy mainline-cn.html  <你的工作目录>\<项目>\<proj>-flow-cn-<topic>-v<批次>.html
短稿（200~300 字、3~4 站）复制 `mainline-compact-cn.html`：画布 `2400x1200`、`--template=mainline-compact-cn`；5 站以上回 1700 主线。
5 站用 mainline-compact5-cn.html：同一 2400x1200 画布、`--template=mainline-compact5-cn`；5 站以上回 1700 主线。

# 2) 全文搜 TODO 逐处替换；中文卡内要手工 <br>（宽度上限见 components.md §11），英文不要手工断行

# 3) 量高：自然高必须 ≤ 画布，余量 0~100；超了收间距，不动字号
py -B ..\paperflow.py probe <proj>-flow-cn-<topic>-v<批次>.html

# 4) 渲图走产线（不要裸 msedge）：Edge 发现／PowerShell 中介／渲后检查／pair 都在 render 里；
#    HTML／PNG／pair 必须同盘，--pair 落到文件（后面 gate 要用同一份）
py -B ..\paperflow.py render <proj>-flow-cn-<topic>-v<批次>.html out.png --canvas=2400x1700 --template=mainline-cn --pair=out.pair.json

# 5) 过闸（--lang 选 cn/en；EN 会查正文残留汉字；--pair 与第 4 步同一份）
py -B ..\paperflow.py gate out.png <proj>-flow-cn-<topic>-v<批次>.html --lang=cn --canvas=2400x1700 --pair=out.pair.json
```

## 母版里已经替你定好的东西（别再调）

- 纸墨 token：底 `#FAF8F2`／卡 `#F3EFE3`／字 `#191814`／次 `#6B675B`／红 `#A0432A`／线 `#DCD6C7`。
- 强调红预算：主线型 0~1 处（.card.key；题眼属品牌红不占额度）；整机型 0 处；泳道型 2 处（hot 阶段表头＋key 那一步）——**到上限了，再加就超命门**。
- 类名都带构件前缀（`.fam`／`.soul .cell`／`.lcell`／`.act`／`.endline .step`），抄片段前照旧 grep 同名类。
- 页脚那句"图据 … 口径绘制；不替代正文"是家规，删了会被打回。
- **卡节点名已预置**：各 CN 母版的卡/动作卡都带 `data-node="node-N"` 占位（2026-12-08 C2b）；复制后先改成语义名（全图唯一），`.src` 的 `data-quote-for` 填同名；仅做引用映射、不布线可保留占位，不得跨图复用同一业务名。

## 已知不算错的两件事

1. **空壳余量很大**（466／247／310／310／112）——占位文案比真文案短，正常；填完必须重跑 probe。
2. 母版没做英文版。英文对按 SKILL §7 另存 `-en`：正文 22px／行高 1.5、分族栏 23px、胶囊 22px、题眼 34px、衬线换 Georgia，**并且去掉所有手工 `<br>`**（英文自然折行不拆词）。
