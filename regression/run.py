# -*- coding: utf-8 -*-
"""paperflow 回归套件（B6/C15 版）：10 正件＋10 坏件（9 静态＋bad_pair 1），全部包内，无外部路径。

- 正件判据：ok=true 且 natural_height 非 None 且 rc=0——natural=None 直接 FAIL。
- 坏件判据：ok=false 且 rc!=0 且 fails 里有该卡 expect token——只 ok=false 不算过；
  另加防假绿：fails 里出现 pair_required 却不含自己的 token，直接判不过。
- 每件走产线 render 生成 PNG＋pair（0.5 起 gate 强制 pair）；examples/success_main 的
  fig.png＋pair.json 是现成正件，只读不重渲。HTML／PNG／pair 全在 workdir 内同盘闭环。
- 中间件 = workdir 解析器（--workdir > PAPERFLOW_WORKDIR > 系统临时目录），import 期不建目录。
"""
import io
import os
import sys
import json
import shutil
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

G = os.path.join(ROOT, "paperflow.py")
TPL = os.path.join(ROOT, "templates")
CASES = os.path.join(HERE, "cases")
EX_OK = os.path.join(ROOT, "examples", "success_main")
EX_BAD = os.path.join(ROOT, "examples", "fail_pillwrap")
EX_PNG = os.path.join(EX_OK, "fig.png")
EX_PAIR = os.path.join(EX_OK, "pair.json")

# 10 个正件（全部包内；成功件以 examples/success_main 为唯一来源；0.9 C1 增 pos_compact5_short）
# (tag, html, canvas, slack, lang, template)
POS = [
    ("pos_mainline_full", os.path.join(EX_OK, "fig.html"),
     "2400x1700", 100, "cn", "mainline-cn"),
    ("pos_mainline_3cards", os.path.join(CASES, "pos_mainline_3cards.html"),
     "2400x1700", 100, "cn", "mainline-cn"),
    ("pos_pill_long", os.path.join(CASES, "pos_pill_long.html"),
     "2400x1700", 100, "cn", "mainline-cn"),
    ("pos_overview_min", os.path.join(CASES, "pos_overview_min.html"),
     "2400x2160", 100, "cn", "overview-cn"),
    ("pos_swimlane_min", os.path.join(CASES, "pos_swimlane_min.html"),
     "2400x1700", 100, "cn", "swimlane-cn"),
    ("pos_mainline_shell", os.path.join(TPL, "mainline-cn.html"),
     "2400x1700", 500, "cn", "mainline-cn"),
    ("pos_overview_shell", os.path.join(TPL, "overview-cn.html"),
     "2400x2160", 500, "cn", "overview-cn"),
    ("pos_swimlane_shell", os.path.join(TPL, "swimlane-cn.html"),
     "2400x1700", 500, "cn", "swimlane-cn"),
    ("pos_compact_short", os.path.join(CASES, "pos_compact_short.html"),
     "2400x1200", 100, "cn", "mainline-compact-cn"),
    # 0.9 C1：五站 compact 正件（新增入口）
    ("pos_compact5_short", os.path.join(CASES, "pos_compact5_short.html"),
     "2400x1200", 100, "cn", "mainline-compact5-cn"),
]

# 10 个坏件（每个只坏一处；expect = fails 里必须出现的 token）
# (tag, html, canvas, slack, lang, token, template)
BAD = [
    ("bad_ctrl", os.path.join(CASES, "bad_ctrl.html"), "2400x1700", 100, "cn",
     "HTML 控制字符", "mainline-cn"),
    ("bad_lang", os.path.join(CASES, "bad_lang.html"), "2400x2160", 100, "en",
     "EN 闸", "overview-en"),
    ("bad_bleed", os.path.join(CASES, "bad_bleed.html"), "2400x1700", 100, "cn",
     "外 6px 环墨点", "mainline-cn"),
    ("bad_canvas", os.path.join(EX_OK, "fig.html"), "2400x2160", 1000, "cn",
     "≠ 声明画布", "mainline-cn"),
    ("bad_pill", os.path.join(EX_BAD, "fig.html"), "2400x2160", 500, "cn",
     "有胶囊折行", "overview-cn"),
    ("bad_slack", os.path.join(TPL, "mainline-cn.html"), "2400x1700", 100, "cn",
     "画布空洞", "mainline-cn"),
    ("bad_quote", os.path.join(CASES, "bad_quote.html"), "2400x1700", 100, "cn",
     "直双引号", "mainline-cn"),
    ("bad_class", os.path.join(CASES, "bad_class.html"), "2400x1700", 100, "cn",
     "CSS 同名类", "mainline-cn"),
    ("bad_slack_compact", os.path.join(TPL, "mainline-compact-cn.html"),
     "2400x1200", 100, "cn", "画布空洞", "mainline-compact-cn"),
]


