# -*- coding: utf-8 -*-
"""#23 link 拥挤提示专项回归（6 用例，独立脚本，不并入 8/9）。

夹具内嵌（照 link_checks.py 的 2 lane×4 col FIXTURE 复制一份，不 import 其他测试套），
读写全部在包外临时目录：
1) 正常件单条 → crowding_count=0、无 crowding 字段、stderr 无 [warn]；
2) 同槽 3 条（边界）→ 第 3 条 x_offset=-4（§2：仍 ±4）、crowding_count=0、无 [warn]；
3) 同槽 4 条（首挤）→ 第 4 条 x_offset=8、crowding=true、hint 含 +8、count=1；
   同槽 5 条 → crowding_count=2（+8/-8）；
4) 同槽 8 条 → 前 7 路由、第 8 条 no_route（rc=1、status=no_route），字段仍在；
5) --apply 幂等：撞槽件两次 apply 后字节一致、rc=0（crowding 不阻断）；
6) 无声明件 → routable=0、crowding_count=0、字段存在。
"""
import atexit
import hashlib
import io
import json
import os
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
<title>TODO link 自测 · #23 拥挤提示</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{background:#FAF8F2}
body{width:2400px;height:1700px;position:relative;overflow:hidden;
  font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:#191814;
  padding:80px 120px;display:flex;flex-direction:column}
