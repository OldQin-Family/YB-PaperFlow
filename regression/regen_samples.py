# -*- coding: utf-8 -*-
"""regen_samples.py —— 成功样例产物快照重生成（#7-E）。

⚠ 这是【维护动作】，不是回归检查——**别加进 run.py 调度**。
用途：升版后按当前 `_package_version()`（读自 SKILL.md frontmatter）真跑重生成
三个成功样例的 `pair.json`（六列样例为 `fig.png.pair.json`）／`gate-report.json`／`draft-lock.json`，并刷新
`examples/README.md` 指纹表。禁止手改 version——手改只改了号，报告里的
`edge_version`／`checks`／`generated_at` 还是旧版本跑的，等于伪证。

用法：
    python -B regression/regen_samples.py --dry   # 只跑＋打印将写入的值，不回写
    python -B regression/regen_samples.py         # 真跑回写

规则：
- 全程临时目录（与包同盘，避开 pair_cross_drive），跑完删；
- 三个样例全部跑成功才回写；任何一步失败，样例一个字节不动，rc=1；
- `fail_pillwrap/gate-report.json` 0.9.1 起随包版本重生成（红件形态不变；文字稿与 HTML 不动，PNG／pair 只落临时）；
- 回写时把样例 JSON 行尾统一为 CRLF（与现盘一致）；
- `link --apply` 落在临时副本上并做幂等自检（apply 后副本应与样件逐字节同）。
"""
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
G = os.path.join(ROOT, "paperflow.py")
EX = os.path.join(ROOT, "examples")
DRY = "--dry" in sys.argv

import subprocess

PY = sys.executable
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")

SAMPLES = [
    ("success_main", "mainline-cn", "2400x1700"),
    ("success_swimlane4", "swimlane4-cn", "2400x1700"),
    ("success_swimlane6", "swimlane-cn", "2400x1700"),
]
BY = "样例客户（演示）"


def sha16(b):
    return hashlib.sha256(b).hexdigest()[:16]


def run(args, timeout=600):
    return subprocess.run([PY, "-B", G] + args, cwd=ROOT, capture_output=True,
                          env=ENV, timeout=timeout)


def crlf(b):
    """文本按 UTF-8 读入，行尾统一 CRLF 后回编码。"""
    t = b.decode("utf-8")
    t = t.replace("\r\n", "\n").replace("\n", "\r\n")
    return t.encode("utf-8")


