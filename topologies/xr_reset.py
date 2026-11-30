#!/usr/bin/env python3
"""IOS XR のノードを「構築直後」の設定へ戻す(学習モードのやり直し・BL-254)。

学習用のラボ(XRT-*)を作り直さずに最初から解き直すための道具。XR のコミット履歴を使う:
構築の最後にいまのコミット ID を戻り先として記録し、やり直す時はそこへ `rollback configuration to-exclude <ID>` する
(★`to <ID>` は「その回も含めて取り消す」= 1 つ戻りすぎる。2026-10-18 に修正)。
相手役の IOS は課題で変えない約束なので戻さない(戻すのは problem.yml で iosxr の機器と xe_reset_nodes だけ)。
サーバ(Linux)は problem.yml の `linux_reset_exec` に書いたコマンドで戻す(課題でサーバの上も作業するラボ= XRT-15)。

  xr_reset.py --repo <リポ> --problem <ID> record [--nodes XR01,…] [--id <コミット ID>]
      いまの最新のコミット ID を topologies/_generated/<ID>/xr_baseline.yml に書く(lab_up.yml が構築の最後に呼ぶ)。
      --id は手で戻り先を決める時(記録の無い、前から動いているラボ)。
  xr_reset.py --repo <リポ> --problem <ID> reset [--nodes XR01,…]
      記録した ID へ戻す。ID が履歴に無い(作り直した後の古い記録など)時は何もせずに失敗する。

接続は管理 IF の SSH(採点と同じ経路)。コンソールは解答者が使っている同じ回線なので使わない。
資格情報は環境変数 NODE_USER / NODE_PASS(ansible の ansible_user / ansible_ssh_pass)。
★管理 IF の SSH を課題の設定で塞いでしまった時は戻せない(その時は作り直す)。
★XRd は初期設定(first-boot.cfg)がコミット履歴に残らず、構築直後の履歴が空(BL-250)。その時は戻り先を
  `first-boot` と記録し、やり直しは「履歴でいちばん古いコミットの手前」へ戻す(`rollback configuration to <最古の ID>`= その回も含めて取り消す)。
  XR が保持する履歴の件数を超えてコミットすると最古の分が消え、そこへは戻れなくなる(その時は作り直す)。
★設定を戻しても、相手と交換済みの状態(BGP の OPEN で交換した機能など)はセッションに残る。problem.yml の
  `xr_reset_exec: {<NODE>: [<CLI の行>, …]}` に書いた行を、戻した後にそのノードで順に流す(XRT-06= `clear bgp 10.255.0.12`
  でグレースフル リスタートの交換を白紙に戻す)。configure … commit … end も書ける。
  IOS XR 以外のノード(相手役の IOS)も書ける。XR を戻した後に管理 IF の SSH で流す(XRT-08= 戻した直後は経路を失った
  BGP セッションが保持時間の 180 秒だけ残り、確認が古い状態を読むので `clear ip bgp …` で消す)。
★IOS XE の機器(problem.yml の `xe_reset_nodes: [XE1, …]`・XRT-12 の Catalyst 8000V)も戻せる(2026-11-01)。記録= running-config を
  `bootflash:lab-baseline.cfg` に写す/戻す= `configure replace bootflash:lab-baseline.cfg force`(差分を当てる・数パス)。
  IOL(XRT-16 の PE4 とホスト役)は bootflash: が無いので `unix:lab-baseline.cfg`(2026-11-18)。
  IOS XE には XR のコミット履歴が無いので、構築直後の設定を丸ごとファイルで控える形にした。
`xe_reset_pre: {<NODE>: [<実行モードの行>, …]}` に書いた行を、IOS XE の configure replace の前に流す(状態があると設定の削除を拒む機能用・XRT-19= `clear nat64 translations all`)。
★Linux のノード(problem.yml の `linux_reset_exec: {<NODE>: [<シェルのコマンド>, …]}`・2026-11-14)は、XR と IOS XE を
  戻した後に管理 IF の SSH(ラボのアカウント)で順に流す(bash -lc・終了コードが 0 以外なら失敗扱い)。中身は問題ごと
  (XRT-15= 構築の時に置いた `/usr/local/sbin/lab-reset` を sudo で呼ぶ= 配ったファイルを控えから戻し、受け手のログを空にし、
  学ぶ側が起動したプログラムを止める)。XR を戻した後に流すのは、戻す前の XR が送ったもの(テレメトリなど)を残さないため。
★XR の rollback は、同じコマンドの形の置き換え(`set-overload-bit` → `set-overload-bit on-startup wait-for-bgp`)を戻さない
  (26.1.1 実測。巻き戻しの差分にその行が出ない)。そういう行は xr_reset_exec で初期の形を入れ直す。
"""
import argparse
import os
import re
import shlex
import sys
import time

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from login_probe import Shell, connect  # noqa: E402



