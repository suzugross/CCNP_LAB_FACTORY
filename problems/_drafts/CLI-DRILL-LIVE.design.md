# XR の素振りを実機(XRd)で(BL-289)— 設計と PoC の記録

2026-11-24 ユーザ案で着手。いまの素振り台(BL-278・`games/cli-drill/`)は、実機から採った `?` の一覧・文言を
シミュレータ(`iosxr.js`)で再現している。単元ごとに試験ラボを起こして採り、骨組みの印で写し、採れない場面は黄の注記で逃がす。
この案は、打つ相手を**常に起動しておく XRd の実機**に替え、お題を始めるたびに**その盤面の設定へ巻き戻す**。

## 1. ねらいと住み分け

- XR の素振りは実機を主にする。採取と再現の手間(単元・版ごとの `?` の木・骨組みの印・試験の記録)が要らなくなり、
  素振り台の約束の 1 番(実機に忠実)が作り方で満たされる。お題の外も自由に打て、show の状態も本物が出る。
- いまのシミュレータは捨てない。**Junos**(vJunos は重く、CML と同時に起こさない)と、**CML が止まっている時**の代わりに残す。
- 読み物の `:::drill` は、素振り用ラボが起きていれば実機の端末、起きていなければいまのシミュレータを開く(案)。
- お題の書式(`games/cli-drill/drills/*.yml` の want/forbid・commits・cmd・trialDone・setupCommits・answer)はそのまま使う。
  照合の相手が、ブラウザの中の仮想の設定から、実機の running-config とコミットの履歴に替わる。

## 2. 盤面(PoC)

`problems/_POC-XRDRILLLIVE`: XRd 26.1.1 を 2 台(XR1・XR2)。Gi0/0/0/0 同士・Gi0/0/0/1 同士・Gi0/0/0/7 同士でつなぐ
(間の Gi0/0/0/2〜6 も機器にできる)。初めの設定は Loopback0 と Gi0/0/0/0・1 のアドレスだけ。お題の盤面の設定は PoC の中で流し込む。
→ 2026-11-24 に正式な定義 `DRILL-XR-01` へ置き換えた(§5.12)。

★**盤面にはお題で使う口を全部用意する**(2026-11-24 実測)。XRd は機器に無い口(CML で作っていない slot)の設定を、エラーを出さずに
`interface preconfigure …` として受け、`show running-config` にも `show ipv4 interface brief` にも出さない。解く人には「打ったのに
消えた」に見える。CML の XRd は使う最大の slot まで間も作る(gen_cml_lab の contiguous_slots)ので、最大の番号の口に線を 1 本引けばよい。

## 3. PoC で確かめること

| # | 論点 | 確かめ方 | 結果 |
|---|---|---|---|
| P1 | お題の設定への巻き戻し | 管理 IF の SSH で `configure` → 盤面の設定を流す → `commit replace`。所要時間・戻り切るか(同じ形の置き換え= `set-overload-bit` の類いも)・管理 IF とユーザが残るか | ✅ §3.1 |
| P2 | 解く人の残した状態の後始末 | 別のセッションで ①未コミットの変更を開いたまま ②`commit confirmed` の確認待ち ③`configure exclusive` を残し、P1 の巻き戻しが通るか・どう片付けるか | ✅ §3.2 |
| P3 | コミットの履歴を扱うお題 | 巻き戻しのたびに履歴が積もる。同じラベル(`commit label DRILL-1`)を繰り返すと断られるか・履歴を消す手段(`clear configuration commits`)・消した後の rollback の動き | ✅ §3.3 |
| P4 | 資源 | 2 台の実使用メモリ(CML の system_stats)。XRv9000 の学習ラボと並べた時の余裕 | ✅ §3.4 |
| P5 | 連続稼働 | 数日つけたままにして、SSH・コンソール・commit が効き続けるか(XRd は 1〜2GB の定義で 12〜24 時間で固まった前歴。いまは 2 vCPU/3GB) | 計測中 §3.5 |
| P6 | 単元のコマンドが XRd にあるか | XR トラックの模範解(`poc/xr/solve_xrt*.sh` ほか)の設定を XRd に流し、入力で弾かれる行・commit で弾かれる行を数える | ✅ §3.6 |

道具= `poc/xr/drill_live_poc.py`(base・p1・p2・p2c・p3・p5)・`poc/xr/drill_live_p6.py`(P6)。記録= `private/cli-drill/live/`
(running-config にユーザの秘密のハッシュが入るので非公開)。版= XRd 26.1.1(CML 2.10.1・xrd 定義 2 vCPU/3GB)。

### 3.1 P1 巻き戻し(2026-11-24)

- 方式= 管理 IF の SSH で `configure` → 盤面の設定の全文を 20 行ずつ流す → `commit replace` → 問い
  `Do you wish to proceed? [no]:` に `yes` → `end`。全文= 素の盤面の running-config(見出しの `!!` の行と `end` を除く)＋お題の分。
- 所要時間= 32〜54 行で **2.1〜3.4 秒**(流す 1.3〜1.9 秒＋commit 0.8〜1.5 秒)。素の盤面 ⇄ お題 B(IS-IS・BGP・Loopback)を 3 往復と、
  途中で汚した設定(同じ形の置き換え・口の停止・名前の変更・新しい口・既存の行の削除・hostname の変更)からの戻りで、
  戻した後の running-config は流した全文と**道の集合で一致**(余り 0・不足 0)。
- ★**同じお題のやり直し(B → 汚す → B)でも戻る**。`set-overload-bit` → `set-overload-bit on-startup wait-for-bgp` の置き換えは、
  `rollback configuration` では戻らない型(xr_reset.py の注記・26.1.1)だが、`commit replace` では `set-overload-bit` に戻った(2 回)。
  → 素振りの巻き戻しは rollback でなく commit replace にする。
- 管理 IF・ユーザ・SSH の設定は全文に入っているので、巻き戻しの後も同じ SSH のセッションがそのまま使えた。

### 3.2 P2 解く人の残した状態の後始末

