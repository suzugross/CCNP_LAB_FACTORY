#!/usr/bin/env python3
"""問題文 Markdown → 単一ファイル HTML レンダラ (BL-099 問題パック用)。

問題パック `packs/<PACK-ID>/` に置く問題用紙を生成する。ユーザは HTML を
ブラウザ / VSCode のプレビュー拡張で開いて解く。

設計方針:
  - **既定は「ふつうの HTML」**(--mermaid cdn): CSS はインライン、mermaid だけ CDN 参照。
    1ファイル数十KBで、Windows 側のブラウザからそのまま開ける想定。
  - オフラインで使いたい時は `--mermaid embed` で mermaid 本体(3.5MB)も埋め込み、
    外部参照ゼロの単一ファイルにできる(ネットに出られない閲覧環境向け)。
  - どちらのモードでも**描画に失敗したら警告を出し、図のソースは残す**。
  - **show 出力と ASCII 図を絶対に崩さない**。コードフェンスは等幅・折り返し無し・
    横スクロール。紙面問題は図と show 出力が主役なのでここが品質の要。
  - **テーマは試験画面風の白一色**(ユーザ要望 2026-08-08)。ダークモードには追随せず
    常に白・装飾なし・罫線だけで区切る。本番の試験シムの見え方に寄せる。
  - **正解キー(answers/)を読んだら異常終了**する漏洩ガードを持つ(§3 設計メモ)。

使い方:
  render_html.py --in questions/20260808-001.md --out packs/P/q1.html \
                 --title "Q1 紙面" [--nav-json nav.json] [--source-link ../..]
  render_html.py --selftest        # questions/ 全件を一時領域へ描画して自己診断

モジュールとしても使う: render(md_text, title=..., nav=[...]) -> str
"""

import argparse
import html
import json
import os
import re
import sys
import tempfile

from markdown_it import MarkdownIt

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERMAID_JS = os.path.join(REPO, "topologies", "assets", "mermaid.min.js")
MERMAID_CDN = "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"
MERMAID_MODES = ("cdn", "embed", "none")

# 正解キーの混入を検出するマーカ(answers/*.md の見出し語)。
# 問題文には現れない語だけを選ぶ(「正解」単体は選択肢の指示文に現れうるので使わない)。
KEY_MARKERS = ["## 正解", "## 各選択肢の判定", "## 仕込んだ状態", "ルーブリック",
               "## 検証コマンドと期待される出力"]


# --------------------------------------------------------------------------
# 漏洩ガード
# --------------------------------------------------------------------------
def assert_not_answer_key(path, text):
    """answers/ 由来・正解キー相当の入力を拒否する。

    パック配下に正解が混入する事故は「その日の学習が丸ごと無駄になる」ため、
    パス・内容の二重で弾き、疑わしきは異常終了(rc=3)させる。
    """
    norm = os.path.normpath(os.path.abspath(path)).replace(os.sep, "/")
    if "/answers/" in norm:
        sys.exit(f"[render_html] 拒否: answers/ 配下は描画できません: {path}")
    hits = [m for m in KEY_MARKERS if m in text]
    if hits:
        sys.exit(f"[render_html] 拒否: 正解キーらしき見出しを検出: {hits} ({path})")


# --------------------------------------------------------------------------
# Markdown → 本文 HTML
# --------------------------------------------------------------------------
def _fence_rule(self, tokens, idx, options, env):
    """コードフェンスの描画。mermaid だけ <pre class="mermaid"> に落とす。

    ハイライトは行わない: 問題文のフェンスは show 出力・config・ASCII 図で、
    色を付けると「どこが要点か」の道標になってしまう(BL-088 道標の除去と同じ理由)。
    """
    tok = tokens[idx]
    info = (tok.info or "").strip().split()
    lang = info[0] if info else ""
    if lang == "mermaid":
        env["has_mermaid"] = True
        return f'<pre class="mermaid">{html.escape(tok.content)}</pre>\n'
    cls = f' class="lang-{html.escape(lang)}"' if lang else ""
    return f'<pre class="code"><code{cls}>{html.escape(tok.content)}</code></pre>\n'


# 日本語の隣の `*`・`**`(強調)を開き・閉じとして読ませる(2026-11-15)。
#   CommonMark の規則では、閉じの `**` の内側が句読点(。」など)で外側に文字が続くと閉じにならず
#   (`**…限らない。**連鎖` が記号のまま出た)、開きの `**` の内側が句読点(「 など)で外側が文字でも開きにならない。
#   英文は句読点の後に空白を置くので困らないが、日本語は空白を置かない。そこで 2 つ以上並んだ `**`(太字)に限り、
#   内側が日本語の句読点か外側が日本語の文字(①② の丸数字を含む)なら、空白に挟まれていない限り開き・閉じを認める。
#   1 つの `*` は緩めない(IOS のログの時刻の印 `：*Aug  2 …` が 2 つ並ぶと斜体の組になるため)。
#   日本語が隣にない所の判定は CommonMark のまま(英文・記号だけの行は変わらない)。
_CJK_PUNCT = re.compile(r"[、-〿・！-／：-＠［-｀｛-･]")
_CJK_CHAR = re.compile(r"[①-⓿、-〿぀-ヿ㈀-㏿㐀-䶿一-鿿"
                       r"豈-﫿！-ﾟ]")


def _scan_star_cjk(state, start):
    """state.scanDelims(start, True) と同じ結果に、上の日本語の緩めを足したもの。"""
    from markdown_it.rules_inline.state_inline import Scanned
    base = state.scanDelims(start, True)
    if base.length < 2:
        return base
    src, end = state.src, start + base.length
    last = src[start - 1] if start > 0 else " "
    nxt = src[end] if end < state.posMax else " "
    can_open = base.can_open or (not nxt.isspace() and bool(_CJK_PUNCT.match(nxt) or _CJK_CHAR.match(last)))
    can_close = base.can_close or (not last.isspace() and bool(_CJK_PUNCT.match(last) or _CJK_CHAR.match(nxt)))
    return Scanned(can_open, can_close, base.length)


def _emphasis_cjk(state, silent):
    """markdown_it.rules_inline.emphasis.tokenize の写し。`*` の判定だけ _scan_star_cjk に替える。"""
    from markdown_it.rules_inline.state_inline import Delimiter
    start = state.pos
    marker = state.src[start]
    if silent or marker not in ("_", "*"):
        return False
    scanned = _scan_star_cjk(state, start) if marker == "*" else state.scanDelims(start, False)
    for _ in range(scanned.length):
        token = state.push("text", "", 0)
        token.content = marker
        state.delimiters.append(Delimiter(marker=ord(marker), length=scanned.length,
                                          token=len(state.tokens) - 1, end=-1,
                                          open=scanned.can_open, close=scanned.can_close))
    state.pos += scanned.length
    return True


def make_md(allow_html=False):
    """allow_html= 生の HTML ブロックを通す(解説ページのカード組みで使う)。

    問題用紙では既定どおり **False**(答案・問題文に HTML を混ぜない)。
    """
    md = MarkdownIt("default", {"html": True} if allow_html else {})
    md.add_render_rule("fence", _fence_rule)
    md.inline.ruler.at("emphasis", _emphasis_cjk)
    return md


# 選択肢の行頭記号(A. / **A.** / A) / Ａ． など)。
# ★A-F 決め打ちは不可(2026-08-08 実機で 7択=A-G の問題が出て G が欠落した)。
CHOICE_RE = re.compile(r"^(\*{0,2})([A-J])([.．)）])")

# 選択肢の節の見出し。日本語(「選択肢」を含む)と、英語版(`## Choices`・紙面の英語出題= BL-236 ③)を読む。
# ★英語は見出し全体が Choices の時だけ(「## DHCP Options」のような見出しを巻き込まない)。
CHOICES_HEAD_EN_RE = re.compile(r"^#{1,6}\s+(?:Answer\s+)?Choices\s*$", re.I)


def is_choices_head(line):
    """その見出し行が選択肢の節の始まりか。"""
    return "選択肢" in line or bool(CHOICES_HEAD_EN_RE.match(line.strip()))


def separate_choices(md_text):
    """「## 選択肢」節の各選択肢を独立した段落にする。

    ★問題文の Markdown は選択肢を改行だけで並べており、Markdown の規則では
    連続行が1段落に畳まれる = 全選択肢が1行につながって表示される(VSCode の
    プレビューでも同じ)。読みづらさの原因なので、描画側で空行を補って分ける。
    (問題文そのものは書き換えない = 採点・生成側に一切影響しない)
    """
    out, in_fence, in_sec = [], False, False
    for line in md_text.split("\n"):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence and line.startswith("## "):
            in_sec = is_choices_head(line)
        if in_sec and not in_fence and CHOICE_RE.match(line) \
                and out and out[-1].strip():
            out.append("")
        out.append(line)
    return "\n".join(out)


def choice_letters(md_text):
    """「## 選択肢」節にある選択肢の記号を順に返す(A, B, C, ...)。

    解答フォームのラジオボタンを、その問題に実在する選択肢だけで作るために使う。
    """
    letters, in_fence, in_sec = [], False, False
    for line in md_text.split("\n"):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence and line.startswith("## "):
            in_sec = is_choices_head(line)
        if in_sec and not in_fence:
            m = CHOICE_RE.match(line)
            if m and m.group(2) not in letters:
                letters.append(m.group(2))
    return letters


