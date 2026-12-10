# -*- coding: utf-8 -*-
"""141/B：material-plan 元要求分类＋draft-check 候选行专项回归。

独立脚本，不并入 run.py 的 8/9。素材内嵌在脚本里，不新增包内数据件。
覆盖：
1) T3 两题：action 行 [13,15,16,17] / [17,19,20,21,22]，新增行 reason=meta_requirement_review:<命中原文>／section_header:<原文>；
2) 成功样例反例：action_lines=[]、mixed=false；
3) draft-check 缺字件：出现 missing_lines，rc=1、码仍 draft_missing。
4) 3B O-1：小节头继承（section_inherit）＋空摘录闸＋旧计划沿用。
"""
import atexit
import contextlib
import copy
import hashlib
import importlib.util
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

TASK1 = """# 一个本地命令行工具的发版流程（用户提供文字稿）

我有一个本地命令行小工具，每次发版都手忙脚乱，想把流程固定成一张图，贴在工作台旁边提醒自己。

流程是这样的，按顺序走：

1. 先冻结需求：把这一版要做的功能列清楚，不再临时加东西；
2. 跑检查：在干净环境里把工具的命令逐条跑一遍，确认该成功的成功、该报错的报错；
3. 改文档：把这一版改了什么写进说明文档，命令示例逐条核对还能不能跑；
4. 打版本号：版本号只进文件名和文档头部，图上不挂版本号；
5. 交付归档：把成品放进归档目录，旧版本单独留着，不覆盖。

要求：

- 这是给我自己看的，第一次用也要一眼知道先做什么、后做什么；
- 最后一步“交付归档”用红笔标出来，提醒自己别漏了归档；
- 图底下写一句总结：需求先冻结，检查跑干净，文档对得上，版本进文件名，归档不覆盖。
"""

TASK2 = """# 一张示意图从提需求到交付的协作流程（用户提供文字稿）

我们做一张图要好几个人配合，经常对不上谁该在什么时候动手，想画一张泳道图，把每个角色在每个阶段干什么、哪些事是同时进行的讲清楚。

四个角色：需求方、统筹、执行者、复核。

按时间分四段：

第一段 提需求：需求方给文字稿和参考材料，说清这张图给谁看、贴在哪里；统筹同时判型，判断该做主线型、整机型还是泳道型。

第二段 开工：统筹把任务和口径交给执行者；执行者先做文字稿的稿内一致性审计，再搭骨架、写 HTML；这一段统筹不插手具体画法，只在执行者发现稿子有矛盾时，回头找需求方确认。

第三段 出图与检查（这里有并行）：执行者渲染出图、跑自查闸；与此同时，复核准备好检查清单。等执行者的图和自查报告出来，复核立刻按清单逐项核对，两边是衔接的，不是各干各的。

第四段 交付：复核把结果交回统筹；统筹收口确认；需求方最后点头，才落位归档。

要求：

- 四个角色都要出现在图上，各自一条泳道；
- 第二段里“执行者发现矛盾、统筹找需求方确认”是会往回走的，要画出来；
- 第三段执行者渲染和复核准备清单是并行的，要让人看明白；
- 图底下写一句总结：需求讲清，判型先行，矛盾回头，检查并行，收口点头才落位。
"""

# 3B O-1 语料（工单 §3.1 逐字；改前／改后探针日志随回件）
O1_P1 = "要求：\n- 这是给我自己看的\n- 第一次用也要先看顺序\n- 最后一步要留档"
O1_P2 = "说明：\n1. 先看整体\n2. 再看细节\n3. 最后核对"
O1_P3 = "要求：\n\n- 这是给我自己看的\n- 第一次用也要先看顺序"
O1_P4 = "要求：\n这是一段普通说明。\n- 这是给我自己看的"
O1_N1 = ("要求：\n例一：这是给我自己看的\n例二：第一次用也要先看顺序\n"
         "例三：最后一步要留档\n\n- 这是给我自己看的\n- 第一次用也要先看顺序")
O1_N2 = "要求：\n- 这是给我自己看的\n  - 子项一\n  - 子项二\n- 第一次用也要先看顺序"
O1_N3 = "要求：\n- 标题加粗"
O1_D1 = "注意：\n\n- 红笔标出第二站\n- 三月的海"


def _tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def _load_pf():
    spec = importlib.util.spec_from_file_location("paperflow_o1", G)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(args):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-B", G] + args, cwd=ROOT,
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


