# -*- coding: utf-8 -*-
"""204 fail-open 修复刀攻击面回归（工单 §五 各刀清单＋§七-1 判据先行）。

分刀验证：`py -B regression/link_204_checks.py --knife=1` 只跑刀 1 夹具集；
`--knife=2` 只跑刀 2；不带参数全跑。每件先 render 后 gate（自渲自 pair，
无 pair 蒙混）；正件对照随段携带。

覆盖：
K1 刀 1（真相交）：斜线穿卡红／同线交换起止仍红（203 段相交换）／段在卡外
   1px 绿／卡内 1px 红／竖直段卡外绿／stroke-width 30 红粗笔；
K2 刀 2（遍历基准）：静态同四元组红（E_LINK_DUP_LINK）／运行时新增红（数量
   对平）／运行时删除红／运行时改顺序红（顺序对平）／data-link-count 次容器
   不符红（P1-②）；
K3 刀 3（同源盒 refX/refY）：refY 大偏移红（203 V5 同款）／正件小 refX/refY
   绿（零误伤对照）／strokeWidth 单位大 marker 红；
K4 刀 4（哨兵＋对照）：JSON.stringify hook 红／实例自有属性 hook 红／运行时
   一增一删（数量守恒）剥脚本对照红／无害脚本件绿（对照不误伤＋notes 出数）；
P1-①：多子路径（M…Z M…Z）fail closed 红（E_LINK_DECL detail=multi_subpath）。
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

FIXTURE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>TODO 204 自测</title>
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
<div class="sec">204 fail-open 攻击面自测</div>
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
  <div class="lane">
    <div class="who">复核<small>把关的人</small></div>
    <div class="cells">
      <div class="lcell"><div class="act" data-node="c1"><b>对一遍底稿</b>逐页复核签字</div></div>
      <div class="lcell"><div class="act" data-node="c2"><b>核一遍数</b>口径前后对平</div></div>
      <div class="lcell"><div class="act" data-node="c3"><b>看一遍图</b>压字压卡都抓</div></div>
      <div class="lcell"><div class="act" data-node="c4"><b>归一遍档</b>指纹交齐入册</div></div>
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
    return proc.returncode, rep_obj


def _case(home, name, html):
    """render＋gate 一条龙，返回 (rc, report)。"""
    p = os.path.join(home, name + ".html")
    _write(p, html)
    png = os.path.join(home, name + ".png")
    proc = _run(["render", p, png, "--canvas=2400x1700",
                 "--template=swimlane-cn", "--pair", png + ".pair.json"])
    if proc.returncode != 0:
        check(name + " render → rc=0", False,
              proc.stderr.decode("utf-8", "replace")[:160])
        return None, None
    rc, rep = _gate(png, p, png + ".pair.json", home, "rep_" + name + ".json")
    return rc, rep


def _fails(rep):
    return (rep or {}).get("fails") or []


def _e_links(rep):
    return ((rep or {}).get("link_source") or {}).get("links") or []


def main():
    knife = None
    for _a in sys.argv[1:]:
        if _a.startswith("--knife="):
            knife = _a.split("=", 1)[1]
    home = tempfile.mkdtemp(prefix="ybpf-link-204-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)

    decl = os.path.join(home, "base.html")
    _write(decl, FIXTURE)
    proc = _run(["link", decl, "--apply", "--report",
                 os.path.join(home, "link.json")])
    if proc.returncode != 0:
        print("FAIL 基座 link --apply 失败")
        return 1
    applied = io.open(decl, encoding="utf-8").read()

    def sub_d(idx, new_d):
        pat = re.compile(r'(<g class="swim-link"[^>]*><path d=")([^"]+)(")')
        hits = list(pat.finditer(applied))
        m = hits[idx - 1]
        return applied[:m.start(2)] + new_d + applied[m.end(2):]

    # ═══ K1 刀 1：段相交真相交（工单 §五-82 攻击面）═══
    # 坐标系实测（本夹具 lanes top=171、平移 ≈(121,172)）：a1 client
    # x[345,803] y[184,284] → **local x[224,682] y[13,113]**；列间隙 local
    # x≈683~711；外扩带＝rect±(2＋半宽 1.5)。
    if knife in (None, "1"):
        print("── K1 刀 1：段相交真相交 ──")
        # 正件对照绿
        rc, rep = _case(home, "k1_pos", applied)
        check("K1 正件对照绿", rc == 0 and not _fails(rep),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])
        # 斜线穿非端点卡红（local 系 a1 y[13,113]；用声明 1（a2→b3，端点
        # a2/b3），线画在 a1——非端点卡不被豁免）
        rc, rep = _case(home, "k1_diag", sub_d(1, "M 300 40 L 650 105"))
        # 206 刀 4 授权：统一墨迹盒后，攻击线的端点 marker 与线段同压 a1 时
        # marker 红先报（E_LINK_MARKER_OVERFLOW）；线段红（E_LINK_OVERLAP）
        # 判据不变。两码都承载「压 a1」，都算命中。
        check("K1 斜线穿卡 → 红（OVERLAP 或 MARKER_OVERFLOW）",
              rc == 1 and any(("E_LINK_OVERLAP" in x or "E_LINK_MARKER_OVERFLOW" in x)
                              for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])
        # 同线交换起止（203 段相交换攻击）仍红（同上 206 刀 4 两码同收）
        rc, rep = _case(home, "k1_swap", sub_d(1, "M 650 105 L 300 40"))
        check("K1 斜线交换起止仍红（段相交换）",
              rc == 1 and any(("E_LINK_OVERLAP" in x or "E_LINK_MARKER_OVERFLOW" in x)
                              for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])
        # 段在卡带外 1px 绿（卡底 local y=113，外扩带至 116.5；y=117.5 出带）。
        # 210 补充单 B 族：原 "M 300 117.5 L 650 117.5" 两端都在 a1（声明却是
        # a2→b3），209 §五.2 端点绑定后必红 endpoint_off_card。改签为对接折线：
        # P0 于 a2 底缘内侧 (local 900,112.5) 出、沿 y=117.5 走「卡带外 1px」
        # （a 道卡底 113＋带宽 2＋半宽 1.5＝116.5，117.5 出带）、P1 于 b3 上缘
        # (1300,138.5) 入卡；测点原样保留。
        rc, rep = _case(home, "k1_out1px",
                        sub_d(1, "M 900 112.5 L 900 117.5 "
                                 "L 1300 117.5 L 1300 138.5").replace(
                            ' marker-end="url(#linkMarker)"', ''))
        check("K1 段在卡带外 1px → 绿",
              rc == 0 and not _fails(rep),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])
        # 段伸进卡内 1px 红（y=112＜卡底 113，真在卡内；206 刀 4 两码同收）
        rc, rep = _case(home, "k1_in1px", sub_d(1, "M 300 112 L 650 112"))
        check("K1 段伸进卡带 1px → 红",
              rc == 1 and any(("E_LINK_OVERLAP" in x or "E_LINK_MARKER_OVERFLOW" in x)
                              for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])
        # 竖直段穿非端点卡红（对称覆盖竖直真相交；local x=400 → client 521
        # ∈ a1 卡带、local y 10~110 → client 182~282 真压 a1；a2→b3 的端点
        # 是 a2/b3，a1 非端点。注：列间隙仅 29px 放不下 r15 marker 盒——
        # 竖直段"绿"用例在 marker 盒判据下几何不可达，删）
        rc, rep = _case(home, "k1_vert", sub_d(1, "M 400 10 L 400 110"))
        check("K1 竖直段穿非端点卡 → 红（OVERLAP 或 MARKER_OVERFLOW）",
              rc == 1 and any(("E_LINK_OVERLAP" in x or "E_LINK_MARKER_OVERFLOW" in x)
                              for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])
        # 粗笔 stroke-width 30（属性口径 → stroke_too_wide 结构红；几何半宽
        # 15 外扩＋段加长真伸进 b2 带 → OVERLAP 也可出）
        k1sw = sub_d(1, "M 696 40 L 696 200")
        k1sw = re.sub(r'(<g class="swim-link" data-from="a2"[^>]*><path )',
                      r'\1stroke-width="30" ', k1sw, count=1)
        rc, rep = _case(home, "k1_sw30", k1sw)
        check("K1 stroke-width=30 → 红（stroke_too_wide 或 OVERLAP 之一）",
              rc == 1 and any(("E_LINK_OVERLAP" in x or "stroke_too_wide" in x)
                              for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])

    # ═══ K2 刀 2：遍历基准（工单 §五-97 攻击面）═══
    if knife in (None, "2"):
        print("── K2 刀 2：遍历基准 ══")
        # 静态同四元组（203 B9 同款）：复制一条 g、count +1
        sig_m = re.search(r'data-link-sig="([0-9a-f]{8})"', applied)
        s1 = sig_m.group(1)
        gm = re.search(r'(<g class="swim-link"[^>]*><path d="[^"]+"[^>]*/></g>)',
                       applied)
        g1 = gm.group(1)
        evil = g1.replace('data="M', 'data="M')  # 占位防误替换
        evil_d = re.search(r'<path d="([^"]+)"', g1).group(1)
        evil = g1.replace(evil_d, "M 0 63 L 2400 63")
        cnt_m = re.search(r'data-link-count="(\d+)"', applied)
        n0 = int(cnt_m.group(1))
        k2dup = applied.replace(g1, g1 + "\n  " + evil, 1).replace(
            'data-link-count="%d"' % n0, 'data-link-count="%d"' % (n0 + 1), 1)
        rc, rep = _case(home, "k2_dup", k2dup)
        check("K2 静态同四元组 → 红 E_LINK_DUP_LINK＋OVERLAP（几何不吞）",
              rc == 1 and any("E_LINK_DUP_LINK" in x for x in _fails(rep))
              and any("E_LINK_OVERLAP" in x for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:240])
        # 运行时新增一条（数量对平）——脚本插 body 尾（head 同步脚本执行时
        # body 尚未解析，querySelector null 静默失败＝203 原 V2 构造的时序坑）
        rt_add = applied.replace("</body>",
            "<script>(function(){var src=document.querySelector('g.swim-link');"
            "var g=src.cloneNode(true);src.parentNode.appendChild(g);})();"
            "</script></body>", 1)
        rc, rep = _case(home, "k2_add", rt_add)
        check("K2 运行时新增 → 红（剥脚本对照 E_DOM_TAMPER 或数量对平）",
              rc == 1 and any(("E_DOM_TAMPER" in x or "count_mismatch" in x)
                              for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])
        # 运行时删除一条（数量对平）——脚本插 body 尾（时序同上）
        rt_del = applied.replace("</body>",
            "<script>(function(){var gs=document.querySelectorAll('g.swim-link');"
            "gs[2].parentNode.removeChild(gs[2]);})();</script></body>", 1)
        rc, rep = _case(home, "k2_del", rt_del)
        check("K2 运行时删除 → 红（对照或数量对平）",
              rc == 1 and any(("E_DOM_TAMPER" in x or "count_mismatch" in x)
                              for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])
        # 运行时改顺序（数量守恒）：交换两条 g 的 DOM 顺序——脚本插 body 尾
        rt_ord = applied.replace("</body>",
            "<script>(function(){var gs=document.querySelectorAll('g.swim-link');"
            "var p=gs[0].parentNode;p.insertBefore(gs[1], gs[0]);})();"
            "</script></body>", 1)
        rc, rep = _case(home, "k2_order", rt_ord)
        check("K2 运行时改顺序 → 红（对照或顺序对平）",
              rc == 1 and any(("E_DOM_TAMPER" in x or "count_mismatch" in x)
                              for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])
        # P1-②：次容器 count 不符（第二个容器）
        k2c = applied.replace('data-link-count="%d"' % n0,
                              'data-link-count="%d"' % (n0 + 5), 1)
        # 在第一个容器后再插一个次容器（同 count 属性错值）
        k2c = k2c.replace("</svg>", "</svg>\n  <svg class=\"swim-links\" "
                          "data-link-count=\"999\"></svg>", 1)
        rc, rep = _case(home, "k2_second_container", k2c)
        check("K2/P1-② 次容器 count 不符 → 红 count_mismatch",
              rc == 1 and any("count_mismatch" in x for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])

    # ═══ K3 刀 3：同源 marker 盒 refX/refY（工单 §五-107）═══
    if knife in (None, "3"):
        print("── K3 刀 3：同源 marker 盒 ══")
        # refY 大偏移（203 V5 同款：refY=-40 36×36 userSpaceOnUse）
        off_m = ('<marker id="offsetMarker" viewBox="0 0 12 12" refX="0" '
                 'refY="-40" markerWidth="36" markerHeight="36" '
                 'markerUnits="userSpaceOnUse" orient="auto">'
                 '<path d="M1 1L11 6L1 11" fill="none" stroke="#191814" '
                 'stroke-width="2"/></marker>')
        k3off = applied.replace("</marker>",
                                "</marker>\n    " + off_m, 1).replace(
                                    'marker-end="url(#linkMarker)"',
                                    'marker-end="url(#offsetMarker)"', 1)
        rc, rep = _case(home, "k3_off", k3off)
        # 206 刀 4 授权改码：refY=-40 的真实墨迹盒甩到端点下方压 c3（像素
        # 实证 478px 涂卡，bbox (1322,481)-(1356,516)，yb206_audit_eblsv395），
        # 红码归统一墨迹盒新码；盒＝端点+R(θ)·(q−rp)，userSpaceOnUse 乘 1。
        check("K3 refY 大偏移 → 红 E_LINK_MARKER_OVERFLOW",
              rc == 1 and any("E_LINK_MARKER_OVERFLOW" in x for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])
        # 正件小 refX/refY（10/6）绿——零误伤对照
        rc, rep = _case(home, "k3_pos", applied)
        check("K3 正件小 refX/refY → 绿（零误伤）",
              rc == 0 and not _fails(rep),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])
        # strokeWidth 单位大 marker（40×40、refY=-60 → 盒心甩到端点下方
        # 80px，落进第三行非端点卡；工单「两种 markerUnits」攻击面）
        sw_m = ('<marker id="bigSwMarker" viewBox="0 0 12 12" refX="6" refY="-60" '
                'markerWidth="40" markerHeight="40" orient="auto">'
                '<path d="M1 1L11 6L1 11" fill="none" stroke="#191814" '
                'stroke-width="2"/></marker>')
        k3sw = applied.replace("</marker>",
                               "</marker>\n    " + sw_m, 1).replace(
                                   'marker-end="url(#linkMarker)"',
                                   'marker-end="url(#bigSwMarker)"', 1)
        rc, rep = _case(home, "k3_sw40", k3sw)
        # 206 刀 4 授权改期望（红→绿）＋像素实证：refY=-60、40×40 strokeWidth
        # 单位的真实墨迹＝ref 视口映射 (60,-600)——真墨迹甩到端点下方 ~500-700px
        # 落进空白沟带（204 保守盒按未缩放偏移只追 80px 才显得压卡；像素审计
        # 卡片被涂 0，yb206_audit_eblsv395）。真压卡的偏移攻击由 K3-off 承载。
        check("K3 strokeWidth 大 marker（真墨迹落空白）→ 绿",
              rc == 0 and not _fails(rep),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])

    # ═══ K4 刀 4：哨兵扩项＋剥脚本对照（工单 §五-127）═══
    if knife in (None, "4"):
        print("── K4 刀 4：哨兵＋对照 ──")
        # JSON.stringify hook（203 V3 同款）
        hook_json = ('<script>(function(){var o=JSON.stringify;'
                     'JSON.stringify=function(v){if(v&&typeof v==="object"'
                     '&&Array.isArray(v.caps)&&Array.isArray(v.links)){'
                     'v=JSON.parse(o(v));v.links[0].paths[0].corners='
                     '[{"x":1291.5,"y":288.2}];return o(v);}return o.apply'
                     '(JSON,arguments);};})();</script>')
        rc, rep = _case(home, "k4_json", applied.replace(
            "</head>", hook_json + "</head>", 1))
        check("K4 JSON.stringify hook → E_DOM_TAMPER（native 哨兵）",
              rc == 1 and any("E_DOM_TAMPER" in x for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])
        # 实例自有属性 hook（203 V4 同款）——脚本插 body 尾（head 时序下
        # querySelector('g.swim-link') 为 null，hook 挂不上）
        hook_inst = ('<script>(function(){var g=document.querySelector'
                     "('g.swim-link');g.getScreenCTM=function(){return null;};"
                     "})();</script>")
        rc, rep = _case(home, "k4_inst", applied.replace(
            "</body>", hook_inst + "</body>", 1))
        check("K4 实例自有属性 hook → E_DOM_TAMPER",
              rc == 1 and any("E_DOM_TAMPER" in x for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])
        # 运行时一增一删（数量守恒）→ 哨兵不红（脚本没 hook API），
        # 剥脚本对照红（结构被脚本改过）
        k4_cons = applied.replace("</body>",
            "<script>(function(){var gs=document.querySelectorAll('g.swim-link');"
            "var g0=gs[0];var clone=g0.cloneNode(true);"
            "g0.parentNode.removeChild(gs[2]);g0.parentNode.appendChild(clone);"
            "})();</script></body>", 1)
        rc, rep = _case(home, "k4_cons", k4_cons)
        fl = _fails(rep)
        check("K4 一增一删（数量守恒）→ 剥脚本对照红 E_DOM_TAMPER",
              rc == 1 and any("E_DOM_TAMPER" in x for x in fl),
              json.dumps(fl, ensure_ascii=False)[:240])
        # 无害脚本（不碰连接面）→ 绿 + user_script_count 出数
        k4_ok = applied.replace("</head>",
            "<script>document.title='harmless';</script></head>", 1)
        rc, rep = _case(home, "k4_harmless", k4_ok)
        check("K4 无害脚本件 → 绿（对照不误伤）",
              rc == 0 and not _fails(rep),
              json.dumps(_fails(rep), ensure_ascii=False)[:160])
        check("K4 无害脚本件 user_script_count=1 且 notes 摘要出数",
              (rep or {}).get("user_script_count") == 1
              and any("user_script_count" in n
                      for n in (rep or {}).get("notes", [])),
              json.dumps({"usc": (rep or {}).get("user_script_count"),
                          "notes": (rep or {}).get("notes", [])},
                         ensure_ascii=False)[:200])

    # ═══ P1-①：多子路径 fail closed ══
    if knife in (None, "p1"):
        print("── P1-①：多子路径 ──")
        rc, rep = _case(home, "p1_multi",
                        sub_d(2, "M 300 100 L 650 160 M 400 120 L 600 140"))
        check("P1-① 多子路径 → 红 E_LINK_DECL detail=multi_subpath",
              rc == 1 and any("multi_subpath" in x for x in _fails(rep)),
              json.dumps(_fails(rep), ensure_ascii=False)[:200])

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（204 四刀＋两 P1 攻击面全过：真相交/遍历基准/"
          "同源盒/哨兵对照/多子路径/次容器计数）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