def pick_count(md_text):
    """設問が何個選ばせるかを返す（「(2つを選択してください)」→ 2。既定 1。
    ★「すべて選んでください」(数非明示= all-that-apply・BL-125)は **-1**）。

    ★解答フォームの形（ラジオ／チェックボックス）を決めるために使う。
      正解キーは絶対に見ない — 問題文だけから判断する。
    """
    m = re.search(r"[(（]\s*([0-9０-９一二三四五六七八九])\s*つ(?:を)?\s*選[^)）]*"
                  r"[)）]", md_text)
    if not m:
        # ★括弧なしの「…、2つ選択してください。」(aaa/patchseq 等の設問文)も複数選択
        #   (2026-09-06 PACK-20260906-B Q2: ラジオになり B・C を選べず誤採点→BL-156)。
        #   設問見出し以降に限定して本文中の偶然の一致を避ける。
        tail = md_text.split("## 設問", 1)[1] if "## 設問" in md_text else md_text
        m = re.search(r"([0-9０-９一二三四五六七八九])\s*つ(?:を)?\s*選(?:択|ん)", tail)
    if not m:
        # 数非明示の複数選択。個数はヒントにも出さない(採点は記号集合の一致)。
        if re.search(r"すべて選んでください", md_text):
            return -1
        return _pick_count_en(md_text)
    z = m.group(1).translate({ord(c): ord(c) - 0xFEE0 for c in "０１２３４５６７８９"})
    return {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
            "六": 6, "七": 7, "八": 8, "九": 9}.get(z, int(z) if z.isdigit() else 1)


_EN_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
           "six": 6, "seven": 7, "eight": 8, "nine": 9}
_EN_PICK = r"(?:Choose|Select)\s+(one|two|three|four|five|six|seven|eight|nine|[1-9])\b"
EN_PICK_RE = re.compile(r"[(（]\s*" + _EN_PICK + r"[^)）]*[)）]", re.I)
EN_PICK_BARE_RE = re.compile(_EN_PICK, re.I)
EN_PICK_ALL_RE = re.compile(r"(?:Choose|Select)\s+all\s+that\s+apply", re.I)
EN_QUESTION_HEAD_RE = re.compile(r"^##\s+Question\s*$", re.M)


def _pick_count_en(md_text):
    """英語版の設問が何個選ばせるか(「(Choose two.)」→ 2・「(Choose all that apply.)」→ -1・既定 1)。

    括弧つきは全文から、括弧なしは `## Question` 節の中だけから読む(本文の偶然の一致を避ける)。
    """
    parts = EN_QUESTION_HEAD_RE.split(md_text, 1)
    tail = parts[1] if len(parts) == 2 else ""
    if EN_PICK_ALL_RE.search(tail) or re.search(
            r"[(（]\s*" + EN_PICK_ALL_RE.pattern + r"[^)）]*[)）]", md_text, re.I):
        return -1
    m = EN_PICK_RE.search(md_text) or EN_PICK_BARE_RE.search(tail)
    if not m:
        return 1
    w = m.group(1).lower()
    return _EN_NUM.get(w) or int(w)


# 組合せ形(対応付け): 「対応」を含む見出し(英語版は Items to Match)の節にある表で、先頭列が丸数字の行を項目とみなす
MATCH_HEAD_RE = re.compile(r"^#{2,4}\s+(?:.*対応|Items\s+to\s+Match\b)", re.I)
MATCH_ROW_RE = re.compile(r"^\|\s*([①-⑳])\s*\|\s*(.*?)\s*\|")


def choice_texts(md_text):
    """`## 選択肢` 節の候補を [(記号, 本文), ...] で返す(プルダウンの表示用・BL-191)。"""
    out, in_fence, in_sec = [], False, False
    for line in md_text.split("\n"):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if re.match(r"^#{1,6}\s", line):
            in_sec = is_choices_head(line)
            continue
        if in_sec:
            m = CHOICE_RE.match(line.strip())
            if m:
                text = line.strip()[m.end():].strip().strip("*").strip()
                out.append((m.group(2), text))
    return out


def match_terms(md_text):
    """組合せ形(項目①〜と記号A〜の対応付け)の項目を順に返す [(丸数字, 項目名), ...]。

    見出し(h2〜h4)に「対応」を含む節の表で、先頭列が丸数字(①〜⑳)の行を項目とみなす。
    項目があり、かつ「## 選択肢」に A〜 の候補もある問題は、パックの解答欄が
    「項目ごとに記号を1つ選ぶ」形になる(gen_pack.answer_form)。候補側は通常の
    選択肢と同じ書式なので choice_letters()/mark_choices() はそのまま効く。
    ★通常の問題で「対応」見出し＋丸数字の表を組み合わせると組合せ形と誤認するので避ける。
    """
    terms, seen, in_fence, in_sec = [], set(), False, False
    for line in md_text.split("\n"):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if re.match(r"^#{1,6}\s", line):
            in_sec = bool(MATCH_HEAD_RE.match(line))
            continue
        if in_sec:
            m = MATCH_ROW_RE.match(line)
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                terms.append((m.group(1), m.group(2)))
    if terms:
        return terms
    return blank_terms(md_text)


BLANK_RE = re.compile(r"［([①-⑳])］")


def blank_terms(md_text, ctx=14):
    """穴埋め形(BL-191): 本文中の ［①］〜 マーカーを出現順に項目として返す [(丸数字, 前後の文脈), ...]。

    「対応させる項目」の表を置かなくても、解答欄が「空欄ごとに記号を 1 つ選ぶ」形になる
    (表は解く側に意味が無く、本文と語群を遠ざけるだけだった= 2026-09-19 ユーザ指摘)。
    文脈はマーカーを含む行の前後 ctx 文字(コードフェンス内の設定例も対象)。同じ番号が
    複数回出る場合(設定例と説明文の両方など)は最初の出現の文脈を使う。
    """
    terms, seen = [], set()
    for line in md_text.split("\n"):
        for m in BLANK_RE.finditer(line):
            k = m.group(1)
            if k in seen:
                continue
            seen.add(k)
            if len(line.strip()) <= 2 * ctx + 12:      # 短い行(設定例の 1 行など)は丸ごと
                snip = line.strip()
            else:
                pre = line[max(0, m.start() - ctx):m.start()]
                post = line[m.end():m.end() + ctx]
                snip = (("…" if m.start() > ctx else "") + pre + "［" + k + "］" + post +
                        ("…" if m.end() + ctx < len(line) else ""))
            snip = re.sub(r"[`*]", "", snip)
            terms.append((k, snip.strip()))
    return terms


def mark_choices(body):
    """選択肢の段落に、記号を切り出したカード用のクラスを付ける。

    ★後処理は「選択肢」見出し以降だけに限定する(本文中の「A. 〜」を巻き込まない)。
    """
    m = re.search(r"<h2>[^<]*選択肢[^<]*</h2>|<h2>\s*(?:Answer\s+)?Choices\s*</h2>", body, re.I)
    if not m:
        return body
    head, tail = body[:m.end()], body[m.end():]
    # 形式2: **A.** の直後にコードブロックが続く形(経路表を選ばせる問)
    tail = re.sub(
        r"<p><strong>([A-J])[.．)）]?</strong></p>\s*<pre class=\"code\">(.*?)</pre>",
        r'<div class="choice"><span class="cl">\1</span>'
        r'<pre class="code">\2</pre></div>',
        tail, flags=re.S)
    # 形式1: A. 〜 の1行テキスト
    tail = re.sub(r"<p>([A-J])[.．)）]\s*",
                  r'<p class="choice"><span class="cl">\1</span>', tail)
    return head + tail


def md_to_body(md_text, allow_html=False):
    """Markdown 本文を HTML 断片へ。(body, has_mermaid) を返す。"""
    env = {}
    body = make_md(allow_html).render(separate_choices(md_text), env)
    body = mark_choices(body)
    # 表は横スクロール容器で包む(リンク一覧が広い問題で本文が横に伸びるのを防ぐ)
    body = body.replace("<table>", '<div class="tablewrap"><table>')
    body = body.replace("</table>", "</table></div>")
    return body, bool(env.get("has_mermaid"))


# ラボの問題文で盤面を示す ## 節(見出しに トポロジ／構成図／Topology を含む)。
TOPO_HEAD_RE = re.compile(r"^##\s+.*(トポロジ|構成図|topology|network diagram)", re.I)


def _topo_flags(md_text):
    """# / ## 見出しごとに「盤面の節の始まりか」を順に返す(コードフェンスの中の行は見出しと見なさない)。"""
    flags, fence = [], False
    for line in md_text.split("\n"):
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
        elif not fence and re.match(r"^#{1,2}\s", line):
            flags.append(bool(TOPO_HEAD_RE.match(line)))
    return flags


