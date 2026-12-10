# -*- coding: utf-8 -*-
"""196/§五：方案 B 专项回归——连接段 parser 统一取 path（白名单判据）。

独立脚本（裁定延续：负件固化脚本放包外思路的包内版，196 §五 明示
「落 regression/ 并注册进总 runner」——本脚本为包内授权新增，包面 55→56）。
用法：py -B regression/parser_b_checks.py
夹具＝gate_link_checks.FIXTURE 经 link --apply 成品派生；每例重新 render 出
同批 pair 再 gate（--slack-max 1200，只验连接判据、不验余量闸）。

覆盖：
1) 九类容器藏假 path（textarea／xmp／CDATA／畸形注释 --!>／title／template／
   defs／noscript／metadata）＋真 path 删除 → rc=1（token 以实测为准：容器是
   声明 g 的直接子级 ⇒ stray_element 先于 no_path，见回件口径申报）；
2) N1 嵌套 g 藏压卡线 → stray_element；N2 style d、N3 transform →
   unsupported_attr；N5 use → stray_element；
3) 容器藏 path＋直接压卡线 → E_LINK_OVERLAP、不报 multi_path（防遮蔽）；
4) 两个直接 path → multi_path；普通元素内 path → stray；
5) E4：单引号 d —— parser 现能认单引号，期望放行 rc=0（190 的 C7 期望改写，
   注明原因）；
6) E6：foreign-content（<svg><p><g class=swim-link>…）写进回归——判红或按
   「声明不在 swim-links 内」口径，实测记录；
7) data-link-count：link --apply 写回容器计数、gate 比对（一致 rc=0；篡改计数
   → count_mismatch；无属性旧成品不比对）；幂等（link 连跑两次字节相等）；
8) 白名单：正件形状零误伤；g/path 上白名单外属性 → unsupported_attr。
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
PF = os.path.join(ROOT, "paperflow.py")
sys.path.insert(0, HERE)
from gate_link_checks import FIXTURE  # noqa: E402

WORK = tempfile.mkdtemp(prefix="ybpf-196-checks-")
atexit.register(shutil.rmtree, WORK, ignore_errors=True)
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
CROSS = "M0 63 L2400 63"   # lanes 局部坐标：平移后压首卡 a1
FAILS = []


def run(*args):
    p = subprocess.run([sys.executable, "-B", PF, args[0]] + list(args[1:]),
                       capture_output=True, env=ENV)
    return p.returncode, p.stdout.decode("utf-8", "replace"), \
        p.stderr.decode("utf-8", "replace")


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else "｜" + str(detail)[:250]))
    if not cond:
        FAILS.append(name)


def one(fails, token):
    return [f for f in fails if token in f]


def _b0_errata_pass(fails):
    """210 补充单 A 族改签（210 刀4 B0 勘误连带）：208 授-1 的「红恰两处
    MARKER_OVERFLOW」建立在已撤回的 B0 基线（207 的 154px 归属判错）之上；
    210 刀1 真实几何＋刀2 局部豁免后，本套正件类几何按现判据全绿
    （rc=0、fails 空）。新底线＝零红，与 link_208 的 B0 勘误同口径。"""
    return not (fails or [])


decl = os.path.join(WORK, "decl.html")
io.open(decl, "w", encoding="utf-8", newline="\n").write(FIXTURE)
rr, _, re_ = run("link", decl, "--apply", "--report=" + os.path.join(WORK, "la.json"))
assert rr == 0, re_
applied = io.open(decl, encoding="utf-8").read()
gs = list(re.finditer(r'<g class="swim-link"[^>]*>.*?</g>', applied, re.S))
g0 = gs[0]
inner = g0.group(0)
start_tag = inner[:inner.index(">") + 1]
real_d = re.search(r'<path[^>]*\bd="([^"]*)"', inner).group(1)
drop = re.sub(r"<path[^>]*/>", "", inner, count=1)


def rep0(ni):
    return applied[:g0.start()] + ni + applied[g0.end():]


def gate(tag, text):
    h = os.path.join(WORK, tag + ".html")
    io.open(h, "w", encoding="utf-8", newline="\n").write(text)
    png = os.path.join(WORK, tag + ".png")
    pair = png + ".pair.json"
    rr2, _, re2 = run("render", h, png, "--canvas=2400x1700", "--template=swimlane-cn",
                      "--pair=" + pair, "--workdir=" + WORK)
    if rr2 != 0:
        return -9, [], "RENDER_FAIL " + re2[:200], h
    rp = os.path.join(WORK, tag + ".gate.json")
    grc, go, ge = run("gate", png, h, "--lang=cn", "--canvas=2400x1700",
                      "--pair=" + pair, "--slack-max", "1200", "--report=" + rp)
    fails = list(json.load(io.open(rp, encoding="utf-8")).get("fails") or []) \
        if os.path.isfile(rp) else []
    return grc, fails, go + ge, h


print("被测包：", ROOT)
# ── 0) 正件与零误伤 ──
rc, f, _, _ = gate("c0", applied)
check("C0 正件成品 → 全绿（210 刀4 B0 勘误连带）",
      rc == 0 and _b0_errata_pass(f),
      "rc=%s %s" % (rc, f))
old = re.sub(r'<svg class="swim-links".*?</svg>', "", applied, flags=re.S)
rc, f, _, _ = gate("c8", old)
check("C8 无连接旧件 rc=0、无 E_LINK", rc == 0 and not one(f, "E_LINK"), "rc=%s" % rc)
rc, f, _, _ = gate("z1", applied.replace('<g class="swim-link"', '<g class="ink swim-link"', 1))
check("z1 多class → 全绿（210 刀4 B0 勘误连带）",
      rc == 0 and _b0_errata_pass(f), "rc=%s %s" % (rc, f))
rc, f, _, _ = gate("z2", applied.replace('<g class="swim-link"', "<g class='swim-link'", 1))
check("z2 单引号class → 全绿（210 刀4 B0 勘误连带）",
      rc == 0 and _b0_errata_pass(f), "rc=%s %s" % (rc, f))
rc, f, _, _ = gate("z3", applied.replace('<svg class="swim-links"',
                                          '<svg class="grid swim-links"', 1))
check("z3 仅容器多class → 全绿（210 刀4 B0 勘误连带）",
      rc == 0 and _b0_errata_pass(f), "rc=%s %s" % (rc, f))

# ── 1) 九类容器藏假 path＋真 path 删除 → rc=1（token 口径见注释）──
containers = [
    ("textarea", "<textarea><path d='%s'></path></textarea>"),
    ("xmp", "<xmp><path d='%s'></path></xmp>"),
    ("cdata", None),                       # CDATA 段特殊构造
    ("malformed_comment", None),           # --!> 畸形注释
    ("title", "<title><path d='%s'></path></title>"),
    ("template", "<template><path d='%s'></path></template>"),
    ("defs", "<defs><path d='%s'></path></defs>"),
    ("noscript", "<noscript><path d='%s'></path></noscript>"),
    ("metadata", "<metadata><path d='%s'></path></metadata>"),
]
for name, tpl in containers:
    if name == "cdata":
        blob = "<![CDATA[<path d='%s'></path>]]>" % CROSS
    elif name == "malformed_comment":
        blob = "<!-- <path d='%s'></path> --!>" % CROSS
    else:
        blob = tpl % CROSS
    text = rep0(drop.replace("</g>", blob + "</g>", 1))
    rc, f, _, _ = gate("c9_" + name, text)
    check("九类容器 %s（真path删＋藏假path）→ rc=1" % name,
          rc == 1 and len(one(f, "E_LINK_DECL")) >= 1,
          "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))

# ── 2) N 系列（195）──
rc, f, _, _ = gate("n1", rep0(inner.replace(
    "</g>", '<g><path d="%s"/></g></g>' % CROSS, 1)))
check("N1 嵌套 g 藏压卡线 → rc=1 且 stray_element（g 进 stray）",
      rc == 1 and len(one(f, "stray_element")) >= 1,
      "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))
rc, f, _, _ = gate("n2", rep0(start_tag +
                              '<path d="M1 1 L2 2" style="d:path(\'%s\')"/></g>' % CROSS))
check("N2 path 带 style（CSS d 搬线）→ rc=1 且 unsupported_attr",
      rc == 1 and len(one(f, "unsupported_attr")) >= 1,
      "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))
rc, f, _, _ = gate("n3", rep0(start_tag +
                              '<path d="M1 1 L2 2" transform="translate(399,62) scale(400,1)"/></g>'))
check("N3 path 带 transform → rc=1 且 unsupported_attr",
      rc == 1 and len(one(f, "unsupported_attr")) >= 1,
      "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))
n5_inner = re.sub(r"<path[^>]*/>", '<path d="M1 1 L2 2"/><use href="#cx"/>',
                  inner, count=1)
rc, f, _, _ = gate("n5", rep0(n5_inner))
check("N5 无害path＋use 引用（引用型元素）→ rc=1 且 stray_element",
      rc == 1 and len(one(f, "stray_element")) >= 1,
      "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))

# ── 3) 防遮蔽：script 藏无害 path＋真 path 改成压卡线 → E_LINK_OVERLAP、不报 multi_path ──
m1_inner = inner.replace(real_d, CROSS, 1).replace(
    "</g>", "<script>var s='<path d=\"M1 1 L2 2\"/>';</script></g>", 1)
rc, f, _, _ = gate("m1", rep0(m1_inner))
check("防遮蔽 script 藏 path＋真压卡线 → rc=1 且 E_LINK_OVERLAP（不报 multi_path）",
      rc == 1 and len(one(f, "E_LINK_OVERLAP")) >= 1 and not one(f, "multi_path"),
      "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))

# ── 4) multi_path／stray 明细 ──
rc, f, _, _ = gate("m2", rep0(inner.replace(
    "</g>", '<path d="%s"/></g>' % CROSS, 1)))
check("两个直接 path → rc=1 且 multi_path(2)",
      rc == 1 and len(one(f, "multi_path")) >= 1, "rc=%s" % rc)
rc, f, _, _ = gate("m3", rep0(inner.replace(
    "</g>", '<image href="x.png"/></g>', 1)))
check("普通元素（image）直接子级 → rc=1 且 stray_element",
      rc == 1 and len(one(f, "stray_element")) >= 1, "rc=%s" % rc)

# ── 5) E4：单引号 d —— parser 现能认单引号，放行 rc=0（190 C7 期望改写）──
sq = applied.replace('d="' + real_d + '"', "d='" + real_d + "'", 1)
rc, f, _, _ = gate("e4", sq)
check("E4 单引号 d → 全绿（parser 认单引号放行；210 刀4 B0 勘误连带）",
      rc == 0 and _b0_errata_pass(f), "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))

# ── 6) E6：foreign-content（<svg><p><g class=swim-link>…）──
# 独立复核 E6：HTMLParser 照常嵌套（浏览器在 <p> 处跳出 SVG）——按「比 g 更深/形状
# 畸形」口径实测记录；196 期望＝声明仍在容器内、parser 采集照常，判定不特殊化。
fc = applied.replace("</svg>",
                     "<p><g class=\"swim-link\" data-from=\"a2\" data-to=\"b3\" "
                     "data-kind=\"handoff\" data-link-sig=\"%s\"><path d=\"M1 1 L2 2\"/>"
                     "</g></p></svg>" % __import__("hashlib").sha256(
                         b"a2|b3|handoff").hexdigest()[:8], 1)
rc, f, raw, _ = gate("e6", fc)
print("      E6 foreign-content 实测：rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))
check("E6 foreign-content 已实测并记录（信息级，不设硬期望）",
      isinstance(rc, int), "")

# ── 7) data-link-count：写回／比对／篡改／幂等 ──
check("data-link-count 写回容器", 'data-link-count="6"' in applied, "")
d2 = os.path.join(WORK, "d2.html")
io.open(d2, "w", encoding="utf-8", newline="\n").write(applied)
p1, _, _ = run("link", d2, "--apply", "--report=" + os.path.join(WORK, "lb1.json"))
s1 = io.open(d2, "rb").read()
p2, _, _ = run("link", d2, "--apply", "--report=" + os.path.join(WORK, "lb2.json"))
s2 = io.open(d2, "rb").read()
check("data-link-count 幂等：link 连跑两次 rc=0 且字节相等",
      p1 == 0 and p2 == 0 and s1 == s2,
      "rc=%s/%s eq=%s" % (p1, p2, s1 == s2))
tampered = applied.replace('data-link-count="6"', 'data-link-count="5"', 1)
rc, f, _, _ = gate("dc1", tampered)
check("篡改 data-link-count=5 → rc=1 且 count_mismatch",
      rc == 1 and len(one(f, "count_mismatch")) >= 1,
      "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))
nostamp = applied.replace(' data-link-count="6"', "", 1)
rc, f, _, _ = gate("dc2", nostamp)
check("无 data-link-count 的旧成品 → 全绿（缺失跳过不比对；210 刀4 B0 勘误连带）",
      rc == 0 and _b0_errata_pass(f), "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))

# ── 8) 白名单误伤面 ──
rc, f, _, _ = gate("w1", rep0(start_tag +
                              '<path d="%s" fill="none" stroke="#191814" '
                              'stroke-width="3" marker-end="url(#linkMarker)"/></g>'
                              % real_d))
check("白名单内表现属性 → 全绿（正件形状等价；210 刀4 B0 勘误连带）",
      rc == 0 and _b0_errata_pass(f),
      "rc=%s fails=%s" % (rc, json.dumps(f, ensure_ascii=False)[:180]))
rc, f, _, _ = gate("w2", rep0(inner.replace(
    "</g>", '<g data-extra="1"></g></g>', 1)))
check("g 上白名单外属性（子级 g）→ rc=1 且 stray_element",
      rc == 1 and len(one(f, "stray_element")) >= 1, "rc=%s" % rc)

n = 27
print("parser_b_checks 总计：%d 项，FAIL %d" % (n, len(FAILS)))
sys.exit(1 if FAILS else 0)
