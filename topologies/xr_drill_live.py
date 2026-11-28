#!/usr/bin/env python3
"""XR の素振りを実機(XRd)で(BL-289)。素振り台のお題を、常に起動しておく素振り用ラボの XRd で打つ。

素振り台(games/cli-drill/)のシミュレータの代わりに、打つ相手を実機にする。お題の書式(drills/*.yml)と判定(iosxr.js の
checkDrill)はそのまま使い、判定に渡す材料(commit 済みの設定・コミットの履歴・確認待ちの有無・打った行とモード)を実機から取る。
設計と PoC の記録= problems/_drafts/CLI-DRILL-LIVE.design.md。

開始(お題の盤面へ戻す)の手順(design §4):
  1. `show configuration sessions` の ID を全部 `clear configuration sessions`(未コミット・確認待ち・exclusive を片付ける)
  2. 盤面を作る
     - 盤面にコミットの履歴がある(XRT-01 の XR01 など): 履歴を空にし、1 回目(全文)を `commit replace` で入れ、2 回目からを
       ラベル・コメントつきで順に流す。履歴を空にすると ID が 1000000001 から振り直されるので、記録と同じ ID になる。
     - 履歴が無い盤面: 稼働中の設定を `commit replace` で入れ、履歴を空にする。
     盤面の設定のうち、管理 IF・ユーザ・SSH・コンソールの行は外し、素振り用ラボの機器の元の形の同じ行を使う(KEEP_RE)。
     元の形は初めて盤面を作った時に機器から採って private/cli-drill/live/<ラボ>/keep-<機器>.cfg に控える(keep_lines。
     お題で足したユーザや line の設定を次のお題へ持ち越さないため。管理アドレスが変わっていれば採り直す)。
     XRd に無い行(BOARD_DROP_RE)も外す。
  3. お題の前置きのコミット(setupCommits)を流す
  4. 稼働中の設定が盤面と一致するかを確かめ、食い違いは notes で返す
  単元の devices が 2 台以上なら、全部を素振り用ラボの機器に並べて並行して作る(ほかの機器の前置き= peerSetup)。
  機器どうしの線は、単元の図の結線と口が一致するものだけを CML で通し、ほかは止める(set_links)。
  機器に SSH で入れない時は CML で起こし直してから作る(cml_recover・design §5.5)。
  盤面は採取した記録(JSON)か、学習ラボの初めの設定(cli_drill.py の problem_board・design §5.6)。
  お題の show: [{cmd, match, wait, on}]= 判定の材料を取る時に show の出力を取り、合うまで wait 秒まで取り直す(design §5.7)。
  お題の ready: [{cmd, match, wait, on}]= 開始の最後に、合うまで待ってから渡す(前置きのトンネルが上がるまで等・上限 90 秒)。

ワークスペース(lab_console.py)に経路を足す(add_routes):
  GET  /drill/            … 素振り台の画面(reading/_cli-drill/ の束。cli_drill.py build が置く)。同じ出どころで下の API を使う
  GET  /api/drill/live    … 素振り用ラボが使えるか({ok, lab, nodes})
  POST /api/drill/start   … {drill}= そのお題の盤面へ戻す
  GET  /api/drill/state?drill=  … 判定の材料({running, history, trial, mode, log})
  GET  /ws/drill?drill=&cols=&rows=  … そのお題の機器への端末(SSH の中継)。打って実行した行とその時のモードを記録する

素振り用ラボ= 環境変数 CCNP_DRILL_LIVE_LAB(既定 DRILL-XR-01。2026-11-24 に試作 _POC-XRDRILLLIVE から正式化)。
常に起動しておく(止めた後は `up`)。お題の機器は、単元の devices の並びの順に
ラボの IOS XR の機器(problem.yml の target_nodes の順。CCNP_DRILL_LIVE_NODES=XR2,XR1 で使う機器と順を変えられる)へ
割り当てる。資格情報は vault(ansible_user / ansible_ssh_pass)。

  xr_drill_live.py up [ラボ]           素振り用ラボを起こす(CML に無ければ lab.sh provision・止まっていれば起動・SSH まで待つ)
  xr_drill_live.py status [ラボ]       素振り用ラボの様子(CML の状態・SSH・管理まわりの控え)
  xr_drill_live.py start <お題 ID>     盤面へ戻す(結果を JSON で出す)
  xr_drill_live.py state <お題 ID>     判定の材料を出す
  xr_drill_live.py e2e [お題 ID …]     開始 → 答えの例を端末(WebSocket)から打つ → 材料を取る → 見えないブラウザで判定(iosxr.js)。
                                       既定は実機で回せる XR のお題の全部
  xr_drill_live.py uitest [お題 ID …]  画面の試験(見えないブラウザで「始める」→ xterm に打つ → 「確かめる」)。既定 xr-m0-1。
                                       CCNP_DRILL_UITEST_BASE=http://10.1.10.3:8897 で動いているワークスペースを試す
  xr_drill_live.py readtest [<本>/<ページ> <お題 ID>]  読み物の区切り(:::drill)から実機で開く試験(動いているポータル)
"""
import asyncio
import json
import os
import re
import socket
import sys
import threading
import time

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "topologies"))
from login_probe import connect  # noqa: E402

LIVE_LAB = os.environ.get("CCNP_DRILL_LIVE_LAB", "DRILL-XR-01")
SITE = os.path.join(REPO, "reading", "_cli-drill")

# 素振り用ラボの機器の今の設定から持ち越す塊(盤面の側の同じ塊は捨てる)= 管理 IF・ユーザ・SSH・コンソール・XRd の土台の行
KEEP_RE = re.compile(r"^(username |vrf MGMT$|interface MgmtEth|ssh server |logging suppress |alias exec labid |line |vty-pool )")
# 盤面の設定のうち XRd に無いもの(入力で Invalid input・design §3.6・§5.1)。塊ごと外す(頭の行)・その行だけ外す(子の行)
BOARD_DROP_RE = re.compile(r"^(telnet |ntp$|ntp )")
CHILD_DROP_RE = re.compile(r"^\s+password 7 ")
PROMPT_RE = re.compile(r"^RP/\d+/[^:#\s]+:([^#(\s]+)(?:\(([^)]*)\))?#(.*)$")
QUESTION_RE = re.compile(r"\[(?:yes|no|cancel|confirm)[^\]]*\]:?\s*\S*$")
SID_RE = re.compile(r"^(\S{8}-\S{8}-\S{8})\s", re.M)


# ---------------------------------------------------------------- 設定の文字列
def clean_cfg(text):
    """show running-config・コミットの中身から、流し直せる行だけを残す(!! の見出し・Building・end を除く)。"""
    out = []
    for ln in text.replace("\r", "").split("\n"):
        s = ln.rstrip()
        if not s.strip() or s.startswith("!!") or "Building configuration" in s or s.strip() == "end":
            continue
        out.append(s)
    return out


def running_from_show(out):
    """show running-config の出力 → 設定の行(見出しの後から end の前まで)。"""
    lines = out.replace("\r", "").split("\n")
    for i, ln in enumerate(lines):
        if "Building configuration" in ln:
            body = []
            for x in lines[i + 1:]:
                if x.strip() == "end":
                    break
                body.append(x)
            return clean_cfg("\n".join(body))
    return []


def blocks(lines):
    """一番上の行ごとの塊に分ける([頭の行, …子の行])。! だけの行は捨てる。"""
    out = []
    for ln in lines:
        if ln.strip() == "!":
            continue
        if not ln.startswith(" "):
            out.append([ln])
        elif out:
            out[-1].append(ln)
    return out


def xrd_only(lines, keep=False):
    """XRd に無い塊・行を外す。keep=True なら KEEP_RE の塊は残す(2 回目からのコミット= 1 回ぶんを空にしないため)。
    返り値= (行, 外した行)。"""
    dropped, out = [], []
    for b in blocks(lines):
        if not keep and KEEP_RE.match(b[0]):
            continue
        if BOARD_DROP_RE.match(b[0]):
            dropped.append(b[0] + (f" (+{len(b) - 1} lines)" if len(b) > 1 else ""))
            continue
        for ln in b:
            if CHILD_DROP_RE.match(ln):
                dropped.append(f"{b[0]} / {ln.strip()}")
            else:
                out.append(ln)
    return out, dropped


