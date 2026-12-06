#!/usr/bin/env python3
"""パック一覧ページ(pack_server の `/`)— 2026-09-27 ユーザ指示。

素の Directory listing の代わりに、パックを日付ごとに並べて
「解答の進み具合」と「採点済みかどうか」を一目で分かるようにする。

採点状態の判定(どれもパックを作り直さずに既存の成果物から読む):
  - 紙面: `report.html` がある = `pack.sh grade`(--no-lab 含む)を実行済み。
          点数は records/attempts.jsonl の `src=pack:<ID>` の**初回**記録から数える
          (ノルマ集計と同じ dedupe。report.html だけあって記録が無い古いパックは点数なし)。
  - ラボ: manifest の `lab_score`(grade が書く)か、attempts.jsonl の lab 記録。
          `error:` 付きの問(dry-run・構築失敗)は採点対象から外す。
  - 解答: 解答.md の `状態: [x]` か、`解答:` 欄の記入。

打ち切り: パックのディレクトリに空ファイル `.abandoned` を置くと、本流の並びから外して下の
  折りたたみ(Abandoned)へ回す(ラボを途中で撤収して採点が永久に揃わないパック用。2026-10-11)。
  manifest に書かないのは、write_manifest が決まった項目しか書き戻さず再描画・採点で消えるため。

単体で `python3 pack_home.py --out /tmp/x.html` とすればページを書き出して確認できる。
"""

import argparse
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_pack                                        # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOT_LABEL = {"think": "思考", "speed": "瞬発", "cloze": "穴埋め"}


def load_attempts(repo):
    """(by_pack, by_ref)。by_pack = {pack_id: {(kind, ref): 初回の記録}}(再挑戦は数えない)、
    by_ref = {ref: [ラボの記録…]}(パック外で `lab.sh grade` した分の拾い上げ用)。
    PVT の記録は private/attempts.jsonl にある(quota.py の台帳分離)ので両方読む。"""
    by_pack, by_ref, rows = {}, {}, []
    for rel in ("records/attempts.jsonl", "private/attempts.jsonl"):
        try:
            with open(os.path.join(repo, rel), encoding="utf-8") as fh:
                for line in fh:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            continue
    rows.sort(key=lambda r: r.get("ts") or "")
    for r in rows:
        src = r.get("src") or ""
        if src.startswith("pack:"):
            per = by_pack.setdefault(src[5:], {})
            per.setdefault((r.get("kind"), r.get("ref")), r)
        if r.get("kind") == "lab":
            by_ref.setdefault(r.get("ref"), []).append(r)
    return by_pack, by_ref


