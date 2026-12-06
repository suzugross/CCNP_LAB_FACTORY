# 学習モードの課題ごとのやり直し(BL-297)

状態: **計画(ユーザの了承待ち)**・2026-12-05 起草。

## 1. 求めるもの

2026-12-05 ユーザ要望「教材のラボで、例えば M16-2 だけ最初からやりたい」。ワークスペースの Tasks タブに、課題ごとの
「この課題をやり直す」を置く。いまある Start over(BL-254)はラボ全体を構築直後へ戻し、記録も全部退避するだけ。

## 2. 現状の作り(2026-12-05 に読んだ結果)

### 2.1 対象のラボと戻し方

学習モード(`learn.yml` を持つ問題)は 23 本・課題 119 本(XRT-01〜19・JNT-01〜03・試験台 POC-CLABLEARN-01)。
全体のやり直しは機器の種類ごとに次のとおり(`topologies/xr_reset.py`・`topologies/clab_ops.py`)。

| 機器 | 全体のやり直しの戻し方 | 構築直後の控え | 使うラボ |
|---|---|---|---|
| IOS XR(XRd・XRv9000) | `rollback configuration to-exclude <構築直後の ID>`(XRd で履歴が空なら最古の回の手前へ) | コミット ID を `topologies/_generated/<ID>/xr_baseline.yml` | XRT-01〜11・13〜19 |
| IOS XE(Catalyst 8000V) | `configure replace bootflash:lab-baseline.cfg force` | 機器の bootflash: | XRT-12・13・15・17・18・19(`xe_reset_nodes`) |
| IOL | `configure replace unix:lab-baseline.cfg force` | 機器の unix: | XRT-16 |
| Junos(vJunos) | `load override ccnp-baseline.conf` → commit → `show configuration \| compare` が空 | 機器のホーム | JNT-01〜03 |
| Linux | `linux_reset_exec`(XRT-15 は `/usr/local/sbin/lab-reset`) | `/var/lib/lab-pristine` | XRT-15 の SRV01 |

戻した後に流す行(状態を設定に合わせるもの): `xe_reset_pre`(XRT-19 の NAT・NAT64 の変換の表)・`xr_reset_exec`
(XRT-06・08・15 の BGP のセッションのやり直しなど)・`junos_reset_exec`(JNT-03 のログのファイル)。

### 2.2 記録と表示(`topologies/lab_console.py`)

- `records/learn/<ID>.jsonl` に `hint{step, level}`・`check{step, ok, lines}` を追記する。`_learn_view` が集計する。
- **通過は一度付くと消えない**。模範解は「通過後」か「ヒントを全部開いた後」に出る。
- Start over(`POST /api/learn/reset`)は全機器を戻し、記録のファイルを日時つきの `.bak` へ退避する。戻せなかった時は
  記録に触らない。
- Check は `grade.yml` の中間チェック(`grading.<課題>.yml`)を 1 回走らせ、いまの状態を読むだけ。試験の操作は何も残さない約束。

### 2.3 課題と機器の対応

- 模範解の `On <機器>:` の見出しから機械的に取れる(`poc/xr/verbatim.py` と同じ読み方。`On PE1, PE2, P1 and PE3:` も)。
  見出しの無い模範解(XRT-01〜11 の大半)は、そのラボの主の XR(XR01)だけ。
- 複数の機器を設定する課題: XRT-11〜13・15〜18 に多い。
- **同じ機器を複数の課題が使うのがふつう**。XR01 が 1 台だけのラボは全課題が同じ機器。機器が課題ごとに分かれているのは
  XRT-19(M16-1= CGN1・M16-2〜3= XLAT1)など一部だけ。
  ★2026-12-06 BL-301 で XRT-19 の M16-4〜6 は XRT-21(M17-1〜3)へ移した。M17-2 は PE1 のほかに CGN1・XLAT1 も設定する
  (この調べでは模範解の見出し `On CGN1 and XLAT1:` を読み落として PE1 だけと書いていた)。単元ごとにラボを分けたので、
  単元の単位のやり直しは Start over で済むようになった(課題ごとのやり直しの要否は、この分割の後で見直す)。

### 2.4 課題どうしのつながり

- 多くのラボは**積み上げ**(前の課題の設定の上に次を作る)。課題文が前の課題を名指しする例: XRT-03(M5-1〜M6-4 の連鎖)、
  XRT-09 の M9-2、XRT-12 の M11-8(M11-7 の E-LAN)、XRT-14(M12-1 の動作を保つ)。名指しが無くても、XRT-01 の
  M0-1(アドレス)→ M0-2(LINK1 の OSPF)のように暗黙に積む。
- したがって「課題 N に入る前の状態」は一般に「課題 1〜N−1 を解いた後」であり、構築直後ではない。

### 2.5 設定の外にある状態

