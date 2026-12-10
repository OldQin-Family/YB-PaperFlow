# -*- coding: utf-8 -*-
"""0.4.2 控制台检查回归：gate 标准输出默认仍转义，--no-ascii 直出中文；
报告与结果不受开关影响；--redact／--no-ascii／--json 是全命令公共布尔开关，
14 个模式都接受、不报“未知参数”；--redact 对全部子命令的失败出口与报告生效
（#30–#33，见各组脱敏用例）。"""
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
CASES = os.path.join(ROOT, "regression", "cases")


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
    return p.returncode, obj, out, err


def _tmp(prefix):
    """DOC-3：建临时目录并登记退出清理，跑完不留垃圾。"""
    d = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def main():
    tmp = _tmp("paperflow_console_")
    html = os.path.join(EX, "fig.html")
    png = os.path.join(EX, "fig.png")
    pair = os.path.join(EX, "pair.json")
    draft = os.path.join(EX, "文字稿.md")
    lock = os.path.join(EX, "draft-lock.json")
    terms = os.path.join(EX, "terms.json")
    gate_args = ["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                 "--pair", pair, "--draft", draft, "--draft-lock", lock,
                 "--terms", terms]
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

    def gate_default():
        report = os.path.join(tmp, "default.json")
        rc, obj, out, err = run(gate_args + ["--report", report])
        assert rc == 0, out + err
        assert obj and obj["ok"] is True, out + err
        assert "\\u" in out, "默认输出应保留 \\uXXXX 转义"
        assert "术语跨张一致" not in out, "默认输出不应出现中文原字"

    def gate_no_ascii():
        report = os.path.join(tmp, "noascii.json")
        rc, obj, out, err = run(gate_args + ["--report", report, "--no-ascii"])
        assert rc == 0, out + err
        assert obj and obj["ok"] is True, out + err
        assert "术语跨张一致" in out, "--no-ascii 输出应有中文原字"
        assert "\\u672f" not in out, "--no-ascii 输出不应再有该字转义"

    def same_params_same_report():
        report_a = os.path.join(tmp, "same-a.json")
        report_b = os.path.join(tmp, "same-b.json")
        rc_a, obj_a, out_a, err_a = run(gate_args + ["--report", report_a])
        rc_b, obj_b, out_b, err_b = run(gate_args + ["--report", report_b,
                                                       "--no-ascii"])
        assert rc_a == 0 and rc_b == 0, out_a + err_a + out_b + err_b
        assert obj_a == obj_b, "两种输出的 JSON 对象不一致"
        assert obj_a.get("fails") == [], out_a
        a = io.open(report_a, "rb").read()
        b = io.open(report_b, "rb").read()
        assert a == b, "两份 --report 文件不一致（报告不应受开关影响）"

    def probe_accepts_public():
        rc0, obj0, out0, err0 = run(["probe", html])
        rc1, obj1, out1, err1 = run(["probe", html, "--no-ascii", "--json"])
        assert rc0 == 0 and rc1 == 0, out0 + err0 + out1 + err1
        assert obj0 == obj1, "--no-ascii/--json 改变了 probe 的 JSON 对象"
        assert out0 == out1, "--no-ascii/--json 改变了 probe 的 stdout"

        rc2, obj2, out2, err2 = run(["probe", html, "--redact"])
        assert rc2 == 0, out2 + err2
        assert obj2 and obj2.get("ok") is True, out2 + err2
        assert obj2.get("workdir") == "<workdir>", "probe --redact 未按既有口径脱敏 workdir"

    def public_flags_all_modes():
        need = {"probe": 1, "render": 2, "gate": 2, "build": 2, "deliver": 3,
                "report": 1, "draft-lock": 1, "terms-check": 1,
                "material-plan": 1, "draft-check": 2, "link": 1,
                "png-meta": 1, "doctor": 0, "cold-start": 0}
        for mode, n in need.items():
            pos = ["x"] * (n - 1 if n > 0 else 1)
            rc, obj, out, err = run([mode] + pos + ["--redact", "--no-ascii", "--json"])
            assert rc == 2, "%s 应因 arity rc=2，实为 %s" % (mode, rc)
            assert obj and obj.get("error", "").startswith("E_CLI_ARITY"), out + err
            assert "未知参数" not in (out + err), "%s 把公共开关当成未知参数" % mode

    def unknown_still_rejected():
        rc, obj, out, err = run(["cold-start", "--bogus"])
        assert rc == 2, out + err
        assert obj and "未知参数 --bogus" in obj.get("error", ""), out + err

    # ── #29 P1-D：gate 预检早退也要把真错写进 --report（与缺件路径同模式）──
    bad_mixed = os.path.join(tmp, "draft_mixed.md")
    io.open(bad_mixed, "w", encoding="utf-8").write(
        "第一行正常内容，讲的是流程。\n\n红笔：把这个说法加粗一下。\n")
    bad_schema = os.path.join(tmp, "terms_no_schema.json")
    io.open(bad_schema, "w", encoding="utf-8").write(
        '{"terms": [{"preferred": "回归", "forbidden": ["回归测试"]}]}')
    bad_overlap = os.path.join(tmp, "terms_overlap.json")
    io.open(bad_overlap, "w", encoding="utf-8").write(
        '{"schema": "yb-paperflow-terms/1", "terms": ['
        '{"preferred": "回归", "forbidden": ["回归测试"]}]}')

    def early_report(name, extra, expect_sub):
        """早退公共：report 必写真错（error／fails 同文），fails_view 同序同长。"""
        report = os.path.join(tmp, "early_" + name + ".json")
        rc, obj, out, err = run(["gate", png, html, "--lang=cn",
                                 "--canvas=2400x1700", "--pair", pair]
                                + extra + ["--report", report])
        assert rc == 2, out + err
        rep = json.loads(io.open(report, encoding="utf-8").read())
        dump = json.dumps(rep, ensure_ascii=False)[:400]
        assert expect_sub in rep.get("error", ""), dump
        assert rep.get("fails") == [rep.get("error")], dump
        fv = rep.get("fails_view") or []
        assert len(fv) == 1 and fv[0].get("raw") == rep.get("error"), dump
        return rep

    def early_plan_no_draft():
        rep = early_report("plan_no_draft",
                           ["--material-plan", os.path.join(tmp, "nope_plan.json")],
                           "必须和 --draft 一起用")
        assert rep["fails_view"][0].get("code") is None, "CLI 用法错 code 应为 null"

    def early_draft_unreadable():
        rep = early_report("draft_unreadable",
                           ["--draft", os.path.join(tmp, "nope_draft.md")],
                           "E_PAIR_MISMATCH detail=draft_unreadable")
        assert rep["fails_view"][0].get("code") == "E_PAIR_MISMATCH"
        assert rep["fails_view"][0].get("advice"), "E_PAIR_MISMATCH 应有 advice"

    def early_draft_mixed():
        rep = early_report("draft_mixed", ["--draft", bad_mixed],
                           "E_DRAFT_MATERIAL_MIXED")
        # 全角冒号连写取码由 29-P2-A 的 _fail_code 提供（29-D 落刀时暂缓本断言）。
        assert rep["fails_view"][0].get("code") == "E_DRAFT_MATERIAL_MIXED"
        assert rep["fails_view"][0].get("advice"), "E_DRAFT_MATERIAL_MIXED 应有 advice"

    def early_lock_no_draft():
        rep = early_report("lock_no_draft",
                           ["--draft-lock", os.path.join(tmp, "nope_lock.json")],
                           "必须和 --draft 一起用")
        assert rep["fails_view"][0].get("code") is None, "CLI 用法错 code 应为 null"

    def early_terms_no_draft():
        rep = early_report("terms_no_draft",
                           ["--terms", os.path.join(tmp, "nope_terms.json")],
                           "必须和 --draft 一起用")
        assert rep["fails_view"][0].get("code") is None, "CLI 用法错 code 应为 null"

    def early_terms_schema():
        rep = early_report("terms_schema", ["--draft", draft, "--terms", bad_schema],
                           "E_TERMS detail=terms_schema")
        assert rep["fails_view"][0].get("code") == "E_TERMS"
        assert rep["fails_view"][0].get("advice"), "E_TERMS 应有 advice"

    def early_terms_overlap():
        rep = early_report("terms_overlap", ["--draft", draft, "--terms", bad_overlap],
                           "E_TERMS detail=terms_overlap")
        assert rep["fails_view"][0].get("code") == "E_TERMS"
        assert rep["fails_view"][0].get("advice"), "E_TERMS 应有 advice"

    def deliver_rejects_early_report():
        """早退报告（ok=false）交付被拒，且判词透出真因（不再是占位码）。
        注：早退报告在 deliver 的绿报告前置校验即被拒，进不到重跑闸；
        故实际拒收码是 E_DELIVER_REPORT_NOT_GREEN，其 detail 里带真错原文。"""
        report = os.path.join(tmp, "early_for_deliver.json")
        rc, obj, out, err = run(["gate", png, html, "--lang=cn",
                                 "--canvas=2400x1700", "--pair", pair,
                                 "--draft", bad_mixed, "--report", report])
        assert rc == 2, out + err
        outdir = os.path.join(tmp, "early_deliver_out")
        os.makedirs(outdir, exist_ok=True)
        rc2, obj2, out2, err2 = run(["deliver", html, png, report,
                                     "--to", outdir, "--name", "early"])
        assert rc2 != 0, out2 + err2
        assert "E_DELIVER_REPORT_NOT_GREEN" in (out2 + err2), out2 + err2
        assert "E_DRAFT_MATERIAL_MIXED" in (out2 + err2), "拒收判词未透出真因：" + out2 + err2

    def early_report_redacted():
        """#30 P1-1／#31 刀 K：--redact 下早退报告与 stderr 不得泄露任何路径主体
        （error／fails／fails_view.raw 同源；除 <workdir>/、<path>/ 外零盘符、
        零反斜杠路径段、零用户名）。"""
        report = os.path.join(tmp, "early_redact.json")
        rc, obj, out, err = run(["gate", png, html, "--lang=cn",
                                 "--canvas=2400x1700", "--pair", pair,
                                 "--draft", os.path.join(tmp, "nope_redact.md"),
                                 "--report", report, "--redact"])
        assert rc == 2, out + err
        data = io.open(report, encoding="utf-8").read()
        rep = json.loads(data)
        assert not re.search(r"[A-Za-z]:[\\/]", data), data[:400]
        # #31 刀 K：#30 在此放宽断言是假绿（盘符没了、`\Users\pc\…` 路径主体整条明文）。
        # 脱敏验收 = 除 <workdir>/、<path>/ 外不得出现任何盘符、反斜杠路径段、用户名。
        assert "<path>/" in data, data[:400]
        assert not re.search(r"(?i)Users|AppData|Program Files|Windows|[\\/]{1,4}pc[\\/]", data), data[:400]
        assert not re.search(r"[\\/]{2,}", data), data[:400]
        assert not re.search(r"[A-Za-z]:[\\/]", err), err
        assert not re.search(r"(?i)Users|AppData", err), err
        assert not re.search(r"[\\/]{2,}", err), err
        assert rep.get("fails") == [rep.get("error")], data[:400]
        assert (rep.get("fails_view") or [{}])[0].get("raw") == rep.get("error"), data[:400]

    def straight_quotes_cn_hint():
        """#30 P2-5：纯中文「直双引号」判词 code=None，advice 走 CN hints。"""
        sq = os.path.join(CASES, "neg_straight_quotes.html")
        report = os.path.join(tmp, "quotes.json")
        rc, obj, out, err = run(["gate", png, sq, "--lang=cn",
                                 "--canvas=2400x1700", "--pair", pair,
                                 "--report", report])
        assert rc == 1, out + err
        rep = json.loads(io.open(report, encoding="utf-8").read())
        fv = rep.get("fails_view") or []
        cn = [x for x in fv if x.get("code") is None]
        assert cn, "fails_view 无 code=None 条目：" + json.dumps(fv, ensure_ascii=False)[:300]
        assert any("双弯引号" in (x.get("advice") or "") for x in cn), \
            json.dumps(fv, ensure_ascii=False)[:300]
        miss = [x for x in fv if x.get("code") is None and not x.get("advice")]
        assert not miss, "code=None 的条目必须带 advice：" + json.dumps(miss, ensure_ascii=False)[:300]


    def cn_hints_cover_all_pure():
        """#7-C：9 项纯中文判词（10 形态）必须全部有 advice 兜底，锁死「新增纯中文判词必须配 hints」。"""
        import importlib.util
        spec = importlib.util.spec_from_file_location("pf7c", G)
        pf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pf)
        raws = [
            "HTML 控制字符 3 个",
            "EN 闸：正文残留汉字 5 处",
            '正文里有 2 处直双引号 " ——句内引用改双弯引号（U+201C/U+201D），撇号 U+2019',
            "CSS 同名类被重复定义：.card ——构件类名要带前缀，抄片段前先 grep",
            "PNG 2400x1700 ≠ 声明画布 2400x2160",
            "内容溢出画布：自然高 1900 > 画布 1700（收 gap／padding／段落间距，别先缩字号）",
            "画布空洞 130px（>slack-max 100）：把差值分进行距、卡内边距、段落间距，别留空洞",
            "单段空白 130px（>100）：空洞集中在第 5>6 块之间；显式间距收到 ≤88 须同步补内容，auto 贴底间距改补内容或降画布，别只收前面间距",
            "外 6px 环墨点 12 个（内容越出画布）",
            "有胶囊折行：胶囊定位与 .foot 不符（检出 3 颗／HTML 4 颗）",
        ]
        fv = pf._gate_fails_view(raws)
        assert len(fv) == len(raws)
        for x in fv:
            assert x["code"] is None, x["raw"]
            assert x["advice"], "纯中文判词无 advice 兜底：" + x["raw"]
            assert not x["pitfalls"].endswith("#错误码总表"), "pitfalls 仍指总章：" + x["raw"]
    # ── #32 刀 O：脱敏缺口族四组（所有用例一律传绝对路径）──
    EX4 = os.path.join(ROOT, "examples", "success_swimlane4")
    ex4_html = os.path.join(EX4, "fig.html")
    ex4_md = os.path.join(EX4, "文字稿.md")
    ex4_terms = os.path.join(EX4, "terms.json")
    ex4_conf = os.path.join(EX4, "确认来源.json")
    ex4_png = os.path.join(EX4, "fig.png")
    nope_png = os.path.join(tmp, "nope.png")

    def _zero_path(text):
        """#32：零路径判据（盘符／Users／用户名／连续反斜杠字符）。
        只用于已解析字段（stdout／stderr 的 JSON 文本、报告件文本）；消息里自带
        转义序列的字节串（如 PNG 签名字节）会被“连续反斜杠”误判，别拿它判那类消息（#33）。"""
        return (not re.search(
            r"(?i)[A-Za-z]:[\\/]|Users|AppData|Program Files|Windows|[\\/]{1,4}pc[\\/]",
            text)
            and not re.search(r"[\\/]{2,}", text))

    def alias_refuse_redacted():
        """#32 刀 O-1：八条别名命令 --redact 下判词逐路径脱敏、恰 2 占位、句子完整；
        不带 --redact 时判词仍含原绝对路径。"""
        cases = [
            ("probe", ["probe", ex4_html, "--report", ex4_html]),
            ("link", ["link", ex4_html, "--report", ex4_html]),
            ("gate", ["gate", nope_png, ex4_html, "--lang=cn", "--canvas=2400x1700",
                      "--report", ex4_html]),
            ("build", ["build", ex4_html, nope_png, "--canvas=2400x1700",
                       "--report", ex4_html]),
            ("draft-check", ["draft-check", ex4_md, ex4_html, "--report", ex4_html]),
            ("draft-lock", ["draft-lock", ex4_md, "--out", ex4_md, "--confirm", "x"]),
            ("terms-check", ["terms-check", ex4_md, "--terms", ex4_terms,
                             "--report", ex4_md]),
            ("render", ["render", ex4_html, ex4_html, "--canvas=2400x1700"]),
        ]
        for name, args in cases:
            rc, obj, out, err = run(args + ["--redact"])
            assert rc == 2, (name, rc, out[:200], err[:300])
            assert out == "", (name, out[:200])
            line = err.strip()
            assert line and "\n" not in line, (name, err[:300])
            try:
                o = json.loads(line)
            except Exception:
                raise AssertionError((name, "stderr 不是单行 JSON：" + err[:300]))
            assert o.get("ok") is False, (name, o)
            e = o.get("error") or ""
            expect = "E_RENDER_PATH_ALIAS" if name == "render" else "E_OUTPUT_PATH_ALIAS"
            assert e.startswith(expect), (name, e[:200])
            cnt = e.count("<path>/") + e.count("<workdir>/")
            assert cnt == 2, (name, cnt, e[:300])
            assert _zero_path(e), (name, e[:300])
            if name == "render":
                # 脱敏补刀（独立复核第 5 点 REVISE）：结构式断言——两个占位与“与 --png”的
                # 相对位置钉死；整句脱敏吞掉半句（只剩 1 个占位却仍以固定尾串收尾）时退红。
                assert re.search(r"--html <path>/\S+ 与 --png <path>/\S+ 指向同一文件；"
                                 r"render 的 html／png／pair／report 必须互异$", e), e[:300]
            else:
                assert ("与输入 --" in e or "与 --" in e), e
                assert e.endswith("指向同一文件；输出必须与任何输入／输出互异"), e
            rc2, obj2, out2, err2 = run(args)
            assert rc2 == 2 and obj2 and obj2.get("ok") is False, (name, err2[:200])
            e2 = obj2.get("error") or ""
            assert ex4_html in e2 or ex4_md in e2, (name, e2[:300])

    def nonredact_stderr_redacted():
        """#32 刀 O-2：四函数 stderr 失败对象 --redact 零路径（文件名保留）；
        不带 --redact 仍带原绝对路径。"""
        nope_html = os.path.join(tmp, "nope32.html")
        nope_md = os.path.join(tmp, "nope32.md")
        cases = [
            ("draft-check", ["draft-check", ex4_md, nope_html], nope_html),
            ("material-plan",
             ["material-plan", nope_md, "--out", os.path.join(tmp, "plan32.json")],
             nope_md),
            ("draft-lock",
             ["draft-lock", nope_md, "--out", os.path.join(tmp, "lock32.json"),
              "--confirm", "x"], nope_md),
            ("terms-check", ["terms-check", nope_md, "--terms", ex4_terms], nope_md),
        ]
        for name, args, target in cases:
            rc, obj, out, err = run(args + ["--redact"])
            assert rc == 2 and obj and obj.get("ok") is False, (name, err[:300])
            e = obj.get("error") or ""
            assert _zero_path(e), (name, e[:300])
            base = os.path.basename(target)
            assert base in e and ("<path>/" + base) in e, (name, e[:300])
            rc2, obj2, out2, err2 = run(args)
            assert rc2 == 2 and obj2 and obj2.get("ok") is False, (name, err2[:200])
            e2 = obj2.get("error") or ""
            # OSError 的 filename 走 repr（单反斜杠在消息里是双反斜杠字符）
            assert target in e2 or target.replace("\\", "\\\\") in e2, (name, e2[:300])

    def success_output_redacted():
        """#32 刀 O-3：成功对象 --redact 零路径、draft.path 保文件名；其余键同基线；
        material-plan 成功 stdout 零绝对路径。"""
        dc_plain = os.path.join(tmp, "dc_plain32.json")
        dc_red = os.path.join(tmp, "dc_red32.json")
        rc0, o0, out0, err0 = run(["draft-check", ex4_md, ex4_html,
                                   "--report", dc_plain])
        assert rc0 == 0, out0 + err0
        rc1, o1, out1, err1 = run(["draft-check", ex4_md, ex4_html,
                                   "--report", dc_red, "--redact"])
        assert rc1 == 0, out1 + err1
        assert _zero_path(out1), out1[:300]
        assert _zero_path(io.open(dc_red, encoding="utf-8").read()), "报告泄路径"
        dp = str((o1.get("draft") or {}).get("path", ""))
        assert dp.startswith("<path>/") and os.path.basename(ex4_md) in dp, dp
        a, b = dict(o0), dict(o1)
        a.pop("draft", None)
        b.pop("draft", None)
        assert a == b, "draft-check 非路径键变了"
        tc_plain = os.path.join(tmp, "tc_plain32.json")
        tc_red = os.path.join(tmp, "tc_red32.json")
        rc0, o0, out0, err0 = run(["terms-check", ex4_md, "--terms", ex4_terms,
                                   "--report", tc_plain])
        assert rc0 == 0, out0 + err0
        rc1, o1, out1, err1 = run(["terms-check", ex4_md, "--terms", ex4_terms,
                                   "--report", tc_red, "--redact"])
        assert rc1 == 0, out1 + err1
        assert _zero_path(out1), out1[:300]
        assert _zero_path(io.open(tc_red, encoding="utf-8").read()), "报告泄路径"
        assert str(o1.get("draft", "")).startswith("<path>/"), o1
        a, b = dict(o0), dict(o1)
        for k in ("draft", "terms"):
            a.pop(k, None)
            b.pop(k, None)
        assert a == b, "terms-check 非路径键变了"
        rc2, o2, out2, err2 = run(["material-plan", ex4_md, "--out",
                                   os.path.join(tmp, "plan32b.json"), "--redact"])
        assert rc2 == 0, out2 + err2
        assert _zero_path(out2), out2[:300]

    def product_untouched():
        """#32 刀 O-4／#33 D-1：锁文件与计划件产物零字节不动；--redact 只影响 stdout。"""
        conf = os.path.join(tmp, "确认来源32.json")
        shutil.copyfile(ex4_conf, conf)
        lock_r = os.path.join(tmp, "lock32_r.json")
        lock_p = os.path.join(tmp, "lock32_p.json")
        rc1, o1, out1, err1 = run(["draft-lock", ex4_md, "--out", lock_r, "--by", "t32",
                                   "--confirm", conf, "--redact"])
        rc2, o2, out2, err2 = run(["draft-lock", ex4_md, "--out", lock_p, "--by", "t32",
                                   "--confirm", conf])
        assert rc1 == 0 and rc2 == 0, out1 + err1 + out2 + err2
        l1 = json.loads(io.open(lock_r, encoding="utf-8").read())
        l2 = json.loads(io.open(lock_p, encoding="utf-8").read())

        def _strip(o):
            o = dict(o)
            o.pop("locked_at", None)
            return o

        assert _strip(l1) == _strip(l2), "两遍锁文件有差异键"
        assert l1.get("path") == ex4_md and l2.get("path") == ex4_md, "锁 path 不是原绝对路径"
        assert _zero_path(out1), "redact 那遍 stdout 有路径"
        assert json.loads(out2).get("path") == ex4_md, "不带 redact 的 stdout 应含原路径"
        # #33 D-1：素材计划件同样是落盘产物——两遍逐字节相等，--redact 不碰产物。
        plan_r = os.path.join(tmp, "plan32_r.json")
        plan_p = os.path.join(tmp, "plan32_p.json")
        rc3, o3, out3, err3 = run(["material-plan", ex4_md, "--out", plan_r, "--redact"])
        rc4, o4, out4, err4 = run(["material-plan", ex4_md, "--out", plan_p])
        assert rc3 == 0 and rc4 == 0, out3 + err3 + out4 + err4
        assert _zero_path(out3), "material-plan redact 那遍 stdout 有路径"
        assert io.open(plan_r, "rb").read() == io.open(plan_p, "rb").read(), \
            "material-plan 计划件两遍不逐字节相等（--redact 动了产物）"

    def other_stderr_redacted():
        """#33 刀 O：#32 四函数之外的 stderr 失败出口与报告写失败出口 --redact 零路径
        （gate 缺件两条与计划读不到、link、render、png-meta、报告写不进四家、
        _trace_dump 落盘失败、main 的 trace 落点检查）；rc 与不带 --redact 时相同；
        不带 --redact 时原绝对路径仍在（反证）。"""
        PH = r"<(?:path|workdir)>/"      # 占位前缀（盘符段脱敏后只剩这一种开头）
        nope_png = os.path.join(tmp, "nope33.png")
        nope_html = os.path.join(tmp, "nope33.html")
        nope_plan = os.path.join(tmp, "nope33_plan.json")
        adir = os.path.join(tmp, "adir33")
        os.makedirs(adir, exist_ok=True)
        nodir = os.path.join(tmp, "nope33_dir", "r.json")
        out_png = os.path.join(tmp, "r33.png")
        conf33 = os.path.join(tmp, "确认来源33.json")
        shutil.copyfile(ex4_conf, conf33)
        g = ["--lang=cn", "--canvas=2400x1700"]

        def one(name, args, rc, needles, rep=None, has_out=False):
            """--redact 跑一遍：rc 同基线；stdout 不多字；stderr 是单行 JSON；
            error 零路径且逐条命中钉子；报告件（如有）零路径、error 与 stderr 同文。"""
            r, o, out, err = run(args + ["--redact"])
            assert r == rc, (name, "rc=%s 应为 %s" % (r, rc), err[:300])
            assert has_out or out == "", (name, out[:200])
            line = err.strip()
            assert line and "\n" not in line, (name, err[:300])
            try:
                o = json.loads(line)
            except Exception:
                raise AssertionError((name, "stderr 不是单行 JSON：" + err[:300]))
            e = o.get("error") or ""
            assert o.get("ok") is False and e, (name, err[:300])
            assert _zero_path(e), (name, e[:300])
            for n in needles:
                assert re.search(n, e), (name, n, e[:300])
            if rep:
                data = io.open(rep, encoding="utf-8").read()
                assert _zero_path(data), (name, "报告泄路径：" + data[:400])
                assert (json.loads(data) or {}).get("error") == e, (name, data[:400])
            return e

        def plain(name, args, rc, target):
            """反证：不带 --redact 时 rc 相同、原绝对路径仍在
            （OSError 走 repr 时，消息里的单反斜杠是双反斜杠字符）。"""
            r, o, out, err = run(args)
            assert r == rc, (name, "rc=%s 应为 %s" % (r, rc), err[:300])
            e = (o or {}).get("error") or ""
            assert target in e or target.replace("\\", "\\\\") in e, (name, e[:300])

        # 钉形（独立复核 N-2 的目标形态）：整句过脱敏后，箭头两侧各留一个占位、句子不断
        UNWRITABLE = [r"^report 不可写：", r"' -> '" + PH + r"adir33'$",
                      PH + r"\.paperflow-report-"]

        rep = os.path.join(tmp, "g33_png.json")
        c1 = ["gate", nope_png, ex4_html] + g + ["--report", rep]
        one("gate png 缺件", c1, 2,
            [r"^E_GATE_INPUT detail=png_missing：" + PH + r"nope33\.png$"], rep)
        plain("gate png 缺件", c1, 2, nope_png)

        rep = os.path.join(tmp, "g33_html.json")
        one("gate html 缺件", ["gate", ex4_png, nope_html] + g + ["--report", rep], 2,
            [r"^E_GATE_INPUT detail=html_missing：" + PH + r"nope33\.html$"], rep)

        rep = os.path.join(tmp, "g33_plan.json")
        one("gate 计划读不到",
            ["gate", ex4_png, ex4_html] + g + ["--draft", ex4_md,
                                               "--material-plan", nope_plan,
                                               "--report", rep], 2,
            [r"^E_MATERIAL_PLAN_UNREADABLE：计划读不到（.*'"
             + PH + r"nope33_plan\.json'）$"], rep)

        c2 = ["gate", nope_png, ex4_html] + g + ["--report", adir]
        one("gate report 是目录", c2, 2, UNWRITABLE)
        plain("gate report 是目录", c2, 2, adir)

        c3 = ["gate", nope_png, ex4_html] + g + ["--report", nodir]
        # 这条消息印的是父目录，不是报告文件路径——反证的钉子取 dirname
        one("gate report 父目录不存在", c3, 2,
            [r"^report 父目录不存在：" + PH + r"nope33_dir$"])
        plain("gate report 父目录不存在", c3, 2, os.path.dirname(nodir))

        c4 = ["link", nope_html]
        one("link html 读不到", c4, 2, [r"^HTML 读取失败：.*'" + PH + r"nope33\.html'$"])
        plain("link html 读不到", c4, 2, nope_html)
        one("link report 父目录不存在", ["link", ex4_html, "--report", nodir], 2,
            [r"^report 父目录不存在：" + PH + r"nope33_dir$"])
        one("link report 是目录", ["link", ex4_html, "--report", adir], 2,
            [r"^report 目标是个目录：" + PH + r"adir33$"])

        one("render report 是目录",
            ["render", ex4_html, out_png, "--canvas=2400x1700", "--report", adir], 2,
            [r"^report 目标是个目录：" + PH + r"adir33$"])
        one("render report 父目录不存在",
            ["render", ex4_html, out_png, "--canvas=2400x1700", "--report", nodir], 2,
            [r"^report 父目录不存在：" + PH + r"nope33_dir$"])

        for name, args in (
                ("draft-check", ["draft-check", ex4_md, ex4_html, "--report", adir]),
                ("terms-check", ["terms-check", ex4_md, "--terms", ex4_terms,
                                 "--report", adir]),
                ("draft-lock", ["draft-lock", ex4_md, "--out", adir, "--by", "t33",
                                "--confirm", conf33]),
                ("png-meta", ["png-meta", ex4_png, "--report", adir])):
            # png-meta 的 stdout 是自己的判读结果（写报告之前就打完了），不要求为空
            one(name + " 报告写不进", args, 2, UNWRITABLE, has_out=(name == "png-meta"))

        c5 = ["png-meta", nope_png]
        one("png-meta 读不了", c5, 2,
            [r"^E_PNG_META_READ：PNG 读不了：.*'" + PH + r"nope33\.png'$"])
        plain("png-meta 读不了", c5, 2, nope_png)

        probe_trace = os.path.join(ROOT, "t33_probe.json")
        c6 = ["png-meta", ex4_png, "--trace=" + probe_trace]
        one("trace 落点在包内", c6, 2,
            [r"^E_TRACE_IN_PACKAGE detail=path：--trace 落点在包目录内（"
             + PH + r"t33_probe\.json）"])
        plain("trace 落点在包内", c6, 2, probe_trace)
        assert not os.path.exists(probe_trace), "trace 落点在包内时不得落件"

        # 主流程 rc 不变（png-meta 成功是 0）；第二个路径是裸路径、第一个在 repr 单引号里
        one("trace 落盘失败",
            ["png-meta", ex4_png, "--trace=" + os.path.join(tmp, "nope33_dir", "t.json")], 0,
            [r"^trace 落盘失败（主流程 rc 不变）：.*'" + PH
             + r"\.paperflow-trace-[A-Za-z0-9_]+\.tmp' → " + PH + r"t\.json$"],
            has_out=True)

        # 刀 F 的壳真跑一次：report 的带路径出口要先有合法 delivery.json 才走得到，
        # 这里只验缺源出口过壳后原文不变（消息本无路径，--redact 前后应逐字节相同）
        one("report 缺源",
            ["report", os.path.join(tmp, "nope33_report.json"), "--out", os.path.join(tmp, "x33.md")], 2,
            [r"^E_DELIVER_SOURCE_MISSING report 需要 delivery\.json$"])

    case("默认 gate 标准输出仍转义", gate_default)
    case("gate --no-ascii 中文直出", gate_no_ascii)
    case("同参数对象与报告逐字节一致", same_params_same_report)
    case("probe 公共开关分流（no-ascii/json 不变，redact 只脱敏 workdir）", probe_accepts_public)
    case("14 模式公共开关均不报未知参数", public_flags_all_modes)
    case("未知参数仍拒绝", unknown_still_rejected)
    case("早退①material-plan 缺 draft 也写真错报告", early_plan_no_draft)
    case("早退②draft 不可读写真错报告", early_draft_unreadable)
    case("早退③draft 含制作指令写真错报告", early_draft_mixed)
    case("早退④draft-lock 缺 draft 写真错报告", early_lock_no_draft)
    case("早退⑤terms 缺 draft 写真错报告", early_terms_no_draft)
    case("早退⑥terms schema 错写真错报告", early_terms_schema)
    case("早退⑦terms overlap 写真错报告", early_terms_overlap)
    case("早退报告交付被拒且判词透出真因", deliver_rejects_early_report)
    case("早退报告 --redact 零路径（报告与 stderr 同脱敏）", early_report_redacted)
    case("纯中文直双引号判词 fails_view advice 走 CN hints", straight_quotes_cn_hint)
    case("纯中文判词 10 形态全有 advice 兜底（喂 raw 单测）", cn_hints_cover_all_pure)
    case("别名拒绝判词 --redact 逐路径脱敏（八条）", alias_refuse_redacted)
    case("四函数 stderr 失败对象 --redact 零路径", nonredact_stderr_redacted)
    case("成功对象 --redact 零路径（draft/terms/material）", success_output_redacted)
    case("锁文件与计划件产物零字节不动（redact 只改 stdout）", product_untouched)
    case("四家之外 stderr 与报告写失败出口 --redact 零路径（#33）", other_stderr_redacted)

    for st, name, detail in results:
        print("%s  %-32s%s" % (st, name, ("｜" + detail) if detail else ""))
    print("\n控制台检查 %d/%d ｜ 中间件 %s" % (ok, total, tmp))
    print("总体判定：%s 控制台检查 %d/%d" % ("PASS" if ok == total else "FAIL", ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