| 残した状態 | 巻き戻し(commit replace)は | 片付け方 |
|---|---|---|
| ①未コミットの変更を開いたまま(別の vty) | **通る**。解く人の側は残ったまま。その後で解く人が `commit` すると `One or more commits have occurred from other configuration sessions … Do you wish to proceed with this commit anyway? [no]:` と聞かれ、yes なら古い変更が新しいお題の上に乗る | `show configuration sessions` で ID を取り `clear configuration sessions <ID>` → 解く人の側に `This configuration session was terminated by user … from line 'vty0'` と出て EXEC へ戻る(変更は捨てられる) |
| ②`commit confirmed` の確認待ち(解く人がつないだまま) | **断られる**: `% Cannot commit because there is an unexpired trial/rollback session '<ID>'.`(`rollback configuration last 1` も同じ文言で断られる) | 確認待ちのセッションは 2 つ並ぶ(設定のセッションと trial)。**両方を `clear configuration sessions`** すれば通る |
| ②'確認待ちのまま解く人のセッションが切れた | **断られる**(同上)。trial のセッションだけが残る | trial の ID を `clear configuration sessions` すれば通る。★片付けた時点で確認待ちの設定は**残ったまま確定扱い**になり、後で期限が来ても巻き戻りは走らない(30 秒の確認待ちで、片付け → 盤面へ巻き戻し → 45 秒待って盤面のまま・履歴に Rollback の記録なし)。メモ「期限まで他からコミット不可」は片付けをしなかった時の話 |
| ③`configure exclusive`(未コミットの変更あり) | **断られる**: `% Cannot 'commit replace'. The Configuration Namespace is locked by another agent.`(一覧の Lock の欄に `*`) | `clear configuration sessions <ID>` で通る(`p2c`。初回は ②' の確認待ちが残っていて exclusive に入れなかった= `Cannot enter exclusive mode. A trial commit is underway in another configuration session.`) |

→ 開始ボタンの手順= **`show configuration sessions` の全 ID を `clear configuration sessions` → commit replace**。自分(採点機)の
セッションは configure する前に片付けるので一覧に出ない。

### 3.3 P3 コミットの履歴

- 同じラベルの繰り返しは断られる: `% Failed to commit .. As the specified label is already assigned to a previous commit. Please recommit the changes with a different label.`
  → 「`commit label DRILL-1`」のお題を 2 回目に解くと必ず失敗する。履歴を消さないと成り立たない。
- 消す手段= EXEC の `clear configuration commits oldest <0-30>`(1 回 30 件まで)・`diskspace <KB>`。問い
  `Continue with deletion?[confirm]` は **Enter で答える**(`yes` と打つと y で確定し、残りの `es` がコマンドとして打たれて誤りになる)。
  30 件を 2.2 秒で消せた。消しても running-config は変わらない。
- ★**履歴を空にすると、コミット ID は 1000000001 から振り直される**(DRILL-1 が 1000000001、次の rollback が 1000000002)。
  → お題の前置きのコミット(setupCommits)を毎回同じ ID で再現できる。シミュレータの盤面 JSON(XRT-01 の履歴 8 回)に近い形が作れる。
- 履歴が空のときの `rollback configuration last 1` は `% Invalid input detected`(範囲が無い)。
- 開始ボタンの順= 片付け → commit replace → **履歴を消す**(replace の回も消える)→ setupCommits を流す。replace の後に消しても設定は残った。
- 履歴が保持される件数はこの版で少なくとも 30。

### 3.4 P4 資源

- PoC ラボ(XRd 2 台＋管理用の部品)を起こすと CML の使用が 28.6 → 32.6 GiB(**+3.9 GiB**)。XRd の定義は 1 台 3GB。
  XRT-18(XRv9000 1 台＋XRd 3 台＋IOL)と並べて空き 14.6 GiB。XRv9000 を 2 台使う学習ラボ(1 台 20GB)と並べるのは、ホストの 47GB では難しい見込み(試していない)。

### 3.5 P5 連続稼働(計測中)

- 2026-11-24 11:43 UTC から `drill_live_poc.py p5` を切り離して起動(PID は `private/cli-drill/live/p5.pid`)。30 分おきに XR1・XR2 へ
  ログインして `show version` の稼働時間を取り、XR1 で素の盤面 ⇄ お題 B の巻き戻しを 1 往復して一致を見る。1 回 1 行で `p5.log`。
  96 時間で自分で終わる。途中で止めるなら `private/cli-drill/live/p5.stop` を置く(次の回で終わる)。
- 1 回目= ログイン 1.6 秒・巻き戻し 3.5 秒/3.4 秒・一致(盤面の起動から 33 分)。
- ★XR2 は 2026-11-24 12:07 UTC ごろに CML で wipe して起こし直した(実装中の事故・§5.2)。XR2 の稼働時間はそこから数える(固まったのではない)。
  連続稼働の判断は、置き換えまで毎回している XR1 の記録を主にする。

### 3.6 P6 単元のコマンドが XRd にあるか

方式= XR トラックで **XRv9000 に入れていた機器**の模範解(`solve_xrt*.sh`)を、その学習ラボの初めの設定(XRv9000 の口の名前で
描いたテンプレート)を XRd に commit replace で入れてから流す(`drill_live_p6.py run-init`)。ほかの機器への行は流さない。
XRd だけで組んだ単元(XRT-03〜05・07・08・15・16 と各ラボの XRd の機器)は元から XRd で動いているので対象外。
XRT-01(M0・M1)はコンソール経由で履歴の仕込みに依るので外した(M0・M1 の型は P1〜P3 で見た)。

| 学習ラボ(単元) | 機器 | XRd で弾かれた行 |
|---|---|---|
| XRT-02(M2・M3) | XR01 | `lpts pifib hardware police` → `flow icmp local rate 50`(入力で Invalid input)・初めの設定の `telnet vrf default ipv4 server max-servers 5`(入力で Invalid input) |
| XRT-06(M7) | XR01 | なし(束・BFD・NSF/GR も設定は通る) |
| XRT-09(M9)・XRT-10(M10)・XRT-11(M11)| XR01・XR03 | なし |
| XRT-14(M12) | XR01 | `service-policy input …` を口に付ける行(commit で `'NetIO' … Invalid argument`。同じ commit の class-map・policy-map も巻き戻る)・`ipv4 verify unicast source reachable-via rx`(commit で `Platform doesn't support strict RPF on this card`)・`ipv4 access-group … ingress hardware-count`(入力で Invalid input) |
| XRT-17(M6 追補)・XRT-18(M15) | PE1 | なし |

→ **素振りを XRd で回せないのは M12(QoS とセキュリティの一部)と M2/M3 の LPTS・telnet サーバだけ**。ここは素振り台のシミュレータ
(または XRv9000 を起こしている時だけ)に残す。模範解の行に限った確かめなので、お題を作る時はその行を XRd に流して確かめる(実装の段 1)。
1 巡目は初めの設定を入れずに流し、BGP のアドレス ファミリーが無い・束の口にアドレスがある、で落ちた行が混じった(XRd の差ではない)。
2 巡目はテンプレートの末尾の `end` まで流して commit replace が問いに食われ、前のラボの設定が残った(道具を直して 3 巡目が上の表)。

## 4. 開始ボタンの手順(PoC で決まった形)

1. `show configuration sessions` の ID を全部 `clear configuration sessions <ID>`(未コミット・確認待ち・exclusive をまとめて片付ける)
2. `configure` → お題の盤面の全文(管理 IF・ユーザ・SSH を含む)を流す → `commit replace` → `yes` → `end`(失敗したら `abort`)
3. `clear configuration commits oldest <n>`(30 件ずつ・問いは Enter)で履歴を空に → ID が 1000000001 から振り直される
4. お題の前置きのコミット(setupCommits)を流す
5. 盤面の running-config がお題の全文と道の集合で一致するかを確かめてから端末を開く

所要は 1〜2 で約 3 秒(数十行)〜6 秒(200 行)。管理 IF の SSH を解く人が壊した時は 2 ができない → コンソール経由で同じ手順を流す
(未実装。お題で管理 IF に触れさせないなら起きない)。

## 5. 実装(縦切り= M0・M1・M14 の XR のお題 15 本)— 2026-11-24

ユーザ「並行して実装に入ってください」(P5 の見張りと並行)。

### 5.1 置き場と動き

| 物 | 置き場 |
|---|---|
| 中身(盤面の再現・片付け・判定の材料・打った行の記録・経路・試験) | `topologies/xr_drill_live.py`(公開) |
| ワークスペースへの組み込み | `topologies/lab_console.py` の make_app で `xr_drill_live.add_routes(app)`(経路を足すだけ) |
| 画面(実機モード) | `games/cli-drill/index.html`(打つ相手の切替・「始める」・xterm.js の端末・確かめ) |
| 判定に渡す形の変換 | `games/cli-drill/iosxr.js` の `XrSim.liveAdapter`(画面と試験で共通) |
| 判定の試験ページ | `games/cli-drill/tests/live.html` |
| 使う機器 | 素振り用ラボの problem.yml の `drill_live_nodes`(P5 の間は `[XR2]`。見張りが XR1 を置き換えるため) |

- 開く URL= **`http://10.1.10.3:8897/drill/`**(ワークスペースが素振り台の束= `reading/_cli-drill/` を同じ出どころで配る)。
  ポータル(8899)の `/_read/_cli-drill/` から開いた時は、今までどおりシミュレータだけ。
- 実機モードは「XR のお題」かつ「素振り用ラボの機器に SSH が届く」時だけ。切替(実機/シミュレータ)は閲覧者のブラウザに覚える。
- 「始める」「やり直す」= `POST /api/drill/start`。機器ごとの錠で 1 つずつ。打った行の記録は始めるたびに空にする。
- 「確かめる」= `GET /api/drill/state`(running-config を道の 1 行 1 文に・コミットの履歴・確認待ちの有無・打った行とモード)→
  `XrSim.checkDrill(XrSim.liveAdapter(state))`。今その機器が別のお題の盤面なら「やり直すで始めてから」と出す。
- 端末= `/ws/drill`(asyncssh で機器の管理 IF へ。ワークスペースの `/ws/console` と同じ Origin の検査)。打った行は中継が
  機器のエコーから 1 行を組み立てて記録する(`LineTracker`。XR のエコーは `\b`・`\r`・上書き・空白だけ= XR2 で Tab・?・BackSpace・矢印・Ctrl-A/E/U を実測)。
  Enter の数だけ確定したプロンプトの行を記録し、`?` の一覧の前の行は記録しない。

### 5.2 盤面の作り方で分かったこと

- ★**打ち込み(貼り付け)で盤面を流すのは危ない**。送る間隔を詰めたところ、XR2 で行が欠けたまま `commit replace` が確定し、
  ユーザの秘密と管理 IF を失って SSH もコンソールのログインもできなくなった(CML で wipe して起こし直した)。
  → **SFTP で `/harddisk:` に設定のファイルを置き、`load harddisk:/…` で読み込む**形に替えた。さらに replace の前に
  `show configuration`(load の後は読み込んだ全文が出る)を取り、管理 IF・ユーザ・SSH の行が 1 行でも欠けていれば確定せず `abort` する。
- 盤面の記録(XRT-01 の XR01= XRv9000 24.3.1)のうち XRd 26.1.1 に無いもの= `telnet … server`・`ntp`(塊)・`username … password 7`(行)。
  外して「XRd に合わせて変えた」として画面の折りたたみに出す。ztp-user の 2 回のコミットは password の行を外しても 1 回ぶんとして残るので、
  コミット ID は記録どおり(CHG1002= 1000000005・CHG2001= 1000000008・前置きの WORK-1= 1000000009)。
- 所要= 履歴つきの盤面(コミット 8 回を再現)15〜20 秒・設定だけの盤面 4〜6 秒・確かめの材料 約 1 秒。1 手の待ちは
  プロンプトの後の無音 0.12 秒(login_probe の Shell は 0.3 秒)・SSH は機器ごとに開いたまま使い回す。

### 5.3 試験(すべて XR2)

| 試験 | 中身 | 結果 |
|---|---|---|
| `xr_drill_live.py e2e` | 15 本それぞれ 開始 → 答えの例を `/ws/drill` から 1 行ずつ打つ → 材料 → iosxr.js で判定 | 盤面の食い違い 0・47 項目 OK・NG 0 |
| `xr_drill_live.py e2e --blank …` | 何も打たずに確かめる(判定が甘すぎないか) | 5 本とも NG が出る(通ってしまったお題 なし) |
| `xr_drill_live.py uitest xr-m0-1 xr-m1-3 xr-m14-2` | 見えないブラウザ(DevTools プロトコル)で 開く → 始める → プロンプト → xterm に打つ → 確かめる → シミュレータへ切替 | NG 0 |
| `cli_drill.py selftest`・uitest(j1-ps-1・xr-m0-1 日英) | シミュレータ側が壊れていないか | NG 0 |

### 5.4 残り

1. ~~ワークスペースへの反映~~ → 2026-11-24 12:27 UTC ユーザ了承で `scripts/pack.sh serve` を再起動(配信サーバ 8899 とワークスペース 8897)。
   LAN から `/drill/`・`/api/drill/live`・`/vendor/xterm.js`・学習ラボの転送を確かめ、`CCNP_DRILL_UITEST_BASE=http://10.1.10.3:8897
   xr_drill_live.py uitest xr-m0-2` が NG 0。
2. ~~読み物の `:::drill` から実機で開く~~ → 2026-11-24 ユーザ「すごくいい感じです」の後に実装。gen_reading の DRILL_JS が、ポータル(8899)から
   開かれた時にワークスペース(8897)の `/drill/bundle.json` へ届くかを確かめ(no-cors・1.5 秒)、届けば枠を `:8897/drill/` で開く。
   届かない時・ポータル以外(試験のサーバ・Drive の 1 枚)からは今までどおり `../_cli-drill/`。ポータルの再起動は要らない(読み物を作り直すだけ)。
   試験= `cli_drill.py embedtest`(シミュレータの経路・XR 5 ページ日英 NG 0)・`xr_drill_live.py readtest xr/10-m1-managing-configuration xr-m1-2`
   (本番のポータルの読み物から 開く → 8897 の /drill/ → 枠の中で始める・打つ・確かめる → 満たす・枠の高さ 765px= NG 0)。
3. 見張り(P5)の結果しだいで、固まった時に起こし直す仕組み。見張りが終わったら `drill_live_nodes` を `[XR1, XR2]` に。
4. 素振り用ラボを PoC から正式な問題定義へ(名前・初めの設定・口の数)。
5. 管理 IF の SSH が届かない時にコンソールから戻す道(今は安全装置で「壊さない」側だけ)。

### 5.5 見張りをやめ、起こし直しを「始める」の中へ(2026-11-24)

ユーザ「見張りは待っていられない。この方式の素振りを充実させたい」→ P5 を止めた(記録 3 回・すべて正常)。代わりに
`start_drill` が、機器に SSH で入れない時(2 回つなぎ直しても失敗= 固まった・設定を壊した)は CML で stop → wipe → start し、
day0(管理 IF・ユーザ・SSH)で起き上がるのを待ってから盤面を作る(`cml_recover`・`recover_and_connect`・上限 300 秒)。
XR1 の管理 IF をわざと shutdown して試し、起こし直し＋盤面で 94 秒・食い違い 0。素振りは XR1・XR2 の両方を使う(problem.yml の `drill_live_nodes`)。

### 5.6 盤面を学習ラボの初めの設定から描く

- お題の書式: `devices: {PE1: {problem: XRT-18, node: PE1}}`・`topology: {problem: XRT-18}`。`cli_drill.py` の `problem_board` が
  `problems/<ID>/initial/<機器>.cfg.j2` を、build_topology.yml と同じく「その機器の image_family の口の並び」で描く(XR は
  XRv9000 の並び= links[3] が Gi0/0/0/0。XRd の機器も同じ)。盤面= `hostname <機器>` ＋ 描いた設定・コミットの履歴なし。
- 図= `gen_cml_lab.py` に描いた設定を day0 として渡し、ラボを起こさずに CML のラボ定義を作る(`private/cli-drill/iosxr/boards/_problem/<ID>.lab.yaml`)。
- こうして作った単元は `liveOnly`(シミュレータの骨組みで読めるとは限らない)。画面はシミュレータで開いた時に「実機で打つお題」と出し、
  シミュレータの自己試験と埋め込みの試験はその旨を確かめるだけにする。**`?` の一覧の採取・骨組みの追加・試験ラボは要らない**。
- 盤面の照合では `no shutdown`(既定の値。running-config に出ない)を外す。

### 5.7 複数の機器の盤面・線・show で確かめる

- `start_drill` は単元の `devices` を全部、素振り用ラボの機器に並べる順に割り当て、並行して盤面にする(お題の機器= `setupCommits`、
  ほかの機器= `peerSetup: {機器: [コミット …]}`)。
- 線: 単元の図の結線のうち、両端が盤面の機器で、口の名前が素振り用ラボの線と一致するものだけを CML で通し、ほかは止める(`set_links`)。
  1 台の盤面のお題では全部止まる(前のお題の相手と隣接ができない)。★XRd は CML の線の停止を口の断として検知しない(口は up のまま)。
  XRT-18 の PE1–P1 は Gi0/0/0/0 同士= 素振り用ラボの XR1–XR2 の Gi0/0/0/0 の線と一致するので、IS-IS の隣接と TE トンネルが本物で上がる。
- お題の `show: [{cmd, match, wait, on}]`= 状態の材料を取る時に、正規表現が合うまで wait 秒(上限 60)まで 2 秒おきに取り直す。
  判定は画面の `checkDrill`(同じ正規表現)。シミュレータでは「実機でだけ確かめられる項目」になる。

### 5.8 M15 のお題(BL-288)

`games/cli-drill/drills/iosxr-m15.yml`= 9 本(g0: P1 で TE のリンク・片方の向きの TE メトリック/g2: トンネル・forwarding adjacency/
g4: 明示経路と控え・優先度と再最適化・印を避ける/g6: FRR を求める・バックアップの割り当て)。トンネルの行き先は P1(実機で上がる)。
値は学習ラボの課題と読み物の設定例からずらした。読み物の g0・g2・g4・g6 の IOS XR の設定例の節の終わりに `:::drill`(日英)。

反映= 2026-11-24 ユーザ了承で 2 回目の `pack.sh serve` の再起動。本番で `readtest xr/g2-m15-rsvp-tunnel xr-m15-3`(2 台の盤面・トンネル up・満たす)と
`uitest xr-m1-2`(1 台の盤面)が NG 0。

★実機で分かったこと(XRd 26.1.1): 印(`attribute-flags`)とそれを避けるトンネルを同じ commit で入れると、トンネルはいったん上がり、
再計算で `No path to destination` になるが、`Reroute pending (Affinity Fail Delayed Tear Timer Remaining 273 Seconds)`= 300 秒は
古い LSP を残す(Oper は up のまま)。お題 xr-m15-7 は「落ちる」ではなく「PCALC の誤り(No path to destination)を読む」で確かめる。

試験= `xr_drill_live.py e2e xr-m15-1 … xr-m15-9`(盤面の食い違い 0・全項目 OK)・`e2e --blank`(9 本とも落ちる)・
`cli_drill.py selftest`・`embedtest`(M15 の 4 ページ日英を含め NG 0)。

### 5.9 M6 追補のお題(BL-285)・盤面にする機器の選び方・読み込み直し

- 盤面にする機器= **お題の機器(打つ機器)＋ `peerSetup` の機器＋ `with:` の機器**(`drill_devices`)。お題の機器は素振り用ラボの
  1 台目に置く。単元の devices が 3 台以上でも(M6 追補は PE1・PE2・PE3・RR1)、お題ごとに要る機器だけを並べる。
- `games/cli-drill/drills/iosxr-m6x.yml`= 8 本(63: RR の最良と予備・PIC/65: GTSM・MD5・TCP-AO/67: maximum-prefix・ダンプニング・集約)。
  BGP の相手(RR1・CE1・X1・X2)は盤面に無い。確かめは設定と、相手がいなくても出る表示(`TTL security is configured`・
  `Maximum prefixes allowed 6`)。PE2 のお題 2 本は前置きで顧客の経路(Null0 への静的経路＋network)を載せ、`show bgp` の
  `Dampening enabled`・集約の `s>` と `Advertisements of this net are suppressed by an aggregate.` を実機で見る
  (経路が 1 本も無いと `show bgp` は何も出さない)。
- ★私が書いた `show bgp ipv4 unicast dampening parameters` は XR 26.1.1 に無かった(Invalid input)。お題の show は読み物か実機で確かめたものだけにする。
- ★show の match は JavaScript の正規表現(`(?i)` は使えない)。シミュレータの自己試験に「全お題の正規表現が組める」を足した。
- ワークスペースは `xr_drill_live.py` の書き換えを見つけると読み込み直す(`_reload_if_changed`・経路の受け手の頭で確かめる・文法の誤りがあれば
  読み込み直さない)。開いた SSH などの状態は引き継ぐ。**経路(URL)そのものを変えた時だけ再起動が要る**。

### 5.10 管理まわりの行は元の形へ戻す・M2〜M13 は分担して作る(2026-11-24)

- ユーザ了承でワークスペースを再起動(読み込み直しが載った)。本番で xr-m6x-3(4 台の単元から PE1 だけ)・xr-m1-1 の画面の試験 NG 0。
  画面の試験に「実機だけのお題はシミュレータへ切り替わらない」を足した(liveOnly では切替のボタンが押せない)。
- ★開始ボタンは管理まわり(KEEP_RE= ユーザ・line・ssh server・MgmtEth・vrf MGMT など)を**機器の今の設定から**引き継いでいたので、
  お題で足したユーザや `line default` の設定が次のお題へ残った(M2 の権限・AAA のお題で問題になる)。→ 初めて盤面を作る時に
  機器から採った形を `private/cli-drill/live/keep-<機器>.cfg`(秘密の値を含むので private・0600)に控え、以後はいつもそれに戻す
  (`keep_lines`)。実機で、足した `username DRILLTEST` と `line default exec-timeout 5 0` が次の開始で消えることを確かめた。
  素振り用ラボを作り直した時は keep-*.cfg を消せば採り直す(採る時はユーザが 1 人だけであることを確かめる)。
- M2〜M11・M13 は 5 つに分けて並行で作る(M2・M3・M5・M6/M4・M7/M8・M8 追補・M11/M9・M10/M13)。試験は素振り用ラボが
  1 組なので、build と e2e を flock で順番待ちにする。お題の結果は次の節に書く。

### 5.11 M2〜M11・M13 のお題(2026-11-24)

| ファイル | 盤面(学習ラボの初めの設定) | 本数 | 読み物 |
|---|---|---|---|
| iosxr-m2.yml | XRT-02 XR01 | 7 | 20(権限・MPP・AAA・ACL) |
| iosxr-m3.yml | XRT-02 XR01 | 5 | 30 |
| iosxr-m4.yml / m4b.yml | XRT-04 / XRT-05 XR01(機器の名前が重なるので 2 枚・「M4」「M4(続き)」) | 5+5 | 40 / 42 |
| iosxr-m5.yml / m6.yml | XRT-03 XR01 | 8+7 | 50 / 60 |
| iosxr-m7.yml | XRT-06 XR01 | 7 | 70(バンドル・BFD・overload・NSF/GR) |
| iosxr-m8.yml / m8x.yml | XRT-07 / XRT-08 XR01 | 9+5 | 80 / 82 |
| iosxr-m9.yml | XRT-09 XR01・XR02 | 8 | 90・92・94 |
| iosxr-m10.yml | XRT-10 XR01・XR02 | 11 | a0・a2・a4 |
| iosxr-m11.yml | XRT-11 XR01・XR02・XR03(b7・b9・bb は IOS XE の盤面なので対象外) | 8 | b0・b2・b4 |
| iosxr-m13.yml | XRT-15 XR01(e15 の証明書は SRV01 の openssl の話なので枠なし) | 10 | e0・e2・e4 |

合計 95 本。どれも答えの例で全項目を満たし(e2e NG 0)、何も打たないと全部落ちる(`--blank`)。読み物の日英の同じ位置に `:::drill`。
embedtest(枠のある 66 ページ・日英)NG 0・シミュレータの自己試験 NG 0。見送り= M2 の LPTS のポリサー(XRd に無い)・
M6 の bestpath-compare(相手がいないと 2 本目のパスが作れない)・M13 の NetFlow と RESTCONF(XRd で使えない)・
`process restart isis`(隣接が無いと NSF が aborted になり学習ラボと違う結果)。

実機(XRd 26.1.1)で分かったこと:
- 弾かれた行は盤面の telnet サーバだけ(もともと外す)。XRv9000 の学習ラボの行(バンドル・LACP・BFD・NSF・L2VPN・EVPN-VPWS・
  dot1ad・SR・PCE・SNMPv3・gRPC・telemetry)はすべて受け付けた。
- XRd は BFD のセッションを作らないが `show isis interface` に `IPv4 BFD: Enabled` は出る。相手のいない LACP はメンバーが
  `Link is Defaulted`。DIS は相手がいないと `no DIS elected`(優先度とメディア タイプで確かめる)。
- MPP は XRd でも効く。前置きで vrf MGMT の管理 IF に SSH を許しておけば、inband を足しても新しい SSH は通る。
- SNMP の group の行は XR が `read` と `notify` を並べ替えて書く。host を auth から priv へ 1 回の commit で上書きすると、
  running-config は priv なのに `show snmp host` は auth のまま(読み物 e4 §3.5 の落とし穴が XRd でも出る)。
- `allocate for <ACL>` の後もしばらく ImpNull(Local binding の 300 秒)。`show bgp ipv4 labeled-unicast labels` は盤面を
  作り直した直後は空のことがある→ 確かめに使わない。commit の直後の `show bgp … neighbors <新しい近隣>` は `Neighbor not found` のことがある(wait で取り直す)。
- ★ワークスペースの端末には `--More--` が出る。答えを続けて流すと、ページ送りが次の行の頭の 1 文字を食う(答えの例は `| include` で短くした)。
  1 行ずつ打つ人には実機どおりの動きなので直さない。
- 照合の言い換え: `bundle id 1` ↔ `bundle id 1 mode on`、`password clear X` ↔ `password encrypted …` を同じとみなし、
  入れ物だけの行(ほかの行の頭になっている行。`mpls ldp neighbor X password …` を XR は `neighbor` の下に入れ子で出す)を外して
  末端の行で比べる→ どの単元の盤面も開始の diff が 0。
- ★BGP が新しく起きた盤面では、`show bgp process` が `IGP notification: IGPs not notified` の間は最良パスを選ばない
  (経路と属性は見える・`>` が付かない)。IS-IS の盤面で約 300 秒(5 回測って 307〜313 秒)。IS-IS の口を passive にする・
  `bgp update-delay 1` を盤面に足す・一度空にして IS-IS と BGP を同時に起こす・clear bgp のどれでも縮まなかった
  (OSPF の盤面では約 130 秒= update-delay の 120 秒)。同じ単元のお題の間は BGP のプロセスが続くので、単元を替えた最初だけ。
  → 道具では縮めず、「始める」の返り値に `bgpWait`(盤面に router bgp があり `IGPs notified` が出ていない)を足し、画面に
  「最良パスを選ぶまで 5 分ほどかかることがある」を出す。最良パスに頼る確かめは xr-m6x-8(集約)だけで、課題文にも一言足した。
- 自己試験の「口のアドレスと網」は、実機だけの単元では両端にアドレスがあるのに網が出ない線だけを誤りにした(L2VPN の AC・
  バンドルのメンバー・課題で設定する PE–CE の口・Linux のサーバは初めはアドレスが無い)。
- 英語版 e2 の本文で、行をまたいだコードの書式の 2 行目の `<address>` が HTML の要素として読まれ、以降の段落を飲み込んでいた
  (日英の段落の数が 82/114)→ 改行の位置だけ動かした。

### 5.12 素振り用ラボの正式化(2026-11-24)

§5.4 の 4 番。試作の `_POC-XRDRILLLIVE` を、正式な定義 **`problems/DRILL-XR-01`** に置き換えた。

- 名前= `DRILL-XR-01`(問題ではないので CATALOG・パック・出題履歴に載せない。`exam: TOOL`)。パックの撤収(`pack.sh close`)は
  パックのラボしか片付けないので触れない。パックのラボ枠は CML で実際に起動しているノードを数える(`cml_started_nodes`)ので、
  常に起動しておく 2 台は自動で差し引かれる。
- 初めの設定= 共通の土台(管理 IF・ユーザ・SSH)だけ。お題を始めるたびに盤面の全文で置き換わるので、試作の Loopback と
  口のアドレスは要らない。初めの設定が使われるのは、CML で起こした直後と起こし直し(wipe)の後だけ。
- 口= Gi0/0/0/0〜7(お題の盤面は Gi0/0/0/6 まで使う)。線= Gi0/0/0/0 同士・Gi0/0/0/1 同士・Gi0/0/0/7 同士(試作と同じ)。
  学習ラボの XR どうしの結線は 0–0(XRT-16〜18 で 3 本)・0–1(4 本)・0–2(2 本)・1–1・0–3 の形。今のお題で 2 台の盤面は
  M15(0–0)だけ。番号のずれた結線(0–1 など)は口が 1 本ずつしか線を持てないので固定の線では受けられない→ BL-290。
- 管理まわりの控え(§5.10)をラボごとに分けた= `private/cli-drill/live/<ラボ>/keep-<機器>.cfg`。控えの MgmtEth のアドレスが
  機器の管理アドレスと違えば採り直す(ラボを作り直して管理アドレスが変わった時に、古い控えで commit replace して管理 IF を
  失わないため)。採り直す時は、素の状態(ユーザが 1 人)で、running-config の管理アドレスが機器のものと同じことを確かめる。
- 起こす道具= `xr_drill_live.py up`(CML に無ければ `lab.sh provision` で作り控えを採り直す・止まっていれば起動・全部の機器に
  SSH で入れるまで待つ)・`status`(CML の状態・SSH・控え)。常に起動しておくラボなので、CML やホストを止めた後はこれで起こす。
  機器が固まった時は、今までどおり「始める」の中で起こし直す(§5.5)。
- 照合の言い換えを広げた: `clear X` と `encrypted <暗号化した値>` を、password の行に限らず同じとみなす。M13 の盤面の
  `snmp-server user … auth sha clear … priv aes 128 clear …` が running-config では encrypted で出て、開始の diff が 1 行ずつ
  残っていた(§5.11 の通しの記録にも出ていたのを見落としていた)→ M13 の 10 本とも diff 0。
- 切り替えの順= 試作を動かしたまま `up DRILL-XR-01`(provision から SSH まで約 4 分)→ 新しいラボで全 127 本の e2e
  (盤面の食い違いは上の M13 だけ・649 項目 OK・NG 0)→ ユーザ了承でワークスペースを再起動(経路はラボの名前を起動の時に
  覚えるので再起動が要る)→ 本番で `uitest xr-m2-1 xr-m15-3`(2 台の盤面)・`readtest xr/90-m9-l3vpn xr-m9-1` が NG 0 →
  試作を `lab.sh teardown`(管理アドレス .19・.20 を返した)。試作の定義 `problems/_POC-XRDRILLLIVE` と PoC の道具は記録として残す。

### 5.13 判定が正しい別の書き方を落とさないように(2026-11-25・BL-291)

ユーザの指摘 2 つ:「show に do が付くとだめか」「route-policy の and の条件を模範と逆の順に書くと通らない」。
調べた結果= do は通していた。落ちていたのは**略した語**(xr-m5-4 で `sh bgp ipv4 uni 198.18.20.0/24`・`do sh bgp ipv4 unicast`)で、
XR のお題の cmd の型 92 個のうち 81 個が show などを略さずに書いていた。route-policy は指摘のとおりで、XR は if の条件を
**打った順のまま残す**(並べ替えない。空白は詰める・かっこは残す・入れ子の if は道をつなぐと `if A then if B then pass`。
XRd 26.1.1 の XR2 で確かめた)ため、文字で比べる want は逆の順・かっこ・入れ子を落としていた。

直し方(判定は iosxr.js の checkDrill 1 か所なので、シミュレータと実機の両方に効く):

- **略した語**(`abbrevRe`): cmd の型の小文字の語を「頭から何文字で止めても通す」形に読み替える。`conf\w*` のように書き手が略して
  いた語も、書いた綴りより短く止めてよい(`summ\w*` → `sum`)。大文字を含む語(名前)と数字(値)は略さない。インターフェースの型は
  大小を区別しない(実機は `gi0/0/0/0`・`GI0/0/0/0` も通す)。機器は完全に一致する語を先に取るので、別の語に化ける略し方
  (`to` は `to-exclude` の略にならない・`ospf` は `ospfv3` の略にならない)は通さない= ハイフンの前後と末尾の版の数字の前では
  止めさせない。曖昧な略し方(`s bgp`)は区別せず、機器が弾いた行を数えないことで落とす(次)。`exact: true`= 読み替えない
  (M13 の `run ls`・`run openssl` など Linux の語)。
- **機器が弾いた行は数えない**: 実機は LineTracker が、打った行の直後 2 行以内に `% Invalid input detected`・
  `% Ambiguous command`・`% Incomplete command` が出たら、その行に `err` を付ける(文言は XR2 で採った。`% BGP instance … not
  active` や `% Network not in table` は弾かれた印ではない)。シミュレータも同じ文言(DEV)を出した行に付ける。cmd の確かめは
  `err` の行を見ない。
- **route-policy の形そろえ**(`canonRpl`): want・forbid の型と commit 済みの設定の両方を、and でつないだ条件の並べ替え・包むだけの
  かっこ外し・入れ子の if を `if A and B then` にまとめる、の形にしてから比べる。or を含む条件は並べ替えず、まとめる時はかっこで包む。
  インラインのセットのかっこ(`(10.0.0.0/8 le 24)`)は条件を包むかっこではないので残る。
- **複数行の別解**: want の 1 項目の別解に `{all: [...]}`(全部そろう組)を足した。名前付きのセットで書いた答え
  (`if destination in $PSET then pass` と `prefix-set $PSET 10.255.0.1/32` の組)を、インラインのセットの答えと並べて受けられる。
- **お題ごとの別解**: 名前付きの prefix-set・community-set(xr-m5-1・m5-6・m6x-8・m8x-2・m8x-5・m9-7)・`else pass`
  (m5-8・m9-6)・`ge 32`(m8x-5。/32 より長いものは無い)・`ge 23 le 24`(m5-1)・`prepend as-path 65000 2`(m6-4)。
  動きを show で両側から確かめている xr-m9-6 は、選び方と足す RT を `**` に緩めた(どちらの経路に付いたかは show が見る)。
  xr-m5-4 の cmd は宛先を付けない表全体(`show bgp ipv4 unicast`)も通す。M8 追補の `label\w*-unicast` は `labeled-unicast` に
  直した(`lab` で止めた略を通すため)。
- **試験**: お題に `altAnswers`(別の正しい書き方・略した語の答え。画面には出さない)を持たせ、`e2e --alt` が 1 本ずつ実機で打って
  満たすかを確かめる(結果の名前は `<ID>#<番号>`)。13 本(xr-m5-3 は逆の順・かっこ・入れ子の 3 本)が実機で満たした
  (68 項目 OK)。記録で見たこと= `do s bgp` に印が付き `do sh bgp ipv4 uni` は数えられた・XR は逆の順・かっこ・入れ子を打った
  とおりに残した・xr-m9-6 の別解(then の中は set だけ・else で pass)でも 10.98.1.0/24 に RT 65000:900 が付いた
  (set を通ったルートは pass を書かなくても受け入れられる)。シミュレータの自己試験に、略した語の通す・通さない 15 件・印・
  route-policy の形そろえ 11 件を足した。直した後の通し= 全 127 本の e2e NG 0(649 項目)・`e2e --blank` は何も打たずに
  通るお題なし・embedtest 全ページ NG 0・シミュレータの自己試験 NG 0。
- 残り: 文字で比べる want のうち、ここで足していない同じ意味の書き方(`if not … then drop else pass` のような裏返し・
  `matches-every` と `matches-any` の 1 要素など)は、指摘があれば別解を足す。動きを show で見られるお題は、文字を緩めて
  動きで確かめる方へ寄せる。

### 5.14 M15 の追補 5 本・開始の待ち(ready)(2026-11-25)

M15 の 9 本は設定の形が中心で、show で動きまで見るのは 4 本だった(素振り用ラボは XRd 2 台・リンク 1 本なので、FRR の作動と CSPF の
道の選び分けは見えない)。2 台・1 本でも動きが見える 5 本を足した(ユーザ「試してみてください」)。

| ID | 節 | 見る動き |
|---|---|---|
| xr-m15-12 | g0 | TE 40/IS-IS 10 のリンクで `path-selection metric igp` のトンネル= `path weight 10)`・`Metric Type: IGP (interface)` |
| xr-m15-10 | g2 | autoroute で 10.255.0.3/32 が `via 10.255.0.3, tunnel-te7` に(P1 の先の IS-IS の経路も) |
| xr-m15-11 | g2 | 静的経路= PE1 は `directly connected, via tunnel-te7`・P1 の Loopback0 は Gi0/0/0/0 のまま・P1 は `% Network not in table` |
| xr-m15-13 | g4 | 100 Mbps のリンクで 60M(7/7)の te11 が up の所へ 60M(6/6)の te12= te12 up・te11 `Oper: down`(`PathErr(1,2)… bandwidth unavailable at 10.255.0.1`・`No path to destination … (node unreachable)`) |
| xr-m15-14 | g4 | up の te7(15M)の要求を 120M に= `Change in required resources detected: reroute pending`・`Last PCALC Error [Reopt]`・Oper up のまま・予約は `15M ( 15%)` のまま(make-before-break で古い LSP が残る) |

- ★**開始の待ち `ready: [{cmd, match, wait, on}]`**(`start_drill` の最後・上限 90 秒)を足した。盤面を作り終えた時点では前置きの
  トンネルはまだ上がっておらず、up まで約 30 秒(XRd 26.1.1)。上がる前に帯域を変えると古い LSP が無いので落ちたままになり
  (xr-m15-14 が e2e で落ちた)、静的経路はトンネルが up になるまで経路表に入らない(xr-m15-11)。前置きの状態の上で打つ前提の
  お題(10・11・13・14)に書いた。開始は 25〜45 秒になる。
- ★**YAML のキー `on:` は真偽値の true に読まれる**(YAML 1.1)。`show` の `on`(どの機器で取るか)がお題の機器で取られていた
  (xr-m15-11 の P1 の確かめが PE1 の出力を見た)。お題では `'on':` と書き、`cli_drill.py` の `load_drills` が true のキーを on に戻す。
- e2e の答えで長い show(`show mpls traffic-eng tunnels 7`= 50 行超)の後に行を打つと `--More--` が先頭の文字を食う(§5.11 と同じ)。
  長い show を答えの最後に置いた。
- 試験= `e2e` 5 本 NG 0・`e2e --blank` 5 本とも落ちる・`embedtest` NG 0・本番のワークスペース(8897)で `uitest xr-m15-14 xr-m15-11`
  NG 0(書き換えた `start_drill` を再起動なしで読み込み直した)。M15 は 14 本・XR の実機のお題は 132 本。

### 5.15 M16(オリジン検証)のお題 8 本・盤面だけの定義(2026-11-30・BL-295)

- 学習ラボ XRT-19 の初めの設定は使えない= XR の機器が PE1 だけで、状態を付ける eBGP の経路が無い(X1・X2 は IOL)。
  → **盤面だけの定義** `problems/DRILL-XR-ROV`(`exam: TOOL`・起こさない)を足した。`problem_board`・図・線の照合は学習ラボと同じ道具がそのまま使える。
  PE1(AS 65000)と X2(AS 65020)を Gi0/0/0/0 同士でつなぎ、X2 は AS 65010 がオリジンの経路を `prepend as-path 65010 1` で中継した形にする
  (AS パス 65020 65010)= 2 台で Valid・Invalid(オリジン違い・長すぎる)・NotFound がそろう。
- ★**キャッシュは要らない**: `rpki server` が 1 つも無くても、静的な認可 `rpki route` だけで VRP の表に入り(Server は 0.0.0.0)、経路に状態が付く(実測)。
- 実機(XRd 26.1.1)で測ったこと:
  - 同じプレフィックスの `rpki route … max 24` と `… max 26` は**上書きでなく並ぶ**(running-config に 2 行)。緩い認可は `no` で消す必要がある(xr-m16-8)。
  - 受信のポリシーを替えた後、Valid の local-preference は 5 秒で変わったが、Invalid の経路が表から消えるまで 35〜44 秒かかった(3 回)。確かめの wait は 60 秒。
    (M16-5 の学習ラボでは方針が 0〜2 秒で効いた= 盤面が違う。理由は調べていない。)
  - 「始める」の全体(最良経路・状態が出るまでの待ちを含む)は、単元を替えた最初が 23 秒、以後 7〜11 秒だった(IS-IS の盤面で見る 300 秒の待ちは無い)。
  - `show bgp origin-as validity {invalid|valid|not-found}` で絞れる。IPv6 は `show bgp ipv6 unicast origin-as validity`(`show bgp origin-as validity ipv6 unicast` は拒否)。
  - 届かないキャッシュの `show bgp rpki server summary` は State `NONE`。`preference` は 7.4.1 から非推奨。
- 開始の待ち `ready`= 203.0.113.0/24 の最良経路(検証を前置きで有効にしたお題は `Origin-AS validity: valid`)が出てから渡す。
- 値は学習ラボの課題(10.0.50.10・refresh 60・purge 300・NotFound の LP 80・`2001:db8:f00::/48 max 64`)と読み物の設定例からずらした。
- 試験= `e2e` 8 本 NG 0・`--blank` 何も打たずに通るお題なし・`--alt` 2 本 NG 0・シミュレータの自己試験 NG 0・embedtest(34 ページ×日英)NG 0・
  本番(8897)の uitest(xr-m16-5・m16-8)と readtest(h6・xr-m16-3)NG 0。XR の実機のお題は 140 本。
- 見送り= M16 の CGN・NAT64・MAP-T(IOS XE の設定。XRd に機能が無い)・IOS XE の `announce rpki state`。

## 6. 実装の段(PoC の後・当初の見立て)

1. 素振り用ラボ(常時起動)の問題定義と、お題ごとの盤面の設定(いまの盤面 JSON・ラボの初めの設定から機械的に作る)。
2. 開始ボタン: 残ったセッションを片付ける → お題の設定へ巻き戻す → setupCommits を流す → 端末を開く。
3. 確かめ: 実機の running-config とコミットの履歴を、お題の書式で照合。cmd(打ったコマンド)は端末の中継で打った行を記録する。
4. 入口: 読み物の `:::drill` と素振り台の画面。ラボの有無でシミュレータへ切り替える。
5. 見張り: 固まった時に起こし直す(P5 の結果しだい)。