FIRST_BOOT = "first-boot"   # 構築直後の履歴が空(XRd)= 戻り先は最古のコミットの手前
XE_FILE = "bootflash:lab-baseline.cfg"   # IOS XE の戻り先(構築直後の running-config の写し)
IOL_FILE = "unix:lab-baseline.cfg"      # IOL には bootflash: が無い → unix: に置く(configure replace も効く・2026-11-18 XRT-16 で確認)


def xr_nodes(repo, problem, only):
    """戻す機器= iosxr の機器+ xe_reset_nodes(IOS XE)。"""
    pmeta = yaml.safe_load(open(os.path.join(repo, "problems", problem, "problem.yml"), encoding="utf-8"))
    fams = pmeta.get("node_image_families") or {}
    xe = pmeta.get("xe_reset_nodes") or []
    nodes = [n for n in pmeta["target_nodes"] if fams.get(n) == "iosxr" or n in xe]
    return [n for n in nodes if n in only.split(",")] if only else nodes


def is_xe(repo, problem, node):
    pmeta = yaml.safe_load(open(os.path.join(repo, "problems", problem, "problem.yml"), encoding="utf-8"))
    return node in (pmeta.get("xe_reset_nodes") or [])


def xe_file(repo, problem, node):
    """IOS XE の控えの置き場。IOL(image_family が iol の機器)は unix:、それ以外(Cat8000V)は bootflash:。"""
    pmeta = yaml.safe_load(open(os.path.join(repo, "problems", problem, "problem.yml"), encoding="utf-8"))
    fam = (pmeta.get("node_image_families") or {}).get(node, pmeta.get("image_family"))
    return IOL_FILE if fam == "iol" else XE_FILE


def xe_record(sh, path=XE_FILE):
    ask = r"(\?|\[confirm\])\s*$"   # Destination filename [lab-baseline.cfg]? / Do you want to over write? [confirm]
    out = sh.send(f"copy running-config {path}", timeout=60, until=ask)
    for _ in range(3):
        if re.search(ask, out):
            more = sh.send("", timeout=60, until=ask)
            out += more
            if not re.search(ask, more):
                break
        else:
            break
    return bool(re.search(r"bytes copied|\[OK\]", out)), out


def xe_reset(sh, path=XE_FILE):
    out = sh.send(f"configure replace {path} force", timeout=600,
                  until=r"(Rollback Done|[Aa]bort|[Ff]ailed|not found).*\n.*[#>]\s*$")
    ok = "Rollback Done" in out and not re.search(r"[Aa]borted|[Ff]ailed", out)
    return ok, out


def shell(repo, problem, node, wait=0):
    """管理 IF の SSH でつなぐ。wait 秒まで繋がるのを待つ(XRd は起動が速く、構築直後の記録の時点で SSH がまだ開いていない)。"""
    mgmt = yaml.safe_load(open(os.path.join(repo, "topologies/_generated", problem, "mgmt_map.yml"), encoding="utf-8"))
    t0 = time.time()
    while True:
        try:
            c = connect(mgmt[node], os.environ["NODE_USER"], os.environ["NODE_PASS"])
            return c, Shell(c)
        except Exception:
            if time.time() - t0 >= wait:
                raise
            time.sleep(10)


