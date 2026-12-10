# -*- coding: utf-8 -*-
"""#20 render 同目录警告专项回归（4/4）。

1) 跨目录：html 在 A、png 在 B、--pair 默认 → rc=0；warnings 1 条含
   「HTML 与 PNG 不在同一目录」；stderr 含 [warn]；pair 的 html.path 带 .. 或 /；
2) 同目录：三件同目录 → warnings==[]、stderr 无 [warn]；
3) pair 第三目录：html／png 同目录、--pair 指到 C → warnings 含
   「pair 不在 PNG 同目录」；
4) build 跨目录：整体 rc=0；.build.json 的 render 段 warnings 非空、
   顶层 warnings 非空。
断言只用「含关键词」，不锁全句。全部包外临时目录，跑完自清。
"""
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
PY = os.path.join(ROOT, "paperflow.py")
EX = os.path.join(ROOT, "examples", "success_main", "fig.html")

TMP = tempfile.mkdtemp(prefix="ybpf-render-20-")
atexit.register(shutil.rmtree, TMP, ignore_errors=True)

RESULTS = []


def _run(args):
    p = subprocess.run([sys.executable, "-B", PY] + args, cwd=ROOT,
                       capture_output=True)
    return (p.returncode,
            p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace"))


def _json(text):
    try:
        return json.loads(text)
    except Exception:
        return None


def _check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + ("｜" + detail if detail else ""))


def main():
    # 1) 跨目录
    a, b = os.path.join(TMP, "a"), os.path.join(TMP, "b")
    os.makedirs(a)
    os.makedirs(b)
    shutil.copyfile(EX, os.path.join(a, "fig.html"))
    rc, out, err = _run(["render", os.path.join(a, "fig.html"),
                         os.path.join(b, "fig.png"),
                         "--canvas=2400x1700", "--template=mainline-cn", "--pair"])
    obj = _json(out) or {}
    warns = obj.get("warnings") or []
    pair = os.path.join(b, "fig.png.pair.json")
    hpath = ""
    try:
        hpath = (json.load(io.open(pair, encoding="utf-8")).get("html") or {}).get("path") or ""
    except Exception:
        pass
    _check("1 跨目录 render rc=0", rc == 0, rc)
    _check("1 warnings 1 条含「HTML 与 PNG 不在同一目录」",
           len(warns) == 1 and "HTML 与 PNG 不在同一目录" in warns[0],
           json.dumps(warns, ensure_ascii=False)[:160])
    _check("1 stderr 含 [warn]", "[warn]" in err, err[:160])
    _check("1 pair html.path 带 .. 或 /", (".." in hpath or "/" in hpath), hpath)

    # 2) 同目录
    c = os.path.join(TMP, "c")
    os.makedirs(c)
    shutil.copyfile(EX, os.path.join(c, "fig.html"))
    rc2, out2, err2 = _run(["render", os.path.join(c, "fig.html"),
                            os.path.join(c, "fig.png"),
                            "--canvas=2400x1700", "--template=mainline-cn", "--pair"])
    obj2 = _json(out2) or {}
    _check("2 同目录 render rc=0", rc2 == 0, rc2)
    _check("2 warnings==[]", obj2.get("warnings") == [],
           json.dumps(obj2.get("warnings"), ensure_ascii=False))
    _check("2 stderr 无 [warn]", "[warn]" not in err2, err2[:160])

    # 3) pair 第三目录
    d, pdir = os.path.join(TMP, "d"), os.path.join(TMP, "p")
    os.makedirs(d)
    os.makedirs(pdir)
    shutil.copyfile(EX, os.path.join(d, "fig.html"))
    rc3, out3, _err3 = _run(["render", os.path.join(d, "fig.html"),
                             os.path.join(d, "fig.png"),
                             "--canvas=2400x1700", "--template=mainline-cn",
                             "--pair=" + os.path.join(pdir, "p.json")])
    obj3 = _json(out3) or {}
    _check("3 pair 第三目录 render rc=0", rc3 == 0, rc3)
    _check("3 warnings 含「pair 不在 PNG 同目录」",
           any("pair 不在 PNG 同目录" in w for w in (obj3.get("warnings") or [])),
           json.dumps(obj3.get("warnings"), ensure_ascii=False)[:160])

    # 4) build 跨目录
    e, f = os.path.join(TMP, "e"), os.path.join(TMP, "f")
    os.makedirs(e)
    os.makedirs(f)
    shutil.copyfile(EX, os.path.join(e, "fig.html"))
    rep = os.path.join(TMP, "build_gate.json")
    rc4, out4, err4 = _run(["build", os.path.join(e, "fig.html"),
                            os.path.join(f, "fig.png"),
                            "--canvas=2400x1700", "--template=mainline-cn",
                            "--report=" + rep, "--redact"])
    build_json = os.path.splitext(rep)[0] + ".build.json"
    bobj = {}
    try:
        bobj = json.load(io.open(build_json, encoding="utf-8"))
    except Exception:
        pass
    stages = bobj.get("stages") or []
    rst = next((s for s in stages if s.get("name") == "render"), {}) or {}
    _check("4 build 跨目录 rc=0", rc4 == 0, err4[:160])
    _check("4 render stage warnings 非空", bool(rst.get("warnings")),
           json.dumps(rst.get("warnings"), ensure_ascii=False)[:160])
    _check("4 顶层 warnings 非空", bool(bobj.get("warnings")),
           json.dumps(bobj.get("warnings"), ensure_ascii=False)[:160])

    # 5) #30 P2-5：模板不符判词补「各模板高」（#29 B-2 回归）
    bad_bleed = os.path.join(ROOT, "regression", "cases", "bad_bleed.html")
    rc5, out5, err5 = _run(["render", bad_bleed,
                            os.path.join(TMP, "x1900.png"),
                            "--canvas=2400x1900", "--template=swimlane4-cn"])
    _check("5 模板不符判词含各模板高与 swimlane4-cn=1700",
           rc5 == 1 and "各模板高" in (out5 + err5)
           and "swimlane4-cn=1700" in (out5 + err5), (out5 + err5)[:200])

    cases = {}
    for name, good, _ in RESULTS:
        cases.setdefault(name.split(" ")[0], []).append(good)
    ok = sum(1 for goods in cases.values() if all(goods))
    total = len(cases)
    print("\nrender 警告 %d/%d" % (ok, total))
    print("总体判定：%s render 警告 %d/%d"
          % ("PASS" if ok == total else "FAIL", ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())