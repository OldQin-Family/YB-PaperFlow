# -*- coding: utf-8 -*-
"""0.4 文本层回归（独立于 6 正 9 坏）：draft-lock／terms-check／gate 组合。"""
import atexit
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


def write_json(path, obj):
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _tmp(prefix):
    """DOC-3：建临时目录并登记退出清理，跑完不留垃圾。"""
    d = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def main():
    tmp = _tmp("paperflow_text_")
    draft = os.path.join(EX, "文字稿.md")
    png = os.path.join(EX, "fig.png")
    html = os.path.join(EX, "fig.html")
    pair = os.path.join(EX, "pair.json")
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

    def test_lock_shape():
        lock = os.path.join(tmp, "draft.lock.json")
        confirm = os.path.join(tmp, "确认来源.json")
        shutil.copyfile(os.path.join(EX, "确认来源.json"), confirm)
        rc, obj, raw = run(["draft-lock", draft, "--out", lock, "--by", "样例客户",
                            "--confirm", confirm])
        assert rc == 0, raw
        assert obj and obj["schema"] == "yb-paperflow-draft-lock/2", raw
        assert obj["content_chars"] == 555, obj
        assert obj["bytes"] == 1811, obj
        conf = obj["confirmation"]
        for key in ("kind", "ref", "source", "sha256", "bytes"):
            assert conf.get(key) not in (None, ""), (key, obj)
        assert conf["source"] == "确认来源.json", conf
        assert os.path.isabs(conf["source"]) is False, conf
        loaded = json.load(io.open(lock, encoding="utf-8"))
        assert loaded["sha256"] == obj["sha256"], "lock 回读不一致"
        assert loaded["confirmation"] == conf, "confirmation 回读不一致"

    def test_gate_with_lock_terms():
        lock = os.path.join(EX, "draft-lock.json")
        terms = os.path.join(EX, "terms.json")
        report = os.path.join(tmp, "gate.json")
        rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                            "--pair", pair, "--draft", draft,
                            "--draft-lock", lock, "--terms", terms,
                            "--report", report])
        assert rc == 0, raw
        assert obj and obj["ok"] is True, raw
        assert obj["draft"]["missing"] == [], obj
        assert obj["draft_lock"]["checked"] is True, obj
        assert obj["draft_lock"]["confirmation"]["checked"] is True, obj
        assert obj["terms"]["terms"] == 5, obj

    def test_lock_tamper():
        lock = os.path.join(EX, "draft-lock.json")
        tampered = os.path.join(tmp, "draft-crlf.md")
        raw_bytes = io.open(draft, "rb").read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        io.open(tampered, "wb").write(raw_bytes)
        rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                            "--pair", pair, "--draft", tampered,
                            "--draft-lock", lock])
        assert rc == 1, raw
        assert obj and obj["ok"] is False, raw
        assert any("E_DRAFT_LOCK" in f for f in obj["fails"]), obj
        assert obj["draft"]["missing"] == [], obj

    def test_terms_forbidden():
        terms = os.path.join(tmp, "terms-bad.json")
        write_json(terms, {"schema": "yb-paperflow-terms/1", "terms": [
            {"preferred": "数据", "forbidden": ["CSV"], "required": False}]})
        rc, obj, raw = run(["terms-check", draft, "--terms", terms])
        assert rc == 1, raw
        assert obj and obj["ok"] is False, raw
        assert any("E_TERMS" in f and "forbidden" in f for f in obj["fails"]), obj

    def test_terms_required_missing():
        terms = os.path.join(tmp, "terms-missing.json")
        write_json(terms, {"schema": "yb-paperflow-terms/1", "terms": [
            {"preferred": "不存在的术语", "forbidden": [], "required": True}]})
        rc, obj, raw = run(["terms-check", draft, "--terms", terms])
        assert rc == 1, raw
        assert obj and obj["ok"] is False, raw
        assert any("E_TERMS" in f and "required_missing" in f for f in obj["fails"]), obj

    def test_gate_lock_needs_draft():
        lock = os.path.join(EX, "draft-lock.json")
        rc, obj, raw = run(["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                            "--pair", pair, "--draft-lock", lock])
        assert rc == 2, raw
        assert "--draft" in raw, raw

    case("draft-lock 记录 /2 锁与确认来源", test_lock_shape)
    case("gate 冻稿＋术语全绿", test_gate_with_lock_terms)
    case("改字节但内容字不变：E_DRAFT_LOCK 拦下", test_lock_tamper)
    case("术语禁用写法命中：E_TERMS", test_terms_forbidden)
    case("required 术语缺位：E_TERMS", test_terms_required_missing)
    case("gate --draft-lock 缺 --draft：exit 2", test_gate_lock_needs_draft)

    for st, name, detail in results:
        print("%s  %-32s%s" % (st, name, ("｜" + detail) if detail else ""))
    print("\n文本层 %d/%d ｜ 中间件 %s" % (ok, total, tmp))
    print("总体判定：%s 文本层 %d/%d" % ("PASS" if ok == total else "FAIL", ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
