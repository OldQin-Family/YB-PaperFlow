# -*- coding: utf-8 -*-
"""0.9.2 刀3：same-col 补线片段专项回归。

独立脚本（不并入 run.py 的 10/10）；报告夹具内嵌，不新增包内数据件。
覆盖工单 F5 八组：
1) 正例：2 候选 → 片段 2 条、头注释计数对、from/to 逐字同、kind=parallel、无 sig/path；
2) 过滤：`--col` 1 起语义；`--col 0`／abc → COL_INVALID；
3) `--kind handoff`：只出同列向下，向上跳过并计数；
4) 空面：候选 0 → rc0 只有头注释；`--json` 数值对；
5) 报告坏面：读不到／非 JSON／`same_col` 非 list → 三码，均不写件；
6) 写盘：包内拒写／目录不存在／输出指报告；`--out` 两次字节相等（幂等）；
7) 闭环：泳道模板＋声明 → link 报告 → same-col 片段 → 粘进 `<svg class="swim-links">`
   → link --apply rc0（path/sig 写入）→ render→gate 绿（长跑一次，Edge）；
8) 零变化：同一 fig.html 不带 same-col 跑两次 link，报告逐键同（只读报告、不碰布线）。
用法：py -B regression/same_col_checks.py
"""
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
G = os.path.join(ROOT, "paperflow.py")
TPL4 = os.path.join(ROOT, "templates", "swimlane4-cn.html")

MARKER = ('  <defs>\n'
          '    <marker id="linkMarker" viewBox="0 0 12 12" refX="10" refY="6"\n'
          '            markerWidth="10" markerHeight="10" orient="auto-start-reverse">\n'
          '      <path d="M1 1L11 6L1 11" fill="none" stroke="#191814" '
          'stroke-width="2"/>\n'
          '    </marker>\n'
          '  </defs>\n')


def _tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    return d


def run(args, cwd=None):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", G] + args,
                       cwd=cwd or ROOT, capture_output=True, env=env, timeout=240)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    return p.returncode, out, err


def rd(p):
    return io.open(p, "rb").read()


