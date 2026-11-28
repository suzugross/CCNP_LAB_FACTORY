# M15 — Appendix

This appendix collects what the main pages mention only briefly: the two backup methods of RFC 4090, auto-tunnel backup,
which builds backup tunnels automatically, the RSVP refresh formula, the OSPF TLVs for TE, and a way in to DS-TE. It ends
with the places where the documents disagree.

## 1. One-to-one backup and facility backup

RFC 4090 defines two ways of building a backup for local repair. A node may implement either or both, and the two are
designed to work together in a mixed network.

| | One-to-one backup | Facility backup |
|---|---|---|
| Unit of backup | One per protected LSP (a detour) | One bypass tunnel for many LSPs |
| Labels at the PLR | Switches to the label received when the detour was created. The stack does not get deeper | Switches to a label the MP understands and pushes the bypass tunnel's label on top. The stack gets one label deeper |
| Object that identifies a detour | DETOUR | Not used |
| Backups to protect an LSP across N nodes | Up to N−1 detours | Up to N−1 bypass tunnels, each able to protect many LSPs |
| How state is reduced | Detour merging | Many LSPs share one tunnel |
| IOS XR | Not supported | Supported (the method on the main pages) |

The heart of the difference is whether a backup belongs to one LSP or to many. With one-to-one, more LSPs mean more
detours, so RFC 4090 has a detour merge with its protected LSP where the two meet at a router with the same outgoing
interface, reducing the number of LSPs in the network. The standard includes the procedure for creating them and the
procedure for having fewer of them.

