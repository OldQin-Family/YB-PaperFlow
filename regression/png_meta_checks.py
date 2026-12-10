# -*- coding: utf-8 -*-
"""217 P1-02 最小回归：png-meta 把 eXIf 的有理数（IFDRational）转 JSON 安全值。

覆盖：
1) Pillow 现写 PNG，eXIf 里 XResolution/YResolution = IFDRational(72,1)；
2) `png-meta <png> --json`：rc=0、JSON 可解析、has_exif=true、两值为数值 72.0、
   无 TypeError／Traceback；
3) `png-meta <png> --report`：rc=0、report 可解析。

本脚本只关闭 P1-02 的最小回归，不关闭 P1-06（S13 文档与完整回归仍挂账）。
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
G = os.path.join(ROOT, "paperflow.py")

FAILS = []


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + str(detail)[:220]) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def run(args, cwd=ROOT):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-B", G] + args, cwd=cwd,
                       capture_output=True, env=env)
    return (p.returncode, p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace"))


def main():
    home = tempfile.mkdtemp(prefix="ybpf-pngmeta-checks-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    try:
        from PIL import Image
        from PIL.TiffImagePlugin import IFDRational
    except ImportError as e:
        check("Pillow 可用（生成含 eXIf 的夹具）", False, str(e))
        print("FAIL 1 项：Pillow 缺失")
        return 1

    png = os.path.join(home, "exif72.png")
    im = Image.new("RGB", (8, 8), (250, 248, 242))
    ex = im.getexif()
    ex[282] = IFDRational(72, 1)   # XResolution
    ex[283] = IFDRational(72, 1)   # YResolution
    im.save(png, "PNG", exif=ex.tobytes())
    im.close()
    check("0 夹具 PNG 生成且带 eXIf 块",
          os.path.getsize(png) > 0
          and b"eXIf" in io.open(png, "rb").read())

    # 1) --json
    rc, out, err = run(["png-meta", png, "--json"])
    blob = out + err
    check("1 png-meta --json → rc=0", rc == 0, blob[:220])
    check("1 无 TypeError／Traceback", "TypeError" not in blob
          and "Traceback" not in blob, blob[:220])
    obj = None
    try:
        obj = json.loads(out)
    except Exception as e:
        obj = None
        check("1 JSON 可解析", False, str(e))
    check("1 JSON 可解析", isinstance(obj, dict))
    if isinstance(obj, dict):
        check("1 has_exif=true", obj.get("has_exif") is True, obj.get("has_exif"))
        tags = (obj.get("exif") or {}).get("tags") or {}
        check("1 XResolution=数值 72.0",
              tags.get("XResolution") == 72.0, repr(tags.get("XResolution")))
        check("1 YResolution=数值 72.0",
              tags.get("YResolution") == 72.0, repr(tags.get("YResolution")))

    # 2) --report
    rep = os.path.join(home, "pm.json")
    rc, out, err = run(["png-meta", png, "--report", rep])
    check("2 png-meta --report → rc=0", rc == 0, (out + err)[:220])
    check("2 report 文件可解析", os.path.isfile(rep)
          and isinstance(json.load(io.open(rep, encoding="utf-8")), dict))

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（eXIf 有理数转 JSON 安全值 --json/--report 两条路径）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
