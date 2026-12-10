# -*- coding: utf-8 -*-
"""0.4.2 build 一条龙回归：成功整跑、probe 早停、早失败、脏稿、脱敏、no-ascii。
注意：build 固定写 <png>.pair.json，而 pair 与 HTML/PNG 必须同盘——临时目录里复制一份 HTML，
不把包内 examples 当输出目录写。"""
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
EX = os.path.join(ROOT, "examples", "success_main")
CASES = os.path.join(HERE, "cases")

DRAFT = "examples/success_main/文字稿.md"
LOCK = "examples/success_main/draft-lock.json"
TERMS = "examples/success_main/terms.json"


def run(args, cwd=ROOT):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-B", G] + args, cwd=cwd,
                       capture_output=True, env=env)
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


_ABS_RE = (
    re.compile(r"(?<![\w])[A-Za-z]:[\\/](?:[^\\/\s\"'<>|]+[\\/])*"),            # 盘符（含 D 盘）
    re.compile(r"[\\]{2,}[A-Za-z0-9_.$-]+[\\/]+[^\\/\s\"'<>|]+"),                # UNC \\host\share
    re.compile(r"(?<![\w:])/(?:home|Users|root|tmp|opt|var|etc|usr|mnt|srv)/"),  # POSIX 常见根
)


def no_abs(raw):
    """报告里不许出现本机绝对路径：盘符（含 D 盘）、UNC、POSIX 常见根。
    官方占位 <path> 先剔除，避免把脱敏后的值当成泄漏。"""
    body = raw.replace("<path>", "")
    for pat in _ABS_RE:
        m = pat.search(body)
        assert m is None, "报告仍含绝对路径：%r" % m.group(0)[:60]


