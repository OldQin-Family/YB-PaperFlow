# -*- coding: utf-8 -*-
"""0.4.2 确认来源回归：draft-lock --confirm 必填与格式、/2 锁来源复核、/1 旧锁兼容。"""
import hashlib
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
    obj = None
    for text in (out, err):
        try:
            obj = json.loads(text)
            break
        except Exception:
            pass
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
    tmp = _tmp("paperflow_confirm_")
    draft = os.path.join(EX, "文字稿.md")
    png = os.path.join(EX, "fig.png")
    html = os.path.join(EX, "fig.html")
    pair = os.path.join(EX, "pair.json")
    terms = os.path.join(EX, "terms.json")
    conf_src = os.path.join(EX, "确认来源.json")
    conf = os.path.join(tmp, "确认来源.json")
    shutil.copyfile(conf_src, conf)
    lock = os.path.join(tmp, "draft.lock.json")
    gate_base = ["gate", png, html, "--lang=cn", "--canvas=2400x1700",
                 "--slack-max=100", "--pair", pair, "--draft", draft, "--terms", terms]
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

    def build_lock():
        rc, obj, raw = run(["draft-lock", draft, "--out", lock, "--by", "样例客户",
                            "--confirm", conf])
        assert rc == 0, raw
        return obj

    good = build_lock()

    def test_valid_source():
        obj = good
        assert obj["schema"] == "yb-paperflow-draft-lock/2", obj
        c = obj["confirmation"]
        assert set(["kind", "ref", "source", "sha256", "bytes"]) <= set(c), c
        assert c["kind"] == "chat" and c["ref"] == "demo:client-confirm-20261123", c
        assert c["source"] == "确认来源.json" and not os.path.isabs(c["source"]), c
        rawc = io.open(conf, "rb").read()
        assert c["sha256"] == hashlib.sha256(rawc).hexdigest(), c
        assert c["bytes"] == len(rawc), c
        rc, rep, raw = run(gate_base + ["--draft-lock", lock])
        assert rc == 0, raw
        assert rep["ok"] is True and rep["fails"] == [], rep
        cl = rep["draft_lock"]["confirmation"]
        assert cl["checked"] is True and cl["kind"] == "chat", cl

    def test_confirm_required():
        lock2 = os.path.join(tmp, "no-confirm.lock.json")
        rc, obj, raw = run(["draft-lock", draft, "--out", lock2, "--by", "样例客户"])
        assert rc == 2, raw
        assert "confirm_source_required" in raw, raw
        assert not os.path.exists(lock2), "缺 --confirm 不许落锁"

    def test_kind_invalid():
        bad = os.path.join(tmp, "confirm-bad-kind.json")
        write_json(bad, {"schema": "yb-paperflow-confirmation/1",
                         "kind": "phone", "ref": "demo:bad"})
        lock3 = os.path.join(tmp, "bad-kind.lock.json")
        rc, obj, raw = run(["draft-lock", draft, "--out", lock3, "--by", "样例客户",
                            "--confirm", bad])
        assert rc == 2, raw
        assert "confirm_kind" in raw, raw
        assert not os.path.exists(lock3), "kind 非法不许落锁"

    def test_lock_sha_tamper():
        bad = dict(good)
        bad["confirmation"] = dict(good["confirmation"])
        bad["confirmation"]["sha256"] = "deadbeef"
        badlock = os.path.join(tmp, "tamper-sha.lock.json")
        write_json(badlock, bad)
        rc, rep, raw = run(gate_base + ["--draft-lock", badlock])
        assert rc == 1, raw
        assert rep["ok"] is False, rep
        assert any("E_DRAFT_LOCK" in f and "confirmation_sha256" in f
                   for f in rep["fails"]), rep
        bad2 = dict(good)
        bad2["confirmation"] = dict(good["confirmation"])
        bad2["confirmation"]["sha256"] = "0" * 64
        badlock2 = os.path.join(tmp, "tamper-sha2.lock.json")
        write_json(badlock2, bad2)
        rc, rep, raw = run(gate_base + ["--draft-lock", badlock2])
        assert rc == 1, raw
        assert any("confirmation_sha256" in f for f in rep["fails"]), rep

    def test_old_lock_compat():
        old = {k: v for k, v in good.items() if k != "confirmation"}
        old["schema"] = "yb-paperflow-draft-lock/1"
        oldlock = os.path.join(tmp, "old-v1.lock.json")
        write_json(oldlock, old)
        rc, rep, raw = run(gate_base + ["--draft-lock", oldlock])
        assert rc == 0, raw
        assert rep["ok"] is True and rep["fails"] == [], rep
        assert "confirmation" not in rep["draft_lock"], rep["draft_lock"]

    case("有效来源：锁 /2＋gate 绿", test_valid_source)
    case("缺 --confirm：exit 2＋不落锁", test_confirm_required)
    case("kind 非法：exit 2＋不落锁", test_kind_invalid)
    case("改锁里 confirmation 的 sha256：E_DRAFT_LOCK", test_lock_sha_tamper)
    case("旧 /1 锁：gate 兼容仍绿", test_old_lock_compat)

    for st, name, detail in results:
        print("%s  %-34s%s" % (st, name, ("｜" + detail) if detail else ""))
    print("\n确认来源 %d/%d ｜ 中间件 %s" % (ok, total, tmp))
    print("总体判定：%s 确认来源 %d/%d" % ("PASS" if ok == total else "FAIL", ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