def pack_summary(pdir, attempts):
    pid = os.path.basename(pdir)
    man = gen_pack.read_manifest(pdir)
    try:
        sheet = gen_pack.parse_answer_sheet(os.path.join(pdir, "解答.md"))
    except OSError:
        sheet = {}
    by_pack, by_ref = attempts
    rec = by_pack.get(pid, {})
    papers = [i for i in man["items"] if i.get("kind") == "paper"]
    labs = [i for i in man["items"] if i.get("kind") != "paper"]
    live_labs = [i for i in labs if not i.get("error")]
    created = man.get("created") or ""
    has_report = os.path.exists(os.path.join(pdir, "report.html"))

    p_answered = sum(1 for i in papers
                     if sheet.get(i["no"], {}).get("done")
                     or sheet.get(i["no"], {}).get("answer"))
    answered = sum(1 for i in man["items"]
                   if sheet.get(i["no"], {}).get("done")
                   or sheet.get(i["no"], {}).get("answer"))

    # 紙面
    p_ok = p_n = 0
    for i in papers:
        r = rec.get(("paper", i.get("ref")))
        if r:
            p_n += 1
            p_ok += 1 if r.get("result") == "ok" else 0
    paper_graded = bool(papers) and (has_report or p_n > 0)

    # ラボ
    lab_res = []                    # [(ref, "got/total" | None)]
    for i in live_labs:
        sc = i.get("lab_score")
        if not sc:
            r = rec.get(("lab", i.get("ref")))
            if not r:
                # パック外(lab.sh grade・手動記録)で採点した分: パック作成日以降の初回
                r = next((x for x in by_ref.get(i.get("ref"), [])
                          if (x.get("day") or "") >= created), None)
            if r and r.get("score") is not None:
                sc = f"{r['score']}/{r.get('total', 100)}"
        lab_res.append((i.get("ref"), i.get("genre", ""), sc))
    labs_done = sum(1 for _r, _g, sc in lab_res if sc)

    need_paper = bool(papers)
    need_lab = bool(live_labs)
    fully = ((not need_paper or paper_graded) and (not need_lab or labs_done == len(live_labs))
             and (need_paper or need_lab))
    partly = paper_graded or labs_done > 0
    if fully:
        state = "graded"
    elif partly:
        state = "partial"
    elif answered:
        state = "doing"
    else:
        state = "todo"

    slots = {}
    for i in papers:
        s = SLOT_LABEL.get(i.get("slot"), "思考")
        slots[s] = slots.get(s, 0) + 1
    m = re.match(r"PACK-(\d{4})(\d{2})(\d{2})", pid)
    date = man.get("created") or (f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else "")
    return {
        "id": pid, "date": date, "dry": man.get("dry_run") == "true",
        "abandoned": os.path.exists(os.path.join(pdir, ".abandoned")),
        "papers": len(papers), "slots": slots, "labs": len(labs),
        "live_labs": len(live_labs), "items": len(man["items"]),
        "answered": answered, "p_answered": p_answered, "has_report": has_report,
        "paper_graded": paper_graded, "p_ok": p_ok, "p_n": p_n,
        "lab_res": lab_res, "labs_done": labs_done, "state": state,
    }


STATE_MARK = {"graded": "✓", "partial": "◐", "doing": "○", "todo": "○"}


def _esc(s):
    return html.escape(str(s), quote=True)


def _row(p, first=False):
    pid = _esc(p["id"])
    st = p["state"]
    name = f'<a href="{pid}/index.html">{pid}</a>'

    paper = ""
    if p["papers"]:
        if p["paper_graded"] and p["p_n"]:
            v = f'<a href="{pid}/report.html">{p["p_ok"]}/{p["p_n"]}</a>'
        elif p["paper_graded"]:
            v = f'<a href="{pid}/report.html">✓</a>'
        else:
            v = f'<span class="dim">{p["p_answered"]}/{p["papers"]}</span>'
        paper = f'<span class="k">Paper</span>{v}'

    lab = ""
    if p["labs"]:
        vs = []
        for ref, _g, sc in p["lab_res"]:
            if sc:
                got, _, tot = sc.partition("/")
                vs.append(f'<span class="{"" if got == tot else "ng"}" title="{_esc(ref)}">{_esc(got)}</span>')
            else:
                vs.append(f'<span class="dim" title="{_esc(ref)}">…</span>')
        lab = f'<span class="k">Lab</span>' + (" ".join(vs) or '<span class="dim">—</span>')

    return (f'<tr class="st-{st}{" first" if first else ""}" data-d="{_esc(p["date"])}">'
            f'<td class="m m-{st}">{STATE_MARK[st]}</td><td class="n">{name}</td>'
            f'<td class="p">{paper}</td><td class="l">{lab}</td></tr>')


