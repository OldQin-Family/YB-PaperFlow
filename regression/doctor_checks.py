# -*- coding: utf-8 -*-
"""217 P1-04 回归：doctor 版本探测 SystemExit 捕获＋Edge 调用层异常不逃逸。

两类注入（进程内 import paperflow，monkeypatch `_ps_exe`）：
1) 第一次返回真实 PowerShell 路径、第二次（版本探测点）抛 SystemExit：
   无异常逃逸、edge_version=unknown、无 Traceback；
2) `_ps_exe` 始终抛 SystemExit：doctor 体面 rc=1，fails 含 doctor:ps，
   并含 Edge 调用层失败码（E_EDGE_HOST_PIPE／E_EDGE_SCREENSHOT），无 Traceback。

workdir 落临时目录；不改包内样例。
"""
import atexit
import contextlib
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


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + str(detail)[:220]) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def _doctor(home):
    """调 doctor_main(json_out=True)，返回 (rc, obj, 异常, stdout)。"""
    buf = io.StringIO()
    err = None
    rc = None
    try:
        with contextlib.redirect_stdout(buf):
            rc = pf.doctor_main(json_out=True, workdir=home)
    except BaseException as e:      # noqa: B901 —— 逃逸本身就是被断言的对象
        err = e
    out = buf.getvalue()
    obj = None
    try:
        obj = json.loads(out)
    except Exception:
        obj = None
    return rc, obj, err, out


def main():
    home = tempfile.mkdtemp(prefix="ybpf-doctor-checks-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    orig = pf._ps_exe
    real = orig()

    # 1) 第二次（版本探测点）抛 SystemExit
    calls = [0]

    def fake_second():
        calls[0] += 1
        if calls[0] == 2:
            raise SystemExit("doctor:ps injected")
        return real

    pf._ps_exe = fake_second
    try:
        rc1, o1, e1, out1 = _doctor(home)
    finally:
        pf._ps_exe = orig
    check("1 无异常逃逸", e1 is None, repr(e1))
    check("1 版本探测落 unknown",
          isinstance(o1, dict) and (o1.get("edge") or {}).get("version") == "unknown",
          (o1 or {}).get("edge"))
    check("1 JSON 可解析且无 Traceback",
          isinstance(o1, dict) and "Traceback" not in out1, out1[:160])

    # 2) 始终抛 SystemExit
    def fake_always():
        raise SystemExit("doctor:ps injected")

    pf._ps_exe = fake_always
    try:
        rc2, o2, e2, out2 = _doctor(home)
    finally:
        pf._ps_exe = orig
    check("2 无异常逃逸（缺 PowerShell 不逃逸）", e2 is None, repr(e2))
    check("2 doctor rc=1", rc2 == 1, repr(rc2))
    fails2 = (o2 or {}).get("fails") or []
    check("2 fails 含 doctor:ps", "doctor:ps" in fails2, fails2)
    check("2 fails 含 E_EDGE_HOST_PIPE",
          any("E_EDGE_HOST_PIPE" in x for x in fails2), fails2)
    check("2 fails 含 E_EDGE_SCREENSHOT",
          any("E_EDGE_SCREENSHOT" in x for x in fails2), fails2)
    check("2 无 Traceback", "Traceback" not in out2, out2[:160])

    # 3) 就绪分支按图型分流（环境不绿则 SKIP，不算失败）
    pf._ps_exe = orig
    rc3, o3, e3, out3 = _doctor(home)
    if isinstance(o3, dict) and o3.get("ok") is True:
        nx = o3.get("next") or []
        check("3 就绪 next 含主线三棒", any("三棒" in x for x in nx), nx)
        check("3 就绪 next 含泳道 link --apply",
              any("泳道" in x and "link --apply" in x for x in nx), nx)
        check("3 就绪 next 至少 3 条", len(nx) >= 3, len(nx))
    else:
        print("SKIP  3 环境未全绿，跳过就绪文案断言")

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（版本探测 SystemExit 捕获＋恒抛时 doctor 体面 rc=1）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
