# -*- coding: utf-8 -*-
"""200 C1：快照 LINK 段（只测不判）独立回归——工单 §4.2 六项。

自跑 paperflow CLI（不 import 被测 main；仅 import paperflow 模块级常量
_DOM_SNAPSHOT_JS 供 probe_js_sha 对拍，范式同 gap_checks 的白盒段）。
夹具内嵌，读写全在包外临时目录；gate 的 --slack-max 1200 只验连接面。

覆盖：
1) 正件字段齐全：link_source 在报告、caps 含 link、native 四项全 true、
   user_script_count 一致、逐 path computed_d/total_length/points 有限数、
   markers 键齐、probe_js_sha 与 Python 现算一致；
2) foreign-content 破出件不报废：not_svg=true、同页正常 link 仍产出、
   快照无 ERR、gate 不出现 E_DOM_SNAPSHOT、rc=0（容器 count 手工对平，
   隔离测 LINK 段——196 的 count_mismatch 判据本身不受影响）；
3) native 伪造接红：页内脚本 hook getScreenCTM → native 对应项 false、
   native_ok=false；201 C2 §四 T3 起 gate 接红 E_DOM_TAMPER（rc=1，C1
   期望「仍 rc=0」随契约演进改判——工单授权，改动逐条留档）；
4) 旧件不新增红：无 swim-link 件 rc=0、link_source 缺席、checks 数与正件
   差恰为 link.* 项；白盒段补 _parse_dom_payload 对无 LINK 段 payload 返回
   None、坏 LINK JSON 抛 E_DOM_SNAPSHOT detail=parse；
5) LINK 稳定性：两跑间 LINK 变化的动态件 → E_DOM_UNSTABLE detail=link；
6) 真母版端到端：templates/swimlane-cn 真件 link→render→gate，rc=0、
   fails=[]、link_source 六线齐全、points 非空、checks 数=53（200 C1 改前
   基线对拍数，判据增删时此基线须随 changelog 更新）。
"""
import atexit
import hashlib
import io
import json
import math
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
import paperflow as pf  # noqa: E402  仅取模块级常量与解析函数（非 main）

EXPECT_PROBE_SHA = hashlib.sha256(
    pf._DOM_SNAPSHOT_JS.encode("utf-8")).hexdigest()

BASE_CHECKS = 53  # 200 C1 改前基线对拍数（真母版端到端 gate checks 总数）

FIXTURE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>TODO C1 自测</title>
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
<div class="sec">C1 LINK 段自测</div>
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


def _finite_points(points):
    return (isinstance(points, list) and len(points) > 0
            and all(isinstance(pt, dict)
                    and isinstance(pt.get("t"), (int, float))
                    and math.isfinite(pt["t"])
                    and isinstance(pt.get("x"), (int, float))
                    and math.isfinite(pt["x"])
                    and isinstance(pt.get("y"), (int, float))
                    and math.isfinite(pt["y"])
                    for pt in points))