def commit_ids(sh):
    # 一覧(list)はラベルの付いたコミットを ID でなくラベルで表示する(commits.yml の仕込み= CHG-1301 など)。
    # そのままだとラベル付きの回を飛ばして 1 つ前を戻り先にし、やり直しで仕込みまで消える(XRT-10 で発覚)→ detail の CommitId を読む。
    out = sh.send("show configuration commit list detail", timeout=60)
    return re.findall(r"CommitId:\s*(\d{10})\b", out), out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--problem", required=True)
    ap.add_argument("--nodes")
    ap.add_argument("--id", help="record: 戻り先のコミット ID を手で指定する")
    ap.add_argument("cmd", choices=["record", "reset"])
    a = ap.parse_args()
    path = os.path.join(a.repo, "topologies/_generated", a.problem, "xr_baseline.yml")
    nodes = xr_nodes(a.repo, a.problem, a.nodes)
    if not nodes:
        print("no IOS XR nodes")
        return 0 if a.cmd == "record" else linux_reset(a.repo, a.problem, a.nodes)
    bad = 0
    if a.cmd == "record":
        base = {}
        for node in nodes:
            if is_xe(a.repo, a.problem, node):
                try:
                    c, sh = shell(a.repo, a.problem, node, wait=300)
                    xpath = xe_file(a.repo, a.problem, node)
                    ok, out = xe_record(sh, xpath)
                    c.close()
                except Exception as e:
                    print(f"ERROR {node}: {type(e).__name__}: {e}")
                    bad += 1
                    continue
                if not ok:
                    print(f"ERROR {node}: could not copy the running-config to {xpath}")
                    print(out.strip()[-800:])
                    bad += 1
                    continue
                base[node] = xpath
                print(f"[{node}] baseline config {xpath}")
                continue
            try:
                c, sh = shell(a.repo, a.problem, node, wait=300)
                ids, out = commit_ids(sh)
                c.close()
            except Exception as e:
                print(f"ERROR {node}: {type(e).__name__}: {e}")
                bad += 1
                continue
            if a.id and a.id not in ids:
                print(f"ERROR {node}: commit {a.id} is not in the history")
                bad += 1
                continue
            base[node] = a.id or (ids[0] if ids else FIRST_BOOT)
            print(f"[{node}] baseline commit {base[node]}")
        with open(path, "w", encoding="utf-8") as fh:
            yaml.safe_dump(base, fh)
        return 1 if bad else 0

    try:
        base = yaml.safe_load(open(path, encoding="utf-8")) or {}
    except OSError:
        print(f"ERROR no baseline recorded ({os.path.relpath(path, a.repo)}). Rebuild the lab, or record one with --id")
        return 1
    pmeta = yaml.safe_load(open(os.path.join(a.repo, "problems", a.problem, "problem.yml"), encoding="utf-8"))
    after = pmeta.get("xr_reset_exec") or {}
    for node in nodes:
        want = base.get(node)
        if not want:
            print(f"ERROR {node}: no baseline recorded")
            bad += 1
            continue
        try:
            c, sh = shell(a.repo, a.problem, node)
        except Exception as e:
            print(f"ERROR {node}: cannot log in over the management interface ({type(e).__name__}: {e}). Rebuild the lab")
            bad += 1
            continue
        try:
            if want in (XE_FILE, IOL_FILE):
                # 設定の差し替えが、状態(変換の表など)があると通らない機能のために、先に実行モードの行を流す(XRT-19= NAT64 の変換)
                for line in (pmeta.get("xe_reset_pre") or {}).get(node, []):
                    if re.search(r"\[confirm\]\s*$", sh.send(line, timeout=60)):
                        sh.send("", timeout=60)
                    print(f"[{node}] before replace: {line}")
                ok, out = xe_reset(sh, want)
                print(f"[{node}] configure replace {want}: {'ok' if ok else 'FAILED'}")
                if not ok:
                    print(out.strip()[-1500:])
                    bad += 1
                else:
                    for line in after.get(node, []):
                        sh.send(line, timeout=60)
                        print(f"[{node}] after replace: {line}")
                continue
            ids, _ = commit_ids(sh)
            if want == FIRST_BOOT:
                if not ids:
                    print(f"[{node}] already at the baseline (first-boot)")
                    continue
                cmd, label = f"rollback configuration to {ids[-1]}", f"before {ids[-1]} (first-boot)"
            elif want not in ids:
                print(f"ERROR {node}: baseline commit {want} is not in the history (the lab was rebuilt?)")
                bad += 1
                continue
            elif ids[0] == want:
                print(f"[{node}] already at the baseline ({want})")
                continue
            else:
                cmd, label = f"rollback configuration to-exclude {want}", want
            out = sh.send(cmd, timeout=300,
                          until=r"(rolled back|[Ff]ailed|[Ee]rror|% ).*\n.*[#>]\s*$")
            ok = re.search(r"successfully rolled back|rolled back to", out, re.I) and not re.search(r"[Ff]ailed", out)
            print(f"[{node}] rollback to {label}: {'ok' if ok else 'FAILED'}")
            if not ok:
                print(out.strip()[-1500:])
                bad += 1
            else:
                for line in after.get(node, []):
                    sh.send(line, timeout=60)
                    print(f"[{node}] after rollback: {line}")
        finally:
            c.close()
    # 相手役(IOS XR 以外)で流す行。XR を戻した後に流す(失敗しても戻し自体は成功扱い= 警告だけ出す)
    for node, lines in after.items():
        if node in nodes or not lines or bad:
            continue
        try:
            c, sh = shell(a.repo, a.problem, node)
        except Exception as e:
            print(f"WARNING {node}: cannot log in to run the after-reset lines ({type(e).__name__}: {e})")
            continue
        try:
            for line in lines:
                sh.send(line, timeout=60)
                print(f"[{node}] after rollback: {line}")
        finally:
            c.close()
    bad += linux_reset(a.repo, a.problem, a.nodes)
    return 1 if bad else 0


