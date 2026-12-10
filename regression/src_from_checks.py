# -*- coding: utf-8 -*-
"""0.9.2 刀2：quote_map 行号＋src-from 专项回归。

独立脚本（不并入 run.py 的 10/10）；素材内嵌在脚本里，不新增包内数据件。
覆盖工单 F4 八组：
1) `_src_quote_rows_pos` 纯函数：3 块 `.src`（2/1/2 行）、line 逐条等于源行号，
   quote_for 顺序同 `_src_quote_rows`（旧函数返回值不变）；
2) gate 链行号：模板副本插入 `.src`（2 p，node-1）→ render→gate 报告 quote_map
   两行、line＝插入行号、src_index 0/1、resolved true；quote_map 不进 verdict payload；
3) src-from 正例：片段 `<p>` 数＝非空行数、转义、头注释计数；material 逐字节＝源行段；
4) `--fig` 校验：命中 node-1 → rc0；node-9 → QUOTE_FOR_UNKNOWN；读不到／坏 HTML → 对应码；
5) 错误面：lines abc/5-3/0-2/99/空 → E_SRC_FROM_LINES_RANGE 四 detail；
   quote-for 缺／含空格／含 `<>` → 对应码；均不写件；
6) 写盘面：包内拒写／目录不存在／输出指源／两输出同址；
7) 素材闸链路：src-from 素材（含「图上」行）→ needs_review 拦 → --reviewed 放行 →
   摘录 → `.src` 插入模板 → gate --draft 绿；`.src` 可见文本与摘录同文；
8) 零变化：success_main 无 `.src` 时旧/新 gate 报告逐键相同（quote_map 均 []）。
用法：py -B regression/src_from_checks.py
"""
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

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
G = os.path.join(ROOT, "paperflow.py")
OLD_G = os.path.join(os.path.dirname(ROOT), "0.9.1_dev", "paperflow.py")
TPL = os.path.join(ROOT, "templates", "mainline-cn.html")
EX = os.path.join(ROOT, "examples", "success_main")

FIX = """第一行（指令：红笔圈出）

A&B <C> 对比
第四行
第五行

第七行
第八行
第九行
第十行
"""

QM_HTML = """<html>
<body>
<div class="src">
  <p data-quote-for="a">A1</p>
  <p data-quote-for="b">B1</p>
</div>
<div class="src">
  <p data-quote-for="c">C1</p>
</div>
<div class="src">
  <p data-quote-for="d">D1</p>
  <p data-quote-for="e">E1</p>
</div>
</body>
</html>
"""


def _tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    return d


def run(args, g=None, cwd=None):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", g or G] + args,
                       cwd=cwd or ROOT, capture_output=True, env=env, timeout=180)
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


def rd(p):
    return io.open(p, "rb").read()


def s8(b):
    return hashlib.sha256(b).hexdigest()[:8]