- **XRT-01 の M1-1〜M1-4** は、確認がコミットの履歴と設定セッションを読む(M1-1=「履歴に Rollback がある」・ラベル
  M1-T1 のコミットの中身、M1-2= ラベル M1-T2A・M1-T2B が履歴にある、M1-4= `show configuration sessions detail`)。
  設定を戻しても履歴は戻らない。XR のラベルは使い回せないため、確認はリトライ用に `-2`・`-3` を許している。
  ★戻す操作(rollback)自体が履歴に残るので、やり直した直後に M1-1 の項目の一部が何もせずに満たされる見込み(§5 P2)。
  全体の Start over にも同じことが潜んでいる。
- XRT-10・11 の `initial/*.commits.yml` は故障の仕込みで、履歴を読む確認は無い → 設定の控えで足りる。
- 変換の表・BGP の交換済みの能力・カウンタ・ログは、§2.1 の後処理の行で設定に合わせている。課題ごとのやり直しでも
  同じ行を流せる見込み(E2E で確かめる)。
- **XRT-15 の SRV01**: ホームの雛形・証明書・起動したプログラム・受け手のログがある。控えは構築直後の 1 つだけ。

## 3. 決めること(推奨つき)

### 3.1 「やり直す」の意味

**案 A(推奨): 自分の作業の控えへ戻す。**
各課題を初めて通過した時に、全機器の状態を控える(チェックポイント)。課題 N をやり直すと、課題 N の機器だけを
「直前の課題を通過した時の控え」へ戻す。直前の課題に控えが無ければさらに前の課題へ遡り、最後は構築直後へ戻す。

- 良い点:
  - 自分で解いた前の課題の設定は残る。
  - 機器の違う課題には触れない(M16-2 なら CGN1 と PE1 はそのまま)。
  - 戻す道具は全体のやり直しの延長で済む。
- 弱い点:
  - 通過していない課題を飛ばして始める用途には使えない。
  - この機能より前に通過した課題には控えが無い。その場合は構築直後まで戻り、同じ機器の前の課題の設定も消える
    (確認ダイアログで示す)。
  - 直前の課題を通過する前に次の課題の設定を入れていると、その分も控えに入る。

**案 B: 模範解で組み立てる。**
構築直後へ戻し、課題 1〜N−1 の模範解を流す。

- 良い点:
  - 通過していなくても、どの課題からでも始められる。
  - 結果が毎回同じなので試験しやすい。
- 弱い点:
  - 自分の設定が模範解に置き換わる。
  - 通っていない前の課題の答えが running-config に見えてしまう。
  - 模範解が設定でない課題(XRT-01 の M1、XRT-15 のサーバの作業)は流せない。
  - かかる時間が課題の数に比例する。

→ **推奨は案 A を実装すること**。案 B は「この課題から始める」として、要望が出たら別に起票する。

### 3.2 戻す機器の範囲

推奨: **その課題で設定する機器だけを戻す**。

- 課題の機器は `learn.yml` の課題に `nodes: [...]` を書けばそれを使う。書かなければ、模範解の見出しから決める
  (見出しが無ければ主の XR)。
- 巻き添え: ほかの課題のうち、戻す機器を使っていて、戻り先の控えより後の課題(例: M16-3 を済ませてから M16-2 を
  やり直すと M16-3 の設定も消える)。確認ダイアログに課題名を出し、それらの記録も一緒に未確認へ戻す。

### 3.3 記録

推奨: **行を消さずに追記する**。形は `{"ev": "redo", "steps": [...], "to": "<戻り先>"}`。

- 表示は、各課題の最後の redo より後の出来事だけを数える(通過・開いたヒント・模範解の表示とも白紙に戻る)。
- ヒントを開いた事実などの履歴はファイルに残る。全体の Start over は従来どおり退避する。

### 3.4 第 1 段で対象外にする課題

- **XRT-01 の M1-1〜M1-4**: コミットの履歴とセッションが題材なので、設定を戻しても白紙にならない(§2.5)。
  ボタンを出さず、Start over だけにする(`learn.yml` に `redo: false`)。
- **XRT-15 で SRV01 を使う M13-1〜M13-4**: SRV01 に途中の控えが無い。第 2 段で `lab-reset` に名前つきの控えを
  足すまで、ボタンを出さない。

## 4. 方式(案 A)

### 4.1 控える(各課題を初めて通過した時)

確認が通り、その課題に(最後の redo より後の)通過の記録がまだ無い時に、全機器を並行して控える。
`learn_lock` の中で行う(Check・Start over と重ならないように)。