def run_gate(png, html, lang, canvas, slack, pair):
    p = subprocess.run([sys.executable, G, "gate", png, html, "--lang=%s" % lang,
                        "--canvas=%s" % canvas, "--slack-max=%d" % slack,
                        "--pair=%s" % pair],
                       capture_output=True)
    try:
        return p.returncode, json.loads(p.stdout.decode("utf-8", "replace"))
    except Exception:
        return 99, {"ok": False, "fails": ["闸输出解析失败"],
                    "raw": (p.stdout.decode("utf-8", "replace")[:150]
                            + " || STDERR: " + p.stderr.decode("utf-8", "replace")[:150])}


def render_case(html, tag, canvas, template, workdir):
    """产线 render 闭环生成 PNG＋pair（HTML 先复制进 workdir，三者同盘同目录）；失败重试一次。"""
    local_html = os.path.join(workdir, tag + ".html")
    shutil.copyfile(html, local_html)
    png = os.path.join(workdir, tag + ".png")
    pair = os.path.join(workdir, tag + ".pair.json")
    reason = ""
    for attempt in (1, 2):
        r = subprocess.run([sys.executable, G, "render", local_html, png,
                            "--canvas=" + canvas, "--template=" + template,
                            "--pair=" + pair, "--workdir=" + workdir],
                           capture_output=True, timeout=180)
        if (r.returncode == 0 and os.path.isfile(png)
                and os.path.getsize(png) > 0 and os.path.isfile(pair)):
            return png, pair, local_html, ""
        reason = ("attempt=%d rc=%s stderr=%s"
                  % (attempt, r.returncode,
                     r.stderr.decode("utf-8", "replace")[:120]))
    return None, None, None, reason


def bad_ok(d, rc, token):
    """坏件判过：ok=false＋rc!=0＋命中自己的 token；不许靠 pair_required 蒙混。"""
    jf = "; ".join(d.get("fails", []))
    if rc == 99 or d.get("ok") is not False or rc == 0:
        return False, jf
    if token not in jf:
        return False, jf
    if "pair_required" in jf:
        return False, jf
    return True, jf