CSS = """
:root{ color-scheme: light; }
*{box-sizing:border-box}
html,body{margin:0;padding:0;background:@@PAPER@@;color:#111}
body{font-family:"Segoe UI","Yu Gothic UI",Meiryo,"Hiragino Kaku Gothic ProN",system-ui,sans-serif;
     font-size:.9375rem;line-height:1.5}
/* 画素の細かい広い画面(MacBook など)では、ページ全体を 100%→150% に大きくする(2026-11-24 ユーザ要望。読み物・ワークスペースと
   同じ条件と曲線= 幅 1000px 以上かつ 2dppx 以上で、1000px で 100%、1200px 以上で 150%)。rem の基準を上げる= ブラウザで拡大したのと
   同じ見え方。★このため文字や幅は px でなく rem で書く(15px= .9375rem・640px= 40rem)。ブラウザで 150% に拡大したままでも、
   拡大後の幅は約 1000px なので二重には大きくならない */
@media (min-width:1000px) and (min-resolution:2dppx), (min-width:1000px) and (-webkit-min-device-pixel-ratio:2){
  html{font-size:clamp(100%, calc(4vw - 24px), 150%)}
}
a{color:#0645ad;text-decoration:none} a:hover{text-decoration:underline}
main{max-width:40rem;margin:0 auto;padding:1.2rem 1rem 4rem}
header{display:flex;align-items:baseline;justify-content:space-between;margin-bottom:.8rem}
h1{font-size:1.2rem;font-weight:600;margin:0}
label{font-size:.85rem;color:#666;cursor:pointer}
table{border-collapse:collapse;width:100%}
td{padding:.3rem .5rem;vertical-align:middle;font-variant-numeric:tabular-nums}
tr.first td{border-top:1px solid #e3e3e3}
td.m{width:1.5rem;text-align:center}
td.n{font-family:Consolas,"DejaVu Sans Mono",monospace;font-size:.88rem;white-space:nowrap}
.m-graded{color:#2e7d32}
.m-partial{color:#b07a00}
.m-doing,.m-todo{color:#bbb}
td.p{width:7.5rem;white-space:nowrap}
.k{color:#999;font-size:.78rem;margin-right:.4rem}
td.l span{display:inline-block;min-width:2.1em}
.ng{color:#c62828}
.dim{color:#aaa}
body.hide tr.st-graded{display:none}
details{margin-top:2rem;font-size:.85rem;color:#666}
summary{cursor:pointer}
.foot{margin-top:1.5rem;font-size:.8rem}
/* 教材の区画(BL-247): 棚ごとの見出しと、本ごとの 1 行 */
#materials,#games,#tools{margin-bottom:2.2rem;padding-bottom:1.4rem;border-bottom:1px solid #d5d5d5}
h2{font-size:.82rem;font-weight:600;color:#666;letter-spacing:.03em;margin:1rem 0 .3rem}
ul.books{list-style:none;margin:0;padding:0}
ul.books li{padding:.35rem .5rem;border-top:1px solid #e3e3e3}
ul.books .bk{font-weight:600}
ul.books .alt{color:#555;margin-left:.6rem}
ul.books .tag{font-size:.7rem;color:#555;border:1px solid #c9c9c9;border-radius:3px;padding:0 .3rem;margin:0 .5rem}
/* 学習用ラボの縦メニュー(本の行の「Labs ▾」を押すと開く) */
details.labs{display:inline-block;position:relative;margin:0 0 0 .8rem;font-size:.82rem;color:inherit}
details.labs>summary{list-style:none;display:inline-block;padding:0 .45rem;border:1px solid #c9c9c9;
  border-radius:3px;color:#0645ad;background:#fff;user-select:none}
details.labs>summary::-webkit-details-marker{display:none}
details.labs>summary::after{content:" \\25BE";color:#888}
details.labs[open]>summary{border-color:#0645ad}
details.labs ul{position:absolute;left:0;top:calc(100% + 3px);z-index:10;list-style:none;margin:0;padding:.25rem 0;
  min-width:22rem;max-width:calc(100vw - 2rem);background:#fff;border:1px solid #c9c9c9;border-radius:4px;box-shadow:0 4px 14px rgba(0,0,0,.12)}
details.labs li{border:0;padding:0}
details.labs li a{display:flex;gap:.7rem;align-items:baseline;padding:.35rem .7rem;color:#111}
details.labs li a:hover{background:#eef3fb;text-decoration:none}
details.labs .id{font-family:Consolas,"DejaVu Sans Mono",monospace;color:#0645ad;white-space:nowrap}
details.labs .tt{flex:1}
details.labs .n{color:#999;white-space:nowrap;font-variant-numeric:tabular-nums}
details.labs .hint{padding:.3rem .7rem .15rem;border-top:1px solid #eee;margin-top:.2rem;color:#999;font-size:.75rem}
ul.books .sub{font-size:.82rem;color:#666;margin-top:.1rem}
.foot a{color:#999}
"""

