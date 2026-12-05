# M16 add-on — MAP-E: IPv4 over IPv6 at home

Many homes in Japan reach IPv4 through MAP-E: the line to the home carries IPv6, and the home router carries IPv4 across it, sharing one
IPv4 address with the neighbors. This add-on looks at MAP-E from the home router, on the board of lab XRT-20.

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1"}
  CE1: {at: [2.2, 0], label: "CE1 (home 1, you)"}
  CE2: {at: [2.2, 1.6], kind: host, label: "CE2 (home 2)"}
  BR1: {at: [4.8, 0.8], label: "BR1 (provider)"}
  SRV: {at: [7.2, 0.8], kind: host, label: "SRV (web)"}
links:
  - {a: H1, b: CE1}
  - {a: CE1, b: BR1, label: "IPv6 only"}
  - {a: CE2, b: BR1, label: "IPv6 only"}
  - {a: BR1, b: SRV}
frames:
  - {label: "198.51.100.200, shared", nodes: [CE1, CE2]}
:::

The things to sort out:

- **The line carries only IPv6, and the PCs still want IPv4.** [What it is good for](h9a-m16-mape.html#s1-1)
- **Two homes use the same IPv4 address.** Which ports belong to whom, and how the provider finds the right home without a table:
  [The rule makes the address yours](h9a-m16-mape.html#s2-1), [Your ports](h9a-m16-mape.html#s2-2)
- **The home router needs an address that nobody assigned to it.** [The home router](h9a-m16-mape.html#s3-1)
- **Downloads work, uploads stop.** [Packets that grow by 40 bytes](h9a-m16-mape.html#s3-2)

Then the [tasks of lab XRT-20](h9b-m16-mape-practice.html), and the [summary](h9c-m16-mape-summary.html).
