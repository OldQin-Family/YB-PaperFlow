# -*- coding: utf-8 -*-
"""0.4.1 术语反引号归一化回归（独立脚本）：稿／HTML／terms 三侧都按裸词匹配。"""
import atexit
import io
import json
import os
import subprocess
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
G = os.path.join(ROOT, "paperflow.py")


def run(args):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-B", G] + args, cwd=ROOT,
                       capture_output=True, env=env)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    try:
        obj = json.loads(out)
    except Exception:
        obj = None
    return p.returncode, obj, out + err


def write_json(path, obj):
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def write_text(path, text):
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)


def terms(preferred, forbidden=None, required=True):
    return {"schema": "yb-paperflow-terms/1", "terms": [
        {"preferred": preferred, "forbidden": forbidden or [], "required": required}]}


def _tmp(prefix):
    """DOC-3：建临时目录并登记退出清理，跑完不留垃圾。"""
    d = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def main():
    tmp = _tmp("paperflow_terms_")
    ok = 0
    total = 0
    results = []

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

    def test_backticked_draft():
        draft = os.path.join(tmp, "draft-a.md")
        terms_path = os.path.join(tmp, "terms-a.json")
        write_text(draft, "`gate` 是闸；`--pair` 是指纹。\n")
        write_json(terms_path, {"schema": "yb-paperflow-terms/1", "terms": [
            {"preferred": "gate", "required": True},
            {"preferred": "--pair", "required": True}]})
        rc, obj, raw = run(["terms-check", draft, "--terms", terms_path])
        assert rc == 0, raw
        assert obj and obj["ok"] is True, raw
        counts = {d["preferred"]: d["draft_count"] for d in obj["terms"]["detail"]}
        assert counts == {"gate": 1, "--pair": 1}, obj

    def test_backticked_term():
        draft = os.path.join(tmp, "draft-b.md")
        terms_path = os.path.join(tmp, "terms-b.json")
        write_text(draft, "--pair 是指纹。\n")
        write_json(terms_path, terms("`--pair`"))
        rc, obj, raw = run(["terms-check", draft, "--terms", terms_path])
        assert rc == 0, raw
        assert obj and obj["ok"] is True, raw
        assert obj["terms"]["detail"][0]["draft_count"] == 1, obj

    def test_backticked_forbidden():
        draft = os.path.join(tmp, "draft-c.md")
        terms_path = os.path.join(tmp, "terms-c.json")
        write_text(draft, "这里用了 prompt。\n")
        write_json(terms_path, terms("闸", forbidden=["`prompt`"], required=False))
        rc, obj, raw = run(["terms-check", draft, "--terms", terms_path])
        assert rc == 1, raw
        assert obj and obj["ok"] is False, raw
        assert any("E_TERMS" in f and "prompt" in f for f in obj["fails"]), obj

    case("反引号稿对裸术语", test_backticked_draft)
    case("反引号术语对裸稿", test_backticked_term)
    case("反引号禁用写法对裸稿", test_backticked_forbidden)

    for status, name, detail in results:
        print("%-4s  %-36s %s" % (status, name, detail))
    print("\n术语归一化 %d/%d ｜ 中间件 %s" % (ok, total, tmp))
    print("总体判定：%s 术语归一化 %d/%d" % ("PASS" if ok == total else "FAIL", ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
