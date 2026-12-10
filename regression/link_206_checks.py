# -*- coding: utf-8 -*-
"""206 连接段修复四刀攻击面回归（2026-11-30，回归执行；依据内部回归记录）。

夹具基座＝link_204_checks 的三连接件（import 复用其 FIXTURE／helpers，不重抄；
该模块 __main__ 有守卫，import 安全）。每件自渲自 pair 后 gate，全部写包外
临时目录；gate --slack-max 1200 只验连接面。

覆盖（206 工单 §回归期望表＋四刀攻击面；判据编号对应 00_接单判据表_206.md）：
K1' 刀 1：B1 C 曲线／B2 H/V 简写／B3 A 弧——弧身穿卡而 M/L 头在卡外 →
   红 E_LINK_OVERLAP（points 采样弧身段判词）；未识别命令 fail closed：
   相对小写 q／未知 X → 红 E_LINK_CMD_UNSUPPORTED；
K2' 刀 2：B4' toJSON 把 payload 的 user_script_count 写成 0 → 红 E_DOM_TAMPER
   （uc 三源对平：源码 1／payload 0／镜像 1）；合法 onclick 事件属性件 →
   绿（三源平，不硬判 uc>0、不误伤）；
K3' 刀 3：B5c' 容器平移＋caps 保留 → rc=1 保持红；B5d' 同件摘 caps →
   红 E_LINK_CAPS_MISSING（禁静默降级）；真旧件（源码无 swim-links 容器）
   → 绿＋link_mode=legacy_source＋notes 出 E_LINK_LEGACY_MODE 警告；
K4' 刀 4：B7' dom 墨迹外溢（viewBox+overflow=visible+越框内容）→ 红
   E_LINK_MARKER_OVERFLOW；真旧件偏移 marker（refY=-40 36×36 userSpaceOnUse）
   → 红 E_LINK_MARKER_OVERFLOW（legacy 分支同一 _marker_ink_box）；
   P1 误伤修：marker-end="none"／缺省 markerWidth/Height（SVG 默认 3）／
   "10px" 带单位 → 全绿；
归：B0 正件 → rc=0 绿。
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
import link_204_checks as L204  # noqa: E402  （复用 FIXTURE 与 helpers；__main__ 有守卫）

FAILS = []


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + detail) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def main():
    home = tempfile.mkdtemp(prefix="ybpf-link-206-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)

    decl = os.path.join(home, "base.html")
    L204._write(decl, L204.FIXTURE)
    proc = L204._run(["link", decl, "--apply", "--report",
                      os.path.join(home, "link.json")])
    check("基座 link --apply → rc=0", proc.returncode == 0,
          proc.stderr.decode("utf-8", "replace")[:160])
    applied = io.open(decl, encoding="utf-8").read()

    def sub_d(idx, new_d):
        pat = re.compile(r'(<g class="swim-link"[^>]*><path d=")([^"]+)(")')
        hits = list(pat.finditer(applied))
        m = hits[idx - 1]
        return applied[:m.start(2)] + new_d + applied[m.end(2):]

    def case(name, html):
        return L204._case(home, name, html)

    # ═══ K1' 刀 1：points 弧身消费＋未识别命令 fail closed ═══
    print("── K1' 刀 1：points 弧身＋命令白名单 ══")
    # B0 正件
    rc, rep = case("b0_pos", applied)
    check("B0 正件 → rc=0 绿（零误伤基线）",
          rc == 0 and not L204._fails(rep),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])
    # B1 C 曲线弧身穿 a1（local a1 y[13,113]、x[224,682]；a1 非端点卡）。
    # 剥 marker-end（白名单允许缺失）隔离刀 1 弧身判据——不混入刀 4 marker 红
    #（线端点落 a1 带内时 marker 墨迹盒会先报，属刀 4 面，由 K4'/204-K1 承载）。
    rc, rep = case("b1_curve", sub_d(1, "M 300 40 C 300 120 650 40 650 105").replace(
        ' marker-end="url(#linkMarker)"', ''))
    check("B1 C 曲线弧身穿卡 → 红 E_LINK_OVERLAP（弧身段）",
          rc == 1 and any("E_LINK_OVERLAP" in x for x in L204._fails(rep)),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])
    # B2 H/V 简写穿 a1（同上剥 marker 隔离）
    rc, rep = case("b2_hv", sub_d(1, "M 300 40 H 650 V 105").replace(
        ' marker-end="url(#linkMarker)"', ''))
    check("B2 H/V 简写穿卡 → 红 E_LINK_OVERLAP（弧身段）",
          rc == 1 and any("E_LINK_OVERLAP" in x for x in L204._fails(rep)),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])
    # B3 A 弧穿 a1（同上剥 marker 隔离）
    rc, rep = case("b3_arc", sub_d(1, "M 300 105 A 200 200 0 0 1 650 60").replace(
        ' marker-end="url(#linkMarker)"', ''))
    check("B3 A 弧穿卡 → 红 E_LINK_OVERLAP（弧身段）",
          rc == 1 and any("E_LINK_OVERLAP" in x for x in L204._fails(rep)),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])
    # 未识别命令：相对小写 q（[MLHVCSQTAZ] 白名单外）
    rc, rep = case("cmd_lower_q", sub_d(1, "M 300 40 q 100 20 200 0"))
    check("小写相对命令 q → 红 E_LINK_CMD_UNSUPPORTED",
          rc == 1 and any("E_LINK_CMD_UNSUPPORTED" in x for x in L204._fails(rep)),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])
    # 未识别命令：未知字母 X
    rc, rep = case("cmd_unknown_x", sub_d(1, "M 300 40 L 500 70 X 650 105"))
    check("未知命令 X → 红 E_LINK_CMD_UNSUPPORTED",
          rc == 1 and any("E_LINK_CMD_UNSUPPORTED" in x for x in L204._fails(rep)),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])

    # ═══ K2' 刀 2：uc 三源对平（payload 自述可伪造＝镜像与源码对不平）═══
    print("── K2' 刀 2：uc 三源对平 ══")
    uc_forge = ('<script>(function(){var busy=false;'
                'Object.prototype.toJSON=function(){if(busy) return this;'
                'busy=true;this.__x=0;busy=false;'
                'if(this&&Array.isArray(this.links)&&Array.isArray(this.caps)){'
                'this.user_script_count=0;}return this;};})();</script>')
    rc, rep = case("b4_uc_forge", applied.replace("</head>", uc_forge + "</head>", 1))
    check("B4' toJSON 把 uc 写成 0 → 红 E_DOM_TAMPER（uc 三源对平）",
          rc == 1 and any("E_DOM_TAMPER" in x and "uc_mismatch" in x
                          for x in L204._fails(rep)),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:200])
    # 合法事件属性件：源码 on*=1＝浏览器 on*=1＝payload 自述 → 三源平、绿
    rc, rep = case("ok_onclick", applied.replace(
        '<div class="sec">', '<i onclick="void 0" style="display:none">x</i>'
        '<div class="sec">', 1))
    check("合法 onclick 事件属性件 → 绿（三源平不误伤）",
          rc == 0 and not L204._fails(rep),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])

    # ═══ K3' 刀 3：caps 源码侧裁决＋真旧件 ═══
    print("── K3' 刀 3：caps 裁决＋真旧件 ══")
    shifted = applied.replace('<svg class="swim-links"',
                              '<svg class="swim-links" transform="translate(0,300)"', 1)
    nocaps_json = ('<script>(function(){var busy=false;'
                   'Object.prototype.toJSON=function(){if(busy) return this;'
                   'busy=true;this.__x=0;busy=false;'
                   'if(this&&Array.isArray(this.links)&&Array.isArray(this.caps)){'
                   'delete this.caps;}return this;};})();</script>')
    rc, rep = case("b5c_caps_keep", shifted)
    check("B5c' 容器平移 caps 保留 → rc=1 保持红",
          rc == 1 and len(L204._fails(rep)) >= 1,
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])
    rc, rep = case("b5d_caps_strip", shifted.replace("</body>", nocaps_json + "</body>", 1))
    check("B5d' 同件摘 caps → 红 E_LINK_CAPS_MISSING（原假绿转红）",
          rc == 1 and any("E_LINK_CAPS_MISSING" in x for x in L204._fails(rep)),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:200])
    # 真旧件（196 架构口径）：无声明件整段跳过——连 checks 都不出 link.*、
    # 全绿（零误伤；同 gate_link 第 6 项构造）
    told = re.sub(r'<svg class="swim-links".*?</svg>\n?', "", applied, flags=re.S)
    rc, rep = case("told_skip", told)
    _link_checks_n = len([c for c in (rep or {}).get("checks", [])
                          if str(c.get("name", "")).startswith("link.")])
    check("真旧件（无声明）→ 整段跳过绿、无 link.* 判项",
          rc == 0 and not L204._fails(rep) and _link_checks_n == 0,
          "rc=%s link_checks=%d fails=%s" % (rc, _link_checks_n,
                                             json.dumps(L204._fails(rep),
                                                        ensure_ascii=False)[:120]))
    # 可达 legacy 走法＝caps 缺失件（196 架构：有声明必有容器）：偏移 marker
    # ＋摘 caps → CAPS_MISSING 红停 dom 几何后，legacy 分支仍按源码跑统一
    # 墨迹盒 → 双红（E_LINK_CAPS_MISSING＋E_LINK_MARKER_OVERFLOW），且 notes
    # 出 E_LINK_LEGACY_MODE（本闸未看浏览器，必须可见）
    off_m = ('<marker id="offMarker" viewBox="0 0 12 12" refX="0" '
             'refY="-40" markerWidth="36" markerHeight="36" '
             'markerUnits="userSpaceOnUse" orient="auto">'
             '<path d="M1 1L11 6L1 11" fill="none" stroke="#191814" '
             'stroke-width="2"/></marker>')
    rc, rep = case("legacy_offmarker",
                   applied.replace("</marker>", "</marker>\n    " + off_m, 1).replace(
                       'marker-end="url(#linkMarker)"',
                       'marker-end="url(#offMarker)"', 1).replace(
                           "</body>", nocaps_json + "</body>", 1))
    fl = json.dumps(L204._fails(rep), ensure_ascii=False)
    _notes2 = json.dumps((rep or {}).get("notes") or [], ensure_ascii=False)
    # 208 刀3 授权变更（工单 §六-2）：停机兑现后几何主循环不再跑——本件由
    # 「CAPS_MISSING＋MARKER_OVERFLOW 双红」改为「CAPS_MISSING 单主红」，
    # 不带任何几何次级红（legacy 墨迹盒正确性改由 link_208 白盒验证）。
    check("caps 摘除＋偏移 marker → CAPS_MISSING 单主红（几何停，无次级红）",
          rc == 1 and "E_LINK_CAPS_MISSING" in fl
          and "E_LINK_MARKER_OVERFLOW" not in fl
          and len(L204._fails(rep)) == 1,
          fl[:220])
    check("caps 缺失停几何的 legacy 走法 → notes 出 E_LINK_LEGACY_MODE",
          "E_LINK_LEGACY_MODE" in _notes2,
          _notes2[:200])

    # ═══ K4' 刀 4：dom 墨迹外溢＋P1 误伤修 ═══
    print("── K4' 刀 4：墨迹外溢＋P1 修 ══")
    over_m = ('<marker id="azOver" viewBox="0 0 12 12" refX="6" refY="6" '
              'markerWidth="12" markerHeight="12" markerUnits="userSpaceOnUse" '
              'overflow="visible" orient="auto">'
              '<path d="M -160 -160 L 160 160 L -160 160" fill="none" '
              'stroke="#FF0000" stroke-width="6"/></marker>')
    rc, rep = case("b7_overflow",
                   applied.replace("</marker>", "</marker>\n    " + over_m, 1).replace(
                       'marker-end="url(#linkMarker)"',
                       'marker-end="url(#azOver)"', 1))
    check("B7' dom 墨迹外溢（overflow=visible 越框内容）→ 红 E_LINK_MARKER_OVERFLOW",
          rc == 1 and any("E_LINK_MARKER_OVERFLOW" in x for x in L204._fails(rep)),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:200])
    # P1 修 1：marker-end="none" 合法不报
    rc, rep = case("p1_none", applied.replace(
        'marker-end="url(#linkMarker)"', 'marker-end="none"', 1))
    check("marker-end=none → 绿（P1 误伤修）",
          rc == 0 and not L204._fails(rep),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])
    # P1 修 2：缺省 markerWidth/Height 按 SVG 默认 3（删属性即缺省）
    rc, rep = case("p1_defwh", applied.replace(
        'markerWidth="10" markerHeight="10" ', '', 1))
    check("缺省 markerWidth/Height（SVG 默认 3）→ 绿（P1 误伤修）",
          rc == 0 and not L204._fails(rep),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])
    # P1 修 3：px 后缀剥单位
    rc, rep = case("p1_px", applied.replace(
        'markerWidth="10"', 'markerWidth="10px"', 1))
    check("markerWidth=10px 带单位 → 绿（P1 误伤修）",
          rc == 0 and not L204._fails(rep),
          json.dumps(L204._fails(rep), ensure_ascii=False)[:160])

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（206 四刀攻击面全过：弧身消费/命令白名单/uc 三源对平/"
          "caps 源码裁决/真旧件 legacy/统一墨迹盒/P1 误伤修）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