def main():
    tmp = _tmp("paperflow_samecol_")
    try:
        return _main(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _main(tmp):
    ok = total = 0
    fails = []

    def case(name, fn):
        nonlocal ok, total
        total += 1
        try:
            fn()
        except AssertionError as e:
            fails.append("%s｜%s" % (name, e))
            print("FAIL %s｜%s" % (name, e))
        else:
            ok += 1
            print("PASS %s" % name)

    def write_report(name, obj):
        p = os.path.join(tmp, name)
        io.open(p, "w", encoding="utf-8", newline="").write(
            json.dumps(obj, ensure_ascii=False, indent=2))
        return p

    def c1_positive():
        rp = write_report("r1.json", {"ok": True, "same_col": [
            {"from": "n-idea", "to": "n-draft", "col": 0, "lane_from": 0,
             "lane_to": 1, "lane_from_name": "需求方", "lane_to_name": "统筹",
             "suggest_kind": "parallel"},
            {"from": "n-draft", "to": "n-review", "col": 0, "lane_from": 1,
             "lane_to": 2, "lane_from_name": "统筹", "lane_to_name": "复核",
             "suggest_kind": "parallel"},
        ], "same_col_count": 2})
        rc, out, err = run(["same-col", rp], cwd=tmp)
        want = ("<!-- same-col 0.9.2：link 报告 r1.json；候选 2 条（跳过 0）；"
                "--col 全部；--kind parallel；粘进现有 <svg class=\"swim-links\"> "
                "内后跑 link --apply 布线，再 gate -->\n"
                '<g class="swim-link" data-from="n-idea" data-to="n-draft" '
                'data-kind="parallel"></g>\n'
                '<g class="swim-link" data-from="n-draft" data-to="n-review" '
                'data-kind="parallel"></g>\n')
        assert rc == 0 and out.replace("\r\n", "\n") == want, repr(out[:200])
        assert "data-link-sig" not in out and "<path" not in out

    def c2_col_filter():
        rp = write_report("r2.json", {"same_col": [
            {"from": "a", "to": "b", "col": 0, "lane_from": 0, "lane_to": 1},
            {"from": "c", "to": "d", "col": 1, "lane_from": 0, "lane_to": 1},
            {"from": "e", "to": "f", "col": 1, "lane_from": 1, "lane_to": 2},
            {"from": "g", "to": "h", "col": 2, "lane_from": 0, "lane_to": 1},
        ]})
        rc, out, err = run(["same-col", rp, "--col=2"], cwd=tmp)
        assert rc == 0 and out.count("<g class=") == 2, repr(out[:200])
        assert 'data-from="c"' in out and 'data-from="e"' in out
        assert 'data-from="a"' not in out and 'data-from="g"' not in out
        assert "--col 2" in out
        for bad in ("0", "abc", "-1"):
            rc, out, err = run(["same-col", rp, "--col=" + bad], cwd=tmp)
            assert rc == 2 and "E_SAME_COL_COL_INVALID" in err, (bad, err[-120:])

    def c3_handoff():
        rp = write_report("r3.json", {"same_col": [
            {"from": "a", "to": "b", "col": 0, "lane_from": 0, "lane_to": 1},
            {"from": "c", "to": "d", "col": 1, "lane_from": 2, "lane_to": 1},
            {"from": "e", "to": "f", "col": 2, "lane_from": 1, "lane_to": 1},
        ]})
        rc, out, err = run(["same-col", rp, "--kind=handoff"], cwd=tmp)
        assert rc == 0 and out.count("<g class=") == 1, repr(out[:200])
        assert 'data-from="a" data-to="b"' in out and 'data-from="c"' not in out
        assert "跳过 2" in out and "--kind handoff" in out
        rc, out, err = run(["same-col", rp, "--kind=back"], cwd=tmp)
        assert rc == 2 and "E_SAME_COL_KIND_INVALID" in err

    def c4_empty():
        rp = write_report("r4.json", {"same_col": [], "same_col_count": 0})
        rc, out, err = run(["same-col", rp, "--json"], cwd=tmp)
        j = json.loads(out)
        assert rc == 0 and j.get("candidates") == 0 and j.get("skipped") == 0
        assert j.get("fragment", "").count("<g class=") == 0
        assert "候选 0 条" in j.get("fragment", "")

    def c5_bad_report():
        miss = os.path.join(tmp, "nope.json")
        rc, out, err = run(["same-col", miss], cwd=tmp)
        assert rc == 2 and "E_SAME_COL_REPORT_UNREADABLE" in err, err[-120:]
        bad = os.path.join(tmp, "bad.json")
        io.open(bad, "w", encoding="utf-8").write("not json")
        rc, out, err = run(["same-col", bad], cwd=tmp)
        assert rc == 2 and "E_SAME_COL_REPORT_INVALID" in err
        io.open(bad, "w", encoding="utf-8").write('{"same_col": {}}')
        rc, out, err = run(["same-col", bad], cwd=tmp)
        assert rc == 2 and "E_SAME_COL_REPORT_INVALID" in err
        assert not os.path.exists(os.path.join(tmp, "bad_out.html"))

    def c6_write_faces():
        rp = write_report("r6.json", {"same_col": [
            {"from": "a", "to": "b", "col": 0, "lane_from": 0, "lane_to": 1}]})
        fo = os.path.join(tmp, "frag.html")
        rc, out, err = run(["same-col", rp, "--out=" + fo], cwd=tmp)
        j = json.loads(out)
        assert rc == 0 and os.path.isfile(fo) and j.get("candidates") == 1, repr(j)
        b1 = rd(fo)
        rc, out, err = run(["same-col", rp, "--out=" + fo], cwd=tmp)
        assert rc == 0 and rd(fo) == b1, "两次字节不同"
        inside = os.path.join(ROOT, "regression", "_k3_tmp_frag.html")
        rc, out, err = run(["same-col", rp, "--out=" + inside], cwd=tmp)
        assert rc == 2 and "E_SAME_COL_WRITE" in err and not os.path.exists(inside)
        rc, out, err = run(["same-col", rp,
                            "--out=" + os.path.join(tmp, "no", "x.html")], cwd=tmp)
        assert rc == 2 and "E_SAME_COL_WRITE" in err and "目录不存在" in err
        rc, out, err = run(["same-col", rp, "--out=" + rp], cwd=tmp)
        assert rc == 2 and "E_SAME_COL_WRITE" in err

    def _make_loop_fig(d, name):
        fig = os.path.join(d, name)
        t = rd(TPL4).decode("utf-8")
        decl = ('<svg class="swim-links" aria-hidden="true">\n' + MARKER +
                '  <g class="swim-link" data-from="node-1" data-to="node-3" '
                'data-kind="handoff"></g>\n'
                '</svg>')
        old = '\n</div>\n\n<div class="motto">'
        assert t.count(old) == 1
        t = t.replace(old, "\n" + decl + "\n</div>\n\n<div class=\"motto\">", 1)
        io.open(fig, "wb").write(t.encode("utf-8"))
        return fig

    def c7_closed_loop():
        d = os.path.join(tmp, "loop")
        os.makedirs(d)
        fig = _make_loop_fig(d, "fig.html")
        r1 = os.path.join(d, "r1.json")
        rc, out, err = run(["link", fig, "--report=" + r1], cwd=d)
        assert rc == 0, err[-300:]
        j1 = json.loads(rd(r1).decode("utf-8"))
        n_cand = len(j1.get("same_col") or [])
        assert n_cand > 0, repr(j1.get("same_col"))
        frag = os.path.join(d, "frag.html")
        rc, out, err = run(["same-col", r1, "--out=" + frag], cwd=d)
        assert rc == 0, err[-200:]
        ftxt = rd(frag).decode("utf-8")
        assert ftxt.count("<g class=") == n_cand, (ftxt.count("<g class="), n_cand)
        t = rd(fig).decode("utf-8")
        assert t.count("</svg>") == 1
        io.open(fig, "wb").write(
            t.replace("</svg>", ftxt + "</svg>", 1).encode("utf-8"))
        r2 = os.path.join(d, "r2.json")
        rc, out, err = run(["link", fig, "--apply", "--report=" + r2], cwd=d)
        assert rc == 0, err[-300:]
        j2 = json.loads(rd(r2).decode("utf-8"))
        assert j2.get("applied") is True and not (j2.get("no_route") or []), repr(j2)[:200]
        sig_n = rd(fig).decode("utf-8").count("data-link-sig")
        assert sig_n == len(j2.get("links") or []), (sig_n, len(j2.get("links") or []))
        png = os.path.join(d, "fig.png")
        pair = os.path.join(d, "fig.png.pair.json")
        rc, out, err = run(["render", fig, png, "--canvas=2400x1700",
                            "--template=swimlane4-cn", "--pair=" + pair], cwd=d)
        assert rc == 0, err[-300:]
        rc, out, err = run(["gate", png, fig, "--lang=cn", "--canvas=2400x1700",
                            "--slack-max=500", "--pair=" + pair], cwd=d)
        j = json.loads(out)
        assert rc == 0 and j.get("ok") is True and j.get("fails") == [], out[-400:]

    def c8_zero_change():
        d = os.path.join(tmp, "zc")
        os.makedirs(d)
        fig = _make_loop_fig(d, "fig.html")
        a = os.path.join(d, "a.json")
        b = os.path.join(d, "b.json")
        rc, out, err = run(["link", fig, "--report=" + a], cwd=d)
        assert rc == 0, err[-300:]
        rc, out, err = run(["same-col", a, "--out=" + os.path.join(d, "f.html")], cwd=d)
        assert rc == 0, err[-200:]
        rc, out, err = run(["link", fig, "--report=" + b], cwd=d)
        assert rc == 0, err[-300:]
        ja = json.loads(rd(a).decode("utf-8"))
        jb = json.loads(rd(b).decode("utf-8"))
        assert ja == jb, "link 报告逐键不同"
        assert ja.get("same_col") == jb.get("same_col")

    case("1 正例（2 候选／无 sig/path）", c1_positive)
    case("2 --col 1 起过滤＋非法值", c2_col_filter)
    case("3 --kind handoff 只出向下＋跳过计数", c3_handoff)
    case("4 空面（rc0 仅头注释）", c4_empty)
    case("5 报告坏面（三码不写件）", c5_bad_report)
    case("6 写盘面（包内／目录／指报告／幂等）", c6_write_faces)
    case("7 闭环（link→same-col→apply→gate 绿）", c7_closed_loop)
    case("8 零变化（link 报告逐键同）", c8_zero_change)

    print("=" * 60)
    print("用例 %d：PASS %d／FAIL %d" % (total, ok, len(fails)))
    print("RESULT %s" % ("PASS" if not fails else "FAIL"))
    for f in fails:
        print("  " + f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())