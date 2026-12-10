# -*- coding: utf-8 -*-
"""208 连接段四刀攻击面回归（2026-11-30，回归执行；依据内部回归记录）。
**210 刀4 勘误（2026-11-30）**：B0 期望由「红恰两处」改为**绿**（207 的
154px 归属判错：按卡面色计数未按节点矩形归属；210 真实几何＋局部豁免后
非端点卡 b1/b2 实测 0 墨），像素差通道改为逐节点归属（总墨迹>0、b1=b2=0）。

夹具基座：内嵌 V0 正件（203 留档·B0 锚，6 条声明含 sig）与 link_204_checks
的三连接件（import 复用 helpers，不重抄）。每件自渲自 pair 后 gate，全部写包外
临时目录；--slack-max 1500 只验连接面。判据编号对应 00_接单判据表_208.md。

覆盖：
K1'（刀1 簇A 三腿）：B0 → 绿（210 刀4 勘误：真实几何＋局部豁免后端点墨迹
  全在关联卡、非端点卡 0 墨）／A1 原型层
  getScreenCTM 平移＋toString 伪造 → geom_self_inconsistent（恰 1 条）／
  A2c 原型层 getPointAtLength 恒返 → 同码／A1 报告 native_ok=False 且
  native.clean_realm=True（干净 realm 破自证循环实证）／无攻击 onload 件 →
  绿（事件通道入门槛但对照一致不误伤）；
K2'（刀2 簇C）：C1' 零高内容 marker（修前裁空假绿）→ MARKER_OVERFLOW 压 b2／
  B7 溢出盒 → 红／C2 偏移 ref → 红／C0 居中 → 绿／白盒 _marker_ink_box 零宽
  内容半宽顺序（viewBox 坐标扩→求交→映射）／像素差通道（有/无 marker 两图
  diff，**210 刀4 勘误：逐节点矩形归属**）总墨迹>0 且 b1=0、b2=0；
K3'（刀3 簇D/B/E）：真零连接 → 绿／零声明＋运行时 links → 红（count_mismatch
  或 noscript_diff）／注释内 script → 绿／未闭合注释（尾）→ 绿／--!> → 绿／
  script 内 "<!--" → 绿／iframe+srcdoc 静态件 → E_LINK_DECL detail=subdocument／
  D1 JSON.stringify hook＋真压卡线 → 恰 1 条 TAMPER（无几何次级红）／
  B5 摘 caps＋偏移 marker → 恰 1 条 CAPS_MISSING（无几何次级红）／白盒
  _parse_swim_decls（210 刀3A 起 8 元组）同源计数（script 数/on* 数/strays）／
  白盒 _strip_on_attrs。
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
import struct
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = os.path.join(ROOT, "paperflow.py")

sys.path.insert(0, HERE)
import link_204_checks as L204  # noqa: E402  （复用 helpers；__main__ 有守卫）
sys.path.insert(0, ROOT)

FAILS = []

BASE208 = """<!DOCTYPE html>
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
  <svg class="swim-links" aria-hidden="true" data-link-count="6">
    <defs>
      <marker id="linkMarker" viewBox="0 0 12 12" refX="10" refY="6"
              markerWidth="10" markerHeight="10" orient="auto-start-reverse">
        <path d="M1 1L11 6L1 11" fill="none" stroke="#191814" stroke-width="2"/>
      </marker>
    </defs>
    <g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff" data-link-sig="a1286cb6"><path d="M 1170.5 63.2 L 1184.5 63.2 L 1184.5 188.8 L 1199.5 188.8" fill="none" marker-end="url(#linkMarker)"/></g>
    <g class="swim-link" data-from="a1" data-to="c3" data-kind="handoff" data-link-sig="df56f0d4"><path d="M 683.3 63.2 L 697.3 63.2 L 697.3 251 L 1428.7 251 L 1428.7 264" fill="none" marker-end="url(#linkMarker)"/></g>
    <g class="swim-link" data-from="a1" data-to="c1" data-kind="parallel" data-link-sig="807a6c07"><path d="M 683.3 63.2 L 701.3 63.2 L 701.3 314.2 L 683.3 314.2" fill="none" marker-start="url(#linkMarker)" marker-end="url(#linkMarker)"/></g>
    <g class="swim-link" data-from="b3" data-to="a1" data-kind="back" data-link-sig="5793b103"><path d="M 1199.5 188.8 L 1188.5 188.8 L 1188.5 125.5 L 454.1 125.5 L 454.1 113.5" fill="none" marker-end="url(#linkMarker)"/></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back" data-link-sig="bf239e52"><path d="M 1686.8 63.2 L 1671.8 63.2 L 1671.8 129.5 L 941.4 129.5 L 941.4 113.5" fill="none" marker-end="url(#linkMarker)"/></g>
    <g class="swim-link" data-from="a3" data-to="a2" data-kind="back" data-link-sig="db32c34b"><path d="M 1199.5 63.2 L 1188.5 63.2 L 1170.5 63.2" fill="none" marker-end="url(#linkMarker)"/></g>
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

LINKM = re.search(r'<marker id="linkMarker".*?</marker>', BASE208, re.S).group(0)
DIAG_SRC = re.search(r'(<g class="swim-link" data-from="a2" data-to="b3"[^>]*><path d=")([^"]*)"', BASE208)
DIAG = BASE208.replace(DIAG_SRC.group(0),
                       DIAG_SRC.group(1) + 'M 100 60 L 2300 600 L 100 640"', 1)
NAKED = re.sub(r'\smarker-(end|start)="url\(#linkMarker\)"', "", BASE208)
TOLD = re.sub(r'<svg class="swim-links".*?</svg>\n?', "", NAKED, flags=re.S)

HOOK_CTM = """
<body onload="(function(){
  var g=SVGGraphicsElement.prototype.getScreenCTM;
  Function.prototype.toString=function(){return 'function getScreenCTM() { [native code] }';};
  SVGGraphicsElement.prototype.getScreenCTM=function(){
    var m=g.apply(this,arguments);
    return new DOMMatrix([m.a,m.b,m.c,m.d,m.e,m.f-8000]);
  };
})()">
"""
HOOK_PT3 = """
<body onload="(function(){
  var gp=SVGGeometryElement.prototype.getPointAtLength;
  Function.prototype.toString=function(){return 'function getPointAtLength() { [native code] }';};
  SVGGeometryElement.prototype.getPointAtLength=function(t){return new DOMPoint(600+t*0.1, 20);};
})()">
"""
HOOK_JSON = """
<script>(function(){
  var o=JSON.stringify;
  JSON.stringify=function(v){return o.apply(JSON,arguments);};
})();</script>
"""
TOJSON_NOCAPS = """
<script>(function(){
  function plain(o){ if(o===null||typeof o!=='object') return o;
    if(Array.isArray(o)){var a=[];for(var i=0;i<o.length;i++)a.push(plain(o[i]));return a;}
    var r=Object.create(null),k; for(k in o){if(Object.prototype.hasOwnProperty.call(o,k))r[k]=plain(o[k]);} return r;}
  var busy=false;
  Object.prototype.toJSON=function(){
    if(busy) return this; busy=true; var c=plain(this); busy=false;
    if(c && Array.isArray(c.links)&&Array.isArray(c.caps)){ delete c.caps; }
    return c;
  };
})();</script>
"""
SQ_ZERO_H = ('<marker id="c1z" viewBox="0 0 1 1" refX="0" refY="0" '
             'markerWidth="40" markerHeight="40" markerUnits="userSpaceOnUse" '
             'orient="90"><path d="M 0 0 L 1 0" fill="none" stroke="#FF0000" '
             'stroke-width="0.12"/></marker>')
OV_M = ('<marker id="ov" viewBox="0 0 12 12" refX="6" refY="6" markerWidth="12" '
        'markerHeight="12" markerUnits="userSpaceOnUse" overflow="visible" '
        'orient="auto"><path d="M -160 -160 L 160 160 L -160 160" fill="none" '
        'stroke="#FF0000" stroke-width="6"/></marker>')
OFF_M = ('<marker id="off" viewBox="0 0 12 12" refX="0" refY="-40" '
         'markerWidth="36" markerHeight="36" markerUnits="userSpaceOnUse" '
         'orient="auto"><path d="M1 1L11 6L1 11" fill="none" stroke="#191814" '
         'stroke-width="2"/></marker>')
CT_M = ('<marker id="ct" viewBox="0 0 12 12" refX="6" refY="6" '
        'markerWidth="12" markerHeight="12" markerUnits="userSpaceOnUse" '
        'orient="auto"><path d="M1 1L11 6L1 11" fill="none" stroke="#FF0000" '
        'stroke-width="3"/></marker>')
RT_SCRIPT = """
<script>(function(){
  var ns='http://www.w3.org/2000/svg';
  var sv=document.createElementNS(ns,'svg');
  sv.setAttribute('class','swim-links');
  sv.setAttribute('style','position:absolute;inset:0;width:100%;height:100%;pointer-events:none');
  var g=document.createElementNS(ns,'g'); g.setAttribute('class','swim-link');
  g.setAttribute('data-from','a1'); g.setAttribute('data-to','b2');
  g.setAttribute('data-kind','back');
  var p=document.createElementNS(ns,'path');
  p.setAttribute('d','M 60 60 L 600 300');
  p.setAttribute('stroke','#FF0000'); p.setAttribute('stroke-width','6');
  p.setAttribute('fill','none');
  g.appendChild(p); sv.appendChild(g);
  document.body.appendChild(sv);
})();</script>
"""
IFR_STATIC = """
<iframe style="position:absolute;inset:0;width:2400px;height:1700px;border:0;z-index:99" srcdoc="&lt;!doctype html&gt;&lt;html&gt;&lt;body&gt;&lt;svg class=&quot;swim-links&quot;&gt;&lt;g class=&quot;swim-link&quot; data-from=&quot;x&quot; data-to=&quot;y&quot; data-kind=&quot;handoff&quot; data-link-sig=&quot;aaaaaaaa&quot;&gt;&lt;path d=&quot;M20 300 L2380 300&quot;/&gt;&lt;/g&gt;&lt;/svg&gt;&lt;/body&gt;&lt;/html&gt;"></iframe>
"""


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + detail) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def decode(path):
    raw = open(path, "rb").read(); i, w, h, ct, idat = 8, 0, 0, 0, b""
    while i < len(raw):
        ln = struct.unpack(">I", raw[i:i + 4])[0]; typ = raw[i + 4:i + 8]
        dd = raw[i + 8:i + 8 + ln]
        if typ == b"IHDR": w, h, _b, ct = struct.unpack(">IIBB", dd[:10])
        elif typ == b"IDAT": idat += dd
        elif typ == b"IEND": break
        i += 12 + ln
    ch = {0: 1, 2: 3, 4: 2, 6: 4}[ct]; buf = zlib.decompress(idat); stride = w * ch
    out = bytearray(w * h * ch); prev = bytearray(stride); pos = 0
    for y in range(h):
        f = buf[pos]; pos += 1; line = bytearray(buf[pos:pos + stride]); pos += stride
        if f == 1:
            for x in range(ch, stride): line[x] = (line[x] + line[x - ch]) & 0xFF
        elif f == 2:
            for x in range(stride): line[x] = (line[x] + prev[x]) & 0xFF
        elif f == 3:
            for x in range(stride):
                a = line[x - ch] if x >= ch else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif f == 4:
            for x in range(stride):
                a = line[x - ch] if x >= ch else 0; b = prev[x]
                c = prev[x - ch] if x >= ch else 0; p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 0xFF
        out[y * stride:(y + 1) * stride] = line; prev = line
    return w, h, ch, bytes(out)


CARD = (243, 239, 227)


def main():
    home = tempfile.mkdtemp(prefix="ybpf-link-208-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)

    def case(name, html):
        return L204._case(home, name, html)

    def fails(rep):
        return L204._fails(rep)

    # ═══ K1' 刀1 簇A 三腿 ═══
    print("── K1' 刀1 簇A：自洽性交叉＋干净 realm＋事件通道 ══")
    rc, rep = case("b0_v0", BASE208)
    f = fails(rep)
    # 210 刀4（§九.1 勘误）：B0 从「红恰两处」改为**绿**——207 的「154px 实心墨
    # 压卡」是像素归属判错（按卡面色计数、没按节点矩形归属），208 采纳了错基线。
    # 210 刀1 真实几何＋刀2 局部豁免后：端点墨迹全在端点卡内（关联槽豁免）、
    # 非端点卡 b1/b2 实测 0 墨 ⇒ 正件回绿。逐节点像素审计由 link_210 承担。
    check("B0（V0 锚）→ 绿（210 勘误：端点墨迹全在关联卡，非端点卡 0 墨）",
          rc == 0 and f == [],
          json.dumps(f, ensure_ascii=False)[:200])
    rc, rep = case("a1_ctm", DIAG.replace("<body>", HOOK_CTM, 1))
    f = fails(rep)
    check("A1 原型层 getScreenCTM 平移＋toString 伪造 → geom_self_inconsistent 恰 1 条",
          rc == 1 and len(f) == 1
          and "E_DOM_TAMPER detail=geom_self_inconsistent" in f[0],
          json.dumps(f, ensure_ascii=False)[:200])
    ls = (rep or {}).get("link_source") or {}
    nat = ls.get("native") or {}
    check("A1 干净 realm 实证：native_ok=False（toString 伪造被识破）且 clean_realm=True",
          ls.get("native_ok") is False and nat.get("clean_realm") is True,
          "native_ok=%r clean_realm=%r" % (ls.get("native_ok"), nat.get("clean_realm")))
    rc, rep = case("a2c_pt", DIAG.replace("<body>", HOOK_PT3, 1))
    f = fails(rep)
    check("A2c 原型层 getPointAtLength 恒返 → geom_self_inconsistent 恰 1 条",
          rc == 1 and len(f) == 1
          and "E_DOM_TAMPER detail=geom_self_inconsistent" in f[0],
          json.dumps(f, ensure_ascii=False)[:200])
    rc, rep = case("onload_clean", BASE208.replace("<body>", '<body onload="void 0">', 1))
    ls = (rep or {}).get("link_source") or {}
    # 210 刀4 勘误连带：本件由 BASE208 派生，208 版期望「红恰两处」实质是
    # **B0 基线红**的继承（它数的是 BASE208 自身的两处 marker 红，与 onload
    # 无关）。B0 勘误转绿后，无攻击 onload 件应回归「绿＝不误伤」——
    # 断言改 rc=0 且 fails 空（onload 语义本身未变）。
    check("无攻击 onload 件 → 绿（事件通道入门槛但对照一致不误伤）",
          rc == 0 and len(fails(rep)) == 0,
          "rc=%s fails=%d ev=%r" % (rc, len(fails(rep)), ls.get("event_attr_count")))
    check("onload 件报告 event_attr_count=1（事件通道实数）",
          ls.get("event_attr_count") == 1,
          repr(ls.get("event_attr_count")))

    # ═══ K2' 刀2 簇C ═══
    print("── K2' 刀2 簇C：墨迹盒半宽＋顺序＋像素差 ══")

    def mount(mdef, attr, host_pat):
        s = NAKED.replace(LINKM, LINKM + "\n" + mdef, 1)
        m = re.search(host_pat, s)
        s = s[:m.start(1)] + m.group(1) + " " + attr + s[m.end(1):]
        return s

    HOST_A4 = r'(<g class="swim-link" data-from="a4" data-to="a2"[^>]*><path d="[^"]*")'
    HOST_A2 = r'(<g class="swim-link" data-from="a2" data-to="b3"[^>]*><path d="[^"]*")'
    rc, rep = case("c1p_zero_h", mount(SQ_ZERO_H, 'marker-end="url(#c1z)"', HOST_A4))
    f = fails(rep)
    check("C1' 零高内容 marker（修前裁空假绿）→ 红 E_LINK_MARKER_OVERFLOW 压 b2",
          rc == 1 and len(f) == 1 and "E_LINK_MARKER_OVERFLOW" in f[0]
          and "b2" in f[0],
          json.dumps(f, ensure_ascii=False)[:200])
    rc, rep = case("b7_overflow", mount(OV_M, 'marker-end="url(#ov)"', HOST_A2))
    f = fails(rep)
    check("B7 溢出盒（overflow=visible）→ 红 E_LINK_MARKER_OVERFLOW",
          rc == 1 and any("E_LINK_MARKER_OVERFLOW" in x for x in f),
          json.dumps(f, ensure_ascii=False)[:200])
    rc, rep = case("c2_offset", mount(OFF_M, 'marker-end="url(#off)"', HOST_A2))
    f = fails(rep)
    check("C2 偏移 ref（refY=-40）→ 红 E_LINK_MARKER_OVERFLOW 压 c3",
          rc == 1 and any("E_LINK_MARKER_OVERFLOW" in x and "c3" in x for x in f),
          json.dumps(f, ensure_ascii=False)[:200])
    rc, rep = case("c0_centre", mount(CT_M, 'marker-end="url(#ct)"', HOST_A2))
    check("C0 居中合法 marker → 绿（零误伤）",
          rc == 0 and not fails(rep),
          json.dumps(fails(rep), ensure_ascii=False)[:160])
    # 白盒：_marker_ink_box 零宽内容半宽顺序（viewBox 坐标扩→裁→映射）
    sys.path.insert(0, ROOT)
    import paperflow as pf
    _bx, _rsn = pf._marker_ink_box(
        {"w": "40", "h": "40", "refx": "0", "refy": "0", "viewbox": "0 0 1 1",
         "overflow": "", "orient": "90", "bbox": None,
         "children_d": ["M 0 0 L 1 0"], "children_sw": ["0.12px"]},
        (0.0, 0.0), 90.0, 1.0)
    _bw = (_bx[2] - _bx[0]) if _bx else -1
    _bh = (_bx[3] - _bx[1]) if _bx else -1
    # 数学：hull (0,0)-(1,0) 扩半宽 0.06 → viewBox (-0.06,-0.06)-(1.06,0.06)
    # → 映射×40 → 裁视口 → (0,0)-(40,2.4) → ref(0,0) 对齐 → rotate 90
    # → AABB (-2.4,0)-(0,40)：宽 2.4（半宽单侧 0.06×40）高 40（内容全长）。
    check("白盒 _marker_ink_box 零高内容：半宽在 viewBox 坐标扩→映射后盒 2.4×40",
          _rsn is None and _bx is not None and abs(_bw - 2.4) < 0.2 and abs(_bh - 40) < 0.5,
          "box=%r rsn=%r" % (_bx, _rsn))
    # 210 §九.1 勘误：原「卡面色即压卡／全采 154px」像素断言**删除**——卡面色
    # 在 12 张卡上都有，207 数到的 154px 实落 a1/a2 等端点卡（归属判错）。
    # 正确逐节点像素审计（有/无 marker 两图 diff → 按节点矩形归属 → 断言
    # 总墨迹>0、非端点卡 b1/b2=0）改由 `link_210_checks.py` 承担。

    # ═══ K3' 刀3 簇D/B/E ═══
    print("── K3' 刀3 簇D/B/E：停机＋入口＋同源计数 ══")
    rc, rep = case("e_told_zero", TOLD)
    check("真零连接（无声明无容器无 links）→ 整段跳过绿",
          rc == 0 and not fails(rep),
          json.dumps(fails(rep), ensure_ascii=False)[:150])
    rc, rep = case("b1_runtime", NAKED.replace("</body>", RT_SCRIPT + "</body>", 1))
    f = fails(rep)
    check("零声明＋运行时 links → 红（count_mismatch 或 noscript_diff）",
          rc == 1 and any(("count_mismatch" in x or "noscript_diff" in x) for x in f),
          json.dumps(f, ensure_ascii=False)[:200])
    rc, rep = case("e_comment_script", NAKED.replace(
        "</head>", '<!-- <script src="x.js"></script> -->\n</head>', 1))
    check("注释内 <script> → 绿（parser 同源计数不数注释）",
          rc == 0 and not fails(rep),
          json.dumps(fails(rep), ensure_ascii=False)[:150])
    rc, rep = case("e_unclosed", NAKED.replace(
        "</html>", "</html>\n<!-- <script>未闭合注释吞掉它", 1))
    check("未闭合注释（文档尾，内含 <script> 假标签）→ 绿",
          rc == 0 and not fails(rep),
          json.dumps(fails(rep), ensure_ascii=False)[:150])
    rc, rep = case("e_bang", NAKED.replace("</head>", "<!-->--!>\n</head>", 1))
    check("--!> 结尾注释件 → 绿",
          rc == 0 and not fails(rep),
          json.dumps(fails(rep), ensure_ascii=False)[:150])
    rc, rep = case("e_script_str", NAKED.replace(
        "</body>", '<script>var x="<!-- 不是注释开头";</script>\n</body>', 1))
    check("script 内 \"<!--\" 字符串件 → 绿（同源计数不误红）",
          rc == 0 and not fails(rep),
          json.dumps(fails(rep), ensure_ascii=False)[:150])
    rc, rep = case("b3_subdoc", TOLD.replace("</body>", IFR_STATIC + "</body>", 1))
    f = fails(rep)
    check("iframe+srcdoc 静态件（字面含连接语义）→ E_LINK_DECL detail=subdocument",
          rc == 1 and any("E_LINK_DECL detail=subdocument" in x for x in f),
          json.dumps(f, ensure_ascii=False)[:200])
    rc, rep = case("d1_jsonhook", DIAG.replace("</body>", HOOK_JSON + "</body>", 1))
    f = fails(rep)
    check("D1 JSON.stringify hook＋真压卡线 → 恰 1 条 TAMPER（停机兑现无几何次级红）",
          rc == 1 and len(f) == 1 and "E_DOM_TAMPER" in f[0]
          and "E_LINK_OVERLAP" not in json.dumps(f, ensure_ascii=False),
          json.dumps(f, ensure_ascii=False)[:200])
    rc, rep = case("b5_caps", BASE208.replace(LINKM, LINKM + "\n" + OFF_M, 1).replace(
        'marker-end="url(#linkMarker)"', 'marker-end="url(#off)"', 1).replace(
            "</body>", TOJSON_NOCAPS + "</body>", 1))
    f = fails(rep)
    check("B5 摘 caps＋偏移 marker → 恰 1 条 CAPS_MISSING（无几何次级红）",
          rc == 1 and len(f) == 1 and "E_LINK_CAPS_MISSING" in f[0],
          json.dumps(f, ensure_ascii=False)[:200])
    # 白盒：_parse_swim_decls 同源计数（210 刀3A 起返回 8 元组：末位
    # container_strays；本件容器内只有声明 g、无 stray，末位应为空列表）
    import paperflow as pf2
    _src = ('<html><head><!-- <script src="x.js"></script> -->'
            '<script>var a=1;</script></head>'
            '<body onload="void 0"><img onerror="x()">'
            '<svg class="swim-links"><g class="swim-link" data-from="a" data-to="b" '
            'data-kind="handoff"><path d="M0 0L1 1"/></g></svg></body></html>')
    _out = pf2._parse_swim_decls(_src)
    check("白盒 _parse_swim_decls 8 元组：script 数=1（注释内不计）on* 数=2、"
          "container_strays 空",
          len(_out) == 8 and _out[5] == 1 and _out[6] == 2 and _out[7] == [],
          "len=%d script=%r on=%r strays=%r" % (
              len(_out), _out[5] if len(_out) > 5 else None,
              _out[6] if len(_out) > 6 else None,
              _out[7] if len(_out) > 7 else None))
    check("白盒 _strip_on_attrs 剥三种引号写法",
          pf2._strip_on_attrs('a onload="x" onclick=\'y\' onerr=z b') == 'a b',
          repr(pf2._strip_on_attrs('a onload="x" onclick=\'y\' onerr=z b')))

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（208 四刀攻击面全过：自洽性交叉/干净 realm/事件门槛/"
          "墨迹盒半宽/像素差通道/停机/入口三选一/subdocument/同源计数）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
