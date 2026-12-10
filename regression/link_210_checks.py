# -*- coding: utf-8 -*-
"""210 连接段六簇（A/B/C/D/E/F）回归——判据期望全部在**本文件表里预先签定**，
不从被测输出反写：

- 容器准入（刀3A）：裸几何换皮 11 件红＋defs 正例绿＋裸几何与真压卡线双红；
- 子文档（刀3D）：实体／二次实体／嵌套／超深／外部 src/frame/object 红，
  无连接 srcdoc／纯文本注释／script 假标签绿；
- 端点绑定（刀2）：正常入卡短段绿／深穿端点卡红／起点卡外 300px 红／
  首末端 off-card 红／大箭头只落关联端点卡绿／同形状落非端点卡红；
- marker 真实几何（刀1）：PAR 11 组 × 红绿＝22 件、内容形状 15 种 × 红绿、
  cap/join 6 种 × 红绿、unresolved 5 件；
- 期望表由独立闭式几何（PAR 公式＋保守 bbox＋确定墨点）先签，
  详见 210 回件 `fixtures/par_expectations.json`／`shape_expectations.json`。
"""
import atexit
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = os.path.join(ROOT, "paperflow.py")

sys.path.insert(0, HERE)
import link_204_checks as L204  # noqa: E402  （复用 helpers；__main__ 有守卫）

FAILS = []

