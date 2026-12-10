# -*- coding: utf-8 -*-
"""219 判词复算回归：deliver 两闸＋delivery.json 三新字段＋report --verify digest。

N1–N13（照 219 工单 §10＋口径补记五处）：
  红件用 regression/cases/bad_ctrl.html（mainline-cn 2400x1700 现渲现 gate）；
  正件用 examples/success_main（带 draft/terms，闸报告现跑）。
每件输出 {case, rc, code, delivered}；末尾汇总 all_green。
"""
import atexit
import copy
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
EX = os.path.join(ROOT, "examples", "success_main")
BAD_HTML = os.path.join(HERE, "cases", "bad_ctrl.html")

FAILS = []
RESULTS = []


def run(args, cwd=ROOT):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-B", G] + args, cwd=cwd,
                       capture_output=True, env=env)
    return (p.returncode, p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace"))


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + str(detail)[:240]) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def _write_json(path, obj):
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _sha(path):
    return hashlib.sha256(io.open(path, "rb").read()).hexdigest()


def _all_green_report(rep):
    """N2：把红报告全字段改齐成自洽绿（status 全 pass、计数对齐）。"""
    rep = copy.deepcopy(rep)
    rep["ok"] = True
    rep["fails"] = []
    for c in rep.get("checks") or []:
        if isinstance(c, dict) and c.get("status") == "fail":
            c["status"] = "pass"
            c["message"] = None
    rep["checks_failed"] = 0
    rep["checks_run"] = sum(1 for c in rep.get("checks") or [] if c.get("executed"))
    rep["checks_passed"] = sum(1 for c in rep.get("checks") or []
                               if c.get("executed") and c.get("status") == "pass")
    rep["checks_skipped"] = [c.get("name") for c in rep.get("checks") or []
                             if not c.get("executed")]
    return rep


