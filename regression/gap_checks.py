# -*- coding: utf-8 -*-
"""168/§五：S03 单段空白判据与 probe 动态建议回归。

独立脚本，不并入 run.py 的 8/9；夹具用包内正样本件＋包外临时目录。
覆盖（工单 §五 六项）：
1) 正样本 pos_gap_explicit（显式 130px／slack≈33≤100）：probe max_gap≈130、
   max_gap_ok=false、explicit 话术成对给值（≤88＋补 42＋余量 33→75）；gate 命中
   「单段空白」token、rc≠0，且 slack 闸不红（判据独立生效，工单 §四 的反假绿要求）；
2) 正常成功件 pos_mainline_3cards：max_gap≤64、max_gap_ok=true、suggestions=[]、
   来源全 explicit、gate 全闸 rc=0；
3) 反样本 mainline-cn（auto 465.9＋slack 466）：max_gap≈465.9、来源 flex_auto、
   suggestions 是 auto 方向＋数值区间话术（含「别那么做」「不重复判红」与「降后余量约」类数值）；
   gate fails 同报「画布空洞」与「单段空白」各一次——两视角并存、判词不逐段重复；
4) 旧件跳过与 fail closed（单元级，不启 Edge）：_parse_dom_payload 无 GAP 段 →
   gap=None（gate 侧 notes 记「旧件无单段采样，跳过」、不产生 fail）；GAP JSON 坏 →
   E_DOM_SNAPSHOT 不静默；canvas_delta 复测找不到 body height 规则 → fail closed；
5) 零高块合并＋gap 0.0 保留：零高 .zg（margin 60/60）夹在甲乙之间——若被跳过
   拆段则两段各 60 假绿，合并后单段 ≈120 判红；丙丁紧贴 gap 0.0 保留；
6) 来源判定：explicit 件 Δ0（正样本／成功件／零高件全 explicit）、auto 件 Δ200
   （mainline motto→foot 段 flex_auto），外层 source_probe=="delta"。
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
G = os.path.join(ROOT, "paperflow.py")
CASES = os.path.join(HERE, "cases")
TPL = os.path.join(ROOT, "templates")
sys.path.insert(0, ROOT)

POS_GAP = os.path.join(CASES, "pos_gap_explicit.html")
POS_OK = os.path.join(CASES, "pos_mainline_3cards.html")
MAINLINE = os.path.join(TPL, "mainline-cn.html")

FAILS = []


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + detail) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def _write(path, text):
    io.open(path, "w", encoding="utf-8", newline="").write(text)


def _probe(html, canvas, home, name):
    rep = os.path.join(home, name)
    p = subprocess.run([sys.executable, "-B", G, "probe", html,
                        "--canvas=" + canvas, "--report", rep], capture_output=True)
    obj = None
    if os.path.isfile(rep):
        obj = json.loads(io.open(rep, encoding="utf-8").read())
    return p.returncode, obj


_STAGE_ASSET_RE = re.compile(
    r"(?:src|href)\s*=\s*['\"]([^'\"]+)['\"]"
    r"|url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", re.IGNORECASE)


def _stage(html, home):
    """跨盘兼容：把源 HTML 按字节复制进 home，供带 --pair 的 render 使用。

    包装盘与系统 TEMP 可能不同盘（包装 D 盘、home 在 C 盘），render 写 pair 需相对
    路径，跨盘会 E_PAIR_MISMATCH/pair_cross_drive 不产 PNG。先把源 HTML 复制进 home
    （同盘），与产品报错指引「把 HTML 复制到输出目录后再渲」一致。
    守卫：只复制 HTML 本体，若夹具带相对资源（src/href/url，且非 http(s)/#/data:），
    复制后相对路径会改指 home、渲染静默变，直接 E_STAGE_ASSET 明说，不悄悄变。"""
    text = io.open(html, encoding="utf-8").read()
    for m in _STAGE_ASSET_RE.finditer(text):
        ref = m.group(1) or m.group(2)
        if ref and not ref.startswith(("http://", "https://", "#", "data:")):
            raise RuntimeError(
                "E_STAGE_ASSET：夹具 %s 引用相对资源 %r；_stage 只复制 HTML 本体，"
                "请连资源一起 stage，或改用无外部引用的夹具" % (html, ref))
    staged = os.path.join(home, "stage_" + os.path.basename(html))
    if os.path.abspath(staged) != os.path.abspath(html):
        shutil.copyfile(html, staged)
    return staged


def _render_no_pair(html, png, canvas):
    p = subprocess.run([sys.executable, "-B", G, "render", html, png,
                        "--canvas=" + canvas], capture_output=True)
    return p.returncode


def _render_pair(html, png, canvas, template, home):
    pair = png + ".pair.json"
    p = subprocess.run([sys.executable, "-B", G, "render", html, png,
                        "--canvas=" + canvas, "--template=" + template,
                        "--pair=" + pair, "--workdir=" + home],
                       capture_output=True)
    return p.returncode, pair


def _gate_pair(png, html, canvas, pair, home, name):
    rep = os.path.join(home, name)
    p = subprocess.run([sys.executable, "-B", G, "gate", png, html, "--lang=cn",
                        "--canvas=" + canvas, "--pair", pair, "--report", rep],
                       capture_output=True)
    obj = None
    if os.path.isfile(rep):
        obj = json.loads(io.open(rep, encoding="utf-8").read())
    return p.returncode, obj


def _gate_nopair(png, html, canvas, home, name):
    rep = os.path.join(home, name)
    p = subprocess.run([sys.executable, "-B", G, "gate", png, html, "--lang=cn",
                        "--canvas=" + canvas, "--report", rep],
                       capture_output=True)
    obj = None
    if os.path.isfile(rep):
        obj = json.loads(io.open(rep, encoding="utf-8").read())
    return p.returncode, obj


ZERO_FIXTURE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>S03 零高合并与 0.0 保留自测</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{background:#FAF8F2}
body{width:2400px;height:600px;position:relative;overflow:hidden;
  font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:#191814;
  padding:20px 40px;display:flex;flex-direction:column}
.blk{background:#F3EFE3;border:1px solid #D8D2C2}
.zg{height:0;margin:60px 0}
</style>
</head>
<body>
<div class="blk" style="height:100px">甲段</div>
<div class="zg"></div>
<div class="blk" style="height:100px">乙段</div>
<div class="blk" style="height:40px;margin-top:0">丙段</div>
<div class="blk" style="height:40px">丁段</div>
</body>
</html>
"""