JS = """
(function(){
  var cb=document.getElementById('hide');
  function apply(){ document.body.classList.toggle('hide', cb.checked);
    document.querySelectorAll('#packs > table').forEach(function(t){
      var last=null;
      t.querySelectorAll('tr').forEach(function(r){
        var vis=!(cb.checked && r.classList.contains('st-graded'));
        var first=vis && r.dataset.d!==last;
        r.classList.toggle('first', first);
        if(vis) last=r.dataset.d;
      });
    });
    try{ localStorage.setItem('packhome.hide', cb.checked?'1':'0'); }catch(e){} }
  try{ cb.checked = localStorage.getItem('packhome.hide')==='1'; }catch(e){}
  cb.addEventListener('change', apply); apply();
  // ラボの縦メニュー: 1 つ開いたら他は閉じる・外側クリックと Esc で閉じる
  var menus=document.querySelectorAll('details.labs');
  menus.forEach(function(d){ d.addEventListener('toggle', function(){
    if(d.open) menus.forEach(function(o){ if(o!==d) o.open=false; }); }); });
  document.addEventListener('click', function(e){
    menus.forEach(function(d){ if(d.open && !d.contains(e.target)) d.open=false; }); });
  document.addEventListener('keydown', function(e){
    if(e.key==='Escape') menus.forEach(function(d){ d.open=false; }); });
})();
"""


def load_materials(repo):
    """教材(読み物)の一覧= reading/<key>/book.json(読み物ビルダーが書く)。棚(shelf)ごとにまとめて返す。
    [(棚の名前, [book…])]。棚の並びは名前順、棚の中は order → 題名。壊れた book.json は黙って飛ばす。"""
    root = os.path.join(repo, "reading")
    shelves = {}
    for key in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        path = os.path.join(root, key, "book.json")
        if key.startswith("_") or not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                b = json.load(fh)
        except (OSError, ValueError):
            continue
        b["key"] = key                                      # リンク先は実在するディレクトリ名で決める
        b["labs"] = [x for x in (b.get("labs") or [])
                     if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", str(x))
                     and os.path.exists(os.path.join(repo, "problems", str(x), "learn.yml"))]
        shelves.setdefault(b.get("shelf") or "Other", []).append(b)
    return [(name, sorted(bs, key=lambda b: (b.get("order", 50), b.get("title", ""))))
            for name, bs in sorted(shelves.items())]


def _lab_info(repo, lab):
    """縦メニューの 1 行に出す (題名, 課題数)。題名は problem.yml の title の「—」より後ろ(無ければ全体)。"""
    title, steps = "", 0
    try:
        with open(os.path.join(repo, "problems", lab, "problem.yml"), encoding="utf-8") as fh:
            m = re.search(r'^title:\s*"?(.*?)"?\s*$', fh.read(), re.M)
        if m:
            title = m.group(1).split("\u2014", 1)[-1].strip()
    except OSError:
        pass
    try:
        with open(os.path.join(repo, "problems", lab, "learn.yml"), encoding="utf-8") as fh:
            steps = len(re.findall(r"^  - id:", fh.read(), re.M))
    except OSError:
        pass
    return title, steps


