# -*- coding: utf-8 -*-
"""201 C2→202 C3：几何改读 LINK（已随 C3 收口更新，2026-11-29）。

C3 收口改造（202 工单 §七）：对拍字段 link_geometry_source 已删——本套随之
删除全部对拍断言（原第 7 项整段删、7b 与真母版段去对拍表述）；补同源 marker
两场景（60×60 userSpaceOnUse 盒压卡→红；引用失效→marker_unresolved）。
自跑 paperflow CLI（不 import 被测 main；仅 import paperflow 模块级常量
供 normalize 探针对照，范式同 link_c1_checks／gap_checks 的白盒段）。
夹具内嵌，读写全在包外临时目录；gate 的 --slack-max 1200 只验连接面。

覆盖（202 工单 §七 改造后）：
0) 白盒：_normalize_d／_c2_strip_d_shell／_c3_parse_px／_c3_marker_ink_boxes（206 刀 4 统一墨迹盒）；
1) 正件（dom 模式）：rc=0、fails 空、link_mode="dom"、link_source 带出、
   corners 与 attr_d 拐点数对、points 仍在；
2) d_invalid：前缀垃圾 d（浏览器 computed_d=none）→ 红 E_LINK_DECL
   detail=d_invalid；
3) d_repaired：尾悬 L（浏览器悄悄修复）→ 红 d_repaired，且不与
   d_degenerate 同报（命中即止）；
4) d_degenerate：合法零长 d → 红 d_degenerate；
5) not_svg：foreign-content 破出件 → 红 E_LINK_NOT_SVG，同页正常连接照常；
6) tamper：页内脚本 hook native → native_ok=false → 红 E_DOM_TAMPER
   （fails 恰一条、无 count_mismatch 连报）；
7) dom 权威红（原 7b）：线本体穿卡 → rc=1 恰一条 E_LINK_OVERLAP、判词带
   「几何权威＝浏览器 LINK corners」；
8) caps 摘除（206 刀 3 收口）：源码有容器而页内脚本摘 caps → 红
   E_LINK_CAPS_MISSING（202 时代静默降级 legacy 放行，206 禁）；link.* 判项
   数 6（C1 基础 5＋CAPS 红）；
9) 探针缺失：caps 含 link 但缺 links → 红 E_LINK_PROBE_ABSENT；
10) 真母版端到端：rc=0、fails 空、link_mode=dom、check 总数 53；
11) 同源 marker（202 C3 新）：大 marker 盒压卡 → E_LINK_MARKER_OVERFLOW
    （206 刀 4 统一墨迹盒改码）；引用失效 → E_LINK_DECL detail=marker_unresolved。
"""
import atexit
import hashlib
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

sys.path.insert(0, ROOT)
import paperflow as pf  # noqa: E402  仅取模块级常量与纯函数（非 main）

EXPECT_PROBE_SHA = hashlib.sha256(
    pf._DOM_SNAPSHOT_JS.encode("utf-8")).hexdigest()

BASE_CHECKS = 53  # 200 C1 基线。210 刀2 的 P0/P1 判项只在红态入 checks（绿态不记
# pass 条目）：210 红态实测 65＝53＋6 线×2 条 off_card；夹具修好后回落 53。

