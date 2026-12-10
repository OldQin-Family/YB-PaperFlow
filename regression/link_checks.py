# -*- coding: utf-8 -*-
"""160/§二.3：link 报告事务回归——report 预检前置＋HTML/report 一笔事务＋失败回滚。

独立脚本，不并入 run.py 的 8/9。夹具内嵌（不新增包内数据件），读写全部在包外临时目录。
覆盖：
1) 三类 report 预检负件（父目录不存在／目标是个目录／目标只读）→ rc=2 且 HTML sha 不变；
2) report 提交失败（目标被独占打开）→ rc=2 且 HTML 回滚为提交前原字节；
3) 正件：--apply＋正常 report → rc=0、status=ok、routable/blocked 摘要一致、报告可解析；
   连跑两次幂等；无 report 的 --apply 与默认不写行为不变。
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
<title>TODO link 自测 · 事务回归</title>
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
<div class="sec"><span class="no">一</span>事务回归自测</div>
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

FAILS = []

# 217 刀三：故障注入子进程代码——第二次 _read_bytes（HTML 提交后回读）抛 OSError，
# 让 link_main 走事务失败分支；__ROOT__ 由主进程替换成包目录 repr。
_PATCH_CODE = r'''
import sys
sys.path.insert(0, __ROOT__)
import paperflow as pf
_orig = pf._read_bytes
_n = [0]
def _patched(path):
    _n[0] += 1
    if _n[0] == 2:
        raise OSError("injected readback failure")
    return _orig(path)
pf._read_bytes = _patched
rc = pf.link_main(sys.argv[1], apply=True, report=sys.argv[2])
raise SystemExit(rc)
'''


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


def main():
    home = tempfile.mkdtemp(prefix="ybpf-link-checks-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    decl = os.path.join(home, "decl.html")
    _write(decl, FIXTURE)
    before = _sha(decl)

    # 1) report 父目录不存在 → rc=2，HTML 未动（预检前置，不启 Edge）
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", decl, "--apply", "--report",
         os.path.join(home, "nodir", "r.json")], capture_output=True)
    rc = proc.returncode
    err = proc.stderr.decode("utf-8", "replace")
    check("1 report 父目录不存在 → rc=2", rc == 2 and "父目录不存在" in err,
          err[:160])
    check("1 HTML 未动", _sha(decl) == before)

    # 2) report 目标是个目录 → rc=2，HTML 未动
    os.makedirs(os.path.join(home, "isdir"), exist_ok=True)
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", decl, "--apply", "--report",
         os.path.join(home, "isdir")], capture_output=True)
    rc = proc.returncode
    err = proc.stderr.decode("utf-8", "replace")
    check("2 report 目标是个目录 → rc=2", rc == 2 and "是个目录" in err, err[:160])
    check("2 HTML 未动", _sha(decl) == before)

    # 3) report 目标只读 → rc=2，HTML 未动
    ro = os.path.join(home, "ro.json")
    _write(ro, "x")
    os.chmod(ro, 0o444)
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", decl, "--apply", "--report", ro],
        capture_output=True)
    rc = proc.returncode
    err = proc.stderr.decode("utf-8", "replace")
    check("3 report 目标只读 → rc=2", rc == 2 and "只读" in err, err[:160])
    check("3 HTML 未动", _sha(decl) == before)
    os.chmod(ro, 0o666)

    # 4) report 提交失败（目标被独占打开）→ rc=2 且 HTML 回滚为提交前原字节
    target = os.path.join(home, "rb.json")
    _write(target, "x")
    work = os.path.join(home, "rb_case.html")
    _write(work, FIXTURE)
    before2 = _sha(work)
    fh = io.open(target, "r+", encoding="utf-8")
    try:
        proc = subprocess.run(
            [sys.executable, "-B", PY, "link", work, "--apply", "--report",
             target], capture_output=True)
        rc = proc.returncode
        err = proc.stderr.decode("utf-8", "replace")
        check("4 report 提交失败 → rc=2", rc == 2 and "事务失败" in err
              and "回滚" in err, err[:200])
        check("4 HTML 回滚为原字节", _sha(work) == before2)
    finally:
        fh.close()

    # 5) 正件：--apply＋正常 report → rc=0；幂等；无 report；默认不写
    ok_html = os.path.join(home, "ok.html")
    _write(ok_html, FIXTURE)
    ok_rep = os.path.join(home, "ok.json")
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", ok_html, "--apply", "--report",
         ok_rep], capture_output=True)
    rc = proc.returncode
    err = proc.stderr.decode("utf-8", "replace")
    rep = json.loads(io.open(ok_rep, encoding="utf-8").read())
    check("5 正件 --apply＋report → rc=0", rc == 0 and rep.get("status") == "ok"
          and rep.get("applied") is True, err[:160])
    check("5 routable/blocked 摘要一致",
          rep.get("routable") == sum(1 for l in rep["links"] if l.get("routed"))
          and rep.get("blocked") == len(rep["no_route"]))
    check("5 HTML sha == 报告 after_sha256", _sha(ok_html) == rep["after_sha256"])
    # #15：同列跨道候选扫描（advisory）
    check("5 same_col 候选=4（同列相邻有节点对）",
          rep.get("same_col_count") == 4, rep.get("same_col"))
    check("5 same_col 形状完整", all(
        {"from", "to", "col", "lane_from", "lane_to"} <= set(x)
        and x["lane_to"] > x["lane_from"]
        for x in (rep.get("same_col") or [])))
    check("5b same_col 带道名且与 .who 文本一致", all(
        x.get("lane_from_name") == "执行" and x.get("lane_to_name") == "统筹"
        for x in (rep.get("same_col") or [])))
    sha1 = _sha(ok_html)
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", ok_html, "--apply", "--report",
         ok_rep], capture_output=True)
    rc = proc.returncode
    rep2 = json.loads(io.open(ok_rep, encoding="utf-8").read())
    check("5 幂等：连跑两次 sha 相等", rc == 0 and _sha(ok_html) == sha1
          and rep2.get("after_sha256") == sha1)
    nr = os.path.join(home, "nr.html")
    _write(nr, FIXTURE)
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", nr, "--apply"], capture_output=True)
    rc = proc.returncode
    err = proc.stderr.decode("utf-8", "replace")
    check("5 无 report 的 --apply → rc=0", rc == 0
          and b"data-link-sig" in io.open(nr, "rb").read(), err[:160])
    b3 = _sha(ok_html)
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", ok_html], capture_output=True)
    rc = proc.returncode
    check("5 默认不写 → rc=0 且 HTML 未动", rc == 0 and _sha(ok_html) == b3)

    # 6) #15：已声明覆盖排除——加同列 parallel 后候选 4→3
    vhtml = os.path.join(home, "variant.html")
    _write(vhtml, FIXTURE.replace(
        'data-from="a2" data-to="b3" data-kind="handoff"></g>',
        'data-from="a2" data-to="b3" data-kind="handoff"></g>\n'
        '    <g class="swim-link" data-from="a1" data-to="b1" data-kind="parallel"></g>'))
    vrep = os.path.join(home, "variant.json")
    proc = subprocess.run(
        [sys.executable, "-B", PY, "link", vhtml, "--apply", "--report", vrep],
        capture_output=True)
    rc = proc.returncode
    v = json.loads(io.open(vrep, encoding="utf-8").read())
    check("6 加同列 parallel → rc=0 且 routed",
          rc == 0 and v.get("routable") == 3,
          proc.stderr.decode("utf-8", "replace")[:160])
    check("6 已声明对被排除：same_col 4→3",
          v.get("same_col_count") == 3, v.get("same_col"))
    check("6 same_col 不含已声明对 a1→b1", all(
        not (x["from"] == "a1" and x["to"] == "b1")
        for x in (v.get("same_col") or [])))
    check("6b 排除已声明对后候选仍带道名", all(
        x.get("lane_from_name") and x.get("lane_to_name")
        for x in (v.get("same_col") or [])))

    # 8) 3A O-2：同列跨道 handoff（向下单箭头／向上仍红／parallel 双箭头／kind_hint）
    def _sc_variant(tag, decl):
        p = os.path.join(home, tag + ".html")
        _write(p, FIXTURE.replace(
            '<g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff"></g>',
            decl, 1))
        rp = os.path.join(home, tag + ".json")
        pr = subprocess.run([sys.executable, "-B", PY, "link", p, "--apply",
                             "--report", rp], capture_output=True)
        obj = json.loads(io.open(rp, encoding="utf-8").read())
        return p, obj, pr

    def _sc_entry(obj, frm, to):
        return next((l for l in (obj.get("links") or [])
                     if l.get("from") == frm and l.get("to") == to), {})

    def _sc_block(html_path, frm, to):
        txt = io.open(html_path, encoding="utf-8").read()
        key = '<g class="swim-link" data-from="%s" data-to="%s"' % (frm, to)
        i = txt.find(key)
        if i < 0:
            return ""
        j = txt.find(">", txt.find("<path", i))
        return txt[i:j + 1] if j > i else ""

    down_html, down_obj, down_proc = _sc_variant(
        "sc_down", '<g class="swim-link" data-from="a2" data-to="b2" data-kind="handoff"></g>')
    d_ent = _sc_entry(down_obj, "a2", "b2")
    d_blk = _sc_block(down_html, "a2", "b2")
    sha_d1 = _sha(down_html)
    subprocess.run([sys.executable, "-B", PY, "link", down_html, "--apply"],
                   capture_output=True)
    check("8 同列向下 handoff → rc=0／routable=2／routed，单箭头且幂等",
          down_proc.returncode == 0 and down_obj.get("routable") == 2
          and d_ent.get("routed") is True
          and not any("kind 语义待核" in n for n in (down_obj.get("notes") or []))
          and "marker-end=" in d_blk and "marker-start=" not in d_blk
          and _sha(down_html) == sha_d1,
          json.dumps(down_obj.get("notes"), ensure_ascii=False)[:160])

    up_html, up_obj, up_proc = _sc_variant(
        "sc_up", '<g class="swim-link" data-from="b2" data-to="a2" data-kind="handoff"></g>')
    u_ent = _sc_entry(up_obj, "b2", "a2")
    check("8 同列向上 handoff → link rc=0（只记 notes）且 notes 含 同列向上",
          up_proc.returncode == 0 and u_ent.get("routed") is True
          and any("同列向上" in n for n in (up_obj.get("notes") or [])),
          json.dumps(up_obj.get("notes"), ensure_ascii=False)[:200])

    par_html, par_obj, par_proc = _sc_variant(
        "sc_par", '<g class="swim-link" data-from="a2" data-to="b2" data-kind="parallel"></g>')
    p_ent = _sc_entry(par_obj, "a2", "b2")
    p_blk = _sc_block(par_html, "a2", "b2")
    check("8 同列 parallel → rc=0／双箭头／notes 空",
          par_proc.returncode == 0 and p_ent.get("routed") is True
          and "marker-start=" in p_blk and "marker-end=" in p_blk
          and not (par_obj.get("notes") or []))

    cross_html, cross_obj, cross_proc = _sc_variant(
        "sc_cross", '<g class="swim-link" data-from="a2" data-to="b3" data-kind="handoff"></g>')
    check("8 跨列 handoff 回归 → rc=0／notes 空",
          cross_proc.returncode == 0 and not (cross_obj.get("notes") or []))

    cands = down_obj.get("same_col") or []
    check("8 kind_hint：向下/parallel 条目有，候选带 suggest_kind=parallel",
          bool(d_ent.get("kind_hint")) and bool(p_ent.get("kind_hint"))
          and bool(cands) and all(c.get("suggest_kind") == "parallel"
                                  and c.get("kind_hint") for c in cands)
          and down_proc.returncode == 0,
          json.dumps(cands[:1], ensure_ascii=False)[:200])

    red_html, red_obj, red_proc = _sc_variant(
        "sc_red", '<g class="swim-link" data-from="a1" data-to="a2" data-kind="handoff"></g>')
    check("8 同 lane 既有回归 → notes 仍含 E_LINK_KIND_REDUNDANT（先 REDUNDANT）",
          red_proc.returncode == 0
          and any("E_LINK_KIND_REDUNDANT" in n for n in (red_obj.get("notes") or [])),
          json.dumps(red_obj.get("notes"), ensure_ascii=False)[:200])

    # 217 刀三（P1-01）：双文件事务 report 回滚——在独立子进程里把
    # paperflow._read_bytes 的第二次调用（HTML 提交后回读）打成 OSError，
    # 断言 HTML 回滚＋report 按旧态恢复/删除＋无临时件残留。
    patch_code = _PATCH_CODE.replace("__ROOT__", repr(ROOT))

    def _run_injected(tag, rep_path, old_bytes):
        html_p = os.path.join(home, tag + ".html")
        _write(html_p, FIXTURE)
        before_h = _sha(html_p)
        if old_bytes is not None:
            io.open(rep_path, "wb").write(old_bytes)
        proc = subprocess.run([sys.executable, "-B", "-c", patch_code,
                               html_p, rep_path], capture_output=True)
        rc = proc.returncode
        err = proc.stderr.decode("utf-8", "replace")
        leftovers = [f for f in os.listdir(home)
                     if f.startswith(".paperflow-")]
        return rc, err, html_p, before_h, leftovers

    # 6) 旧 report 存在：失败后必须恢复旧字节
    rep6 = os.path.join(home, "rb6.json")
    old6 = b'{"old": true}\n'
    rc6, err6, html6, before6, left6 = _run_injected("rb6", rep6, old6)
    check("6 旧 report 存在 → rc=2 且报事务失败", rc6 == 2
          and "事务失败" in err6 and "injected readback failure" in err6, err6[:220])
    check("6 HTML 回滚为提交前原字节", _sha(html6) == before6)
    check("6 report 恢复为提交前旧字节",
          io.open(rep6, "rb").read() == old6, io.open(rep6, "rb").read()[:80])
    check("6 无临时件残留", not left6, left6)

    # 7) 旧 report 不存在：失败后 report 目标不得存在
    rep7 = os.path.join(home, "rb7.json")
    rc7, err7, html7, before7, left7 = _run_injected("rb7", rep7, None)
    check("7 旧 report 不存在 → rc=2 且报事务失败", rc7 == 2
          and "事务失败" in err7 and "injected readback failure" in err7, err7[:220])
    check("7 HTML 回滚为提交前原字节", _sha(html7) == before7)
    check("7 report 目标不存在", not os.path.exists(rep7), rep7)
    check("7 无临时件残留", not left7, left7)

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（report 预检三负件＋回滚＋正件幂等全过）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
