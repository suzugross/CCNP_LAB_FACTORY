# M16 — IPv6 への移行と BGP のオリジン検証

この単元では、2 種類の不足を扱います。1 つは IPv4 アドレスの不足です。IPv4 で生きている網は、アドレスを分け合うか、
段階を踏んで IPv6 へ移ることになります。もう 1 つは、BGP に「誰がこの経路を広告してよいか」を書いた欄がないことです。
アドレスの持ち主と、そのトラフィックを引き寄せる網が、別々の網になりえます。

ラボは XRT-19 です。プロバイダー(AS 65000)には、アクセス セグメントが 2 つあります。上の A は IPv4 の加入者、下の B は
IPv6 だけの加入者です。PE1 は、上流の X1 と X2、サーバの SRV につながる境界です。

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1"}
  CPE1: {at: [1.5, 0], label: "CPE1"}
  CPE2: {at: [1.5, 0.9], label: "CPE2"}
  SW1: {at: [3, 0.45], label: "SW1"}
  CGN1: {at: [4.5, 0.45], label: "CGN1"}
  V6H: {at: [1.5, 2.2], kind: host, label: "V6H"}
  CE6: {at: [1.5, 3.1], kind: host, label: "CE6"}
  SW2: {at: [3, 2.65], label: "SW2"}
  XLAT1: {at: [4.5, 2.65], label: "XLAT1"}
  PE1: {at: [6, 1.55], label: "PE1"}
  X1: {at: [7.9, 0.45], label: "X1"}
  X2: {at: [7.9, 2.65], label: "X2"}
  SRV: {at: [6, 2.9], kind: host, label: "SRV"}
links:
  - {a: H1, b: CPE1}
  - {a: CPE1, b: SW1}
  - {a: CPE2, b: SW1}
  - {a: SW1, b: CGN1}
  - {a: CGN1, b: PE1}
  - {a: V6H, b: SW2}
  - {a: CE6, b: SW2}
  - {a: SW2, b: XLAT1}
  - {a: XLAT1, b: PE1}
  - {a: PE1, b: X1}
  - {a: PE1, b: X2}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV}
frames:
  - {label: "ACCESS A (IPv4)", nodes: [CPE1, CPE2, SW1]}
  - {label: "ACCESS B (IPv6 だけ)", nodes: [V6H, CE6, SW2]}
:::

この盤面には、困りごとが 3 つあります。

- **パブリック アドレスが足りない。** プロバイダーがセグメント A に使えるのは 198.51.100.1〜198.51.100.14 です。アドレスは 14 個で、
  15 軒目の家はあぶれます。CPE1 が家を 1 つのアドレスの後ろに隠しても足りません。それでも、家ごとに 1 個は要ります。
  → [アドレスが足りない: NAT444 と CGN](h0-m16-cgn.html)、課題 [M16-1](h1-m16-practice.html)
- **IPv4 がまったくない加入者がいる。** V6H が持つのは IPv6 だけで、会いたいサーバが持つのは IPv4 だけです。リンクは
  どこも切れていません。ただ、共通のアドレス ファミリがありません。そういうセグメントの加入者は、プロバイダーがフローの
  テーブルを持たずに IPv4 アドレスを分け合うこともできます。
  → [IPv6 だけの側から IPv4 へ: NAT64 と DNS64](h2-m16-nat64.html)、課題 [M16-2](h3-m16-practice-2.html)、
  [アドレスを分け合う: MAP-T、MAP-E、DS-Lite](h4-m16-map-t.html)、課題 [M16-3](h5-m16-practice-3.html)
- **別の網がトラフィックを引き寄せる。** X1 は 203.0.113.0/24 を持っています。X2 は、その半分の 203.0.113.128/25 を広告し、
  PE1 は長いほうのプレフィックスを選びます。203.0.113.129 宛てのトラフィックは、違う出口から出ていきます。X2 が
  広告してよいかどうかを、BGP は誰にも尋ねませんでした。
  → [この経路を出してよいのは誰か: RPKI、オリジン検証、BGPsec](h6-m16-rpki.html)、課題
  [M16-4〜M16-6](h7-m16-practice-4.html)

次のページから、1 つずつ片付けます。各ページのあとに、ラボの課題があります。部品をまとめて見直す
[まとめ](h7a-m16-summary.html)と、本文から外した細部の[付録](h8-m16-appendix.html)は、最後に置いてあります。

:::note
この単元は、CCNP Service Provider のブループリント(SPCOR)の 2.7(IPv6 への移行)と 1.5.e(BGPsec)にあたります。ラボの機器は、
PE1 が IOS XRd 26.1.1、CGN1 と XLAT1 が Catalyst 8000V 17.15、X1、X2、CPE1、CPE2、H1、V6H、CE6 が IOS XE 17.15(IOL)、
SRV が Ubuntu 24.04 です。CE6 は MAP の CE の代わりに置いた装置で、パケットを数えるだけです。
:::