def _labs_menu(repo, labs):
    """本の行の「Labs ▾」= 学習用ラボのワークスペースへの縦メニュー。ラボが無ければ空文字。"""
    if not labs:
        return ""
    items = []
    for x in labs:
        title, steps = _lab_info(repo, x)
        items.append(f'<li><a href="/_learn?id={_esc(x)}"><span class="id">{_esc(x)}</span>'
                     f'<span class="tt">{_esc(title)}</span>'
                     + (f'<span class="n">{steps} tasks</span>' if steps else "") + "</a></li>")
    return (f'<details class="labs"><summary>Labs {len(labs)}</summary><ul>' + "".join(items)
            + '<li class="hint">Opens the lab workspace. The lab must be running.</li></ul></details>')


def _materials(repo):
    """教材の区画(棚ごとの見出し＋本ごとの 1 行)。1 冊も無ければ空文字。"""
    shelves = load_materials(repo)
    if not shelves:
        return ""
    out = ['<section id="materials"><header><h1>Study Materials</h1><span data-theme-slot></span></header>']
    for name, books in shelves:
        out.append(f'<h2>{_esc(name)}</h2><ul class="books">')
        for b in books:
            labs = _labs_menu(repo, b["labs"])
            # 2 言語の本は 1 行で出す(言語はページの中のボタンで切り替わる・BL-248)。札は「EN·JA」
            langs = b.get("langs") or [b.get("lang", "")]
            tag = "·".join(str(x).upper() for x in langs if x)
            alt = b.get("title_alt") if b.get("title_alt") and b.get("title_alt") != b.get("title") else ""
            out.append(f'<li><a class="bk" href="/_read/{_esc(b["key"])}/index.html">{_esc(b.get("title", b["key"]))}</a>'
                       + (f'<span class="alt">{_esc(alt)}</span>' if alt else "")
                       + f'<span class="tag">{_esc(tag)}</span>'
                       f'<span class="dim">{_esc(b.get("pages", ""))} pages</span>{labs}'
                       + (f'<div class="sub">{_esc(b["subtitle"])}</div>' if b.get("subtitle") else "") + "</li>")
        out.append("</ul>")
    out.append("</section>")
    return "".join(out)


def _games(repo):
    """ゲームの区画(BL-268 STP パズル・BL-270 STP 経路づくり・BL-271 ルーティング経路づくり)。進み具合はそれぞれの保存先から。
    1 つが壊れていても、そのゲームの行だけ出さない(一覧全体は落とさない)。"""
    rows = []
    games = [("stp_puzzle", "/_stp/", "STP Puzzle", "ポートの役割と状態を埋める",
              "Fill in the role and state of every port, stage by stage (root bridge → MST)."),
             ("stp_path", "/_stp_path/", "STP Path Builder", "設定を変えてお題の経路をつくる",
              "Change priorities, link speeds and port costs so spanning tree takes the route on the mission."),
             ("route_path", "/_route_path/", "Route Path Builder", "経路を足して、お題のルータを通す",
              "Set interfaces and static routes so packets travel the way the mission says (connected → static → default → …).")]
    for mod, href, title, alt, sub in games:
        try:
            clear, total, stars, smax = __import__(mod).summary()
        except Exception:                  # noqa: BLE001 — ゲームの不具合でポータルを止めない
            continue
        rows.append(f'<li><a class="bk" href="{href}">{title}</a><span class="alt">{alt}</span>'
                    '<span class="tag">EN·JA</span>'
                    f'<span class="dim">{clear}/{total} levels · ★ {stars}/{smax}</span>'
                    f'<div class="sub">{sub}</div></li>')
    if not rows:
        return ""
    return '<section id="games"><header><h1>Games</h1></header><ul class="books">' + "".join(rows) + '</ul></section>'