def adapt(board_lines, keep_lines):
    """盤面の設定を素振り用ラボの機器に合わせる: KEEP_RE の塊は機器の今の設定から、盤面の側は捨てる。XRd に無い行も捨てる。
    返り値= (設定の行, 外した盤面の行)。"""
    out, dropped = xrd_only(board_lines)
    for b in blocks(keep_lines):
        if KEEP_RE.match(b[0]):
            out.extend(b)
    return out, dropped


def flatten(lines):
    """字下げの階層を道としてつないだ 1 行 1 文にする(素振り台の判定と同じ形= 入れ物の行も 1 文)。"""
    out, stack = [], []
    for ln in lines:
        s = ln.strip()
        if not s or s == "!" or s.startswith("!"):
            continue
        ind = len(ln) - len(ln.lstrip(" "))
        while stack and stack[-1][0] >= ind:
            stack.pop()
        out.append(" ".join([p for _, p in stack] + [s]))
        stack.append((ind, s))
    return out


def parse_commits(out):
    """show configuration commit list detail → [{id, label, user, line, client, time, comment}](新しい順)。"""
    ents = []
    for m in re.finditer(r"CommitId:\s*(\d{10})\s+Label:\s*(\S+)\s*\n\s*UserId:\s*(\S+)\s+Line:\s*(\S+)\s*\n"
                         r"\s*Client:\s*(\S+)\s+Time:\s*([^\n]+?)\s*\n\s*Comment:\s?([^\n]*)", out.replace("\r", "")):
        cm = m.group(7).strip()
        ents.append({"id": m.group(1), "label": None if m.group(2) == "NONE" else m.group(2), "user": m.group(3),
                     "line": m.group(4), "client": m.group(5), "time": m.group(6), "comment": "" if cm == "NONE" else cm})
    return ents


# ---------------------------------------------------------------- 素振り用ラボ・お題
_VAULT = globals().get("_VAULT", {})            # 読み込み直し(_reload_if_changed)でも引き継ぐ


def creds():
    if not _VAULT:
        from ansible.constants import DEFAULT_VAULT_ID_MATCH
        from ansible.parsing.vault import VaultLib, VaultSecret
        v = VaultLib([(DEFAULT_VAULT_ID_MATCH, VaultSecret(b"CCNP"))])
        d = yaml.safe_load(v.decrypt(open(os.path.join(REPO, "group_vars/all/vault.yml"), "rb").read()))
        _VAULT.update(user=str(d["ansible_user"]), pw=str(d["ansible_ssh_pass"]))
    return _VAULT["user"], _VAULT["pw"]


def live_nodes(lab=LIVE_LAB):
    """素振り用ラボの IOS XR の機器 → 管理アドレス(並びは target_nodes の順)。ラボが無ければ {}。"""
    try:
        pm = yaml.safe_load(open(os.path.join(REPO, "problems", lab, "problem.yml"), encoding="utf-8")) or {}
        mm = yaml.safe_load(open(os.path.join(REPO, "topologies/_generated", lab, "mgmt_map.yml"), encoding="utf-8")) or {}
    except OSError:
        return {}
    fam = pm.get("node_image_families") or {}
    order = [n for n in pm.get("target_nodes") or [] if fam.get(n) == "iosxr" and n in mm]
    # 使う機器と順を変える: 環境変数(試験で XR2 だけ など)> problem.yml の drill_live_nodes > target_nodes の順
    only = [n for n in os.environ.get("CCNP_DRILL_LIVE_NODES", "").split(",") if n] or list(pm.get("drill_live_nodes") or [])
    return {n: mm[n] for n in (only or order) if n in order}


_BUNDLE = globals().get("_BUNDLE", {"mtime": None, "b": None})


def bundle():
    p = os.path.join(SITE, "bundle.json")
    mt = os.path.getmtime(p)
    if _BUNDLE["mtime"] != mt:
        _BUNDLE.update(mtime=mt, b=json.load(open(p, encoding="utf-8")))
    return _BUNDLE["b"]


def find_drill(drill_id):
    for u in bundle()["units"]:
        if u.get("os") != "iosxr":
            continue
        for s in u["sections"]:
            for d in s["drills"]:
                if d["id"] == drill_id:
                    return u, d
    raise KeyError(f"no IOS XR drill {drill_id}")


def drill_devices(d):
    """そのお題で盤面にする機器= お題の機器(打つ機器)＋前置き(peerSetup)のある機器＋ with: に書いた機器(この順)。"""
    out = [d["device"]]
    for x in list((d.get("peerSetup") or {}).keys()) + list(d.get("with") or []):
        if x not in out:
            out.append(x)
    return out


def drill_map(d, nodes):
    """お題の機器 → 素振り用ラボの機器。お題の機器(打つ機器)は 1 台目、ほかは 2 台目からに置く。返り値= {機器: (ノード, 管理アドレス)}。"""
    devs, names = drill_devices(d), list(nodes)
    if len(devs) > len(names):
        raise RuntimeError(f"the drill needs {len(devs)} devices ({', '.join(devs)}) but the live lab has {len(names)} IOS XR nodes")
    return {dev: (names[i], nodes[names[i]]) for i, dev in enumerate(devs)}


def node_for(unit, device, nodes, d=None):
    """お題の機器 → 素振り用ラボの機器。d(お題)を渡せば drill_map の割り当て。"""
    if d is not None:
        m = drill_map(d, nodes)
        if device not in m:
            raise RuntimeError(f"{device} is not on the board of {d['id']} (add it to with: or peerSetup)")
        return m[device]
    return next(iter(nodes.items()))


# ---------------------------------------------------------------- 機器の操作(管理 IF の SSH・同期)
BOX_PROMPT = re.compile(r"(?:^|\n)[\w/.:\-()]+#\s*$")
BOX_ASK = re.compile(r"(\[(cancel|no|yes)\]:|\[confirm\])\s*$")


class Box:
    """管理 IF の SSH の対話シェル 1 本。プロンプトの後の無音 QUIET 秒で 1 手の終わりとみなす(login_probe の Shell は 0.3 秒。
    盤面を作るのに 50 手ほど打つので短くした)。開いたまま使い回す(get_box)。"""
    QUIET = 0.12

    def __init__(self, ip):
        user, pw = creds()
        self.ip = ip
        self.c = connect(ip, user, pw)
        self.sh = self.c.invoke_shell(width=250, height=1000)
        self.read(20)
        self.send("terminal length 0")
        self.send("terminal width 0")

    def read(self, timeout=60):
        buf, t0 = "", time.time()
        while time.time() - t0 < timeout:
            if self.sh.recv_ready():
                buf += self.sh.recv(65535).decode("utf-8", "replace")
                flat = buf.replace("\r", "")
                if BOX_PROMPT.search(flat) or BOX_ASK.search(flat):
                    time.sleep(self.QUIET)
                    if not self.sh.recv_ready():
                        return flat
            elif self.sh.closed or self.sh.exit_status_ready():
                raise EOFError("the SSH session to the drill node closed")
            else:
                time.sleep(0.02)
        return buf.replace("\r", "") + "\n!! timeout"

    def send(self, line, timeout=60, until=None):
        self.sh.send(line + "\n")
        return self.read(timeout)

    def alive(self):
        try:
            return self.c.get_transport().is_active() and not self.sh.closed and "#" in self.send("", 10)
        except Exception:  # noqa: BLE001
            return False

    def close(self):
        try:
            self.c.close()
        except Exception:  # noqa: BLE001
            pass

    def session_ids(self):
        return SID_RE.findall(self.send("show configuration sessions", 30))

    def clear_sessions(self):
        ids = self.session_ids()
        for sid in ids:
            self.send(f"clear configuration sessions {sid}", 30)
        return ids

    def running(self):
        return running_from_show(self.send("show running-config", 120))

    def commits(self):
        return parse_commits(self.send("show configuration commit list detail", 60))

    def trial(self):
        return "Client: commit-confirm" in self.send("show configuration sessions detail", 30)

    def clear_history(self):
        n = len(self.commits())
        while n > 0:                     # 1 回 30 件まで
            out = self.send(f"clear configuration commits oldest {min(n, 30)}", 60)
            if re.search(r"\[confirm\]\s*$", out):
                self.send("", 60)        # 問いは Enter で答える(yes と打つと es が誤入力になる)
            n -= min(n, 30)
            if n == 0 and self.commits():
                raise RuntimeError("could not clear the commit history")

    def upload(self, name, lines):
        """設定をファイルにして機器の harddisk: に置く(SFTP)。打ち込み(貼り付け)は送る速さによって行が欠けることがあり、
        commit replace で管理 IF とユーザを失った(2026-11-24 XR2)ので、盤面はファイルから load する。"""
        sftp = self.c.open_sftp()
        try:
            with sftp.open(f"/harddisk:/{name}", "w") as fh:
                fh.write("\n".join(ln for ln in lines if ln.strip() not in ("end",)) + "\nend\n")
        finally:
            sftp.close()

    def commits_in_one(self, items, keep=None):
        """1 つの設定セッションで続けて commit する。1 回ぶんごとに、設定をファイルで置いて load → commit。
        items= [(行, label, comment, replace)]。keep= 管理 IF・ユーザ・SSH の行(replace の前に、読み込んだ設定に欠けずに
        入っているかを検め、欠けていれば確定せずに abort する= 機器に入れなくなる事故の歯止め)。
        失敗したら show configuration failed を取って abort。返り値= 弾かれた行の出力。"""
        errs = []
        for i, (lines, _, _, _) in enumerate(items):
            self.upload(f"drill-live-{i}.cfg", lines)
        self.send("configure", 30)
        try:
            for i, (lines, label, comment, replace) in enumerate(items):
                out = self.send(f"load harddisk:/drill-live-{i}.cfg", 120)
                if "error" in out.lower():
                    errs.append(self.send("show configuration failed load", 60).strip()[-800:])
                if replace and keep:
                    tgt = set(flatten(running_from_show("Building configuration\n" + self.send("show configuration", 120))))
                    lost = [x for x in flatten(keep) if x not in tgt]
                    if lost:
                        raise RuntimeError(f"the board config lost the management/user lines, not committed: {lost[:5]}")
                cmd = "commit" + (" replace" if replace else "") + (f" label {label}" if label else "") + (f" comment {comment}" if comment else "")
                out = self.send(cmd, 180)
                if re.search(r"\[no\]:\s*$", out):
                    out += self.send("yes", 180)
                if re.search(r"(?i)failed to commit|% (?!WARNING: Policy object)", out):
                    why = self.send("show configuration failed", 60)
                    raise RuntimeError(f"{cmd} failed: {out.strip()[-400:]} / {why.strip()[-800:]}")
                if "No configuration changes to commit" in out:
                    errs.append(f"{cmd}: no changes (the commit IDs after this one are off by one)")
        except Exception:
            self.send("abort", 30)
            raise
        self.send("end", 30)
        return errs

    def commit(self, lines, label=None, comment=None, replace=False, keep=None):
        return self.commits_in_one([(lines, label, comment, replace)], keep)