def main():
    tmp = _tmp("paperflow_material_")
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

    def gen(src, out):
        rc, obj, raw = run(["material-plan", src, "--out=" + out])
        assert rc == 0, raw[-300:]
        return json.load(io.open(out, encoding="utf-8"))

    def plan(path):
        out = os.path.join(tmp, os.path.basename(path) + ".plan.json")
        rc, obj, raw = run(["material-plan", path, "--out=" + out])
        assert rc == 0, raw[-300:]
        d = json.load(io.open(out, encoding="utf-8"))
        acts = [(x["no"], x.get("reason", "")) for x in d["lines"]
                if x.get("role") == "action"]
        return d, acts

    def task1():
        p = os.path.join(tmp, "task1.md")
        io.open(p, "w", encoding="utf-8", newline="\n").write(TASK1)
        d, acts = plan(p)
        assert d["action_lines"] == [13, 15, 16, 17], d["action_lines"]
        reasons = dict(acts)
        assert reasons.get(13) == "section_header:要求：", acts
        assert reasons.get(15) == "meta_requirement_review:一眼知道", acts
        assert reasons.get(16) == "红笔", acts
        assert reasons.get(17) == "图底下写", acts

    def task2():
        p = os.path.join(tmp, "task2.md")
        io.open(p, "w", encoding="utf-8", newline="\n").write(TASK2)
        d, acts = plan(p)
        assert d["action_lines"] == [17, 19, 20, 21, 22], d["action_lines"]
        reasons = dict(acts)
        assert reasons.get(17) == "section_header:要求：", acts
        assert reasons.get(19) == "meta_requirement_review:都要出现", acts
        assert reasons.get(20) == "meta_requirement_review:要画出来", acts
        assert reasons.get(21) == "meta_requirement_review:要让人看明白", acts
        assert reasons.get(22) == "图底下写", acts

    def negative():
        d, acts = plan(os.path.join(EX, "文字稿.md"))
        assert d["mixed"] is False, d
        assert d["action_lines"] == [], d["action_lines"]
        assert acts == [], acts

    def missing_lines():
        html = os.path.join(tmp, "short.html")
        src = io.open(os.path.join(EX, "fig.html"), encoding="utf-8").read()
        for c in ("收数", "落笔"):
            src = src.replace(c, "", 2)
        io.open(html, "w", encoding="utf-8", newline="").write(src)
        rep = os.path.join(tmp, "draft-check.json")
        rc, obj, raw = run(["draft-check", os.path.join(EX, "文字稿.md"), html,
                            "--report=" + rep])
        assert rc == 1, "rc=%r %s" % (rc, raw[-300:])
        d = json.load(io.open(rep, encoding="utf-8"))
        dl = (d.get("draft") or {}).get("missing_lines")
        assert isinstance(dl, list) and dl, d
        assert "draft_missing" in (d.get("error") or ""), d.get("error")
        assert all({"line", "text", "missing_chars", "missing_sample"} <= set(x)
                   for x in dl), dl
        g = (d.get("draft") or {}).get("missing_groups") or {}
        assert g.get("counts", {}).get("han", 0) >= 1, g
        v = (d.get("draft") or {}).get("missing_verdict") or {}
        assert v.get("kind") == "scattered", v

    def missing_groups_digit():
        dpath = os.path.join(tmp, "draft-digit.md")
        txt = io.open(os.path.join(EX, "文字稿.md"), encoding="utf-8").read()
        # 基底稿自带 1–5 的数字缺口且分散在多行；剥掉 Nd 数字隔离本用例，
        # 让缺字只落在追加行（否则按冻结判定应为 scattered）。
        txt = "".join(c for c in txt if not c.isdigit())
        io.open(dpath, "w", encoding="utf-8", newline="").write(txt + "\n１ ２ ３ ４ ５\n")
        rep = os.path.join(tmp, "draft-digit.json")
        rc, obj, raw = run(["draft-check", dpath,
                            os.path.join(EX, "fig.html"), "--report=" + rep])
        assert rc == 1, raw
        d = json.load(io.open(rep, encoding="utf-8"))
        g = (d.get("draft") or {}).get("missing_groups") or {}
        assert g.get("counts", {}).get("digit") == 5, g
        assert "数字 5 个" in (d.get("error") or ""), d.get("error")
        v = (d.get("draft") or {}).get("missing_verdict") or {}
        assert v.get("kind") == "block", v

    def missing_two_chars_scattered():
        # #30 P2-5：缺 2 字且 1 行覆盖 100% ≥60% → scattered（lack<3 不判 block）
        dpath = os.path.join(tmp, "draft-two.md")
        txt = io.open(os.path.join(EX, "文字稿.md"), encoding="utf-8").read()
        txt = "".join(c for c in txt if not c.isdigit())
        io.open(dpath, "w", encoding="utf-8", newline="").write(txt + "\n甲乙\n")
        rep = os.path.join(tmp, "draft-two.json")
        rc, obj, raw = run(["draft-check", dpath,
                            os.path.join(EX, "fig.html"), "--report=" + rep])
        assert rc == 1, raw
        d = json.load(io.open(rep, encoding="utf-8"))
        v = (d.get("draft") or {}).get("missing_verdict") or {}
        assert v.get("kind") == "scattered", v

    def missing_three_chars_block():
        # #30 P2-5：缺 3 字同条件（1 行覆盖 100%）→ block（分界点 lack>=3）
        dpath = os.path.join(tmp, "draft-three.md")
        txt = io.open(os.path.join(EX, "文字稿.md"), encoding="utf-8").read()
        txt = "".join(c for c in txt if not c.isdigit())
        io.open(dpath, "w", encoding="utf-8", newline="").write(txt + "\n甲乙丙\n")
        rep = os.path.join(tmp, "draft-three.json")
        rc, obj, raw = run(["draft-check", dpath,
                            os.path.join(EX, "fig.html"), "--report=" + rep])
        assert rc == 1, raw
        d = json.load(io.open(rep, encoding="utf-8"))
        v = (d.get("draft") or {}).get("missing_verdict") or {}
        assert v.get("kind") == "block", v

    def block_header():
        md = os.path.join(tmp, "block16.md")
        io.open(md, "w", encoding="utf-8", newline="\n").write(
            "正文第一段说明文字。\n\n注意：\n\n- 红笔标出第二站\n"
            "- 图底下写一句总结：需求先冻结。\n\n- 注意：\n\n- 红笔标出第三站\n\n"
            "紧贴标题：\n- 红笔标出第四站\n\n按时间分四段：\n下一步是整理。\n"
            "流程是这样的，按顺序走：\n先收集再整理。\n")
        out = os.path.join(tmp, "block16.json")
        d = gen(md, out)
        acts = {l["no"]: l for l in d["lines"] if l["role"] == "action"}
        assert acts[3]["reason"] == "block_header:注意：", acts
        assert 1 not in acts, acts
        for no in (8, 12, 15, 17):
            assert no not in acts, (no, acts)

    def segments_manual():
        base = TASK1.splitlines()
        variants = (
            ("lf", "\n", "\n"),
            ("crlf", "\r\n", "\r\n"),
            ("cr", "\r", "\r"),
            ("mixed", None, "\n"),
            ("noeol", "\n", ""),
        )
        want = "需求先冻结，检查跑干净，文档对得上，版本进文件名，归档不覆盖。".encode()
        for tag, nl, last in variants:
            if nl is None:
                body = "\r\n".join(base[:2]) + "\n" + "\n".join(base[2:]) + last
            else:
                body = nl.join(base) + last
            src = os.path.join(tmp, "seg16_%s.md" % tag)
            io.open(src, "w", encoding="utf-8", newline="").write(body)
            out = os.path.join(tmp, "seg16_%s.json" % tag)
            ex = os.path.join(tmp, "seg16_%s_ex.md" % tag)
            d = gen(src, out)
            line = next(l for l in d["lines"] if l["no"] == 17)
            assert len(line["text"]) == 42, (tag, line["text"])
            line["segments"] = [{"end": 11, "role": "action"},
                                {"end": 42, "role": "content"}]
            d["features"] = ["segments"]
            io.open(out, "w", encoding="utf-8", newline="").write(
                json.dumps(d, ensure_ascii=False, indent=2))
            rc, obj, raw = run(["material-plan", src, "--out=" + out,
                                "--approve", "--reviewed", "--excerpt", ex])
            assert rc == 0, (tag, raw[-300:])
            d2 = json.load(io.open(out, encoding="utf-8"))
            assert d2["mixed_lines"] == [{"no": 17, "segments": [
                {"end": 11, "role": "action"},
                {"end": 42, "role": "content"}]}], (tag, d2)
            assert isinstance(d2["excerpt"].get("segments_sha256"), str), d2
            eb = io.open(ex, "rb").read()
            assert eb.endswith(want + last.encode()), (tag, eb[-60:])
            want_nl = {"lf": "lf", "crlf": "crlf", "cr": "cr",
                       "mixed": "mixed", "noeol": "lf"}[tag]
            assert d2["excerpt"]["newline"] == want_nl, (tag, d2["excerpt"])

    def segments_drift():
        src = os.path.join(tmp, "seg16_drift.md")
        io.open(src, "w", encoding="utf-8", newline="").write(
            "\n".join(TASK1.splitlines()) + "\n")
        out = os.path.join(tmp, "seg16_drift.json")
        ex = os.path.join(tmp, "seg16_drift_ex.md")
        d = gen(src, out)
        line = next(l for l in d["lines"] if l["no"] == 17)
        line["segments"] = [{"end": 11, "role": "action"},
                            {"end": 42, "role": "content"}]
        d["features"] = ["segments"]
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(d, ensure_ascii=False, indent=2))
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt", ex])
        assert rc == 0, raw[-300:]
        p0 = io.open(out, "rb").read()
        e0 = io.open(ex, "rb").read()
        raw_src = io.open(src, "rb").read()
        io.open(src, "wb").write(raw_src.replace("冻结".encode(), "冻住".encode(), 1))
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt", ex])
        assert rc == 2 and "E_MATERIAL_PLAN_DRIFT" in raw, raw[-300:]
        assert io.open(out, "rb").read() == p0, "drift 不得改写计划"
        assert io.open(ex, "rb").read() == e0, "drift 不得改写摘录"

    def segments_bad():
        src = os.path.join(tmp, "seg16_bad.md")
        io.open(src, "w", encoding="utf-8", newline="").write(
            "\n".join(TASK1.splitlines()) + "\n")
        out = os.path.join(tmp, "seg16_bad.json")
        ex = os.path.join(tmp, "seg16_bad_ex.md")
        d = gen(src, out)
        line = next(l for l in d["lines"] if l["no"] == 17)
        line["segments"] = [{"end": 11, "role": "action"},
                            {"end": 42, "role": "content"}]
        d["features"] = ["segments"]
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(d, ensure_ascii=False, indent=2))
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt", ex])
        assert rc == 0, raw[-300:]
        base = json.load(io.open(out, encoding="utf-8"))
        good_bytes = io.open(out, "rb").read()

        def trial(name, mut, want, feature="keep"):
            dd = copy.deepcopy(base)
            ln = next(l for l in dd["lines"] if l["no"] == 17)
            ln["segments"] = mut
            if feature is None:
                dd.pop("features", None)
            elif feature != "keep":
                dd["features"] = feature
            io.open(out, "w", encoding="utf-8", newline="").write(
                json.dumps(dd, ensure_ascii=False, indent=2))
            p0 = io.open(out, "rb").read()
            e0 = io.open(ex, "rb").read()
            rc, obj, raw = run(["material-plan", src, "--out=" + out,
                                "--approve", "--reviewed", "--excerpt", ex])
            assert rc == 2 and want in raw, (name, rc, raw[-220:])
            assert io.open(out, "rb").read() == p0, (name, "计划被写")
            assert io.open(ex, "rb").read() == e0, (name, "摘录被写")
            io.open(out, "w", encoding="utf-8", newline="").write(
                good_bytes.decode("utf-8"))

        G = [{"end": 11, "role": "action"}, {"end": 42, "role": "content"}]
        trial("out_of_range", [{"end": 11, "role": "action"},
                               {"end": 999, "role": "content"}],
              "segments_out_of_range")
        trial("order", [{"end": 11, "role": "action"},
                        {"end": 5, "role": "content"}], "segments_order")
        trial("gap", [{"end": 11, "role": "action"},
                      {"start": 12, "end": 42, "role": "content"}], "segments_gap")
        trial("first_start", [{"start": 1, "end": 11, "role": "action"},
                              {"end": 42, "role": "content"}],
              "segments_first_start")
        trial("last_end", [{"end": 11, "role": "action"},
                           {"end": 40, "role": "content"}], "segments_last_end")
        trial("bad_role", [{"end": 11, "role": "action"},
                           {"end": 42, "role": "body"}], "segments_bad_role")
        trial("single", [{"end": 42, "role": "content"}], "segments_single")
        trial("zero_width", [{"end": 11, "role": "action"},
                             {"end": 11, "role": "content"}], "segments_zero_width")
        trial("unsupported_feature", G, "unsupported_feature:appendix",
              feature=["appendix"])
        trial("undeclared", G, "segments_undeclared", feature=None)
        dd = copy.deepcopy(base)
        cl = next(l for l in dd["lines"]
                  if l["role"] == "content" and len(l["text"]) >= 12)
        cl["segments"] = [{"end": 4, "role": "action"},
                          {"end": len(cl["text"]), "role": "content"}]
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(dd, ensure_ascii=False, indent=2))
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt", ex])
        assert rc == 2 and "segments_on_content" in raw, raw[-220:]

    def segments_gate():
        src = os.path.join(tmp, "seg16_gate.md")
        io.open(src, "w", encoding="utf-8", newline="").write(
            "\n".join(TASK1.splitlines()) + "\n")
        out = os.path.join(tmp, "seg16_gate.json")
        ex = os.path.join(tmp, "seg16_gate_ex.md")
        d = gen(src, out)
        line = next(l for l in d["lines"] if l["no"] == 17)
        line["segments"] = [{"end": 11, "role": "action"},
                            {"end": 42, "role": "content"}]
        d["features"] = ["segments"]
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(d, ensure_ascii=False, indent=2))
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt", ex])
        assert rc == 0, raw[-300:]
        good = io.open(out, "rb").read()
        rep = os.path.join(tmp, "seg16_gate_rep.json")
        rc, obj, raw = run(["gate", os.path.join(EX, "fig.png"),
                            os.path.join(EX, "fig.html"), "--lang=cn",
                            "--canvas=2400x1700", "--pair",
                            os.path.join(EX, "pair.json"), "--draft",
                            os.path.join(EX, "文字稿.md"),
                            "--material-plan", out, "--report", rep])
        assert rc == 2 and "E_MATERIAL_PLAN_MISMATCH" in raw \
            and "segments_stale" not in raw, raw[-240:]
        d2 = json.load(io.open(out, encoding="utf-8"))
        d2["mixed_lines"][0]["segments"][1]["end"] = 41
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(d2, ensure_ascii=False, indent=2))
        rc, obj, raw = run(["gate", os.path.join(EX, "fig.png"),
                            os.path.join(EX, "fig.html"), "--lang=cn",
                            "--canvas=2400x1700", "--pair",
                            os.path.join(EX, "pair.json"), "--draft", ex,
                            "--material-plan", out, "--report", rep])
        assert rc == 2 and "segments_stale" in raw, raw[-240:]
        # 补刀 A：只改 lines[17].segments（12/42），mixed_lines 与摘录都不动
        d3 = json.load(io.open(out, encoding="utf-8"))
        ln = next(l for l in d3["lines"] if l["no"] == 17)
        ln["segments"][0]["end"] = 12
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(d3, ensure_ascii=False, indent=2))
        rc, obj, raw = run(["gate", os.path.join(EX, "fig.png"),
                            os.path.join(EX, "fig.html"), "--lang=cn",
                            "--canvas=2400x1700", "--pair",
                            os.path.join(EX, "pair.json"), "--draft", ex,
                            "--material-plan", out, "--report", rep])
        assert rc == 2 and "segments_stale" in raw, raw[-240:]
        # 补刀 B：摘录缺 segments_sha256（mixed_lines 保留；先恢复好件）
        io.open(out, "wb").write(good)
        d4 = json.load(io.open(out, encoding="utf-8"))
        d4["excerpt"].pop("segments_sha256", None)
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(d4, ensure_ascii=False, indent=2))
        rc, obj, raw = run(["gate", os.path.join(EX, "fig.png"),
                            os.path.join(EX, "fig.html"), "--lang=cn",
                            "--canvas=2400x1700", "--pair",
                            os.path.join(EX, "pair.json"), "--draft", ex,
                            "--material-plan", out, "--report", rep])
        assert rc == 2 and "segments_stale" in raw, raw[-240:]
        io.open(out, "wb").write(good)
        rc, obj, raw = run(["gate", os.path.join(EX, "fig.png"),
                            os.path.join(EX, "fig.html"), "--lang=cn",
                            "--canvas=2400x1700", "--pair",
                            os.path.join(EX, "pair.json"), "--draft", ex,
                            "--material-plan", out, "--report", rep])
        assert rc == 1, raw[-240:]
        rr = json.load(io.open(rep, encoding="utf-8"))
        assert "draft_missing" in (rr.get("error") or "") \
            or any("draft_missing" in f for f in (rr.get("fails") or [])), rr

    # ── F-2（8-B 第二刀）：segments 自动预切 ──
    SEG6 = "\n".join([
        "# 素材", "",
        "要求：标题写“浅浅拼词器”，下面小字“点一下就能拼”。", "",
        "删掉“红框”，改成“蓝框”。", "",
        "要求：别写“完成”，改成“已交付”。", "",
        "时间：十二月", "",
        "“删掉红框”", "",
        "要求：把“A”、“B”两种都画出来",
    ])

    def _f2_plan_and_draft(tag):
        src = os.path.join(tmp, "f2_%s.md" % tag)
        io.open(src, "w", encoding="utf-8", newline="\n").write(SEG6 + "\n")
        out = os.path.join(tmp, "f2_%s.json" % tag)
        gen(src, out)
        dd = os.path.join(tmp, "f2_%s_drafts" % tag)
        os.makedirs(dd, exist_ok=True)
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--segments-draft=" + dd])
        assert rc == 0, raw[-300:]
        names = [f for f in os.listdir(dd) if f.endswith(".segments-draft.json")]
        assert len(names) == 1, names
        dp = os.path.join(dd, names[0])
        d = json.load(io.open(dp, encoding="utf-8"))
        return src, out, dp, d, names[0]

    def segments_draft_shape():
        import hashlib
        src, out, dp, d, name = _f2_plan_and_draft("shape")
        sha8 = hashlib.sha256(io.open(src, "rb").read()).hexdigest()[:8]
        assert name == "f2_shape.%s.segments-draft.json" % sha8, name
        assert d["schema"] == "yb-paperflow-segments-draft/2", d.get("schema")
        assert d["rules_version"] == 2, d.get("rules_version")
        assert d["source"]["sha256"] == hashlib.sha256(
            io.open(src, "rb").read()).hexdigest()
        c = d["counts"]
        assert c["drafted"] == 5 and c["low"] == 2 and c["high"] == 3 \
            and c["separators_kept"] == 1 and c["skipped"] == 0, c
        by = {l["no"]: l for l in d["lines"]}
        assert sorted(by) == [3, 5, 7, 11, 13], sorted(by)
        assert by[3]["preview"] == "浅浅拼词器点一下就能拼" \
            and by[3]["confidence"] == "high"
        assert by[5]["preview"] == "蓝框"
        assert by[7]["preview"] == "已交付"
        assert by[11]["preview"] == "删掉红框" and by[11]["confidence"] == "low" \
            and by[11]["needs_review"] is True, by[11]
        assert by[13]["preview"] == "A、B两种都画出来" \
            and by[13]["separators_kept"] == 1, by[13]
        assert 9 not in by, sorted(by)
        assert d["excerpt"] == "# 素材\n\n浅浅拼词器点一下就能拼\n\n蓝框\n\n已交付\n\n时间：十二月\n\n删掉红框\n\nA、B两种都画出来\n", d["excerpt"]

    def segments_draft_name_guard():
        src, out, _dp, _d, _name = _f2_plan_and_draft("name")
        bad = os.path.join(tmp, "f2_bad_name.json")
        before = io.open(out, "rb").read()
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--segments-draft=" + bad])
        assert rc == 2 and "segments_draft_name" in raw, raw[-260:]
        assert not os.path.exists(bad)
        assert io.open(out, "rb").read() == before

    def segments_draft_delivery_guard():
        src, out, _dp, _d, _name = _f2_plan_and_draft("deliv")
        dd = os.path.join(tmp, "f2_deliv")
        os.makedirs(dd, exist_ok=True)
        io.open(os.path.join(dd, "delivery.json"), "w", encoding="utf-8").write("{}")
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--segments-draft=" + dd])
        assert rc == 2 and "segments_draft_in_delivery" in raw, raw[-260:]

    def segments_apply_happy():
        src, out, dp, d, _name = _f2_plan_and_draft("happy")
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--apply-segments=" + dp])
        assert rc == 0, raw[-300:]
        p = json.load(io.open(out, encoding="utf-8"))
        assert p["approved"] is False
        assert "segments" in (p.get("features") or [])
        sr = p.get("segments_report") or {}
        assert sr.get("rules_version") == 2 and sr.get("low") == 2 \
            and sr.get("skipped") == 0 and sr.get("separators_kept") == 1, sr
        ex = os.path.join(tmp, "f2_happy_ex.md")
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt=" + ex])
        assert rc == 0, raw[-300:]
        assert io.open(ex, "rb").read() == d["excerpt"].encode("utf-8")
        p2 = json.load(io.open(out, encoding="utf-8"))
        assert p2["approved"] is True
        assert isinstance((p2.get("excerpt") or {}).get("segments_sha256"), str)
        assert p2.get("segments_report") == sr, p2.get("segments_report")

    def segments_apply_stale():
        src, out, dp, _d, _name = _f2_plan_and_draft("stale")
        plan_before = io.open(out, "rb").read()
        io.open(out, "ab").write(b" ")
        plan_after = io.open(out, "rb").read()
        draft_before = io.open(dp, "rb").read()
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--apply-segments=" + dp])
        assert rc == 2 and "segments_draft_stale" in raw, raw[-260:]
        assert io.open(out, "rb").read() == plan_after
        assert io.open(dp, "rb").read() == draft_before

    def segments_report_gate():
        src = os.path.join(EX, "文字稿.md")
        out = os.path.join(tmp, "f2_gate_plan.json")
        gen(src, out)
        ex = os.path.join(tmp, "f2_gate_ex.md")
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt=" + ex])
        assert rc == 0, raw[-300:]

        def gate_with(tag):
            rep = os.path.join(tmp, "f2_gate_rep_%s.json" % tag)
            rc0, obj0, raw0 = run(["gate", os.path.join(EX, "fig.png"),
                                   os.path.join(EX, "fig.html"), "--lang=cn",
                                   "--canvas=2400x1700", "--pair",
                                   os.path.join(EX, "pair.json"), "--draft", src,
                                   "--material-plan", out, "--report", rep])
            return rc0, json.load(io.open(rep, encoding="utf-8"))

        rc_b, rep_b = gate_with("before")
        d = json.load(io.open(out, encoding="utf-8"))
        d["segments_report"] = {"rules_version": 2, "low": 2, "skipped": 1,
                                "separators_kept": 1}
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(d, ensure_ascii=False, indent=2))
        rc_s, rep_s = gate_with("sr")
        assert rep_s.get("ok") == rep_b.get("ok") \
            and rep_s.get("fails") == rep_b.get("fails"), (rep_b.get("fails"), rep_s.get("fails"))
        assert rc_b == rc_s
        mr = (rep_s.get("material") or {})
        assert mr.get("segments_report") == d["segments_report"], mr.get("segments_report")
        notes = " ".join(rep_s.get("notes") or [])
        assert "material.segments_low=" in notes, notes[-200:]
        assert "material.segments_skipped=" in notes, notes[-200:]

    # ---- 3B O-1：小节继承＋空摘录闸＋旧计划沿用（11 个 case）----
    def o1_write(tag, body):
        p = os.path.join(tmp, "o1_%s.md" % tag)
        io.open(p, "w", encoding="utf-8", newline="").write(body)
        return p

    def o1_p1_inherit():
        d, acts = plan(o1_write("p1", O1_P1))
        ad = dict(acts)
        assert d["action_lines"] == [1, 2, 3, 4], d["action_lines"]
        assert d["content_lines"] == [], d["content_lines"]
        assert d["mixed"] is True, d["mixed"]
        assert ad.get(1) == "section_header:要求：", ad
        for no in (2, 3, 4):
            assert ad.get(no) == "section_inherit:要求：", (no, ad)
        pf = _load_pf()
        _lines2, _c2, a2, _nl = pf._material_lines(O1_P1)
        assert a2 == [1, 2, 3, 4], a2

    def o1_p2_ordered():
        d, acts = plan(o1_write("p2", O1_P2))
        ad = dict(acts)
        assert d["action_lines"] == [1, 2, 3, 4], d["action_lines"]
        for no in (2, 3, 4):
            assert ad.get(no) == "section_inherit:说明：", (no, ad)

    def o1_p3_blank_breaks():
        d, acts = plan(o1_write("p3", O1_P3))
        ad = dict(acts)
        assert d["action_lines"] == [1], d["action_lines"]
        assert d["content_lines"] == [2, 3, 4], d["content_lines"]
        assert ad.get(1) == "section_header:要求：", ad
        assert "section_inherit" not in json.dumps(d, ensure_ascii=False), d["lines"][-1]

    def o1_p4_paragraph_breaks():
        d, acts = plan(o1_write("p4", O1_P4))
        assert d["action_lines"] == [1], d["action_lines"]
        assert d["content_lines"] == [2, 3], d["content_lines"]
        assert "section_inherit" not in json.dumps(d, ensure_ascii=False), d["lines"][-1]

    def o1_n1_example_not_swallowed():
        d, acts = plan(o1_write("n1", O1_N1))
        assert d["action_lines"] == [1], d["action_lines"]
        assert d["content_lines"] == [2, 3, 4, 5, 6, 7], d["content_lines"]
        assert "section_inherit" not in json.dumps(d, ensure_ascii=False), d["lines"][-1]

    def o1_n2_nested_skipped():
        d, acts = plan(o1_write("n2", O1_N2))
        ad = dict(acts)
        assert d["action_lines"] == [1, 2, 5], d["action_lines"]
        assert d["content_lines"] == [3, 4], d["content_lines"]
        assert ad.get(2) == "section_inherit:要求：" and ad.get(5) == "section_inherit:要求：", ad
        assert 3 not in ad and 4 not in ad, ad

    def o1_n3_explicit_kept():
        d, acts = plan(o1_write("n3", O1_N3))
        ad = dict(acts)
        assert d["action_lines"] == [1, 2], d["action_lines"]
        assert ad.get(2) == "加粗", ad
        assert "section_inherit" not in json.dumps(d, ensure_ascii=False), d["lines"][-1]

    def o1_d1_block_header_second_item():
        d, acts = plan(o1_write("d1", O1_D1))
        ad = dict(acts)
        assert d["action_lines"] == [1, 3, 4], d["action_lines"]
        assert d["content_lines"] == [2], d["content_lines"]
        assert ad.get(1) == "block_header:注意：", ad
        assert ad.get(3) == "红笔", ad
        assert ad.get(4) == "section_inherit:注意：", ad

    def o1_empty_excerpt_guard():
        src = o1_write("empty", O1_P1)
        out = os.path.join(tmp, "o1_empty_plan.json")
        d = gen(src, out)
        assert d["content_lines"] == [], d["content_lines"]
        before_out = io.open(out, "rb").read()
        ex = os.path.join(tmp, "o1_empty_ex.md")
        io.open(ex, "w", encoding="utf-8", newline="").write("OLD-EXCERPT")
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt=" + ex])
        assert rc == 2, "rc=%r %s" % (rc, raw[-300:])
        assert "E_MATERIAL_EXCERPT_EMPTY" in raw, raw[-300:]
        assert io.open(out, "rb").read() == before_out, "plan 被写"
        assert io.open(ex, "rb").read() == b"OLD-EXCERPT", "excerpt 被覆盖"

    def o1_source_changed_precedence():
        pf = _load_pf()
        orig = pf._read_bytes
        calls = {"n": 0}

        def fake(p):
            calls["n"] += 1
            if calls["n"] == 2:
                return orig(p) + "\n素材在处理期间被改写\n".encode("utf-8")
            return orig(p)

        pf._read_bytes = fake
        src = o1_write("sc", O1_P1)
        out = os.path.join(tmp, "o1_sc_plan.json")
        ex = os.path.join(tmp, "o1_sc_ex.md")
        buf = io.StringIO()
        try:
            with contextlib.redirect_stderr(buf):
                rc = pf.material_plan_main(src, out=out, approve=True, excerpt=ex, reviewed=True)
        finally:
            pf._read_bytes = orig
        err = buf.getvalue()
        assert rc == 2, (rc, err[-300:])
        assert "E_MATERIAL_SOURCE_CHANGED" in err, err[-300:]
        assert "E_MATERIAL_EXCERPT_EMPTY" not in err, err[-300:]
        assert not os.path.isfile(out), out
        assert not os.path.isfile(ex), ex

    def o1_old_plan_reuse():
        src = o1_write("reuse", O1_P1)
        out = os.path.join(tmp, "o1_reuse_plan.json")
        gen(src, out)
        d = json.load(io.open(out, encoding="utf-8"))
        for l in d["lines"]:
            if l["no"] in (2, 3, 4):
                l["role"] = "content"
                l["reason"] = ""
        d["content_lines"] = [2, 3, 4]
        d["action_lines"] = [1]
        d["mixed"] = True
        io.open(out, "w", encoding="utf-8", newline="").write(
            json.dumps(d, ensure_ascii=False, indent=2))
        ex = os.path.join(tmp, "o1_reuse_ex.md")
        rc, obj, raw = run(["material-plan", src, "--out=" + out,
                            "--approve", "--reviewed", "--excerpt=" + ex])
        assert rc == 0, "rc=%r %s" % (rc, raw[-300:])
        eb = io.open(ex, "rb").read()
        assert "这是给我自己看的".encode("utf-8") in eb, eb[:200]
        d2 = json.load(io.open(out, encoding="utf-8"))
        assert d2["approved"] is True, d2.get("approved")
        for l in d2["lines"]:
            if l["no"] in (2, 3, 4):
                assert l["role"] == "content" and l["reason"] == "", \
                    (l["no"], l["role"], l["reason"])
        assert "section_inherit" not in json.dumps(d2, ensure_ascii=False), d2["lines"][-1]

    case("material-plan 任务一 action=[13,15,16,17]", task1)
    case("material-plan 任务二 action=[17,19,20,21,22]", task2)
    case("material-plan 成功样例反例不误判", negative)
    case("draft-check 缺字件有 missing_lines 且 rc/码不变", missing_lines)
    case("draft-check 缺数字件 分组+整段判定", missing_groups_digit)
    case("draft-check 缺 2 字（≤2 行覆盖≥60%）判 scattered", missing_two_chars_scattered)
    case("draft-check 缺 3 字（同条件）判 block", missing_three_chars_block)
    case("material-plan block_header 块级标题正负例", block_header)
    case("material-plan 手工切段（五种换行逐字节）", segments_manual)
    case("material-plan 改判沿用 drift 不写件", segments_drift)
    case("material-plan segments 坏结构 11 条", segments_bad)
    case("material-plan gate 切段链路", segments_gate)
    case("F-2 草案形状（A/B/K/N2/N3＋计数）", segments_draft_shape)
    case("F-2 草案命名守卫", segments_draft_name_guard)
    case("F-2 交付位守卫", segments_draft_delivery_guard)
    case("F-2 apply→approve 摘录对平", segments_apply_happy)
    case("F-2 计划变更 stale", segments_apply_stale)
    case("F-2 gate segments_report 只记不判红", segments_report_gate)
    case("O-1 P1 继承（action/content/reason 全断言）", o1_p1_inherit)
    case("O-1 P2 有序列表继承", o1_p2_ordered)
    case("O-1 P3 空行不继承", o1_p3_blank_breaks)
    case("O-1 P4 段落不继承", o1_p4_paragraph_breaks)
    case("O-1 N1 举例不吞真列表不继承", o1_n1_example_not_swallowed)
    case("O-1 N2 嵌套跳过父级继续", o1_n2_nested_skipped)
    case("O-1 N3 显式 action 保留", o1_n3_explicit_kept)
    case("O-1 D-1 block_header 第二项继承", o1_d1_block_header_second_item)
    case("O-1 空摘录闸 E_MATERIAL_EXCERPT_EMPTY", o1_empty_excerpt_guard)
    case("O-1 SOURCE_CHANGED 优先于空摘录", o1_source_changed_precedence)
    case("O-1 旧计划沿用优先", o1_old_plan_reuse)

    print("=" * 60)
    print("用例 %d：PASS %d／FAIL %d" % (total, ok, len(fails)))
    print("RESULT %s" % ("PASS" if not fails else "FAIL"))
    for f in fails:
        print("  " + f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