def main():
    sys.path.insert(0, ROOT)
    import paperflow as pf  # noqa: E402

    pv = pf._package_version()
    print("当前包版本（_package_version，读自 SKILL.md frontmatter）＝", pv)
    print("模式：", "DRY（不回写）" if DRY else "真跑（回写）")

    # 临时工作区：与包同盘（D:），避开 pair_cross_drive
    tmp = tempfile.mkdtemp(prefix="ybpf-regen-", dir=os.path.dirname(ROOT))
    print("临时工作区：", tmp)

    results = {}   # rel -> (bytes_after_crlf, sha16, version)
    errors = []

    for name, template, canvas in SAMPLES:
        sdir = os.path.join(EX, name)
        tdir = os.path.join(tmp, name)
        os.makedirs(tdir, exist_ok=True)
        print("\n── %s ──" % name)

        # 0) 样例快照（回写安全网：任何一步失败都不动它们）
        before = {}
        for f in sorted(os.listdir(sdir)):
            fp = os.path.join(sdir, f)
            if os.path.isfile(fp):
                before[f] = io.open(fp, "rb").read()

        html_src = os.path.join(sdir, "fig.html")
        html_tmp = os.path.join(tdir, "fig.html")
        shutil.copyfile(html_src, html_tmp)

        # 1) link --apply（临时副本；幂等自检）
        p = run(["link", html_tmp, "--apply",
                 "--report=" + os.path.join(tdir, "link.json")])
        if p.returncode != 0:
            errors.append("%s: link --apply rc=%d %s" % (name, p.returncode,
                          p.stderr.decode("utf-8", "replace")[:200]))
            continue
        if io.open(html_tmp, "rb").read() != before["fig.html"]:
            errors.append("%s: link --apply 非幂等（apply 后副本与样件字节不同）" % name)
            continue
        print("  link --apply rc=0（幂等：apply 后副本与样件逐字节同）")

        # 2) render（临时目录内同盘；pair 相对引用 fig.html/fig.png）
        png_tmp = os.path.join(tdir, "fig.png")
        # F3.4：pair 落盘名跟样例目录实件名（main／swimlane4=pair.json，swimlane6=fig.png.pair.json）；
        # gate 报告 inputs.pair.path 随之与实件名一致，不造混批。
        pair_name = ("fig.png.pair.json"
                     if os.path.isfile(os.path.join(sdir, "fig.png.pair.json"))
                     else "pair.json")
        p = run(["render", html_tmp, png_tmp, "--canvas=" + canvas,
                 "--template=" + template,
                 "--pair=" + os.path.join(tdir, pair_name)])
        if p.returncode != 0:
            errors.append("%s: render rc=%d %s" % (name, p.returncode,
                          p.stderr.decode("utf-8", "replace")[:200]))
            continue
        if io.open(png_tmp, "rb").read() != before["fig.png"]:
            errors.append("%s: render 与样例 fig.png 字节不同（渲染非确定性，不回写）" % name)
            continue
        print("  render rc=0（PNG 与样例冻结件逐字节同：%s）" % sha16(before["fig.png"])[:8])

        # 3) draft-lock（锁要求确认来源与锁同目录；path 记样例文字稿绝对路径）
        shutil.copyfile(os.path.join(sdir, "确认来源.json"),
                        os.path.join(tdir, "确认来源.json"))
        p = run(["draft-lock", os.path.join(sdir, "文字稿.md"),
                 "--out=" + os.path.join(tdir, "draft-lock.json"),
                 "--by=" + BY, "--confirm=" + os.path.join(tdir, "确认来源.json")])
        if p.returncode != 0:
            errors.append("%s: draft-lock rc=%d %s" % (name, p.returncode,
                          p.stderr.decode("utf-8", "replace")[:200]))
            continue
        print("  draft-lock rc=0")

        # 4) gate（必须 ok=true）
        p = run(["gate", png_tmp, html_tmp, "--lang=cn", "--canvas=" + canvas,
                 "--slack-max=100",
                 "--pair=" + os.path.join(tdir, pair_name),
                 "--draft=" + os.path.join(sdir, "文字稿.md"),
                 "--draft-lock=" + os.path.join(tdir, "draft-lock.json"),
                 "--terms=" + os.path.join(sdir, "terms.json"),
                 "--report=" + os.path.join(tdir, "gate-report.json"), "--redact"])
        if p.returncode != 0:
            errors.append("%s: gate rc=%d %s" % (name, p.returncode,
                          p.stderr.decode("utf-8", "replace")[:200]))
            continue
        g = json.loads(p.stdout.decode("utf-8"))
        if g.get("ok") is not True or g.get("fails") != []:
            errors.append("%s: gate 未全绿 ok=%s fails=%s" % (name, g.get("ok"), g.get("fails")))
            continue
        print("  gate rc=0 ok=true fails=[]（checks_run=%s）" % g.get("checks_run"))

        # 5) 收集三件派生物（行尾 CRLF 化）；pair 名已在上面按实件定，原样回写。
        for src_name, dst_name in ((pair_name, pair_name),
                                   ("gate-report.json", "gate-report.json"),
                                   ("draft-lock.json", "draft-lock.json")):
            raw = io.open(os.path.join(tdir, src_name), "rb").read()
            data = crlf(raw)
            ver = ""
            try:
                ver = (json.loads(data.decode("utf-8")).get("package_version") or "")
            except Exception:
                pass
            results[os.path.join(name, dst_name)] = (data, sha16(data), ver)


    # 0.9.1 起：fail_pillwrap/gate-report.json 随包版本重生成（红件形态不变；
    # 文字稿与 HTML 不动，PNG／pair 只落临时）。
    fdir = os.path.join(EX, "fail_pillwrap")
    ftdir = os.path.join(tmp, "fail_pillwrap")
    os.makedirs(ftdir, exist_ok=True)
    fpng = os.path.join(ftdir, "fail.png")
    fpair = os.path.join(ftdir, "fail.png.pair.json")
    p = run(["render", os.path.join(fdir, "fig.html"), fpng,
             "--canvas=2400x2160", "--template=overview-cn", "--pair=" + fpair])
    if p.returncode != 0:
        errors.append("fail_pillwrap: render rc=%d %s"
                      % (p.returncode, p.stderr.decode("utf-8", "replace")[:200]))
    else:
        p = run(["gate", fpng, os.path.join(fdir, "fig.html"), "--lang=cn",
                 "--canvas=2400x2160", "--slack-max=500", "--pair=" + fpair,
                 "--report=" + os.path.join(ftdir, "gate-report.json"), "--redact"])
        fg = None
        try:
            fg = json.loads(p.stdout.decode("utf-8"))
        except ValueError:
            fg = None
        if p.returncode != 1 or not isinstance(fg, dict) or fg.get("ok") is not False \
                or not any("有胶囊折行" in str(x) for x in (fg.get("fails") or [])):
            errors.append("fail_pillwrap: gate 未按期拦下 rc=%d" % p.returncode)
        else:
            raw = io.open(os.path.join(ftdir, "gate-report.json"), "rb").read()
            data = crlf(raw)
            ver = ""
            try:
                ver = (json.loads(data.decode("utf-8")).get("package_version") or "")
            except Exception:
                pass
            if ver != pv:
                errors.append("fail_pillwrap: package_version=%r 不是 %r" % (ver, pv))
            else:
                results["fail_pillwrap/gate-report.json"] = (data, sha16(data), ver)
                print("\n── fail_pillwrap ──")
                print("  render rc=0 / gate rc=1（有胶囊折行）；报告 pv=%s" % ver)

    # 失败：样例一字不动
    if errors:
        print("\n".join("!! " + e for e in errors))
        print("任何一步失败——样例一个字节不动。rc=1")
        shutil.rmtree(tmp, ignore_errors=True)
        return 1

    print("\n三样例临时目录全绿。将回写 %d 件：" % len(results))
    for rel in sorted(results):
        data, h, ver = results[rel]
        print("  %-44s %7d B  %s  package_version=%s" % (rel, len(data), h, ver))

    if DRY:
        print("\nDRY：未回写、未刷指纹表。样例目录一个字节未动。")
        shutil.rmtree(tmp, ignore_errors=True)
        return 0

    # 回写（CRLF）
    for rel, (data, h, ver) in results.items():
        p = os.path.join(EX, *rel.split("/"))
        io.open(p, "wb").write(data)
        assert io.open(p, "rb").read() == data

    # 刷 examples/README.md 指纹表
    p_readme = os.path.join(EX, "README.md")
    raw = io.open(p_readme, "rb").read().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    outl = []
    n = 0
    pat = re.compile(r"\| `([^`]+)` \| `([0-9a-f]{16})` \| ([\d,]+) \|$")
    for line in raw.split(nl):
        m = pat.match(line)
        if m:
            relp = m.group(1)
            fp = os.path.join(EX, relp.replace("/", os.sep))
            bb = io.open(fp, "rb").read()
            new = "| `%s` | `%s` | %s |" % (relp, sha16(bb), format(len(bb), ","))
            if new != line:
                n += 1
            outl.append(new)
        else:
            outl.append(line)
    io.open(p_readme, "wb").write(nl.join(outl).encode("utf-8"))
    print("指纹表刷新 %d 行（examples/README.md 行尾 %s 保持）"
          % (n, "CRLF" if nl == "\r\n" else "LF"))

    shutil.rmtree(tmp, ignore_errors=True)
    print("\nDONE：9 件派生物＋fail_pillwrap 报告已按当前版本 %s 真跑重生成。" % pv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
