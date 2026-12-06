# M17 — Summary: the parts and how they fit

This unit was about finding out who may announce a route. This page puts the parts back into one picture.

## 1. The picture

The circled numbers follow the order of events. A number next to a device's name is something that happens inside that
device.

:::topo
nodes:
  CGN1: {at: [0, 0], label: "CGN1"}
  XLAT1: {at: [0, 1.8], label: "XLAT1"}
  PE1: {at: [2.4, 0.9], label: "PE1 (② ③)"}
  SRV: {at: [2.4, 2.7], kind: host, label: "SRV (①)"}
  X1: {at: [5.2, 0], label: "X1 (AS 65010)"}
  X2: {at: [5.2, 1.8], label: "X2 (AS 65020)"}
links:
  - {a: CGN1, b: PE1, label: "④ iBGP: state"}
  - {a: XLAT1, b: PE1, label: "④ iBGP: state"}
  - {a: PE1, b: X1, label: "203.0.113.0/24\n③ chosen"}
  - {a: PE1, b: X2, label: "② 203.0.113.128/25\ninvalid"}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV, label: "① VRPs"}
frames:
  - {label: "AS 65000", nodes: [CGN1, XLAT1, PE1]}
:::

- ① SRV, the RPKI cache, hands PE1 four VRPs over RTR.
- ② PE1 compares X2's 203.0.113.128/25 with them. A VRP covers it, none matches it: the state is invalid.
- ③ With `use validity`, the /25 has no best path. Packets for 203.0.113.129 follow 203.0.113.0/24, to X1.
- ④ PE1 tells CGN1 and XLAT1 the result in iBGP. Neither of them has a session with the cache.

## 2. Two questions

**A route is invalid. What does a router do?** On IOS XR, nothing by itself: PE1 computes the state, shows it, and
does not use it. `bgp bestpath origin-as use validity` leaves the route out of the selection, and a route policy can
drop it as it arrives. IOS XE leaves it out without being told. Knowing something and doing something about it are two
lines of configuration.

**What has the check proved?** That the origin AS and the length agree with what the holder said. It says nothing
about the ASes in between, so a forged path that ends in the right AS is valid. BGPsec covers the path with one
signature per AS, and ASPA is being standardized for its shape. And a route that nobody spoke for is not-found, not
invalid, and is used.

## 3. How the parts connect

Each row says what a part takes in and what it gives out. The links go to the section that explains the part.

| Part | Where | Takes | Produces |
|---|---|---|---|
| [ROA, validator, VRP](i0-m17-rpki.html#s2-1) | Address holder to the cache | What the holder signed | A list of prefix, maximum length and origin AS |
| [RTR](i0-m17-rpki.html#s2-1) | Cache to router | The VRPs | PE1's own copy of them |
| [Origin validation (ROV)](i0-m17-rpki.html#s2-2) | PE1 | A route received over eBGP and the VRPs | valid, invalid or not-found |
| [Best path](i0-m17-rpki.html#s3-1) | PE1 | The states | No best path for an invalid route |
| [Route policy](i0-m17-rpki.html#s3-2) | PE1, per neighbor | The state as a condition | Invalid routes dropped on receipt |
| [iBGP signalling](i0-m17-rpki.html#s3-3) | PE1 to CGN1 and XLAT1 | The state | An extended community and letters on routers without a cache |
| [BGPsec](i0-m17-rpki.html#s4-2) | Each AS on a path | The path so far and the next AS | One signature per AS |

## 4. Easy to mix up

- **Two kinds of `valid`.** The word on the `Origin IGP` line of a BGP route means that the path may be used. The
  origin check is on the line `Origin-AS validity`, or in the letters V, I and N.
- **not-found and invalid.** No VRP covers a not-found route, and it is used. An invalid one is covered, by a VRP that
  it does not match. The holder's own route can be invalid too: 192.0.2.192/26 comes from the right AS and is longer
  than the maximum length.
- **`ESTAB` and a check.** A cache that is up proves that the VRPs arrive. In IOS XR the states need `bgp origin-as
  validation enable` in each address family, and the best path needs another line.
- **A cache that is gone.** The session drops at once and the VRPs stay for a while. On PE1, with a purge time of 60
  seconds, a route was still invalid at 40 seconds and not-found at 75, and not-found routes are used.
- **A state that came by iBGP.** It is the sender's word, and is taken as it stands: PE1 computes none of its own for
  CGN1's 198.51.100.0/28, and shows the one that CGN1 sent. A letter is not proof of a check either: CGN1 shows `V`
  for that route without a cache.

## 5. Where each part is configured

The configuration examples are on [the main page](i0-m17-rpki.html). This table only says which device, and where.

| Part | IOS XR (PE1) | IOS XE |
|---|---|---|
| Cache | `router bgp` → `rpki server <address>` → `transport tcp port <port>`, `refresh-time <seconds>` | `router bgp` → `bgp rpki server tcp <address> port <port> refresh <seconds>` |
| States | `address-family …` → `bgp origin-as validation enable`, per address family | Starts with the cache |
| Best path | `address-family …` → `bgp bestpath origin-as use validity` | Nothing to add. `bgp bestpath prefix-validate allow-invalid` makes invalid routes selectable |
| Dropping on receipt | `route-policy` with `if validation-state is invalid then drop`, attached under `neighbor` → `address-family` | A route map, `match rpki` (from the documents; not used on this board) |
| iBGP signalling | `router bgp` → `bgp origin-as validation signal ibgp` (here directly under it; documented under an address family too) | `neighbor … send-community extended`, then `neighbor … announce rpki state`, in the address family. The order counts |

On IOS XR, the origin check is a block for the cache under the process and two lines under each address family. BGPsec
has no row: under `router bgp`, IOS XRd and IOS XE (IOL) refuse `bgpsec` and `bgp bgpsec`, and no description of it was
found in the Cisco documents searched.

:::note
The outputs and measurements are sourced on the main page. The route map `match rpki` comes from the documents. What was
tried and what was only read is listed in the [Appendix](i2-m17-appendix.html).
:::