_BOXES = globals().get("_BOXES", {})            # 開いたままの SSH。読み込み直しでも引き継ぐ
RECOVER_WAIT = 300     # 起こし直してから SSH でログインできるまで待つ上限(XRd は起動 約 80 秒)


def cml_recover(node, lab=LIVE_LAB, log=print):
    """素振り用ラボの機器を CML で止めて初期化(wipe)し、起動し直す。初めの設定(day0= 管理 IF・ユーザ・SSH)で起き上がる。
    機器が固まった・設定を壊してログインできない時の起こし直し(見張りの代わり・design §5.5)。"""
    import hashlib
    from cml_snapshot import Api
    title = "CCNP-LAB-" + hashlib.md5(lab.encode()).hexdigest()[:8]
    api = Api()
    for lid in api.req("GET", "/labs?show_all=true"):
        if api.req("GET", f"/labs/{lid}").get("lab_title") != title:
            continue
        for nid in api.req("GET", f"/labs/{lid}/nodes"):
            if api.req("GET", f"/labs/{lid}/nodes/{nid}").get("label") != node:
                continue
            log(f"recover: {node} stop → wipe → start")
            api.req("PUT", f"/labs/{lid}/nodes/{nid}/state/stop")
            for _ in range(60):
                if api.req("GET", f"/labs/{lid}/nodes/{nid}").get("state") in ("STOPPED", "DEFINED_ON_CORE"):
                    break
                time.sleep(2)
            api.req("PUT", f"/labs/{lid}/nodes/{nid}/wipe_disks")
            api.req("PUT", f"/labs/{lid}/nodes/{nid}/state/start")
            return
    raise RuntimeError(f"node {node} of {lab} ({title}) not found in CML")


def recover_and_connect(node, ip, lab=LIVE_LAB):
    """起こし直して、SSH でログインできるまで待つ。"""
    cml_recover(node, lab)
    _BOXES.pop(ip, None)
    end = time.time() + RECOVER_WAIT
    time.sleep(30)
    last = None
    while time.time() < end:
        try:
            b = _BOXES[ip] = Box(ip)
            return b
        except Exception as e:  # noqa: BLE001 — 起動の途中は繋がらない・ログインできないのが普通
            last = e
            time.sleep(10)
    raise RuntimeError(f"{node} did not come back within {RECOVER_WAIT}s after the restart: {last}")


def get_box(ip):
    """機器ごとに 1 本の SSH を開いたまま使い回す(ログインの 1〜2 秒を省く)。切れていれば開き直す。"""
    b = _BOXES.get(ip)
    if b is None or not b.alive():
        if b is not None:
            b.close()
        b = _BOXES[ip] = Box(ip)
    return b


def _conn_errors():
    import paramiko
    return (EOFError, OSError, paramiko.SSHException)


def with_box(ip, fn):
    """fn(box) を走らせる。SSH が途中で切れていたら(機器の再起動など)1 度だけ開き直してやり直す。"""
    try:
        return fn(get_box(ip))
    except _conn_errors():
        _BOXES.pop(ip, None)
        return fn(get_box(ip))


def _cml_lab(api, lab):
    import hashlib
    title = "CCNP-LAB-" + hashlib.md5(lab.encode()).hexdigest()[:8]
    for lid in api.req("GET", "/labs?show_all=true"):
        if api.req("GET", f"/labs/{lid}").get("lab_title") == title:
            return lid
    raise RuntimeError(f"the drill lab {lab} ({title}) is not in CML")


_LINKS = globals().get("_LINKS", {})


def set_links(lab, nodes, want_up):
    """素振り用ラボの、機器どうしをつなぐ線を CML で通す・止める。want_up= {frozenset({(機器, 口), (機器, 口)})}。
    単元の盤面の結線(学習ラボの線)と口が一致する線だけを通し、ほかは止める(学習ラボに無い隣接ができないように)。
    ★XRd は CML の線の停止を口の断として検知しない(口は up のまま。パケットだけ通らない)。"""
    from cml_snapshot import Api
    api = Api()
    if lab not in _LINKS:                 # 線と口の対応はラボを作り直すまで変わらないので 1 度だけ引く
        lid = _cml_lab(api, lab)
        ifl = {}
        for nid in api.req("GET", f"/labs/{lid}/nodes"):
            label = api.req("GET", f"/labs/{lid}/nodes/{nid}")["label"]
            for iid in api.req("GET", f"/labs/{lid}/nodes/{nid}/interfaces"):
                ifl[iid] = (label, api.req("GET", f"/labs/{lid}/interfaces/{iid}").get("label"))
        links = []
        for kid in api.req("GET", f"/labs/{lid}/links"):
            k = api.req("GET", f"/labs/{lid}/links/{kid}")
            ea, eb = ifl.get(k["interface_a"]), ifl.get(k["interface_b"])
            if ea and eb and ea[0] in nodes and eb[0] in nodes:
                links.append((kid, frozenset({ea, eb})))
        _LINKS[lab] = (lid, links)
    lid, links = _LINKS[lab]
    changed = []
    for kid, ends in links:
        up = ends in want_up
        state = api.req("GET", f"/labs/{lid}/links/{kid}").get("state")
        if up != (state == "STARTED"):
            api.req("PUT", f"/labs/{lid}/links/{kid}/state/{'start' if up else 'stop'}")
            changed.append(f"{'start' if up else 'stop'} {' - '.join(sorted(f'{n} {i}' for n, i in ends))}")
    return changed


