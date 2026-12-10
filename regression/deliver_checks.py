# -*- coding: utf-8 -*-
"""0.4.4 deliver/report 回归：交付链、rev、拒收、脱敏、可选件、verify。
测试全部落临时目录；不改包内样例。"""
import contextlib
import hashlib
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
EX_BAD = os.path.join(ROOT, "examples", "fail_pillwrap")
ABS_RE = re.compile(r"(?i)\b[A-Za-z]:[\\/]|\\\\[^\s]+\\|/Users/|/home/")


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


def _tmp(prefix):
    """DOC-3：建临时目录并登记退出清理，跑完不留垃圾。"""
    d = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def main():
    tmp = _tmp("paperflow_deliver_")
    src = os.path.join(tmp, "src")
    os.makedirs(src)
    for name in ("fig.html", "fig.png", "pair.json", "gate-report.json",
                 "文字稿.md", "terms.json", "draft-lock.json", "确认来源.json"):
        shutil.copyfile(os.path.join(EX, name), os.path.join(src, name))
    out = os.path.join(tmp, "out")
    os.makedirs(out)
    html = os.path.join(src, "fig.html")
    png = os.path.join(src, "fig.png")
    rep = os.path.join(src, "gate-report.json")
    core = [html, png, rep]
    att = ["--draft", os.path.join(src, "文字稿.md"),
           "--terms", os.path.join(src, "terms.json"),
           "--draft-lock", os.path.join(src, "draft-lock.json"),
           "--confirm", os.path.join(src, "确认来源.json")]
    ok, total, results = 0, 0, []

    # B6 修夹具：examples 里的 gate-report.json 是 0.4.4 期 /1（无 schema／无 inputs），
    # 0.5 的 deliver 只收 gate/2；本套先按当前契约现跑一份 /2 报告再测交付链。
    rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                        "--pair", os.path.join(src, "pair.json"),
                        "--draft", os.path.join(src, "文字稿.md"),
                        "--draft-lock", os.path.join(src, "draft-lock.json"),
                        "--terms", os.path.join(src, "terms.json"),
                        "--report", rep, "--redact"])
    assert rc == 0, "现跑 gate/2 报告失败：" + raw
    # 219 补记六：另跑一份「不带 draft/terms」的 /2 绿报告——test_optional_missing
    # 的语义是「报告没核这三项、交付也不给」，与「报告核过、交付必须同参」分开测。
    rep_nd = os.path.join(src, "gate-report-nodraft.json")
    rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                        "--pair", os.path.join(src, "pair.json"),
                        "--report", rep_nd, "--redact"])
    assert rc == 0, "现跑无 draft gate/2 报告失败：" + raw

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
        rc, obj, raw = run(["deliver"] + core + ["--to", out, "--name", "demo"] + att)
        assert rc == 0, raw
        assert obj and obj["ok"] is True and obj["rev"] == 1, raw
        d = os.path.join(out, "demo_rev1")
        for name in ("fig.html", "fig.png", "pair.json", "gate-report.json",
                     "文字稿.md", "terms.json", "draft-lock.json", "确认来源.json",
                     "SHA256SUMS.txt", "delivery.json", "delivery-report.md"):
            assert os.path.isfile(os.path.join(d, name)), "缺件 " + name
        sums = [l for l in io.open(os.path.join(d, "SHA256SUMS.txt"), encoding="utf-8").read().splitlines() if l]
        assert len(sums) == 8, sums
        for line in sums:
            h, p = line.split("  ", 1)
            assert hashlib.sha256(open(os.path.join(d, p), "rb").read()).hexdigest() == h, "sums 不符 " + p
        dj = json.loads(io.open(os.path.join(d, "delivery.json"), encoding="utf-8").read())
        assert dj["schema"] == "yb-paperflow-delivery/1" and dj["gate"]["slack"] == 18, dj
        rawj = io.open(os.path.join(d, "delivery.json"), encoding="utf-8").read()
        assert not ABS_RE.search(rawj), "delivery.json 含绝对路径"
        md = io.open(os.path.join(d, "delivery-report.md"), encoding="utf-8").read()
        for sec in ("# 交付单", "件表", "闸摘要", "这道闸看不见什么", "复跑", "人眼提示", "哈希复核"):
            assert sec in md, "md 缺段 " + sec
        assert open(os.path.join(d, "pair.json"), "rb").read() == open(os.path.join(src, "pair.json"), "rb").read(), "pair 不是原字节"

    def test_auto_rev():
        rc, obj, raw = run(["deliver"] + core + att + ["--to", out, "--name", "demo"])
        assert rc == 0, raw
        assert obj["rev"] == 2, raw
        assert os.path.isdir(os.path.join(out, "demo_rev2"))

    def test_rev_collision():
        rc, obj, raw = run(["deliver"] + core + att + ["--to", out, "--name", "demo",
                                                      "--rev", "1"])
        assert rc == 2, raw
        assert "E_DELIVER_EXISTS" in raw, raw

    def test_red_report():
        rc, obj, raw = run(["deliver", html, png,
                            os.path.join(EX_BAD, "gate-report.json"),
                            "--to", out, "--name", "bad"])
        assert rc == 1, raw
        assert "E_DELIVER_REPORT_NOT_GREEN" in raw, raw

    def test_tampered_html():
        src2 = os.path.join(tmp, "src2")
        os.makedirs(src2)
        for name in ("fig.html", "fig.png", "pair.json", "gate-report.json"):
            shutil.copyfile(os.path.join(src, name), os.path.join(src2, name))
        p = os.path.join(src2, "fig.html")
        rawb = io.open(p, "rb").read()
        io.open(p, "wb").write(rawb.replace(b"</title>", b"</title> ", 1))
        rc, obj, raw = run(["deliver", p, os.path.join(src2, "fig.png"),
                            os.path.join(src2, "gate-report.json"),
                            "--to", out, "--name", "tamper"])
        assert rc == 1, raw
        assert "E_DELIVER_REPORT_STALE" in raw or "E_PAIR_MISMATCH" in raw, raw

    def test_missing_report():
        rc, obj, raw = run(["deliver", html, png, os.path.join(tmp, "nope.json"),
                            "--to", out, "--name", "miss"])
        assert rc == 2, raw
        assert "E_DELIVER_SOURCE_MISSING" in raw, raw

    def test_cn_space_dir():
        d = os.path.join(tmp, "交付 目录")
        os.makedirs(d)
        rc, obj, raw = run(["deliver"] + core + att + ["--to", d, "--name", "cn"])
        assert rc == 0, raw
        assert os.path.isdir(os.path.join(d, "cn_rev1"))

    def test_redact():
        rc, obj, raw = run(["deliver"] + core + att + ["--to", out, "--name", "red",
                                                      "--redact"])
        assert rc == 0, raw
        d = os.path.join(out, "red_rev1")
        txt = io.open(os.path.join(d, "delivery.json"), encoding="utf-8").read()
        assert not ABS_RE.search(txt), "delivery.json 含绝对路径"
        # 059/C07 起交付单的复跑命令按契约写绝对路径（包根＋交付位），用于照抄执行；
        # 可脱敏的是件表／闸摘要等正文段，复跑与哈希复核段按设计保留绝对路径。
        md = io.open(os.path.join(d, "delivery-report.md"), encoding="utf-8").read()
        head = md.split("## 复跑")[0]
        assert not ABS_RE.search(head), "交付单件表／闸摘要段含绝对路径"

    def test_optional_missing():
        # 219 补记六：用「无 draft/terms」绿报告＋不传可选件，测 not_delivered 路径。
        rc, obj, raw = run(["deliver", html, png, rep_nd,
                            "--to", out, "--name", "bare"])
        assert rc == 0, raw
        d = os.path.join(out, "bare_rev1")
        dj = json.loads(io.open(os.path.join(d, "delivery.json"), encoding="utf-8").read())
        assert sorted(dj["not_delivered"]) == ["confirmation", "draft", "draft-lock",
                                               "material-plan", "terms"], dj
        md = io.open(os.path.join(d, "delivery-report.md"), encoding="utf-8").read()
        assert "未交" in md, md[:200]

    def test_verify_tamper():
        d = os.path.join(out, "demo_rev1")
        dj = os.path.join(d, "delivery.json")
        fig = os.path.join(d, "fig.html")
        original = io.open(fig, "rb").read()
        with io.open(fig, "ab") as f:
            f.write(b"<!-- x -->")
        rc, obj, raw = run(["report", dj, "--verify"])
        assert rc == 1, raw
        assert "E_DELIVER_COPY" in raw, raw
        rc2, obj2, raw2 = run(["report", dj, "--out", os.path.join(tmp, "regen.md")])
        assert rc2 == 1 and "E_DELIVER_COPY" in raw2, raw2
        assert not os.path.isfile(os.path.join(tmp, "regen.md")), "坏账不应生成交付单"
        io.open(fig, "wb").write(original)

    def test_first_fail_code():
        # #30 P2-5：_first_fail_code 取码统一（白盒 import；纯中文回落 rc=N）
        sys.path.insert(0, ROOT)
        import paperflow as pf
        assert pf._first_fail_code({"fails": ["画布空洞：中间两块间大段空白"]}, 2) == "rc=2"
        assert pf._first_fail_code(
            {"fails": ["画布空洞：…", "E_TERMS detail=x：…"]}, 2) == "E_TERMS"
        assert pf._first_fail_code(
            {"fails": ["E_PAIR_MISMATCH：…"]}, 2) == "E_PAIR_MISMATCH"

    def test_out_protected():
        d = os.path.join(out, "demo_rev1")
        dj = os.path.join(d, "delivery.json")
        png_f = os.path.join(d, "fig.png")
        h1 = hashlib.sha256(open(dj, "rb").read()).hexdigest()
        h2 = hashlib.sha256(open(png_f, "rb").read()).hexdigest()
        rc, obj, raw = run(["report", dj, "--out", dj])
        assert rc == 2 and "E_DELIVER_UNWRITABLE" in raw, raw
        assert hashlib.sha256(open(dj, "rb").read()).hexdigest() == h1, "delivery.json 被改"
        rc, obj, raw = run(["report", dj, "--out", png_f])
        assert rc == 2 and "E_DELIVER_UNWRITABLE" in raw, raw
        assert hashlib.sha256(open(png_f, "rb").read()).hexdigest() == h2, "fig.png 被改"
        rc, obj, raw = run(["report", dj, "--out", os.path.join(d, "delivery-report.md")])
        assert rc == 0, raw
        md = io.open(os.path.join(d, "delivery-report.md"), encoding="utf-8").read()
        assert "# 交付单" in md, md[:120]

    def test_hardlink_alias():
        d = os.path.join(out, "demo_rev1")
        dj = os.path.join(d, "delivery.json")
        link = os.path.join(d, "delivery.hard.json")
        try:
            os.link(dj, link)
        except OSError as e:
            raise AssertionError("建硬链接失败（需同卷 NTFS）：" + str(e))
        h1 = hashlib.sha256(open(dj, "rb").read()).hexdigest()
        rc, obj, raw = run(["report", dj, "--out", link])
        assert rc == 2 and "E_DELIVER_UNWRITABLE" in raw, raw
        assert hashlib.sha256(open(dj, "rb").read()).hexdigest() == h1, "delivery.json 经硬链接被改"
        plink = os.path.join(d, "fig.hard.png")
        os.link(os.path.join(d, "fig.png"), plink)
        h2 = hashlib.sha256(open(os.path.join(d, "fig.png"), "rb").read()).hexdigest()
        rc, obj, raw = run(["report", dj, "--out", plink])
        assert rc == 2 and "E_DELIVER_UNWRITABLE" in raw, raw
        assert hashlib.sha256(open(os.path.join(d, "fig.png"), "rb").read()).hexdigest() == h2, "fig.png 经硬链接被改"
        rc, obj, raw = run(["report", dj, "--out", os.path.join(d, "delivery-report.md")])
        assert rc == 0, raw

    def test_pair_bytes_missing():
        src3 = os.path.join(tmp, "src3")
        os.makedirs(src3)
        for name in ("fig.html", "fig.png", "pair.json", "gate-report.json"):
            shutil.copyfile(os.path.join(src, name), os.path.join(src3, name))
        pj = json.load(io.open(os.path.join(src3, "pair.json"), encoding="utf-8"))
        pj["html"].pop("bytes", None)
        io.open(os.path.join(src3, "pair.json"), "w", encoding="utf-8",
                newline="\n").write(json.dumps(pj, ensure_ascii=False, indent=2) + "\n")
        # B6：报告是现跑的 /2，带 inputs；改过 pair 后要先把报告里的 pair 输入账同步，
        # 否则会先命中 INPUT_MISMATCH、测不到 pair.bytes 缺失这条。
        pairb = io.open(os.path.join(src3, "pair.json"), "rb").read()
        rp3 = json.load(io.open(os.path.join(src3, "gate-report.json"), encoding="utf-8"))
        rp3["inputs"]["pair"]["sha256"] = hashlib.sha256(pairb).hexdigest()
        rp3["inputs"]["pair"]["bytes"] = len(pairb)
        io.open(os.path.join(src3, "gate-report.json"), "w", encoding="utf-8",
                newline="\n").write(json.dumps(rp3, ensure_ascii=False, indent=2) + "\n")
        rc, obj, raw = run(["deliver", os.path.join(src3, "fig.html"),
                            os.path.join(src3, "fig.png"),
                            os.path.join(src3, "gate-report.json"),
                            "--to", out, "--name", "nobytes"])
        assert rc == 1 and "E_PAIR_MISMATCH" in raw, raw
        assert not os.path.exists(os.path.join(out, "nobytes_rev1")), "交付位不应生成"

    def test_md_actual():
        d = os.path.join(out, "demo_rev1")
        dj = json.load(io.open(os.path.join(d, "delivery.json"), encoding="utf-8"))
        assert dj.get("template") == "mainline-cn", dj
        assert dj.get("canvas") == {"width": 2400, "height": 1700}, dj
        assert dj.get("lang") == "cn", dj
        md = io.open(os.path.join(d, "delivery-report.md"), encoding="utf-8").read()
        for s in ("--canvas=2400x1700", "--template=mainline-cn", "--lang=cn"):
            assert s in md, "md 缺 " + s
        assert "<WxH>" not in md and "<name>" not in md, "md 仍有占位"

    def test_backslash_relative():
        # 0.4.4 冻结补刀：JSON 里反斜杠相对路径不是绝对路径，不得误报未脱敏。
        src4 = os.path.join(tmp, "src4")
        os.makedirs(src4)
        names = ("fig.html", "fig.png", "pair.json", "gate-report.json",
                 "文字稿.md", "terms.json", "draft-lock.json", "确认来源.json")
        for name in names:
            shutil.copyfile(os.path.join(src, name), os.path.join(src4, name))
        rep4 = os.path.join(src4, "gate-report.json")
        obj = json.load(io.open(rep4, encoding="utf-8"))
        for key in ("draft", "draft_lock", "terms"):
            obj[key]["path"] = obj[key]["path"].replace("/", "\\")
        obj["pair"] = obj["pair"].replace("/", "\\")
        io.open(rep4, "w", encoding="utf-8", newline="\n").write(
            json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
        args = ["deliver", os.path.join(src4, "fig.html"),
                os.path.join(src4, "fig.png"), rep4,
                "--to", out, "--name", "bsrel",
                "--draft", os.path.join(src4, "文字稿.md"),
                "--terms", os.path.join(src4, "terms.json"),
                "--draft-lock", os.path.join(src4, "draft-lock.json"),
                "--confirm", os.path.join(src4, "确认来源.json")]
        rc, obj, raw = run(args)
        assert rc == 0, raw
        assert os.path.isdir(os.path.join(out, "bsrel_rev1")), "反斜杠相对路径交付位未生成"
        # 同一路径字段改成盘符绝对路径，必须仍拒收。
        obj = json.load(io.open(rep4, encoding="utf-8"))
        obj["draft"]["path"] = os.path.join(EX, "文字稿.md")
        io.open(rep4, "w", encoding="utf-8", newline="\n").write(
            json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
        args[7] = "abs"
        rc, obj, raw = run(args)
        assert rc == 2 and "E_DELIVER_GATE_REPORT_UNREDACTED" in raw, raw
        assert not os.path.exists(os.path.join(out, "abs_rev1")), "绝对路径应拒收"

    def test_slack_over_max():
        # 217 刀一（P0-01）：自洽伪绿——报告自称 natural=100、slack=1600，
        # 超过报告声明的 slack_max=100，deliver 必须拒收且不建交付位。
        src5 = os.path.join(tmp, "src5")
        os.makedirs(src5)
        for name in ("fig.html", "fig.png", "pair.json", "gate-report.json"):
            shutil.copyfile(os.path.join(src, name), os.path.join(src5, name))
        rep5 = os.path.join(src5, "gate-report.json")
        rp5 = json.load(io.open(rep5, encoding="utf-8"))
        rp5["natural_height"] = 100
        rp5["probe"]["samples"] = [100, 100, 100]
        io.open(rep5, "w", encoding="utf-8", newline="\n").write(
            json.dumps(rp5, ensure_ascii=False, indent=2) + "\n")
        rc, obj, raw = run(["deliver", os.path.join(src5, "fig.html"),
                            os.path.join(src5, "fig.png"), rep5,
                            "--to", out, "--name", "overslack"])
        assert rc == 2, raw
        assert "E_PAIR_MISMATCH" in raw and "超上限" in raw, raw
        assert "slack_max" in raw, "错误信息应带 slack_max 读数：" + raw
        assert not os.path.exists(os.path.join(out, "overslack_rev1")), \
            "超上限不应生成交付位"


    case("成功交付：树／sums／双单／pair 原字节", test_success)
    case("同名再交付：自动 rev+1", test_auto_rev)
    case("显式 --rev 撞已有：exit 2", test_rev_collision)
    case("红报告拒收：E_DELIVER_REPORT_NOT_GREEN", test_red_report)
    case("篡改 HTML：报告过期或 pair 不符", test_tampered_html)
    case("缺 gate-report：E_DELIVER_SOURCE_MISSING", test_missing_report)
    case("中文／空格目标目录可交付", test_cn_space_dir)
    case("--redact：双单无绝对路径", test_redact)
    case("可选件缺省：not_delivered 写明", test_optional_missing)
    case("report --out 拒绝覆盖受保护件", test_out_protected)
    case("硬链接别名同样拒写", test_hardlink_alias)
    case("pair 缺 bytes：E_PAIR_MISMATCH", test_pair_bytes_missing)
    case("交付单复跑落实际值", test_md_actual)
    case("report --verify 抓改字节＋可重生成", test_verify_tamper)
    case("_first_fail_code 统一取码（纯中文回落 rc）", test_first_fail_code)
    case("反斜杠相对路径不误报＋绝对路径仍拒收", test_backslash_relative)

    def _fresh_src(tag):
        """4B-2 O-5 夹具：独立 srcN＋现跑该目录自己的 gate/2 绿报告（inputs 与实际字节对平）。"""
        d = os.path.join(tmp, tag)
        os.makedirs(d)
        for name in ("fig.html", "fig.png", "pair.json"):
            shutil.copyfile(os.path.join(EX, name), os.path.join(d, name))
        rp = os.path.join(d, "gate-report.json")
        rc2, obj2, raw2 = run(["gate", os.path.join(d, "fig.png"), os.path.join(d, "fig.html"),
                               "--lang=cn", "--canvas=2400x1700",
                               "--pair", os.path.join(d, "pair.json"),
                               "--report", rp, "--redact"], cwd=d)
        assert rc2 == 0, raw2
        return d, os.path.join(d, "fig.html"), os.path.join(d, "fig.png"), rp

    def _fresh_full_src(tag):
        d = os.path.join(tmp, tag)
        os.makedirs(d)
        for name in ("fig.html", "fig.png", "pair.json", "文字稿.md",
                     "terms.json", "draft-lock.json", "确认来源.json"):
            shutil.copyfile(os.path.join(EX, name), os.path.join(d, name))
        rp = os.path.join(d, "gate-report.json")
        rc2, obj2, raw2 = run(["gate", os.path.join(d, "fig.png"),
                               os.path.join(d, "fig.html"),
                               "--lang=cn", "--canvas=2400x1700",
                               "--pair", os.path.join(d, "pair.json"),
                               "--draft", os.path.join(d, "文字稿.md"),
                               "--draft-lock", os.path.join(d, "draft-lock.json"),
                               "--terms", os.path.join(d, "terms.json"),
                               "--report", rp, "--redact"], cwd=d)
        assert rc2 == 0, raw2
        return d, os.path.join(d, "fig.html"), os.path.join(d, "fig.png"), rp

    def _inproc(fn):
        """进程内调 deliver_main：捕获 stderr 里的结构化错误行。"""
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rcv = fn()
        return rcv, err.getvalue()

    def test_toctou_source_changed():
        # 4B-2 O-5（独立复核返工一）：统一注入点 _sha_file——初核对 fig.html 算完 hash 后
        # 立刻往磁盘那份追加一个字节（模拟外部在初核→写盘的窗口内改写）。
        # 新码：最终持有读拿到改后字节 → 与报告不符 → source_changed rc=1，不建交付位。
        d6, html6, png6, rep6 = _fresh_src("src6")
        sys.path.insert(0, ROOT)
        import inspect
        import paperflow as pf
        # 4C-3：注入点随 4C-3 改名——只打 html 的 pre-read（`html_raw = _read_bytes_capped(html)`）。
        # pre-read 返回旧字节（初核用 pre 旧哈希仍过），held 再读发现 source_changed。
        _sl, _start = inspect.getsourcelines(pf._deliver_main_impl)
        _tgt = None
        for _k, _line in enumerate(_sl):
            if _line.strip() == "html_raw = _read_bytes_capped(html)":
                _tgt = _start + _k
                break
        assert _tgt, "html pre-read 的 _read_bytes_capped 行找不到"
        orig_read = pf._read_bytes_capped
        state = {"done": False}

        def wrapped(p, *a, **k):
            data = orig_read(p, *a, **k)
            f = sys._getframe(1)
            if (not state["done"] and os.path.basename(p) == "fig.html"
                    and f.f_code is pf._deliver_main_impl.__code__
                    and f.f_lineno == _tgt):
                state["done"] = True
                with io.open(p, "ab") as fh:
                    fh.write(b"x")      # pre-read 返回后立刻改盘：注入落在 pre→held 之间
            return data

        pf._read_bytes_capped = wrapped
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                html6, png6, rep6, to_dir=out, name="toctou", no_recheck=True))
        finally:
            pf._read_bytes_capped = orig_read
        assert rcv == 1, (rcv, blob)
        assert "E_DELIVER_INPUT_MISMATCH" in blob, blob
        assert "detail=source_changed" in blob, blob
        assert "role=html" in blob, blob
        assert not os.path.exists(os.path.join(out, "toctou_rev1")), "交付位不应生成"
        # 运行时计数（同一 case 附加，不另计条）：恢复原字节后正常交付一次，
        # 断言每个非报告 role 的 _read_bytes 恰 1 次、gate-report.json 0 次。
        shutil.copyfile(os.path.join(EX, "fig.html"), html6)
        calls = {}
        orig_read2 = pf._read_bytes_capped

        def counting(p, *a, **k):
            b = os.path.basename(p)
            calls[b] = calls.get(b, 0) + 1
            return orig_read2(p, *a, **k)

        pf._read_bytes_capped = counting
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                html6, png6, rep6, to_dir=out, name="counted", no_recheck=True))
        finally:
            pf._read_bytes_capped = orig_read2
        assert rcv == 0, blob
        assert calls.get("gate-report.json", 0) == 1, calls
        for b in ("fig.html", "fig.png", "pair.json"):
            assert calls.get(b) == 2, calls
        assert set(calls) <= {"gate-report.json", "fig.html", "fig.png", "pair.json"}, calls

    def test_report_snapshot():
        # 4B-2 O-5（独立复核返工二）：默认 recheck。monkeypatch _deliver_recheck_verdict——
        # 在报告读入之后、recheck 之前改写磁盘上的 report_json；recheck 用已解析 rep，
        # 新码交付位 gate-report.json 必须仍逐字节 == 原 rep_raw（sha 与 bytes 双等）。
        d7, html7, png7, rep7 = _fresh_src("src7")
        raw_before = io.open(rep7, "rb").read()
        sys.path.insert(0, ROOT)
        import paperflow as pf
        orig_rv = pf._deliver_recheck_verdict

        def wrapped(*a, **k):
            with io.open(rep7, "ab") as f:      # 报告读入后、recheck 前改盘
                f.write(b" ")
            return orig_rv(*a, **k)

        pf._deliver_recheck_verdict = wrapped
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                html7, png7, rep7, to_dir=out, name="snap"))
        finally:
            pf._deliver_recheck_verdict = orig_rv
        assert rcv == 0, blob
        dd = os.path.join(out, "snap_rev1")
        gb = io.open(os.path.join(dd, "gate-report.json"), "rb").read()
        assert hashlib.sha256(gb).hexdigest() == hashlib.sha256(raw_before).hexdigest(),             "交付位报告 sha 不等于原 rep_raw"
        assert len(gb) == len(raw_before), "交付位报告 bytes 不等于原 rep_raw"
        dj = json.load(io.open(os.path.join(dd, "delivery.json"), encoding="utf-8"))
        names = [f["path"] for f in dj["files"]]
        assert "gate-report.json" in names, names
        assert all(rep7 not in (f.get("path") or "") for f in dj["files"]), names
        sums = io.open(os.path.join(dd, "SHA256SUMS.txt"), encoding="utf-8").read()
        assert rep7 not in sums, "SUMS 带出源报告路径"

    def test_source_unreadable():
        # 4B-2 O-5：最终持有读抛 OSError → detail=source_unreadable（与 source_changed 分开处置）。
        d8, html8, png8, rep8 = _fresh_src("src8")
        sys.path.insert(0, ROOT)
        import inspect
        import paperflow as pf
        # 4C-3：只在 held loop 的 `data = _read_bytes_capped(path)` 抛——pre-read 不抛，
        # 避免把「初核读失败」误当 held 读失败。
        _sl8, _st8 = inspect.getsourcelines(pf._deliver_main_impl)
        _tgt8 = None
        for _k8, _ln8 in enumerate(_sl8):
            if _ln8.strip() == "data = _read_bytes_capped(path)":
                _tgt8 = _st8 + _k8
                break
        assert _tgt8, "held loop 的 _read_bytes_capped 行找不到"
        orig_read = pf._read_bytes_capped

        def boom(p, *a, **k):
            f = sys._getframe(1)
            if (os.path.basename(p) == "fig.html"
                    and f.f_code is pf._deliver_main_impl.__code__ and f.f_lineno == _tgt8):
                raise OSError("模拟读失败（doc 侧注入）")
            return orig_read(p, *a, **k)

        pf._read_bytes_capped = boom
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                html8, png8, rep8, to_dir=out, name="unread", no_recheck=True))
        finally:
            pf._read_bytes_capped = orig_read
        assert rcv == 1, (rcv, blob)
        assert "E_DELIVER_INPUT_MISMATCH" in blob, blob
        assert "detail=source_unreadable" in blob, blob
        assert not os.path.exists(os.path.join(out, "unread_rev1")), "交付位不应生成"

    case("slack 超上限伪绿：E_PAIR_MISMATCH 拒收", test_slack_over_max)
    case("换源拒收：初核后改盘 → detail=source_changed（4B-2 O-5）", test_toctou_source_changed)
    case("报告快照：报告读后被改写仍交付 rep_raw（4B-2 O-5）", test_report_snapshot)

    def test_c06_lock_uses_held():
        # 4B-2 补件 G17：C06 必须解析 held 的锁字节。夹具：锁内 path=wrong.md（sha／bytes／
        # content_chars／confirmation 仍与 draft 同字节）→ gate 不核锁内 path，仍绿；
        # held 读完锁后把磁盘锁的 path 改回「文字稿.md」（只改盘、不改返回值）——
        # 新码用 held 旧锁 → basename 不符 → E_DELIVER_LOCK_PATH rc=1、无交付位；
        # 旧码（919bffea）读新锁过检、交付位却是 held 旧锁（path=wrong.md）。
        d9 = os.path.join(tmp, "src9")
        os.makedirs(d9)
        for name in ("fig.html", "fig.png", "pair.json", "文字稿.md",
                     "确认来源.json", "draft-lock.json"):
            shutil.copyfile(os.path.join(EX, name), os.path.join(d9, name))
        lock9 = os.path.join(d9, "draft-lock.json")
        lo = json.load(io.open(lock9, encoding="utf-8"))
        lo["path"] = "wrong.md"          # 与交付 draft 的 basename 不一致；其余字段不动
        io.open(lock9, "w", encoding="utf-8", newline="\n").write(
            json.dumps(lo, ensure_ascii=False, indent=2) + "\n")
        rep9 = os.path.join(d9, "gate-report.json")
        rc9, _, raw9 = run(["gate", os.path.join(d9, "fig.png"), os.path.join(d9, "fig.html"),
                            "--lang=cn", "--canvas=2400x1700",
                            "--pair", os.path.join(d9, "pair.json"),
                            "--draft", os.path.join(d9, "文字稿.md"),
                            "--draft-lock", lock9,
                            "--report", rep9, "--redact"], cwd=d9)
        # 首跑红教训：gate 不认 --confirm（它是 deliver 侧参数），锁的 confirmation 由锁自述核；
        # 故 gate 调用只带 --draft／--draft-lock（同 main 里的 gate 用法）。
        assert rc9 == 0, "锁 path=wrong.md 时 gate 应仍绿（gate 不核锁内 path）：" + raw9
        sys.path.insert(0, ROOT)
        import inspect
        import paperflow as pf
        _sl9, _st9 = inspect.getsourcelines(pf._deliver_main_impl)
        _tgt9 = None
        for _k9, _ln9 in enumerate(_sl9):
            if _ln9.strip() == "data = _read_bytes_capped(path)":
                _tgt9 = _st9 + _k9
                break
        assert _tgt9, "held loop 的 _read_bytes_capped 行找不到"
        orig_read9 = pf._read_bytes_capped
        state9 = {"done": False}

        def inject9(p, *a, **k):
            data = orig_read9(p, *a, **k)
            f = sys._getframe(1)
            if (not state9["done"] and os.path.basename(p) == "draft-lock.json"
                    and f.f_code is pf._deliver_main_impl.__code__ and f.f_lineno == _tgt9):
                state9["done"] = True
                o2 = json.load(io.open(lock9, encoding="utf-8"))
                o2["path"] = "文字稿.md"   # held 读完锁后改盘：只改盘，不改返回值
                io.open(lock9, "w", encoding="utf-8", newline="\n").write(
                    json.dumps(o2, ensure_ascii=False, indent=2) + "\n")
            return data

        pf._read_bytes_capped = inject9
        err9 = io.StringIO()
        try:
            with contextlib.redirect_stderr(err9):
                rcv9 = pf.deliver_main(os.path.join(d9, "fig.html"), os.path.join(d9, "fig.png"), rep9,
                                       to_dir=out, name="lockheld", no_recheck=True,
                                       draft=os.path.join(d9, "文字稿.md"),
                                       draft_lock=lock9,
                                       confirm=os.path.join(d9, "确认来源.json"))
        finally:
            pf._read_bytes_capped = orig_read9
        blob9 = err9.getvalue()
        assert rcv9 == 1, (rcv9, blob9)
        assert "E_DELIVER_LOCK_PATH" in blob9, blob9
        assert not os.path.exists(os.path.join(out, "lockheld_rev1")), "交付位不应生成"

    case("读失败：detail=source_unreadable（4B-2 O-5）", test_source_unreadable)

    def test_capped_helpers():
        # 4C-3 G18：有界 helper 边界——等于上限通过，上限+1 拒；常量 32 MiB。
        sys.path.insert(0, ROOT)
        import paperflow as pf
        p = os.path.join(tmp, "cap1024.bin")
        io.open(p, "wb").write(b"a" * 1024)
        assert len(pf._read_bytes_capped(p, 1024)) == 1024
        try:
            pf._read_bytes_capped(p, 1023)
            raise AssertionError("_read_bytes_capped(1023) 未抛 _DeliverInputTooLarge")
        except pf._DeliverInputTooLarge:
            pass
        h, n = pf._sha_file_capped(p, 1024)
        assert (h, n) == (hashlib.sha256(b"a" * 1024).hexdigest(), 1024)
        try:
            pf._sha_file_capped(p, 1023)
            raise AssertionError("_sha_file_capped(1023) 未抛 _DeliverInputTooLarge")
        except pf._DeliverInputTooLarge:
            pass
        assert pf.DELIVER_MAX_SINGLE_BYTES == 32 * 1024 * 1024

    def test_report_too_large():
        # 4C-3 G19：报告超限先于 REPORT_STALE 与 recheck。默认 recheck（不传 no_recheck）。
        d19, html19, png19, rep19 = _fresh_src("src19")
        sys.path.insert(0, ROOT)
        import paperflow as pf
        old_limit = pf.DELIVER_MAX_SINGLE_BYTES
        pf.DELIVER_MAX_SINGLE_BYTES = 1024
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                html19, png19, rep19, to_dir=out, name="bigrep"))
        finally:
            pf.DELIVER_MAX_SINGLE_BYTES = old_limit
        assert rcv == 2, (rcv, blob)
        assert "E_DELIVER_INPUT_TOO_LARGE" in blob, blob
        assert "detail=single_file" in blob and "role=gate-report" in blob, blob
        assert "E_DELIVER_REPORT_STALE" not in blob, blob
        assert not os.path.exists(os.path.join(out, "bigrep_rev1")), "交付位不应生成"
        assert ABS_RE.search(blob) is None, blob

    def test_pair_raw_and_oversize():
        # 4C-3 G20（独立复核 R4）：Scenario A raw 入参＋draft 超限；Scenario B pair 超限。
        d20, html20, png20, rep20 = _fresh_full_src("src20")
        sys.path.insert(0, ROOT)
        import paperflow as pf
        draft20 = os.path.join(d20, "文字稿.md")
        lock20 = os.path.join(d20, "draft-lock.json")
        confirm20 = os.path.join(d20, "确认来源.json")
        old_limit = pf.DELIVER_MAX_SINGLE_BYTES
        orig_pair = pf._check_pair_for_delivery
        orig_val = pf._validate_pair
        # Scenario A：上限 350,000；draft 撑到 400,000
        big_draft = os.path.join(d20, "draft_big.md")
        base = io.open(draft20, "rb").read()
        assert 400000 > len(base)
        io.open(big_draft, "wb").write(base + b" " * (400000 - len(base)))
        assert os.path.getsize(big_draft) == 400000
        pf.DELIVER_MAX_SINGLE_BYTES = 350000
        seen = {"pair": None, "val": None}

        def spy_pair(*a, **k):
            seen["pair"] = (k.get("raw_html"), k.get("raw_png"), k.get("raw_pair"))
            return orig_pair(*a, **k)

        def spy_val(*a, **k):
            seen["val"] = (k.get("raw_html"), k.get("raw_png"), k.get("raw_pair"))
            return orig_val(*a, **k)

        pf._check_pair_for_delivery = spy_pair
        pf._validate_pair = spy_val
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                html20, png20, rep20, to_dir=out, name="bigdraft", no_recheck=True,
                draft=big_draft, draft_lock=lock20, confirm=confirm20))
        finally:
            pf._check_pair_for_delivery = orig_pair
            pf._validate_pair = orig_val
        assert rcv == 2, (rcv, blob)
        assert "E_DELIVER_INPUT_TOO_LARGE" in blob and "role=draft" in blob, blob
        assert not os.path.exists(os.path.join(out, "bigdraft_rev1")), "交付位不应生成"
        assert seen["pair"] and all(x is not None for x in seen["pair"]), ("pair 层未收到 raw", seen)
        assert seen["val"] and all(x is not None for x in seen["val"]), ("_validate_pair 未收到 raw", seen)
        # Scenario B：同一上限；pair 撑到 400,000，pre-read 拒、pair 校验不被调用
        pj = json.load(io.open(os.path.join(d20, "pair.json"), encoding="utf-8"))
        pj["_pad"] = "x" * 400000
        big_pair = png20 + ".pair.json"
        io.open(big_pair, "w", encoding="utf-8", newline="\n").write(
            json.dumps(pj, ensure_ascii=False) + "\n")
        assert os.path.getsize(big_pair) > 350000
        calls20 = {"n": 0}

        def spy_pair2(*a, **k):
            calls20["n"] += 1
            return orig_pair(*a, **k)

        pf._check_pair_for_delivery = spy_pair2
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                html20, png20, rep20, to_dir=out, name="bigpair", no_recheck=True))
        finally:
            pf._check_pair_for_delivery = orig_pair
            pf.DELIVER_MAX_SINGLE_BYTES = old_limit
        assert rcv == 2, (rcv, blob)
        assert "E_DELIVER_INPUT_TOO_LARGE" in blob and "role=pair" in blob, blob
        assert calls20["n"] == 0, ("pair pre-read 已拒，pair 校验不应被调用", calls20)
        assert not os.path.exists(os.path.join(out, "bigpair_rev1")), "交付位不应生成"

    def test_html_png_oversize():
        # 4C-3 G21（独立复核 R4）：Scenario A png 超限；Scenario B html 撑大后超限。
        d21, html21, png21, rep21 = _fresh_src("src21")
        sys.path.insert(0, ROOT)
        import paperflow as pf
        old_limit = pf.DELIVER_MAX_SINGLE_BYTES
        orig_pair = pf._check_pair_for_delivery
        calls21 = {"n": 0}

        def spy_pair21(*a, **k):
            calls21["n"] += 1
            return orig_pair(*a, **k)

        pf.DELIVER_MAX_SINGLE_BYTES = 100000
        pf._check_pair_for_delivery = spy_pair21
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                html21, png21, rep21, to_dir=out, name="bigpng", no_recheck=True))
        finally:
            pf._check_pair_for_delivery = orig_pair
            pf.DELIVER_MAX_SINGLE_BYTES = old_limit
        assert rcv == 2, (rcv, blob)
        assert "E_DELIVER_INPUT_TOO_LARGE" in blob and "role=png" in blob, blob
        assert calls21["n"] == 0, ("png pre-read 已拒，pair 校验不应被调用", calls21)
        assert not os.path.exists(os.path.join(out, "bigpng_rev1")), "交付位不应生成"
        # Scenario B：html 撑到 20,000 B，上限 15,000（报告约 1 万 B 过）
        big_html = os.path.join(d21, "big.html")
        hb = io.open(html21, "rb").read()
        assert 20000 > len(hb)
        io.open(big_html, "wb").write(hb + b"\n<!-- pad -->" + b" " * (20000 - len(hb) - 13))
        assert os.path.getsize(big_html) == 20000
        pf.DELIVER_MAX_SINGLE_BYTES = 15000
        try:
            rcv, blob = _inproc(lambda: pf.deliver_main(
                big_html, png21, rep21, to_dir=out, name="bightml", no_recheck=True))
        finally:
            pf.DELIVER_MAX_SINGLE_BYTES = old_limit
        assert rcv == 2, (rcv, blob)
        assert "E_DELIVER_INPUT_TOO_LARGE" in blob and "role=html" in blob, blob
        assert not os.path.exists(os.path.join(out, "bightml_rev1")), "交付位不应生成"

    def verify_control_oversize():
        # 4C-4：report --verify 控制件两条。delivery.json 超限（上限=自身-1）；
        # SHA256SUMS 撑到 33 MiB＋1（默认上限）——_sums_check 先读 sums 再逐行，
        # 超限先报 role=SHA256SUMS，不是缺行／多行（先尺寸后内容）。verify 只读不写。
        d = os.path.join(out, "demo_rev1")
        dj = os.path.join(d, "delivery.json")
        before = io.open(dj, "rb").read()
        sys.path.insert(0, ROOT)
        import paperflow as pf
        old_limit = pf.DELIVER_MAX_SINGLE_BYTES
        try:
            pf.DELIVER_MAX_SINGLE_BYTES = os.path.getsize(dj) - 1
            rcv, blob = _inproc(lambda: pf.report_main(dj, verify_files=True))
            assert rcv == 2, (rcv, blob)
            assert "E_DELIVER_INPUT_TOO_LARGE" in blob and "detail=single_file" in blob, blob
            assert "role=delivery.json" in blob, blob
            assert "E_DELIVER_COPY" not in blob, blob
            assert ABS_RE.search(blob) is None, blob
            sums = os.path.join(d, "SHA256SUMS.txt")
            orig = io.open(sums, "rb").read()
            pf.DELIVER_MAX_SINGLE_BYTES = 32 * 1024 * 1024
            try:
                io.open(sums, "wb").write(b"x" * (33 * 1024 * 1024 + 1))
                rcv, blob = _inproc(lambda: pf.report_main(dj, verify_files=True))
            finally:
                io.open(sums, "wb").write(orig)
            assert rcv == 2, (rcv, blob)
            assert "role=SHA256SUMS" in blob, blob
            assert "E_DELIVER_COPY" not in blob, blob
            assert ABS_RE.search(blob) is None, blob
            assert io.open(sums, "rb").read() == orig, "SHA256SUMS.txt 应恢复原文"
            assert io.open(dj, "rb").read() == before, "verify 不许改 delivery.json"
        finally:
            pf.DELIVER_MAX_SINGLE_BYTES = old_limit

    def verify_payload_oversize():
        # 4C-4：report --verify 交付件两条。B1 gate-report 超限（上限 12,000：delivery.json
        # 约 1.9KB 过、gate-report 12,459 超）——若 digest 不在逐件 loop 前受保护，
        # 会被逐件 role=png 掩掉，role=gate-report 即证据。B2 png 超限（上限 15,000：
        # gate-report 12,459 过、html 6,581 过、png 331,907 超）——逐件 capped 哈希。
        d = os.path.join(out, "demo_rev1")
        dj = os.path.join(d, "delivery.json")
        before = io.open(dj, "rb").read()
        sys.path.insert(0, ROOT)
        import paperflow as pf
        old_limit = pf.DELIVER_MAX_SINGLE_BYTES
        try:
            pf.DELIVER_MAX_SINGLE_BYTES = 12000
            rcv, blob = _inproc(lambda: pf.report_main(dj, verify_files=True))
            assert rcv == 2, (rcv, blob)
            assert "E_DELIVER_INPUT_TOO_LARGE" in blob and "role=gate-report" in blob, blob
            assert "role=png" not in blob, blob
            assert ABS_RE.search(blob) is None, blob
            pf.DELIVER_MAX_SINGLE_BYTES = 15000
            rcv, blob = _inproc(lambda: pf.report_main(dj, verify_files=True))
            assert rcv == 2, (rcv, blob)
            assert "E_DELIVER_INPUT_TOO_LARGE" in blob and "role=png" in blob, blob
            assert "role=gate-report" not in blob, blob
            assert ABS_RE.search(blob) is None, blob
            assert io.open(dj, "rb").read() == before, "verify 不许改 delivery.json"
        finally:
            pf.DELIVER_MAX_SINGLE_BYTES = old_limit


    case("C06 锁校验用 held 字节（4B-2 补件 G17）", test_c06_lock_uses_held)
    case("有界 helper 边界（32 MiB 常量＋limit+1）", test_capped_helpers)
    case("报告超限：E_DELIVER_INPUT_TOO_LARGE role=gate-report", test_report_too_large)
    case("pair 校验 raw 入参＋draft/pair 超限", test_pair_raw_and_oversize)
    case("html/png 超限：role=html／role=png", test_html_png_oversize)
    case("verify 控制件超限：delivery.json／SHA256SUMS（先尺寸后内容）", verify_control_oversize)
    case("verify 交付件超限：gate-report（digest 先受保护）／png", verify_payload_oversize)

    for st, name, detail in results:
        print("%s  %-40s%s" % (st, name, ("｜" + detail) if detail else ""))
    print("\ndeliver 检查 %d/%d ｜ 中间件 %s" % (ok, total, tmp))
    print("总体判定：%s deliver 检查 %d/%d" % ("PASS" if ok == total else "FAIL", ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())