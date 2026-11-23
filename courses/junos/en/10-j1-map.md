# J1 — Routing policy

At the end of J0 we saw that OSPF does not advertise a static route, and that this is not a mistake: a **default policy** decides it.
This unit is about changing those decisions with policies of your own. Which routes to take in, which routes to advertise, and what to
rewrite on the way are all written with one mechanism in Junos: routing policy.

A policy acts in two places: **import**, before the routes a protocol received go into the routing table, and **export**, before a
protocol advertises routes from the routing table.

```mermaid
flowchart LR
  NB1["Neighbour"] -- "received routes" --> IMP{{"import"}}
  IMP --> RT["Routing table"]
  RT --> EXP{{"export"}}
  EXP -- "advertised routes" --> NB2["Neighbour"]
```

The lab is JNT-02. The Junos routers JUN01 and JUN02 form the inside, and JUN02 connects to the ISP, FRR1, over BGP. There is no policy
yet, so this topology has three problems.

- **The inside does not hear about the server networks.** OSPF advertises nothing from the routing table. The test network should stay out, so there is a choice to make as well.
  → [policy-statement: terms and the order of evaluation](11-j1-policy-statement.html)
- **Every route from the ISP is accepted.** The ISP sends private addresses and over-specific routes mixed in with the rest, and BGP accepts every route it receives.
  → [route-filter: choosing by prefix and length](13-j1-route-filter.html)
- **The inside is not sent to the ISP as one summary route.** Without a policy, nothing is advertised to the ISP at all.
  → [Applying policy to BGP](15-j1-bgp.html)

The next pages deal with them one at a time, each followed by lab tasks. A page that puts the parts side by side comes at the end.