def linux_reset(repo, problem, only):
    """problem.yml の linux_reset_exec を流す(Linux のノード)。失敗したノードの数を返す。"""
    pmeta = yaml.safe_load(open(os.path.join(repo, "problems", problem, "problem.yml"), encoding="utf-8"))
    todo = pmeta.get("linux_reset_exec") or {}
    if only:
        todo = {n: v for n, v in todo.items() if n in only.split(",")}
    mgmt = yaml.safe_load(open(os.path.join(repo, "topologies/_generated", problem, "mgmt_map.yml"), encoding="utf-8"))
    bad = 0
    for node, cmds in todo.items():
        try:
            c = connect(mgmt[node], os.environ["NODE_USER"], os.environ["NODE_PASS"])
        except Exception as e:
            print(f"ERROR {node}: cannot log in over the management interface ({type(e).__name__}: {e})")
            bad += 1
            continue
        try:
            for cmd in cmds:
                _, out, err = c.exec_command("bash -lc " + shlex.quote(cmd), timeout=300)
                o = out.read().decode("utf-8", "replace") + err.read().decode("utf-8", "replace")
                rc = out.channel.recv_exit_status()
                print(f"[{node}] {cmd}: {'ok' if rc == 0 else f'FAILED (rc={rc})'}")
                for ln in o.strip().splitlines()[-12:]:
                    print(f"[{node}]   {ln}")
                if rc != 0:
                    bad += 1
                    break
        finally:
            c.close()
    return bad


if __name__ == "__main__":
    sys.exit(main())
