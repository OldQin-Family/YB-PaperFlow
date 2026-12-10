# -*- coding: utf-8 -*-
"""0.9.2 刀1：material-plan --lines 行号取材专项回归。

独立脚本（不并入 run.py 的 10/10）；素材内嵌在脚本里，不新增包内数据件。
覆盖工单 F3 八组：
1) 零变化对拍：不给 --lines，新包 vs 0.9.1_dev 旧包的 plan／摘录逐字节相同；
2) 单区间 2-4：content 只在区间内、区间外 action/out_of_lines、摘录逐字节；
3) 多点 1,5-6 与 5-6,1 同；单行 3、2-2；
4) 错误面：abc／5-3／0-2／99／空值／与 segments 同用，rc=2 且不落件；
5) needs_review：区间内 --approve 须 --reviewed；区间外 false 且不进摘录；
6) 沿用：spec 同尊重手改；spec 不同不沿用、按本次现算；
7) gate 链：success_main 复制件＋--lines 2-4 → gate 绿，quote_map 与不给同值；
8) 读取：旧计划无 lines_spec 正常；lines_spec 非字符串 → detail=lines_spec_structure。
用法：py -B regression/material_lines_checks.py
"""
import atexit
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
G = os.path.join(ROOT, "paperflow.py")
OLD_G = os.path.join(os.path.dirname(ROOT), "0.9.1_dev", "paperflow.py")
EX = os.path.join(ROOT, "examples", "success_main")

FIX = """# 发版流程（用户素材）

先冻结需求：这一版要做的功能列清楚。
跑检查：图上要标出先后顺序。
改文档：把改动写进说明文档。
打版本号：版本号只进文件名。
交付归档：成品放进归档目录。

红笔圈出最后一步。
页脚写一句总结。
"""
FIX_LINES = FIX.splitlines(keepends=True)


def _tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def run(args, g=None):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", g or G] + args,
                       cwd=ROOT, capture_output=True, env=env)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    obj = None
    for text in (out, err):
        try:
            obj = json.loads(text)
            break
        except Exception:
            pass
    return p.returncode, obj, out + err


def rd(p):
    return io.open(p, "rb").read()


def s8(b):
    return hashlib.sha256(b).hexdigest()[:8]