def _load_pf():
    spec = importlib.util.spec_from_file_location("paperflow_092_src", G)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    tmp = _tmp("paperflow_srcfrom_")
    try:
        return _main(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _main(tmp):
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

    def c1_rows_pos():
        mod = _load_pf()
        old = mod._src_quote_rows(QM_HTML)
        pos = mod._src_quote_rows_pos(QM_HTML)
        assert old == ["a", "b", "c", "d", "e"], repr(old)
        assert len(pos) == 5, repr(pos)
        assert [x["quote_for"] for x in pos] == old
        assert [x["line"] for x in pos] == [4, 5, 8, 11, 12], repr(
            [x["line"] for x in pos])

    def c2_gate_lines():
        d = os.path.join(tmp, "g2")
        os.makedirs(d)
        shutil.copyfile(TPL, os.path.join(d, "fig.html"))
        txt = rd(os.path.join(d, "fig.html")).decode("utf-8")
        l0 = txt.split("\n").index("</body>") + 1          # 1-based 行号
        block = ('<div class="src">\n'
                 '  <p data-quote-for="node-1">引用一</p>\n'
                 '  <p data-quote-for="node-1">引用二</p>\n'
                 '</div>')
        txt = txt.replace("</body>", block + "\n</body>", 1)
        io.open(os.path.join(d, "fig.html"), "wb").write(txt.encode("utf-8"))
        draft = os.path.join(d, "draft.md")
        io.open(draft, "w", encoding="utf-8", newline="").write("引用一\n引用二\n")
        png = os.path.join(d, "fig.png")
        pair = os.path.join(d, "fig.png.pair.json")
        rc, _o, out, err = run(["render", os.path.join(d, "fig.html"), png,
                                "--canvas=2400x1700", "--template=mainline-cn",
                                "--pair=" + pair], cwd=d)
        assert rc == 0, err[-300:]
        rc, j, out, err = run(["gate", png, os.path.join(d, "fig.html"),
                               "--lang=cn", "--canvas=2400x1700",
                               "--slack-max=500", "--pair=" + pair,
                               "--draft=" + draft], cwd=d)
        assert rc == 0 and j.get("ok") is True and j.get("fails") == [], out[-400:]
        qm = j.get("quote_map") or []
        assert len(qm) == 2, repr(qm)
        assert [q["src_index"] for q in qm] == [0, 1]
        assert [q["line"] for q in qm] == [l0 + 1, l0 + 2], repr([q["line"] for q in qm])
        assert all(q["resolved"] is True for q in qm)
        rep2 = copy.deepcopy(j)
        rep2["quote_map"] = []
        mod = _load_pf()
        _sha = {"html": "h", "png": "p", "pair": "q"}
        assert mod._verdict_payload(j, 500, [2400, 1700], _sha) == \
            mod._verdict_payload(rep2, 500, [2400, 1700], _sha), "quote_map 进了 payload"

    def c3_positive():
        rc, _o, out, err = run(["src-from", src, "--lines=2-4",
                                "--quote-for=tech-visit"], cwd=tmp)
        want = ("<!-- src-from 0.9.2：源 素材.md 第 2-4 行（非空 2 行，跳过空行 1）→ "
                'data-quote-for="tech-visit"；粘进现有 <div class="src"> 内 -->\n'
                '<p data-quote-for="tech-visit">A&amp;B &lt;C&gt; 对比</p>\n'
                '<p data-quote-for="tech-visit">第四行</p>\n')
        assert rc == 0 and out.replace("\r\n", "\n") == want, repr(out[:160])
        rc, j, out, err = run(["src-from", src, "--lines=2-4",
                               "--quote-for=tech-visit", "--json"], cwd=tmp)
        assert rc == 0 and j.get("ok") is True and j.get("fragment") == want, repr(j)
        fo = os.path.join(tmp, "片段.html")
        mo = os.path.join(tmp, "素材段.md")
        rc, j, out, err = run(["src-from", src, "--lines=2-4",
                               "--quote-for=tech-visit",
                               "--out=" + fo, "--material-out=" + mo], cwd=tmp)
        assert rc == 0, err[-300:]
        assert rd(fo) == want.encode("utf-8")
        assert rd(mo) == "".join(FIX.splitlines(keepends=True)[1:4]).encode("utf-8")
        assert j.get("non_empty") == 2 and j.get("skipped_blank") == 1, repr(j)

    def c4_fig_check():
        rc, _o, out, err = run(["src-from", src, "--lines=1", "--quote-for=node-1",
                                "--fig=" + TPL], cwd=tmp)
        assert rc == 0, err[-200:]
        rc, _o, out, err = run(["src-from", src, "--lines=1", "--quote-for=node-9",
                                "--fig=" + TPL], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_QUOTE_FOR_UNKNOWN" in err \
            and "实测 5 个" in err and "node-1" in err, err[-200:]
        rc, _o, out, err = run(["src-from", src, "--lines=1", "--quote-for=x",
                                "--fig=" + os.path.join(tmp, "nope.html")], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_FIG_UNREADABLE" in err, err[-200:]
        bad = os.path.join(tmp, "bad.html")
        io.open(bad, "w", encoding="utf-8", newline="").write(
            '<html><body><svg class="swim-links"><div class="swim-link"/>'
            "</svg></body></html>")
        rc, _o, out, err = run(["src-from", src, "--lines=1", "--quote-for=x",
                                "--fig=" + bad], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_FIG_PARSE" in err, err[-200:]

    def c5_errors():
        for spec, detail in (("abc", "syntax"), ("5-3", "order"),
                             ("0-2", "range"), ("99", "range")):
            f = os.path.join(tmp, "bad_%s.html" % spec.replace("-", "_"))
            rc, _o, out, err = run(["src-from", src, "--lines=" + spec,
                                    "--quote-for=q", "--out=" + f], cwd=tmp)
            assert rc == 2 and "E_SRC_FROM_LINES_RANGE" in err \
                and ("detail=" + detail) in err and not os.path.exists(f), err[-200:]
        f = os.path.join(tmp, "bad_empty.html")
        rc, _o, out, err = run(["src-from", src, "--lines", "--quote-for=q",
                                "--out=" + f], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_LINES_RANGE" in err \
            and "detail=empty" in err and not os.path.exists(f)
        rc, _o, out, err = run(["src-from", src, "--lines=1"], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_QUOTE_FOR_MISSING" in err, err[-200:]
        rc, _o, out, err = run(["src-from", src, "--lines=1",
                                "--quote-for=bad name"], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_QUOTE_FOR_BAD" in err
        rc, _o, out, err = run(["src-from", src, "--lines=1",
                                "--quote-for=a<b"], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_QUOTE_FOR_BAD" in err

    def c6_write_faces():
        inside = os.path.join(ROOT, "regression", "_k2_tmp_frag.html")
        rc, _o, out, err = run(["src-from", src, "--lines=1", "--quote-for=q",
                                "--out=" + inside], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_WRITE" in err and not os.path.exists(inside)
        rc, _o, out, err = run(["src-from", src, "--lines=1", "--quote-for=q",
                                "--out=" + os.path.join(tmp, "no", "x.html")], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_WRITE" in err and "目录不存在" in err
        rc, _o, out, err = run(["src-from", src, "--lines=1", "--quote-for=q",
                                "--out=" + src], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_PATH_ALIAS" in err
        fo = os.path.join(tmp, "alias.html")
        rc, _o, out, err = run(["src-from", src, "--lines=1", "--quote-for=q",
                                "--out=" + fo, "--material-out=" + fo], cwd=tmp)
        assert rc == 2 and "E_SRC_FROM_PATH_ALIAS" in err

    def c7_material_chain():
        d = os.path.join(tmp, "g7")
        os.makedirs(d)
        ms = os.path.join(d, "素材2.md")
        io.open(ms, "w", encoding="utf-8", newline="").write(
            "开头\n跑检查：图上要标出先后顺序。\n改文档：把改动写进说明文档。\n收尾\n")
        frag = os.path.join(d, "片段2.html")
        mat = os.path.join(d, "素材段2.md")
        rc, _o, out, err = run(["src-from", ms, "--lines=2-3",
                                "--quote-for=node-1", "--out=" + frag,
                                "--material-out=" + mat], cwd=d)
        assert rc == 0, err[-200:]
        plan = os.path.join(d, "plan2.json")
        ex = os.path.join(d, "摘录2.md")
        rc, _o, out, err = run(["material-plan", mat, "--out=" + plan,
                                "--approve", "--excerpt=" + ex], cwd=d)
        assert rc == 2 and "E_MATERIAL_NEEDS_REVIEW" in err, err[-200:]
        rc, _o, out, err = run(["material-plan", mat, "--out=" + plan,
                                "--approve", "--excerpt=" + ex, "--reviewed"], cwd=d)
        assert rc == 0, err[-200:]
        shutil.copyfile(TPL, os.path.join(d, "fig7.html"))
        t7 = rd(os.path.join(d, "fig7.html")).decode("utf-8")
        t7 = t7.replace("</body>",
                        '<div class="src">\n' + rd(frag).decode("utf-8")
                        + "</div>\n</body>", 1)
        io.open(os.path.join(d, "fig7.html"), "wb").write(t7.encode("utf-8"))
        png = os.path.join(d, "fig7.png")
        pair = os.path.join(d, "fig7.png.pair.json")
        rc, _o, out, err = run(["render", os.path.join(d, "fig7.html"), png,
                                "--canvas=2400x1700", "--template=mainline-cn",
                                "--pair=" + pair], cwd=d)
        assert rc == 0, err[-300:]
        rc, j, out, err = run(["gate", png, os.path.join(d, "fig7.html"),
                               "--lang=cn", "--canvas=2400x1700",
                               "--slack-max=500", "--pair=" + pair,
                               "--draft=" + ex, "--material-plan=" + plan], cwd=d)
        assert rc == 0 and j.get("ok") is True and j.get("fails") == [], out[-400:]
        qm = j.get("quote_map") or []
        assert len(qm) == 2 and all(q["resolved"] is True for q in qm), repr(qm)
        ex_txt = rd(ex).decode("utf-8")
        assert ex_txt.strip() == "跑检查：图上要标出先后顺序。\n改文档：把改动写进说明文档。", repr(ex_txt)
        _html7 = rd(os.path.join(d, "fig7.html")).decode("utf-8")
        for _ln in ex_txt.strip().split("\n"):
            assert _ln in _html7, repr(_ln)

    def c8_zero_change():
        if not os.path.isfile(OLD_G):
            print("  （同级 0.9.1_dev 旧包不在，零变化对拍跳过）")
            return
        old_root = os.path.dirname(OLD_G)
        old_ex = os.path.join(old_root, "examples", "success_main")
        wd = os.path.join(tmp, "wd8")
        os.makedirs(wd)
        reps = {}
        for tag, g, ex in (("old", OLD_G, old_ex), ("new", G, EX)):
            rc, j, out, err = run(["gate", os.path.join(ex, "fig.png"),
                                   os.path.join(ex, "fig.html"), "--lang=cn",
                                   "--canvas=2400x1700", "--slack-max=100",
                                   "--pair=" + os.path.join(ex, "pair.json"),
                                   "--draft=" + os.path.join(ex, "文字稿.md"),
                                   "--workdir=" + wd], g=g, cwd=tmp)
            assert rc == 0 and j.get("ok") is True, out[-300:]
            reps[tag] = j

        def _norm(x, root):
            if isinstance(x, dict):
                return {k: _norm(v, root) for k, v in x.items()}
            if isinstance(x, list):
                return [_norm(v, root) for v in x]
            if isinstance(x, str):
                return x.replace(root, "<pkg>")
            return x

        a = dict(reps["old"]); b = dict(reps["new"])
        # 升版后 pair 的 package_version／sha 必不同（regen 重生），只比闸行为面：
        # 去掉包版本与 inputs.pair.sha256，路径按各自包根归一。
        for rep in (a, b):
            rep.pop("package_version", None)
            pair_in = (rep.get("inputs") or {}).get("pair")
            if isinstance(pair_in, dict):
                pair_in.pop("sha256", None)
            # 0.9.2 对外化只改了探针 JS 里的注释文本（行为零变化），源码文本哈希必变；
            # 跨版本零变化对拍不比 probe_js_sha。
            link_src = rep.get("link_source")
            if isinstance(link_src, dict):
                link_src.pop("probe_js_sha", None)
        assert _norm(a, old_root) == _norm(b, os.path.dirname(G)), "报告逐键不同"
        assert reps["new"].get("quote_map") == []

    case("1 quote_map 行号纯函数（3 块 5 行）", c1_rows_pos)
    case("2 gate 链行号＋payload 不含 quote_map", c2_gate_lines)
    case("3 src-from 正例（片段／转义／素材逐字节）", c3_positive)
    case("4 --fig 校验（命中／未命中／读不到／解析错）", c4_fig_check)
    case("5 错误面（lines 四 detail／quote-for 三码）", c5_errors)
    case("6 写盘面（包内／目录／源别名／同址）", c6_write_faces)
    case("7 素材闸链路（needs_review→gate 绿）", c7_material_chain)
    case("8 零变化（旧/新报告逐键同）", c8_zero_change)

    print("=" * 60)
    print("用例 %d：PASS %d／FAIL %d" % (total, ok, len(fails)))
    print("RESULT %s" % ("PASS" if not fails else "FAIL"))
    for f in fails:
        print("  " + f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())