def main():
    home = tempfile.mkdtemp(prefix="ybpf-verdict-checks-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    src = os.path.join(home, "src")
    os.makedirs(src)
    names = ("fig.html", "fig.png", "pair.json", "文字稿.md", "terms.json",
             "draft-lock.json", "确认来源.json")
    for n in names:
        shutil.copyfile(os.path.join(EX, n), os.path.join(src, n))
    rep_g = os.path.join(src, "gate-report.json")
    rc, out, err = run(["gate", os.path.join(src, "fig.png"), os.path.join(src, "fig.html"),
                        "--lang=cn", "--canvas=2400x1700",
                        "--pair", os.path.join(src, "pair.json"),
                        "--draft", os.path.join(src, "文字稿.md"),
                        "--draft-lock", os.path.join(src, "draft-lock.json"),
                        "--terms", os.path.join(src, "terms.json"),
                        "--report", rep_g, "--redact"])
    check("0 正件 gate/2 绿报告现跑 rc=0", rc == 0, err[:200])
    green = json.load(io.open(rep_g, encoding="utf-8"))
    check("0 正件报告 ok=true、fails=[]", green.get("ok") is True
          and green.get("fails") == [])

    # 红件：bad_ctrl 现渲现 gate（mainline-cn 2400x1700）
    bdir = os.path.join(home, "bad")
    os.makedirs(bdir)
    bhtml = os.path.join(bdir, "bad.html")
    shutil.copyfile(BAD_HTML, bhtml)
    bpng = os.path.join(bdir, "bad.png")
    bpair = bpng + ".pair.json"
    rc, out, err = run(["render", bhtml, bpng, "--canvas=2400x1700",
                        "--template=mainline-cn", "--pair", bpair, "--workdir", bdir])
    check("0 红件 render rc=0", rc == 0, err[:200])
    red_path = os.path.join(bdir, "red.json")
    rc, out, err = run(["gate", bpng, bhtml, "--lang=cn", "--canvas=2400x1700",
                        "--slack-max=100", "--pair", bpair, "--report", red_path,
                        "--redact"])
    red = json.load(io.open(red_path, encoding="utf-8"))
    # 红判词只进报告，不进 stdout／stderr；断言读报告本体。
    check("0 红件 gate rc=1（HTML 控制字符）", rc == 1
          and any("HTML 控制字符" in f for f in (red.get("fails") or [])),
          red.get("fails"))

    att = ["--draft", os.path.join(src, "文字稿.md"),
           "--draft-lock", os.path.join(src, "draft-lock.json"),
           "--terms", os.path.join(src, "terms.json"),
           "--confirm", os.path.join(src, "确认来源.json")]

    def deliver_args(html, png, report, out_dir, name, extra=None):
        a = ["deliver", html, png, report, "--to", out_dir, "--name", name]
        a += att
        if extra:
            a += extra
        return a

    def case(tag, desc, rc, combined, delivered, expect_rc, expect_code,
             detail_token=None):
        ok = (rc == expect_rc and expect_code in combined
              and delivered == (expect_rc == 0)
              and (detail_token is None or detail_token in combined))
        RESULTS.append({"case": tag, "rc": rc,
                        "code": expect_code if expect_code in combined else None,
                        "delivered": delivered})
        check("%s %s（rc=%s，期望 %s）" % (tag, desc, rc, expect_rc), ok,
              combined[:240])
        return ok

    def one(tag, html, png, report, extra=None, expect_rc=2, expect_code="",
            detail_token=None, with_att=True):
        od = os.path.join(home, "out", tag)
        os.makedirs(od)
        a = ["deliver", html, png, report, "--to", od, "--name", tag]
        if with_att:
            a += att
        if extra:
            a += extra
        rc, out, err = run(a)
        delivered = os.path.isdir(os.path.join(od, tag + "_rev1"))
        return case(tag, "", rc, out + err, delivered, expect_rc,
                    expect_code, detail_token)

    out_root = os.path.join(home, "out")
    os.makedirs(out_root)

    # N1：红报告只改 ok=true、fails=[]（fail 条目仍在）→ 闸 B 先命中，不启 Edge
    n1 = copy.deepcopy(red)
    n1["ok"] = True
    n1["fails"] = []
    p1 = os.path.join(home, "n1.json")
    _write_json(p1, n1)
    one("n1", bhtml, bpng, p1, expect_code="E_DELIVER_REPORT_SELFCONTRADICTORY",
        with_att=False)

    # N2：红报告全字段改齐成自洽绿 → 闸 B 过、闸 A 抓（真件重跑是红判词）
    p2 = os.path.join(home, "n2.json")
    _write_json(p2, _all_green_report(red))
    one("n2", bhtml, bpng, p2, expect_code="E_DELIVER_VERDICT_MISMATCH",
        with_att=False)

    # N3：ok=true、fails 非空 → 现有 NOT_GREEN 先命中（rc=1）
    n3 = copy.deepcopy(green)
    n3["fails"] = ["E_LINK_OVERLAP 构造红"]
    p3 = os.path.join(home, "n3.json")
    _write_json(p3, n3)
    one("n3", os.path.join(src, "fig.html"), os.path.join(src, "fig.png"), p3,
        extra=None, expect_rc=1, expect_code="E_DELIVER_REPORT_NOT_GREEN")

    # N4：ok=true、fails=[]、checks_failed=0 但仍留一条 status=fail
    n4 = copy.deepcopy(red)
    n4["ok"] = True
    n4["fails"] = []
    n4["checks_failed"] = 0
    p4 = os.path.join(home, "n4.json")
    _write_json(p4, n4)
    one("n4", bhtml, bpng, p4, expect_code="E_DELIVER_REPORT_SELFCONTRADICTORY",
        with_att=False)

    # N5：报告不动、html 改一字节 → STALE（rc=1）
    s5 = os.path.join(home, "s5")
    os.makedirs(s5)
    for n in ("fig.html", "fig.png", "pair.json"):
        shutil.copyfile(os.path.join(src, n), os.path.join(s5, n))
    with io.open(os.path.join(s5, "fig.html"), "ab") as f:
        f.write(b"<!-- x -->")
    one("n5", os.path.join(s5, "fig.html"), os.path.join(s5, "fig.png"), rep_g,
        expect_rc=1, expect_code="E_DELIVER_REPORT_STALE")

    # N6：报告不动、png 改一字节 → STALE（rc=1）
    s6 = os.path.join(home, "s6")
    os.makedirs(s6)
    for n in ("fig.html", "fig.png", "pair.json"):
        shutil.copyfile(os.path.join(src, n), os.path.join(s6, n))
    with io.open(os.path.join(s6, "fig.png"), "ab") as f:
        f.write(b"\x00")
    one("n6", os.path.join(s6, "fig.html"), os.path.join(s6, "fig.png"), rep_g,
        expect_rc=1, expect_code="E_DELIVER_REPORT_STALE")

    # N7：报告 slack_max=9999，real slack≤100，CLI 缺省 → 参数绑定 MISMATCH
    n7 = copy.deepcopy(green)
    n7["slack_max"] = 9999
    p7 = os.path.join(home, "n7.json")
    _write_json(p7, n7)
    one("n7", os.path.join(src, "fig.html"), os.path.join(src, "fig.png"), p7,
        expect_code="E_DELIVER_VERDICT_MISMATCH", detail_token="detail=slack_max")

    # N8：checks 删一条（skipped 的 lang.cjk）并改齐计数 → 闸 B 过、digest 抓
    n8 = copy.deepcopy(green)
    n8["checks"] = [c for c in n8["checks"] if c.get("name") != "lang.cjk"]
    n8["checks_skipped"] = []
    p8 = os.path.join(home, "n8.json")
    _write_json(p8, n8)
    one("n8", os.path.join(src, "fig.html"), os.path.join(src, "fig.png"), p8,
        expect_code="E_DELIVER_VERDICT_MISMATCH")

    # N9：正件全绿 → 交付位生成，三新字段齐、两 digest 相等
    o9 = os.path.join(home, "out", "n9")
    os.makedirs(o9)
    rc, out, err = run(deliver_args(os.path.join(src, "fig.html"),
                                    os.path.join(src, "fig.png"), rep_g, o9, "n9"))
    d9 = os.path.join(o9, "n9_rev1")
    dj9 = os.path.join(d9, "delivery.json")
    ok9 = rc == 0 and os.path.isdir(d9) and os.path.isfile(dj9)
    RESULTS.append({"case": "n9", "rc": rc,
                    "code": None if rc == 0 else "?", "delivered": os.path.isdir(d9)})
    check("N9 正件全绿 → rc=0、交付位生成", ok9, (out + err)[:240])
    if ok9:
        o = json.load(io.open(dj9, encoding="utf-8"))
        rcj = o.get("recheck") or {}
        check("N9 三新字段齐", isinstance(o.get("report_sha256"), str)
              and isinstance(o.get("verdict_digest"), str)
              and isinstance(rcj, dict), list(o.keys())[:20])
        check("N9 两 digest 相等且报告字节 sha 对上",
              rcj.get("digest") == o.get("verdict_digest")
              and o.get("report_sha256") == _sha(os.path.join(d9, "gate-report.json")),
              (o.get("verdict_digest"), rcj.get("digest")))
        check("N9 重跑元数据落位", rcj.get("skipped") is False
              and isinstance(rcj.get("elapsed_ms"), int)
              and rcj.get("lang_source") == "pair"
              and rcj.get("slack_max") == 100
              and rcj.get("slack_max_source") == "default", rcj)

    # N10：正件 + --no-recheck → 留痕＋警示
    o10 = os.path.join(home, "out", "n10")
    os.makedirs(o10)
    rc, out, err = run(deliver_args(os.path.join(src, "fig.html"),
                                    os.path.join(src, "fig.png"), rep_g, o10, "n10",
                                    extra=["--no-recheck"]))
    d10 = os.path.join(o10, "n10_rev1")
    RESULTS.append({"case": "n10", "rc": rc, "code": None, "delivered": os.path.isdir(d10)})
    check("N10 --no-recheck → rc=0、交付位生成", rc == 0 and os.path.isdir(d10), (out + err)[:200])
    if rc == 0:
        o = json.load(io.open(os.path.join(d10, "delivery.json"), encoding="utf-8"))
        check("N10 recheck.skipped=true（reason=cli）",
              (o.get("recheck") or {}).get("skipped") is True
              and (o.get("recheck") or {}).get("reason") == "cli", o.get("recheck"))
        md = io.open(os.path.join(d10, "delivery-report.md"), encoding="utf-8").read()
        check("N10 delivery-report.md 顶部警示", md.splitlines()[0].startswith(">")
              and "--no-recheck" in md.splitlines()[0], md.splitlines()[0][:120])

    # N11：N9 交付后换交付位内 gate-report 一字节 → report --verify ALTERED
    d11 = os.path.join(home, "d11")
    shutil.copytree(d9, d11)
    gp = os.path.join(d11, "gate-report.json")
    raw = io.open(gp, "rb").read().replace(b'"ok": true', b'"ok": false', 1)
    io.open(gp, "wb").write(raw)
    rc, out, err = run(["report", os.path.join(d11, "delivery.json"), "--verify"])
    RESULTS.append({"case": "n11", "rc": rc, "code": "E_DELIVER_VERDICT_ALTERED",
                    "delivered": None})
    check("N11 换字节 → --verify rc=2 E_DELIVER_VERDICT_ALTERED",
          rc == 2 and "E_DELIVER_VERDICT_ALTERED" in (out + err), (out + err)[:240])

    # N12：旧格式 delivery.json（无 verdict_digest）→ --verify rc=0 不误伤
    d12 = os.path.join(home, "d12")
    shutil.copytree(d9, d12)
    dj12 = os.path.join(d12, "delivery.json")
    ob = json.load(io.open(dj12, encoding="utf-8"))
    for k in ("report_sha256", "verdict_digest", "recheck"):
        ob.pop(k, None)
    _write_json(dj12, ob)
    rc, out, err = run(["report", dj12, "--verify"])
    RESULTS.append({"case": "n12", "rc": rc, "code": None, "delivered": None})
    check("N12 旧格式 delivery.json → rc=0 不误伤",
          rc == 0 and "E_" not in (out + err), (out + err)[:200])

    # N13：N10 的 skipped 交付件 → --verify rc=0 带 W_DELIVER_RECHECK_SKIPPED
    rc, out, err = run(["report", os.path.join(d10, "delivery.json"), "--verify"])
    RESULTS.append({"case": "n13", "rc": rc, "code": "W_DELIVER_RECHECK_SKIPPED",
                    "delivered": None})
    check("N13 skipped 件 → rc=0 且 warnings 含 W_DELIVER_RECHECK_SKIPPED",
          rc == 0 and "W_DELIVER_RECHECK_SKIPPED" in out, (out + err)[:200])

    # D-7（构造验证）：edge_version 不进 digest——两份只差 edge_version 的报告
    # digest 必相等；产品侧对 drift 只打 W_DELIVER_EDGE_VERSION_DRIFT 告警、不阻断。
    try:
        sys.path.insert(0, ROOT)
        import paperflow as _pf
        _a, _b = copy.deepcopy(green), copy.deepcopy(green)
        _a["edge_version"] = "edge-A"
        _b["edge_version"] = "edge-B"
        _shas = {"html": "0" * 64, "png": "1" * 64, "pair": "2" * 64}
        _d1, _p1 = _pf._verdict_digest(_a, 100, [2400, 1700], _shas)
        _d2, _p2 = _pf._verdict_digest(_b, 100, [2400, 1700], _shas)
        check("D7 edge_version 不入 digest（只差该字段两报告 digest 相等）",
              _d1 == _d2 and "edge_version" not in _p1, (_d1, _d2))
        RESULTS.append({"case": "d7", "rc": None,
                        "code": "W_DELIVER_EDGE_VERSION_DRIFT", "delivered": None})
    except Exception as e:
        check("D7 edge_version 不入 digest（只差该字段两报告 digest 相等）", False,
              "%s: %s" % (type(e).__name__, e))

    for r in RESULTS:
        print("RESULT  %s  rc=%r  code=%r  delivered=%r"
              % (r["case"], r["rc"], r["code"], r["delivered"]))
    all_green = (not FAILS) and len(RESULTS) >= 13
    print("all_green=%s  deliver_verdict_checks %d 件，FAIL %d"
          % (str(all_green).lower(), len(RESULTS), len(FAILS)))
    if FAILS:
        print("FAIL 项：%s" % "；".join(FAILS))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
