# -*- coding: utf-8 -*-
"""155/§四：gate 泳道七码回归——正例三 kind＋逐码反例＋旧件跳过＋基准反例＋NO_ROUTE。
199 C0：三补丁负件 8a-8f（VIS 可见性×3／大 marker／stroke_too_wide／marker_unresolved）。

独立脚本，不并入 run.py 的 8/9；夹具内嵌（不新增包内数据件），读写全在包外临时目录。
基座：三 kind 泳道件先 link --apply 出成品，再 render 出 PNG/pair，gate 应全绿；
负件从成品派生（gate 重用同一 PNG，pair 不符是预期内额外 fail，只断言 E_LINK* 码）。
gate 的 --slack-max 1200 是刻意的：夹具内容稀疏、slack 巨大，本脚本只验连接七码，
不验余量闸（余量闸归 run.py 的 8/9）。

覆盖：
1) 正例：handoff／parallel／back 成品 gate rc=0、fails 无 E_LINK*、checks 含 link.* 项；
2) 反例逐码：BAD_REF（missing／self_loop）、DUP_NODE、STALE（错 sig／缺 sig）、
   OVERLAP（横穿线）、KIND_MISMATCH（改 kind 且 sig 同步重算）、KIND_REDUNDANT（补声明＋正确 sig）、
   基准反例（path 用视口坐标当局部坐标写——基准错必须判红，不许静默全绿）；
3) 旧件跳过：删掉声明容器的同一页面自渲自 pair，gate rc=0 且无 E_LINK*；
4) NO_ROUTE：8 条同 pair 同道回走把槽位占满，link --apply → rc=1、fail closed 不写回。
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

FIXTURE = """<!DOCTYPE html>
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
      <marker id="linkMarker" viewBox="0 0 12 12" refX="10" refY="6"
              markerWidth="10" markerHeight="10" orient="auto-start-reverse">
        <path d="M1 1L11 6L1 11" fill="none" stroke="#191814" stroke-width="2"/>
      </marker>
    </defs>
    <g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff"></g>
    <g class="swim-link" data-from="a1" data-to="c3" data-kind="handoff"></g>
    <g class="swim-link" data-from="a1" data-to="c1" data-kind="parallel"></g>
    <g class="swim-link" data-from="b3" data-to="a1" data-kind="back"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
    <g class="swim-link" data-from="a3" data-to="a2" data-kind="back"></g>
  </svg>
</div>
<div class="foot">
  <i>数字不改写成故事</i>
  <i>一个比例说清楚</i>
  <i>点得到才算画成</i>
  <i>连接只走沟槽与分隔线</i>
