# -*- coding: utf-8 -*-
"""#25 cold-start 回归：静态汇总八组。

1) good 路径（monkeypatch manifest）：schema/ok/fails/version/key_files/templates/environment；
2) stdout 单对象：cold_start_main 输出可一次 json.loads、rc=0、无 Traceback、全 ASCII；
3) 缺 Edge：显式不存在路径 → ok=false、edge.ok=false、problem 非空、fails 含 edge；
4) PowerShell 注入（抛 SystemExit）→ powershell.ok=false、fails 含 powershell、edge.version=unknown；
5) 字体注入 (False,False,[]) → fonts.ok=false、fails 含 fonts；
6) manifest 注入（present=false）→ package.manifest.present=false、ok=false、fails 含 manifest；
7) 无写盘：cold_start_main 前后 ROOT 全量路径＋大小＋sha256 不变；
8) CLI 挂点：--help rc=0 含签名，--bad／extra rc=2。

进程内 import paperflow；不启 Edge 截图、不写盘。临时目录仅测试用，跑完清。
"""
import atexit
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import paperflow as pf  # noqa: E402

FAILS = []
KEY_ORDER = ("paperflow.py", "SKILL.md", "README.md", "components.md",
             "references/gate-codes.md", "references/pitfalls.md",
             "MANIFEST.sha256", "MANIFEST.files.txt")


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name,
                        ("｜" + str(detail)[:220]) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def _blank_man(present=False):
    return {"manifest_present": present, "malformed": [], "duplicate": [],
            "missing_records": [], "extra_files": [], "hash_mismatch": [],
            "size_mismatch": [], "count_mismatch": [], "path_violations": [],
            "total": 0, "package_total": 0, "declared_total": None, "ok": False}


def _good_man():
    d = _blank_man(True)
    d.update({"total": 79, "package_total": 79, "declared_total": 79, "ok": True})
    return d


def _snap(root):
    out = {}
    for dp, _dn, fns in os.walk(root):
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            try:
                b = io.open(p, "rb").read()
            except OSError:
                out[rel] = (-1, None)
                continue
            out[rel] = (len(b), hashlib.sha256(b).hexdigest())
    return out


def _call_main(edge=None):
    buf = io.StringIO()
    err = None
    rc = None
    try:
        with contextlib.redirect_stdout(buf):
            rc = pf.cold_start_main(edge=edge)
    except BaseException as e:      # noqa: B901 —— 逃逸本身就是被断言对象
        err = e
    return rc, buf.getvalue(), err


def _call_body(args):
    buf = io.StringIO()
    rc = None
    with contextlib.redirect_stdout(buf):
        rc = pf._main_body(args)
    return rc, buf.getvalue()