def split_topology(md_text, like=None):
    """問題文を (盤面の節を除いた本文, 盤面の節だけ) に分ける。節が無ければ (md_text, "")。

    ラボのワークスペース(lab_console.py・BL-234)用: 盤面の節は Topology タブへ移し、Task タブからは外す。
    節は該当の ## 見出しから次の # / ## 見出しの手前まで(複数あれば全部)。
    コードフェンスの中の行は見出しと見なさない。
    like= 同じ問題の別の言語の版(BL-236 (c))。# / ## 見出しの数が同じなら、**その版で盤面の節だった番目**の節を
    切り出す(訳は見出しの並びを変えないので、見出しの語が鍵に掛からない版でも同じ節が同じタブへ行く。
    例: 英語版「Topology (Cabling)」⇔ 原文「構成台帳（配線）」)。数が違えば自分の見出しの語で決める。
    """
    flags = _topo_flags(md_text)
    if like is not None:
        ref = _topo_flags(like)
        if len(ref) == len(flags):
            flags = ref
    rest, topo, fence, into, n = [], [], False, False, 0
    for line in md_text.split("\n"):
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
        elif not fence and re.match(r"^#{1,2}\s", line):
            into = flags[n]
            n += 1
        (topo if into else rest).append(line)
    if not topo:
        return md_text, ""
    return "\n".join(rest), "\n".join(topo).strip() + "\n"


# --------------------------------------------------------------------------
# ページ組み立て
# --------------------------------------------------------------------------
# 紙の色(BL-236・2026-10-07 ユーザ指示): 真っ白は眩しいので、白を基調にごく僅かにグレーへ寄せる。
#   PAPER= ページの地・ナビ帯 / PANEL= 箱(コード・表・選択肢・入力欄)。地よりわずかに明るくして罫線と併せて区切る。
#   濃さを変える時はこの 2 つだけを動かす(ラボのワークスペース lab_console.py とパック一覧 pack_home.py も同じ値を使う)。
PAPER = "#eceef1"
PANEL = "#f4f5f7"

CSS = ":root{ --paper:%s; --panel:%s; }" % (PAPER, PANEL) + """
/* 試験画面風テーマ: 白基調の単色・装飾なし・罫線だけで区切る。
   OS のダークモードには追随しない(既定は明るい地。本番の試験シムに合わせる)。暗色はページの切替ボタンで選んだ時だけ、
   配信サーバが theme.py でこの CSS から作って差し込む(BL-280)。色はここに CSS で書く(style 属性や JS の色は暗色にならない)。 */
:root{ color-scheme: light; }
*{box-sizing:border-box}
html,body{margin:0;padding:0;background:var(--paper);color:#000000}
body{
  font-family:"Segoe UI","Yu Gothic UI",Meiryo,"Hiragino Kaku Gothic ProN",
              system-ui,sans-serif;
  line-height:1.75; font-size:.9375rem;   /* 15px。rem で書く= 下の「広い高 DPI 画面」の拡大に付いてくる */
}
a{color:#0645ad}
a:visited{color:#0645ad}
/* ナビ帯(目次・問番号)は画面の下端に固定する(BL-236・2026-10-07 ユーザ指示)。
   上にあると、ラボのワークスペースで Task／Topology タブの直下に並び、押し間違える。
   main の下余白は、帯が 2 段に折り返しても本文の末尾が隠れない分を取る。 */
.nav{
  position:fixed; left:0; right:0; bottom:0; z-index:10; background:var(--paper);
  border-top:1px solid #000000; padding:.5rem 1rem;
  display:flex; gap:.9rem; align-items:center; flex-wrap:wrap; font-size:.88rem;
}
.nav .cur{color:#555555}
.nav .sp{flex:1}
main{max-width:62.5rem; margin:0 auto; padding:1rem 1.2rem 7rem}   /* 1000px */
/* 本文中の長い字句(インラインのコマンド・URL)は画面の端で折る(2026-11-17 ユーザ指摘= スマホで本文が左半分に縮む)。
   折らないと 1 行だけ画面からはみ出し、スマホのブラウザがその行に合わせてページ全体を縮めて表示する。
   break-word は表の列の幅の計算には効かないので、表は今までどおり .tw/.tablewrap の中で横に流れる。
   pre(show の出力・設定例)は折り返さないので影響しない */
main{overflow-wrap:break-word}
body.nonav main{padding-bottom:2rem}      /* ナビ帯の無いページ(ワークスペースの中に出す版)は下余白を取らない */
h1{font-size:1.4rem; font-weight:600; border-bottom:1px solid #000000;
   padding-bottom:.35rem; margin:1rem 0 .8rem}
h2{font-size:1.1rem; font-weight:600; border-bottom:1px solid #aaaaaa;
   padding-bottom:.25rem; margin:1.8rem 0 .6rem}
h3{font-size:1rem; font-weight:600; margin:1.4rem 0 .5rem}
p{margin:.7rem 0}
blockquote{
  margin:.9rem 0; padding:.5rem .9rem; background:var(--panel);
  border:1px solid #000000;
}
blockquote p{margin:.2rem 0}
/* show 出力・config・ASCII 図: 折り返さず横スクロール(崩さないことが最優先) */
pre.code{
  background:var(--panel); color:#000000; border:1px solid #999999;
  padding:.7rem .9rem; overflow-x:auto; margin:.9rem 0;
}
pre.code code{
  font-family:Consolas,"DejaVu Sans Mono","Liberation Mono",monospace;
  font-size:.8125rem; line-height:1.45; white-space:pre; display:block;   /* 13px */
}
code{font-family:Consolas,"DejaVu Sans Mono",monospace; font-size:.92em}
pre.code code{background:none; padding:0}
pre.mermaid{
  background:var(--panel); border:1px solid #999999; padding:.9rem;
  overflow-x:auto; margin:.9rem 0; text-align:center;
  font-family:Consolas,"DejaVu Sans Mono",monospace; font-size:.8125rem;
  white-space:pre;
}
pre.mermaid svg{max-width:100%; height:auto}
/* 選択肢: 罫線だけの素っ気ない箱。記号は左肩に固定 */
.choice{
  position:relative; margin:.5rem 0; padding:.6rem .9rem .6rem 2.6rem;
  border:1px solid #999999; background:var(--panel);
}
.choice .cl{
  position:absolute; left:.8rem; top:.55rem; font-weight:700; color:#000000;
}
.choice pre.code{margin:.2rem 0 0; border-color:#cccccc}
/* 解答欄: 本文とはっきり分ける(上に太い罫線) */
.answer{margin:2.2rem 0 0; padding:1rem 0 0; border-top:3px solid #000000}
.answer h2{border:0; margin:0 0 .6rem; padding:0}
.answer .opts{display:flex; flex-wrap:wrap; gap:.4rem; margin:.4rem 0 .9rem}
.answer .opts label{
  display:inline-flex; align-items:center; gap:.35rem;
  border:1px solid #999999; padding:.35rem .8rem; cursor:pointer;
  min-width:3.4rem; justify-content:center; font-weight:600;
}
.answer .opts label:hover{background:#e3e6ea}
.answer .opts input{margin:0}
.answer .opts label.on{border:2px solid #000000; padding:.3rem .75rem}
/* 組合せ形: 項目ごとに1行(項目名＋記号のラジオ) */
.answer .mrow{display:flex; align-items:center; gap:.8rem; margin:.35rem 0; flex-wrap:wrap}
.answer .mrow .mterm{font-weight:600; min-width:9rem}
.answer .mrow .opts{margin:0}
/* 穴埋め形(BL-191): 空欄ごとのプルダウン */
.answer .mrow.cloze{align-items:flex-start; flex-direction:column; gap:.25rem; margin:.6rem 0}
.answer .mrow.cloze .mterm{min-width:0; font-weight:600}
.answer .mrow.cloze .mctx{font-weight:400; color:#444444; margin-left:.4rem}
.answer .mrow select.msel{font-size:1rem; padding:.35rem .5rem; max-width:100%; border:1px solid #999999; border-radius:4px; background:var(--panel)}
/* 穴埋め形: 本文中(表・設定例・説明文)に埋め込むプルダウンと、同番号の鏡・解答欄の要約 */
select.msel.inline{font:inherit; font-size:.95em; padding:.1rem .3rem; margin:0 .15rem; max-width:22rem; border:1px solid #666666; border-radius:4px; background:#fffbe6; vertical-align:baseline}
pre select.msel.inline{font-family:inherit}
.bmirror{font-weight:600; background:#fffbe6; border-bottom:2px solid #666666; padding:0 .2rem}
.answer .clsum{font-weight:600; font-size:1.05rem; margin:.3rem 0 .9rem; letter-spacing:.02em}
.answer label.row{display:block; margin:.6rem 0 .2rem; font-size:.9rem}
.answer textarea{
  width:100%; min-height:4.5rem; padding:.5rem; border:1px solid #999999;
  font-family:inherit; font-size:.95rem; line-height:1.6; background:var(--panel);
  color:#000000;
}
.answer .done{display:flex; align-items:center; gap:.4rem; margin:.8rem 0 0;
  font-weight:600}
.answer .timer{display:flex; align-items:center; gap:.6rem; margin:.9rem 0 0;
  padding:.5rem .7rem; border:1px solid #cccccc; background:var(--panel)}
.answer .timer button{font:inherit; padding:.25rem .8rem; border:1px solid #333333;
  background:var(--panel); cursor:pointer}
.answer .timer button:hover{background:#e3e6ea}
.answer .timer button:disabled{color:#aaaaaa; border-color:#bbbbbb; cursor:default}
.answer .timer .telapsed{font-variant-numeric:tabular-nums; font-weight:600;
  min-width:4.5rem}
.answer .timer .tkind{font-size:.8rem; color:#777777}
.answer .savemsg{font-size:.83rem; color:#555555; margin-top:.5rem;
  min-height:1.2em}
/* 答え合わせ(BL-212): 正誤だけを色で示す(緑=正解・赤=不正解)。確定後は入力をロック */
.answer .chkrow{display:flex; align-items:center; gap:.8rem; margin:1rem 0 0; flex-wrap:wrap}
.answer button.chk{font:inherit; font-weight:700; padding:.45rem 1.2rem; border:2px solid #000000;
  background:var(--panel); cursor:pointer}
.answer button.chk:hover{background:#e3e6ea}
.answer button.chk:disabled{color:#aaaaaa; border-color:#bbbbbb; cursor:default}
.answer .chkres{font-weight:700; font-size:1.1rem}
.answer .chknote{font-size:.8rem; color:#777777}
/* 日本語⇔英語の切替(BL-236 (c)): 2 版を 1 ページに持ち、body の data-lang で片方だけ見せる。解答欄は共通で 1 つ */
body[data-lang="en"] [data-l="ja"], body[data-lang="ja"] [data-l="en"]{display:none}
.langsw{position:fixed; top:.45rem; right:.9rem; z-index:11; font:inherit; font-size:.82rem;
        padding:.2rem .75rem; border:1px solid #333333; border-radius:4px; background:var(--paper); cursor:pointer}
.langsw:hover{background:#e3e6ea}
body.hosted .langsw{display:none}        /* ワークスペースの中では、切替は画面下端の帯のボタンが受け持つ */
@media print{ .langsw{display:none} }
.answer.chk-ok{background:#e8f5e9; outline:3px solid #2e7d32; outline-offset:8px}
.answer.chk-ng{background:#ffebee; outline:3px solid #c62828; outline-offset:8px}
.answer.chk-ok .chkres{color:#1b5e20}
.answer.chk-ng .chkres{color:#b71c1c}
.answer.chk-ok .opts label.on{border-color:#2e7d32; background:#c8e6c9}
.answer.chk-ng .opts label.on{border-color:#c62828; background:#ffcdd2}
.answer .mrow.cok .mterm{color:#1b5e20}
.answer .mrow.cng .mterm{color:#b71c1c}
.answer .mrow.cok .opts label.on{border-color:#2e7d32; background:#c8e6c9}
.answer .mrow.cng .opts label.on{border-color:#c62828; background:#ffcdd2}
select.msel.cok{background:#c8e6c9 !important; border-color:#2e7d32 !important}
select.msel.cng{background:#ffcdd2 !important; border-color:#c62828 !important}
.bmirror.cok{background:#c8e6c9; border-bottom-color:#2e7d32}
.bmirror.cng{background:#ffcdd2; border-bottom-color:#c62828}
/* 選択肢ごとの正誤(2026-09-28): 選んで正解=緑塗り/選んだが誤り=赤塗り/選ばなかった正解=緑破線/他=淡色 */
.answer .opts label.k-hit{border:2px solid #2e7d32 !important; background:#c8e6c9 !important; padding:.3rem .75rem}
.answer .opts label.k-wrong{border:2px solid #c62828 !important; background:#ffcdd2 !important; padding:.3rem .75rem}
.answer .opts label.k-miss{border:2px dashed #2e7d32 !important; background:var(--panel) !important; padding:.3rem .75rem; color:#1b5e20}
.answer .opts label.k-other{opacity:.45}
.answer .opts label.k-hit::after, .answer .opts label.k-miss::after{content:"✓"; color:#1b5e20; font-weight:700}
.answer .opts label.k-wrong::after{content:"✗"; color:#b71c1c; font-weight:700}
.choice.k-hit{border:2px solid #2e7d32; background:#e8f5e9}
.choice.k-wrong{border:2px solid #c62828; background:#ffebee}
.choice.k-miss{border:2px dashed #2e7d32; background:#f5fbf5}
.choice.k-other{opacity:.55}
.choice .kbadge{display:inline-block; margin-left:.6rem; padding:0 .45rem; font-size:.8rem; font-weight:700;
  border-radius:3px; color:#ffffff; background:#2e7d32; vertical-align:baseline}
.choice.k-wrong .kbadge{background:#c62828}
.choice.k-miss .kbadge{background:var(--panel); color:#1b5e20; border:1px dashed #2e7d32}
div.choice .kbadge{position:absolute; right:.6rem; top:.5rem}
.kfix{display:inline-block; margin:0 .3rem; padding:0 .4rem; font-size:.85em; font-weight:700;
  color:#1b5e20; background:#e8f5e9; border:1px dashed #2e7d32; border-radius:3px}
.answer .savemsg.err{color:#a00000; font-weight:600}
.tablewrap{overflow-x:auto; margin:.9rem 0}
table{border-collapse:collapse; width:100%; font-size:.92rem}
th,td{border:1px solid #999999; padding:.4rem .65rem; text-align:left}
th{background:var(--panel); font-weight:600}
hr{border:0; border-top:1px solid #aaaaaa; margin:1.8rem 0}
ul,ol{padding-left:1.5rem}
li{margin:.25rem 0}
.meta{color:#555555; font-size:.83rem; margin:.2rem 0 1.2rem}
.diagnote{
  margin:.9rem 0 -.4rem; padding:.45rem .7rem; font-size:.86rem;
  border:1px solid #000000; background:var(--panel); color:#000000;
}
/* 画素の細かい広い画面(MacBook など)では、ページ全体を 100%→150% に大きくする(2026-11-24 ユーザ要望。読み物・ワークスペース・
   ポータルのホームと同じ条件と曲線= 幅 1000px 以上かつ 2dppx 以上で、1000px で 100%、1200px 以上で 150%)。
   rem の基準(html の文字の大きさ)を上げる= ブラウザで拡大したのと同じ見え方。★このため文字や幅は px でなく rem で書く。
   ブラウザで 150% に拡大したままでも、拡大後の幅は約 1000px なので二重には大きくならない。
   ワークスペースの枠(Task)の中では大きくしない(枠ごと拡大されるので二重になる)。class は PAGE の head のスクリプトが付ける */
@media (min-width:1000px) and (min-resolution:2dppx), (min-width:1000px) and (-webkit-min-device-pixel-ratio:2){
  html{ font-size:clamp(100%, calc(4vw - 24px), 150%); }
}
html.framed{ font-size:100%; }
@media print{
  .nav{display:none}
  body{font-size:10.5pt}
  pre.code{white-space:pre-wrap; word-break:break-all}
  main{max-width:none; padding:0}
}
"""

