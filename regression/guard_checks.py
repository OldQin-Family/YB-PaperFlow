# -*- coding: utf-8 -*-
"""221 四项修复回归（guard）：trace 硬链接／自闭合归一／重跑异常注入／未知键硬拒。

- G1/G3：同盘硬链接→包内件 rc=2 detail=hardlink 且包内件不变；包外正常 trace rc=0；
- G2：软链／junction 仍拒（不可建时如实记录，不算红）；
- G2b：强制 symlink 与 junction 都建不出，调用真实跳过分支，验证 PASS 带 [skip-branch]，不冒充 symlink 已验。
- G4：自闭合声明件 → rc=1、E_LINK_DECL、无 E_GATE_EARLY_EXIT／Traceback、真报告；
- G5–G9：gate 注入 SystemExit／RuntimeError／list 报告／内部异常／Ctrl-C；
- G10–G13：未知键 canvas／lang 硬拒；合法可选键 link_mode/user_script_count/
  material/link_geometry_source 与 41 键真绿照常放行。
- G10b／G12c／G12d（0.8 第四刀 4B-1）：惰性分类＋inert_lag 判词；名单键 ⊆ 真绿报告键 ∪
  条件追加键 ∪ legacy；惰性集 ⊆ 名单且恰三键。

临时件全部落包外（包同盘根目录下 mkdtemp），不碰 live 包内样例。
注入子进程不写任何未受信路径：list 报告用内存对象模拟（patch isfile/io.open）。
"""
import ast
import atexit
import contextlib
import hashlib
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

FAILS = []