BASE210 = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>TODO 泳道七码自测 · 协作交付</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{background:#FAF8F2}
body{width:2400px;height:1700px;position:relative;overflow:hidden;
  font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:#191814;
  padding:80px 120px;display:flex;flex-direction:column}
.sec{font-size:38px;font-weight:600;margin:0 0 40px}
.sec .no{font-family:"Noto Serif SC",serif;color:#A0432A;margin-right:18px}
.phase{display:flex;margin:0 0 14px;padding-left:210px}
.phase .ph{flex:1;text-align:center;font-size:26px;color:#6B675B;letter-spacing:.03em}
.lanes{position:relative;border:1px solid #D8D2C2;border-radius:8px;overflow:hidden}
.lane{display:flex;border-top:1px solid #DCD6C7}
.lane:first-child{border-top:none}
.lane .who{width:210px;flex:none;background:#EDE7D8;display:flex;flex-direction:column;align-items:center;justify-content:center;
  font-family:"Noto Serif SC",serif;font-size:29px;color:#191814;border-right:1px solid #D8D2C2;padding:14px;text-align:center}
.lane .who small{font-family:"Segoe UI","Microsoft YaHei",sans-serif;font-size:19px;color:#6B675B;margin-top:8px}
.lane .cells{flex:1;display:flex}
.lcell{flex:1;display:flex;align-items:center;justify-content:center;padding:12px 14px;
  border-left:1px dashed #DCD6C7}
.lcell:first-child{border-left:none}
.act{background:#F3EFE3;border:1px solid #D8D2C2;border-radius:6px;padding:12px 16px;width:100%;
  font-size:23px;line-height:1.5;color:#3d3a33;text-align:center}
.act b{display:block;font-size:24px;color:#191814;font-weight:600;margin-bottom:4px}
.foot{display:flex;gap:24px;padding-top:0;margin-top:36px}
.foot i{flex:1 1 auto;min-width:max-content;white-space:nowrap;font-style:normal;text-align:center;font-size:24px;
  color:#A0432A;border:2px solid #A0432A;border-radius:999px;padding:16px 8px;background:#FDFBF5}
.swim-links{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3}
.swim-link path{fill:none;stroke:#191814;stroke-width:3}
.swim-link[data-kind="back"] path{stroke-dasharray:10 8}
.swim-link[data-kind="handoff"] path{stroke:#8a8274}
</style>
</head>
<body>
<div class="sec"><span class="no">一</span>泳道七码自测</div>
<div class="phase">
  <div class="ph"><span class="n">1</span>收集</div>
  <div class="ph"><span class="n">2</span>整理</div>
  <div class="ph"><span class="n">3</span>复核</div>
  <div class="ph"><span class="n">4</span>交付</div>
</div>
<div class="lanes">
  <div class="lane">
    <div class="who">执行<small>做事的人</small></div>
    <div class="cells">
      <div class="lcell"><div class="act" data-node="a1"><b>先找齐素材</b>把三处底稿与印样归拢一处，缺页先记名</div></div>
      <div class="lcell"><div class="act" data-node="a2"><b>再做初排</b>按页序搭骨架，图位先占后补</div></div>
      <div class="lcell"><div class="act" data-node="a3"><b>补齐图注</b>每图一句说明，出处随手记</div></div>
      <div class="lcell"><div class="act" data-node="a4"><b>清点页数</b>对照目录数一遍，差页即停</div></div>
    </div>
  </div>
  <div class="lane">
    <div class="who">统筹<small>管进度的人</small></div>
    <div class="cells">
      <div class="lcell"><div class="act" data-node="b1"><b>列清单</b>把待办拆到天，标出卡点</div></div>
      <div class="lcell"><div class="act" data-node="b2"><b>盯节点</b>每日对一次表，拖期先报</div></div>
      <div class="lcell"><div class="act" data-node="b3"><b>回头确认</b>口径拿不准就回问需求方，别猜</div></div>
      <div class="lcell"><div class="act" data-node="b4"><b>放行</b>三样齐了才签字放行</div></div>
    </div>
  </div>
  <div class="lane">
    <div class="who">复核<small>挑错的人</small></div>
    <div class="cells">
      <div class="lcell"><div class="act" data-node="c1"><b>备清单</b>按验收项列好清单等对照</div></div>
      <div class="lcell"><div class="act" data-node="c2"><b>对样张</b>一页一页对印样，色差即记</div></div>
      <div class="lcell"><div class="act" data-node="c3"><b>记问题</b>问题写条子，一条一处</div></div>
      <div class="lcell"><div class="act" data-node="c4"><b>签收</b>全绿才签收，留底一份</div></div>
    </div>
  </div>
  <svg class="swim-links" aria-hidden="true">
    <defs>
      <marker id="linkMarker" viewBox="0 0 100 100" refX="0" refY="0"
              markerWidth="60" markerHeight="60" overflow="visible"
              markerUnits="userSpaceOnUse" orient="0">
        <rect x="0" y="0" width="100" height="100" fill="#191814"/>
      </marker>
    </defs>
    <g class="swim-link" data-from="a1" data-to="b3" data-kind="handoff"
       data-link-sig="21d98ac6">
      <path d="M 379 109 L 379 125 L 1211 125 L 1211 140" fill="none"
            marker-end="url(#linkMarker)"/>
    </g>
  </svg>
</div>
<div class="foot">
  <i>数字不改写成故事</i>
  <i>一个比例说清楚</i>
  <i>点得到才算画成</i>
</div>
</body>
</html>
"""

# 页面卡 rect（210 开工时从 GEOM 实测；本套件每件都按这张表签期望）
CARD_RECTS = {
    "a1": (345.0, 237.0, 803.3, 337.5), "a2": (832.3, 237.0, 1290.5, 337.5),
    "a3": (1319.5, 237.0, 1777.8, 337.5), "a4": (1806.8, 237.0, 2265.0, 337.5),
    "b1": (345.0, 362.5, 803.3, 463.0), "b2": (832.3, 362.5, 1290.5, 463.0),
    "b3": (1319.5, 362.5, 1777.8, 463.0), "b4": (1806.8, 362.5, 2265.0, 463.0),
    "c1": (345.0, 488.0, 803.3, 588.5), "c2": (832.3, 488.0, 1290.5, 588.5),
    "c3": (1319.5, 488.0, 1777.8, 588.5), "c4": (1806.8, 488.0, 2265.0, 588.5),
}
LANES_OFF = (121.0, 225.0)   # .lanes 边框内沿到页面原点（本底版实测）

# ── 期望表（独立闭式先签；回件 par_expectations.json／shape_expectations.json）
PAR_TABLE = [
    # (group, par, viewport, half, endpoint, family, kind, expect_rc, targets)
    ('MEET_xMinYMin', 'xMinYMin meet', (300, 100), 45.0, (1330.0, 365.0), 'top', 'rect', 1, ('a2', 'a3', 'b2')),
    ('MEET_xMinYMin', 'xMinYMin meet', (300, 100), 30.0, (1322.0, 370.0), 'left', 'rect', 0, ()),
    ('MEET_xMidYMid', 'xMidYMid meet', (300, 100), 45.0, (1330.0, 365.0), 'top', 'rect', 1, ('a2', 'a3', 'b2')),
    ('MEET_xMidYMid', 'xMidYMid meet', (300, 100), 30.0, (1322.0, 370.0), 'left', 'rect', 0, ()),
    ('MEET_xMaxYMax', 'xMaxYMax meet', (100, 300), 45.0, (1330.0, 365.0), 'top', 'rect', 1, ('a2', 'a3', 'b2')),
    ('MEET_xMaxYMax', 'xMaxYMax meet', (100, 300), 30.0, (1322.0, 370.0), 'left', 'rect', 0, ()),
    ('NONE_xMinYMin', 'xMinYMin none', (300, 100), 4.0, (1330.0, 365.0), 'top', 'line', 1, ('b2',)),
    ('NONE_xMinYMin', 'xMinYMin none', (300, 100), 4.0, (1348.0, 365.0), 'top', 'line', 0, ()),
    ('NONE_xMidYMid', 'xMidYMid none', (300, 100), 4.0, (1330.0, 365.0), 'top', 'line', 1, ('b2',)),
    ('NONE_xMidYMid', 'xMidYMid none', (300, 100), 4.0, (1348.0, 365.0), 'top', 'line', 0, ()),
    ('NONE_xMaxYMax', 'xMaxYMax none', (300, 100), 4.0, (1330.0, 365.0), 'top', 'line', 1, ('b2',)),
    ('NONE_xMaxYMax', 'xMaxYMax none', (300, 100), 4.0, (1348.0, 365.0), 'top', 'line', 0, ()),
    ('SLICE_xMinYMin', 'xMinYMin slice', (100, 300), 45.0, (1330.0, 365.0), 'top', 'rect', 1, ('a2', 'a3', 'b2', 'c2', 'c3')),
    ('SLICE_xMinYMin', 'xMinYMin slice', (100, 300), 6.0, (1330.0, 365.0), 'top', 'rect', 0, ()),
    ('SLICE_xMidYMid', 'xMidYMid slice', (100, 300), 45.0, (1330.0, 365.0), 'top', 'rect', 1, ('a2', 'a3', 'b2', 'c2', 'c3')),
    ('SLICE_xMidYMid', 'xMidYMid slice', (100, 300), 6.0, (1330.0, 365.0), 'top', 'rect', 0, ()),
    ('SLICE_xMaxYMax', 'xMaxYMax slice', (300, 100), 45.0, (1330.0, 365.0), 'top', 'rect', 1, ('a2', 'a3', 'b2', 'c2', 'c3')),
    ('SLICE_xMaxYMax', 'xMaxYMax slice', (300, 100), 6.0, (1330.0, 365.0), 'top', 'rect', 0, ()),
    ('MEET_default', '', (300, 100), 45.0, (1330.0, 365.0), 'top', 'rect', 1, ('a2', 'a3', 'b2')),
    ('MEET_default', '', (300, 100), 30.0, (1322.0, 370.0), 'left', 'rect', 0, ()),
    ('MEET_illegal', 'bogusValue', (300, 100), 45.0, (1330.0, 365.0), 'top', 'rect', 1, ('a2', 'a3', 'b2')),
    ('MEET_illegal', 'bogusValue', (300, 100), 30.0, (1322.0, 370.0), 'left', 'rect', 0, ()),
]

SHAPE_CONTENT = {
    "pathtri": '<path d="M10 10 L90 50 L10 90" fill="none" stroke="#191814" stroke-width="6"/>',
    "pathC": '<path d="M10 10 C 40 0 70 90 95 60" fill="none" stroke="#191814" stroke-width="6"/>',
    "pathS": '<path d="M10 20 C 40 0 70 0 95 30 S 40 100 10 70" fill="none" stroke="#191814" stroke-width="6"/>',
    "pathQ": '<path d="M10 70 Q 50 0 95 70" fill="none" stroke="#191814" stroke-width="6"/>',
    "pathT": '<path d="M10 70 Q 30 10 50 70 T 95 70" fill="none" stroke="#191814" stroke-width="6"/>',
    "multipath": ('<path d="M10 20 L60 20" fill="none" stroke="#191814" stroke-width="6"/>'
                  '<path d="M40 80 L95 80" fill="none" stroke="#191814" stroke-width="6"/>'),
    "multisub": '<path d="M10 20 L60 20 M40 80 L95 80" fill="none" stroke="#191814" stroke-width="6"/>',
    "fillonly": '<path d="M10 20 L95 50 L10 90" fill="#191814"/>',
    "fillstroke": '<path d="M10 20 L95 50 L10 90" fill="#191814" stroke="#191814" stroke-width="4"/>',
    "circle": '<circle cx="50" cy="50" r="42" fill="#191814"/>',
    "ellipse": '<ellipse cx="50" cy="50" rx="45" ry="30" fill="#191814"/>',
    "rect": '<rect x="8" y="20" width="84" height="60" fill="#191814"/>',
    "polyline": '<polyline points="10,85 50,15 90,85" fill="none" stroke="#191814" stroke-width="6"/>',
    "polygon": '<polygon points="10,85 50,15 90,85" fill="#191814"/>',
    "line": '<line x1="10" y1="85" x2="90" y2="15" stroke="#191814" stroke-width="8"/>',
    "cap_butt": '<path d="M10 50 L90 50" fill="none" stroke="#191814" stroke-width="10" stroke-linecap="butt"/>',
    "cap_square": '<path d="M10 50 L90 50" fill="none" stroke="#191814" stroke-width="10" stroke-linecap="square"/>',
    "cap_round": '<path d="M10 50 L90 50" fill="none" stroke="#191814" stroke-width="10" stroke-linecap="round"/>',
    "join_miter": '<path d="M10 15 L50 85 L90 15" fill="none" stroke="#191814" stroke-width="10" stroke-linejoin="miter" stroke-miterlimit="4"/>',
    "join_bevel": '<path d="M10 15 L50 85 L90 15" fill="none" stroke="#191814" stroke-width="10" stroke-linejoin="bevel"/>',
    "join_round": '<path d="M10 15 L50 85 L90 15" fill="none" stroke="#191814" stroke-width="10" stroke-linejoin="round"/>',
}

SHAPE_TABLE = [
    # (shape, green_viewport, red_viewport, red_targets)
    ("pathtri", 60, 200, ["c3"]), ("pathC", 60, 300, ["c3"]),
    ("pathS", 60, 200, ["c3"]), ("pathQ", 60, 200, ["c3"]),
    ("pathT", 60, 200, ["c3"]), ("multipath", 60, 200, ["c3"]),
    ("multisub", 60, 200, ["c3"]), ("fillonly", 60, 200, ["c3"]),
    ("fillstroke", 60, 200, ["c3"]), ("circle", 60, 200, ["c3"]),
    ("ellipse", 60, 200, ["c3"]), ("rect", 60, 200, ["c3"]),
    ("polyline", 60, 200, ["c3"]), ("polygon", 60, 200, ["c3"]),
    ("line", 60, 200, ["c3"]),
    ("cap_butt", 60, 400, ["c3"]), ("cap_square", 60, 400, ["c3"]),
    ("cap_round", 60, 400, ["c3"]), ("join_miter", 60, 400, ["c3"]),
    ("join_bevel", 60, 400, ["c3"]), ("join_round", 60, 400, ["c3"]),
]

UNRES_CONTENT = {
    "use": '<use href="#nope"/>',
    "image": '<image x="10" y="10" width="80" height="80"/>',
    "text": '<text x="20" y="60">字</text>',
    "transform": '<path d="M10 10 L90 90" fill="none" stroke="#191814" stroke-width="6" transform="translate(10,10)"/>',
    "dash": '<path d="M10 50 L90 50" fill="none" stroke="#191814" stroke-width="6" stroke-dasharray="10 8"/>',
}

K3A_SKINS = {
    "path": '<path d="M 10 10 L 1500 700" fill="none" stroke="#191814" stroke-width="3"/>',
    "circle": '<circle cx="300" cy="200" r="40" fill="#191814"/>',
    "polyline": '<polyline points="300,200 400,300 200,300" fill="none" stroke="#191814" stroke-width="3"/>',
    "polygon": '<polygon points="300,200 400,300 200,300" fill="#191814"/>',
    "rect": '<rect x="200" y="150" width="100" height="60" fill="#191814"/>',
    "use": '<use href="#linkMarker"/>',
    "g": '<g><path d="M 10 10 L 1500 700" fill="none" stroke="#191814" stroke-width="3"/></g>',
    "decor": '<path data-decor="1" d="M 10 10 L 1500 700" fill="none" stroke="#191814" stroke-width="3"/>',
    "image": '<image x="200" y="150" width="100" height="60"/>',
    "text": '<text x="200" y="200">裸字</text>',
    "line": '<line x1="200" y1="150" x2="400" y2="300" stroke="#191814" stroke-width="3"/>',
    "svg_shell": '<svg><path d="M 10 10 L 1500 700" fill="none" stroke="#191814" stroke-width="3"/></svg>',
}

SUBDOC_CASES = [
    # (name, snippet, expect_rc)
    ("plaintext", '<!-- iframe srcdoc swim-links --><p style="font-size:18px">'
                  '纯文本 iframe／srcdoc／swim-links 不算元素</p>', 0),
    ("script_fake", "<script>var s='<iframe srcdoc=\"swim-links\">';</script>", 0),
    ("srcdoc_clean", '<iframe style="display:none" srcdoc="&lt;html&gt;&lt;body&gt;'
                     '&lt;p&gt;静态说明&lt;/p&gt;&lt;/body&gt;&lt;/html&gt;"></iframe>', 0),
    ("entity", '<iframe style="display:none" srcdoc="&lt;svg class=&quot;'
               'swim-&amp;#x6c;inks&quot;&gt;&lt;/svg&gt;"></iframe>', 1),
    ("ext_iframe", '<iframe style="display:none" src="subdoc_ext.html"></iframe>', 1),
    ("ext_frame", '<frameset><frame src="subdoc_ext.html"></frame></frameset>', 1),
    ("ext_object", '<object style="display:none" data="subdoc_ext.svg"></object>', 1),
]


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + detail) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def _local(pts):
    ox, oy = LANES_OFF
    return "M %g %g" % (pts[0][0] - ox, pts[0][1] - oy) + "".join(
        " L %g %g" % (x - ox, y - oy) for (x, y) in pts[1:])


def _decl(frm, to, kind, d, extra="", sig="21d98ac6"):
    return ('<g class="swim-link" data-from="%s" data-to="%s" data-kind="%s" '
            'data-link-sig="%s"><path d="%s" fill="none"%s/></g>'
            % (frm, to, kind, sig, d, extra))


def _page_with(decl_inner, marker_defs=None, extra_body=""):
    """把 BASE210 的容器内容替换成 marker_defs＋单条声明（＋可选 body 附加）。"""
    src = BASE210
    pos = src.find('<svg class="swim-links"')
    open_end = src.find(">", pos) + 1
    close = src.find("</svg>", open_end)
    body = "\n    " + (marker_defs or "") + "\n    " + decl_inner + "\n  "
    out = src[:open_end] + body + src[close:]
    if extra_body:
        p2 = out.rfind("</body>")
        out = out[:p2] + "\n" + extra_body + "\n" + out[p2:]
    return out


def _mk_marker(viewport, content, par=None):
    _par = (' preserveAspectRatio="%s"' % par) if par else ""
    return ('<defs><marker id="linkMarker" viewBox="0 0 100 100" refX="0" '
            'refY="0" markerWidth="%d" markerHeight="%d"%s overflow="visible" '
            'markerUnits="userSpaceOnUse" orient="0">%s</marker></defs>'
            % (viewport, viewport, _par, content))


def _mk_par_marker(viewport, half, par, kind="rect"):
    cx = 50.0
    if kind == "line":
        content = ('<path d="M 0 50 L 100 50" fill="none" stroke="#191814" '
                   'stroke-width="8" stroke-linecap="round"/>')
    else:
        content = ('<rect x="%g" y="%g" width="%g" height="%g" '
                   'fill="#191814"/>' % (cx - half, cx - half, 2 * half,
                                          2 * half))
    _par = (' preserveAspectRatio="%s"' % par) if par else ""
    return ('<defs><marker id="linkMarker" viewBox="0 0 100 100" refX="50" '
            'refY="50" markerWidth="%d" markerHeight="%d"%s overflow="visible" '
            'markerUnits="userSpaceOnUse" orient="0">%s</marker></defs>'
            % (viewport[0], viewport[1], _par, content))


def _pixel_audit(home):
    """B0 逐节点像素审计（工单 §8.2.7／§九.1）——有/无 marker 两图 diff，
    按节点矩形归属，断言总墨迹>0 且非端点卡 b1/b2=0。"""
    imgs = {}
    for tag, doc in (("with", BASE210),
                     ("naked", re.sub(r'\smarker-(end|start)="url\(#linkMarker\)"',
                                      "", BASE210))):
        h = os.path.join(home, "pix_%s.html" % tag)
        png = h + ".png"
        L204._write(h, doc)
        r = L204._run(["render", h, png, "--canvas=2400x1700",
                       "--template=swimlane-cn", "--pair", png + ".pair.json"])
        check("B0 像素审计件 %s render → rc=0" % tag, r.returncode == 0,
              r.stderr.decode("utf-8", "replace")[:120])
        if r.returncode == 0:
            imgs[tag] = _decode(png)
    if "with" in imgs and "naked" in imgs:
        w, h, ch, A = imgs["with"]
        _w, _h, _c, B = imgs["naked"]
        total = 0
        per = {k: 0 for k in CARD_RECTS}
        for y in range(0, h, 2):
            for x in range(0, w, 2):
                o = (y * w + x) * ch
                if (A[o], A[o + 1], A[o + 2]) == (B[o], B[o + 1], B[o + 2]):
                    continue
                total += 1
                for cid, (l, t, r, b) in CARD_RECTS.items():
                    if l <= x <= r and t <= y <= b:
                        per[cid] += 1
                        break
        check("B0 逐节点像素审计：marker 墨迹真存在（total>0）且非端点卡 b1=0、b2=0",
              total > 0 and per["b1"] == 0 and per["b2"] == 0,
              "total=%d b1=%d b2=%d" % (total, per["b1"], per["b2"]))
    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（B0 逐节点像素审计：墨迹存在、非端点卡 0 墨）")
    return 0


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    home = tempfile.mkdtemp(prefix="ybpf-link-210-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    if only == "audit":
        return _pixel_audit(home)

    def case(name, html):
        path = os.path.join(home, name + ".html")
        L204._write(path, html)
        png = os.path.join(home, name + ".png")
        proc = L204._run(["render", path, png, "--canvas=2400x1700",
                          "--template=swimlane-cn", "--pair", png + ".pair.json"])
        if proc.returncode != 0:
            return None, ["render rc=%d %s"
                          % (proc.returncode,
                             proc.stderr.decode("utf-8", "replace")[:120])]
        rc, rep = L204._gate(png, path, png + ".pair.json", home,
                             "rep_" + name + ".json")
        return rc, L204._fails(rep)

    # ── 1) 容器准入（刀3A） ──
    for tag, snip in K3A_SKINS.items():
        html = _page_with(_decl(
            "a1", "b3", "handoff",
            _local([(500, 334), (500, 350), (1400, 350), (1400, 365)])))
        html = html.replace("</svg>", "\n  " + snip + "\n</svg>", 1)
        rc, f = case("k3a_" + tag, html)
        check("刀3A 容器裸几何 <%s> → container_stray 红" % tag,
              rc == 1 and any("E_LINK_DECL detail=container_stray" in x for x in f),
              json.dumps(f, ensure_ascii=False)[:200])
    # defs 正例：容器内 defs 子树不算 stray
    html = _page_with(_decl("a1", "b3", "handoff",
                            _local([(500, 334), (500, 350), (1400, 350), (1400, 365)])))
    html = html.replace("</svg>", '\n  <defs><marker id="extraM" viewBox="0 0 4 4" '
                                  'refX="0" refY="0" markerWidth="4" markerHeight="4">'
                                  '<rect x="0" y="0" width="4" height="4" fill="#191814"/>'
                                  '</marker></defs>\n</svg>', 1)
    rc, f = case("k3a_defs_ok", html)
    check("刀3A 容器内 defs 子树 → 绿（不算 stray）", rc == 0 and f == [])

    # ── 2) 子文档（刀3D） ──
    for name, snip, expect in SUBDOC_CASES:
        html = _page_with(_decl("a1", "b3", "handoff",
                                _local([(500, 334), (500, 350), (1400, 350), (1400, 365)])),
                          extra_body=snip)
        rc, f = case("k3d_" + name, html)
        if expect:
            check("刀3D 子文档 %s → subdocument 红" % name,
                  rc == 1 and any("E_LINK_DECL detail=subdocument" in x for x in f),
                  json.dumps(f, ensure_ascii=False)[:200])
        else:
            check("刀3D 子文档 %s → 绿" % name, rc == 0 and f == [])

    # ── 3) 端点绑定（刀2） ──
    ep_cases = [
        ("short_entry", _local([(500, 334), (500, 350), (1400, 350), (1400, 365)]), 0),
        ("deep_entry", _local([(500, 320), (500, 350), (1400, 350), (1400, 365)]), 1),
        ("start_300", _local([(45, 286.2), (804.3, 286.2)]), 1),
        ("off_from", _local([(900, 300), (900, 350), (1400, 350), (1400, 365)]), 1),
        ("off_to", _local([(500, 334), (500, 350), (1400, 350), (1400, 610)]), 1),
    ]
    for name, d, expect in ep_cases:
        rc, f = case("k2_" + name, _page_with(_decl("a1", "b3", "handoff", d)))
        if expect:
            check("刀2 端点 %s → 红（endpoint_path／off_card）" % name,
                  rc == 1 and any(("detail=endpoint_path" in x)
                                  or ("detail=endpoint_off_card" in x) for x in f),
                  json.dumps(f, ensure_ascii=False)[:200])
        else:
            check("刀2 端点 %s → 绿（正常入卡短段）" % name, rc == 0 and f == [])
    # 大箭头只落关联端点卡 → 绿；同形状落非端点卡 → 红 target=b1
    big = ('<defs><marker id="linkMarker" viewBox="0 0 4 4" refX="0" refY="0" '
           'markerWidth="40" markerHeight="40" markerUnits="userSpaceOnUse" '
           'overflow="visible" orient="0"><rect x="0" y="0" width="4" height="4" '
           'fill="#191814"/></marker></defs>')
    d0 = _local([(500, 334), (500, 350), (1400, 350), (1400, 365)])
    rc, f = case("k2_big_assoc", _page_with(
        _decl("a1", "b3", "handoff", d0, extra=' marker-end="url(#linkMarker)"'), big))
    check("刀2 大箭头（40×40）只落关联端点卡 b3 → 绿（证伪 24px 上限）",
          rc == 0 and f == [])
    rc, f = case("k2_big_nonassoc", _page_with(
        _decl("a1", "b3", "handoff", d0, extra=' marker-start="url(#linkMarker)"'), big))
    check("刀2 同形状大箭头落非端点卡 b1 → 红 target=b1",
          rc == 1 and any("E_LINK_MARKER_OVERFLOW" in x and "「b1」" in x for x in f),
          json.dumps(f, ensure_ascii=False)[:200])

    # ── 4) PAR 22 件（刀1 簇E） ──
    par_ok = 0
    for gname, par, viewport, half, endpoint, family, kind, expect, targets in PAR_TABLE:
        vp = viewport
        mdef = _mk_par_marker(vp, half, par, kind)
        name = "k1_par_%s_%s_%s_%s" % (gname, int(half),
                                       "r" if expect else "g", family)
        if family == "left":
            d = _local([(500, 334), (500, 350), (1318, 350),
                        (1318, endpoint[1]), (endpoint[0] - 2, endpoint[1]),
                        endpoint])
        else:
            d = _local([(500, 334), (500, 350), (endpoint[0], 350),
                        (endpoint[0], endpoint[1] - 2), endpoint])
        rc, f = case(name, _page_with(
            _decl("a1", "b3", "handoff", d, extra=' marker-end="url(#linkMarker)"'),
            mdef))
        good = (rc == expect)
        if expect and targets:
            good = good and any(("「%s」" % t) in x and "E_LINK_MARKER_OVERFLOW" in x
                                for x in f for t in targets)
        if good:
            par_ok += 1
        else:
            print("FAIL  PAR %s half=%s expect=%d rc=%s fails=%s"
                  % (gname, half, expect, rc, json.dumps(f, ensure_ascii=False)[:140]))
    check("刀1 PAR 11 组 × 红绿 22 件（独立闭式先签）全对",
          par_ok == 22, "命中 %d/22" % par_ok)

    # ── 5) 形状／cap／join／unresolved ──
    sh_ok = 0
    total_sh = 0
    for shape, gvp, rvp, targets in SHAPE_TABLE:
        content = SHAPE_CONTENT[shape]
        for tag, vp, expect in (("green", gvp, 0), ("red", rvp, 1)):
            total_sh += 1
            mdef = _mk_marker(vp, content)
            d = _local([(500, 334), (500, 350), (1332, 350), (1332, 365)])
            rc, f = case("k1_sh_%s_%s" % (shape, tag), _page_with(
                _decl("a1", "b3", "handoff", d, extra=' marker-end="url(#linkMarker)"'),
                mdef))
            good = (rc == expect)
            if expect and targets:
                good = good and any(("「%s」" % t) in x and "E_LINK_MARKER_OVERFLOW" in x
                                    for x in f for t in targets)
            if good:
                sh_ok += 1
            else:
                print("FAIL  SHAPE %s %s expect=%d rc=%s fails=%s"
                      % (shape, tag, expect, rc, json.dumps(f, ensure_ascii=False)[:140]))
    check("刀1 形状／cap／join %d 件（独立构造签名）全对" % total_sh,
          sh_ok == total_sh, "命中 %d/%d" % (sh_ok, total_sh))
    un_ok = 0
    for name, content in UNRES_CONTENT.items():
        mdef = _mk_marker(200, content)
        d = _local([(500, 334), (500, 350), (1332, 350), (1332, 365)])
        rc, f = case("k1_un_" + name, _page_with(
            _decl("a1", "b3", "handoff", d, extra=' marker-end="url(#linkMarker)"'),
            mdef))
        if rc == 1 and any("marker_unresolved" in x for x in f):
            un_ok += 1
        else:
            print("FAIL  UNRES %s rc=%s fails=%s"
                  % (name, rc, json.dumps(f, ensure_ascii=False)[:140]))
    check("刀1 unresolved 5 件（use/image/text/transform/dash）逐件 marker_unresolved",
          un_ok == 5, "命中 %d/5" % un_ok)

    # ── 6) 白盒：同轴口径与零宽墨迹边界 ──
    sys.path.insert(0, ROOT)
    import paperflow as pf
    kids = [{"tag": "path", "geom": {"d": "M1 1L11 6L1 11"},
             "stroke": "black", "fill": "none", "sw": "2px", "cap": "butt",
             "join": "miter", "miterlimit": "4", "dash": "none"}]
    pack, unres = pf._mk_marker_geom(
        {"w": "10", "h": "10", "refx": "10", "refy": "6",
         "viewbox": "0 0 12 12", "par": None, "overflow": "",
         "children": kids}, (575.1, 338.5), -90.0, 3.0)
    check("白盒 规范三角 marker 在 b1 上沿带 0 墨（F 簇真值：亚像素细条不算压卡）",
          unres is None and pf._mk_marker_hit_card(pack, CARD_RECTS["b1"])[0] == 0.0)
    check("白盒 同一 marker 压卡本体 → 正面积（>eps）",
          unres is None and pf._mk_marker_hit_card(pack, (560.0, 325.0, 600.0, 355.0))[0]
          > pf._MK_AREA_EPS)
    _w, _h = _par_none_width()
    check("白盒 PAR none 非等比：墨宽 40px（sx=10）／墨高 16px（sy=4）——不是 sx=sy",
          abs(_w - 40.0) < 0.6 and abs(_h - 16.0) < 0.6,
          "w=%.2f h=%.2f" % (_w, _h))

    # ── 7) B0 逐节点像素审计（工单 §8.2.7／§九.1；旧「卡面色即压卡」已删） ──
    _pixel_audit(home)

    # ── 8) 收口 ──
    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（210 六簇：容器准入／子文档／端点绑定／真实几何 PAR／形状 cap-join／unresolved 全过）")
    return 0


def _decode(path):
    """PNG 解码（B0 像素审计用；口径同 link_208 的 decode）。"""
    import struct
    import zlib
    raw = open(path, "rb").read()
    i, w, h, ct, idat = 8, 0, 0, 0, b""
    while i < len(raw):
        ln = struct.unpack(">I", raw[i:i + 4])[0]
        typ = raw[i + 4:i + 8]
        dd = raw[i + 8:i + 8 + ln]
        if typ == b"IHDR":
            w, h, _b, ct = struct.unpack(">IIBB", dd[:10])
        elif typ == b"IDAT":
            idat += dd
        elif typ == b"IEND":
            break
        i += 12 + ln
    chn = {0: 1, 2: 3, 4: 2, 6: 4}[ct]
    buf = zlib.decompress(idat)
    stride = w * chn
    out = bytearray(w * h * chn)
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        f = buf[pos]
        pos += 1
        line = bytearray(buf[pos:pos + stride])
        pos += stride
        if f == 1:
            for x in range(chn, stride):
                line[x] = (line[x] + line[x - chn]) & 0xFF
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif f == 3:
            for x in range(stride):
                a = line[x - chn] if x >= chn else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif f == 4:
            for x in range(stride):
                a = line[x - chn] if x >= chn else 0
                b = prev[x]
                c = prev[x - chn] if x >= chn else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 0xFF
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return w, h, chn, bytes(out)


def _par_none_width():
    """PAR none 非等比实证：内容 4×4 填充矩形、viewBox 10×10 → 视口 100×40。
    闭式期望：内容墨宽 4 → screen = 4×sx = 4×10 = 40px；若错当 sx=sy 会得
    4×4 = 16px。返回 (screen_w, screen_h)。"""
    sys.path.insert(0, ROOT)
    import paperflow as pf
    kids = [{"tag": "rect", "geom": {"x": "3", "y": "3", "width": "4",
                                     "height": "4"},
             "stroke": "none", "fill": "black", "sw": 0,
             "cap": "butt", "join": "miter", "miterlimit": 4,
             "dash": "none"}]
    pack, _u = pf._mk_marker_geom({"w": "100", "h": "40", "refx": "0",
                                   "refy": "0", "viewbox": "0 0 10 10",
                                   "par": "none", "overflow": "visible",
                                   "children": kids}, (0, 0), 0.0, 1.0)
    xs = [pf._mk_aff_pt(pack["m"], q)[0] for p in pack["polys"] for q in p]
    ys = [pf._mk_aff_pt(pack["m"], q)[1] for p in pack["polys"] for q in p]
    return (max(xs) - min(xs), max(ys) - min(ys))


if __name__ == "__main__":
    raise SystemExit(main())