MERMAID_INIT = """
(function(){
  /* 図が出ない時に「黙って崩れる」ことを避ける: 失敗したブロックには注記を出し、
     ソースはそのまま残す(BL-087 の原則によりリンク一覧が正典なので解答は可能)。 */
  function note(el, msg){
    if(!el || el.dataset.noted) return;
    el.dataset.noted = '1';
    var d = document.createElement('div');
    d.className = 'diagnote';
    d.textContent = '⚠ The diagram could not be rendered (' + msg +
                    '). Refer to the diagram source and the link list below.';
    el.parentNode.insertBefore(d, el);
  }
  /* mermaid の構文エラーは Error でないオブジェクトで来ることがある(String(e) が [object Object] になる) */
  function why(e){ return (e && (e.message || e.str)) || String(e); }
  var blocks = Array.prototype.slice.call(
                 document.querySelectorAll('pre.mermaid'));
  if(!window.mermaid){
    blocks.forEach(function(el){
      note(el, 'mermaid could not be loaded (without Internet access, rebuild with ' +
               'pack.sh new --mermaid embed)');
    });
    return;
  }
  /* 描くのは見えている図だけ。隠れた要素の中では寸法が取れず図が崩れるので、日英の切替で隠れている版や
     表に出ていない枠の図は、見えた時に描く(切替= window.ccnpMermaid・枠が表に出た時= 下の監視)。 */
  function run(){
    var todo = blocks.filter(function(el){ return !el.dataset.ccnpRun && el.getClientRects().length; });
    if(!todo.length) return;
    todo.forEach(function(el){ el.dataset.ccnpRun = '1'; });
    try{
      Promise.resolve(window.mermaid.run({nodes: todo}))
        .catch(function(e){ todo.forEach(function(el){ note(el, why(e)); }); })
        .then(function(){
          todo.forEach(function(el){
            var svg = el.querySelector('svg');
            if(!svg){ note(el, 'no output'); return; }
            /* mermaid は図の最大幅を px で書く。rem に直して、広い高 DPI 画面の拡大(CSS の html の clamp)に図も付いてこさせる。
               ふつうの画面では 1rem = 16px なので見た目は変わらない */
            var m = /^([\\d.]+)px$/.exec(svg.style.maxWidth || '');
            if(m) svg.style.maxWidth = (parseFloat(m[1]) / 16) + 'rem';
          });
        });
    }catch(e){
      todo.forEach(function(el){ note(el, why(e)); });
    }
  }
  try{
    window.mermaid.initialize({
      startOnLoad:false, theme:'neutral',   /* 白基調・グレースケール寄り */
      securityLevel:'loose', flowchart:{htmlLabels:true, useMaxWidth:true}
    });
  }catch(e){
    blocks.forEach(function(el){ note(el, why(e)); });
    return;
  }
  window.ccnpMermaid = run;
  window.addEventListener('resize', run);
  if(window.IntersectionObserver){
    var io = new IntersectionObserver(function(){ run(); });
    blocks.forEach(function(el){ io.observe(el); });
  }
  run();
})();
"""