def lab_up(lab=LIVE_LAB, log=print):
    """素振り用ラボを起こす(常に起動しておくラボ。CML やホストを止めた後に使う)。CML に無ければ scripts/lab.sh provision で
    作り(管理まわりの控えも採り直す)、止まっていれば起動する。全部の機器に SSH で入れるまで待ち、控えを確かめる。"""
    import glob
    import subprocess
    from cml_snapshot import Api
    api = Api()
    try:
        lid = _cml_lab(api, lab)
    except RuntimeError:
        lid = None
    if lid is None:
        log(f"{lab}: not in CML -> scripts/lab.sh provision {lab}")
        for p in glob.glob(os.path.join(os.path.dirname(keep_path(lab, "x")), "keep-*.cfg")):
            os.remove(p)                  # 作り直したラボの控えは機器から採り直す
        subprocess.run([os.path.join(REPO, "scripts/lab.sh"), "provision", lab], cwd=REPO, check=True)
        _LINKS.pop(lab, None)
    else:
        state = api.req("GET", f"/labs/{lid}").get("state")
        if state != "STARTED":
            log(f"{lab}: {state} -> start")
            api.req("PUT", f"/labs/{lid}/start")
    nodes = live_nodes(lab)
    if not nodes:
        raise RuntimeError(f"{lab} has no IOS XR node with a management address (topologies/_generated/{lab}/mgmt_map.yml)")
    end = time.time() + RECOVER_WAIT
    for node, ip in nodes.items():
        while True:
            try:
                b = get_box(ip)
                break
            except Exception as e:  # noqa: BLE001 — 起動の途中は繋がらない・ログインできないのが普通
                _BOXES.pop(ip, None)
                if time.time() > end:
                    raise RuntimeError(f"{node} ({ip}) did not answer SSH within {RECOVER_WAIT}s: {e}")
                time.sleep(10)
        keep_lines(b, node, lab)
        log(f"{node} {ip}: SSH ok")
    log(f"{lab}: up ({', '.join(nodes)})")
    return nodes


def lab_status(lab=LIVE_LAB):
    """素振り用ラボの様子= CML の状態と、機器ごとに SSH の口へ届くか。"""
    from cml_snapshot import Api
    try:
        api = Api()
        state = api.req("GET", f"/labs/{_cml_lab(api, lab)}").get("state")
    except Exception as e:  # noqa: BLE001
        state = f"unknown ({e})"
    nodes = live_nodes(lab)
    return {"lab": lab, "cml": state, "nodes": {n: {"ip": ip, "ssh": _reachable(ip)} for n, ip in nodes.items()},
            "keep": {n: os.path.exists(keep_path(lab, n)) for n in nodes}}


def start_drill(drill_id, lab=LIVE_LAB, recover=True):
    """お題の盤面へ戻す(モジュール冒頭の手順)。単元の機器(devices)を全部、素振り用ラボの機器に並べて盤面にする
    (お題の機器= d.device には setupCommits、ほかの機器には peerSetup の前置き)。機器どうしの線は単元の図の結線に合わせる。
    返り値= {ok, node, host, secs, notes, diff, recovered}(お題の機器の分。ほかの機器の注記は notes に足す)。"""
    from concurrent.futures import ThreadPoolExecutor
    unit, d = find_drill(drill_id)
    nodes = live_nodes(lab)
    t0 = time.time()
    plan = [(dev,) + nd for dev, nd in drill_map(d, nodes).items()]
    where = {dev: node for dev, node, _ in plan}
    want_up = set()
    for lk in (unit.get("topo") or {}).get("links") or []:
        if lk["a"] in where and lk["b"] in where:
            want_up.add(frozenset({(where[lk["a"]], lk["a_if"]), (where[lk["b"]], lk["b_if"])}))
    try:
        changed = set_links(lab, set(nodes), want_up)
    except Exception as e:  # noqa: BLE001 — 線の切り替えに失敗しても盤面は作る(注記に残す)
        changed = [f"could not set the links in CML: {e}"]
    peer = d.get("peerSetup") or {}
    with ThreadPoolExecutor(max_workers=len(plan)) as ex:
        futs = {dev: ex.submit(_start_node, unit["devices"][dev], d["setupCommits"] if dev == d["device"] and d.get("setupCommits")
                               else (peer.get(dev) if dev != d["device"] else None), node, ip, dev, recover, lab)
                for dev, node, ip in plan}
        res = {dev: f.result() for dev, f in futs.items()}
    r = res[d["device"]]
    for dev, o in res.items():
        if dev != d["device"]:
            r["notes"] += [f"{dev} ({o['node']}): {n}" for n in o["notes"]]
            r["notes"] += [f"{dev} ({o['node']}): {k}: {x}" for k in ("missing", "extra") for x in o["diff"][k]]
            r["recovered"] = r.get("recovered") or o.get("recovered")
    r["notes"] += [f"link: {c}" for c in changed if c.startswith("could not")]
    # お題の ready: [{cmd, match, wait, on}]= 盤面を作った後、show の出力が合うまで待ってから渡す(上限 90 秒・既定 60 秒)。
    # 前置きの状態(トンネルが上がっている等)の上で打つことが前提のお題に書く。★xr-m15-14: 盤面を作り終えた時点では
    # tunnel-te7 はまだ上がっておらず(約 30 秒後に up・XRd 26.1.1)、その前に帯域を変えると古い LSP が無いので落ちたままになる
    for c in d.get("ready") or []:
        _, rip = node_for(unit, c.get("on") or d["device"], nodes, d)
        wait = min(90, int(c.get("wait") or 60))
        end = time.time() + wait
        while True:
            txt = with_box(rip, lambda b, cmd=c["cmd"]: run_show(b, cmd))
            if re.search(c["match"], txt, re.M):
                break
            if time.time() >= end:
                r["notes"].append(f"not ready after {wait}s: `{c['cmd']}` does not show /{c['match']}/")
                break
            time.sleep(2)
    r.update(secs=round(time.time() - t0, 1), peers={dev: o["node"] for dev, o in res.items() if dev != d["device"]})
    return r


def _start_node(board, setup, node, ip, host, recover=True, lab=LIVE_LAB):
    """1 台の機器を盤面にする。SSH が切れていた時は 1 度だけ開き直し、それでも入れない(固まった・設定が壊れた)時は
    CML で起こし直してから作る(recover=False で止める)。"""
    for attempt in range(2):
        try:
            return _start(get_box(ip), board, setup, node, host, lab)
        except _conn_errors():
            _BOXES.pop(ip, None)
            if attempt and not recover:
                raise
    b = recover_and_connect(node, ip, lab)
    r = _start(b, board, setup, node, host, lab)
    r.update(recovered=True)
    r["notes"].insert(0, f"{node} did not answer; it was restarted in CML before building the board")
    return r


def keep_path(lab, node):
    return os.path.join(REPO, "private/cli-drill/live", lab, f"keep-{node}.cfg")


def _mgmt_ip(lines):
    """管理まわりの行から MgmtEth のアドレスを取る(無ければ None)。"""
    for blk in blocks(lines):
        if blk[0].startswith("interface MgmtEth"):
            for ln in blk[1:]:
                m = re.match(r"\s+ipv4 address (\S+) ", ln)
                if m:
                    return m.group(1)
    return None


def keep_lines(b, node, lab=LIVE_LAB):
    """管理まわりの行(KEEP_RE の塊)の正本。初めての時に機器の今の設定から採って private/(秘密の値を含むので公開しない)に
    置き、以後はいつもそれに戻す。お題でユーザ・line・ssh server を足しても、次のお題へ持ち越さないため(M2 の権限・AAA)。
    控えはラボごと(private/cli-drill/live/<ラボ>/keep-<機器>.cfg)。ラボを作り直して管理アドレスが変わっていれば採り直す
    (古い控えで commit replace すると管理 IF を失う)。採り直す時は機器が素の状態(ユーザが 1 人)であることを確かめる。"""
    p = keep_path(lab, node)
    if os.path.exists(p):
        keep = open(p, encoding="utf-8").read().split("\n")
        if _mgmt_ip(keep) == b.ip:
            return keep
    keep = [ln for blk in blocks(b.running()) if KEEP_RE.match(blk[0]) for ln in blk]
    users = [x for x in keep if x.startswith("username ")]
    if not (any(x.startswith("interface MgmtEth") for x in keep) and len(users) == 1
            and any(x.startswith("ssh server") for x in keep)):
        raise RuntimeError("the live node's running config lacks the management IF / SSH lines or has more than one user "
                           "(is it the drill lab in its first state?)")
    if _mgmt_ip(keep) != b.ip:
        raise RuntimeError(f"the management address in the running config is not {b.ip}")
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(keep))
    return keep


