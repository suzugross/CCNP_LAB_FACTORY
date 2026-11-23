# J1 — Summary: the parts and the flow

This page puts the parts from the three pages back onto one drawing.

## 1. One drawing

The circled numbers are the places where a policy is applied. ① is JUN01's export into OSPF (J1-1), ② is JUN02's export into OSPF (J1-2),
③ is JUN02's BGP import (J1-3, J1-5), and ④ is JUN02's BGP export and aggregation (J1-4).

:::topo
nodes:
  SRV1: {at: [0, 0], kind: host, label: "SRV1 (server)"}
  JUN01: {at: [2.2, 0], label: "JUN01 (Junos)"}
  JUN02: {at: [4.4, 0], label: "JUN02 (Junos)"}
  FRR1: {at: [6.6, 0], label: "FRR1 (ISP, AS 64500)"}
links:
  - [SRV1, JUN01, ""]
  - [JUN01, JUN02, "① JUN01's export\n② JUN02's export"]
  - [JUN02, FRR1, "③ BGP import\n④ BGP export, aggregate"]
frames:
  - {label: "AS 65000 (OSPF area 0)", nodes: [JUN01, JUN02]}
:::

Who does what:

| Device | Role in JNT-02 | What you practise |
|---|---|---|
| JUN01 | Holds the server networks (direct 172.16.10.0/24, static 172.16.20.0/24) and the test network (static 172.16.99.0/24, discard) | Export into OSPF (J1-1) |
| JUN02 | The border with the ISP | Export into OSPF (J1-2), BGP import (J1-3, J1-5), BGP export and aggregation (J1-4) |
| FRR1 | The ISP. You cannot change it | Sends ten routes: a default route, public addresses, private addresses and a /25 |
| SRV1 | A server | Checking that traffic gets all the way through (J1-4) |

## 2. Three questions

**Where is a policy written, and where does it act?** Write a policy once and apply it as an import or an export, the same way for every
protocol. Import acts on received routes before they go into the routing table; export acts on routes in the routing table before they
are advertised.

**In what order is one route evaluated?** Evaluation follows the order of terms, then the order of the chain, and stops at `accept` or
`reject`. Otherwise it goes on to the default policy.

**What happens to a route that no policy decides?** Default policies differ by protocol: BGP import accepts and OSPF export rejects. So
spell out what to reject and what to accept, all the way to the end.

## 3. Terms and parts

The terms of this unit, side by side.

| Junos term | What it is | Everyday picture | In IOS | In IOS XR |
|---|---|---|---|---|
| policy-statement | A named policy, written under `policy-options` | A procedure | route-map | route-policy |
| term | One rule in a policy. Checked from the top | One step of the procedure | One sequence of a route map | One clause of an `if` |
| from | The conditions to match | "If …" | `match` | The condition of an `if` |
| then | What to do on a match | "… then do this" | `set` and permit or deny | The statements in `then` |
| accept, reject | Actions that end the evaluation (terminating actions) | Stamping the form | permit, deny | `done`, `drop` |
| Actions that change attributes | Rewrite metric, local-preference, community and so on. Evaluation does not end | Adding a sticky note | `set` | `set` |
| next term, next policy | Move on to the next term or the next policy (flow control) | "Go to the next step" | Close to `continue` | — (statements simply continue) |
| import, export | The direction a policy is applied in | Checkpoints at the way in and the way out | `neighbor … in`, `redistribute` | `route-policy … in`, `out` |
| policy chain | Several policies listed in one import or export | A row of checkpoints | — (one per place) | — (one per place; call others with `apply`) |
| default policy | The per-protocol rule waiting at the end of the chain | The last desk | The implicit deny (this is where it differs) | Dropped at the end (this is where it differs) |
| route-filter | A condition on prefix and length | A range of addresses | `ge`, `le` in a prefix list | prefix-set |

## 4. Easy to mix up

- **A route that matches nothing is not necessarily dropped at the end of the policy.** At the end of the chain it goes to the
  protocol's default policy: accept for BGP import, reject for OSPF export. To reject, end with a term that has only `then reject`.
- **Changing attributes does not end the evaluation.** A route that matches a term with a metric or a local preference goes on to the
  next term and the next policy until an `accept` or a `reject`.
- **When an earlier policy in a chain accepts, the later policies never see the route.** Put a policy that marks routes before the
  policy that accepts them.
- **A term added with `set` goes to the end.** If a term with only `then reject` is already there, a term added later is never reached.
  Use `insert` to reorder.
- **`test policy` can disagree with the real result.** It always counts the default action as accept ([section 2.8 of the policy-statement page](11-j1-policy-statement.html#s2-8)).

## 5. Where each part is configured

The configuration examples are on each page. This table shows only which router, and where in it.

| Part | Router | Where |
|---|---|---|
| The policy itself | JUN01, JUN02 | `policy-statement <name>` under `policy-options` |
| Communities, prefix lists | JUN02 | `community <name>`, `prefix-list <name>` under `policy-options` |
| Export into OSPF | JUN01, JUN02 | `export <name>` under `protocols ospf` |
| BGP import, export | JUN02 | Directly under `protocols bgp`, under a `group`, or under a `neighbor`. A neighbor replaces its group, and a group replaces the global level |
| Aggregate route | JUN02 | `routing-options aggregate route <prefix>`. To send it, `from protocol aggregate` in an export policy |
| Your own AS number | JUN02 | `routing-options autonomous-system` |

:::note
Sources are on each page. The IOS XR column of the terms table is from M5 of the IOS XR track.
:::