# ナビ帯のリンクを、ラボのワークスペース(lab_console.py)の左枠の中で押した時の動き(BL-236)。
#   枠の中で移動すると Task だけが替わり、Topology とコンソールが前の問題のまま残る。
#   なので移動は親(ワークスペース)に任せる: 行き先を親へ伝え、親が画面ごと移る。
#   親はこの合図で「意図した移動」と分かるので、接続中のコンソールがあっても離脱確認を出さない。
#   親が応えない時(古いワークスペース等)は、少し待って自分で画面ごと移る。
#   Ctrl/Shift/中クリック(別タブで開く)は横取りしない。枠の外(単体のページ)では何もしない。
#   読み物のページ(body.reading)は Reading タブの枠の中を移るので横取りしない(BL-252・gen_reading.READ_JS)。
NAV_JS = r"""
(function(){
  if(window.top === window.self || document.body.classList.contains('reading')) return;
  document.querySelectorAll('.nav a').forEach(function(a){
    a.addEventListener('click', function(ev){
      if(ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || ev.button) return;
      ev.preventDefault();
      var href = a.href;
      try{ window.parent.postMessage({ccnpNav: href}, '*'); }catch(_e){}
      setTimeout(function(){ try{ window.top.location.href = href; }catch(_e){ location.href = href; } }, 600);
    });
  });
})();
"""

# 日本語⇔英語の切替(BL-236 (c)・2026-10-12)。render(alt_md=…) で 2 版を持つページにだけ入る。
#   ・本文は版ごとの箱(div.lv[data-l])に入れ、body の data-lang で片方だけ見せる。解答欄は共通で 1 つ。
#   ・選んだ言語は localStorage(ccnp-lang)に残し、以後に開く問題もその言語で出す(無ければページの既定)。
#   ・切り替えても読んでいた位置を保つ(2 版は骨組みが同じなので、同じ番目の要素へ合わせる)。
#   ・ラボのワークスペース(lab_console.py)の中では、切替は画面下端の帯のボタンが受け持つ: 枠の中のページは
#     自分が 2 版を持つことを親へ知らせ、親の合図(ccnpLang)で切り替わる。親が応えた時は自分のボタンを隠す。
LANG_EARLY = ("<script>try{var l=localStorage.getItem('ccnp-lang');"
              "if(l==='en'||l==='ja')document.body.dataset.lang=l;}catch(_e){}</script>")
LANG_JS = r"""
(function(){
  var b = document.body, KEY = 'ccnp-lang', NAME = {en: 'English', ja: '日本語'};
  var btn = document.querySelector('.langsw');
  var framed = window.top !== window.self;
  function other(l){ return l === 'en' ? 'ja' : 'en'; }
  function view(l){ return document.querySelector('.lv[data-l="' + l + '"]'); }
  /* 今の版で画面の上端にある要素(何番目か・上端からのずれ)。版を過ぎて解答欄にいる時は解答欄を目印にする */
  function mark(){
    var v = view(b.dataset.lang), kids = v ? v.children : [];
    for(var i = 0; i < kids.length; i++){
      var r = kids[i].getBoundingClientRect();
      if(r.bottom > 0) return {i: i, n: kids.length, top: r.top};
    }
    var a = document.querySelector('.answer');
    return a ? {el: a, top: a.getBoundingClientRect().top} : null;
  }
  function restore(m){
    if(!m) return;
    var el = m.el;
    if(!el){
      var v = view(b.dataset.lang);
      if(!v || v.children.length !== m.n) return;
      el = v.children[m.i];
    }
    window.scrollBy(0, el.getBoundingClientRect().top - m.top);
  }
  function paint(){
    if(btn) btn.textContent = NAME[other(b.dataset.lang)];
    document.documentElement.lang = b.dataset.lang;
  }
  function apply(l){
    if(l !== 'en' && l !== 'ja') return;
    if(l !== b.dataset.lang){
      var m = mark();
      b.dataset.lang = l;
      restore(m);
      if(window.ccnpMermaid) window.ccnpMermaid();
    }
    paint();
    try{ localStorage.setItem(KEY, l); }catch(_e){}
  }
  if(btn) btn.addEventListener('click', function(){
    apply(other(b.dataset.lang));
    if(framed){ try{ window.parent.postMessage({ccnpLang: b.dataset.lang}, '*'); }catch(_e){} }
  });
  function report(){ try{ window.parent.postMessage({ccnpLangs: true, lang: b.dataset.lang}, '*'); }catch(_e){} }
  window.addEventListener('message', function(ev){
    if(!framed || ev.source !== window.parent || !ev.data) return;
    if(ev.data.ccnpLangAsk){ report(); return; }     /* 親が後から立ち上がった時の問い合わせ */
    if(typeof ev.data.ccnpLang !== 'string') return;
    if(ev.data.ccnpHost) b.classList.add('hosted');
    apply(ev.data.ccnpLang);
  });
  paint();
  if(framed) report();
})();
"""