def _start(b, board, setup, node, host, lab=LIVE_LAB):
    t0 = time.time()
    notes = []
    b.clear_sessions()
    keep = keep_lines(b, node, lab)
    keep_blk = [ln for blk in blocks(keep) if KEEP_RE.match(blk[0]) for ln in blk]
    if not (any(x.startswith("interface MgmtEth") for x in keep_blk) and any(x.startswith("username ") for x in keep_blk)
            and any(x.startswith("ssh server") for x in keep_blk)):
        raise RuntimeError("the live node's running config lacks the management IF / user / SSH lines (is it the drill lab?)")
    commits = board.get("commits") or []
    cm = lambda c: (c.get("comment") or "").strip() or None   # noqa: E731
    if commits:
        b.clear_history()
        first, dropped = adapt(clean_cfg(commits[0]["changes"]), keep)
        items = [(first, commits[0].get("label"), cm(commits[0]), True)]
        for c in commits[1:]:
            lines, dr = xrd_only(clean_cfg(c["changes"]), keep=True)
            dropped += dr
            items.append((lines, c.get("label"), cm(c), False))
        errs = b.commits_in_one(items, keep=keep_blk)
        got_ids = sorted((c["id"], c["label"]) for c in b.commits())
        want_ids = sorted((c["id"], c.get("label")) for c in commits)
        if got_ids != want_ids:
            notes.append(f"the commit IDs/labels differ from the board record: {got_ids} vs {want_ids}")
    else:
        cfg, dropped = adapt(clean_cfg(board["running"]), keep)
        errs = b.commit(cfg, replace=True, keep=keep_blk)
        b.clear_history()
    notes += [f"not on XRd, left out: {x}" for x in dropped]
    notes += [f"rejected while building the board: {e}" for e in errs]
    want, _ = adapt(clean_cfg(board["running"]), keep)
    got = b.running()
    # 既定の値の行(no shutdown)は running-config に出ないので照合から外す(学習ラボのテンプレートが書いている)
    # mode を書かない `bundle id N` は running-config では `bundle id N mode on` と出る(XRT-06)。
    # `clear X` の秘密は running-config では `encrypted <暗号化した値>` と出る(XRT-09・10 の LDP の password・
    # XRT-15 の snmp-server user の auth と priv)
    on = lambda x: re.sub(r" (?:clear|encrypted) \S+", " <secret>",   # noqa: E731
                          re.sub(r"( bundle id \d+)$", r"\1 mode on", x))
    # 入れ物だけの行(ほかの行の頭になっている行)は外し、末端の行で比べる(`neighbor X password …` を XR は
    # `neighbor` の下に入れ子で表示する= 入れ物の行 `mpls ldp neighbor` が増えて見える)
    leaves = lambda s: {x for x in s if not any(y.startswith(x + " ") for y in s)}   # noqa: E731
    fw = leaves({on(x) for x in flatten(want) if not x.endswith(" no shutdown")})
    fg = leaves({on(x) for x in flatten(got)})
    diff = {"missing": sorted(fw - fg), "extra": sorted(fg - fw)}
    if setup:
        b.commits_in_one([(sc["lines"].split("\n"), sc.get("label"), sc.get("comment"), False) for sc in setup])
    # ★BGP が起動したばかりだと、IGP の収束の知らせ(IGP notification)を受けるまで最良パスを選ばない。IS-IS の盤面では
    #   約 300 秒かかる(XRd 26.1.1 で実測・update-delay や IS-IS を同時に起こしても縮まない)。画面に知らせを出す
    #   盤面を作った直後は BGP のプロセスがまだ表示に出ない(何も出ない)ので、「IGPs notified」が出ていなければ知らせる
    bgp_wait = any(x.startswith("router bgp ") for x in got) and \
        "IGPs notified" not in run_show(b, "show bgp process | include IGP notification")
    return {"ok": True, "node": node, "host": host, "secs": round(time.time() - t0, 1), "notes": notes, "diff": diff,
            "bgpWait": bgp_wait}


def run_show(b, cmd):
    out = b.send(cmd, 60)
    lines = out.split("\n")
    return "\n".join(lines[1:-1]) if len(lines) > 2 else out   # エコーの行と最後のプロンプトを除く


def drill_state(drill_id, lab=LIVE_LAB):
    """判定の材料。show の確かめ(d.show: [{cmd, match, wait, on}])は、合うまで wait 秒(上限 60)まで 2 秒おきに取り直す
    (トンネルが上がる・隣接が張れるまでの間)。判定そのものは画面の checkDrill(iosxr.js)が同じ正規表現で行う。"""
    unit, d = find_drill(drill_id)
    nodes = live_nodes(lab)
    node, ip = node_for(unit, d["device"], nodes, d)

    def shows():
        out = []
        for c in d.get("show") or []:
            _, sip = node_for(unit, c.get("on") or d["device"], nodes, d)
            end = time.time() + min(60, int(c.get("wait") or 0))
            while True:
                txt = with_box(sip, lambda b: run_show(b, c["cmd"]))
                if re.search(c["match"], txt, re.M) or time.time() >= end:
                    break
                time.sleep(2)
            out.append({"cmd": c["cmd"], "out": txt})
        return out
    st = with_box(ip, lambda b: {"node": node, "running": flatten(b.running()), "history": b.commits(), "trial": b.trial()})
    st["shows"] = shows()
    return st


# ---------------------------------------------------------------- 打った行の記録(端末の出力から 1 行を組み立てる)
class LineTracker:
    """機器の出力(エコー)から今の行を組み立て、Enter で確定した「プロンプト＋コマンド」の行を記録する。
    XR のエコーは \\b(左へ)・\\r(行頭)・上書き・空白だけで行を直す(2026-11-24 XR2 で Tab・?・BackSpace・矢印・Ctrl-A/E/U を実測)。
    Enter を押した数だけ、確定したプロンプトの行を記録する(? の一覧の前の行は Enter ではないので記録しない)。"""

    # 機器が行を受け付けなかった印(XRd 26.1.1 で採った文言)。打った行のすぐ後(2 行以内。Invalid input は ^ の印の行の次)に出たら、その行に err を付ける。
    # お題の cmd の確かめは err の行を数えない(iosxr.js の checkDrill。略した語を通すかわりに、弾かれた行で通らないように・BL-291)
    PARSE_ERR = re.compile(r"^% (?:Invalid input detected|Ambiguous command|Incomplete command)")

    def __init__(self):
        self.cur, self.pos, self.esc, self.pending = [], 0, None, 0
        self.mode = "exec"
        self.log = []
        self.last, self.after = None, 0

    def typed(self, data):
        s = data.decode("latin-1").replace("\r\n", "\r").replace("\n", "\r")
        self.pending += s.count("\r")

    def output(self, data):
        for ch in data.decode("utf-8", "replace"):
            if self.esc is not None:
                self.esc += ch
                if len(self.esc) == 2 and ch != "[":
                    self.esc = None
                elif len(self.esc) > 2 and "@" <= ch <= "~":
                    self._csi(self.esc[2:-1], ch)
                    self.esc = None
                continue
            if ch == "\x1b":
                self.esc = ch
            elif ch == "\r":
                self.pos = 0
            elif ch == "\n":
                self._final()
            elif ch == "\b":
                self.pos = max(0, self.pos - 1)
            elif ch >= " ":
                if self.pos < len(self.cur):
                    self.cur[self.pos] = ch
                else:
                    self.cur.extend(" " * (self.pos - len(self.cur)))
                    self.cur.append(ch)
                self.pos += 1
        m = PROMPT_RE.match("".join(self.cur))
        if m:
            self.mode = m.group(2) or "exec"

    def _csi(self, arg, fin):
        n = int(arg) if arg.isdigit() else 1
        if fin == "K":
            del self.cur[self.pos:]
        elif fin == "D":
            self.pos = max(0, self.pos - n)
        elif fin == "C":
            self.pos += n

    def _final(self):
        line = "".join(self.cur).rstrip()
        self.cur, self.pos = [], 0
        m = PROMPT_RE.match(line)
        if m:
            self.mode = m.group(2) or "exec"
            self.last = None
            if self.pending > 0:
                self.pending -= 1
                cmd = m.group(3)
                if not cmd.rstrip().endswith("?"):
                    self.last, self.after = {"line": cmd, "mode": self.mode, "t": round(time.time(), 3)}, 0
                    self.log.append(self.last)
        else:
            if self.last is not None:
                self.after += 1
                if self.after <= 2 and self.PARSE_ERR.match(line.strip()):
                    self.last["err"] = True
            if self.pending > 0 and QUESTION_RE.search(line):
                self.pending -= 1


# ---------------------------------------------------------------- ワークスペースの経路(aiohttp)
def _same_origin(request):
    from urllib.parse import urlparse
    origin = request.headers.get("Origin")
    return origin is None or urlparse(origin).netloc == request.headers.get("Host")