def _load_pf():
    spec = importlib.util.spec_from_file_location("paperflow_092_lines", G)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    tmp = _tmp("paperflow_lines_")
    src = os.path.join(tmp, "素材.md")
    io.open(src, "w", encoding="utf-8", newline="").write(FIX)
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

    def plan_obj(p):
        return json.loads(rd(p).decode("utf-8"))

    def c1_zero_change():
        if not os.path.isfile(OLD_G):
            print("  （同級 0.9.1_dev 旧包不在，零变化对拍跳过）")
            return
        od = os.path.join(tmp, "zc", "old")
        nd = os.path.join(tmp, "zc", "new")
        os.makedirs(od)
        os.makedirs(nd)
        op, np_ = os.path.join(od, "plan.json"), os.path.join(nd, "plan.json")
        oe, ne = os.path.join(od, "摘录.md"), os.path.join(nd, "摘录.md")
        rc, _o, raw = run(["material-plan", src, "--out=" + op, "--approve",
                           "--excerpt=" + oe, "--reviewed"], g=OLD_G)
        assert rc == 0, raw[-300:]
        rc, _o, raw = run(["material-plan", src, "--out=" + np_, "--approve",
                           "--excerpt=" + ne, "--reviewed"])
        assert rc == 0, raw[-300:]
        assert rd(op) == rd(np_), "plan %s vs %s" % (s8(rd(op)), s8(rd(np_)))
        assert rd(oe) == rd(ne), "摘录 %s vs %s" % (s8(rd(oe)), s8(rd(ne)))
        assert "lines_spec" not in plan_obj(np_), "零 spec 不应写 lines_spec"

    def c2_single_range():
        p = os.path.join(tmp, "p24.json")
        e = os.path.join(tmp, "e24.md")
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--lines=2-4",
                           "--approve", "--excerpt=" + e, "--reviewed"])
        assert rc == 0, raw[-300:]
        d = plan_obj(p)
        assert d.get("lines_spec") == "2-4", repr(d.get("lines_spec"))
        assert set(d["content_lines"]) <= {2, 3, 4}, repr(d["content_lines"])
        for l in d["lines"]:
            if l["no"] in (2, 3, 4):
                continue
            assert l["role"] == "action", "line %d role=%s" % (l["no"], l["role"])
            assert l["reason"] == "out_of_lines:2-4", repr(l["reason"])
            assert l["needs_review"] is False and l["review_reason"] == ""
        want = "".join(FIX_LINES[n - 1] for n in sorted(set(d["content_lines"])
                                                         & {2, 3, 4}))
        assert rd(e) == want.encode("utf-8"), "%s vs %s" % (
            s8(rd(e)), s8(want.encode("utf-8")))

    def c3_multi_and_single():
        p1 = os.path.join(tmp, "p156.json")
        p2 = os.path.join(tmp, "p561.json")
        e1 = os.path.join(tmp, "e156.md")
        e2 = os.path.join(tmp, "e561.md")
        rc, _o, raw = run(["material-plan", src, "--out=" + p1, "--lines=1,5-6",
                           "--approve", "--excerpt=" + e1, "--reviewed"])
        assert rc == 0, raw[-300:]
        rc, _o, raw = run(["material-plan", src, "--out=" + p2, "--lines=5-6,1",
                           "--approve", "--excerpt=" + e2, "--reviewed"])
        assert rc == 0, raw[-300:]
        a, b = plan_obj(p1), plan_obj(p2)
        assert a["content_lines"] == b["content_lines"], repr(
            (a["content_lines"], b["content_lines"]))
        assert a["action_lines"] == b["action_lines"]
        assert rd(e1) == rd(e2)
        p3 = os.path.join(tmp, "p3.json")
        rc, _o, raw = run(["material-plan", src, "--out=" + p3, "--lines=3"])
        assert rc == 0, raw[-300:]
        assert plan_obj(p3)["content_lines"] == [3], repr(
            plan_obj(p3)["content_lines"])
        p22 = os.path.join(tmp, "p22.json")
        rc, _o, raw = run(["material-plan", src, "--out=" + p22, "--lines=2-2"])
        assert rc == 0, raw[-300:]
        assert plan_obj(p22)["content_lines"] == [2], repr(
            plan_obj(p22)["content_lines"])

    def c4_errors():
        for spec, detail in (("abc", "syntax"), ("5-3", "order"),
                             ("0-2", "range"), ("99", "range")):
            p = os.path.join(tmp, "bad_%s.json" % spec.replace("-", "_"))
            e = os.path.join(tmp, "bad_%s.md" % spec.replace("-", "_"))
            rc, _o, raw = run(["material-plan", src, "--out=" + p,
                               "--lines=" + spec, "--approve", "--excerpt=" + e,
                               "--reviewed"])
            assert rc == 2 and ("detail=" + detail) in raw, (spec, rc, raw[-200:])
            assert not os.path.exists(p) and not os.path.exists(e), "落件了：" + spec
        p = os.path.join(tmp, "bad_empty.json")
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--lines"])
        assert rc == 2 and "detail=empty" in raw and not os.path.exists(p), raw[-200:]
        p = os.path.join(tmp, "bad_combo.json")
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--lines=2-4",
                           "--segments-draft=" + tmp])
        assert rc == 2 and "E_CLI_ARITY" in raw and not os.path.exists(p), raw[-200:]

    def c5_needs_review():
        p = os.path.join(tmp, "nr_in.json")
        e = os.path.join(tmp, "nr_in.md")
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--lines=3-5",
                           "--approve", "--excerpt=" + e])
        assert rc == 2 and "E_MATERIAL_NEEDS_REVIEW" in raw, raw[-200:]
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--lines=3-5",
                           "--approve", "--excerpt=" + e, "--reviewed"])
        assert rc == 0, raw[-300:]
        l4 = [l for l in plan_obj(p)["lines"] if l["no"] == 4][0]
        assert l4["needs_review"] is False
        assert l4["review_reason"].endswith("；已人工确认"), repr(l4["review_reason"])
        p2 = os.path.join(tmp, "nr_out.json")
        e2 = os.path.join(tmp, "nr_out.md")
        rc, _o, raw = run(["material-plan", src, "--out=" + p2, "--lines=3,5",
                           "--approve", "--excerpt=" + e2])
        assert rc == 0, raw[-300:]
        l4 = [l for l in plan_obj(p2)["lines"] if l["no"] == 4][0]
        assert l4["needs_review"] is False and l4["reason"] == "out_of_lines:3,5"
        ex = rd(e2).decode("utf-8")
        assert "图上要标出" not in ex and "跑检查" not in ex

    def c6_reuse():
        p = os.path.join(tmp, "reuse.json")
        e = os.path.join(tmp, "reuse.md")
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--lines=3-5",
                           "--approve", "--excerpt=" + e, "--reviewed"])
        assert rc == 0, raw[-300:]
        d = plan_obj(p)
        for l in d["lines"]:
            if l["no"] == 3:
                l["role"] = "action"
                l["reason"] = "manual"
        d["approved"] = False
        io.open(p, "wb").write(json.dumps(d, ensure_ascii=False,
                                          indent=2).encode("utf-8"))
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--lines=3-5",
                           "--approve", "--excerpt=" + e])
        assert rc == 0, raw[-300:]
        l3 = [l for l in plan_obj(p)["lines"] if l["no"] == 3][0]
        assert l3["role"] == "action" and l3["reason"] == "manual", repr(l3)
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--lines=3-6",
                           "--approve", "--excerpt=" + e, "--reviewed"])
        assert rc == 0, raw[-300:]
        d = plan_obj(p)
        l3 = [l for l in d["lines"] if l["no"] == 3][0]
        assert l3["role"] == "content" and d.get("lines_spec") == "3-6", repr(
            (l3["role"], d.get("lines_spec")))

    def c7_gate_chain():
        d = os.path.join(tmp, "gate")
        os.makedirs(d)
        for fn in ("fig.html", "fig.png", "pair.json", "文字稿.md"):
            shutil.copyfile(os.path.join(EX, fn), os.path.join(d, fn))
        msrc = os.path.join(d, "素材.md")
        shutil.copyfile(os.path.join(d, "文字稿.md"), msrc)
        pa = os.path.join(d, "planA.json")
        ea = os.path.join(d, "exA.md")
        rc, _o, raw = run(["material-plan", msrc, "--out=" + pa, "--lines=2-4",
                           "--approve", "--excerpt=" + ea])
        assert rc == 0, raw[-300:]
        rc, ja, raw = run(["gate", os.path.join(d, "fig.png"),
                           os.path.join(d, "fig.html"), "--lang=cn",
                           "--canvas=2400x1700", "--slack-max=100",
                           "--pair=" + os.path.join(d, "pair.json"),
                           "--draft=" + ea, "--material-plan=" + pa])
        assert rc == 0 and (ja or {}).get("ok") is True, raw[-400:]
        assert (ja or {}).get("fails") == [], repr((ja or {}).get("fails"))
        pb = os.path.join(d, "planB.json")
        eb = os.path.join(d, "exB.md")
        rc, _o, raw = run(["material-plan", msrc, "--out=" + pb, "--approve",
                           "--excerpt=" + eb])
        assert rc == 0, raw[-300:]
        rc, jb, raw = run(["gate", os.path.join(d, "fig.png"),
                           os.path.join(d, "fig.html"), "--lang=cn",
                           "--canvas=2400x1700", "--slack-max=100",
                           "--pair=" + os.path.join(d, "pair.json"),
                           "--draft=" + eb, "--material-plan=" + pb])
        assert rc == 0 and (jb or {}).get("ok") is True, raw[-400:]
        assert (ja or {}).get("quote_map") == (jb or {}).get("quote_map"), "quote_map 不同值"

    def c8_plan_read():
        p = os.path.join(tmp, "read_ok.json")
        e = os.path.join(tmp, "read_ok.md")
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--approve",
                           "--excerpt=" + e, "--reviewed"])
        assert rc == 0, raw[-300:]
        d = plan_obj(p)
        assert "lines_spec" not in d
        for l in d["lines"]:
            if l["no"] == 3:
                l["role"] = "action"
                l["reason"] = "manual"
        d["approved"] = False
        io.open(p, "wb").write(json.dumps(d, ensure_ascii=False,
                                          indent=2).encode("utf-8"))
        rc, _o, raw = run(["material-plan", src, "--out=" + p, "--approve",
                           "--excerpt=" + e, "--reviewed"])
        assert rc == 0, raw[-300:]
        l3 = [l for l in plan_obj(p)["lines"] if l["no"] == 3][0]
        assert l3["role"] == "action", repr(l3)
        bad = os.path.join(tmp, "read_bad.json")
        d = plan_obj(p)
        d["lines_spec"] = 123
        io.open(bad, "wb").write(json.dumps(d, ensure_ascii=False,
                                            indent=2).encode("utf-8"))
        mod = _load_pf()
        obj, _raw, err = mod._material_plan_read(bad)
        assert obj is None and "detail=lines_spec_structure" in (err or ""), repr(err)

    case("1 零变化对拍（新 vs 0.9.1_dev）", c1_zero_change)
    case("2 单区间 2-4（语义＋摘录逐字节）", c2_single_range)
    case("3 多点顺序无关＋单行 3＋2-2", c3_multi_and_single)
    case("4 错误面（syntax/order/range/empty/arity）", c4_errors)
    case("5 needs_review 组合", c5_needs_review)
    case("6 沿用（spec 同／不同）", c6_reuse)
    case("7 gate 链＋quote_map 同值", c7_gate_chain)
    case("8 计划读取（旧计划／lines_spec 类型）", c8_plan_read)

    print("=" * 60)
    print("用例 %d：PASS %d／FAIL %d" % (total, ok, len(fails)))
    print("RESULT %s" % ("PASS" if not fails else "FAIL"))
    for f in fails:
        print("  " + f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())