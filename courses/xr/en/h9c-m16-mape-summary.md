# M16 add-on — MAP-E summary: the parts and how they fit

The add-on had one rule, two homes and one shared address. This page puts the parts back into one picture.

## 1. The picture

The circled numbers follow a packet from H1 out and back. A number next to a device's name is something that happens inside it.

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1"}
  CE1: {at: [2.4, 0], label: "CE1 (① ② ⑥)"}
  CE2: {at: [2.4, 1.6], kind: host, label: "CE2 (PSID 19)"}
  BR1: {at: [5.0, 0.8], label: "BR1 (③ ⑤)"}
  SRV: {at: [7.6, 0.8], kind: host, label: "SRV (④)"}
links:
  - {a: H1, b: CE1, label: "192.168.1.10"}
  - {a: CE1, b: BR1, label: "MAP address ↔ BR"}
  - {a: CE2, b: BR1}
  - {a: BR1, b: SRV, label: "198.51.100.200"}
:::

1. **NAT44 in the home router**: the private address becomes the shared address, with a port from the home's own set.
2. **Wrap**: the IPv4 packet goes into IPv6, from the MAP address to the border relay.
3. **Unwrap**: the border relay sends the IPv4 packet on as it was.
4. **The server** sees the shared address and a port of home 1.
5. **Compute the home**: from the destination address and port, with nothing to look up, and wrap toward that home's MAP address.
6. **Unwrap and NAT44 back** in the home router.

| Part | Where it comes from |
|---|---|
| Shared IPv4 address, PSID | The EA bits of the delegated prefix (the rule's /40 + 16 bits) |
| MAP address | The first /64 of the delegated prefix + 0, IPv4 address, PSID |
| Ports | Offset 4 and PSID 8: 15 ranges of 16, 4096 apart, 240 in all |
| Start port 4096, 16 contiguous ports | Computed by the router from the share ratio and the offset |

## 2. Questions to check yourself

- A home receives 2001:db8:40c8:2a00::/56 under the same rule. What are its shared address, its PSID and its first range of ports?
- Uploads stop and downloads work. Which box builds the packets of each direction, and which one should tell H1 to send smaller ones?
- Why does the border relay need no table, while the home router does?

The answers are in [the main page](h9a-m16-mape.html): sections 2.1 and 2.2 for the first, 3.2 for the second, and 2.3 for the third.