def _reachable(ip, port=22, timeout=1.0):
    try:
        with socket.create_connection((ip, port), timeout):
            return True
    except OSError:
        return False


_RELOAD = globals().get("_RELOAD", {"mtime": None})


def _reload_if_changed():
    """このファイルが書き換わっていたら、モジュールを読み込み直す(ワークスペースを再起動せずに素振りの処理を直せるように)。
    経路の受け手(add_routes の中の関数)はモジュールの関数を名前で呼ぶので、読み込み直した後は新しい処理が使われる。
    受け手そのものの中身だけは古いまま(経路を変えた時は再起動が要る)。文法の誤りがあれば読み込み直さない。"""
    import importlib
    import py_compile
    mod = sys.modules.get(__name__)
    try:
        mt = os.path.getmtime(__file__)
    except OSError:
        return
    if _RELOAD["mtime"] is None:
        _RELOAD["mtime"] = mt
        return
    if mt == _RELOAD["mtime"] or mod is None:
        return
    _RELOAD["mtime"] = mt
    try:
        py_compile.compile(__file__, doraise=True)
        importlib.reload(mod)
        print(f"xr_drill_live: reloaded ({time.strftime('%H:%M:%S')})", flush=True)
    except Exception as e:  # noqa: BLE001 — 読み込み直せなければ前の処理のまま続ける
        print(f"xr_drill_live: not reloaded: {e}", flush=True)


def add_routes(app, lab=None):
    """lab_console の make_app から呼ぶ。素振り用ラボの状態は app["drill_live"] に持つ。"""
    from aiohttp import WSMsgType, web
    import asyncssh
    lab = lab or LIVE_LAB
    st = {"lab": lab, "locks": {}, "trackers": {}, "started": {}}
    app["drill_live"] = st

    def lock(node):
        return st["locks"].setdefault(node, asyncio.Lock())

    async def h_page(request):
        p = os.path.join(SITE, "index.html")
        if not os.path.exists(p):
            return web.Response(status=404, text="the drill site is not built (topologies/cli_drill.py build)")
        return web.Response(text=open(p, encoding="utf-8").read(), content_type="text/html")

    async def h_file(request):
        name = request.match_info["name"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name.startswith("."):
            return web.Response(status=404)
        p = os.path.join(SITE, name)
        if not os.path.isfile(p):
            return web.Response(status=404)
        if name.endswith(".html"):
            return web.Response(text=open(p, encoding="utf-8").read(), content_type="text/html")
        return web.FileResponse(p, headers={"Cache-Control": "no-cache"})

    async def h_live(request):
        _reload_if_changed()
        nodes = live_nodes(lab)
        if not nodes:
            return web.json_response({"ok": False, "why": f"the drill lab {lab} is not provisioned"})
        loop = asyncio.get_running_loop()
        up = {n: await loop.run_in_executor(None, _reachable, ip) for n, ip in nodes.items()}
        return web.json_response({"ok": all(up.values()), "lab": lab, "nodes": up})

    def resolve(drill_id):
        unit, d = find_drill(drill_id)
        node, ip = node_for(unit, d["device"], live_nodes(lab), d)
        return unit, d, node, ip

    async def h_start(request):
        _reload_if_changed()
        if not _same_origin(request):
            return web.Response(status=403, text="cross-origin")
        try:
            drill_id = (await request.json()).get("drill", "")
            _, _, node, _ = resolve(drill_id)
        except Exception as e:  # noqa: BLE001
            return web.json_response({"ok": False, "error": str(e)})
        if lock(node).locked():
            return web.json_response({"ok": False, "busy": True})
        async with lock(node):
            try:
                r = await asyncio.get_running_loop().run_in_executor(None, start_drill, drill_id, lab)
            except Exception as e:  # noqa: BLE001
                return web.json_response({"ok": False, "error": f"{type(e).__name__}: {e}"})
            st["trackers"][node] = LineTracker()       # 打った行の記録はお題を始めるたびに空に
            st["started"][node] = drill_id
            return web.json_response(r)

    async def h_state(request):
        _reload_if_changed()
        drill_id = request.query.get("drill", "")
        try:
            _, _, node, _ = resolve(drill_id)
        except Exception as e:  # noqa: BLE001
            return web.json_response({"ok": False, "error": str(e)})
        async with lock(node):
            try:
                r = await asyncio.get_running_loop().run_in_executor(None, drill_state, drill_id, lab)
            except Exception as e:  # noqa: BLE001
                return web.json_response({"ok": False, "error": f"{type(e).__name__}: {e}"})
        tr = st["trackers"].get(node) or LineTracker()
        r.update(ok=True, mode=tr.mode, log=tr.log, started=st["started"].get(node))
        return web.json_response(r)

    async def h_ws(request):
        _reload_if_changed()
        if not _same_origin(request):
            return web.Response(status=403, text="cross-origin")
        try:
            _, _, node, ip = resolve(request.query.get("drill", ""))
            cols = min(400, max(20, int(request.query.get("cols", 100))))
            rows = min(200, max(5, int(request.query.get("rows", 24))))
        except Exception as e:  # noqa: BLE001
            return web.Response(status=404, text=str(e))
        ws = web.WebSocketResponse(heartbeat=30, max_msg_size=1 << 20)
        await ws.prepare(request)
        user, pw = creds()
        try:
            conn = await asyncssh.connect(ip, username=user, password=pw, known_hosts=None, client_keys=None,
                                          keepalive_interval=30, connect_timeout=15)
            proc = await conn.create_process(encoding=None, term_type="xterm-256color", term_size=(cols, rows))
        except Exception as e:  # noqa: BLE001
            await ws.send_str(f"[bridge] cannot open a session on {node}: {e or type(e).__name__}")
            await ws.close()
            return ws
        tr = st["trackers"].setdefault(node, LineTracker())

        async def dev_to_ws():
            while True:
                data = await proc.stdout.read(65536)
                if not data:
                    break
                st["trackers"].get(node, tr).output(data)
                await ws.send_bytes(data)

        async def ws_to_dev():
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    st["trackers"].get(node, tr).typed(msg.data)
                    proc.stdin.write(msg.data)
                elif msg.type == WSMsgType.TEXT:
                    try:
                        c, r = json.loads(msg.data)["resize"]
                        proc.change_terminal_size(int(c), int(r))
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    break

        tasks = [asyncio.ensure_future(dev_to_ws()), asyncio.ensure_future(ws_to_dev())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in tasks:
                t.cancel()
            conn.close()
            if not ws.closed:
                await ws.close(message=b"session closed")
        return ws

    app.router.add_get("/drill/", h_page)
    app.router.add_get("/drill/{name}", h_file)
    app.router.add_get("/api/drill/live", h_live)
    app.router.add_post("/api/drill/start", h_start)
    app.router.add_get("/api/drill/state", h_state)
    app.router.add_get("/ws/drill", h_ws)
    return app


# ---------------------------------------------------------------- 試験: 開始 → 答えの例を端末から打つ → 材料 → 判定(iosxr.js)
def live_drills():
    out = []
    for u in bundle()["units"]:
        if u.get("os") != "iosxr":
            continue
        for s in u["sections"]:
            for d in s["drills"]:
                if d.get("live", True):
                    out.append(d["id"])
    return out


async def _e2e_one(session, base, drill_id, log, blank=False, answer=None):
    import aiohttp
    t0 = time.time()
    async with session.post(f"{base}/api/drill/start", json={"drill": drill_id}) as r:
        st = await r.json()
    log(f"== {drill_id} start ok={st.get('ok')} {st.get('secs')}s node={st.get('node')}"
        f" notes={len(st.get('notes') or [])} diff=-{len((st.get('diff') or {}).get('missing', []))}/+{len((st.get('diff') or {}).get('extra', []))}")
    for n in st.get("notes") or []:
        log(f"   note: {n[:300]}")
    for k in ("missing", "extra"):
        for x in (st.get("diff") or {}).get(k, []):
            log(f"   {k}: {x}")
    if not st.get("ok"):
        log(f"   error: {st.get('error')}")
        return None
    _, d = find_drill(drill_id)
    async with session.ws_connect(f"{base}/ws/drill?drill={drill_id}&cols=200&rows=50") as ws:
        buf = []

        async def drain(quiet=0.8, limit=30):
            end = time.time() + limit
            while time.time() < end:
                try:
                    msg = await ws.receive(timeout=quiet)
                except asyncio.TimeoutError:
                    tail = "".join(buf)[-200:].replace("\r", "")
                    if re.search(r"(#|\]:)\s*$", tail):
                        return
                    continue
                if msg.type == aiohttp.WSMsgType.BINARY:
                    buf.append(msg.data.decode("utf-8", "replace"))
                elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                    return
        await drain(1.5)
        for ln in ([] if blank else (answer if answer is not None else d.get("answer") or "").split("\n")):
            await ws.send_bytes((ln + "\r").encode())
            await drain()
        transcript = "".join(buf)
    async with session.get(f"{base}/api/drill/state", params={"drill": drill_id}) as r:
        state = await r.json()
    log(f"   typed {len(state.get('log') or [])} lines・mode={state.get('mode')}・trial={state.get('trial')}・{time.time() - t0:.0f}s")
    return {"state": state, "transcript": transcript}


def e2e(ids):
    """ワークスペースを起こさず、この経路だけの小さなサーバをこのプロセスで立てて試す。
    --blank= 何も打たずに確かめる(判定が甘すぎないかの試験。全部のお題で NG が出るのが正しい)。
    --alt= お題の altAnswers(別の正しい書き方・略した語など)を 1 つずつ打って、どれも満たすかを確かめる(BL-291。
    結果の名前は <ID>#<番号>。ID を並べなければ altAnswers を持つお題の全部)。"""
    blank = "--blank" in ids
    alt = "--alt" in ids
    ids = [i for i in ids if i not in ("--blank", "--alt")]
    import aiohttp
    from aiohttp import web
    import functools
    import http.server
    import subprocess
    import tempfile
    import html as _h
    sys.path.insert(0, os.path.join(REPO, "topologies"))
    from cli_drill import chrome_bin
    ids = ids or live_drills()
    runs = [(i, i, None) for i in ids]          # (結果の名前, お題, 打つ答え= None なら answer)
    if alt:
        runs = [(f"{i}#{n}", i, a) for i in ids for n, a in enumerate(find_drill(i)[1].get("altAnswers") or [], 1)]
        ids = [k for k, _, _ in runs]
    outdir = os.path.join(REPO, "private/cli-drill/live")
    os.makedirs(outdir, exist_ok=True)
    logf = open(os.path.join(outdir, f"e2e-{time.strftime('%Y%m%d-%H%M%S')}.log"), "w", encoding="utf-8")

    def log(s):
        print(s, flush=True)
        logf.write(s + "\n")

    async def run():
        app = add_routes(web.Application())
        runner = web.AppRunner(app)
        await runner.setup()
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        site = web.TCPSite(runner, "127.0.0.1", port)
        await site.start()
        res = {}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600)) as sess:
                for key, i, ans in runs:
                    res[key] = await _e2e_one(sess, f"http://127.0.0.1:{port}", i, log, blank, ans)
        finally:
            await runner.cleanup()
        return res

    res = asyncio.run(run())
    with open(os.path.join(outdir, "e2e-transcripts.json"), "w", encoding="utf-8") as fh:
        json.dump({k: (v or {}).get("transcript") for k, v in res.items()}, fh, ensure_ascii=False, indent=1)
    states = {k: v["state"] for k, v in res.items() if v}
    with open(os.path.join(outdir, "e2e-states.json"), "w", encoding="utf-8") as fh:   # お題の確かめの行を起こす材料
        json.dump(states, fh, ensure_ascii=False, indent=1)
    # 判定は素振り台と同じ iosxr.js の checkDrill(見えないブラウザで tests/live.html)
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("iosxr.js", "bundle.json"):
            with open(os.path.join(SITE, name), "rb") as src, open(os.path.join(tmp, name), "wb") as dst:
                dst.write(src.read())
        with open(os.path.join(REPO, "games/cli-drill/tests/live.html"), "rb") as src, open(os.path.join(tmp, "live.html"), "wb") as dst:
            dst.write(src.read())
        json.dump(states, open(os.path.join(tmp, "states.json"), "w", encoding="utf-8"), ensure_ascii=False)
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp)
        h.log_message = lambda *a, **k: None
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as prof:
            cmd = [chrome_bin(), "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={prof}",
                   "--virtual-time-budget=20000", "--dump-dom", f"http://127.0.0.1:{port}/live.html"]
            dom = subprocess.run(cmd, capture_output=True, text=True, timeout=120).stdout
        srv.shutdown()
    m = re.search(r'<pre id="selftest"[^>]*>(.*?)</pre>', dom, re.S)
    txt = _h.unescape(m.group(1)) if m else "NG 判定の結果が出なかった\nNG 1"
    for ln in txt.splitlines():
        log(ln)
    missing = [i for i in ids if i not in states]
    if missing:
        log(f"NG 開始できなかったお題: {missing}")
    if blank:   # 何も打たない時は、どのお題も少なくとも 1 項目は満たさないのが正しい
        passed = [i for i in states if not re.search(rf"^NG {re.escape(i)} ", txt, re.M)]
        log(f"何も打たずに通ってしまったお題: {passed or 'なし'}")
        return 0 if not passed and not missing else 1
    return 0 if txt.splitlines()[-1] == "NG 0" and not missing else 1


