# M15 — 実践(2) トンネルと autoroute

ラボ **XRT-18** の課題です。ラボから離れた場所でも読めるように、ここに載せています。
取り組むのはラボのワークスペースです。**Tasks** タブに、課題ごとの確認ボタン、段階式のヒント、
通過後に開く模範解があります。コマンド例は意図して示していません。

## M15 — トラフィック エンジニアリング

### 課題 M15-2
<p class="tolab"><a href="/_learn?id=XRT-18&amp;step=m15t2">ワークスペースで開く</a> — 読み物: <a href="g2-m15-rsvp-tunnel.html#s2-1">2.1 TE トンネルは片方向の LSP</a> · <a href="g2-m15-rsvp-tunnel.html#s2-6">2.6 上がったトンネルは、何も運ばない</a> · <a href="g2-m15-rsvp-tunnel.html#s2-7">2.7 autoroute announce: ヘッドエンドだけが知る近道</a> · <a href="g2-m15-rsvp-tunnel.html#s2-9">2.9 forwarding adjacency: トンネルを IGP のリンクにする</a> · <a href="g2-m15-rsvp-tunnel.html#s3-1">3.1 トンネルと autoroute</a> · <a href="g2-m15-rsvp-tunnel.html#s3-4">3.4 出力の読み方</a></p>


CE1 と CE2 の間のトラフィックを TE トンネルで伝送します。

- PE1 に PE2 宛ての **tunnel-te10**、PE2 に PE1 宛ての **tunnel-te10** を作成してください。どちらも **20 Mbps** を予約し、動的に計算された
  パスを使用します。
- 172.16.1.0/24 と 172.16.2.0/24 の間のトラフィックは、スタティック ルートを使用せずに、両方向ともこれらのトンネルを通る必要があります。
- 他のルータが、IS-IS でこれらのトンネルをリンクとして学習しないようにしてください。