FIXTURE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>TODO C2 自测</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{background:#FAF8F2}
body{width:2400px;height:1700px;position:relative;overflow:hidden;
  font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:#191814;
  padding:80px 120px;display:flex;flex-direction:column}
.sec{font-size:38px;font-weight:600;margin:0 0 40px}
.lanes{position:relative;border:1px solid #D8D2C2;border-radius:8px;overflow:hidden}
.lane{display:flex;border-top:1px solid #DCD6C7}
.lane:first-child{border-top:none}
.lane .who{width:210px;flex:none;background:#EDE7D8;display:flex;flex-direction:column;align-items:center;justify-content:center;
  font-family:"Noto Serif SC",serif;font-size:29px;color:#191814;border-right:1px solid #D8D2C2;padding:14px;text-align:center}
.lane .cells{flex:1;display:flex}
.lcell{flex:1;display:flex;align-items:center;justify-content:center;padding:12px 14px;
  border-left:1px dashed #DCD6C7}
.lcell:first-child{border-left:none}
.act{background:#F3EFE3;border:1px solid #D8D2C2;border-radius:6px;padding:12px 16px;width:100%;
  font-size:23px;line-height:1.5;color:#3d3a33;text-align:center}
.act b{display:block;font-size:24px;color:#191814;font-weight:600;margin-bottom:4px}
.foot{display:flex;gap:24px;padding-top:44px}
.foot i{flex:1 1 auto;min-width:max-content;white-space:nowrap;font-style:normal;text-align:center;font-size:24px;
  color:#A0432A;border:2px solid #A0432A;border-radius:999px;padding:16px 8px;background:#FDFBF5}
.swim-links{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3}
.swim-link path{fill:none;stroke:#191814;stroke-width:3}
.swim-link[data-kind="back"] path{stroke-dasharray:10 8}
</style>
</head>
<body>
<div class="sec">C2 LINK 几何权威自测</div>
<div class="lanes">
  <div class="lane">
    <div class="who">执行<small>做事的人</small></div>
    <div class="cells">
      <div class="lcell"><div class="act" data-node="a1"><b>先找齐素材</b>三处底稿归拢一处</div></div>
      <div class="lcell"><div class="act" data-node="a2"><b>再做初排</b>按页序搭骨架</div></div>
      <div class="lcell"><div class="act" data-node="a3"><b>补齐图注</b>每图一句说明</div></div>
      <div class="lcell"><div class="act" data-node="a4"><b>清点页数</b>对照目录数一遍</div></div>
    </div>
  </div>
  <div class="lane">
    <div class="who">统筹<small>管进度的人</small></div>
    <div class="cells">
      <div class="lcell"><span class="none">—</span></div>
      <div class="lcell"><div class="act" data-node="b2"><b>列清单</b>把待办拆到天</div></div>
      <div class="lcell"><div class="act" data-node="b3"><b>盯节点</b>每日对一次表</div></div>
      <div class="lcell"><div class="act" data-node="b4"><b>放行</b>三样齐了才签字</div></div>
    </div>
  </div>
  <svg class="swim-links" aria-hidden="true">
    <defs>
      <marker id="linkMarker" viewBox="0 0 12 12" refX="10" refY="6"
              markerWidth="10" markerHeight="10" orient="auto-start-reverse">
        <path d="M1 1L11 6L1 11" fill="none" stroke="#191814" stroke-width="2"/>
      </marker>
    </defs>
    <g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff"></g>
    <g class="swim-link" data-from="a1" data-to="b4" data-kind="handoff"></g>
    <g class="swim-link" data-from="b3" data-to="a4" data-kind="handoff"></g>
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

# 页内脚本：hook JSON.stringify 过滤 LINK 段——mode 构造器（8/9 项）。
# 作用链：collect() 用 JSON.stringify(linkData()) 出 LINK= 段；hook 对带 caps
# 数组的对象（唯一 LINK dict）按 mode 改写，其余段（VT/FOOT/GEOM/GAP/VIS）
# 无 caps 数组、原样透传。两次采样同受 hook → 稳定断言不受影响。
# mode="legacy"：caps 过滤掉 "link"（模拟 C1 前旧探针五段 dump）；
# mode="nolinks"：caps 保留（仍 dom），links 键删除（探针声明支持却无数据）。
HOOK_TPL = (
    '<script>(function(){var orig=JSON.stringify;JSON.stringify=function(v){'
    'try{if(v&&typeof v==="object"&&Array.isArray(v.caps)){'
    'var m=%s;'
    'if(m==="legacy"){v=Object.assign({},v,{caps:v.caps.filter('
    'function(c){return c!=="link";})});}'
    'else if(m==="nolinks"){v=Object.assign({},v);delete v.links;}'
    '}}catch(e){}return orig.apply(JSON,arguments);};})();</script>'
)


FAILS = []


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + detail) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def _sha(path):
    return hashlib.sha256(io.open(path, "rb").read()).hexdigest()


def _write(path, text):
    io.open(path, "w", encoding="utf-8", newline="").write(text)


def _run(argv):
    return subprocess.run([sys.executable, "-B", PY] + list(argv),
                          capture_output=True)


def _gate(png, html, pair, home, report_name):
    rep = os.path.join(home, report_name)
    proc = _run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                 "--pair", pair, "--slack-max", "1200", "--report", rep])
    rep_obj = None
    if os.path.isfile(rep):
        rep_obj = json.loads(io.open(rep, encoding="utf-8").read())
    return proc.returncode, rep_obj, proc


def _render(html, png, home):
    pair = png + ".pair.json"
    proc = _run(["render", html, png, "--canvas=2400x1700",
                 "--template=swimlane-cn", "--pair", pair])
    return proc, pair


def _fails_json(rep):
    return json.dumps((rep or {}).get("fails"), ensure_ascii=False)[:240]


def _apply(home, name):
    """link --apply 出成品，返回 (成品路径, 成品文本)。"""
    decl = os.path.join(home, name)
    _write(decl, FIXTURE)
    proc = _run(["link", decl, "--apply", "--report", os.path.join(home,
                 name + ".link.json")])
    return decl, (io.open(decl, encoding="utf-8").read()
                  if proc.returncode == 0 else ""), proc


def _sub_d(applied, idx, new_d):
    """把成品里第 idx 条（1 起）swim-link 的 path d 替换为 new_d。"""
    pat = re.compile(r'(<g class="swim-link"[^>]*><path d=")([^"]+)(")')
    hits = list(pat.finditer(applied))
    m = hits[idx - 1]
    return applied[:m.start(2)] + new_d + applied[m.end(2):]


def _n_ml(d):
    """attr_d 里的 M/L 拐点数（与探针 corners 口径对齐）。"""
    return len(re.findall(r'([ML])\s*(-?\d*\.?\d+)\s+(-?\d*\.?\d+)', d or ""))


def main():
    home = tempfile.mkdtemp(prefix="ybpf-link-c2-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)

    def derive(name, text):
        p = os.path.join(home, name)
        _write(p, text)
        return p

    # ── 0) 白盒：normalize 口径自检（T4 前置）——两串同形必须归一相等 ──
    check("0 _normalize_d('M10 10 L20 20')==_normalize_d(剥壳 serialize 形态)",
          pf._normalize_d("M10 10 L20 20")
          == pf._normalize_d(pf._c2_strip_d_shell('path("M 10 10 L 20 20")')),
          "%r vs %r" % (pf._normalize_d("M10 10 L20 20"),
                        pf._normalize_d(pf._c2_strip_d_shell(
                            'path("M 10 10 L 20 20")'))))
    check("0 尾零归一 190.70→190.7、10.00→10",
          pf._normalize_d("M190.70 10.00") == pf._normalize_d("M 190.7 10"),
          repr(pf._normalize_d("M190.70 10.00")))
    check("0 _c2_strip_d_shell 剥壳与 none 判定",
          pf._c2_strip_d_shell('path("M 1 2")') == "M 1 2"
          and pf._c2_strip_d_shell("none") == "none"
          and pf._c2_strip_d_shell(None) is None,
          repr(pf._c2_strip_d_shell('path("M 1 2")')))
    # 202 C3（T3/T2）：新纯函数白盒
    check("0 _c3_parse_px 剥 px／无单位／非法→None",
          pf._c3_parse_px("3px") == 3.0 and pf._c3_parse_px(" 2 ") == 2.0
          and pf._c3_parse_px("1.5PX") == 1.5 and pf._c3_parse_px("abc") is None
          and pf._c3_parse_px("") is None and pf._c3_parse_px(None) is None,
          repr(pf._c3_parse_px("3px")))
    _c3_it_ok = {"paths": [{"not_svg": False,
                            "corners": [{"x": 1.0, "y": 2.0}, {"x": 3.0, "y": 4.0}]}],
                 "markers": {"start": {"ref": None, "def": None},
                             "end": {"ref": "m1",
                                     "def": {"markerWidth": "60", "markerHeight": "60",
                                             "markerUnits": "userSpaceOnUse",
                                             "refX": "10", "refY": "6",
                                             "viewBox": None, "overflow": None,
                                             "orient": None, "content_bbox": None,
                                             "children_d": ["M0 0L60 60"]}}}}
    # 206 刀 4 白盒改造：_c3_marker_ink_boxes（统一墨迹盒，(boxes, unresolved)
    # 二元组）。框内 ref、orient 缺省 0°、内容 hull (0,0)-(60,60)、us=1：
    # 端点＝corners[-1]=(3,4)；盒＝(3,4)＋((0,0)-(10,6))..((60,60)-(10,6))
    # ＝(-7,-2)-(53,58)。
    _b, _u = pf._c3_marker_ink_boxes(_c3_it_ok, 3.0)
    check("0 _c3_marker_ink_boxes 框内 ref → 统一墨迹盒（ref 对齐端点、AABB）",
          _b == [(-7.0, -2.0, 53.0, 58.0)] and _u == [],
          "boxes=%r unresolved=%r" % (_b, _u))
    _c3_it_ghost = {"paths": [{"not_svg": False,
                               "corners": [{"x": 1.0, "y": 2.0}, {"x": 3.0, "y": 4.0}]}],
                    "markers": {"end": {"ref": "ghost", "def": None}}}
    _b2, _u2 = pf._c3_marker_ink_boxes(_c3_it_ghost, 3.0)
    check("0 _c3_marker_ink_boxes 引用失效→unresolved（fail closed）",
          _b2 == [] and len(_u2) == 1 and "ghost" in _u2[0],
          "boxes=%r unresolved=%r" % (_b2, _u2))
    # 206 刀 4：refY 超框（203 V5 形态）→ 统一墨迹盒随 ref 偏移
    #（us=1、内容 hull (0,0)-(36,36)、rp=(0,-40)、orient 缺省 0°）：
    # 盒＝端点(3,4)＋(0,40)-(36,76)＝(3,44)-(39,80)。
    _c3_it_esc = {"paths": [{"not_svg": False,
                             "corners": [{"x": 1.0, "y": 2.0}, {"x": 3.0, "y": 4.0}]}],
                  "markers": {"end": {"ref": "m2",
                                      "def": {"markerWidth": "36", "markerHeight": "36",
                                              "markerUnits": "userSpaceOnUse",
                                              "refX": "0", "refY": "-40",
                                              "viewBox": None, "overflow": None,
                                              "orient": None, "content_bbox": None,
                                              "children_d": ["M0 0L36 36"]}}}}
    _b3, _u3 = pf._c3_marker_ink_boxes(_c3_it_esc, 3.0)
    check("0 _c3_marker_ink_boxes refY 超框 → 墨迹盒随 ref 偏移",
          _b3 == [(3.0, 44.0, 39.0, 80.0)] and _u3 == [],
          "boxes=%r unresolved=%r" % (_b3, _u3))
    # 206 刀 4 P1 误伤修：px 后缀剥单位、缺省 markerHeight 走 SVG 默认 3
    #（"40px"→40.0、缺省→3.0、refY "5px"→5.0）。端点＝corners[-1]=(3,4)：
    # 内容 hull (0,0)-(40,3)、rp=(0,5)、盒＝(3,4)+(0,-5)..(40,-2)＝(3,-1)-(43,2)。
    _c3_it_px = {"paths": [{"not_svg": False,
                            "corners": [{"x": 1.0, "y": 2.0}, {"x": 3.0, "y": 4.0}]}],
                 "markers": {"end": {"ref": "m3",
                                     "def": {"markerWidth": "40px", "markerHeight": None,
                                             "markerUnits": "userSpaceOnUse",
                                             "refX": None, "refY": "5px",
                                             "viewBox": None, "overflow": None,
                                             "orient": None, "content_bbox": None,
                                             "children_d": ["M0 0H40V3"]}}}}
    _b4, _u4 = pf._c3_marker_ink_boxes(_c3_it_px, 3.0)
    check("0 _c3_marker_ink_boxes px 剥单位＋缺省 H=3（P1 修）→ 精确盒",
          _b4 == [(3.0, -1.0, 43.0, 2.0)] and _u4 == [],
          "boxes=%r unresolved=%r" % (_b4, _u4))

    # ── 1) 正件（dom 模式）：rc=0、link_mode=dom、对拍全 match ──
    decl, applied, proc = _apply(home, "c2_pos.html")
    check("1 link --apply 出成品 → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    png = os.path.join(home, "c2_pos.png")
    proc, pair = _render(decl, png, home)
    check("1 render 成品 → rc=0", proc.returncode == 0 and os.path.isfile(png),
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep, _pr = _gate(png, decl, pair, home, "rep_pos.json")
    check("1 正件 gate → rc=0 且 fails 空", rc == 0 and not (rep or {}).get("fails"),
          _fails_json(rep))
    check("1 link_mode=dom", (rep or {}).get("link_mode") == "dom",
          repr((rep or {}).get("link_mode")))
    check("1 link_source 仍带出（caps 六段）",
          isinstance((rep or {}).get("link_source"), dict)
          and (rep or {}).get("link_source", {}).get("caps")
          == ["vt", "foot", "geom", "gap", "vis", "link"],
          json.dumps((rep or {}).get("link_source", {}).get("caps")))
    gs = (rep or {}).get("link_geometry_source")
    check("1 link_geometry_source 已随 C3 删除（报告不带该字段）",
          gs is None, repr(gs))
    links = ((rep or {}).get("link_source") or {}).get("links") or []
    n_ml = [_n_ml((it.get("paths") or [{}])[0].get("attr_d"))
            for it in links if it.get("paths")]
    n_cor = [len(it["paths"][0].get("corners") or [])
             for it in links if it.get("paths")]
    check("1 corners 与 attr_d 拐点数逐条相等（数量随布线段数，不预设）",
          len(n_ml) == 3 and n_ml == n_cor and all(v >= 2 for v in n_ml),
          "ml=%r cor=%r" % (n_ml, n_cor))
    check("1 corners 起点即 attr_d 首 M 点（client 换算后）",
          all(abs(c[0]["x"] - p[0]["x"]) < 1.5 and abs(c[0]["y"] - p[0]["y"]) < 1.5
              for c, p in [(links[i]["paths"][0]["corners"],
                            links[i]["paths"][0]["points"]) for i in range(len(links))]),
          json.dumps([[c[0], p[0]] for c, p in
                      [(links[i]["paths"][0]["corners"],
                        links[i]["paths"][0]["points"])
                       for i in range(len(links))]])[:160])
    check("1 points 仍在（C1 字段保留）",
          all(len(it["paths"][0].get("points") or []) >= 2 for it in links),
          json.dumps([len(it["paths"][0].get("points") or []) for it in links]))
    items = (gs or {}).get("items") or []
    check("1 对拍 items 已随 C3 删除（items 空）",
          items == [], json.dumps(items)[:100])
    print("INFO  1 本夹具 checks=%d（三条连接形态；工单 §六-1 的 check 总数 53 "
          "以真母版端到端六线件为准，见第 10 段）"
          % len((rep or {}).get("checks", [])))

    # ── 2) d_invalid：前缀垃圾 d → computed_d=none ──
    decl2 = derive("2_invalid.html", _sub_d(applied, 1, "~ M10 10 L20 20"))
    png2 = os.path.join(home, "2_invalid.png")
    proc, pair2 = _render(decl2, png2, home)
    check("2 构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep2, _pr = _gate(png2, decl2, pair2, home, "rep_2.json")
    f2 = (rep2 or {}).get("fails", [])
    check("2 gate → rc=1 且恰一条 d_invalid", rc == 1 and len(f2) == 1
          and "E_LINK_DECL detail=d_invalid" in f2[0],
          _fails_json(rep2))
    check("2 link_mode 仍 dom", (rep2 or {}).get("link_mode") == "dom",
          repr((rep2 or {}).get("link_mode")))

    # ── 3) d_repaired：尾悬 L（浏览器修复；命中即止不与 degenerate 同报）──
    decl3 = derive("3_repaired.html", _sub_d(applied, 1, "M100 100 L"))
    png3 = os.path.join(home, "3_repaired.png")
    proc, pair3 = _render(decl3, png3, home)
    check("3 构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep3, _pr = _gate(png3, decl3, pair3, home, "rep_3.json")
    f3 = (rep3 or {}).get("fails", [])
    check("3 gate → rc=1 且恰一条 d_repaired（无 degenerate 同报）",
          rc == 1 and len(f3) == 1
          and "E_LINK_DECL detail=d_repaired" in f3[0]
          and not any("d_degenerate" in x for x in f3),
          _fails_json(rep3))

    # ── 4) d_degenerate：合法零长 d ──
    decl4 = derive("4_degenerate.html", _sub_d(applied, 1, "M100 100 L100 100"))
    png4 = os.path.join(home, "4_degenerate.png")
    proc, pair4 = _render(decl4, png4, home)
    check("4 构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep4, _pr = _gate(png4, decl4, pair4, home, "rep_4.json")
    f4 = (rep4 or {}).get("fails", [])
    check("4 gate → rc=1 且恰一条 d_degenerate",
          rc == 1 and len(f4) == 1
          and "E_LINK_DECL detail=d_degenerate" in f4[0],
          _fails_json(rep4))

    # ── 5) not_svg：foreign-content 破出件（唯一 key：a1→b2 新连接），同页正常连接照常 ──
    # 注意：破出条的四元组必须与正常条不同（LINK map/VIS map 均按四元组 setdefault
    # 首条——同 key 破出条会被正常条遮蔽，P3 红无从触发；196 防遮蔽口径＝独立
    # key 的破出件才测得到「破出不报废」）。a1→b2 handoff：异 lane 且 to.col>
    # from.col，kind/refs/structure 判全过，sig 现算 → 唯一红根因＝not_svg。
    sig52 = pf._link_sig("a1", "b2", "handoff")
    cnt_m = re.search(r'data-link-count="(\d+)"', applied)
    n0 = cnt_m.group(1) if cnt_m else "3"
    broken = ('<svg aria-hidden="true"><p><g class="swim-link" data-from="a1"'
              ' data-to="b2" data-kind="handoff" data-link-sig="' + sig52 + '">'
              '<path d="M 100 100 L 200 100" fill="none"/></g></p></svg>')
    foreign_html = applied.replace(
        'data-link-count="%s"' % n0, 'data-link-count="%d"' % (int(n0) + 1), 1
    ).replace("</svg>", "  " + broken + "\n  </svg>", 1)
    decl5 = derive("5_not_svg.html", foreign_html)
    png5 = os.path.join(home, "5_not_svg.png")
    proc, pair5 = _render(decl5, png5, home)
    check("5 破出件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep5, _pr = _gate(png5, decl5, pair5, home, "rep_5.json")
    f5 = (rep5 or {}).get("fails", [])
    check("5 gate → rc=1 且恰一条 E_LINK_NOT_SVG",
          rc == 1 and len(f5) == 1 and "E_LINK_NOT_SVG" in f5[0],
          _fails_json(rep5))
    gls5 = ((rep5 or {}).get("link_source") or {}).get("links") or []
    check("5 破出条 not_svg=true 且正常条≥3 照常采",
          sum(1 for it in gls5 if it.get("not_svg") is True) == 1
          and sum(1 for it in gls5 if it.get("not_svg") is False) >= 3,
          json.dumps([it.get("not_svg") for it in gls5]))

    # ── 6) tamper：hook native → E_DOM_TAMPER（C1 记录、C2 接红）──
    hook_tamper = ('<script>(function(){var p=SVGGraphicsElement.prototype;'
                   'var orig=p.getScreenCTM;'
                   'p.getScreenCTM=function(){return orig.apply(this,arguments);};'
                   'p.getScreenCTM.toString=function(){return "function () { [native code] }";};'
                   'Object.defineProperty(p.getScreenCTM,"name",{value:"getScreenCTM"});'
                   '})();</script>')
    decl6 = derive("6_tamper.html", applied.replace(
        "</head>", hook_tamper + "</head>", 1))
    png6 = os.path.join(home, "6_tamper.png")
    proc, pair6 = _render(decl6, png6, home)
    check("6 构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep6, _pr = _gate(png6, decl6, pair6, home, "rep_6.json")
    f6 = (rep6 or {}).get("fails", [])
    check("6 gate → rc=1 且恰一条 E_DOM_TAMPER",
          rc == 1 and len(f6) == 1 and "E_DOM_TAMPER" in f6[0],
          _fails_json(rep6))
    check("6 tamper 触发时无 count_mismatch 连报（几何判定整体停）",
          not any("count_mismatch" in x for x in f6), _fails_json(rep6))
    check("6 LINK 原始数据仍在 link_source（native_ok=false 留复核）",
          ((rep6 or {}).get("link_source") or {}).get("native_ok") is False,
          repr(((rep6 or {}).get("link_source") or {}).get("native_ok")))

    # ── 7) dom 权威红（T6 核心红路径；202 C3：原第 7 项「对拍不红」前提已随
    # 对拍字段删除而不存在，用例整段删，原 7b 保留并去掉对拍表述）──
    # 构造＝把 a1→b4 的 d 换成「a1 行中心 y 上横穿卡 a2」的段（无 transform，
    # 浏览器与源码同位）→ 浏览器 corners 压 a2 → rc=1、判词带
    # 「几何权威＝浏览器 LINK corners」。工法：d 替换不走 style 属性（196
    # 白名单连坐，201 首跑实抓）；只动 path d 属白名单内。
    m74 = re.search(r'<g class="swim-link" data-from="a1"[^>]*><path d="([^"]+)"',
                    applied)
    o_d = m74.group(1) if m74 else "M 100 100 L 200 100"
    # 210 补充单 B 族：原 cross_d（自 a1 起点右伸 500px 即断）P1 不入 b4 声明卡，
    # 209 §五.2 端点绑定后必红 endpoint_off_card。改签为「P0 贴 a1 右缘出、
    # P1 自 b4 上缘入、中段拦腰穿 b2」的正交折线——坐标全从 link --apply 的
    # 实际路由取（不写死像素；apply 产 M/L 折线）。
    _pt = [(float(_x), float(_y)) for _m, _x, _y in re.findall(
        r'(M|L)\s*(-?[\d.]+)\s+(-?[\d.]+)', o_d)]
    _m73 = re.search(r'<g class="swim-link" data-from="a2"[^>]*><path d="([^"]+)"',
                     applied)
    _pt73 = [(float(_x), float(_y)) for _m, _x, _y in re.findall(
        r'(M|L)\s*(-?[\d.]+)\s+(-?[\d.]+)', _m73.group(1))]
    _p0, _p1 = _pt[0], _pt[-1]
    _stub_x = _pt[1][0]            # a1 右缘外的出线 stub
    _chan_y = _pt[2][1]            # 两 lane 之间的约定通道
    _b_cy = _pt73[-1][1]           # b 道卡行中心（b3 入卡点 y）
    _mid_x = _pt73[0][0] - 10.0    # 列 2 右缘内折返，不越入 b3
    cross_d = ("M %g %g L %g %g L %g %g L %g %g L %g %g L %g %g L %g %g"
               % (_p0[0], _p0[1], _stub_x, _p0[1], _stub_x, _b_cy,
                  _mid_x, _b_cy, _mid_x, _chan_y, _p1[0], _chan_y,
                  _p1[0], _p1[1]))
    # 202 C3 三跑实抓：同源 marker 盒先于 corners 段判定（盒 r=csw×10/2=15 从
    # 线起点伸进 a2）——第 7 项要验的是 corners 段权威判词，构造件把三条
    # marker-end 全删（白名单允许缺失；11a 另用原版验 marker 同源盒面），
    # 让 corners 段成为唯一判定面。
    decl7b = derive("7b_domhit.html",
                    _sub_d(applied, 2, cross_d).replace(
                        ' marker-end="url(#linkMarker)"', ''))
    png7b = os.path.join(home, "7b_domhit.png")
    proc, pair7b = _render(decl7b, png7b, home)
    check("7 构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep7b, _pr = _gate(png7b, decl7b, pair7b, home, "rep_7b.json")
    f7b = (rep7b or {}).get("fails", [])
    check("7 gate → rc=1 且恰一条 E_LINK_OVERLAP（几何权威＝浏览器 corners）",
          rc == 1 and len(f7b) == 1 and "E_LINK_OVERLAP" in f7b[0]
          and "几何权威＝浏览器 LINK corners" in f7b[0],
          _fails_json(rep7b))

    # ── 8) legacy 切换：hook 过滤 caps 的 link → legacy_source 走源码 ──
    decl8 = derive("8_legacy.html", applied.replace(
        "</head>", (HOOK_TPL % '"legacy"') + "</head>", 1))
    png8 = os.path.join(home, "8_legacy.png")
    proc, pair8 = _render(decl8, png8, home)
    check("8 构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep8, _pr = _gate(png8, decl8, pair8, home, "rep_8.json")
    # 206 刀 3 授权改期望（绿→红）：源码有容器而页内脚本把 caps 的 link 摘掉
    # ＝205 B5d 同款静默降级攻击——caps 源码侧裁决后必须 E_LINK_CAPS_MISSING
    # 红，禁静默降级 legacy（202 时代把这类当"旧探针"放行，206 收口）。
    check("8 gate → rc=1 且 fails 含 E_LINK_CAPS_MISSING（摘 caps＝红）",
          rc == 1 and any("E_LINK_CAPS_MISSING" in x for x in (rep8 or {}).get("fails", [])),
          _fails_json(rep8))
    check("8 link_mode=legacy_source（名义模式；红由 CAPS_MISSING 承载）",
          (rep8 or {}).get("link_mode") == "legacy_source",
          repr((rep8 or {}).get("link_mode")))
    check("8 link_geometry_source 已随 C3 删除（legacy 也不带该字段）",
          (rep8 or {}).get("link_geometry_source") is None,
          repr((rep8 or {}).get("link_geometry_source")))
    # 208 刀3 授权变更（工单 §六-2）：停机兑现后几何判项与 VIS 不再执行——
    # link.* 只剩 link.geometry（CAPS 主红）＋link.dup_node（源码侧结构闸）。
    check("8 link.* 判项数=2（CAPS 主红＋dup_node；停机兑现后次级判项不执行，208 刀3 授权）",
          len([c for c in (rep8 or {}).get("checks", [])
               if str(c.get("name", "")).startswith("link.")]) == 2,
          repr(len([c for c in (rep8 or {}).get("checks", [])
                    if str(c.get("name", "")).startswith("link.")])))
    print("INFO  8 本夹具 checks=%d（同第 1 项夹具形态；53 以真母版六线件为准）"
          % len((rep8 or {}).get("checks", [])))

    # ── 9) 探针缺失：hook 只删 links（caps 仍含 link）→ E_LINK_PROBE_ABSENT ──
    decl9 = derive("9_probe_absent.html", applied.replace(
        "</head>", (HOOK_TPL % '"nolinks"') + "</head>", 1))
    png9 = os.path.join(home, "9_probe_absent.png")
    proc, pair9 = _render(decl9, png9, home)
    check("9 构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep9, _pr = _gate(png9, decl9, pair9, home, "rep_9.json")
    f9 = (rep9 or {}).get("fails", [])
    check("9 gate → rc=1 且恰一条 E_LINK_PROBE_ABSENT",
          rc == 1 and len(f9) == 1 and "E_LINK_PROBE_ABSENT" in f9[0],
          _fails_json(rep9))
    check("9 link_mode 仍 dom（caps 声明了 link）",
          (rep9 or {}).get("link_mode") == "dom",
          repr((rep9 or {}).get("link_mode")))

    # ── 10) 真母版端到端（templates/swimlane-cn 真件六线）——工单 §六-1 的
    # check 总数 65（210 刀2 每声明 P0/P1 +2）与 §七-4「dom 模式、对拍全 match、
    # 零误伤」在此覆盖 ──
    tpl = io.open(os.path.join(ROOT, "templates", "swimlane-cn.html"),
                  encoding="utf-8").read()
    e2e = tpl.replace(
        "TODO 项目名 · 谁在什么时候做什么", "201 C2 端到端 · 谁在什么时候做什么")
    e2e = re.sub(r'<div class="lanes">.*?<div class="lane">',
                 '<div class="lanes">'
                 '<div class="lane">', e2e, count=1, flags=re.S)
    # node 名按真格位（道,列）挂——按出现顺序挂会被骨架空格错位（200 C1 教训②）。
    _lane_spans = list(re.finditer(
        r'<div class="lane">.*?(?=<div class="lane">|<div class="foot">)',
        e2e, flags=re.S))
    _fixed = e2e
    for _li, _span in enumerate(_lane_spans):
        _ln = "abcd"[_li]
        _ci = [0]

        def _cb(m):
            if m.group(1):
                _ci[0] += 1
                return m.group(1)
            return m.group(2) + (' data-node="%s%d"' % (_ln, _ci[0]))

        _new_lane = re.sub(r'(<div class="lcell">)|(<div class="act[^"]*")',
                           _cb, _span.group(0))
        _fixed = _fixed.replace(_span.group(0), _new_lane, 1)
    e2e = _fixed
    svg_block = (
        '<svg class="swim-links" aria-hidden="true">'
        '<defs><marker id="linkMarker" viewBox="0 0 12 12" refX="10" refY="6"'
        ' markerWidth="10" markerHeight="10" orient="auto-start-reverse">'
        '<path d="M1 1L11 6L1 11" fill="none" stroke="#191814"'
        ' stroke-width="2"/></marker></defs>'
        '<g class="swim-link" data-from="a1" data-to="b4" data-kind="handoff"></g>'
        '<g class="swim-link" data-from="b2" data-to="c4" data-kind="handoff"></g>'
        '<g class="swim-link" data-from="a3" data-to="b3" data-kind="parallel"></g>'
        '<g class="swim-link" data-from="a5" data-to="c5" data-kind="parallel"></g>'
        '<g class="swim-link" data-from="c5" data-to="b2" data-kind="back"></g>'
        '<g class="swim-link" data-from="d3" data-to="a1" data-kind="back"></g>'
        "</svg>")
    # 210 补充单 B 族：容器必须进 .lanes 内（209 §五.2 端点绑定）——原锚在
    # .foot 前＝.lanes 外，svg 原点落 body，连线整体偏、P0/P1 不落声明卡。
    # 母版 .lanes 收尾后接 .motto，改锚到该收尾 div 前（母版 CRLF 首跑教训①）。
    e2e = re.sub(r'(</div>\s*<div class="motto">)',
                 lambda m: svg_block + "\n" + m.group(1), e2e, count=1)
    e2e = e2e.replace(
        ".foot{margin-top:auto;display:flex;gap:24px;padding-top:44px}",
        ".foot{margin-top:auto;display:flex;gap:24px;padding-top:44px}\n"
        ".swim-links{position:absolute;inset:0;width:100%;height:100%;"
        "pointer-events:none;z-index:3}\n"
        ".swim-link path{fill:none;stroke:#191814;stroke-width:3}\n"
        '.swim-link[data-kind="back"] path{stroke-dasharray:10 8}', 1)
    epath = os.path.join(home, "10_e2e.html")
    _write(epath, e2e)
    proc = _run(["link", epath, "--apply", "--report",
                 os.path.join(home, "10_link.json")])
    check("10 真母版 link --apply → rc=0（六线全 routed）",
          proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[:160])
    epng = os.path.join(home, "10_e2e.png")
    epair = epng + ".pair.json"
    proc = _run(["render", epath, epng,
                 "--canvas=2400x1700", "--template=swimlane-cn",
                 "--pair", epair])
    check("10 真母版 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, erep, _pr = _gate(epng, epath, epair, home, "rep_10.json")
    els = (erep or {}).get("link_source")
    check("10 真母版 gate → rc=0、fails=[]、link_mode=dom（dom 模式零误伤）",
          rc == 0 and not (erep or {}).get("fails")
          and (erep or {}).get("link_mode") == "dom",
          json.dumps((erep or {}).get("fails"), ensure_ascii=False)[:200])
    check("10 check 总数=53（绿态无 P0/P1 失败条目；210 红态曾 65＝53＋6×2）",
          len((erep or {}).get("checks", [])) == BASE_CHECKS,
          repr(len((erep or {}).get("checks", []))))
    check("10 link_geometry_source 已随 C3 删除（真母版报告不带）",
          (erep or {}).get("link_geometry_source") is None,
          repr((erep or {}).get("link_geometry_source")))
    e_links = (els or {}).get("links") or []
    e_ml = [_n_ml((it.get("paths") or [{}])[0].get("attr_d"))
            for it in e_links if it.get("paths")]
    e_cor = [len(it["paths"][0].get("corners") or [])
             for it in e_links if it.get("paths")]
    check("10 六线 corners 与 attr_d 拐点数逐条相等、points 非空",
          len(e_links) == 6 and e_ml == e_cor and all(v >= 2 for v in e_cor)
          and all(len(it["paths"][0].get("points") or []) >= 2
                  for it in e_links),
          "ml=%r cor=%r" % (e_ml, e_cor))

    # ── 11) 同源 marker（202 C3 新）：60×60 userSpaceOnUse 端点盒压卡 → 红
    # （同源措辞）；引用失效（def=null）→ marker_unresolved。gate_link_checks
    # 8d/8f 已在 CLI 层覆盖，此处按 202 工单 §七「择一补强」补自有覆盖。
    decl11a = derive("11_marker_big.html", applied.replace(
        'markerWidth="10" markerHeight="10"',
        'markerWidth="60" markerHeight="60" markerUnits="userSpaceOnUse"', 1))
    png11a = os.path.join(home, "11_marker_big.png")
    proc, pair11a = _render(decl11a, png11a, home)
    check("11a 大 marker 构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep11a, _pr = _gate(png11a, decl11a, pair11a, home, "rep_11a.json")
    f11a = (rep11a or {}).get("fails", [])
    # 206 刀 4 授权改码：统一墨迹盒后 marker 红归 E_LINK_MARKER_OVERFLOW
    check("11a gate → rc=1 且 fails 含 E_LINK_MARKER_OVERFLOW（marker 墨迹盒）",
          rc == 1 and any("E_LINK_MARKER_OVERFLOW" in x for x in f11a),
          _fails_json(rep11a))
    decl11b = derive("11_marker_ghost.html", applied.replace(
        'marker-end="url(#linkMarker)"', 'marker-end="url(#ghostMk)"', 1))
    png11b = os.path.join(home, "11_marker_ghost.png")
    proc, pair11b = _render(decl11b, png11b, home)
    check("11b 引用失效构造件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep11b, _pr = _gate(png11b, decl11b, pair11b, home, "rep_11b.json")
    f11b = (rep11b or {}).get("fails", [])
    check("11b gate → rc=1 且 fails 含 E_LINK_DECL detail=marker_unresolved",
          rc == 1 and any("E_LINK_DECL detail=marker_unresolved" in x
                          for x in f11b),
          _fails_json(rep11b))

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（C3 收口改造全过：正件 dom 无对拍字段／d 三档互斥/"
          "not_svg 不连坐/tamper 接红/dom 权威红/legacy 走源码/探针缺失停机/"
          "同源 marker 盒两场景）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
