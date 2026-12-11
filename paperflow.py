#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
yb-paperflow 产线闸：probe 量高 / render 渲图 / gate 验成品 / doctor 体检环境 / cold-start 一页汇总。

  python paperflow.py probe  <fig.html> [--width 2400] [--canvas <WxH>] [--edge <path>] [--workdir <path>] [--report <json>] [--redact]
  python paperflow.py render <fig.html> <fig.png> --canvas <WxH> [--template <name>] [--edge <path>]
                             [--workdir <path>] [--pair [<path>]] [--report <json>]
  python paperflow.py gate   <fig.png> <fig.html> [--lang cn|en] [--canvas <WxH>]
                             [--natural N] [--slack-max 100] [--pair <json>] [--report <json>] [--workdir <path>]
                             [--edge <path>] [--draft <md>] [--draft-lock <json>] [--terms <terms.json>] [--material-plan <json>] [--no-ascii]
  python paperflow.py build  <fig.html> <fig.png> --canvas <WxH> --template <name> [--lang cn|en] [--slack-max 100]
                             [--draft <md>] [--draft-lock <json>] [--terms <terms.json>] [--material-plan <json>] [--report <json>] [--redact] [--no-ascii]
  python paperflow.py deliver <html> <png> <gate-report.json> --to <dir> --name <slug> [--rev N]
                             [--lang cn|en] [--slack-max N] [--no-recheck]
                             [--draft <md>] [--terms <json>] [--draft-lock <json>] [--confirm <json>] [--redact]
  python paperflow.py report <delivery.json> --out <delivery-report.md> [--redact]
  python paperflow.py report <delivery.json> --verify [--redact]
  python paperflow.py draft-lock <draft.md> [--out <lock.json>] [--by <name>] --confirm <confirmation.json>
  python paperflow.py terms-check <draft.md> --terms <terms.json> [--report <json>]
  python paperflow.py material-plan <素材.md> --out <plan.json> [--approve --excerpt <摘录.md>]
                             [--lines <spec>] [--segments-draft <目录|草案.json>] [--apply-segments <草案.json>]
  python paperflow.py src-from <源文本.md> --lines <spec> --quote-for <data-node>
                             [--fig <fig.html>] [--out <片段.html>] [--material-out <素材.md>]
  python paperflow.py same-col <link报告.json> [--col <1起列号>] [--kind parallel|handoff]
                             [--out <片段.html>]
  python paperflow.py draft-check <稿.md> <fig.html> [--report <json>]
  python paperflow.py link   <fig.html> [--apply] [--edge <path>] [--workdir <path>]
                             [--width 2400] [--report <json>] [--redact]
  python paperflow.py png-meta <fig.png> [--json] [--report <json>] [--redact]
  python paperflow.py cold-start [--edge <path>]
  python paperflow.py doctor [--json] [--workdir <path>] [--edge <path>]

所有模式都接受公共布尔开关 --redact／--no-ascii／--json。--no-ascii 让 JSON 里的中文不打成 \\uXXXX（probe／link 默认全 ASCII，其余命令默认已输出中文）；--redact 只影响含路径的报告。

中间件目录解析：--workdir > PAPERFLOW_WORKDIR > %TEMP%\\paperflow；报告写实际落点。
（版本号以 SKILL.md frontmatter 为唯一真源，本文件不写版本。）

为什么有这一版（2026-11-22 拿主线母版真跑一遍填空后抓出来的）：
- 旧 gate 只核对"PNG 尺寸 == 声明画布"，**不管画布比自然高出一大截**：
  试跑件空洞 398px 照样全绿通过。现在余量 >slack-max 直接判不过。
- "引号统一""同名类冲突"以前只写在清单里靠肉眼，这次真踩到（填空时顺手打了直引号）。
  能机器判的一律下沉成闸，判不了的才留在清单。
- 渲图那串 Edge 参数最容易错（绝对路径／正斜杠／window-size），包成一条命令。

硬闸（fails，非空即不过，退出码 1）：
  控制字符 = 0｜EN 正文残留汉字 = 0｜PNG 尺寸 == 声明画布｜外 6px 环墨点 = 0
  余量 0 ≤ 画布−自然高 ≤ slack-max｜胶囊每颗 1 行、行宽 ≤ 内容宽｜句内直引号 = 0
  同名类重复定义（跨构件抢名）= 0
只报不裁（notes）：红色横带跨度与块数（花不花归人判）｜汉字总数｜构件清单
"""
import base64
import contextlib
import io
import os
import platform
import re
import shlex
import shutil
import stat
import struct
import sys
import json
import hashlib
import math
import numbers
import subprocess
import tempfile
import time
import unicodedata
import urllib.parse
import uuid
import zlib
from datetime import datetime
from html.parser import HTMLParser

INK_BG = (250, 248, 242)          # 纸底 #FAF8F2
RED = (160, 67, 42)               # 家版红 #A0432A
# 判红容差：b 收到 ±14 且 b≥28。ClearType 亚像素彩边的特征是 b 被钉在 20
# （实测 (144,66,20)/(186,101,20)），旧容差 ±22 会放行它，一张干净图能报出十几段"红"。
RED_TOL = (30, 18, 14)
RED_BMIN = 28
CJK = r"[\u3400-\u4dbf\u4e00-\u9fff]"
LINE_GROUP_GAP = 10               # 数文字行的合并间隔：4px 会把 g/y/p 下伸部判成第二行
DELIVER_MAX_SINGLE_BYTES = 32 * 1024 * 1024  # 4C-3：交付链单件读取上限（32 MiB；9 件全打满 288 MiB）


def _edge(explicit=None):
    if explicit:
        return explicit
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p):
            return p
    raise SystemExit("找不到 Edge，请 --edge 显式指定")


def _pe_file_problem(path):
    """119 F2：真验 PE 可执行——MZ 头＋e_lfanew 指向的 PE\\0\\0 签名＋可选头 magic。
    只读前几百字节；读不动／截断／非 PE 一律返回问题串，None 表示通过。"""
    try:
        size = os.path.getsize(path)
        with io.open(path, "rb") as f:
            if f.read(2) != b"MZ":
                return "不是可执行 PE 文件（缺 MZ 头）"
            f.seek(0x3C)
            raw = f.read(4)
            if len(raw) != 4:
                return "不是可执行 PE 文件（DOS 头缺少 e_lfanew）"
            off = int.from_bytes(raw, "little")
            if off < 0x40 or off + 24 > size:
                return "不是可执行 PE 文件（PE 头偏移越界）"
            f.seek(off)
            if f.read(4) != b"PE\0\0":
                return "不是可执行 PE 文件（缺 PE 签名）"
            if len(f.read(20)) != 20:
                return "不是可执行 PE 文件（COFF 头截断）"
            magic = f.read(2)
            if len(magic) != 2 or int.from_bytes(magic, "little") not in (0x10B, 0x20B):
                return "不是可执行 PE 文件（可选头 magic 无效）"
    except OSError as e:
        return "Edge 读不了：%s（%s）" % (path, _oserr_brief(e))
    return None


def _ps_exe():
    """定位 PowerShell 宿主，不依赖调用方 PATH（010A）。

    010 主体在"PATH 恰好含 System32\\WindowsPowerShell"的机器上全过；
    标准 Windows／默认 Git Bash 的 PATH 可能没有它，写死 "powershell" 会
    FileNotFoundError。解析顺序（内部回归记录 §三）：
    1. shutil.which("powershell")
    2. %SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe
    3. shutil.which("pwsh")
    4. C:\\Program Files\\PowerShell\\7\\pwsh.exe
    全部落空抛清晰 SystemExit，不静默、不空转。"""
    order = []
    w = shutil.which("powershell")
    if w:
        order.append(w)
    order.append(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                              r"System32\WindowsPowerShell\v1.0\powershell.exe"))
    w2 = shutil.which("pwsh")
    if w2:
        order.append(w2)
    order.append(r"C:\Program Files\PowerShell\7\pwsh.exe")
    for c in order:
        if c and os.path.isfile(c):
            return c
    raise SystemExit(
        "找不到 Windows PowerShell：_run_edge 需要一个控制台宿主中转 Edge 调用。"
        "请确认系统组件 System32\\WindowsPowerShell\\v1.0\\powershell.exe 存在，"
        "或安装 PowerShell 7（pwsh）。")


# ══ 178 单（S09）：过程日志 --trace（opt-in）══════════════════════════════
# 记录器是进程内单例：默认不启用时不累积、零开销；启用后每个外部进程调用
# （edge／edge-version／doctor-version）登记一条 call，main 的 finally 落盘。
# 落点只允许 workdir 或用户显式路径（包目录内明拒 E_TRACE_IN_PACKAGE）；
# --redact 并用口径：redact 下 argv 仅供人看、不可直接重放，不另设字段
# （177 R6 裁定）。trace JSON：UTF-8、无 BOM、LF、schema paperflow-trace/1。
_TRACE = {"enabled": False, "path": None, "mode": None, "start": None,
          "calls": [], "redact": False}


def _trace_new(kind, argv_list, readable):
    """S09 §2.1：登记一次外部调用开始；未启用时返回 None（零开销路径）。"""
    if not _TRACE.get("enabled"):
        return None
    rec = {"seq": len(_TRACE["calls"]) + 1, "kind": kind,
           "argv": list(argv_list), "cmd_readable": readable,
           "t0": time.monotonic()}
    _TRACE["calls"].append(rec)
    return rec


def _trace_close(rec, rc, out_len, err_len, t0, timed_out=False, error=None):
    """S09 §2.1：补齐一条 call 的结果字段；t0 是 _run_proc 里的本地起点。
    error 只在非超时异常时记「<类型>: <消息前200字>」，正常完成无此字段。"""
    if not _TRACE.get("enabled") or rec is None:
        return
    rec.pop("t0", None)
    rec["rc"] = rc
    rec["ms"] = int((time.monotonic() - t0) * 1000)
    rec["timed_out"] = bool(timed_out)
    rec["out_bytes"] = out_len
    rec["err_bytes"] = err_len
    if error:
        rec["error"] = error[:200]


def _trace_dump(path, mode, final_rc):
    """S09 §2.5：仅启用 --trace 时由 main 的 finally 调；写失败 stderr 明确
    提示、不改主流程 rc，不静默。默认落点 <workdir>/run-trace-<pid>-<mode>.json
    （177 R19：带 pid＋mode 防回归多子进程互踩；要固定路径显式 --trace=<path>）。"""

    # #33 刀 H：失败出口按 --redact 脱敏；与 main 里 _TRACE["redact"] 同源，不另传参
    _red = bool(_TRACE.get("redact"))

    def _emit_fail(obj):
        if _red:
            obj = _redact_report(obj, _workdir_path(None))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
    target = path
    if not target:
        try:
            target = os.path.join(_resolve_workdir(None), "run-trace-%d-%s.json"
                                  % (os.getpid(), mode if mode else "null"))
        except SystemExit as e:
            _emit_fail({"ok": False,
                              "error": "trace 落盘失败（主流程 rc 不变）：workdir 解析不了（%s）"
                                       % e})
            return
    obj = {"schema": "paperflow-trace/1", "mode": mode,
           "start": _TRACE.get("start"), "end": _now_iso(),
           "final_rc": final_rc, "calls": _TRACE["calls"]}
    for c in obj["calls"]:
        c.pop("t0", None)     # 防御：异常路径未 close 的残留计时不入 JSON
    if _TRACE.get("redact"):
        # P1-03（217 刀五）：--redact 与 --trace 并用时，过程日志同样脱敏——
        # 逐 call 整体递归替换绝对路径（argv／cmd_readable／error 等字符串），
        # 字段结构、列表顺序、rc、耗时、字节数原样保留；未加 --redact 时不脱敏。
        _wd0 = _workdir_path(None)
        obj["calls"] = [_redact_report(c, _wd0) for c in obj["calls"]]
    # 222 刀1（主修）：临时件改 mkstemp 随机独占名，不再用「固定名＋open("w")」
    # ——可预测名加截断 open 本身就是写穿洞。写完仍 os.replace 原子提交。
    tdir = os.path.dirname(os.path.abspath(target))
    try:
        fd_t, tmp_target = tempfile.mkstemp(prefix=".paperflow-trace-",
                                            suffix=".tmp", dir=tdir)
    except OSError as e:
        _emit_fail({"ok": False,
                          "error": "trace 落盘失败（主流程 rc 不变）：%s → %s"
                                   % (e, target)})
        return None
    try:
        # 222 刀1：写前与提交前各查一次同实体——target 在运行期被换成包内件
        # 硬链接（启动检查之后的时间窗）也在这里 fail closed。
        if _same_entity_in_package(target) or _same_entity_in_package(tmp_target):
            os.close(fd_t)
            try:
                os.remove(tmp_target)
            except OSError:
                pass
            _emit_fail({"ok": False,
                              "error": "E_TRACE_IN_PACKAGE detail=hardlink_tmp："
                                       "trace 目标或临时件与包内件同实体（硬链接别名），"
                                       "拒写 → %s" % target})
            return 2
        with os.fdopen(fd_t, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_target, target)
    except OSError as e:
        try:
            os.close(fd_t)
        except OSError:
            pass
        try:
            if os.path.exists(tmp_target):
                os.remove(tmp_target)
        except OSError:
            pass
        _emit_fail({"ok": False,
                          "error": "trace 落盘失败（主流程 rc 不变）：%s → %s"
                                   % (e, target)})
        return None
    return None


def _trace_extract(tokens):
    """S09 §2.4：在取 mode 之前对 argv[1:] 全量扫描抽取 --trace（177 R3/R4：
    不预抽则「--trace 写在模式前/后」行为不一致）。取值用 177 R5 A 案：认
    --trace=path，也认 --trace path（下一 token 不以 -- 开头且不是模式名即取）；
    --trace= 空值明报 E_TRACE_ARG_EMPTY，不静默当布尔。
    返回 (显式位置或 None, 布尔形态, 错误串或 None, 剩余 token 列表)。"""
    val = None
    bool_form = False
    err = None
    rest = []
    i = 0
    n = len(tokens)
    mode_names = set(ALLOWED_FLAGS) | {"--help", "-h"}
    while i < n:
        a = tokens[i]
        if a == "--trace":
            nxt = tokens[i + 1] if i + 1 < n else None
            if nxt is not None and not nxt.startswith("--") and nxt not in mode_names:
                val = nxt
                i += 2
            else:
                bool_form = True
                i += 1
        elif a.startswith("--trace="):
            v = a[len("--trace="):]
            if v == "":
                err = ("E_TRACE_ARG_EMPTY：--trace= 空值；给路径（--trace=<path>）、"
                       "不带值（默认落 workdir），或改用 --trace <path> 空格形态")
            else:
                val = v
            i += 1
        else:
            rest.append(a)
            i += 1
    return val, bool_form, err, rest


def _trace_path_key(path):
    """P0-02（217 刀二）：路径比较键——abspath→realpath→normcase。
    Windows 的大小写、正斜杠、`..`、junction／符号链接别名都归一后再比，
    不依赖目标文件必须存在（不存在路径也用 realpath 的静态归一结果）。"""
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def _path_in_package(path):
    """229 R-2：归一后路径落在包目录内（含 junction／符号链接别名）→ True。
    复用 _trace_path_key（abspath→realpath→normcase），不依赖目标存在；
    包根自身也算包内。所有用户可控输出落点的公共判据。"""
    try:
        target = _trace_path_key(path)
        pkg = _trace_path_key(os.path.dirname(os.path.abspath(__file__)))
    except (OSError, ValueError):
        return False
    return target == pkg or target.startswith(pkg + os.sep)


def _same_entity_in_package(path):
    """222 刀0：path 存在且与包内任一件同 (st_dev, st_ino) → True。
    不存在／stat 失败 → False（不存在的路径不可能是硬链接）。
    单一实现：trace 落点、write_test、report_out、owner、rollback 五处共用。"""
    try:
        st = os.stat(path)
    except OSError:
        return False
    if not stat.S_ISREG(st.st_mode):
        return False
    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    for dp, _dn, fns in os.walk(pkg_dir):
        for fn in fns:
            fp = os.path.join(dp, fn)
            try:
                fs = os.stat(fp)
            except OSError:
                continue
            if (fs.st_dev, fs.st_ino) == (st.st_dev, st.st_ino):
                return True
    return False


def _trace_in_package_reason(path):
    """S09 §2.4：trace 落点在包目录之内 → 明拒（E_TRACE_IN_PACKAGE，rc=2），
    不默默污染包目录（177 R8）。217 刀二：别名归一后比较（见 _trace_path_key）。
    221 刀1（P0）：路径前缀之外再查硬链接同实体——包外文件名＋包内 inode 也拒。
    222 刀0：inode 判定收敛到 _same_entity_in_package 单一实现。"""
    if _path_in_package(path):
        return ("E_TRACE_IN_PACKAGE detail=path：--trace 落点在包目录内（%s）——"
                "trace 是过程日志，只允许 workdir 或用户显式路径，禁止默认写进包目录"
                % path)
    if _same_entity_in_package(path):
        return ("E_TRACE_IN_PACKAGE detail=hardlink：--trace 落点与包内件同实体"
                "（硬链接 inode 别名）——trace 不得写穿包内件")
    return None


def _run_proc(argv, timeout=None, kind="proc", readable=""):
    """S09 §2.2：统一外部进程封装——subprocess.run＋过程日志。

    - 计时 time.monotonic()；argv 记进 trace（可逐字节重放）。
    - 只捕 subprocess.TimeoutExpired：记 rc=-1、timed_out=true、ms≈timeout*1000
      后把异常继续上抛（超时 rc=-1＋TIMEOUT 文案的产地仍在 _run_edge，177 R2）。
    - 其余 BaseException：_trace_close(..., error=...) 后原样 raise，不许吞成
      rc=-1（防 _ps_exe 的 SystemExit 被吞、doctor powershell 判项假绿）。
    - 正常返回 CompletedProcess，由调用方解包。参数列表形式调用（shell=False），
      无 shell 拼接面。"""
    rec = _trace_new(kind, list(argv), readable)
    t0 = time.monotonic()
    try:
        p = subprocess.run(list(argv), shell=False,
                           capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        _trace_close(rec, -1, len(e.stdout or b""), len(e.stderr or b""), t0,
                     timed_out=True)
        raise
    except BaseException as e:
        _trace_close(rec, None, None, None, t0,
                     error="%s: %s" % (type(e).__name__, str(e)))
        raise
    _trace_close(rec, p.returncode, len(p.stdout or b""), len(p.stderr or b""), t0)
    return p


def _edge_common_args(width=None, height=None, virtual_time=7000):
    """#27：Edge 无头公共参数。禁用 first-run／默认浏览器检查／同步／后台网络／
    组件更新／扩展；width 给定时追加 window-size（height 缺省 2400）。"""
    args = ["--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--virtual-time-budget=%d" % virtual_time,
            "--no-first-run", "--no-default-browser-check", "--disable-sync",
            "--disable-background-networking", "--disable-component-update",
            "--disable-extensions"]
    if width is not None:
        args.append("--window-size=%d,%d" % (width, height or 2400))
    return args


def _run_edge(args, timeout=90, edge=None):
    """宿主无关地启动 Edge 并捕获输出（010）。

    225 实测（009 §四诊断链＋010 最小实验）：Edge 158 headless 的 stdout 与
    文件产物在 Git Bash 直调、cmd /c 中转、Python subprocess 管道（无论父宿主
    是否带控制台）下全部静默失效——exit 0、0 字节、无产物；仅 PowerShell 等
    控制台宿主直接启动可达。故统一经 PowerShell -EncodedCommand 中转：
    - 命令串以 UTF-16LE base64 编码传入，免引号转义，中文路径无损；
    - 参数一律 PS 单引号字面量（内部 ' 转义为 ''），按序传递，不拼 shell 串；
    - 超时不吞错：rc=-1，stderr 注明 TIMEOUT。"""
    ps_args = "& " + " ".join("'" + a.replace("'", "''") + "'"
                              for a in [_edge(edge)] + list(args))
    b64 = base64.b64encode(ps_args.encode("utf-16-le")).decode("ascii")
    try:
        # 178 单（S09）：统一封装 _run_proc 记过程日志（kind=edge、readable=解码后
        # ps_args）；UTF-16LE base64、单引号字面量、'→'' 三条一字节不动；对外仍
        # 返回三元组，超时分支保留（_run_proc 只记日志并上抛 TimeoutExpired）。
        p = _run_proc([_ps_exe(), "-NoProfile", "-EncodedCommand", b64],
                      timeout=timeout, kind="edge", readable=ps_args)
    except subprocess.TimeoutExpired as e:
        tail = (e.stderr or b"")[:200]
        return -1, b"", ("TIMEOUT after %ss: %s" % (timeout, tail)).encode("utf-8", "replace")
    return p.returncode, p.stdout, p.stderr


def _edge_version(edge=None):
    """Edge 文件版本信息（doctor 与 probe/render/gate 报告共用）；
    拿不到写 unknown，不编。"""
    try:
        ep = _edge(edge)
        q = "(Get-Item -LiteralPath '" + ep.replace("'", "''") + "').VersionInfo.ProductVersion"
        # 178 单（S09）：C2 走 _run_proc 记日志（kind=edge-version、readable=""）；
        # 外层 except (Exception, SystemExit)→"unknown" 保留。
        p = _run_proc([_ps_exe(), "-NoProfile", "-Command", q],
                      timeout=30, kind="edge-version")
        return p.stdout.decode("utf-8", errors="replace").strip() or "unknown"
    except (Exception, SystemExit):
        return "unknown"


def _write_report(path, obj, redact=False, workdir=None):
    """--report 落点：父目录不存在或不可写 → 错误写 stderr（单对象）、exit 2，
    不许静默，也不许往 stdout 双段 JSON（012B：解析端只认一个对象）。
    P2-02：同目录 mkstemp → 写／flush／fsync → os.replace 原子替换；
    失败保留旧件、清临时件。
    #33 刀 A：redact=True 时只脱敏本函数自己的失败消息（路径→<workdir>/… 或 <path>/文件名）；
    写入的 obj 不在此脱敏、一个字节不动。"""

    # #33 刀 A：本函数 stderr 失败对象统一出口（样板＝刀 M 的 _emit_fail；形参用 _o，不遮蔽要写入的 obj）
    def _emit_fail(_o):
        if redact:
            _o = _redact_report(_o, _workdir_path(workdir))
        print(json.dumps(_o, ensure_ascii=False), file=sys.stderr)
    if not path:
        return 0
    if _path_in_package(path):
        _emit_fail({"ok": False,
                          "error": "E_WRITE_IN_PACKAGE detail=report：report 落点归一后"
                                   "在包目录内（junction／符号链接别名），拒写"})
        return 2
    apath = os.path.abspath(path)
    d = os.path.dirname(apath)
    if not os.path.isdir(d):
        _emit_fail({"ok": False, "error": "report 父目录不存在：" + d})
        return 2
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=".paperflow-report-", suffix=".tmp", dir=d)
        with io.open(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False, indent=2))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, apath)
        tmp = None
        return 0
    except OSError as e:
        _emit_fail({"ok": False, "error": "report 不可写：" + str(e)})
        return 2
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


# P1-A（2026-11-26）：脱敏与 deliver 拒收共用的绝对路径正则——一处定义，两侧同口径。
# 覆盖 Windows 正／反斜杠盘符、file:///、UNC（双反斜杠＋主机＋share）、POSIX 绝对路径。
# 已脱敏标记（<path>／<workdir>）后面的斜杠被负向断言挡住，二次脱敏不会重复命中。
# 2026-11-27 刀三 A-1～A-4：①POSIX 单段（/root、/tmp、/etc）也收；②路径段允许空格，
# 遇到中文标点／引号收口（C:\Program Files\… 整段）；③盘符前置边界不用 \b（汉字算 \w，
# 位于D:\a\b.png 会漏）改用 ASCII 字母数字边界；④URL 中段 // 不再误判 UNC（scheme 前导冒号
# 与 ASCII 字母数字都挡住），真 UNC 仍收。
# 2026-11-27 119 F1：POSIX 支只认真绝对——斜杠后首字符不许是空格／`.`，前导断言也挡 `.`；
# `./pair.json`、`../x` 不再被当成绝对路径（盘符／UNC／file:// 三支仍允许空格）。
# 2026-11-27 139 I13：①POSIX 前导断言再挡空白（`x /y` 里的 `/y` 不再命中，真行首 `/root` 仍收）；
# ②file:// 支允许路径段带空格（`file:///C:/Program Files/Edge/msedge.exe` 整段命中），
# 空格后的续段不用汉字开头，避免把「后面」这类中文尾巴吞进路径。
_ABS_PATH_RE = re.compile(
    r"(?i)"
    r"file://(?:[A-Za-z]:)?[^\s\"'<>|，。；：！？、（）【】《》「」]+"
    r"(?: [^\s\"'<>|，。；：！？、（）【】《》「」\u3400-\u9fff]+)*"
    r"|\\\\[^\\\"'<>|\r\n，。；：！？、（）【】《》「」]+"
    r"(?:\\[^\\\"'<>|\r\n，。；：！？、（）【】《》「」]+)+"
    r"|(?<![A-Za-z0-9_.:/])//[^/\"'<>|\r\n，。；：！？、（）【】《》「」]+"
    r"(?:/[^/\"'<>|\r\n，。；：！？、（）【】《》「」]+)+"
    # 盘符分支（#31 刀 K）：分隔符 = 两个反斜杠字符（OSError repr 形态 `C:\\Users`，
    # 每个反斜杠在字符串里是两个字符）｜一个反斜杠｜正斜杠；长的在前。
    r"|(?<![A-Za-z0-9_:/\\])[A-Za-z]:(?:\\\\|\\|/)"
    r"(?:[^\\/\"'<>|\r\n，。；：！？、（）【】《》「」]+(?:\\\\|\\|/))*"
    r"[^\\/\"'<>|\r\n，。；：！？、（）【】《》「」]*"
    r"|(?<![\w<>:/.\-\s])/(?![.\s/])(?:[^/\"'<>|\r\n，。；：！？、（）【】《》「」]+/)*"
    r"[^/\"'<>|\r\n，。；：！？、（）【】《》「」]+"
)


def _abs_path_basename(text):
    """P1-A：绝对路径取文件名（file:/// 去前缀、斜杠归一）。"""
    t = (text or "").strip()
    if t[:8].lower() == "file:///":
        t = t[8:]
    t = t.replace("\\", "/").rstrip("/")
    return os.path.basename(t)


def _abs_path_in_obj(obj):
    """P1-Z：在 JSON 解析后的字符串值上查绝对路径，避免 UNC 被 JSON 反斜杠转义后漏检。"""
    if isinstance(obj, str):
        return _ABS_PATH_RE.search(obj) is not None
    if isinstance(obj, dict):
        return any(_abs_path_in_obj(k) or _abs_path_in_obj(v) for k, v in obj.items())
    if isinstance(obj, (list, tuple)):
        return any(_abs_path_in_obj(x) for x in obj)
    return False


def _same_target(a, b):
    """P0-A：两路径是否同一文件（存在走 samefile，不存在按 realpath＋normcase 归一）。"""
    try:
        if os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b):
            return True          # 同一文件（含硬链接别名）
    except OSError:
        pass
    ka = os.path.normcase(os.path.join(
        os.path.realpath(os.path.dirname(a) or os.curdir), os.path.basename(a)))
    kb = os.path.normcase(os.path.join(
        os.path.realpath(os.path.dirname(b) or os.curdir), os.path.basename(b)))
    return ka == kb              # ..／大小写／斜杠／同目录异写法归一


def _same_dir(a, b):
    """两个目录是否同一目录（大小写／斜杠／..／符号链接归一）。"""
    return (os.path.normcase(os.path.realpath(os.path.abspath(a)))
            == os.path.normcase(os.path.realpath(os.path.abspath(b))))


def _output_alias_hit(outputs, inputs, redact=False, workdir=None):
    """P0-A：outputs／inputs＝[(旗标名, 绝对路径)]。

    返回首个 output↔input 或 output↔output 同址判词；只返回字符串，
    调用方负责在写任何件之前退出（rc=2、一个字节不写）。
    #32 刀 L：redact=True 时每条路径在源头单独过 _redact_report 再拼判词
    （_same_target 仍比原路径，只换显示值）。不在 _alias_refuse 里对整句
    事后替换：_ABS_PATH_RE 的路径字符类不排除空格，整句替换会把
    “<路径> 与输入 --html <路径>”当成一条路径吞掉，判词丢半句。"""
    def _show(p):
        return _redact_report(p, _workdir_path(workdir)) if redact else p
    for i, (olabel, opath) in enumerate(outputs):
        if not opath:
            continue
        for ilabel, ipath in inputs:
            if ipath and _same_target(opath, ipath):
                return ("E_OUTPUT_PATH_ALIAS --%s %s 与输入 --%s %s 指向同一文件；"
                        "输出必须与任何输入／输出互异"
                        % (olabel, _show(opath), ilabel, _show(ipath)))
        for olabel2, opath2 in outputs[i + 1:]:
            if opath2 and _same_target(opath, opath2):
                return ("E_OUTPUT_PATH_ALIAS --%s %s 与 --%s %s 指向同一文件；"
                        "输出必须与任何输入／输出互异"
                        % (olabel, _show(opath), olabel2, _show(opath2)))
    return None


def _alias_refuse(msg):
    """P0-A：别名命中统一出口——单对象写 stderr、rc=2。"""
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False), file=sys.stderr)
    return 2


def _redact_report(obj, workdir):
    """0.4.1：--redact 的报告脱敏。只改报告里的路径字符串，不动产物本身。
    workdir 本身 → <workdir>；workdir 下文件 → <workdir>/相对路径；
    其余绝对路径 → <path>/文件名。错误／stderr 里的绝对路径也一并替换。"""
    wd = os.path.abspath(workdir)
    variants = [wd, wd.replace("\\", "/"), wd.replace("/", "\\")]

    def clean(s):
        if not isinstance(s, str) or not s:
            return s
        for w in variants:
            if s == w:
                return "<workdir>"
            if s.startswith(w + os.sep) or s.startswith(w + "/"):
                tail = s[len(w):].lstrip("\\/").replace("\\", "/")
                return "<workdir>/" + tail
            if w in s:
                # 217 刀五：夹在字符串中间的 workdir（如 --user-data-dir=<workdir>\
                # paperflow-dom-...）连随后的分隔符一起归一为 `/`——否则 trace 里
                # 会残留 `\子目录\` 形态，既不好读也容易被当成 UNC 残片。
                s = (s.replace(w + os.sep, "<workdir>/")
                     .replace(w + "/", "<workdir>/"))
                # 脱敏补刀 I（独立复核 N-1）：裸 workdir 串只在其后不是“名字续写字符”的位置替换——
                # 否则 `…\paperflow` 会把 `…\paperflow_console_x\a.png` 的前缀吞成
                # `<workdir>_console_x\a.png`；撞名路径留给下方 _ABS_PATH_RE 按 <path>/文件名 处理。
                # 续写字符只认字母数字与 _ . - ~ + @ $ # % ^：宁可比基线多替换（显示过火），不少替换（露目录名）。
                # 已知边界：汉字／全角标点不在续写集内，`…\paperflow的副本\x.png`、`…\paperflow（副本）\x.png` 仍显示半截（与基线同）。
                # 不并入它们：实测会让“中文括号包住 workdir”“句尾 workdir 后跟汉字”两类从藏名退化为露名（独立复核 12-04）。
                s = re.sub(re.escape(w) + r"(?![0-9A-Za-z_.\-~+@$#%^])", "<workdir>", s)
        if re.match(r"(?i)^([A-Za-z]:[\\/]|\\\\|file:///|/(?![/*])[^\s/]*/)", s):
            base = _abs_path_basename(s)
            return "<path>/" + base if base else "<path>"
        # 错误消息／stderr_tail 里夹的绝对路径：逐个换 <path>/文件名（二次脱敏不重复命中）
        def repl(m):
            base = _abs_path_basename(m.group(0))
            return "<path>/" + base if base else "<path>"
        return _ABS_PATH_RE.sub(repl, s)

    if isinstance(obj, dict):
        return {k: _redact_report(v, workdir) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_report(v, workdir) for v in obj]
    return clean(obj)



def _parse_canvas(s):
    w, h = (int(x) for x in str(s).lower().split("x"))
    return w, h


def _workdir_path(cli=None):
    """中间件目录的落点（只算路径、不建目录）——_resolve_workdir 与失败对象脱敏共用。"""
    if cli:
        base = cli
    else:
        env = (os.environ.get("PAPERFLOW_WORKDIR") or "").strip()
        base = env if env else os.path.join(tempfile.gettempdir(), "paperflow")
    return os.path.abspath(base)


def _resolve_workdir(cli=None):
    """中间件工作目录解析器（011 任务 A），probe/render/gate/doctor/regression 共用。

    优先级：--workdir > PAPERFLOW_WORKDIR > 系统临时目录下的 paperflow 子目录。
    环境变量为空或未设当作未设；解析后目录不存在则创建；
    创建或写入失败抛 SystemExit(doctor:workdir)，不悄悄换目录。
    不在 import 期执行——只在各子命令实际需要中间件时调用。"""
    base = _workdir_path(cli)
    try:
        os.makedirs(base, exist_ok=True)
        # 可写性探针（229 R-1）：唯一命名 mkstemp 随机名＋O_EXCL，取代固定名
        # .write_test 的 remove→create——并发进程各建各的，无 EEXIST／WinError5 互删。
        # 222 刀2 的硬链接守卫保留作纵深：旧固定名若被预建成包内件硬链接，仍 fail closed
        # （只读检查，不再 unlink／创建该名）；workdir 经 junction 落进包目录也先拒。
        if _path_in_package(base):
            raise SystemExit("E_WORKDIR_PROBE_UNSAFE：workdir 归一后落在包目录内"
                             "（junction／符号链接别名），拒绝落探针（落点 " + base + "）")
        legacy_wt = os.path.join(base, ".write_test")
        if _same_entity_in_package(legacy_wt):
            raise SystemExit("E_WORKDIR_PROBE_UNSAFE：workdir 探针文件与包内件同实体"
                             "（硬链接别名），拒写（落点 " + legacy_wt + "）")
        wt = None
        try:
            try:
                fd_wt, wt = tempfile.mkstemp(prefix=".write_test-", dir=base)
            except OSError as e:
                raise SystemExit("E_WORKDIR_PROBE_UNSAFE：workdir 探针文件建不了（%s）"
                                 % e)
            # 0.9.1 刀2补刀：fd 必关——fdopen 成功由 with 关；fdopen 自身失败则 finally 显式 close。
            fdopen_ok = False
            try:
                f = os.fdopen(fd_wt, "w", encoding="utf-8")
                fdopen_ok = True
                with f:
                    f.write("ok")
            finally:
                if not fdopen_ok:
                    try:
                        os.close(fd_wt)
                    except OSError:
                        pass
        finally:
            # 0.9.1 刀2 R-1：探针写完即删（best-effort）；删失败不阻断，目的（证明可写）已达成。
            if wt is not None:
                try:
                    os.unlink(wt)
                except OSError:
                    pass
    except SystemExit:
        raise
    except OSError as e:
        raise SystemExit("doctor:workdir 工作目录不可用：" + str(e)
                         + "（落点 " + base + "）——用 --workdir 或 PAPERFLOW_WORKDIR "
                         "另指一个可写目录")
    return base


def _file_url(path):
    """P1-B：本地路径 → file:// URL。`#`／`%`／空格／中文等保留字符一律百分号编码。"""
    return "file:///" + urllib.parse.quote(
        os.path.abspath(path).replace("\\", "/"), safe="/:")


def _dir_file_url(path):
    """P1-B：目录 → file:// URL，保留尾部斜杠（<base href> 用）。"""
    ap = os.path.abspath(path).replace("\\", "/")
    if not ap.endswith("/"):
        ap += "/"
    return "file:///" + urllib.parse.quote(ap, safe="/:")


# P2-04：body 选择器边界——`.xxbody`／`tbody` 不算 body；height 前不许接 `-`／字母数字，
# 不许误吃 `line-height`／`min-height`／`max-height`。
_BODY_RULE_RE = re.compile(
    r"(?<![-\w.])body\s*\{[^}]*?(?<![-\w])height\s*:\s*(\d+)px[^}]*\}")
_BODY_HEIGHT_SUB_RE = re.compile(r"(?<![-\w])height\s*:\s*\d+px")


def _probe_marker():
    return "pf_" + uuid.uuid4().hex


def _inject_base(src, srcdir):
    """P2-10：给副本注入 <base href=原目录 file URL>，相对 CSS／字体／图片不因
    副本落 workdir 而失效；已有 <base> 的稿不重复注入（用户自己的 base 优先）。"""
    if not srcdir or re.search(r"<base\b", src, flags=re.I):
        return src
    base_url = _dir_file_url(srcdir)
    tag = '<base href="%s">' % base_url.replace("&", "&amp;").replace('"', "&quot;")
    m = re.search(r"<head\b[^>]*>", src, flags=re.I)
    if not m:
        m = re.search(r"<html\b[^>]*>", src, flags=re.I)
    if m:
        return src[:m.end()] + tag + src[m.end():]
    return tag + src


def _probe_html(src, home, srcdir=None):
    """把 body 的 height 换成 auto、去掉 overflow:hidden，注入 scrollHeight 探针。
    探针使用随机 data-paperflow-probe 标记，不占用也不改写用户 id／CSS／JS。
    结束标签按大小写与空白兼容；省略 </body> 时追加到文末。"""
    src = _inject_base(src, srcdir)
    marker = _probe_marker()
    m = _BODY_RULE_RE.search(src)
    if not m:
        raise SystemExit("没找到带 height 的 body{}：母版 body 规则需写死 height:Npx 才能量")
    body = m.group(0)
    new = _BODY_HEIGHT_SUB_RE.sub("height:auto", body)
    new = re.sub(r"overflow\s*:\s*hidden;?", "", new)
    src = src.replace(body, new)
    inject = ('<pre data-paperflow-probe="%s"></pre><script>'
              'var p=document.querySelector(\'[data-paperflow-probe="%s"]\');'
              'if(p){p.textContent="PH="+document.body.scrollHeight;}</script>') % (marker, marker)
    close = re.search(r"</body\s*>", src, flags=re.I)
    tmp = src[:close.start()] + inject + src[close.start():] if close else src + inject
    fd, ppath = tempfile.mkstemp(prefix="paperflow-probe-", suffix=".html", dir=home)
    try:
        with io.open(fd, "w", encoding="utf-8") as f:
            f.write(tmp)
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.remove(ppath)
        except OSError:
            pass
        raise
    return ppath, marker


def natural_height(html, edge=None, width=2400, workdir=None):
    """稳定 probe（012）：探针脚本先等 document.fonts.ready 再写 scrollHeight；
    Python 侧连量 3 次（间隔≥300ms），取最大值；极差>2px 报
    E_BODY_HEIGHT_MISSING detail=unstable_probe，不许拿首值或均值掩盖。
    P0-B：每次 mkstemp 唯一探针＋独立 Edge profile；采样前后复核探针 SHA256；
    无论成败 finally 清探针与 profile。
    返回 (natural_height, probe_file, samples)；读不到探针抛
    E_BODY_HEIGHT_MISSING。"""
    src = io.open(html, encoding="utf-8").read()
    home = _resolve_workdir(workdir)
    ppath = None
    profile = None
    try:
        ppath, marker = _probe_html(src, home, os.path.dirname(os.path.abspath(html)))
        want = hashlib.sha256(_read_bytes(ppath)).hexdigest()
        profile = tempfile.mkdtemp(prefix="paperflow-probe-profile-", dir=home)

        def _probe_sha():
            return hashlib.sha256(_read_bytes(ppath)).hexdigest()

        samples = []
        for i in range(3):
            if _probe_sha() != want:
                raise SystemExit("E_BODY_HEIGHT_MISSING detail=probe_file_changed："
                                 "探针文件在采样前被改写：" + ppath)
            rc, out, err = _run_edge(
                _edge_common_args(width=width) + [
                    "--user-data-dir=" + profile, "--dump-dom", _file_url(ppath)],
                edge=edge, timeout=90)
            if _probe_sha() != want:
                raise SystemExit("E_BODY_HEIGHT_MISSING detail=probe_file_changed："
                                 "探针文件在采样中被改写：" + ppath)
            txt = out.decode("utf-8", errors="replace")
            got = re.findall(r'<pre data-paperflow-probe="%s">PH=(\d+)</pre>'
                             % re.escape(marker), txt)   # 只认本次随机探针
            if not got:
                raise SystemExit("E_BODY_HEIGHT_MISSING 没读到探针值（fonts.ready 或脚本没跑）: "
                                 + ppath + " ｜ stderr: " + err.decode("utf-8", "replace")[:120])
            samples.append(int(got[-1]))
            if i < 2:
                time.sleep(0.3)
        variance = max(samples) - min(samples)
        if variance > 2:
            raise SystemExit("E_BODY_HEIGHT_MISSING detail=unstable_probe samples=%s variance=%d"
                             % (samples, variance))
        return max(samples), ppath, samples
    finally:
        if ppath:
            try:
                os.remove(ppath)
            except OSError:
                pass
        if profile:
            shutil.rmtree(profile, ignore_errors=True)


_DOM_SNAPSHOT_JS = r"""
(function(){
  function visibleText(){
    var out=[], skipTags={SCRIPT:1,STYLE:1,HEAD:1,TEMPLATE:1,NOSCRIPT:1};
    var root=document.body;
    if(!root) return "";
    var walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,null);
    var n;
    while((n=walker.nextNode())){
      var p=n.parentElement;
      if(!p) continue;
      var bad=false, q=p;
      while(q){
        if((q.getAttribute("data-paperflow-probe")===window.__paperflowProbeToken) || skipTags[q.tagName]){bad=true;break;}
        var st=window.getComputedStyle(q);
        if(st.display==="none" || st.visibility==="hidden" || parseFloat(st.opacity)===0){bad=true;break;}
        if(q===root) break;
        q=q.parentElement;
      }
      if(bad) continue;
      var r=document.createRange();
      r.selectNodeContents(n);
      if(r.getClientRects().length===0) continue;
      out.push(n.nodeValue);
    }
    return out.join("");
  }
  function footData(){
    var all=document.querySelectorAll(".foot"), foots=[], i;
    for(i=0;i<all.length;i++){
      var f=all[i], anc=f.parentElement, nested=false;
      while(anc && anc!==document.body){
        if(anc.classList && anc.classList.contains("foot")){nested=true;break;}
        anc=anc.parentElement;
      }
      if(!nested) foots.push(f);
    }
    var body=document.body;
    var bcs=window.getComputedStyle(body);
    var bl=body.getBoundingClientRect().left + (parseFloat(bcs.borderLeftWidth)||0) + (parseFloat(bcs.paddingLeft)||0);
    var br=body.getBoundingClientRect().left + (parseFloat(bcs.borderLeftWidth)||0) + body.clientWidth - (parseFloat(bcs.paddingRight)||0);
    var d={body:{left:bl,right:br,width:br-bl},
           foot:{count:foots.length,x:null,width:null,items:[],blocks:[],direct_blocks:[]}};
    var minx=null, maxr=null, minTx=null, maxTr=null;
    for(i=0;i<foots.length;i++){
      var f2=foots[i], fb=f2.getBoundingClientRect();
      var its=f2.querySelectorAll("i"), direct=0, c;
      for(c=0;c<f2.children.length;c++){ if(f2.children[c].tagName==="I") direct++; }
      d.foot.blocks.push(its.length);
      d.foot.direct_blocks.push(direct);
      if(minx===null || fb.left<minx) minx=fb.left;
      if(maxr===null || fb.right>maxr) maxr=fb.right;
      for(c=0;c<its.length;c++){
        var it=its[c], ib=it.getBoundingClientRect();
        if(minx===null || ib.left<minx) minx=ib.left;
        if(maxr===null || ib.right>maxr) maxr=ib.right;
        var tops={}, lines=0;
        var tw=document.createTreeWalker(it,NodeFilter.SHOW_TEXT,null), tn;
        while((tn=tw.nextNode())){
          var rr=document.createRange();
          rr.selectNodeContents(tn);
          var rects=rr.getClientRects(), k;
          for(k=0;k<rects.length;k++){
            if(rects[k].width<=0 && rects[k].height<=0) continue;
            if(minTx===null || rects[k].left<minTx) minTx=rects[k].left;
            if(maxTr===null || rects[k].right>maxTr) maxTr=rects[k].right;
            var top=Math.round(rects[k].top*2)/2;
            if(!tops[top]){tops[top]=1;lines++;}
          }
        }
        d.foot.items.push({x:Math.round(ib.left*10)/10,width:Math.round(ib.width*10)/10,lines:lines,text:(it.textContent||'').replace(/\s+/g,' ').trim().slice(0,6)});
      }
    }
    if(minx!==null){
      d.foot.x=Math.round(minx*10)/10;
      d.foot.width=Math.round((maxr-minx)*10)/10;
    }
    if(minTx!==null){
      d.foot.text_x=Math.round(minTx*10)/10;
      d.foot.text_width=Math.round((maxTr-minTx)*10)/10;
    }
    return d;
  }
  function geomData(){
    function r1(v){return Math.round(v*10)/10;}
    var lanesEl=document.querySelector(".lanes");
    if(!lanesEl){return {lanes:null,nodes:[],col_x:[],lane_y:[]};}
    var lb=lanesEl.getBoundingClientRect();
    var lanes={left:r1(lb.left),top:r1(lb.top),width:r1(lb.width),height:r1(lb.height)};
    var laneEls=[],cellsOf=[],i,k;
    var allLanes=lanesEl.querySelectorAll(".lane");
    for(i=0;i<allLanes.length;i++){
      laneEls.push(allLanes[i]);
      var cs=allLanes[i].querySelectorAll(".cells > .lcell"), arr=[];
      for(k=0;k<cs.length;k++){arr.push(cs[k]);}
      cellsOf.push(arr);
    }
    var col_x=[],lane_y=[];
    function pushX(v){v=r1(v);if(col_x.indexOf(v)<0){col_x.push(v);}}
    function pushY(v){v=r1(v);if(lane_y.indexOf(v)<0){lane_y.push(v);}}
    var allCells=lanesEl.querySelectorAll(".lcell");
    for(i=0;i<allCells.length;i++){
      var cb=allCells[i].getBoundingClientRect();
      pushX(cb.left);pushX(cb.right);
    }
    for(i=0;i<laneEls.length;i++){
      var lb2=laneEls[i].getBoundingClientRect();
      pushY(lb2.top);pushY(lb2.bottom);
    }
    var nodes=[];
    var marked=lanesEl.querySelectorAll("[data-node]");
    for(i=0;i<marked.length;i++){
      var el=marked[i],id=el.getAttribute("data-node");
      if(!id){continue;}
      var cellEl=null,laneEl=null,q=el;
      while(q&&q!==lanesEl){
        if(!cellEl&&q.classList&&q.classList.contains("lcell")){cellEl=q;}
        if(!laneEl&&q.classList&&q.classList.contains("lane")){laneEl=q;}
        q=q.parentElement;
      }
      var li=-1,ci=-1;
      for(k=0;k<laneEls.length;k++){if(laneEls[k]===laneEl){li=k;break;}}
      if(cellEl&&laneEl){var arr2=cellsOf[li]||[];
        for(k=0;k<arr2.length;k++){if(arr2[k]===cellEl){ci=k;break;}}
      }
      var nb=el.getBoundingClientRect();
      // 0.8.1 B4：只读 label（节点人话名，截 40 字）——不改 id／坐标／lane_idx／col_idx；
      nodes.push({id:id,left:r1(nb.left),top:r1(nb.top),right:r1(nb.right),
                  bottom:r1(nb.bottom),width:r1(nb.width),height:r1(nb.height),
                  lane_idx:li,col_idx:ci,
                  label:(el.innerText||el.textContent||"").replace(/\s+/g," ").trim().slice(0,40)});
    }
    col_x.sort(function(a,b){return a-b;});
    lane_y.sort(function(a,b){return a-b;});
    return {lanes:lanes,nodes:nodes,col_x:col_x,lane_y:lane_y};
  }
  function gapData(){
    // 168 单（S03）：body 直接子块单段空白采样，边界写死 body 层——嵌套容器
    // 内的间距（如 .card .sub 贴底 auto）属版面语言，不进本采样（166 §二.3）。
    var skipTags={SCRIPT:1,STYLE:1};
    var body=document.body;
    if(!body) return {blocks:[],gaps:[]};
    var blocks=[],i;
    var children=body.children;
    for(i=0;i<children.length;i++){
      var el=children[i];
      if(skipTags[el.tagName]) continue;
      if(el.getAttribute && el.getAttribute("data-paperflow-probe")===window.__paperflowProbeToken) continue;
      var r=el.getBoundingClientRect();
      var name=el.tagName.toLowerCase();
      if(el.classList && el.classList.length){name+="."+String(el.classList[0]);}
      blocks.push({i:blocks.length, tag:name,
                   top:Math.round(r.top*10)/10, bottom:Math.round(r.bottom*10)/10});
    }
    // 零高块合并（166 §五）：零高块（如 .gap 显式间距容器）不产生新分隔、也不许
    // 跳过导致前后拆段——gap 只在相邻可见段（非零高）之间算，段的首尾取最外可见
    // 块的 top／bottom；gap 恰为 0.0 是真事（overview 有 6 段紧贴），保留不丢。
    var segs=[],k;
    for(k=0;k<blocks.length;k++){
      if(blocks[k].bottom>blocks[k].top){segs.push(blocks[k]);}
    }
    var gaps=[];
    for(k=1;k<segs.length;k++){
      gaps.push({between:String(segs[k-1].i)+">"+String(segs[k].i),
                 gap:Math.round((segs[k].top-segs[k-1].bottom)*10)/10});
    }
    return {blocks:blocks,gaps:gaps};
  }
  function visData(){
    // 199 C0 补丁③：连接声明可见性采样（g.swim-link 及其直接 path）——
    // 只采原始读数、不判（判据在 gate 侧按实测表固化）。实测依据（Edge
    // 158.0.4370.45，199 回件）：checkVisibility 对「祖先 g display:none」
    // 漏报（g.check/p.check 恒 true），故 g 级另采 computed display；
    // stroke 判据只认 path 级（g 级 computed stroke 恒初始值 none，判它会
    // 全件误红）；inDefs 独立采（defs 内不渲染，checkVisibility 恒 true）。
    var links=document.querySelectorAll("g.swim-link"), out=[], i, j;
    for(i=0;i<links.length;i++){
      var g=links[i], item={};
      item.from=g.getAttribute("data-from");
      item.to=g.getAttribute("data-to");
      item.kind=g.getAttribute("data-kind");
      item.sig=g.getAttribute("data-link-sig");
      var gv={};
      try{gv.check=(typeof g.checkVisibility==="function")?(g.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})===true):null;}catch(e){gv.check=null;}
      var gcs=window.getComputedStyle(g);
      gv.display=gcs.display;gv.visibility=gcs.visibility;gv.opacity=gcs.opacity;
      item.g=gv;
      item.inDefs=false;
      var a=g.parentElement;
      while(a){if(a.tagName&&a.tagName.toLowerCase()==="defs"){item.inDefs=true;break;}a=a.parentElement;}
      var paths=[];
      for(j=0;j<g.children.length;j++){
        var ch=g.children[j];
        if(ch.tagName&&ch.tagName.toLowerCase()==="path"){
          var pv={};
          try{pv.check=(typeof ch.checkVisibility==="function")?(ch.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})===true):null;}catch(e){pv.check=null;}
          var pcs=window.getComputedStyle(ch);
          pv.display=pcs.display;pv.visibility=pcs.visibility;pv.opacity=pcs.opacity;
          pv.stroke=pcs.stroke;pv.stroke_width=pcs.strokeWidth;
          paths.push(pv);
        }
      }
      item.paths=paths;
      out.push(item);
    }
    return {links:out};
  }
  function linkData(){
    // 200 C1（方案 C 第一刀）：浏览器真实连接数据采集——只测不判，gate 本刀
    // 不消费 LINK 判任何红（唯一例外＝两次采样不一致复用 E_DOM_UNSTABLE
    // detail=link，与 VT/GEOM/GAP/VIS 稳定性同构）。字段名固定、缺值 null、
    // 不许缺键。判据依据＝198 Q2/Q4/Q7/Q8＋补丁 P3/P4/P5/P8/P9。
    var NS_SVG="http://www.w3.org/2000/svg";
    // 连接段修复刀1 腿B（独立复核）：干净 realm 破自证循环——页面内可整体换掉
    // Function.prototype.toString 让一切判原生（"toString 自证循环"，A1 假绿
    // 根因）；独立 iframe 的 contentWindow 有它自己的内建原型，页面脚本碰不到。
    // 独立复核实测：createHTMLDocument().defaultView===null（取不到），故用
    // srcdoc iframe；取不到时回退页面内 toString 旧口径，并单独标
    // native.clean_realm=false 供复核（gate 不因此判红）。
    var _cleanTS=null;
    try{
      var _cf=document.createElement("iframe");
      _cf.setAttribute("srcdoc","<!DOCTYPE html><html><body></body></html>");
      _cf.setAttribute("style","display:none;width:0;height:0;border:0");
      (document.body||document.documentElement).appendChild(_cf);
      _cleanTS=_cf.contentWindow.Function.prototype.toString;
      if(_cf.parentNode)_cf.parentNode.removeChild(_cf);
    }catch(e){_cleanTS=null;}
    function nativeOf(fn){
      // 198 P5：native 判定——toString 含 [native code]；取原型/调用自身
      // try-catch，异常按 false（防 hook 页里连 toString 访问都被劫）。
      // 208 刀1：优先干净 realm 的 toString（另一个 realm 的内建函数页面改
      // 不动）；不可用时回退页面内（旧口径，报告标 clean_realm=false）。
      try{
        if(_cleanTS) return _cleanTS.call(fn).indexOf("[native code]")>=0;
        return Function.prototype.toString.call(fn).indexOf("[native code]")>=0;
      }
      catch(e){return false;}
    }
    var out={caps:["vt","foot","geom","gap","vis","link"],probe_js_sha:null,
             user_script_count:0,native_ok:false,native:null,links:[],marker_defs:{}};
    // 210 刀1：marker 定义全字段表（id → w/h/units/refx/refy/viewbox/par/
    // overflow/orient/children）——def 的 11 键保持原样，几何引擎读这张表。
    var _mkdefs=out.marker_defs;
    // 206 刀 1：采样步长自适应图宽——step=max(8, ceil(canvas_w/400))，替换
    // 固定 20（固定步长在大图上相邻采样点的弦仍可跨过窄卡）。图宽取根 svg
    // 的 width 属性，退而 clientWidth，再退 1200；gate 侧用渲染 PNG 宽同式
    // 重算步长，与 total_length 做点数对账（206 刀 1 可复核兜底）。
    var _svw=(function(){
      var _s=document.querySelector("svg");
      var _w=_s?parseFloat(_s.getAttribute("width")):NaN;
      return (isFinite(_w)&&_w>0)?_w:(document.documentElement.clientWidth||1200);
    })();
    var _step=Math.max(8,Math.ceil(_svw/400));
    out.sample_step=_step;
    var nat={};
    // 208 刀1 腿B：干净 realm 可用性入报告（false＝回退页面内 toString，判据
    // 可信度降档，供复核；不判红）。
    nat.clean_realm=Boolean(_cleanTS);
    try{nat.getScreenCTM=nativeOf(SVGGraphicsElement.prototype.getScreenCTM);}
    catch(e){nat.getScreenCTM=false;}
    // 实测（200 C1）：getPointAtLength/getTotalLength 在 SVGGeometryElement
    // 原型上（SVGGraphicsElement 没有这两个方法，取了就是 undefined）——工单
    // §3.1-6 说「SVG 图形元素原型」，按 Edge 158 实际原型落。
    try{nat.getPointAtLength=nativeOf(SVGGeometryElement.prototype.getPointAtLength);}
    catch(e){nat.getPointAtLength=false;}
    try{nat.getBoundingClientRect=nativeOf(Element.prototype.getBoundingClientRect);}
    catch(e){nat.getBoundingClientRect=false;}
    try{nat.getComputedStyle=nativeOf(window.getComputedStyle);}
    catch(e){nat.getComputedStyle=false;}
    // 204 刀 4（P0-Ⅳ）：native 哨兵扩三项——JSON.stringify（203 V3 伪造 LINK
    // 的通道）、Document.prototype.querySelectorAll（采集入口）、实例自有属性
    //（203 V4 手法：把几何方法直接挂到元素实例上，原型层看不到）。
    try{nat.JSON_stringify=nativeOf(JSON.stringify);}
    catch(e){nat.JSON_stringify=false;}
    try{nat.querySelectorAll=nativeOf(Document.prototype.querySelectorAll);}
    catch(e){nat.querySelectorAll=false;}
    // 206 刀 2：哨兵再扩面——Function.prototype.toString 自身原生性（nativeOf
    // 全靠它，它被劫则哨兵全盲）、Object.prototype.toJSON 非原生（203 V3/205
    // B4 伪造通道：JSON.stringify 序列化 payload 时自动调它改写字段）、
    // Object.prototype 自有键快照（gate 侧白名单对平，新增键即红）。
    try{nat.Function_toString=nativeOf(Function.prototype.toString);}
    catch(e){nat.Function_toString=false;}
    try{nat.toJSON_free=(typeof Object.prototype.toJSON==="undefined")
        ?true:nativeOf(Object.prototype.toJSON);}
    catch(e){nat.toJSON_free=false;}
    try{nat.op_keys=Object.getOwnPropertyNames(Object.prototype).slice().sort();}
    catch(e){nat.op_keys=null;}
    var _GEOM_NAMES=["getScreenCTM","getPointAtLength","getTotalLength","getBBox"];
    var _inst_hook=false;
    try{
      // 206 刀 2：实例自有属性扫描扩到全部 SVG 后代（根 svg/marker/defs 一并查
    // ——几何方法挂实例不止挂在声明 g 的 path 上）。
    var _els=document.querySelectorAll("svg, svg *");
      for(var _ei=0;_ei<_els.length;_ei++){
        var _own=Object.getOwnPropertyNames(_els[_ei]);
        for(var _gi=0;_gi<_GEOM_NAMES.length;_gi++){
          if(_own.indexOf(_GEOM_NAMES[_gi])>=0){_inst_hook=true;break;}
        }
        if(_inst_hook)break;
      }
    }catch(e){_inst_hook=true;}
    nat.instance_hook_free=!_inst_hook;
    out.native=nat;
    out.native_ok=Boolean(nat.getScreenCTM&&nat.getPointAtLength&&
                          nat.getBoundingClientRect&&nat.getComputedStyle&&
                          nat.JSON_stringify&&nat.querySelectorAll&&
                          nat.Function_toString&&nat.toJSON_free&&
                          nat.op_keys&&nat.instance_hook_free);
    // user_script_count：文档内 <script> 总数减注入的探针（带标记属性）。
    var sc=document.querySelectorAll("script"),uc=0;
    for(var s=0;s<sc.length;s++){
      if(!sc[s].getAttribute("data-paperflow-probe-script")) uc++;
    }
    out.user_script_count=uc;
    out.user_script_count_mirror=uc;
    // 206 刀 2：事件属性计数——元素自有 on* 属性（<script> 之外的脚本通道，
    // Cursor 205 P0-1：onload 事件属性可承载脚本而 uc=0）；镜像双写＝payload
    // 自述与浏览器实数两个数，与源码侧正则数三源对平（gate 侧，B4 实证
    // payload 自述可被 toJSON 改写——镜像不认识字段名，改写漏镜即露馅）。
    var _ea=0,_all=document.querySelectorAll("*");
    for(var _ai=0;_ai<_all.length;_ai++){
      var _ats=_all[_ai].attributes;
      if(!_ats)continue;
      for(var _aj=0;_aj<_ats.length;_aj++){
        if(/^on[a-z]+$/i.test(_ats[_aj].name||""))_ea++;
      }
    }
    out.event_attr_count=_ea;
    out.event_attr_count_mirror=_ea;
    // links：与 visData 同源（querySelectorAll("g.swim-link")）。
    var gs=document.querySelectorAll("g.swim-link");
    for(var i=0;i<gs.length;i++){
      var g=gs[i], item={from:g.getAttribute("data-from"),
                         to:g.getAttribute("data-to"),
                         kind:g.getAttribute("data-kind"),
                         sig:g.getAttribute("data-link-sig"),
                         not_svg:false,g_error:null,paths:[],
                         markers:{start:{ref:null,def:null},end:{ref:null,def:null}}};
      try{
        // P3：命名空间先判——非 SVG 命名空间不调 getScreenCTM/getPointAtLength
        //（foreign-content 破出件是 HTMLUnknownElement，调了会抛、掀整份快照）。
        if(g.namespaceURI!==NS_SVG){
          item.not_svg=true;
        }else{
          var kids=g.children;
          for(var j=0;j<kids.length;j++){
            var p=kids[j];
            if(!(p.tagName&&p.tagName.toLowerCase()==="path")) continue;
            var pv={not_svg:false,error:null,attr_d:null,computed_d:null,
                    computed_transform:null,display:null,visibility:null,
                    opacity:null,stroke:null,stroke_width:null,
                    total_length:null,points:[],corners:[],multi_subpath:false,
                    rect:null,self_bad:null};
            // P4：逐 path 独立 try——任何异常写该条 error，绝不向上抛。
            try{
              if(p.namespaceURI!==NS_SVG){
                pv.not_svg=true;
              }else{
                pv.attr_d=p.getAttribute("d");
                var cs=window.getComputedStyle(p);
                pv.computed_d=cs.d;
                pv.computed_transform=cs.transform;
                pv.display=cs.display;pv.visibility=cs.visibility;
                pv.opacity=cs.opacity;pv.stroke=cs.stroke;
                pv.stroke_width=cs.strokeWidth;
                try{pv.total_length=p.getTotalLength();}
                catch(e){pv.total_length=null;pv.error=String(e);}
                // CTM 真实屏幕点：getScreenCTM＋getPointAtLength 沿 path 采样，
                // CTM 手乘（x'=a*x+c*y+e, y'=b*x+d*y+f）得 client 坐标——实测
                // Edge 158 的 getScreenCTM 返回 SVGMatrix 无 mapPoint 方法，
                // 手乘与 198 Q1 的 CTM(a,d,e,f) 口径一致。采样确定性（可复现）
                // ＝自适应步长每 max(8, ceil(canvas_w/400)) user units 一点
                // （206 刀 1，图宽口径见 out.sample_step）、强制包含起点 t=0
                // 与终点 t=total_length；total_length 为 0 或 null（抛错）时
                // 点集为空数组。坐标 1 位小数。
                try{
                  var ctm=p.getScreenCTM();
                  if(pv.total_length>0&&ctm){
                    var ma=ctm.a, mb=ctm.b, mc=ctm.c, md=ctm.d,
                        me=ctm.e, mf=ctm.f;
                    for(var t=0;t<pv.total_length;t+=_step){
                      var q=p.getPointAtLength(t);
                      pv.points.push({t:Math.round(t*10)/10,
                                      x:Math.round((ma*q.x+mc*q.y+me)*10)/10,
                                      y:Math.round((mb*q.x+md*q.y+mf)*10)/10});
                    }
                    var pe=p.getPointAtLength(pv.total_length);
                    pv.points.push({t:Math.round(pv.total_length*10)/10,
                                    x:Math.round((ma*pe.x+mc*pe.y+me)*10)/10,
                                    y:Math.round((mb*pe.x+md*pe.y+mf)*10)/10});
                  }
                  // 201 C2（T1）：精确拐点 corners——points 每 20 user units 采样
                  // 不落在 M/L 命令点上，拐角是斜切近似；LINK 要当几何权威必须有
                  // 直角拐点。剥 computed_d 的 path("…"） 壳后用与 Python 侧 [ML]
                  // 同口径的正则解析全部 M/L 用户坐标（覆盖负号、小数），CTM 手乘
                  // （x'=a*x+c*y+e, y'=b*x+d*y+f）＋1 位小数（与 points 同精度），
                  // 按序输出，强制含起点（d 串首个 M 命令点即路径起点；病态件 d
                  // 以 L 开头时用 points[0]＝t=0 的 client 起点补首）。computed_d
                  // 为 "none" 或解析不到任何 M/L 时 corners=[]（保留 points 不删）。
                  // 本块在逐 path try 内：解析或手乘异常只写 error，corners 保留
                  // 已采到的部分，绝不向上抛、不掀快照。
                  if(ctm&&pv.computed_d&&pv.computed_d!=="none"){
                    var cdS=String(pv.computed_d)
                      .replace(/^path\("/,"").replace(/"\)\s*$/,"");
                    // 204 P1-①：多子路径检测——computed_d 剥壳后 M 指令 ≥2 即
                    // 多子路径（M…Z M…Z），把后一子路径当折线延续是错的；gate
                    // 侧按 fail closed 判红（E_LINK_DECL detail=multi_subpath）。
                    pv.multi_subpath=(cdS.match(/M/g)||[]).length>=2;
                    var cFirst=null,cCor=[],cRe=/([ML])\s*(-?\d*\.?\d+)\s+(-?\d*\.?\d+)/g,
                        cM;
                    while((cM=cRe.exec(cdS))!==null){
                      var cx=parseFloat(cM[2]),cy=parseFloat(cM[3]);
                      if(cFirst===null)cFirst=cM[1];
                      cCor.push({x:Math.round((ma*cx+mc*cy+me)*10)/10,
                                 y:Math.round((mb*cx+md*cy+mf)*10)/10});
                    }
                    if(cCor.length>0&&cFirst!=="M"&&pv.points.length>0){
                      cCor.unshift({x:pv.points[0].x,y:pv.points[0].y});
                    }
                    pv.corners=cCor;
                  }
                }catch(e){
                  pv.error=pv.error?pv.error+"; "+String(e):String(e);
                }
                // 连接段修复刀1 腿A（独立复核补丁1 口径）：几何自洽性交叉——points
                // 由 getPointAtLength＋getScreenCTM 得来，rect 由
                // getBoundingClientRect 得来，是两条独立通道；同一条 path 的
                // 采样点必须落在自身 rect 外扩（笔宽半宽＋2px）内。任一采样点
                // 越界＝两条通道说法不一（页内脚本改了其中一条，含原型层挂
                // getScreenCTM 平移与恒返 getPointAtLength），记 self_bad 计数。
                // 统一平移两边则相对关系不变（照样判红）；只挪线必与自身 rect
                // 矛盾。不依赖任何原生性判定，异常置 null（gate 不因此判红）。
                try{
                  var _gr=p.getBoundingClientRect();
                  var _swg=parseFloat(pv.stroke_width); if(!isFinite(_swg))_swg=0;
                  var _tol=Math.max(2.0,_swg/2+2.0);
                  pv.rect=[Math.round(_gr.left*10)/10,Math.round(_gr.top*10)/10,
                           Math.round(_gr.right*10)/10,Math.round(_gr.bottom*10)/10];
                  // 208 刀1 腿A 守卫：不可见 path 不做自洽判定——display:none／
                  // visibility:hidden／<defs> 内的元素 getBoundingClientRect 全零
                  // 或与采样点不同基准，会把正常采样点全判越界（8a/8b 实测误伤）；
                  // 隐藏件归 VIS 判据专码（E_LINK_INVISIBLE），本腿只判"两条可见
                  // 通道说法不一"。
                  if(pv.display==="none"||pv.visibility==="hidden"||
                     (_gr.width===0&&_gr.height===0)){
                    pv.self_bad=0;
                  }else{
                    var _sb=0;
                    for(var _sk=0;_sk<pv.points.length;_sk++){
                      var _sx=pv.points[_sk].x,_sy=pv.points[_sk].y;
                      if(_sx<pv.rect[0]-_tol||_sx>pv.rect[2]+_tol||
                         _sy<pv.rect[1]-_tol||_sy>pv.rect[3]+_tol)_sb++;
                    }
                    pv.self_bad=_sb;
                  }
                }catch(e){pv.rect=null;pv.self_bad=null;}
                // marker 元数据：读 computed marker-start/marker-end（属性与 CSS
                // 供给都覆盖），url(#id) 解析后查文档内 <marker> 定义，采 W/H/
                // Units/refX/refY/viewBox/overflow/orient/内容 bbox/子 d 原文
                //（206 刀 4 扩采，墨迹盒全部输入）；找不到定义 def=null（C1
                // 只记录，不判 unresolved——C0 的源码侧 marker_unresolved 不受影响）。
                var msv=mkRef(cs.markerStart), mev=mkRef(cs.markerEnd);
                if(item.markers.start.ref===null&&msv.ref!==null) item.markers.start=msv;
                if(item.markers.end.ref===null&&mev.ref!==null) item.markers.end=mev;
              }
            }catch(e){pv.error=String(e);}
            item.paths.push(pv);
          }
        }
      }catch(e){item.g_error=String(e);}
      out.links.push(item);
    }
    return out;
    function mkRef(v){
      // marker 引用解析＋定义查找（linkData 私有；挂在函数尾部由提升生效）。
      if(!v||v==="none") return {ref:null,def:null};
      var m=String(v).match(/url\(\s*["']?#([^)"'\s]+)["']?\s*\)/);
      if(!m) return {ref:null,def:null};
      var el=document.getElementById(m[1]);
      var def=null;
      if(el&&el.tagName&&el.tagName.toLowerCase()==="marker"){
        // 206 刀 4：定义扩采——viewBox/overflow/orient（墨迹盒输入）＋内容
        // bbox（getBBox 直取，异常置 null 由 gate 侧按 children_d 估 hull）＋
        // 子元素 path d 列表（与 legacy 分支共用 _marker_ink_box 的估算通道）。
        var _mbb=null;
        try{var _b=el.getBBox();
            _mbb={x:Math.round(_b.x*100)/100,y:Math.round(_b.y*100)/100,
                  w:Math.round(_b.width*100)/100,h:Math.round(_b.height*100)/100};}
        catch(e){_mbb=null;}
        var _mkids=[],_mksw=[];
        // 210 刀1（209 簇B/E/F）：逐直接子元素采**真实几何与绘制全字段**——
        // tag／形状属性原文／computed strokeWidth、stroke、fill、linecap、
        // linejoin、miterlimit、dasharray、visibility、display、opacity、
        // transform、vector-effect、fill-opacity。def 的 11 键保持不变
        // （c1 白盒对键集有断言），全字段挂在 out.marker_defs[id].children。
        var _mkch=[];
        try{var _kc=el.children;
            for(var _ki=0;_ki<_kc.length;_ki++){
              var _kel=_kc[_ki];
              var _kd=_kel.getAttribute?_kel.getAttribute("d"):null;
              if(_kd)_mkids.push(String(_kd));
              // 连接段修复刀2（独立复核 Q3）：marker 内容笔宽——旧墨迹盒消费。
              try{var _sws=window.getComputedStyle(_kel).strokeWidth;
                  _mksw.push(String(_sws||"0"));}catch(e2){_mksw.push("0");}
              try{
                var _kt=(_kel.tagName||"").toLowerCase();
                var _kcs=window.getComputedStyle(_kel);
                var _kg={};
                var _kgn=["d","points","x","y","width","height","cx","cy",
                          "r","rx","ry","x1","y1","x2","y2"];
                for(var _kgi=0;_kgi<_kgn.length;_kgi++){
                  var _kv=_kel.getAttribute?_kel.getAttribute(_kgn[_kgi]):null;
                  if(_kv!==null)_kg[_kgn[_kgi]]=String(_kv);
                }
                _mkch.push({tag:_kt,geom:_kg,
                  sw:String(_kcs.strokeWidth||"0"),
                  stroke:String(_kcs.stroke||"none"),
                  fill:String(_kcs.fill||"none"),
                  cap:String(_kcs.strokeLinecap||"butt"),
                  join:String(_kcs.strokeLinejoin||"miter"),
                  miterlimit:String(_kcs.strokeMiterlimit||"4"),
                  dash:String(_kcs.strokeDasharray||"none"),
                  display:String(_kcs.display||"block"),
                  visibility:String(_kcs.visibility||"visible"),
                  opacity:String(_kcs.opacity||"1"),
                  transform:String(_kcs.transform||"none"),
                  vector_effect:String(_kcs.vectorEffect||"none"),
                  fill_opacity:String(_kcs.fillOpacity||"1")});
              }catch(e3){_mkch.push({tag:(_kel.tagName||"").toLowerCase(),
                                    geom:{}, sw:"0", stroke:"none",
                                    fill:"none", error:String(e3)});}
            }}
        catch(e){}
        _mkdefs[m[1]]={w:el.getAttribute("markerWidth"),
                       h:el.getAttribute("markerHeight"),
                       units:el.getAttribute("markerUnits"),
                       refx:el.getAttribute("refX"),
                       refy:el.getAttribute("refY"),
                       viewbox:el.getAttribute("viewBox"),
                       par:el.getAttribute("preserveAspectRatio"),
                       overflow:el.getAttribute("overflow"),
                       orient:el.getAttribute("orient"),
                       children:_mkch};
        def={markerWidth:el.getAttribute("markerWidth"),
             markerHeight:el.getAttribute("markerHeight"),
             markerUnits:el.getAttribute("markerUnits"),
             refX:el.getAttribute("refX"),
             refY:el.getAttribute("refY"),
             viewBox:el.getAttribute("viewBox"),
             overflow:el.getAttribute("overflow"),
             orient:el.getAttribute("orient"),
             content_bbox:_mbb,
             children_d:_mkids,
             children_sw:_mksw};
      }
      return {ref:m[1],def:def};
    }
  }
  function put(txt){
    var sel='pre[data-paperflow-probe="'+window.__paperflowProbeToken+'"]';
    var pre=document.querySelector(sel);
    if(!pre){pre=document.createElement("pre");pre.setAttribute("data-paperflow-probe",window.__paperflowProbeToken);document.body.appendChild(pre);}
    pre.textContent=txt;
  }
  function collect(){
    try{
      put("VT="+encodeURIComponent(visibleText())+"\nFOOT="+encodeURIComponent(JSON.stringify(footData()))
          +"\nGEOM="+encodeURIComponent(JSON.stringify(geomData()))
          +"\nGAP="+encodeURIComponent(JSON.stringify(gapData()))
          +"\nVIS="+encodeURIComponent(JSON.stringify(visData()))
          +"\nLINK="+encodeURIComponent(JSON.stringify(linkData())));
    }catch(e){
      put("ERR="+encodeURIComponent(String(e&&e.stack||e)));
    }
  }
  function go(){
    var done=false;
    function once(){if(done) return; done=true; collect();}
    requestAnimationFrame(function(){requestAnimationFrame(once);});
    // headless --dump-dom 实测不产出动画帧（RAF 不触发）；setTimeout 兜底保证探针落 DOM。
    setTimeout(once,50);
  }
  if(document.fonts && document.fonts.ready){document.fonts.ready.then(go,go);}else{go();}
})();
"""


def _inject_dom_snapshot(src, srcdir):
    """把快照脚本注入 HTML；使用随机 data 标记，不占用或改写用户 id。"""
    src = _inject_base(src, srcdir)
    marker = _probe_marker()
    # 200 C1：探针 script 带标记属性——linkData 统计 user_script_count 时跳过
    # 注入的探针本身（页面自带脚本数不被探针污染）。
    script = ('<script data-paperflow-probe-script="1">'
              'window.__paperflowProbeToken="%s";' % marker)
    script += _DOM_SNAPSHOT_JS + "</script>"
    m = re.search(r"</body\s*>", src, flags=re.I)
    if not m:
        m = re.search(r"</html\s*>", src, flags=re.I)
    if m:
        return src[:m.start()] + script + src[m.start():], marker
    return src + script, marker


def _parse_dom_payload(txt, marker):
    """C25：从 --dump-dom 结果里取本次随机标记的 <pre>；没有／坏了抛 E_DOM_SNAPSHOT。"""
    import html as html_lib
    pat = r'<pre data-paperflow-probe="%s">(.*?)</pre>' % re.escape(marker)
    m = re.search(pat, txt, re.S)
    if not m:
        raise RuntimeError("E_DOM_SNAPSHOT detail=no_payload：DOM dump 里没有本次探针"
                           "（fonts.ready 或脚本没跑）")
    body = html_lib.unescape(m.group(1))
    if body.startswith("ERR="):
        raise RuntimeError("E_DOM_SNAPSHOT detail=parse：快照脚本异常（%s）"
                           % urllib.parse.unquote(body[4:])[:300])
    vm = re.search(r"VT=([^\r\n<]*)", body)
    if not vm:
        raise RuntimeError("E_DOM_SNAPSHOT detail=no_payload：本次探针里没有 VT")
    text = urllib.parse.unquote(vm.group(1))
    fm = re.search(r"FOOT=([^\r\n<]*)", body)
    foot = None
    if fm:
        try:
            foot = json.loads(urllib.parse.unquote(fm.group(1)))
        except (ValueError, TypeError) as e:
            raise RuntimeError("E_DOM_SNAPSHOT detail=parse：FOOT JSON 解析失败（%s）" % e)
    if not isinstance(foot, dict):
        foot = None
    # 154 单 B：GEOM 段与 VT/FOOT 同次采样；缺失返回 None（不使旧页面失败），
    # 有段但解析失败按 E_DOM_SNAPSHOT detail=parse 抛错，不许静默。
    gm = re.search(r"GEOM=([^\r\n<]*)", body)
    geom = None
    if gm:
        try:
            geom = json.loads(urllib.parse.unquote(gm.group(1)))
        except (ValueError, TypeError) as e:
            raise RuntimeError("E_DOM_SNAPSHOT detail=parse：GEOM JSON 解析失败（%s）" % e)
    if not isinstance(geom, dict):
        geom = None
    # 168 单（S03）：GAP 段与 VT/FOOT/GEOM 同次采样；范式同 GEOM——缺失返回
    # None（旧探针 dump 不失败），有段但 JSON 坏按 E_DOM_SNAPSHOT detail=parse 抛错。
    pm = re.search(r"GAP=([^\r\n<]*)", body)
    gap = None
    if pm:
        try:
            gap = json.loads(urllib.parse.unquote(pm.group(1)))
        except (ValueError, TypeError) as e:
            raise RuntimeError("E_DOM_SNAPSHOT detail=parse：GAP JSON 解析失败（%s）" % e)
    if not isinstance(gap, dict):
        gap = None
    # 199 C0 补丁③：VIS 段（连接声明可见性）范式同 GEOM/GAP——缺失返回 None
    # （旧探针 dump 不失败、旧件不新增红），有段但 JSON 坏按 E_DOM_SNAPSHOT
    # detail=parse 抛错，不许静默。
    xm = re.search(r"VIS=([^\r\n<]*)", body)
    vis = None
    if xm:
        try:
            vis = json.loads(urllib.parse.unquote(xm.group(1)))
        except (ValueError, TypeError) as e:
            raise RuntimeError("E_DOM_SNAPSHOT detail=parse：VIS JSON 解析失败（%s）" % e)
    if not isinstance(vis, dict):
        vis = None
    # 200 C1：LINK 段（浏览器真实连接数据）范式同 GEOM/GAP/VIS——缺失返回
    # None（旧探针 dump 不失败、旧件不新增红），有段但 JSON 坏按
    # E_DOM_SNAPSHOT detail=parse 抛错，不许静默。
    lm = re.search(r"LINK=([^\r\n<]*)", body)
    link = None
    if lm:
        try:
            link = json.loads(urllib.parse.unquote(lm.group(1)))
        except (ValueError, TypeError) as e:
            raise RuntimeError("E_DOM_SNAPSHOT detail=parse：LINK JSON 解析失败（%s）" % e)
    if isinstance(link, dict):
        # 200 C1 §3.4：probe_js_sha 由 Python 侧对实际注入的探针脚本文本现算
        #（JS 内置 null、不自算——防页内脚本伪造探针指纹）。随快照带出供亲验
        # 对拍「报告里的探针」与「包内探针」是否同版。
        link["probe_js_sha"] = hashlib.sha256(
            _DOM_SNAPSHOT_JS.encode("utf-8")).hexdigest()
    return text, foot, geom, gap, vis, link, body


def _visible_dom_snapshot(html_path, edge=None, workdir=None, width=2400,
                          canvas_delta=0):
    """C25：浏览器可见 DOM 快照——最终判据只认它，源码正则只作预检。

    - 复制 HTML 到唯一 Temp（tempfile.mkdtemp，不写交付目录）；<base> 指回原目录，
      保留本地相对资源引用；
    - 注入脚本等 document.fonts.ready＋2 次 requestAnimationFrame，再用 TreeWalker
      收集可见文本（父链 display／visibility／opacity＋Range.getClientRects 非空）；
    - 同一份快照连跑两次，VT 的 SHA256 不同 → E_DOM_UNSTABLE，不猜；
      154 单 B：GEOM 几何与 VT/FOOT 同次采样、同受两次稳定性约束，g1≠g2 复用
      E_DOM_UNSTABLE（detail=geom），不新造码；
      168 单（S03）：GAP 段同受两次稳定性约束，p1≠p2 复用 E_DOM_UNSTABLE
      （detail=gap），不新造码；
    - 失败一律 E_DOM_SNAPSHOT detail=edge_rc|timeout|no_payload|parse，绝不回退源码正则。
    - canvas_delta>0（168 单 S03 来源复测）：注入前把 body 规则的 height:Npx 替换成
      height:(N+delta)px——用 _BODY_RULE_RE 定位 body 规则、_BODY_HEIGHT_SUB_RE 只改
      高度，不改成 auto、不删 overflow，其余流程不变；找不到带 height 的 body 规则
      按 E_DOM_SNAPSHOT fail closed，不硬猜。
      铁律：gaps 只从本快照（固定画布高）取，禁止在 _probe_html 的 height:auto
      改写件上量——那里 flex 余量被压没、auto 段距退化成 0，会假绿（166 §三.1）。
    返回 {text, sha256, chars, edge_version, foot, raw, foot_stable, geom, geom_stable,
    gap, gap_stable, vis, link}；154 单 B 起 geom 为 GEOM dict；168 单起 gap 为 GAP dict
    （blocks＋gaps；无 GAP 段时为 None）；gate 只读 gap，geom 只供 link 命令使用；
    199 C0 起 vis 为 VIS dict（g.swim-link 逐条可见性读数；无 VIS 段时 None，
    gate 整体跳过可见性判——旧探针 dump 不新增红）；200 C1 起 link 为 LINK dict
    （浏览器真实连接数据：caps/native/user_script_count/links 逐条 points 等；
    无 LINK 段时 None；probe_js_sha 由 Python 现算填入；两跑不一致即
    E_DOM_UNSTABLE detail=link；gate 只作 link_source 带出、不判红）。"""
    try:
        src = io.open(html_path, encoding="utf-8").read()
    except OSError as e:
        raise RuntimeError("E_DOM_SNAPSHOT detail=parse：HTML 读取失败（%s）" % e)
    if canvas_delta > 0:
        m = _BODY_RULE_RE.search(src)
        if not m:
            raise RuntimeError(
                "E_DOM_SNAPSHOT detail=parse：canvas_delta 复测找不到带 height 的 body{}"
                "（母版 body 规则需写死 height:Npx 才能做 +Npx 复测）")
        body_rule = m.group(0)
        try:
            base_h = int(m.group(1))
        except (TypeError, ValueError):
            raise RuntimeError("E_DOM_SNAPSHOT detail=parse：body height 不是整数 px，"
                               "canvas_delta 复测无法进行")
        new_rule = _BODY_HEIGHT_SUB_RE.sub(
            "height:%dpx" % (base_h + canvas_delta), body_rule)
        src = src.replace(body_rule, new_rule)
    home = None
    try:
        # D7／A-5：中间件统一落工作目录（--workdir ＞ PAPERFLOW_WORKDIR ＞ 临时目录）
        home = tempfile.mkdtemp(prefix="paperflow-dom-", dir=_resolve_workdir(workdir))
        path = os.path.join(home, "snapshot.html")
        snapshot_src, marker = _inject_dom_snapshot(
            src, os.path.dirname(os.path.abspath(html_path)))
        io.open(path, "w", encoding="utf-8", newline="").write(snapshot_src)
        profile = os.path.join(home, "profile")
        runs = []
        for _ in range(2):
            try:
                rc, out, err = _run_edge(
                    _edge_common_args(width=width) + [
                        "--user-data-dir=" + profile, "--dump-dom", _file_url(path)],
                    edge=edge, timeout=90)
            except (Exception, SystemExit) as e:
                # 066 P1-01：_edge()/_ps_exe() 找不到宿主时抛 SystemExit，
                # 不接就会穿透 gate 的 except Exception、连报告都不落。统一转成
                # E_DOM_SNAPSHOT，让 gate 走 fail closed（required skip 记 fail）。
                raise RuntimeError("E_DOM_SNAPSHOT detail=edge_rc：Edge 启动失败（%s）" % e)
            derr = err.decode("utf-8", "replace")
            if rc == -1 and "TIMEOUT" in derr:
                raise RuntimeError("E_DOM_SNAPSHOT detail=timeout：DOM 快照超时（%s）"
                                   % derr[:160])
            if rc != 0:
                raise RuntimeError("E_DOM_SNAPSHOT detail=edge_rc：Edge rc=%d（%s）"
                                   % (rc, derr[-160:]))
            runs.append(_parse_dom_payload(out.decode("utf-8", "replace"), marker))
        (t1, f1, g1, p1, x1, l1, _raw1), (t2, f2, g2, p2, x2, l2, raw2) = runs
        h1 = hashlib.sha256(t1.encode("utf-8")).hexdigest()
        h2 = hashlib.sha256(t2.encode("utf-8")).hexdigest()
        if h1 != h2:
            raise RuntimeError(
                "E_DOM_UNSTABLE：同一份 HTML 两次采样的可见文本不同（%s vs %s）"
                "——本工具只支持静态页面。若页面含动画／setInterval／requestAnimationFrame／"
                "会随时间变化的文字，请先移除或冻结（如 animation-play-state:paused）后重跑 gate"
                % (h1[:16], h2[:16]))
        # 154 单 B：GEOM 与 VT/FOOT 同受两次稳定性约束；不一致复用 E_DOM_UNSTABLE（不新造码）。
        if g1 != g2:
            raise RuntimeError(
                "E_DOM_UNSTABLE detail=geom：同一份 HTML 两次采样的 GEOM 几何不同"
                "（nodes=%d vs %d）——布局在两次采样间发生了变化，本工具只支持静态页面"
                % (len((g1 or {}).get("nodes") or []), len((g2 or {}).get("nodes") or [])))
        # 168 单（S03）：GAP 与 VT/FOOT/GEOM 同受两次稳定性约束；不一致复用
        # E_DOM_UNSTABLE（detail=gap），不新造码。
        if p1 != p2:
            raise RuntimeError(
                "E_DOM_UNSTABLE detail=gap：同一份 HTML 两次采样的 GAP 单段空白不同"
                "（blocks=%s vs %s）——布局在两次采样间发生了变化，本工具只支持静态页面"
                % (len((p1 or {}).get("blocks") or []),
                   len((p2 or {}).get("blocks") or [])))
        # 199 C0 补丁③：VIS 与 VT/FOOT/GEOM/GAP 同受两次稳定性约束；不一致复用
        # E_DOM_UNSTABLE（detail=vis），不新造码。
        if x1 != x2:
            raise RuntimeError(
                "E_DOM_UNSTABLE detail=vis：同一份 HTML 两次采样的连接声明可见性不同"
                "（links=%s vs %s）——可见性在两次采样间发生了变化，本工具只支持静态页面"
                % (len((x1 or {}).get("links") or []),
                   len((x2 or {}).get("links") or [])))
        # 200 C1（P9）：LINK 与 VT/FOOT/GEOM/GAP/VIS 同受两次稳定性约束；
        # 不一致复用 E_DOM_UNSTABLE（detail=link），不新造码——这是本刀唯一
        # 允许的"红"（动态页本就该红，不是新判据）。
        if l1 != l2:
            raise RuntimeError(
                "E_DOM_UNSTABLE detail=link：同一份 HTML 两次采样的 LINK 连接数据不同"
                "（links=%s vs %s）——连接几何/可见性/原型在两次采样间发生了变化，"
                "本工具只支持静态页面"
                % (len((l1 or {}).get("links") or []),
                   len((l2 or {}).get("links") or [])))
        text = re.sub(r"\s+", " ", t2)
        # 204 刀 4（P0-Ⅳ）：禁脚本对照（仅 user_script_count>0 时第三跑）。
        # 开关实测：Edge 158 `--blink-settings=scriptEnabled=false` 生效但把
        # **注入的探针脚本一并禁掉**（探针本身是 script，dump-dom 零输出），
        # 不可用；等价方案＝**剥页内脚本副本**——复制件先删全部页内
        # <script> 块（此时探针尚未注入），再注入探针跑快照：页内脚本零执行，
        # LINK 为无脚本真相。返回 link_noscript（对照不可用时 None，gate 跳过
        # 比对不误伤）；只比 LINK 结构与逐条 corners/d（工单 §五：不做全页
        # 像素 diff，防合法交互脚本误伤），比对在 gate 侧做。
        link_noscript = None
        try:
            # 208 刀1 腿C：门槛纳事件属性通道（uc>0 or on*>0）——只数 <script>
            # 时 onload 攻击件（uc=0、ev=1）整段跳过对照（A1 假绿通道）。
            if isinstance(l2, dict) and (
                    (l2.get("user_script_count") or 0) > 0
                    or (l2.get("event_attr_count") or 0) > 0):
                ns_src = re.sub(r"<script\b[^>]*>.*?</script\s*>", "", src,
                                flags=re.S | re.I)
                # 208 刀1 腿C：剥 <script> 之外还要剥 on* 属性——否则 onload 里
                # 的脚本在对照副本里照样执行，对照仍一致＝白剥（三处同改才闭环）。
                ns_src = _strip_on_attrs(ns_src)
                ns_path = os.path.join(home, "snapshot_noscript.html")
                ns_snap, ns_marker = _inject_dom_snapshot(
                    ns_src, os.path.dirname(os.path.abspath(html_path)))
                io.open(ns_path, "w", encoding="utf-8", newline="").write(ns_snap)
                rc, out, err = _run_edge(
                    _edge_common_args(width=width) + [
                        "--user-data-dir=" + profile, "--dump-dom", _file_url(ns_path)],
                    edge=edge, timeout=90)
                if rc == 0:
                    _t7, _f7, _g7, _p7, _x7, l7, _raw7 = _parse_dom_payload(
                        out.decode("utf-8", "replace"), ns_marker)
                    link_noscript = l7
        except (Exception, SystemExit):
            link_noscript = None   # 对照自身失败＝不可用，不拦主流程
        return {"text": text, "sha256": h2,
                "chars": len(_content_chars(text)),
                "edge_version": _edge_version(edge),
                "foot": f2 or {}, "raw": raw2, "foot_stable": f1 == f2,
                "geom": g2, "geom_stable": (g1 == g2),
                "gap": p2, "gap_stable": (p1 == p2),
                "vis": x2, "link": l2, "link_stable": (l1 == l2),
                "link_noscript": link_noscript}
    finally:
        if home:
            shutil.rmtree(home, ignore_errors=True)


def _gap_sources(html_path, first, edge=None, workdir=None, width=2400):
    """168 单（S03）：单段空白来源判定——画布 +200px 复测看 Δgap（166 §二.4）。

    - 一次快照 first 由调用方传入（probe_main 已采）；二次快照用
      canvas_delta=_GAP_DELTA 重采（probe 命令允许这次二次 Edge 采样；gate 不做
      二次采样、不新增 Edge 启动）。
    - 判定（166 §二.4）：Δgap 贴近 _GAP_DELTA（容差 1px）→ "flex_auto"；贴近 0
      （容差 1px）→ "explicit"；其余 → "unknown"（不硬猜）。段数不等时按 between
      键逐段对齐，查不到的段落 unknown（29 A-②）。
    - 已删除的旧路（166 §二.4 实测两条都堵死）：不许用 getComputedStyle().marginTop
      判来源——auto 返回用值，与写死值不可区分；不许用 leftover 法——cur.marginTop
      已含吃余量，减完恒为 0。
    - 返回与 first 的 gaps 一一对应的来源列表；外层 source_probe:"delta" 由调用方
      放 result。来源不参与判红、只服务 probe 话术：auto 段 >100 时 slack 必已超
      E_SLACK，不可能是唯一触发者（166 §三.2 恒等式）。"""
    gap1 = ((first or {}).get("gap") or {}).get("gaps") or []
    if not gap1:
        return {"sources": [], "details": [], "summary": {
            "total": 0, "explicit": 0, "flex_auto": 0, "unknown": 0,
            "count_mismatch": False, "shared_auto_split": 0}}
    second = _visible_dom_snapshot(html_path, edge=edge, workdir=workdir,
                                   width=width, canvas_delta=_GAP_DELTA)
    gap2 = ((second or {}).get("gap") or {}).get("gaps") or []
    # 4A O-3：返回结构化结果——sources 与旧返回逐位等价（长度／顺序／取值不变），
    # details 逐段给 why 分因，summary 汇总；probe 的 gap_sources 仍取 sources 原数组。
    details = []
    mismatch = len(gap2) != len(gap1)

    def _why(d):
        if abs(d) <= 1.0:
            return "delta_0"
        if abs(d - _GAP_DELTA) <= 1.0:
            return "delta_200"
        return "delta_not_0_or_200"

    if mismatch:
        # #29 P1-A②：段数不等＝某 body 子块在两次采样间高度归零／复现（如 1px
        # 分隔线被 margin-top:auto 挤成 0）。不再一票全 unknown：按 between 键
        # （body 子序号对，零高块只跳过不重编号，同快照一对一）逐段对齐，
        # 二次采样里查不到的段落 unknown（漏判不错配）。out 长度恒等 len(gap1)。
        idx2 = {}
        for b in gap2:
            k = (b or {}).get("between")
            if k is not None and k not in idx2:
                idx2[k] = b
        for a in gap1:
            b = idx2.get((a or {}).get("between"))
            if b is None:
                details.append({"between": (a or {}).get("between"), "source": "unknown",
                                "delta": None, "why": "key_missing_in_second"})
                continue
            d = float((b or {}).get("gap") or 0.0) - float((a or {}).get("gap") or 0.0)
            src_ = "flex_auto" if abs(d - _GAP_DELTA) <= 1.0 else (
                "explicit" if abs(d) <= 1.0 else "unknown")
            details.append({"between": (a or {}).get("between"), "source": src_,
                            "delta": d, "why": _why(d)})
    else:
        for a, b in zip(gap1, gap2):
            if (a or {}).get("between") != (b or {}).get("between"):
                details.append({"between": (a or {}).get("between"), "source": "unknown",
                                "delta": None, "why": "key_missing_in_second"})
                continue
            d = float((b or {}).get("gap") or 0.0) - float((a or {}).get("gap") or 0.0)
            src_ = "flex_auto" if abs(d - _GAP_DELTA) <= 1.0 else (
                "explicit" if abs(d) <= 1.0 else "unknown")
            details.append({"between": (a or {}).get("between"), "source": src_,
                            "delta": d, "why": _why(d)})
    # 平分标记：≥2 个 unknown 且各段正 delta 之和≈200（容差 1px）＝多个 auto 段平分 +200。
    _unk = [x for x in details if x["source"] == "unknown" and x["delta"] is not None]
    _pos_sum = sum(x["delta"] for x in _unk if x["delta"] > 0)
    if len(_unk) >= 2 and abs(_pos_sum - _GAP_DELTA) <= 1.0:
        for x in _unk:
            if x["delta"] > 0:
                x["why"] = "delta_200_shared"
    sources = [x["source"] for x in details]
    summary = {"total": len(sources),
               "explicit": sources.count("explicit"),
               "flex_auto": sources.count("flex_auto"),
               "unknown": sources.count("unknown"),
               "count_mismatch": mismatch,
               "shared_auto_split": sum(1 for x in details if x["why"] == "delta_200_shared")}
    return {"sources": sources, "details": details, "summary": summary}


# ══ 154 单 B（S02）：泳道连接 link 命令——GEOM 消费端 ═══════════════════════
# 契约：components.md §8.1（153 入库）为构件权威；151 v2 §4.4／§4.5 为行为权威。
# 本段只做：解析声明 → 确定性串行布线 → 避卡 → --apply 原子写回。
# gate 七码在单 C（155）接；本段不读 gate、不改 gate 判据，E_LINK_NO_ROUTE 仅由
# link 命令产出。

_LINK_MARKER_ID = "linkMarker"     # §8.1（3）约定的 marker id，写回 path 引用它
_LINK_KINDS = ("handoff", "back", "parallel")
_LINK_OFFSETS = (0, 4, -4, 8, -8, 12, -12)   # 2C：固定步长 4px、单侧 ≤12px
_LINK_GAP = 4.0          # 两条已落线小于此间距视为贴线（同槽冲突）
_LINK_EDGE_MARGIN = 8.0  # K6：走线距 .lanes 边界 ≥8px，越界候选直接当无槽
_LINK_BAND_PAD = 2.0     # 水平段与卡片 rect 的安全间隙
_LINK_CROWD_OFFSET = 8       # #23：|x/y 偏移|≥8px（第四档起）视为同槽偏挤
_LINK_CROWD_CLEARANCE = 6.0  # #23：水平段距上下卡净距 <6px 视为贴卡
_LINK_ENDPOINT_TOL = 0.5   # Y-1：端点漂移容差；坐标落盘 1 位小数（_link_num），表示误差 ≤0.05，0.5 留 10 倍余量
# 206 刀 2：Object.prototype 自有键白名单（Edge 158/Chromium 集合；落码后已用
# B0 探针快照现场核对一致，见 08_实跑日志）。白名单外新增键＝原型被页内脚本
# 扩展（toJSON 伪造通道的同族手法），E_DOM_TAMPER detail=proto_key。
_LINK_OP_KEYS = {"constructor", "__defineGetter__", "__defineSetter__",
                 "hasOwnProperty", "__lookupGetter__", "__lookupSetter__",
                 "__proto__", "isPrototypeOf", "propertyIsEnumerable",
                 "toLocaleString", "toString", "valueOf"}
# ══ 199 C0 补丁②：连接线笔宽上限（属性口径）══════════════════════════════
# 正件 computed 笔宽 3（CSS）、parser_b 用例属性笔宽 3，均 ≤4——连接线是细线
# （components.md §8.1「跨道交接用一条细线」）；属性笔宽 >4 判 stroke_too_wide，
# ≤4 的半宽进几何带宽（198 §三.1：中心线不碰卡、笔宽照样涂满卡的物证缝）。
_LINK_STROKE_MAX = 4.0

# ══ 196（方案 B）：连接判据白名单（常量集中定义，判据＝「声明子树内恰好一个
# 干净 path」）════════════════════════════════════════════════════════════
# path 允许属性＝d 必填非空＋表现属性白名单；出现 transform／style／class／其它
# 任何属性 → unsupported_attr（N2 style d、N3 transform 在此收口）。
# g.swim-link 允许属性＝正件 _link_rebuild_element 写出的那一种形状（class＋
# data-from/to/kind＋data-link-sig），完全覆盖正件、不误伤。
_LINK_PATH_ATTRS = frozenset((
    "d", "fill", "stroke", "stroke-width", "stroke-dasharray",
    "stroke-linecap", "stroke-linejoin", "marker-start", "marker-end",
    "opacity"))
_LINK_G_ATTRS = frozenset((
    "class", "data-from", "data-to", "data-kind", "data-link-sig"))

# ══ 168 单（S03）：单段空白判据（body 层）══════════════════════════════════
# 阈值理由（166 K5／§五）：17 件现语料 body 顶层显式段距最大 64px，64～100 之间
# 无任何样本——取 100 是「实测最大 64 ＋ 56% 余量」，不是与 slack-max 同口径
# （slack-max 的 100 是总量余量分档边界，两者数值巧合、语义无关）。
_MAX_GAP = 100      # 单段空白判据阈值（body 层）
_GAP_DELTA = 200    # 画布复测增量：body 固定高 +200 看 Δgap 判来源
_GAP_TOL = 0.5      # 比较容差：判红用 gap > _MAX_GAP + _GAP_TOL，报告 round(…,1)


def _link_sig(data_from, data_to, data_kind):
    """K5（151 §2B）：声明指纹，算法固定——sha256("from|to|kind") 前 8 位。"""
    return hashlib.sha256(("%s|%s|%s" % (data_from, data_to, data_kind))
                          .encode("utf-8")).hexdigest()[:8]


def _link_num(v):
    """路径坐标格式：整值不带小数、非整值固定 1 位。幂等要求：输出只由数值决定。"""
    f = float(v)
    if f == int(f):
        return str(int(f))
    return "%.1f" % f


def _link_endpoint_drift(_p_d, a, b, ox, oy, tol=_LINK_ENDPOINT_TOL):
    """Y-1：存量 path 首末点（局部坐标→视口）对当前节点 rect 边缘锚点。
    只判「端点仍落在锚点所在边线上、沿边偏离锚点超 tol」的滑移（版面变了未重跑
    link 的典型形态）；端点落在别的边（手写合法走线，端点绑定只要求落卡带内）
    或离锚点边超 tol（位移归 endpoint_off_card）不判；d 不可解析／零长返回 None
    （畸形 d 由 d_parse/multi_path 等既有检查负责，本函数不重复报）。"""
    pts = [(float(x), float(y)) for _c, x, y in re.findall(
        r'([ML])\s*(-?\d*\.?\d+)\s+(-?\d*\.?\d+)', _p_d)]
    if len(pts) < 2 or len(set(pts)) < 2:
        return None
    sx0, sy0 = pts[0]
    ex0, ey0 = pts[-1]
    sx, sy, ex, ey = sx0 + ox, sy0 + oy, ex0 + ox, ey0 + oy
    ay = (a["top"] + a["bottom"]) / 2.0
    by = (b["top"] + b["bottom"]) / 2.0
    bx = (b["left"] + b["right"]) / 2.0
    # 起点：按存量点落在卡的哪一侧选边，y 锚定当前卡中线
    start_exp = (a["right"] if sx >= (a["left"] + a["right"]) / 2.0
                 else a["left"], ay)
    # 终点：水平入卡（cross_col≤1）锚定边＋by；竖直入卡（cross_col≥2）锚定 bx＋顶/底
    if abs(ey - by) <= abs(ex - bx):
        end_vert = True
        end_exp = (b["left"] if ex <= bx else b["right"], by)
    else:
        end_vert = False
        end_exp = (bx, b["top"] if ey <= by else b["bottom"])
    _corner = _LINK_BAND_PAD + _LINK_STROKE_MAX / 2.0   # 贴角（手写走线）豁免带宽
    out = {}
    for tag, stored, expected, vert, card in (
            ("start", (sx, sy), start_exp, True, a),
            ("end", (ex, ey), end_exp, end_vert, b)):
        if vert:
            if abs(stored[0] - expected[0]) > tol:
                continue
            if (abs(stored[1] - card["top"]) <= _corner
                    or abs(stored[1] - card["bottom"]) <= _corner):
                continue
        else:
            if abs(stored[1] - expected[1]) > tol:
                continue
            if (abs(stored[0] - card["left"]) <= _corner
                    or abs(stored[0] - card["right"]) <= _corner):
                continue
        delta = (round(stored[0] - expected[0], 2),
                 round(stored[1] - expected[1], 2))
        if abs(delta[0]) > tol or abs(delta[1]) > tol:
            out[tag] = {"stored": [round(stored[0], 1), round(stored[1], 1)],
                        "expected": [round(expected[0], 1), round(expected[1], 1)],
                        "delta": list(delta)}
    return out or None


def _c2_strip_d_shell(s):
    """201 C2（T4）：剥 computed_d 的 path("…") 壳——Edge serialize 形态
    （CSS d 属性返回 'path("M 10 10 …")'）。非 str 返回 None；剥后空串返回
    None（调用侧按解析不出处理）。"""
    if not isinstance(s, str):
        return None
    t = s.strip()
    if t.startswith('path("') and t.endswith('")'):
        t = t[6:-2]
    return t or None


def _normalize_d(s):
    """201 C2（T4/T7 共用）：d 串规范化——两串同口径后再比（d_repaired 判定）。

    口径（工单 §四 T4）：指令字母大写；逗号统一为空格；连续空格折叠；trim；
    数字去多余尾零（190.70→190.7、10.00→10）。
    补两条（Edge 158 实测必需，工单口径未覆盖——serialize 后 computed_d 在
    指令字母与数字之间必然有空格，如 'M 10 10'，而源码 attr_d 常写作
    'M10 10'；不补这两条正件必误判 d_repaired）：①指令字母与相邻数字之间
    归一为恰好一个空格；②数字与后续指令字母之间同补。解析不出任何内容返回
    None（调用侧按无法比较处理）。"""
    if not isinstance(s, str):
        return None
    t = s.strip().upper().replace(",", " ")
    # ①字母后接数字（可负号）：M10 → M 10（已有空格的归一为单个）
    t = re.sub(r"([A-Z])\s*(?=-?(?:\d+\.?\d*|\.\d+))", r"\1 ", t)
    # ②数字后接字母：10L → 10 L
    t = re.sub(r"(-?(?:\d+\.?\d*|\.\d+))\s*(?=[A-Z])", r"\1 ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return None

    def _nz(m):
        v = m.group(0)
        if "." in v:
            v = v.rstrip("0").rstrip(".")
            if v in ("", "-"):
                v = "0"
        return v
    t = re.sub(r"-?(?:\d+\.?\d*|\.\d+)", _nz, t)
    return t


def _c3_parse_px(s):
    """202 C3（T3）：computed 笔宽解析——把 "3px" 这类 computed 值剥单位转 float。

    处理 null／空串／无单位数字／带 px 后缀（大小写不敏感、容前后空白）；
    无法解析返回 None（调用侧 fail closed，不进算术）。"""
    if not isinstance(s, str):
        return None
    t = s.strip().lower()
    if t.endswith("px"):
        t = t[:-2].strip()
    if not t:
        return None
    try:
        return float(t)
    except ValueError:
        return None


_MK_SEG_EPS = 0.25   # 210 刀2：端点圆域扣除后判定"仍有命中"的最小物理长度（px）


def _seg_rect_interval(x0, y0, x1, y1, nl, nr_, nt, nb):
    """210 刀2：Liang–Barsky 参数区间版——返回线段落在矩形内的参数区间
    (t0, t1)，不与矩形相交返回 None；几何口径与 `_seg_rect_hit` 同源。"""
    dx = x1 - x0
    dy = y1 - y0
    tmin = 0.0
    tmax = 1.0
    for p, q in ((-dx, x0 - nl), (dx, nr_ - x0),
                 (-dy, y0 - nt), (dy, nb - y0)):
        if p == 0:
            if q < 0:
                return None
            continue
        t = q / p
        if p < 0:
            if t > tmax:
                return None
            if t > tmin:
                tmin = t
        else:
            if t < tmin:
                return None
            if t < tmax:
                tmax = t
    if tmin > tmax:
        return None
    return (tmin, tmax)


def _seg_hits_rect_outside_circle(x0, y0, x1, y1, nl, nr_, nt, nb, cx, cy, r):
    """210 刀2（209 簇C）：线段与外扩矩形的真相交，但把**端点圆域**
    （圆心 (cx,cy)、半径 r）内的部分作为局部豁免扣除——扣完仍有 ≥_MK_SEG_EPS
    px 的命中才算压卡。直线与圆的交点用二次方程精确求，不做采样近似（防
    「只判首尾 2 点」的假修）。r<=0 或圆心为 None 时退化为普通真相交。"""
    iv = _seg_rect_interval(x0, y0, x1, y1, nl, nr_, nt, nb)
    if iv is None:
        return False
    if r is None or r <= 0:
        return True
    t0, t1 = iv
    dx = x1 - x0
    dy = y1 - y0
    _len = math.hypot(dx, dy)
    if _len <= 1e-9:
        return (math.hypot(x0 - cx, y0 - cy) > r)
    fx = x0 - cx
    fy = y0 - cy
    a = dx * dx + dy * dy
    b = 2.0 * (fx * dx + fy * dy)
    c = fx * fx + fy * fy - r * r
    disc = b * b - 4 * a * c
    if disc <= 0:
        tm = 0.5 * (t0 + t1)
        px = x0 + dx * tm - cx
        py = y0 + dy * tm - cy
        return (px * px + py * py) > r * r
    sq = math.sqrt(disc)
    _r0 = (-b - sq) / (2.0 * a)
    _r1 = (-b + sq) / (2.0 * a)
    _left = min(t1, _r0)
    if _left - t0 > 0:
        if (_left - t0) * _len >= _MK_SEG_EPS:
            return True
    _right = max(t0, _r1)
    if t1 - _right > 0:
        if (t1 - _right) * _len >= _MK_SEG_EPS:
            return True
    return False


def _seg_rect_hit(x0, y0, x1, y1, nl, nr_, nt, nb):
    """204 刀 1（P0-Ⅰ）：通用「线段—外扩矩形」真相交（Liang–Barsky 参数裁剪）。

    旧实现把非水平段一律当竖线、只校验起点 x 在带内——斜线 x/y 同变即漏
    （203 P0-Ⅰ：同线段交换起止即绿转红、红还落在不相干卡上）。本函数对
    任意线段求与矩形的真相交：参数化 t∈[0,1]，对矩形四条 slab（left/right/
    top/bottom，已外扩后的 nl/nr_/nt/nb）求进入/离开区间重叠。dom 与 legacy
    两处相交统一调用本函数，消除两套漂移实现。"""
    dx = x1 - x0
    dy = y1 - y0
    tmin = 0.0
    tmax = 1.0
    for p, q in ((-dx, x0 - nl), (dx, nr_ - x0),
                 (-dy, y0 - nt), (dy, nb - y0)):
        if p == 0:
            # 线段与该组边界平行：整段在边界外（q<0）则必不相交
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            # 进入型 slab：抬高 tmin（p<0 时 q/p 是进入点参数＝下界）
            if t > tmax:
                return False
            if t > tmin:
                tmin = t
        else:
            # 离开型 slab：收窄 tmax（p>0 时 q/p 是离开点参数＝上界）
            if t < tmin:
                return False
            if t < tmax:
                tmax = t
    return tmin <= tmax


def _png_width(png_path):
    """206 刀 1：读渲染 PNG 的 IHDR 宽（字节 16-20 大端）——gate 侧采样步长
    对账的图宽权威（render 按 --canvas 出图，PNG 宽＝画布宽＝探针侧根 svg
    width，三处同源）。非 PNG/头不全返回 None（对账自动跳过，不误伤）。"""
    with io.open(png_path, "rb") as _pf:
        _head = _pf.read(24)
    if len(_head) < 24 or _head[:8] != b"\x89PNG\r\n\x1a\n" or _head[12:16] != b"IHDR":
        return None
    return int.from_bytes(_head[16:20], "big")


def _link_scan_unsupported_cmd(dstr):
    """206 刀 1：路径命令白名单扫描——d 串先剥数字（含小数、负号、科学计数
    法、弧标记位），剩余字母出现 [MLHVCSQTAZ] 以外的任何字母（相对小写命令、
    未知命令、乱码）即返回该字母（fail closed 判 E_LINK_CMD_UNSUPPORTED，
    不进几何）；返回 None＝全部在白名单内（大写命令全集）。"""
    if not dstr:
        return None
    _bare = re.sub(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", " ", dstr)
    for _ch in _bare:
        if _ch.isalpha() and _ch not in "MLHVCSQTAZ":
            return _ch
    return None


def _marker_num(raw, default):
    """206 刀 4：marker 尺寸解析——缺失走 SVG 规范默认（markerWidth/Height
    默认 3）；"40px" 剥单位再转；非数字/≤0/NaN 返回 None（消费侧 fail closed
    判 unresolved）。修复 P1 误伤：float(None) 不再抛异常、px 后缀不再误判。"""
    if raw is None:
        return default
    s = str(raw).strip()
    if s.lower().endswith("px"):
        s = s[:-2].strip()
    if not s:
        return None
    try:
        f = float(s)
    except (TypeError, ValueError):
        return None
    if f <= 0 or f != f:
        return None
    return f


def _marker_ref_num(raw):
    """206 刀 4：refX/refY 解析——缺失走 SVG 默认 0；可负（203 V5／205 B6 的
    refY=-40/-44 是合法语法，几何偏移在墨迹盒里算）；"px" 剥单位；非数字/
    NaN 返回 None（消费侧 fail closed）。"""
    if raw is None:
        return 0.0
    s = str(raw).strip()
    if s.lower().endswith("px"):
        s = s[:-2].strip()
    if not s:
        return None
    try:
        f = float(s)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    return f


def _d_ink_hull(dstr):
    """206 刀 4：从 path d 估内容外接盒（legacy 侧无浏览器 getBBox，按子元素
    d 保守包住墨迹；M/L/C/S/Q/T 参数全是坐标偶对全入盒——C/S 控制点在内＝
    保守包住贝塞尔墨迹；H 只入 x、V 只入 y、A 只入终点坐标——rx/ry/旋转/
    标记位不是墨迹坐标）。仅认大写命令；小写/未知命令已被命令白名单先拦
    （E_LINK_CMD_UNSUPPORTED），到不了这里。返回 (x0, y0, w, h) 或 None。"""
    if not dstr:
        return None
    toks = re.findall(r"[A-Za-z]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", dstr)
    xs, ys = [], []
    cmd, args = None, []

    def _flush():
        if cmd is None or not args:
            return
        if cmd == "H":
            xs.extend(args)
        elif cmd == "V":
            ys.extend(args)
        elif cmd == "A":
            for _i in range(0, len(args) - 6, 7):
                xs.append(args[_i + 5])
                ys.append(args[_i + 6])
        elif cmd == "Z":
            pass
        else:
            for _i in range(0, len(args) - 1, 2):
                xs.append(args[_i])
                ys.append(args[_i + 1])

    for _tk in toks:
        if len(_tk) == 1 and _tk.isalpha():
            _flush()
            cmd, args = _tk.upper(), []
        else:
            try:
                args.append(float(_tk))
            except ValueError:
                pass
    _flush()
    if not xs or not ys:
        return None
    return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


# ══ 210 刀1（209 簇B/E/F，P0）：marker 真实几何引擎 ══
# 三簇同一条病根：206 的 `_marker_ink_box` 输出**一个轴对齐矩形**并被下游当作
# 墨迹本体——BOX 对弧身丢墨（B）、对 PAR 偏移错位（E）、对保守内容盒在角上
# 虚胖（F）。本引擎改为「内容轮廓 + 描边 cap/join/miter 真实轮廓 + 完整 PAR
# 仿射逆变换 + 正面积相交」：
#   · 内容坐标＝marker 子元素自己的用户坐标系；屏幕坐标＝client px。
#   · 仿射链：viewBox→视口（PAR 全语义）→ ref 对齐→orient 旋转→端点平移。
#   · 判定：把屏幕卡 rect（与 overflow 视口多边形求交后）**逆变换回内容坐标**，
#     再与内容坐标里的凸多边形（描边矩形/圆帽/join/填充三角）判正面积——
#     非等比 PAR 的椭圆帽不会被当成圆帽，AABB 也不再参与判据。
#   · 数值口径：弦长 ≤ _MK_CHORD_MAX＝8px；采样误差上界 _MK_SAG_ERR＝0.5px 直接
#     计入有效半宽（只放大不缩小）；正面积判据 _MK_AREA_EPS px²（屏幕）。
_MK_CHORD_MAX = 8.0     # 曲线细分最大弦长（内容 px）
_MK_SAG_ERR = 0.5       # 采样误差上界（进有效半宽）
_MK_AREA_EPS = 0.01     # 正面积判据（屏幕 px²；切线/单点接触恒为 0 或数值噪声）
_MK_EPS = 1e-9
_MK_NUM_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")


# ── 仿射 ────────────────────────────────────────────────────────────────
def _mk_aff_pt(m, p):
    return (m[0] * p[0] + m[2] * p[1] + m[4],
            m[1] * p[0] + m[3] * p[1] + m[5])


def _mk_aff_mul(m1, m2):
    """先 m2 后 m1。"""
    return (m1[0] * m2[0] + m1[2] * m2[1],
            m1[1] * m2[0] + m1[3] * m2[1],
            m1[0] * m2[2] + m1[2] * m2[3],
            m1[1] * m2[2] + m1[3] * m2[3],
            m1[0] * m2[4] + m1[2] * m2[5] + m1[4],
            m1[1] * m2[4] + m1[3] * m2[5] + m1[5])


def _mk_aff_inv(m):
    det = m[0] * m[3] - m[1] * m[2]
    if abs(det) < 1e-12:
        return None
    return (m[3] / det, -m[1] / det, -m[2] / det, m[0] / det,
            (m[2] * m[5] - m[3] * m[4]) / det,
            (m[1] * m[4] - m[0] * m[5]) / det)


# ── preserveAspectRatio（完整九档＋meet/slice/none） ─────────────────────
def _mk_par(par_str):
    """解析 preserveAspectRatio → (align_x, align_y, mos)；非法按规范缺省
    xMidYMid meet。align_x ∈ {min,mid,max}，align_y 同，mos ∈ {meet,slice,none}。"""
    s = str(par_str or "").strip()
    toks = s.split()
    mos = "meet"
    if toks and toks[-1].lower() in ("meet", "slice"):
        mos = toks[-1].lower()
        toks = toks[:-1]
    align = toks[0] if toks else "xMidYMid"
    al = align.lower()
    if al == "none":
        return ("mid", "mid", "none")
    m = re.match(r"^(xmin|xmid|xmax)(ymin|ymid|ymax)$", al)
    if not m:
        return ("mid", "mid", mos)
    ax = {"xmin": "min", "xmid": "mid", "xmax": "max"}[m.group(1)]
    ay = {"ymin": "min", "ymid": "mid", "ymax": "max"}[m.group(2)]
    return (ax, ay, mos)


def _mk_viewport_matrix(vbv, weff, heff, par_str):
    """内容（viewBox 用户坐标）→ 视口 [0,weff]×[0,heff] 的仿射。vbv=None 时
    恒等（无 viewBox：内容坐标＝视口坐标，PAR 不适用）。"""
    if not vbv:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    vx, vy, vbw, vbh = vbv
    ax, ay, mos = _mk_par(par_str)
    if mos == "none":
        sx = weff / vbw
        sy = heff / vbh
        dx = dy = 0.0
    else:
        s = (min(weff / vbw, heff / vbh) if mos == "meet"
             else max(weff / vbw, heff / vbh))
        sx = sy = s
        cw, ch = vbw * s, vbh * s
        dx = 0.0 if ax == "min" else ((weff - cw) / 2.0 if ax == "mid" else weff - cw)
        dy = 0.0 if ay == "min" else ((heff - ch) / 2.0 if ay == "mid" else heff - ch)
    return (sx, 0.0, 0.0, sy, dx - vx * sx, dy - vy * sy)


def _mk_place_matrix(rpx, rpy, angle_deg, endpoint):
    """视口坐标 → 屏幕：平移到以 ref 为原点 → 旋转 → 平移到端点。"""
    rad = math.radians(angle_deg or 0.0)
    c, s = math.cos(rad), math.sin(rad)
    e = endpoint[0] - (c * rpx - s * rpy)
    f = endpoint[1] - (s * rpx + c * rpy)
    return (c, s, -s, c, e, f)


# ── 多边形工具（凸裁剪／耳切／凸包／面积） ─────────────────────────────────
def _mk_poly_area(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return a / 2.0


def _mk_sh_clip(subject, clip):
    """Sutherland–Hodgman：subject（可为凹）对 clip（凸）裁剪。"""
    if not subject or not clip:
        return []
    if _mk_poly_area(clip) < 0:
        clip = list(reversed(clip))
    out = list(subject)
    n = len(clip)
    for i in range(n):
        if not out:
            break
        ax, ay = clip[i]
        bx, by = clip[(i + 1) % n]
        ex, ey = bx - ax, by - ay
        src = out
        out = []
        m = len(src)
        for j in range(m):
            px, py = src[j]
            qx, qy = src[(j + 1) % m]
            sp = ex * (py - ay) - ey * (px - ax)
            sq = ex * (qy - ay) - ey * (qx - ax)
            if sp >= 0:
                out.append((px, py))
            if (sp > 0 and sq < 0) or (sp < 0 and sq > 0):
                t = sp / (sp - sq)
                out.append((px + (qx - px) * t, py + (qy - py) * t))
    return out


def _mk_pt_in_tri(p, a, b, c):
    def _c(u, v, w):
        return ((v[0] - u[0]) * (w[1] - u[1])
                - (v[1] - u[1]) * (w[0] - u[0])) > _MK_EPS
    return _c(p, a, b) and _c(p, b, c) and _c(p, c, a)


def _mk_ear_clip(poly):
    """简单多边形耳切三角化；失败返回 None（调用侧退凸包并标 approx）。"""
    pts = [tuple(p) for p in poly]
    if len(pts) < 3:
        return []
    a = _mk_poly_area(pts)
    if abs(a) < _MK_EPS:
        return []
    if a < 0:
        pts = list(reversed(pts))
    idx = list(range(len(pts)))
    tris = []
    guard = 0
    while len(idx) > 3 and guard < 5000:
        guard += 1
        found = False
        n = len(idx)
        for k in range(n):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
            p0, p1, p2 = pts[i0], pts[i1], pts[i2]
            cr = ((p1[0] - p0[0]) * (p2[1] - p0[1])
                  - (p1[1] - p0[1]) * (p2[0] - p0[0]))
            if cr <= _MK_EPS:
                continue
            inside = False
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                if _mk_pt_in_tri(pts[j], p0, p1, p2):
                    inside = True
                    break
            if inside:
                continue
            tris.append((p0, p1, p2))
            idx.pop(k)
            found = True
            break
        if not found:
            return None
    if len(idx) == 3:
        tris.append((pts[idx[0]], pts[idx[1]], pts[idx[2]]))
    return tris


def _mk_convex_hull(pts):
    pts = sorted(set((round(x, 9), round(y, 9)) for x, y in pts))
    if len(pts) <= 2:
        return list(pts)

    def _cr(o, a, b):
        return ((a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]))
    lo = []
    for p in pts:
        while len(lo) >= 2 and _cr(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    up = []
    for p in reversed(pts):
        while len(up) >= 2 and _cr(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


# ── path 解析与展平（M/L/H/V/C/S/Q/T/A/Z；自适应细分＋SVG 弧参数化） ────────
_MK_CMD_ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2,
                "A": 7, "Z": 0}


def _mk_path_parse(d):
    """path d → subpaths＝[[ (op, args...) ]]；op ∈ M/L/H/V/C/S/Q/T/A/Z。
    解析失败返回 (None, 原因)。只认大写命令（白名单在 gate 侧先扫）。"""
    if not d:
        return None, "d 为空"
    toks = []
    pos = 0
    while pos < len(d):
        ch = d[pos]
        if ch.isspace() or ch == ",":
            pos += 1
            continue
        if ch.isalpha():
            toks.append(ch)
            pos += 1
            continue
        m = _MK_NUM_RE.match(d, pos)
        if not m:
            return None, "位置 %d 处无法解析（%r）" % (pos, d[pos:pos + 8])
        toks.append(m.group(0))
        pos = m.end()
    subs = []
    cur = None
    i = 0
    cmd = None
    while i < len(toks):
        t = toks[i]
        if t.isalpha():
            cmd = t
            i += 1
        if cmd is None:
            return None, "首个 token 不是命令"
        need = _MK_CMD_ARGS.get(cmd)
        if need is None:
            return None, "未知命令 %r" % cmd
        if need == 0:
            if cur is not None and cur:
                cur.append(("Z",))
            i += 1
            cmd = None
            continue
        if i + need > len(toks):
            return None, "命令 %s 参数不足" % cmd
        args = []
        for k in range(need):
            try:
                args.append(float(toks[i + k]))
            except ValueError:
                return None, "命令 %s 参数不是数字 %r" % (cmd, toks[i + k])
        i += need
        if cmd == "M":
            cur = [("M", args[0], args[1])]
            subs.append(cur)
            cmd = "L"
            continue
        if cur is None:
            return None, "命令 %s 之前没有 M" % cmd
        cur.append((cmd,) + tuple(args))
    return subs, None


def _mk_flat_cubic(p0, p1, p2, p3, out, depth=0):
    """三次贝塞尔自适应细分：控制点离弦 ≤ _MK_SAG_ERR 且弦长 ≤ _MK_CHORD_MAX
    即收（误差上界进有效半宽；深度 10 封顶）。"""
    def _dist(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < _MK_EPS:
            return math.hypot(p[0] - a[0], p[1] - a[1])
        return abs(dx * (a[1] - p[1]) - dy * (a[0] - p[0])) / L
    if depth >= 10 or (_dist(p1, p0, p3) <= _MK_SAG_ERR
                       and _dist(p2, p0, p3) <= _MK_SAG_ERR
                       and math.hypot(p3[0] - p0[0],
                                      p3[1] - p0[1]) <= _MK_CHORD_MAX):
        out.append(p3)
        return
    q0 = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
    q1 = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
    q2 = ((p2[0] + p3[0]) / 2, (p2[1] + p3[1]) / 2)
    r0 = ((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2)
    r1 = ((q1[0] + q2[0]) / 2, (q1[1] + q2[1]) / 2)
    s = ((r0[0] + r1[0]) / 2, (r0[1] + r1[1]) / 2)
    _mk_flat_cubic(p0, q0, r0, s, out, depth + 1)
    _mk_flat_cubic(s, r1, q2, p3, out, depth + 1)


def _mk_flat_quad(p0, p1, p2, out):
    """二次贝塞尔升阶成三次再细分。"""
    c1 = (p0[0] + 2.0 / 3.0 * (p1[0] - p0[0]), p0[1] + 2.0 / 3.0 * (p1[1] - p0[1]))
    c2 = (p2[0] + 2.0 / 3.0 * (p1[0] - p2[0]), p2[1] + 2.0 / 3.0 * (p1[1] - p2[1]))
    _mk_flat_cubic(p0, c1, c2, p2, out)


def _mk_arc_points(p0, rx, ry, rot_deg, large, sweep, p1):
    """SVG A：endpoint→center 参数化（rx/ry 修正、旋转、large-arc/sweep），
    退化半径按直线；返回折线点（不含 p0，末点严格＝p1）。"""
    if rx == 0 or ry == 0:
        return [p1]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(rot_deg)
    cp, sp = math.cos(phi), math.sin(phi)
    dx2 = (p0[0] - p1[0]) / 2.0
    dy2 = (p0[1] - p1[1]) / 2.0
    x1 = cp * dx2 + sp * dy2
    y1 = -sp * dx2 + cp * dy2
    lam = (x1 * x1) / (rx * rx) + (y1 * y1) / (ry * ry)
    if lam > 1:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = (rx * rx) * (ry * ry) - (rx * rx) * (y1 * y1) - (ry * ry) * (x1 * x1)
    den = (rx * rx) * (y1 * y1) + (ry * ry) * (x1 * x1)
    if den <= 0:
        return [p1]
    co = math.sqrt(max(0.0, num / den))
    # 规范：fA ≠ fS 取正号，fA＝fS 取负号（Edge 实测：large=1/sweep=1 取负
    # 才落在短半径下方、走出大弧；符号取反整弧变直线化——自测 65 点全在半径上）
    co = co * (1.0 if large != sweep else -1.0)
    cx1 = co * (rx * y1 / ry)
    cy1 = co * -(ry * x1 / rx)
    cx = cp * cx1 - sp * cy1 + (p0[0] + p1[0]) / 2.0
    cy = sp * cx1 + cp * cy1 + (p0[1] + p1[1]) / 2.0

    def _ang(ux, uy, vx, vy):
        d = (ux * vx + uy * vy) / (math.hypot(ux, uy) * math.hypot(vx, vy))
        d = max(-1.0, min(1.0, d))
        a = math.acos(d)
        return -a if (ux * vy - uy * vx) < 0 else a
    th1 = _ang(1, 0, (x1 - cx1) / rx, (y1 - cy1) / ry)
    dth = _ang((x1 - cx1) / rx, (y1 - cy1) / ry,
               (-x1 - cx1) / rx, (-y1 - cy1) / ry)
    if sweep and dth < 0:
        dth += 2 * math.pi
    if (not sweep) and dth > 0:
        dth -= 2 * math.pi
    n = max(2, min(720, int(math.ceil(abs(dth) * max(rx, ry)
                                      / _MK_CHORD_MAX)) + 1))
    pts = []
    for k in range(1, n + 1):
        th = th1 + dth * k / n
        ex = cp * (rx * math.cos(th)) - sp * (ry * math.sin(th)) + cx
        ey = sp * (rx * math.cos(th)) + cp * (ry * math.sin(th)) + cy
        pts.append((ex, ey))
    pts[-1] = p1
    return pts


def _mk_path_polylines(d):
    """path d → [(points, closed, curved_flags)]；解析失败 (None, 原因)。
    curved_flags 逐点：True＝该点由曲线细分（C/S/Q/T/A）产生。"""
    subs, err = _mk_path_parse(d)
    if subs is None:
        return None, err
    out = []
    for sub in subs:
        if not sub or sub[0][0] != "M":
            continue
        pts = [(sub[0][1], sub[0][2])]
        crv = [False]
        closed = False
        prev_c2 = None
        prev_q1 = None
        for seg in sub[1:]:
            op = seg[0]
            if op == "Z":
                closed = True
                pts.append(pts[0])
                crv.append(False)
                prev_c2 = prev_q1 = None
                continue
            if op == "L":
                pts.append((seg[1], seg[2]))
                crv.append(False)
                prev_c2 = prev_q1 = None
            elif op == "H":
                pts.append((seg[1], pts[-1][1]))
                crv.append(False)
                prev_c2 = prev_q1 = None
            elif op == "V":
                pts.append((pts[-1][0], seg[1]))
                crv.append(False)
                prev_c2 = prev_q1 = None
            elif op == "C":
                p1 = (seg[1], seg[2])
                p2 = (seg[3], seg[4])
                p3 = (seg[5], seg[6])
                _n0 = len(pts)
                _mk_flat_cubic(pts[-1], p1, p2, p3, pts)
                crv.extend([True] * (len(pts) - _n0))
                prev_c2 = p2
                prev_q1 = None
            elif op == "S":
                p1 = ((2 * pts[-1][0] - prev_c2[0],
                       2 * pts[-1][1] - prev_c2[1]) if prev_c2 else pts[-1])
                p2 = (seg[1], seg[2])
                p3 = (seg[3], seg[4])
                _n0 = len(pts)
                _mk_flat_cubic(pts[-1], p1, p2, p3, pts)
                crv.extend([True] * (len(pts) - _n0))
                prev_c2 = p2
                prev_q1 = None
            elif op == "Q":
                p1 = (seg[1], seg[2])
                p2 = (seg[3], seg[4])
                _n0 = len(pts)
                _mk_flat_quad(pts[-1], p1, p2, pts)
                crv.extend([True] * (len(pts) - _n0))
                prev_q1 = p1
                prev_c2 = None
            elif op == "T":
                p1 = ((2 * pts[-1][0] - prev_q1[0],
                       2 * pts[-1][1] - prev_q1[1]) if prev_q1 else pts[-1])
                p2 = (seg[1], seg[2])
                _n0 = len(pts)
                _mk_flat_quad(pts[-1], p1, p2, pts)
                crv.extend([True] * (len(pts) - _n0))
                prev_q1 = p1
                prev_c2 = None
            elif op == "A":
                for q in _mk_arc_points(pts[-1], seg[1], seg[2], seg[3],
                                        seg[4], seg[5], (seg[6], seg[7])):
                    pts.append(q)
                    crv.append(True)
                prev_c2 = prev_q1 = None
        if len(pts) >= 2:
            out.append((pts, closed, crv))
    return out, None


def _mk_ellipse_pts(cx, cy, rx, ry):
    n = max(16, int(math.ceil(2 * math.pi * max(rx, ry) / _MK_CHORD_MAX)))
    n = min(720, n)
    pts = []
    for k in range(n + 1):
        th = 2 * math.pi * k / n
        pts.append((cx + rx * math.cos(th), cy + ry * math.sin(th)))
    return pts


def _mk_shape_polylines(tag, a):
    """tag＋形状属性 dict → ([(points, closed)], None) 或 (None, 原因)。
    支持 path/line/polyline/polygon/rect/circle/ellipse；圆角 rect 未实现按
    unresolved（不当方角偷偷放行）。"""
    def _f(k, dflt=None):
        v = a.get(k)
        if v is None:
            return dflt
        try:
            return float(str(v).strip().rstrip("px"))
        except ValueError:
            return None
    if tag == "path":
        d = a.get("d")
        if not d:
            return None, "path 无 d"
        return _mk_path_polylines(d)
    if tag == "line":
        x1, y1, x2, y2 = _f("x1", 0), _f("y1", 0), _f("x2", 0), _f("y2", 0)
        if None in (x1, y1, x2, y2):
            return None, "line 坐标非法"
        return [([(x1, y1), (x2, y2)], False, [False, False])], None
    if tag in ("polyline", "polygon"):
        pts = a.get("points")
        if not pts:
            return None, "%s 无 points" % tag
        nums = [float(t) for t in _MK_NUM_RE.findall(pts)]
        if len(nums) < 4 or len(nums) % 2:
            return None, "%s points 非法" % tag
        pl = [(nums[i], nums[i + 1]) for i in range(0, len(nums), 2)]
        if tag == "polygon":
            pl.append(pl[0])
            return [(pl, True, [False] * len(pl))], None
        return [(pl, False, [False] * len(pl))], None
    if tag == "rect":
        x, y = _f("x", 0), _f("y", 0)
        w, h = _f("width", 0), _f("height", 0)
        rxx, ryy = _f("rx", None), _f("ry", None)
        if None in (x, y, w, h):
            return None, "rect 坐标非法"
        if w <= 0 or h <= 0:
            return None, "rect 宽高非正"
        if (rxx or 0) > 0 or (ryy or 0) > 0:
            return None, "圆角 rect 未实现（不按方角放行）"
        pl = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
        return [(pl, True, [False] * len(pl))], None
    if tag == "circle":
        cx, cy, r = _f("cx", 0), _f("cy", 0), _f("r", 0)
        if None in (cx, cy, r) or r <= 0:
            return None, "circle 半径非法"
        _pl = _mk_ellipse_pts(cx, cy, r, r)
        return [(_pl, True, [True] * len(_pl))], None
    if tag == "ellipse":
        cx, cy = _f("cx", 0), _f("cy", 0)
        rx, ry = _f("rx", 0), _f("ry", 0)
        if None in (cx, cy, rx, ry) or rx <= 0 or ry <= 0:
            return None, "ellipse 半径非法"
        _pl = _mk_ellipse_pts(cx, cy, rx, ry)
        return [(_pl, True, [True] * len(_pl))], None
    return None, "不支持的子元素 <%s>" % tag


# ── 描边轮廓：矩形段＋join（miter/bevel/round）＋端帽（butt/square/round） ──
def _mk_rect_poly(p, q, h):
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(dx, dy)
    if L < _MK_EPS:
        return None
    nx, ny = -dy / L * h, dx / L * h
    return [(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny),
            (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)]


def _mk_join_poly(v, p_prev, p_next, h, join, miterlimit, polys, approx):
    """顶点 join（只补两段矩形盖不住的外侧楔形）：miter 按 miterlimit 判，
    超限退 bevel；round 用外切弧扇形（保守外扩标 approx）。"""
    u1 = (v[0] - p_prev[0], v[1] - p_prev[1])
    u2 = (p_next[0] - v[0], p_next[1] - v[1])
    L1 = math.hypot(*u1)
    L2 = math.hypot(*u2)
    if L1 < _MK_EPS or L2 < _MK_EPS:
        return
    u1 = (u1[0] / L1, u1[1] / L1)
    u2 = (u2[0] / L2, u2[1] / L2)
    cr = u1[0] * u2[1] - u1[1] * u2[0]
    if abs(cr) < _MK_EPS:
        return   # 共线
    sgn = -1.0 if cr > 0 else 1.0
    n1 = (sgn * -u1[1], sgn * u1[0])
    n2 = (sgn * -u2[1], sgn * u2[0])
    p1 = (v[0] + n1[0] * h, v[1] + n1[1] * h)
    p2 = (v[0] + n2[0] * h, v[1] + n2[1] * h)
    if join == "round":
        a1 = math.atan2(n1[1], n1[0])
        a2 = math.atan2(n2[1], n2[0])
        d = a2 - a1
        while d > math.pi:
            d -= 2 * math.pi
        while d < -math.pi:
            d += 2 * math.pi
        n = max(4, min(64, int(math.ceil(abs(d) * h / _MK_CHORD_MAX))))
        r = h / math.cos(math.pi / (2 * n)) if n > 1 else h
        fan = [v]
        for k in range(n + 1):
            th = a1 + d * k / n
            fan.append((v[0] + r * math.cos(th), v[1] + r * math.sin(th)))
        approx.add("round_join_polygon")
        polys.append(fan)
        return
    if join == "bevel":
        polys.append([v, p1, p2])
        return
    bis = (n1[0] + n2[0], n1[1] + n2[1])
    bl = math.hypot(*bis)
    if bl < _MK_EPS:
        polys.append([v, p1, p2])
        return
    bis = (bis[0] / bl, bis[1] / bl)
    # 尖角长度＝h / sin(φ/2)，φ＝两段夹角；cos(φ)＝-cos(法线夹角)，故
    # sin(φ/2)＝sqrt((1＋n1·n2)/2)（自测：规范三角 miter 尖长 2.236＝1/sin26.565°）
    sin_half = math.sqrt(max(0.0, (1.0 + (n1[0] * n2[0] + n1[1] * n2[1])) / 2.0))
    if sin_half < 1e-6:
        polys.append([v, p1, p2])
        return
    tip = (v[0] + bis[0] * (h / sin_half), v[1] + bis[1] * (h / sin_half))
    if math.hypot(tip[0] - v[0], tip[1] - v[1]) <= miterlimit * h + 1e-6:
        polys.append([p1, tip, p2])
    else:
        polys.append([v, p1, p2])
        approx.add("miter_limit_bevel")


def _mk_stroke_polys(pl, closed, h, cap, join, miterlimit, approx,
                     curved=None):
    """折线描边轮廓：逐段矩形＋顶点 join＋（开放路径）两端 cap。

    210 刀1 精化：采样误差 _MK_SAG_ERR 只加到**曲线细分出来的段**（C/S/Q/T/A
    与圆/椭圆），直线段（L/H/V 与多边形边）不加——规范三角件的直线边若一律
    加 0.5px，会把「贴边 0.18px 的亚像素细条」算成压卡（F 簇实测：真像素差
    在 b1/b2 带内为 0）。curved＝逐点布尔（None＝全部按直线）。"""
    polys = []
    n = len(pl)
    _SAG = _MK_SAG_ERR

    def _hseg(i):
        if curved is None:
            return h
        try:
            if curved[i] or curved[i + 1]:
                return h + _SAG
        except IndexError:
            pass
        return h

    def _hpt(i):
        if curved is None:
            return h
        try:
            if curved[i] or (i > 0 and curved[i - 1]) or \
                    (i + 1 < len(curved) and curved[i + 1]):
                return h + _SAG
        except IndexError:
            pass
        return h

    for i in range(n - 1):
        r = _mk_rect_poly(pl[i], pl[i + 1], _hseg(i))
        if r:
            polys.append(r)
    for i in range(1, n - 1):
        _mk_join_poly(pl[i], pl[i - 1], pl[i + 1], _hpt(i), join, miterlimit,
                      polys, approx)
    if closed and n >= 3:
        if pl[0] == pl[-1] and n >= 4:
            _mk_join_poly(pl[0], pl[-2], pl[1], _hpt(0), join, miterlimit,
                          polys, approx)
    else:
        for end, other in ((0, 1), (n - 1, n - 2)):
            p = pl[end]
            q = pl[other]
            if cap == "butt":
                continue
            dx, dy = p[0] - q[0], p[1] - q[1]
            L = math.hypot(dx, dy)
            if L < _MK_EPS:
                continue
            hh = _hpt(end)
            ux, uy = dx / L, dy / L
            nx, ny = -uy * hh, ux * hh
            if cap == "square":
                polys.append([(p[0] + nx, p[1] + ny),
                              (p[0] + nx + ux * hh, p[1] + ny + uy * hh),
                              (p[0] - nx + ux * hh, p[1] - ny + uy * hh),
                              (p[0] - nx, p[1] - ny)])
            else:  # round：外切半圆扇形
                a0 = math.atan2(ny, nx)
                n2 = max(4, min(32, int(math.ceil(math.pi * hh / _MK_CHORD_MAX))))
                r = hh / math.cos(math.pi / (2 * n2)) if n2 > 1 else hh
                fan = [p]
                for k in range(n2 + 1):
                    th = a0 + math.pi * k / n2
                    fan.append((p[0] + r * math.cos(th), p[1] + r * math.sin(th)))
                polys.append(fan)
                approx.add("round_cap_polygon")
    return polys


# ── 墨迹装配：子元素 → 凸多边形集合 ─────────────────────────────────────
_MK_RAW_NONE = ("none", "transparent", "")


def _mk_px(v):
    """210 刀1：computed 数值串（'2px'／'4'／'1.5px'）→ float；非法 None。"""
    if v is None:
        return None
    s = str(v).strip().lower()
    if s.endswith("px"):
        s = s[:-2].strip()
    if not s:
        return None
    try:
        f = float(s)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def _mk_ink_polys(children, approx_out=None):
    """children（probe/parser 同构 dict 列表）→ (polys, unresolved, approx)。

    子元素字段：tag；geom（形状属性原文 dict）；stroke/fill/sw；cap/join/
    miterlimit/dash；display/visibility/opacity；transform/vector_effect。
    transform／vector-effect／dasharray 非 none 一律 unresolved（宁红勿绿：
    "近似或未知不得以 note＋绿通过"）。"""
    approx = approx_out if approx_out is not None else set()
    polys = []
    unresolved = []
    for ch in children or []:
        if not isinstance(ch, dict):
            unresolved.append("子元素描述非 dict")
            continue
        tag = str(ch.get("tag") or "").lower()
        if ch.get("display") == "none" or ch.get("visibility") == "hidden":
            continue
        try:
            op = float(ch.get("opacity", 1.0))
        except (TypeError, ValueError):
            op = 1.0
        if op <= 0:
            continue
        tr = str(ch.get("transform") or "none").strip().lower()
        if tr not in ("none", ""):
            unresolved.append("<%s> 带 transform（未实现，不猜）" % tag)
            continue
        ve = str(ch.get("vector_effect") or "none").strip().lower()
        if ve not in ("none", ""):
            unresolved.append("<%s> 带 vector-effect（未实现）" % tag)
            continue
        dash = str(ch.get("dash") or "none").strip().lower()
        if dash not in ("none", ""):
            unresolved.append("<%s> 带 stroke-dasharray=%r（虚线未实现）"
                              % (tag, dash))
            continue
        pls, err = _mk_shape_polylines(tag, ch.get("geom") or {})
        if pls is None:
            unresolved.append("%s：%s" % (tag, err))
            continue
        fill = str(ch.get("fill") or "none").strip().lower()
        stroke = str(ch.get("stroke") or "none").strip().lower()
        sw = _mk_px(ch.get("sw"))
        if sw is None:
            sw = 0.0 if str(ch.get("sw") or "").strip() in ("", "0", "0px") else None
        if sw is None:
            unresolved.append("<%s> stroke-width 非法（%r）"
                              % (tag, ch.get("sw")))
            continue
        fill_on = fill not in _MK_RAW_NONE
        stroke_on = stroke not in _MK_RAW_NONE and sw > 0
        if fill_on:
            for pts, _closed, _crv in pls:
                poly = [tuple(p) for p in pts]
                if len(poly) >= 2 and poly[0] == poly[-1]:
                    poly = poly[:-1]
                if len(poly) < 3:
                    continue
                tris = _mk_ear_clip(poly)
                if tris is None:
                    hull = _mk_convex_hull(poly)
                    if len(hull) >= 3:
                        polys.append(hull)
                        approx.add("fill_self_intersect_hull")
                    continue
                for t in tris:
                    polys.append(list(t))
        if stroke_on:
            # 210 刀1：half 只含笔宽半宽；采样误差 _MK_SAG_ERR 由
            # `_mk_stroke_polys` 按段加（只加曲线细分段，直线段不加——F 簇
            # 「0.18px 亚像素细条被算成压卡」的根因）。
            half = sw / 2.0 + 1e-6
            cap = str(ch.get("cap") or "butt").strip().lower()
            join = str(ch.get("join") or "miter").strip().lower()
            ml = _mk_px(ch.get("miterlimit"))
            if ml is None:
                ml = 4.0
            if cap not in ("butt", "round", "square"):
                cap = "butt"
            if join not in ("miter", "round", "bevel"):
                join = "miter"
            for pts, closed, crv in pls:
                polys.extend(_mk_stroke_polys([tuple(p) for p in pts], closed,
                                              half, cap, join, ml, approx,
                                              curved=crv))
    return polys, unresolved, approx


def _mk_marker_geom(mdef, endpoint, angle_deg, unit_scale):
    """210 刀1：单个 marker 槽位的真实几何包。

    mdef（dom/legacy 归一）：w/h/refx/refy/viewbox/par/overflow/orient/
    children（子元素 dict 列表，同 _mk_ink_polys 口径）。
    返回 (pack, unresolved)：pack={"polys","minv","m","det","quad"}；
    unresolved 非 None＝该槽 fail closed（marker_unresolved），不出几何。
    """
    try:
        w = _marker_num(mdef.get("w"), 3.0)
        h = _marker_num(mdef.get("h"), 3.0)
        if w is None or h is None:
            return None, "markerWidth/Height 非法（%r/%r）" % (
                mdef.get("w"), mdef.get("h"))
        rx = _marker_ref_num(mdef.get("refx"))
        ry = _marker_ref_num(mdef.get("refy"))
        if rx is None or ry is None:
            return None, "refX/refY 非法（%r/%r）" % (mdef.get("refx"),
                                                      mdef.get("refy"))
        us = unit_scale if (unit_scale is not None and unit_scale >= 0) else 1.0
        weff = w * us
        heff = h * us
        if weff <= 0 or heff <= 0:
            return None, "marker 视口非正（%g×%g）" % (weff, heff)
        vbv = None
        vb = mdef.get("viewbox")
        if vb:
            vbv = [float(_t) for _t in str(vb).replace(",", " ").split()]
            if len(vbv) != 4 or vbv[2] <= 0 or vbv[3] <= 0:
                return None, "viewBox 非法（%r）" % (vb,)
        mvp = _mk_viewport_matrix(vbv, weff, heff, mdef.get("par"))
        rpx, rpy = _mk_aff_pt(mvp, (rx, ry))
        mpl = _mk_place_matrix(rpx, rpy, angle_deg or 0.0, endpoint)
        m = _mk_aff_mul(mpl, mvp)
        minv = _mk_aff_inv(m)
        if minv is None:
            return None, "marker 仿射不可逆（视角退化）"
        det = abs(m[0] * m[3] - m[1] * m[2])
        quad = None
        if str(mdef.get("overflow") or "").strip().lower() != "visible":
            quad = [_mk_aff_pt(mpl, (0.0, 0.0)), _mk_aff_pt(mpl, (weff, 0.0)),
                    _mk_aff_pt(mpl, (weff, heff)), _mk_aff_pt(mpl, (0.0, heff))]
        _kids = mdef.get("children") or []
        polys, unres, approx = _mk_ink_polys(_kids)
        if unres:
            return None, "；".join(unres)
        return {"polys": polys, "minv": minv, "m": m, "det": det,
                "quad": quad, "approx": approx, "endpoint": endpoint}, None
    except (TypeError, ValueError, ZeroDivisionError, OverflowError) as e:
        return None, "几何计算异常（%s：%s）" % (type(e).__name__, e)


def _mk_marker_hit_card(pack, rect):
    """真实几何 vs 一张卡的屏幕 rect：返回 (面积px², 命中区间bbox或None)。

    卡 rect（与视口裁剪多边形求交后）逆变换回内容坐标，再与凸多边形判正面积；
    面积×|det|＝屏幕 px²，> _MK_AREA_EPS 才算压卡（切线/单点恒不过）。"""
    clip = _mk_clip_content(rect, pack["minv"], pack["quad"])
    if clip is None or len(clip) < 3:
        return 0.0, None
    polys = pack["polys"]
    if not polys:
        return 0.0, None
    area = _mk_hits(polys, clip, pack["det"])
    if area <= _MK_AREA_EPS:
        return area, None
    # 命中区间：所有被裁剪多边形并集的外接盒（屏幕坐标）
    xs, ys = [], []
    for p in polys:
        c = _mk_sh_clip(p, clip)
        if len(c) < 3:
            continue
        for q in c:
            sx, sy = _mk_aff_pt(pack["m"], q)
            xs.append(sx)
            ys.append(sy)
    if not xs:
        return area, None
    return area, (min(xs), min(ys), max(xs), max(ys))


def _mk_hits(polys, clip_poly, det_abs):
    """凸多边形集合 vs 裁剪多边形：并集面积×|det|（屏幕 px² 口径）。"""
    total = 0.0
    for p in polys:
        c = _mk_sh_clip(p, clip_poly)
        if len(c) >= 3:
            total += abs(_mk_poly_area(c))
    return total * det_abs


def _mk_clip_content(card_rect, m_inv, view_quad_screen=None):
    """屏幕卡 rect（∩ 视口裁剪多边形）→ 内容坐标裁剪多边形。"""
    l, t, r, b = card_rect
    rect_poly = [(l, t), (r, t), (r, b), (l, b)]
    cl = _mk_sh_clip(rect_poly, view_quad_screen) if view_quad_screen else rect_poly
    if len(cl) < 3 or abs(_mk_poly_area(cl)) < _MK_EPS:
        return None
    return [_mk_aff_pt(m_inv, p) for p in cl]


def _marker_ink_box(mdef, endpoint, angle_deg, unit_scale):
    """206 刀 4：统一 marker 墨迹盒（dom/legacy 共用同一函数）——墨迹＝内容
    bbox 经 viewBox→视口映射；overflow=visible 不裁剪（内容盒），hidden
    （缺省）与视口 [0,W]×[0,H] 求交（裁空＝画不出来＝无盒无红）；按 orient
    角旋转后取外接 AABB；ref 点对齐端点（P0＝浏览器同款放置语义）。

    mdef＝归一化定义 dict（w/h 已解析或 None、refx/refy、viewbox 原文、
    overflow、orient、bbox＝内容 bbox dict 或 None、children_d＝list）。
    endpoint＝(x, y)；angle_deg＝该槽位最终方向角（度，调用侧已折算 orient：
    数字→固定角、auto→段方向、auto-start-reverse 起槽 +180°、缺省 0）；
    unit_scale＝strokeWidth 单位乘数（csw/属性笔宽或 1）。
    返回 (box, reason)：box=(x0,y0,x1,y1) 或 None；reason 非 None＝unresolved
    话术（fail closed 由调用侧判 marker_unresolved）。"""
    w = _marker_num(mdef.get("w"), 3.0)
    h = _marker_num(mdef.get("h"), 3.0)
    if w is None or h is None:
        return None, "markerWidth/Height 非法（%r/%r）" % (
            mdef.get("w"), mdef.get("h"))
    rx = _marker_ref_num(mdef.get("refx"))
    ry = _marker_ref_num(mdef.get("refy"))
    if rx is None or ry is None:
        return None, "refX/refY 非法（%r/%r）" % (mdef.get("refx"), mdef.get("refy"))
    us = unit_scale if (unit_scale is not None and unit_scale >= 0) else 1.0
    weff = w * us
    heff = h * us
    vb = mdef.get("viewbox")
    sx = sy = 1.0
    vx = vy = 0.0
    vbw = vbh = None
    if vb:
        vbv = [float(_t) for _t in str(vb).replace(",", " ").split()]
        if len(vbv) != 4 or vbv[2] <= 0 or vbv[3] <= 0:
            return None, "viewBox 非法（%r）" % (vb,)
        sx = weff / vbv[2]
        sy = heff / vbv[3]
        vx, vy = vbv[0], vbv[1]
        vbw, vbh = vbv[2], vbv[3]

    def _map(px, py):
        return ((px - vx) * sx, (py - vy) * sy)

    # 内容 bbox：dom 侧 getBBox 直取（精确）；legacy 侧按子元素 d 保守估 hull；
    # 都没有→整视口保守（内容不明＝按可能画满算，防漏）。
    bx = by = bw = bh = None
    _b = mdef.get("bbox")
    if (isinstance(_b, dict)
            and all(isinstance(_b.get(_k), (int, float))
                    for _k in ("x", "y", "w", "h"))
            and _b["w"] > 0 and _b["h"] > 0):
        bx, by, bw, bh = _b["x"], _b["y"], _b["w"], _b["h"]
    else:
        for _cd in (mdef.get("children_d") or []):
            _hl = _d_ink_hull(_cd)
            if _hl is None:
                continue
            if bx is None:
                bx, by, bw, bh = _hl
            else:
                _nx = min(bx, _hl[0])
                _ny = min(by, _hl[1])
                bw = max(bx + bw, _hl[0] + _hl[2]) - _nx
                bh = max(by + bh, _hl[1] + _hl[3]) - _ny
                bx, by = _nx, _ny
        if bx is None:
            bx, by = 0.0, 0.0
            bw, bh = (vbw if vbw else w), (vbh if vbh else h)
    # 连接段修复刀2（独立复核 Q3，修法三条之一）：墨迹＝内容几何＋stroke 半宽——
    # getBBox／children_d hull 都只给中心线，不含笔宽；零宽/零高内容（viewBox
    # 1×1 里的竖线、压扁三角）不扩会在视口求交时被裁成"无盒无红"，而浏览器
    # 照样把笔宽画出去（C1 实测真涂卡）。**顺序铁律**：内容 hull → 在
    # viewBox 坐标扩半宽 → 与视口求交 → 映射 → 旋转/ref（映射后才扩且不再裁
    # ＝朝视口原点虚胖＝真误伤）。半宽＝子元素 computed stroke-width
    # 最大值/2（dom 侧探针 children_sw；legacy 侧源码属性原文）。
    _half = 0.0
    for _swr in (mdef.get("children_sw") or []):
        try:
            _swv = float(str(_swr).replace("px", "").strip() or 0)
        except Exception:
            _swv = 0.0
        if _swv > _half:
            _half = _swv / 2.0
    if _half > 0:
        bx, by, bw, bh = bx - _half, by - _half, bw + 2 * _half, bh + 2 * _half
    # 视口映射（四角外接盒）＋overflow 裁剪
    _vp = [_map(bx, by), _map(bx + bw, by), _map(bx, by + bh), _map(bx + bw, by + bh)]
    _cx0 = min(_c[0] for _c in _vp)
    _cy0 = min(_c[1] for _c in _vp)
    _cx1 = max(_c[0] for _c in _vp)
    _cy1 = max(_c[1] for _c in _vp)
    if mdef.get("overflow") != "visible":
        _cx0, _cy0 = max(_cx0, 0.0), max(_cy0, 0.0)
        _cx1, _cy1 = min(_cx1, weff), min(_cy1, heff)
        if _cx1 <= _cx0 or _cy1 <= _cy0:
            return None, None      # 墨迹被视口裁空＝画不出来，无盒无红
    rpx, rpy = _map(rx, ry)
    _rad = math.radians(angle_deg or 0.0)
    _cos, _sin = math.cos(_rad), math.sin(_rad)
    ex, ey = endpoint
    _wx, _wy = [], []
    for _cx, _cy in ((_cx0, _cy0), (_cx1, _cy0), (_cx0, _cy1), (_cx1, _cy1)):
        _dx, _dy = _cx - rpx, _cy - rpy
        _wx.append(ex + _dx * _cos - _dy * _sin)
        _wy.append(ey + _dx * _sin + _dy * _cos)
    return (min(_wx), min(_wy), max(_wx), max(_wy)), None


def _c4_noscript_agree(link_main_obj, link_ns):
    """204 刀 4（P0-Ⅳ）＋206 刀 2 扩轨：禁脚本对照结构比对——LINK 结构数＋
    逐条 (from,to,kind,sig)＋逐 path (attr_d, computed_d, corners, points,
    total_length, stroke_width, multi_subpath)＋逐条 marker 引用与定义
    （206 刀 4 墨迹盒的全部输入）逐项相等。一致 True（页内脚本没碰连接面，
    放行）；任何差异 False（→ E_DOM_TAMPER，停次级红）。不做全页像素 diff
    （防合法交互脚本误伤，工单 §五-119）。"""
    def _sig_markers(m):
        o = []
        for _slot in ("start", "end"):
            v = (m or {}).get(_slot)
            if isinstance(v, dict):
                d = v.get("def")
                if isinstance(d, dict):
                    d = tuple(sorted((str(_k), str(_v2))
                                     for _k, _v2 in d.items()))
                else:
                    d = None
                o.append((v.get("ref"), d))
            else:
                o.append((None, None))
        return tuple(o)

    def _sig_links(l):
        out = []
        for it in ((l or {}).get("links") or []):
            if not isinstance(it, dict):
                continue
            ps = []
            for p in (it.get("paths") or []):
                if isinstance(p, dict):
                    cs = tuple((c.get("x"), c.get("y"))
                               for c in (p.get("corners") or [])
                               if isinstance(c, dict))
                    pts = tuple((q.get("t"), q.get("x"), q.get("y"))
                                for q in (p.get("points") or [])
                                if isinstance(q, dict))
                    ps.append((p.get("attr_d"), p.get("computed_d"), cs, pts,
                               p.get("total_length"), p.get("stroke_width"),
                               p.get("multi_subpath")))
            out.append((it.get("from"), it.get("to"), it.get("kind"),
                        it.get("sig"), tuple(ps), _sig_markers(it.get("markers"))))
        return out
    return _sig_links(link_main_obj) == _sig_links(link_ns)


def _c3_marker_ink_boxes(item, csw):
    """202 C3 版墨迹盒（兼容壳，c2 套件白盒直接调本函数，签名与返回不变）：
    返回 ([AABB...], unresolved)。**gate 不再用它做判定**——210 刀1 起改由
    `_c3_marker_marks` 的真实几何包判压卡；本函数保留只为白盒/历史件对拍。"""
    boxes = []
    unresolved = []
    corners = None
    pts = None
    # corners/points 在 LINK 的 path 级（item.paths[N]）——取首个非 not_svg
    # 的 path（与 gate 调用侧 _c2_lp 同一选择口径）。
    for _pv in (item.get("paths") or []):
        if isinstance(_pv, dict) and not _pv.get("not_svg"):
            corners = _pv.get("corners") or []
            pts = _pv.get("points") or []
            break
    _cpts = [(c.get("x"), c.get("y")) for c in corners if isinstance(c, dict)]
    _ppts = [(q.get("x"), q.get("y")) for q in pts if isinstance(q, dict)]
    _start = _cpts[0] if _cpts else (_ppts[0] if _ppts else None)
    _end = _cpts[-1] if _cpts else (_ppts[-1] if _ppts else None)
    if _start is None or _end is None:
        return boxes, unresolved

    def _seq_angle(seq, i, j):
        if len(seq) > max(i, j) and seq[i] is not None and seq[j] is not None \
                and seq[i] != seq[j]:
            return math.degrees(math.atan2(seq[j][1] - seq[i][1],
                                           seq[j][0] - seq[i][0]))
        return 0.0

    _ang_start = (_seq_angle(_cpts, 0, 1) if len(_cpts) > 1
                  else _seq_angle(_ppts, 0, 1))
    _ang_end = (_seq_angle(_cpts, -2, -1) if len(_cpts) > 1
                else _seq_angle(_ppts, -2, -1))
    _imarks = item.get("markers") or {}
    for _sname, _endpoint, _seg_ang in (("start", _start, _ang_start),
                                        ("end", _end, _ang_end)):
        _m = _imarks.get(_sname) or {}
        _ref = _m.get("ref")
        if _ref is None:
            continue          # 无 marker（含 marker-end=none）→ 该槽跳过、不出盒
        _d = _m.get("def")
        if not isinstance(_d, dict):
            unresolved.append('%s 引用 id "%s" 在文档内没有 <marker> 定义'
                              % (_sname, _ref))
            continue
        _mdef = {"w": _d.get("markerWidth"), "h": _d.get("markerHeight"),
                 "refx": _d.get("refX"), "refy": _d.get("refY"),
                 "viewbox": _d.get("viewBox"),
                 "overflow": str(_d.get("overflow") or "").strip().lower(),
                 "orient": str(_d.get("orient") or "").strip().lower(),
                 "bbox": _d.get("content_bbox"),
                 "children_d": _d.get("children_d") or [],
                 "children_sw": _d.get("children_sw") or []}
        # orient 折算成该槽最终角：数字→固定角；auto→段方向；
        # auto-start-reverse→段方向（start 槽再 +180°）；缺省/异常→SVG 默认。
        _ang = _seg_ang
        _oval = _mdef["orient"]
        if _oval in ("", "0", "0px"):
            _ang = 0.0
        elif _oval not in ("auto", "auto-start-reverse"):
            try:
                _ang = float(_oval)
            except ValueError:
                _ang = _seg_ang
        if _oval == "auto-start-reverse" and _sname == "start":
            _ang += 180.0
        # markerUnits 消费：userSpaceOnUse 绝对尺寸乘 1，其余（含缺省
        # strokeWidth）乘 computed 笔宽（与 legacy 分支同口径；K3-off 实证：
        # 漏判 units 时 us 带错 3 倍、盒甩出真墨迹 246px）
        _units = str(_d.get("markerUnits") or "").strip().lower()
        _us = 1.0 if _units == "userspaceonuse" else csw
        box, reason = _marker_ink_box(_mdef, _endpoint, _ang, _us)
        if reason is not None:
            unresolved.append('%s 引用 id "%s" 的 %s' % (_sname, _ref, reason))
        elif box is not None:
            boxes.append(box)
    return boxes, unresolved


def _c3_marker_marks(item, csw, mkdefs=None):
    """210 刀1（209 簇B/E/F）：带槽位归属的 **真实几何** marker 包。

    数据：LINK item.markers（端点/定义 11 键）＋payload.marker_defs（全字段
    子元素表与 preserveAspectRatio）＋corners/points（端点与段方向）。盒模型
    彻底退出判定面。返回 (marks, unresolved)：

    - marks＝[{"slot","endpoint","pack"}]，pack＝`_mk_marker_geom` 的几何包；
    - unresolved＝[原因串]：定义缺失／W,H,ref,viewBox 非法／子元素 transform、
      dash、vector-effect、unsupported tag、解析失败（fail closed）。
    """
    marks = []
    unresolved = []
    corners = None
    pts = None
    for _pv in (item.get("paths") or []):
        if isinstance(_pv, dict) and not _pv.get("not_svg"):
            corners = _pv.get("corners") or []
            pts = _pv.get("points") or []
            break
    _cpts = [(c.get("x"), c.get("y")) for c in corners if isinstance(c, dict)]
    _ppts = [(q.get("x"), q.get("y")) for q in pts if isinstance(q, dict)]
    _start = _cpts[0] if _cpts else (_ppts[0] if _ppts else None)
    _end = _cpts[-1] if _cpts else (_ppts[-1] if _ppts else None)
    if _start is None or _end is None:
        return marks, unresolved

    def _seq_angle(seq, i, j):
        if len(seq) > max(i, j) and seq[i] is not None and seq[j] is not None \
                and seq[i] != seq[j]:
            return math.degrees(math.atan2(seq[j][1] - seq[i][1],
                                           seq[j][0] - seq[i][0]))
        return 0.0

    _ang_start = (_seq_angle(_cpts, 0, 1) if len(_cpts) > 1
                  else _seq_angle(_ppts, 0, 1))
    _ang_end = (_seq_angle(_cpts, -2, -1) if len(_cpts) > 1
                else _seq_angle(_ppts, -2, -1))
    _imarks = item.get("markers") or {}
    _defs = mkdefs if isinstance(mkdefs, dict) else {}
    for _sname, _endpoint, _seg_ang in (("start", _start, _ang_start),
                                        ("end", _end, _ang_end)):
        _m = _imarks.get(_sname) or {}
        _ref = _m.get("ref")
        if _ref is None:
            continue
        _d = _m.get("def")
        if not isinstance(_d, dict):
            unresolved.append('%s 引用 id "%s" 在文档内没有 <marker> 定义'
                              % (_sname, _ref))
            continue
        _rich = _defs.get(_ref) if isinstance(_defs, dict) else None
        if not isinstance(_rich, dict):
            # 旧探针 dump（无 marker_defs 段）：按 11 键里的 children_d/sw 退化
            # 成 path-only 子元素（笔色未知按描边可见处理）——不因缺新字段
            # 凭空报 unresolved，但几何仍是真轮廓（不是 AABB）。
            _kids = []
            for _i2, _ds in enumerate(_d.get("children_d") or []):
                _swi = ((_d.get("children_sw") or [])[_i2:_i2 + 1] or ["0"])[0]
                _kids.append({"tag": "path", "geom": {"d": _ds},
                              "sw": _swi, "stroke": "black", "fill": "none",
                              "cap": "butt", "join": "miter",
                              "miterlimit": "4", "dash": "none",
                              "display": "block", "visibility": "visible",
                              "opacity": "1", "transform": "none",
                              "vector_effect": "none"})
            _mdef = {"w": _d.get("markerWidth"), "h": _d.get("markerHeight"),
                     "refx": _d.get("refX"), "refy": _d.get("refY"),
                     "viewbox": _d.get("viewBox"), "par": None,
                     "overflow": str(_d.get("overflow") or "").strip().lower(),
                     "children": _kids}
            _units_src = _d.get("markerUnits")
        else:
            _mdef = {"w": _rich.get("w"), "h": _rich.get("h"),
                     "refx": _rich.get("refx"), "refy": _rich.get("refy"),
                     "viewbox": _rich.get("viewbox"), "par": _rich.get("par"),
                     "overflow": str(_rich.get("overflow") or "").strip().lower(),
                     "children": _rich.get("children") or []}
            _units_src = _rich.get("units")
        # orient 折算（同 206 口径）：数字固定角；auto→段方向；
        # auto-start-reverse 起槽 +180°；缺省/非法→0。
        _ang = _seg_ang
        _oval = str(_d.get("orient") or "").strip().lower()
        if _oval in ("", "0", "0px"):
            _ang = 0.0
        elif _oval not in ("auto", "auto-start-reverse"):
            try:
                _ang = float(_oval)
            except ValueError:
                _ang = _seg_ang
        if _oval == "auto-start-reverse" and _sname == "start":
            _ang += 180.0
        _units = str(_units_src or "").strip().lower()
        _us = 1.0 if _units == "userspaceonuse" else csw
        pack, reason = _mk_marker_geom(_mdef, _endpoint, _ang, _us)
        if reason is not None:
            unresolved.append('%s 引用 id "%s" 的 %s' % (_sname, _ref, reason))
        else:
            marks.append({"slot": _sname, "endpoint": _endpoint, "pack": pack,
                          "ref": _ref, "angle": _ang})
    return marks, unresolved


class _SwimLinkParser(HTMLParser):
    """154 单 B：泳道连接声明解析——按 class token 认 .swim-links／.swim-link，
    收 [data-node]（保留重复样本供重名检测）；注释、script/style 内假标签不算
    （convert_charrefs=True，同 _FootParser 口径，属性单双引号／无引号都认）。
    只解析不改写；写回用 getpos 坐标定位源码 span（禁全文正则替换）。
    196（方案 B）：声明子树内元素由本 parser 统一采集——每条 link 记 paths
    （直接子级、d 非空的 <path>，(d, attrs) 列表）与 stray（子树内任何非 path
    直接子级、以及比 g 更深的一切元素——嵌套 g 藏线 N1 必红）；并记首个
    svg.swim-links 容器开始标签（getpos＋原始 attrs），供 link 写回
    data-link-count 与 gate 比对（多容器属畸形，记首个）。"""

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.stack = []        # 未闭合 (tag, in_links, is_link)
        self.node_ids = []     # 文档顺序 data-node 值（含重复样本）
        self.links = []        # 已闭合的 .swim-link 声明
        self.self_closing = []  # 186（P0）：自闭合 .swim-link 样本（(tag, getpos)）
        self.container = None  # 196：首个 svg.swim-links 容器（start_pos＋attrs）
        self.containers = []   # 204 P1-②：全部 svg.swim-links 容器（依文档序）
        self.markers = {}      # 199 C0：文档级 marker 尺寸表（id → 首个定义）
        self._open = None
        self._mk_open = None   # 206 刀 4：正在收集子元素 path d 的 marker id
        self._mk_depth = None  # 210 刀1：该 marker 的栈深（只采直接子级）
        # 208 刀3 簇E：与 LINK 声明同源的源码侧计数通道——HTMLParser 语义天然
        # 不计注释、script/style 内的假标签（正则剥注释会被 <!-->、--!>、
        # 未闭合注释逐个打败）；一次解析同产 script 数与 on* 事件属性数。
        self.script_count = 0
        self.on_attr_count = 0
        # 210 刀3A（209 簇A，fail-open）：容器准入——svg.swim-links 直接子级
        # 只允许 defs／带 swim-link token 的 g／注释与空白；其余绘制元素
        # （path/line/polyline/polygon/rect/circle/ellipse/use/image/text/
        # foreignObject／未带 swim-link 的 g 套壳）一律 container_strays。
        # 元素记 (tag, getpos, 容器序号)；_cont_depth 栈存 (容器栈深, 序号)，
        # _defs_skip＝直接子级 defs 入栈后的栈深（其子树不记 stray）。
        self.container_strays = []
        self._cont_depth = []
        self._defs_skip = None

    def _count_script_on(self, tag, attrs):
        """208 刀3 簇E：script 数＋on* 属性数（starttag 与 startendtag 共用）。"""
        if tag == "script":
            self.script_count += 1
        for _k, _v in attrs:
            if re.match(r"on[a-z]+$", _k or "", re.I):
                self.on_attr_count += 1

    def _mk_child_dict(self, tag, attrs):
        """210 刀1：marker 直接子元素的全字段采集（legacy 源码口径）。

        legacy 无 computed style：只读属性原文；SVG 初始值按规范（fill 初始
        为 black、stroke 初始 none、stroke-width 初始 1、linecap butt、
        linejoin miter、miterlimit 4、visibility visible、opacity 1）。CSS
        级联画的笔色在这里看不见——def 记 src_only=True（差异明确记 reason，
        不把缺字段当"无墨"）。"""
        def _a(n):
            v = self._attr(attrs, n)
            return None if v is None else str(v).strip()
        geom = {}
        for _n in ("d", "points", "x", "y", "width", "height", "cx", "cy",
                   "r", "rx", "ry", "x1", "y1", "x2", "y2"):
            _v = _a(_n)
            if _v is not None:
                geom[_n] = _v
        _fill = _a("fill")
        return {"tag": tag, "geom": geom,
                "sw": _a("stroke-width") or "1",
                "stroke": _a("stroke") or "none",
                "fill": "black" if _fill is None else _fill,
                "cap": _a("stroke-linecap") or "butt",
                "join": _a("stroke-linejoin") or "miter",
                "miterlimit": _a("stroke-miterlimit") or "4",
                "dash": _a("stroke-dasharray") or "none",
                "display": _a("display") or "block",
                "visibility": _a("visibility") or "visible",
                "opacity": _a("opacity") or "1",
                "transform": _a("transform") or "none",
                "vector_effect": _a("vector-effect") or "none",
                "src_only": True}

    def _container_child_check(self, tag, attrs, lvl):
        """210 刀3A：容器直接子级准入（starttag 与 startendtag 共用）。
        lvl＝该元素入栈前的栈深——直接子级时恰等于容器自身栈深。允许：
        defs（其子树由 _defs_skip 整段跳过）、带 swim-link token 的 g、注释与
        纯空白文本；其余绘制元素与未声明 g 一律记 container_strays（tag、
        getpos、容器序号），由 gate 逐处报 E_LINK_DECL detail=container_stray。"""
        if not self._cont_depth:
            return
        _cd, _ci = self._cont_depth[-1]
        if self._defs_skip is not None and lvl >= self._defs_skip:
            return
        if lvl != _cd:
            return
        if tag == "defs":
            return
        if tag == "svg":
            return
        if tag == "g" and self._has_class(attrs, "swim-link"):
            return
        if tag not in _CONTAINER_STRAY_TAGS:
            # 非 SVG 墨迹载体（p／div／style／symbol 等）：浏览器里画不出几何，
            # 不记 stray（c2 foreign-content 既有件依赖此口径）。
            return
        self.container_strays.append((tag, self.getpos(), _ci))

    def _marker_def(self, attrs):
        """199 C0 补丁①：采集 <marker> 定义——id → 首个定义（同 id 重复取
        首个，与重复 d 属性的 E3 口径一致）。markerWidth/Height 缺失按 SVG
        规范默认 3；数值非法或 ≤0 记 None（引用它的声明判 marker_unresolved，
        fail closed——尺寸非法的 marker 不渲染，行为不可控）；markerUnits
        缺失或规范外值按规范默认 strokeWidth（仅 userSpaceOnUse 走绝对尺寸）。"""
        mid = self._attr(attrs, "id")
        if not mid or mid in self.markers:
            return

        def _num(raw, default):
            if raw is None:
                return default
            try:
                f = float(raw.strip())
            except (TypeError, ValueError):
                return None
            if f <= 0:
                return None
            return f

        units = (self._attr(attrs, "markerunits") or "").strip().lower()
        # 206 刀 4：定义扩采——refX/refY（缺省 0、可负、垃圾记 None 由消费侧
        # fail closed）、viewBox/overflow/orient 原文、子元素 path d 列表（内容
        # 墨迹 hull 估算；legacy 无浏览器 getBBox，按子 d 包住）。W/H 缺失走
        # SVG 默认 3、"px" 剥单位（P1 误伤修，与 _marker_num 同口径）。
        self.markers[mid] = {"w": _marker_num(self._attr(attrs, "markerwidth"), 3.0),
                             "h": _marker_num(self._attr(attrs, "markerheight"), 3.0),
                             "units": units,
                             "refx": _marker_ref_num(self._attr(attrs, "refx")),
                             "refy": _marker_ref_num(self._attr(attrs, "refy")),
                             "viewbox": self._attr(attrs, "viewbox"),
                             "par": self._attr(attrs, "preserveaspectratio"),
                             "overflow": (self._attr(attrs, "overflow") or "").strip().lower(),
                             "orient": (self._attr(attrs, "orient") or "").strip().lower(),
                             "children_d": [],
                             # 208 刀2：legacy 侧墨迹半宽——子元素 stroke-width
                             # 属性原文（纯源码解析无 computed style；无属性记
                             # None，消费侧按 0 不贡献半宽）。
                             "children_sw": [],
                             # 210 刀1：真实几何用的全字段子元素表（源码口径，
                             # src_only=True 标明无 computed 级联）。
                             "children": [],
                             "src_only": True}

    @staticmethod
    def _attr(attrs, name):
        for k, v in attrs:
            if k.lower() == name:
                return v
        return None

    def _has_class(self, attrs, token):
        return any(k.lower() == "class" and token in (v or "").split()
                   for k, v in attrs)

    def _collect(self, tag, attrs):
        """196（方案 B）：声明子树内元素采集，starttag 与 startendtag 共用。

        调用时机＝该元素**自身尚未入栈**（startendtag 本就不入栈），此时
        len(self.stack) 是父层栈深：等于 depth（声明 g 入栈后的栈深）⇒ 元素
        直接父就是该 g；大于 depth ⇒ 在更深层（嵌套 g 藏线，一律 stray——
        比「忽略」安全，195 N1）。path 取 d 用 _attr（重复 d 属性取第一个＝
        浏览器口径，E3，不得改 dict）；d 缺失或空不进 paths（走 no_path）。"""
        if self._open is None or self._open.get("depth") is None:
            return
        depth = self._open["depth"]
        lvl = len(self.stack)
        if lvl < depth:
            return
        if lvl == depth:
            if tag == "path":
                dv = self._attr(attrs, "d")
                if dv:
                    self._open["paths"].append((dv, list(attrs)))
            else:
                self._open["stray"].append((tag, self.getpos()))
        else:
            self._open["stray"].append((tag, self.getpos()))

    def handle_starttag(self, tag, attrs):
        # 208 刀3 簇E：计数先于 void 早退（<img onload> 等空元素也带事件属性）
        self._count_script_on(tag, attrs)
        if tag in _VOID_TAGS:
            return
        if tag == "marker":
            # 199 C0 补丁①：marker 定义文档级采集（defs 内/外都收）；<marker>
            # 自身照常走栈流程，此处只是额外记账，不影响声明子树判定。
            # 206 刀 4：开子元素 path d 记账窗口（仅新定义收集，重复 id 取首个）。
            self._marker_def(attrs)
            _mk_mid = self._attr(attrs, "id")
            self._mk_open = (_mk_mid if (_mk_mid and _mk_mid in self.markers)
                             else None)
        elif self._mk_open is not None and tag == "path":
            # 206 刀 4：marker 子元素 path d——legacy 侧墨迹 hull 估算用。
            # 208 刀2：同时收 stroke-width 属性原文（legacy 墨迹半宽）。
            _mk_d = self._attr(attrs, "d")
            if _mk_d:
                self.markers[self._mk_open]["children_d"].append(_mk_d)
            self.markers[self._mk_open]["children_sw"].append(
                self._attr(attrs, "stroke-width"))
        # 210 刀1：marker **直接子级**全字段采集（任意 tag；嵌套 g/image/text
        # 等由几何引擎报 unresolved，不当"无墨"放过）。
        if (self._mk_open is not None and self._mk_depth is not None
                and len(self.stack) == self._mk_depth):
            self.markers[self._mk_open]["children"].append(
                self._mk_child_dict(tag, attrs))
        in_links = self.stack[-1][1] if self.stack else 0
        if self._has_class(attrs, "swim-links"):
            in_links += 1
            if self.container is None:
                self.container = {"start_pos": self.getpos(),
                                  "attrs": list(attrs)}
            # 204 P1-②：全部容器入表（首个仍是 self.container，兼容旧消费）
            self.containers.append({"start_pos": self.getpos(),
                                    "attrs": list(attrs)})
        is_link = bool(in_links) and self._has_class(attrs, "swim-link")
        if is_link:
            if self._open is not None:
                raise ValueError("E_LINK_DECL detail=nesting：.swim-link 不允许嵌套")
            self._open = {"from": self._attr(attrs, "data-from"),
                          "to": self._attr(attrs, "data-to"),
                          "kind": self._attr(attrs, "data-kind"),
                          "attrs": list(attrs),
                          "start_pos": self.getpos(),
                          "paths": [], "stray": [], "depth": None}
        if self._open is not None and not is_link:
            # 196：本元素作为「声明子树内元素」采集（自身尚未入栈；g.swim-link
            # 自身在 is_link 分支建 _open、不判成自己的 stray，depth 在 append
            # 后立即设定——E1）。
            self._collect(tag, attrs)
        self.stack.append((tag, in_links, is_link))
        if is_link:
            self._open["depth"] = len(self.stack)
        if tag == "marker" and self._mk_open is not None:
            # 210 刀1：marker 自身入栈后的栈深——直接子级的父深恰等于它。
            self._mk_depth = len(self.stack)
        # 210 刀3A：容器层准入记账——容器自身记 (栈深, 序号)；直接子级做白名单
        # 检查；直接子级 defs 入栈后置 _defs_skip（其子树整段不算 stray）。
        if self._has_class(attrs, "swim-links"):
            self._container_child_check(tag, attrs, len(self.stack) - 1)
            self._cont_depth.append((len(self.stack), len(self.containers) - 1))
        elif tag == "svg" and self._cont_depth:
            # 210 刀3A：嵌套 svg＝视图载体——自身不记 stray，作为子容器继承
            # 外层序号继续准入（其直接子级照常判，防 svg 套壳藏裸 path）。
            self._container_child_check(tag, attrs, len(self.stack) - 1)
            self._cont_depth.append((len(self.stack), self._cont_depth[-1][1]))
        else:
            self._container_child_check(tag, attrs, len(self.stack) - 1)
            if (tag == "defs" and self._cont_depth
                    and self._defs_skip is None):
                self._defs_skip = len(self.stack)
        dn = self._attr(attrs, "data-node")
        if dn:
            self.node_ids.append(dn)

    def handle_startendtag(self, tag, attrs):
        # 208 刀3 簇E：计数同收自闭合元素
        self._count_script_on(tag, attrs)
        # 186（P0）：自闭合 .swim-link 采集——自闭合 g 不压栈、不置 _open，只标记
        # （185 裁定 1：自闭合语义上不可能携带 path，确定性畸形，由
        # _parse_swim_decls 统一明拒 E_LINK_DECL detail=self_closing）。
        # 196（方案 B，E2 硬前提）：自闭合元素不压栈、直接 _collect——正件 path
        # 就是 <path .../> 形态，必须经此收进 paths；自闭合非 path 直接父为 g →
        # stray；自闭合 g.swim-link 在 self_closing 记账之外也进外层 _open 的
        # stray（若外层声明未闭合——畸形双红，fail closed 更全）。
        if tag == "marker":
            self._marker_def(attrs)
        elif self._mk_open is not None and tag == "path":
            # 206 刀 4：自闭合 path 同样进 marker 子元素 d 记账。
            # 208 刀2：stroke-width 属性同收（legacy 墨迹半宽）。
            _mk_d = self._attr(attrs, "d")
            if _mk_d:
                self.markers[self._mk_open]["children_d"].append(_mk_d)
            self.markers[self._mk_open]["children_sw"].append(
                self._attr(attrs, "stroke-width"))
        dn = self._attr(attrs, "data-node")
        if dn:
            self.node_ids.append(dn)
        # 210 刀1：自闭合的 marker 直接子级同采（父栈深＝len(stack)）。
        if (self._mk_open is not None and self._mk_depth is not None
                and len(self.stack) == self._mk_depth):
            self.markers[self._mk_open]["children"].append(
                self._mk_child_dict(tag, attrs))
        if self._has_class(attrs, "swim-link"):
            self.self_closing.append((tag, self.getpos()))
        # 210 刀3A：自闭合元素同路准入检查（不压栈，父栈深＝lvl）。
        self._container_child_check(tag, attrs, len(self.stack))
        self._collect(tag, attrs)

    def handle_endtag(self, tag):
        if tag in _VOID_TAGS:
            return
        if tag == "marker":
            # 206 刀 4：关子元素 path d 记账窗口
            self._mk_open = None
            self._mk_depth = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                closing = self.stack[i:]
                del self.stack[i:]
                for _t, _inl, isl in closing:
                    if isl and self._open is not None:
                        self._open["end_pos"] = self.getpos()
                        self.links.append(self._open)
                        self._open = None
                break
        # 210 刀3A：容器栈与 defs 跳过窗口随栈深回落（隐式闭合也收）。
        while self._cont_depth and self._cont_depth[-1][0] > len(self.stack):
            self._cont_depth.pop()
        if self._defs_skip is not None and len(self.stack) < self._defs_skip:
            self._defs_skip = None

    def finish(self):
        self.close()
        if self._open is not None:
            raise ValueError("E_LINK_DECL detail=unclosed：.swim-link 有始无终")


def _parse_swim_decls(src):
    """154 单 B：解析声明并换算源码绝对偏移（getpos 行号 → \\n 行起点表）。
    返回 (links, node_ids, container, markers)；links 每条含 from／to／kind／
    attrs／start／end_tag_start，196（方案 B）起另含 paths（(d, attrs) 列表，
    直接子级、d 非空的 <path>）与 stray（(tag, getpos) 列表，子树内非 path
    直接子级与更深的一切元素）；container 为首个 svg.swim-links 容器
    （{"start": 绝对偏移, "attrs": 原始 attrs}，无容器时 None）——data-link-count
    写回与 gate 比对用；markers 为 199 C0 的文档级 marker 尺寸表
    （id → {"w","h","units"}，非法尺寸记 None），供 gate 端点保守盒外扩。
    210 刀3A：末位再带 container_strays（容器直接子级的未声明绘制元素，
    (tag, getpos, 容器序号) 列表）——准入层 fail closed 由 gate 接红。"""
    p = _SwimLinkParser()
    try:
        p.feed(src)
        p.finish()
    except ValueError:
        raise
    except Exception as e:
        raise ValueError("E_LINK_DECL detail=parse：连接声明解析异常（%s：%s）"
                         % (type(e).__name__, e))
    # 186（P0）：自闭合 .swim-link fail closed（185 裁定 1）——自闭合语义上
    # 不可能携带 <path>，明拒给最精确的改错信号；link_main 与 gate 都经本函数，
    # 此一处抛错两侧自动判红（link_main try/except 转 rc=2；gate rf("link.decl")
    # 转红），无需两处重复加判断。
    if p.self_closing:
        raise ValueError("E_LINK_DECL detail=self_closing：.swim-link 不得自闭合，"
                         "必须开闭并内含 <path>（共 %d 处）" % len(p.self_closing))
    starts = [0]
    pos = src.find("\n")
    while pos >= 0:
        starts.append(pos + 1)
        pos = src.find("\n", pos + 1)
    links = []
    for lk in p.links:
        ln, off = lk["start_pos"]
        eln, eoff = lk["end_pos"]
        if not (1 <= ln <= len(starts) and 1 <= eln <= len(starts)):
            raise ValueError("E_LINK_DECL detail=position：getpos 越出行表（%r／%r）"
                             % (lk["start_pos"], lk["end_pos"]))
        links.append({"from": lk["from"], "to": lk["to"], "kind": lk["kind"],
                      "attrs": lk["attrs"], "start": starts[ln - 1] + off,
                      "end_tag_start": starts[eln - 1] + eoff,
                      "paths": lk["paths"], "stray": lk["stray"]})
    container = None
    if p.container is not None:
        cln, coff = p.container["start_pos"]
        if 1 <= cln <= len(starts):
            container = {"start": starts[cln - 1] + coff,
                         "attrs": p.container["attrs"]}
    # 204 P1-②：全部容器（文档序；首个与 container 同值）——gate 对平
    # data-link-count 时遍历全部，不再只核首个（次容器藏计数差即漏）。
    containers = []
    for _c in p.containers:
        _cln, _coff = _c["start_pos"]
        if 1 <= _cln <= len(starts):
            containers.append({"start": starts[_cln - 1] + _coff,
                               "attrs": _c["attrs"]})
    # 208 刀3 簇E：第 6/7 元＝源码侧同源计数（script 数、on* 属性数）——
    # 与 LINK 声明解析同一次 HTMLParser 通道产出，注释/script/style 内假
    # 标签天然不计（正则剥注释会被各种注释形状打败）。
    # 210 刀3A：第 8 元＝容器直接子级的未声明绘制元素
    # （(tag, getpos, 容器序号) 列表；defs／g.swim-link／空白之外一律记）。
    return (links, p.node_ids, container, p.markers, containers,
            p.script_count, p.on_attr_count, p.container_strays)


# ══ 210 刀3D（209 簇D，P0 fail-open）：子文档语义旁路扫描 ══
# 旧实现 `_b_subdoc` 对原始 src 做**连续字面**正则——srcdoc 里把 class 写成
# `swim-&#x6c;inks`（实体拆词）、二次转义 `&amp;#x6c;`、大小写混写都能绕过，
# 嵌套 srcdoc 更看不见。改为 HTMLParser 语义扫描：convert_charrefs=True 让
# 属性值里的实体在**解析层**自动解码，srcdoc 文本再作为一层 HTML 交给同一
# 通道递归解析（限深 3）——不靠补实体表。
_MK_SUBDOC_MAX_DEPTH = 3


class _SubdocScanParser(HTMLParser):
    """210 刀3D：单层 HTML 文本的子文档面扫描。

    - 真元素才算：注释/script/style/纯文本里的 iframe、swim-link 字样不进
      任何分支（HTMLParser 语义天然隔离）。
    - iframe/frame 的外部 src、object 的外部 data → 记录 hits（内容不可见，
      fail closed）；srcdoc 值（已由 convert_charrefs 解码一层）存
      self.srcdocs 交外层递归。
    - 本层的连接语义（任一元素 class token 含 swim-links／swim-link）记
      self.has_links——只对 srcdoc 内层判，父文档自身的连接声明确认用到。
    """

    def __init__(self, depth=0):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.depth = depth
        self.hits = []
        self.srcdocs = []
        self.has_links = False

    def _class_links(self, attrs):
        for k, v in attrs:
            if (k or "").lower() == "class":
                _toks = (v or "").lower().split()
                if "swim-links" in _toks or "swim-link" in _toks:
                    return True
        return False

    def _check(self, tag, attrs):
        _a = {}
        for k, v in attrs:
            _a[(k or "").lower()] = v
        if self._class_links(attrs):
            self.has_links = True
        _srd = _a.get("srcdoc")
        if tag in ("iframe", "frame", "object") or _srd is not None:
            if _srd is not None:
                # srcdoc 优先（HTML 语义：srcdoc 在场时 src 只是不生效的旧值）
                self.srcdocs.append(str(_srd))
            elif tag in ("iframe", "frame"):
                _srcv = str(_a.get("src") or "").strip()
                if _srcv:
                    self.hits.append(("external_src",
                                      "<%s src=%r>" % (tag, _srcv[:120])))
            elif tag == "object":
                _dat = str(_a.get("data") or "").strip()
                if _dat:
                    self.hits.append(("external_data",
                                      "<object data=%r>" % (_dat[:120],)))

    def handle_starttag(self, tag, attrs):
        self._check(tag, attrs)

    def handle_startendtag(self, tag, attrs):
        self._check(tag, attrs)


def _scan_subdoc_semantics(src):
    """210 刀3D：返回 (found, detail)——found=True 即 gate 判 subdocument 红。

    判定面（工单 §四.3）：
    - srcdoc 子树（实体解码后）含 svg.swim-links 或 g.swim-link → 红；
    - 静态 srcdoc 解码后无连接语义 → 不红（正例必须有）；
    - iframe/frame 的外部 src、object 的外部 data → 一律红（内容不可见）；
    - 嵌套超限深、解析异常或无法确定 → 红（fail closed）；
    - 纯文本/注释/script/style 里的字样 → 不算真元素，不触发。
    """

    def _walk(text, depth, own_layer):
        p = _SubdocScanParser(depth)
        try:
            p.feed(text)
            p.close()
        except Exception as e:
            return ("parse", "子文档语义解析异常（%s：%s）"
                    % (type(e).__name__, e))
        if own_layer and p.has_links:
            return ("links", "srcdoc 解码后含 svg.swim-links／g.swim-link"
                    "（第 %d 层）" % depth)
        if p.hits:
            return p.hits[0]
        for _srd in p.srcdocs:
            if depth + 1 > _MK_SUBDOC_MAX_DEPTH:
                return ("depth", "嵌套 srcdoc 超过限深 %d" % _MK_SUBDOC_MAX_DEPTH)
            _r = _walk(_srd, depth + 1, True)
            if _r is not None:
                return _r
        return None

    _r = _walk(src, 0, False)
    if _r is None:
        return False, None
    return True, "%s（%s）" % (_r[1], _r[0]) if isinstance(_r, tuple) else str(_r)


# 210 刀3A：容器直接子级里算「未声明绘制元素」的标签集——工单 §三.2 列出的
# 绘制元素全集（小写，HTMLParser tag 口径）。不在本集里的标签（p／div／style
# 等非 SVG 墨迹载体）不记 stray：浏览器在 foreign content 里遇到 HTML 标签会
# 结束 SVG 子树、根本画不出几何；嵌套 <svg> 是视图载体，按子容器继续准入
# （其直接子级照本集判，防"svg 套壳藏裸 path"）。
_CONTAINER_STRAY_TAGS = frozenset((
    "path", "line", "polyline", "polygon", "rect", "circle", "ellipse",
    "use", "image", "text", "foreignobject", "foreign-object",
    # 210 刀3A：未带 swim-link token 的 g 套壳＝藏线容器（工单 §三.2 明列），
    # 带 token 的 g 在 `_container_child_check` 里已先放行。
    "g"))


def _link_rebuild_element(lk, d, sig):
    """154 单 B：只替换对应 .swim-link span——start tag 保留原属性与顺序
    （data-link-sig 置尾、旧值替换），子节点整体换成本次 <path/>，end tag 固定 </g>。
    输出只由（原属性, d, sig）决定 → 幂等。"""
    parts = []
    for k, v in lk["attrs"]:
        if k.lower() == "data-link-sig":
            continue
        if v is None:
            parts.append(k)
        else:
            parts.append('%s="%s"' % (k, v.replace('"', "&quot;")))
    parts.append('data-link-sig="%s"' % sig)
    start_tag = "<g " + " ".join(parts) + ">"
    if lk["kind"] == "parallel":
        path = ('<path d="%s" fill="none" marker-start="url(#%s)" marker-end="url(#%s)"/>'
                % (d, _LINK_MARKER_ID, _LINK_MARKER_ID))
    else:
        path = '<path d="%s" fill="none" marker-end="url(#%s)"/>' % (d, _LINK_MARKER_ID)
    return start_tag + path + "</g>"


def _link_path_d(segs, ox=0.0, oy=0.0):
    """segments → path d（M/L 串，坐标 _link_num 格式；零长度段并掉）。
    GEOM 是视口坐标，而 .swim-links 的用户坐标原点在 .lanes 盒左上
    （position:relative＋inset:0），落 d 前必须平移（ox,oy）＝lanes 左上角。"""
    pts = []
    for (x0, y0, x1, y1) in segs:
        if not pts:
            pts.append((x0 - ox, y0 - oy))
        pts.append((x1 - ox, y1 - oy))
    out = []
    for p in pts:
        if not out or p != out[-1]:
            out.append(p)
    if len(out) < 2:
        return None
    return ("M %s %s" % (_link_num(out[0][0]), _link_num(out[0][1]))
            + "".join(" L %s %s" % (_link_num(x), _link_num(y)) for (x, y) in out[1:]))


def _route_one(A, B, geom, placed_v, placed_h):
    """154 单 B 2B/2C：对一条已解析声明布线。几何只来自同份 GEOM。
    返回 (segments, meta)；无路返回 (None, 原因串)。
    形状（正交折线，≤4 段，不做自由曲线）：
      同列／相邻列＝3 段（卡边→沟槽→竖直穿行→卡边，竖直段全在列间沟槽）；
      跨 ≥2 列＝4 段（卡边→沟槽→竖直到贴 B 的道分隔线→沿分隔线横穿→从 B 上／下边入）。
    避卡只对"沟槽竖直段／分隔线水平段"做（4px×≤3；分隔线先 y 分层、沟槽走 x 偏移）；
    卡内 padding 短横／入卡短竖天然在留白区，不参与避卡。"""
    lanes = geom.get("lanes") or {}
    if not (lanes.get("width") and lanes.get("height")):
        return None, "页面没有可测的 .lanes 泳道容器"
    # GEOM 的 lanes 契约是 {left, top, width, height}（§任务 1A）；right/bottom 现算。
    l_left, l_top = lanes["left"], lanes["top"]
    l_right = lanes["left"] + lanes["width"]
    l_bottom = lanes["top"] + lanes["height"]
    nodes = geom.get("nodes") or []
    col_x_all = geom.get("col_x") or []
    lane_y_all = geom.get("lane_y") or []

    def in_band_x(x):
        return (l_left + _LINK_EDGE_MARGIN <= x
                <= l_right - _LINK_EDGE_MARGIN)

    def in_band_y(y):
        return (l_top + _LINK_EDGE_MARGIN <= y
                <= l_bottom - _LINK_EDGE_MARGIN)

    col_x = sorted(x for x in col_x_all if in_band_x(x))
    lane_y = sorted(y for y in lane_y_all if in_band_y(y))
    ay = (A["top"] + A["bottom"]) / 2.0
    by = (B["top"] + B["bottom"]) / 2.0
    bx = (B["left"] + B["right"]) / 2.0
    a_col, b_col = A.get("col_idx", -1), B.get("col_idx", -1)
    a_lane, b_lane = A.get("lane_idx", -1), B.get("lane_idx", -1)
    if min(a_col, b_col, a_lane, b_lane) < 0:
        return None, "端点卡不在 .lanes＞.lane＞.cells＞.lcell 结构内（lane／col 索引缺失）"
    going_right = b_col > a_col
    same_col = a_col == b_col
    cross_col = abs(a_col - b_col)
    same_lane = a_lane == b_lane

    right_of_a = [x for x in col_x if x > A["right"] + 1.0]
    left_of_a = [x for x in col_x if x < A["left"] - 1.0]
    if same_col:
        side = "right" if right_of_a else ("left" if left_of_a else None)
        if side is None:
            return None, "无候选沟槽（同列两侧列边界都被 .lanes ≥8px 边界带滤空）"
        x1 = min(right_of_a) if side == "right" else max(left_of_a)
        exit_x = A["right"] if side == "right" else A["left"]
        enter_x = B["right"] if side == "right" else B["left"]
    elif going_right:
        if not right_of_a:
            return None, "无候选沟槽（A 右侧列边界被 .lanes ≥8px 边界带滤空）"
        x1 = min(right_of_a)
        exit_x = A["right"]
        enter_x = B["left"]
    else:
        if not left_of_a:
            return None, "无候选沟槽（A 左侧列边界被 .lanes ≥8px 边界带滤空）"
        x1 = max(left_of_a)
        exit_x = A["left"]
        enter_x = B["right"]

    y_ch = None
    if cross_col >= 2:
        # y_ch：贴 B 一侧的道分隔线；同 lane 用本 lane 上／下边界，按实测留白取宽的一侧。
        if same_lane:
            lane_nodes = [n for n in nodes if n.get("lane_idx") == a_lane]
            tops = [y for y in lane_y_all if y <= A["top"] + 2.0]
            bots = [y for y in lane_y_all if y >= A["bottom"] - 2.0]
            lane_top = max(tops) if tops else None
            lane_bottom = min(bots) if bots else None
            if lane_top is None or lane_bottom is None:
                return None, "本 lane 的上下边界不在 lane_y 里（泳道结构不完整）"
            c_top = ((min(n["top"] for n in lane_nodes) - lane_top)
                     if lane_nodes else 0.0)
            c_bot = ((lane_bottom - max(n["bottom"] for n in lane_nodes))
                     if lane_nodes else 0.0)
            y_ch = lane_top if c_top >= c_bot else lane_bottom
            if not in_band_y(y_ch):
                y_ch = lane_bottom if y_ch == lane_top else lane_top
                if not in_band_y(y_ch):
                    return None, ("本 lane 上下边界都距 .lanes 边界不足 %gpx，"
                                  "无分隔线可走" % _LINK_EDGE_MARGIN)
        else:
            if b_lane > a_lane:
                cands = [y for y in lane_y_all if y <= B["top"] + 2.0]
                y_ch = max(cands) if cands else None
            else:
                cands = [y for y in lane_y_all if y >= B["bottom"] - 2.0]
                y_ch = min(cands) if cands else None
            if y_ch is None or not in_band_y(y_ch):
                return None, "无可用道分隔线（B 一侧道边界被 .lanes ≥8px 边界带滤空）"

    def _place_v(base_x, y0, y1):
        """沟槽竖直段选位：x 向偏移（最后一级），返回 (x, dx)。"""
        lo, hi = (y0, y1) if y0 <= y1 else (y1, y0)
        for dx in _LINK_OFFSETS:
            xc = base_x + dx
            if not in_band_x(xc):
                continue
            clash = False
            for (xp, plo, phi) in placed_v:
                if (abs(xc - xp) < _LINK_GAP and plo < hi + 2.0 and lo < phi + 2.0):
                    clash = True
                    break
            if not clash:
                placed_v.append((xc, lo, hi))
                return xc, dx
        return None, None

    def _place_h(base_y, x0, x1_):
        """分隔线水平段选位：先 y 分层（2C y 优先），返回 (y, dy, clearance)。"""
        lo_x, hi_x = (x0, x1_) if x0 <= x1_ else (x1_, x0)
        lo_x += 2.0
        hi_x -= 2.0
        above = below = None
        for n in nodes:
            if n["right"] <= lo_x or n["left"] >= hi_x:
                continue
            if n["bottom"] <= base_y + 0.5:
                above = n["bottom"] if above is None else max(above, n["bottom"])
            if n["top"] >= base_y - 0.5:
                below = n["top"] if below is None else min(below, n["top"])
        clr = {"clearance_above_px": (None if above is None
                                      else round(base_y - above, 1)),
               "clearance_below_px": (None if below is None
                                      else round(below - base_y, 1))}
        for dy in _LINK_OFFSETS:
            yc = base_y + dy
            if not in_band_y(yc):
                continue
            if above is not None and yc <= above + _LINK_BAND_PAD:
                continue
            if below is not None and yc >= below - _LINK_BAND_PAD:
                continue
            clash = False
            for (yp, plo, phi) in placed_h:
                if (abs(yc - yp) < _LINK_GAP and plo < hi_x + 2.0
                        and lo_x < phi + 2.0):
                    clash = True
                    break
            if not clash:
                placed_h.append((yc, lo_x, hi_x))
                return yc, dy, clr
        return None, None, clr

    meta = {"x_channel": None, "x_offset": 0, "y_channel": None, "y_offset": 0,
            "y_channel_base": None, "clearance": None}
    if cross_col <= 1:
        yc1, dxv = _place_v(x1, ay, by)
        if yc1 is None:
            return None, "槽占满：出线沟槽 4px×3 次偏移内全部与已落线冲突"
        segs = [(exit_x, ay, yc1, ay), (yc1, ay, yc1, by), (yc1, by, enter_x, by)]
        meta["x_channel"] = yc1
        meta["x_offset"] = dxv
    else:
        # 226 P2-01：_place_h 失败时撤销本线已占的 placed_v 占位，不污染后续线选位。
        len_v_before = len(placed_v)
        yc1, dxv = _place_v(x1, ay, y_ch)
        if yc1 is None:
            return None, "槽占满：出线沟槽 4px×3 次偏移内全部与已落线冲突"
        ycr, dyh, clr = _place_h(y_ch, yc1, bx)
        meta["y_channel_base"] = y_ch
        if ycr is None:
            del placed_v[len_v_before:]
            return None, ("槽占满：道分隔线 4px×3 次偏移内全部与已落线／卡片留白冲突"
                          "（实测留白 above=%s below=%s）"
                          % (clr.get("clearance_above_px"), clr.get("clearance_below_px")))
        enter_y = B["top"] if ycr <= by else B["bottom"]
        segs = [(exit_x, ay, yc1, ay),
                (yc1, ay, yc1, ycr),
                (yc1, ycr, bx, ycr),
                (bx, ycr, bx, enter_y)]
        meta["x_channel"] = yc1
        meta["x_offset"] = dxv
        meta["y_channel"] = ycr
        meta["y_offset"] = dyh
        meta["clearance"] = clr
    return segs, meta


def _link_crowding(meta):
    """#23 拥挤提示：只给判定与话术，不改坐标、不改 rc、不阻断 --apply。

    判据（任一命中）：1) |x_offset|／|y_offset| >= 8px——x 向单槽共 7 档
    （0／±4／±8／±12），第 4 条起就在 ±8 以上；2) 水平段距上下卡 <6px
    （线宽 3px＋安全间隙 2px＋1px 余量；正常件实测 ≥12px）。
    返回 (是否偏挤, 原因列表)。
    """
    reasons = []
    xo = meta.get("x_offset") or 0
    yo = meta.get("y_offset") or 0
    if abs(xo) >= _LINK_CROWD_OFFSET:
        reasons.append("出线沟槽 x 向偏移 %+dpx（同槽已挤 4 条以上）" % xo)
    if abs(yo) >= _LINK_CROWD_OFFSET:
        reasons.append("道分隔线 y 向分层 %+dpx（同带已挤 4 条以上）" % yo)
    clr = meta.get("clearance") or {}
    for key, side in (("clearance_above_px", "上"), ("clearance_below_px", "下")):
        v = clr.get(key)
        if v is not None and v < _LINK_CROWD_CLEARANCE:
            reasons.append("水平段距%s侧卡仅 %gpx（建议 ≥%g）"
                           % (side, v, _LINK_CROWD_CLEARANCE))
    return (bool(reasons), reasons)


def _lane_who_names(src):
    """#7-D⑦：按文档序取每道 .who 的角色名（<small> 前文本，去标签去首尾空白）。
    只读提取，供 same_col 候选带道名；不参与 rc／fails／gate。"""
    names = []
    for m in re.finditer(r'<div class="who">(.*?)<small>', src, re.S):
        txt = re.sub(r"<[^>]+>", "", m.group(1))
        names.append(" ".join(txt.split()))
    return names

def _same_col_candidates(nodes, decls, lane_names=None):
    """#15：同列相邻（列内有节点的格子按道序相邻成对）、且未被任何 .swim-link
    声明覆盖的节点对——advisory 提示，不参与 rc／fails／gate。"""
    covered = set()
    for d in decls:
        covered.add((d["from"], d["to"]))
        covered.add((d["to"], d["from"]))
    by_col = {}
    for n in nodes:
        li, ci = n.get("lane_idx", -1), n.get("col_idx", -1)
        if li < 0 or ci < 0:
            continue
        by_col.setdefault(ci, []).append((li, n["id"]))
    out = []
    for ci in sorted(by_col):
        seq = sorted(by_col[ci])
        for (l1, id1), (l2, id2) in zip(seq, seq[1:]):
            if (id1, id2) in covered:
                continue
            out.append({"from": id1, "to": id2, "col": ci,
                        "lane_from": l1, "lane_to": l2,
                        "suggest_kind": "parallel",
                        "kind_hint": "同列异道：单箭头=handoff（仅向下），"
                                     "双箭头=parallel；候选默认按 parallel",
                        "lane_from_name": (lane_names[l1]
                                           if lane_names and l1 < len(lane_names) else None),
                        "lane_to_name": (lane_names[l2]
                                         if lane_names and l2 < len(lane_names) else None)})
    return out


def _link_kind_expected(a_lane, b_lane, a_col, b_col, kind):
    """#29 P2-G：与 gate link.kind 同源（L7015-7040 口径）。返回 None=声明合法，
    否则返回 (码, 说明)：先 REDUNDANT 后 MISMATCH，合取式互斥完备。"""
    same_lane = a_lane == b_lane
    fwd = b_col > a_col
    same_col = a_col == b_col
    if same_lane and fwd:
        return ("E_LINK_KIND_REDUNDANT",
                "同 lane 且 to.col>from.col（列序已隐含）——修法删线，不是改 kind")
    if kind == "handoff":
        # 3A O-2：异 lane 且（跨列向前 或 同列向下）合法；同列向上仍不合法。
        why = None
        if same_lane:
            why = "同 lane"
        elif not (fwd or (same_col and b_lane > a_lane)):
            why = "同列向上" if same_col else "跨列后退"
        if why:
            return ("E_LINK_KIND_MISMATCH",
                    "声明 handoff 但 %s（须异 lane，且跨列向前或同列向下）" % why)
    elif kind == "parallel":
        if a_col != b_col or same_lane:
            return ("E_LINK_KIND_MISMATCH",
                    "声明 parallel 但 %s（须同 col 且异 lane）"
                    % ("跨列" if a_col != b_col else "同 lane"))
    elif kind == "back":
        if b_col >= a_col:
            return ("E_LINK_KIND_MISMATCH",
                    "声明 back 但 to.col≥from.col（指向更晚或同列阶段）")
    return None


def link_main(html, apply=False, edge=None, width=2400, workdir=None, report=None,
              redact=False, no_ascii=False):
    """154 单 B：link——解析声明→GEOM→确定性串行布线→避卡→--apply 原子写回。
    四条硬约束（151 §4.4／K2）：①默认只算不写；②幂等（连跑两次字节相等）；
    ③原子写照 _write_report 范式（mkstemp→write/flush/fsync→os.replace，失败保留旧件）；
    ④禁全文正则——重新解析声明、按 getpos 定位只替换对应 .swim-link span。
    写回用 UTF-8 无 BOM 原字节落盘（read rb→decode→改 span→encode，行尾随原文件）。
    有 no_route 时 fail closed：一个字节不写、rc=1、报告全量给出，不留半成品。"""

    # #33 刀 C：本函数 stderr 失败对象统一出口——redact=True 时过 _redact_report 再打印（样板＝刀 M 的 _emit_fail）
    def _emit_fail(obj):
        if redact:
            obj = _redact_report(obj, _workdir_path(workdir))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
    if report:
        hit = _output_alias_hit([("report", os.path.abspath(report))],
                                [("html", os.path.abspath(html))],
                                redact=redact, workdir=workdir)
        if hit:
            return _alias_refuse(hit)
    try:
        raw = _read_bytes(html)
    except OSError as e:
        _emit_fail({"ok": False, "error": "HTML 读取失败：%s" % e})
        return 2
    try:
        src = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        _emit_fail({"ok": False,
                          "error": "E_LINK_DECL detail=encoding：HTML 不是 UTF-8（%s）" % e})
        return 2
    before_sha = hashlib.sha256(raw).hexdigest()
    apath = os.path.abspath(html)

    try:
        decls, node_ids, container, _markers, _containers, _sc, _ec, _cstrays = \
            _parse_swim_decls(src)
    except ValueError as e:
        _emit_fail({"ok": False, "error": str(e)})
        return 2
    if not decls:
        # 158：无连接跳过＝全成功（rc 0／status ok），摘要 0/0。
        result = {"ok": True, "status": "ok",
                  "file": os.path.basename(html),
                  "edge_version": _edge_version(edge),
                  "workdir": _resolve_workdir(workdir),
                  "applied": False, "before_sha256": before_sha,
                  "after_sha256": None, "links": [], "no_route": [],
                  "routable": 0, "blocked": 0,
                  "crowding": [], "crowding_count": 0,
                  "same_col": [], "same_col_count": 0,
                  "note": "未发现声明式连接（无 .swim-link），跳过；旧件行为不变"}
        if redact:
            result = _redact_report(result, _resolve_workdir(workdir))
        rrc = _write_report(report, result, redact=redact, workdir=workdir)
        if rrc == 2:
            return 2
        print(json.dumps(result, ensure_ascii=not no_ascii))
        return 0

    for lk in decls:
        if lk["kind"] not in _LINK_KINDS:
            _emit_fail({"ok": False,
                              "error": "E_LINK_DECL detail=kind：data-kind 必须是 "
                                       "handoff／back／parallel（实为 %r）" % (lk["kind"],)})
            return 2
        if not lk["from"] or not lk["to"]:
            _emit_fail({"ok": False,
                              "error": "E_LINK_DECL detail=ref：.swim-link 缺 data-from／data-to"})
            return 2
        if lk["from"] == lk["to"]:
            _emit_fail({"ok": False,
                              "error": "E_LINK_BAD_REF detail=self_loop：「%s」→「%s」"
                                       "（data-from 与 data-to 相同，自环不布线）"
                                       % (lk["from"], lk["to"])})
            return 2
    dup = sorted({nid for nid in set(node_ids) if node_ids.count(nid) > 1})
    if dup:
        _emit_fail({"ok": False,
                          "error": "E_LINK_DUP_NODE：data-node 全图必须唯一，重名：%s"
                                   "（重名会连错卡）" % "、".join(dup)})
        return 2
    spans = sorted(decls, key=lambda d: d["start"])
    for a, b in zip(spans, spans[1:]):
        a_end = src.index(">", a["end_tag_start"]) + 1
        if b["start"] < a_end:
            _emit_fail({"ok": False,
                              "error": "E_LINK_DECL detail=overlap：.swim-link span 重叠"
                                       "（%d..%d 与 %d..%d）" % (a["start"], a_end,
                                                                b["start"], b["start"])})
            return 2

    # 160 P0：report 预检前置（对齐 render_main P0-04 的预检思路）——目录／父目录／
    # 只读三种可预见失败都在 Edge 启动与任何写动作之前挡住，HTML 一字节不动。
    report_abs = None
    if report:
        report_abs = os.path.abspath(report)
        if os.path.isdir(report_abs):
            _emit_fail({"ok": False,
                              "error": "report 目标是个目录：" + report_abs})
            return 2
        if not os.path.isdir(os.path.dirname(report_abs) or "."):
            _emit_fail({"ok": False,
                              "error": "report 父目录不存在："
                                       + (os.path.dirname(report_abs) or ".")})
            return 2
        if _target_readonly(report_abs):
            _emit_fail({"ok": False,
                              "error": "report 目标只读：" + report_abs})
            return 2

    try:
        snap = _visible_dom_snapshot(html, edge=edge, workdir=workdir, width=width)
    except (Exception, SystemExit) as e:
        _emit_fail({"ok": False, "error": str(e)})
        return 2
    geom = snap.get("geom") or {}
    node_map = {}
    for n in (geom.get("nodes") or []):
        node_map[n["id"]] = n
    for lk in decls:
        for endk in ("from", "to"):
            if lk[endk] not in node_map:
                _emit_fail({"ok": False,
                                  "error": "E_LINK_BAD_REF detail=missing：%s 指向的 "
                                           "data-node「%s」不在 GEOM 里（无 .lanes？"
                                           "display:none？拼错？）" % (endk, lk[endk])})
                return 2

    same_col = _same_col_candidates(geom.get("nodes") or [], decls,
                                    _lane_who_names(src))
    placed_v, placed_h = [], []
    links_report, no_route, edits = [], [], []
    kind_notes = []
    for lk in decls:
        A, B = node_map[lk["from"]], node_map[lk["to"]]
        sig = _link_sig(lk["from"], lk["to"], lk["kind"])
        entry = {"from": lk["from"], "to": lk["to"], "kind": lk["kind"], "sig": sig}
        # 0.8.1 B4：节点人话名——取 geomData label，取不到回退 data-node id（不编造）；
        # from/to/kind/sig 原字段一律保留，路由与 crowding 算法零变化。
        from_label = A.get("label") or lk["from"]
        to_label = B.get("label") or lk["to"]
        human = "「%s」→「%s」（%s）" % (from_label, to_label, lk["kind"])
        entry["from_label"] = from_label
        entry["to_label"] = to_label
        entry["human"] = human
        segs, meta = _route_one(A, B, geom, placed_v, placed_h)
        if segs is None:
            entry["routed"] = False
            entry["reason"] = meta
            entry["hint"] = (human + "无路可走：%s。建议：把两节点放近到相邻列／"
                             "相邻道，或拆图、减卡、调留白后重跑 link" % (meta,))
            no_route.append(entry)
            links_report.append(entry)
            continue
        d = _link_path_d(segs, (geom.get("lanes") or {}).get("left") or 0.0,
                         (geom.get("lanes") or {}).get("top") or 0.0)
        if not d:
            no_route.append(dict(entry, routed=False,
                                 reason="折线退化（端点重合），无 path 可写"))
            links_report.append(entry)
            continue
        entry["routed"] = True
        entry["path"] = d
        _al, _bl = A.get("lane_idx", -1), B.get("lane_idx", -1)
        _ac, _bc = A.get("col_idx", -1), B.get("col_idx", -1)
        if min(_al, _bl, _ac, _bc) >= 0:
            _kerr = _link_kind_expected(_al, _bl, _ac, _bc, lk["kind"])
            if _kerr:
                kind_notes.append("kind 语义待核：%s→%s 声明 %s，%s（gate 侧会判 %s）"
                                  % (lk["from"], lk["to"], lk["kind"],
                                     _kerr[1], _kerr[0]))
            if _ac == _bc and _al != _bl:
                entry["kind_hint"] = ("同列异道：单箭头=交接（handoff，仅向下）；"
                                      "双箭头=并行（parallel）")
        entry["x_channel"] = meta["x_channel"]
        entry["y_channel"] = meta["y_channel"]
        entry["x_offset"] = meta["x_offset"]
        entry["y_offset"] = meta["y_offset"]
        entry["clearance"] = meta["clearance"]
        crowded, why = _link_crowding(meta)
        if crowded:
            entry["crowding"] = True
            entry["crowding_hint"] = (
                human + "偏挤：%s。建议把两端挪到相邻列／相邻道，"
                "或加留白后重跑 link（只提示，不改坐标）" % ("；".join(why),))
        if meta["x_offset"]:
            entry["offset_reason"] = "出线沟槽与已落线冲突，x 向 %+dpx" % meta["x_offset"]
        if meta["y_offset"]:
            entry["offset_reason_y"] = "道分隔线与已落线冲突，y 向分层 %+dpx" % meta["y_offset"]
        links_report.append(entry)
        edits.append((lk, sig, d))

    # 任务 3.1（151 §六）：真件实测——每条 lane 卡片上／下留白（只认声明了 data-node
    # 的卡），把"y 远宽于 29px"落成数值随报告给出。
    geometry_measure = []
    nodes_all = geom.get("nodes") or []
    lane_y_all = geom.get("lane_y") or []
    for li in sorted({n.get("lane_idx") for n in nodes_all if n.get("lane_idx", -1) >= 0}):
        ns = [n for n in nodes_all if n.get("lane_idx") == li]
        tops = [y for y in lane_y_all if y <= min(n["top"] for n in ns) + 2.0]
        bots = [y for y in lane_y_all if y >= max(n["bottom"] for n in ns) - 2.0]
        lane_top = max(tops) if tops else None
        lane_bottom = min(bots) if bots else None
        geometry_measure.append({
            "lane_idx": li, "cards": len(ns),
            "card_top_clear_px": (None if lane_top is None
                                  else round(min(n["top"] for n in ns) - lane_top, 1)),
            "card_bottom_clear_px": (None if lane_bottom is None
                                     else round(lane_bottom - max(n["bottom"] for n in ns), 1)),
        })

    applied = False
    after_sha = None
    if no_route:
        # fail closed：有声明连不出去就不动文件，不留"画了一半"的图。
        # 158：status 与 rc 严格对应（no_route＝rc 1）；routable/blocked 顶层摘要。
        result = {"ok": False, "status": "no_route",
                  "file": os.path.basename(html),
                  "edge_version": _edge_version(edge),
                  "workdir": _resolve_workdir(workdir),
                  "applied": False, "before_sha256": before_sha,
                  "after_sha256": None, "links": links_report,
                  "no_route": no_route, "geometry_measure": geometry_measure,
                  "routable": sum(1 for l in links_report if l.get("routed")),
                  "blocked": len(no_route),
                  "crowding": [l for l in links_report if l.get("crowding")],
                  "crowding_count": sum(1 for l in links_report if l.get("crowding")),
                  "same_col": same_col, "same_col_count": len(same_col),
                  "error": "E_LINK_NO_ROUTE：%d 条声明无路可走（详见 no_route／links）；"
                           "按 fail closed 未写回任何字节" % len(no_route)}
        if redact:
            result = _redact_report(result, _resolve_workdir(workdir))
        rrc = _write_report(report, result, redact=redact, workdir=workdir)
        if rrc == 2:
            return 2
        print(json.dumps(result, ensure_ascii=not no_ascii))
        return 1

    if apply and edits:
        plan = []
        for (lk, sig, d) in edits:
            end = src.index(">", lk["end_tag_start"]) + 1
            plan.append((lk["start"], end, _link_rebuild_element(lk, d, sig)))
        # ── 196（方案 B）：容器 svg 开始标签写 data-link-count=N（N＝本次声明总数）
        # ——gate 的纵深判据写入侧；已存在则先移除旧值再写（幂等：连跑两次字节
        # 相等）。与各 g 替换一并走 span 重叠复核与既有原子事务。
        if container is not None:
            c_end = src.index(">", container["start"]) + 1
            open_tag = src[container["start"]:c_end]
            mt = re.match(r"<\s*([^\s>/]+)", open_tag)
            tag_name = mt.group(1) if mt else "svg"
            c_parts = []
            for k, v in container["attrs"]:
                if k.lower() == "data-link-count":
                    continue
                if v is None:
                    c_parts.append(k)
                else:
                    c_parts.append('%s="%s"' % (k, v.replace('"', "&quot;")))
            c_parts.append('data-link-count="%d"' % len(decls))
            plan.append((container["start"], c_end,
                         "<%s %s>" % (tag_name, " ".join(c_parts))))
        plan.sort(key=lambda t: t[0])
        for (s0, e0, _r0), (s1, _e1, _r1) in zip(plan, plan[1:]):
            if s1 < e0:
                _emit_fail({"ok": False,
                                  "error": "E_LINK_DECL detail=overlap：写回前 span 复核重叠"})
                return 2
        if _path_in_package(apath):
            _emit_fail({"ok": False,
                              "error": "E_WRITE_IN_PACKAGE detail=link_html：--apply 目标"
                                       " HTML 归一后在包目录内（junction／符号链接别名），拒写"})
            return 2
        if report_abs and _path_in_package(report_abs):
            _emit_fail({"ok": False,
                              "error": "E_WRITE_IN_PACKAGE detail=link_report：report 落点"
                                       "归一后在包目录内（junction／符号链接别名），拒写"})
            return 2
        out = src
        for s0, e0, rep in sorted(plan, key=lambda t: -t[0]):
            out = out[:s0] + rep + out[e0:]
        data = out.encode("utf-8")
        after_sha = hashlib.sha256(data).hexdigest()
        # 160 P0：结果对象先在内存备齐；report 临时件先行＋回读校验（对齐 render_main
        # P0-04），HTML 与 report 一笔事务提交，失败把 HTML 回滚成读入时的 raw 原字节
        # ——report 拒收不再能吃掉已提交的 HTML，fail closed 全程成立。
        result = {"ok": True, "status": "ok",
                  "file": os.path.basename(html),
                  "edge_version": _edge_version(edge),
                  "workdir": _resolve_workdir(workdir),
                  "applied": True, "before_sha256": before_sha,
                  "after_sha256": after_sha, "links": links_report,
                  "no_route": no_route, "geometry_measure": geometry_measure,
                  "routable": sum(1 for l in links_report if l.get("routed")),
                  "blocked": len(no_route),
                  "crowding": [l for l in links_report if l.get("crowding")],
                  "crowding_count": sum(1 for l in links_report if l.get("crowding")),
                  "same_col": same_col, "same_col_count": len(same_col)}
        if kind_notes:
            result["notes"] = kind_notes
        if redact:
            result = _redact_report(result, _resolve_workdir(workdir))
        report_text = json.dumps(result, ensure_ascii=False, indent=2)
        # P1-01（217 刀三）：建任何临时件之前快照 report 旧态——HTML 提交后任一步
        # 失败时，report 也按此回滚，避免「HTML 已回滚、report 停在新态」的半截
        # 事务。旧字节不走 _read_bytes（该函数被回归注入点复用为提交后回读计数）。
        report_existed = False
        old_report_bytes = None
        if report and os.path.isfile(report_abs):
            report_existed = True
            with io.open(report_abs, "rb") as _rf:
                old_report_bytes = _rf.read()
        report_tmp = html_tmp = None
        html_committed = False
        try:
            if report:
                rdir = os.path.dirname(report_abs) or "."
                fd_r, report_tmp = tempfile.mkstemp(prefix=".paperflow-report-",
                                                    suffix=".json", dir=rdir)
                with io.open(fd_r, "w", encoding="utf-8") as f:
                    f.write(report_text)
                    f.flush()
                    os.fsync(f.fileno())
                if io.open(report_tmp, encoding="utf-8").read() != report_text:
                    raise OSError("report 临时件回读不符")
            fd_h, html_tmp = tempfile.mkstemp(prefix=".paperflow-link-",
                                              suffix=".tmp",
                                              dir=os.path.dirname(apath) or ".")
            with os.fdopen(fd_h, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(html_tmp, apath)
            html_tmp = None
            html_committed = True
            if report_tmp is not None:
                os.replace(report_tmp, report_abs)
                report_tmp = None
            if hashlib.sha256(_read_bytes(apath)).hexdigest() != after_sha:
                raise OSError("HTML 提交后回读 sha 不符")
            if report and json.loads(io.open(report_abs, encoding="utf-8").read()) != result:
                raise OSError("report 提交后回读不符")
            applied = True
        except (OSError, ValueError) as e:
            if html_committed:
                rb = None
                try:
                    fd_rb, rb = tempfile.mkstemp(prefix=".paperflow-link-rb-",
                                                 suffix=".tmp",
                                                 dir=os.path.dirname(apath) or ".")
                    with os.fdopen(fd_rb, "wb") as f:
                        f.write(raw)
                        f.flush()
                        os.fsync(f.fileno())
                    os.replace(rb, apath)
                    rb = None
                    rolled = "HTML 已回滚为提交前原字节"
                except OSError as e2:
                    rolled = "HTML 回滚失败（%s），请手工比对 %s" % (e2, apath)
                finally:
                    if rb:
                        try:
                            os.remove(rb)
                        except OSError:
                            pass
            else:
                rolled = "HTML 未提交、旧件保留"
            # P1-01（217 刀三）：report 与 HTML 同事务——原来存在就恢复旧字节，
            # 原来不存在就删掉本次新建件；回滚失败如实申报，不宣称事务已完整回滚。
            if report:
                rr = None
                try:
                    if report_existed:
                        fd_rr, rr = tempfile.mkstemp(
                            prefix=".paperflow-report-rb-", suffix=".json",
                            dir=os.path.dirname(report_abs) or ".")
                        with os.fdopen(fd_rr, "wb") as f:
                            f.write(old_report_bytes)
                            f.flush()
                            os.fsync(f.fileno())
                        os.replace(rr, report_abs)
                        rr = None
                        rep_rolled = "report 已恢复为提交前旧字节"
                    elif os.path.isfile(report_abs):
                        os.remove(report_abs)
                        rep_rolled = "report 原本不存在，已删除本次新建件"
                    else:
                        rep_rolled = "report 原本不存在且本次未新建，无需删除"
                except (OSError, ValueError) as e3:
                    rep_rolled = ("report 回滚失败（%s）：目标 %s 请手工核对"
                                  % (e3, report_abs))
                finally:
                    if rr:
                        try:
                            os.remove(rr)
                        except OSError:
                            pass
            else:
                rep_rolled = "未带 --report，无 report 事务"
            _emit_fail({"ok": False,
                              "error": "link --apply 事务失败：%s；%s；%s"
                                       % (e, rolled, rep_rolled)})
            return 2
        finally:
            for leftover in (html_tmp, report_tmp):
                if leftover:
                    try:
                        os.remove(leftover)
                    except OSError:
                        pass
        if result.get("crowding_count"):
            print("[warn] link：%d 条连线偏挤（不改坐标，仅提示）——首条 %s"
                  % (result["crowding_count"],
                     (result["crowding"][0].get("crowding_hint") or "")),
                  file=sys.stderr)
        print(json.dumps(result, ensure_ascii=not no_ascii))
        return 0
    elif apply and not edits:
        applied = False

    # 158：status 与 rc 严格对应——ok＝rc 0；no_route＝rc 1；report_failed＝rc 2
    # （_write_report 拒收时调用方直接 return 2，不另造返回路径，口径见本注释）。
    # 声明层 fast-fail（缺件／编码／self-loop／重名／非法 kind，rc=2、stderr 单对象）
    # 不在 158 范围，保持现状。routable/blocked＝顶层成败摘要（无连接跳过为 0/0）。
    result = {"ok": True, "status": "ok",
              "file": os.path.basename(html),
              "edge_version": _edge_version(edge),
              "workdir": _resolve_workdir(workdir),
              "applied": applied, "before_sha256": before_sha,
              "after_sha256": after_sha, "links": links_report,
              "no_route": no_route, "geometry_measure": geometry_measure,
              "routable": sum(1 for l in links_report if l.get("routed")),
              "blocked": len(no_route),
              "crowding": [l for l in links_report if l.get("crowding")],
              "crowding_count": sum(1 for l in links_report if l.get("crowding")),
              "same_col": same_col, "same_col_count": len(same_col)}
    if kind_notes:
        result["notes"] = kind_notes
    if apply and not applied:
        result["note"] = "给了 --apply 但没有可写回的连接（声明为空或全部无路），未写"
    if redact:
        result = _redact_report(result, _resolve_workdir(workdir))
    rrc = _write_report(report, result, redact=redact, workdir=workdir)
    if rrc == 2:
        return 2
    if result.get("crowding_count"):
        print("[warn] link：%d 条连线偏挤（不改坐标，仅提示）——首条 %s"
              % (result["crowding_count"],
                 (result["crowding"][0].get("crowding_hint") or "")),
              file=sys.stderr)
    print(json.dumps(result, ensure_ascii=not no_ascii))
    return 0


def _gap_suggestions(gaps, sources, slack, slack_max=100):
    """168 单（S03）：probe 动态建议两支话术（166 K4）。

    - explicit 段超限（gap > _MAX_GAP＋_GAP_TOL）：目标值成对给——收到 ≤88 需同步
      补 Y=X−88 内容，否则余量会从 S 涨到 S+X−88、可能撞 slack-max（166 §二.5：
      显式段距是内容，收洞自然高同量变小、余量同量变大）；class 复用会牵动母版，
      改定值前先核对模板现值。
    - flex_auto 段（超限时）：给方向＋数值区间（`need`／`need_hi`，降画布高时给
      「降后余量约 X–Y」）——补内容／降画布高／把 margin-top:auto 改定值会改变
      贴底版面语言须设计确认；收窄前面间距只会让洞更大（∂gap／∂natural＝−1，
      166 §三.2 实测 465.9→509.9），别那么做。
    - 恒等式：auto 段 >100 已被 slack 拦（E_SLACK 早在 gate 红），auto 话术不重复
      判红、仅给处置方向；来源 unknown 的段不生成话术（不硬猜）。
    slack 为 None（probe 未传 --canvas）时话术保留成对目标值、余量半句标「当前
    余量未量」。"""
    out = []
    if not gaps:
        return out
    target = 88   # 166 K4：上限 100 收到 ≤88（收掉 12%），配套补量随之成对给出
    for i, gseg in enumerate(gaps):
        gv = float((gseg or {}).get("gap") or 0.0)
        if gv <= _MAX_GAP + _GAP_TOL:
            continue
        src = sources[i] if i < len(sources) else "unknown"
        between = (gseg or {}).get("between")
        if src == "explicit":
            fill = round(gv - target, 1)
            if slack is None:
                out.append(
                    "第 %s 块之间显式间距 %s px 偏大（上限 %d）；收到 ≤%d 需同步补 %s 内容"
                    "（probe 未传 --canvas、当前余量未量；补后余量会涨约 %s px，注意 slack-max）"
                    % (between, round(gv, 1), _MAX_GAP, target, fill, fill))
            else:
                out.append(
                    "第 %s 块之间显式间距 %s px 偏大（上限 %d）；收到 ≤%d 需同步补 %s 内容，"
                    "否则余量会从 %s 涨到 %s、可能撞 slack-max"
                    % (between, round(gv, 1), _MAX_GAP, target, fill,
                       slack, round(slack + fill, 1)))
        elif src == "flex_auto":
            need = int(math.ceil(gv - target))      # 收进 ≤88 所需的最小下调量
            need_hi = need + 12                      # 多留 12px 容差
            # 0.8.1 A3：总起句先指路＋②固定模板前置——固定模板不能降画布，两席首测都先看到
            # 「降画布高」多调一轮；①自定画布后置。①②编号语义沿用原值不变（①=自定画布、
            # ②=固定模板）。固定模板分支补粗算（23px／20px 字号档，区间参考不是判据；
            # _MAX_GAP／_GAP_TOL／slack 判据与 probe schema 零变化）。
            if slack is None:
                out.append(
                    "第 %s 块之间 %s px 是贴底对齐吃掉的余量（当前余量未量）；"
                    "要收进 ≤%d 先看画布类型：固定模板不能降画布，直接看②；只有自定画布才看①——"
                    "②固定模板（--template）：降画布高不可用，只能补内容或调显式间距"
                    "（补 1 行 23px 正文约 +38px；20px 正文约 +33px；"
                    "摊到 body padding／.sec margin-top／.sec margin-bottom／.endline／.motto／.rule／.note 这些显式间距，"
                    "别动字号）；"
                    "①画布高可改（自定画布）：降画布高约 %d–%d px，或补约同量内容；"
                    "把 margin-top:auto 改定值会改变贴底版面语言须设计确认；"
                    "收窄前面间距只会让洞更大，别那么做（此建议不重复判红，仅给处置方向）"
                    % (between, round(gv, 1), target, need, need_hi))
            else:
                after_lo = round(slack - need_hi, 1)
                after_hi = round(slack - need, 1)
                warn = ""
                if slack - need_hi < 0:
                    warn = ("；但降满 %d px 会把余量压到 %s，需先补内容或同步收紧其他段"
                            % (need_hi, after_lo))
                out.append(
                    "第 %s 块之间 %s px 是贴底对齐吃掉的余量（＝当前 slack %s）；"
                    "要收进 ≤%d 先看画布类型：固定模板不能降画布，直接看②；只有自定画布才看①——"
                    "②固定模板（--template）：降画布高不可用，只能补内容或调显式间距"
                    "（补 1 行 23px 正文约 +38px；20px 正文约 +33px；"
                    "摊到 body padding／.sec margin-top／.sec margin-bottom／.endline／.motto／.rule／.note 这些显式间距，"
                    "别动字号）；"
                    "①画布高可改（自定画布）：降画布高约 %d–%d px，降后余量约 %s–%s%s；"
                    "把 margin-top:auto 改定值会改变贴底版面语言须设计确认；"
                    "收窄前面间距只会让洞更大，别那么做（此建议不重复判红，仅给处置方向）"
                    % (between, round(gv, 1), slack, target, need, need_hi,
                       after_lo, after_hi, warn))
        # 来源 unknown 的超限段不生成话术（不硬猜）——判词已在 gate 侧指出位置。
    return out


def probe_main(html, edge=None, width=2400, workdir=None, report=None, redact=False,
               canvas=None, no_ascii=False):
    # P0-A：--report 与输入同址 → 一个字节都不写，先于任何探针／workdir 副作用
    if report:
        hit = _output_alias_hit([("report", os.path.abspath(report))],
                                [("html", os.path.abspath(html))],
                                redact=redact, workdir=workdir)
        if hit:
            return _alias_refuse(hit)
    cw = ch = None
    if canvas:
        try:
            cw, ch = _parse_canvas(canvas)
        except Exception:
            print(json.dumps({"ok": False, "error": "probe 的 --canvas 必须是 WxH"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        width = cw
    try:
        h, ppath, samples = natural_height(html, edge, width, workdir)
    except (SystemExit, OSError, UnicodeDecodeError) as e:
        result = {"ok": False, "error": str(e),
                  "edge_version": _edge_version(edge),
                  "workdir": _workdir_path(workdir),
                  "file": os.path.basename(html)}
        if redact:
            result = _redact_report(result, _workdir_path(workdir))
        rrc = _write_report(report, result, redact=redact, workdir=workdir)
        if rrc == 2:
            return 2
        print(json.dumps(result, ensure_ascii=not no_ascii))
        return 1 if isinstance(e, SystemExit) else 2
    # ── 168 单（S03）：单段空白采样＋来源复测＋动态建议 ──
    # 铁律（166 §三.1）：gaps 只从 _visible_dom_snapshot 的固定画布高快照取，禁止在
    # _probe_html 的 height:auto 改写件上量——那里 flex 余量被压没、auto 段距退化成
    # 0，会假绿。快照失败按 fail closed 处理（ok:false，错误码沿用 E_DOM_SNAPSHOT），
    # 不许静默跳过；_gap_sources 的二次采样（canvas_delta=+200）probe 命令允许。
    gap_payload = None
    sources = []
    try:
        gap_snap = _visible_dom_snapshot(html, edge=edge, workdir=workdir,
                                         width=width)
        gap_payload = gap_snap.get("gap")
        _gap_res = _gap_sources(html, gap_snap, edge=edge, workdir=workdir,
                               width=width)
        sources = _gap_res["sources"]
    except (Exception, SystemExit) as e:
        result = {"ok": False, "error": str(e),
                  "edge_version": _edge_version(edge),
                  "workdir": _workdir_path(workdir),
                  "file": os.path.basename(html)}
        if redact:
            result = _redact_report(result, _workdir_path(workdir))
        rrc = _write_report(report, result, redact=redact, workdir=workdir)
        if rrc == 2:
            return 2
        print(json.dumps(result, ensure_ascii=not no_ascii))
        return 1 if isinstance(e, SystemExit) else 2

    # 恒等式（166 §三.2）：auto 段 >100 时 slack 必已超 E_SLACK，auto 话术不重复
    # 判红、仅给处置方向；max_gap_ok 与 gate 的 gap.max 判据同式（_GAP_TOL 容差）。
    gap_list = (gap_payload or {}).get("gaps") or []
    gap_max_val = max([float(x.get("gap") or 0.0) for x in gap_list],
                      default=None)
    slack_for_sug = (ch - h) if canvas else None
    # #29 P1-A①：溢出态专属话术（slack<0 时单段来源多不可判，先给收间距方向）
    _overflow_sug = None
    if canvas and slack_for_sug < 0:
        _overflow_sug = ("内容超画布约 %d px：先按 components §1 收间距（软→硬），"
                         "收完重跑 probe 再看单段建议" % abs(slack_for_sug))
    # #29 P1-A③／#30 P1-2：unknown 段两条来源——①两次采样段数不一致且 between 键查不到；
    # ②段数相等但 Δgap 既不贴 200 也不贴 0（多个 margin-top:auto 段平分余量时必然发生，
    # 非溢出态也会出现——29 diff 实测造件推翻"非溢出态从不出 unknown"）。明示"未判"、
    # 不硬归因，分清"判不了"与"漏了"。不改 _gap_sources 签名。
    _gap_notes = []
    if canvas and sources and "unknown" in sources:
        # 4A O-3：按因分句；保留既有 grep token「未判」「Δgap」。_km＝二次采样无同键段数，
        _kd = _gap_res["details"]
        _km = sum(1 for x in _kd if x.get("why") == "key_missing_in_second")
        _sh = sum(1 for x in _kd if x.get("why") == "delta_200_shared")
        _n_un = sources.count("unknown")
        if _km:
            _gap_notes.append("%d 段来源未判：%d 段二次采样无同键，%d 段 Δgap 不贴 0／200"
                              % (_n_un, _km, _n_un - _km))
        else:
            _gap_notes.append("%d 段来源未判：Δgap 不贴 0／200" % _n_un)
        if _sh:
            _gap_notes.append("其中 %d 段为 +200 由多个 auto 段平分" % _sh)
    result = {"ok": True, "natural_height": h, "samples": samples,
              "variance": max(samples) - min(samples),
              "edge_version": _edge_version(edge),
              "workdir": _resolve_workdir(workdir),
              "file": os.path.basename(html),
              "probe_file": None, "probe_file_removed": True,
              "gaps": gap_list,
              "max_gap": gap_max_val,
              "max_gap_ok": (gap_max_val is None
                             or not (gap_max_val > _MAX_GAP + _GAP_TOL)),
              "threshold": _MAX_GAP,
              "source_probe": "delta",
              # gap_sources：与 gaps 一一对应的逐段来源（explicit/flex_auto/unknown）。
              # 工单 §三.块7 字段清单之外的第 7 个字段，为 §五-6「来源判定 Δ0/Δ200」
              # 提供回归读数落点（168 回件已申报）；不参与判红，与 _gap_sources 同口径。
              "gap_sources": sources,
              # 4A O-3：分因明细与汇总（只读字段，不参与判红；与 gap_sources 同口径）。
              "gap_sources_detail": _gap_res["details"],
              "gap_sources_summary": _gap_res["summary"],
              "suggestions": (([_overflow_sug] if _overflow_sug else [])
                              + _gap_suggestions(gap_list, sources, slack_for_sug))}
    if canvas:
        result["canvas"] = {"width": cw, "height": ch}
        result["slack"] = ch - h
        _tpl = sorted(k for k, v in TEMPLATE_CANVAS.items() if v == (cw, ch))
        result["slack_basis"] = {
            "slack_max": 100,
            "source": "default",
            "canvas_height": ch,
            "canvas_templates": _tpl,
            "note": ("余量合格线 100px 是 gate／build 的默认值（--slack-max 可改），"
                     "不由母版画布高推导；本次画布 %dx%d 对应母版：%s"
                     % (cw, ch, "、".join(_tpl) if _tpl else "无（自定画布）")),
        }
        if _gap_notes:
            result["notes"] = _gap_notes
    if redact:
        result = _redact_report(result, _resolve_workdir(workdir))
    rrc = _write_report(report, result, redact=redact, workdir=workdir)
    if rrc == 2:
        return 2
    print(json.dumps(result, ensure_ascii=not no_ascii))
    return 0


TEMPLATE_CANVAS = {
    "mainline-cn": (2400, 1700), "mainline-en": (2400, 1700),
    "overview-cn": (2400, 2160), "overview-en": (2400, 2160),
    "swimlane-cn": (2400, 1700), "swimlane-en": (2400, 1700),
    "swimlane4-cn": (2400, 1700),
    "mainline-compact-cn": (2400, 1200),
    # 0.9 C1：五站 compact（新增入口，不改旧值）
    "mainline-compact5-cn": (2400, 1200),
}

# 0.9 C3：模板 → 图型单一真源（cold-start 的 templates.kinds 与 doctor 的
# build_templates 同用这一份；en 版不进表＝不生成 build 预填）。
_TEMPLATE_KINDS = {
    "mainline-cn": "mainline", "overview-cn": "overview",
    "swimlane-cn": "swimlane", "swimlane4-cn": "swimlane4",
    "mainline-compact-cn": "mainline",
    "mainline-compact5-cn": "mainline",
}


def _build_templates_table():
    """0.9 C3：按 _TEMPLATE_KINDS 逐条生成 build 预填命令（canvas 全取 TEMPLATE_CANVAS，
    不手写第二套表）。返回 6 条 [{template, kind, canvas, command}]（模板名升序）。"""
    rows = []
    for tpl in sorted(_TEMPLATE_KINDS):
        w, h = TEMPLATE_CANVAS[tpl]
        cv = "%dx%d" % (w, h)
        rows.append({"template": tpl, "kind": _TEMPLATE_KINDS[tpl], "canvas": cv,
                     "command": ("py -B paperflow.py build <fig.html> <fig.png>"
                                 " --canvas %s --template %s" % (cv, tpl))})
    return rows


def _now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _read_bytes(path):
    with io.open(path, "rb") as f:
        return f.read()


class _DeliverInputTooLarge(Exception):
    def __init__(self, n, limit, role=None):
        self.n = n
        self.limit = limit
        self.role = role
        Exception.__init__(self, "single input too large: %d > %d" % (n, limit))


def _read_bytes_capped(path, limit=None, role=None):
    """4C-3：有界整读，最多读 limit+1 字节；超限抛 _DeliverInputTooLarge。
    返回前 bytes(buf) 会再复制一份，峰值短暂 2× 上限；下游只做 sha／写盘，可接受。"""
    limit = DELIVER_MAX_SINGLE_BYTES if limit is None else limit
    buf = bytearray()
    n = 0
    with io.open(path, "rb") as f:
        while True:
            chunk = f.read(min(1024 * 1024, limit + 1 - n))
            if not chunk:
                break
            n += len(chunk)
            if n > limit:
                raise _DeliverInputTooLarge(n, limit, role)
            buf.extend(chunk)
    return bytes(buf)


def _sha_file_capped(path, limit=None, role=None):
    """4C-3：有界流式 sha，最多读 limit+1 字节；超限抛 _DeliverInputTooLarge。"""
    limit = DELIVER_MAX_SINGLE_BYTES if limit is None else limit
    h = hashlib.sha256()
    n = 0
    with io.open(path, "rb") as f:
        while True:
            chunk = f.read(min(1024 * 1024, limit + 1 - n))
            if not chunk:
                break
            n += len(chunk)
            if n > limit:
                raise _DeliverInputTooLarge(n, limit, role)
            h.update(chunk)
    return h.hexdigest(), n


def _target_readonly(path):
    """report 目标是否带 Windows 只读属性（P0-04 预检）：只为提前失败、省一次渲图；
    ACL 拒绝这类预检看不见，真正的保证仍是事务回滚。"""
    if not os.path.exists(path):
        return False
    try:
        return bool(getattr(os.stat(path), "st_file_attributes", 0)
                    & getattr(stat, "FILE_ATTRIBUTE_READONLY", 0x80))
    except OSError:
        return False


class _RenderAbort(Exception):
    """render_main 内部控制流（P0-04／P2-01）：带退出码与输出流的失败，统一在
    render_main 末尾出失败对象——report 可写落 report，不可写再退化 stderr。"""

    def __init__(self, msg, rc=1, stream=None, keep_report=False):
        Exception.__init__(self, msg)
        self.msg = msg
        self.rc = rc
        self.stream = sys.stdout if stream is None else stream
        # keep_report：事务步失败且旧 report 在——旧 report 原字节不动，失败对象只出 stderr
        self.keep_report = keep_report


def render_main(html, png, canvas=None, edge=None, template=None, pair=None,
                report=None, workdir=None, redact=False):
    """C05：fail closed 渲图——截图先落临时 PNG，Edge rc／可解码／尺寸逐项过了才提交。
    P0-04／P2-01：PNG＋pair＋report 是一笔事务——report 先在 report 同目录落临时件
    （父目录不可写就在提交前挡住），三件一起提交，任一步失败回滚旧值；
    所有失败分支都出失败对象（report 可写落 report，不可写再退化 stderr）。"""

    # #33 刀 D：本函数 stderr 失败对象统一出口——redact=True 时过 _redact_report 再打印（样板＝刀 M 的 _emit_fail）
    def _emit_fail(obj):
        if redact:
            obj = _redact_report(obj, _workdir_path(workdir))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
    render_id = uuid.uuid4().hex[:12]
    started_at = _now_iso()
    st = {"edge_rc": None, "png_dims": None, "profile_id": None, "stderr_tail": ""}
    dims_w = dims_h = None
    report_abs = os.path.abspath(report) if report else None

    def emit_failure(msg, rc, stream=None, keep_report=False, write_report=True):
        obj = {"ok": False, "error": msg, "render_id": render_id,
               "edge_rc": st["edge_rc"], "png_dims": st["png_dims"],
               "expected_dims": [dims_w, dims_h], "profile_id": st["profile_id"],
               "started_at": started_at, "finished_at": _now_iso(),
               "stderr_tail": st["stderr_tail"]}
        if redact:
            obj = _redact_report(obj, _workdir_path(workdir))
        print(json.dumps(obj, ensure_ascii=False),
              file=sys.stdout if stream is None else stream)
        # P2-01：失败对象一律落 --report；例外只有两类——report 本身写不了（_write_report 报 stderr、
        # 回 2），或事务步失败时旧 report 还在（旧 report 原字节保留，失败对象只出 stderr）
        if report_abs and write_report and not keep_report and _write_report(report_abs, obj, redact=redact, workdir=workdir) == 2:
            return 2
        return rc

    # ---- 057 B1N-P0-01：html／png／pair／report 四路径互异闸 ----
    # 别名会让早期失败对象盖掉旧 PNG／pair／HTML，或让成功路径把 pair/report/PNG 写进源件。
    # 命中 E_RENDER_PATH_ALIAS rc=2：不渲图、不建临时件、不碰任何旧件；
    # report 本身可能就是被指的源件，失败对象只出 stdout／stderr，--report 一个字节不写。
    pair_target = None
    if pair is not None:
        pair_target = os.path.abspath(pair) if pair else os.path.abspath(png) + ".pair.json"
    alias_targets = [("html", os.path.abspath(html)), ("png", os.path.abspath(png))]
    if pair_target is not None:
        alias_targets.append(("pair", pair_target))
    if report_abs is not None:
        alias_targets.append(("report", report_abs))
    # #32 刀 L（第八处）：redact 下别名判词里的路径在源头逐条脱敏再交 emit_failure；
    # 否则 emit_failure 的整句替换会把空格后的「与 --png …」吞进路径，判词丢半句。
    def _show(_p):
        return _redact_report(_p, _workdir_path(workdir)) if redact else _p
    alias_hit = None
    for _i in range(len(alias_targets)):
        for _j in range(_i + 1, len(alias_targets)):
            if _same_target(alias_targets[_i][1], alias_targets[_j][1]):
                alias_hit = "--%s %s 与 --%s %s 指向同一文件" % (
                    alias_targets[_i][0], _show(alias_targets[_i][1]),
                    alias_targets[_j][0], _show(alias_targets[_j][1]))
                break
        if alias_hit:
            break
    if alias_hit:
        return emit_failure("E_RENDER_PATH_ALIAS " + alias_hit
                            + "；render 的 html／png／pair／report 必须互异",
                            2, sys.stderr, write_report=False)

    if not canvas:
        return emit_failure("缺 --canvas：012 起必填（WxH），不许再用默认画布", 2)
    try:
        w, h = _parse_canvas(canvas)
    except Exception:
        return emit_failure("--canvas 不是 WxH：%r" % (canvas,), 2)
    dims_w, dims_h = w, h
    if template is not None and template not in TEMPLATE_CANVAS:
        return emit_failure("未知 --template：%s（允许：%s）"
                            % (template, ", ".join(sorted(TEMPLATE_CANVAS))), 2)
    if template is not None:
        tw, th = TEMPLATE_CANVAS[template]
        if (tw, th) != (w, h):
            _tpl_hints = "，".join("%s=%d" % (k, v[1])
                                  for k, v in sorted(TEMPLATE_CANVAS.items()))
            return emit_failure(
                "画布／模板不符：%s 要求 %dx%d，给的 %dx%d。本模板画布钉死，不可改画布高；"
                "内容偏短请补内容／调显式间距／换更矮母版（各模板高：%s）"
                % (template, tw, th, w, h, _tpl_hints), 1)
    if pair is not None and template is None:
        return emit_failure(
            "--pair 与 --template 同用时 --template 必填（pair 要写 template 字段）", 2)
    if report_abs:
        # P0-04：report 纳入事务——目标是目录／父目录不存在，在这里就挡，不白渲一张图
        rdir = os.path.dirname(report_abs)
        if os.path.isdir(report_abs):
            _emit_fail({"ok": False, "error": "report 目标是个目录：" + report_abs})
            return 2
        if not os.path.isdir(rdir):
            _emit_fail({"ok": False, "error": "report 父目录不存在：" + rdir})
            return 2
    try:
        src = io.open(html, encoding="utf-8").read()
    except UnicodeDecodeError as e:
        return emit_failure("E_RENDER_FAILED detail=html_encoding：HTML 不是 UTF-8（%s）"
                            % e, 2, sys.stderr)
    except OSError as e:
        return emit_failure("E_RENDER_FAILED detail=html_read：HTML 读取失败（%s）"
                            % _oserr_brief(e), 2, sys.stderr)
    m = _BODY_RULE_RE.search(src)
    declared_h = int(m.group(1)) if m else None
    if declared_h != h:
        return emit_failure("画布声明 %s 与 body height %s 不符：先改母版再渲"
                            % (h, declared_h), 1)
    apng = os.path.abspath(png)
    adir = os.path.dirname(apng)
    if not os.path.isdir(adir):
        return emit_failure("PNG 父目录不存在：" + adir, 2, sys.stderr)
    if _path_in_package(apng):
        return emit_failure("E_WRITE_IN_PACKAGE detail=render_png：PNG 落点归一后在包目录内"
                            "（junction／符号链接别名），拒写", 2, sys.stderr)
    raw_html = _read_bytes(html)          # 013补丁：指纹用原始文件字节（CRLF 不归一）
    tmp_png = pair_tmp = report_tmp = profile_dir = None
    try:
        wdir = _resolve_workdir(workdir)
        os.makedirs(wdir, exist_ok=True)
        fd, tmp_png = tempfile.mkstemp(prefix=".paperflow-render-", suffix=".png", dir=adir)
        os.close(fd)
        os.unlink(tmp_png)  # Edge 需要自己创建截图文件
        profile_dir = tempfile.mkdtemp(prefix="paperflow-edge-", dir=wdir)
    except (OSError, SystemExit) as e:
        return emit_failure("E_RENDER_FAILED detail=temp：" + str(e), 2, sys.stderr)
    st["profile_id"] = os.path.basename(profile_dir)
    rc = -1
    err = b""
    dims = None
    tmp_png_sha = None
    natural = None
    pair_path = None
    pair_obj = None
    result = None
    try:
        rc, _out, err = _run_edge(
            _edge_common_args(width=w, height=h) + [
                "--screenshot=" + tmp_png, "--user-data-dir=" + profile_dir,
                _file_url(html)],
            edge=edge)
        st["edge_rc"] = rc
        st["stderr_tail"] = err.decode("utf-8", "replace")[-200:]
        fail_code = None
        if rc != 0:
            fail_code = "edge_rc"
        elif not os.path.exists(tmp_png) or os.path.getsize(tmp_png) <= 0:
            fail_code = "png_missing"
        else:
            try:
                from PIL import Image
                with Image.open(tmp_png) as im:
                    dims = list(im.size)
            except Exception:
                fail_code = "png_decode"
            if fail_code is None and dims != [w, h]:
                fail_code = "png_dims"
        st["png_dims"] = dims
        if fail_code is not None:
            raise _RenderAbort("E_RENDER_FAILED detail=" + fail_code, 1)

        tmp_png_sha = hashlib.sha256(_read_bytes(tmp_png)).hexdigest()
        # PNG 已验证；再跑稳定 probe（与 probe 同逻辑）。探针不稳不写 pair。
        probe_error = None
        try:
            natural, _ppath, _samples = natural_height(html, edge=edge, workdir=workdir)
        except SystemExit as e:
            probe_error = str(e)
        if pair is not None:
            if probe_error:
                raise _RenderAbort("pair 未生成：" + probe_error, 1, sys.stderr)
            pair_path = pair if pair else (apng + ".pair.json")
            if _path_in_package(pair_path):
                raise _RenderAbort("E_WRITE_IN_PACKAGE detail=render_pair：pair 落点"
                                   "归一后在包目录内（junction／符号链接别名），拒写",
                                   2, sys.stderr)
            pdir = os.path.dirname(os.path.abspath(pair_path))
            if not os.path.isdir(pdir):
                raise _RenderAbort("pair 父目录不存在：" + pdir, 2, sys.stderr)
            try:
                html_rel = os.path.relpath(os.path.abspath(html), pdir).replace("\\", "/")
                png_rel = os.path.relpath(apng, pdir).replace("\\", "/")
            except ValueError:
                raise _RenderAbort(
                    "E_PAIR_MISMATCH detail=pair_cross_drive：pair 与 HTML/PNG 跨盘，"
                    "无法写相对 path——把 pair 与被指文件放同一盘，"
                    "或把 HTML 复制到输出目录后再渲", 2, sys.stderr)
            pair_obj = {
                "schema": "paperflow.pair.v1",
                "package_version": _package_version(),
                "template": template,
                "canvas": {"width": w, "height": h},
                "html": {"path": html_rel,
                         "bytes": len(raw_html),
                         "sha256_16": hashlib.sha256(raw_html).hexdigest()[:16]},
                "png": {"path": png_rel, "bytes": os.path.getsize(tmp_png),
                        "sha256_16": tmp_png_sha[:16]},
                "draft": None,
                "gate": {"natural_height": natural, "slack_max": 100},
                "created_at": _now_iso(),
            }
            try:
                fd2, pair_tmp = tempfile.mkstemp(prefix=".paperflow-pair-", suffix=".json",
                                                 dir=pdir)
                os.close(fd2)
            except Exception as e:
                raise _RenderAbort("E_RENDER_FAILED detail=pair_temp：" + str(e),
                                   1, sys.stderr)
            try:
                with io.open(pair_tmp, "w", encoding="utf-8") as f:
                    f.write(json.dumps(pair_obj, ensure_ascii=False, indent=2))
                if json.loads(io.open(pair_tmp, encoding="utf-8").read()) != pair_obj:
                    raise ValueError("pair 回读与写入不一致")
            except Exception as e:
                raise _RenderAbort("E_RENDER_FAILED detail=pair_write：" + str(e),
                                   1, sys.stderr)

        # ---- P0-04：PNG／pair／report 一笔事务，任一步失败全部回滚旧值 ----
        warns = []
        if not _same_dir(os.path.dirname(os.path.abspath(html)),
                         os.path.dirname(apng)):
            warns.append("HTML 与 PNG 不在同一目录（html: %s；png: %s）：pair 会把 "
                         "html.path 写成带子目录／\"..\" 的相对路径，交付位是扁平目录，"
                         "deliver 最后一步必拒（E_PAIR_MISMATCH），render＋gate 白跑。"
                         "改法：把 HTML 复制到 PNG 同目录后重渲。"
                         % (os.path.dirname(os.path.abspath(html)),
                            os.path.dirname(apng)))
        if pair_path is not None and not _same_dir(
                os.path.dirname(os.path.abspath(pair_path)),
                os.path.dirname(apng)):
            warns.append("pair 不在 PNG 同目录（pair: %s；png: %s）：deliver 只认 PNG "
                         "同目录的 <png>.pair.json／pair.json，找不到即 E_PAIR_MISMATCH；"
                         "且 pair 内 path 带子目录同样会在交付位断链。改法：--pair 落 PNG "
                         "同目录，或不传 --pair 用默认位置。"
                         % (os.path.dirname(os.path.abspath(pair_path)),
                            os.path.dirname(apng)))
        result = {"ok": True, "png": apng,
                  "render_id": render_id,
                  "bytes": os.path.getsize(tmp_png),
                  "png_dims": dims, "expected_dims": [w, h],
                  "edge_rc": rc,
                  "profile_id": os.path.basename(profile_dir),
                  "tmp_png_sha256": tmp_png_sha,
                  "final_png_sha256": tmp_png_sha,
                  "started_at": started_at,
                  "finished_at": _now_iso(),
                  "png_sha256_16": tmp_png_sha[:16],
                  "html_sha256_16": hashlib.sha256(raw_html).hexdigest()[:16],
                  "natural_height": natural,
                  "edge_version": _edge_version(edge),
                  "workdir": wdir,
                  "pair": pair_path,
                  "warnings": warns,
                  "stderr_tail": err.decode("utf-8", "replace")[-200:]}
        if redact:
            result = _redact_report(result, wdir)
        report_text = json.dumps(result, ensure_ascii=False, indent=2)
        if report_abs:
            if _path_in_package(report_abs):
                raise _RenderAbort("E_WRITE_IN_PACKAGE detail=render_report：report 落点"
                                   "归一后在包目录内（junction／符号链接别名），拒写",
                                   2, sys.stderr)
            # report 先落同目录临时件：目录不可写／目标只读，都在 PNG／pair 提交之前挡住
            if _target_readonly(report_abs):
                raise _RenderAbort("E_RENDER_FAILED detail=report_readonly：report 目标只读，"
                                   "PNG／pair 未提交", 2, sys.stderr)
            try:
                fd3, report_tmp = tempfile.mkstemp(prefix=".paperflow-report-", suffix=".json",
                                                   dir=os.path.dirname(report_abs))
                os.close(fd3)
                with io.open(report_tmp, "w", encoding="utf-8") as f:
                    f.write(report_text)
                if json.loads(io.open(report_tmp, encoding="utf-8").read()) != result:
                    raise ValueError("report 回读与写入不一致")
            except (OSError, ValueError) as e:
                raise _RenderAbort("E_RENDER_FAILED detail=report_temp：" + str(e),
                                   2, sys.stderr)

        def _restore(path, old):
            # 222 刀5：回滚写前守卫——目标若是包内件硬链接，写回会截断包内件。
            if _same_entity_in_package(path):
                raise _RenderAbort(
                    "E_WRITE_HARDLINK detail=rollback：%s 与包内件同实体"
                    "（硬链接别名），拒绝回滚写入" % path, 2, sys.stderr)
            if old is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                # 226 TOCTOU：同目录 mkstemp 写好旧字节 → os.replace 原子落位；
                # 检查后目标被换成包内件硬链接也只换目录项，不截断包内件。
                d = os.path.dirname(os.path.abspath(path))
                fd, tmp = tempfile.mkstemp(prefix=".paperflow-restore-", dir=d)
                try:
                    with io.open(fd, "wb") as f:
                        f.write(old)
                    os.replace(tmp, path)
                except OSError:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise

        def _rollback(done):
            """逆序把已提交件恢复成旧值；返回回滚失败说明（None＝全部恢复）。"""
            errs = []
            for dst, old in reversed(done):
                try:
                    _restore(dst, old)
                except OSError as e:
                    errs.append("%s：%s" % (os.path.basename(dst), e))
            return "；".join(errs) or None

        steps = [(tmp_png, apng, _read_bytes(apng) if os.path.exists(apng) else None)]
        if pair_tmp is not None:
            steps.append((pair_tmp, pair_path,
                          _read_bytes(pair_path) if os.path.exists(pair_path) else None))
        had_old_report = report_tmp is not None and os.path.isfile(report_abs)
        if report_tmp is not None:
            steps.append((report_tmp, report_abs,
                          _read_bytes(report_abs) if os.path.exists(report_abs) else None))
        done = []
        for _tmp, dst, old in steps:
            try:
                os.replace(_tmp, dst)
            except OSError as e:
                undone = _rollback(done)
                detail = "report_commit" if dst == report_abs else "commit"
                raise _RenderAbort(
                    "E_RENDER_FAILED detail=%s：%s 回写失败（%s）%s%s"
                    % (detail, os.path.basename(dst), e,
                       "；已回滚 PNG／pair／report 旧值" if not undone
                       else "；回滚未完成：" + undone,
                       "；旧 report 原字节保留" if had_old_report else ""),
                    2 if (dst == report_abs or undone) else 1, sys.stderr,
                    keep_report=had_old_report)
            done.append((dst, old))
        bad = []
        try:
            if hashlib.sha256(_read_bytes(apng)).hexdigest() != tmp_png_sha:
                bad.append("png")
            if pair_tmp is not None and \
                    json.loads(io.open(pair_path, encoding="utf-8").read()) != pair_obj:
                bad.append("pair")
            if report_tmp is not None and \
                    json.loads(io.open(report_abs, encoding="utf-8").read()) != result:
                bad.append("report")
            # 057：提交后回读源 HTML——被外部改写／硬链接调包必须现形，不符即回滚三件
            if hashlib.sha256(_read_bytes(html)).hexdigest() != \
                    hashlib.sha256(raw_html).hexdigest():
                bad.append("html")
        except (OSError, ValueError) as e:
            bad.append("%s：%s" % (type(e).__name__, e))
        if bad:
            undone = _rollback(done)
            raise _RenderAbort(
                "E_RENDER_FAILED detail=verify：提交后回读不符（%s）%s%s"
                % ("、".join(bad),
                   "；已回滚 PNG／pair／report 旧值" if not undone
                   else "；回滚未完成：" + undone,
                   "；旧 report 原字节保留" if had_old_report else ""),
                2 if undone else 1, sys.stderr, keep_report=had_old_report)
    except _RenderAbort as e:
        return emit_failure(e.msg, e.rc, e.stream, e.keep_report)
    finally:
        for t in (tmp_png, pair_tmp, report_tmp):
            if t and os.path.exists(t):
                try:
                    os.remove(t)
                except OSError:
                    pass
        if profile_dir:
            shutil.rmtree(profile_dir, ignore_errors=True)
    for _w in result.get("warnings") or []:
        print("[warn] " + _w, file=sys.stderr)
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _strip_on_attrs(h):
    """208 刀1 腿C：剥 HTML 标签上的 on* 事件属性（生成无脚本对照副本用）。

    只剥 <script> 而留 on* 属性，onload 里的脚本在对照副本里照样执行、对照
    等于白做（独立复核 Q1 腿C 口径）。双引号/单引号/无引号三种属性写法都剥；
    剥多无害——对照副本只供探针采集，不参与正文判定。"""
    return re.sub(r'\son[a-z]+\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>"\']+)', "", h,
                  flags=re.I)


def _strip_style_script(h):
    h = re.sub(r"<!--.*?-->", "", h, flags=re.S)      # 注释不上屏，别拿它算正文
    h = re.sub(r"<style\b.*?</style>", "", h, flags=re.S)
    h = re.sub(r"<script\b.*?</script>", "", h, flags=re.S)
    return h


def _visible_text(h):
    """正文可见文本（012A补丁）：剥注释/style/script 之后**再删整个 head**——
    title 的字不是正文（bad_quote 的两处直引号全在 title，曾造成假阳性）；
    br 换空格、剥标签、unescape、空白压平。全包取词统一走这里。"""
    import html as html_lib
    v = _strip_style_script(h)
    v = re.sub(r"<head\b.*?</head>", "", v, flags=re.S | re.I)
    v = v.replace("<br>", " ").replace("<br/>", " ").replace("<br />", " ")
    v = re.sub(r"<[^>]+>", " ", v)
    v = html_lib.unescape(v)
    return re.sub(r"\s+", " ", v)


def _content_chars(s):
    """内容字＝字母/汉字（L*）＋十进制数字（Nd）；圈号 ①-⑥（No）不算，
    全角数字１（Nd）算——012A补丁裁定，冷窗误报防御。"""
    out = []
    for c in s:
        cat = unicodedata.category(c)
        if cat.startswith("L") or cat == "Nd":
            out.append(c)
    return out


def _text_nodes(h):
    return _visible_text(h)


def _css_class_dupes(h):
    """找"同一个类名既裸用又带作用域用"的冲突——当年泳道单元写成裸 `.cell`，
    和对比栏的 `.soul .cell` 撞名，同页一放就互相继承 border/padding，整张错位。
    只看选择器**最后一段**的目标类，前面的是作用域；
    `.card{}` 与 `.card h3{}` 不算冲突（后者目标是 h3，不是 card）。"""
    style = " ".join(re.findall(r"<style\b.*?</style>", h, flags=re.S))
    style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
    info = {}
    for sel, _body in re.findall(r"([^{}]+)\{([^{}]*)\}", style):
        for part in sel.split(","):
            part = part.strip()
            if not part or "@" in part:
                continue
            compounds = re.split(r"[\s>+~]+", part)
            last = compounds[-1] if compounds else ""
            targets = re.findall(r"\.([A-Za-z][\w-]*)", last)
            if not targets:
                continue
            scope = ".".join(re.findall(r"\.([A-Za-z][\w-]*)", " ".join(compounds[:-1])))
            for c in targets:
                info.setdefault(c, set()).add(scope)
    return sorted([c for c, s in info.items() if "" in s and len(s) > 1])


def _straight_quotes_text(t):
    """C25：直引号统计只认传入的可见文本（DOM 快照）。"""
    return len(re.findall(r'"', t))


def _straight_quotes(h):
    """源码预检用；gate 最终判据改走 _straight_quotes_text(快照)。"""
    return _straight_quotes_text(_text_nodes(h))


class _SrcQuoteParser(HTMLParser):
    """0.9 C2：`.src` 内行级 `data-quote-for` 解析（只读，不改写）。

    按 class token 认 `.src` 容器（任意元素带 class="… src …"）；容器内每个
    承载行 `<p data-quote-for=…>` 按文档顺序记值（从 0 起编号）。注释／
    script/style 内假标签不算（convert_charrefs=True，同 _FootParser 口径）。
    `.src` 容器本身带该属性不算（只支持行级）；嵌套 `.src` 按栈深只计最内层。"""

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self._stack = []          # 每层是否已在 .src 内
        self.rows = []            # 文档顺序 data-quote-for 值（.src 内 <p>）
        self.rows_lines = []      # 与 rows 同步的源 HTML 1-based 行号（0.9.2 刀2）

    def handle_starttag(self, tag, attrs):
        a = dict((k.lower(), v) for k, v in attrs)
        cls = (a.get("class") or "").split()
        is_src = "src" in cls
        outer_in = self._stack[-1] if self._stack else False
        inside = outer_in or is_src
        if inside and not is_src and tag == "p":
            q = a.get("data-quote-for")
            if q is not None:
                self.rows.append(q)
                self.rows_lines.append(self.getpos()[0])
        if tag not in ("br", "hr", "img", "meta", "link", "input"):
            self._stack.append(inside)

    def handle_endtag(self, tag):
        if self._stack and tag not in ("br", "hr", "img", "meta", "link", "input"):
            self._stack.pop()


def _src_quote_rows(src):
    """0.9 C2：`.src` 内承载行 data-quote-for 值清单（文档顺序，0 起）。
    解析异常 fail open 为空表（只读映射，不参与判定）。"""
    try:
        p = _SrcQuoteParser()
        p.feed(src)
        p.close()
        return p.rows
    except Exception:
        return []


def _src_quote_rows_pos(src):
    """0.9.2 刀2：`.src` 承载行 data-quote-for 值＋源 HTML 1-based 行号。

    文档顺序、跨 `.src` 块全局连续，与 `_src_quote_rows` 一一对应；行号取
    HTMLParser 起始标签 getpos()[0]（注释／script／style 内假标签不计，沿用
    parser 既有口径）。解析异常同样 fail open 为空表。"""
    try:
        p = _SrcQuoteParser()
        p.feed(src)
        p.close()
        return [{"quote_for": v, "line": n}
                for v, n in zip(p.rows, p.rows_lines)]
    except Exception:
        return []


def _draft_prelude(path):
    """读文字稿＋空检（012A；012A补丁改 _content_chars 口径）。返回 (text, error)；
    error 形态 E_PAIR_MISMATCH detail=draft_unreadable／draft_empty——CLI 层错误，exit 2 stderr。"""
    try:
        dt = io.open(path, encoding="utf-8").read()
    except OSError as e:
        return None, "E_PAIR_MISMATCH detail=draft_unreadable：" + str(e)
    if not _content_chars(dt):
        return None, "E_PAIR_MISMATCH detail=draft_empty：文字稿内容字 0 个"
    return dt, None


def _draft_missing_lines(dt, missing):
    """139 I01：缺字按稿内行序贪心归因，返回候选行（最多 5 行）。

    只做诊断提示，不参与通过判据：按行吃掉全局字频缺口，每行记它还能吃掉几个，
    取吃得多的一批（同分按行号升序）。返回 [{"line","text","missing_chars",
    "missing_sample"}]，文案里必须写“候选行”。"""
    deficits = {m["char"]: m["draft"] - m["html"] for m in missing}
    cand = []
    for i, line in enumerate(dt.splitlines(), 1):
        n = 0
        sample = []
        for c in _content_chars(line):
            d = deficits.get(c, 0)
            if d > 0:
                deficits[c] = d - 1
                n += 1
                if c not in sample:
                    sample.append(c)
        if n:
            cand.append({"line": i, "text": line.strip()[:80],
                         "missing_chars": n,
                         "missing_sample": "".join(sample[:10])})
    cand.sort(key=lambda x: (-x["missing_chars"], x["line"]))
    return cand[:5]


def _is_cjk(c):
    """#24：CJK 统一表意区（含扩展 A）。"""
    o = ord(c)
    return (0x3400 <= o <= 0x4DBF) or (0x4E00 <= o <= 0x9FFF)


def _draft_missing_groups(missing):
    """#24：缺字按字符类分组（只提示，不参与通过判据）。"""
    groups = {"han": [], "latin": [], "digit": []}
    for m in missing:
        c = m["char"]
        cat = unicodedata.category(c)
        if cat == "Nd":
            groups["digit"].append(c)
        elif cat.startswith("L") and _is_cjk(c):
            groups["han"].append(c)
        else:
            groups["latin"].append(c)
    return groups


def _draft_missing_verdict(cand, lack):
    """#24：把候选行归因收成一句人话（只提示，不改判据）。
    block＝疑似整段没上图（≤2 行覆盖 ≥60% 缺口且缺 ≥3 字；缺 1～2 字一律 scattered）；
    scattered＝个别字分散缺失。"""
    if not cand:
        return ("scattered", "缺字未归因到具体行，按个别字补")
    covered = sum(c["missing_chars"] for c in cand)
    ratio = (float(covered) / lack) if lack else 0.0
    if len(cand) <= 2 and ratio >= 0.6 and lack >= 3:
        return ("block",
                "疑似整段没上图：候选 %d 行覆盖 %d/%d 字（%.0f%%），先查这几行是不是整段漏了"
                % (len(cand), covered, lack, ratio * 100))
    return ("scattered",
            "多为个别字分散缺失：候选 %d 行覆盖 %d/%d 字（%.0f%%），不是整段丢，逐字补"
            % (len(cand), covered, lack, ratio * 100))


def _draft_compare(dt, visible_text, path, source_text=None):
    """文字稿↔可见文本多重集对拍（C25：取词只认 DOM 快照传入的 visible_text）：
    文字稿每个内容字，可见文本至少出现同次；可见文本多出的结构字不罚。
    source_text 只是源码预检诊断：源码有、可见 DOM 没有的缺字标
    detail=draft_missing_not_visible（仍含 draft_missing 子串），不参与通过判据。
    不按行比对、不跳标题。返回 (draft 字段 dict, fail_msg 或 None)。"""
    import collections
    dchars = _content_chars(dt)
    hchars = _content_chars(visible_text)
    dc = collections.Counter(dchars)
    hc = collections.Counter(hchars)
    missing = [{"char": c, "draft": n, "html": hc.get(c, 0)}
               for c, n in sorted(dc.items()) if hc.get(c, 0) < n]
    field = {"path": path, "content_chars": len(dchars),
             "html_chars": len(hchars), "visible_chars": len(hchars),
             "missing": missing, "checked": True}
    if missing:
        lack = sum(m["draft"] - m["html"] for m in missing)
        sample = "；".join("%s（稿%d/图%d）" % (m["char"], m["draft"], m["html"])
                           for m in missing[:10])
        detail = "draft_missing"
        if source_text is not None:
            sc = collections.Counter(_content_chars(source_text))
            if all(sc.get(m["char"], 0) >= m["draft"] for m in missing):
                detail = "draft_missing_not_visible"
        # 139 I01：候选行（贪心诊断，不是精确语义定位；通过判据一字未改）
        cand = _draft_missing_lines(dt, missing)
        field["missing_lines"] = cand
        # #24：缺字分组（数字／字母／汉字各一类）＋句级判定，只提示不改判据
        groups = _draft_missing_groups(missing)
        field["missing_groups"] = {
            "han": groups["han"][:20], "latin": groups["latin"][:20],
            "digit": groups["digit"][:20],
            "counts": {k: len(v) for k, v in groups.items()}}
        vkind, vtext = _draft_missing_verdict(cand, lack)
        field["missing_verdict"] = {"kind": vkind, "text": vtext}
        hint = ""
        if cand:
            hint = ("；候选行（按行序贪心归因，仅供参考）："
                    + "、".join("第%d行(%d字)" % (c["line"], c["missing_chars"])
                                for c in cand))
        extra = "；判定：" + vtext
        if len(groups["digit"]):
            extra += ("；数字 %d 个（数字也算内容字，图上必须出现；"
                      "编号风格从原稿，改圈号不算规避——原稿 1./2./3. 仍按数字逐字对拍）"
                      % len(groups["digit"]))
        if len(groups["latin"]):
            extra += ("；字母 %d 个（英文／缩写同样逐字对拍）"
                      % len(groups["latin"]))
        return field, ("E_PAIR_MISMATCH detail=%s 缺 %d 个内容字：<%s>%s%s"
                       % (detail, lack, sample, hint, extra))
    return field, None


MATERIAL_SCHEMA = "yb-paperflow-material-plan/1"
# C09／075：素材混指令的行级动作词。命中只用于“生成计划、逐行可见”，
# 不做语义判断、不改原文；人可以在 plan.json 里逐行改判。
# 分两档避免误伤正文：强词（几乎只会出现在制作指令里）直接判 action；
# 方位／版式名词（页脚／画布…）必须紧跟动作词才算，像“页脚必须写明”
# 这种正文陈述不拦——否则示例文字稿都会被判混排，旧链全红。
_MATERIAL_STRONG_WORDS = (
    "红笔", "红框", "标红", "圈出", "标出来", "字别太小", "加粗", "斜体",
    "居中", "留白", "排版", "版式", "分行", "断行", "贴墙", "贴门口",
)
_MATERIAL_LAYOUT_WORDS = (
    "页脚", "页眉", "标题", "正文", "字号", "打印", "画布", "配色",
    "边框", "箭头", "图标", "照片", "配图", "图底下", "图下方",
)
_MATERIAL_VERBS = (
    "用", "写", "放", "加", "改", "调", "设", "做", "标", "圈", "换",
    "排", "落", "贴", "删", "去", "缩", "再", "别", "小", "大", "粗",
    "细", "对齐",
)
_MATERIAL_ACTION_RE = re.compile(r"每行[^。；;！!？?\n]{0,8}字")
# 139 I02：元要求（画法／角色／并行／可读性）短语——命中判 action，走人工 approve。
# 只覆盖 T3 两题出现的写法，不做无限扩词；reason 统一标 meta_requirement_review。
_MATERIAL_REVIEW_PATTERNS = (
    re.compile(r"都要(?:出现|上)"),
    re.compile(r"各自一条(?:泳道)?"),
    re.compile(r"要(?:画|标|写|说)出来"),
    re.compile(r"要让人看明白|让人一眼看明白|一眼看明白"),
    re.compile(r"一眼(?:知道|看懂|看出)"),
)
_MATERIAL_HEADER_RE = re.compile(r"^\s*(要求|说明)\s*[:：]")
_MATERIAL_LIST_RE = re.compile(r"^([ \t]*)(?:[-*+]|\d+[.)、])[ \t]+")


def _material_reason(text):
    """单行判 action 的理由；content 返回空串。命中即写进 plan，逐行可查。"""
    for pat in _MATERIAL_REVIEW_PATTERNS:
        m = pat.search(text)
        if m:
            return "meta_requirement_review:" + m.group(0)
    hm = _MATERIAL_HEADER_RE.search(text)
    if hm:
        return "section_header:" + hm.group(0).strip()
    for w in _MATERIAL_STRONG_WORDS:
        if w in text:
            return w
    for w in _MATERIAL_LAYOUT_WORDS:
        i = text.find(w)
        while i >= 0:
            nxt = text[i + len(w):i + len(w) + 2]
            for v in _MATERIAL_VERBS:
                if nxt.startswith(v):
                    return w + v
            i = text.find(w, i + 1)
    m = _MATERIAL_ACTION_RE.search(text)
    return m.group(0) if m else ""


def _material_newline(text):
    """P2-06：源文件换行风格——lf／crlf／cr；混合或非标准分隔符（\\u2028、换页符等）
    一律记 mixed。只看真实行尾，末行无换行不参与判定。"""
    ends = set()
    for raw in text.splitlines(keepends=True):
        if raw.endswith("\r\n"):
            ends.add("crlf")
        elif raw.endswith("\r"):
            ends.add("cr")
        elif raw.endswith("\n"):
            ends.add("lf")
        elif raw[-1:] in ("\u2028", "\u2029", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85"):
            ends.add("other")
    if not ends:
        return "lf"
    if len(ends) == 1:
        only = next(iter(ends))
        if only == "crlf":
            return "crlf"
        if only == "cr":
            return "cr"
        if only == "lf":
            return "lf"
    return "mixed"


# 0.8.1 A1：可疑指令词表（工单 A1 九词，逐字）。role=content 且含词的行只提示、不改判。
_MATERIAL_HINT_WORDS = (
    "图上", "要能", "引用", "不是概括", "一列一方", "别画成", "画出来", "原文里", "上面那三句",
)


def _material_suspect_lines(lines):
    """0.8.1 A1：role=content 且含制作指令词的行号清单（1 起）。

    只喂 stderr 待复核提示，不改 role／text／plan 字节／schema；词命中是提示
    不是判据（产线不判素材真伪，人看了才改判）。"""
    out = []
    for ln in lines:
        if not isinstance(ln, dict) or ln.get("role") != "content":
            continue
        t = ln.get("text") or ""
        if any(w in t for w in _MATERIAL_HINT_WORDS):
            out.append(ln.get("no"))
    return [x for x in out if x]


def _material_lines(text):
    """把素材按行分成 content／action：返回 (lines, content_nos, action_nos, newline)。

    - 命中动作词的行标 action，reason 记命中的词；其余（含空行）标 content。
    - 只做行级分离，不合并、不删行、不改字；空行留在 content 里保证摘录可还原。
    - newline 记源文件换行风格（lf／crlf／cr／mixed），摘录按原字节重建（P2-06）。
    """
    newline = _material_newline(text)
    lines, content, action = [], [], []
    for no, t in enumerate(text.splitlines(), 1):
        reason = _material_reason(t)
        role = "action" if reason else "content"
        lines.append({"no": no, "text": t, "role": role, "reason": reason})
        (action if reason else content).append(no)
    # #16 腿A：块级小标题兜底（预防性规则；现网语料 0 命中，见 README／工单声明）。
    # 四条件全满足才改判：非列表项／冒号收尾且冒号前 ≤20 字无句读／与下一非空行
    # 之间至少一个空行／下一非空行现判 action。reason 前缀 block_header:。
    for i, item in enumerate(lines):
        if item["role"] != "content":
            continue
        t = item["text"]
        st = t.strip()
        if not st.endswith(("：", ":")):
            continue
        if re.match(r"^\s*[-*+]\s+", t):
            continue
        head = st[:-1]
        if not head or len(head) > 20 or any(ch in head for ch in "。；;"):
            continue
        j, blanks = i + 1, 0
        while j < len(lines) and not lines[j]["text"].strip():
            blanks += 1
            j += 1
        if blanks < 1 or j >= len(lines) or not lines[j]["reason"]:
            continue
        item["role"] = "action"
        item["reason"] = "block_header:" + st
    # 3B O-1：小节头后的紧邻顶层列表项继承 action。
    # 只认 section_header／block_header；显式 action 不覆盖；嵌套跳过；section 头首项前空行中断，
    # block 头首项前允许空行（D-1）。不改 text、不改行数、不改 mixed 语义。
    state = None
    for item in lines:
        t = item["text"]
        reason = item.get("reason") or ""

        if reason.startswith(("section_header:", "block_header:")):
            head = reason.split(":", 1)[1].strip()
            header_indent = len(t[:len(t) - len(t.lstrip(" \t"))].expandtabs(4))
            state = {
                "head": head,
                "header_indent": header_indent,
                "base_indent": None,
                "seen_first": False,
                "allow_leading_blank": reason.startswith("block_header:"),
            }
            continue

        if state is None:
            continue

        if not t.strip():
            if (not state["seen_first"]) and state["allow_leading_blank"]:
                continue
            state = None
            continue

        m = _MATERIAL_LIST_RE.match(t)
        if not m:
            state = None
            continue

        indent = len(m.group(1).expandtabs(4))

        if not state["seen_first"]:
            # D-1 边界：首项必须在 [header_indent, header_indent+1]；
            # 更深＝嵌套／非紧邻，更浅＝不在头下；两者都结束状态。
            if indent < state["header_indent"] or indent > state["header_indent"] + 1:
                state = None
                continue
            state["base_indent"] = indent
            state["seen_first"] = True
        else:
            if indent < state["base_indent"]:      # 退到更浅层：结束
                state = None
                continue
            if indent > state["base_indent"]:      # 嵌套子项：跳过，不中断父级
                continue

        if item["role"] == "content" and not reason:
            item["role"] = "action"
            item["reason"] = "section_inherit:" + state["head"]
    # 0.9.1 刀1 F1：可疑指令行落盘标记（只增兼容字段，不改 role／text／schema）。
    for item in lines:
        if item["role"] == "content" and any(w in item["text"]
                                             for w in _MATERIAL_HINT_WORDS):
            item["needs_review"] = True
            item["review_reason"] = "含制作指令词但判 content"
        else:
            item["needs_review"] = False
            item["review_reason"] = ""
    content = [l["no"] for l in lines if l["role"] == "content"]
    action = [l["no"] for l in lines if l["role"] == "action"]
    return lines, content, action, newline


def _material_lines_parse(spec, total, code="E_MATERIAL_LINES_RANGE"):
    """0.9.2 刀1：--lines 语法解析。返回 (ranges, err)；err 为完整错误文案或 None。

    spec：半角逗号分隔的 N 或 N-M（均 1-based 闭区间）；不 trim、不容空格、
    不容全角符号／负数／0。detail：syntax／order／range／empty。
    code：错误码前缀（0.9.2 刀2 起 src-from 传 E_SRC_FROM_LINES_RANGE；
    默认保持 E_MATERIAL_LINES_RANGE，既有调用零变化）。"""
    if spec is None:
        return None, None
    if spec == "":
        return None, (code + " detail=empty：--lines 需要区间"
                      "（1 起闭区间，如 3,7-9）")
    ranges = []
    for piece in spec.split(","):
        m = re.fullmatch(r"([0-9]+)(?:-([0-9]+))?", piece)
        if not m:
            return None, (code + " detail=syntax：--lines 语法只接受"
                          "半角逗号分隔的 N 或 N-M（1 起闭区间），如 3,7-9；实为 %r"
                          % (spec,))
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) is not None else a
        if a > b:
            return None, (code + " detail=order：区间 %r 起止倒置"
                          "（要写 N-M 且 N ≤ M）" % (piece,))
        if a < 1 or b < 1 or b > total:
            return None, (code + " detail=range：区间 %r 越界"
                          "（素材共 %d 行，行号 1 起）" % (piece, total))
        ranges.append((a, b))
    return ranges, None


def _material_lines_apply(lines, ranges, spec):
    """0.9.2 刀1：区间外一律 action／out_of_lines:<spec>，区间内不动。

    就地改 role／reason／needs_review／review_reason；区间外行若带手工切段
    （segments）一并清掉，保证“不进摘录”。返回 (content, action) 行号。"""
    keep = set()
    for a, b in ranges:
        keep.update(range(a, b + 1))
    for item in lines:
        if item.get("no") in keep:
            continue
        item["role"] = "action"
        item["reason"] = "out_of_lines:" + spec
        item["needs_review"] = False
        item["review_reason"] = ""
        item.pop("segments", None)
    content = [l["no"] for l in lines if l["role"] == "content"]
    action = [l["no"] for l in lines if l["role"] == "action"]
    return content, action


def _material_write(path, payload):
    """原子写：同目录临时件→os.replace；失败旧件原字节不动。返回 (ok, err)。"""
    path = os.path.abspath(path)
    if _path_in_package(path):
        return False, ("E_WRITE_IN_PACKAGE detail=material：素材输出归一后在包目录内"
                       "（junction／符号链接别名），拒写：" + path)
    d = os.path.dirname(path) or "."
    if not os.path.isdir(d):
        return False, "目录不存在：" + d
    try:
        fd, tmp = tempfile.mkstemp(prefix=".paperflow-material-", dir=d)
    except OSError as e:
        return False, "临时件建不出：" + str(e)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
        os.replace(tmp, path)
        return True, None
    except OSError as e:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return False, "写盘失败：" + str(e)


def _material_same_target(a, b):
    """C09 补刀：素材／计划／摘录的路径同一性。

    先按同一文件判（含硬链接／符号链接），再按 realpath＋normcase 归一小写、
    ..、斜杠与同目录异写法。Windows 大小写不敏感，不能只比 abspath 字符串。
    """
    try:
        if os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b):
            return True
    except OSError:
        pass
    ka = os.path.normcase(os.path.realpath(os.path.abspath(a)))
    kb = os.path.normcase(os.path.realpath(os.path.abspath(b)))
    return ka == kb


def _material_write_pair(first_path, first_payload, second_path, second_payload):
    """C09 补刀：摘录＋计划两件一起落。

    先把两个临时件都写成，再依次 os.replace；第二件替换失败时回滚第一件，
    保证旧摘录／旧计划在写失败时原字节不动（回滚也失败才报组合错误）。
    """
    pairs = [(os.path.abspath(first_path), first_payload, "--excerpt"),
             (os.path.abspath(second_path), second_payload, "--out")]
    backups = {}
    for path, _payload, label in pairs:
        if _path_in_package(path):
            return False, ("E_WRITE_IN_PACKAGE detail=material：%s 归一后在包目录内"
                           "（junction／符号链接别名），拒写：%s" % (label, path))
        d = os.path.dirname(path) or "."
        if not os.path.isdir(d):
            return False, "%s 目录不存在：%s" % (label, d)
        if os.path.isdir(path):
            return False, "%s 是目录：%s" % (label, path)
        if os.path.exists(path):
            try:
                backups[path] = _read_bytes(path)
            except OSError as e:
                return False, "%s 旧件读不到：%s" % (label, e)
        else:
            backups[path] = None
    temps = []
    try:
        for path, payload, label in pairs:
            d = os.path.dirname(path) or "."
            fd, tmp = tempfile.mkstemp(prefix=".paperflow-material-", dir=d)
            temps.append(tmp)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(payload)
            except BaseException:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise
        first_path, first_payload, _first_label = pairs[0]
        second_path, second_payload, second_label = pairs[1]
        os.replace(temps[0], first_path)
        try:
            os.replace(temps[1], second_path)
        except OSError as e:
            rollback = _material_restore(first_path, backups.get(first_path))
            if rollback:
                return False, ("第二件（%s）写盘失败：%s；第一件回滚失败：%s"
                               % (second_label, e, rollback))
            return False, "第二件（%s）写盘失败：%s；第一件已回滚" % (second_label, e)
        return True, None
    except OSError as e:
        return False, "写盘失败：" + str(e)
    finally:
        for tmp in temps:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def src_from_main(source, lines_spec=None, quote_for=None, fig=None, out=None,
                  material_out=None, json_out=False, redact=False):
    """0.9.2 刀2：从源文本行段生成 `.src` 引用片段与配套素材（只生成，不改源）。

    片段每非空源行一个 `<p data-quote-for="…">`（&／<／> 转义，不改字）；
    --material-out 把行段原文逐字节写成素材 md；两者照旧走 material-plan
    的 needs_review／--approve 闸（本命令不建新闸）。"""
    def _emit_fail(msg):
        obj = {"ok": False, "error": msg}
        if redact:
            obj = _redact_report(obj, _workdir_path(None))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)

    if not quote_for:
        _emit_fail("E_SRC_FROM_QUOTE_FOR_MISSING：--quote-for 必填"
                   "（目标卡 data-node 名）")
        return 2
    if any(c.isspace() or c in "\"'<=>" for c in quote_for) \
            or any(ord(c) < 0x20 for c in quote_for):
        _emit_fail("E_SRC_FROM_QUOTE_FOR_BAD：--quote-for 含空白／引号／"
                   "<／>／=（要作 data-quote-for 属性值）：%r" % (quote_for,))
        return 2
    if lines_spec is None:
        _emit_fail("E_SRC_FROM_LINES_RANGE detail=empty：--lines 必填"
                   "（1 起闭区间，如 3,7-9）")
        return 2
    try:
        raw_src = _read_bytes(source)
    except OSError as e:
        _emit_fail("E_SRC_FROM_SOURCE_UNREADABLE：" + str(e))
        return 2
    try:
        text_src = raw_src.decode("utf-8")
    except UnicodeDecodeError as e:
        _emit_fail("E_SRC_FROM_SOURCE_ENCODING：" + str(e))
        return 2
    if not _content_chars(text_src):
        _emit_fail("E_SRC_FROM_SOURCE_EMPTY：源内容字 0 个")
        return 2
    src_lines = text_src.splitlines()
    ranges, lerr = _material_lines_parse(lines_spec, len(src_lines),
                                         code="E_SRC_FROM_LINES_RANGE")
    if lerr is not None:
        _emit_fail(lerr)
        return 2
    if fig:
        try:
            fraw = _read_bytes(fig)
        except OSError as e:
            _emit_fail("E_SRC_FROM_FIG_UNREADABLE：" + str(e))
            return 2
        try:
            fsrc = fraw.decode("utf-8")
            _decls, _nodes = _parse_swim_decls(fsrc)[:2]
        except (UnicodeDecodeError, ValueError) as e:
            _emit_fail("E_SRC_FROM_FIG_PARSE：目标 HTML 解析失败（%s）" % e)
            return 2
        node_set = set(_nodes or [])
        if quote_for not in node_set:
            names = sorted(node_set)[:10]
            _emit_fail("E_SRC_FROM_QUOTE_FOR_UNKNOWN：--quote-for %r 不在目标 HTML "
                       "的 data-node 集合（实测 %d 个；可用如 %s）"
                       % (quote_for, len(node_set),
                          "／".join(names) if names else "（无）"))
            return 2
    # 源不可被覆盖；两输出不可同址。
    for label, p in (("--out", out), ("--material-out", material_out)):
        if p and _material_same_target(p, source):
            _emit_fail("E_SRC_FROM_PATH_ALIAS：%s 不能指向源文本本身" % label)
            return 2
    if out and material_out and _material_same_target(out, material_out):
        _emit_fail("E_SRC_FROM_PATH_ALIAS：--out 与 --material-out 不能是同一文件")
        return 2
    keep = set()
    for a, b in ranges:
        keep.update(range(a, b + 1))
    raw_lines = text_src.splitlines(keepends=True)
    mat = "".join(raw_lines[n - 1] for n in sorted(keep))
    non_empty = sum(1 for n in sorted(keep) if src_lines[n - 1].strip())
    skipped = len(keep) - non_empty
    frag = ["<!-- src-from 0.9.2：源 %s 第 %s 行（非空 %d 行，跳过空行 %d）→ "
            "data-quote-for=\"%s\"；粘进现有 <div class=\"src\"> 内 -->"
            % (os.path.basename(source), lines_spec, non_empty, skipped, quote_for)]
    for n in sorted(keep):
        t = src_lines[n - 1]
        if not t.strip():
            continue
        esc = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        frag.append('<p data-quote-for="%s">%s</p>' % (quote_for, esc))
    fragment = "\n".join(frag) + "\n"
    # 写盘前置校验：包内拒写、目录须存在（先查两件，再动盘）。
    for label, p in (("--out", out), ("--material-out", material_out)):
        if not p:
            continue
        ap = os.path.abspath(p)
        if _path_in_package(ap):
            _emit_fail("E_SRC_FROM_WRITE：%s 归一后在包目录内"
                       "（junction／符号链接别名），拒写：%s" % (label, ap))
            return 2
        d = os.path.dirname(ap) or "."
        if not os.path.isdir(d):
            _emit_fail("E_SRC_FROM_WRITE：%s 目录不存在：%s" % (label, d))
            return 2
    frag_bytes = fragment.encode("utf-8")
    mat_bytes = mat.encode("utf-8")
    if out:
        ok, werr = _material_write(out, frag_bytes)
        if not ok:
            _emit_fail("E_SRC_FROM_WRITE：" + werr)
            return 2
    if material_out:
        ok, werr = _material_write(material_out, mat_bytes)
        if not ok:
            _emit_fail("E_SRC_FROM_WRITE：" + werr)
            return 2
    if not out:
        if json_out:
            print(json.dumps({"ok": True, "fragment": fragment},
                             ensure_ascii=False))
        else:
            sys.stdout.write(fragment)
        return 0
    print(json.dumps({"ok": True,
                      "source": os.path.basename(source),
                      "lines": lines_spec,
                      "quote_for": quote_for,
                      "fragment_out": os.path.basename(out),
                      "material_out": (os.path.basename(material_out)
                                       if material_out else None),
                      "non_empty": non_empty, "skipped_blank": skipped},
                     ensure_ascii=False))
    return 0


def same_col_main(report_path, col=None, kind="parallel", out=None,
                  json_out=False, redact=False):
    """0.9.2 刀3：把 link 报告的 same_col 候选转成可粘贴的 swim-link 片段。

    只读报告、只生成片段；不读 fig.html、不跑 Edge、不重算布线、不写回源件。
    片段每条为空开闭 <g class="swim-link" data-from=… data-to=… data-kind=…></g>
    （不带 sig／path），粘进 <svg class="swim-links"> 后由 link --apply 统一布线。"""
    def _emit_fail(msg):
        obj = {"ok": False, "error": msg}
        if redact:
            obj = _redact_report(obj, _workdir_path(None))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)

    if kind not in ("parallel", "handoff"):
        _emit_fail("E_SAME_COL_KIND_INVALID：--kind 只能是 parallel／handoff"
                   "（实为 %r）" % (kind,))
        return 2
    col_no = None
    if col is not None:
        if not isinstance(col, str) or not re.fullmatch(r"[0-9]+", col) \
                or int(col) < 1:
            _emit_fail("E_SAME_COL_COL_INVALID：--col 必须是 1 起的整数"
                       "（实为 %r）" % (col,))
            return 2
        col_no = int(col)
    try:
        raw_rep = _read_bytes(report_path)
    except OSError as e:
        _emit_fail("E_SAME_COL_REPORT_UNREADABLE：" + str(e))
        return 2
    try:
        robj = json.loads(raw_rep.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        _emit_fail("E_SAME_COL_REPORT_INVALID：报告不是合法 JSON／非 UTF-8（%s）" % e)
        return 2
    if not isinstance(robj, dict) or not isinstance(robj.get("same_col"), list):
        _emit_fail("E_SAME_COL_REPORT_INVALID：报告顶层须是对象，且 same_col 是数组")
        return 2
    picked, skipped = [], 0
    for c in robj["same_col"]:
        if not isinstance(c, dict):
            continue
        f, t = c.get("from"), c.get("to")
        if not isinstance(f, str) or not isinstance(t, str) or not f or not t:
            continue
        if col_no is not None and c.get("col") != col_no - 1:
            continue
        if kind == "handoff":
            lf, lt = c.get("lane_from"), c.get("lane_to")
            if isinstance(lf, bool) or isinstance(lt, bool) \
                    or not isinstance(lf, int) or not isinstance(lt, int) \
                    or not lt > lf:
                skipped += 1
                continue
        picked.append((f, t))

    def _attr(v):
        return (v.replace("&", "&amp;").replace('"', "&quot;")
                 .replace("<", "&lt;").replace(">", "&gt;"))

    col_txt = "全部" if col_no is None else str(col_no)
    frag = ["<!-- same-col 0.9.2：link 报告 %s；候选 %d 条（跳过 %d）；--col %s；"
            "--kind %s；粘进现有 <svg class=\"swim-links\"> 内后跑 link --apply "
            "布线，再 gate -->"
            % (os.path.basename(report_path), len(picked), skipped, col_txt, kind)]
    for f, t in picked:
        frag.append('<g class="swim-link" data-from="%s" data-to="%s" '
                    'data-kind="%s"></g>' % (_attr(f), _attr(t), kind))
    fragment = "\n".join(frag) + "\n"

    if out:
        ap = os.path.abspath(out)
        if _path_in_package(ap):
            _emit_fail("E_SAME_COL_WRITE：--out 归一后在包目录内"
                       "（junction／符号链接别名），拒写：%s" % ap)
            return 2
        if _material_same_target(out, report_path):
            _emit_fail("E_SAME_COL_WRITE：--out 不能指向报告本身（不动输入）")
            return 2
        d = os.path.dirname(ap) or "."
        if not os.path.isdir(d):
            _emit_fail("E_SAME_COL_WRITE：--out 目录不存在：%s" % d)
            return 2
        ok, werr = _material_write(out, fragment.encode("utf-8"))
        if not ok:
            _emit_fail("E_SAME_COL_WRITE：" + werr)
            return 2
        print(json.dumps({"ok": True, "report": os.path.basename(report_path),
                          "candidates": len(picked), "skipped": skipped,
                          "col": col_txt, "kind": kind,
                          "out": os.path.basename(out)}, ensure_ascii=False))
        return 0
    if json_out:
        print(json.dumps({"ok": True, "report": os.path.basename(report_path),
                          "candidates": len(picked), "skipped": skipped,
                          "fragment": fragment}, ensure_ascii=False))
    else:
        sys.stdout.write(fragment)
    return 0


def _material_restore(path, old_bytes):
    """把旧件写回（old_bytes=None 表示原先不存在）；返回错误字符串或 None。"""
    try:
        if old_bytes is None:
            if os.path.exists(path):
                os.unlink(path)
            return None
        ok, err = _material_write(path, old_bytes)
        return None if ok else err
    except OSError as e:
        return str(e)


def _material_excerpt_bytes(lines, content_nos, text):
    """P2-06／#16：摘录＝正文按源文件原始字节逐行拼接（含各自行尾与末行有无换行）。

    无 segments：整行取 raw_lines，与旧实现逐字节相同。
    有 segments（#16 B2 手工切段）：只取 role=content 段的 text[start:end] 子串
    （多段直接拼接、不加分隔符、不 lstrip、不做换行归一），随后接该行原始行尾；
    末行无行尾则什么都不补。索引是 0 基／左闭右开／码点下标。"""
    raw_lines = text.splitlines(keepends=True)
    src_lines = text.splitlines()
    by_no = {}
    for l in (lines or []):
        if isinstance(l, dict) and isinstance(l.get("no"), int):
            by_no[l["no"]] = l
    keep = set(content_nos)
    for no, l in by_no.items():
        segs = l.get("segments")
        if isinstance(segs, list) and any(r == "content"
                                          for _st, _en, r in _material_seg_bounds(segs)):
            keep.add(no)
    parts = []
    for no in sorted(keep):
        if not 1 <= no <= len(raw_lines):
            continue
        l = by_no.get(no)
        segs = l.get("segments") if l else None
        if isinstance(segs, list) and segs:
            t = src_lines[no - 1]
            piece = "".join(t[st:en] for st, en, role in _material_seg_bounds(segs)
                            if role == "content")
            parts.append(piece + raw_lines[no - 1][len(t):])
        else:
            parts.append(raw_lines[no - 1])
    return "".join(parts).encode("utf-8"), _material_newline(text)


def _material_plan_obj(source_path, raw, text, approved=False, excerpt=None, lines=None,
                      segments_report=None, lines_spec=None):
    """计划对象（schema 固定）：source 只留 basename，不写绝对路径。
    lines 给定时沿用（人工改判过的 role／reason），否则现算。"""
    if lines is None:
        lines, content, action, _newline = _material_lines(text)
    else:
        content = [l["no"] for l in lines if l["role"] == "content"]
        action = [l["no"] for l in lines if l["role"] == "action"]
    mixed_lines = _material_mixed_lines(lines)
    out = {"schema": MATERIAL_SCHEMA}
    if lines_spec is not None:
        out["lines_spec"] = lines_spec
    if mixed_lines:
        out["features"] = ["segments"]
    out.update({
        "source": {"path": os.path.basename(source_path),
                   "sha256": hashlib.sha256(raw).hexdigest(),
                   "bytes": len(raw), "chars": len(_content_chars(text))},
        "lines": lines,
        "content_lines": content,
        "action_lines": action,
        "mixed": bool(action),
        "mixed_lines": mixed_lines,
        "approved": bool(approved),
        "excerpt": excerpt,
    })
    if segments_report is not None:
        out["segments_report"] = segments_report
    return out


def _material_plan_roles(obj, text):
    """人工改判沿用：旧计划与当前素材逐行同文时，按计划里的 role／reason 重建。
    返回 (lines, content, action)；行数／文本／role 任一不符返回 None（回落到现算）。"""
    src_lines = text.splitlines()
    plines = obj.get("lines")
    if not isinstance(plines, list) or len(plines) != len(src_lines):
        return None
    lines, content, action = [], [], []
    for no, (t, pl) in enumerate(zip(src_lines, plines), 1):
        if not isinstance(pl, dict) or pl.get("text") != t:
            return None
        role = pl.get("role")
        if role not in ("content", "action"):
            return None
        _nr = pl.get("needs_review")
        _rr = pl.get("review_reason")
        item = {"no": no, "text": t, "role": role,
                "reason": pl.get("reason") or "",
                "needs_review": _nr if isinstance(_nr, bool) else False,
                "review_reason": _rr if isinstance(_rr, str) else ""}
        segs = pl.get("segments")
        if isinstance(segs, list):
            item["segments"] = segs
        lines.append(item)
        (action if role == "action" else content).append(no)
    return lines, content, action


def _material_seg_bounds(segs):
    """#16：segments → [(start, end, role)]。start 缺省＝上一段 end（首段 0）。"""
    spans, prev = [], 0
    for s in segs:
        if not isinstance(s, dict):
            spans.append((prev, None, None))
            continue
        st = s.get("start", prev)
        en = s.get("end")
        spans.append((st, en, s.get("role")))
        if isinstance(en, int) and not isinstance(en, bool):
            prev = en
    return spans


SEGMENTS_DRAFT_SCHEMA = "yb-paperflow-segments-draft/2"
SEGMENTS_RULES_VERSION = 2

_SEG_QUOTE_PAIRS = {"“": "”", "「": "」", "『": "』", "‘": "’"}
_SEG_SENT_END = "。！？；!?;"
_SEG_DEL_WORDS = ("删掉", "删去", "去掉", "去除", "不要", "别写", "不写", "拿掉", "删")
_SEG_REPL_WORDS = ("改成", "换成", "改为", "换为", "写作", "写成", "改作")
# 冒号前允许的指令头。全角与半角分开：全角含「注意／需」，半角只认中文四头。
_SEG_DIRECTIVE_FULL = ("要求", "说明", "注", "备注", "注意", "需")
_SEG_DIRECTIVE_HALF = ("要求", "说明", "注", "备注")
# 标签词是图上要画的字，显式排除在冒号白名单之外（只用于文档与测试断言）。
_SEG_LABEL_WORDS = ("标题", "正文", "时间", "字号", "颜色")
_SEG_DIRECT_WORDS = ("要求", "说明", "备注", "注意", "标题", "正文", "字号", "红色", "红框",
                     "加粗", "居中", "留白", "下面", "上面", "然后", "并且", "用", "写", "放",
                     "加", "改", "调", "设", "做", "标", "圈", "换", "排", "落", "贴", "缩",
                     "别", "小", "大", "粗", "细", "对齐", "把", "将")
_SEG_CONJ = ("和", "与", "及", "、", "跟", "以及", "还有")
_SEG_PUNCT = set("，。！？；：、,.!?;:()（）[]【】—…·-/\\|“”「」『』‘’ \t")
_SEG_QUOTES = set("“”「」『』‘’")
_SEG_SEP_KEEP = set("、，,；;·")


def _segments_find_pairs(text):
    """四对中文引号就近配对；只留最外层；未闭合记 unclosed、有嵌套记 nested。"""
    out, flags = [], []
    for o, c in _SEG_QUOTE_PAIRS.items():
        i = 0
        while True:
            s = text.find(o, i)
            if s < 0:
                break
            e = text.find(c, s + 1)
            if e < 0:
                flags.append("unclosed")
                break
            out.append((s, e, s + 1, e))
            i = e + 1
    outer = [p for p in out if not any(q is not p and q[0] <= p[0] and p[3] <= q[3]
                                       for q in out)]
    if len(outer) != len(out):
        flags.append("nested")
    return outer, flags


def _segments_inside(i, spans):
    return any(s < i < e for s, e, _is, _ie in spans)


def _segments_colon_head_ok(text, i, ch):
    """N1：冒号前 ≤6 码点**整段**命中指令头；标签词永不进白名单。"""
    head = text[max(0, i - 6):i].strip()
    if not head:
        return False
    return head in (_SEG_DIRECTIVE_FULL if ch == "：" else _SEG_DIRECTIVE_HALF)


def _segments_suggest(text):
    """F-2 预切规则 v2.1：返回 segments／preview／marked／confidence／low／flags／
    separators_kept；不可切时 skip=no_content／single_segment。纯函数，不写盘。"""
    n = len(text)
    spans, flags = _segments_find_pairs(text)
    cuts = {0, n}
    for s, e, ins, ine in spans:
        # N4：内容从开引号后一位开始；开引号字符本身是独立 action 段。
        cuts.update((s, ins, ine, e + 1))
    for i, ch in enumerate(text):
        if ch not in "：:" or _segments_inside(i, spans):
            continue
        if i > 0 and i + 1 < n and text[i - 1].isdigit() and text[i + 1].isdigit():
            continue
        if not _segments_colon_head_ok(text, i, ch):
            continue
        j = i + 1
        while j < n and text[j] == " ":
            j += 1
        if j >= n:
            continue
        cuts.add(j)
    cuts = sorted(c for c in cuts if 0 <= c <= n)
    units = [(cuts[k], cuts[k + 1]) for k in range(len(cuts) - 1) if cuts[k] < cuts[k + 1]]

    quoted = {}
    for s, e, ins, ine in spans:
        quoted[(ins, ine)] = True

    segs, active = [], False
    for s, e in units:
        t = text[s:e]
        is_q = (s, e) in quoted
        if not t.strip("".join(_SEG_PUNCT)):
            role = "action"
        elif is_q:
            role = "action" if active else "content"
        elif t.rstrip().endswith(("：", ":")):
            role = "action"
        elif t[:1] in "，,、;；:：。":
            role = "action"
        elif active and t.strip() in _SEG_CONJ:
            role = "action"
        elif any(v in t for v in _SEG_REPL_WORDS):
            role = "action"
        elif any(v in t for v in _SEG_DEL_WORDS):
            role = "action"
        elif any(v in t[:4] for v in _SEG_DIRECT_WORDS):
            role = "action"
        else:
            role = "content"
        if role == "action":
            if any(v in t for v in _SEG_DEL_WORDS):
                active = True
            if any(v in t for v in _SEG_REPL_WORDS):
                active = False
        if any(ch in _SEG_SENT_END for ch in t):
            active = False
        if segs and segs[-1][2] == role:
            segs[-1] = (segs[-1][0], e, role)
        else:
            segs.append((s, e, role))

    def merge(items):
        out = []
        for s, e, r in items:
            if out and out[-1][2] == r and out[-1][1] == s:
                out[-1] = (out[-1][0], e, r)
            else:
                out.append((s, e, r))
        return out

    segs = merge(segs)
    # N3：被丢的 action 段若只由引号＋分隔标点组成，且左右都是 content，
    # 把分隔标点拆出来并入 content（引号仍留 action），避免摘录粘连。
    kept = 0
    out = []
    for idx, (s, e, r) in enumerate(segs):
        if (r == "action" and 0 < idx < len(segs) - 1
                and segs[idx - 1][2] == "content" and segs[idx + 1][2] == "content"):
            t = text[s:e]
            non_q = [(k, ch) for k, ch in enumerate(t) if ch not in _SEG_QUOTES]
            if non_q and all(ch in _SEG_SEP_KEEP for _k, ch in non_q):
                cur = s
                for k, ch in enumerate(t):
                    if ch in _SEG_SEP_KEEP:
                        if cur < s + k:
                            out.append((cur, s + k, "action"))
                        out.append((s + k, s + k + 1, "content"))
                        kept += 1
                        cur = s + k + 1
                if cur < e:
                    out.append((cur, e, "action"))
                continue
        out.append((s, e, r))
    segs = merge(out)

    content = "".join(text[s:e] for s, e, r in segs if r == "content")
    marked = "".join(("〔" + text[s:e] + "〕") if r == "action" else text[s:e]
                     for s, e, r in segs)

    low = bool(flags) or len(spans) > 2
    if len(spans) >= 2 and any(r == "content" and (s, e) not in quoted
                               for s, e, r in segs):
        low = True
    for s, e, ins, ine in spans:
        inner = text[ins:ine]
        if "：" in inner or ":" in inner:
            low = True
        if any(inner.startswith(v) for v in ("要求", "说明", "备注", "注")):
            low = True
        # N2：引号内文含删除/替换词，不能当普通 content 高置信。
        if any(v in inner for v in _SEG_DEL_WORDS) or any(v in inner for v in _SEG_REPL_WORDS):
            low = True
    medium = any(r == "content" and not ((s, e) in quoted) for s, e, r in segs) \
        or ('"' in text) or ("\"" in text)
    conf = "low" if low else ("medium" if medium else "high")

    if not any(r == "content" for _s, _e, r in segs):
        return {"skip": "no_content", "confidence": conf, "marked": marked,
                "separators_kept": kept}
    if len(segs) < 2:
        return {"skip": "single_segment", "confidence": conf, "marked": marked,
                "separators_kept": kept}
    return {"segments": [{"start": s, "end": e, "role": r} for s, e, r in segs],
            "preview": content, "marked": marked, "confidence": conf,
            "low": low, "flags": flags, "separators_kept": kept}


def _segments_draft_name(plan_path, src_sha):
    """草案强名：<plan 去扩展名>.<source.sha256[:8]>.segments-draft.json。"""
    stem = os.path.splitext(os.path.basename(plan_path))[0]
    return "%s.%s.segments-draft.json" % (stem, src_sha[:8])


def _segments_draft_path(plan_path, src_sha, draft_path):
    """传目录→拼强名；传文件→basename 必须等于强名。返回 (path, 错误 detail 或 None)。"""
    want = _segments_draft_name(plan_path, src_sha)
    if os.path.isdir(draft_path):
        return os.path.join(draft_path, want), None
    if os.path.basename(os.path.abspath(draft_path)) != want:
        return None, "segments_draft_name"
    return draft_path, None


def _segments_draft_guard(source, plan_path, dpath):
    """草案路径三道守卫：同址／交付位。返回错误串或 None。"""
    if _material_same_target(dpath, source) or _material_same_target(dpath, plan_path):
        return ("E_MATERIAL_PATH_ALIAS detail=segments_draft_alias："
                "草案不能与素材或计划是同一文件")
    d = os.path.dirname(os.path.abspath(dpath)) or "."
    for name in ("delivery.json", "SHA256SUMS.txt"):
        if os.path.isfile(os.path.join(d, name)):
            return ("E_MATERIAL_PATH_ALIAS detail=segments_draft_in_delivery："
                    "草案目标目录像交付位（含 %s），拒写" % name)
    return None


def _segments_draft_build(source, plan_path, draft_path):
    """生成预切草案（不写计划、不写摘录）。返回 (rc, obj)。"""
    try:
        src_raw = _read_bytes(source)
    except OSError as e:
        return 2, {"ok": False, "error": "E_MATERIAL_SOURCE_UNREADABLE：" + str(e)}
    try:
        src_text = src_raw.decode("utf-8")
    except UnicodeDecodeError as e:
        return 2, {"ok": False, "error": "E_MATERIAL_SOURCE_ENCODING：" + str(e)}
    src_sha = hashlib.sha256(src_raw).hexdigest()
    obj, plan_raw, err = _material_plan_read(plan_path)
    if err:
        return 2, {"ok": False, "error": err}
    psrc = obj.get("source") or {}
    if psrc.get("sha256") != src_sha or psrc.get("bytes") != len(src_raw):
        return 2, {"ok": False,
                   "error": ("E_MATERIAL_PLAN_MISMATCH detail=segments_draft_source："
                             "计划的 source 与当前素材不符（计划被重出或素材已改），"
                             "先重出计划再出草案")}
    dpath, derr = _segments_draft_path(plan_path, src_sha, draft_path)
    if derr:
        return 2, {"ok": False,
                   "error": ("E_MATERIAL_PATH_ALIAS detail=%s：草案文件名必须是 "
                             "<plan 去扩展名>.<source.sha256[:8]>.segments-draft.json"
                             "（或把 --segments-draft 指到目录自动拼名）" % derr)}
    gerr = _segments_draft_guard(source, plan_path, dpath)
    if gerr:
        return 2, {"ok": False, "error": gerr}
    src_lines = src_text.splitlines()
    plan_lines = obj.get("lines") or []
    draft_lines, skipped = [], []
    c_low = c_medium = c_high = 0
    kept_total = 0
    by_no = {}
    for pl in plan_lines:
        if not isinstance(pl, dict) or not isinstance(pl.get("no"), int):
            continue
        by_no[pl["no"]] = pl
        text = pl.get("text") if isinstance(pl.get("text"), str) else ""
        if pl.get("segments") is not None:
            skipped.append({"no": pl["no"], "text": text,
                            "reason": "already_segmented", "confidence": "high"})
            continue
        if pl.get("role") != "action":
            continue
        sug = _segments_suggest(text)
        if "skip" in sug:
            skipped.append({"no": pl["no"], "text": text, "reason": sug["skip"],
                            "confidence": sug["confidence"]})
            continue
        draft_lines.append({
            "no": pl["no"], "text": text, "preview": sug["preview"],
            "marked": sug["marked"], "confidence": sug["confidence"],
            "needs_review": bool(sug["low"]),
            "separators_kept": sug["separators_kept"],
            "segments": sug["segments"],
        })
        if sug["confidence"] == "low":
            c_low += 1
        elif sug["confidence"] == "medium":
            c_medium += 1
        else:
            c_high += 1
        kept_total += sug["separators_kept"]

    # excerpt：把草案 segments 临时填进计划行，按原行尾拼整篇（与 approve 同口径）。
    tmp_lines = []
    for pl in plan_lines:
        if isinstance(pl, dict):
            cp = dict(pl)
            for dl in draft_lines:
                if dl["no"] == pl.get("no"):
                    cp["segments"] = dl["segments"]
                    break
            tmp_lines.append(cp)
    body, _nl = _material_excerpt_bytes(tmp_lines, obj.get("content_lines") or [], src_text)
    excerpt_text = body.decode("utf-8")
    counts = {"lines": len(plan_lines), "drafted": len(draft_lines),
              "skipped": len(skipped), "low": c_low, "medium": c_medium,
              "high": c_high, "separators_kept": kept_total}
    out = {"schema": SEGMENTS_DRAFT_SCHEMA, "rules_version": SEGMENTS_RULES_VERSION,
           "source": {"path": os.path.basename(source), "sha256": src_sha,
                      "bytes": len(src_raw)},
           "plan_sha256": hashlib.sha256(plan_raw).hexdigest(),
           "counts": counts, "excerpt": excerpt_text,
           "separators_kept": kept_total,
           "lines": draft_lines, "skipped": skipped}
    payload = json.dumps(out, ensure_ascii=False, indent=2).encode("utf-8")
    ok, werr = _material_write(dpath, payload)
    if not ok:
        return 2, {"ok": False, "error": "E_MATERIAL_WRITE：" + werr}
    return 0, out


def _segments_draft_read(path):
    """读草案并核结构；返回 (obj, raw, err)。坏结构一律 E_MATERIAL_PLAN_SCHEMA。"""
    try:
        raw = _read_bytes(path)
    except OSError as e:
        return None, None, "E_MATERIAL_PLAN_UNREADABLE：草案读不到（%s）" % e
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案不是合法 JSON（%s）" % e
    if not isinstance(obj, dict) or obj.get("schema") != SEGMENTS_DRAFT_SCHEMA:
        return None, raw, ("E_MATERIAL_PLAN_SCHEMA：草案 schema 必须是 %s"
                           % SEGMENTS_DRAFT_SCHEMA)
    if obj.get("rules_version") != SEGMENTS_RULES_VERSION:
        return None, raw, ("E_MATERIAL_PLAN_SCHEMA：草案 rules_version 必须是 %d"
                           % SEGMENTS_RULES_VERSION)
    src = obj.get("source")
    if not isinstance(src, dict) or not isinstance(src.get("sha256"), str) \
            or not isinstance(src.get("bytes"), int):
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案 source 缺 sha256／bytes"
    if not isinstance(obj.get("plan_sha256"), str):
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案缺 plan_sha256"
    if not isinstance(obj.get("counts"), dict):
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案缺 counts"
    if not isinstance(obj.get("lines"), list) or not isinstance(obj.get("skipped"), list):
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案 lines／skipped 结构不符"
    if not isinstance(obj.get("excerpt"), str):
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案 excerpt 必须是字符串"
    kept = obj.get("separators_kept")
    if isinstance(kept, bool) or not isinstance(kept, int) or kept < 0:
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案 separators_kept 须非负整数"
    for dl in obj["lines"]:
        if not isinstance(dl, dict):
            return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案行必须是对象"
        if isinstance(dl.get("no"), bool) or not isinstance(dl.get("no"), int):
            return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案行 no 须整数"
        for k in ("text", "preview", "marked"):
            if not isinstance(dl.get(k), str):
                return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案行 %s 须字符串" % k
        if dl.get("confidence") not in ("low", "medium", "high"):
            return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案行 confidence 须三档"
        if not isinstance(dl.get("needs_review"), bool):
            return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案行 needs_review 须布尔"
        sk = dl.get("separators_kept")
        if isinstance(sk, bool) or not isinstance(sk, int) or sk < 0:
            return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案行 separators_kept 须非负整数"
        segs = dl.get("segments")
        serr = _material_segments_check(dl["text"], {
            "role": "action", "text": dl["text"], "segments": segs})
        if serr:
            return None, raw, serr
        recomputed = "".join(dl["text"][s["start"]:s["end"]] for s in segs
                             if s.get("role") == "content")
        if recomputed != dl["preview"]:
            return None, raw, ("E_MATERIAL_PLAN_SCHEMA detail=segments_draft_preview："
                               "草案行 %d 的 preview 与 segments 复算不符" % dl["no"])
    for sk0 in obj["skipped"]:
        if not isinstance(sk0, dict) or not isinstance(sk0.get("no"), int) \
                or not isinstance(sk0.get("reason"), str):
            return None, raw, "E_MATERIAL_PLAN_SCHEMA：草案 skipped 项结构不符"
    return obj, raw, None


def _segments_apply(source, plan_path, draft_path):
    """把草案 segments 落进计划（approved=false）。返回 (rc, obj)。"""
    try:
        src_raw = _read_bytes(source)
    except OSError as e:
        return 2, {"ok": False, "error": "E_MATERIAL_SOURCE_UNREADABLE：" + str(e)}
    try:
        src_text = src_raw.decode("utf-8")
    except UnicodeDecodeError as e:
        return 2, {"ok": False, "error": "E_MATERIAL_SOURCE_ENCODING：" + str(e)}
    src_sha = hashlib.sha256(src_raw).hexdigest()
    obj, plan_raw, err = _material_plan_read(plan_path)
    if err:
        return 2, {"ok": False, "error": err}
    dobj, _draw, derr = _segments_draft_read(draft_path)
    if derr:
        return 2, {"ok": False, "error": derr}
    ds = dobj.get("source") or {}
    if ds.get("sha256") != src_sha or ds.get("bytes") != len(src_raw):
        return 2, {"ok": False,
                   "error": ("E_MATERIAL_PLAN_MISMATCH detail=segments_draft_stale："
                             "源件与草案记录的 source 不符（素材已改），先重出草案")}
    if hashlib.sha256(plan_raw).hexdigest() != dobj.get("plan_sha256"):
        return 2, {"ok": False,
                   "error": ("E_MATERIAL_PLAN_MISMATCH detail=segments_draft_stale："
                             "计划在出草案后变过（字节不符），先重出草案")}
    by_no = {}
    for pl in obj.get("lines") or []:
        if isinstance(pl, dict) and isinstance(pl.get("no"), int):
            by_no[pl["no"]] = pl
    for dl in dobj.get("lines") or []:
        pl = by_no.get(dl["no"])
        if pl is None or pl.get("text") != dl["text"] or pl.get("role") != "action":
            return 2, {"ok": False,
                       "error": ("E_MATERIAL_PLAN_MISMATCH detail=segments_draft_drift："
                                 "草案行 %d 与计划对不上（行／文本／role 已变），"
                                 "先重出草案" % dl["no"])}
        pl["segments"] = dl["segments"]
    if _read_bytes(source) != src_raw:
        return 2, {"ok": False,
                   "error": ("E_MATERIAL_SOURCE_CHANGED：素材在处理期间被改写，"
                             "未写任何件")}
    counts = dobj.get("counts") or {}
    sr = {"rules_version": SEGMENTS_RULES_VERSION,
          "low": int(counts.get("low") or 0),
          "skipped": int(counts.get("skipped") or 0),
          "separators_kept": int(counts.get("separators_kept") or 0)}
    plan = _material_plan_obj(source, src_raw, src_text, approved=False, excerpt=None,
                              lines=obj.get("lines") or [], segments_report=sr)
    payload = json.dumps(plan, ensure_ascii=False, indent=2).encode("utf-8")
    ok, werr = _material_write(plan_path, payload)
    if not ok:
        return 2, {"ok": False, "error": "E_MATERIAL_WRITE：" + werr}
    return 0, plan


def _material_segments_check(text, pline):
    """#16：segments 结构校验（0 基／左闭右开／end＝下一段起点／末段＝len(text) 码点）。

    无 segments 返回 None；坏结构返回 E_MATERIAL_PLAN_SCHEMA detail=...
    （read 与 roles 共用这一份，不在两处各写一套）。"""
    segs = pline.get("segments")
    if segs is None:
        return None
    if pline.get("role") != "action":
        return ("E_MATERIAL_PLAN_SCHEMA detail=segments_on_content："
                "segments 只能出现在行级 role=action 的行上")
    if not isinstance(segs, list):
        return "E_MATERIAL_PLAN_SCHEMA detail=segments_out_of_range：segments 必须是数组"
    if len(segs) < 2:
        return "E_MATERIAL_PLAN_SCHEMA detail=segments_single：至少两段（只切一段等于没切）"
    n = len(text)
    prev = 0
    for i, seg in enumerate(segs):
        if not isinstance(seg, dict):
            return "E_MATERIAL_PLAN_SCHEMA detail=segments_out_of_range：段必须是对象"
        end = seg.get("end")
        if isinstance(end, bool) or not isinstance(end, int) or end < 0 or end > n:
            return ("E_MATERIAL_PLAN_SCHEMA detail=segments_out_of_range："
                    "end 越界（应在 0..%d）" % n)
        start = seg.get("start", prev)
        if isinstance(start, bool) or not isinstance(start, int):
            return "E_MATERIAL_PLAN_SCHEMA detail=segments_out_of_range：start 非整数"
        if i == 0:
            if start != 0:
                return ("E_MATERIAL_PLAN_SCHEMA detail=segments_first_start："
                        "首段必须从 0 起")
        elif start != prev:
            return ("E_MATERIAL_PLAN_SCHEMA detail=segments_gap："
                    "相邻段之间有缺口（前段 end=%d，本段 start=%d）" % (prev, start))
        if end < prev:
            return "E_MATERIAL_PLAN_SCHEMA detail=segments_order：end 必须严格递增"
        if end <= start:
            return "E_MATERIAL_PLAN_SCHEMA detail=segments_zero_width：零宽段"
        role = seg.get("role")
        if role not in ("action", "content"):
            return ("E_MATERIAL_PLAN_SCHEMA detail=segments_bad_role："
                    "role 只能是 action／content")
        prev = end
    if prev != n:
        return ("E_MATERIAL_PLAN_SCHEMA detail=segments_last_end："
                "末段 end 必须等于行文本长度 %d" % n)
    return None


def _material_mixed_lines(lines):
    """#16：mixed_lines＝行级 role=action 且带有效 segments 的行（只记 end／role）。"""
    out = []
    for l in (lines or []):
        if not isinstance(l, dict):
            continue
        no = l.get("no")
        if isinstance(no, bool) or not isinstance(no, int):
            continue
        segs = l.get("segments")
        if l.get("role") != "action" or not isinstance(segs, list) or not segs:
            continue
        out.append({"no": no,
                    "segments": [{"end": s.get("end"), "role": s.get("role")}
                                 for s in segs if isinstance(s, dict)]})
    return out


def _material_segments_sha(mixed_lines):
    """#16：mixed_lines 规范化 JSON（sort_keys、紧凑分隔符）后的 sha256。"""
    blob = json.dumps(mixed_lines or [], ensure_ascii=False,
                      sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _material_plan_read(path):
    """读计划并核最小结构：返回 (obj, raw, err)；schema／结构坏都归 E_MATERIAL_PLAN_SCHEMA。"""
    try:
        raw = _read_bytes(path)
    except OSError as e:
        return None, None, "E_MATERIAL_PLAN_UNREADABLE：计划读不到（%s）" % e
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：计划不是合法 JSON（%s）" % e
    if not isinstance(obj, dict) or obj.get("schema") != MATERIAL_SCHEMA:
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：schema 必须是 %s" % MATERIAL_SCHEMA
    src = obj.get("source")
    if not isinstance(src, dict) or not isinstance(src.get("sha256"), str) \
            or not isinstance(src.get("bytes"), int) or not isinstance(src.get("chars"), int):
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：source 缺 sha256／bytes／chars"
    if not isinstance(obj.get("lines"), list) or not isinstance(obj.get("content_lines"), list) \
            or not isinstance(obj.get("action_lines"), list) \
            or not isinstance(obj.get("mixed"), bool) or not isinstance(obj.get("approved"), bool):
        return None, raw, "E_MATERIAL_PLAN_SCHEMA：lines／content_lines／action_lines／mixed／approved 结构不符"
    # 0.9.1 刀1 F1：行级复核字段（旧计划无键按 false／"" 兼容；有键则校类型）。
    for pl in obj.get("lines") or []:
        if not isinstance(pl, dict):
            continue
        if "needs_review" in pl and not isinstance(pl.get("needs_review"), bool):
            return None, raw, ("E_MATERIAL_PLAN_SCHEMA detail=needs_review_structure："
                               "lines[].needs_review 必须是布尔")
        if "review_reason" in pl and not isinstance(pl.get("review_reason"), str):
            return None, raw, ("E_MATERIAL_PLAN_SCHEMA detail=review_reason_structure："
                               "lines[].review_reason 必须是字符串")
    # 0.9.2 刀1：--lines 区间记录（旧计划无此键照旧；有键必须是字符串）。
    if "lines_spec" in obj and not isinstance(obj.get("lines_spec"), str):
        return None, raw, ("E_MATERIAL_PLAN_SCHEMA detail=lines_spec_structure："
                           "lines_spec 必须是字符串")
    # #16：features 能力标记（保 schema /1；旧计划无此键照旧）。
    feats = obj.get("features")
    if feats is not None:
        if not isinstance(feats, list):
            return None, raw, "E_MATERIAL_PLAN_SCHEMA detail=features_structure：features 必须是列表"
        for v in feats:
            if not isinstance(v, str) or v not in ("segments",):
                return None, raw, ("E_MATERIAL_PLAN_SCHEMA detail=unsupported_feature:%s"
                                   "：不认识的 features 值（只支持 segments）" % (v,))
    has_segments = False
    for pl in obj.get("lines") or []:
        if not isinstance(pl, dict):
            continue
        if pl.get("segments") is not None:
            has_segments = True
            serr = _material_segments_check(
                pl.get("text") if isinstance(pl.get("text"), str) else "", pl)
            if serr:
                return None, raw, serr
    if has_segments and not (isinstance(feats, list) and "segments" in feats):
        return None, raw, ("E_MATERIAL_PLAN_SCHEMA detail=segments_undeclared："
                           "计划含 segments，顶层 features 未声明 segments")
    sr = obj.get("segments_report")
    if sr is not None:
        if not isinstance(sr, dict) or any(
                isinstance(sr.get(k), bool) or not isinstance(sr.get(k), int)
                for k in ("rules_version", "low", "skipped", "separators_kept")):
            return None, raw, ("E_MATERIAL_PLAN_SCHEMA detail=segments_report_structure："
                               "segments_report 须含 rules_version／low／skipped／"
                               "separators_kept 四个整数")
    return obj, raw, None


def _material_gate_check(plan_path, draft_path, draft_text):
    """gate／build 共用：计划必须已批准，且 excerpt 指纹与 --draft 逐字节相符。
    返回 (material 报告字段, err 或 None)。只证明“人批准了这次摘录”，不证明素材为真。"""
    obj, raw, err = _material_plan_read(plan_path)
    if err:
        return None, err
    if obj.get("approved") is not True:
        return None, ("E_MATERIAL_PLAN_UNAPPROVED：计划未批准；先人工审计划，"
                      "再跑 material-plan --approve --excerpt 生成摘录")
    ex = obj.get("excerpt")
    if not isinstance(ex, dict):
        return None, ("E_MATERIAL_PLAN_MISMATCH：计划没有 excerpt 记录；"
                      "先跑 material-plan --approve --excerpt")
    try:
        dbytes = _read_bytes(draft_path)
    except OSError as e:
        return None, "E_MATERIAL_PLAN_MISMATCH：--draft 读不到（%s）" % e
    dsha = hashlib.sha256(dbytes).hexdigest()
    if ex.get("sha256") != dsha or ex.get("bytes") != len(dbytes):
        return None, ("E_MATERIAL_PLAN_MISMATCH：excerpt 指纹与 --draft 不符"
                      "（计划 %s／%r，实测 %s／%d）；摘录被改过或不是这份计划生成的"
                      % (str(ex.get("sha256"))[:16], ex.get("bytes"), dsha[:16], len(dbytes)))
    # #16 补刀：派生字段不可信——从 lines 重算 mixed_lines（防“改 lines 不改
    # mixed_lines”旁路）；只要确有切段，摘录必须带 segments_sha256（防旧计划
    # 被加切段后无记录可比的旁路）。
    mixed_lines = _material_mixed_lines(obj.get("lines") or [])
    stored = obj.get("mixed_lines")
    if isinstance(stored, list) and stored != mixed_lines:
        return None, ("E_MATERIAL_PLAN_MISMATCH detail=segments_stale："
                      "计划里的 mixed_lines 与 lines 对不上（派生字段过期）；"
                      "改计划后要重跑 material-plan --approve --excerpt")
    sha = ex.get("segments_sha256")
    if mixed_lines and not isinstance(sha, str):
        return None, ("E_MATERIAL_PLAN_MISMATCH detail=segments_stale："
                      "计划含切段但摘录没有 segments 记录；改计划后要重跑 "
                      "material-plan --approve --excerpt")
    if isinstance(sha, str) and sha != _material_segments_sha(mixed_lines):
        return None, ("E_MATERIAL_PLAN_MISMATCH detail=segments_stale："
                      "计划里的 segments 与生成摘录时不一致；改计划后要重跑 "
                      "material-plan --approve --excerpt")
    return {
        "schema": MATERIAL_SCHEMA,
        "source": obj.get("source"),
        "plan": {"path": os.path.basename(plan_path),
                 "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)},
        "excerpt": {"path": ex.get("path"), "sha256": ex.get("sha256"),
                    "bytes": ex.get("bytes"), "chars": ex.get("chars")},
        "action_lines": obj.get("action_lines"),
        "content_lines": obj.get("content_lines"),
        "mixed_lines": mixed_lines,
        "segments_report": obj.get("segments_report"),
        "approved": True,
        "boundary": "material-plan 只证明人批准了这次摘录，不证明素材事实为真；"
                    "产线不判素材真伪、不自动改原文",
    }, None


def material_plan_main(source, out=None, approve=False, excerpt=None, workdir=None,
                        redact=False, reviewed=False, lines_spec=None):
    """C09／075：素材→计划；人批准（--approve）后才允许写摘录（--excerpt）。
    两遍都必须给 --out；只给 excerpt 不给 approve、或只给 approve 不给 excerpt，
    都 rc=2 且不写任何件；源文件前后 SHA256 必须相同。"""
    # #32 刀 M：--redact 下本函数所有 stderr 失败对象统一过 _redact_report（样板＝render 的 emit_failure）
    def _emit_fail(obj):
        if redact:
            obj = _redact_report(obj, _workdir_path(workdir))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
    if not out:
        _emit_fail({"ok": False, "error": "material-plan 的 --out 必填"})
        return 2
    if reviewed and not approve:
        _emit_fail({"ok": False,
                    "error": "E_MATERIAL_REVIEWED_REQUIRES_APPROVE：--reviewed 只能与 --approve 同用"
                             "（人工确认待复核行后才写摘录）"})
        return 2
    try:
        raw = _read_bytes(source)
    except OSError as e:
        _emit_fail({"ok": False, "error": "E_MATERIAL_SOURCE_UNREADABLE：" + str(e)})
        return 2
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        _emit_fail({"ok": False, "error": "E_MATERIAL_SOURCE_ENCODING：" + str(e)})
        return 2
    if not _content_chars(text):
        _emit_fail({"ok": False, "error": "E_MATERIAL_SOURCE_EMPTY：素材内容字 0 个"})
        return 2
    for label, p in (("--out", out), ("--excerpt", excerpt)):
        if p and _material_same_target(p, source):
            _emit_fail({"ok": False,
                              "error": "E_MATERIAL_PATH_ALIAS：%s 不能指向素材本身" % label})
            return 2
    if excerpt and _material_same_target(excerpt, out):
        _emit_fail({"ok": False,
                          "error": "E_MATERIAL_PATH_ALIAS：--out 与 --excerpt 不能是同一文件"})
        return 2
    if excerpt and not approve:
        _emit_fail({"ok": False,
                          "error": "E_MATERIAL_APPROVAL_REQUIRED：写摘录必须显式 --approve"
                                   "（人审过计划才能生成摘录）"})
        return 2
    if approve and not excerpt:
        _emit_fail({"ok": False,
                          "error": "E_MATERIAL_EXCERPT_REQUIRED：--approve 必须同时给 --excerpt"})
        return 2

    lines, content, action, _newline = _material_lines(text)
    # 0.9.2 刀1：--lines 先套一遍（区间内照旧判、区间外一律 action）；句法／越界
    # 在写任何件之前拒（rc=2）。不给 spec 时零字节变化。
    _ranges = None
    if lines_spec is not None:
        _ranges, _lserr = _material_lines_parse(lines_spec, len(lines))
        if _lserr is not None:
            _emit_fail({"ok": False, "error": _lserr})
            return 2
        content, action = _material_lines_apply(lines, _ranges, lines_spec)
    _old_sr = None
    if approve and os.path.isfile(out):
        # 人工改判沿用：旧计划与素材逐行同文时，按计划里的 role／reason／segments 重建。
        # 旧计划命门：带手工切段（segments）的旧计划，哪怕源件 sha／bytes 已变，
        # 只要行数／文本／role 对不上也必须 rc=2，不许静默回落吞掉切段。
        old, _oldraw, oerr = _material_plan_read(out)
        if oerr is not None and any(tag in oerr for tag in (
                "detail=segments_", "detail=unsupported_feature",
                "detail=features_structure")):
            # #16 c9：segments／features 结构坏必须硬拒，不许被“计划读失败→回落”吞掉。
            _emit_fail({"ok": False, "error": oerr})
            return 2
        if oerr is None:
            # 0.9.2 刀1：区间记录不同就不沿用（防旧区间烧进新计划）；两边都空视为相等。
            _old_spec = old.get("lines_spec")
            _spec_same = ((_old_spec if isinstance(_old_spec, str) and _old_spec else None)
                          == (lines_spec if lines_spec else None))
            _old_ok = (old.get("source", {}).get("sha256")
                       == hashlib.sha256(raw).hexdigest()
                       and old["source"].get("bytes") == len(raw))
            _has_seg = any(isinstance(l, dict) and l.get("segments") is not None
                           for l in (old.get("lines") or []))
            _old_sr = old.get("segments_report") if _spec_same else None
            if _spec_same and (_old_ok or _has_seg):
                rr = _material_plan_roles(old, text)
                if rr is None:
                    _emit_fail({"ok": False, "error":
                                      "E_MATERIAL_PLAN_DRIFT：计划与当前素材对不上"
                                      "（行数／行文本／role 已变），人工改判不能沿用；"
                                      "请重新出计划再审，未写任何件"})
                    return 2
                lines, content, action = rr
    # 0.9.2 刀1：沿用后按本次 spec 再套一遍（幂等；spec 不等时上一步没沿用）。
    if lines_spec is not None:
        content, action = _material_lines_apply(lines, _ranges, lines_spec)
    if approve:
        _pending = [l.get("no") for l in lines if l.get("needs_review")]
        if _pending and not reviewed:
            _emit_fail({"ok": False,
                        "error": "E_MATERIAL_NEEDS_REVIEW：line %s 含制作指令词仍判 content，"
                                 "先复核这些行的 role（确认维持 content 加 --reviewed）"
                                 % "/".join(str(x) for x in _pending)})
            return 2
        if _pending and reviewed:
            for _l in lines:
                if _l.get("needs_review"):
                    _l["needs_review"] = False
                    _r0 = _l.get("review_reason") or ""
                    _l["review_reason"] = (_r0 + "；已人工确认") if _r0 else "已人工确认"
        body, nl = _material_excerpt_bytes(lines, content, text)
        if _read_bytes(source) != raw:
            _emit_fail({"ok": False,
                              "error": "E_MATERIAL_SOURCE_CHANGED：素材在处理期间被改写，未写任何件"})
            return 2
        if approve and len(body) == 0:
            _emit_fail({"ok": False,
                        "error": "E_MATERIAL_EXCERPT_EMPTY：批准后 content 行为 0，"
                                 "摘录 0 字节；请至少保留一行 content 或改判"})
            return 2
        ex_text = body.decode("utf-8")
        plan = _material_plan_obj(source, raw, text, approved=True, excerpt={
            "path": os.path.basename(excerpt),
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
            "chars": len(_content_chars(ex_text)),
            "newline": nl,
            "segments_sha256": _material_segments_sha(_material_mixed_lines(lines)),
        }, lines=lines, segments_report=_old_sr, lines_spec=lines_spec)
    else:
        body = None
        plan = _material_plan_obj(source, raw, text, approved=False, excerpt=None,
                                  lines=lines if lines_spec is not None else None,
                                  lines_spec=lines_spec)

    # 0.8.1 A1：可疑指令行复核提示——出计划与 --approve 写摘录前都过一遍（stderr only；
    # stdout 保持单一 JSON 对象；不自动改 role、不动 plan.json 字节、不改 plan schema）。
    _sus = _material_suspect_lines(lines)
    if _sus:
        print("待复核：line %s 含制作指令词但判 content，请人工确认 role（不改原文）；"
              "亦见 plan.json：lines[].needs_review"
              % "/".join(str(x) for x in _sus), file=sys.stderr)
    payload = json.dumps(plan, ensure_ascii=False, indent=2).encode("utf-8")
    if approve:
        ok, werr = _material_write_pair(excerpt, body, out, payload)
    else:
        ok, werr = _material_write(out, payload)
    if not ok:
        _emit_fail({"ok": False, "error": "E_MATERIAL_WRITE：" + werr})
        return 2
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


def draft_check_main(draft, html, report=None, workdir=None, redact=False):
    """P1-04／075：包内文字稿预检（源码可见文本，不启 Edge、不渲图）。
    成功 rc=0 带 draft_ok；缺字 rc=1 E_DRAFT_MISMATCH；读不到／空稿 rc=2。
    这是快速预检，最终判据仍是 gate 的可见 DOM 快照。"""
    # #32 刀 M：--redact 下本函数所有 stderr 失败对象统一过 _redact_report（样板＝render 的 emit_failure）
    def _emit_fail(obj):
        if redact:
            obj = _redact_report(obj, _workdir_path(workdir))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
    # P0-A：--report 与稿／HTML 同址 → 不预检、不写一个字节
    if report:
        hit = _output_alias_hit([("report", os.path.abspath(report))],
                                [("draft", os.path.abspath(draft)),
                                 ("html", os.path.abspath(html))],
                                redact=redact, workdir=workdir)
        if hit:
            return _alias_refuse(hit)
    dt, derr = _draft_prelude(draft)
    if derr:
        _emit_fail({"ok": False, "error": derr})
        return 2
    try:
        src = io.open(html, encoding="utf-8").read()
    except OSError as e:
        _emit_fail({"ok": False, "error": "E_DRAFT_HTML_UNREADABLE：" + str(e)})
        return 2
    vis = _visible_text(src)
    field, fail = _draft_compare(dt, vis, draft, source_text=vis)
    err = None
    if fail:
        err = fail.replace("E_PAIR_MISMATCH", "E_DRAFT_MISMATCH", 1)
    result = {"ok": err is None, "schema": "yb-paperflow-draft-check/1",
              "draft_ok": field["content_chars"], "draft": field,
              "html": os.path.basename(html), "precheck_only": True}
    if err:
        result["error"] = err
        result["fails"] = [err]
    # #32 刀 N：--redact 下只换"给人看的那一份"（--report 件与 stdout）；
    # result 本身不动，rc 判定仍用 err。
    shown = _redact_report(result, _workdir_path(workdir)) if redact else result
    if _write_report(report, shown, redact=redact, workdir=workdir) == 2:
        return 2
    print(json.dumps(shown, ensure_ascii=False, indent=2))
    return 0 if err is None else 1


CONFIRM_SCHEMA = "yb-paperflow-confirmation/1"
CONFIRM_KINDS = ("chat", "email", "meeting", "ticket", "file", "other")
LOCK_SCHEMAS = ("yb-paperflow-draft-lock/1", "yb-paperflow-draft-lock/2")
_SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")


def _confirm_source_has_dir(source):
    """P1-03：锁内 confirmation.source 能否在扁平交付位保持——非字符串／空／绝对路径／带目录
    都不行。gate、deliver、report --verify 三处同一口径：只收锁同目录的裸文件名。"""
    if not isinstance(source, str) or not source.strip():
        return True
    if os.path.isabs(source):
        return True
    return os.path.dirname(source.replace("\\", "/")) not in ("", ".")


def _confirmation_read(confirm_path):
    """0.4.2：读确认来源文件原始字节并核格式（schema／kind／ref）。
    返回 (raw bytes, kind, ref, fail_detail 或 None)；detail 均以 confirm_ 开头。"""
    try:
        raw = io.open(confirm_path, "rb").read()
    except OSError as e:
        return None, None, None, "confirm_file_unreadable：" + str(e)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        return None, None, None, "confirm_json_invalid：" + str(e)
    if not isinstance(obj, dict):
        return None, None, None, "confirm_json_invalid：确认来源必须是 JSON 对象"
    if obj.get("schema") != CONFIRM_SCHEMA:
        return None, None, None, "confirm_schema：不是 " + CONFIRM_SCHEMA
    kind = obj.get("kind")
    if kind not in CONFIRM_KINDS:
        return None, None, None, "confirm_kind：kind 只允许 " + "/".join(CONFIRM_KINDS)
    ref = obj.get("ref")
    if not isinstance(ref, str) or not ref.strip():
        return None, None, None, "confirm_ref：ref 必须是非空字符串"
    return raw, kind, ref, None


def _confirmation_check(conf, lock_dir):
    """0.4.2：核 /2 锁里的 confirmation 字段，并按锁目录重读来源文件比对 SHA256／字节。
    返回 (confirmation 字段 dict, fail_msg 或 None)；checked=True 表示来源已重读且相符。"""
    field = {"checked": False}
    if not isinstance(conf, dict):
        return field, "E_DRAFT_LOCK detail=confirmation_missing：/2 锁缺 confirmation"
    kind, ref, source = conf.get("kind"), conf.get("ref"), conf.get("source")
    sha, nbytes = conf.get("sha256"), conf.get("bytes")
    field.update({"kind": kind, "ref": ref, "source": source,
                  "sha256": sha, "bytes": nbytes})
    msgs = []
    if kind not in CONFIRM_KINDS:
        msgs.append("E_DRAFT_LOCK detail=confirmation_kind：kind 只允许 "
                    + "/".join(CONFIRM_KINDS))
    if not isinstance(ref, str) or not ref.strip():
        msgs.append("E_DRAFT_LOCK detail=confirmation_ref：ref 必须是非空字符串")
    if not isinstance(source, str) or not source.strip() or os.path.isabs(source):
        msgs.append("E_DRAFT_LOCK detail=confirmation_source：source 必须是非空相对路径")
    if not isinstance(sha, str) or _SHA256_HEX.match(sha) is None:
        msgs.append("E_DRAFT_LOCK detail=confirmation_sha256：sha256 必须是 64 位小写 hex")
    if isinstance(nbytes, bool) or not isinstance(nbytes, int) or nbytes < 0:
        msgs.append("E_DRAFT_LOCK detail=confirmation_bytes：bytes 必须是非负整数")
    if msgs:
        return field, "; ".join(msgs)
    if _confirm_source_has_dir(source):
        # P1-03：与 deliver 同口径——带目录的来源在扁平交付位必断链，gate 这里就拒，
        # 不许 gate 绿、deliver 才拒。
        return field, ("E_DRAFT_LOCK detail=confirmation_source_subdir：锁内 confirmation.source=%r "
                       "带目录；交付位是扁平目录，落位即断链——gate 与 deliver 同口径拒收"
                       "（deliver 侧 E_DELIVER_CONFIRM_SUBDIR），请把来源文件放到锁同目录、"
                       "source 写裸文件名" % (source,))
    spath = os.path.join(lock_dir, source)
    if not os.path.isfile(spath):
        return field, "E_DRAFT_LOCK detail=confirmation_source_missing：来源文件不存在：" + source
    try:
        craw = io.open(spath, "rb").read()
    except OSError as e:
        return field, "E_DRAFT_LOCK detail=confirmation_source_missing：" + str(e)
    ch = hashlib.sha256(craw).hexdigest()
    if ch != sha:
        msgs.append("E_DRAFT_LOCK detail=confirmation_sha256 不符（来源 sha=%s）" % ch)
    if len(craw) != nbytes:
        msgs.append("E_DRAFT_LOCK detail=confirmation_bytes 不符（来源 bytes=%d）" % len(craw))
    if msgs:
        return field, "; ".join(msgs)
    field["checked"] = True
    return field, None


def _draft_lock_check(lock_path, draft_path):
    """0.4.0：核对客户确认时的 draft-lock 与当前文字稿是否同字节。
    0.4.2：/2 新锁另核确认来源（字段齐、来源在、SHA256／字节同）；/1 旧锁保持旧行为。
    返回 (lock 字段 dict, fail_msg 或 None)。"""
    try:
        obj = json.loads(io.open(lock_path, encoding="utf-8").read())
    except (OSError, ValueError) as e:
        return None, "E_DRAFT_LOCK detail=lock_unreadable：" + str(e)
    if not isinstance(obj, dict):
        return None, "E_DRAFT_LOCK detail=lock_type：draft-lock 必须是 JSON 对象"
    schema = obj.get("schema")
    if schema not in LOCK_SCHEMAS:
        return None, "E_DRAFT_LOCK detail=lock_schema：不是 " + "／".join(LOCK_SCHEMAS)
    try:
        raw = io.open(draft_path, "rb").read()
        dt = io.open(draft_path, encoding="utf-8").read()
    except OSError as e:
        return None, "E_DRAFT_LOCK detail=draft_unreadable：" + str(e)
    h = hashlib.sha256(raw).hexdigest()
    n = len(_content_chars(dt))
    bad = []
    if obj.get("sha256") != h:
        bad.append("sha256")
    if obj.get("bytes") != len(raw):
        bad.append("bytes")
    if obj.get("content_chars") != n:
        bad.append("content_chars")
    field = {"path": lock_path, "sha256": h, "bytes": len(raw),
             "content_chars": n, "checked": True}
    msgs = []
    if bad:
        msgs.append("E_DRAFT_LOCK detail=%s 不符（稿 sha=%s bytes=%d chars=%d；"
                    "锁 sha=%r bytes=%r chars=%r）"
                    % ("/".join(bad), h, len(raw), n,
                       obj.get("sha256"), obj.get("bytes"), obj.get("content_chars")))
    if schema == "yb-paperflow-draft-lock/2":
        cfield, cmsg = _confirmation_check(obj.get("confirmation"),
                                           os.path.dirname(os.path.abspath(lock_path)))
        field["confirmation"] = cfield
        if cmsg:
            msgs.append(cmsg)
    if msgs:
        return field, "; ".join(msgs)
    return field, None


def draft_lock_main(path, out=None, by=None, confirm=None, workdir=None,
                    redact=False):
    """0.4.0：把客户确认的文字稿冻成 draft-lock.json（不判断文风）。
    0.4.2：新锁 /2 必须带可核验的确认来源（--confirm），记其 SHA256／字节。"""
    # #32 刀 M：--redact 下本函数所有 stderr 失败对象统一过 _redact_report（样板＝render 的 emit_failure）
    def _emit_fail(obj):
        if redact:
            obj = _redact_report(obj, _workdir_path(workdir))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
    if not path:
        _emit_fail({"ok": False, "error": "draft-lock 需要文字稿路径"})
        return 2
    if not confirm:
        _emit_fail({"ok": False,
                          "error": "E_DRAFT_LOCK detail=confirm_source_required："
                                   "新锁必须带 --confirm <confirmation.json>（可核验的确认来源）"})
        return 2
    # P0-A：--out（含默认落点）与稿／确认来源同址 → 不读稿、不写锁
    if not out:
        out = os.path.splitext(path)[0] + ".lock.json"
    hit = _output_alias_hit([("out", os.path.abspath(out))],
                            [("draft", os.path.abspath(path)),
                             ("confirm", os.path.abspath(confirm))],
                            redact=redact, workdir=workdir)
    if hit:
        return _alias_refuse(hit)
    dt, err = _draft_prelude(path)
    if err:
        _emit_fail({"ok": False, "error": err})
        return 2
    try:
        raw = io.open(path, "rb").read()
    except OSError as e:
        _emit_fail({"ok": False, "error": "文字稿不可读：" + str(e)})
        return 2
    craw, kind, ref, cerr = _confirmation_read(confirm)
    if cerr:
        _emit_fail({"ok": False, "error": "E_DRAFT_LOCK detail=" + cerr})
        return 2
    try:
        source = os.path.relpath(os.path.abspath(confirm),
                                 os.path.dirname(os.path.abspath(out)))
    except ValueError:
        _emit_fail({"ok": False,
                          "error": "E_DRAFT_LOCK detail=confirm_source：确认来源与锁文件不在同一盘，"
                                   "source 无法记相对路径"})
        return 2
    source = source.replace(os.sep, "/")
    # P2-05：确认来源带目录 → 交付位（扁平）落位即断链；写锁前就拒，不写锁。
    if _confirm_source_has_dir(source):
        _emit_fail({"ok": False,
                          "error": "E_DRAFT_LOCK detail=confirm_source_subdir：确认来源 %r "
                                   "与锁不在同一目录（source=%r）；交付位是扁平目录，"
                                   "落位即断链——把 --confirm 与 --out 放同一目录"
                                   % (confirm, source)})
        return 2
    obj = {"schema": "yb-paperflow-draft-lock/2",
           "path": path,
           "sha256": hashlib.sha256(raw).hexdigest(),
           "bytes": len(raw),
           "content_chars": len(_content_chars(dt)),
           "locked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "confirmed_by": (by or "").strip(),
           "confirmation": {"kind": kind, "ref": ref, "source": source,
                            "sha256": hashlib.sha256(craw).hexdigest(),
                            "bytes": len(craw)},
           "package_version": _package_version()}
    rc = _write_report(out, obj, redact=redact, workdir=workdir)
    if rc == 2:
        return 2
    # #32 刀 N：只脱 stdout；--out 的锁文件是产物，一个字节不动
    print(json.dumps(_redact_report(obj, _workdir_path(workdir)) if redact else obj,
                     ensure_ascii=False, indent=2))
    return 0


def _term_normalize(s):
    """术语匹配归一化：剥 Markdown 反引号，稿／HTML／terms 都按裸词计。
    只影响匹配计数，不改写稿、不改 terms.json 原值。"""
    return (s or "").replace("`", "")


def _load_terms(path):
    """0.4.0：读 terms.json。preferred 必填；forbidden 可选；required 默认 false。"""
    try:
        obj = json.loads(io.open(path, encoding="utf-8").read())
    except (OSError, ValueError) as e:
        return None, "E_TERMS detail=terms_unreadable：" + str(e)
    if not isinstance(obj, dict):
        return None, "E_TERMS detail=terms_type：terms.json 必须是 JSON 对象"
    if obj.get("schema") != "yb-paperflow-terms/1":
        return None, "E_TERMS detail=terms_schema：不是 yb-paperflow-terms/1"
    raw = obj.get("terms")
    if not isinstance(raw, list) or not raw:
        return None, "E_TERMS detail=terms_empty：terms 必须是非空数组"
    out = []
    seen = set()
    for i, t in enumerate(raw):
        if not isinstance(t, dict):
            return None, "E_TERMS detail=term_type：第 %d 条不是对象" % (i + 1)
        pref = (t.get("preferred") or "").strip()
        pref_norm = _term_normalize(pref)
        if not pref or not pref_norm:
            return None, "E_TERMS detail=preferred_empty：第 %d 条缺 preferred" % (i + 1)
        if pref_norm in seen:
            return None, "E_TERMS detail=preferred_dup：%s 重复" % pref
        seen.add(pref_norm)
        forb = t.get("forbidden") or []
        if not isinstance(forb, list):
            return None, "E_TERMS detail=forbidden_type：%s 的 forbidden 必须是数组" % pref
        forb = [str(x).strip() for x in forb if _term_normalize(str(x).strip())]
        for f in forb:
            f_norm = _term_normalize(f)
            if f_norm in pref_norm or pref_norm in f_norm:
                return None, ("E_TERMS detail=terms_overlap：首选写法 %s 与禁用写法 %s 重叠"
                              "（归一化后禁用写法不得是首选写法的子串或超集，互相包含即判重叠）"
                              % (pref, f))
        out.append({"preferred": pref, "forbidden": forb,
                    "required": bool(t.get("required", False))})
    return {"path": path, "terms": out}, None


def _terms_check(dt, terms_obj, html_text=None):
    """0.4.0：术语锁定。检查禁用写法；required 术语必须在稿／图出现。
    0.4.1：匹配前剥反引号，`gate` 与 ```gate``` 同算一个裸词。
    返回 (field dict, fails list)。html_text=None 时只查文字稿（terms-check）。"""
    fails, detail = [], []
    dt_norm = _term_normalize(dt)
    html_norm = _term_normalize(html_text) if html_text is not None else None
    for t in terms_obj["terms"]:
        pref = t["preferred"]
        pref_norm = _term_normalize(pref)
        dcount = dt_norm.count(pref_norm)
        hcount = html_norm.count(pref_norm) if html_norm is not None else None
        for f in t["forbidden"]:
            f_norm = _term_normalize(f)
            dc = dt_norm.count(f_norm)
            hc = html_norm.count(f_norm) if html_norm is not None else 0
            if dc or hc:
                fails.append("E_TERMS detail=forbidden 术语“%s”的禁用写法“%s”命中（稿%d/图%d）"
                             % (pref, f, dc, hc))
        if t["required"] and dcount == 0:
            fails.append("E_TERMS detail=required_missing 术语“%s”未在文字稿出现" % pref)
        if t["required"] and hcount == 0:
            fails.append("E_TERMS detail=required_missing 术语“%s”未在 HTML 可见文字出现" % pref)
        detail.append({"preferred": pref, "required": t["required"],
                       "draft_count": dcount, "html_count": hcount})
    field = {"path": terms_obj["path"], "terms": len(terms_obj["terms"]),
             "checked": True, "detail": detail}
    return field, fails


def terms_check_main(path, terms_path, report=None, workdir=None, redact=False):
    """0.4.0：只查文字稿的术语锁定（渲图前预检）。"""
    # #32 刀 M：--redact 下本函数所有 stderr 失败对象统一过 _redact_report（样板＝render 的 emit_failure）
    def _emit_fail(obj):
        if redact:
            obj = _redact_report(obj, _workdir_path(workdir))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
    if not path or not terms_path:
        _emit_fail({"ok": False, "error": "terms-check 需要文字稿和 --terms"})
        return 2
    # P0-A：--report 与任一输入同址 → 不预检、不写一个字节
    if report:
        hit = _output_alias_hit([("report", os.path.abspath(report))],
                                [("draft", os.path.abspath(path)),
                                 ("terms", os.path.abspath(terms_path))],
                                redact=redact, workdir=workdir)
        if hit:
            return _alias_refuse(hit)
    dt, err = _draft_prelude(path)
    if err:
        _emit_fail({"ok": False, "error": err})
        return 2
    obj, terr = _load_terms(terms_path)
    if terr:
        _emit_fail({"ok": False, "error": terr})
        return 2
    field, fails = _terms_check(dt, obj)
    result = {"ok": not fails, "draft": path, "terms": field, "fails": fails}
    # #32 刀 N：同 draft-check——只换给人看的那一份；rc 判定仍用 fails。
    shown = _redact_report(result, _workdir_path(workdir)) if redact else result
    if report:
        rc = _write_report(report, shown, redact=redact, workdir=workdir)
        if rc == 2:
            return 2
    print(json.dumps(shown, ensure_ascii=False, indent=2))
    return 0 if not fails else 1


class _Checks(object):
    """P1-02：gate 统一检查记录器——每个具名检查登记 pass／fail／skip。
    checks_run＝实际执行数（pass＋执行了的 fail）；checks_failed＝fail 检查数；
    checks_skipped＝真实跳过项。required 检查跳过＝直接记 fail，不许 ok=true。"""

    def __init__(self):
        self.items = []

    def run(self, name, ok, msg=None, meta=None):
        """执行了一个检查：ok 记 pass，否则记 fail（msg 是 fails 原文）。
        210 §七：可选 meta——结构化机器判据（code／detail／link／target／
        slot／approx）；不带 meta 的既有调用原样工作，报告 schema 不升。"""
        item = {"name": name, "status": "pass" if ok else "fail",
                "executed": True, "message": None if ok else msg}
        if meta is not None:
            item["meta"] = meta
        self.items.append(item)
        return bool(ok)

    def skip(self, name, reason, required=False):
        """没执行的检查：required 直接记 fail（并进 skipped），否则只进 skipped。"""
        self.items.append({"name": name, "status": "fail" if required else "skip",
                           "executed": False, "required": bool(required),
                           "message": reason})
        return not required

    def summary(self):
        return {"checks_run": sum(1 for i in self.items if i["executed"]),
                "checks_passed": sum(1 for i in self.items
                                     if i["executed"] and i["status"] == "pass"),
                "checks_failed": sum(1 for i in self.items if i["status"] == "fail"),
                "checks_skipped": [i["name"] for i in self.items if not i["executed"]]}


_VOID_TAGS = frozenset(("area", "base", "br", "col", "embed", "hr", "img", "input",
                        "link", "meta", "param", "source", "track", "wbr"))


class _FootParser(HTMLParser):
    """P0-01：按 class token 识别 .foot 块——单引号／无引号／多类／额外属性／大小写一律认，
    不再用只认双引号的正则。注释、script/style 内容里的假标签不算。"""

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.stack = []           # 未闭合的 (tag, 是否 .foot)
        self.blocks = []          # 每个顶层 .foot 块内的 <i> 数（嵌套在 foot 里的不另起一块）
        self.pills = 0            # 所有 .foot 块内 <i> 起始标签合计

    def _has_foot(self, attrs):
        return any(k.lower() == "class" and "foot" in (v or "").lower().split()
                   for k, v in attrs)

    def handle_starttag(self, tag, attrs):
        if tag in _VOID_TAGS:
            return
        is_foot = self._has_foot(attrs)
        if is_foot and not any(f for _t, f in self.stack):
            self.blocks.append(0)
        self.stack.append((tag, is_foot))
        if tag == "i" and any(f for _t, f in self.stack):
            self.pills += 1
            self.blocks[-1] += 1

    def handle_startendtag(self, tag, attrs):
        pass                    # 自闭合标签不进栈，也不贡献 <i>

    def handle_endtag(self, tag):
        if tag in _VOID_TAGS:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]      # 与浏览器一致：连同里面没闭合的一起收
                break


def _foot_count(src):
    """数 HTML 里 class 含 foot token 的块，以及每块内部的 <i> 数。
    返回 (合计 foot_n, 每块 <i> 数的列表, 错误串)：结构缺失／块内合计 0 颗／解析异常一律给错误，
    不许静默放过。"""
    try:
        p = _FootParser()
        p.feed(src)
        p.close()
    except Exception as e:
        return None, [], ("E_PILL_STRUCTURE detail=parse_error：.foot 结构解析异常（%s：%s）"
                          % (type(e).__name__, e))
    if not p.blocks:
        return None, [], ("E_PILL_STRUCTURE detail=foot_missing：HTML 里没找到 class 含 foot 的块；"
                          "胶囊行宽／行数闸无从执行，不许静默跳过")
    if p.pills == 0:
        return None, p.blocks, ("E_PILL_STRUCTURE detail=foot_empty：.foot 块（%d 处）内 <i> 数为 0"
                                % len(p.blocks))
    if min(p.blocks) == 0:
        # 066 P2-01：多顶层 .foot 里某一块空也算结构缺失；054 P0-01 第 29 行
        # 要求「foot 内 <i> 数为 0 一律 fail」，只判全局 p.pills 会放过 [0,4]。
        return None, p.blocks, ("E_PILL_STRUCTURE detail=foot_empty：.foot 块（%d 处）中有一块内 <i> 数为 0（%s）"
                                % (len(p.blocks), "+".join(str(b) for b in p.blocks)))
    return p.pills, p.blocks, None


_PAIR_SHA_RE = re.compile(r"^[0-9a-f]{16}$")


def _validate_pair(pair_path, html_path, png_path, canvas=None, raw_html=None,
                   raw_png=None, raw_pair=None, png_dims=None, rec=None):
    """C04/C24 共用：pair 结构＋路径＋哈希＋字节＋画布＋模板画布一把核。
    返回 (pair_obj, fails, checks)。checks 只统计本函数核过的项，不充数；
    传 rec（gate 的 _Checks）时每个具名检查同步登记（P1-02）。"""
    fails = []
    checks = {"run": 0, "failed": 0, "skipped": []}

    def ck(name, cond, msg):
        checks["run"] += 1
        if not cond:
            checks["failed"] += 1
            fails.append(msg)
        if rec is not None:
            rec.run(name, bool(cond), None if cond else msg)
        return bool(cond)

    if not pair_path:
        ck("pair.required", False, "E_PAIR_MISMATCH detail=pair_required：gate 必须带 --pair")
        return None, fails, checks
    try:
        if raw_pair is not None:
            obj = json.loads(raw_pair.decode("utf-8"))
        else:
            obj = json.loads(io.open(pair_path, encoding="utf-8").read())
    except Exception as e:
        ck("pair.read", False, "E_PAIR_MISMATCH pair 读取失败：" + str(e))
        return None, fails, checks
    ck("pair.read", True, "")
    if not isinstance(obj, dict):
        ck("pair.type", False, "E_PAIR_MISMATCH detail=type：pair 顶层必须是对象")
        return None, fails, checks
    ck("pair.type", True, "")

    ck("pair.schema", obj.get("schema") == "paperflow.pair.v1",
       "E_PAIR_MISMATCH detail=schema：schema 必须是 paperflow.pair.v1（实为 %r）"
       % (obj.get("schema"),))
    pv = _package_version()
    ck("pair.package_version", bool(obj.get("package_version")) and obj.get("package_version") == pv,
       "E_PAIR_MISMATCH detail=package_version：pair=%r 当前包=%r"
       % (obj.get("package_version"), pv))

    tpl = obj.get("template")
    tpl_ok = isinstance(tpl, str) and tpl in TEMPLATE_CANVAS
    ck("pair.template", tpl_ok,
       ("E_PAIR_MISMATCH detail=template：%r 不在 TEMPLATE_CANVAS（允许 %s）；"
        "pair 由 build 生成时用 build <html> <png> --template <name>")
       % (tpl, ", ".join(sorted(TEMPLATE_CANVAS))))

    actual = {}
    for sec, path, raw in (("html", html_path, raw_html), ("png", png_path, raw_png)):
        ap = os.path.realpath(os.path.abspath(path))
        actual[sec] = {"path": ap, "base": os.path.basename(ap),
                       "bytes": len(raw) if raw is not None else os.path.getsize(ap),
                       "sha16": hashlib.sha256(raw if raw is not None else io.open(ap, "rb").read()).hexdigest()[:16]}
        ent = obj.get(sec)
        ck("pair.%s.dict" % sec, isinstance(ent, dict),
           "E_PAIR_MISMATCH detail=%s_type：%s 段必须是对象" % (sec, sec))
        if not isinstance(ent, dict):
            continue
        rp = ent.get("path")
        rel_ok = isinstance(rp, str) and rp and not os.path.isabs(rp)
        ck("pair.%s.path_relative" % sec, rel_ok,
           "E_PAIR_MISMATCH detail=%s_path：path 必须是非空相对路径（实为 %r）" % (sec, rp))
        if rel_ok:
            pdir = os.path.dirname(os.path.abspath(pair_path))
            joined = os.path.realpath(os.path.join(pdir, rp))
            ck("pair.%s.path_basename" % sec, os.path.basename(rp) == actual[sec]["base"],
               "E_PAIR_MISMATCH detail=%s_basename：path 指向 %s，实件是 %s"
               % (sec, os.path.basename(rp), actual[sec]["base"]))
            ck("pair.%s.path_realpath" % sec, os.path.normcase(joined) == os.path.normcase(actual[sec]["path"]),
               "E_PAIR_MISMATCH detail=%s_realpath：pair path 与实件不是同一文件（%s vs %s）"
               % (sec, joined, actual[sec]["path"]))
        sh = ent.get("sha256_16")
        ck("pair.%s.sha256_16" % sec, isinstance(sh, str) and bool(_PAIR_SHA_RE.match(sh)) and sh == actual[sec]["sha16"],
           "E_PAIR_MISMATCH detail=%s_sha256_16：pair=%r 实测=%s（须 16 位小写 hex）"
           "；若你确信没改过图：先用 Get-FileHash／Python 复算落盘值，"
           "并检查 PNG 是否被外部改写／加了元数据（如“AI 生成”盖章）——"
           "pair 记的是当初渲染的字节，文件被动过就对不上"
           % (sec, sh, actual[sec]["sha16"]))
        by = ent.get("bytes")
        ck("pair.%s.bytes" % sec, isinstance(by, int) and not isinstance(by, bool) and by > 0 and by == actual[sec]["bytes"],
           "E_PAIR_MISMATCH detail=%s_bytes：pair=%r 实测=%d（须正整数）"
           "；字节数不符同样是“文件被外部改写”的强信号（重存／加元数据／换编码都会变），"
           "先复算实际字节再判断"
           % (sec, by, actual[sec]["bytes"]))

    pc = obj.get("canvas")
    ck("pair.canvas.dict", isinstance(pc, dict),
       "E_PAIR_MISMATCH detail=canvas_type：canvas 必须是对象")
    if isinstance(pc, dict):
        cw0, ch0 = pc.get("width"), pc.get("height")
        ck("pair.canvas.positive", isinstance(cw0, int) and not isinstance(cw0, bool) and cw0 > 0
           and isinstance(ch0, int) and not isinstance(ch0, bool) and ch0 > 0,
           "E_PAIR_MISMATCH detail=canvas_value：canvas 宽高须正整数（实为 %r/%r）" % (cw0, ch0))
    else:
        cw0 = ch0 = None

    if png_dims is None:
        ck("png.dims", False, "E_PAIR_MISMATCH detail=png_dims：读不到 PNG 尺寸")
    else:
        ck("png.dims", True, "")
        pw, ph = png_dims
        ck("pair.canvas.equals_png", (cw0, ch0) == (pw, ph),
           "E_PAIR_MISMATCH detail=canvas_png：pair %sx%s ≠ PNG %dx%d"
           % (cw0, ch0, pw, ph))
        if tpl_ok:
            tw, th = TEMPLATE_CANVAS[tpl]
            ck("template.canvas.equals_png", (tw, th) == (pw, ph),
               "E_PAIR_MISMATCH detail=template_canvas：%s 官方画布 %dx%d ≠ PNG %dx%d"
               % (tpl, tw, th, pw, ph))
        if canvas:
            try:
                cw1, ch1 = _parse_canvas(canvas)
            except Exception:
                cw1 = ch1 = None
            ck("cli.canvas.parse", cw1 is not None,
               "E_PAIR_MISMATCH detail=canvas_parse：--canvas 不是 WxH：%r" % (canvas,))
            if cw1 is not None:
                ck("pair.canvas.equals_cli", (cw0, ch0) == (cw1, ch1),
                   "E_PAIR_MISMATCH detail=canvas_cli：pair %sx%s ≠ --canvas %dx%d"
                   % (cw0, ch0, cw1, ch1))
                ck("template.canvas.equals_cli", tpl_ok and TEMPLATE_CANVAS[tpl] == (cw1, ch1),
                   "E_PAIR_MISMATCH detail=template_cli：%s 官方画布 ≠ --canvas %dx%d"
                   % (tpl, cw1, ch1))
    return obj, fails, checks


def _gate_input(path, raw=None):
    """给 gate /2 报告记一个输入：路径只留 basename，SHA256／bytes 不脱敏。
    raw 非 None 时直接用已 capped 的主件字节，不再按路径重读。"""
    if raw is not None:
        return {"path": os.path.basename(path),
                "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    h, n = _sha_file_capped(path)
    return {"path": os.path.basename(path), "sha256": h, "bytes": n}


def gate(png, html, lang="cn", canvas=None, natural=None, slack_max=100, report=None,
         workdir=None, pair=None, edge=None, draft=None, draft_lock=None, terms=None,
         redact=False, no_ascii=False, material_plan=None):

    # #33 刀 B：本函数 stderr 失败对象统一出口——redact=True 时过 _redact_report 再打印（样板＝刀 M 的 _emit_fail）
    def _emit_fail(obj):
        if redact:
            obj = _redact_report(obj, _workdir_path(workdir))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)

    # P0-A：--report 与任一输入同址 → 不跑闸、不写一个字节（先于任何读／Edge／workdir）
    _inputs = [("png", os.path.abspath(png)), ("html", os.path.abspath(html))]
    for _flag, _p in (("pair", pair), ("draft", draft),
                      ("draft-lock", draft_lock), ("terms", terms),
                      ("material-plan", material_plan)):
        if _p:
            _inputs.append((_flag, os.path.abspath(_p)))
    if report:
        hit = _output_alias_hit([("report", os.path.abspath(report))], _inputs,
                                redact=redact, workdir=workdir)
        if hit:
            return _alias_refuse(hit)
    # P0-G：入口先落失败占位；缺件也必须在同一路径上覆盖旧绿报告。
    if report:
        _placeholder = {
            "schema": "yb-paperflow-gate/2", "ok": False,
            "error": "E_GATE_EARLY_EXIT 闸未完成：失败占位（完整跑完才写正式报告）",
            "fails": ["E_GATE_EARLY_EXIT 闸未完成：失败占位（完整跑完才写正式报告）"],
            "package_version": _package_version(), "checked_lang": lang,
        }
        if _write_report(report, _placeholder, redact=redact, workdir=workdir) == 2:
            return 2
    # P2-01：缺件判 E_GATE_INPUT，并把占位改成具体缺件错误。
    for _role, _p in (("png", png), ("html", html)):
        if not os.path.isfile(_p):
            msg = "E_GATE_INPUT detail=%s_missing：%s" % (_role, _p)
            if report:
                _missing = {"schema": "yb-paperflow-gate/2", "ok": False,
                            "error": msg, "fails": [msg],
                            "package_version": _package_version(), "checked_lang": lang}
                if redact:
                    _missing = _redact_report(_missing, _workdir_path(workdir))
                if _write_report(report, _missing, redact=redact, workdir=workdir) == 2:
                    return 2
            _emit_fail({"ok": False, "error": msg})
            return 2
    fails, notes = [], []
    rec = _Checks()

    def rf(name, ok, msg=None, meta=None):
        """跑一个必检项：不过就把判词原文进 fails。meta 可选（210 §七）。"""
        good = rec.run(name, ok, msg, meta=meta)
        if not good and msg:
            fails.append(msg)
        return good

    def rskip(name, reason, required=False):
        """没跑的检查：required 直接判不过，不许 ok=true。"""
        if not rec.skip(name, reason, required=required):
            fails.append("E_CHECK_SKIPPED %s 未执行（必检项被跳过）：%s" % (name, reason))

    rf("lang.valid", lang in ("cn", "en"),
       "E_LANG_INVALID：--lang 只允许 cn／en（实为 %r）" % (lang,))

    def _gate_early_fail(msg, report, lang):
        """#29 P1-D：预检早退也要把真错写进 --report（与缺件路径同模式），
        并附 fails_view（码在 _GATE_FAIL_HINTS 即带 advice／pitfalls 锚）。
        report=None 只打 stderr；先写报告、后打 stderr；写失败直接 rc=2。
        #30 P1-1：--redact 时报告与 stderr 对象同脱敏（与主路径 L8349 同口径），
        用 _workdir_path 只算路径、不建目录。"""
        _wd = _workdir_path(workdir) if redact else None
        if report:
            bad = {"schema": "yb-paperflow-gate/2", "ok": False,
                   "error": msg, "fails": [msg],
                   "fails_view": _gate_fails_view([msg]),
                   "package_version": _package_version(), "checked_lang": lang}
            if redact:
                bad = _redact_report(bad, _wd)
            if _write_report(report, bad, redact=redact, workdir=workdir) == 2:
                return 2
        _err = {"ok": False, "error": msg}
        if redact:
            _err = _redact_report(_err, _wd)
        print(json.dumps(_err, ensure_ascii=False), file=sys.stderr)
        return 2

    def _gate_input_fail(detail, text):
        msg = "E_GATE_INPUT detail=%s：%s" % (detail, text)
        _wd = _workdir_path(workdir) if redact else None
        if report:
            _bad = {"schema": "yb-paperflow-gate/2", "ok": False,
                    "error": msg, "fails": [msg],
                    "package_version": _package_version(), "checked_lang": lang}
            if redact:
                _bad = _redact_report(_bad, _wd)
            if _write_report(report, _bad, redact=redact, workdir=workdir) == 2:
                return 2
        _err = {"ok": False, "error": msg}
        if redact:
            _err = _redact_report(_err, _wd)
        print(json.dumps(_err, ensure_ascii=False), file=sys.stderr)
        return 2
    try:
        raw = _read_bytes_capped(png)
    except _DeliverInputTooLarge as e:
        return _gate_input_fail(
            "single_file",
            "role=png 单件超过上限（读到 %d B，上限 %d B＝%.1f MiB）"
            % (e.n, e.limit, e.limit / (1024.0 * 1024.0)))
    except OSError as e:
        return _gate_input_fail("png_read", "PNG 读取失败（%s）" % _oserr_brief(e))
    try:
        raw_html = _read_bytes_capped(html)
    except _DeliverInputTooLarge as e:
        return _gate_input_fail(
            "single_file",
            "role=html 单件超过上限（读到 %d B，上限 %d B＝%.1f MiB）"
            % (e.n, e.limit, e.limit / (1024.0 * 1024.0)))
    except OSError as e:
        return _gate_input_fail("html_read", "HTML 读取失败（%s）" % _oserr_brief(e))
    try:
        src = raw_html.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as e:
        return _gate_input_fail("html_encoding", "HTML 不是 UTF-8（%s）" % e)
    png_hash16 = hashlib.sha256(raw).hexdigest()[:16]
    html_hash16 = hashlib.sha256(raw_html).hexdigest()[:16]

    # C25：可见 DOM 快照是 draft／terms／CJK／直引号／胶囊实测的最终判据；
    # 源码正则只留作预检／诊断（src_text，precheck_only），失败绝不回退。
    src_text = _visible_text(src)
    # 0.0) 素材闸提前：混排／计划问题在启 Edge 之前就拒，判词不被 DOM 失败掩盖
    material_field = None
    draft_text = None
    if material_plan and not draft:
        return _gate_early_fail("gate 的 --material-plan 必须和 --draft 一起用",
                                report, lang)
    if draft:
        draft_text, derr = _draft_prelude(draft)
        if derr:
            return _gate_early_fail(derr, report, lang)
        if material_plan:
            material_field, merr = _material_gate_check(material_plan, draft, draft_text)
            if merr:
                if report:
                    _bad = {"schema": "yb-paperflow-gate/2", "ok": False,
                            "error": merr, "fails": [merr],
                            "package_version": _package_version(),
                            "checked_lang": lang}
                    if redact:
                        _bad = _redact_report(_bad, _workdir_path(workdir))
                    if _write_report(report, _bad, redact=redact, workdir=workdir) == 2:
                        return 2
                _emit_fail({"ok": False, "error": merr})
                return 2
            notes.append("material：计划已批准，excerpt 指纹与 --draft 相符"
                         "（action %d 行，含混排 %d 行）"
                         % (len(material_field.get("action_lines") or []),
                            len(material_field.get("mixed_lines") or [])))
            _msr = material_field.get("segments_report")
            if isinstance(_msr, dict):
                notes.append("material.segments_low=%d" % int(_msr.get("low") or 0))
                notes.append("material.segments_skipped=%d"
                             % int(_msr.get("skipped") or 0))
        else:
            _mlines, _mcontent, _maction, _mnl = _material_lines(draft_text)
            if _maction:
                msg = ("E_DRAFT_MATERIAL_MIXED：--draft 含 %d 行制作指令（行 %s）；"
                       "先跑 material-plan 出计划、人工审后 --approve --excerpt，"
                       "再把摘录当 --draft"
                       % (len(_maction),
                          ",".join(str(n) for n in _maction[:10])))
                return _gate_early_fail(msg, report, lang)
    dom_snapshot = None
    dom_error = None
    try:
        dom_snapshot = _visible_dom_snapshot(html, edge=edge, workdir=workdir)
        rf("dom.snapshot", True)
        notes.append("可见 DOM 快照：内容字 %d，VT sha256=%s（两次一致）"
                     % (dom_snapshot["chars"], dom_snapshot["sha256"][:16]))
    except (Exception, SystemExit) as e:
        # 066 P1-01 兜底：快照层已把 Edge 启动失败转成 RuntimeError；这里再接
        # 一次 SystemExit，任何漏网路径都不许穿透 gate（不落报告／traceback）。
        dom_error = str(e)
        if isinstance(e, SystemExit) and "E_DOM_SNAPSHOT" not in dom_error:
            dom_error = "E_DOM_SNAPSHOT detail=edge_rc：Edge 启动失败（%s）" % dom_error
        rf("dom.snapshot", False, dom_error)
        notes.append("可见 DOM 快照失败，draft／terms／CJK／直引号／胶囊实测均未执行"
                     "（fail closed，不回退源码正则）")

    # ── 155 单 C（S02）：gate 泳道连接六码（NO_ROUTE 在 link 命令侧，gate 不重复发）──
    # 触发（151 §4.6＋208 刀3 簇B）：源码声明 ∨ 源码容器 ∨ 浏览器 links 非空
    # ∨ 源码含子文档载体且字面有连接语义（见下方 _b_subdoc）——任一即进入连接闸；
    # 三者全空（真零连接）才整体跳过、不判任何 E_LINK*（旧件全绿、报告形态不变）。
    # 声明解析复用 _parse_swim_decls（禁全文正则）。
    # 几何（151 §4.5/§4.6＋K1）：复用上面已采样的同次 dom_snapshot（含 geom），零新增 Edge。
    # 坐标基准（§二.2）：path d 是 .lanes 局部坐标（link 写入时已减 lanes.left/top），
    # geom node rect 是视口坐标——判几何前把 path 点加回 (lanes.left, lanes.top) 统一。
    # 阈值同源（§二.4）：线↔卡用 _LINK_BAND_PAD=2.0（外扩 rect 后判相交）；_LINK_GAP／
    # _LINK_EDGE_MARGIN 仍归 link 命令侧，gate 不另写一套数。
    link_decls = None
    link_node_ids = []
    link_container = None
    link_markers = {}
    link_containers = []
    _src_sc = _src_ec = 0
    _container_strays = []
    try:
        link_decls, link_node_ids, link_container, link_markers, link_containers, \
            _src_sc, _src_ec, _container_strays = _parse_swim_decls(src)
    except ValueError as e:
        rf("link.decl", False, str(e))
        # 221 刀2（P1）：解析明拒（如 detail=self_closing）后声明归一为空表——
        # 否则后续 len()／for 迭代 None 会炸成 Traceback，让入口失败占位
        # （E_GATE_EARLY_EXIT）顶掉真因。gate 继续跑完写真报告（rc=1）。
        link_decls = []
    # ── 155 单 C（S02）＋196（方案 B）：191/193 的正则计数兜底门在此删除——计数与
    # 取 path 全部收归同一个 HTMLParser（声明权威），不再在源码层面"猜渲染树"（190
    # 剥注释、191/193 剥 script/style 三次修补的历史使命完成）。纵深换成
    # data-link-count 比对（见下方 gate 内判定）：容器 svg 上的计数由 link --apply
    # 写、无法在容器内伪造，不依赖源码正则（195 §二）。
    # 208 刀3 簇B：入口三选一——源码声明 ∨ 源码容器 ∨ 浏览器 payload.links 非空
    # （运行时 createElementNS 造线的件原版整段跳过＝假绿，B1 实证）。另设
    # 子文档入口：源码含 <iframe>/<frame>/<object>/srcdoc 且字面含连接语义
    # （swim-links/swim-link，含 srcdoc 属性值里的转义文本）——探针不跨文档，
    # 子文档里的连接既画得出也判不到，进入后 fail closed 判 subdocument
    # （宁红勿绿；NEW_zero_decl_iframe_srcdoc 实证）。
    _b_links = ((dom_snapshot or {}).get("link") or {}).get("links") or []
    # 210 刀3D（209 簇D）：子文档入口改 HTMLParser 语义扫描——实体拆词
    # （&#x6c;／&#108;／&amp;#x6c;）、二次转义、大小写、嵌套 srcdoc 都在
    # 解码层命中，不再依赖原始 src 的连续字面正则（旧口径一件假绿实证）。
    try:
        _b_subdoc, _b_subdoc_detail = _scan_subdoc_semantics(src)
    except Exception as _sd_e:
        _b_subdoc = True
        _b_subdoc_detail = ("扫描异常 fail closed（%s：%s）"
                            % (type(_sd_e).__name__, _sd_e))
    if link_decls or link_containers or _b_links or _b_subdoc \
            or _container_strays:
        geom = (dom_snapshot or {}).get("geom") or {}
        lanes_rect = geom.get("lanes") or {}
        node_map = {}
        for n in (geom.get("nodes") or []):
            node_map[n["id"]] = n
        # 210 刀3A（209 簇A）：容器准入层 fail closed——svg.swim-links 的直接
        # 子级只允许 defs／g.swim-link／注释与空白；其余绘制元素（裸 path／
        # 换皮 circle/polyline/polygon/rect/use/image/text 与未声明 g 套壳）
        # 逐处报 container_stray。该红是**源码侧事实**，不因 LINK 停机而吞；
        # 也不停其它声明的几何判定（裸线＋真压卡线两红并报，防遮蔽）。
        for _cs_tag, _cs_pos, _cs_ci in (_container_strays or []):
            rf("link.container_stray", False,
               "E_LINK_DECL detail=container_stray：容器 #%d 的直接子级出现未声明"
               "的绘制元素 <%s>（行 %d）——连接只走 g.swim-link 声明，该几何既"
               "不进 link_decls 也无从判相交；删掉或改成声明"
               % (_cs_ci + 1, _cs_tag, (_cs_pos or (0, 0))[0]),
               meta={"code": "E_LINK_DECL", "detail": "container_stray",
                     "container": _cs_ci, "tag": _cs_tag})
        if dom_snapshot is None:
            # 快照失败且页面带连接声明：几何无从判，必检项按跳过判不过（fail closed）
            rskip("link.checks", "可见 DOM 快照失败，连接声明几何无从判", required=True)
        else:
            # ── 201 C2（T2）＋206 刀 3：模式判定改**源码侧裁决**——源码存在
            # svg.swim-links 容器即要求 dom 模式；payload 缺 caps/link 能力声明即
            # E_LINK_CAPS_MISSING 红、禁静默降级 legacy（205 B5c/B5d 实证：同一
            # 件 HTML 只差"caps 在不在 payload"，摘 caps 即从红转绿）。caps 由
            # payload 自述可被页内改写，源码容器数是改不动的权威。legacy_source
            # 只留给「源码无容器」的真旧件（仍绿不误伤，附 E_LINK_LEGACY_MODE
            # 警告级提示：本闸未消费浏览器几何，仅最小 native/uc 对平）。
            _c2_payload = dom_snapshot.get("link")
            # 208 刀3 簇D：停机标志初始化上移——原版在此段之后有一行**无条件**
            # `_c2_stop = False`，把上游 CAPS_MISSING／TAMPER 置的停机必然清掉
            # （静态事实坐实：置停紧接被清，几何主循环又无守卫＝停机从未兑现，
            # B5 双红/D1 四红实证）。现改为：初始化在此，下游用累积语义，不再
            # 有无条件重置。
            _c2_stop = False
            # 208 刀3 簇B3：子文档 fail closed——探针不跨文档，子文档里的连接
            # 既画得出也判不到（不可复核），源码含子文档载体且字面有连接语义
            # 即红（宁红勿绿；NEW_zero_decl_iframe_srcdoc 实证）。
            if _b_subdoc:
                rf("link.geometry", False,
                   "E_LINK_DECL detail=subdocument：%s——探针不跨文档，子文档里的"
                   "连接判不到（几何不可复核），fail closed 宁红勿绿"
                   % (_b_subdoc_detail or "源码含子文档载体且连接语义在子文档内"),
                   meta={"code": "E_LINK_DECL", "detail": "subdocument",
                         "reason": str(_b_subdoc_detail or "")[:200]})
                _c2_stop = True
            if link_containers:
                if isinstance(_c2_payload, dict) and "link" in (_c2_payload.get("caps") or []):
                    _c2_mode = "dom"
                else:
                    _c2_mode = "legacy_source"   # 名义模式；CAPS_MISSING 红停几何
                    rf("link.geometry", False,
                       "E_LINK_CAPS_MISSING：源码存在 %d 个 svg.swim-links 容器即"
                       "要求 dom 模式，浏览器 payload 缺 caps/link 能力声明——页内"
                       "脚本可摘 caps 强制静默降级 legacy 绕开整套现代防护（205 "
                       "B5d 实证），禁静默降级，LINK 几何不采信"
                       % len(link_containers))
                    # 206 刀 3-4：本闸未消费浏览器几何（caps 缺失停）——legacy
                    # 走法警告必须可见（196 架构下"有声明必有容器"，可达的
                    # legacy 走法＝本路径；真旧件无声明整段跳过、无判无警）。
                    notes.append("E_LINK_LEGACY_MODE（警告级 P2，不判红）：caps 缺失"
                                 "停几何，本闸未消费浏览器几何——连接面仅源码侧证据"
                                 "（206 刀 3）")
                    _c2_stop = True
            else:
                _c2_mode = "legacy_source"
                notes.append("E_LINK_LEGACY_MODE（警告级 P2，不判红）：源码无 "
                             "svg.swim-links 容器（真旧件口径），走 legacy_source "
                             "纯源码几何——本闸未消费浏览器几何，仅跑最小 native/uc "
                             "对平（206 刀 3）")
                rf("link.legacy_mode", True)
            _c2_declared = 0     # dom 模式：LINK 判据已给结论（红或绿）的声明数
            _c2_dom_links = []   # 204 刀 2：浏览器 LINK 有序列表（遍历权威）
            _c2_order_bad = False  # 204 刀 2：数量相等但按序字段不符
            # 206 刀 2：uc 三源对平——源码侧正则实数（<script> 开标数＋剥
            # script/style 后标记内 on* 事件属性数）、浏览器侧探针实数、payload
            # 自述＋镜像双写；任何不一致＝payload 被页内脚本改写（205 B4 实证：
            # toJSON 把 uc 写成 0，禁脚本对照随之被跳过），E_DOM_TAMPER 停几何。
            # dom/legacy 两模式共用（legacy 不再是"无防护后门"，与 206 刀 3 同源）。
            if isinstance(_c2_payload, dict):
                # 208 刀3 簇E：源码侧计数改与 LINK 声明同源的 _SwimLinkParser
                # 通道（一次解析同产）——正则剥注释会被 <!-->、--!>、未闭合
                # 注释、<script> 内 "<!--" 逐个打败；行内 app 内存值由上方
                # _parse_swim_decls 返回（HTMLParser 语义：注释/script/style
                # 内假标签天然不计，E1 注释件不再误红）。
                _src_scripts = _src_sc
                _src_events = _src_ec
                _b_scripts = (_c2_payload.get("user_script_count") or 0)
                _b_scripts_m = (_c2_payload.get("user_script_count_mirror") or 0)
                _b_events = (_c2_payload.get("event_attr_count") or 0)
                _b_events_m = (_c2_payload.get("event_attr_count_mirror") or 0)
                if ((_src_scripts, _src_events) != (_b_scripts, _b_events)
                        or (_b_scripts, _b_events) != (_b_scripts_m, _b_events_m)):
                    rf("link.geometry", False,
                       "E_DOM_TAMPER detail=uc_mismatch：uc 三源对平不符——源码侧"
                       " script=%d／on*=%d，payload 自述 %s/%s、镜像 %s/%s；payload"
                       " 自述字段可被页内脚本改写（205 B4 实证），两源不一致即红，"
                       "LINK 不采信"
                       % (_src_scripts, _src_events, _b_scripts, _b_events,
                          _b_scripts_m, _b_events_m))
                    _c2_stop = True
            # 206 刀 3：legacy 分支最小防护——legacy 走法（现架构可达面＝caps
            # 缺失件）不再是无防护后门：payload 在场时至少核
            # Function.prototype.toString 原生性（nativeOf 全链的地基；被劫则
            # 一切 native 判读不可信）＋uc 对平已在上方共用。
            if (_c2_mode == "legacy_source" and not _c2_stop
                    and isinstance(_c2_payload, dict)):
                _c2_nat = _c2_payload.get("native")
                _c2_fts = (_c2_nat.get("Function_toString")
                           if isinstance(_c2_nat, dict) else None)
                if _c2_fts is not True:
                    rf("link.geometry", False,
                       "E_DOM_TAMPER detail=native_legacy：legacy 分支最小 native "
                       "检查不过（Function.prototype.toString 原生性=%r）——legacy "
                       "不再是无防护后门（206 刀 3），LINK 相关数据不采信" % _c2_fts)
                    _c2_stop = True
            if _c2_mode == "dom":
                if not isinstance(_c2_payload.get("links"), list):
                    # T2：探针声明支持 link 却没给出 links 数据＝版本打架，fail closed 停
                    rf("link.geometry", False,
                       "E_LINK_PROBE_ABSENT：探针声明支持 link（caps 含 link）但没有"
                       "给出 links 数据——版本打架必须停，用当前包的探针重渲后再 gate")
                    _c2_stop = True
                else:
                    # 204 刀 2（P0-Ⅱ）：遍历权威＝浏览器 payload.links **有序列表**
                    # （querySelectorAll 文档序），禁止四元组 dict 折叠——同键多条
                    # 逐条保留（203 B9 静态同四元组假绿根因）。每个 DOM item 都
                    # 逐条做几何，一条不吞。
                    _c2_dom_links = [it for it in (_c2_payload.get("links") or [])
                                     if isinstance(it, dict)]
                    # 204 刀 2：E_LINK_DUP_LINK——四元组（from/to/kind/sig）全同的
                    # 重复声明即红；from/to 相同但 kind 或 sig 不同（同一对卡的
                    # 不同关系）属合法，不触发本码。
                    _dup_keys = []
                    _seen4 = set()
                    for lk in link_decls:
                        _s4 = None
                        for k, v in lk["attrs"]:
                            if k.lower() == "data-link-sig":
                                _s4 = v
                                break
                        _k4 = (str(lk.get("from")), str(lk.get("to")),
                               str(lk.get("kind")), str(_s4))
                        if _k4 in _seen4 and _k4 not in _dup_keys:
                            _dup_keys.append(_k4)
                        _seen4.add(_k4)
                    if _dup_keys:
                        rf("link.dup_link", False,
                           "E_LINK_DUP_LINK：%s——四元组（from/to/kind/sig）全同的"
                           "重复声明（同一关系画多条线会让浏览器采到多条同键线，"
                           "对平与几何都被折叠）；from/to 相同但 kind 或 sig 不同"
                           "属合法关系不在此判"
                           % "；".join("/".join(k) for k in _dup_keys))
                # 206 刀 2：Object.prototype 自有键快照对平——白名单外新增键即红
                #（任何原型扩展都可改写 payload 的 JSON 序列化，205 B4 同族手法）。
                if not _c2_stop and isinstance(_c2_payload.get("native"), dict):
                    _opk = _c2_payload["native"].get("op_keys")
                    if isinstance(_opk, list):
                        _opk_extra = sorted({str(_k) for _k in _opk} - _LINK_OP_KEYS)
                        if _opk_extra:
                            rf("link.geometry", False,
                               "E_DOM_TAMPER detail=proto_key：Object.prototype 自有"
                               "键快照出现白名单外新键 %s——原型被页内脚本扩展（JSON"
                               " 序列化可被 toJSON 等新键劫持，205 B4 同族），LINK "
                               "不采信" % "、".join(_opk_extra))
                            _c2_stop = True
                # 连接段修复刀1 腿A（独立复核补丁2 口径）：几何自洽性交叉——points
                # （CTM 通道）与 rect（getBoundingClientRect 通道）必须相容。
                # 任一条 path 的采样点跑到自身 rect 外扩之外＝两条通道说法不一，
                # 页内脚本改了其中之一（onload 平移 getScreenCTM、恒返
                # getPointAtLength 均在此暴露；两条通道统一平移则相对关系不变），
                # 停几何、不采信。放在 native_ok 判之前：它不依赖原生性判定，
                # 是 A 簇的核心腿。
                if not _c2_stop and _c2_mode == "dom":
                    _sb_bad = []
                    for _lkx in (_c2_payload.get("links") or []):
                        if not isinstance(_lkx, dict):
                            continue
                        for _px in (_lkx.get("paths") or []):
                            if not isinstance(_px, dict):
                                continue
                            _sb = _px.get("self_bad")
                            if isinstance(_sb, int) and _sb > 0:
                                _sb_bad.append("%s→%s(%d点)" % (
                                    _lkx.get("from"), _lkx.get("to"), _sb))
                    if _sb_bad:
                        rf("link.geometry", False,
                           "E_DOM_TAMPER detail=geom_self_inconsistent：采样点经 "
                           "getScreenCTM 落位后越出自条 path 的 "
                           "getBoundingClientRect 外扩范围——两条独立通道说法不一，"
                           "页内脚本改了其一（原型层挂 getScreenCTM／恒返 "
                           "getPointAtLength 均在此暴露），LINK 几何不采信：%s"
                           % "；".join(_sb_bad[:6]))
                        _c2_stop = True
                if not _c2_stop and _c2_payload.get("native_ok") is False:
                    # T3（P5）＋204 刀 4（七项）＋206 刀 2（扩九项）：native 哨兵有
                    # 非原生＝运行时 API 可能被页内脚本伪造，不采信 LINK 几何做
                    # 压卡判定；LINK 原始数据保留在 link_source 供复核（结构闸
                    # 不受影响）
                    rf("link.geometry", False,
                       "E_DOM_TAMPER：探针 native 检测有非原生（getScreenCTM/"
                       "getPointAtLength/getBoundingClientRect/getComputedStyle/"
                       "JSON.stringify/querySelectorAll/Function.prototype.toString/"
                       "Object.prototype.toJSON 八项原生性＋Object.prototype 自有键"
                       "快照 op_keys＋实例自有属性扫描 instance_hook_free 中有假）"
                       "——运行时 API 可能被页内脚本伪造，不采信 LINK 几何"
                       "（原始数据留在 link_source 供复核）")
                    _c2_stop = True
                # 204 刀 4（P0-Ⅳ）：禁脚本（剥页内脚本副本）对照——仅
                # user_script_count>0 且对照可用时；只比 LINK 结构与逐条
                # corners/d，不做全页像素 diff（防合法交互脚本误伤）。不一致 →
                # E_DOM_TAMPER ＋ stop（停一切基于该 LINK 的次级红，§五-125）。
                _c2_ns = dom_snapshot.get("link_noscript")
                # 208 刀1 腿C：门槛纳事件属性通道（与 render 侧 :1400 同口径，
                # 三处同改才闭环）。
                if (not _c2_stop and isinstance(_c2_ns, dict)
                        and ((_c2_payload.get("user_script_count") or 0) > 0
                             or (_c2_payload.get("event_attr_count") or 0) > 0)
                        and not _c4_noscript_agree(_c2_payload, _c2_ns)):
                    rf("link.geometry", False,
                       "E_DOM_TAMPER detail=noscript_diff：剥脚本副本对照不一致——"
                       "页内脚本改变了连接面（LINK 结构数／逐条 from-to-kind-sig／"
                       "attr_d/computed_d/corners/points/笔宽/marker 定义有差异，"
                       "206 刀 2 扩轨），LINK 几何不采信"
                       "（原始数据留在 link_source 供复核）")
                    _c2_stop = True
            dup = sorted({nid for nid in set(link_node_ids)
                          if link_node_ids.count(nid) > 1})
            rf("link.dup_node", not dup,
               "E_LINK_DUP_NODE：data-node 全图必须唯一，重名：%s（重名会连错卡）"
               % "、".join(dup) if dup else None)
            # ── 196（方案 B）＋204 P1-②：data-link-count 纵深——遍历**全部**
            # svg.swim-links 容器对平（原只核首个：次容器藏计数差即漏，203 P1-②）。
            # 容器 svg 上的计数由 link --apply 写回、任何容器内字面量都无法伪造；
            # 属性缺失（196 前的旧成品）跳过不比对，保证存量交付零影响。
            for _lc in (link_containers or []):
                _cnt_attr = None
                for _k, _v in _lc["attrs"]:
                    if _k.lower() == "data-link-count":
                        _cnt_attr = _v
                if link_decls is None:      # 221 刀2：len 首用前同源收口
                    link_decls = []
                if _cnt_attr is not None and _cnt_attr != str(len(link_decls)):
                    rf("link.decl", False,
                       "E_LINK_DECL detail=count_mismatch：容器 data-link-count=%r "
                       "与现解析 %d 条不符——先重跑 link --apply 刷新计数"
                       % (_cnt_attr, len(link_decls)))
            ox = lanes_rect.get("left") or 0.0
            oy = lanes_rect.get("top") or 0.0
            # ── 186（P0）：声明↔path 对平计数（工单 §一.5，整类兜底）──
            if link_decls is None:          # 221 刀2：len 首用前同源收口
                link_decls = []
            _decls_total = len(link_decls)
            _decls_with_path = 0
            # 204 刀 2（P0-Ⅱ）：dom 模式数量/顺序对平——几何按**索引**配对
            # （DOM[i]↔decl[i]，文档序一致；禁 dict 折叠）。数量不符或按序
            # 四字段不符 → count_mismatch（红）；几何仍按索引能判则判（防遮蔽）。
            if link_decls is None:          # 221 刀2：len 首用前同源收口
                link_decls = []
            if _c2_mode == "dom" and not _c2_stop \
                    and len(_c2_dom_links) != len(link_decls):
                rf("link.decl", False,
                   "E_LINK_DECL detail=count_mismatch：源码声明 %d 条与浏览器 "
                   "LINK %d 条数量不符——运行时脚本增删连接或声明有漏采"
                   "（203 V2 实证），先重跑 link --apply 对平"
                   % (len(link_decls), len(_c2_dom_links)))
            # 208 刀3 簇D：几何主循环入口守卫——停机后不再出任何几何次级红
            # （原版循环体只对 dom 判定带 not _c2_stop，legacy 分支照跑＝
            # CAPS_MISSING 后仍出 marker 红，B5 双红实证）。
            _c2_geo_decls = [] if _c2_stop else link_decls
            for _lk_i, lk in enumerate(_c2_geo_decls):
                label = "「%s」→「%s」" % (lk["from"], lk["to"])
                if _c2_mode == "dom" and not _c2_stop \
                        and _lk_i < len(_c2_dom_links):
                    # 204 刀 2：按序字段核对（from/to/kind/sig 逐位）——sig 从
                    # attrs 取（源码声明 dict 无顶层 sig 键，204 三跑误报根因）
                    _c2_lk_sig = None
                    for _k, _v in lk["attrs"]:
                        if _k.lower() == "data-link-sig":
                            _c2_lk_sig = _v
                            break
                    _c2_pair = _c2_dom_links[_lk_i]
                    if (str(_c2_pair.get("from")) != str(lk.get("from"))
                            or str(_c2_pair.get("to")) != str(lk.get("to"))
                            or str(_c2_pair.get("kind")) != str(lk.get("kind"))
                            or str(_c2_pair.get("sig")) != str(_c2_lk_sig)):
                        _c2_order_bad = True
                # ── 191：缺属性明判（190 S2）——data-from／data-to 缺失在进
                # 「a is None or b is None」之前先判，不让 None 进 join 崩
                # （原崩 E_GATE_EARLY_EXIT／TypeError）；本条因本单已报红，
                # _decls_total 同步减 1，避免与 count_mismatch 同因两报（独立复核提醒）。
                _lack = [k for k in ("from", "to") if not lk.get(k)]
                if _lack:
                    _decls_total -= 1
                    rf("link.refs", False,
                       "E_LINK_BAD_REF detail=ref：%s 缺 %s"
                       % (label, "、".join("data-" + k for k in _lack)))
                    continue
                a = node_map.get(lk["from"])
                b = node_map.get(lk["to"])
                # refs：端点必须可解析且非自环
                if a is None or b is None:
                    miss = "、".join(x for x in (lk["from"], lk["to"])
                                     if x not in node_map)
                    rf("link.refs", False,
                       "E_LINK_BAD_REF detail=missing：%s 指向的 data-node 不在 GEOM 里"
                       "（%s；无 .lanes？display:none？拼错？）" % (label, miss))
                    continue
                if lk["from"] == lk["to"]:
                    rf("link.refs", False,
                       "E_LINK_BAD_REF detail=self_loop：%s（data-from 与 data-to 相同，"
                       "自环不布线）" % label)
                    continue
                if min(a.get("lane_idx", -1), b.get("lane_idx", -1),
                       a.get("col_idx", -1), b.get("col_idx", -1)) < 0:
                    rf("link.refs", False,
                       "E_LINK_BAD_REF detail=structure：%s 端点不在 "
                       ".lanes＞.lane＞.cells＞.lcell 结构内（lane／col 索引缺失）" % label)
                    continue
                # STALE：sig 与现算不符，或有声明但缺 sig（不设白名单）
                sig_attr = None
                for k, v in lk["attrs"]:
                    if k.lower() == "data-link-sig":
                        sig_attr = v
                want = _link_sig(lk["from"], lk["to"], lk["kind"])
                if sig_attr != want:
                    rf("link.stale", False,
                       "E_LINK_STALE：%s 的 data-link-sig=%r 与现算 %r 不符%s；"
                       "重跑 link --apply 刷新"
                       % (label, sig_attr, want,
                          "（声明缺 sig）" if sig_attr is None else ""))
                # Y-1：端点漂移判——sig 只绑 from/to/kind、不绑几何；存量 path
                # 首末点对当前卡边缘锚点超 0.5px 即报（0/多 path 由既有检查负责）。
                if (len(lk["paths"]) == 1
                        and not _link_scan_unsupported_cmd(lk["paths"][0][0])):
                    _drift = _link_endpoint_drift(lk["paths"][0][0], a, b, ox, oy)
                    if _drift:
                        rf("link.stale", False,
                           "E_LINK_STALE detail=endpoint_drift：%s 的存量 path 端点与当前"
                           "卡边缘锚点不符（%s）——版面变了未重跑连接；重跑 link --apply 刷新"
                           % (label, json.dumps(_drift, ensure_ascii=False, sort_keys=True)),
                           meta={"code": "E_LINK_STALE", "detail": "endpoint_drift",
                                 "link": {"from": lk["from"], "to": lk["to"]},
                                 "drift": _drift})
                # kind（合取式，互斥完备；先 REDUNDANT 后 MISMATCH）——#29 P2-G 抽
                # _link_kind_expected 与 link 侧同源；#30 P0-1：helper 对非法 kind 返 None
                # （REDUNDANT 先判，与刀前 gate 同序），合法性在 helper 之后补判，判词零漂移。
                _kerr = _link_kind_expected(a["lane_idx"], b["lane_idx"],
                                            a["col_idx"], b["col_idx"], lk["kind"])
                if _kerr:
                    rf("link.kind", False,
                       "%s：%s %s" % (_kerr[0], label, _kerr[1]))
                elif lk["kind"] not in _LINK_KINDS:
                    rf("link.kind", False,
                       "E_LINK_DECL detail=kind：%s data-kind 必须是 handoff／back／parallel"
                       "（实为 %r）" % (label, lk["kind"]))
                # geometry（196 方案 B）：path 数据全部来自 parser（_parse_swim_decls
                # 的 paths/stray），gate 不再用正则取 path——判定＝「声明子树内恰好
                # 一个干净 path」。stray 独立报（不挡几何——「容器藏 path＋真压卡线」
                # 必须仍判到真线，防遮蔽，196 §五-3）；multi／恰1／0 互斥链。平移到
                # 视口后与全部非端点卡 rect（外扩 _LINK_BAND_PAD）做段-矩形相交：
                # 不读 link 报告 clearance 自证；不判 path 与 .lane 分隔线重合（约定
                # 通道）；端点卡的入卡短段不判。
                # 199 C0：①判端点 marker 保守盒（parser 建 marker 尺寸表，按
                # markerWidth/Height 外扩 R_m，引用找不到定义判 marker_unresolved，
                # fail closed）；②属性 stroke-width >4 判 stroke_too_wide、≤4 的
                # 半宽进带宽（198 §三.1/§三.2 的两条物证缝）。
                if lk["stray"]:
                    rf("link.geometry", False,
                       "E_LINK_DECL detail=stray_element：%s 的声明子树内出现非 path "
                       "元素 %s——声明 g 内只允许恰 1 个干净 <path>"
                       % (label,
                          "、".join(sorted(set(t for t, _pos in lk["stray"])))))
                if len(lk["paths"]) >= 2:
                    rf("link.geometry", False,
                       "E_LINK_DECL detail=multi_path：%s 的声明内有 %d 个 <path>"
                       "（口径：每条声明恰 1 个）——多余的删掉再重跑 link --apply"
                       % (label, len(lk["paths"])))
                elif len(lk["paths"]) == 1:
                    _p_d, _p_attrs = lk["paths"][0]
                    # ── 199 C0 补丁②：属性 stroke-width 判据（fail closed，独立
                    # 事实独立报；unsupported_attr 红时不豁免——两个不同判据面）。
                    # 非数字/负值同档红；>上限判 stroke_too_wide 且半宽不进带宽
                    # （工单 §二.3 字面：仅 ≤4 的 path 半宽进带宽）；无属性＝无
                    # 属性笔宽，带宽不加半宽（CSS 笔宽归 C 阶段浏览器口径）。
                    _sw_raw = None
                    for _k, _v in _p_attrs:
                        if _k.lower() == "stroke-width":
                            _sw_raw = _v
                            break
                    _sw_val = None
                    _sw_red = None
                    if _sw_raw is not None:
                        try:
                            _sw_val = float((_sw_raw or "").strip())
                        except (TypeError, ValueError):
                            _sw_red = ("属性值 %r 不是数字" % (_sw_raw,))
                        else:
                            if _sw_val < 0:
                                _sw_red = "属性值 %g 为负（SVG 非法）" % _sw_val
                            elif _sw_val > _LINK_STROKE_MAX:
                                _sw_red = ("属性值 %g 超上限 %g（连接线是细线）"
                                           % (_sw_val, _LINK_STROKE_MAX))
                    if _sw_red:
                        rf("link.geometry", False,
                           "E_LINK_DECL detail=stroke_too_wide：%s 的 path stroke-width "
                           "%s——笔宽涂到中心线带宽之外，调小或删属性再跑 link --apply"
                           % (label, _sw_red))
                    _bad_g = sorted({k for k, _v in lk["attrs"]
                                     if k.lower() not in _LINK_G_ATTRS})
                    _bad_p = sorted({k for k, _v in _p_attrs
                                     if k.lower() not in _LINK_PATH_ATTRS})
                    if _bad_g or _bad_p:
                        # 196：N2（style 里的 d）／N3（transform 搬动几何）在此收口
                        rf("link.geometry", False,
                           "E_LINK_DECL detail=unsupported_attr：%s 的%s上出现白名单"
                           "外属性 %s（transform／style 会搬动或改写几何，未知属性"
                           "不受控）" % (label,
                                        "path" if _bad_p else "声明 g",
                                        "、".join(_bad_g + _bad_p)))
                    else:
                        # 206 刀 1：路径命令白名单扫描——dom/legacy 两分支共用
                        # 一处装（fail closed 不分模式）：decl d 出 [MLHVCSQTAZ]
                        # 白名单外命令即红、不进几何；结论计数器按模式各记各的
                        # （尾部对账不重报）。
                        _cmd_bad = _link_scan_unsupported_cmd(_p_d)
                        if _cmd_bad:
                            rf("link.geometry", False,
                               "E_LINK_CMD_UNSUPPORTED：%s 的 path d 含白名单外命令"
                               " %r（仅 [MLHVCSQTAZ] 大写命令全集；相对小写/未知命令"
                               "语义不受控，fail closed 不进几何）" % (label, _cmd_bad))
                            if _c2_mode == "dom":
                                _c2_declared += 1
                            else:
                                _decls_with_path += 1
                        elif _c2_mode == "legacy_source":
                            # ══ 202 C3 legacy_source：旧件无 LINK、无 d 三档可替代，
                            # 源码几何全套保留（[ML] 解析＋ox/oy、源码 marker 盒、
                            # d_parse、属性笔宽半宽），行为与 C1/C2 逐字一致、不新增红。
                            # dom 分支（见下方 else）不再触碰源码 d 字符串。══
                            pts = []
                            for cm, xs, ys in re.findall(
                                    r'([ML])\s*(-?\d*\.?\d+)\s+(-?\d*\.?\d+)', _p_d):
                                pts.append((float(xs), float(ys)))
                            segs = []
                            for i in range(len(pts) - 1):
                                x0, y0 = pts[i]
                                x1, y1 = pts[i + 1]
                                if (x0, y0) != (x1, y1):
                                    segs.append((x0 + ox, y0 + oy, x1 + ox, y1 + oy))
                            _half = 0.0
                            if (_sw_val is not None and _sw_red is None
                                    and 0 <= _sw_val <= _LINK_STROKE_MAX):
                                _half = _sw_val / 2.0
                            # 204 P1-①：源码侧多子路径同判 fail closed（M…Z M…Z
                            # 的后段不是前段折线延续，segs 会把它们连起来）
                            if len(re.findall(r"[Mm]", _p_d)) >= 2:
                                rf("link.geometry", False,
                                   "E_LINK_DECL detail=multi_subpath：%s 的 path "
                                   "含多个子路径（M…Z M…Z）——子路径不是折线延续，"
                                   "逐子路径判归后续刀，本刀 fail closed 不进几何"
                                   % label)
                            elif not segs:
                                rf("link.geometry", False,
                                   "E_LINK_OVERLAP detail=d_parse：%s 的 path d 解析不出"
                                   "折线段（相对指令／A-Q-C-S-T／科学计数法等），按 fail "
                                   "closed 判红" % label)
                            else:
                                _decls_with_path += 1
                                # ── 199 C0 补丁①＋206 刀 4：端点 marker 统一墨迹
                                # 盒——与 dom 分支共用 _marker_ink_box（viewBox/
                                # overflow/refX/refY/orient 全消费；legacy 无浏览器
                                # getBBox，内容 bbox 按子元素 d 保守估 hull）。
                                # marker-end="none" 合法不报（P1 误伤修）；W/H 缺省
                                # 按 SVG 默认 3、"px" 剥单位（同 P1 修）；引用找不
                                # 到定义/数值非法 → marker_unresolved 独立报（fail
                                # closed），该条不出盒、线段照判（防遮蔽同
                                # 196 §五-3 口径）。
                                _mk_marks = []
                                _mk_err = []
                                _mk_ep = [(segs[0][0], segs[0][1]),
                                          (segs[-1][2], segs[-1][3])]
                                for _slot, _aname in ((0, "marker-start"), (1, "marker-end")):
                                    _mv = None
                                    for _k, _v in _p_attrs:
                                        if _k.lower() == _aname:
                                            _mv = _v
                                            break
                                    if _mv is None:
                                        continue
                                    if (_mv or "").strip().lower() == "none":
                                        # 206 刀 4 P1 误伤修：合法 none 不报
                                        continue
                                    _mm = re.search(r'url\(\s*#\s*([^)\s"\']+)\s*\)',
                                                    _mv or "", flags=re.I)
                                    if not _mm:
                                        _mk_err.append('%s=%r（引用形态不是 url(#id)）'
                                                       % (_aname, _mv))
                                        continue
                                    _md = (link_markers or {}).get(_mm.group(1))
                                    if _md is None:
                                        _mk_err.append('%s 引用的 marker id "%s" 在文档内'
                                                       '没有定义' % (_aname, _mm.group(1)))
                                        continue
                                    _us = 1.0 if _md.get("units") == "userspaceonuse" else (
                                        _sw_val if (_sw_val is not None
                                                    and _sw_val >= 0) else 1.0)
                                    _seg = segs[0] if _slot == 0 else segs[-1]
                                    _ang = math.degrees(math.atan2(
                                        _seg[3] - _seg[1], _seg[2] - _seg[0]))
                                    _oval = (_md.get("orient") or "").strip().lower()
                                    if _oval in ("", "0", "0px"):
                                        _ang = 0.0
                                    elif _oval not in ("auto", "auto-start-reverse"):
                                        try:
                                            _ang = float(_oval)
                                        except ValueError:
                                            _ang = _ang
                                    if _oval == "auto-start-reverse" and _slot == 0:
                                        _ang += 180.0
                                    # 210 刀1：legacy 侧同样走真实几何引擎（源码
                                    # 口径子元素表；无 computed 级联记 src_only）。
                                    if _md.get("src_only") and not (_md.get("children") or []):
                                        _mk_err.append('%s 引用的 marker id "%s" 在源码里'
                                                       '没有可采的子元素' % (_aname, _mm.group(1)))
                                        continue
                                    _pack, _reason = _mk_marker_geom(
                                        {"w": _md.get("w"), "h": _md.get("h"),
                                         "refx": _md.get("refx"), "refy": _md.get("refy"),
                                         "viewbox": _md.get("viewbox"),
                                         "par": _md.get("par"),
                                         "overflow": str(_md.get("overflow") or ""),
                                         "children": _md.get("children") or []},
                                        _mk_ep[_slot], _ang, _us)
                                    if _reason is not None:
                                        _mk_err.append('%s 引用的 marker id "%s" 的 %s'
                                                       % (_aname, _mm.group(1), _reason))
                                    elif _pack is not None:
                                        _mk_marks.append({
                                            "slot": ("start" if _slot == 0 else "end"),
                                            "endpoint": _mk_ep[_slot],
                                            "pack": _pack})
                                if _mk_err:
                                    rf("link.geometry", False,
                                       "E_LINK_DECL detail=marker_unresolved：%s %s——外部/"
                                       "失效引用行为不可控，fail closed"
                                       % (label, "；".join(_mk_err)))
                                # ── 210 刀2：端点绑定＋局部豁免（legacy 分支同口径；
                                # P0/P1＝同一 d 解析首末点（已加 ox/oy））──
                                _ep_pad = _LINK_BAND_PAD + _half
                                _epa = node_map.get(lk["from"])
                                _epb = node_map.get(lk["to"])
                                for _eptag, _eppt, _epnode, _epname in (
                                        ("P0", _mk_ep[0], _epa, lk["from"]),
                                        ("P1", _mk_ep[1], _epb, lk["to"])):
                                    if _epnode is None:
                                        continue
                                    _eok = (_epnode["left"] - _ep_pad
                                            <= _eppt[0]
                                            <= _epnode["right"] + _ep_pad
                                            and _epnode["top"] - _ep_pad
                                            <= _eppt[1]
                                            <= _epnode["bottom"] + _ep_pad)
                                    if not _eok:
                                        rf("link.geometry", False,
                                           "E_LINK_DECL detail=endpoint_off_card：%s 的 "
                                           "%s=(%.1f,%.1f) 不在声明卡「%s」rect 外扩 %gpx "
                                           "内——路径端点与 data-from/to 不符；该端圆域"
                                           "豁免不成立，其余几何照判"
                                           % (label, _eptag, _eppt[0], _eppt[1],
                                              _epname, _ep_pad),
                                           meta={"code": "E_LINK_DECL",
                                                 "detail": "endpoint_off_card",
                                                 "link": {"from": lk["from"],
                                                          "to": lk["to"]},
                                                 "target": _epname,
                                                 "endpoint": _eptag})
                                hit = None
                                for n in (geom.get("nodes") or []):
                                    _nid = n["id"]
                                    _card_rect = (n["left"], n["top"],
                                                  n["right"], n["bottom"])
                                    for _mk in _mk_marks:
                                        if (_mk["slot"] == "start"
                                                and _nid == lk["from"]):
                                            continue
                                        if (_mk["slot"] == "end"
                                                and _nid == lk["to"]):
                                            continue
                                        _area, _ibox = _mk_marker_hit_card(
                                            _mk["pack"], _card_rect)
                                        if (_ibox is not None
                                                and _area > _MK_AREA_EPS):
                                            hit = {"id": _nid, "kind": "marker",
                                                   "slot": _mk["slot"],
                                                   "geom": _ibox, "ep": None,
                                                   "approx": sorted(
                                                       _mk["pack"].get("approx") or [])}
                                            break
                                    if hit:
                                        break
                                    # 线段判定：rect 外扩 BAND_PAD＋属性笔宽半宽。
                                    # 204 刀 1（P0-Ⅰ）：通用真相交（Liang–Barsky），
                                    # 与 dom 段同函数，删水平/竖直两分。
                                    # 210 刀2：端点卡只裁 P0/P1 圆域，圈外照报。
                                    _pad = _LINK_BAND_PAD + _half
                                    _circ = None
                                    if _nid == lk["from"]:
                                        _circ = (_mk_ep[0][0], _mk_ep[0][1],
                                                 _ep_pad, "from")
                                    elif _nid == lk["to"]:
                                        _circ = (_mk_ep[1][0], _mk_ep[1][1],
                                                 _ep_pad, "to")
                                    # 210 刀2 待裁①：端点卡零外扩（同 dom 侧口径）。
                                    _pad = 0.0 if _circ is not None else _pad
                                    nl = n["left"] - _pad
                                    nr_ = n["right"] + _pad
                                    nt = n["top"] - _pad
                                    nb = n["bottom"] + _pad
                                    for (x0, y0, x1, y1) in segs:
                                        if _circ is not None:
                                            _hh = _seg_hits_rect_outside_circle(
                                                x0, y0, x1, y1, nl, nr_, nt, nb,
                                                _circ[0], _circ[1], _circ[2])
                                        else:
                                            _hh = _seg_rect_hit(
                                                x0, y0, x1, y1, nl, nr_, nt, nb)
                                        if _hh:
                                            hit = {"id": _nid, "kind": "seg",
                                                   "geom": (x0, y0, x1, y1),
                                                   "slot": None,
                                                   "ep": _circ[3] if _circ else None}
                                            break
                                    if hit:
                                        break
                                if hit is None:
                                    rf("link.geometry", True)
                                elif hit["kind"] == "marker":
                                    rf("link.geometry", False,
                                       "E_LINK_MARKER_OVERFLOW：%s 的 %s 槽 marker 真实"
                                       "墨迹（命中区间 (%g,%g)-(%g,%g)）压到卡「%s」——"
                                       "墨迹＝内容轮廓（描边胶囊／矩形＋cap/join/miter＋"
                                       "填充多边形）×完整 PAR 仿射逆变换，正面积判据 "
                                       "eps=%gpx²%s；legacy 走源码属性口径（无 computed "
                                       "级联，def 标 src_only）；210 按槽位关联：start 只"
                                       "豁免 from 卡、end 只豁免 to 卡；改小 marker 或"
                                       "挪线（.lane 分隔线是约定通道不判）"
                                       % ((label,) + (hit["slot"],)
                                          + tuple(hit["geom"]) + (hit["id"], _MK_AREA_EPS,
                                             ("；近似来源：%s（保守外扩）"
                                              % "、".join(hit["approx"]))
                                             if hit["approx"] else "")),
                                       meta={"code": "E_LINK_MARKER_OVERFLOW",
                                             "detail": None,
                                             "link": {"from": lk["from"],
                                                      "to": lk["to"]},
                                             "target": hit["id"],
                                             "slot": hit["slot"],
                                             "approx": bool(hit["approx"]),
                                             "hit": [round(_v, 2) for _v in hit["geom"]]})
                                elif hit["ep"] is not None:
                                    rf("link.geometry", False,
                                       "E_LINK_OVERLAP detail=endpoint_path：%s 的连接"
                                       "线段 (%g,%g)-(%g,%g) 越出 %s 端圆域（R=half+"
                                       "BAND_PAD=%gpx）仍压到关联卡「%s」——端点只做"
                                       "局部豁免，不得因起点在卡外而豁免整卡"
                                       % ((label,) + tuple(hit["geom"])
                                          + (hit["ep"], _ep_pad, hit["id"])))
                                else:
                                    rf("link.geometry", False,
                                       "E_LINK_OVERLAP：%s 的连接线段 (%g,%g)-(%g,%g) 压到卡「%s」"
                                       "（rect 外扩 _LINK_BAND_PAD=%gpx%s；判 path 段＋端点 "
                                       "marker 墨迹盒，.lane 分隔线是约定通道不判）"
                                       % ((label,) + tuple(hit["geom"]) + (hit["id"],
                                          _LINK_BAND_PAD,
                                          "＋笔宽半宽 %gpx" % _half if _half else "")))
                        else:
                            # ══ 202 C3 dom 模式：几何唯一权威＝浏览器 LINK
                            # （corners 折线＋item.markers 同源 marker 盒＋computed
                            # 笔宽），源码 d 字符串零消费。走到这里＝结构闸全过
                            # （stray／multi_path／unsupported_attr／stroke_too_wide
                            # 未红、恰 1 个白名单内 path）。══
                            # ── LINK item 查找（四元组，对应方式同 VIS 的 map）──
                            # 204 刀 2（P0-Ⅱ）：几何配对改**索引**（DOM[i]↔decl[i]，
                            # 文档序），废四元组 dict 折叠查找（同键多条被吞＝203 B9
                            # 假绿根因）。数量不符时多出的声明无对应 item。
                            _c2_item = (_c2_dom_links[_lk_i]
                                        if _lk_i < len(_c2_dom_links) else None)
                            if _c2_item is None:
                                # 浏览器侧没采到该 g（template 内声明等）：沿用 VIS
                                # 「对不上不判」惯例——几何与对拍均 skip、不新增红；
                                # count_mismatch 兜底照走（该声明不计入有结论侧）。
                                # 口径申报：随 VIS，C3 收口时再定要不要升级成红。
                                pass
                            else:
                                _c2_paths = [p for p in (_c2_item.get("paths") or [])
                                             if isinstance(p, dict)]
                                _c2_lp = next((p for p in _c2_paths
                                               if not p.get("not_svg")), None)
                                if _c2_item.get("not_svg") is True or (
                                        _c2_paths and _c2_lp is None):
                                    # T5（P3）：非 SVG 命名空间——foreign-content 破出
                                    # 件是 HTMLUnknownElement，无 SVG 几何方法，不进
                                    # 几何；同页其它正常连接照常判定（P4 快照不报废，
                                    # gate 不连坐）
                                    rf("link.geometry", False,
                                       "E_LINK_NOT_SVG：%s 的连接 g／path 不是 SVG 命名"
                                       "空间（foreign-content 破出件是 HTMLUnknownElement，"
                                       "无 SVG 几何方法）——不进几何，同页其它连接照常判定"
                                       % label)
                                    _c2_declared += 1
                                elif _c2_lp is None:
                                    # LINK 采到 g 但没有 path 数据——异常兜底 fail
                                    # closed，不静默放过
                                    rf("link.geometry", False,
                                       "E_LINK_OVERLAP detail=corners_empty：%s 的 LINK "
                                       "item 没有 path 数据——异常兜底 fail closed" % label)
                                    _c2_declared += 1
                                else:
                                    # T4（P7）：d 三档——invalid → repaired → degenerate，
                                    # 优先级固定、命中即止、互斥不两报；命中任一档不进几何
                                    _csw = _c3_parse_px(_c2_lp.get("stroke_width"))
                                    _cd = _c2_lp.get("computed_d")
                                    _clen = _c2_lp.get("total_length")
                                    _c2_ncomp = _normalize_d(_c2_strip_d_shell(_cd))
                                    _c2_nattr = _normalize_d(_c2_lp.get("attr_d"))
                                    # 206 刀 1：点数对账预备——浏览器 getTotalLength 与
                                    # 自适应步长（PNG 宽同式重算）下的预期采样点数比对，
                                    # 明显不符（±2 之外）＝LINK 数据被页内脚本动过
                                    #（可复核层：不追防伪造，追两源不一致），fail closed。
                                    _png_w = _png_width(png)
                                    _c2_step = max(8, -(-int(_png_w) // 400)) if _png_w else 8
                                    _c2_cnt_bad = False
                                    if (isinstance(_clen, (int, float)) and _clen > 0
                                            and _c2_lp.get("display") != "none"):
                                        _c2_expect = int(_clen // _c2_step) + 1
                                        _c2_cnt_bad = abs(
                                            len(_c2_lp.get("points") or [])
                                            - _c2_expect) > 2
                                    _c2_d3 = None
                                    if _c2_lp.get("multi_subpath") is True:
                                        # 204 P1-①：多子路径（M…Z M…Z）fail closed
                                        # ——后一子路径不是前一折线的延续，corners
                                        # 折线判会把它们连起来（工单 §五 P1-①）
                                        _c2_d3 = "d_multi_subpath"
                                    elif _cd == "none":
                                        _c2_d3 = "d_invalid"
                                    elif (_c2_ncomp is not None and _c2_nattr is not None
                                          and _c2_ncomp != _c2_nattr):
                                        _c2_d3 = "d_repaired"
                                    elif _clen == 0:
                                        _c2_d3 = "d_degenerate"
                                    elif _c2_cnt_bad:
                                        _c2_d3 = "d_count_mismatch"
                                    if _c2_d3 == "d_multi_subpath":
                                        rf("link.geometry", False,
                                           "E_LINK_DECL detail=multi_subpath：%s 的 "
                                           "path 含多个子路径（M…Z M…Z）——子路径不是"
                                           "折线延续，逐子路径判归后续刀，本刀 fail "
                                           "closed 不进几何" % label)
                                    elif _c2_d3 == "d_invalid":
                                        rf("link.geometry", False,
                                           "E_LINK_DECL detail=d_invalid：%s 的浏览器 "
                                           "computed_d=none（d 完全无法解析，"
                                           "total_length=0）——不进几何" % label)
                                    elif _c2_d3 == "d_repaired":
                                        rf("link.geometry", False,
                                           "E_LINK_DECL detail=d_repaired：%s 浏览器悄悄"
                                           "改写了 d（computed 与属性 d 规范化后不一致）"
                                           "——重跑 link --apply 落标准 d，本条不进几何"
                                           % label)
                                    elif _c2_d3 == "d_degenerate":
                                        rf("link.geometry", False,
                                           "E_LINK_DECL detail=d_degenerate：%s 的 path "
                                           "是合法零长 d（total_length=0，画不出线）——"
                                           "不进几何" % label)
                                    elif _c2_d3 == "d_count_mismatch":
                                        rf("link.geometry", False,
                                           "E_LINK_CMD_UNSUPPORTED：%s 的点数对账不符"
                                           "（total_length=%g、自适应步长 %d 预期 ≈%d 点，"
                                           "实采 %d 点）——浏览器长度与采样点数明显不符＝"
                                           "LINK 数据被页内脚本动过（206 刀 1 可复核层），"
                                           "fail closed 不进几何"
                                           % (label, _clen, _c2_step,
                                              int(_clen // _c2_step) + 1,
                                              len(_c2_lp.get("points") or [])))
                                    if _c2_d3:
                                        _c2_declared += 1
                                    elif _csw is None or _csw < 0:
                                        # 202 C3（T3）：computed 笔宽无法解析／负值——
                                        # fail closed 不静默（None 不进算术）
                                        rf("link.geometry", False,
                                           "E_LINK_OVERLAP detail=corners_empty：%s 的 "
                                           "computed 笔宽无法解析（stroke_width=%r）——异常"
                                           "兜底 fail closed" % (label, _c2_lp.get("stroke_width")))
                                        _c2_declared += 1
                                    elif not _c2_lp.get("corners") and not (_c2_lp.get("points") or []):
                                        # T6 末条＋206 刀 1：corners 与 points 双空但
                                        # 三档未命中＝异常兜底，fail closed 不静默放过
                                        #（corners 空而 points 有＝纯曲线合法，几何照判——
                                        # 206 刀 1 起 points 是弧身几何权威）
                                        rf("link.geometry", False,
                                           "E_LINK_OVERLAP detail=corners_empty：%s 的 "
                                           "LINK corners 为空但 d 三档未命中——异常兜底 "
                                           "fail closed" % label)
                                        _c2_declared += 1
                                    else:
                                        # 202 C3（T3）：computed 笔宽半宽（替代 C2 属性
                                        # 半宽）——csw 已挡 None／负；外扩＝BAND_PAD＋
                                        # csw/2；正件 3px→1.5 与 C2 属性半宽一致零误伤。
                                        _half = _csw / 2.0
                                        # 210 刀1/刀2（209 簇B/E/F/C）：带槽位归属
                                        # 的**真实几何** marker 包（start 只豁免
                                        # from 卡／end 只豁免 to 卡）；unresolved
                                        # 独立报红（fail closed），该槽不出几何、
                                        # 线段照判（防遮蔽同 196 §五-3 口径）。
                                        _c2_marks, _c3_unres = _c3_marker_marks(
                                            _c2_item, _csw,
                                            (_c2_payload or {}).get("marker_defs"))
                                        if _c3_unres:
                                            rf("link.geometry", False,
                                               "E_LINK_DECL detail=marker_unresolved：%s %s"
                                               "——浏览器侧找不到定义／尺寸非法，行为不可控，"
                                               "fail closed" % (label, "；".join(_c3_unres)))
                                        # ── T6：corners 折线段压卡（client 坐标已含 CTM
                                        # 手乘，与 GEOM node rect 同视口基准——零平移假设；
                                        # rect 外扩＝_LINK_BAND_PAD＋computed 笔宽半宽；
                                        # .lane 分隔线是约定通道不判）──
                                        _c2_cpts = [(c.get("x"), c.get("y"))
                                                    for c in (_c2_lp.get("corners") or [])
                                                    if isinstance(c, dict)]
                                        _c2_csegs = []
                                        for i in range(len(_c2_cpts) - 1):
                                            x0, y0 = _c2_cpts[i]
                                            x1, y1 = _c2_cpts[i + 1]
                                            if (x0, y0) != (x1, y1):
                                                _c2_csegs.append((x0, y0, x1, y1))
                                        # 206 刀 1：points 采样折线段（弧身）——相邻采样
                                        # 点连线与卡矩形真相交（_seg_rect_hit），与 corners
                                        # 折线（M/L 拐点/段方向）双轨都判；纯曲线 corners
                                        # 可空，points 独立成轨。
                                        _c2_ppts = [(q.get("x"), q.get("y"))
                                                    for q in (_c2_lp.get("points") or [])
                                                    if isinstance(q, dict)]
                                        _c2_psegs = []
                                        for i in range(len(_c2_ppts) - 1):
                                            x0, y0 = _c2_ppts[i]
                                            x1, y1 = _c2_ppts[i + 1]
                                            if (x0, y0) != (x1, y1):
                                                _c2_psegs.append((x0, y0, x1, y1))
                                        # 210 刀2：P0/P1 取浏览器 points 首末（几何权威
                                        # 通道；异常时 fail closed，不自造坐标）。
                                        _c2_p0 = _c2_ppts[0] if _c2_ppts else None
                                        _c2_p1 = _c2_ppts[-1] if _c2_ppts else None
                                        if not _c2_csegs and not _c2_psegs:
                                            # corners 非空但连不成折线段（单点）——
                                            # 同 degenerate 兜底 fail closed
                                            rf("link.geometry", False,
                                               "E_LINK_OVERLAP detail=corners_empty：%s "
                                               "的 corners 连不成折线段——异常兜底 fail "
                                               "closed" % label)
                                        elif _c2_p0 is None or _c2_p1 is None:
                                            rf("link.geometry", False,
                                               "E_LINK_OVERLAP detail=corners_empty：%s "
                                               "的 LINK points 为空，端点无从取——异常兜底 "
                                               "fail closed" % label)
                                        else:
                                            # ── 210 刀2：端点绑定——P0 必须落在 from 卡
                                            # rect 外扩 (BAND_PAD+half) 内，P1 同理落 to
                                            # 卡；不满足即 endpoint_off_card 红（声明错），
                                            # 其它几何继续判，防无关红遮蔽。──
                                            _ep_pad = _LINK_BAND_PAD + _half
                                            _epa = node_map.get(lk["from"])
                                            _epb = node_map.get(lk["to"])
                                            for _eptag, _eppt, _epnode, _epname in (
                                                    ("P0", _c2_p0, _epa, lk["from"]),
                                                    ("P1", _c2_p1, _epb, lk["to"])):
                                                if _epnode is None:
                                                    continue
                                                _eok = (_epnode["left"] - _ep_pad
                                                        <= _eppt[0]
                                                        <= _epnode["right"] + _ep_pad
                                                        and _epnode["top"] - _ep_pad
                                                        <= _eppt[1]
                                                        <= _epnode["bottom"] + _ep_pad)
                                                if not _eok:
                                                    rf("link.geometry", False,
                                                       "E_LINK_DECL detail=endpoint_off_card："
                                                       "%s 的 %s=(%.1f,%.1f) 不在声明卡"
                                                       "「%s」rect 外扩 %gpx 内——路径端点与"
                                                       " data-from/to 不符；该端圆域豁免不"
                                                       "成立，其余几何照判"
                                                       % (label, _eptag, _eppt[0],
                                                          _eppt[1], _epname, _ep_pad),
                                                       meta={"code": "E_LINK_DECL",
                                                             "detail": "endpoint_off_card",
                                                             "link": {"from": lk["from"],
                                                                      "to": lk["to"]},
                                                             "target": _epname,
                                                             "endpoint": _eptag})
                                            # ── 210 刀2：全卡几何（端点卡不再整卡豁免）──
                                            # marker：start 槽只豁免 from 卡、end 槽只豁免
                                            # to 卡（含另一端卡在内的一切其它卡照判）；
                                            # 线段：端点卡只裁 P0/P1 圆域 R=half+BAND_PAD，
                                            # 圈外命中照报，圆域按精确二次求根做集合差。
                                            _c2_hit = None
                                            for n in (geom.get("nodes") or []):
                                                _nid = n["id"]
                                                _card_rect = (n["left"], n["top"],
                                                              n["right"], n["bottom"])
                                                for _mk in _c2_marks:
                                                    if (_mk["slot"] == "start"
                                                            and _nid == lk["from"]):
                                                        continue
                                                    if (_mk["slot"] == "end"
                                                            and _nid == lk["to"]):
                                                        continue
                                                    _area, _ibox = _mk_marker_hit_card(
                                                        _mk["pack"], _card_rect)
                                                    if (_ibox is not None
                                                            and _area > _MK_AREA_EPS):
                                                        _c2_hit = {"id": _nid,
                                                                   "kind": "marker",
                                                                   "slot": _mk["slot"],
                                                                   "geom": _ibox,
                                                                   "ep": None,
                                                                   "approx": sorted(
                                                                       _mk["pack"].get(
                                                                           "approx") or [])}
                                                        break
                                                if _c2_hit:
                                                    break
                                                _pad = _LINK_BAND_PAD + _half
                                                _circ = None
                                                if _nid == lk["from"]:
                                                    _circ = (_c2_p0[0], _c2_p0[1], _ep_pad, "from")
                                                elif _nid == lk["to"]:
                                                    _circ = (_c2_p1[0], _c2_p1[1], _ep_pad, "to")
                                                # 210 刀2 待裁①：端点卡按**卡 rect 本体**
                                                # （零外扩）判——BAND_PAD 扩张带是"别靠近
                                                # 别人卡"的余量，端点卡方向的靠近是合法
                                                # 入卡（§8.1 正例 pos_nomarker/正常入卡短段
                                                # 签定要求）；非端点卡保持扩张带。若用工单
                                                # §五.3 字面（扩张 rect ＋ R_path 圆域），
                                                # 1px 入卡的既有正件会被 4.5px 入卡带误红。
                                                _pad = 0.0 if _circ is not None else _pad
                                                nl = n["left"] - _pad
                                                nr_ = n["right"] + _pad
                                                nt = n["top"] - _pad
                                                nb = n["bottom"] + _pad
                                                for _kindname, _segs in (("seg", _c2_csegs),
                                                                         ("arc", _c2_psegs)):
                                                    for (x0, y0, x1, y1) in _segs:
                                                        if _circ is not None:
                                                            _hh = _seg_hits_rect_outside_circle(
                                                                x0, y0, x1, y1, nl, nr_, nt, nb,
                                                                _circ[0], _circ[1], _circ[2])
                                                        else:
                                                            _hh = _seg_rect_hit(
                                                                x0, y0, x1, y1, nl, nr_, nt, nb)
                                                        if _hh:
                                                            _c2_hit = {
                                                                "id": _nid,
                                                                "kind": _kindname,
                                                                "geom": (x0, y0, x1, y1),
                                                                "slot": None,
                                                                "ep": (_circ[3]
                                                                       if _circ else None)}
                                                            break
                                                    if _c2_hit:
                                                        break
                                                if _c2_hit:
                                                    break
                                        if _c2_hit is not None and _c2_hit["kind"] == "marker":
                                            rf("link.geometry", False,
                                               "E_LINK_MARKER_OVERFLOW：%s 的 %s 槽 marker "
                                               "真实墨迹（命中区间 (%g,%g)-(%g,%g)）压到卡"
                                               "「%s」——墨迹＝内容轮廓（内容 bbox 已退出判据："
                                               "描边胶囊／矩形＋linecap／linejoin／miterlimit＋"
                                               "填充多边形）×完整 PAR（meet/slice/none×九档"
                                               "align）×ref/orient 仿射逆变换，正面积判据 "
                                               "eps=%gpx²%s；210 起按槽位关联：start 只豁免 "
                                               "from 卡、end 只豁免 to 卡，其它卡（含另一端"
                                               "卡）真判；改小 marker 或挪线；.lane 分隔线是"
                                               "约定通道不判"
                                               % ((label,) + (_c2_hit["slot"],)
                                                  + tuple(_c2_hit["geom"])
                                                  + (_c2_hit["id"], _MK_AREA_EPS,
                                                     ("；近似来源：%s（保守外扩，只放大不缩小）"
                                                      % "、".join(_c2_hit["approx"]))
                                                     if _c2_hit["approx"] else "")),
                                               meta={"code": "E_LINK_MARKER_OVERFLOW",
                                                     "detail": None,
                                                     "link": {"from": lk["from"],
                                                              "to": lk["to"]},
                                                     "target": _c2_hit["id"],
                                                     "slot": _c2_hit["slot"],
                                                     "approx": bool(_c2_hit["approx"]),
                                                     "hit": [round(_v, 2) for _v
                                                             in _c2_hit["geom"]]})
                                        elif _c2_hit is not None and _c2_hit["ep"] is not None:
                                            rf("link.geometry", False,
                                               "E_LINK_OVERLAP detail=endpoint_path：%s 的"
                                               "连接%s (%g,%g)-(%g,%g) 越出 %s 端圆域"
                                               "（R=half+BAND_PAD=%gpx）仍压到关联卡「%s」"
                                               "——端点只做局部豁免，不得因起点在卡外而"
                                               "豁免整卡；rect 外扩 _LINK_BAND_PAD=%gpx%s"
                                               % ((label,) + (_c2_hit["kind"],
                                                  ) + tuple(_c2_hit["geom"])
                                                  + (_c2_hit["ep"], _ep_pad,
                                                     _c2_hit["id"], _LINK_BAND_PAD,
                                                     "＋笔宽半宽 %gpx" % _half if _half else "")),
                                               meta={"code": "E_LINK_OVERLAP",
                                                     "detail": "endpoint_path",
                                                     "link": {"from": lk["from"],
                                                              "to": lk["to"]},
                                                     "target": _c2_hit["id"],
                                                     "slot": None,
                                                     "approx": False})
                                        elif _c2_hit is not None and _c2_hit["kind"] == "arc":
                                            rf("link.geometry", False,
                                               "E_LINK_OVERLAP：%s 的连接采样弧身段 "
                                               "(%g,%g)-(%g,%g) 压到卡「%s」（几何权威＝"
                                               "浏览器 LINK points 自适应采样＋相邻点真相"
                                               "交，206 刀 1；rect 外扩 _LINK_BAND_PAD=%gpx"
                                               "%s；.lane 分隔线是约定通道不判）"
                                               % ((label,) + tuple(_c2_hit["geom"]) + (_c2_hit["id"],
                                                  _LINK_BAND_PAD,
                                                  "＋笔宽半宽 %gpx" % _half if _half else "")),
                                               meta={"code": "E_LINK_OVERLAP",
                                                     "detail": None,
                                                     "link": {"from": lk["from"],
                                                              "to": lk["to"]},
                                                     "target": _c2_hit["id"],
                                                     "slot": None})
                                        elif _c2_hit is not None:
                                            rf("link.geometry", False,
                                               "E_LINK_OVERLAP：%s 的连接线段 (%g,%g)-(%g,%g) "
                                               "压到卡「%s」（几何权威＝浏览器 LINK corners；"
                                               "rect 外扩 _LINK_BAND_PAD=%gpx%s；.lane 分隔"
                                               "线是约定通道不判）"
                                               % ((label,) + tuple(_c2_hit["geom"]) + (_c2_hit["id"],
                                                  _LINK_BAND_PAD,
                                                  "＋笔宽半宽 %gpx" % _half if _half else "")),
                                               meta={"code": "E_LINK_OVERLAP",
                                                     "detail": None,
                                                     "link": {"from": lk["from"],
                                                              "to": lk["to"]},
                                                     "target": _c2_hit["id"],
                                                     "slot": None})
                                        else:
                                            rf("link.geometry", True)
                                        _c2_declared += 1
                else:
                    # 196：无 d／d 空的 <path> 不计入（浏览器不画）——paths 为空即
                    # 该声明没有可判的几何，fail closed 判红（d_parse 档在恰 1 分支）。
                    rf("link.geometry", False,
                       "E_LINK_DECL detail=no_path：%s 的声明内没有 d 非空的 <path>"
                       "（缺失、空值或藏在非 path 载体里），按 fail closed 判红"
                       % label)

            # ── 186＋191＋196：声明↔path 对平（整类兜底）——每条声明都应**恰有 1 个**
            # 干净且可解析的 <path>（parser 口径：paths 恰 1＋白名单过＋segs 非空），
            # 不等则 fail closed；缺属性等已在本单报过红的声明从 _decls_total 剔除
            # （同因不两报，191 §三.3）。正件逐条恰 1 path，对平成立、不误红。
            # 201 C2：对平兜底按模式取口径——legacy 用源码可解析数（现版语义）；
            # dom 用 LINK 判据已给结论的声明数（§五 同因不两报：d 三档红后不再
            # 连报 count_mismatch；结构闸红 strays/multi/unsupported/no_path 仍
            # 与现版一致计入缺失侧）；tamper／PROBE_ABSENT 停机时几何判定整体
            # 未跑，兜底一并停（判词已红在先）。
            if _c2_mode == "dom":
                if not _c2_stop and _c2_declared != _decls_total:
                    rf("link.decl", False,
                       "E_LINK_DECL detail=count_mismatch：%d 条 .swim-link 声明只有 %d 条"
                       "恰含 1 个可解析 <path>——缺 path／多 path／d 无法解析的声明按 "
                       "fail closed 判红" % (_decls_total, _c2_declared))
            # 208 刀3 簇D：legacy 侧对账同样受停机守卫（CAPS_MISSING 停几何后
            # 不得再出 count_mismatch 次级红；零声明件 0==0 本就不报）。
            elif not _c2_stop and _decls_with_path != _decls_total:
                rf("link.decl", False,
                   "E_LINK_DECL detail=count_mismatch：%d 条 .swim-link 声明只有 %d 条"
                   "恰含 1 个可解析 <path>——缺 path／多 path／d 无法解析的声明按 "
                   "fail closed 判红" % (_decls_total, _decls_with_path))
            # 204 刀 2（P0-Ⅱ）：顺序对平汇总——数量相等但按序四字段（from/to/
            # kind/sig）不符（源码与 DOM 顺序颠倒）→ 同码 count_mismatch，判词
            # 注明顺序（203 §五-97 攻击面）。
            if _c2_mode == "dom" and not _c2_stop and _c2_order_bad:
                rf("link.decl", False,
                   "E_LINK_DECL detail=count_mismatch：源码声明与浏览器 LINK 数量"
                   "相等但按序对不上（from/to/kind/sig 逐位核对有差异）——顺序颠倒"
                   "或字段漂移，先重跑 link --apply 对平")
            # 202 C3（T4）：对拍字段与汇总整段删除——dom 几何唯一权威＝浏览器，
            # 无对拍对象；link_mode 仍随报告带出（见下方报告组装）。

            # ── 199 C0 补丁③：VIS 可见性判定（E_LINK_INVISIBLE，只判完全不可见）──
            # 判定口径按 199 实测表固化（Edge 158.0.4370.45）：checkVisibility 对
            # 「祖先 g display:none」漏报（g/p 级 check 恒 true）→ 补 computed
            # display；stroke 只认 path 级 computed（g 级恒初始值 none，判它会全件
            # 误红）；inDefs 独立判。口径＝inDefs／g.display=none／path.check=false／
            # path.display=none／path.visibility=hidden／path.stroke=none／
            # path.stroke-width=0——虚线、低对比、opacity 0.99、笔宽很小不判
            # （工单 §三.4）。无 VIS 段（旧探针 dump）整体跳过、不新增红；对不上
            # VIS 项的声明不判（template 内声明 DOM 侧 querySelectorAll 看不到，
            # 归 C1 的 LINK 段计数收口，本单不新增判据）。
            _vis_obj = (dom_snapshot or {}).get("vis")
            _vis_items = ((_vis_obj or {}).get("links")
                          if isinstance(_vis_obj, dict) else None)
            # 204 刀 4（§五-125）：TAMPER（native 假／剥脚本对照不一致）后停
            # 一切基于该 LINK/同探针数据的次级红，只留 E_DOM_TAMPER——VIS 同出
            # 被污染探针，不消费。
            if isinstance(_vis_items, list) and not _c2_stop:
                _vis_map = {}
                for _it in _vis_items:
                    if isinstance(_it, dict) and _it.get("from"):
                        _key = (str(_it.get("from")), str(_it.get("to")),
                                str(_it.get("kind")), str(_it.get("sig")))
                        _vis_map.setdefault(_key, _it)
                _vis_bads = []
                for lk in link_decls:
                    _vsig = None
                    for k, v in lk["attrs"]:
                        if k.lower() == "data-link-sig":
                            _vsig = v
                            break
                    _vit = _vis_map.get((str(lk.get("from")), str(lk.get("to")),
                                         str(lk.get("kind")), str(_vsig)))
                    if _vit is None:
                        continue
                    label_v = "「%s」→「%s」" % (lk.get("from"), lk.get("to"))
                    _vbad = []
                    if _vit.get("inDefs") is True:
                        _vbad.append("声明 g 祖先链落在 <defs> 内（不渲染）")
                    _vg = _vit.get("g")
                    if isinstance(_vg, dict) and _vg.get("display") == "none":
                        _vbad.append("声明 g computed display=none")
                    for _pi, _vp in enumerate(_vit.get("paths") or []):
                        if not isinstance(_vp, dict):
                            continue
                        _pv = "（直接 path #%d）" % (_pi + 1)
                        if _vp.get("check") is False:
                            _vbad.append("path checkVisibility=false" + _pv)
                        if _vp.get("display") == "none":
                            _vbad.append("path computed display=none" + _pv)
                        if _vp.get("visibility") == "hidden":
                            _vbad.append("path computed visibility=hidden" + _pv)
                        if _vp.get("stroke") == "none":
                            _vbad.append("path computed stroke=none" + _pv)
                        try:
                            _vsw_raw = _vp.get("stroke_width")
                            _vsw = (float(str(_vsw_raw).rstrip("px"))
                                    if _vsw_raw is not None else None)
                        except (TypeError, ValueError):
                            _vsw = None
                        if _vsw == 0:
                            _vbad.append("path computed stroke-width=0" + _pv)
                    if _vbad:
                        _vis_bads.append("%s：%s" % (label_v, "、".join(_vbad)))
                rf("link.visibility", not _vis_bads,
                   ("E_LINK_INVISIBLE：%s——完全不可见的连接判红（虚线／低对比／"
                    "opacity<1／笔宽很小不在此判）" % "；".join(_vis_bads))
                   if _vis_bads else None)

    # 0) PNG 先解码；尺寸是硬事实，不拿 pair 画布替代
    im = None
    png_w = png_h = None
    decode_err = None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        png_w, png_h = im.size
    except ImportError:
        decode_err = "缺 Pillow，像素闸跑不了（装之前先查家里有没有）"
    except Exception as e:
        decode_err = "PNG 打不开：%s" % e
    rf("png.decode", decode_err is None, decode_err)

    # 0.1) pair 必填且一次核全：结构／路径／哈希／字节／画布／模板画布
    pair_obj = None
    pair_raw = None          # 4C-4：pair capped 读字节；不带 pair 时保持 None（_gate_raws 兜底）
    if pair:
        try:
            pair_raw = _read_bytes_capped(pair)
        except _DeliverInputTooLarge as e:
            return _gate_input_fail(
                "single_file",
                "role=pair 单件超过上限（读到 %d B，上限 %d B＝%.1f MiB）"
                % (e.n, e.limit, e.limit / (1024.0 * 1024.0)))
        except OSError:
            pair_raw = None          # 交给 _validate_pair 按原路径报 pair 读取失败
        pair_obj, pfails, _pair_checks = _validate_pair(
            pair, html, png, canvas=canvas, raw_html=raw_html, raw_png=raw,
            raw_pair=pair_raw,
            png_dims=[png_w, png_h] if png_w is not None else None, rec=rec)
        fails.extend(pfails)
        if pair_obj is None:
            rskip("pair.fields", "pair 读不出／不是对象，字段级核对未执行", required=True)
    else:
        rf("pair.required", False,
           "E_PAIR_MISMATCH detail=pair_required：gate 必须带 --pair，不许裸图过闸")
    if isinstance(pair_obj, dict):
        tpl = pair_obj.get("template")
        if isinstance(tpl, str):
            expected_lang = "en" if tpl.endswith("-en") else ("cn" if tpl.endswith("-cn") else None)
            if expected_lang and lang in ("cn", "en"):
                rf("pair.lang", lang == expected_lang,
                   "E_PAIR_LANG_MISMATCH：pair template %s 要求 lang=%s，实传 %s"
                   % (tpl, expected_lang, lang))

    # 0.5) 文字稿对拍（012A）：与 --pair 同用先 pair 核对再 draft 对拍，互不替代
    draft_field = None
    draft_lock_field = None
    terms_field = None
    if draft_lock and not draft:
        return _gate_early_fail("gate 的 --draft-lock 必须和 --draft 一起用",
                                report, lang)
    if terms and not draft:
        return _gate_early_fail("gate 的 --terms 必须和 --draft 一起用",
                                report, lang)
    if draft:
        dt = draft_text
        if dom_snapshot is None:
            rskip("draft", "可见 DOM 快照失败，文字稿对拍未执行", required=True)
        else:
            draft_field, draft_fail = _draft_compare(dt, dom_snapshot["text"], draft,
                                                     source_text=src_text)
            draft_field.update({"visible_text_sha256": dom_snapshot["sha256"],
                                "visible_text_chars": dom_snapshot["chars"],
                                "dom_snapshot_edge_version": dom_snapshot["edge_version"]})
            rf("draft", draft_fail is None, draft_fail)
            if not draft_fail:
                notes.append("draft 对拍：可见 DOM 内容字 %d 个全在（源码预检 %d，precheck_only）"
                             % (draft_field["content_chars"],
                                len(_content_chars(src_text))))
        if draft_lock:
            draft_lock_field, lock_fail = _draft_lock_check(draft_lock, draft)
            rf("draft-lock", lock_fail is None, lock_fail)
            if not lock_fail:
                notes.append("draft-lock：SHA256／字节／内容字三项同冻结稿")
                conf = (draft_lock_field or {}).get("confirmation")
                if conf and conf.get("checked"):
                    notes.append("确认来源 %s：来源文件 SHA256／字节相符" % conf.get("kind"))
        else:
            rskip("draft-lock", "未传 --draft-lock（文字稿冻结未核）")
        if terms:
            terms_obj, terr = _load_terms(terms)
            if terr:
                return _gate_early_fail(terr, report, lang)
            if dom_snapshot is None:
                rskip("terms", "可见 DOM 快照失败，术语锁定未执行", required=True)
            else:
                terms_field, terms_fails = _terms_check(dt, terms_obj, dom_snapshot["text"])
                rec.run("terms", not terms_fails, terms_fails[0] if terms_fails else None)
                fails.extend(terms_fails)
                if not terms_fails:
                    notes.append("terms：术语锁定 %d 条全过（可见 DOM）" % terms_field["terms"])
        else:
            rskip("terms", "未传 --terms（术语锁定未核）")
    else:
        rskip("draft", "未传 --draft（文字稿未对拍）")
        rskip("draft-lock", "未传 --draft-lock（文字稿冻结未核）")
        rskip("terms", "未传 --terms（术语锁定未核）")

    # 1) 控制字符（heredoc 把 \\1 吃成 chr(1)，渲出来是一块「口」）
    bad = re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", src)
    rf("html.control_chars", not bad, "HTML 控制字符 %d 个" % len(bad) if bad else None)

    # 2) 语言闸（C25：只认可见 DOM 快照；源码正则只作预检）
    if dom_snapshot is None:
        rskip("lang.cjk", "可见 DOM 快照失败，汉字统计未执行", required=(lang == "en"))
    else:
        cjk = len(re.findall(CJK, dom_snapshot["text"]))
        if lang == "en":
            rf("lang.cjk", not cjk, "EN 闸：正文残留汉字 %d 处" % cjk if cjk else None)
        else:
            rskip("lang.cjk", "lang=cn 不裁汉字（只报数）")
            notes.append("正文汉字 %d 处（可见 DOM，参考）" % cjk)

    # 3) 引号统一：句内引用用双弯引号，直引号＝漏网（C25：只认可见 DOM）
    if dom_snapshot is None:
        rskip("html.straight_quotes", "可见 DOM 快照失败，直引号统计未执行", required=True)
    else:
        q = _straight_quotes_text(dom_snapshot["text"])
        rf("html.straight_quotes", not q,
           "正文里有 %d 处直双引号 \" ——句内引用改双弯引号（U+201C/U+201D），撇号 U+2019" % q
           if q else None)

    # 4) 同名类冲突（跨构件抢同一个类名，渲出来整张错位）
    dup = _css_class_dupes(src)
    rf("css.class_dupes", not dup,
       "CSS 同名类被重复定义：%s ——构件类名要带前缀，抄片段前先 grep"
       % ", ".join("." + d for d in dup) if dup else None)

    # 5) 尺寸与余量（C04：PNG 实测尺寸始终是硬事实；pair 只对照，不替代）
    cw = chh = None
    if canvas:
        try:
            cw, chh = _parse_canvas(canvas)
        except Exception:
            if not any(i["name"] == "cli.canvas.parse" for i in rec.items):
                rf("cli.canvas.parse", False,
                   "E_PAIR_MISMATCH detail=canvas_parse：--canvas 不是 WxH：%r" % (canvas,))
    elif pair_obj and isinstance(pair_obj.get("canvas"), dict):
        pc = pair_obj["canvas"]
        if isinstance(pc.get("width"), int) and isinstance(pc.get("height"), int):
            cw, chh = pc["width"], pc["height"]
            notes.append("画布取自 pair（%dx%d），再与 PNG 实测对拍" % (cw, chh))
    elif png_w is not None:
        cw, chh = png_w, png_h
        notes.append("未传 --canvas，画布以 PNG 实测 %dx%d 为准" % (cw, chh))
    if png_w is None:
        rskip("canvas.dims", "PNG 解码失败，尺寸没量", required=True)
    elif cw is None:
        rskip("canvas.dims", "画布未知（--canvas 解析失败，pair 也没给出可用画布）", required=True)
    else:
        rf("canvas.dims", (png_w, png_h) == (cw, chh),
           "PNG %dx%d ≠ 声明画布 %dx%d" % (png_w, png_h, cw, chh))

    natural_source = None
    probe_samples = []
    probe_variance = None
    pair_natural = (pair_obj or {}).get("gate", {}).get("natural_height") \
        if isinstance((pair_obj or {}).get("gate"), dict) else None
    natural_delta = None
    if natural is not None:
        natural_source = "manual"
        rf("probe.natural", False,
           "E_NATURAL_MANUAL_NOT_ALLOWED：生产 gate 不接受 --natural 手工值，必须现量 probe")
        notes.append("natural 由 --natural 手工覆盖（调试用；本闸已按 C04 拒收）")
    else:
        try:
            natural, _, probe_samples = natural_height(html, workdir=workdir, edge=edge)
            probe_variance = max(probe_samples) - min(probe_samples) if probe_samples else None
            natural_source = "probe"
            rf("probe.natural", True)
            notes.append("自然高由稳定 probe 现量（samples=%s variance=%s）"
                         % (probe_samples, probe_variance))
        except SystemExit as e:
            natural = None
            natural_source = "probe"
            rf("probe.natural", False, "E_BODY_HEIGHT_MISSING：量不到自然高（%s）" % e)
            notes.append("量不到自然高，余量这项没验")
    if pair_natural is not None:
        if natural is not None:
            natural_delta = natural - pair_natural
            notes.append("pair 记录自然高 %s；现量 %s；差值 %+d" % (pair_natural, natural, natural_delta))
        else:
            notes.append("pair 记录自然高 %s；现量失败" % pair_natural)
    if natural is not None:
        notes.append("自然高 %s" % natural)
        if chh is not None:
            slack = chh - natural
            if slack < 0:
                slack_msg = ("内容溢出画布：自然高 %d > 画布 %d（收 gap／padding／段落间距，别先缩字号）"
                             % (natural, chh))
            elif slack > slack_max:
                slack_msg = ("画布空洞 %dpx（>slack-max %d）：把差值分进行距、卡内边距、段落间距，别留空洞"
                             % (slack, slack_max))
            else:
                slack_msg = None
                notes.append("余量 %dpx（≤%d 合格）" % (slack, slack_max))
            rf("slack", slack_msg is None, slack_msg)
        else:
            rskip("slack", "画布未知，余量算不出", required=True)
    else:
        rskip("slack", "自然高没量到，余量没验", required=True)

    # ── 168 单（S03）：单段空白判据 gap.max（body 层）──
    # 触发：同次 dom_snapshot 带 GAP 段才跑；旧件无 GAP 段整体跳过（notes 记一句）、
    # 报告形态不变。阈值 _MAX_GAP=100（166 K5：实测显式最大 64＋56% 余量），判红带
    # _GAP_TOL=0.5 容差（166 §五：亚像素）。gate 不做来源二次采样、不新增 Edge 启动，
    # 判红只看同次快照数值；判词纯中文无入口码（与 slack 同风格），固定 grep token
    # 用「单段空白」。边界写死 body 层：嵌套 .card .sub 贴底对齐属版面语言，不判
    # 空洞（166 §二.3），此取舍写进 components §单段判据。
    gap_max_val = None
    gap_max_ok = True
    gap_worst_between = None
    # 168 §五-3「auto 465 不被 gap.max 重复报」的 gate 级落法：单段阈值联动
    # --slack-max——总量闸放宽（空壳母版调试 --slack-max 500）时分布闸同标，
    # auto 大段不成为唯一触发者（166 §三.2 恒等式「auto 段 >100 ⇒ slack 已红」
    # 只在默认 slack-max=100 下成立）。默认 100 时与工单阈值 _MAX_GAP 逐字一致。
    gap_eff_max = max(_MAX_GAP, slack_max)
    _g = (dom_snapshot or {}).get("gap")
    if _g is None:
        notes.append("旧件无单段采样，跳过")
    else:
        _gap_list = _g.get("gaps") or []
        if _gap_list:
            gap_max_val = max(float(x.get("gap") or 0.0) for x in _gap_list)
            _worst = max(_gap_list, key=lambda x: float(x.get("gap") or 0.0))
            gap_worst_between = _worst.get("between")
            gap_max_ok = not (gap_max_val > gap_eff_max + _GAP_TOL)
            rf("gap.max", gap_max_ok,
               "单段空白 %spx（>%d）：空洞集中在第 %s 块之间；显式间距收到 ≤%d 须同步补内容，"
               "auto 贴底间距改补内容或降画布，别只收前面间距"
               % (round(gap_max_val, 1), gap_eff_max, gap_worst_between, gap_eff_max))
            if gap_max_ok:
                notes.append("单段空白最大 %spx（≤%d 合格）"
                             % (round(gap_max_val, 1), gap_eff_max))
        else:
            notes.append("单段空白：body 无可见子块段距，无可判段")

    # 7.5) .foot 结构锚（035→054 P0-01；C26）：HTML parser 与 DOM 快照双核；
    #      胶囊行数／行宽只认浏览器实测，红带只作人眼提示。
    foot_n, foot_blocks, foot_err = _foot_count(src)
    if foot_err is None and dom_snapshot is not None:
        dall = dom_snapshot.get("foot") or {}
        df = dall.get("foot") or {}
        dblocks = df.get("blocks")
        ddirect = df.get("direct_blocks")
        ditems = df.get("items") or []
        if (df.get("count") != len(foot_blocks)
                or not isinstance(dblocks, list) or dblocks != foot_blocks
                or not isinstance(ddirect, list) or ddirect != dblocks
                or len(ditems) != foot_n):
            foot_err = ("E_PILL_STRUCTURE detail=structure：DOM .foot %s 块／<i> %s 颗"
                        "（direct %s），HTML .foot %d 块／<i> %s 颗"
                        % (df.get("count"), len(ditems), ddirect,
                           len(foot_blocks), "+".join(str(b) for b in foot_blocks)))
    rf("pill.structure", foot_err is None, foot_err)

    spans = []
    if im is None:
        for _name in ("pixel.ring", "pill.count", "pill.lines", "pill.row_width"):
            rskip(_name, "PNG 解码失败（%s），像素闸没跑" % decode_err, required=True)
    else:
        w, h = png_w, png_h
        px = im.load()

        def ink(p):
            return abs(p[0] - INK_BG[0]) + abs(p[1] - INK_BG[1]) + abs(p[2] - INK_BG[2]) > 30

        def isred(p):
            return (abs(p[0] - RED[0]) <= RED_TOL[0] and abs(p[1] - RED[1]) <= RED_TOL[1]
                    and abs(p[2] - RED[2]) <= RED_TOL[2] and p[2] >= RED_BMIN)

        # 6) 外 6px 环＝0（内容越出画布）
        ring = sum(1 for x in range(w) for y in list(range(6)) + list(range(h - 6, h)) if ink(px[x, y])) \
            + sum(1 for y in range(h) for x in list(range(6)) + list(range(w - 6, w)) if ink(px[x, y]))
        rf("pixel.ring", not ring, "外 6px 环墨点 %d 个（内容越出画布）" % ring if ring else None)

        # 7) 红色横带：只报跨度与块数，花不花归人判；C26 起不再承担胶囊定位
        rows = [y for y in range(0, h, 2)
                if sum(1 for x in range(0, w, 4) if isred(px[x, y])) > 2]
        bands = []
        for y in rows:
            if bands and y - bands[-1][1] <= 14:
                bands[-1] = (bands[-1][0], y)
            else:
                bands.append((y, y))
        for b0, b1 in bands:
            if b1 - b0 < 10:
                continue
            xs = [x for x in range(0, w) if any(isred(px[x, y]) for y in range(b0, b1 + 1, 2))]
            if not xs:
                continue
            runs = []
            for x in xs:
                if runs and x - runs[-1][1] <= 40:
                    runs[-1][1] = x
                else:
                    runs.append([x, x])
            runs = [r for r in runs if r[1] - r[0] >= 8]
            if runs:
                spans.append((b0, b1, min(r[0] for r in runs), max(r[1] for r in runs), len(runs)))
        # 0.8.1 B2：横带 notes 人话口径（工单文案）——不报 M、不改 spans／schema／digest；
        # SKILL 命门段已讲「段数≠强调红处数」，此处与之一体。
        notes.append("红色横带 %d 段（含节号／描边／motto 框／胶囊边；只报跨度与块数，不裁定。"
                     "强调红处数须人判，不能拿段数比「≤2 处」）：%s"
                     % (len(spans), "; ".join("y%d-%d 跨x%d–x%d/%d块" % s for s in spans)))

    # 8) 胶囊（C26）：行数／行宽只认 DOM 快照；PNG 解码失败仍按旧契约记"未执行＝不过"。
    pill_dom = None
    if im is not None:
        if dom_snapshot is None:
            for _name in ("pill.count", "pill.lines", "pill.row_width"):
                rskip(_name, "可见 DOM 快照失败，胶囊实测未执行", required=True)
        elif foot_err is not None:
            for _name in ("pill.count", "pill.lines", "pill.row_width"):
                rskip(_name, "HTML .foot 结构没过（见 pill.structure），胶囊实测未执行",
                      required=True)
        else:
            dall = dom_snapshot.get("foot") or {}
            df = dall.get("foot") or {}
            items = df.get("items") or []
            body = dall.get("body") or {}
            foot = df
            rf("pill.count", len(items) == foot_n,
               "有胶囊折行：胶囊定位与 .foot 不符（检出 %d 颗／HTML %d 颗）"
               % (len(items), foot_n))
            lines = [int(it.get("lines") or 0) for it in items]
            rf("pill.lines", bool(lines) and max(lines) <= 1,
               "E_PILL_WRAP detail=item_lines：有胶囊折行：文字行数 %s（每颗须 1 行）" % lines)
            bx, bw = body.get("left"), body.get("width")
            fx, fw = foot.get("x"), foot.get("width")
            if not all(isinstance(v, (int, float)) for v in (bx, bw, fx, fw)) or bw <= 0:
                rskip("pill.row_width", "DOM 没给出 body／foot 尺寸，行宽没量", required=True)
            else:
                over = fx < bx - 2 or fx + fw > bx + bw + 2
                            # 0.8.1 B5：row_width 主句去歧义——整行超宽不是文字折行；
                # token「有胶囊折行」保留作兼容检索（run.py bad_pill 依赖），不改 rc／token 集合／判据。
                msg = ("E_PILL_WRAP detail=row_width：胶囊行宽超限（不是文字折行；"
                       "入口 token「有胶囊折行」仅兼容检索）："
                       "DOM 行宽 %dpx 超出内容宽 %dpx（容差 2px）"
                       % (int(round(fw)), int(round(bw))))
                if items:
                    _pd = "／".join(
                        "#%d「%s」%dpx" % (i + 1, (it.get("text") or "?"),
                                          int(round(float(it.get("width") or 0))))
                        for i, it in enumerate(items))
                    msg += "；逐颗（序号｜首6字｜宽）：" + _pd
                if over and spans:
                    pix = spans[-1][3] - spans[-1][2]
                    msg += ("；像素红带对照（仅人眼提示）：行宽 %dpx 超出内容宽 %dpx"
                            % (int(round(pix)), int(round(bw))))
                rf("pill.row_width", not over, msg if over else None)
                notes.append("胶囊 DOM：HTML .foot %d 块／<i> %s（合计 %d 颗）；"
                             "DOM %d 颗／行数 %s／行宽 %dpx／内容宽 %dpx"
                             % (len(foot_blocks), "+".join(str(b) for b in foot_blocks),
                                foot_n, len(items), lines,
                                int(round(fw)), int(round(bw))))
                pill_dom = {"source": "dom", "count": len(items), "lines": lines,
                            "row_width": round(fw, 1), "body_width": round(bw, 1),
                            "x": round(fx, 1),
                            "text_x": foot.get("text_x"),
                            "text_width": foot.get("text_width")}

    notes.append("本闸覆盖面自报：行/列按 2px/4px 采样，小面积红（节号、单标点）可能低于阈值不计入；"
                 "判红只认 #A0432A±(30,18,14) 且 b≥28；行组间隔 %dpx；"
                 "**不看**：术语跨张一致、字形美观、语义是否答对问题——那三条归人。" % LINE_GROUP_GAP)

    inputs = {}
    _gate_raws = {"html": raw_html, "png": raw, "pair": pair_raw}
    for role, p in (("html", html), ("png", png), ("pair", pair),
                    ("draft", draft), ("terms", terms), ("draft-lock", draft_lock),
                    ("material-plan", material_plan)):
        if p:
            try:
                inputs[role] = _gate_input(p, raw=_gate_raws.get(role))
            except _DeliverInputTooLarge as e:
                fails.append(
                    "E_GATE_INPUT detail=single_file role=%s 单件超过上限"
                    "（读到 %d B，上限 %d B＝%.1f MiB）"
                    % (role, e.n, e.limit, e.limit / (1024.0 * 1024.0)))
            except Exception as e:
                fails.append("E_GATE_INPUT role=%s：%s" % (role, e))
                    # 确认来源是锁内引用，gate 没有独立 --confirm；从锁检查结果取哈希。
    cfi = (draft_lock_field or {}).get("confirmation") if isinstance(draft_lock_field, dict) else None
    if isinstance(cfi, dict) and cfi.get("checked") and cfi.get("sha256") and cfi.get("bytes") is not None:
        # P1-03：path 统一写 basename（与 deliver 同口径）；带目录的来源在锁核对处已拒，
        # 真要留目录信息另放 source_relative，不混进 path。
        src_rel = str(cfi.get("source")).replace("\\", "/")
        inputs["confirmation"] = {"path": os.path.basename(src_rel),
                                  "sha256": cfi.get("sha256"),
                                  "bytes": cfi.get("bytes")}
        if src_rel != inputs["confirmation"]["path"]:
            inputs["confirmation"]["source_relative"] = cfi.get("source")

    # 4A F-3：绿件给可复制的 deliver 命令（只 basename，不写绝对路径——--redact 报告
    # 不许含绝对路径，deliver 也拒收含绝对路径的报告）。红件 next=[]。--to／--name
    # 留占位符由人填；附件按 CLI 依赖补齐（--draft-lock／--material-plan 须同带
    # --draft；锁内确认来源须带 --confirm，否则照抄撞 E_DELIVER_CONFIRM_MISSING）。
    # next 不进 _verdict_payload 白名单（不参与 canonical digest）。
    # 报告名也用占位符 <gate-report.json>（不写 basename(report)）：报告内容不得随
    # --report 文件名变化，否则破 console／build 两条逐字节不变量（同参数→同字节）。
    _next = []
    if not fails:
        if not report:
            _next.append("先加 --report <gate-report.json> 落报告，再按报告 next 执行交付")
        else:
            _dl = ["py -B paperflow.py deliver",
                   _psq(os.path.basename(html)), _psq(os.path.basename(png)),
                   _psq("<gate-report.json>"),
                   "--to " + _psq("<交付目录>"), "--name " + _psq("<slug>")]
            if draft:
                _dl.append("--draft " + _psq(os.path.basename(draft)))
            if terms:
                _dl.append("--terms " + _psq(os.path.basename(terms)))
            if draft_lock:
                _dl.append("--draft-lock " + _psq(os.path.basename(draft_lock)))
            if material_plan:
                _dl.append("--material-plan " + _psq(os.path.basename(material_plan)))
            if isinstance(cfi, dict) and cfi.get("checked") and cfi.get("sha256") \
                    and cfi.get("bytes") is not None and cfi.get("source"):
                _dl.append("--confirm " + _psq(os.path.basename(
                    str(cfi.get("source")).replace("\\", "/"))))
            # 0.8.1 A2：命令前加一行路径上下文（方案甲）——包根照抄不再撞 E_DELIVER_SOURCE_MISSING。
            # 仍不进 _verdict_payload／digest；不新增 gate schema 字段；deliver 不校验 next 内容。
            _next.append("# 在产物目录执行；若在包根执行，请把 html/png/附件路径改为相对包根")
            _next.append(" ".join(_dl))
    # 0.9 C2：`.src` 行级 data-quote-for → quote_map（只读映射，不进 fails／不改 ok）。
    # 解析源＝源码侧 [data-node] 集合（与 link 的 _parse_swim_decls 同源；主线段无
    # .lanes 时 DOM geom 无 nodes，源码侧才是权威）；未命中只写 notes 提示行。
    quote_map = []
    if draft is not None:
        _q_rows = _src_quote_rows_pos(src)
        _q_nodes = set(link_node_ids or [])
        for _qi, _qrow in enumerate(_q_rows):
            _qv = _qrow["quote_for"]
            _qres = _qv in _q_nodes
            quote_map.append({"src_index": _qi, "quote_for": _qv,
                              "line": _qrow["line"], "resolved": _qres})
            if not _qres:
                notes.append("quote_for_unresolved: %s" % _qv)
    # 0.9.1 刀1 F2：未命中引用进 next 人工核对提示（next 是既有白名单键；
    # 不碰 ok／fails／schema，不参与 digest）。
    _q_miss = [q for q in quote_map if not q.get("resolved")]
    if _q_miss:
        _next.append("%d 处 .src 引用未对上 data-node（行号见 quote_map／notes）；"
                     "不影响本次 ok，交付前人工核对 data-quote-for" % len(_q_miss))
    summ = rec.summary()
    result = {"schema": "yb-paperflow-gate/2",
              "ok": not fails, "png_bytes": len(raw),
              "png_sha256_16": png_hash16,
              "html_bytes": len(raw_html),
              "html_sha256_16": html_hash16,
              "natural_height": natural, "natural_source": natural_source,
              "slack_max": slack_max,
              "max_gap": gap_max_val, "max_gap_ok": gap_max_ok,
              "threshold": gap_eff_max,
              "pair_natural_height": pair_natural, "natural_delta": natural_delta,
              "probe": {"samples": probe_samples, "variance": probe_variance},
              "inputs": inputs,
              "checks_run": summ["checks_run"],
              "checks_passed": summ["checks_passed"],
              "checks_failed": summ["checks_failed"],
              "checks_skipped": summ["checks_skipped"],
              "checks": rec.items,
              "checked_lang": lang,
              "template": (pair_obj or {}).get("template") if isinstance(pair_obj, dict) else None,
              "coverage": {"row_step_px": 2, "col_step_px": 4,
                           "red_tolerance": list(RED_TOL), "red_b_min": RED_BMIN,
                           "line_group_gap_px": LINE_GROUP_GAP},
              "not_checked": ["术语跨张一致", "字形美观", "语义是否答对问题", "红笔花不花"],
              "edge_version": _edge_version(edge),
              "visible_text_sha256": dom_snapshot["sha256"] if dom_snapshot else None,
              "visible_text_chars": dom_snapshot["chars"] if dom_snapshot else None,
              "dom_snapshot_edge_version": dom_snapshot["edge_version"] if dom_snapshot else None,
              "dom_snapshot_error": dom_error,
              "visible_text_precheck": {"chars": len(_content_chars(src_text)),
                                        "precheck_only": True},
              "pill": pill_dom,
              "workdir": _resolve_workdir(workdir),
              "package_version": _package_version(),
              "draft": draft_field, "draft_lock": draft_lock_field,
              "terms": terms_field, "pair": pair, "fails": fails, "notes": notes,
              "next": _next, "quote_map": quote_map}
    if fails:
        result["fails_view"] = _gate_fails_view(fails)
    if material_field is not None:
        result["material"] = material_field
    # 200 C1 §3.5：link_source 只带出、不判红——LINK 是报告观察字段不是 check，
    # 不进 fails／rf()，checks_run/passed/failed 计数与 C1 前一致；caps 仅随
    # LINK 写入，gate 本刀不读 caps、不切 legacy（C2/C3 再消费）。
    _link_source_field = None
    if dom_snapshot is not None:
        _link_source_field = dom_snapshot.get("link")
    if _link_source_field is not None:
        result["link_source"] = _link_source_field
    # 202 C3（T4）：link_mode——连接声明件且快照成功才带（无声明件报告形态
    # 与 C1 一致；快照失败件模式无从判也不带）。link_mode＝"dom"｜
    # "legacy_source"；对拍字段 link_geometry_source 已随 C3 删除。
    if link_decls and dom_snapshot is not None:
        result["link_mode"] = _c2_mode
        # 204 刀 4（P0-Ⅳ）：user_script_count 从只记录升为报告显式字段；
        # >0 时已跑剥脚本对照（notes 摘要出数；不得仅凭 >0 判红——合法脚本件
        # 一夜全红是工单明令禁止的）。
        _c2_us = (dom_snapshot.get("link") or {}).get("user_script_count")
        if _c2_us is not None:
            result["user_script_count"] = _c2_us
            if _c2_us > 0:
                notes.append("页内脚本 %d 个（user_script_count）——已跑剥脚本"
                             "对照验证连接面未被脚本改动" % _c2_us)
    if redact:
        result = _redact_report(result, _resolve_workdir(workdir))
    rrc = _write_report(report, result, redact=redact, workdir=workdir)
    if rrc == 2:
        return 2
    print(json.dumps(result, ensure_ascii=not no_ascii, indent=2))
    return 1 if fails else 0


def _fonts_installed():
    """读注册表字体名（HKLM＋HKCU Fonts 键）＋ Fonts 目录文件名，
    返回 (regular_ok, semibold_ok, names)。枚举不可用返回 (None, None, [])，
    上层报 E_FONT_MISSING detail=detect_failed，不猜。
    字重判据（011B 补刀）：Regular 与 SemiBold 分别判，不许拿"家族在"当
    "Regular 在"——只装 SemiBold 没装 Regular 的机器必须 fail。
    可变字体（VF）且家族在，视为两档都支持；静态字体：Regular 档＝家族裸名
    条目（Noto Serif SC 的 Regular 注册名不带字重后缀）或文件名
    NotoSerifSC-Regular；SemiBold 档＝名字确含 SemiBold。"""
    names = []
    try:
        import winreg
    except ImportError:
        return None, None, names
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            k = winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts")
        except OSError:
            continue
        try:
            i = 0
            while True:
                try:
                    v, _, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                names.append(str(v))
                i += 1
        finally:
            winreg.CloseKey(k)
    try:
        names.extend(os.listdir(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts")))
    except OSError:
        pass
    joined = " | ".join(names)
    compact = joined.replace(" ", "")
    has_family = ("Noto Serif SC" in joined) or ("NotoSerifSC" in compact)
    is_vf = ("NotoSerifSC-VF" in compact) or ("NotoSerifSCVF" in compact)
    weight_words = ("Bold", "SemiBold", "Medium", "Light", "Black", "ExtraLight", "Thin")
    has_regular = ("NotoSerifSC-Regular" in compact) or any(
        ("Noto Serif SC" in n) and not any(w in n for w in weight_words)
        for n in names)
    has_semibold = ("Noto Serif SC SemiBold" in joined) or ("NotoSerifSC-SemiBold" in compact)
    regular_ok = has_family and (has_regular or is_vf)
    semibold_ok = has_family and (has_semibold or is_vf)
    return regular_ok, semibold_ok, names


def _package_version():
    """SKILL.md frontmatter version 唯一真源（008 D028）。读不到返回 None。"""
    try:
        src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "SKILL.md"),
                      encoding="utf-8").read()
    except OSError:
        return None
    m = re.search(r"^version:\s*(\S+)\s*$", src, flags=re.M)
    return m.group(1) if m else None


def _manifest_check(pkg=None):
    """C11／069：MANIFEST 结构化对拍（读清单先剥 CR，009 对拍插曲的教训）。

    pkg 默认当前包目录，测试可显式给临时包。返回结构化 dict；清单缺失
    manifest_present=False／ok=False／total=0，问题列表全空，不再返回旧式
    (None, None, 0) 元组。坏行一律记账（带行号＋原文摘要），不静默吞。
    """
    pkg = os.path.abspath(pkg or os.path.dirname(os.path.abspath(__file__)))
    man = os.path.join(pkg, "MANIFEST.sha256")

    def blank(present):
        return {"manifest_present": present, "malformed": [], "duplicate": [],
                "missing_records": [], "extra_files": [], "hash_mismatch": [],
                "size_mismatch": [], "count_mismatch": [], "path_violations": [],
                "total": 0, "package_total": 0, "declared_total": None, "ok": False}

    if not os.path.isfile(man):
        return blank(False)

    # 包内文件全集：只排除包根两个 MANIFEST 自身，目录不计数
    disk = set()
    for dp, _dn, fns in os.walk(pkg):
        for fn in fns:
            rel = os.path.relpath(os.path.join(dp, fn), pkg).replace("\\", "/")
            if rel in ("MANIFEST.sha256", "MANIFEST.files.txt"):
                continue
            disk.add(rel)

    res = blank(True)
    res["package_total"] = len(disk)
    listed = set()
    try:
        with io.open(man, encoding="utf-8", errors="replace") as f:
            for lineno, raw in enumerate(f, 1):
                line = raw.rstrip("\r\n")
                if not line.strip() or line.lstrip().startswith("#"):
                    m = re.search(r"共\s*(\d+)\s*条", line)
                    if m and res["declared_total"] is None:
                        res["declared_total"] = int(m.group(1))
                    continue
                parts = line.split("|")
                if len(parts) != 3:
                    res["malformed"].append({
                        "line": lineno,
                        "reason": "段数 %d（须正好 3 段 Path|SHA256|Bytes）" % len(parts),
                        "raw": line[:120]})
                    continue
                path, sha, size = parts
                norm = path.replace("\\", "/")
                bad_path = None
                if not norm or norm.startswith("/"):
                    bad_path = "前导 / 或 UNC／绝对路径"
                elif re.match(r"^[A-Za-z]:", norm):
                    bad_path = "盘符绝对路径"
                elif any(seg in ("", ".", "..") for seg in norm.split("/")):
                    bad_path = "路径含空段／.／.."
                if bad_path:
                    res["path_violations"].append({"line": lineno, "path": path,
                                                   "reason": bad_path})
                    res["malformed"].append({"line": lineno,
                                             "reason": "路径越界：" + bad_path,
                                             "raw": line[:120]})
                    continue
                if not re.match(r"^[0-9a-fA-F]{64}$", sha):
                    res["malformed"].append({"line": lineno,
                                             "reason": "SHA256 非 64 位十六进制",
                                             "raw": line[:120]})
                    continue
                if not re.match(r"^\d+$", size):
                    res["malformed"].append({"line": lineno,
                                             "reason": "Bytes 非非负十进制整数",
                                             "raw": line[:120]})
                    continue
                if norm in listed:
                    res["duplicate"].append({"path": norm, "line": lineno})
                listed.add(norm)
                res["total"] += 1
                fp = os.path.join(pkg, norm.replace("/", os.sep))
                if not os.path.isfile(fp):
                    continue          # 由双向对拍统一记 missing_records
                b = io.open(fp, "rb").read()
                if hashlib.sha256(b).hexdigest() != sha.lower():
                    res["hash_mismatch"].append(norm)
                if len(b) != int(size):
                    res["size_mismatch"].append(norm)
    except OSError as e:
        res["malformed"].append({"line": 0, "reason": "清单读取失败：" + str(e),
                                 "raw": ""})

    res["missing_records"] = sorted(listed - disk)
    res["extra_files"] = sorted(disk - listed)
    dt, total, pt = res["declared_total"], res["total"], res["package_total"]
    if dt is None:
        res["count_mismatch"].append("头部未读到『共 N 条』声明")
    elif dt != total:
        res["count_mismatch"].append("声明 %d 条 ≠ 有效记录 %d 条" % (dt, total))
    if total != pt:
        res["count_mismatch"].append("有效记录 %d 条 ≠ 包内应录 %d 件" % (total, pt))
    if dt is not None and dt != pt:
        res["count_mismatch"].append("声明 %d 条 ≠ 包内应录 %d 件" % (dt, pt))

    lists = ("malformed", "duplicate", "missing_records", "extra_files",
             "hash_mismatch", "size_mismatch", "count_mismatch")
    res["ok"] = bool(res["manifest_present"] and not any(res[k] for k in lists)
                     and total == pt)
    return res


def doctor_main(json_out=False, workdir=None, edge=None, allow_dev_manifest=False):
    """环境体检（011 任务 B）：只读——不装、不联网、不改包。
    最小检查件走 data: URL 零写盘；screenshot 产物落 workdir、检查完删除。
    退出码：0 全过（可 warning）／1 有 fail。

    C11／069：MANIFEST 判定接 `_manifest_check()` 的结构化 dict；-dev 默认
    不再自动降 warning，只有显式 allow_dev_manifest＋-dev 版本＋hash／bytes
    stale 才降级；清单缺失／坏行／路径越界／文件集合或条数变化／空清单／
    冻结版一律 fail。"""
    checks, warnings, fails = [], [], []

    def add(name, ok, detail="", code=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail, "code": code})
        if not ok and code:
            fails.append(code)
        return ok

    # 1 Python
    v = sys.version_info
    add("python", v >= (3, 10), "%d.%d.%d" % (v.major, v.minor, v.micro),
        None if v >= (3, 10) else "doctor:python")

    # 2 Pillow
    pillow_ok = True
    try:
        import PIL
        add("pillow", True, PIL.__version__)
    except ImportError as e:
        pillow_ok = False
        add("pillow", False, "import 失败：" + str(e), "doctor:pillow")

    # 3 PowerShell（_ps_exe 四步解析，010A）
    try:
        ps = _ps_exe()
        add("powershell", True, ps)
    except SystemExit as e:
        add("powershell", False, str(e), "doctor:ps")

    # 4 Edge 可执行
    try:
        ep = _edge(edge)
        _why = None
        if not os.path.isfile(ep):
            _why = "Edge 路径不存在：" + ep
        else:
            # U-P2-07／119 F2：真验 PE（MZ＋PE 签名＋可选头），MZ 伪文件不许单项假绿
            _why = _pe_file_problem(ep)
        if _why:
            add("edge_exe", False, _why, "E_EDGE_NOT_FOUND")
        else:
            add("edge_exe", True, ep)
    except SystemExit as e:
        ep = None
        add("edge_exe", False, str(e), "E_EDGE_NOT_FOUND")

    # Edge 版本（文件版本信息；拿不到写 unknown，不编）
    edge_version = "unknown"
    if ep:
        try:
            q = "(Get-Item -LiteralPath '" + ep.replace("'", "''") + "').VersionInfo.ProductVersion"
            # 178 单（S09）：C3 走 _run_proc 记日志（kind=doctor-version、readable=""）；
            # 外层 except Exception→"unknown" 保留。
            p = _run_proc([_ps_exe(), "-NoProfile", "-Command", q],
                          timeout=30, kind="doctor-version")
            edge_version = p.stdout.decode("utf-8", errors="replace").strip() or "unknown"
        except (Exception, SystemExit):
            # P1-04（217 刀六）：版本探测段的 _ps_exe／_run_proc 都可能抛
            # SystemExit——捕获后统一写 unknown，不许 Traceback／SystemExit 逃逸。
            # 初始 PowerShell 检查已失败时 doctor:ps 仍在 fails，总体 rc=1。
            edge_version = "unknown"

    # 5 workdir（解析＋可写验证一体）
    wd = None
    try:
        wd = _resolve_workdir(workdir)
        add("workdir", True, wd)
    except SystemExit as e:
        add("workdir", False, str(e), "doctor:workdir")

    # 6/7 Edge 调用层＋最小渲染（data: URL 零写盘；screenshot 产物检查完删除）
    shot = os.path.join(wd, "_doctor_minifig.png") if wd else None
    doc_profile = None
    try:
        if ep and wd:
            mini = ("data:text/html,<body style=background:%23FAF8F2>"
                    "<div style=position:absolute;left:40px;top:40px;width:240px;height:40px;"
                    "background:%23191814></div>"
                    "<script>document.title=document.body.scrollHeight</script>")
            try:
                doc_profile = tempfile.mkdtemp(
                    prefix="paperflow-doctor-profile-", dir=wd)
            except (OSError, SystemExit):
                doc_profile = None      # 拿不到就退化为现状，不新增检查失败
            _host_err = None
            try:
                _pdir = ["--user-data-dir=" + doc_profile] if doc_profile else []
                rc, out, err = _run_edge(
                    _edge_common_args(virtual_time=3000) + _pdir
                    + ["--dump-dom", mini],
                    edge=ep, timeout=60)
            except (Exception, SystemExit) as e:
                # 217 P1-04 补记 A：_run_edge 内的 _ps_exe 在缺 PowerShell 时抛
                # SystemExit——按调用层失败体面记录，不逃逸；dump-dom 未通则
                # screenshot 不跑。
                rc, out, err = -1, b"", b""
                _host_err = "%s: %s" % (type(e).__name__, str(e)[:200])
            if _host_err:
                add("edge_host_pipe", False,
                    "dump-dom 调用层异常（%s）" % _host_err, "E_EDGE_HOST_PIPE")
                add("edge_render", False,
                    "dump-dom 未通，screenshot 不跑（%s）" % _host_err,
                    "E_EDGE_SCREENSHOT")
            else:
                t = re.findall(r"<title>(\d+)</title>", out.decode("utf-8", errors="replace"))
                if t:
                    add("edge_host_pipe", True, "dump-dom 探针可达（scrollHeight=" + t[-1] + "）")
                else:
                    # 139 I17：Edge 找得到、通道哑 → E_EDGE_HOST_PIPE（不再冒充 NOT_FOUND）
                    add("edge_host_pipe", False,
                        "dump-dom 没有探针值（edge_rc=%d, stdout=%dB, stderr=%dB）："
                        "Edge 进程能起，但无头通道没返回 DOM——缺的是调用通道，不是 Edge 本体。%s"
                        % (rc, len(out), len(err),
                           err.decode("utf-8", "replace")[:120]), "E_EDGE_HOST_PIPE")
                _shot_err = None
                try:
                    rc, out, err = _run_edge(
                        _edge_common_args(width=320, height=120, virtual_time=3000)
                        + _pdir + ["--screenshot=" + shot, mini],
                        edge=ep, timeout=60)
                except (Exception, SystemExit) as e:
                    # 217 P1-04 补记 A：截图调用层异常同此——host_pipe 的真结果保留，
                    # 只把 edge_render 记失败。
                    rc, out, err = -1, b"", b""
                    _shot_err = "%s: %s" % (type(e).__name__, str(e)[:200])
                if _shot_err:
                    add("edge_render", False,
                        "screenshot 调用层异常（%s）" % _shot_err,
                        "E_EDGE_SCREENSHOT")
                else:
                    r_ok = os.path.isfile(shot) and os.path.getsize(shot) > 0
                    shot_bytes = os.path.getsize(shot) if r_ok else 0
                    _bhint = ("（edge_rc=%d, stdout=%dB, stderr=%dB, edge_version=%s）："
                              "dump-dom 通了但截图没出可用 PNG——缺的是 screenshot 通道。%s"
                              % (rc, len(out), len(err), edge_version,
                                 err.decode("utf-8", "replace")[:120]))
                    dims = None
                    ink_ok = False
                    if r_ok and not pillow_ok:
                        # P2-03／A-10：缺 Pillow 只记“无法核尺寸／墨点”，不把环境缺件误记成 E_EDGE_NOT_FOUND；
                        # 码用 doctor:pillow（与 2 Pillow 检查同源，fails 在汇总处去重）
                        add("edge_render", False,
                            "PNG=True bytes=%d dims=None ink=False：缺 Pillow，无法核尺寸与墨点"
                            % shot_bytes, "doctor:pillow")
                    elif r_ok:
                        try:
                            from PIL import Image
                            im = Image.open(shot)
                            dims = list(im.size)
                            rgb = im.convert("RGB")
                            ink_ok = any(rgb.getpixel((x, y)) != INK_BG
                                         for x in range(0, 320, 8) for y in range(0, 120, 8))
                            im.close()
                        except Exception:
                            ink_ok = False
                        if dims == [320, 120] and ink_ok:
                            add("edge_render", True, "320x120 非空 PNG、尺寸对、有墨")
                        else:
                            add("edge_render", False,
                                "PNG=True bytes=%d dims=%s ink=%s%s"
                                % (shot_bytes, dims, ink_ok, _bhint), "E_EDGE_SCREENSHOT")
                    else:
                        add("edge_render", False,
                            "PNG=False bytes=0 dims=None ink=False%s" % _bhint,
                            "E_EDGE_SCREENSHOT")
        else:
            add("edge_host_pipe", False, "Edge 或 workdir 未就绪，跳过", "E_EDGE_NOT_FOUND")
            add("edge_render", False, "Edge 或 workdir 未就绪，跳过", "E_EDGE_NOT_FOUND")
    finally:
        if doc_profile:
            shutil.rmtree(doc_profile, ignore_errors=True)
        if shot and os.path.isfile(shot):
            try:
                os.remove(shot)          # 检查完删除（写入方是 Edge，非本进程）
            except OSError:
                pass

    # 8 字体（判据＝Regular＋SemiBold(600)，011A 裁定 A）
    reg, semi, names = _fonts_installed()
    if reg is None:
        add("fonts", False, "字体枚举不可用（注册表与 Fonts 目录都读不到）",
            "E_FONT_MISSING")
    elif reg and semi:
        add("fonts", True, "Noto Serif SC Regular／SemiBold（600）在")
    else:
        miss = "Regular" if not reg else "SemiBold（600）"
        add("fonts", False, "需要 Noto Serif SC（Regular／SemiBold），当前没找到：缺 " + miss,
            "E_FONT_MISSING")

    # 9 输出目录（产物落点以 workdir 为准；不碰包目录、不写当前目录——011B 补刀）
    if wd:
        # workdir 可写性已由 _resolve_workdir 的覆盖式探针验证，此处只读复用结论，
        # 不再另写 .pf_write_test（写后即删形态被安全闸确定性拦截，覆盖式等效且更只读）。
        add("output", True, "产物落点以 workdir 为准（可写已验）：" + wd)
    else:
        add("output", False, "workdir 未就绪，产物落点不可写", "doctor:output")

    # 10 包版本（frontmatter 唯一真源）
    pv = _package_version()
    if pv and re.match(r"^\d+\.\d+\.\d+(-dev\.\d+)?$", pv):
        add("version", True, pv)
    else:
        add("version", False, "SKILL frontmatter version 缺失或非法：" + str(pv),
            "doctor:version")

    # 11 MANIFEST（C11／069）：接 `_manifest_check()` 的结构化 dict。
    # -dev 默认不降 warning；只有显式 allow_dev_manifest＋-dev 版本＋hash／bytes
    # stale 才降级；冻结版、清单缺失、坏行、重复、路径越界、文件集合／条数变化
    # 与空清单一律 fail（070 收口补刀：逃生门只放内容改动，不放结构损坏）。
    mf = _manifest_check()
    if not isinstance(mf, dict):
        # 兼容旧契约／旧桩的元组返回，不再解包：统一归一成结构化结果，
        # 保证 B1 122 的 (0,0,48)／(3,0,48) 桩仍能按原语义跑。
        try:
            _mm, _mi, _tt = mf
        except (TypeError, ValueError):
            _mm, _mi, _tt = None, None, 0
        if _mm is None:
            mf = {"manifest_present": False, "malformed": [], "duplicate": [],
                  "missing_records": [], "extra_files": [], "hash_mismatch": [],
                  "size_mismatch": [], "count_mismatch": [], "path_violations": [],
                  "total": 0, "package_total": 0, "declared_total": None, "ok": False}
        else:
            mf = {"manifest_present": True, "malformed": [], "duplicate": [],
                  "missing_records": [], "extra_files": [],
                  "hash_mismatch": ["旧契约 %d 项" % _mm] * (_mm or 0),
                  "size_mismatch": [], "count_mismatch": [], "path_violations": [],
                  "total": _tt, "package_total": _tt, "declared_total": _tt,
                  "ok": not (_mm or _mi)}
    mf_present = mf.get("manifest_present") is True
    mf_ok = mf.get("ok") is True

    def mf_detail():
        if not mf_present:
            return "MANIFEST.sha256 缺失"
        bits = []
        for _k, _label in (("malformed", "坏行"), ("duplicate", "重复"),
                           ("missing_records", "缺记录"), ("extra_files", "多文件"),
                           ("hash_mismatch", "hash"), ("size_mismatch", "bytes"),
                           ("count_mismatch", "条数")):
            _n = len(mf.get(_k) or [])
            if _n:
                bits.append("%s %d" % (_label, _n))
        return "MANIFEST 不符（%s；共 %d 条、包内 %d 件）" % (
            "／".join(bits) or "完整性异常", mf.get("total", 0),
            mf.get("package_total", 0))

    # 070 收口补刀：逃生门只放 hash／bytes 内容漂移；文件集合、条数与空清单
    # 属结构损坏，即使显式开关＋-dev 也不降级。
    mf_structural = (not mf_present) or not mf.get("total") or bool(
        mf.get("malformed") or mf.get("duplicate") or mf.get("path_violations")
        or mf.get("missing_records") or mf.get("extra_files")
        or mf.get("count_mismatch"))
    if mf_ok:
        add("manifest", True, "%d 条全符" % mf.get("total", 0))
    elif allow_dev_manifest and pv and "-dev." in pv and not mf_structural:
        # 唯一逃生门：显式开关＋-dev 版本＋hash／bytes stale（非结构损坏）
        warnings.append("E_PAIR_MISMATCH detail=manifest：" + mf_detail()
                        + "——显式 --allow-dev-manifest 放行（warning）")
        add("manifest", True, mf_detail() + "（stale，warning）")
    else:
        add("manifest", False,
            "MANIFEST.sha256 缺失" if not mf_present else mf_detail(),
            "E_PAIR_MISMATCH detail=manifest")

    ok_all = not fails
    nxt = []
    if ok_all:
        nxt = ["环境就绪，可以开工。",
               "主线／整机型：先填母版，再走 probe→render→gate 三棒。",
               "泳道型：probe→link --apply→render→gate 四步；改版面后必须重跑 "
               "link --apply，签名过期 gate 会拦。"]
    else:
        # P2-02：next 按 fail code 分流——只有环境缺项才谈装；MANIFEST 失配是包内清单问题，
        # 提示重生成／核对，不许把人导向装依赖。
        man = [mf_detail()] if any(
            c == "E_PAIR_MISMATCH detail=manifest" for c in fails) else []
        # 139 I17：通道类两码单独给可转述话术，不混进「要不要装」清单
        chan = [c for c in fails if c in ("E_EDGE_HOST_PIPE", "E_EDGE_SCREENSHOT")]
        env = list(dict.fromkeys(c for c in fails
                                 if c != "E_PAIR_MISMATCH detail=manifest"
                                 and c not in chan))
        if env:
            nxt.append("这个 SKILL 需要 Python 3.10+／Pillow／Edge／Noto Serif SC"
                       "（Regular＋SemiBold 600），当前缺 " + "、".join(env)
                       + "；要不要装由你定（先说清缺什么、装多大、装哪里），我可以装吗？"
                       "装完我重跑 doctor --json。")
        if "E_EDGE_HOST_PIPE" in chan:
            nxt.append("Edge 本体在，但无头 dump-dom 通道不通（E_EDGE_HOST_PIPE）："
                       "probe／gate 靠它量可见文字与自然高，通道哑就量不到、出不了图。"
                       "先确认系统里的 Edge 能正常启动、无企业策略／安全软件拦截；"
                       "仍不行就换一台机器或换 --edge <其它 Chromium/headless-shell> 再试。"
                       "这件事不是 AI 的判断错，是环境通道问题——请转告用户按上面处理。")
        if "E_EDGE_SCREENSHOT" in chan:
            nxt.append("Edge 的 dump-dom 通了但截图出不来可用 PNG（E_EDGE_SCREENSHOT）："
                       "render 靠它出图，截图哑就渲不出成品。可先手跑 "
                       "`msedge --headless=new --screenshot=test.png data:text/html,hi` 复现；"
                       "再试 `--edge <其它 Chromium/headless-shell>`。"
                       "不改的话 render／build 都会失败——请转告用户按上面处理，不要归咎于 AI。")
        if man:
            nxt.append("包内清单与实物不符（%s）：这不是环境缺件，不用补任何依赖；"
                       "开发态改过代码后属预期，封版前重生成／核对 MANIFEST.sha256，再跑 doctor --json。"
                       % "；".join(man))

    result = {"ok": ok_all, "checks": checks, "warnings": warnings, "workdir": wd,
              "edge": {"path": ep, "version": edge_version},
              "fonts": {"regular": reg, "semibold": semi},
              "package_version": pv, "fails": list(dict.fromkeys(fails)), "next": nxt,
              "manifest": mf,
              # 0.9 C3：build 一条龙预填（6 条全表；不进 checks、不改 ok／11 项口径）
              "build_templates": _build_templates_table()}

    if json_out:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        # 0.8.1 A4：console 顶栏先指路包根——工作区根误跑时第一行就能纠偏（JSON 输出不加行）。
        print("doctor 在包根执行（含 paperflow.py 的目录）。")
        # C11／069 P2：未过项按 fails 去重计数，不再从 checks 数（旧写法会出「0 项未过（）」）。
        bad = list(dict.fromkeys(fails))
        if ok_all:
            print("doctor：%d 项全过（warning %d）。环境就绪，可以开工。"
                  % (len(checks), len(warnings)))
            for w in warnings:
                print("  ⚠ " + w)
            for line in nxt:
                print("下一步：" + line)
            # 0.9 C3：文本只列常用 3 条（JSON 的 build_templates 全 6 条）
            print("下一步：build 一条龙模板（--json 的 build_templates 全 6 条）："
                  "主线 `py -B paperflow.py build <fig.html> <fig.png>"
                  " --canvas 2400x1700 --template mainline-cn`；"
                  "短稿 4 站 `--canvas 2400x1200 --template mainline-compact-cn`；"
                  "短稿 5 站 `--canvas 2400x1200 --template mainline-compact5-cn`。")
        else:
            print("doctor：%d 项未过（%s）。" % (len(bad), "、".join(bad)))
            for line in nxt:
                print("下一步：" + line)
            for w in warnings:
                print("  ⚠ " + w)
    return 0 if ok_all else 1


def _cold_start_file(pkg, rel):
    """#25：读包内单件，返回 {path,bytes,sha256}；读不到 bytes=0／sha256=None，不抛。"""
    try:
        b = io.open(os.path.join(pkg, rel.replace("/", os.sep)), "rb").read()
    except OSError:
        return {"path": rel, "bytes": 0, "sha256": None}
    return {"path": rel, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}


def _cold_start_templates(pkg):
    """#25：扫 templates/*.html，返回 templates 段：count/ok/missing/readme/items。"""
    # 0.9 C3：kinds 收归模块级 _TEMPLATE_KINDS（单一真源，键集与口径不变）
    kinds = _TEMPLATE_KINDS
    tdir = os.path.join(pkg, "templates")
    try:
        names = sorted(f for f in os.listdir(tdir) if f.endswith(".html"))
    except OSError:
        names = []
    items = []
    for fn in names:
        name = fn[:-5]
        lang = ("cn" if name.endswith("-cn")
                else ("en" if name.endswith("-en") else None))
        info = _cold_start_file(pkg, "templates/" + fn)
        items.append({"name": name, "kind": kinds.get(name, "unknown"),
                      "lang": lang, "path": info["path"],
                      "bytes": info["bytes"], "sha256": info["sha256"]})
    have = set(i["name"] for i in items)
    missing = [n for n in kinds if n not in have]
    rd = _cold_start_file(pkg, "templates/README.md")
    readme = rd if rd["sha256"] is not None else None
    return {"count": len(items), "ok": not missing, "missing": missing,
            "readme": readme, "items": items}


def cold_start_report(edge=None):
    """#25：只读静态汇总；不打印、不写盘、不启动 Edge、不调 doctor_main。"""
    pkg = os.path.dirname(os.path.abspath(__file__))
    files = total_bytes = pyc = mimosa = 0
    for dp, dns, fns in os.walk(pkg):
        mimosa += sum(1 for d in dns if d == ".mimosa")
        for fn in fns:
            files += 1
            if fn.endswith(".pyc"):
                pyc += 1
            try:
                total_bytes += os.path.getsize(os.path.join(dp, fn))
            except OSError:
                pass
    version = _package_version()
    man = _manifest_check(pkg)
    man_sha = _cold_start_file(pkg, "MANIFEST.sha256")
    issues = {k: len(man.get(k) or []) for k in (
        "malformed", "duplicate", "missing_records", "extra_files",
        "hash_mismatch", "size_mismatch", "count_mismatch")}
    key_files = [_cold_start_file(pkg, rel) for rel in (
        "paperflow.py", "SKILL.md", "README.md", "components.md",
        "references/gate-codes.md", "references/pitfalls.md",
        "MANIFEST.sha256", "MANIFEST.files.txt")]
    py_ok = sys.version_info >= (3, 10)
    py_info = {"ok": py_ok, "executable": sys.executable,
               "version": "%d.%d.%d" % sys.version_info[:3],
               "implementation": platform.python_implementation()}
    try:
        import PIL
        pillow = {"ok": True, "version": getattr(PIL, "__version__", None),
                  "error": None}
    except Exception as e:
        pillow = {"ok": False, "version": None, "error": str(e)}
    try:
        ps = {"ok": True, "path": _ps_exe(), "error": None}
    except (Exception, SystemExit) as e:
        ps = {"ok": False, "path": None,
              "error": str(e) or e.__class__.__name__}
    ep, problem, eversion = None, None, "unknown"
    try:
        ep = _edge(edge)
        problem = _pe_file_problem(ep)
        if problem is None:
            eversion = _edge_version(ep)
    except (Exception, SystemExit) as e:
        ep = None
        problem = str(e) or e.__class__.__name__
    edge_info = {"ok": bool(ep) and problem is None, "path": ep,
                 "version": eversion if (ep is not None and problem is None)
                 else "unknown", "problem": problem}
    try:
        regular, semibold, _names = _fonts_installed()
    except Exception:
        regular, semibold = None, None
    detect_failed = regular is None and semibold is None
    fonts = {"ok": bool(regular) and bool(semibold),
             "regular": bool(regular), "semibold": bool(semibold),
             "detect_failed": detect_failed}
    templates = _cold_start_templates(pkg)
    fails = []
    if not py_ok:
        fails.append("python")
    if not pillow["ok"]:
        fails.append("pillow")
    if not ps["ok"]:
        fails.append("powershell")
    if not edge_info["ok"]:
        fails.append("edge")
    if not fonts["ok"]:
        fails.append("fonts")
    if man.get("ok") is not True:
        fails.append("manifest")
    if not (isinstance(version, str)
            and re.match(r"^\d+\.\d+\.\d+(-dev\.\d+)?$", version)):
        fails.append("version")
    if not templates["ok"]:
        fails.append("templates")
    ok = not fails
    nxt = (["先读 SKILL.md 的 5 节（合计 7,520 字符）：边界 → 命门 → 命令可用状态表 → "
            "冷启动 P0 八条 → 九步管线；读完再跑下面那条 doctor，其余章节撞到再回查。",
            "⚠ 本命令不含 Edge 无头通道／截图／workdir ——「静态件齐」不等于能出图；"
            "开工许可请跑 py -B paperflow.py doctor --json，看 11 项全 True。",
            "静态件齐。"]
           if ok else
           ["按 fails 修；完整诊断跑 py -B paperflow.py doctor --json。"])
    return {
        "schema": "yb-paperflow-cold-start/1",
        "ok": ok,
        "fails": fails,
        "next": nxt,
        "package": {
            "root": os.path.abspath(pkg), "version": version,
            "files": files, "bytes": total_bytes, "pyc": pyc,
            "mimosa": mimosa,
            "manifest": {
                "present": bool(man.get("manifest_present")),
                "ok": bool(man.get("ok")),
                "total": man.get("total", 0),
                "package_total": man.get("package_total", 0),
                "declared_total": man.get("declared_total"),
                "sha256": man_sha["sha256"], "bytes": man_sha["bytes"],
                "issues": issues},
            "key_files": key_files},
        "environment": {
            "platform": {"system": platform.system(),
                         "release": platform.release(),
                         "machine": platform.machine()},
            "python": py_info, "pillow": pillow, "powershell": ps,
            "edge": edge_info, "fonts": fonts},
        "templates": templates,
    }


def cold_start_main(edge=None):
    """#25：打印冷启动 JSON；ok→0，否→1；意外异常→最小失败 JSON＋1。"""
    try:
        obj = cold_start_report(edge=edge)
    except Exception as e:
        obj = {"schema": "yb-paperflow-cold-start/1", "ok": False,
               "fails": ["internal"], "error": str(e),
               "next": ["内部异常；完整诊断跑 py -B paperflow.py doctor --json。"]}
    print(json.dumps(obj, ensure_ascii=True, indent=2))
    return 0 if obj.get("ok") else 1


def build_main(html, png, canvas=None, template=None, lang="cn", slack_max=100,
               draft=None, draft_lock=None, terms=None, report=None,
               workdir=None, edge=None, redact=False, no_ascii=False,
               material_plan=None):
    """0.4.2：一条龙 build = probe → render → gate。
    probe 先挡余量（不合格不渲图）；render 内部核画布并写 <png>.pair.json；
    gate 带刚写的 pair 与 draft／draft-lock／terms。退出码＝失败那一步的码。
    --report 仍只写 gate 报告（与 gate --report 同形）；伴生 <report>.build.json 记 stages。"""
    # P0-A：--report／伴生 .build.json／派生 pair／PNG 与输入互异；命中先拒，全程不写
    pair_path = os.path.abspath(png) + ".pair.json"
    _outputs = [("png", os.path.abspath(png)), ("pair", pair_path)]
    _inputs = [("html", os.path.abspath(html))]
    for _flag, _p in (("draft", draft), ("draft-lock", draft_lock),
                      ("terms", terms), ("material-plan", material_plan)):
        if _p:
            _inputs.append((_flag, os.path.abspath(_p)))
    if report:
        _outputs.append(("report", os.path.abspath(report)))
        _outputs.append(("build-report",
                         os.path.splitext(os.path.abspath(report))[0] + ".build.json"))
    hit = _output_alias_hit(_outputs, _inputs, redact=redact, workdir=workdir)
    if hit:
        return _alias_refuse(hit)
    wd = None
    stages = []

    def _wd_path():
        """D3：workdir 解析推迟到真正要用时（建目录带副作用）；失败对象退回只算不建的目标路径。"""
        return wd if wd is not None else _workdir_path(workdir)

    def build_report(ok):
        if not report:
            return 0
        bpath = os.path.splitext(os.path.abspath(report))[0] + ".build.json"
        obj = {"schema": "yb-paperflow-build/1", "ok": ok, "stages": stages,
               "pair": pair_path, "html": html, "png": png,
               "package_version": _package_version(), "workdir": _wd_path(),
               "warnings": [w for s in stages for w in (s.get("warnings") or [])]}
        if redact:
            obj = _redact_report(obj, _wd_path())
        return _write_report(bpath, obj, redact=redact, workdir=workdir)

    def early(stage, rc, msg):
        # A1：早退也要在 stages 里留下这一步——失败占位与 .build.json 同构可查
        if not stages or stages[-1].get("name") != stage:
            stages.append({"name": stage, "ok": False, "rc": rc,
                           "natural_height": None, "slack": None, "png_bytes": None,
                           "fails": [msg]})
        if build_report(False) == 2:
            return 2
        if report:
            fail_obj = {"schema": "yb-paperflow-gate/2", "ok": False,
                        "error": "E_BUILD_EARLY_EXIT stage=%s：%s" % (stage, msg),
                        "fails": ["E_BUILD_EARLY_EXIT stage=%s：%s" % (stage, msg)],
                        "package_version": _package_version(), "checked_lang": lang,
                        "build_stage": stage}
            if redact:
                fail_obj = _redact_report(fail_obj, _wd_path())
            if _write_report(report, fail_obj, redact=redact, workdir=workdir) == 2:
                return 2
        obj = {"ok": False, "stage": stage,
               "error": "E_BUILD_EARLY_EXIT stage=%s：%s" % (stage, msg)}
        if redact:
            obj = _redact_report(obj, _wd_path())
        print(json.dumps(obj, ensure_ascii=not no_ascii, indent=2),
              file=sys.stderr if rc == 2 else sys.stdout)
        return rc

    if not canvas:
        return early("precheck", 2, "build 的 --canvas 必填（WxH）")
    try:
        w, h = _parse_canvas(canvas)
    except Exception:
        return early("precheck", 2, "build 的 --canvas 必须是 WxH")
    if not template:
        return early("precheck", 2,
                     "build 固定写 <png>.pair.json，须给 --template（render --pair 同约束）")
    # A1：--lang 校验落在 build_main 内走 early——早退也盖旧绿报告、写 .build.json
    if lang not in ("cn", "en"):
        return early("precheck", 2,
                     "E_LANG_INVALID：--lang 只允许 cn／en（实为 %r）" % (lang,))
    if draft_lock and not draft:
        return early("precheck", 2, "build 的 --draft-lock 必须和 --draft 一起用")
    if terms and not draft:
        return early("precheck", 2, "build 的 --terms 必须和 --draft 一起用")
    if material_plan and not draft:
        return early("precheck", 2, "build 的 --material-plan 必须和 --draft 一起用")
    if draft:
        dt, derr = _draft_prelude(draft)
        if derr:
            return early("precheck", 2, derr)
        if material_plan:
            _mf, merr = _material_gate_check(material_plan, draft, dt)
            if merr:
                return early("precheck", 2, merr)
        else:
            _blines, _bcontent, _baction, _bnl = _material_lines(dt)
            if _baction:
                return early("precheck", 2,
                             "E_DRAFT_MATERIAL_MIXED：--draft 含 %d 行制作指令（行 %s）；"
                             "先跑 material-plan 出计划、人工审后 --approve --excerpt，"
                             "再把摘录交给 build"
                             % (len(_baction), ",".join(str(n) for n in _baction[:10])))

    # D3：workdir 解析挪到这里（early 已就绪）——指到已存在文件等坏落点也先落两份失败报告
    try:
        wd = _resolve_workdir(workdir)
    except SystemExit as e:
        return early("precheck", 1, str(e))

    # 1) probe：先挡余量，合格才渲图
    try:
        natural, _pp, samples = natural_height(html, edge=edge, width=w, workdir=workdir)
        slack = h - natural
        pok = 0 <= slack <= slack_max
        stages.append({"name": "probe", "ok": pok, "rc": 0 if pok else 1,
                       "natural_height": natural, "slack": slack,
                       "png_bytes": None, "samples": samples,
                       "fails": [] if pok else ["画布余量 %dpx 不在 0～%d（自然高 %d、画布 %d）：先收/放间距再渲"
                                                % (slack, slack_max, natural, h)]})
    except (SystemExit, Exception) as e:
        # P1-05（217 刀七）：缺 HTML 的 OSError、坏 UTF-8 的 UnicodeDecodeError
        # 也走结构化早失败（rc=2、stage=probe），不再穿透成 Traceback；
        # KeyboardInterrupt 等非 Exception BaseException 不在此列。
        stages.append({"name": "probe", "ok": False, "rc": 2, "natural_height": None,
                       "slack": None, "png_bytes": None, "samples": [], "fails": [str(e)]})
    if not stages[-1]["ok"]:
        return early("probe", stages[-1]["rc"], "; ".join(stages[-1]["fails"]))

    # 2) render：内部核 body 声明＝画布、渲图、验尺寸、写 pair
    bout, berr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(bout), contextlib.redirect_stderr(berr):
        rrc = render_main(html, png, canvas=canvas, edge=edge, template=template,
                          pair=pair_path, report=None, workdir=workdir, redact=redact)
    rout = bout.getvalue()
    rerr = berr.getvalue()
    robj = None
    try:
        robj = json.loads(rout)
    except Exception:
        robj = None
    rok = (rrc == 0) and os.path.isfile(os.path.abspath(png))
    rmsg = ""
    if not rok:
        rmsg = ((robj or {}).get("error") or (robj or {}).get("reason")
                or rerr.strip() or rout.strip()[:200] or "render 失败")
    stages.append({"name": "render", "ok": rok, "rc": rrc,
                   "natural_height": (robj or {}).get("natural_height"),
                   "slack": None, "png_bytes": (robj or {}).get("bytes"),
                   "warnings": (robj or {}).get("warnings") or [],
                   "fails": [] if rok else [rmsg]})
    if not rok:
        return early("render", rrc, rmsg)

    # 3) gate：带刚写的 pair；报告与 gate --report 同形
    gout, gerr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(gout), contextlib.redirect_stderr(gerr):
        grc = gate(png, html, lang, canvas, None, slack_max, report,
                   workdir=workdir, pair=pair_path, edge=edge, draft=draft,
                   draft_lock=draft_lock, terms=terms, redact=redact,
                   no_ascii=True, material_plan=material_plan)
    gtext = gout.getvalue()
    gerrs = gerr.getvalue()
    gobj = None
    try:
        gobj = json.loads(gtext)
    except Exception:
        gobj = None
    if gobj is None:
        msg = gerrs.strip() or gtext.strip()[:300] or "gate 失败"
        stages.append({"name": "gate", "ok": False, "rc": grc or 2,
                       "natural_height": None, "slack": None, "png_bytes": None,
                       "fails": [msg]})
        return early("gate", grc or 2, msg)
    gok = (grc == 0) and gobj.get("ok") is True
    stages.append({"name": "gate", "ok": gok, "rc": grc,
                   "natural_height": gobj.get("natural_height"),
                   "slack": None, "png_bytes": gobj.get("png_bytes"),
                   "fails": gobj.get("fails") or []})
    if build_report(gok) == 2:
        return 2
    print(json.dumps(gobj, ensure_ascii=not no_ascii, indent=2))
    return grc


DELIVERY_SCHEMA = "yb-paperflow-delivery/1"
_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\Z")


DELIVERY_REQUIRED_ROLES = ("html", "png", "pair", "gate-report")
DELIVERY_OPTIONAL_ROLES = ("draft", "terms", "draft-lock", "confirmation",
                           "material-plan")
# P0-03：交付位固定控制件名＋固定角色名。用户输入件的文件名撞上任何一个，
# 落位时就会互相覆盖——大小写／尾随点别名折叠后比较，复制／rename 之前拒。
DELIVERY_RESERVED = ("sha256sums.txt", "delivery.json", "delivery-report.md",
                     "gate-report.json", "pair.json")
DELIVERY_CONTROL_FILES = ("SHA256SUMS.txt", "delivery.json", "delivery-report.md")


def _win_name_key(name):
    """Windows 文件名别名归一（P0-03）：尾随点／空格会被 Win32 路径规范化吃掉，大小写不敏感。"""
    return str(name).rstrip(" .").casefold()


def _reserved_key(name):
    """保留名比对的键：在 _win_name_key 之上把连字符与点视同——054 必过负件写的是
    DELIVERY.REPORT.MD（点），控制件实名是 delivery-report.md（连字符），两种都算命中。"""
    return _win_name_key(name).replace("-", ".")


DELIVERY_RESERVED_KEYS = tuple(_reserved_key(x) for x in DELIVERY_RESERVED)


def _natural_source_check(rep):
    """P1-01：/2 报告的自然高必须是 probe 现量且采样稳——natural_source=="probe"、
    probe.samples 非空数值、variance<=2，且 natural_height 就是 samples 的最大值
    （不然改一个数就能把溢出图洗成绿）。返回错误串或 None。"""
    src = rep.get("natural_source")
    if src != "probe":
        hint = "（--natural 手工值，即 E_DELIVER_MANUAL_NATURAL）" if src == "manual" else ""
        return "gate 报告 natural_source=%r%s；/2 契约只收 probe 现量" % (src, hint)
    pr = rep.get("probe")
    samples = pr.get("samples") if isinstance(pr, dict) else None
    if (not isinstance(samples, list) or not samples
            or any(isinstance(s, bool) or not isinstance(s, (int, float)) for s in samples)):
        return "gate 报告 probe.samples 缺失／为空／非数值（%r）；自然高须由 probe 采样现量" % (samples,)
    var = pr.get("variance")
    if isinstance(var, bool) or not isinstance(var, (int, float)):
        return "gate 报告 probe.variance=%r 不是数值" % (var,)
    rng = max(samples) - min(samples)
    if rng > 2 or var > 2 or var != rng:
        return ("gate 报告 probe 采样不稳（samples=%s variance=%r）；须 variance<=2 且等于 samples 极差"
                % (samples, var))
    if rep.get("natural_height") != max(samples):
        return ("gate 报告 natural_height=%r 与 probe.samples 最大值 %s 不符"
                % (rep.get("natural_height"), max(samples)))
    return None


def _sha_file(p):
    raw = io.open(p, "rb").read()
    return hashlib.sha256(raw).hexdigest(), len(raw)


def _find_pair(png):
    cand = png + ".pair.json"
    if os.path.isfile(cand):
        return cand
    alt = os.path.join(os.path.dirname(os.path.abspath(png)), "pair.json")
    if os.path.isfile(alt):
        return alt
    return None


def _check_pair_for_delivery(pair_path, html, png, raw_html=None, raw_png=None,
                             raw_pair=None):
    """C24：交付前和 gate 用同一套 _validate_pair，再保留交付位扁平要求。
    返回 (canvas 字典, 错误串或 None)。"""
    try:
        from PIL import Image
        src = io.BytesIO(raw_png) if raw_png is not None else png
        with Image.open(src) as im:
            dims = im.size
    except Exception as e:
        return None, "PNG 尺寸读不出：" + str(e)
    obj, fails, _checks = _validate_pair(pair_path, html, png, canvas=None,
                                         raw_html=raw_html, raw_png=raw_png,
                                         raw_pair=raw_pair, png_dims=dims)
    if fails:
        return None, "; ".join(fails)
    for sec in ("html", "png"):
        rp = (obj.get(sec) or {}).get("path", "")
        if os.path.basename(rp) != rp:
            return None, "%s.path 带子目录（交付位扁平无法保持）：%s" % (sec, rp)
    tpl = obj.get("template")
    c = obj.get("canvas") or {}
    return {"canvas": {"width": c.get("width"), "height": c.get("height")},
            "template": tpl}, None


def _safe_rel_name(path):
    """C12：files[] 与 SHA256SUMS.txt 共用口径——只收裸文件名（不绝对、不带目录、
    不含『.』『..』分量）。『.』『..』本身不是文件名：files[] 下游会因折叠空键再拒、
    SUMS 也会因指到目录读不出，但 helper 自己先挡，注释与行为一致。"""
    if not isinstance(path, str) or not path.strip():
        return False
    if path.rstrip(" .") in ("", ".", ".."):
        return False
    if (os.path.isabs(path) or path.startswith("\\\\") or ":" in path
            or os.path.dirname(path.replace("\\", "/")) not in ("", ".")):
        return False
    return True


def _shq(p):
    """POSIX（bash）路径引号：shlex.quote；Windows 路径先转 /——bash 会吃掉裸反斜杠。"""
    s = str(p)
    if os.sep != "/":
        s = s.replace(os.sep, "/")
    return shlex.quote(s)


def _psq(p):
    """PowerShell 5.1 单引号字面量：内部 ' 写成 ''；$、`、" 在单引号里都是字面量。
    不能用 bash 的 shlex.quote 冒充——'a'"'"'b$c' 在 PS 里会错靶成 ab。
    安全前提：只用于 PowerShell 单引号字面量，禁止改成双引号包裹——
    &／"／`／$ 在单引号内均为字面量，改双引号即开注入面（gate next 命令靠它）。"""
    return "'" + str(p).replace("'", "''") + "'"


# 0.8.1 B3：模板默认正文字号映射（只认五个官方模板；未登记＝人工判，不解析任意 CSS、不改模板）。
_THUMB_BODY_PX = {
    "mainline-cn": 23,
    "overview-cn": 23,
    "swimlane-cn": 23,
    "swimlane4-cn": 23,
    "mainline-compact-cn": 32,
    # 0.9 C1：五站 compact 同 32px 缩略可读档
    "mainline-compact5-cn": 32,
}


class _SrcVisibleParser(HTMLParser):
    """0.9.1 刀1 F3：判定 HTML 是否存在可见 .src 容器（只读，不改写）。

    class token 含 src；该元素自身无 `display:none` 内联样式、class 不含 hidden。
    嵌套／父子隐藏不追（按工单口径只看元素自身）。"""

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.found = False

    def handle_starttag(self, tag, attrs):
        if self.found:
            return
        a = dict((k.lower(), v) for k, v in attrs)
        cls = (a.get("class") or "").split()
        if "src" not in cls or "hidden" in cls:
            return
        style = (a.get("style") or "").replace(" ", "").replace("\t", "").lower()
        if "display:none" in style:
            return
        self.found = True


def _has_visible_src(html_text):
    """0.9.1 刀1 F3：是否存在可见 .src（解析异常 fail-open 为 False）。"""
    try:
        p = _SrcVisibleParser()
        p.feed(html_text or "")
        p.close()
        return p.found
    except Exception:
        return False


def _thumb_readability(template):
    """0.8.1 B3：按模板默认正文 px 预勾缩略可读性。

    返回 (body_px, thumb_px, readable)；未登记模板返回 (None, None, None)。
    thumb_px = round(body_px * 0.417, 1)；>=10.0 判可读。只影响 delivery-report.md
    文案预勾（人工可改），不改 delivery.json schema、不改交付判据、不改 gate。"""
    body = _THUMB_BODY_PX.get(template or "")
    if body is None:
        return None, None, None
    thumb = round(body * 0.417, 1)
    return body, thumb, thumb >= 10.0


def _thumb_checklines(template, has_visible_src=False):
    """0.8.1 B3：delivery-report.md「人眼提示」段的缩略预勾行（人工可改）。
    0.9.1 刀1 F3：存在可见 .src 时强制预勾“不可读（靠原图兜底）”。"""
    if has_visible_src:
        return [
            "缩略可读性（含可见 .src 对拍块；人工可改）：",
            "- [ ] 缩略可读",
            "- [x] 缩略不可读（靠原图兜底）",
            "含可见 .src 对拍块，缩略形态线判糊；请以原图核对。",
        ]
    body, _thumb, readable = _thumb_readability(template)
    if body is None:
        return [
            "缩略可读性（模板未登记，人工判）：",
            "- [ ] 缩略可读",
            "- [ ] 缩略不可读（靠原图兜底）",
        ]
    return [
        "缩略可读性（按模板默认正文 %dpx、41.7%% 缩略预勾；人工可改）：" % body,
        "- [x] 缩略可读" if readable else "- [ ] 缩略可读",
        "- [x] 缩略不可读（靠原图兜底）" if not readable else "- [ ] 缩略不可读（靠原图兜底）",
        "按 41.7% 缩略：23px→9.6（<10 判糊）；32px→13.3（≥10 在线内）。",
    ]


def _delivery_md(dobj, rep, base_dir=None, html_text=None):
    g = dobj["gate"]
    c = dobj.get("canvas") or {}
    canvas_s = ("%dx%d" % (c.get("width"), c.get("height"))) \
        if c.get("width") and c.get("height") else "<WxH>"
    tpl_s = dobj.get("template") or "<name>"
    lang_s = dobj.get("lang") or "cn"
    by_role = {}
    for f in dobj.get("files") or []:
        if isinstance(f, dict) and isinstance(f.get("role"), str) \
                and isinstance(f.get("path"), str):
            by_role[f["role"]] = f["path"]
    html_n = by_role.get("html") or "fig.html"
    png_n = by_role.get("png") or "fig.png"
    pair_n = by_role.get("pair") or "pair.json"
    gate_n = by_role.get("gate-report") or "gate-report.json"
    base = os.path.abspath(base_dir or os.curdir)
    pf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "paperflow.py")
    new_parent = "<新交付父目录>"
    new_deliv = os.path.join(new_parent, "%s_rev%s" % (dobj.get("name"), dobj.get("rev")))

    def ap(name):
        return os.path.abspath(os.path.join(base, name))

    def build(q, py):
        r = ("%s %s render %s %s --canvas=%s --template=%s --pair=%s"
             % (py, q(pf), q(ap(html_n)), q(ap(png_n)),
                q(canvas_s), q(tpl_s), q(ap(pair_n))))
        gc = ("%s %s gate %s %s --lang=%s --canvas=%s --slack-max=%s --pair=%s --report=%s --redact"
              % (py, q(pf), q(ap(png_n)), q(ap(html_n)),
                 q(lang_s), q(canvas_s), q(str(g.get("slack_max", 100))),
                 q(ap(pair_n)), q(ap(gate_n))))
        for role, flag in (("draft", "--draft"), ("draft-lock", "--draft-lock"),
                           ("terms", "--terms"), ("material-plan", "--material-plan")):
            if role in by_role:
                gc += " %s=%s" % (flag, q(ap(by_role[role])))
        dc = ("%s %s deliver %s %s %s --to %s --name %s --rev %s"
              % (py, q(pf), q(ap(html_n)), q(ap(png_n)), q(ap(gate_n)),
                 q(new_parent), q(str(dobj.get("name") or "fig")),
                 q(str(dobj.get("rev")))))
        for role, flag in (("draft", "--draft"), ("draft-lock", "--draft-lock"),
                           ("terms", "--terms"), ("confirmation", "--confirm"),
                           ("material-plan", "--material-plan")):
            if role in by_role:
                dc += " %s=%s" % (flag, q(ap(by_role[role])))
        dc += " --redact"
        rc = ("%s %s report %s --verify"
              % (py, q(pf), q(os.path.join(new_deliv, "delivery.json"))))
        return r, gc, dc, rc

    posix = build(_shq, "python -B")
    pshell = build(_psq, "py -B")
    gitbash = build(_shq, "py -B")
    lines = ["# 交付单 · %s_rev%d" % (dobj["name"], dobj["rev"]), ""]
    if (dobj.get("recheck") or {}).get("skipped") is True:
        # 219 §5：--no-recheck 必须显式留痕——交付单顶部一行显著警示，不许静默。
        lines = ["> **注意：本次交付使用 --no-recheck（recheck.skipped=true），"
                 "判词只做闸 B 自洽校验，未与真件重跑对拍。**", ""] + lines
    lines += ["- 日期：%s ｜ package_version：%s" % (str(dobj.get("created_at", ""))[:10],
                                                  dobj.get("package_version")),
             "- 闸报告：gate-report.json（本单只摘摘要，原文以该文件为准）", "",
             "## 件表（角色｜文件｜字节｜SHA256 前 16）", "",
             "| 角色 | 文件 | 字节 | SHA256 前 16 |", "|---|---|---:|---|"]
    for f in dobj.get("files") or []:
        lines.append("| %s | %s | %d | %s |" % (f.get("role"), f.get("path"),
                                                f.get("bytes", 0), f.get("sha256_16")))
    lines += ["", "## 闸摘要", "",
              "- ok=%s ｜ fails=%s ｜ natural %s ｜ slack %s ｜ draft checked=%s ｜ terms checked=%s"
              % (str(g.get("ok")).lower(), json.dumps(g.get("fails") or [], ensure_ascii=False),
                 g.get("natural_height"), g.get("slack"),
                 str(g.get("draft_checked")).lower(), str(g.get("terms_checked")).lower()), ""]
    _mat = rep.get("material")
    _msr = _mat.get("segments_report") if isinstance(_mat, dict) else None
    if isinstance(_msr, dict):
        lines.append("- material.segments：low=%s skipped=%s separators_kept=%s"
                     % (_msr.get("low"), _msr.get("skipped"),
                        _msr.get("separators_kept")))
        lines.append("")
    if dobj.get("not_delivered"):
        lines.append("- 未交：%s" % "／".join(dobj["not_delivered"]))
        lines.append("")
    lines += ["## 这道闸看不见什么", ""]
    nc = rep.get("not_checked") or []
    lines.append("、".join(nc) if nc else "（gate-report 未提供 not_checked）")
    cover = [n for n in (rep.get("notes") or []) if "不看" in n]
    if cover:
        lines += ["", cover[-1]]
    lines += ["", "## 本轮没做什么（交付者自报，人工勾选；机器不判断这些动作做没做）", "",
              "- [ ] 中英对照未做",
              "- [ ] 全量回归未跑",
              "- [ ] 样例未复跑（只读未复跑）",
              "- [ ] 其他：（手填）", ""]
    lines += ["", "## 复跑（在 YB-PaperFlow 包根目录执行；POSIX 块用 `python -B`、"
                  "Windows 块用 `py -B`（`python` 可能落到商店占位别名），"
                  "Git Bash／MSYS 块用 `py -B`、块内先 `export PYTHONIOENCODING=utf-8`；"
                  "不要换回裸 `python`；"
                  "`paperflow.py` 已写成当前包的"
                  "实际路径、交付件写本交付位绝对路径，包或交付位移动后替换对应路径；"
                  "`<新交付父目录>` 换成已存在的空目录，"
                  "不要把 --to 指向本交付位；前三行会刷新本交付位的 png／pair／gate-report，"
                  "要保留原件就先整目录复制出去——不要往交付位补任何运行文件）", "",
              "### POSIX（Linux／macOS bash）", "", "```bash"] + list(posix) + [
              "```", "",
              "### Windows（Git Bash／MSYS）", "", "```bash",
              "export PYTHONIOENCODING=utf-8"] + list(gitbash) + [
              "```", "",
              "### Windows（PowerShell 5.1）", "", "```powershell"] + list(pshell) + [
              "```", "",
              "## 人眼提示", "",
              "术语跨张、语义与字形归人；**标签／浮标／连接线是否压住文字、遮挡卡片内容**也归人（机器闸不查遮挡）；数字与口径以文字稿与发布文书为准。", ""]
    # 0.8.1 B3：缩略可读性自动预勾（按模板默认正文 px；只改 delivery-report.md 文案预勾，
    # 人工可改；delivery.json schema／交付判据零变化）
    _html_text = html_text
    if _html_text is None:
        try:
            _html_text = io.open(os.path.join(base, html_n), encoding="utf-8").read()
        except OSError:
            _html_text = ""
    lines += _thumb_checklines(dobj.get("template"), _has_visible_src(_html_text))
    lines += ["",
              "",
              "## 哈希复核", "",
              "- Linux/mac：`cd %s && sha256sum -c SHA256SUMS.txt`" % _shq(base),
              "- Windows PowerShell 5.1（自带 `Get-FileHash`；更老环境用 `py -B %s report %s --verify` 兜底）："
              % (_psq(pf), _psq(os.path.join(base, "delivery.json"))),
              "",
              "```powershell",
              "$base = %s" % _psq(base),
              "$sums = Join-Path $base 'SHA256SUMS.txt'",
              "$bad = 0",
              "Get-Content -LiteralPath $sums -Encoding UTF8 | ForEach-Object {",
              "  $line = $_.TrimEnd(\"`r\")",
              "  if ($line -notmatch '^([0-9a-fA-F]{64})  (.+)$') { Write-Output \"BADLINE $line\"; $bad = 1; return }",
              "  $h = $Matches[1].ToLower(); $p = $Matches[2]",
              "  if (-not (Test-Path -LiteralPath (Join-Path $base $p) -PathType Leaf)) { Write-Output \"MISSING $p\"; $bad = 1; return }",
              "  $a = (Get-FileHash -LiteralPath (Join-Path $base $p) -Algorithm SHA256).Hash.ToLower()",
              "  if ($a -ne $h) { Write-Output \"BAD $p\"; $bad = 1 } else { Write-Output \"OK $p\" }",
              "}",
              "if ($bad -ne 0) { exit 1 }",
              "```", "",
              "- 说明：本复核只保证同目录自洽；若 `delivery.json`、`SHA256SUMS.txt` 与产物被"
              "同步重写，没有目录外信任根时无法发现——请把首次交付的哈希另存到目录外"
              "（邮件／Git／发布记录）作锚。",
              ""]
    return "\n".join(lines)


def _rmtree(path):
    try:
        shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass


_ORPHAN_TMP_MIN_AGE = 120   # 秒；正常交付全程 0.32s，留足并发余量
_OWNER_STALE_AGE = 600      # 秒；owner 写得活 PID 但文件这么老，基本是 PID 被复用了


def _pid_alive(pid):
    """staging owner 是否还活着；None＝判不了（保守当活）。"""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong]
        k.OpenProcess.restype = ctypes.c_void_p
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p,
                                         ctypes.POINTER(ctypes.c_ulong)]
        k.GetExitCodeProcess.restype = ctypes.c_bool
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            # 87＝参数无效（进程已不在）；5＝拒绝访问，判不了，保守当活
            return False if ctypes.get_last_error() == 87 else None
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        if not ok:
            return None
        return code.value == 259  # STILL_ACTIVE
    except Exception:
        return None


def _sweep_orphan_staging(to_abs, name, known_revs, keep_rev):
    """119 后 T2-02：清 <name> 的历史孤儿暂存 .<name>_rev<N>.tmp。

    只清同时满足：①名字严格匹配（N 为纯数字）；②N 不在 known_revs
    （对应成品 rev 不存在）；③owner PID 已判死（taskkill /F 留下的），
    或 mtime 距现在超过 _ORPHAN_TMP_MIN_AGE 秒；owner 活／年轻无主都保留
    （⑤不是本次正在写的活暂存）；④删除成功。OSError 一律吞掉。
    返回清掉的目录名列表（空列表表示没清）。"""
    removed = []
    try:
        entries = os.listdir(to_abs)
    except OSError:
        return removed
    pat = re.compile(r"^\.%s_rev(\d+)\.tmp$" % re.escape(name))
    known = set(known_revs or ())
    now = time.time()
    for ent in entries:
        m = pat.match(ent)
        if not m:
            continue
        n = int(m.group(1))
        if n in known:
            continue
        # 年轻同名暂存由 120s 年龄闸保护（防并发写）；但 owner PID 已死
        # （taskkill /F 留下的）可立即判死并清，否则 new_rev 撞孤儿永远卡死。
        p = os.path.join(to_abs, ent)
        owner = p + ".owner"
        owner_alive = None
        owner_age = None
        try:
            if os.path.isfile(owner):
                owner_age = now - os.path.getmtime(owner)
                owner_alive = _pid_alive(
                    int(io.open(owner, encoding="utf-8").read().strip()))
        except (OSError, ValueError):
            owner_alive = None
        if owner_alive is True:
            # PID 活着，但 owner 文件太老 → 极可能是 PID 被复用（老进程早死了）
            if owner_age is not None and owner_age > _OWNER_STALE_AGE:
                owner_alive = None      # 降级为「判不了」，交给下面的年龄闸
            else:
                continue
        try:
            age = now - os.path.getmtime(p)
        except OSError:
            continue
        if age < _ORPHAN_TMP_MIN_AGE and owner_alive is not False:
            continue
        try:
            if os.path.isdir(p):
                _rmtree(p)
            else:
                os.remove(p)
            if os.path.isfile(owner):
                os.remove(owner)
        except OSError:
            continue
        if os.path.exists(p):
            continue
        removed.append(ent)
    return removed


def _oserr_brief(e):
    """OSError 的「错误码＋系统话」，不带 filename——不把本机绝对路径拼进报错串。"""
    winerror = getattr(e, "winerror", None)
    errno_ = getattr(e, "errno", None)
    if winerror is not None:
        code = "[WinError %s]" % winerror
    elif errno_ is not None:
        code = "[Errno %s]" % errno_
    else:
        code = ""
    text = getattr(e, "strerror", None) or type(e).__name__
    return (code + " " + text).strip()


def _is_unwritable_oserr(e):
    """U-P2-06：复制阶段真权限／空间故障 → UNWRITABLE，不混进 COPY／SUMS。
    errno 1 EPERM／13 EACCES／28 ENOSPC／30 EROFS；WinError 5 拒绝访问／19 写保护／
    32 共享冲突／33 锁冲突。"""
    errno_ = getattr(e, "errno", None)
    win = getattr(e, "winerror", None)
    return errno_ in (1, 13, 28, 30) or win in (5, 19, 32, 33)


def _deliver_collision(err, targets):
    """P2-09：deliver 落位途中某一步 OSError，判是不是并发撞车（对面进程占了同一个位）。
    EEXIST（Windows ERROR_ALREADY_EXISTS＝183 也映射到它）一律算撞车；否则看 targets
    此刻在不在——在就是对面先落位／正持暂存；都不是才是真故障。"""
    if isinstance(err, FileExistsError):
        return True
    return any(os.path.lexists(t) for t in targets)


# ══ 219 判词复算：闸 B 判词自洽＋闸 A 同进程重跑 gate 比对 digest ═══════════
# 口径见 219 工单＋`219_口径补记_五处.md`（以补记为准）：
#   · 参数不取报告：canvas＝PNG IHDR（pair.canvas 绑定）、template＝pair、lang／
#     slack-max＝CLI 优先、缺省 pair 派生／100；重跑透传 CLI 的 draft/terms。
#   · gate/2 报告无 canvas／slack 顶层字段：digest 的 canvas 用生效值、slack 用
#     eff_canvas.height − natural_height；checks 计数照 `_Checks.summary()` 真口径。
#   · 能产出可解析 gate/2 报告的重跑（含红判词 rc=1）都算有效判词→比对 digest；
#     仅产不出报告才 E_DELIVER_RECHECK_FAILED:<原码>。edge_version 不入 digest。


def _png_ihdr_size(png):
    """PNG IHDR 实测尺寸（0.9.1 刀2：先读 33 B 头；头缺失／不合法再走 PIL 兜底）。"""
    try:
        with io.open(png, "rb") as f:
            raw = f.read(33)
    except OSError as e:
        raise OSError("PNG 读取失败：%s" % e)
    if len(raw) == 33 and raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR":
        return (struct.unpack(">I", raw[16:20])[0],
                struct.unpack(">I", raw[20:24])[0])
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image is not None:
        try:
            with Image.open(png) as im:
                w, h = im.size
            return int(w), int(h)
        except Exception as e:
            raise OSError("PNG 读取失败：%s" % e)
    raise OSError("PNG IHDR 缺失")


def _verdict_payload(rep, slack_max_eff, canvas_eff, inputs_sha):
    """219 §4.3＋补记 1/2/4：canonical digest 的 payload（字段白名单）。"""
    checks = []
    for c in (rep.get("checks") or []):
        if not isinstance(c, dict):
            continue
        checks.append({"name": c.get("name"), "status": c.get("status"),
                       "executed": c.get("executed")})
    nat = rep.get("natural_height")
    ok_nat = isinstance(nat, int) and not isinstance(nat, bool)
    fails = rep.get("fails")
    fails_sorted = (sorted([f for f in fails if isinstance(f, str)])
                    if isinstance(fails, list) else [])
    return {
        "schema": rep.get("schema"),
        "ok": rep.get("ok") is True,
        "fails": fails_sorted,
        "checks": checks,
        "checks_run": rep.get("checks_run"),
        "checks_passed": rep.get("checks_passed"),
        "checks_failed": rep.get("checks_failed"),
        "checks_skipped": rep.get("checks_skipped"),
        "checked_lang": rep.get("checked_lang"),
        "template": rep.get("template"),
        "canvas": {"width": int(canvas_eff[0]), "height": int(canvas_eff[1])},
        "slack_max": int(slack_max_eff),
        "inputs": {"html": {"sha256": inputs_sha["html"]},
                   "png": {"sha256": inputs_sha["png"]},
                   "pair": {"sha256": inputs_sha["pair"]}},
        "package_version": rep.get("package_version"),
        "natural_height": nat,
        "slack": (int(canvas_eff[1]) - nat) if ok_nat else None,
        "visible_text_sha256": rep.get("visible_text_sha256"),
    }


def _verdict_digest(rep, slack_max_eff, canvas_eff, inputs_sha):
    payload = _verdict_payload(rep, slack_max_eff, canvas_eff, inputs_sha)
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest(), payload


def _deliver_selfcontradiction(rep):
    """闸 B（补记 4）：按 `_Checks.summary()` 真口径查判词自洽。
    返回问题串列表（空＝自洽）。"""
    bad = []
    checks = rep.get("checks")
    if not isinstance(checks, list):
        return ["checks 不是数组（%s）" % type(checks).__name__]
    executed, passed_items, failed_items, skip_names = [], [], [], []
    for i, c in enumerate(checks):
        if not isinstance(c, dict):
            bad.append("checks[%d] 不是对象" % i)
            continue
        st = c.get("status")
        if st not in ("pass", "fail", "skip"):
            bad.append("checks[%d] status=%r 非法" % (i, st))
        if bool(c.get("executed")):
            executed.append(c)
            if st == "pass":
                passed_items.append(c)
        if st == "fail":
            failed_items.append(c)
        if not bool(c.get("executed")):
            skip_names.append(c.get("name"))
    for key in ("checks_run", "checks_passed", "checks_failed"):
        v = rep.get(key)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            bad.append("%s 必须是非负整数且非 bool（实为 %r）" % (key, v))
    sk = rep.get("checks_skipped")
    if not isinstance(sk, list) or any(not isinstance(x, str) for x in sk):
        bad.append("checks_skipped 必须是字符串数组（实为 %r）" % (sk,))
        sk = []
    fails = rep.get("fails")
    if not isinstance(fails, list) or any(not isinstance(x, str) for x in fails):
        bad.append("fails 必须是字符串数组（实为 %r）" % (fails,))
    run = rep.get("checks_run")
    pss = rep.get("checks_passed")
    fld = rep.get("checks_failed")
    if isinstance(run, int) and not isinstance(run, bool) and run != len(executed):
        bad.append("checks_run(%r) != Σexecuted(%d)" % (run, len(executed)))
    if isinstance(pss, int) and not isinstance(pss, bool) and pss != len(passed_items):
        bad.append("checks_passed(%r) != Σ(executed∧pass)(%d)" % (pss, len(passed_items)))
    if isinstance(fld, int) and not isinstance(fld, bool) and fld != len(failed_items):
        bad.append("checks_failed(%r) != Σ(status=fail)(%d)" % (fld, len(failed_items)))
    if sorted(sk) != sorted(skip_names):
        bad.append("checks_skipped 名单与 checks 未执行项不一致（报告 %r vs 实测 %r）"
                   % (sorted(sk), sorted(skip_names)))
    if isinstance(run, int) and not isinstance(run, bool):
        if len(checks) != run + len(sk):
            bad.append("len(checks)(%d) != checks_run+len(checks_skipped)(%d)"
                       % (len(checks), run + len(sk)))
    if rep.get("ok") is True:
        if fails or failed_items or (isinstance(fld, int) and fld != 0):
            bad.append("ok=true 但 fails／status=fail／checks_failed 不为零"
                       "（fails=%r、fail 条目=%d、checks_failed=%r）"
                       % (fails, len(failed_items), fld))
    return bad


def _deliver_verdict_diff(rep, rrep):
    """闸 A 失败时的差异摘要（ok／fails／check 状态翻转／参数字段）。"""
    bits = []
    if (rep.get("ok") is True) != (rrep.get("ok") is True):
        bits.append("ok 提交=%r 重跑=%r" % (rep.get("ok"), rrep.get("ok")))
    sf = sorted([f for f in (rep.get("fails") or []) if isinstance(f, str)])
    rf = sorted([f for f in (rrep.get("fails") or []) if isinstance(f, str)])
    if sf != rf:
        bits.append("fails 不同（提交 %d 条／重跑 %d 条）" % (len(sf), len(rf)))
    sub = dict((c.get("name"), c.get("status")) for c in (rep.get("checks") or [])
               if isinstance(c, dict))
    run = dict((c.get("name"), c.get("status")) for c in (rrep.get("checks") or [])
               if isinstance(c, dict))
    flips = []
    for name in sorted(set(sub) | set(run)):
        if sub.get(name) != run.get(name):
            flips.append("%s:%s→%s" % (name, sub.get(name), run.get(name)))
    if flips:
        bits.append("check status 翻转 %d 条：%s%s"
                    % (len(flips), "、".join(flips[:8]), "…" if len(flips) > 8 else ""))
    for key in ("checked_lang", "template", "natural_height"):
        if rep.get(key) != rrep.get(key):
            bits.append("%s 提交=%r 重跑=%r" % (key, rep.get(key), rrep.get(key)))
    return "；".join(bits) or "digest 不等（字段差异未归因）"


# #21：gate fails 分层——码→（中文修法, pitfalls 章节）。只做展示，不改判据。
_GATE_FAIL_HINTS = {
    "E_PAIR_MISMATCH": ("重跑 probe --pair 生成配对；核对 --canvas／--template 与实件一致", "闸与回归"),
    "E_DRAFT_LOCK": ("核对 --draft 与锁文件是否同一份；改稿后要重新冻结", "流程与口径"),
    "E_TERMS": ("按词库改：禁用写法换掉、required 术语补上（稿与图都要）", "闸与回归"),
    "E_PILL_WRAP": ("缩短胶囊文字或加大内容宽；一行放不下就砍字"
                    "（detail=row_width＝整行超宽、不是文字折行；detail=item_lines＝单颗折行）",
                    "布局与余量"),
    "E_PILL_STRUCTURE": ("保留 .foot 容器与至少一颗胶囊；别手改 DOM 结构", "布局与余量"),
    "E_DOM_SNAPSHOT": ("先跑 doctor 确认 Edge 可用；页面必须静态、无动画", "渲图与探针"),
    "E_DOM_UNSTABLE": ("检查页面是否有动画／定时器／随机文字；本工具只支持静态页", "渲图与探针"),
    "E_BODY_HEIGHT_MISSING": ("减少动态内容；确认 body 高度可稳定测量", "布局与余量"),
    "E_LANG_INVALID": ("改 --lang cn 或 en", "流程与口径"),
    "E_CHECK_SKIPPED": ("看同报告里的前置错误，先修它；不许跳过必检", "闸与回归"),
    "E_DRAFT_MATERIAL_MIXED": ("补 --material-plan；或把制作指令从正文删掉", "流程与口径"),
    "E_MATERIAL_PLAN_UNAPPROVED": ("让稿主确认后再把 approved 置 true", "流程与口径"),
    "E_MATERIAL_PLAN_MISMATCH": ("改稿后重新生成 plan 摘录", "流程与口径"),
    "E_MATERIAL_PLAN_SCHEMA": ("按 material-plan 模板补字段", "流程与口径"),
    "E_MATERIAL_PLAN_UNREADABLE": ("检查 --material-plan 路径", "流程与口径"),
    "E_NATURAL_MANUAL_NOT_ALLOWED": ("去掉 --natural，生产闸必须现量", "流程与口径"),
    "E_OUTPUT_PATH_ALIAS": ("改 --report 落点，别覆盖输入", "流程与口径"),
    "E_PAIR_LANG_MISMATCH": ("换对应语言的模板或改 --lang", "中英对"),
    "E_GATE_INPUT": ("确认渲染产物存在且路径正确", "闸与回归"),
    "E_GATE_EARLY_EXIT": ("重跑 gate，看本次真实判词", "闸与回归"),
    "E_LINK_BAD_REF": ("核对 data-from／to 与 GEOM 里的 data-node；别自环", "闸与回归"),
    "E_LINK_DUP_NODE": ("给每个卡唯一 data-node", "闸与回归"),
    "E_LINK_STALE": ("重跑 link --apply 刷新签名", "闸与回归"),
    "E_LINK_OVERLAP": ("挪卡或改线；端点卡只豁免槽位圆域", "闸与回归"),
    "E_LINK_KIND_MISMATCH": ("按几何改 kind：parallel 不跨列、handoff 不同 lane；同列仅向下、back 指向左", "闸与回归"),
    "E_LINK_KIND_REDUNDANT": ("删线，不改 kind", "闸与回归"),
    "E_LINK_NO_ROUTE": ("腾出候选槽或加画布空间；看 link 报告 no_route", "闸与回归"),
    "E_LINK_DECL": ("按 detail 修：声明数与绘制数一致、几何别塞进 swim-links、端点落卡内", "闸与回归"),
}

_GATE_FAIL_CN_HINTS = (
    ("画布空洞", "把差值分进行距、卡内边距、段落间距，别留空洞", "布局与余量"),
    ("内容溢出画布", "收 gap／padding／段落间距，别先缩字号", "布局与余量"),
    ("直双引号", "句内引用改双弯引号（U+201C/U+201D），撇号 U+2019", "闸与回归"),
    ("CSS 同名类", "给冲突类名加构件前缀；跨文件抄片段前先 grep 类名", "闸与回归"),
    ("单段空白", "空洞集中在相邻两块之间：收显式间距要同步补内容，auto 贴底改补内容或降画布", "布局与余量"),
    ("HTML 控制字符", "查源文件里的 heredoc 残留（\\1 之类被吃成 chr(1)），换成字面文本", "闸与回归"),
    ("EN 闸：正文残留汉字", "EN 版正文删净汉字；示例与注释也走 DOM 可见文本", "闸与回归"),
    ("PNG ", "画布尺寸与 --canvas 不符：用同一 --canvas 重跑 render，别拿旧 PNG 过闸", "闸与回归"),
    ("外 6px 环墨点", "内容越出画布：收画布内边距或降内容高，别让墨迹压到边线", "布局与余量"),
    ("有胶囊折行", "胶囊定位与 .foot 不符：核 pill 数与 .foot items 数，别让一颗胶囊换行", "闸与回归"),
)


def _fail_code(raw):
    """#29 P2-A：统一取 E_ 码——前缀正则，不依赖空格或冒号形态
    （全角冒号紧跟码时 split(" ")[0] 会失配）。两处共用，防两套写法漂移。"""
    m = re.match(r"^(E_[A-Z0-9_]+)", str(raw).strip())
    return m.group(1) if m else None


def _gate_fails_view(fails):
    """#21：gate 报告失败分层视图（只读）——每条固定五键。

    raw＝判词原文（与 fails 同序）；code＝E_ 码（纯中文为 null）；detail＝
    detail= 值；advice＝中文修法（未收录为 null，不编）；pitfalls＝坑库章节
    指针。不改 fails、不改判据、不改 rc；绿报告不调用（不带本字段）。"""
    out = []
    for f in fails:
        raw = str(f)
        code = _fail_code(raw)
        mt = re.match(r"^\s*E_[A-Z0-9_]+[^：]*?detail=([A-Za-z0-9_\-]+)", raw)
        detail = mt.group(1) if mt else None
        advice = None
        chapter = "错误码总表"
        if code is not None and code in _GATE_FAIL_HINTS:
            advice, chapter = _GATE_FAIL_HINTS[code]
        elif code is None:
            for kw, adv, ch in _GATE_FAIL_CN_HINTS:
                if kw in raw:
                    advice, chapter = adv, ch
                    break
        out.append({"raw": raw, "code": code, "detail": detail,
                    "advice": advice,
                    "pitfalls": "references/pitfalls.md#" + chapter})
    return out


# 221 刀4（《221_口径补记_刀4白名单》批 A）：gate/2 报告顶层键白名单＝47 键。
# 来源：gate 报告基础字典（现盘 :7632-7666）＋条件追加 :7668 material／
# :7676 link_source／:7681 link_mode／:7687 user_script_count＝45 代码可产；
# 另纳 legacy `link_geometry_source`（C3 已删，存量真报告 1 份仍带）。
# canvas／lang／recheck／slack／note 等非 gate/2 键不在名单，一律硬拒。
# 0.8 第四刀 F-3（4A 裁定暨补件，甲案）：增惰性提示键 `next`（gate 绿件可复制
# deliver 命令，产出点 gate 结果字典）；不进 `_verdict_payload`、deliver 不消费，
# 与 notes 同类。扩名单口径修订：惰性提示键经工单留档可扩 gate/2；判据／判定
# 字段变更仍须升 gate/3。
_GATE2_REPORT_KEYS = frozenset((
    "schema", "ok", "png_bytes", "png_sha256_16", "html_bytes", "html_sha256_16",
    "natural_height", "natural_source", "slack_max", "max_gap", "max_gap_ok",
    "threshold", "pair_natural_height", "natural_delta", "probe", "inputs",
    "checks_run", "checks_passed", "checks_failed", "checks_skipped", "checks",
    "checked_lang", "template", "coverage", "not_checked", "edge_version",
    "visible_text_sha256", "visible_text_chars", "dom_snapshot_edge_version",
    "dom_snapshot_error", "visible_text_precheck", "pill", "workdir",
    "package_version", "draft", "draft_lock", "terms", "pair", "fails", "notes",
    "next",
    "fails_view",
    "link_source", "material", "link_mode", "user_script_count",
    "link_geometry_source",
    # 0.9 C2：`.src` 行级 data-quote-for 的只读映射（不参与判定／不进 digest）
    "quote_map",
))

# 0.8 第四刀 4B-1（独立复核三限定）：gate/2 顶层允许出现、但判定链一律不读的惰性键。
# 判据：不进 _verdict_payload；不被 _deliver_selfcontradiction 读；不被 _gate_fails_view／
# gate 复跑读。名单＝允许出现，惰性集＝允许被忽略；新增键须 producer 对平＋工单留档。
_GATE2_INERT_KEYS = frozenset(("notes", "fails_view", "next"))


def _deliver_unknown_fields(rep):
    """221 刀4＋0.8 4B-1：返回 {"keys": [...], "inert": [...]}（均升序）。
    keys＝白名单外真夹带；inert＝惰性集内、名单尚未收录（名单滞后）。"""
    if not isinstance(rep, dict):
        return {"keys": [], "inert": []}
    unknown = sorted(k for k in rep.keys() if k not in _GATE2_REPORT_KEYS)
    return {"keys": [k for k in unknown if k not in _GATE2_INERT_KEYS],
            "inert": [k for k in unknown if k in _GATE2_INERT_KEYS]}


def _deliver_unknown_msg(unknown):
    keys = list(unknown.get("keys") or [])
    inert = list(unknown.get("inert") or [])
    if keys:
        msg = ("detail=keys：报告含未知顶层键 %s——gate/2 白名单之外的字段一律拒收"
               "（防夹带；惰性提示键扩名单须工单留档，判据字段变更才升 gate/3）"
               % ("、".join(keys[:12]) + ("…" if len(keys) > 12 else "")))
        if inert:
            msg += "；另有名单滞后键：" + "、".join(inert[:12])
        return "keys", msg
    if inert:
        return "inert_lag", (
            "detail=inert_lag：报告含惰性提示键 %s——生产端已产出、名单尚未收录；"
            "按工单扩名单，不是夹带（rc=2）"
            % ("、".join(inert[:12]) + ("…" if len(inert) > 12 else "")))
    return None, None


def _first_fail_code(rrep, rc):
    # 221 刀3：入参防御——重跑报告可能是 list／标量，取 fails 前先归一对象。
    if not isinstance(rrep, dict):
        rrep = {}
    for f in rrep.get("fails") or []:
        if isinstance(f, str) and f.strip():
            c = _fail_code(f)
            if c:
                return c
    return "rc=%d" % rc


def _deliver_recheck_verdict(rep, rep_raw, html, png, pair_src, pair_canvas, tpl,
                             cli_lang, cli_slack_max, draft, draft_lock, terms,
                             material_plan, no_recheck):
    """219：deliver 两闸。返回 dict：
    ok=True 时带 report_sha256／verdict_digest／recheck／eff_lang；
    ok=False 时带 code／msg／rc（交给 deliver 的 fail()）。"""
    # 生效参数（CLI 优先；不取报告）
    pair_lang = "en" if str(tpl).endswith("-en") else "cn"
    if cli_lang is not None:
        if cli_lang not in ("cn", "en"):
            return {"ok": False, "code": "E_LANG_INVALID",
                    "msg": "--lang 只允许 cn／en（实为 %r）" % (cli_lang,), "rc": 2}
        if cli_lang != pair_lang:
            return {"ok": False, "code": "E_DELIVER_LANG_MISMATCH",
                    "msg": "--lang=%r 与模板 %s 派生 %r 不一致"
                           % (cli_lang, tpl, pair_lang), "rc": 1}
        eff_lang, lang_source = cli_lang, "cli"
    else:
        eff_lang, lang_source = pair_lang, "pair"
    if cli_slack_max is not None:
        try:
            eff_slack = int(cli_slack_max)
        except (TypeError, ValueError):
            return {"ok": False, "code": "E_DELIVER_FIELD_INVALID",
                    "msg": "--slack-max 必须是非负整数（实为 %r）" % (cli_slack_max,), "rc": 2}
        if eff_slack < 0:
            return {"ok": False, "code": "E_DELIVER_FIELD_INVALID",
                    "msg": "--slack-max 必须是非负整数（实为 %r）" % (cli_slack_max,), "rc": 2}
        slack_src = "cli"
    else:
        eff_slack, slack_src = 100, "default"
    # 参数不取报告：canvas＝PNG IHDR，并绑定 pair.canvas
    try:
        pw, ph = _png_ihdr_size(png)
    except OSError as e:
        return {"ok": False, "code": "E_DELIVER_RECHECK_FAILED:png_ihdr",
                "msg": "PNG IHDR 读不出：%s" % e, "rc": 2}
    try:
        pc = [int(pair_canvas.get("width")), int(pair_canvas.get("height"))]
    except (AttributeError, TypeError, ValueError):
        return {"ok": False, "code": "E_DELIVER_RECHECK_FAILED:pair_canvas",
                "msg": "pair.canvas 不可读：%r" % (pair_canvas,), "rc": 2}
    if pc != [pw, ph]:
        return {"ok": False, "code": "E_DELIVER_VERDICT_MISMATCH",
                "msg": "detail=canvas：pair.canvas=%r 与 PNG IHDR=%r 不符"
                       "（重跑画布只取 PNG 实测）" % (pair_canvas, [pw, ph]), "rc": 2}
    if rep.get("slack_max") != eff_slack:
        return {"ok": False, "code": "E_DELIVER_VERDICT_MISMATCH",
                "msg": "detail=slack_max：报告声明 %r 与生效值 %r 不符"
                       "（报告参数不参与重跑）" % (rep.get("slack_max"), eff_slack), "rc": 2}
    # 实件哈希（digest 的 inputs 只认实数）
    def too_large(role, e):
        return {"ok": False, "code": "E_DELIVER_INPUT_TOO_LARGE",
                "msg": "detail=single_file role=%s 单件超过上限（读到 %d B，上限 %d B）"
                       % (role, e.n, e.limit), "rc": 2}

    try:
        hh, _ = _sha_file_capped(html)
    except _DeliverInputTooLarge as e:
        return too_large("html", e)
    try:
        phash, _ = _sha_file_capped(png)
    except _DeliverInputTooLarge as e:
        return too_large("png", e)
    try:
        psh, _ = _sha_file_capped(pair_src)
    except _DeliverInputTooLarge as e:
        return too_large("pair", e)
    inputs_sha = {"html": hh, "png": phash, "pair": psh}
    submitted_digest, _payload = _verdict_digest(rep, eff_slack, [pw, ph], inputs_sha)
    report_sha = hashlib.sha256(rep_raw).hexdigest()
    # 闸 B
    bad = _deliver_selfcontradiction(rep)
    if bad:
        return {"ok": False, "code": "E_DELIVER_REPORT_SELFCONTRADICTORY",
                "msg": "判词自相矛盾：" + "；".join(bad[:6]), "rc": 2}
    # 221 刀4：白名单之外顶层键硬拒（放在闸 B 之后：红/stale/占位报告已在更早
    # 分支按原码拒，未知键只作用于否则绿的真报告，不扰动既有 rc 面）。
    unknown = _deliver_unknown_fields(rep)
    detail, msg = _deliver_unknown_msg(unknown)
    if detail:
        return {"ok": False, "code": "E_DELIVER_REPORT_UNKNOWN_FIELDS",
                "msg": msg, "rc": 2}
    if no_recheck:
        return {"ok": True, "eff_lang": eff_lang,
                "report_sha256": report_sha, "verdict_digest": submitted_digest,
                "recheck": {"ok": True, "skipped": True, "reason": "cli",
                            "digest": submitted_digest, "elapsed_ms": 0,
                            "lang_source": lang_source, "slack_max": eff_slack,
                            "slack_max_source": slack_src,
                            "edge_version_submitted": rep.get("edge_version"),
                            "edge_version_recheck": None,
                            "edge_version_drift": False}}
    # 闸 A：同进程重跑 gate（临时目录，包外）
    tdir = tempfile.mkdtemp(prefix="paperflow-recheck-")
    try:
        tmp_rep = os.path.join(tdir, "recheck.json")
        t0 = time.monotonic()
        try:
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                # gate 的 canvas 形参是 "WxH" 字符串（内部 _parse_canvas）；
                # 值仍只取 PNG 实测，不从报告来。
                rrc = gate(png, html, lang=eff_lang, canvas="%dx%d" % (pw, ph),
                           slack_max=eff_slack, report=tmp_rep, workdir=tdir,
                           pair=pair_src, draft=draft, draft_lock=draft_lock,
                           terms=terms, material_plan=material_plan, redact=True)
        except (Exception, SystemExit) as e:
            # 221 刀3：gate 侧 SystemExit 不得穿成 Traceback——与普通异常分开标后缀。
            _kind = "sysexit" if isinstance(e, SystemExit) else "exception"
            return {"ok": False, "code": "E_DELIVER_RECHECK_FAILED:" + _kind,
                    "msg": "重跑 gate 异常（%s）：%s" % (type(e).__name__, e), "rc": 2}
        finally:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
        if not os.path.isfile(tmp_rep):
            return {"ok": False, "code": "E_DELIVER_RECHECK_FAILED:rc=%d" % rrc,
                    "msg": "重跑未写出报告（rc=%d）" % rrc, "rc": 2}
        try:
            rrep = json.loads(io.open(tmp_rep, encoding="utf-8").read())
        except (OSError, ValueError) as e:
            return {"ok": False, "code": "E_DELIVER_RECHECK_FAILED:report_parse",
                    "msg": "重跑报告解析失败：%s" % e, "rc": 2}
        if not isinstance(rrep, dict):
            # 221 刀3：顶层不是对象＝「没给对象」，与「给了红」区分开。
            return {"ok": False, "code": "E_DELIVER_RECHECK_REPORT_INVALID",
                    "msg": "重跑报告顶层不是对象（%s）" % type(rrep).__name__, "rc": 2}
        if rrep.get("schema") != "yb-paperflow-gate/2" \
                or not isinstance(rrep.get("checks"), list):
            orig = _first_fail_code(rrep, rrc)
            return {"ok": False, "code": "E_DELIVER_RECHECK_FAILED:" + orig,
                    "msg": "重跑产不出有效 gate/2 判词（rc=%d）" % rrc, "rc": 2}
        recheck_digest, _ = _verdict_digest(rrep, eff_slack, [pw, ph], inputs_sha)
        edge_sub = rep.get("edge_version")
        edge_run = rrep.get("edge_version")
        drift = bool(isinstance(edge_sub, str) and isinstance(edge_run, str)
                     and edge_sub != edge_run)
        if recheck_digest != submitted_digest:
            return {"ok": False, "code": "E_DELIVER_VERDICT_MISMATCH",
                    "msg": "判词复算不一致（提交 digest=%s…／重跑 digest=%s…）：%s"
                           % (submitted_digest[:12], recheck_digest[:12],
                              _deliver_verdict_diff(rep, rrep)), "rc": 2}
        if drift:
            print(json.dumps({"warning": "W_DELIVER_EDGE_VERSION_DRIFT",
                              "edge_version_submitted": edge_sub,
                              "edge_version_recheck": edge_run},
                             ensure_ascii=False), file=sys.stderr)
        return {"ok": True, "eff_lang": eff_lang,
                "report_sha256": report_sha, "verdict_digest": submitted_digest,
                "recheck": {"ok": True, "skipped": False,
                            "digest": recheck_digest, "elapsed_ms": elapsed_ms,
                            "lang_source": lang_source, "slack_max": eff_slack,
                            "slack_max_source": slack_src,
                            "edge_version_submitted": edge_sub,
                            "edge_version_recheck": edge_run,
                            "edge_version_drift": drift}}
    finally:
        shutil.rmtree(tdir, ignore_errors=True)


def deliver_main(html, png, report_json, to_dir=None, name=None, rev=None,
                 draft=None, terms=None, draft_lock=None, confirm=None,
                 material_plan=None,
                 redact=False, lang=None, slack_max=None, no_recheck=False):
    """221 刀3：外层兜底——任何未预期异常转结构化 E_DELIVER_INTERNAL（rc=2），
    KeyboardInterrupt 显式重抛（Ctrl-C 不被吞）。内部实作见 _deliver_main_impl。"""
    try:
        return _deliver_main_impl(html, png, report_json, to_dir=to_dir, name=name,
                                  rev=rev, draft=draft, terms=terms,
                                  draft_lock=draft_lock, confirm=confirm,
                                  material_plan=material_plan,
                                  redact=redact, lang=lang, slack_max=slack_max,
                                  no_recheck=no_recheck)
    except KeyboardInterrupt:
        raise
    except BaseException as e:
        _err = {"ok": False,
                "error": "E_DELIVER_INTERNAL %s: %s" % (type(e).__name__, e)}
        if redact:
            _err = _redact_report(_err, _workdir_path(None))
        print(json.dumps(_err, ensure_ascii=False), file=sys.stderr)
        return 2


def _deliver_main_impl(html, png, report_json, to_dir=None, name=None, rev=None,
                       draft=None, terms=None, draft_lock=None, confirm=None,
                       material_plan=None,
                       redact=False, lang=None, slack_max=None, no_recheck=False):
    """0.4.4：交付收口。不覆盖、不假绿、不写死路径；原文件名复制（pair 原字节可用）。
    --report 指的是 gate 绿报告；未脱敏（含绝对路径）报告一律拒收。"""
    def fail(code, msg, rc=2):
        text = code + " " + msg
        if redact:
            text = _redact_report({"error": text}, _workdir_path(None))["error"]
        print(json.dumps({"ok": False, "error": text},
                         ensure_ascii=False), file=sys.stderr)
        return rc

    def too_large(role, e):
        return fail("E_DELIVER_INPUT_TOO_LARGE",
                    "detail=single_file role=%s 单件超过上限（读到 %d B，上限 %d B＝%.1f MiB）"
                    % (role, e.n, e.limit, e.limit / (1024.0 * 1024.0)), 2)

    if not html or not png or not report_json:
        return fail("E_DELIVER_SOURCE_MISSING", "deliver 需要 <html> <png> <gate-report.json>")
    if not name:
        return fail("E_DELIVER_BAD_NAME", "缺 --name <slug>")
    if not _SLUG_RE.match(name):
        return fail("E_DELIVER_BAD_NAME", "--name 只收 ASCII slug：%s" % name)
    if not to_dir:
        return fail("E_DELIVER_UNWRITABLE", "缺 --to <dir>")
    to_abs = os.path.abspath(to_dir)
    if not os.path.isdir(to_abs):
        return fail("E_DELIVER_UNWRITABLE", "--to 目录不存在：%s" % to_dir)
    if _path_in_package(to_abs):
        return fail("E_WRITE_IN_PACKAGE", "detail=deliver_to：交付父目录归一后在包目录内"
                    "（junction／符号链接别名），拒写")
    for p in (html, png, report_json):
        if not os.path.isfile(p):
            return fail("E_DELIVER_SOURCE_MISSING", "源件缺失：%s" % os.path.basename(p))
    att = {}
    for role, p in (("draft", draft), ("terms", terms),
                    ("draft-lock", draft_lock), ("confirmation", confirm),
                    ("material-plan", material_plan)):
        if p:
            if not os.path.isfile(p):
                return fail("E_DELIVER_SOURCE_MISSING", "%s 缺失：%s" % (role, os.path.basename(p)))
            att[role] = p
    if draft_lock and not draft:
        print(json.dumps({"ok": False, "error": "gate 的 --draft-lock 必须和 --draft 一起用"},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    if confirm and not draft_lock:
        print(json.dumps({"ok": False, "error": "gate 的 --confirm 必须和 --draft-lock 一起用"},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    if terms and not draft:
        print(json.dumps({"ok": False, "error": "gate 的 --terms 必须和 --draft 一起用"},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    if material_plan and not draft:
        print(json.dumps({"ok": False,
                          "error": "gate 的 --material-plan 必须和 --draft 一起用"},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    # P0-03：交付位是扁平目录＋固定控制件名——用户输入件撞上保留名／互相重名
    # （大小写、尾随点别名折叠后），落位时就会互相覆盖，复制／rename 之前拒。
    name_roles = {}
    for role, p in (("html", html), ("png", png), ("draft", draft), ("terms", terms),
                    ("draft-lock", draft_lock), ("confirmation", confirm),
                    ("material-plan", material_plan)):
        if not p:
            continue
        base_name = os.path.basename(p)
        key = _win_name_key(base_name)
        if base_name.endswith((" ", ".")) or ":" in base_name or not key:
            return fail("E_DELIVER_RESERVED_NAME",
                        "%s 的文件名 %r 带尾随点／空格或冒号（Windows 会折叠成别名）；改名后再交付"
                        % (role, base_name), 1)
        if _reserved_key(base_name) in DELIVERY_RESERVED_KEYS:
            return fail("E_DELIVER_RESERVED_NAME",
                        "%s 的文件名 %r 命中交付保留名（%s；大小写不敏感）；改名后再交付"
                        % (role, base_name, "／".join(DELIVERY_RESERVED)), 1)
        if key in name_roles:
            return fail("E_DELIVER_DUPLICATE_NAME",
                        "交付件重名：%s 与 %s 的文件名折叠后相同（%s）"
                        % (name_roles[key], role, base_name))
        name_roles[key] = role
    try:
        rep_raw = _read_bytes_capped(report_json)
        rep_txt = rep_raw.decode("utf-8", "replace")
        rep = json.loads(rep_txt)
    except _DeliverInputTooLarge as e:
        return too_large("gate-report", e)
    except Exception as e:
        return fail("E_DELIVER_SOURCE_MISSING", "gate-report 读取失败：" + str(e))
    if not isinstance(rep, dict) or rep.get("ok") is not True or rep.get("fails"):
        return fail("E_DELIVER_REPORT_NOT_GREEN",
                    "gate 报告不是绿：ok=%s fails=%s"
                    % (rep.get("ok") if isinstance(rep, dict) else None,
                       json.dumps(rep.get("fails") if isinstance(rep, dict) else None,
                                  ensure_ascii=False)), 1)
    if rep.get("schema") != "yb-paperflow-gate/2":
        return fail("E_DELIVER_REPORT_SCHEMA",
                    "只收 yb-paperflow-gate/2（实为 %r）；旧 /1 报告请重跑 gate"
                    % (rep.get("schema"),), 1)
    ns_err = _natural_source_check(rep)
    if ns_err:
        return fail("E_DELIVER_NATURAL_SOURCE", ns_err, 1)
    if rep.get("package_version") != _package_version():
        return fail("E_DELIVER_VERSION_MISMATCH",
                    "gate 报告 package_version=%r，当前包=%r"
                    % (rep.get("package_version"), _package_version()), 1)
    if not isinstance(rep.get("inputs"), dict) or not rep["inputs"]:
        return fail("E_DELIVER_INPUT_NOT_CHECKED",
                    "gate 报告没有 inputs 输入账；不许凭报告摘要交付", 1)
    if _abs_path_in_obj(rep):
        return fail("E_DELIVER_GATE_REPORT_UNREDACTED",
                    "gate-report 含绝对路径：先用 gate --report ... --redact 重跑")
    _bad_fields = _report_text_lists_check(rep)
    if _bad_fields:
        return fail("E_DELIVER_INPUT_NOT_CHECKED", "；".join(_bad_fields), 1)
    _sm = rep.get("slack_max")
    if _sm is not None and (isinstance(_sm, bool) or not isinstance(_sm, int) or _sm < 0):
        return fail("E_DELIVER_FIELD_INVALID",
                    "gate-report.slack_max 必须是非负整数且非 bool", 1)
    try:
        html_raw = _read_bytes_capped(html)
        html_text = html_raw.decode("utf-8", "replace")
    except _DeliverInputTooLarge as e:
        return too_large("html", e)
    try:
        png_raw = _read_bytes_capped(png)
    except _DeliverInputTooLarge as e:
        return too_large("png", e)
    hh, hb = hashlib.sha256(html_raw).hexdigest(), len(html_raw)
    ph, pb = hashlib.sha256(png_raw).hexdigest(), len(png_raw)
    if (rep.get("html_sha256_16"), rep.get("html_bytes")) != (hh[:16], hb) or \
       (rep.get("png_sha256_16"), rep.get("png_bytes")) != (ph[:16], pb):
        return fail("E_DELIVER_REPORT_STALE",
                    "gate-report 与本批 HTML/PNG 不同批（哈希/字节不符）", 1)
    pair_src = _find_pair(png)
    if not pair_src:
        return fail("E_PAIR_MISMATCH", "找不到 pair（<png>.pair.json 或同目录 pair.json）", 1)
    try:
        pair_raw = _read_bytes_capped(pair_src)
    except _DeliverInputTooLarge as e:
        return too_large("pair", e)
    pair_h, pair_n = hashlib.sha256(pair_raw).hexdigest(), len(pair_raw)
    info, perr = _check_pair_for_delivery(pair_src, html, png,
                                          raw_html=html_raw, raw_png=png_raw,
                                          raw_pair=pair_raw)
    del html_raw, png_raw, pair_raw
    if perr:
        return fail("E_PAIR_MISMATCH", perr, 1)
    canvas = info["canvas"]
    tpl = info["template"]
    pair_lang = "en" if str(tpl).endswith("-en") else "cn"
    if rep.get("template") != tpl:
        return fail("E_DELIVER_TEMPLATE_MISMATCH",
                    "gate 报告 template=%r，pair template=%r" % (rep.get("template"), tpl), 1)
    expected_lang = "en" if str(tpl).endswith("-en") else ("cn" if str(tpl).endswith("-cn") else None)
    if expected_lang and rep.get("checked_lang") != expected_lang:
        return fail("E_DELIVER_LANG_MISMATCH",
                    "gate 报告 checked_lang=%r，template %s 要求 %s"
                    % (rep.get("checked_lang"), tpl, expected_lang), 1)
    _mat = rep.get("material")
    _mp = att.get("material-plan")
    if isinstance(_mat, dict) and not _mp:
        return fail("E_DELIVER_INPUT_NOT_CHECKED",
                    "detail=material_plan_missing：gate 报告声明了素材桥，"
                    "deliver 未收到 --material-plan", 1)
    if _mp and not isinstance(_mat, dict):
        return fail("E_DELIVER_INPUT_NOT_CHECKED",
                    "detail=material_plan_unchecked：deliver 收到 --material-plan，"
                    "gate 报告未声明素材桥（计划未被 gate 核过）", 1)
    if isinstance(_mat, dict) and _mp:
        _mi = (rep.get("inputs") or {}).get("material-plan") or {}
        _mp_sha = (_mat.get("plan") or {}).get("sha256")
        if _mp_sha != _mi.get("sha256"):
            return fail("E_DELIVER_INPUT_MISMATCH",
                        "detail=material_plan_self：报告 material.plan 与 "
                        "inputs 账不同源（报告被拼接或半新半旧）", 1)
        _ex = (_mat.get("excerpt") or {}).get("sha256")
        _dr = (rep.get("inputs") or {}).get("draft") or {}
        if _ex and _dr.get("sha256") and _ex != _dr.get("sha256"):
            return fail("E_DELIVER_INPUT_MISMATCH",
                        "detail=material_excerpt_self：报告 material.excerpt 与 "
                        "inputs.draft 不符（摘录与交付稿不是同一份）", 1)
    pre = {"html": (hh, hb), "png": (ph, pb), "pair": (pair_h, pair_n)}
    for role, path, required in (("html", html, True), ("png", png, True),
                                 ("pair", pair_src, True),
                                 ("draft", att.get("draft"), False),
                                 ("terms", att.get("terms"), False),
                                 ("draft-lock", att.get("draft-lock"), False),
                                 ("confirmation", att.get("confirmation"), False),
                                 ("material-plan", att.get("material-plan"), False)):
        if not path and not required:
            continue
        ent = (rep.get("inputs") or {}).get(role)
        if not isinstance(ent, dict):
            return fail("E_DELIVER_INPUT_NOT_CHECKED",
                        "gate 报告未核过 role=%s，deliver 却收到该件" % role, 1)
        if role in pre:
            h, n = pre[role]
        else:
            try:
                h, n = _sha_file_capped(path)
            except _DeliverInputTooLarge as e:
                return too_large(role, e)
            except OSError as e:
                return fail("E_DELIVER_INPUT_MISMATCH",
                            "detail=source_unreadable：role=%s 初核读失败（%s）"
                            % (role, _oserr_brief(e)), 1)
        if ent.get("sha256") != h or ent.get("bytes") != n:
            return fail("E_DELIVER_INPUT_MISMATCH",
                        "role=%s 换件（报告=%s/%r 实测=%s/%d）"
                        % (role, str(ent.get("sha256"))[:16], ent.get("bytes"),
                           h[:16], n), 1)
    # 4B-2 O-5（独立复核 Q1 持有式）：初核通过后立即把各件读入内存，按报告期望再验一次——
    # 交付字节只认 held；C06 也读 held 锁；recheck 的源件读只是校验，不改变交付字节，
    # 且失败即拒（fail-closed）。报告只认 rep_raw：report_json 读后被改写／删除，
    # 仍交付已解析字节，不再重读。
    held = {"gate-report": rep_raw}
    for role, path, required in (("html", html, True), ("png", png, True),
                                 ("pair", pair_src, True),
                                 ("draft", att.get("draft"), False),
                                 ("terms", att.get("terms"), False),
                                 ("draft-lock", att.get("draft-lock"), False),
                                 ("confirmation", att.get("confirmation"), False),
                                 ("material-plan", att.get("material-plan"), False)):
        if not path and not required:
            continue
        try:
            data = _read_bytes_capped(path)
        except _DeliverInputTooLarge as e:
            return too_large(role, e)
        except OSError as e:
            return fail("E_DELIVER_INPUT_MISMATCH",
                        "detail=source_unreadable：role=%s 最终读失败（%s）"
                        % (role, _oserr_brief(e)), 1)
        ent = (rep.get("inputs") or {}).get(role) or {}
        h = hashlib.sha256(data).hexdigest()
        n = len(data)
        if ent.get("sha256") != h or ent.get("bytes") != n:
            return fail("E_DELIVER_INPUT_MISMATCH",
                        "detail=source_changed：role=%s 初核后源件被改写"
                        "（报告=%s/%r 最终读=%s/%d）"
                        % (role, str(ent.get("sha256"))[:16], ent.get("bytes"),
                           h[:16], n), 1)
        held[role] = data
    # C06：锁里写的 draft 名、确认来源名，必须在交付位保持可解析；不静默拍扁。
    if att.get("draft-lock"):
        try:
            # 4B-2 补件：解析 held 里的锁字节（与交付位同一份）；不再从磁盘读锁——否则
            # 初核后改盘可让 C06 用新锁过检、交付位却写旧锁（held 缺键时 KeyError 走本分支，fail-closed）。
            lock_obj = json.loads(held["draft-lock"].decode("utf-8"))
        except Exception as e:
            return fail("E_DELIVER_LOCK_READ", "draft-lock 读取失败：" + str(e), 1)
        lp = lock_obj.get("path") if isinstance(lock_obj, dict) else None
        if isinstance(lp, str) and lp.strip():
            if os.path.basename(lp) != os.path.basename(att.get("draft") or ""):
                return fail("E_DELIVER_LOCK_PATH",
                            "锁内 path=%r 与交付 draft=%r basename 不一致"
                            % (lp, os.path.basename(att.get("draft") or "")), 1)
        c = lock_obj.get("confirmation") if isinstance(lock_obj, dict) else None
        if isinstance(c, dict):
            src = c.get("source")
            if _confirm_source_has_dir(src):
                return fail("E_DELIVER_CONFIRM_SUBDIR",
                            "锁内 confirmation.source=%r 带目录或绝对路径；交付位会拍扁断链，"
                            "请改成锁同目录的裸文件名" % (src,), 1)
            if not att.get("confirmation"):
                return fail("E_DELIVER_CONFIRM_MISSING",
                            "锁引用了 confirmation.source=%s，但 deliver 未传 --confirm" % src, 1)
            if os.path.basename(att["confirmation"]) != os.path.basename(src):
                return fail("E_DELIVER_CONFIRM_NAME",
                            "锁内 confirmation.source=%r 与交付 confirm=%r 文件名不一致"
                            % (src, os.path.basename(att["confirmation"])), 1)
    elif att.get("confirmation"):
        return fail("E_DELIVER_CONFIRM_UNUSED",
                    "传了 --confirm 但没传 --draft-lock；确认来源无锁可挂", 1)
    nat = rep.get("natural_height")
    if not isinstance(nat, int):
        return fail("E_PAIR_MISMATCH", "gate-report 缺 natural_height，算不出 slack", 1)
    slack = canvas["height"] - nat
    if slack < 0:
        return fail("E_PAIR_MISMATCH",
                    "slack 为负（natural %d > canvas %d）" % (nat, canvas["height"]), 1)
    # P0-01（217 刀一）：上界拒收——报告自称的 slack 超过报告声明的 slack_max，
    # 不可能是当前上限下的 gate 绿报告（自洽伪绿），rev／staging／写入之前拒。
    slack_max_rep = _sm if _sm is not None else 100
    if slack > slack_max_rep:
        return fail("E_PAIR_MISMATCH",
                    "slack 超上限（natural %d、canvas %d、slack %d > slack_max %d）："
                    "该报告不可能由当前上限下的 gate 判绿，拒收" %
                    (nat, canvas["height"], slack, slack_max_rep))
    # 219：两闸插在任何目录写入之前（rev 扫描／staging 之前）——闸 B 判词自洽
    # （毫秒级、不启 Edge）；闸 A 同进程重跑 gate 并比对 verdict_digest。
    _rv = _deliver_recheck_verdict(rep, rep_raw, html, png, pair_src, canvas, tpl,
                                   lang, slack_max, att.get("draft"),
                                   att.get("draft-lock"), att.get("terms"),
                                   att.get("material-plan"), no_recheck)
    if not _rv.get("ok"):
        return fail(_rv["code"], _rv["msg"], _rv.get("rc", 2))
    try:
        revs = [int(m.group(1)) for m in
                (re.match(r"^%s_rev(\d+)$" % re.escape(name), d) for d in os.listdir(to_abs))
                if m]
    except OSError as e:
        # P2-09：--to 连列都列不了（只读到拒读）同属「不可写」族，不许 Traceback 兜底
        return fail("E_DELIVER_UNWRITABLE", "--to 目录读不了：%s" % _oserr_brief(e))
    if rev is not None:
        try:
            rev = int(rev)
        except (TypeError, ValueError):
            print(json.dumps({"ok": False, "error": "--rev 必须是正整数"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        if rev <= 0:
            print(json.dumps({"ok": False, "error": "--rev 必须是正整数"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        if rev in revs:
            return fail("E_DELIVER_EXISTS", "目标已存在：%s_rev%d" % (name, rev))
        new_rev = rev
    else:
        new_rev = (max(revs) + 1) if revs else 1
    # T2-02／A2：new_rev 已定、dest／staging 未拼之前清扫历史孤儿——
    # 孤儿名正好等于 new_rev 是最常见的死局，必须在这里自愈。
    swept_staging = _sweep_orphan_staging(to_abs, name, revs, new_rev)
    dest = os.path.join(to_abs, "%s_rev%d" % (name, new_rev))
    staging = os.path.join(to_abs, ".%s_rev%d.tmp" % (name, new_rev))
    if os.path.exists(dest) or os.path.exists(staging):
        try:
            _staging_age = time.time() - os.path.getmtime(staging)
        except OSError:
            _staging_age = -1
        return fail("E_DELIVER_EXISTS",
                    "目标位或暂存位已存在：目标 %s（存在=%s）；暂存 %s"
                    "（存在=%s，%.0f 秒前创建）——若暂存位存在且确认无其它进程在写，"
                    "手工删除该目录后重试"
                    % (dest, os.path.exists(dest), staging,
                       os.path.exists(staging), _staging_age))
    try:
        os.makedirs(staging)
    except OSError as e:
        # P2-09：建暂存失败先分「并发撞车」与「真不可写」。撞车（EEXIST，或目标位／暂存位
        # 此刻已被对面占着）统一报 EXISTS——不许被「暂存建不了」掩盖成 UNWRITABLE；
        # 确认不是撞车（--to 只读、盘满、非法名）才落 UNWRITABLE。报错只带暂存目录名。
        if _deliver_collision(e, (dest, staging)):
            return fail("E_DELIVER_EXISTS",
                        "目标或暂存已被并发进程占用：%s_rev%d" % (name, new_rev))
        return fail("E_DELIVER_UNWRITABLE", "暂存目录建不了：%s（%s）"
                    % (os.path.basename(staging), _oserr_brief(e)))
    artifacts = [("html", html, os.path.basename(html)),
                 ("png", png, os.path.basename(png)),
                 ("pair", pair_src, "pair.json"),
                 ("gate-report", report_json, "gate-report.json")]
    for role in ("draft", "terms", "draft-lock", "confirmation", "material-plan"):
        if role in att:
            artifacts.append((role, att[role], os.path.basename(att[role])))
    # P0-03.2：交付位文件名大小写折叠后必须唯一（Windows 大小写别名也算重名）
    keys = [_win_name_key(x[2]) for x in artifacts]
    if len(set(keys)) != len(keys):
        _rmtree(staging)
        return fail("E_DELIVER_DUPLICATE_NAME",
                    "交付件重名（大小写折叠后相同）：%s" % "／".join(x[2] for x in artifacts))
    owner_path = staging + ".owner"
    # 222 刀4：owner 写前守卫——可预测名若被预建成包内件硬链接，截断 open 会写穿。
    if _same_entity_in_package(owner_path):
        _rmtree(staging)
        return fail("E_WRITE_HARDLINK",
                    "detail=staging_owner：暂存标记路径与包内件同实体（硬链接别名），拒写")
    # 226 TOCTOU：改 mkstemp 随机名＋os.replace 原子落位——检查后目标若被换成
    # 包内件硬链接，replace 只换目录项、不打开目标 inode，不会截断包内件。
    owner_tmp = None
    try:
        fd, owner_tmp = tempfile.mkstemp(prefix=".paperflow-owner-",
                                         dir=os.path.dirname(os.path.abspath(owner_path)))
        with io.open(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(str(os.getpid()))
        os.replace(owner_tmp, owner_path)
        owner_tmp = None
    except OSError as e:
        if owner_tmp:
            try:
                os.remove(owner_tmp)
            except OSError:
                pass
        _rmtree(staging)
        try:
            os.remove(owner_path)
        except OSError:
            pass
        return fail("E_DELIVER_UNWRITABLE", "暂存标记写不了：%s（%s）"
                    % (os.path.basename(owner_path), _oserr_brief(e)))
    files = []
    try:
        # 4B-2 O-5：不再从源件复制——写的是初核后持有的那份字节；写完回读对期望。
        for role, src, dst_name in artifacts:
            dstp = os.path.join(staging, dst_name)
            if role not in held:
                raise RuntimeError("已持有件缺 role：" + role)
            data = held[role]
            expect = (hashlib.sha256(data).hexdigest(), len(data))
            try:
                io.open(dstp, "wb").write(data)
            except OSError as e:
                _rmtree(staging)
                if _is_unwritable_oserr(e):
                    return fail("E_DELIVER_UNWRITABLE",
                                "写交付件失败：%s（%s）" % (dst_name, _oserr_brief(e)), 1)
                raise RuntimeError("写交付件失败：%s：%s" % (dst_name, e))
            dh, db = _sha_file(dstp)
            if (dh, db) != expect:
                raise RuntimeError("回读哈希不符：" + dst_name)
            files.append({"role": role, "path": dst_name, "bytes": db,
                          "sha256": dh, "sha256_16": dh[:16]})
        sums = ["%s  %s" % (f["sha256"], f["path"])
                for f in sorted(files, key=lambda x: x["path"])]
        io.open(os.path.join(staging, "SHA256SUMS.txt"), "w",
                encoding="utf-8", newline="\n").write("\n".join(sums) + "\n")
        gate_summary = {"ok": rep.get("ok"), "fails": rep.get("fails") or [],
                        "natural_height": nat, "slack": slack,
                        "slack_max": rep.get("slack_max", 100),
                        "draft_checked": bool((rep.get("draft") or {}).get("checked")),
                        "terms_checked": bool((rep.get("terms") or {}).get("checked"))}
        delivered_roles = [f["role"] for f in files]
        not_delivered = [r for r in ("draft", "terms", "draft-lock", "confirmation",
                                     "material-plan")
                         if r not in delivered_roles]
        dobj = {"schema": DELIVERY_SCHEMA, "name": name, "rev": new_rev,
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "package_version": _package_version(),
                "template": tpl, "canvas": canvas, "lang": _rv["eff_lang"],
                "gate": gate_summary,
                "report_sha256": _rv["report_sha256"],
                "verdict_digest": _rv["verdict_digest"],
                "recheck": _rv["recheck"],
                "files": files, "not_delivered": not_delivered}
        if redact:
            dobj = _redact_report(dobj, _resolve_workdir(None))
        io.open(os.path.join(staging, "delivery.json"), "w", encoding="utf-8",
                newline="\n").write(json.dumps(dobj, ensure_ascii=False, indent=2) + "\n")
        io.open(os.path.join(staging, "delivery-report.md"), "w", encoding="utf-8",
                newline="\n").write(_delivery_md(dobj, rep, dest, html_text=html_text))
        # P0-03.3：控制件写完、rename 前，按暂存目录实物复算 files[] 并重建 SUMS 对拍——
        # 落位途中任何覆盖／串写都在这里露馅，不许带着不符报 success。
        for f in files:
            try:
                h2, n2 = _sha_file(os.path.join(staging, f["path"]))
            except OSError as e:
                raise RuntimeError("落位件读不出：%s（%s）" % (f["path"], e))
            if (h2, n2) != (f["sha256"], f["bytes"]):
                raise RuntimeError("落位复算不符：%s（清单 %s/%d，实物 %s/%d）"
                                   % (f["path"], f["sha256"][:16], f["bytes"], h2[:16], n2))
        rebuilt = "\n".join("%s  %s" % (f["sha256"], f["path"])
                            for f in sorted(files, key=lambda x: x["path"])) + "\n"
        if io.open(os.path.join(staging, "SHA256SUMS.txt"), encoding="utf-8").read() != rebuilt:
            raise RuntimeError("SHA256SUMS.txt 落位复算不符")
        # C27：SUMS 再按行解析一遍，逐行对 staging 实物重算——不只看文件字符串相同。
        sums_bad, sums_ok = _sums_check(staging, files)
        if sums_bad or sums_ok != len(files):
            raise RuntimeError("SHA256SUMS.txt 落位解析复算不符：%s"
                               % ("; ".join(sums_bad)
                                  or "verified %d/%d" % (sums_ok, len(files))))
        listed = set(keys) | set(_win_name_key(x) for x in DELIVERY_CONTROL_FILES)
        extra = sorted(n for n in os.listdir(staging) if _win_name_key(n) not in listed)
        if extra:
            raise RuntimeError("交付位出现清单外文件：%s" % "、".join(extra))
        try:
            os.rename(staging, dest)
        except OSError as e:
            # P2-09：提交失败先判撞车——Windows 对已存在目录报 FileExistsError，POSIX 报
            # ENOTEMPTY；按目标位实物判，两个平台的并发撞车都落 EXISTS，其余照旧 SUMS。
            _rmtree(staging)
            if _deliver_collision(e, (dest,)):
                return fail("E_DELIVER_EXISTS", "目标已存在（竞态）：%s_rev%d" % (name, new_rev))
            return fail("E_DELIVER_SUMS", "写交付件失败：" + str(e))
    except RuntimeError as e:
        _rmtree(staging)
        return fail("E_DELIVER_COPY", str(e), 1)
    except OSError as e:
        _rmtree(staging)
        return fail("E_DELIVER_SUMS", "写交付件失败：" + str(e))
    finally:
        if os.path.exists(staging):
            _rmtree(staging)
        try:
            if os.path.exists(owner_path):
                os.remove(owner_path)
        except OSError:
            pass
    result = {"ok": True, "postwrite_verified": True, "delivery": dest,
              "delivery_json": os.path.join(dest, "delivery.json"),
              "name": name, "rev": new_rev,
              "files": [{"role": f["role"], "path": f["path"], "bytes": f["bytes"],
                         "sha256_16": f["sha256_16"]} for f in files],
              "swept_staging": swept_staging,
              "not_delivered": not_delivered}
    if redact:
        result = _redact_report(result, _resolve_workdir(None))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not redact:
        print("[info] 交付目录：%s" % dest, file=sys.stderr)
        print("[info] 复核：py -B paperflow.py report \"%s\" --verify"
              % os.path.join(dest, "delivery.json"), file=sys.stderr)
    return 0


def _delivery_files_check(dobj):
    """P0-02：先核 delivery.json 的 files[] 本身——非空数组、role 合法且不重复、
    必备 role 齐、path 是裸文件名且不越界／不撞控制件名、文件名折叠后唯一。
    返回问题串列表（空＝合法）。"""
    files = dobj.get("files")
    if not isinstance(files, list) or not files:
        return ["files 必须是非空数组（实为 %s）"
                % ("空数组" if isinstance(files, list) else type(files).__name__)]
    bad = []
    seen_role, seen_key = {}, {}
    for i, f in enumerate(files):
        if not isinstance(f, dict):
            bad.append("files[%d] 不是对象" % i)
            continue
        role, path = f.get("role"), f.get("path")
        if role not in DELIVERY_REQUIRED_ROLES and role not in DELIVERY_OPTIONAL_ROLES:
            bad.append("files[%d] role 非法：%r" % (i, role))
        elif role in seen_role:
            bad.append("role 重复：%s（files[%d] 与 files[%d]）" % (role, seen_role[role], i))
        else:
            seen_role[role] = i
        if not isinstance(path, str) or not path.strip():
            bad.append("files[%d] path 为空" % i)
            continue
        if not _safe_rel_name(path):
            bad.append("files[%d] path 必须是裸文件名，不许绝对路径／带目录／..（实为 %r）" % (i, path))
            continue
        key = _win_name_key(path)
        if not key:
            bad.append("files[%d] path 折叠后为空：%r" % (i, path))
            continue
        if path != path.rstrip(" ."):
            bad.append("files[%d] path 带尾随点／空格（Windows 会折叠成别名）：%r" % (i, path))
        if key in ("delivery.json", "sha256sums.txt", "delivery-report.md"):
            bad.append("files[%d] path=%r 是交付控制件名，不能充当交付件" % (i, path))
        if key in seen_key:
            bad.append("path 重名（大小写／尾随点别名折叠后相同）：%s 与 %s"
                       % (files[seen_key[key]].get("path"), path))
        else:
            seen_key[key] = i
    for role in DELIVERY_REQUIRED_ROLES:
        if role not in seen_role:
            bad.append("缺必备 role：%s" % role)
    return bad


def _report_text_lists_check(rep):
    """A-7：gate-report 的 not_checked／notes 必须是字符串数组——否则 _delivery_md 的
    join 会把字符串逐字拆开。返回问题串列表（空＝合法）。"""
    bad = []
    for key in ("not_checked", "notes"):
        v = rep.get(key)
        if v is None:
            continue
        if not isinstance(v, list) or any(not isinstance(x, str) for x in v):
            bad.append("%s 必须是字符串数组" % key)
    return bad


def _delivery_field_check(dobj):
    """P2-08：外来 delivery.json 的字段校验——命令生成前把不可信值全部挡掉。

    只报字段名与规则，不回显载荷；返回问题串列表（空＝合法）。"""
    bad = []
    name = dobj.get("name")
    if not isinstance(name, str) or not _SLUG_RE.match(name):
        bad.append("name 必须是 ASCII slug（字母数字开头，仅 . _ -）")
    rev = dobj.get("rev")
    if isinstance(rev, bool) or not isinstance(rev, int) or rev < 1:
        bad.append("rev 必须是正整数且非 bool")
    if not isinstance(dobj.get("gate"), dict):
        bad.append("gate 必须是对象")
    else:
        sm = dobj["gate"].get("slack_max")
        if sm is not None and (isinstance(sm, bool) or not isinstance(sm, int) or sm < 0):
            bad.append("gate.slack_max 必须是非负整数且非 bool")
    if "template" in dobj and dobj.get("template") is not None:
        tpl = dobj.get("template")
        if not isinstance(tpl, str) or tpl not in TEMPLATE_CANVAS:
            bad.append("template 必须在官方模板白名单内")
    if "lang" in dobj and dobj.get("lang") is not None:
        if dobj.get("lang") not in ("cn", "en"):
            bad.append("lang 只允许 cn／en")
    if "canvas" in dobj and dobj.get("canvas") is not None:
        c = dobj.get("canvas")
        if not isinstance(c, dict):
            bad.append("canvas 必须是对象")
        else:
            for k in ("width", "height"):
                v = c.get(k)
                if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
                    bad.append("canvas.%s 必须是正整数且非 bool" % k)
    files = dobj.get("files")
    if isinstance(files, list):
        for i, f in enumerate(files):
            if isinstance(f, dict):
                b = f.get("bytes")
                if isinstance(b, bool) or not isinstance(b, int) or b < 0:
                    bad.append("files[%d].bytes 必须是非负整数且非 bool" % i)
    nd = dobj.get("not_delivered")
    if nd is not None and (not isinstance(nd, list)
                           or any(not isinstance(x, str) for x in nd)):
        bad.append("not_delivered 必须是字符串数组")
    # 219：新字段只在存在时校验；旧格式 delivery.json（无三字段）仍合法。
    rs = dobj.get("report_sha256")
    if rs is not None and (not isinstance(rs, str)
                           or not re.match(r"^[0-9a-f]{64}$", rs)):
        bad.append("report_sha256 必须是 64 位小写 hex 字符串")
    vd = dobj.get("verdict_digest")
    if vd is not None and (not isinstance(vd, str)
                           or not re.match(r"^[0-9a-f]{64}$", vd)):
        bad.append("verdict_digest 必须是 64 位小写 hex 字符串")
    rcj = dobj.get("recheck")
    if rcj is not None:
        if not isinstance(rcj, dict):
            bad.append("recheck 必须是对象")
        else:
            for key in ("ok", "skipped", "edge_version_drift"):
                if not isinstance(rcj.get(key), bool):
                    bad.append("recheck.%s 必须是布尔" % key)
            d = rcj.get("digest")
            if d is not None and (not isinstance(d, str)
                                  or not re.match(r"^[0-9a-f]{64}$", d)):
                bad.append("recheck.digest 必须是 64 位小写 hex 字符串或 null")
            em = rcj.get("elapsed_ms")
            if isinstance(em, bool) or not isinstance(em, int) or em < 0:
                bad.append("recheck.elapsed_ms 必须是非负整数且非 bool")
            if rcj.get("lang_source") not in ("cli", "pair"):
                bad.append("recheck.lang_source 只允许 cli／pair")
            sm2 = rcj.get("slack_max")
            if isinstance(sm2, bool) or not isinstance(sm2, int) or sm2 < 0:
                bad.append("recheck.slack_max 必须是非负整数且非 bool")
            if rcj.get("slack_max_source") not in ("cli", "default"):
                bad.append("recheck.slack_max_source 只允许 cli／default")
            for key in ("edge_version_submitted", "edge_version_recheck"):
                v = rcj.get(key)
                if v is not None and not isinstance(v, str):
                    bad.append("recheck.%s 必须是字符串或 null" % key)
    return bad


def _sums_check(base, files, limit=None):
    """C12：SHA256SUMS.txt 与 files[] 对拍，逐行重算实物哈希。
    每行必须『64 hex＋两空格＋裸文件名』；path 集合与 files[].path 完全一致；
    不许空行／重复／绝对路径／带目录／..；每行哈希须同时等于 files[] 记录与实物复算。
    返回 (bad_sums 列表, verified_sums 行数)。"""
    sp = os.path.join(base, "SHA256SUMS.txt")
    if not os.path.isfile(sp):
        return ["SHA256SUMS.txt 缺失"], 0
    try:
        if limit is None:
            sums_text = io.open(sp, encoding="utf-8").read()
        else:
            sums_text = _read_bytes_capped(
                sp, limit, role="SHA256SUMS").decode("utf-8")
    except _DeliverInputTooLarge:
        raise
    except (OSError, UnicodeDecodeError) as e:
        return ["SHA256SUMS.txt 读取失败：%s（%s）" % (type(e).__name__, e)], 0
    want = dict((f.get("path"), f) for f in files if isinstance(f, dict))
    sums = {}
    bad = []
    for ln, line in enumerate(sums_text.splitlines(), 1):
        if not line.strip():
            bad.append("SHA256SUMS.txt 第 %d 行是空行" % ln)
            continue
        m = re.match(r"^([0-9a-fA-F]{64})  (.+)$", line)
        if not m:
            bad.append("SHA256SUMS.txt 第 %d 行不是『64 hex＋两空格＋路径』" % ln)
            continue
        h, p = m.group(1).lower(), m.group(2)
        if not _safe_rel_name(p):
            bad.append("SHA256SUMS.txt 第 %d 行路径非法（须裸文件名）：%r" % (ln, p))
            continue
        if p in sums:
            bad.append("SHA256SUMS.txt 重复行：%s" % p)
            continue
        sums[p] = h
    for p in sorted(set(want) - set(sums)):
        bad.append("SHA256SUMS.txt 缺行：%s" % p)
    for p in sorted(set(sums) - set(want)):
        bad.append("SHA256SUMS.txt 多行：%s" % p)
    n = 0
    for p in sorted(set(sums) & set(want)):
        if sums[p] != str(want[p].get("sha256") or "").lower():
            bad.append("SHA256SUMS.txt 哈希与 delivery.json 不符：%s" % p)
            continue
        fp = os.path.join(base, p)
        if not os.path.isfile(fp):
            bad.append("SHA256SUMS.txt 指的文件缺失：%s" % p)
            continue
        try:
            if limit is None:
                h, _nb = _sha_file(fp)
            else:
                h, _nb = _sha_file_capped(
                    fp, limit, role=want[p].get("role"))
        except _DeliverInputTooLarge:
            raise
        except OSError as e:
            bad.append("SHA256SUMS.txt 指的文件读取失败：%s（%s）" % (p, e))
            continue
        if h != sums[p]:
            bad.append("SHA256SUMS.txt 哈希与实物不符：%s" % p)
            continue
        n += 1
    return bad, n


def _delivered_verdict_digest(dobj, base):
    """219 §7：重算交付位内 gate-report.json 的 canonical digest。
    不可算（缺件／旧格式／字段不可读）返回 None，交现有校验兜底。"""
    rep = None
    for f in dobj.get("files") or []:
        if isinstance(f, dict) and f.get("role") == "gate-report" \
                and isinstance(f.get("path"), str):
            p = os.path.join(base, f["path"])
            if os.path.isfile(p):
                try:
                    raw = _read_bytes_capped(p, role="gate-report")
                    rep = json.loads(raw.decode("utf-8"))
                except _DeliverInputTooLarge:
                    raise
                except (OSError, UnicodeDecodeError, ValueError):
                    return None
            break
    if not isinstance(rep, dict):
        return None
    rcj = dobj.get("recheck") or {}
    eff = rcj.get("slack_max")
    if isinstance(eff, bool) or not isinstance(eff, int) or eff < 0:
        eff = (dobj.get("gate") or {}).get("slack_max")
    if isinstance(eff, bool) or not isinstance(eff, int) or eff < 0:
        return None
    c = dobj.get("canvas")
    if not isinstance(c, dict) or isinstance(c.get("width"), bool) \
            or not isinstance(c.get("width"), int) or isinstance(c.get("height"), bool) \
            or not isinstance(c.get("height"), int):
        return None
    # inputs 取 delivery.json files[] 记录的交付时实算哈希（不是当前磁盘值）：
    # 这样「产物被换」仍由既有逐件哈希链报 E_DELIVER_COPY，digest 只盯
    # gate-report 判词本身（219 §7 的 N11 语义；不抢既有码的判位）。
    shas = {}
    for role in ("html", "png", "pair"):
        ent = None
        for f in dobj.get("files") or []:
            if isinstance(f, dict) and f.get("role") == role:
                ent = f
                break
        h = (ent or {}).get("sha256")
        if not isinstance(h, str) or not re.match(r"^[0-9a-f]{64}$", h):
            return None
        shas[role] = h
    dg, _ = _verdict_digest(rep, eff, [c["width"], c["height"]], shas)
    return dg


def report_main(json_path, out=None, redact=False, verify_files=False):
    """0.4.4：从 delivery.json 重生成交付单；--verify 只复核不写。
    P0-02：files[] 先过结构关（非空／role 齐且不重复／裸文件名），
    --verify 再逐件复算哈希并同核 SHA256SUMS.txt。"""

    # #33 刀 F：本函数 stderr 失败对象统一出口——redact=True 时过 _redact_report 再打印（样板＝刀 M 的 _emit_fail）
    def _emit_fail(obj):
        if redact:
            obj = _redact_report(obj, _workdir_path(None))
        print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
    def too_large(role, e):
        role = role or getattr(e, "role", None) or "unknown"
        _emit_fail({"ok": False,
                    "error": "E_DELIVER_INPUT_TOO_LARGE detail=single_file role=%s "
                             "单件超过上限（读到 %d B，上限 %d B＝%.1f MiB）"
                             % (role, e.n, e.limit, e.limit / (1024.0 * 1024.0))})
        return 2
    if not json_path or not os.path.isfile(json_path):
        _emit_fail({"ok": False, "error": "E_DELIVER_SOURCE_MISSING report 需要 delivery.json"})
        return 2
    try:
        dj_raw = _read_bytes_capped(json_path, role="delivery.json")
        dobj = json.loads(dj_raw.decode("utf-8"))
    except _DeliverInputTooLarge as e:
        return too_large("delivery.json", e)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        _emit_fail({"ok": False,
                    "error": "E_DELIVER_SOURCE_MISSING delivery.json 读取失败：" + str(e)})
        return 2
    if not isinstance(dobj, dict) or dobj.get("schema") != DELIVERY_SCHEMA:
        _emit_fail({"ok": False, "error": "E_DELIVER_SOURCE_MISSING delivery.json schema 不符"})
        return 2
    if verify_files and out:
        _emit_fail({"ok": False,
                          "error": "E_DELIVER_UNWRITABLE report --verify 为只读，不能与 --out 同用"})
        return 2
    field_bad = _delivery_field_check(dobj)
    if field_bad:
        _emit_fail({"ok": False,
                          "error": "E_DELIVER_FIELD_INVALID delivery.json 字段非法："
                                   + "；".join(field_bad)})
        return 1
    base = os.path.dirname(os.path.abspath(json_path))
    bad = _delivery_files_check(dobj)
    if bad:
        _emit_fail({"ok": False,
                          "error": "E_DELIVER_COPY delivery.json 的 files[] 非法：" + "; ".join(bad),
                          "bad_files": bad, "bad_sums": []})
        return 1
    files = dobj["files"]
    # 219 §7：--verify 先复算交付位 gate-report 的判词 digest（抓交付后换报告）。
    # 排在逐件哈希之前：N11 只改一字节时先报 ALTERED，而不是被 files[] 哈希掩成 COPY。
    verify_warnings = []
    if verify_files and isinstance(dobj.get("verdict_digest"), str):
        try:
            _dg_now = _delivered_verdict_digest(dobj, base)
        except _DeliverInputTooLarge as e:
            return too_large("gate-report", e)
        if _dg_now is not None and _dg_now != dobj["verdict_digest"]:
            _emit_fail({"ok": False,
                              "error": "E_DELIVER_VERDICT_ALTERED 交付位 gate-report "
                                       "的判词 digest 与 delivery.json 记录不符（交付后被改）"})
            return 2
    if verify_files and (dobj.get("recheck") or {}).get("skipped") is True:
        # 219 §5／§7：--no-recheck 件复验时 rc=0，但带显著告警。
        verify_warnings.append("W_DELIVER_RECHECK_SKIPPED")
    if out:
        def _norm(p):
            return os.path.normcase(os.path.realpath(os.path.abspath(p)))
        protected = [json_path, os.path.join(base, "SHA256SUMS.txt"),
                     os.path.join(base, "gate-report.json")]
        protected += [os.path.join(base, f["path"]) for f in files]
        hit = _norm(out) in set(_norm(p) for p in protected)
        if not hit and os.path.exists(out):
            for p in protected:
                try:
                    if os.path.exists(p) and os.path.samefile(out, p):
                        hit = True
                        break
                except OSError:
                    pass
        if hit:
            _emit_fail({"ok": False,
                              "error": "E_DELIVER_UNWRITABLE 拒绝覆盖受保护件：" + os.path.basename(out)})
            return 2
    bad_files = []
    file_paths = {}
    verified = 0
    for f in files:
        p = os.path.join(base, f["path"])
        file_paths[f["role"]] = p
        if not os.path.isfile(p):
            bad_files.append("%s 缺失" % f["path"])
            continue
        try:
            h, n = _sha_file_capped(p, role=f["role"])
        except _DeliverInputTooLarge as e:
            return too_large(f["role"], e)
        except OSError as e:
            bad_files.append("%s 读取失败：%s" % (f["path"], e))
            continue
        if h != f.get("sha256") or n != f.get("bytes"):
            bad_files.append("%s 哈希/字节不符" % f["path"])
            continue
        verified += 1
    lock_checked = False
    confirmation_checked = False
    if verify_files and all(r in file_paths for r in ("draft", "draft-lock")):
        try:
            lock_raw = _read_bytes_capped(file_paths["draft-lock"], role="draft-lock")
            lock_obj = json.loads(lock_raw.decode("utf-8"))
        except _DeliverInputTooLarge as e:
            return too_large("draft-lock", e)
        except (OSError, UnicodeDecodeError, ValueError) as e:
            bad_files.append("draft-lock 读取失败：%s" % e)
        else:
            lp = lock_obj.get("path") if isinstance(lock_obj, dict) else None
            if isinstance(lp, str) and lp.strip():
                if os.path.basename(lp) != os.path.basename(file_paths["draft"]):
                    bad_files.append("锁内 path=%r 与交付 draft=%r 不一致"
                                     % (lp, os.path.basename(file_paths["draft"])))
            _lf, lerr = _draft_lock_check(file_paths["draft-lock"], file_paths["draft"])
            if lerr:
                bad_files.append("draft-lock 断链：%s" % lerr)
            else:
                lock_checked = True
                c = lock_obj.get("confirmation") if isinstance(lock_obj, dict) else None
                if isinstance(c, dict):
                    src = c.get("source")
                    cp = file_paths.get("confirmation")
                    if _confirm_source_has_dir(src):
                        bad_files.append("confirmation.source=%r 带目录，交付位会断链" % (src,))
                    elif not cp:
                        bad_files.append("锁引用 confirmation.source=%s，但交付位没交 confirmation" % src)
                    elif os.path.basename(src) != os.path.basename(cp):
                        bad_files.append("锁内 confirmation.source=%r 与交付 confirmation=%r 不一致"
                                         % (src, os.path.basename(cp)))
                    else:
                        confirmation_checked = True
    verified_sums = 0
    bad_sums = []
    if verify_files:
        try:
            sums_bad, verified_sums = _sums_check(
                base, files, limit=DELIVER_MAX_SINGLE_BYTES)
        except _DeliverInputTooLarge as e:
            return too_large(e.role, e)
        bad_sums.extend(sums_bad)
        if verified <= 0:
            bad_files.append("没有复核到任何交付件")
    if bad_files or (verify_files and bad_sums):
        _emit_fail({"ok": False,
                          "error": "E_DELIVER_COPY " + "; ".join(bad_files + bad_sums),
                          "bad_files": bad_files, "bad_sums": bad_sums})
        return 1
    if not out:
        if verify_files:
            print(json.dumps({"ok": True, "verified": verified,
                              "verified_files": verified, "verified_sums": verified_sums,
                              "bad_files": [], "bad_sums": [],
                              "verified_lock": lock_checked,
                              "verified_confirmation": confirmation_checked,
                              "warnings": verify_warnings,
                              "name": dobj.get("name"), "rev": dobj.get("rev")},
                             ensure_ascii=False, indent=2))
            return 0
        _emit_fail({"ok": False, "error": "report 需要 --out 或 --verify"})
        return 2
    greport = os.path.join(base, "gate-report.json")
    if not os.path.isfile(greport):
        _emit_fail({"ok": False, "error": "E_DELIVER_SOURCE_MISSING 缺 gate-report.json"})
        return 2
    try:
        greport_raw = _read_bytes_capped(greport, role="gate-report")
        rep = json.loads(greport_raw.decode("utf-8"))
    except _DeliverInputTooLarge as e:
        return too_large("gate-report", e)
    except UnicodeDecodeError as e:
        _emit_fail({"ok": False,
                          "error": "E_DELIVER_SOURCE_MISSING detail=gate_report_encoding："
                                   "gate-report.json 不是 UTF-8（%s）" % e})
        return 2
    except (OSError, ValueError) as e:
        _emit_fail({"ok": False,
                          "error": "E_DELIVER_SOURCE_MISSING detail=gate_report_parse："
                                   "gate-report.json 解析失败（%s）" % e})
        return 2
    if not isinstance(rep, dict):
        _emit_fail({"ok": False,
                          "error": "E_DELIVER_SOURCE_MISSING detail=gate_report_shape："
                                   "gate-report.json 顶层不是对象"})
        return 2
    _bad_fields = _report_text_lists_check(rep)
    if _bad_fields:
        _emit_fail({"ok": False,
                          "error": "E_DELIVER_INPUT_NOT_CHECKED " + "；".join(_bad_fields)})
        return 1
    md = _delivery_md(dobj, rep, base)
    # 229 R-2：report --out 落点归一后在包目录内（含 junction／符号链接别名）→ 拒写。
    if _path_in_package(out):
        _emit_fail({"ok": False,
                          "error": "E_WRITE_IN_PACKAGE detail=report_out：报告输出路径"
                                   "归一后在包目录内（junction／符号链接别名），拒写"})
        return 2
    # 222 刀3：report --out 写前守卫——目标若是包内件硬链接，截断 open 会写穿。
    if _same_entity_in_package(out):
        _emit_fail({"ok": False,
                          "error": "E_WRITE_HARDLINK detail=report_out：报告输出路径"
                                   "与包内件同实体（硬链接别名），拒写"})
        return 2
    # 同目录 mkstemp→replace 原子提交（可预测名不再直接 open("w")）。
    tmp_w = None
    try:
        fd_w, tmp_w = tempfile.mkstemp(prefix=".paperflow-report-md-",
                                       suffix=".tmp",
                                       dir=os.path.dirname(os.path.abspath(out)) or ".")
        with os.fdopen(fd_w, "w", encoding="utf-8", newline="\n") as f:
            f.write(md)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_w, out)
        tmp_w = None
    except OSError as e:
        _emit_fail({"ok": False, "error": "E_DELIVER_UNWRITABLE 报告写不了：" + str(e)})
        return 2
    finally:
        if tmp_w:
            try:
                os.remove(tmp_w)
            except OSError:
                pass
    result = {"ok": True, "report": out, "name": dobj.get("name"), "rev": dobj.get("rev")}
    if redact:
        result = _redact_report(result, _resolve_workdir(None))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


# ══ 178 单（S13）：只读 png-meta 命令 ══════════════════════════════════════
# 不启动 Edge、不写 PNG、不建目录（--redact 用 _workdir_path 只算路径，不调
# _resolve_workdir）。一次读进内存，标准库 struct＋zlib 切块；Pillow 仅辅 eXIf，
# 缺失不阻断诊断（177 R11）。verdict 三态：clean／stamped／suspicious。
_PNG_META_KNOWN = frozenset((
    "IHDR", "PLTE", "IDAT", "IEND", "tRNS", "gAMA", "cHRM", "sRGB", "iCCP",
    "sBIT", "tEXt", "zTXt", "iTXt", "eXIf", "bKGD", "hIST", "pHYs", "sPLT",
    "tIME", "sTER", "oFFs", "pCAL", "sCAL", "acTL", "fcTL", "fdAT"))


def _png_meta_fail(code, detail, redact=False):
    """S13 png-meta 失败出口。#33 刀 E：redact=True 时失败对象过 _redact_report；
    png-meta 无 workdir 参数，粒度＝<path>/文件名（不会出现 <workdir>）。"""
    err = {"ok": False, "error": "%s：%s" % (code, detail)}
    if redact:
        err = _redact_report(err, _workdir_path(None))
    print(json.dumps(err, ensure_ascii=False), file=sys.stderr)
    return 2


def _png_meta_keyword_err(ctype, kw_b):
    """S13 §3.3：keyword 1–79 字节、不含 \\0，违例进 E_PNG_META_BAD_TEXT。"""
    if len(kw_b) < 1 or len(kw_b) > 79:
        return "%s keyword 长度 %d 越界（规范 1–79 字节）" % (ctype, len(kw_b))
    return None


def _png_meta_text_chunk(ctype, cdata):
    """S13 §3.3：文本块解码——tEXt/zTXt **latin1**、iTXt **UTF-8**；
    zTXt/iTXt 的压缩段 zlib 解压；comp_flag∈{0,1}、comp_method==0，违例
    E_PNG_META_BAD_TEXT。返回 ((keyword, text) 或 None, 错误串或 None)。"""
    if ctype == "tEXt":
        parts = cdata.split(b"\x00", 1)
        if len(parts) != 2:
            return None, "tEXt 缺 keyword\\0 分隔"
        kw_b, txt_b = parts
        err = _png_meta_keyword_err("tEXt", kw_b)
        if err:
            return None, err
        return (kw_b.decode("latin1"), txt_b.decode("latin1")), None
    if ctype == "zTXt":
        parts = cdata.split(b"\x00", 1)
        if len(parts) != 2:
            return None, "zTXt 缺 keyword\\0 分隔"
        kw_b, rest = parts
        err = _png_meta_keyword_err("zTXt", kw_b)
        if err:
            return None, err
        if len(rest) < 1:
            return None, "zTXt 缺压缩方法字节"
        if rest[0] != 0:
            return None, "zTXt 压缩方法 %d 非 0（规范只认 0=zlib）" % rest[0]
        try:
            txt = zlib.decompress(rest[1:])
        except zlib.error as e:
            return None, "zTXt zlib 解压失败：%s" % e
        return (kw_b.decode("latin1"), txt.decode("latin1")), None
    # iTXt：keyword \0 comp_flag(1) comp_method(1) language \0 translated \0 text
    z1 = cdata.find(b"\x00")
    if z1 < 0:
        return None, "iTXt 缺 keyword 终止 \\0"
    kw_b = cdata[:z1]
    err = _png_meta_keyword_err("iTXt", kw_b)
    if err:
        return None, err
    rest = cdata[z1 + 1:]
    if len(rest) < 2:
        return None, "iTXt 缺 comp_flag/comp_method 字节"
    comp_flag, comp_method = rest[0], rest[1]
    if comp_flag not in (0, 1):
        return None, "iTXt comp_flag %d 非 {0,1}" % comp_flag
    if comp_method != 0:
        return None, "iTXt comp_method %d 非 0（规范只认 0=zlib）" % comp_method
    body = rest[2:]
    z2 = body.find(b"\x00")
    if z2 < 0:
        return None, "iTXt 缺 language 终止 \\0"
    after_lang = body[z2 + 1:]
    z3 = after_lang.find(b"\x00")
    if z3 < 0:
        return None, "iTXt 缺 translated 终止 \\0"
    text_b = after_lang[z3 + 1:]
    if comp_flag == 1:
        try:
            text_b = zlib.decompress(text_b)
        except zlib.error as e:
            return None, "iTXt zlib 解压失败：%s" % e
    try:
        text = text_b.decode("utf-8")
    except UnicodeDecodeError as e:
        return None, "iTXt 文本不是合法 UTF-8：%s" % e
    return (kw_b.decode("latin1"), text), None


def _png_json_safe(value):
    """P1-02（217 刀四）：eXIf 值递归转 JSON 安全类型。Pillow 的 IFDRational
    （numbers.Rational）不继承 float，直接 json.dumps 会 TypeError；bytes、
    tuple／set、非字符串 dict key 同类处理，未知对象转 str 兜底。"""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    if isinstance(value, numbers.Rational):
        try:
            return float(value)
        except (TypeError, ValueError, OverflowError):
            return str(value)
    if isinstance(value, (tuple, list, set)):
        return [_png_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {(k if isinstance(k, str) else str(k)): _png_json_safe(v)
                for k, v in value.items()}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def png_meta_main(png, json_out=False, report=None, redact=False):
    """S13：只读 png-meta——签名／边界／CRC 三闸前置（不先 unpack 再报错），
    全量 chunks 概览＋文本块解码＋eXIf（Pillow 缺失不阻断、rc 仍 0）＋
    private/unknown_public 判位。stdout 默认人类可读（首行 verdict）；--json
    结构化；--report 走 _write_report（失败 rc=2）。"""
    try:
        data = io.open(png, "rb").read()
    except OSError as e:
        return _png_meta_fail("E_PNG_META_READ", "PNG 读不了：%s" % e, redact=redact)
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return _png_meta_fail("E_PNG_META_BAD_SIGNATURE",
                              "PNG 签名不符（前 8 字节不是 \\x89PNG\\r\\n\\x1a\\n）："
                              + os.path.basename(png), redact=redact)
    chunks = []
    texts = []
    private_chunks = []
    unknown_public = []
    suspicious_encoding = False
    has_exif = False
    exif_bytes = 0
    off = 8
    n = len(data)
    while off < n:
        if n - off < 8:
            return _png_meta_fail("E_PNG_META_TRUNCATED",
                                  "块头截断：偏移 %d 处只剩 %d 字节（不足 8）"
                                  % (off, n - off), redact=redact)
        length = struct.unpack(">I", data[off:off + 4])[0]
        ctype = data[off + 4:off + 8].decode("latin1")
        if n - off < 12 + length:
            return _png_meta_fail("E_PNG_META_TRUNCATED",
                                  "块体截断：块 %s 声明 %d 字节，偏移 %d 处只剩 %d"
                                  % (ctype, length, off, n - off - 8), redact=redact)
        cdata = data[off + 8:off + 8 + length]
        crc_stored = struct.unpack(">I", data[off + 8 + length:off + 12 + length])[0]
        crc_calc = zlib.crc32(data[off + 4:off + 8 + length]) & 0xFFFFFFFF
        if crc_stored != crc_calc:
            return _png_meta_fail("E_PNG_META_BAD_CRC",
                                  "块 %s（seq %d）CRC 不符：存 %08X 算 %08X"
                                  % (ctype, len(chunks) + 1, crc_stored, crc_calc), redact=redact)
        seq = len(chunks) + 1
        chunks.append({"seq": seq, "type": ctype, "length": length})
        if ctype in ("tEXt", "zTXt", "iTXt"):
            pair, err = _png_meta_text_chunk(ctype, cdata)
            if err:
                return _png_meta_fail("E_PNG_META_BAD_TEXT", err, redact=redact)
            if any(0x80 <= ord(ch) <= 0x9F for ch in pair[1]):
                suspicious_encoding = True
            texts.append({"seq": seq, "type": ctype,
                          "keyword": pair[0], "text": pair[1]})
        elif ctype == "eXIf":
            has_exif = True
            exif_bytes = length
        else:
            # §3.5：type 长度 4 且第 2 字母小写＝规范 private 位，非空即可疑；
            # type 不在 KNOWN 但第 2 字母大写＝公开未登记，信息级（不判红）。
            if len(ctype) == 4 and ctype[1].islower():
                private_chunks.append({"seq": seq, "type": ctype, "length": length})
            elif ctype not in _PNG_META_KNOWN:
                unknown_public.append({"seq": seq, "type": ctype, "length": length})
        off += 12 + length
    # eXIf 解码：PNG 内的 eXIf 块直接以 TIFF 头开始（如 MM 00 2A 大端），
    # **不要** strip "Exif\0\0" 前缀——那是 JPEG APP1 的包装，PNG 没有，
    # 加此前缀反而损坏解析（工单 §3.4 写死）。Pillow 缺失不阻断（177 R11）。
    exif = {"present": has_exif, "bytes": exif_bytes, "tags": None}
    if has_exif:
        try:
            from PIL import Image
            from PIL.ExifTags import TAGS as _EXIF_TAGS
            with Image.open(png) as im:
                raw = im.getexif()
            tags = {}
            for k, v in raw.items():
                tags[str(_EXIF_TAGS.get(k, str(k)))] = _png_json_safe(v)
            exif["tags"] = tags
        except ImportError:
            exif["skipped"] = "pillow_missing"
        except Exception as e:
            exif["skipped"] = "pillow_error: %s" % e
    verdict = ("suspicious" if private_chunks
               else ("stamped" if (texts or has_exif) else "clean"))
    result = {"ok": True, "verdict": verdict,
              "file": os.path.basename(png), "png_bytes": n,
              "chunks": chunks,
              # 180 补刀（179 亲验裁定）：text_chunk_count 只数 tEXt/zTXt/iTXt 三种
              # 文本块（与 texts 数组等长）；eXIf 不是文本块，由 has_exif 与 exif
              # 对象独立表达，不计入本字段。
              "text_chunk_count": len(texts),
              "has_exif": has_exif,
              "texts": texts,
              "exif": exif,
              "private_chunks": private_chunks,
              "unknown_public": unknown_public,
              "suspicious_encoding": suspicious_encoding}
    if redact:
        result = _redact_report(result, _workdir_path(None))
    if json_out:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("verdict: %s" % verdict)
        print("chunks: %d（text=%d、exif=%s、private=%d、unknown_public=%d）"
              % (len(chunks), len(texts), has_exif, len(private_chunks),
                 len(unknown_public)))
        for c in chunks:
            print("  [%3d] %-4s %7d" % (c["seq"], c["type"], c["length"]))
        for t in texts:
            print("  text[%s@%d] %s = %s" % (t["type"], t["seq"],
                                             t["keyword"], t["text"][:100]))
        if exif.get("tags"):
            for k, v in sorted(exif["tags"].items()):
                print("  exif: %s = %s" % (k, v))
        if exif.get("skipped"):
            print("  exif: skipped（%s）" % exif["skipped"])
        for p_ in private_chunks:
            print("  ⚠ private（第 2 字母小写）: [%d] %s（%d B）"
                  % (p_["seq"], p_["type"], p_["length"]))
        for u_ in unknown_public:
            print("  ℹ unknown_public（公开未登记，信息级）: [%d] %s（%d B）"
                  % (u_["seq"], u_["type"], u_["length"]))
        if suspicious_encoding:
            print("  ⚠ suspicious_encoding：文本解码后含 C1 控制区（0x80–0x9F）字符")
    if report:
        rrc = _write_report(report, result, redact=redact)
        if rrc == 2:
            return 2
    return 0


ALLOWED_FLAGS = {
    "probe": {"width", "edge", "workdir", "canvas", "report", "redact"},
    "render": {"canvas", "edge", "workdir", "template", "pair", "report", "redact"},
    "gate": {"lang", "canvas", "natural", "slack-max", "report", "workdir", "pair",
             "edge", "draft", "draft-lock", "terms", "redact", "no-ascii",
             "material-plan"},
    "build": {"canvas", "template", "lang", "slack-max", "draft", "draft-lock",
              "terms", "report", "workdir", "edge", "redact", "no-ascii",
              "material-plan"},
    "deliver": {"to", "name", "rev", "draft", "terms", "draft-lock", "confirm",
                "material-plan",
                "redact", "lang", "slack-max", "no-recheck"},
    "report": {"out", "redact", "verify"},
    "draft-lock": {"out", "by", "confirm"},
    "terms-check": {"terms", "report"},
    "doctor": {"json", "workdir", "edge", "allow-dev-manifest"},
    "cold-start": {"edge"},
    "material-plan": {"out", "excerpt", "approve", "lines", "segments-draft",
                      "apply-segments", "reviewed"},
    "src-from": {"lines", "quote-for", "fig", "out", "material-out"},
    "same-col": {"col", "kind", "out"},
    "draft-check": {"report"},
    "link": {"apply", "edge", "workdir", "width", "report", "redact"},
    "png-meta": {"json", "report", "redact"},
}
VALUE_FLAGS = {"width", "edge", "workdir", "canvas", "lang", "natural",
               "slack-max", "report", "template", "pair", "draft", "draft-lock",
               "out", "by", "terms", "confirm", "to", "name", "rev",
               "excerpt", "material-plan", "lines", "segments-draft", "apply-segments",
               "quote-for", "fig", "material-out", "col", "kind"}

# #26A：全模式公共布尔开关；不适用时静默忽略。
PUBLIC_BOOL_FLAGS = {"redact", "no-ascii", "json"}
PUBLIC_BOOL_HINT = "--redact／--no-ascii／--json（不适用时忽略）"

# 139 I07：14 个模式（含 cold-start）的 --help 文本（签名以模块 docstring 为准，示例给最小可跑形状）
MODE_HELP = {
    "probe": ("probe <fig.html> [--width 2400] [--canvas WxH] [--edge <path>] "
              "[--workdir <path>] [--report <json>] [--redact]",
              "py -B paperflow.py probe fig.html --canvas=2400x1700"),
    "render": ("render <fig.html> <fig.png> --canvas WxH [--template <name>] "
               "[--edge <path>] [--workdir <path>] [--pair [<path>]] [--report <json>]",
               "py -B paperflow.py render fig.html fig.png --canvas=2400x1700 "
               "--template=mainline-cn --pair=fig.png.pair.json"),
    "gate": ("gate <fig.png> <fig.html> [--lang cn|en] [--canvas WxH] [--natural N] "
             "[--slack-max 100] [--pair <json>] [--report <json>] [--workdir <path>] "
             "[--edge <path>] [--draft <md>] [--draft-lock <json>] [--terms <json>] "
             "[--material-plan <json>] [--redact] [--no-ascii]",
             "py -B paperflow.py gate fig.png fig.html --lang=cn --canvas=2400x1700 "
             "--pair=fig.png.pair.json --report=gate.json --redact"),
    "build": ("build <fig.html> <fig.png> --canvas WxH --template <name> [--lang cn|en] "
              "[--slack-max 100] [--draft <md>] [--draft-lock <json>] [--terms <json>] "
              "[--material-plan <json>] [--edge <path>] [--report <json>] "
              "[--workdir <path>] [--redact] [--no-ascii]",
              "py -B paperflow.py build fig.html fig.png --canvas=2400x1700 "
              "--template=mainline-cn --report=gate.json --redact"),
    "deliver": ("deliver <html> <png> <gate-report.json> --to <dir> --name <slug> "
                "[--rev N] [--lang cn|en] [--slack-max N] [--no-recheck] "
                "[--draft <md>] [--terms <json>] [--draft-lock <json>] "
                "[--confirm <json>] [--material-plan <json>] [--redact]",
                "py -B paperflow.py deliver fig.html fig.png gate.json "
                "--to=./out --name=fig3"),
    "report": ("report <delivery.json> --out <delivery-report.md> [--redact]  ｜  "
               "只读复核：report <delivery.json> --verify [--redact]",
               "重生成：py -B paperflow.py report out/fig3_rev1/delivery.json "
               "--out=out/fig3_rev1/delivery-report.md ；只读复核："
               "py -B paperflow.py report out/fig3_rev1/delivery.json --verify"),
    "draft-lock": ("draft-lock <draft.md> [--out <lock.json>] [--by <name>] "
                   "--confirm <confirmation.json>",
                   "py -B paperflow.py draft-lock 文字稿.md --out=draft-lock.json "
                   "--by=客户 --confirm=确认来源.json"),
    "terms-check": ("terms-check <draft.md> --terms <terms.json> [--report <json>]",
                    "py -B paperflow.py terms-check 文字稿.md --terms=terms.json"),
    "material-plan": ("material-plan <素材.md> --out <plan.json> "
                      "[--approve --excerpt <摘录.md>] [--lines <spec>] "
                      "[--segments-draft <目录|草案.json>] [--apply-segments <草案.json>]",
                      "py -B paperflow.py material-plan 素材.md --out=plan.json ；"
                      "限定行：--lines=3,7-9 ；"
                      "预切：--segments-draft=out/（目录形式自动拼强名）"),
    "src-from": ("src-from <源文本.md> --lines <spec> --quote-for <data-node> "
                 "[--fig <fig.html>] [--out <片段.html>] [--material-out <素材.md>]",
                 "py -B paperflow.py src-from 素材.md --lines=2-4 "
                 "--quote-for=tech-visit --out=片段.html --material-out=素材段.md"),
    "same-col": ("same-col <link报告.json> [--col <1起列号>] [--kind parallel|handoff] "
                 "[--out <片段.html>] [--json]",
                 "py -B paperflow.py same-col link-report.json --kind=handoff "
                 "--out=片段.html"),
    "png-meta": ("png-meta <fig.png> [--json] [--report <json>] [--redact]",
                 "只读体检：py -B paperflow.py png-meta fig.png --json ；"
                 "人读：py -B paperflow.py png-meta fig.png"),
    "draft-check": ("draft-check <稿.md> <fig.html> [--report <json>]",
                    "py -B paperflow.py draft-check 文字稿.md fig.html"),
    "link": ("link <fig.html> [--apply] [--edge <path>] [--workdir <path>] "
             "[--width 2400] [--report <json>] [--redact]",
             "只算不写：py -B paperflow.py link fig.html --report=link.json ；"
             "算并写回：py -B paperflow.py link fig.html --apply --report=link.json"),
    "doctor": ("doctor [--json] [--workdir <path>] [--edge <path>] "
               "[--allow-dev-manifest]   （在包根执行：含 paperflow.py 的目录）",
               "py -B paperflow.py doctor --json"),
    "cold-start": ("cold-start [--edge <path>]",
                   "py -B paperflow.py cold-start"),
}


def _print_mode_help(mode):
    sig, eg = MODE_HELP[mode]
    print("%s\n\n用法：python paperflow.py %s\n示例：%s" % (mode, sig, eg))
    print("公共开关：%s" % PUBLIC_BOOL_HINT)


def _main_body(rest):
    """178 单（S09）：原 main 主体（mode/args 解析＋dispatch）拆出，trace 外层
    包 try/finally。mode 可为 None（解析期 rc=2 早退也落 trace，177 R9）——
    此时打印总用法 rc=2。"""
    mode = rest[0] if rest else None
    args = rest[1:]
    if mode is None:
        print(__doc__)
        return 2
    # 139 I07：裸 --help／-h → 总用法 rc=0；各模式 --help → 该模式签名＋示例 rc=0
    if mode in ("--help", "-h"):
        print(__doc__)
        print("可用模式：probe／render／gate／build／deliver／report／draft-lock／"
              "terms-check／material-plan／src-from／same-col／draft-check／"
              "link／png-meta／doctor／cold-start（各模式加 --help 看签名与示例）")
        return 0
    if mode not in ALLOWED_FLAGS:
        print("未知模式：%s（probe|render|gate|build|deliver|report|draft-lock|terms-check|doctor|material-plan|src-from|same-col|draft-check|link|png-meta|cold-start）" % mode)
        return 2
    if "--help" in args or "-h" in args:
        _print_mode_help(mode)
        return 0
    flags, pos = {}, []
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("--"):
            if "=" in a:
                k, v = a[2:].split("=", 1)
            else:
                k = a[2:]
                if k in VALUE_FLAGS and i + 1 < len(args) and not args[i + 1].startswith("--"):
                    i += 1
                    v = args[i]
                else:
                    v = ""          # 布尔旗标（如 --json）
            if k not in ALLOWED_FLAGS[mode] and k not in PUBLIC_BOOL_FLAGS:
                _tpl_hint = ("；gate 不接 --template（母版与画布靠 pair 交叉核）。"
                             "要串跑母版核对请用 build：build 会依次跑 probe→render→gate"
                             if (mode == "gate" and k == "template") else "")
                # 0.8.1 A4：cold-start 误传参数时指路 doctor 落报告（T6 WorkBuddy 卡点）
                _mode_hint = ("；cold-start 只接受 --edge；要落报告请用 doctor --json > 文件"
                              if mode == "cold-start" else "")
                if mode == "doctor" and k == "report":
                    _mode_hint = "；doctor 用 `--json` 重定向落报告（doctor --json > doctor.json）"
                print(json.dumps({"ok": False,
                                  "error": "未知参数 --%s（%s 允许：%s）%s%s"
                                           % (k, mode, ", ".join(sorted(ALLOWED_FLAGS[mode])),
                                              _tpl_hint, _mode_hint)},
                                 ensure_ascii=False))
                return 2
            flags[k] = v
        else:
            pos.append(a)
        i += 1
    # P2-01：dispatch 前统一 arity＋int 校验（结构化失败 rc=2，不许 IndexError／ValueError Traceback）
    need = {"probe": 1, "render": 2, "gate": 2, "build": 2, "deliver": 3,
            "report": 1, "draft-lock": 1, "terms-check": 1,
            "material-plan": 1, "src-from": 1, "same-col": 1, "draft-check": 2,
            "link": 1,
            "png-meta": 1, "doctor": 0, "cold-start": 0}.get(mode, 0)
    if len(pos) != need:
        print(json.dumps({"ok": False,
                          "error": "E_CLI_ARITY %s 需要 %d 个位置参数（实给 %d）"
                                   % (mode, need, len(pos))},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    for _k in ("width", "natural", "slack-max"):
        _v = flags.get(_k)
        if _v is not None:
            try:
                int(_v)
            except (TypeError, ValueError):
                print(json.dumps({"ok": False,
                                  "error": "E_CLI_INT --%s 必须是整数（实为 %r）"
                                           % (_k, _v)},
                                 ensure_ascii=False), file=sys.stderr)
                return 2
    wd = flags.get("workdir") or None
    if mode == "probe":
        return probe_main(pos[0], flags.get("edge") or None,
                          int(flags.get("width", 2400)), workdir=wd,
                          report=flags.get("report") or None,
                          redact=("redact" in flags),
                          canvas=flags.get("canvas"),
                          no_ascii=("no-ascii" in flags))
    if mode == "render":
        return render_main(pos[0], pos[1], flags.get("canvas"),
                           flags.get("edge") or None,
                           flags.get("template"), flags.get("pair"),
                           flags.get("report") or None, workdir=wd,
                           redact=("redact" in flags))
    if mode == "gate":
        pv = flags.get("pair")
        if pv == "":
            print(json.dumps({"ok": False,
                              "error": "gate 的 --pair 需要路径（裸 --pair 只对 render 有意义）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        dv = flags.get("draft")
        if dv == "":
            print(json.dumps({"ok": False,
                              "error": "gate 的 --draft 需要路径（裸 --draft/--draft= 无效）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        lv = flags.get("draft-lock")
        if lv == "":
            print(json.dumps({"ok": False,
                              "error": "gate 的 --draft-lock 需要路径（裸 --draft-lock 无效）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        tv = flags.get("terms")
        if tv == "":
            print(json.dumps({"ok": False,
                              "error": "gate 的 --terms 需要路径（裸 --terms 无效）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        mp = flags.get("material-plan")
        if mp == "":
            print(json.dumps({"ok": False,
                              "error": "gate 的 --material-plan 需要路径（裸旗标无效）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        lang = flags.get("lang", "cn")
        if lang not in ("cn", "en"):
            print(json.dumps({"ok": False, "error": "E_LANG_INVALID：--lang 只允许 cn／en（实为 %r）" % (lang,)},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        return gate(pos[0], pos[1], lang, flags.get("canvas"),
                    int(flags["natural"]) if flags.get("natural") else None,
                    int(flags.get("slack-max", 100)), flags.get("report") or None,
                    workdir=wd, pair=pv, edge=flags.get("edge") or None,
                    draft=flags.get("draft"), draft_lock=lv,
                    terms=tv, redact=("redact" in flags),
                    no_ascii=("no-ascii" in flags), material_plan=mp)
    if mode == "build":
        if len(pos) < 2:
            print(json.dumps({"ok": False,
                              "error": "build 需要 <fig.html> <fig.png> 两个位置参数"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        dv = flags.get("draft")
        if dv == "":
            print(json.dumps({"ok": False,
                              "error": "build 的 --draft 需要路径（裸 --draft 无效）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        lv = flags.get("draft-lock")
        if lv == "":
            print(json.dumps({"ok": False,
                              "error": "build 的 --draft-lock 需要路径（裸 --draft-lock 无效）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        tv = flags.get("terms")
        if tv == "":
            print(json.dumps({"ok": False,
                              "error": "build 的 --terms 需要路径（裸 --terms 无效）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        mp = flags.get("material-plan")
        if mp == "":
            print(json.dumps({"ok": False,
                              "error": "build 的 --material-plan 需要路径（裸旗标无效）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        return build_main(pos[0], pos[1], flags.get("canvas"), flags.get("template"),
                          flags.get("lang", "cn"), int(flags.get("slack-max", 100)),
                          dv, lv, tv, flags.get("report") or None,
                          workdir=wd, edge=flags.get("edge") or None,
                          redact=("redact" in flags), no_ascii=("no-ascii" in flags),
                          material_plan=mp)
    if mode == "deliver":
        if len(pos) < 3:
            print(json.dumps({"ok": False,
                              "error": "deliver 需要 <html> <png> <gate-report.json> 三个位置参数"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        for key in ("draft", "terms", "draft-lock", "confirm", "material-plan"):
            if flags.get(key) == "":
                print(json.dumps({"ok": False,
                                  "error": "deliver 的 --%s 需要路径（裸旗标无效）" % key},
                                 ensure_ascii=False), file=sys.stderr)
                return 2
        return deliver_main(pos[0], pos[1], pos[2],
                            flags.get("to") or None, flags.get("name") or None,
                            flags.get("rev"), flags.get("draft"), flags.get("terms"),
                            flags.get("draft-lock"), flags.get("confirm"),
                            flags.get("material-plan"),
                            redact=("redact" in flags),
                            lang=flags.get("lang"),
                            slack_max=flags.get("slack-max"),
                            no_recheck=("no-recheck" in flags))
    if mode == "report":
        if not pos:
            print(json.dumps({"ok": False, "error": "report 需要 delivery.json"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        return report_main(pos[0], flags.get("out") or None,
                           redact=("redact" in flags), verify_files=("verify" in flags))
    if mode == "draft-lock":
        if not pos:
            print(json.dumps({"ok": False, "error": "draft-lock 需要文字稿路径"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        return draft_lock_main(pos[0], flags.get("out") or None,
                               flags.get("by") or None, flags.get("confirm") or None,
                               workdir=wd, redact=("redact" in flags))
    if mode == "terms-check":
        if not pos:
            print(json.dumps({"ok": False, "error": "terms-check 需要文字稿路径"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        tv = flags.get("terms")
        if tv == "":
            print(json.dumps({"ok": False,
                              "error": "terms-check 的 --terms 需要路径"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        return terms_check_main(pos[0], tv, flags.get("report") or None, workdir=wd,
                                redact=("redact" in flags))
    if mode == "material-plan":
        if not pos:
            print(json.dumps({"ok": False, "error": "material-plan 需要素材路径"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        sd = flags.get("segments-draft")
        ap = flags.get("apply-segments")
        ln_spec = flags.get("lines")
        if "lines" in flags and not ln_spec:
            print(json.dumps({"ok": False,
                              "error": "E_MATERIAL_LINES_RANGE detail=empty：--lines "
                                       "需要区间（1 起闭区间，如 3,7-9）"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        if ("lines" in flags) and (sd or ap):
            print(json.dumps({"ok": False,
                              "error": "E_CLI_ARITY：--lines 不能与 --segments-draft／"
                                       "--apply-segments 同用"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        if sd and ap:
            print(json.dumps({"ok": False,
                              "error": "E_CLI_ARITY：--segments-draft 与 --apply-segments 不能同用"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        if (sd or ap) and ("approve" in flags or flags.get("excerpt")):
            print(json.dumps({"ok": False,
                              "error": "E_CLI_ARITY：--segments-draft／--apply-segments "
                                       "不能与 --approve／--excerpt 同用"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        if sd or ap:
            ov = flags.get("out") or None
            if not ov:
                print(json.dumps({"ok": False, "error": "material-plan 的 --out 必填"},
                                 ensure_ascii=False), file=sys.stderr)
                return 2
            if sd:
                rc, obj = _segments_draft_build(pos[0], ov, sd)
            else:
                rc, obj = _segments_apply(pos[0], ov, ap)
            if rc != 0:
                if "redact" in flags:
                    obj = _redact_report(obj, _workdir_path(wd))
                print(json.dumps(obj, ensure_ascii=False), file=sys.stderr)
                return rc
            print(json.dumps(obj, ensure_ascii=False, indent=2))
            return 0
        return material_plan_main(pos[0], flags.get("out") or None,
                                  approve=("approve" in flags),
                                  excerpt=flags.get("excerpt") or None,
                                  workdir=wd, redact=("redact" in flags),
                                  reviewed=("reviewed" in flags),
                                  lines_spec=ln_spec)
    if mode == "src-from":
        if not pos:
            print(json.dumps({"ok": False, "error": "src-from 需要源文本路径"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        return src_from_main(pos[0], lines_spec=flags.get("lines"),
                             quote_for=flags.get("quote-for"),
                             fig=flags.get("fig") or None,
                             out=flags.get("out") or None,
                             material_out=flags.get("material-out") or None,
                             json_out=("json" in flags),
                             redact=("redact" in flags))
    if mode == "same-col":
        if not pos:
            print(json.dumps({"ok": False, "error": "same-col 需要 link 报告路径"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        return same_col_main(pos[0], col=flags.get("col"),
                             kind=(flags.get("kind") if "kind" in flags
                                   else "parallel"),
                             out=flags.get("out") or None,
                             json_out=("json" in flags),
                             redact=("redact" in flags))
    if mode == "draft-check":
        if len(pos) < 2:
            print(json.dumps({"ok": False,
                              "error": "draft-check 需要 <稿.md> <fig.html> 两个位置参数"},
                             ensure_ascii=False), file=sys.stderr)
            return 2
        return draft_check_main(pos[0], pos[1], flags.get("report") or None,
                                workdir=wd, redact=("redact" in flags))
    if mode == "link":
        return link_main(pos[0], apply=("apply" in flags),
                         edge=flags.get("edge") or None,
                         width=int(flags.get("width", 2400)),
                         workdir=wd, report=flags.get("report") or None,
                         redact=("redact" in flags),
                         no_ascii=("no-ascii" in flags))
    if mode == "cold-start":
        return cold_start_main(edge=flags.get("edge") or None)
    if mode == "doctor":
        return doctor_main(json_out=("json" in flags), workdir=wd,
                           edge=flags.get("edge") or None,
                           allow_dev_manifest=("allow-dev-manifest" in flags))
    if mode == "png-meta":
        # 178 单（S13）：只读 png-meta——不解析 workdir、不建目录（--redact 用
        # _workdir_path 只算路径）；不启动 Edge。
        return png_meta_main(pos[0], json_out=("json" in flags),
                             report=flags.get("report") or None,
                             redact=("redact" in flags))
    return 2


def main(argv):
    # P1-D：stdout／stderr 显式 pin UTF-8（errors=replace），不随宿主 locale 漂
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    if len(argv) < 2:
        print(__doc__)
        return 2
    # ── 178 单（S09）：--trace 预抽取在取 mode 之前（177 R4：对 argv[1:] 全量
    #    扫描，模式前/后行为一致）；A 案取值（177 R5）；--trace= 空值明报 rc=2；
    #    显式落点在包目录内 → E_TRACE_IN_PACKAGE（R8）。启用后 try/finally 包住
    #    _main_body（含解析期 rc=2 早退），finally 落盘（177 R9）。
    trace_val, trace_bool, trace_err, rest = _trace_extract(argv[1:])
    # P1-03（217 刀五）：--redact 在 mode 之后的剩余 token 里；先记下，
    # _trace_dump 落盘与下方 --trace 落点检查的失败出口都按此脱敏（#33 刀 H：同一来源，不另算）。
    _TRACE["redact"] = any(x == "--redact" for x in rest)
    if trace_err:
        print(json.dumps({"ok": False, "error": trace_err}, ensure_ascii=False),
              file=sys.stderr)
        return 2
    mode0 = rest[0] if rest else None
    trace_enabled = trace_bool or trace_val is not None
    if trace_enabled and trace_val is not None:
        _why = _trace_in_package_reason(trace_val)
        if _why:
            if _TRACE["redact"]:
                _why = _redact_report(_why, _workdir_path(None))
            print(json.dumps({"ok": False, "error": _why}, ensure_ascii=False),
                  file=sys.stderr)
            return 2
    if trace_enabled:
        _TRACE["enabled"] = True
        _TRACE["path"] = trace_val
        _TRACE["mode"] = mode0
        _TRACE["start"] = _now_iso()
    rc = None
    try:
        rc = _main_body(rest)
    finally:
        if _TRACE.get("enabled"):
            _td = _trace_dump(_TRACE["path"], mode0, rc)
            # 222 刀1：trace 目标在运行期被换成包内件硬链接 → 落盘被拒（返回 2），
            # 该安全事件升级为 rc=2；普通 IO 失败仍返回 None、不改主流程 rc。
            if _td == 2 and (rc is None or rc == 0):
                rc = 2
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