def _tmp(prefix):
    """DOC-3：建临时目录并登记退出清理，跑完不留垃圾。"""
    d = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def main():
    tmp = _tmp("paperflow_build_")
    html = os.path.join(tmp, "fig.html")
    shutil.copyfile(os.path.join(EX, "fig.html"), html)
    png = os.path.join(tmp, "fig.png")
    pair = png + ".pair.json"
    report = os.path.join(tmp, "gate-report.json")
    build_json = os.path.join(tmp, "gate-report.build.json")
    base = ["build", html, png, "--canvas=2400x1700", "--template=mainline-cn",
            "--draft", DRAFT, "--draft-lock", LOCK, "--terms", TERMS,
            "--report", report, "--redact"]
    ok, total, results = 0, 0, []

    def case(name, fn):
        nonlocal ok, total
        total += 1
        try:
            fn()
            ok += 1
            results.append(("PASS", name, ""))
        except AssertionError as e:
            results.append(("FAIL", name, str(e)))
        except Exception as e:
            results.append(("FAIL", name, "%s: %s" % (type(e).__name__, e)))

    def test_success():
        rc, obj, raw = run(base)
        assert rc == 0, raw
        assert obj and obj["ok"] is True, raw
        assert os.path.isfile(pair), "pair 未生成"
        ref = os.path.join(tmp, "ref.json")
        rc2, o2, raw2 = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                             "--slack-max=100", "--pair", pair, "--draft", DRAFT,
                             "--draft-lock", LOCK, "--terms", TERMS,
                             "--report", ref, "--redact"])
        assert rc2 == 0, raw2
        a = io.open(report, "rb").read()
        b = io.open(ref, "rb").read()
        assert a == b, "build 的 gate 报告与 gate 同参数报告不逐字节相同"
        # B6：包内样例 gate-report.json 是 0.4.4 期 /1（无 schema／inputs／checks），
        # 0.5 的 gate/2 报告字段已扩展，无法再与它整对象对拍；契约由上面
        # “build 报告与同参数 gate 报告逐字节相同”覆盖，样例实件保持冻结不动。
        assert os.path.isfile(build_json), "伴生 .build.json 未生成"
        bo = json.load(io.open(build_json, encoding="utf-8"))
        assert bo["schema"] == "yb-paperflow-build/1" and bo["ok"] is True, bo
        assert [s["name"] for s in bo["stages"]] == ["probe", "render", "gate"], bo
        assert bo["stages"][0]["natural_height"] == 1682, bo
        assert bo["stages"][0]["slack"] == 18, bo
        assert bo["stages"][1]["png_bytes"] == os.path.getsize(png), bo
        # case 5 复用：两份报告都脱敏、相对路径不动
        gr = io.open(report, encoding="utf-8").read()
        br = io.open(build_json, encoding="utf-8").read()
        no_abs(gr)
        no_abs(br)
        assert "examples/success_main/文字稿.md" in gr, "相对路径被误改"
        assert "确认来源.json" in gr, "confirmation.source 被误改"

    def test_probe_early_stop():
        shell = os.path.join(tmp, "shell.html")
        shutil.copyfile(os.path.join(ROOT, "templates", "mainline-cn.html"), shell)
        spng = os.path.join(tmp, "shell.png")
        sreport = os.path.join(tmp, "shell-report.json")
        rc, obj, raw = run(["build", shell, spng, "--canvas=2400x1700",
                            "--template=mainline-cn", "--report", sreport])
        assert rc == 1, raw
        assert not os.path.exists(spng), "probe 不合格却渲出了 PNG"
        assert obj and obj["ok"] is False and obj["stage"] == "probe", raw
        sj = os.path.join(tmp, "shell-report.build.json")
        assert os.path.isfile(sj), "早停也要写 build 报告"
        so = json.load(io.open(sj, encoding="utf-8"))
        assert so["stages"][0]["name"] == "probe" and so["stages"][0]["ok"] is False, so
        assert so["stages"][0]["slack"] == 466, so

    def test_confirm_requires_draft():
        preport = os.path.join(tmp, "pre.json")
        xpng = os.path.join(tmp, "x.png")
        rc, obj, raw = run(["build", html, xpng, "--canvas=2400x1700",
                            "--template=mainline-cn", "--draft-lock", LOCK,
                            "--report", preport])
        assert rc == 2, raw
        assert "--draft" in raw, raw
        assert not os.path.exists(xpng), "早失败却渲出了 PNG"
        assert os.path.isfile(preport), "早失败必须写失败占位，不能留旧绿报告"
        po = json.load(io.open(preport, encoding="utf-8"))
        assert po["ok"] is False and po.get("build_stage") == "precheck", po
        assert os.path.isfile(os.path.join(tmp, "pre.build.json")), "早失败必须写 build 报告"
        bo = json.load(io.open(os.path.join(tmp, "pre.build.json"), encoding="utf-8"))
        assert bo["ok"] is False, bo

    def test_dirty_draft():
        dpng = os.path.join(tmp, "dirty.png")
        dreport = os.path.join(tmp, "dirty.json")
        rc, obj, raw = run(["build", html, dpng, "--canvas=2400x1700",
                            "--template=mainline-cn",
                            "--draft", "regression/cases/draft_bad_extra.md",
                            "--draft-lock", LOCK, "--terms", TERMS,
                            "--report", dreport, "--redact"])
        assert rc == 1, raw
        assert os.path.isfile(dpng), "gate 失败时 PNG 应保留作证据"
        assert os.path.isfile(dpng + ".pair.json"), "gate 失败时 pair 应保留"
        rep = json.load(io.open(dreport, encoding="utf-8"))
        assert rep["ok"] is False, rep
        assert any("draft_missing" in f for f in rep["fails"]), rep

    def test_no_ascii():
        ndef = os.path.join(tmp, "n-default.json")
        rc, obj, raw = run(["build", html, png, "--canvas=2400x1700",
                            "--template=mainline-cn", "--report", ndef])
        assert rc == 0, raw
        assert "\\u" in raw, "默认 stdout 应保留 \\uXXXX 转义"
        assert "术语跨张一致" not in raw, "默认 stdout 不应出现中文原字"
        nascii = os.path.join(tmp, "n-ascii.json")
        rc2, obj2, raw2 = run(["build", html, png, "--canvas=2400x1700",
                               "--template=mainline-cn", "--report", nascii,
                               "--no-ascii"])
        assert rc2 == 0, raw2
        assert "术语跨张一致" in raw2, "--no-ascii stdout 应有中文原字"
        assert "\\u672f" not in raw2, "--no-ascii stdout 不应再有该字转义"

    def test_redact():
        rreport = os.path.join(tmp, "redact.json")
        rpng = os.path.join(tmp, "redact.png")
        rc, obj, raw = run(["build", html, rpng, "--canvas=2400x1700",
                            "--template=mainline-cn", "--draft", DRAFT,
                            "--draft-lock", LOCK, "--terms", TERMS,
                            "--report", rreport, "--redact"])
        assert rc == 0, raw
        gr = io.open(rreport, encoding="utf-8").read()
        br = io.open(os.path.join(tmp, "redact.build.json"), encoding="utf-8").read()
        no_abs(gr)
        no_abs(br)
        assert "examples/success_main/文字稿.md" in gr, "相对路径被误改"
        assert "确认来源.json" in gr, "confirmation.source 被误改"

    def _probe_early_fail(name, src_html, tag):
        """217 刀七：probe 异常必须走结构化早失败，不穿透 Traceback。"""
        png = os.path.join(tmp, tag + ".png")
        rep = os.path.join(tmp, tag + "-report.json")
        rc, obj, raw = run(["build", src_html, png, "--canvas=2400x1700",
                            "--template=mainline-cn", "--report", rep])
        assert rc == 2, raw
        assert "E_BUILD_EARLY_EXIT" in raw and "stage=probe" in raw, raw
        assert not os.path.exists(png), name + "：probe 失败却渲出了 PNG"
        assert os.path.isfile(rep), name + "：失败占位报告未写"
        ro = json.load(io.open(rep, encoding="utf-8"))
        assert ro["ok"] is False and ro.get("build_stage") == "probe", ro
        bj = os.path.join(tmp, tag + "-report.build.json")
        assert os.path.isfile(bj), name + "：.build.json 未写"
        bo = json.load(io.open(bj, encoding="utf-8"))
        assert bo["ok"] is False and bo["stages"][0]["name"] == "probe", bo
        assert "Traceback" not in raw, name + "：Traceback 穿透"

    def test_probe_missing_html():
        # 217 刀七（P1-05）：缺 HTML → probe 结构化失败（不再 Traceback）
        _probe_early_fail("缺文件", os.path.join(tmp, "no_such.html"), "missprobe")

    def test_probe_bad_encoding():
        # 217 刀七（P1-05）：坏 UTF-8 → probe 结构化失败（不再 Traceback）
        bad = os.path.join(tmp, "bad_utf8.html")
        io.open(bad, "wb").write(
            b"<!DOCTYPE html>\n<html><body>\xff\xfe broken</body></html>\n")
        _probe_early_fail("坏编码", bad, "badenc")

    case("成功整跑：同参数 gate 逐字节", test_success)
    case("probe 早停：不渲图＋build 报告 stage=probe", test_probe_early_stop)
    case("--draft-lock 缺 --draft：exit 2＋失败占位", test_confirm_requires_draft)
    case("脏稿：draft_missing＋PNG/pair 保留", test_dirty_draft)
    case("--redact：两份报告无个人绝对路径", test_redact)
    case("--no-ascii：中文直出／默认转义", test_no_ascii)
    case("缺 HTML：probe 结构化早失败 rc=2", test_probe_missing_html)
    case("坏 UTF-8：probe 结构化早失败 rc=2", test_probe_bad_encoding)

    for st, name, detail in results:
        print("%s  %-36s%s" % (st, name, ("｜" + detail) if detail else ""))
    print("\nbuild 检查 %d/%d ｜ 中间件 %s" % (ok, total, tmp))
    print("总体判定：%s build 检查 %d/%d" % ("PASS" if ok == total else "FAIL", ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())