def main():
    home = tempfile.mkdtemp(prefix="ybpf-gap-checks-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)

    # ── 1) 正样本：probe 读数＋explicit 话术 ──
    rc, rep = _probe(POS_GAP, "2400x1000", home, "pos.json")
    check("1 正样本 probe rc=0", rc == 0 and (rep or {}).get("ok") is True,
          "rc=%s" % rc)
    check("1 正样本 slack 0..100（slack 闸不红的前提）",
          rep.get("slack") is not None and 0 <= rep["slack"] <= 100,
          "slack=%s" % rep.get("slack"))
    check("1 正样本 max_gap≈130 且判红",
          rep.get("max_gap") is not None and 128.0 <= rep["max_gap"] <= 132.0
          and rep.get("max_gap_ok") is False and rep.get("threshold") == 100,
          json.dumps({k: rep.get(k) for k in
                      ("max_gap", "max_gap_ok", "threshold")}, ensure_ascii=False))
    sug = rep.get("suggestions") or []
    check("1 正样本 explicit 话术成对给值（≤88＋补量＋余量变化）",
          len(sug) == 1 and "收到 ≤88" in sug[0] and "补" in sug[0]
          and "余量会从" in sug[0] and "可能撞 slack-max" in sug[0],
          json.dumps(sug, ensure_ascii=False)[:220])
    check("1 正样本来源全 explicit（Δ0）且 source_probe=delta",
          rep.get("source_probe") == "delta"
          and (rep.get("gap_sources") or []) == ["explicit"] * 6,
          json.dumps(rep.get("gap_sources"), ensure_ascii=False))

    # ── 1b) 正样本：gate 命中「单段空白」且 slack 闸不红 ──
    png = os.path.join(home, "pos_gap.png")
    rrc = _render_no_pair(POS_GAP, png, "2400x1000")
    grc, grep_obj = _gate_nopair(png, POS_GAP, "2400x1000", home, "pos_gate.json")
    fails = (grep_obj or {}).get("fails", [])
    gap_fails = [f for f in fails if "单段空白" in f]
    names = {c.get("name"): c.get("status")
             for c in (grep_obj or {}).get("checks", [])}
    check("1b 正样本 render rc=0", rrc == 0, "rc=%s" % rrc)
    check("1b 正样本 gate rc≠0 且 fails 含「单段空白」恰 1 次",
          grc != 0 and len(gap_fails) == 1,
          "rc=%s fails=%s" % (grc, json.dumps(fails, ensure_ascii=False)[:220]))
    check("1b 正样本 slack 闸不红（判据独立生效）",
          names.get("slack") == "pass"
          and not any("画布空洞" in f or "内容溢出画布" in f for f in fails),
          json.dumps(fails, ensure_ascii=False)[:220])
    check("1b 正样本 gap.max 判项 fail 且报告带阈值三元组",
          names.get("gap.max") == "fail"
          and grep_obj.get("max_gap_ok") is False
          and grep_obj.get("threshold") == 100
          and grep_obj.get("max_gap") is not None,
          json.dumps({k: grep_obj.get(k) for k in
                      ("max_gap", "max_gap_ok", "threshold")}, ensure_ascii=False))

    # ── 2) 正常成功件：不红 ──
    rc, orep = _probe(POS_OK, "2400x1700", home, "ok.json")
    check("2 成功件 probe max_gap≤64.5 且 ok",
          rc == 0 and orep.get("max_gap") is not None
          and orep["max_gap"] <= 64.5 and orep.get("max_gap_ok") is True,
          json.dumps({k: orep.get(k) for k in ("max_gap", "max_gap_ok")},
                     ensure_ascii=False))
    check("2 成功件 suggestions 空、来源全 explicit",
          orep.get("suggestions") == []
          and orep.get("source_probe") == "delta"
          and set(orep.get("gap_sources") or []) == {"explicit"},
          json.dumps(orep.get("gap_sources"), ensure_ascii=False))
    ok_png = os.path.join(home, "ok.png")
    ok_html = _stage(POS_OK, home)
    rrc2, ok_pair = _render_pair(ok_html, ok_png, "2400x1700", "mainline-cn", home)
    grc2, ogrep_obj = _gate_pair(ok_png, ok_html, "2400x1700", ok_pair, home,
                                 "ok_gate.json")
    check("2 成功件 render+gate 全闸 rc=0",
          rrc2 == 0 and grc2 == 0 and (ogrep_obj or {}).get("fails") == [],
          "rrc=%s grc=%s fails=%s" % (rrc2, grc2,
                                      json.dumps((ogrep_obj or {}).get("fails"),
                                                 ensure_ascii=False)[:200]))

    # ── 3) 反样本 mainline：auto 段来源与方向话术 ──
    rc, mrep = _probe(MAINLINE, "2400x1700", home, "ml.json")
    mgaps = mrep.get("gaps") or []
    msrcs = mrep.get("gap_sources") or []
    worst_idx = -1
    if mgaps:
        worst_idx = max(range(len(mgaps)),
                        key=lambda i: float((mgaps[i] or {}).get("gap") or 0.0))
    check("3 mainline max_gap≈465.9 且判红",
          rc == 0 and mrep.get("max_gap") is not None
          and 430.0 <= mrep["max_gap"] <= 500.0
          and mrep.get("max_gap_ok") is False,
          "max_gap=%s" % mrep.get("max_gap"))
    check("3 mainline 最大段来源 flex_auto（Δ200）",
          worst_idx >= 0 and worst_idx < len(msrcs)
          and msrcs[worst_idx] == "flex_auto"
          and mrep.get("source_probe") == "delta",
          "srcs=%s worst=%d" % (json.dumps(msrcs, ensure_ascii=False), worst_idx))
    msug = mrep.get("suggestions") or []
    check("3 mainline auto 话术含方向＋数值区间（贴底/别那么做/不重复判红，且带降后余量数值）",
          len(msug) == 1 and "贴底对齐" in msug[0] and "别那么做" in msug[0]
          and "不重复判红" in msug[0] and "降后余量约" in msug[0]
          and "降画布高约" in msug[0],
          json.dumps(msug, ensure_ascii=False)[:220])
    ml_png = os.path.join(home, "ml.png")
    ml_html = _stage(MAINLINE, home)
    rrc3, ml_pair = _render_pair(ml_html, ml_png, "2400x1700", "mainline-cn", home)
    grc3, mgrep_obj = _gate_pair(ml_png, ml_html, "2400x1700", ml_pair, home,
                                 "ml_gate.json")
    mfails = (mgrep_obj or {}).get("fails", [])
    check("3 mainline gate rc≠0 且「画布空洞」「单段空白」并存、单段空白仅 1 次",
          rrc3 == 0 and grc3 != 0
          and sum(1 for f in mfails if "画布空洞" in f) == 1
          and sum(1 for f in mfails if "单段空白" in f) == 1,
          "rc=%s fails=%s" % (grc3, json.dumps(mfails, ensure_ascii=False)[:220]))

    # ── 3b) §五-3 gate 级「不被 gap.max 重复报」：--slack-max 500 放宽语境 ──
    # 单段阈值联动 slack-max（168 施工裁定，回件申报）：空壳 auto 465.9 ≤500.5
    # 不判红、slack 466 ≤500 不红——空壳母版调试语境 rc=0。
    rep5 = os.path.join(home, "ml_gate500.json")
    p500 = subprocess.run([sys.executable, "-B", G, "gate", ml_png, ml_html,
                           "--lang=cn", "--canvas=2400x1700",
                           "--slack-max", "500", "--pair", ml_pair,
                           "--report", rep5], capture_output=True)
    m5 = json.loads(io.open(rep5, encoding="utf-8").read())
    f5 = m5.get("fails", [])
    check("3b mainline --slack-max 500 → rc=0 且无「单段空白」（不重复报）",
          p500.returncode == 0 and m5.get("ok") is True
          and not any("单段空白" in f for f in f5)
          and m5.get("max_gap_ok") is True and m5.get("threshold") == 500,
          "rc=%s fails=%s thr=%s" % (p500.returncode,
                                     json.dumps(f5, ensure_ascii=False)[:200],
                                     m5.get("threshold")))

    # ── 4) 旧件跳过与 fail closed（单元级，不启 Edge）──
    import paperflow as pf
    marker = "TOK"
    txt_no_gap = ('<pre data-paperflow-probe="%s">VT=abc\nFOOT=%%7B%%7D</pre>'
                  % marker)
    # 199 C0：_parse_dom_payload 返回五→六元组（新增 VIS 段，无 VIS 段为 None）——
    # 白盒解包同步，断言语义不变。200 C1：六→七元组（新增 LINK 段，无 LINK
    # 段为 None），同步解包，断言语义不变。
    t4, f4, g4, gp4, x4, lk4, b4 = pf._parse_dom_payload(txt_no_gap, marker)
    check("4 旧件无 GAP 段 → gap=None（gate 侧整体跳过不判红）",
          gp4 is None and g4 is None and t4 == "abc",
          "gap=%r geom=%r" % (gp4, g4))
    txt_bad_gap = ('<pre data-paperflow-probe="%s">VT=abc\nGAP=%%7B%%22a%%22</pre>'
                   % marker)
    raised = ""
    try:
        pf._parse_dom_payload(txt_bad_gap, marker)
    except RuntimeError as e:
        raised = str(e)
    check("4 GAP JSON 坏 → E_DOM_SNAPSHOT fail closed",
          "E_DOM_SNAPSHOT" in raised and "GAP" in raised, raised[:160])
    no_body = os.path.join(home, "no_body_height.html")
    _write(no_body, "<html><head><style>body{width:100px}</style></head>"
                    "<body><p>x</p></body></html>")
    raised2 = ""
    try:
        pf._visible_dom_snapshot(no_body, canvas_delta=200)
    except RuntimeError as e:
        raised2 = str(e)
    check("4 canvas_delta 复测无 body height 规则 → fail closed",
          "E_DOM_SNAPSHOT" in raised2, raised2[:160])

    # ── 5) 零高块合并＋0.0 保留（构造件，probe 级）──
    zpath = os.path.join(home, "zero_gap.html")
    _write(zpath, ZERO_FIXTURE)
    rc, zrep = _probe(zpath, "2400x600", home, "zero.json")
    zgaps = zrep.get("gaps") or []
    zmax = zrep.get("max_gap")
    check("5 零高合并：max_gap≈120 判红（拆段会假绿成 60）",
          rc == 0 and zmax is not None and 110.0 <= zmax <= 130.0
          and zrep.get("max_gap_ok") is False,
          json.dumps({k: zrep.get(k) for k in ("max_gap", "max_gap_ok")},
                     ensure_ascii=False))
    check("5 合并语义：gaps 恰 3 段且含 0.0（between 跳过零高块索引）",
          len(zgaps) == 3 and zgaps[0].get("between") == "0>2"
          and any(float(g.get("gap") or 0.0) == 0.0 for g in zgaps),
          json.dumps(zgaps, ensure_ascii=False))
    check("5 零高件来源全 explicit（Δ0）、话术成对",
          zrep.get("source_probe") == "delta"
          and set(zrep.get("gap_sources") or []) == {"explicit"}
          and all("收到 ≤88" in s for s in (zrep.get("suggestions") or [])),
          json.dumps(zrep.get("gap_sources"), ensure_ascii=False))

    # ── 6) #29 P1-A：溢出态——中间块 .rule 归零致两次采样段数不等（WB 坏件正例）──
    NEG_OVF = os.path.join(CASES, "neg_gap_overflow_rule_zero.html")
    POS_OVF = os.path.join(CASES, "pos_gap_overflow_padded1900.html")
    rc, nrep = _probe(NEG_OVF, "2400x1700", home, "neg_ovf.json")
    nsrc = nrep.get("gap_sources") or []
    nsug = nrep.get("suggestions") or []
    check("6 溢出件 slack<0 且 8 段", rc == 0 and nrep.get("slack") is not None
          and nrep["slack"] < 0 and len(nrep.get("gaps") or []) == 8,
          json.dumps({k: nrep.get(k) for k in ("slack", "gaps")}, ensure_ascii=False)[:200])
    # 实测（29 回件申报）：6 段 explicit＋2 段 unknown——`6>7` 零高段在二次采样
    # 复现（gap1 0.0→gap2 104.3，Δ104.3 不贴 200／0，按「不硬猜」落 unknown），
    # `7>9` 在 gap2 无键；工单预期「≥7 段判出／unknown ≤1」过乐观。
    check("6 溢出件 sources 不再一票全 unknown（6 段 explicit、2 段 unknown）、长度恒等 8",
          len(nsrc) == 8 and nsrc.count("explicit") == 6
          and nsrc.count("unknown") == 2,
          json.dumps(nsrc, ensure_ascii=False))
    check("6 溢出件 末段 7>9 对齐落 unknown（gap2 无此键）",
          nsrc[-1] == "unknown",
          json.dumps(nsrc, ensure_ascii=False))
    check("6 溢出话术在首条且含「超画布」「收间距」",
          len(nsug) >= 1 and "超画布" in nsug[0] and "收间距" in nsug[0],
          json.dumps(nsug, ensure_ascii=False)[:200])
    check("6 未判 note 存在（含「未判」与「Δgap」，不硬归因）",
          any("未判" in n and "Δgap" in n for n in (nrep.get("notes") or [])),
          json.dumps(nrep.get("notes"), ensure_ascii=False))
    # 对照件 body 1900：须用 --canvas=2400x1900 探（slack=1900−1796=+104 ≥0），
    # 用 1700 探仍溢出，不是对照。
    rc, prep = _probe(POS_OVF, "2400x1900", home, "pos_ovf.json")
    psrc = prep.get("gap_sources") or []
    check("6 对照件（body1900，canvas1900，slack≥0）段数相等走原路径、无 unknown、无溢出话术、无 note",
          rc == 0 and prep.get("slack") >= 0 and len(psrc) == 9
          and "unknown" not in psrc
          and not any("超画布" in s for s in (prep.get("suggestions") or []))
          and not (prep.get("notes") or []),
          json.dumps({k: prep.get(k) for k in ("slack", "gap_sources", "suggestions", "notes")},
                     ensure_ascii=False)[:300])

    # ── 7) #30 P1-2：非溢出态 unknown 也挂 note（多 auto 段平分余量，Δgap 不贴 0／200）──
    GREEN_2AUTO = os.path.join(CASES, "gap_two_auto_green.html")
    rc, grepp = _probe(GREEN_2AUTO, "2400x1700", home, "green_2auto.json")
    gsrc = grepp.get("gap_sources") or []
    gnotes = grepp.get("notes") or []
    gsug = grepp.get("suggestions") or []
    check("7 非溢出件 rc=0 且 slack>0", rc == 0 and grepp.get("slack") is not None
          and grepp["slack"] > 0, json.dumps(grepp.get("slack")))
    check("7 sources 含 unknown（段数相等但 Δgap 不贴 0／200）",
          "unknown" in gsrc, json.dumps(gsrc, ensure_ascii=False))
    check("7 非溢出态也挂 note（含「未判」）",
          any("未判" in n for n in gnotes), json.dumps(gnotes, ensure_ascii=False))
    check("7 非溢出态不挂溢出话术（suggestions 不含「超画布」）",
          not any("超画布" in s for s in gsug),
          json.dumps(gsug, ensure_ascii=False)[:200])

    # ── 8) 4A O-3：gap_sources_detail／gap_sources_summary 分因（只读字段，不改判红）。
    #        工单 3 个 case：①正件 detail/summary ②溢出分因 ③平分标记 ──
    _det = rep.get("gap_sources_detail") or []
    _sum = rep.get("gap_sources_summary") or {}
    check("8 O-3 ①正件 detail 全 explicit/delta_0、与 gap_sources 逐位对应、summary explicit=total=6",
          len(_det) == 6 and all(x.get("source") == "explicit"
                                 and x.get("why") == "delta_0" for x in _det)
          and [x.get("source") for x in _det] == (rep.get("gap_sources") or [])
          and _sum.get("total") == 6 and _sum.get("explicit") == 6
          and _sum.get("unknown") == 0 and _sum.get("flex_auto") == 0
          and _sum.get("count_mismatch") is False and _sum.get("shared_auto_split") == 0,
          json.dumps({"det": _det, "sum": _sum}, ensure_ascii=False)[:260])
    _ndet = nrep.get("gap_sources_detail") or []
    _nsum = nrep.get("gap_sources_summary") or {}
    _nwhy = [x.get("why") for x in _ndet]
    check("8 O-3 ②溢出件分因：≥1 key_missing_in_second＋≥1 delta_not_0_or_200、长度 8、summary 对得上",
          len(_ndet) == 8 and _nwhy.count("key_missing_in_second") >= 1
          and _nwhy.count("delta_not_0_or_200") >= 1
          and _nsum.get("total") == 8 and _nsum.get("explicit") == 6
          and _nsum.get("unknown") == 2 and _nsum.get("count_mismatch") is True
          and _nsum.get("shared_auto_split") == 0,
          json.dumps({"why": _nwhy, "sum": _nsum}, ensure_ascii=False))
    _gdet = grepp.get("gap_sources_detail") or []
    _gsum = grepp.get("gap_sources_summary") or {}
    _gwhy = [x.get("why") for x in _gdet]
    _shared = _gwhy.count("delta_200_shared")
    check("8 O-3 ③平分件：unknown 段标 delta_200_shared、summary 与 details 对得上、"
          "note 含「平分」且保留「未判」「Δgap」token",
          "unknown" in (grepp.get("gap_sources") or []) and _shared >= 2
          and _gsum.get("shared_auto_split") == _shared
          and _gsum.get("unknown") == (grepp.get("gap_sources") or []).count("unknown")
          and any("平分" in n for n in gnotes)
          and any("未判" in n and "Δgap" in n for n in gnotes),
          json.dumps({"why": _gwhy, "sum": _gsum, "notes": gnotes}, ensure_ascii=False)[:300])

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（正样本判红＋成功件不红＋mainline auto 分流＋旧件跳过"
          "＋零高合并＋来源 Δ 判定全过）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