# ★画面に出る文言は英語(BL-236・2026-10-07 ユーザ指示「フレームは英語で」)。
#   ただし 解答.md へ書く／から読む語(状態:・解答:・根拠:・メモ:・所要:・答え合わせ: 正解/不正解 など)は
#   採点(gen_pack の HDR・parse_answer_sheet)が読む書式なので、日本語のまま変えない。
ANSWER_JS = r"""
(function(){
  var box = document.querySelector('.answer'); if(!box) return;
  var pack = box.dataset.pack, no = box.dataset.no, kind = box.dataset.kind;
  var ref = box.dataset.ref;
  var msg = box.querySelector('.savemsg');
  var timer = null, loaded = false;

  function say(t, err){ msg.textContent = t; msg.className = 'savemsg' + (err ? ' err' : ''); }
  function api(){ return '/_api/sheet?pack=' + encodeURIComponent(pack) + '&no=' + no; }
  /* ---- 答え合わせ(BL-212) ----------------------------------------------
     押した時点の解答をサーバ(/_api/check)で正誤判定し、緑/赤で表示して入力をロックする
     (=初回解答の確定。ノルマの正答率は初回解答だけで数える規則と整合)。
     ★2026-09-28 ユーザ要望: 選択肢ごとに正解/不正解を色分けする(正解キーも返す)。
       選んで正解=緑塗り・選んだが誤り=赤塗り・選ばなかった正解=緑の破線枠・その他=淡色。
       穴埋めの誤答は該当プルダウンの横に正解を添える。解説本文は採点後の解説ページで。
     状態は 解答.md の「答え合わせ:」行(… 正解=BD)に残し、開き直しても復元する。 */
  var chkBtn = box.querySelector('.chk'), chkRes = box.querySelector('.chkres');
  var ck = {r: '', t: '', p: '', k: ''}; /* r= ok|ng, t= 時刻, p= 内訳(①○ ②× …), k= 正解(BD / ①D・②A) */
  function capi(){ return '/_api/check?pack=' + encodeURIComponent(pack) + '&no=' + no; }
  function lock(){
    if(!ck.r) return;
    box.classList.add(ck.r === 'ok' ? 'chk-ok' : 'chk-ng');
    var isMatch = /^[\u2460-\u2473]/.test(ck.k);
    if(chkRes) chkRes.textContent = (ck.r === 'ok' ? 'Correct' : 'Incorrect') +
      (ck.r === 'ng' && ck.k && !isMatch ? ' — correct answer: ' + ck.k.split('').join(', ') : '') +
      (ck.t ? ' (locked ' + ck.t + ')' : '');
    if(chkBtn) chkBtn.disabled = true;
    box.querySelectorAll('.opts input').forEach(function(e){ e.disabled = true; });
    document.querySelectorAll('select.msel').forEach(function(sl){ sl.disabled = true; });
    var free = box.querySelector('.ans'); if(free) free.disabled = true;
    (ck.p || '').split(/\s+/).forEach(function(tok){
      if(!tok) return;
      var k = tok.charAt(0), cls = (tok.charAt(1) === '○') ? 'cok' : 'cng';
      document.querySelectorAll('select.msel[data-k="' + k + '"], .bmirror[data-k="' + k + '"]')
        .forEach(function(e){ e.classList.add(cls); });
      box.querySelectorAll('.opts input[value^="' + k + '"]').forEach(function(i){
        var row = i.closest('.mrow'); if(row) row.classList.add(cls);
      });
    });
    markKey(isMatch);
  }
  /* 選択肢ごとの正誤(正解キー ck.k が分かっている時だけ)。
     記号チップ(.opts input の値= "B" / "①D")と、本文の選択肢の箱(.choice)を塗る。 */
  function markKey(isMatch){
    if(!ck.k) return;
    var inKey = {};
    (isMatch ? ck.k.split('・') : ck.k.split('')).forEach(function(t){ if(t) inKey[t] = 1; });
    function cls(v, on){ return inKey[v] ? (on ? 'k-hit' : 'k-miss') : (on ? 'k-wrong' : 'k-other'); }
    var chosen = {};
    box.querySelectorAll('.opts input').forEach(function(i){
      if(i.checked) chosen[i.value] = 1;
      var lab = i.closest('label'); if(lab) lab.classList.add(cls(i.value, i.checked));
    });
    if(!isMatch){
      var BADGE = {'k-hit': '✓ Correct (selected)', 'k-miss': '✓ Correct (not selected)',
                   'k-wrong': '✗ Wrong (selected)', 'k-other': ''};
      document.querySelectorAll('.choice').forEach(function(c){
        var cl = c.querySelector('.cl'); if(!cl) return;
        var k = cls(cl.textContent.trim(), !!chosen[cl.textContent.trim()]);
        c.classList.add(k);
        if(BADGE[k] && !c.querySelector('.kbadge')){
          var b = document.createElement('span'); b.className = 'kbadge'; b.textContent = BADGE[k];
          c.appendChild(b);
        }
      });
      return;
    }
    /* 穴埋め形: 誤った空欄のプルダウンの横に正解を添える(選択肢の文言つき) */
    Object.keys(inKey).forEach(function(tok){
      document.querySelectorAll('select.msel[data-k="' + tok.charAt(0) + '"]').forEach(function(sl){
        if(sl.value === tok) return;
        var nx = sl.nextSibling;
        if(nx && nx.classList && nx.classList.contains('kfix')) return;
        var o = sl.querySelector('option[value="' + tok + '"]');
        var s = document.createElement('span'); s.className = 'kfix';
        s.textContent = '→ correct: ' + (o ? o.textContent.trim() : tok.slice(1));
        sl.parentNode.insertBefore(s, sl.nextSibling);
      });
    });
  }
  function check(){
    if(!loaded){ say('Not connected to the answer sheet (open this page through scripts/pack.sh serve).', true); return; }
    if(!ansValue()){ say('No answer entered.', true); return; }
    if(!confirm('Lock in this answer and check it? You cannot change it afterwards.')) return;
    say('Checking…');
    fetch(capi(), {method:'POST', headers:{'Content-Type':'text/plain; charset=utf-8'}, body: build()})
      .then(function(r){ if(!r.ok) throw new Error('HTTP ' + r.status); return r.text(); })
      .then(function(t){
        var f = t.split('\t'), res = f[0];
        if(res === 'nokey'){ say('This question cannot be checked automatically (it is judged at grading)' + (f[1] ? ': ' + f[1] : ''), true); return; }
        if(res === 'empty'){ say('Could not read your answer.', true); return; }
        ck.r = res; ck.t = new Date().toTimeString().slice(0, 8); ck.p = (f[1] || '').trim();
        ck.k = (f[2] || '').trim();
        var done = box.querySelector('.done input'); if(done) done.checked = true;
        tpause('user');
        lock(); save();
      }).catch(function(e){ say('Check failed: ' + e.message, true); });
  }
  if(chkBtn) chkBtn.addEventListener('click', check);

  /* ---- ストップウォッチ(BL-144) --------------------------------------
     ページを開いたら自動開始(2026-08-24 ユーザ要望)。ページ離脱で自動一時停止・
     再訪で自動再開する(開きっぱなしで別の問題を解くと二重計上になるのを防ぐ)。
     ★「一時停止」ボタン・「解答済み」チェックによる**明示的な停止は尊重**し、
       開き直しても勝手に再開しない(p='user')。タブ切替(hidden)では止めない —
       ラボ問は CML コンソール作業中ページが隠れるため、止めると過小計測になる。
     「解答済み/実装完了」チェックで一時停止=確定し、所要: 行として保存される。
     状態は localStorage に持ちリロード・再訪に耐える。 */
  var TKEY = 'ccnp-timer:' + pack + ':' + no;
  /* e=累積ms, r=計測中なら開始epoch,
     k=open(ページ表示で開始)|manual|auto(入力で開始・押し忘れ保険),
     p=停止の由来 ''|user(明示停止=再開しない)|page(離脱停止=再訪で再開) */
  var ts = {e: 0, r: 0, k: '', p: ''};
  try{ ts = JSON.parse(localStorage.getItem(TKEY)) || ts; }catch(_e){}
  function tsave(){ try{ localStorage.setItem(TKEY, JSON.stringify(ts)); }catch(_e){} }
  function tnow(){ return ts.e + (ts.r ? Date.now() - ts.r : 0); }
  function tfmt(ms){
    var s = Math.floor(ms / 1000), h = Math.floor(s / 3600);
    var m = Math.floor(s % 3600 / 60), r = s % 60;
    function z(n){ return (n < 10 ? '0' : '') + n; }
    return h ? h + ':' + z(m) + ':' + z(r) : m + ':' + z(r);
  }
  var tui = document.createElement('div');
  tui.className = 'timer';
  tui.innerHTML = '<button type="button" class="tstart">Start</button>' +
                  '<button type="button" class="tpause">Pause</button>' +
                  '<span class="telapsed">0:00</span><span class="tkind"></span>';
  function tstart(kind){
    if(ts.r) return;
    ts.r = Date.now(); if(!ts.k) ts.k = kind;
    ts.p = '';
    tsave(); trender();
  }
  function tpause(by){
    if(!ts.r) return;
    ts.e += Date.now() - ts.r; ts.r = 0; ts.p = by || 'user';
    tsave(); trender(); queue();     /* 中断時点の所要も 解答.md へ反映しておく */
  }
  function trender(){
    tui.querySelector('.telapsed').textContent = tfmt(tnow());
    tui.querySelector('.tkind').textContent =
      (ts.r ? 'Running' : (ts.k ? 'Paused' : 'Not started')) +
      (ts.k === 'auto' ? ' · auto-started' :
       (ts.k === 'open' ? ' · started on page open' : ''));
    tui.querySelector('.tstart').disabled = !!ts.r;
    tui.querySelector('.tpause').disabled = !ts.r;
  }
  tui.querySelector('.tstart').addEventListener('click', function(){ tstart('manual'); });
  tui.querySelector('.tpause').addEventListener('click', function(){ tpause('user'); });
  setInterval(function(){ if(ts.r) trender(); }, 1000);
  /* ページ表示で自動開始。明示停止(p='user')済み・解答済みの問題は再開しない。
     ★過去データ(pなし)の停止は由来不明=明示停止扱いにして勝手に動かさない。 */
  function topen(){
    var done = box.querySelector('.done input');
    if(done && done.checked) return;
    if(ts.r || ts.p === 'user') return;
    if(ts.k && ts.p !== 'page') return;
    if(document.visibilityState !== 'hidden'){ tstart('open'); return; }
    /* バックグラウンドタブで開かれた時は、最初に表に出た瞬間から計り始める */
    document.addEventListener('visibilitychange', function h(){
      if(document.visibilityState === 'hidden') return;
      document.removeEventListener('visibilitychange', h);
      if(!ts.r && ts.p !== 'user') tstart('open');
    });
  }
  /* 離脱(次の問題へ移動・タブを閉じる)で自動一時停止=二重計上の防止。
     fetch はもう完走しないので sendBeacon で 所要: を 解答.md へ滑り込ませる。 */
  window.addEventListener('pagehide', function(){
    if(!ts.r) return;
    ts.e += Date.now() - ts.r; ts.r = 0; ts.p = 'page'; tsave();
    if(loaded && navigator.sendBeacon){
      try{
        navigator.sendBeacon(api(),
          new Blob([build()], {type: 'text/plain; charset=utf-8'}));
      }catch(_e){}
    }
  });
  /* 戻る/進むで bfcache から復活した時(load は走らない)も再開判定をやり直す */
  window.addEventListener('pageshow', function(ev){
    if(!ev.persisted) return;
    try{ ts = JSON.parse(localStorage.getItem(TKEY)) || ts; }catch(_e){}
    trender(); topen();
  });
  /* 押し忘れフォールバック: 解答欄への最初の入力で自動開始
     (タイマー操作と「解答済み」チェック自体は対象外) */
  function tguard(ev){
    if(ev.target.closest('.timer') || ev.target.closest('.done')) return;
    var done = box.querySelector('.done input');
    if(!ts.k && !ts.r && !(done && done.checked)) tstart('auto');
  }
  box.addEventListener('input', tguard, true);
  box.addEventListener('change', tguard, true);

  /* 解答.md の該当セクション本文を組み立てる(パーサと同じ書式を保つ) */
  function build(){
    var done = box.querySelector('.done input').checked;
    var label = kind === 'lab' ? (done ? '[x] 実装完了' : '[ ] 未着手')
                               : (done ? '[x] 解答済' : '[ ] 未着手');
    var head = '## Q' + no + ' (' + (kind === 'lab' ? 'ラボ' : '紙面') + ' ' +
               ref + ')   状態: ' + label;
    var lines = [head, ''];
    if(kind === 'lab'){
      lines.push('メモ: ' + val('.memo'));
    }else{
      lines.push('解答: ' + ansValue());
      lines.push('根拠: ' + val('.why'));
    }
    if(ck.r){                        /* 答え合わせ済み(BL-212): 確定結果を残す */
      lines.push('答え合わせ: ' + (ck.r === 'ok' ? '正解' : '不正解') + (ck.t ? ' ' + ck.t : '') +
                 (ck.p ? ' ' + ck.p : '') + (ck.k ? ' 正解=' + ck.k : ''));
    }
    if(ts.k){                        /* 計測があった時だけ 所要: 行を書く(BL-144) */
      lines.push('所要: ' + tfmt(tnow()) + (ts.k === 'auto' ? ' (自動開始)' : ''));
    }
    return lines.join('\n') + '\n';
  }
  /* 選択式はラジオ/チェックボックス、記述式は textarea。
     ★複数選択は**チェックされた全部**を「・」で連結する(1つ目だけ読むと
       解答が欠ける。2026-08-11 に複数選択問題を追加した際の修正)。 */
  function ansValue(){
    var on = box.querySelectorAll('.opts input:checked');
    var vals = Array.prototype.map.call(on, function(e){ return e.value; });
    /* 穴埋め形(BL-191): 空欄ごとのプルダウン(select.msel)。空(未選択)は除く。
       日英 2 版のページでは同じ空欄のプルダウンが版ごとにある。数えるのは既定の版のものだけ(data-alt は写し)。 */
    document.querySelectorAll('select.msel:not([data-alt])').forEach(function(sl){ if(sl.value) vals.push(sl.value); });
    if(vals.length){ return vals.sort().join('・'); }
    return val('.ans');
  }
  function val(sel){
    var el = box.querySelector(sel);
    if(!el) return '';
    return (el.value || '').replace(/\r/g, '').replace(/\n/g, ' ').trim();
  }

  /* 既存の 解答.md を読んでフォームへ復元(VSCode で直接書いた内容も拾う) */
  function load(){
    fetch(api()).then(function(r){
      if(!r.ok) throw new Error('HTTP ' + r.status);
      return r.text();
    }).then(function(t){
      var m = t.match(/状態:\s*\[([ xX])\]/);
      if(m) box.querySelector('.done input').checked = m[1].toLowerCase() === 'x';
      var a = t.match(/^[ \t]*解答:[ \t]*(.*)$/m);
      var w = t.match(/^[ \t]*根拠:[ \t]*(.*)$/m);
      var mm = t.match(/^[ \t]*メモ:[ \t]*(.*)$/m);
      /* ★選択式(ラジオ/チェックボックス)には .ans 要素が無い。ここで .ans の
         存在を条件にすると**選択式の解答だけ復元されない**(保存はされているので
         開き直すと選択が消えたように見える。2026-08-12 にユーザ報告で発覚)。
         setAns() は選択式・記述式の両方を扱えるので、無条件に呼ぶ。 */
      if(a) setAns(a[1].trim());
      if(w && box.querySelector('.why')) box.querySelector('.why').value = w[1].trim();
      if(mm && box.querySelector('.memo')) box.querySelector('.memo').value = mm[1].trim();
      /* 所要の復元: localStorage が空(別ブラウザ等)なら 解答.md の値を種にする */
      var du = t.match(/^[ \t]*所要:[ \t]*(?:(\d+):)?(\d+):(\d\d)(\s*\(自動開始\))?/m);
      if(du && !ts.k && !ts.e){
        ts.e = ((+(du[1] || 0)) * 3600 + (+du[2]) * 60 + (+du[3])) * 1000;
        ts.k = du[4] ? 'auto' : 'manual';
        tsave();
      }
      var c = t.match(/^[ \t]*答え合わせ:[ \t]*(正解|不正解)(?:[ \t]+(\d\d:\d\d:\d\d))?(?:[ \t]+(.*))?$/m);
      if(c){
        ck.r = (c[1] === '正解') ? 'ok' : 'ng'; ck.t = c[2] || '';
        var rest = (c[3] || ''), km = rest.match(/(?:^|\s)正解=(\S+)/);
        ck.k = km ? km[1] : '';
        ck.p = rest.replace(/(?:^|\s)正解=\S+/, '').trim();
      }
      trender();
      loaded = true; sync(); lock(); say('Loaded');
      topen();                       /* 解答済みかどうか確定してから自動開始判定 */
    }).catch(function(e){
      say('Cannot write to the answer sheet (' + e.message +
          '). Open this page through scripts/pack.sh serve.', true);
      box.classList.add('offline');
      topen();                       /* 保存不能でも計測自体は生かす(localStorage) */
    });
  }
  function setAns(v){
    v = (v || '');
    var hit = false;
    /* 組合せ形(項目①〜×記号): 「①D・②A」(自動保存)でも「①-D、②-A」(手書き)でも拾う。
       値「①D」のラジオが無い(通常の選択式)なら、下の記号だけの復元へ落ちる。 */
    var pairs = v.replace(/([\u2460-\u2473])\s*[－\-–—:：=]?\s*([A-Ja-j])/g, '$1$2')
                 .toUpperCase().match(/[\u2460-\u2473][A-J]/g);
    if(pairs){
      pairs.forEach(function(P){
        var r = box.querySelector('.opts input[value="' + P + '"]');
        if(r){ r.checked = true; hit = true; return; }
        document.querySelectorAll('select.msel option[value="' + P + '"]').forEach(function(o){
          o.parentNode.value = P; hit = true;
        });
      });
      if(hit) return;
    }
    var letters = v.toUpperCase().match(/[A-J]/g);
    if(letters){
      letters.forEach(function(L){
        var r = box.querySelector('.opts input[value="' + L + '"]');
        if(r){ r.checked = true; hit = true; }
      });
    }
    if(hit) return;
    var free = box.querySelector('.ans');
    if(free && free.tagName === 'TEXTAREA') free.value = v;
  }
  function sync(){
    box.querySelectorAll('.opts label').forEach(function(l){
      l.classList.toggle('on', l.querySelector('input').checked);
    });
    mirror();
  }
  /* 穴埋め形: 本文中のプルダウンの選択値を、同番号の鏡(span.bmirror)と解答欄の要約(.clsum)へ映す */
  function mirror(){
    var parts = [];
    document.querySelectorAll('select.msel:not([data-alt])').forEach(function(sl){
      var k = sl.dataset.k || (sl.value || '').charAt(0);
      var v = sl.value ? sl.value.slice(1) : '';
      if(k){
        document.querySelectorAll('.bmirror[data-k="' + k + '"]').forEach(function(m){
          m.textContent = v ? ('［' + k + ' ' + v + '］') : ('［' + k + '］');
        });
        parts.push(k + (v ? v : '－'));
      }
    });
    var sum = box.querySelector('.clsum');
    if(sum) sum.textContent = parts.length ? parts.join('　') : '';
  }

  function save(){
    if(!loaded) return;
    var body = build();
    say('Saving…');
    fetch(api(), {method:'POST', headers:{'Content-Type':'text/plain; charset=utf-8'},
                  body: body})
      .then(function(r){
        if(!r.ok) throw new Error('HTTP ' + r.status);
        /* ★何が保存されたかを必ず表示する。「保存しました」だけだと、
           保存が効いているのか確かめる術が無い(2026-08-12 ユーザ指摘)。 */
        var m = body.match(/^[ \t]*(解答|メモ):[ \t]*(.*)$/m);
        var what = m ? (m[1] === 'メモ' ? 'Notes' : 'Answer') + ' ' + (m[2].trim() || '(empty)') : '';
        var t = new Date().toTimeString().slice(0, 8);
        say('Saved ' + t + ' — ' + what);
      })
      .catch(function(e){ say('Save failed: ' + e.message, true); });
  }
  function queue(){ sync(); clearTimeout(timer); timer = setTimeout(save, 600); }

  box.addEventListener('input', queue);
  box.addEventListener('change', queue);
  document.addEventListener('change', function(ev){
    var t = ev.target;
    if(!(t && t.classList && t.classList.contains('msel'))) return;
    /* 日英 2 版のページ: 同じ空欄のもう一方の版のプルダウンへ写す(値は両版とも「①D」の形で同じ) */
    if(t.dataset.k) document.querySelectorAll('select.msel[data-k="' + t.dataset.k + '"]').forEach(function(sl){
      if(sl !== t) sl.value = t.value;
    });
    if(!box.contains(t)) queue();
  });
  /* タイマーUIを「解答済み」チェックの直前に置き、チェックで計測を確定する */
  var doneLbl = box.querySelector('.done');
  if(doneLbl){
    doneLbl.parentNode.insertBefore(tui, doneLbl);
    doneLbl.querySelector('input').addEventListener('change', function(ev){
      if(ev.target.checked) tpause('user');
    });
  }
  trender();
  load();
})();
"""