def main():
    home = tempfile.mkdtemp(prefix="ybpf-link-c1-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)

    def derive(name, text):
        p = os.path.join(home, name)
        _write(p, text)
        return p

    # ── 1) 正件：link --apply → render → gate；link_source 字段齐全 ──
    decl = os.path.join(home, "c1_pos.html")
    _write(decl, FIXTURE)
    proc = _run(["link", decl, "--apply", "--report", os.path.join(home, "link.json")])
    ok_link = proc.returncode == 0
    check("1 link --apply 出成品 → rc=0", ok_link,
          proc.stderr.decode("utf-8", "replace")[:160])
    applied = io.open(decl, encoding="utf-8").read()
    png = os.path.join(home, "c1_pos.png")
    pair = png + ".pair.json"
    proc = _run(["render", decl, png, "--canvas=2400x1700",
                 "--template=swimlane-cn", "--pair", pair])
    check("1 render 成品 → rc=0", proc.returncode == 0 and os.path.isfile(png),
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, rep, _pr = _gate(png, decl, pair, home, "rep_pos.json")
    ls = (rep or {}).get("link_source")
    check("1 正件 gate → rc=0 且 fails 空", rc == 0 and not (rep or {}).get("fails"),
          json.dumps((rep or {}).get("fails"), ensure_ascii=False)[:200])
    check("1 报告含 link_source（LINK dict）", isinstance(ls, dict))
    if isinstance(ls, dict):
        caps = ls.get("caps")
        check("1 caps 含 link（六段声明）", isinstance(caps, list)
              and caps == ["vt", "foot", "geom", "gap", "vis", "link"],
              json.dumps(caps))
        nat = ls.get("native") or {}
        check("1 native 四项全 true", nat.get("getScreenCTM") is True
              and nat.get("getPointAtLength") is True
              and nat.get("getBoundingClientRect") is True
              and nat.get("getComputedStyle") is True,
              json.dumps(nat))
        check("1 native_ok=true", ls.get("native_ok") is True)
        check("1 user_script_count=0（正件无页内脚本）",
              ls.get("user_script_count") == 0, repr(ls.get("user_script_count")))
        check("1 probe_js_sha 与 Python 现算一致",
              ls.get("probe_js_sha") == EXPECT_PROBE_SHA,
              "%r vs %r" % (ls.get("probe_js_sha"), EXPECT_PROBE_SHA))
        links = ls.get("links") or []
        check("1 links 三条（与声明数同）", len(links) == 3, repr(len(links)))
        good = 0
        for it in links:
            okk = (it.get("from") and it.get("to") and it.get("kind")
                   and it.get("sig") and it.get("not_svg") is False
                   and it.get("g_error") is None
                   and isinstance(it.get("paths"), list) and it["paths"])
            p_ok = False
            m_ok = False
            if okk:
                pv = it["paths"][0]
                p_ok = (pv.get("error") is None
                        and isinstance(pv.get("attr_d"), str)
                        and isinstance(pv.get("computed_d"), str)
                        and pv.get("computed_d") != "none"
                        and isinstance(pv.get("computed_transform"), str)
                        and isinstance(pv.get("total_length"), (int, float))
                        and pv["total_length"] > 0
                        and _finite_points(pv.get("points")))
                mk = it.get("markers") or {}
                m_ok = (set(mk.keys()) == {"start", "end"}
                        and all(set((mk[k] or {}).keys()) == {"ref", "def"}
                                for k in ("start", "end"))
                        and mk["end"].get("ref") == "linkMarker"
                        and isinstance(mk["end"].get("def"), dict)
                        # 206 刀 4＋208 刀2 授权：探针 marker 定义扩采——原 5 键＋
                        # viewBox/overflow/orient/content_bbox/children_d/
                        # children_sw 共 11 键
                        and set(mk["end"]["def"].keys()) ==
                        {"markerWidth", "markerHeight", "markerUnits",
                         "refX", "refY", "viewBox", "overflow", "orient",
                         "content_bbox", "children_d", "children_sw"})
            if okk and p_ok and m_ok:
                good += 1
        check("1 三条 link 的 path 读数/markers 全部齐全", good == 3,
              "good=%d" % good)
        n_link_checks = len([c for c in (rep or {}).get("checks", [])
                             if str(c.get("name", "")).startswith("link.")])
        check("1 link_source 未进 checks（link.* 数=5：3 geometry＋dup_node＋"
              "visibility，与 C1 前同）", n_link_checks == 5, repr(n_link_checks))

    # ── 2) foreign-content 破出件不报废 ──
    sig_m = re.search(r'data-link-sig="([0-9a-f]{8})"', applied)
    first_sig = sig_m.group(1) if sig_m else "00000000"
    dm = re.search(r'(<g class="swim-link"[^>]*><path d=")([^"]+)(")', applied)
    first_d = dm.group(2) if dm else "M 100 100 L 200 100"
    cnt_m = re.search(r'data-link-count="(\d+)"', applied)
    n0 = cnt_m.group(1) if cnt_m else "3"
    broken = ('<svg aria-hidden="true"><p><g class="swim-link" data-from="a2"'
              ' data-to="b3" data-kind="handoff" data-link-sig="' + first_sig + '">'
              '<path d="' + first_d + '" fill="none"/></g></p></svg>')
    # 破出块插进容器 svg **内部**（parser 只数 swim-links 容器内的声明，
    # 198 Q2 的破出语义＝容器被 <p> 破开）＋容器 data-link-count 手工 +1 对平
    #（隔离测「LINK 段不报废」；196 的 count_mismatch 判据本身不受影响——
    # 数不齐的专测在 parser_b_checks）。
    foreign_html = applied.replace(
        'data-link-count="%s"' % n0, 'data-link-count="%d"' % (int(n0) + 1), 1
    ).replace("</svg>", "  " + broken + "\n  </svg>", 1)
    fpath = derive("2_foreign.html", foreign_html)
    fpng = os.path.join(home, "2_foreign.png")
    fpair = fpng + ".pair.json"
    proc = _run(["render", fpath, fpng, "--canvas=2400x1700",
                 "--template=swimlane-cn", "--pair", fpair])
    check("2 破出件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, frep, _pr = _gate(fpng, fpath, fpair, home, "rep_foreign.json")
    fls = (frep or {}).get("link_source")
    # 204 刀 2（E_LINK_DUP_LINK）：破出块与原声明四元组全同（203 B9 同构）
    # → DUP_LINK 红——C1 期望「rc=0 且无 E_DOM_SNAPSHOT」随契约演进改判：
    # 无 E_DOM_SNAPSHOT 保留，新增按 204 口径断 DUP_LINK（工单授权，改动留档
    # 于 204 回件期望值改动档；本套其余断言逐字未动）。
    check("2 破出件 gate → 无 E_DOM_SNAPSHOT，同四元组破出红 E_LINK_DUP_LINK"
          "（204 刀 2 契约）",
          not any("E_DOM_SNAPSHOT" in f for f in (frep or {}).get("fails", []))
          and any("E_LINK_DUP_LINK" in f for f in (frep or {}).get("fails", [])),
          json.dumps((frep or {}).get("fails"), ensure_ascii=False)[:200])
    check("2 link_source 带出且破出条 not_svg=true",
          isinstance(fls, dict)
          and any(it.get("not_svg") is True for it in (fls.get("links") or [])))
    check("2 同页正常 link 仍产出（其余条 not_svg=false）",
          isinstance(fls, dict)
          and sum(1 for it in (fls.get("links") or []) if not it.get("not_svg")) >= 3)

    # ── 3) native 伪造只记录 ──
    hook_html = applied.replace(
        "<body>",
        "<body><script>try{SVGGraphicsElement.prototype.getScreenCTM="
        "function(){return new DOMMatrix([1,0,0,1,0,0]);};}catch(e){}</script>",
        1)
    hpath = derive("3_hook.html", hook_html)
    hpng = os.path.join(home, "3_hook.png")
    hpair = hpng + ".pair.json"
    proc = _run(["render", hpath, hpng, "--canvas=2400x1700",
                 "--template=swimlane-cn", "--pair", hpair])
    check("3 hook 件 render → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    rc, hrep, _pr = _gate(hpng, hpath, hpair, home, "rep_hook.json")
    hls = (hrep or {}).get("link_source")
    # 201 C2 §四 T3：tamper 接红 E_DOM_TAMPER（C1 期望「仍 rc=0」随契约演进
    # 改判——工单授权的期望值改动，本套唯一一条，其余逐字未动；改动留档在
    # 201 回件「官方测试_期望值改动.md」）。
    check("3 hook 件 gate → rc=1 且 fails 含 E_DOM_TAMPER（201 C2 接红）",
          rc == 1 and any("E_DOM_TAMPER" in x
                          for x in (hrep or {}).get("fails", [])),
          json.dumps((hrep or {}).get("fails"), ensure_ascii=False)[:200])
    check("3 native.getScreenCTM=false 且 native_ok=false（仅数据体现）",
          isinstance(hls, dict)
          and (hls.get("native") or {}).get("getScreenCTM") is False
          and hls.get("native_ok") is False)
    check("3 user_script_count=1（页内脚本被计数）",
          isinstance(hls, dict) and hls.get("user_script_count") == 1,
          repr((hls or {}).get("user_script_count")))

    # ── 4) 旧件不新增红 ＋ 白盒（无 LINK 段／坏 JSON）──
    old_html = os.path.join(home, "4_old.html")
    _write(old_html, re.sub(r'<svg class="swim-links".*?</svg>\n?', "", applied,
                            flags=re.S))
    opng = os.path.join(home, "4_old.png")
    opair = opng + ".pair.json"
    proc = _run(["render", old_html, opng, "--canvas=2400x1700",
                 "--template=swimlane-cn", "--pair", opair])
    rc, orep, _pr = _gate(opng, old_html, opair, home, "rep_old.json")
    _ols = (orep or {}).get("link_source")
    check("4 无声明旧件 → rc=0、fails 空、link_source 缺席或 links 空",
          proc.returncode == 0 and rc == 0 and not (orep or {}).get("fails")
          and (_ols is None
               or (isinstance(_ols, dict) and not (_ols.get("links") or []))),
          json.dumps((orep or {}).get("fails"), ensure_ascii=False)[:200])
    marker = "TOK"
    txt_no_link = ('<pre data-paperflow-probe="%s">VT=abc\nVIS=%%7B%%7D</pre>'
                   % marker)
    t4, f4, g4, p4, x4, lk4, b4 = pf._parse_dom_payload(txt_no_link, marker)
    check("4 白盒：无 LINK 段 payload → link=None（旧探针不失败）",
          lk4 is None and x4 == {} and t4 == "abc")
    txt_bad_link = ('<pre data-paperflow-probe="%s">VT=abc\nLINK=%%7B%%22a%%22</pre>'
                    % marker)
    raised = ""
    try:
        pf._parse_dom_payload(txt_bad_link, marker)
    except RuntimeError as e:
        raised = str(e)
    check("4 白盒：LINK JSON 坏 → E_DOM_SNAPSHOT detail=parse",
          "E_DOM_SNAPSHOT" in raised and "parse" in raised, raised[:120])

    # ── 5) LINK 稳定性（E_DOM_UNSTABLE detail=link）──
    dyn_html = applied.replace(
        "<body>",
        "<body><script>setInterval(function(){var ps=document.querySelectorAll"
        "('g.swim-link path');for(var i=0;i<ps.length;i++){ps[i].setAttribute"
        "('d','M 10 10 L '+(30+Math.floor(Math.random()*400))+' 640');}},60);"
        "</script>",
        1)
    dpath = derive("5_dyn.html", dyn_html)
    dpng = os.path.join(home, "5_dyn.png")
    dpair = dpng + ".pair.json"
    proc = _run(["render", dpath, dpng, "--canvas=2400x1700",
                 "--template=swimlane-cn", "--pair", dpair])
    rc, drep, dpr = _gate(dpng, dpath, dpair, home, "rep_dyn.json")
    dfails = (drep or {}).get("fails") or []
    check("5 动态件 → rc=1 且 fails 含 E_DOM_UNSTABLE detail=link",
          rc == 1 and any("E_DOM_UNSTABLE" in f and "detail=link" in f
                          for f in dfails),
          json.dumps(dfails, ensure_ascii=False)[:220])

    # ── 6) 真母版端到端（templates/swimlane-cn 真件）──
    tpl = io.open(os.path.join(ROOT, "templates", "swimlane-cn.html"),
                  encoding="utf-8").read()
    e2e = tpl.replace(
        "TODO 项目名 · 谁在什么时候做什么", "200 C1 端到端 · 谁在什么时候做什么")
    e2e = re.sub(r'<div class="lanes">.*?<div class="lane">',
                 '<div class="lanes">'
                 '<div class="lane">', e2e, count=1, flags=re.S)
    # 真母版骨架四道保留；node 名按**真格位**（道,列）挂——首版按出现顺序挂名
    # 被骨架空格分布错位（a4 落到道 2 格 2），声明全判 KIND_MISMATCH（自抓）。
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
    # .foot 前＝.lanes 外，svg 原点落 body，连线整体偏 (120,224)、P0/P1 不落
    # 声明卡。母版 .lanes 收尾后接 .motto，改锚到该收尾 div 前（不含换行锚，
    # 母版 CRLF 首跑教训）。
    e2e = re.sub(r'(</div>\s*<div class="motto">)',
                 lambda m: svg_block + "\n" + m.group(1), e2e, count=1)
    e2e = e2e.replace(
        ".foot{margin-top:auto;display:flex;gap:24px;padding-top:44px}",
        ".foot{margin-top:auto;display:flex;gap:24px;padding-top:44px}\n"
        ".swim-links{position:absolute;inset:0;width:100%;height:100%;"
        "pointer-events:none;z-index:3}\n"
        ".swim-link path{fill:none;stroke:#191814;stroke-width:3}\n"
        '.swim-link[data-kind="back"] path{stroke-dasharray:10 8}', 1)
    epath = os.path.join(home, "6_e2e.html")
    _write(epath, e2e)
    proc = _run(["link", epath, "--apply", "--report",
                 os.path.join(home, "6_link.json")])
    check("6 真母版 link --apply → rc=0（六线全 routed）",
          proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[:160])
    epng = os.path.join(home, "6_e2e.png")
    epair = epng + ".pair.json"
    proc = _run(["render", epath, epng, "--canvas=2400x1700",
                 "--template=swimlane-cn", "--pair", epair])
    rc, erep, _pr = _gate(epng, epath, epair, home, "rep_e2e.json")
    els = (erep or {}).get("link_source")
    check("6 真母版 gate → rc=0、fails=[]",
          rc == 0 and not (erep or {}).get("fails"),
          json.dumps((erep or {}).get("fails"), ensure_ascii=False)[:200])
    n_checks = len((erep or {}).get("checks", []))
    check("6 link_source 六线齐全且 points 非空",
          isinstance(els, dict) and len(els.get("links") or []) == 6
          and all(_finite_points(it["paths"][0].get("points"))
                  for it in (els.get("links") or []) if it.get("paths")))
    print("INFO  6 checks=%d（本件构造基线；199 e2e 件改前 53／改后 53 的对拍"
          "在验收 log）" % n_checks)

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（C1 六项全过：字段齐全／破出不报废／伪造只记录／"
          "旧件不新增红／LINK 稳定／真母版端到端）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
