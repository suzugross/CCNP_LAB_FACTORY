# XRT-19 v3: CE6 を本物の MAP-T のカスタマー エッジ(Linux)に替える(BL-299)

2026-12-05 ユーザ「全部お願いします」(h4 の図を実測へ・XRT-19 の CE6 を Linux の CE に・PoC 盤面の撤収)。
PoC の結果= [XR-TRACK.design.md §34.10](XR-TRACK.design.md)(Ubuntu 24.04＋Jool 4.2.0-rc3 の CE と 8000V の BR で往復が通る)。

## 1. 進め方(稼働中の XRT-19 を壊さない)

- ユーザは XRT-19 を学習中(M16-1・M16-2 を通過、次が M16-3)。CE6 を替えると M16-3 の確認(採点)が変わる → **差し替えはユーザが XRT-19 を解き終えた後**。
- それまでは複製 `problems/_E2E-XRT19L`(問題 ID だけ違う XRT-19 の写し)で作り、E2E を通す。稼働中の XRT-19 の `problems/XRT-19/` とページの CE6 の記述は触らない。
- 差し替えの手順(§5)を 1 か所にまとめ、ユーザが解き終えたらそれを流す。

## 2. CE6 の作り(Linux)

- イメージ ubuntu(名前は CE6 のまま。`gen_cml_lab.role_for` と `group_vars/all/main.yml` の `node_role` に「ubuntu なら server」を足した)。
- cloud-init(`initial/CE6.sh.j2`): 盤面の NIC(ens3 = 2001:db8:b::30/64)・パッケージ・Jool 4.2.0-rc3 のビルド・`mapce`(下)・起動のたびに組む systemd の oneshot。
- 名前空間: home(家の PC 192.168.6.10)─ napt(NAPT44: SNAT 198.51.100.101 の PSID 3 の 1 区画 1408-1535)─ xlat(Jool の CE・ens3)。
  Jool は管理 IF の無い xlat に置く(`--netfilter` は入ってくる IPv4 を全部見る)。
- 課題の CE の値: エンドユーザ プレフィックス 2001:db8:200:2b::/64・BMR 2001:db8:200::/57 ↔ 198.51.100.96/28・EA 7・a 6・DMR 2001:db8:4646::/64
  → MAP アドレス 2001:db8:200:2b:0:c633:6465:3。ポート(a=6・q=3・m=7): A=1 で 1408〜1535、A=5 で 5504〜5631(5510 を含む)。
- 区画の他の CE 宛て(/57・読み物の /56)は xlat で blackhole(ループ防止= h4 §5)。napt は 198.51.100.96/28 を blackhole(頼んでいない着信を捨てる)。
- 数える: xlat の ip6tables raw PREROUTING に数えるだけの規則(課題の MAP アドレスの TCP・UDP、/57 の残り、読み物の MAP アドレス、/56 の残り)。
- `mapce`(/usr/local/bin。sudo で使う): `show`(エンドユーザ プレフィックス・MAP アドレス・NAPT の範囲・DMR。BMR は出さない= 課題の答えになるため)・
  `count`/`clear`(上の数)・`pc <コマンド>`(家の PC で)・`wan <コマンド>`(IPv6 の側で)・`napt`(NAPT の表)。

## 3. 課題 M16-3 と確認

- 要件に足す: 「CE6 の後ろの家の PC(192.168.6.10)から、X1 のサーバ(203.0.113.1)の TCP ポート 22 に接続できる必要があります」。
- 確認(配点= 課題ごと 42・33・25): ① 家の PC → 203.0.113.1:22 で SSH のバナーが返る② X1 → 198.51.100.101:5510 が課題の MAP アドレスに届き /57 の残りに数えない③ ポート 6000 は /57 の残りに数え MAP アドレスに数えない(数は TCP の SYN だけ)。
- M16-2 の負の確認(CE6 の NAT64 への ping が届かない)は `mapce wan ping -c 5 -W 1 2001:db8:64::cb00:7101` の `100% packet loss`。

## 3.1 E2E で分かったこと(2026-12-05・複製 `_E2E-XRT19L`・記録 `poc/xr/expXRT19v3-*`)

- CE6 は cloud-init だけで組み上がる(Jool のビルド込み。`systemctl is-active ccnp-mapce` = active・`mapce show/count/pc/wan` が動く)。
- 模範解を逐語で流すと M16-1・M16-2・M16-4〜M16-6 は課題ごと 100(M16-2 の負の確認= CE6 の ping が `100% packet loss` で通る)。
- ★宛先を X1 のリンクのアドレス 10.0.101.2 にすると往復が通らない: XLAT1 に 10.0.101.0/24 の経路が無く(IS-IS に載っていない)、BR が変換した IPv4 は
  到達不能になり、ICMP の到達不能が PSID 0 の別の CE の宛先(`…:28:0:c633:6465:0`)へ返る(「/57 の残り」に数えた)。→ 宛先は X1 のサーバ 203.0.113.1
  (BGP で XLAT1 に届く・課題の表の「サーバのアドレス」)。h4 の 2.1 の 10.0.101.2 は X1 を BR に直結した PoC の盤面の値(出典に書いてある)。