PAGE = """<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<script>if(window.top!==window.self)document.documentElement.classList.add('framed')</script>
<style>{css}</style>
</head>
<body{body_class}>
<main>
{meta}
{body}
</main>
{nav}
{scripts}
</body>
</html>
"""


def build_nav(nav):
    """nav = [{'label':..., 'href':..., 'current':bool, 'target':...}, ...] → ナビ HTML。"""
    if not nav:
        return ""
    parts = []
    for i, it in enumerate(nav):
        label = html.escape(it["label"])
        if it.get("spacer"):
            parts.append('<span class="sp"></span>')
        if it.get("current"):
            parts.append(f'<span class="cur">{label}</span>')
        else:
            target = f' target="{html.escape(it["target"])}"' if it.get("target") else ""
            parts.append(f'<a href="{html.escape(it["href"])}"{target}>{label}</a>')
        if i < len(nav) - 1 and not nav[i + 1].get("spacer"):
            parts.append('<span class="cur">·</span>')
    return '<div class="nav">' + "".join(parts) + "</div>"


def _lang_body(md_text, inline_blanks, allow_html):
    """1 版ぶんの本文 HTML。(body, has_mermaid)。"""
    body, has_mermaid = md_to_body(md_text, allow_html=allow_html)
    # ★穴埋め形(BL-191/198): ［①］ の位置にプルダウンを埋め込む(本文中で直接選ぶ・2026-09-20 ユーザ要望)。
    #   同じ番号の 2 回目以降は選択値を映す鏡(span.bmirror)にする(同名 select の二重計上を避ける)。
    for k, sel_html in (inline_blanks or {}).items():
        mark = f"［{k}］"
        first = body.find(mark)
        if first < 0:
            continue
        body = body[:first] + sel_html + body[first + len(mark):]
        body = body.replace(mark, f'<span class="bmirror" data-k="{k}">{mark}</span>')
    return body, has_mermaid