def run(args, cwd=ROOT):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([sys.executable, "-B", G] + args, cwd=cwd,
                       capture_output=True, env=env)
    return (p.returncode, p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace"))


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print("%s  %s%s" % (tag, name, ("｜" + str(detail)[:240]) if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)
    return cond


def _sha(path):
    return hashlib.sha256(io.open(path, "rb").read()).hexdigest()


_G2_SKIP_LABEL = "G2 软链/junction 不可建，跳过[skip-branch]（路径前缀由 G1/G3 覆盖）"


def _g2_skip_check():
    check(_G2_SKIP_LABEL, True)


def _g2_try_make_link(pkg_file, outer):
    link_target = os.path.join(outer, "trace_link.json")
    made = None
    evidence = {}
    try:
        os.symlink(pkg_file, link_target)
        made = "symlink"
        evidence["symlink"] = "created"
    except OSError as e:
        evidence["symlink_error"] = repr(e)
        jdir = os.path.join(outer, "pkg_junction")
        r = subprocess.run(["cmd", "/c", "mklink", "/J", jdir, ROOT],
                           capture_output=True)
        evidence["junction_rc"] = r.returncode
        if r.returncode == 0:
            link_target = os.path.join(jdir, "SKILL.md")
            made = "junction"
        else:
            evidence["junction_stdout"] = r.stdout.decode("utf-8", "replace")
            evidence["junction_stderr"] = r.stderr.decode("utf-8", "replace")
    return made, link_target, evidence


def main():
    # 包外同盘临时根（D: 卷）——硬链接必须同卷
    outer = tempfile.mkdtemp(prefix="ybpf-guard-", dir=os.path.dirname(ROOT))
    atexit.register(shutil.rmtree, outer, ignore_errors=True)
    sys.path.insert(0, ROOT)
    import paperflow as pf   # 222：T1/T2/T5 走进程内单函数（注入/竞态面）

    # ── G1 硬链接写穿：包外文件名 + 包内 inode ──
    pkg_file = os.path.join(ROOT, "SKILL.md")
    alias = os.path.join(outer, "trace_alias.json")
    linked = True
    link_err = ""
    try:
        os.link(pkg_file, alias)
    except OSError as e:
        linked = False
        link_err = str(e)
    if linked:
        before = _sha(pkg_file)
        rc, out, err = run(["png-meta", os.path.join(EX, "fig.png"),
                            "--trace", alias])
        check("G1 硬链接包外别名 → rc=2", rc == 2, err[:200])
        check("G1 命中 detail=hardlink",
              "E_TRACE_IN_PACKAGE detail=hardlink" in out + err, (out + err)[:200])
        check("G1 包内件哈希不变", _sha(pkg_file) == before)
    else:
        check("G1 同盘硬链接可建（环境前提）", False, link_err)

    # ── G2 软链／junction 仍拒（建不出就如实记录） ──
    made, link_target, g2_evidence = _g2_try_make_link(pkg_file, outer)
    if made:
        rc, out, err = run(["png-meta", os.path.join(EX, "fig.png"),
                            "--trace", link_target])
        check("G2 %s 仍拒（rc=2 E_TRACE_IN_PACKAGE）" % made,
              rc == 2 and "E_TRACE_IN_PACKAGE" in out + err, (out + err)[:200])
    else:
        _g2_skip_check()

    # ── G2b（0.8 第五刀 4C-1）：强制两者都建不出 → 调用真实跳过分支，验证 PASS 带 [skip-branch] ──
    class _FakeMklinkResult:
        def __init__(self):
            self.returncode = 1
            self.stdout = b"forced mklink unavailable"
            self.stderr = b""

    def _forced_symlink_error(*args, **kwargs):
        raise OSError(22, "forced symlink unavailable")

    old_symlink = os.symlink
    old_subprocess_run = subprocess.run
    old_check = globals()["check"]
    collected = []
    try:
        os.symlink = _forced_symlink_error
        subprocess.run = lambda *args, **kwargs: _FakeMklinkResult()

        def _collect_check(name, cond, detail=""):
            collected.append((name, cond, detail))
            return True

        globals()["check"] = _collect_check
        forced_made, forced_target, forced_evidence = _g2_try_make_link(pkg_file, outer)
        _g2_skip_check()
    finally:
        os.symlink = old_symlink
        subprocess.run = old_subprocess_run
        globals()["check"] = old_check

    check("G2b 两者都建不出 → 真实跳过分支 PASS 出线",
          forced_made is None
          and forced_target == os.path.join(outer, "trace_link.json")
          and forced_evidence.get("junction_rc") == 1
          and len(collected) == 1
          and collected[0][0] is _G2_SKIP_LABEL
          and collected[0][1] is True,
          forced_evidence)

    # ── G3 包外正常 trace ──
    ok_trace = os.path.join(outer, "trace_ok.json")
    rc, out, err = run(["png-meta", os.path.join(EX, "fig.png"), "--trace", ok_trace])
    check("G3 包外正常 trace rc=0 且落盘",
          rc == 0 and os.path.isfile(ok_trace), err[:200])
    # 222 刀1：临时件改随机 mkstemp——按 .paperflow-* 前缀断言无残留（不再看 .tmp-）。
    check("G3/T4 无 .paperflow-* 残留",
          not [f for f in os.listdir(outer) if f.startswith(".paperflow-")])

    # ── T1 运行期 trace 目标被换成包内件硬链接 → _trace_dump 拒写 ──
    pkg_skill = os.path.join(ROOT, "SKILL.md")
    dump_alias = os.path.join(outer, "trace_race.json")
    os.link(pkg_skill, dump_alias)
    before_t1 = _sha(pkg_skill)
    _junk = io.StringIO()
    with contextlib.redirect_stderr(_junk):
        rc_t1 = pf._trace_dump(dump_alias, "guard", 0)
    check("T1 trace 目标硬链接 → _trace_dump 返回 2", rc_t1 == 2, rc_t1)
    check("T1 报 detail=hardlink_tmp",
          "E_TRACE_IN_PACKAGE detail=hardlink_tmp" in _junk.getvalue(),
          _junk.getvalue()[:200])
    check("T1 包内件哈希不变", _sha(pkg_skill) == before_t1)
    check("T1 无 .paperflow-trace-* 残留",
          not [f for f in os.listdir(outer) if f.startswith(".paperflow-trace-")])

    # ── T2 .write_test 预建成包内件硬链接 → fail closed、不 unlink、不写穿 ──
    wd_probe = os.path.join(outer, "wd_probe")
    os.makedirs(wd_probe)
    wt_alias = os.path.join(wd_probe, ".write_test")
    os.link(pkg_skill, wt_alias)
    before_t2 = _sha(pkg_skill)
    err_t2 = None
    try:
        pf._resolve_workdir(wd_probe)
    except SystemExit as e:
        err_t2 = str(e)
    check("T2 .write_test 硬链接 → E_WORKDIR_PROBE_UNSAFE",
          err_t2 is not None and "E_WORKDIR_PROBE_UNSAFE" in err_t2, err_t2)
    check("T2 包内件哈希不变", _sha(pkg_skill) == before_t2)
    check("T2 同实体硬链接未被 unlink", os.path.exists(wt_alias))

    # ── T5 owner/rollback 守卫原语：同实体判定对两类别名均为 True ──
    owner_alias = os.path.join(outer, "staging.owner")
    rollback_alias = os.path.join(outer, "rollback.bin")
    os.link(pkg_skill, owner_alias)
    os.link(pkg_skill, rollback_alias)
    check("T5 owner/rollback 别名 _same_entity_in_package 均判 True",
          pf._same_entity_in_package(owner_alias)
          and pf._same_entity_in_package(rollback_alias))

    # ── 正件 report（带 draft/terms，供 G10–G13） ──
    src = os.path.join(outer, "src")
    os.makedirs(src)
    for n in ("fig.html", "fig.png", "pair.json", "文字稿.md", "terms.json",
              "draft-lock.json", "确认来源.json"):
        shutil.copyfile(os.path.join(EX, n), os.path.join(src, n))
    rep = os.path.join(src, "gate-report.json")
    rc, out, err = run(["gate", os.path.join(src, "fig.png"),
                        os.path.join(src, "fig.html"), "--lang=cn",
                        "--canvas=2400x1700", "--pair", os.path.join(src, "pair.json"),
                        "--draft", os.path.join(src, "文字稿.md"),
                        "--draft-lock", os.path.join(src, "draft-lock.json"),
                        "--terms", os.path.join(src, "terms.json"),
                        "--report", rep, "--redact"])
    check("G0 正件 gate/2 绿报告现跑 rc=0", rc == 0, err[:200])
    green = json.load(io.open(rep, encoding="utf-8"))
    att = ["--draft", os.path.join(src, "文字稿.md"),
           "--draft-lock", os.path.join(src, "draft-lock.json"),
           "--terms", os.path.join(src, "terms.json"),
           "--confirm", os.path.join(src, "确认来源.json")]

    def deliver(tag, report, extra=None):
        od = os.path.join(outer, "out", tag)
        os.makedirs(od)
        a = ["deliver", os.path.join(src, "fig.html"), os.path.join(src, "fig.png"),
             report, "--to", od, "--name", tag] + att
        if extra:
            a += extra
        rc, out, err = run(a)
        return rc, out + err, os.path.isdir(os.path.join(od, tag + "_rev1"))

    def forged(extra):
        o = json.loads(json.dumps(green))
        for k, v in extra.items():
            o[k] = v
        p = os.path.join(outer, "forged_%s.json" % "_".join(sorted(extra)))
        io.open(p, "w", encoding="utf-8", newline="\n").write(
            json.dumps(o, ensure_ascii=False, indent=2) + "\n")
        return p

    # ── G4 自闭合声明：真报告 rc=1，不被占位顶掉 ──
    src_py = io.open(os.path.join(HERE, "link_checks.py"), encoding="utf-8").read()
    fix = None
    for node in ast.parse(src_py).body:
        if isinstance(node, ast.Assign) and any(
                getattr(t, "id", None) == "FIXTURE" for t in node.targets):
            fix = ast.literal_eval(node.value)
    old_g = ('<g class="swim-link" data-from="a2" data-to="b3" '
             'data-kind="handoff"></g>')
    new_g = ('<g class="swim-link" data-from="a2" data-to="b3" '
             'data-kind="handoff"/>')
    sc_html = os.path.join(outer, "self_closing.html")
    io.open(sc_html, "w", encoding="utf-8", newline="\n").write(
        fix.replace(old_g, new_g, 1))
    sc_png = os.path.join(outer, "self_closing.png")
    sc_pair = sc_png + ".pair.json"
    rc, out, err = run(["render", sc_html, sc_png, "--canvas=2400x1700",
                        "--template=swimlane-cn", "--pair", sc_pair])
    check("G4 自闭合夹具 render rc=0", rc == 0, err[:200])
    sc_rep = os.path.join(outer, "self_closing.json")
    rc, out, err = run(["gate", sc_png, sc_html, "--lang=cn", "--canvas=2400x1700",
                        "--slack-max=100", "--pair", sc_pair, "--report", sc_rep])
    srep = json.load(io.open(sc_rep, encoding="utf-8"))
    sfails = srep.get("fails") or []
    check("G4 自闭合 → rc=1 且 E_LINK_DECL",
          rc == 1 and any("E_LINK_DECL" in f for f in sfails), sfails[:3])
    check("G4 无 E_GATE_EARLY_EXIT、无 Traceback",
          not any("E_GATE_EARLY_EXIT" in f for f in sfails)
          and "Traceback" not in out + err, (out + err)[:200])
    check("G4 真报告非占位（checks 非空）",
          isinstance(srep.get("checks"), list) and len(srep["checks"]) > 10,
          len(srep.get("checks") or []))

    # ── G5–G9 重跑注入（子进程 monkeypatch，live 不动；不写未受信路径） ──
    child = r'''
import io as _io
import os
import sys
import tempfile

sys.path.insert(0, __ROOT__)
import paperflow as pf

_ALLOWED = [os.path.abspath(sys.argv[10]), os.path.abspath(tempfile.gettempdir())]


def _safe(idx):
    p = os.path.abspath(sys.argv[idx])
    if ".." in p.replace(os.sep, "/").split("/"):
        raise SystemExit("E_GUARD_PATH")
    if not any(p == r or p.startswith(r + os.sep) for r in _ALLOWED):
        raise SystemExit("E_GUARD_PATH")
    return p


mode = os.path.basename(sys.argv[1])
if mode == "sysexit":
    def fake_gate(*a, **k):
        raise SystemExit("injected sysexit")
    pf.gate = fake_gate
elif mode == "runtime":
    def fake_gate(*a, **k):
        raise RuntimeError("injected runtime")
    pf.gate = fake_gate
elif mode == "listreport":
    # 不写盘：让重跑报告的 isfile 恒真、io.open 返回内存里的 list 文本。
    def fake_gate(*a, **k):
        return 1
    pf.gate = fake_gate
    _real_isfile = pf.os.path.isfile

    def _isfile(p):
        return True if str(p).endswith("recheck.json") else _real_isfile(p)
    pf.os.path.isfile = _isfile
    _real_open = pf.io.open

    def _open(p, *a, **k):
        if str(p).endswith("recheck.json"):
            return _io.StringIO("[1,2,3]")
        return _real_open(p, *a, **k)
    pf.io.open = _open
elif mode == "internal":
    pf._deliver_main_impl = lambda *a, **k: (_ for _ in ()).throw(
        ValueError("injected internal"))
elif mode == "ctrl_c":
    pf._deliver_main_impl = lambda *a, **k: (_ for _ in ()).throw(
        KeyboardInterrupt())
rc = pf.deliver_main(_safe(3), _safe(4), _safe(5), to_dir=_safe(2),
                     name="inj", draft=_safe(6), draft_lock=_safe(7),
                     terms=_safe(8), confirm=_safe(9))
print("RC", rc)
'''.replace("__ROOT__", repr(ROOT))
    inj_out = os.path.join(outer, "out", "inj")
    os.makedirs(inj_out)
    inj_args = [inj_out, os.path.join(src, "fig.html"), os.path.join(src, "fig.png"),
                rep, os.path.join(src, "文字稿.md"),
                os.path.join(src, "draft-lock.json"), os.path.join(src, "terms.json"),
                os.path.join(src, "确认来源.json"), outer]

    def inject(mode):
        return subprocess.run([sys.executable, "-B", "-c", child, mode] + inj_args,
                              capture_output=True)

    r = inject("sysexit")
    e = r.stderr.decode("utf-8", "replace")
    check("G5 gate 注入 SystemExit → RECHECK_FAILED:sysexit",
          "E_DELIVER_RECHECK_FAILED:sysexit" in e and "Traceback" not in e, e[:220])
    r = inject("runtime")
    e = r.stderr.decode("utf-8", "replace")
    check("G6 gate 注入 RuntimeError → RECHECK_FAILED:exception",
          "E_DELIVER_RECHECK_FAILED:exception" in e and "Traceback" not in e, e[:220])
    r = inject("listreport")
    e = r.stderr.decode("utf-8", "replace")
    check("G7 重跑报告为 list → REPORT_INVALID",
          "E_DELIVER_RECHECK_REPORT_INVALID" in e, e[:220])
    r = inject("internal")
    e = r.stderr.decode("utf-8", "replace")
    check("G8 deliver 内部异常 → E_DELIVER_INTERNAL",
          "E_DELIVER_INTERNAL" in e, e[:220])
    r = inject("ctrl_c")
    e = r.stderr.decode("utf-8", "replace")
    check("G9 Ctrl-C 不被吞（KeyboardInterrupt 穿透）",
          "KeyboardInterrupt" in e and r.returncode != 0, (r.returncode, e[:160]))

    # ── G10/G11 未知键硬拒 ──
    for key, val in (("canvas", {"width": 2400, "height": 1700}),
                     ("lang", "cn")):
        rc, blob, delivered = deliver("unk_" + key, forged({key: val}))
        check("G10 夹带 %s → UNKNOWN_FIELDS rc=2 detail=keys" % key,
              rc == 2 and "E_DELIVER_REPORT_UNKNOWN_FIELDS" in blob
              and "detail=keys" in blob and delivered is False, blob[:220])

    # ── G10b 惰性分类＋判词（0.8 第四刀 4B-1）：名单滞后走 inert_lag，不是夹带 ──
    # 进程内临时把 notes 移出名单模拟「生产端已产出、名单尚未收录」，测完还原。
    old = pf._GATE2_REPORT_KEYS
    try:
        pf._GATE2_REPORT_KEYS = frozenset(k for k in old if k != "notes")
        u = pf._deliver_unknown_fields({"notes": []})
        d, m = pf._deliver_unknown_msg(u)
        check("G10b notes 名单滞后 → inert 分类＋detail=inert_lag",
              u == {"keys": [], "inert": ["notes"]} and d == "inert_lag"
              and "不是夹带" in m, (u, d, m))
    finally:
        pf._GATE2_REPORT_KEYS = old

    # ── G12/G13 合法键与 41 键真绿照常放行 ──
    rc, blob, delivered = deliver("plain", rep)
    check("G12 41 键真绿 → rc=0 交付位生成", rc == 0 and delivered, blob[:200])
    # 4A F-3（裁定甲案）：惰性提示键 next 经工单留档入 _GATE2_REPORT_KEYS——带 next 的
    # 真绿报告须照常交付；G10 夹带 canvas／lang 仍硬拒（见上）。白名单 hunk 未落前本项红。
    rc, blob, delivered = deliver("with_next", forged(
        {"next": ["py -B paperflow.py deliver 'fig.html' 'fig.png' 'gate-report.json' "
                  "--to '<交付目录>' --name '<slug>'"]}))
    check("G12b 带 next 的真绿报告 → rc=0 交付位生成（惰性键不触发未知键拒收）",
          rc == 0 and delivered, blob[:200])

    # ── G12c/G12d（0.8 第四刀 4B-1）：名单反向校验＋惰性集自检 ──
    # produced＝真绿报告实际键 ∪ 条件追加键（红件派生 fails_view／gate 条件追加四键）；
    # legacy 单列，不许混进 producer。
    # green 是上文 json.load 读好的绿报告 dict（rep 只是报告路径字符串，不能 rep.keys()）。
    produced = set(green.keys()) | {"fails_view", "material", "link_source",
                                    "link_mode", "user_script_count"}
    legacy = {"link_geometry_source"}
    check("G12c 名单键 ⊆ producer 产出 ∪ legacy",
          pf._GATE2_REPORT_KEYS <= produced | legacy,
          sorted(pf._GATE2_REPORT_KEYS - produced - legacy))
    check("G12d 惰性集 ⊆ 名单且恰三键",
          pf._GATE2_INERT_KEYS <= pf._GATE2_REPORT_KEYS
          and pf._GATE2_INERT_KEYS == frozenset(("notes", "fails_view", "next")),
          sorted(pf._GATE2_INERT_KEYS))

    # ── T3 report --out 目标预建成包内件硬链接 → 写前守卫拒写 ──
    plain_dj = os.path.join(outer, "out", "plain", "plain_rev1", "delivery.json")
    out_alias = os.path.join(outer, "report_out_alias.md")
    os.link(pkg_skill, out_alias)
    before_t3 = _sha(pkg_skill)
    _o3, _e3 = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(_o3), contextlib.redirect_stderr(_e3):
        rc_t3 = pf.report_main(plain_dj, out=out_alias)
    check("T3 report --out 硬链接 → rc=2 E_WRITE_HARDLINK detail=report_out",
          rc_t3 == 2 and "E_WRITE_HARDLINK detail=report_out" in _e3.getvalue(),
          _e3.getvalue()[:220])
    check("T3 包内件哈希不变", _sha(pkg_skill) == before_t3)
    legal = {"link_mode": "dom", "user_script_count": 0,
             "material": "none", "link_geometry_source": "corners"}
    rc, blob, delivered = deliver("legal_optional", forged(legal))
    check("G13 合法可选键（link_mode/user_script_count/material/legacy）→ rc=0",
          rc == 0 and delivered, blob[:200])

    if FAILS:
        print("FAIL %d 项：%s" % (len(FAILS), "；".join(FAILS)))
        return 1
    print("总体判定：PASS（guard 221/222：硬链接／自闭合／注入四型／未知键／写穿 T1–T5 全过）")
    return 0


if __name__ == "__main__":
    sys.exit(main())