.sec{font-size:38px;font-weight:600;margin:0 0 40px}
.phase{display:flex;margin:0 0 14px;padding-left:210px}
.phase .ph{flex:1;text-align:center;font-size:26px;color:#6B675B}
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
.swim-link[data-kind="handoff"] path{stroke:#8a8274}
</style>
</head>
<body>
<div class="sec"><span class="no">一</span>拥挤提示自测</div>
<div class="phase">
  <div class="ph">1收集</div>
  <div class="ph">2整理</div>
  <div class="ph">3复核</div>
  <div class="ph">4交付</div>
</div>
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
    <defs>
      <marker id="linkMarker" viewBox="0 0 12 12" refX="10" refY="6"
              markerWidth="10" markerHeight="10" orient="auto-start-reverse">
        <path d="M1 1L11 6L1 11" fill="none" stroke="#191814" stroke-width="2"/>
      </marker>
    </defs>
    <g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff"></g>
    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>
  </svg>
</div>
</body>
</html>
"""

DECL_OLD = ('    <g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff"></g>\n'
            '    <g class="swim-link" data-from="a4" data-to="a2" data-kind="back"></g>')

TMP = tempfile.mkdtemp(prefix="ybpf-link-crowd-")
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
FAILS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + ("｜" + str(detail)[:220] if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)


def _fixture(n):
    lines = "".join(
        '    <g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff"></g>\n'
        for _ in range(n))
    return FIXTURE.replace(DECL_OLD, lines.rstrip("\n"), 1)


def _run(html, apply=False):
    if apply:
        p = subprocess.run([sys.executable, "-B", PY, "link", html, "--apply"],
                           cwd=ROOT, capture_output=True)
    else:
        p = subprocess.run([sys.executable, "-B", PY, "link", html],
                           cwd=ROOT, capture_output=True)
    return (p.returncode, p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace"))


def _parse(out):
    try:
        return json.loads(out)
    except Exception:
        return {}


def main():
    # 1) 正常件：单条
    p1 = os.path.join(TMP, "c1.html")
    io.open(p1, "w", encoding="utf-8", newline="\n").write(_fixture(1))
    rc1, out1, err1 = _run(p1)
    o1 = _parse(out1)
    links1 = o1.get("links") or []
    check("1 正常件 rc=0", rc1 == 0, rc1)
    check("1 crowding_count=0", o1.get("crowding_count") == 0, o1.get("crowding_count"))
    check("1 无 crowding 字段", all("crowding" not in x for x in links1), links1)
    check("1 stderr 无 [warn]", "[warn]" not in err1, err1[:120])

    # 2) 同槽 3 条
    p2 = os.path.join(TMP, "c2.html")
    io.open(p2, "w", encoding="utf-8", newline="\n").write(_fixture(3))
    rc2, out2, err2 = _run(p2)
    o2 = _parse(out2)
    l2 = o2.get("links") or []
    third = l2[2] if len(l2) >= 3 else {}
    check("2 同槽 3 条 rc=0（边界，未挤）", rc2 == 0, rc2)
    check("2 第 3 条 x_offset=-4（§2：第 3 条仍 ±4）", third.get("x_offset") == -4,
          [x.get("x_offset") for x in l2])
    check("2 3 条尚未 crowding", all("crowding" not in x for x in l2), l2)
    check("2 crowding_count=0", o2.get("crowding_count") == 0, o2.get("crowding_count"))
    check("2 stderr 无 [warn]", "[warn]" not in err2, err2[:160])

    # 3) 同槽 4 条（首挤）＋ 5 条（双挤）
    p3 = os.path.join(TMP, "c3.html")
    io.open(p3, "w", encoding="utf-8", newline="\n").write(_fixture(4))
    rc3, out3, err3 = _run(p3)
    o3 = _parse(out3)
    l3 = o3.get("links") or []
    fourth = l3[3] if len(l3) >= 4 else {}
    check("3 同槽 4 条 rc=0", rc3 == 0, rc3)
    check("3 第 4 条 x_offset=8", fourth.get("x_offset") == 8,
          [x.get("x_offset") for x in l3])
    check("3 第 4 条 crowding=true 且 hint 含 +8",
          fourth.get("crowding") is True and "+8" in (fourth.get("crowding_hint") or ""),
          fourth.get("crowding_hint"))
    check("3 crowding_count=1", o3.get("crowding_count") == 1, o3.get("crowding_count"))
    check("3 stderr 一行 [warn]", err3.count("[warn]") == 1, err3[:160])
    p3b = os.path.join(TMP, "c3b.html")
    io.open(p3b, "w", encoding="utf-8", newline="\n").write(_fixture(5))
    rc3b, out3b, _err3b = _run(p3b)
    o3b = _parse(out3b)
    xs = sorted(x.get("x_offset") for x in (o3b.get("links") or []))
    check("3 同槽 5 条 crowding_count=2（+8／−8）",
          rc3b == 0 and o3b.get("crowding_count") == 2 and 8 in xs and -8 in xs, xs)

    # 4) 同槽 8 条
    p4 = os.path.join(TMP, "c4.html")
    io.open(p4, "w", encoding="utf-8", newline="\n").write(_fixture(8))
    rc4, out4, err4 = _run(p4)
    o4 = _parse(out4)
    check("4 同槽 8 条 rc=1", rc4 == 1, rc4)
    check("4 status=no_route", o4.get("status") == "no_route", o4.get("status"))
    check("4 前 7 路由／第 8 无路",
          o4.get("routable") == 7 and o4.get("blocked") == 1,
          (o4.get("routable"), o4.get("blocked")))
    check("4 no_route 分支字段齐全",
          isinstance(o4.get("crowding"), list)
          and isinstance(o4.get("crowding_count"), int), list(o4))
    check("4 no_route 不混 [warn]", "[warn]" not in err4, err4[:120])

    # 5) --apply 幂等（撞槽件 4 条，可路由）
    p5 = os.path.join(TMP, "c5.html")
    io.open(p5, "w", encoding="utf-8", newline="\n").write(_fixture(4))
    rc5a, out5a, err5a = _run(p5, apply=True)
    sha_b = hashlib.sha256(io.open(p5, "rb").read()).hexdigest()
    rc5b, out5b, _err5b = _run(p5, apply=True)
    sha_c = hashlib.sha256(io.open(p5, "rb").read()).hexdigest()
    o5 = _parse(out5a)
    check("5 --apply rc=0（不阻断）", rc5a == 0 and rc5b == 0, (rc5a, rc5b))
    check("5 两次 apply 后字节一致（幂等）", sha_b == sha_c, (sha_b[:12], sha_c[:12]))
    check("5 撞槽件仍有 crowding", o5.get("crowding_count") == 1,
          o5.get("crowding_count"))
    check("5 apply 成功 stderr 有 [warn]", "[warn]" in err5a, err5a[:120])

    # 6) 无声明件
    p6 = os.path.join(TMP, "c6.html")
    body = FIXTURE.replace(DECL_OLD, "", 1)
    io.open(p6, "w", encoding="utf-8", newline="\n").write(body)
    rc6, out6, _err6 = _run(p6)
    o6 = _parse(out6)
    check("6 无声明件 rc=0", rc6 == 0, rc6)
    check("6 routable=0、crowding_count=0",
          o6.get("routable") == 0 and o6.get("crowding_count") == 0,
          (o6.get("routable"), o6.get("crowding_count")))
    check("6 字段存在",
          isinstance(o6.get("crowding"), list)
          and isinstance(o6.get("crowding_count"), int), list(o6))

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（#23 拥挤提示 6 用例）")
    return 0


if __name__ == "__main__":
    sys.exit(main())