def render(md_text, title="問題", nav=None, meta="", mermaid_js=None,
           mermaid_mode="cdn", answer_form="", inline_blanks=None,
           extra_css="", body_class="", allow_html=False,
           lang="", alt_md=None, alt_lang="", alt_inline_blanks=None):
    """Markdown 文字列 → HTML 文字列。

    mermaid_mode:
      cdn   … ふつうの HTML。mermaid は CDN から読む(既定・数十KB)
      embed … mermaid 本体を埋め込む(3.5MB・外部参照ゼロ・オフライン用)
      none  … 図はソースのまま表示(JS を一切入れない)
    mermaid_js: embed 時に使うソース(None なら MERMAID_JS を読む)。
    alt_md: もう一方の言語の版(BL-236 (c))。渡すと 2 版を 1 ページに持ち、右上のボタンで切り替わる。
      md_text が既定で出す版(lang)、alt_md が切替先(alt_lang)。lang/alt_lang は "en" / "ja"。
      解答欄(answer_form)は共通で 1 つ。渡さなければ従来どおりの 1 版のページ。
    """
    body, has_mermaid = _lang_body(md_text, inline_blanks, allow_html)
    two = alt_md is not None and {lang, alt_lang} == {"en", "ja"}
    if two:
        alt_body, alt_mermaid = _lang_body(alt_md, alt_inline_blanks, allow_html)
        has_mermaid = has_mermaid or alt_mermaid
        body = (LANG_EARLY + '<button type="button" class="langsw" title="Switch the question text '
                'between English and Japanese"></button>'
                f'<div class="lv" data-l="{lang}">{body}</div>'
                f'<div class="lv" data-l="{alt_lang}">{alt_body}</div>')
    scripts = ""
    if has_mermaid and mermaid_mode != "none":
        if mermaid_mode == "cdn":
            scripts = (f'<script src="{MERMAID_CDN}"></script>\n'
                       f"<script>{MERMAID_INIT}</script>")
        else:
            js = mermaid_js if mermaid_js is not None else read_mermaid()
            if js:
                scripts = f"<script>{js}</script>\n<script>{MERMAID_INIT}</script>"
    meta_html = f'<div class="meta">{html.escape(meta)}</div>' if meta else ""
    if answer_form:
        body += answer_form
        scripts += "\n<script>" + ANSWER_JS + "</script>"
    if two:
        scripts += "\n<script>" + LANG_JS + "</script>"
    if nav:
        scripts += "\n<script>" + NAV_JS + "</script>"
    body_attr = (f' class="{body_class}"' if body_class else "") + (f' data-lang="{lang}"' if two else "")
    return PAGE.format(title=html.escape(title), css=CSS + (extra_css or ""),
                       body_class=body_attr,
                       nav=build_nav(nav), meta=meta_html, body=body,
                       scripts=scripts)


_MERMAID_CACHE = {}


def read_mermaid(path=MERMAID_JS):
    """同梱用 mermaid.min.js を読む(無ければ None=図はソース表示にフォールバック)。"""
    if path in _MERMAID_CACHE:
        return _MERMAID_CACHE[path]
    js = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            js = fh.read()
        # </script> がソース中にあると埋め込みが壊れる(mermaid には現れないが保険)
        js = js.replace("</script>", "<\\/script>")
    else:
        print(f"[render_html] 警告: {path} が無いため図はソース表示になります",
              file=sys.stderr)
    _MERMAID_CACHE[path] = js
    return js


def render_file(in_path, out_path, title=None, nav=None, meta="", mermaid_js=None,
                mermaid_mode="cdn", answer_form="", inline_blanks=None,
                lang="", alt_path=None, alt_lang="", alt_inline_blanks=None):
    with open(in_path, encoding="utf-8") as fh:
        text = fh.read()
    assert_not_answer_key(in_path, text)
    alt_md = None
    if alt_path:
        with open(alt_path, encoding="utf-8") as fh:
            alt_md = fh.read()
        assert_not_answer_key(alt_path, alt_md)
    if title is None:
        m = re.search(r"^#\s+(.+)$", text, re.M)
        title = m.group(1).strip() if m else os.path.basename(in_path)
    out = render(text, title=title, nav=nav, meta=meta, mermaid_js=mermaid_js,
                 mermaid_mode=mermaid_mode, answer_form=answer_form, inline_blanks=inline_blanks,
                 lang=lang, alt_md=alt_md, alt_lang=alt_lang, alt_inline_blanks=alt_inline_blanks)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(out)
    return out_path


# --------------------------------------------------------------------------
# 自己診断: questions/ 全件を描画して構造を機械検分する
# --------------------------------------------------------------------------
def selftest(repo=REPO):
    import glob
    srcs = sorted(glob.glob(f"{repo}/questions/*.md"))
    if not srcs:
        sys.exit("[selftest] questions/*.md が見つかりません")
    outdir = tempfile.mkdtemp(prefix="render_selftest_")
    ng, n_mermaid, n_fence = 0, 0, 0
    sizes = []
    for src in srcs:
        with open(src, encoding="utf-8") as fh:
            text = fh.read()
        body, has_mm = md_to_body(text)
        n_mermaid += 1 if has_mm else 0
        # フェンスの中身が1文字も欠けていないことを確認(show 出力の保全)
        for block in re.findall(r"^```[^\n]*\n(.*?)^```$", text, re.M | re.S):
            n_fence += 1
            if html.escape(block).rstrip("\n") not in body:
                print(f"  NG フェンス欠落: {os.path.basename(src)}")
                ng += 1
                break
        # 選択肢が1つずつカード化されているか。
        # ★原文側の数え上げは CHOICE_RE と別の広い正規表現で行う(同じ式で数えると
        #   A-F 決め打ちのような取りこぼしを検出できない。2026-08-08 に G が落ちた)
        if "## 選択肢" in text:
            sec = text.split("## 選択肢", 1)[1]
            n_ch = body.count('class="choice"')
            n_src = len(re.findall(r"^\*{0,2}([A-Z])[.．)）]\*{0,2}[ \t]*$|"
                                   r"^\*{0,2}([A-Z])[.．)）]\*{0,2}[ \t]+\S",
                                   sec, re.M))
            if n_ch < 2 or n_ch != n_src:
                print(f"  NG 選択肢の分割 {os.path.basename(src)}: "
                      f"HTML {n_ch} 個 / 原文 {n_src} 個")
                ng += 1
        # 未エスケープの生タグが本文に漏れていないか(<br/> は mermaid 内のみ)
        stripped = re.sub(r'<pre class="mermaid">.*?</pre>', "", body, flags=re.S)
        if "<br/>" in stripped:
            print(f"  NG 生タグ漏れ: {os.path.basename(src)}")
            ng += 1
        out = os.path.join(outdir, os.path.basename(src).replace(".md", ".html"))
        render_file(src, out)
        sizes.append(os.path.getsize(out))
    print(f"[selftest] {len(srcs)} 件描画 / mermaid 図あり {n_mermaid} 件 / "
          f"コードフェンス {n_fence} 個 / NG {ng} 件")
    print(f"[selftest] ページサイズ 中央値 {sorted(sizes)[len(sizes) // 2] // 1024}KB "
          f"/ 最大 {max(sizes) // 1024}KB (mermaid=cdn)")
    print(f"[selftest] 出力: {outdir}")
    # 正解キーを弾けることの確認(ガードが生きているか)
    keys = sorted(glob.glob(f"{repo}/answers/*.md"))
    if keys:
        import subprocess
        r = subprocess.run([sys.executable, __file__, "--in", keys[-1],
                            "--out", os.path.join(outdir, "leak.html")],
                           capture_output=True, text=True)
        ok = r.returncode == 3 or "拒否" in (r.stdout + r.stderr)
        print(f"[selftest] 漏洩ガード: {'OK(拒否した)' if ok else 'NG(通してしまった)'}")
        ng += 0 if ok else 1
    return 1 if ng else 0


def main():
    ap = argparse.ArgumentParser(description="問題文 Markdown → 単一ファイル HTML")
    ap.add_argument("--in", dest="src", help="入力 Markdown")
    ap.add_argument("--out", dest="dst", help="出力 HTML")
    ap.add_argument("--title", default=None)
    ap.add_argument("--meta", default="", help="タイトル下の小さな注記")
    ap.add_argument("--nav-json", default=None,
                    help="ナビ定義 JSON([{label,href,current,spacer,target}])")
    ap.add_argument("--mermaid", choices=MERMAID_MODES, default="cdn",
                    help="図の描画方法(既定 cdn=ふつうのHTML / embed=オフライン用)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        sys.exit(selftest())
    if not a.src or not a.dst:
        ap.error("--in と --out は必須(または --selftest)")
    nav = None
    if a.nav_json:
        with open(a.nav_json, encoding="utf-8") as fh:
            nav = json.load(fh)
    print(render_file(a.src, a.dst, title=a.title, nav=nav, meta=a.meta,
                      mermaid_mode=a.mermaid))


if __name__ == "__main__":
    main()
