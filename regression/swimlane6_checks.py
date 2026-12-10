# -*- coding: utf-8 -*-
"""0.9.2 刀4：六列样例 success_swimlane6 专项回归。

独立脚本（不并入 run.py 的 10/10）；样例件在包内，不新增数据件。
覆盖工单 F4 三组：
1) 静态结构：6 个 `.ph`、4 条 `.lane`、每道 6 个 `.lcell`（24 个）、22 个 `.act`、
   2 个空格（道3 列1、道1 列4）；pair 的 template=swimlane-cn、canvas={2400,1700}，
   且 html/png 的 sha16 与 pair 记的一致；
2) 重放：临时目录 render（natural ≤1700，PNG 与冻结 `fig.png` 逐字节同）→
   gate（用冻结 pair；ok=true、fails=[]、checks_run 为实数）→
   `gate-report.json` 去掉 `edge_version`／`dom_snapshot_edge_version`／`generated_at`
   后与冻结件逐键同；
3) 边界：`link --apply` 幂等（apply 后副本与样件逐字节同）；`probe` rc=0，
   源码声明 2 条 handoff、22 个 data-node 全唯一、容器存在、端点全在节点集。
用法：py -B regression/swimlane6_checks.py
"""
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
G = os.path.join(ROOT, "paperflow.py")
EX = os.path.join(ROOT, "examples", "success_swimlane6")
FIG = os.path.join(EX, "fig.html")
PNG = os.path.join(EX, "fig.png")
PAIR = os.path.join(EX, "fig.png.pair.json")


def _tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    return d


def run(args, cwd=None):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", G] + args,
                       cwd=cwd or ROOT, capture_output=True, env=env, timeout=300)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    try:
        j = json.loads(out)
    except Exception:
        j = None
    return p.returncode, j, out, err


def rd(p):
    return io.open(p, "rb").read()


def sha16(b):
    return hashlib.sha256(b).hexdigest()[:16]


def _load_pf():
    spec = importlib.util.spec_from_file_location("paperflow_092_sw6", G)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    tmp = _tmp("paperflow_swimlane6_")
    try:
        return _main(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _main(tmp):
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

    def c1_static():
        html = rd(FIG).decode("utf-8")
        assert len(re.findall(r'class="ph(?: hot)?"', html)) == 6
        assert html.count('<div class="lane">') == 4
        assert html.count('<div class="lcell">') == 24
        assert html.count('<div class="act') == 22
        assert html.count('<span class="none">—</span>') == 2
        lanes = html.split('<div class="lane">')[1:]
        assert len(lanes) == 4, len(lanes)
        for i, lane in enumerate(lanes):
            cells = lane.split('<div class="lcell">')[1:]
            assert len(cells) == 6, (i, len(cells))
            for k, cell in enumerate(cells):
                blank = '<span class="none">' in cell
                assert blank == ((i, k) in ((2, 0), (0, 3))), (i, k, blank)
        nodes = re.findall(r'data-node="([^"]+)"', html)
        assert len(nodes) == 22 and len(set(nodes)) == 22, len(nodes)
        pair = json.loads(rd(PAIR).decode("utf-8"))
        assert pair.get("template") == "swimlane-cn", pair.get("template")
        assert pair.get("canvas") == {"width": 2400, "height": 1700}, pair.get("canvas")
        assert pair.get("html", {}).get("sha256_16") == sha16(rd(FIG))
        assert pair.get("png", {}).get("sha256_16") == sha16(rd(PNG))

    def c2_replay():
        d = os.path.join(tmp, "replay")
        os.makedirs(d)
        for fn in ("fig.html", "fig.png.pair.json", "文字稿.md",
                   "draft-lock.json", "terms.json", "确认来源.json"):
            shutil.copyfile(os.path.join(EX, fn), os.path.join(d, fn))
        png = os.path.join(d, "fig.png")
        pair2 = os.path.join(d, "pair2.json")
        rc, _j, out, err = run(["render", os.path.join(d, "fig.html"), png,
                                "--canvas=2400x1700", "--template=swimlane-cn",
                                "--pair=" + pair2], cwd=d)
        assert rc == 0, err[-300:]
        assert rd(png) == rd(PNG), "重放 PNG 与冻结件字节不同"
        rc, j, out, err = run(["gate", png, os.path.join(d, "fig.html"),
                               "--lang=cn", "--canvas=2400x1700",
                               "--slack-max=100",
                               "--pair=" + os.path.join(d, "fig.png.pair.json"),
                               "--draft=" + os.path.join(EX, "文字稿.md"),
                               "--draft-lock=" + os.path.join(d, "draft-lock.json"),
                               "--terms=" + os.path.join(EX, "terms.json"),
                               "--report=" + os.path.join(d, "report.json"),
                               "--redact"], cwd=d)
        assert rc == 0 and j.get("ok") is True and j.get("fails") == [], out[-400:]
        assert isinstance(j.get("checks_run"), int) and j["checks_run"] > 0
        assert j.get("natural_height") is not None and j["natural_height"] <= 1700
        a = json.loads(rd(os.path.join(EX, "gate-report.json")).decode("utf-8"))
        b = json.loads(rd(os.path.join(d, "report.json")).decode("utf-8"))

        def norm(x):
            if isinstance(x, dict):
                return {k: norm(v) for k, v in x.items()
                        if k not in ("edge_version", "dom_snapshot_edge_version",
                                     "generated_at")}
            if isinstance(x, list):
                return [norm(v) for v in x]
            return x

        assert norm(a) == norm(b), "重放 gate 报告与冻结件逐键不同"

    def c3_boundary():
        d = os.path.join(tmp, "bound")
        os.makedirs(d)
        fig2 = os.path.join(d, "fig.html")
        shutil.copyfile(FIG, fig2)
        rc, j, out, err = run(["link", fig2, "--apply"], cwd=d)
        assert rc == 0 and (j or {}).get("applied") is True, err[-300:]
        assert rd(fig2) == rd(FIG), "link --apply 非幂等"
        rc, j, out, err = run(["probe", FIG], cwd=d)
        assert rc == 0 and (j or {}).get("ok") is True, err[-200:]
        mod = _load_pf()
        html = rd(FIG).decode("utf-8")
        links, nodes, container = mod._parse_swim_decls(html)[:3]
        assert len(links) == 2, len(links)
        assert len(nodes) == 22 and len(set(nodes)) == 22
        assert container is not None
        node_set = set(nodes)
        for lk in links:
            assert lk["from"] in node_set and lk["to"] in node_set, lk

    case("1 静态结构（4×6／22 卡 2 空格／pair）", c1_static)
    case("2 重放（PNG 逐字节同＋报告逐键同）", c2_replay)
    case("3 边界（link 幂等／probe／声明端点）", c3_boundary)

    print("=" * 60)
    print("用例 %d：PASS %d／FAIL %d" % (total, ok, len(fails)))
    print("RESULT %s" % ("PASS" if not fails else "FAIL"))
    for f in fails:
        print("  " + f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())