With facility backup, as the traceroute in [Fast Reroute](g6-m15-frr.html#s3-3) showed, the backup section carried one
more label (`Labels 19/24000`). One-to-one backup does not add that label. Instead, the routers on the path hold detour
state for each protected LSP.

IOS XR TE supports only the facility method, for both P2P and P2MP. The lab in this unit uses facility backup only.

## 2. Auto-tunnel backup (from the documents)

The backup tunnels on the main pages were written by hand, per PLR and per protected interface. More links means
proportionally more to write. Auto-tunnel backup has the router build backup tunnels itself on the interfaces that TE
tunnels leave through.

The IOS XR documents say the following.

- It protects against P2P NHOP and NNHOP failures and P2MP NHOP failures. In assignment, node protection is preferred
  over link protection.
- `auto-tunnel backup nhop-only` on the interface limits it to the NHOP, which means link protection only.
- A range of tunnel IDs is required; without it, no tunnels are created.
- A hand-written backup and auto-tunnel backup cannot coexist on the same interface (link).
- Automatic tunnels that are not in use are removed by a timer (`timers removal unused`).
  `clear mpls traffic-eng auto-tunnel backup unused` does the same on the spot.

The form in the documents is below.

:::config The form in the documents — building an interface's backup automatically
ipv4 unnumbered mpls traffic-eng Loopback0        ## The address the automatic tunnels use
mpls traffic-eng
 auto-tunnel backup timers removal unused 20      ## Timer that removes unused automatic tunnels
 auto-tunnel backup tunnel-id min 6000 max 6500   ## Range of automatic tunnel numbers. None are built without it
 interface GigabitEthernet0/0/0/1
  auto-tunnel backup                              ## Build this interface's backup automatically
   attribute-set ab                               ## Template of tunnel attributes (defined separately)
  !
 !
!
:::

The command is there on this board's routers. Both IOS XR and IOS XE list an `auto-tunnel` line.

```console
RP/0/RP0/CPU0:PE1(config)#mpls traffic-eng ?
...
  auto-tunnel                    Automatically created tunnel configuration
...
P3(config)#mpls traffic-eng ?
...
  auto-tunnel        Configure automatic TE tunnels
...
```

## 3. RSVP refresh: R and K

The main pages said that RSVP state is soft state and times out when refreshes stop. Section 3.7 of RFC 2205 sets that
time with three values.

- **R**: the interval between refreshes. The actual send timer is a random value between 0.5R and 1.5R.
- **K**: a small integer that sets how many lost refreshes the state survives. 3 is suggested.
- **L**: the lifetime of the state. It must satisfy **L ≥ (K + 0.5) × 1.5 × R**.

In the formula, 1.5R is the longest send interval. RFC 2205 states the result: in the worst case, K-1 successive messages
may be lost without the state being deleted. With K = 3, that is two in a row.

| | R | K | Lower bound on L from the formula |
|---|---|---|---|
| Suggested by RFC 2205 | 30 s | 3 | (3 + 0.5) × 1.5 × 30 = 157.5 s |
| IOS XR defaults put into the formula | 45 s | 4 | (4 + 0.5) × 1.5 × 45 = 303.75 s |

On IOS XR the values are changed with `signalling refresh interval <seconds>` and `signalling refresh missed <count>`
under `rsvp` → `interface …`. The documents give the defaults as 45 seconds and 4 misses, but do not say that state is
removed after the time in this formula. The lower row of the table is the formula's arithmetic.

## 4. The OSPF TLVs for TE

The IS-IS TLVs and sub-TLVs are matched up in [section 2.2 of the main page](g0-m15-igp-cspf.html#s2-2). OSPF carries the
same information in a Type 10 Opaque LSA (Opaque Type 1), with one top-level TLV per LSA: TLV 1 is Router Address and
TLV 2 is Link. A Link holds the following nine sub-TLVs (RFC 3630).

| Sub-TLV | Name | Length (octets) | Line in the output below |
|---|---|---|---|
| 1 | Link type | 1 | `Link connected to Point-to-Point network` |
| 2 | Link ID | 4 | `Link ID` |
| 3 | Local interface IP address | 4N | `Interface Address` |
| 4 | Remote interface IP address | 4N | `Neighbor Address` |
| 5 | Traffic engineering metric | 4 | `Admin Metric` |
| 6 | Maximum bandwidth | 4 | `Maximum bandwidth` |
| 7 | Maximum reservable bandwidth | 4 | `Maximum reservable bandwidth global` |
| 8 | Unreserved bandwidth | 32 | `Priority 0` to `Priority 7` |
| 9 | Administrative group | 4 | `Affinity Bit` |

Below is one link from P1's LSAs as held by PE1, in the direction P1→PE1 (excerpt).

```console
RP/0/RP0/CPU0:PE1#show ospf database opaque-area adv-router 10.255.0.3
...
    Link connected to Point-to-Point network
      Link ID : 10.255.0.1
      (all bandwidths in bytes/sec)
      Interface Address : 10.0.13.3
      Neighbor Address : 10.0.13.1
      Admin Metric : 10
      Maximum bandwidth : 125000000
      Maximum reservable bandwidth global: 12500000
      Number of Priority : 8
      Priority 0 :             12500000  Priority 1 :             12500000
      Priority 2 :             12500000  Priority 3 :             12500000
      Priority 4 :             12500000  Priority 5 :             12500000
      Priority 6 :             12500000  Priority 7 :             11250000
      Affinity Bit : 0
      IGP Metric : 10
...
```

Bandwidth is in bytes per second. 12500000 is 100 Mbps, and `Priority 7` alone reads 11250000 (90 Mbps) because a
reservation of 10 Mbps at hold priority 7 is on the link. The `IGP Metric` line is not one of RFC 3630's nine.

## 5. A way in to DS-TE (from the documents)

The outputs on the main pages already contain DS-TE vocabulary: `Bandwidth: … (CT0)` on a tunnel and
`Reservable Global pool BW` on a link. The idea of DS-TE and the bandwidth constraint models MAM and RDM are in
[section 1 of the M12 appendix](d6-m12-appendix.html#s1). This section looks only at where it connects to the parts of
this unit.

It connects at the eight unreserved bandwidth values. On the main pages they were one value per priority, 0 to 7. DS-TE
(RFC 4124) reinterprets the same eight as one value per **TE-Class**. A TE-Class is a pair of a CT and a priority, and
value i is read by an LSP that has the CT of TE-Class[i] and that priority as its setup priority. An LSP's CT with its
setup priority, and its CT with its hold priority, must each be one of the configured TE-Classes.

In the IOS XR command reference, DS-TE defaults to prestandard mode, and the default bandwidth constraint model is RDM.
Under `mpls traffic-eng`, `ds-te mode ietf` selects the IETF mode and `ds-te bc-model mam` selects MAM. There are two
CTs, 0 and 1, and the default mapping in IETF mode is as follows.

| TE-Class | CT | Priority |
|---|---|---|
| 0 | 0 | 7 |
| 1 | 1 | 7 |
| 2 | Unused | — |
| 3 | Unused | — |
| 4 | 0 | 0 |
| 5 | 1 | 0 |
| 6 | Unused | — |
| 7 | Unused | — |

The command is there on this board's routers as well.

```console
RP/0/RP0/CPU0:PE1(config)#mpls traffic-eng ?
...
  ds-te                          Diff-Serv Traffic-Engineering Parameters
...
P3(config)#mpls traffic-eng ?
...
  ds-te              Configure standard DS-TE parameters
...
```

## 6. Where the documents disagree

Read side by side, the documents disagree or confuse on the following four points. This material does not use them as
grounds for right and wrong answers.

- **RDM and isolation between classes.** RFC 4127 says, for the case without preemption, that "RDM cannot guarantee
  isolation across Class-Types". A note in the IOS XR configuration guide reads "Although RDM ensures bandwidth efficiency
  and protection against QoS degradation of class types, it does guarantee isolation across class types", which says the
  opposite. The same note recommends against RDM where preemption is precluded, so it may be trying to say what the RFC
  says, but the document does not settle that. This material follows the RFC.
- **"Four class types".** The body of the same guide says "The default mapping includes four class types". The table next
  to it uses two Class Types, 0 and 1; what there are four of is TE classes (0, 1, 4 and 5). The command reference also
  gives the class-type range as 0 to 1. This material says "two CTs, four TE-Classes in use by default".
- **The number of CTs and BCs.** The limit in RFC 4124 and RFC 4127 is eight CTs and eight BCs. The IOS XR guide says that
  both MAM and RDM support "up to two bandwidth pools". One is the standard's limit and the other this implementation's,
  so read them separately.
- **1:1 path protection and one-to-one backup.** Path protection in the IOS XR configuration guide is a standby LSP that
  protects a tunnel from end to end. One-to-one backup in RFC 4090 is local repair that a PLR builds per LSP. The names
  are close; the scope and the mechanism are not.

:::note
Section 1 follows RFC 4090 (sections 3.1, 3.2, 4.1, 4.2 and 6.1). One-to-one backup was not run in this unit.
Section 2 follows the MPLS Configuration Guide for Cisco ASR 9000 Series Routers, IOS XR 7.11.x, "Implementing MPLS
Traffic Engineering" (Backup AutoTunnels); the ASR 9000 MPLS Command Reference (`auto-tunnel backup`,
`clear mpls traffic-eng auto-tunnel backup unused`); and the MPLS Configuration Guide for Cisco NCS 540 Series Routers,
IOS XR 24.x. The configuration example has the form and the values of the documents' example. The only thing measured is
the `?` listing, shown for IOS XRv 9000 26.1.1 and IOS XE 17.15 (IOL) (IOS XRd 26.1.1 lists the same `auto-tunnel` and
`ds-te` lines).
Section 3 follows section 3.7 of RFC 2205 and the ASR 9000 MPLS Configuration Guide and MPLS Command Reference (RSVP). The
refresh timers were not measured.
Section 4 follows RFC 3630. The output was taken on a test board (the same devices and addresses as XRT-18) running OSPF
instead of IS-IS. The match between sub-TLV numbers and output lines comes from comparing the RFC's definitions with the
output's field names; the routers do not display the numbers.
Section 5 follows RFC 4124 and the ASR 9000 MPLS Command Reference (`ds-te mode`, `ds-te bc-model`, `ds-te te-classes`).
DS-TE was neither configured nor measured; its table holds the documents' values.
Section 6 follows RFC 4090, RFC 4124, RFC 4127 and the ASR 9000 MPLS Configuration Guide, IOS XR 7.11.x; none of its four
points was checked on a device. All checked in
November 2026.
:::