| 機器 | 控え | 戻す | 戻ったかの検め |
|---|---|---|---|
| IOS XR | その時点の最新のコミット ID と、`show running-config` の写し(手元) | `rollback configuration to-exclude <ID>` | running-config を写しと突き合わせる。違えば写しを `load` → `commit replace`(`xr_drill_live.py` の upload の作法・管理 IF の行の検め) |
| IOS XE・IOL | `copy running-config bootflash:lab-cp-<課題>.cfg`(IOL は `unix:`) | `xe_reset_pre` → `configure replace … force` | 差分の取り方は P3 で決める |
| Junos | `show configuration \| save ccnp-cp-<課題>.conf` | `load override` → commit | `show configuration \| compare` が空 |

- 索引は `topologies/_generated/<ID>/checkpoints.yml`(`{課題: {t, nodes: {機器: ID かファイル}}}`)に置く。
  構築直後の控え(`xr_baseline.yml` など)は「課題 0」としてそのまま使う。
- Start over と teardown で索引を消す。機器の上の控えのファイルは次の控えで上書きされ、作り直しで消える。

### 4.2 戻す(この課題をやり直す)

1. 戻す機器を決める: 課題 N の `nodes`。
2. 戻り先を決める: 直前の課題から遡って、最初に控えのある課題 j(無ければ構築直後)。
3. 巻き添えを決める: 課題 k(k ≠ N)のうち、`nodes(k)` が戻す機器と重なり、j < k < N か k > N で、記録がある課題。
4. 確認ダイアログを出す: 戻す機器、戻り先(「M16-1 を通過した時」「ラボを作った直後」)、巻き添えの課題。
5. 機器ごとに戻す → 戻した機器の分だけ既存の後処理(`xr_reset_exec` など)を流す → 検める。
6. 全部戻ったら redo を記録する(N と巻き添え)。戻せなかったら記録に触らない(全体のやり直しと同じ)。

### 4.3 画面と CLI

- 課題の行(Check・Hint・How to verify の並び)に **Redo this task / この課題をやり直す** を置く。記録の無い課題と
  対象外の課題には出さない。
- `scripts/lab.sh redo <ID> <課題>` も足す(ワークスペースと同じ処理)。
- 問題文(task.md)は変えない。説明は確認ダイアログと Tasks タブの冒頭の注記に置く。

## 5. PoC(実装の前に確かめる)

稼働中の学習ラボには触れない。試験ラボで、CML が空いている時に行う。

| # | 確かめること |
|---|---|
| P1 | XR: 途中のコミット ID へ `rollback configuration to-exclude` した結果が、写しと一致するか(同じ形の置き換えが戻らない件の影響)。XRd・XRv9000 が保持する履歴の件数の上限 |
| P2 | XR: rollback が `show configuration commit list` に Rollback として残るか(XRT-01 の M1-1 の確認と、全体の Start over への影響) |
| P3 | IOS XE: 途中の控えへの `configure replace`(XRT-19 の NAT・NAT64・MAP-T、XRT-12・13 の L2VPN・EVPN、XRT-16 の IOL のマルチキャスト)。差分の検め方 |
| P4 | Junos: 名前つきの控えでの `load override`(全体のやり直しと同じ形・確認だけ) |
| P5 | 控えにかかる時間(XRT-17 の 8 台を並行)。Check の応答を待たせない形(応答の後に控える)にできるか |

## 6. 段取り

1. 本書 §3 の了承 → BACKLOG を「PoC中」に。
2. PoC P1〜P5。
3. 実装:
   - `xr_reset.py` に snapshot・restore(`--name`・`--to`・`--nodes`)
   - `clab_ops.py` に同じもの
   - `lab_console.py`(控え・`POST /api/learn/redo`・表示・ボタン)
   - `lab.sh redo`
   - `learn.yml` の `nodes:`・`redo:`
4. E2E(代表 5 本):
   - 対象: XRT-19(XE と XR・機器が分かれる)、XRT-12(XE だけ・複数機器の課題)、XRT-17(XR 5 台＋XE・巻き添え)、
     XRT-06(後処理の `xr_reset_exec`)、JNT-02(Junos)
   - 基本の手順: 課題 1 の模範解 → 確認(通過・控え)→ 課題 2 の模範解 → 確認 → 課題 2 をやり直す → 課題 2 の確認が
     落ち、課題 1 の確認は通る → 模範解を流し直すと通る。
   - 巻き添えの手順: 同じ機器の課題 3 まで進めてから課題 2 をやり直す → 課題 3 も落ちる。
5. 第 2 段: XRT-15 の SRV01(`lab-reset` に名前つきの控え)。
6. 任意で別起票: 案 B の「この課題から始める」。

## 7. 触るファイル(見込み)

- `topologies/xr_reset.py`
- `topologies/clab_ops.py`
- `topologies/lab_console.py`
- `scripts/lab.sh`
- `playbooks/xr_reset.yml`(引数の受け渡し)
- 対象外の課題の `learn.yml`(XRT-01・XRT-15)
- `problems/XRT-15/initial/SRV01.sh.j2`(第 2 段)
