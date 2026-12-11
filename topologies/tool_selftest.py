#!/usr/bin/env python3
"""計算ツール(tools/<名前>/index.html・BL-302)の試験と画面の撮影。

ツールは 1 枚の HTML で、計算はページの中の JS だけで行う。試験はページ自身が持つ(?selftest=1 で計算の答えを
RFC の例と実機の記録に突き合わせ、<pre id="selftest"> に 1 行ずつ書き、最後の行が "OK n NG m")。
ここでは tools/ を一時のサーバで配り、見えないブラウザ(chrome-headless-shell)で開いて結果を読む。

  python3 topologies/tool_selftest.py map-calc                 # 試験。NG が 1 つでもあれば終了コード 1
  python3 topologies/tool_selftest.py map-calc --shot out.png [--width 390] [--height 2400] [--query 'preset=xrt20&lang=en']
                                                               # 画面を撮る(見た目の確認用)
  python3 topologies/tool_selftest.py map-calc --offline [out.html]
                                  # 持ち出し用の 1 枚を書き出し(既定 reading/_tools/<名前>.html)、file:// で開いて同じ試験を通す。
                                  # 暗色の CSS と切替(theme.inject。file:// では localStorage に持つ)を焼き込む。
                                  # ページは http(s) 以外で開かれるとポータル・読み物へのリンクを隠す

ポータルでの配信は pack_server.py の /_tools/<名前>/、一覧は tools/tools.yml(pack_home.py の Tools の区画)。
"""
import argparse
import functools
import glob
import html
import http.server
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")


def chrome_bin() -> str:
    c = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))
    if not c:
        raise SystemExit("chrome-headless-shell が見つからない(~/.cache/ms-playwright)")
    return c[-1]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Quiet, directory=TOOLS))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def chrome(args_, url):
    with tempfile.TemporaryDirectory() as prof:
        cmd = [chrome_bin(), "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
               f"--user-data-dir={prof}", "--virtual-time-budget=20000"] + args_ + [url]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--shot")
    ap.add_argument("--width", type=int, default=390)
    ap.add_argument("--height", type=int, default=2400)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--query", default="")
    ap.add_argument("--offline", nargs="?", const="", default=None)
    a = ap.parse_args()
    if not re.match(r"^[a-z0-9-]{1,40}$", a.name) or not os.path.isfile(os.path.join(TOOLS, a.name, "index.html")):
        raise SystemExit(f"tools/{a.name}/index.html が無い")
    srv, port = serve()
    try:
        if a.shot:
            url = f"http://127.0.0.1:{port}/{a.name}/" + (f"?{a.query}" if a.query else "")
            chrome([f"--screenshot={os.path.abspath(a.shot)}", f"--window-size={a.width},{a.height}",
                    f"--force-device-scale-factor={a.scale}"], url)
            print(a.shot)
            return
        if a.offline is not None:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import theme
            out = os.path.abspath(a.offline or os.path.join(ROOT, "reading", "_tools", f"{a.name}.html"))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(os.path.join(TOOLS, a.name, "index.html"), encoding="utf-8") as f:
                text = theme.inject(f.read())
            with open(out, "w", encoding="utf-8") as f:
                f.write(text)
            ext = sorted(set(re.findall(r'(?:src|href)="((?:https?:)?//[^"]+)"', text)))
            print(f"{out}  ({len(text.encode()) // 1024} KB" + (f"  ★外部参照 {ext}" if ext else "  外部参照なし") + ")")
            dom = chrome(["--dump-dom", "--allow-file-access-from-files"], f"file://{out}?selftest=1").stdout
            hid = re.search(r'<a class="home"[^>]*\shidden', dom) and re.search(r'<nav class="reads"[^>]*\shidden', dom)
            print("ポータル・読み物へのリンク: " + ("隠れている" if hid else "★出ている"))
        else:
            dom = chrome(["--dump-dom"], f"http://127.0.0.1:{port}/{a.name}/?selftest=1").stdout
    finally:
        srv.shutdown()
    ms = re.findall(r'<pre id="selftest"[^>]*>(.*?)</pre>', dom, re.S)     # 最後の 1 つ(注記の中の文字列と取り違えない)
    m = ms[-1] if ms else ""
    if not m.strip():
        print(dom[-2000:])
        raise SystemExit("selftest の結果が出なかった")
    txt = html.unescape(m)
    print(txt)
    last = txt.strip().splitlines()[-1]
    if not re.match(r"^OK \d+ NG 0$", last):
        sys.exit(1)


if __name__ == "__main__":
    main()
