# M16 追補 — MAP-E: 家から見る IPv4 over IPv6

日本の多くの家は、MAP-E で IPv4 に届いています。家までの回線は IPv6 を運び、家のルータがその上で IPv4 を運び、1 つの IPv4 アドレスを
隣の家と分け合います。この追補では、ラボ XRT-20 の盤面で、家のルータの側から MAP-E を見ます。

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1"}
  CE1: {at: [2.2, 0], label: "CE1 (家 1、設定する)"}
  CE2: {at: [2.2, 1.6], kind: host, label: "CE2 (家 2)"}
  BR1: {at: [4.8, 0.8], label: "BR1 (プロバイダ)"}
  SRV: {at: [7.2, 0.8], kind: host, label: "SRV (Web)"}
links:
  - {a: H1, b: CE1}
  - {a: CE1, b: BR1, label: "IPv6 だけ"}
  - {a: CE2, b: BR1, label: "IPv6 だけ"}
  - {a: BR1, b: SRV}
frames:
  - {label: "198.51.100.200 を共有", nodes: [CE1, CE2]}
:::

片付けることは次のとおりです。

- **回線は IPv6 しか運ばず、PC はそれでも IPv4 を使いたい。** [何が嬉しいのか](h9a-m16-mape.html#s1-1)
- **2 軒が同じ IPv4 アドレスを使う。** どのポートが誰のものか、プロバイダはテーブルなしでどうやって正しい家を見つけるか:
  [ルールがアドレスを自分のものにする](h9a-m16-mape.html#s2-1)、[自分のポート](h9a-m16-mape.html#s2-2)
- **家のルータに、誰も割り当てていないアドレスが要る。** [家のルータ](h9a-m16-mape.html#s3-1)
- **ダウンロードは通り、アップロードは止まる。** [40 バイト大きくなるパケット](h9a-m16-mape.html#s3-2)

続いて [ラボ XRT-20 の課題](h9b-m16-mape-practice.html)、最後に [まとめ](h9c-m16-mape-summary.html)です。