</div>
</body>
</html>
"""

NOROUTE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>TODO 泳道七码自测 · 无路构造</title>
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
.swim-links{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3}
.swim-link path{fill:none;stroke:#191814;stroke-width:3}
.swim-link[data-kind="back"] path{stroke-dasharray:10 8}
</style>
</head>
<body>
<div class="sec">无路构造</div>
<div class="lanes">
  <div class="lane">
    <div class="who">执行<small>做事的人</small></div>
    <div class="cells">
      <div class="lcell"><div class="act" data-node="a1"><b>先找齐素材</b>把三处底稿归拢一处</div></div>
      <div class="lcell"><div class="act" data-node="a2"><b>再做初排</b>按页序搭骨架</div></div>
      <div class="lcell"><div class="act" data-node="a3"><b>补齐图注</b>每图一句说明</div></div>
      <div class="lcell"><div class="act" data-node="a4"><b>清点页数</b>对照目录数一遍</div></div>
    </div>
  </div>
  <div class="lane">
    <div class="who">统筹<small>管进度的人</small></div>
    <div class="cells">
      <div class="lcell"><div class="act" data-node="b1"><b>列清单</b>把待办拆到天</div></div>
      <div class="lcell"><div class="act" data-node="b2"><b>盯节点</b>每日对一次表</div></div>
      <div class="lcell"><div class="act" data-node="b3"><b>回头确认</b>拿不准就回问</div></div>
      <div class="lcell"><div class="act" data-node="b4"><b>放行</b>三样齐了才签字</div></div>
    </div>
  </div>
  <svg class="swim-links" aria-hidden="true">
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
  </svg>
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


def _gate(png, html, pair, home, report_name):
    rep = os.path.join(home, report_name)
    proc = subprocess.run(
        [sys.executable, "-B", PY, "gate", png, html, "--lang=cn",
         "--canvas=2400x1700", "--pair", pair, "--slack-max", "1200",
         "--report", rep], capture_output=True)
    rep_obj = None
    if os.path.isfile(rep):
        rep_obj = json.loads(io.open(rep, encoding="utf-8").read())
    return proc.returncode, rep_obj


def main():
    home = tempfile.mkdtemp(prefix="ybpf-gate-link-checks-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    decl = os.path.join(home, "gate_decl.html")
    _write(decl, FIXTURE)

    def derive(name, text):
        p = os.path.join(home, name)
        _write(p, text)
        return p

    # 1) link --apply 出成品
    decl_rep = os.path.join(home, "link.json")
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", decl, "--apply", "--report", decl_rep],
        capture_output=True)
    applied = io.open(decl, encoding="utf-8").read()
    check("1 link --apply 出成品 → rc=0", proc.returncode == 0
          and b"data-link-sig" in applied.encode("utf-8"),
          proc.stderr.decode("utf-8", "replace")[:160])

    # 2) render 出 PNG／pair
    png = os.path.join(home, "gate_decl.png")
    pair = png + ".pair.json"
    proc = subprocess.run(
        [sys.executable, "-B", PY, "render", decl, png, "--canvas=2400x1700",
         "--template=swimlane-cn", "--pair", pair], capture_output=True)
    check("2 render 成品 → rc=0", proc.returncode == 0 and os.path.isfile(png),
          proc.stderr.decode("utf-8", "replace")[:160])

    # 3) gate 正件：210 刀4 B0 勘误连带（210 补充单 A 族改签）——208 授-1 的
    #    「红恰两处 MARKER_OVERFLOW」建立在已撤回的 B0 基线（207 的 154px
    #    归属判错）之上；210 刀1 真实几何＋刀2 局部豁免后，本夹具正件按现
    #    判据全绿（rc=0、无 E_LINK fails）。口径与 link_208 的 B0 勘误同源。
    rc, rep = _gate(png, decl, pair, home, "rep_pos.json")
    link_fails = [f for f in (rep or {}).get("fails", []) if f.startswith("E_LINK")]
    link_checks = [c for c in (rep or {}).get("checks", [])
                   if c.get("name", "").startswith("link.")]
    check("3 正件三 kind gate → rc=0 全绿（210 刀4 B0 勘误连带）",
          rc == 0 and len(link_fails) == 0,
          json.dumps(link_fails, ensure_ascii=False)[:200])
    check("3 checks 含 link.* 判项", len(link_checks) >= 6)
    # 199 C0 §四.1：正件 fail 0 增；新判据 link.visibility 以 pass 项入 checks
    #（fail 判项 0 增、checks 总数 +1——回件照实申报）。
    check("3+ 199 C0 正件 VIS 判项在跑（link.visibility pass）",
          any(c.get("name") == "link.visibility" for c in link_checks))

    # 4) 逐码反例（派生自成品；gate 重用同一 PNG，pair 不符是预期内额外 fail）
    sig = re.search(r'data-link-sig="([0-9a-f]{8})"', applied).group(1)
    gm = re.search(r'(<g class="swim-link"[^>]*><path d=")([^"]+)(")', applied)
    d0 = gm.group(2)
    pts = re.findall(r"([ML])\s*(-?[\d.]+)\s+(-?[\d.]+)", d0)
    fp = (float(pts[0][1]), float(pts[0][2]))

    def expect_code(name, text, code):
        p = derive(name, text)
        rc, rep2 = _gate(png, p, pair, home, "rep_" + name + ".json")
        codes = [f for f in (rep2 or {}).get("fails", []) if f.startswith("E_LINK")]
        check(name + " → rc=1 且 fails 含 " + code,
              rc == 1 and any(c.split("：")[0].split(" ")[0] == code for c in codes),
              json.dumps(codes, ensure_ascii=False)[:200])

    def expect_detail(name, text, token):
        """199 C0：detail 级 token 断言（fails 全串包含匹配）——stroke_too_wide／
        marker_unresolved 是 E_LINK_DECL 的 detail 档，主码匹配不了。"""
        p = derive(name, text)
        rc, rep2 = _gate(png, p, pair, home, "rep_" + name + ".json")
        codes = [f for f in (rep2 or {}).get("fails", []) if f.startswith("E_LINK")]
        check(name + " → rc=1 且 fails 含 " + token,
              rc == 1 and any(token in c for c in codes),
              json.dumps(codes, ensure_ascii=False)[:200])

    expect_code("4 BAD_REF_missing",
                applied.replace('data-to="b3"', 'data-to="zz3"', 1),
                "E_LINK_BAD_REF")
    expect_code("4 BAD_REF_selfloop",
                applied.replace('data-from="a2" data-to="b3"',
                                'data-from="a2" data-to="a2"', 1),
                "E_LINK_BAD_REF")
    expect_code("4 DUP_NODE", applied.replace('data-node="b1"', 'data-node="a1"', 1),
                "E_LINK_DUP_NODE")
    expect_code("4 STALE_wrong_sig",
                applied.replace('data-link-sig="' + sig + '"',
                                'data-link-sig="00000000"', 1),
                "E_LINK_STALE")
    expect_code("4 STALE_no_sig",
                applied.replace(' data-link-sig="' + sig + '"', "", 1),
                "E_LINK_STALE")
    expect_code("4 OVERLAP_cross_cards",
                applied[:gm.start(2)] + "M %g %g L %g %g" % (fp[0], fp[1],
                                                             fp[0] + 520, fp[1])
                + applied[gm.end(2):],
                "E_LINK_OVERLAP")
    par_m = re.search(r'data-from="a1" data-to="c1" data-kind="parallel"'
                      r' data-link-sig="([0-9a-f]{8})"', applied)
    assert par_m, "成品里没找到 parallel 声明"
    # 3A O-2：同列向下 handoff 已合法（原用例前提过期）——改用同列 back 做反例：
    # back 要求 to.col<from.col，a1→c1 同列 → 仍 E_LINK_KIND_MISMATCH。
    sig_mis = hashlib.sha256("a1|c1|back".encode("utf-8")).hexdigest()[:8]
    expect_code("4 KIND_MISMATCH",
                applied[:par_m.start()]
                + 'data-from="a1" data-to="c1" data-kind="back"'
                + ' data-link-sig="' + sig_mis + '"'
                + applied[par_m.end():],
                "E_LINK_KIND_MISMATCH")
    sig_red = hashlib.sha256("a1|a2|handoff".encode("utf-8")).hexdigest()[:8]
    expect_code("4 KIND_REDUNDANT",
                applied.replace(
                    "</svg>",
                    '  <g class="swim-link" data-from="a1" data-to="a2"'
                    ' data-kind="handoff" data-link-sig="' + sig_red + '"></g>\n'
                    "  </svg>", 1),
                "E_LINK_KIND_REDUNDANT")

    # 4C-2：parallel 跨列反例——a1(col1) 与 b2(col2) 异 lane 但不同 col，
    # _link_kind_expected 的 parallel 分支必须报 MISMATCH；与原夹具
    # neg_kind_parallel_cross_col.html 同语义，签名现算，不依赖旧夹具。
    sig_par_cross = hashlib.sha256("a1|b2|parallel".encode("utf-8")).hexdigest()[:8]
    expect_code("4 KIND_MISMATCH_parallel_cross_col",
                applied[:par_m.start()]
                + 'data-from="a1" data-to="b2" data-kind="parallel"'
                + ' data-link-sig="' + sig_par_cross + '"'
                + applied[par_m.end():],
                "E_LINK_KIND_MISMATCH")

    # #30 P0-1：非法 kind 的判定顺序——先 REDUNDANT 后合法性（与 29 刀前 gate 同序）
    sig_il_same = hashlib.sha256("a1|a2|foo".encode("utf-8")).hexdigest()[:8]
    expect_code("4 KIND_ILLEGAL_same_lane_fwd",
                applied.replace(
                    "</svg>",
                    '  <g class="swim-link" data-from="a1" data-to="a2"'
                    ' data-kind="foo" data-link-sig="' + sig_il_same + '"></g>\n'
                    "  </svg>", 1),
                "E_LINK_KIND_REDUNDANT")
    sig_il_cross = hashlib.sha256("a2|b3|foo".encode("utf-8")).hexdigest()[:8]
    pat_il_cross = re.compile(
        r'(<g class="swim-link" data-from="a2" data-to="b3"'
        r' data-kind=")handoff(" data-link-sig=")[0-9a-f]{8}(")')

    def _il_cross(text):
        return pat_il_cross.sub(
            lambda mm: mm.group(1) + "foo" + mm.group(2)
            + sig_il_cross + mm.group(3), text, count=1)

    expect_detail("4 KIND_ILLEGAL_cross_lane", _il_cross(applied),
                  "E_LINK_DECL detail=kind")

    # 5) 坐标基准反例：path 用视口坐标当局部坐标写（整体加 lanes 原点），gate 再加
    #    一次原点就双重偏移——必须判红，不许静默全绿。
    newd = " ".join(c + " " + str(float(x) + 120) + " " + str(float(y) + 220)
                    for c, x, y in pts)
    expect_code("5 基准反例_basis_shift",
                applied[:gm.start(2)] + newd + applied[gm.end(2):],
                "E_LINK_OVERLAP")

    # 5.5) 199 C0 三补丁负件（判据：199 工单 §四；实测表：Edge 158.0.4370.45）
    # 8a path style="display:none" → E_LINK_INVISIBLE（style 同时撞白名单
    #     unsupported_attr——两红不同判据面照实并存，断言只认 INVISIBLE 在场）。
    #     构造锚定第一条声明的 path（gm group(1)）——applied 里首个 <path d="M"
    #     是 defs 内 marker 的箭头 path（8a 首跑自抓：replace 未锚声明域、判据
    #     不触发、fails 空假红）
    _st_head = gm.group(1).replace('<path d="', '<path style="display:none" d="')
    expect_detail("8a VIS_display_none",
                  applied[:gm.start(1)] + _st_head + applied[gm.end(1):],
                  "E_LINK_INVISIBLE")
    # 8b 声明 g 移进 <defs> → E_LINK_INVISIBLE（inDefs；querySelectorAll 数得到
    #     defs 内 g、计数对平不受扰——可见性判据收口）
    _gm1 = re.search(r'<g class="swim-link"[^>]*><path [^>]*/></g>', applied)
    _blk = applied[_gm1.start():_gm1.end()]
    _wo = applied[:_gm1.start()] + applied[_gm1.end():]
    expect_detail("8b VIS_in_defs", _wo.replace("<defs>", "<defs>" + _blk, 1),
                  "E_LINK_INVISIBLE")
    # 8c CSS stroke:none → E_LINK_INVISIBLE——实测表：path 属性 stroke="none"
    #    会被正件 CSS `.swim-link path{stroke:#191814}` 覆盖（computed 仍有色），
    #    负件须走 CSS 改法（工单 §四.4「或 CSS stroke:none」）
    expect_detail("8c VIS_stroke_none_css",
                  applied.replace(".swim-link path{fill:none;stroke:#191814;stroke-width:3}",
                                  ".swim-link path{fill:none;stroke:none;stroke-width:3}", 1),
                  "E_LINK_INVISIBLE")
    # 8d 大 marker 尖端点卡（probe198_pix 的 pa 构造本质）→ E_LINK_MARKER_OVERFLOW
    #    （206 刀 4 授权改码：统一墨迹盒取代保守盒，marker 红归新码；
    #    linkMarker 改 60×60 userSpaceOnUse → 真墨迹盒压进相邻卡，
    #    沟槽留白仅 12~13px；marker 绘制区不在 path 段采样里）
    expect_code("8d marker_big_hits_card",
                applied.replace('markerWidth="10" markerHeight="10"',
                                'markerWidth="60" markerHeight="60"'
                                ' markerUnits="userSpaceOnUse"', 1),
                "E_LINK_MARKER_OVERFLOW")
    # 8e stroke-width="300" → stroke_too_wide（198 §三.1 物证缝：中心线在卡外、
    #    300px 笔宽照样涂满卡；>上限半宽不进带宽，报因独立）——同 8a 锚定声明 path
    _sw_head = gm.group(1).replace('<path d="', '<path stroke-width="300" d="')
    expect_detail("8e stroke_too_wide_300",
                  applied[:gm.start(1)] + _sw_head + applied[gm.end(1):],
                  "E_LINK_DECL detail=stroke_too_wide")
    # 8f 引用找不到定义 → marker_unresolved（fail closed：外部/失效引用行为不可控）
    expect_detail("8f marker_unresolved",
                  applied.replace('marker-end="url(#linkMarker)"',
                                  'marker-end="url(#ghostMk)"', 1),
                  "E_LINK_DECL detail=marker_unresolved")

# 8g) 3A O-2：同列跨道 handoff 三例（自渲自 pair，不借旧 pair）
    def _gate_decl_variant(name, decl):
        p = os.path.join(home, name + ".html")
        _write(p, FIXTURE.replace(
            '<g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff"></g>',
            decl, 1))
        pr = subprocess.run([sys.executable, "-B", PY, "link", p, "--apply"],
                            capture_output=True)
        png2 = os.path.join(home, name + ".png")
        pair2 = png2 + ".pair.json"
        rr = subprocess.run([sys.executable, "-B", PY, "render", p, png2,
                             "--canvas=2400x1700", "--template=swimlane-cn",
                             "--pair", pair2], capture_output=True)
        rc2, rep2 = _gate(png2, p, pair2, home, "rep_" + name + ".json")
        return pr.returncode, rr.returncode, rc2, rep2

    rc_l, rc_r, rc_d, rep_d = _gate_decl_variant(
        "sc_down", '<g class="swim-link" data-from="a2" data-to="b2" data-kind="handoff"></g>')
    fails_d = [f for f in (rep_d or {}).get("fails", []) if f.startswith("E_LINK")]
    checks_d = [c for c in (rep_d or {}).get("checks", [])
                if str(c.get("name", "")).startswith("link.")]
    check("8g 同列向下 handoff → link/render/gate 全 rc=0，无 E_LINK*，link.* 判项在跑",
          rc_l == 0 and rc_r == 0 and rc_d == 0 and not fails_d and bool(checks_d),
          json.dumps(fails_d, ensure_ascii=False)[:200])

    rc_l, rc_r, rc_u, rep_u = _gate_decl_variant(
        "sc_up", '<g class="swim-link" data-from="b2" data-to="a2" data-kind="handoff"></g>')
    fails_u = [f for f in (rep_u or {}).get("fails", []) if f.startswith("E_LINK")]
    check("8g 同列向上 handoff → gate rc=1 且判词含 同列向上",
          rc_l == 0 and rc_r == 0 and rc_u == 1
          and any("E_LINK_KIND_MISMATCH" in f and "同列向上" in f for f in fails_u),
          json.dumps(fails_u, ensure_ascii=False)[:220])

    rc_l, rc_r, rc_p, rep_p = _gate_decl_variant(
        "sc_par", '<g class="swim-link" data-from="a2" data-to="b2" data-kind="parallel"></g>')
    fails_p = [f for f in (rep_p or {}).get("fails", []) if f.startswith("E_LINK")]
    check("8g 同列 parallel → link/render/gate 全 rc=0",
          rc_l == 0 and rc_r == 0 and rc_p == 0 and not fails_p,
          json.dumps(fails_p, ensure_ascii=False)[:200])

    # 6) 旧件跳过：删掉声明容器，自渲自 pair，gate 全绿且不出现 E_LINK*
    old_html = os.path.join(home, "old_swimlane.html")
    _write(old_html, re.sub(r'<svg class="swim-links".*?</svg>\n?', "", applied,
                            flags=re.S))
    old_png = os.path.join(home, "old_swimlane.png")
    old_pair = old_png + ".pair.json"
    proc = subprocess.run(
        [sys.executable, "-B", PY, "render", old_html, old_png,
         "--canvas=2400x1700", "--template=swimlane-cn", "--pair", old_pair],
        capture_output=True)
    rc, rep_old = _gate(old_png, old_html, old_pair, home, "rep_old.json")
    link_fails_old = [f for f in (rep_old or {}).get("fails", [])
                      if f.startswith("E_LINK")]
    check("6 旧件无声明 → gate rc=0 且无 E_LINK*",
          proc.returncode == 0 and rc == 0 and not link_fails_old,
          json.dumps(link_fails_old, ensure_ascii=False)[:200])

    # 7) NO_ROUTE（link 命令侧）：8 条同 pair 同道回走占满槽位 → rc=1、fail closed
    nr = os.path.join(home, "noroute.html")
    _write(nr, NOROUTE)
    nr_before = _sha(nr)
    nr_rep = os.path.join(home, "noroute.json")
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", nr, "--apply", "--report", nr_rep],
        capture_output=True)
    nrobj = json.loads(io.open(nr_rep, encoding="utf-8").read())
    check("7 NO_ROUTE → rc=1、fail closed 不写回",
          proc.returncode == 1 and nrobj.get("status") == "no_route"
          and nrobj.get("applied") is False
          and nrobj.get("blocked") == len(nrobj.get("no_route", []))
          and _sha(nr) == nr_before,
          proc.stderr.decode("utf-8", "replace")[:160])

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（正例三 kind＋逐码反例＋旧件跳过＋基准反例＋NO_ROUTE 全过）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
