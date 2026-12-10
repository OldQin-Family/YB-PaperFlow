# -*- coding: utf-8 -*-
"""0.4.1 报告检查回归：probe/gate 的 --redact、默认实际路径，以及 probe --canvas 的 slack；
4A F-3：gate 绿件 next（可复制 deliver 命令）／红件空数组／全附件依赖。"""
import atexit
import io
import json
import os
import re
import subprocess
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
G = os.path.join(ROOT, "paperflow.py")
EX = os.path.join(ROOT, "examples", "success_main")
sys.path.insert(0, ROOT)
import paperflow as pf


def run(args, cwd=ROOT):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-B", G] + args, cwd=cwd,
                       capture_output=True, env=env)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    try:
        obj = json.loads(out)
    except Exception:
        obj = None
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
    tmp = _tmp("paperflow_report_")
    html = os.path.join(EX, "fig.html")
    png = os.path.join(EX, "fig.png")
    pair = os.path.join(EX, "pair.json")
    draft = os.path.join(EX, "文字稿.md")
    lock = os.path.join(EX, "draft-lock.json")
    terms = os.path.join(EX, "terms.json")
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

    def probe_redact():
        report = os.path.join(tmp, "probe-redact.json")
        rc, obj, raw = run(["probe", html, "--redact", "--report", report])
        assert rc == 0, raw
        assert obj and obj["ok"] is True, raw
        assert obj["workdir"] == "<workdir>", obj
        assert obj.get("probe_file") is None and obj.get("probe_file_removed") is True, obj
        assert obj["natural_height"] == 1682, obj
        loaded = io.open(report, encoding="utf-8").read()
        no_abs(loaded)

    def gate_redact():
        report = os.path.join(tmp, "gate-redact.json")
        rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                            "--pair", pair, "--draft", draft,
                            "--draft-lock", lock, "--terms", terms,
                            "--redact", "--report", report])
        assert rc == 0, raw
        assert obj and obj["ok"] is True, raw
        assert obj["fails"] == [], obj
        assert obj["workdir"] == "<workdir>", obj
        loaded = io.open(report, encoding="utf-8").read()
        no_abs(loaded)

    def probe_default_actual():
        report = os.path.join(tmp, "probe-default.json")
        rc, obj, raw = run(["probe", html, "--report", report])
        assert rc == 0, raw
        assert obj and os.path.isabs(obj["workdir"]), obj
        assert obj.get("probe_file") is None and obj.get("probe_file_removed") is True, obj
        # 默认仍写真地址；只确认不是脱敏值，不把用户名写进断言失败信息
        assert obj["workdir"] != "<workdir>", obj

    def probe_canvas_slack():
        report = os.path.join(tmp, "probe-slack.json")
        rc, obj, raw = run(["probe", html, "--canvas=2400x1700",
                            "--report", report])
        assert rc == 0, raw
        assert obj and obj["ok"] is True, raw
        assert obj["canvas"] == {"width": 2400, "height": 1700}, obj
        assert obj["slack"] == 18, obj
        assert obj["natural_height"] == 1682, obj

    def gate_fails_view():
        red = os.path.join(tmp, "gate-red-failsview.json")
        rc, obj, raw = run(["gate", png, html, "--lang=cn",
                            "--canvas=2400x1600", "--pair", pair,
                            "--report", red])
        assert rc == 1 and obj and obj["ok"] is False, raw
        fv = obj.get("fails_view")
        assert isinstance(fv, list) and fv, obj
        assert len(fv) == len(obj["fails"]), (len(fv), len(obj["fails"]))
        for item in fv:
            assert set(item) == {"raw", "code", "detail", "advice", "pitfalls"}, item
        coded = [x for x in fv if x["code"]]
        assert coded, fv
        for x in coded:
            assert x["code"] == x["raw"].strip().split(" ")[0], x
            assert x["advice"], x
            assert x["pitfalls"].startswith("references/pitfalls.md#"), x
        cn = [x for x in fv if x["code"] is None and "内容溢出画布" in x["raw"]]
        assert cn and all(x["advice"] for x in cn), fv
        red2 = os.path.join(tmp, "gate-red-failsview-redact.json")
        rc2, obj2, raw2 = run(["gate", png, html, "--lang=cn",
                               "--canvas=2400x1600", "--pair", pair,
                               "--redact", "--report", red2])
        assert rc2 == 1 and obj2.get("fails_view"), raw2
        no_abs(io.open(red2, encoding="utf-8").read())
        green = os.path.join(tmp, "gate-green-failsview.json")
        rc3, obj3, raw3 = run(["gate", png, html, "--lang=cn",
                               "--canvas=2400x1700", "--pair", pair,
                               "--report", green])
        assert rc3 == 0 and obj3["fails"] == [], raw3
        assert "fails_view" not in obj3, obj3

    def gate_next_green():
        # 4A F-3：绿件 next 恰 1 条 deliver 命令——只 basename＋_psq 单引号＋三个占位符
        # （报告名／--to／--name），不含盘符／UNC／绝对路径；红件 next=[]。
        # 报告名用占位符：报告内容不得随 --report 文件名变化（保 console／build 逐字节不变量）。
        report = os.path.join(tmp, "gate-next-green.json")
        rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                            "--pair", pair, "--redact", "--report", report])
        assert rc == 0 and obj and obj["ok"] is True, raw
        nxt = obj.get("next")