def uitest(ids):
    """画面の試験: 見えないブラウザ(DevTools プロトコル)で /drill/?drill=<ID> を開き、実機モードで「始める」→ xterm に
    答えの例を打つ → 「確かめる」→ 「満たしています」が出るか。経路(add_routes)と xterm の配り物だけのサーバをこのプロセスで立てる。"""
    import aiohttp
    from aiohttp import web
    import subprocess
    import tempfile
    from cli_drill import chrome_bin
    ids = ids or ["xr-m0-1"]
    assets = os.path.join(REPO, "topologies", "assets")

    base_env = os.environ.get("CCNP_DRILL_UITEST_BASE")   # 動いているワークスペースを試す時(例 http://10.1.10.3:8897)

    async def run():
        runner = None
        if base_env:
            base = base_env.rstrip("/")
        else:
            app = add_routes(web.Application())
            for name in ("xterm.js", "xterm.css", "addon-fit.js"):
                app.router.add_get(f"/vendor/{name}", lambda _r, p=os.path.join(assets, name): web.FileResponse(p))
            runner = web.AppRunner(app)
            await runner.setup()
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
            s.close()
            await web.TCPSite(runner, "127.0.0.1", port).start()
            base = f"http://127.0.0.1:{port}"
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        dport = s.getsockname()[1]
        s.close()
        prof = tempfile.mkdtemp()
        chrome = subprocess.Popen([chrome_bin(), "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={prof}",
                                   f"--remote-debugging-port={dport}", "--window-size=1100,1300", "about:blank"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        bad = 0
        try:
            async with aiohttp.ClientSession() as sess:
                for _ in range(50):
                    try:
                        async with sess.get(f"http://127.0.0.1:{dport}/json/list") as r:
                            pages = [p for p in await r.json() if p.get("type") == "page"]
                        if pages:
                            break
                    except aiohttp.ClientError:
                        pass
                    await asyncio.sleep(0.2)
                async with sess.ws_connect(pages[0]["webSocketDebuggerUrl"], max_msg_size=1 << 24) as cdp:
                    seq = [0]

                    async def call(method, **params):
                        seq[0] += 1
                        mid = seq[0]
                        await cdp.send_json({"id": mid, "method": method, "params": params})
                        while True:
                            m = await cdp.receive_json()
                            if m.get("id") == mid:
                                return m.get("result", {})

                    async def js(expr):
                        r = await call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
                        return (r.get("result") or {}).get("value")

                    async def wait(expr, limit=60):
                        end = time.time() + limit
                        while time.time() < end:
                            if await js(expr):
                                return True
                            await asyncio.sleep(0.3)
                        return False

                    async def key_enter():
                        for typ in ("keyDown", "keyUp"):
                            await call("Input.dispatchKeyEvent", type=typ, key="Enter", code="Enter",
                                       windowsVirtualKeyCode=13, **({"text": "\r"} if typ == "keyDown" else {}))

                    rows = "(document.querySelector('.xterm-rows')||{}).innerText||''"
                    for drill_id in ids:
                        _, d = find_drill(drill_id)
                        res = []
                        await call("Page.navigate", url=f"{base}/drill/?drill={drill_id}&lang=ja")
                        ok = await wait("!!document.getElementById('xstart') && !document.getElementById('xt').hidden"
                                        " && !document.getElementById('xstart').hidden", 20)
                        res.append(("実機モードで開き「始める」が出る", ok))
                        res.append(("打つ相手の切替が出る", bool(await js("!document.getElementById('modebar').hidden"))))
                        await js("document.getElementById('xstart').click()")
                        ok = await wait("document.getElementById('xcover').hidden", 120)
                        res.append(("盤面を用意して端末を開く", ok))
                        ok = await wait(f"/RP\\/0\\/RP0\\/CPU0:{d['device']}#/.test({rows})", 30)
                        res.append((f"端末に {d['device']} のプロンプトが出る", ok))
                        await js("document.querySelector('.xterm-helper-textarea').focus()")
                        for ln in (d.get("answer") or "").split("\n"):
                            if ln:
                                await call("Input.insertText", text=ln)
                            await key_enter()
                            await asyncio.sleep(1.2)
                        await asyncio.sleep(1.5)
                        await js("document.getElementById('check').click()")
                        ok = await wait("!document.getElementById('res').hidden && /✓ お題を満たしています/.test(document.getElementById('res').innerText)", 30)
                        res.append(("確かめると「お題を満たしています」", ok))
                        if not ok:
                            print("   res:", await js("document.getElementById('res').innerText"))
                            print("   term:", (await js(rows))[-800:])
                        if await js("document.getElementById('msim').disabled"):
                            # 実機だけのお題(liveOnly)= シミュレータへは切り替えられない
                            await js("document.getElementById('msim').click()")
                            await asyncio.sleep(0.5)
                            ok = await js("document.getElementById('term').hidden && !document.getElementById('xt').hidden")
                            res.append(("実機だけのお題はシミュレータへ切り替わらない", ok))
                        else:
                            await js("document.getElementById('msim').click()")
                            ok = await wait("!document.getElementById('term').hidden && document.getElementById('xt').hidden", 5)
                            res.append(("シミュレータへ切り替えられる", ok))
                            await js("document.getElementById('mlive').click()")
                        for name, ok in res:
                            print(f"{'OK' if ok else 'NG'} {drill_id} {name}", flush=True)
                            bad += not ok
        finally:
            chrome.terminate()
            if runner:
                await runner.cleanup()
        print(f"NG {bad}")
        return bad

    return 1 if asyncio.run(run()) else 0


def readtest(args):
    """読み物の区切り(:::drill)から実機で開く試験。動いているポータルの読み物のページを見えないブラウザで開き、お題の
    ボタンを押す → 枠がワークスペース(8897)の /drill/ で開く → 枠の中で「始める」→ 答えの例を打つ → 「確かめる」→
    「満たしています」・枠の高さが中身に合う(postMessage)。args= <本>/<ページ> <お題 ID>(既定 xr/00-m0-finding-your-way xr-m0-1)。
    ポータル= 環境変数 CCNP_DRILL_READ_BASE(既定 http://10.1.10.3:8899)。"""
    import aiohttp
    import subprocess
    import tempfile
    from cli_drill import chrome_bin
    page = args[0] if args else "xr/00-m0-finding-your-way"
    drill_id = args[1] if len(args) > 1 else "xr-m0-1"
    portal = os.environ.get("CCNP_DRILL_READ_BASE", "http://10.1.10.3:8899").rstrip("/")
    _, d = find_drill(drill_id)

    async def run():
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        dport = s.getsockname()[1]
        s.close()
        prof = tempfile.mkdtemp()
        chrome = subprocess.Popen([chrome_bin(), "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={prof}",
                                   f"--remote-debugging-port={dport}", "--window-size=1100,1400", "about:blank"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        res = []
        try:
            async with aiohttp.ClientSession() as sess:
                pages = []
                for _ in range(50):
                    try:
                        async with sess.get(f"http://127.0.0.1:{dport}/json/list") as r:
                            pages = [p for p in await r.json() if p.get("type") == "page"]
                        if pages:
                            break
                    except aiohttp.ClientError:
                        pass
                    await asyncio.sleep(0.2)
                async with sess.ws_connect(pages[0]["webSocketDebuggerUrl"], max_msg_size=1 << 24) as cdp:
                    seq = [0]

                    async def call(method, **params):
                        seq[0] += 1
                        mid = seq[0]
                        await cdp.send_json({"id": mid, "method": method, "params": params})
                        while True:
                            m = await cdp.receive_json()
                            if m.get("id") == mid:
                                return m.get("result", {})

                    async def js(expr, ctx=None):
                        kw = {"contextId": ctx} if ctx else {}
                        r = await call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True, **kw)
                        return (r.get("result") or {}).get("value")

                    async def wait(expr, limit=60, ctx=None):
                        end = time.time() + limit
                        while time.time() < end:
                            if await js(expr, ctx):
                                return True
                            await asyncio.sleep(0.3)
                        return False

                    await call("Page.enable")
                    await call("Page.navigate", url=f"{portal}/_read/{page}.html")
                    btn = f"document.querySelector('button[data-drill=\"{drill_id}\"]')"
                    ok = await wait(f"!!{btn}", 20)
                    res.append(("読み物のページにお題のボタンがある", ok))
                    await js(f"{btn}.click()")
                    fr = f"{btn}.closest('.drillbreak').querySelector('iframe')"
                    ok = await wait(f"/:8897\\/drill\\/\\?drill=/.test({fr}.src)", 10)
                    res.append(("枠がワークスペース(8897)の /drill/ で開く", ok))
                    fid = None
                    for _ in range(60):
                        tree = (await call("Page.getFrameTree"))["frameTree"]
                        for ch in tree.get("childFrames") or []:
                            if f"/drill/?drill={drill_id}" in ch["frame"].get("url", ""):
                                fid = ch["frame"]["id"]
                        if fid:
                            break
                        await asyncio.sleep(0.3)
                    ctx = (await call("Page.createIsolatedWorld", frameId=fid, worldName="t"))["executionContextId"] if fid else None
                    ok = bool(ctx) and await wait("!!document.getElementById('xstart') && !document.getElementById('xstart').hidden"
                                                  " && !document.getElementById('modebar').hidden", 20, ctx)
                    res.append(("枠の中が実機モードで「始める」が出る", ok))
                    if ctx:
                        await js("document.getElementById('xstart').click()", ctx)
                        ok = await wait("document.getElementById('xcover').hidden", 120, ctx)
                        rows = "(document.querySelector('.xterm-rows')||{}).innerText||''"
                        ok = ok and await wait(f"/RP\\/0\\/RP0\\/CPU0:{d['device']}#/.test({rows})", 30, ctx)
                        res.append((f"枠の中の端末に {d['device']} のプロンプトが出る", ok))
                        await js("document.querySelector('.xterm-helper-textarea').focus()", ctx)
                        for ln in (d.get("answer") or "").split("\n"):
                            if ln:
                                await call("Input.insertText", text=ln)
                            for typ in ("keyDown", "keyUp"):
                                await call("Input.dispatchKeyEvent", type=typ, key="Enter", code="Enter", windowsVirtualKeyCode=13,
                                           **({"text": "\r"} if typ == "keyDown" else {}))
                            await asyncio.sleep(1.2)
                        await asyncio.sleep(1.5)
                        await js("document.getElementById('check').click()", ctx)
                        ok = await wait("/✓/.test(document.getElementById('res').innerText||'') && !document.getElementById('res').hidden", 30, ctx)
                        res.append(("枠の中で確かめると満たしている", ok))
                        if not ok:
                            print("   res:", await js("document.getElementById('res').innerText", ctx))
                    h = await js(f"parseInt({fr}.style.height||'0')")
                    res.append((f"枠の高さが中身に合う({h}px)", bool(h) and h > 300))
        finally:
            chrome.terminate()
        bad = 0
        for name, ok in res:
            print(f"{'OK' if ok else 'NG'} {page} {drill_id} {name}", flush=True)
            bad += not ok
        print(f"NG {bad}")
        return bad

    return 1 if asyncio.run(run()) else 0


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    if a[0] == "up":
        lab_up(a[1] if len(a) > 1 else LIVE_LAB)
        return 0
    if a[0] == "status":
        print(json.dumps(lab_status(a[1] if len(a) > 1 else LIVE_LAB), ensure_ascii=False, indent=1))
        return 0
    if a[0] == "start" and len(a) == 2:
        print(json.dumps(start_drill(a[1]), ensure_ascii=False, indent=1))
        return 0
    if a[0] == "state" and len(a) == 2:
        print(json.dumps(drill_state(a[1]), ensure_ascii=False, indent=1))
        return 0
    if a[0] == "e2e":
        return e2e(a[1:])
    if a[0] == "uitest":
        return uitest(a[1:])
    if a[0] == "readtest":
        return readtest(a[1:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