def main():
    home = tempfile.mkdtemp(prefix="ybpf-cold-start-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    orig_man, orig_ps, orig_fonts = (pf._manifest_check, pf._ps_exe,
                                     pf._fonts_installed)

    # 1) good 路径
    pf._manifest_check = lambda pkg=None: _good_man()
    try:
        rep = pf.cold_start_report()
    finally:
        pf._manifest_check = orig_man
    check("1 schema", rep.get("schema") == "yb-paperflow-cold-start/1", rep.get("schema"))
    check("1 ok=true 且 fails=[]", rep.get("ok") is True and rep.get("fails") == [],
          rep.get("fails"))
    check("1 package.version=SKILL frontmatter（升版不再改测试）",
          rep["package"].get("version") == pf._package_version(),
          rep["package"].get("version"))
    check("1 package.files>0", isinstance(rep["package"].get("files"), int)
          and rep["package"]["files"] > 0, rep["package"].get("files"))
    kf = rep["package"].get("key_files") or []
    check("1 key_files=8 且顺序固定",
          len(kf) == 8 and tuple(x.get("path") for x in kf) == KEY_ORDER,
          [x.get("path") for x in kf])
    # 0.9 C1：kinds 加 mainline-compact5-cn 键 → templates count 5→6（同一口径，语义不变）
    check("1 templates.count=6 且 ok", rep["templates"].get("count") == 6
          and rep["templates"].get("ok") is True, rep["templates"].get("missing"))
    tpl_ok = True
    for x in rep["templates"].get("items") or []:
        p = os.path.join(ROOT, x["path"])
        b = io.open(p, "rb").read()
        if x["bytes"] != len(b) or x["sha256"] != hashlib.sha256(b).hexdigest():
            tpl_ok = False
    check("1 templates 六件哈希与实物一致", tpl_ok)
    env = rep.get("environment") or {}
    check("1 environment 五子项齐",
          all(k in env for k in ("platform", "python", "pillow",
                                 "powershell", "edge", "fonts")), list(env))

    # 2) stdout 单对象
    pf._manifest_check = lambda pkg=None: _good_man()
    try:
        rc2, out2, err2 = _call_main()
    finally:
        pf._manifest_check = orig_man
    obj2 = None
    try:
        obj2 = json.loads(out2)
    except Exception:
        obj2 = None
    check("2 无异常逃逸", err2 is None, repr(err2))
    check("2 rc=0", rc2 == 0, rc2)
    check("2 stdout 单对象可解析", isinstance(obj2, dict), out2[:160])
    check("2 无 Traceback", "Traceback" not in out2)
    check("2 全 ASCII（ensure_ascii=True）",
          all(ord(c) < 128 for c in out2))

    # 3) 缺 Edge
    bad = os.path.join(home, "no_edge", "msedge.exe")
    rep3 = pf.cold_start_report(edge=bad)
    check("3 ok=false 且 fails 含 edge",
          rep3.get("ok") is False and "edge" in (rep3.get("fails") or []),
          rep3.get("fails"))
    check("3 edge.ok=false 且有 problem",
          rep3["environment"]["edge"].get("ok") is False
          and rep3["environment"]["edge"].get("problem"), rep3["environment"]["edge"])

    # 4) PowerShell 注入
    def ps_boom():
        raise SystemExit("cold-start:ps injected")

    pf._ps_exe = ps_boom
    try:
        rep4 = pf.cold_start_report()
    except BaseException as e:      # noqa: B901
        rep4 = {"_err": repr(e)}
    finally:
        pf._ps_exe = orig_ps
    check("4 无异常逃逸", "_err" not in rep4, rep4.get("_err"))
    check("4 powershell.ok=false 且 fails 含 powershell",
          rep4["environment"]["powershell"].get("ok") is False
          and "powershell" in (rep4.get("fails") or []), rep4.get("fails"))
    check("4 edge.version=unknown",
          rep4["environment"]["edge"].get("version") == "unknown",
          rep4["environment"]["edge"].get("version"))

    # 5) 字体注入
    pf._fonts_installed = lambda: (False, False, [])
    try:
        rep5 = pf.cold_start_report()
    finally:
        pf._fonts_installed = orig_fonts
    check("5 fonts.ok=false 且 fails 含 fonts",
          rep5["environment"]["fonts"].get("ok") is False
          and "fonts" in (rep5.get("fails") or []), rep5.get("fails"))
    check("5 detect_failed=false（有探测结果）",
          rep5["environment"]["fonts"].get("detect_failed") is False,
          rep5["environment"]["fonts"])

    # 6) manifest 注入
    pf._manifest_check = lambda pkg=None: _blank_man(False)
    try:
        rep6 = pf.cold_start_report()
    finally:
        pf._manifest_check = orig_man
    check("6 manifest.present=false", rep6["package"]["manifest"].get("present") is False,
          rep6["package"]["manifest"])
    check("6 ok=false 且 fails 含 manifest",
          rep6.get("ok") is False and "manifest" in (rep6.get("fails") or []),
          rep6.get("fails"))

    # 7) 无写盘
    before = _snap(ROOT)
    pf._manifest_check = lambda pkg=None: _good_man()
    try:
        _call_main()
    finally:
        pf._manifest_check = orig_man
    after = _snap(ROOT)
    check("7 文件集合不变", set(before) == set(after),
          sorted(set(after) - set(before))[:6])
    check("7 字节与哈希不变", before == after,
          [k for k in before if before.get(k) != after.get(k)][:6])
    check("7 无新增 .mimosa／__pycache__",
          not [k for k in after if ".mimosa" in k and k not in before]
          and not [k for k in after if "__pycache__" in k and k not in before])

    # 8) CLI 挂点
    rc8, out8 = _call_body(["cold-start", "--help"])
    check("8 --help rc=0 且含签名",
          rc8 == 0 and "cold-start [--edge" in out8, (rc8, out8[:80]))
    rc9, _out9 = _call_body(["cold-start", "--bad"])
    check("8 --bad rc=2", rc9 == 2, rc9)
    rc10, _out10 = _call_body(["cold-start", "extra"])
    check("8 extra rc=2", rc10 == 2, rc10)

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（cold-start 静态汇总八组）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