# 0.8.1 A2：next[0]＝路径上下文注释行、next[1]＝deliver 命令（原恰 1 条口径升为恰 2 条）
        assert isinstance(nxt, list) and len(nxt) == 2, nxt
        assert nxt[0] == "# 在产物目录执行；若在包根执行，请把 html/png/附件路径改为相对包根", nxt
        cmd = nxt[1]
        assert isinstance(cmd, str), cmd
        assert cmd.startswith("py -B paperflow.py deliver "), cmd
        for must in ("'fig.html'", "'fig.png'", "'<gate-report.json>'",
                     "--to '<交付目录>'", "--name '<slug>'"):
            assert must in cmd, (must, cmd)
        assert "--draft" not in cmd and "--confirm" not in cmd, cmd
        # 反向断言：实际报告名不得出现在命令里（防以后又把手头报告名写回去）
        assert "'gate-next-green.json'" not in cmd and "gate-next-green.json" not in cmd, cmd
        no_abs(cmd)
        no_abs(nxt[0])
        no_abs(io.open(report, encoding="utf-8").read())
        # next 不进 digest：白名单外字段——顶层键存在但 _verdict_payload 不读
        keys = {k for k in obj if k != "next"}
        assert "next" not in json.dumps(pf._verdict_payload(
            obj, obj.get("slack_max") or 100, (2400, 1700),
            {"html": {"sha256": "x"}, "png": {"sha256": "y"}, "pair": {"sha256": "z"}}))

    def gate_next_red_empty():
        # 4A F-3：红件 next=[]（rc／fails 不变——沿用 gate_fails_view 的红件形态）
        report = os.path.join(tmp, "gate-next-red.json")
        rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1600",
                            "--pair", pair, "--report", report])
        assert rc == 1 and obj and obj["ok"] is False, raw
        assert obj.get("next") == [], obj.get("next")
        assert obj["fails"] and len(obj["fails_view"]) == len(obj["fails"]), obj

    def gate_next_attachments():
        # 4A F-3：带 draft／terms／draft-lock 时命令参数齐全、依赖合法；锁内确认来源带 --confirm
        report = os.path.join(tmp, "gate-next-att.json")
        rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                            "--pair", pair, "--draft", draft, "--terms", terms,
                            "--draft-lock", lock, "--redact", "--report", report])
        assert rc == 0 and obj and obj["ok"] is True, raw
        nxt = obj.get("next") or []