def main():
    lines, nfail, nskip = [], 0, 0
    pos_pass = bad_pass = 0
    workdir = tempfile.mkdtemp(prefix="ybpf-run-")

    # ---- 正件 ----
    for tag, html, cv, slack, lang, tpl in POS:
        if tag == "pos_mainline_full":
            png, pair, local_html, why = EX_PNG, EX_PAIR, html, ""
        else:
            png, pair, local_html, why = render_case(html, tag, cv, tpl, workdir)
        if png is None:
            nfail += 1
            lines.append("FAIL  正件 %-22s 渲染失败：%s" % (tag, why))
            continue
        rc, d = run_gate(png, local_html, lang, cv, slack, pair)
        if rc == 99:
            nfail += 1
            lines.append("FAIL  正件 %-22s 闸输出解析失败（rc=99）" % tag)
        elif d.get("ok") is True and rc == 0 and d.get("natural_height") is not None:
            pos_pass += 1
            lines.append("PASS  正件 %-22s natural=%s" % (tag, d.get("natural_height")))
        else:
            nfail += 1
            lines.append("FAIL  正件 %-22s ok=%s rc=%s natural=%s ｜ %s"
                         % (tag, d.get("ok"), rc, d.get("natural_height"),
                            "; ".join(d.get("fails", []))[:120]))

    # ---- 9 个静态坏件 ----
    for tag, html, cv, slack, lang, token, tpl in BAD:
        if tag == "bad_canvas":
            # 现成 PNG＋pair（1700）对上 CLI 2160 声明——只坏“画布声明”这一处
            png, pair, local_html, why = EX_PNG, EX_PAIR, html, ""
        else:
            png, pair, local_html, why = render_case(html, tag, cv, tpl, workdir)
        if png is None:
            nfail += 1
            lines.append("FAIL  坏件 %-22s 渲染失败：%s" % (tag, why))
            continue
        rc, d = run_gate(png, local_html, lang, cv, slack, pair)
        good, jf = bad_ok(d, rc, token)
        if good:
            bad_pass += 1
            lines.append("PASS  坏件 %-22s ｜ %s" % (tag, jf[:130]))
        else:
            nfail += 1
            lines.append("FAIL  坏件 %-22s 未命中 token「%s」（或靠 pair_required 蒙混）｜ %s"
                         % (tag, token, jf[:130]))

    # ---- bad_pair：workdir 内闭环——base HTML/PNG、pair 全在 workdir 生成；
    #      渲染后“原地”改 base HTML 字节（保持同名同路径），再 gate；examples 只读不重渲 ----
    base_html = os.path.join(workdir, "bad_pair_base.html")
    base_png = os.path.join(workdir, "bad_pair_base.png")
    pair_json = os.path.join(workdir, "bad_pair_base.pair.json")
    try:
        io.open(base_html, "w", encoding="utf-8").write(
            io.open(os.path.join(EX_OK, "fig.html"),
                    encoding="utf-8").read())
        subprocess.run([sys.executable, G, "render", base_html, base_png,
                        "--canvas=2400x1700", "--template=mainline-cn",
                        "--pair", pair_json, "--workdir", workdir],
                       capture_output=True, timeout=180)
        if os.path.isfile(pair_json):
            # 原地篡改：同名同路径，只改字节；pair 记的还是旧 html sha256
            rawb = io.open(base_html, "rb").read()
            io.open(base_html, "wb").write(
                rawb.replace(b"</title>", b"<!-- regression note --></title>", 1))
            p = subprocess.run([sys.executable, G, "gate", base_png, base_html,
                                "--lang=cn", "--canvas=2400x1700", "--slack-max=100",
                                "--pair", pair_json],
                               capture_output=True)
            try:
                rc = p.returncode
                d = json.loads(p.stdout.decode("utf-8", "replace"))
            except Exception:
                rc = 99
                d = {"ok": False, "fails": ["闸输出解析失败"]}
            jf = "; ".join(d.get("fails", []))
            if rc == 99:
                nfail += 1
                lines.append("FAIL  坏件 bad_pair 闸输出解析失败（rc=99）")
            elif d.get("ok") is False and rc != 0 \
                    and ("html.sha256_16" in jf or "html_sha256_16" in jf) \
                    and "pair_required" not in jf:
                bad_pass += 1
                lines.append("PASS  坏件 bad_pair                     ｜ %s" % jf[:130])
            else:
                nfail += 1
                lines.append("FAIL  坏件 bad_pair 未命中 html.sha256_16 ｜ %s" % jf[:130])
        else:
            nfail += 1
            lines.append("FAIL  坏件 bad_pair 现场 pair 未生成")
    finally:
        for t in (base_html, base_png, pair_json):
            try:
                os.remove(t)
            except OSError:
                pass

    lines.append("")
    lines.append("正件 %d/%d ｜ 坏件 %d/%d ｜ 跳过 %d ｜ 中间件目录 %s"
                 % (pos_pass, len(POS), bad_pass, len(BAD) + 1, nskip, workdir))
    ok_all = (pos_pass == len(POS) and bad_pass == len(BAD) + 1 and nfail == 0)
    lines.append("总体判定：" + ("PASS 正件 %d/%d＋坏件 %d/%d"
                                % (pos_pass, len(POS), bad_pass, len(BAD) + 1)
                                if ok_all else "NOT-PASS（见上）"))
    io.open(os.path.join(workdir, "regression.txt"), "w", encoding="utf-8").write(
        "\n".join(lines))
    print("\n".join(lines))
    if ok_all:
        shutil.rmtree(workdir, ignore_errors=True)
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
