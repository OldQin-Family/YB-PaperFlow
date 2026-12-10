# -*- coding: utf-8 -*-
"""217 P0-02／P1-03 回归：trace 包内落点别名保护＋--redact 并用脱敏。

覆盖：
1) 大小写别名（0.6_dev→0.6_DEV）→ rc=2、E_TRACE_IN_PACKAGE、trace 文件不建；
2) `..` 与正斜杠组合仍落包内 → rc=2；
3) 包外 trace 路径正常落盘（同文件正件）；
4) gate --redact --trace：整个 trace JSON 无盘符／UNC／Users／home 绝对路径；
5) 同命令不带 --redact：trace 仍保留真实绝对路径（防过度脱敏）。

夹具全部在包外临时目录；不改包内样例。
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
EX = os.path.join(ROOT, "examples", "success_main")

ABS_RE = re.compile(r"(?i)\b[A-Za-z]:[\\/]|\\\\[^\s]+\\|/Users/|/home/")

FAILS = []


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + str(detail)[:220]) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def run(args, cwd=ROOT):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-B", G] + args, cwd=cwd,
                       capture_output=True, env=env)
    return (p.returncode, p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace"))


def main():
    home = tempfile.mkdtemp(prefix="ybpf-trace-checks-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    png = os.path.join(EX, "fig.png")
    html = os.path.join(EX, "fig.html")
    pair = os.path.join(EX, "pair.json")

    # 1) 大小写别名：0.6_dev → 0.6_DEV，目标本不存在也必须判包内
    alias_root = ROOT.replace("0.6_dev", "0.6_DEV")
    trace_alias = os.path.join(alias_root, "trace_alias.json")
    rc, out, err = run(["png-meta", png, "--trace", trace_alias])
    check("1 大写别名 → rc=2", rc == 2, err[:200])
    check("1 大写别名 → E_TRACE_IN_PACKAGE", "E_TRACE_IN_PACKAGE" in out + err, out + err)
    check("1 大写别名 → trace 文件未创建",
          not os.path.exists(trace_alias)
          and not os.path.exists(os.path.join(ROOT, "trace_alias.json")),
          trace_alias)

    # 2) `..` 归一回包内 → rc=2
    trace_dotdot = os.path.join(ROOT, "regression", "..", "trace_dotdot.json")
    rc, out, err = run(["png-meta", png, "--trace", trace_dotdot])
    check("2 `..` 别名 → rc=2 且 E_TRACE_IN_PACKAGE",
          rc == 2 and "E_TRACE_IN_PACKAGE" in out + err, out + err)
    check("2 `..` 别名 → 文件未创建",
          not os.path.exists(os.path.join(ROOT, "trace_dotdot.json")))

    # 2b) 正斜杠别名仍在包内 → rc=2
    trace_fwd = ROOT.replace("\\", "/") + "/trace_fwd.json"
    rc, out, err = run(["png-meta", png, "--trace", trace_fwd])
    check("2b 正斜杠别名 → rc=2 且 E_TRACE_IN_PACKAGE",
          rc == 2 and "E_TRACE_IN_PACKAGE" in out + err, out + err)
    check("2b 正斜杠别名 → 文件未创建",
          not os.path.exists(os.path.join(ROOT, "trace_fwd.json")))

    # 3) 包外正件：trace 正常落盘、schema 正确
    trace_ok = os.path.join(home, "trace_ok.json")
    rc, out, err = run(["png-meta", png, "--trace", trace_ok])
    check("3 包外 trace → rc=0", rc == 0, err[:200])
    check("3 包外 trace → 文件落盘且 schema 正确", os.path.isfile(trace_ok)
          and json.load(io.open(trace_ok, encoding="utf-8")).get("schema")
          == "paperflow-trace/1")

    # 4) gate --redact --trace → 整个 JSON 无绝对路径
    trace_r = os.path.join(home, "trace_redact.json")
    rep_r = os.path.join(home, "rep_redact.json")
    rc, out, err = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                        "--pair", pair, "--slack-max=100", "--redact",
                        "--trace", trace_r, "--report", rep_r])
    check("4 gate --redact --trace → rc=0", rc == 0, (out + err)[:220])
    txt_r = io.open(trace_r, encoding="utf-8").read()
    check("4 trace 含 calls（确实记了外部调用）",
          json.load(io.open(trace_r, encoding="utf-8")).get("calls") != [])
    check("4 redact trace 无盘符／UNC／Users／home 绝对路径",
          ABS_RE.search(txt_r) is None,
          ABS_RE.search(txt_r).group(0) if ABS_RE.search(txt_r) else "")

    # 5) 不带 --redact：真实绝对路径保留（防过度脱敏）
    trace_n = os.path.join(home, "trace_noredact.json")
    rep_n = os.path.join(home, "rep_noredact.json")
    rc, out, err = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                        "--pair", pair, "--slack-max=100",
                        "--trace", trace_n, "--report", rep_n])
    check("5 gate 不带 --redact → rc=0", rc == 0, (out + err)[:220])
    txt_n = io.open(trace_n, encoding="utf-8").read()
    check("5 未脱敏 trace 仍保留真实绝对路径",
          re.search(r"[A-Za-z]:[\\/]", txt_n) is not None)

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（包内别名 3 反证＋包外正件＋redact 脱敏/不脱敏对照）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