# 0.8.1 A2：next[0]＝路径上下文注释行、next[1]＝deliver 命令（原恰 1 条口径升为恰 2 条）
        assert len(nxt) == 2 and isinstance(nxt[0], str) \
            and nxt[0].startswith("# 在产物目录执行"), nxt
        cmd = nxt[1]
        assert isinstance(cmd, str) and cmd.count("deliver") == 1, cmd
        for must in ("--draft '文字稿.md'", "--terms 'terms.json'",
                     "--draft-lock 'draft-lock.json'", "--confirm '确认来源.json'"):
            assert must in cmd, (must, cmd)
        # 依赖合法：--draft-lock／--confirm 都在 --draft 之后出现
        assert cmd.index("--draft ") < cmd.index("--draft-lock ") < cmd.index("--confirm "), cmd
        no_abs(io.open(report, encoding="utf-8").read())

    def psq_injection():
        # 4A（独立复核收口②）：_psq 是 gate next 命令的唯一引号屏障——四型敌意文件名逐字符相等。
        # 安全前提：只许 PowerShell 单引号包裹。&／"／`／$(...) 在单引号内原样保留（逐字符相等即证）；
        # 这里不断言「命令不执行」——那是运行期语义，纯函数测不到，也不该写成含糊的测试。
        # 期望值全部硬编码字面量，不用被测规则自证。
        dq = chr(34)
        assert pf._psq("a b.html") == "'a b.html'"
        assert pf._psq("a" + dq + "&calc&" + dq + ".html") == "'a" + dq + "&calc&" + dq + ".html'"
        assert pf._psq("a'b.html") == "'a''b.html'"
        assert pf._psq("a`b.html") == "'a`b.html'"
        assert pf._psq("a$(calc).html") == "'a$(calc).html'"  # $(...) 原样保留
        # 首尾必为单引号包裹
        for host in ("a b.html", "a" + dq + "&calc&" + dq + ".html", "a'b.html",
                     "a`b.html", "a$(calc).html"):
            out = pf._psq(host)
            assert out[0] == "'" and out[-1] == "'", out

    def gate_input_oversize():
        # 4C-4：gate 主链 html／png／pair 有界读（png → html → pair，全在 _validate_pair／Edge 之前）。
        # A 上限 1024：png 331,907 先读先拒（role=png，证顺序）；B/C 上限 400,000：
        # png 331,907 过，html／pair 撑到 400,001 超限。报告形态＝_gate_input_fail 六键。
        d = _tmp("pf_gate_over_")
        fpng = os.path.join(d, "fig.png")
        fhtml = os.path.join(d, "fig.html")
        fpair = os.path.join(d, "pair.json")
        for s0, t0 in ((png, fpng), (html, fhtml), (pair, fpair)):
            shutil.copyfile(s0, t0)
        KEYS = {"schema", "ok", "error", "fails", "package_version", "checked_lang"}
        old_limit = pf.DELIVER_MAX_SINGLE_BYTES
        try:
            pf.DELIVER_MAX_SINGLE_BYTES = 1024
            rep = os.path.join(d, "rep-a.json")
            rcv = pf.gate(fpng, fhtml, lang="cn", canvas="2400x1700",
                          pair=fpair, report=rep, redact=True)
            assert rcv == 2, rcv
            loaded = io.open(rep, encoding="utf-8").read()
            obj = json.loads(loaded)
            assert obj["ok"] is False and obj["schema"] == "yb-paperflow-gate/2", obj
            assert set(obj) == KEYS, sorted(obj)
            assert "E_GATE_INPUT" in obj["error"] and "detail=single_file" in obj["error"] \
                and "role=png" in obj["error"], obj["error"]
            assert "E_GATE_EARLY_EXIT" not in loaded, loaded
            assert "edge_version" not in loaded and "dom_snapshot_error" not in loaded, "不该启 Edge"
            no_abs(loaded)
            pf.DELIVER_MAX_SINGLE_BYTES = 400000
            bh = os.path.join(d, "big.html")
            hb = io.open(fhtml, "rb").read()
            assert len(hb) < 400001
            io.open(bh, "wb").write(hb + b" " * (400001 - len(hb)))
            assert os.path.getsize(bh) == 400001
            rep = os.path.join(d, "rep-b.json")
            rcv = pf.gate(fpng, bh, lang="cn", canvas="2400x1700",
                          pair=fpair, report=rep, redact=True)
            assert rcv == 2, rcv
            loaded = io.open(rep, encoding="utf-8").read()
            obj = json.loads(loaded)
            assert "role=html" in obj["error"] and "detail=single_file" in obj["error"], obj["error"]
            no_abs(loaded)
            bp = os.path.join(d, "bigpair.json")
            pb = io.open(fpair, "rb").read()
            assert len(pb) < 400001
            io.open(bp, "wb").write(pb + b" " * (400001 - len(pb)))
            assert os.path.getsize(bp) == 400001
            rep = os.path.join(d, "rep-c.json")
            rcv = pf.gate(fpng, fhtml, lang="cn", canvas="2400x1700",
                          pair=bp, report=rep, redact=True)
            assert rcv == 2, rcv
            loaded = io.open(rep, encoding="utf-8").read()
            obj = json.loads(loaded)
            assert "role=pair" in obj["error"] and "detail=single_file" in obj["error"], obj["error"]
            no_abs(loaded)
        finally:
            pf.DELIVER_MAX_SINGLE_BYTES = old_limit


    case("probe --redact 报告无绝对路径", probe_redact)
    case("gate --redact 报告无绝对路径", gate_redact)
    case("probe 默认仍写实际 workdir", probe_default_actual)
    case("probe --canvas 输出 slack", probe_canvas_slack)
    case("gate fails_view 分层（红件五列／绿件不带／脱敏）", gate_fails_view)
    case("gate 绿件 next 给可复制 deliver 命令（basename＋三个占位符，无绝对路径）", gate_next_green)
    case("gate 红件 next 为空数组", gate_next_red_empty)
    case("gate 全附件 next 参数齐全＋--confirm 依赖合法", gate_next_attachments)
    case("_psq 敌意文件名逐字符相等（&／'／`／$(...) 单引号内原样保留）", psq_injection)
    case("gate 主件超限 fail-closed（png/html/pair；E_GATE_INPUT single_file，不启 Edge）", gate_input_oversize)

    for st, name, detail in results:
        print("%s  %-34s%s" % (st, name, ("｜" + detail) if detail else ""))
    print("\n报告检查 %d/%d ｜ 中间件 %s" % (ok, total, tmp))
    print("总体判定：%s 报告检查 %d/%d" % ("PASS" if ok == total else "FAIL", ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