def _tools(repo):
    """計算ツールの区画(BL-302)。一覧は tools/tools.yml、中身は tools/<name>/index.html(配信は /_tools/<name>/)。
    一覧が読めない・ページが無いツールは出さない(ホーム全体は落とさない)。"""
    try:
        import yaml
        with open(os.path.join(repo, "tools", "tools.yml"), encoding="utf-8") as fh:
            items = yaml.safe_load(fh) or []
    except Exception:                      # noqa: BLE001 — 一覧の不具合でポータルを止めない
        return ""
    rows = []
    for t in items:
        name = str((t or {}).get("name", ""))
        if not re.match(r"^[a-z0-9-]{1,40}$", name) or not os.path.isfile(os.path.join(repo, "tools", name, "index.html")):
            continue
        rows.append(f'<li><a class="bk" href="/_tools/{name}/">{_esc(t.get("title", name))}</a>'
                    + (f'<span class="alt">{_esc(t["alt"])}</span>' if t.get("alt") else "")
                    + '<span class="tag">EN·JA</span>'
                    + (f'<div class="sub">{_esc(t["sub"])}</div>' if t.get("sub") else "") + "</li>")
    if not rows:
        return ""
    return '<section id="tools"><header><h1>Tools</h1></header><ul class="books">' + "".join(rows) + '</ul></section>'


def _rows(ps):
    """日が変わる行に区切り線(「採点済を隠す」時は JS が見えている先頭行へ付け直す)。"""
    out, last = [], None
    for p in ps:
        out.append(_row(p, p["date"] != last))
        last = p["date"]
    return out


def build_home(packs_root, repo=REPO):
    attempts = load_attempts(repo)
    packs, broken = [], []
    for name in sorted(os.listdir(packs_root)):
        full = os.path.join(packs_root, name)
        if name.startswith("PACK-") and os.path.isdir(full):
            try:
                packs.append(pack_summary(full, attempts))
            except Exception as e:           # 1 パックの破損で一覧全体を落とさない
                broken.append((name, str(e)))

    # 打ち切り(.abandoned)・dry-run(ラボ未構築の試し作り)・テスト用は本流から外して下の折りたたみへ
    abandoned = sorted((p for p in packs if p["abandoned"]), key=lambda p: p["id"], reverse=True)
    packs = [p for p in packs if not p["abandoned"]]
    drys = sorted((p for p in packs if p["dry"]), key=lambda p: p["id"], reverse=True)
    tests = sorted((p for p in packs if not p["dry"] and p["id"].startswith("PACK-TEST")),
                   key=lambda p: p["id"])
    daily = sorted((p for p in packs if not p["dry"] and not p["id"].startswith("PACK-TEST")),
                   key=lambda p: (p["date"], p["id"]), reverse=True)

    css = CSS.replace("@@PAPER@@", gen_pack.render_html.PAPER)      # 紙の色は問題ページと同じ値
    out = [f"<title>Study Portal</title><style>{css}</style>",
           '<main>' + _materials(repo) + _games(repo) + _tools(repo) + '<section id="packs"><header><h1>Question Packs</h1>'
           '<label><input type="checkbox" id="hide"> Hide graded</label></header>',
           "<table>"] + _rows(daily) + ["</table>"]
    for label, ps in (("Abandoned", abandoned), ("dry-run", drys), ("Tests", tests)):
        if ps:
            out += [f"<details><summary>{label} ({len(ps)})</summary><table>"]
            out += [_row(p) for p in ps] + ["</table></details>"]
    if broken:
        out += ["<details open><summary>Unreadable packs</summary><ul>"]
        out += [f"<li>{_esc(n)}: {_esc(e)}</li>" for n, e in broken] + ["</ul></details>"]
    out.append('</section><p class="foot"><a href="/?raw=1">File list</a></p>')
    out.append(f"</main><script>{JS}</script>")
    return ("<!doctype html><html lang=\"ja\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            + out[0] + "</head><body>" + "".join(out[1:]) + "</body></html>")


def main():
    ap = argparse.ArgumentParser(description="パック一覧ページを書き出す(確認用)")
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    page = build_home(os.path.join(a.repo, "packs"), a.repo)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(page)
    print(a.out)


if __name__ == "__main__":
    main()