- ★XRd(PE1 26.1.1)が IPv4 の転送でデータの無い 40 バイトの TCP(ACK・FIN)のチェックサムを壊す: X1–PE1 のリンクでは正しく、PE1–XLAT1 では
  6 ずれる(SYN-ACK・バナーのように 46 バイト以上なら正しい= Ethernet の詰め物 6 バイトを長さに数えているように見える。推測で、確かめていない)。
  → CE の NAPT(conntrack)が X1 の FIN を受け付けず、PC が閉じ切れず X1 に `LASTACK` が残る。SYN・データは通るので往復の確認(バナー)は通る。
  ★残った LASTACK の FIN の再送が「この CE の MAP アドレスへの TCP」に数えられ、6000 の確認の負の条件で落ちた回があった → 数えるのは TCP の SYN だけにした。
  記録= `expXRT19v3-ck-x1pe1.pcap`・`-ck-pe1xlat1.pcap`。XRv9000 では未確認(M9 の PoC の「XRd の PE の転送で L4 チェックサムが壊れる」と同じ類いか)。
- 誤答(共有比 16。読み物の例と同じ)= 往復も 5510 も落ちて 25 点(`expXRT19v3-wrong-m16t3.log`)。
- nc に `-N` を付けると入力の終わりで書き込みを閉じ、バナーが表示されなかった → 付けない(`< /dev/null` だけ)。

## 4. ページの直し(差し替えの時)

- h00(盤面の説明「CE6 は数えるだけ」)・h1(課題の一覧と機器の表)・h4(§2 の表の CE6 の行・§3.2・§3.3 を `mapce` の数と家の PC に・§4.2・出典)・h5(course.sh が作る)・learn.yml(M16-3 のヒント・確かめ方・解説)。
- 出力の例は E2E の盤面の記録から(読み物の値は E2E の盤面で読み物の domain を入れて取る)。

## 5. 差し替えの手順(ユーザが XRT-19 を解き終えた後)

★2026-12-06 BL-301 で単元を割り、XRT-19 は課題 M16-1〜3 だけになった(M16-4〜6 は XRT-21 へ)。複製 `_E2E-XRT19L` の task.md・task.en.md・learn.yml・
problem.yml・grading も同じ形に直してある(gen_grading_xrt19.py は XRT-19 系なら M16-1〜3 だけを組む)。下の手順はそのまま使える。
`grading.mfinal.yml`(E2E 用)には M16-4〜6 の確認が残っているが、写さないので触っていない。

E2E は通過済み(2026-12-05): 模範解で課題ごと 100・最終 104/104(M16-3 は 2 回続けて 100)・誤答(共有比 16)で M16-3 は 25・やり直し(reset)で M16-3 は 0 に戻り CE6 は無傷。
記録= `poc/xr/expXRT19v3-*`(blank・verbatim-m16t*・cp-m16t*・cp-mfinal・wrong-m16t3・solved・page・afterreset・ck-*.pcap)。複製の盤面は撤収済み。

1. 稼働中の XRT-19 を撤収する(ユーザの控えが要るなら先に取る)。
2. 複製から XRT-19 へ写す(問題 ID だけ違う): `problem.yml`(`id:` を XRT-19 に戻す)・`task.md`・`task.en.md`・`learn.yml`・`initial/CE6.cfg.j2`・`initial/CE6.sh.j2`。
   `grading*.yml` は写さず `python3 poc/xr/gen_grading_xrt19.py` で組み直す(problem.yml の CE6 が ubuntu なら Linux の確認になる)。`grading.mfinal.yml` は E2E 用なので写さない。
   写した後に `diff -r problems/_E2E-XRT19L problems/XRT-19` で、違いが id と grading の problem 名だけになったことを確かめる。
3. ページ: `python3 poc/xr/xrt19v3_pages.py`(h00・h4 の日英。写しで試し済み・段落の数は英日で一致)。実践ページ(h1・h3・h5)は course.sh が課題文から作る。
4. `scripts/course.sh xr build` → `scripts/course.sh xr sync`。
5. XRT-19 を作り直して(provision)、白紙で `checkpoint m16t3` が 0 になること・CE6 の `systemctl is-active ccnp-mapce` を確かめる。
6. `problems/_E2E-XRT19L` を消す。BACKLOG の BL-299 を完了アーカイブへ、CATALOG の XRT-19 の行に「CE6 は Linux の CE(v3)」を足す。
