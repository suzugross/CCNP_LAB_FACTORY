# J0 — Summary: the parts and how they fit

This page puts the parts from the last three pages back into one picture.

## 1. The picture

This is the whole path of a change. From operational mode, `configure` takes you to the candidate, and a commit makes it active.
The 50 saved configurations and the probation path of `commit confirmed` are on the same picture.

```mermaid
flowchart LR
  OP["operational mode<br>admin@jun01&gt;"] -- configure --> CAND["candidate configuration<br>admin@jun01#<br>set · delete · edit"]
  CAND -- "commit check" --> CAND
  CAND -- commit --> ACT["active configuration<br>(the router runs this)"]
  ACT -- "saved as rollback 1 … 49" --> HIST["50 saved configurations"]
  HIST -- "rollback n<br>(loads into the candidate)" --> CAND
  CAND -- "commit confirmed n" --> PROB["active, on probation"]
  PROB -- "commit or commit check in time" --> ACT
  PROB -- "no confirmation" --> BACK["the router loads the previous<br>configuration and commits it"]
```

## 2. Three questions

**Where do you look, and where do you change?** Look in operational mode, change in configuration mode, and nothing changes until you commit.

**What comes before a risky commit?** `commit check`, then `commit confirmed` with a short time.

**How do you get back to an earlier configuration?** The router keeps the last 50 configurations. `rollback n` loads one into the candidate. You still commit it.

## 3. The terms and parts

The terms of this unit, side by side with IOS and IOS XR.

| Junos term | What it is | In plain words | On IOS | On IOS XR |
|---|---|---|---|---|
| operational mode (`>`) | Where you run `show`, `ping`, `request` | the dashboard | EXEC mode | EXEC mode |
| configuration mode (`#`) | Where you edit the candidate | the workbench | global configuration mode, but nothing is live yet | configuration mode |
| candidate configuration | The working copy you edit | a draft | — (every line is live) | the target configuration |
| active configuration | What the router runs | the published version | running-config | running configuration |
| commit | Check the candidate and make it active | publishing the draft | — | commit |
| rollback n | Load saved configuration n into the candidate | taking out an old copy | `configure replace` with an archived file | `rollback configuration`, `load rollback changes` |
| statement and hierarchy level | One node of the configuration tree, and where you are in it | a folder path | a line, and the configuration mode you are in | the same, with submodes |
| logical unit (`et-0/0/0.0`) | The part of an interface that carries addresses. Always there, even without VLANs | a lane on a road | the interface itself, or a subinterface for a VLAN | the interface itself, or a subinterface |
| routing table `inet.0` | The IPv4 table that all protocols share | the shared register | the global routing table | the default VRF table |
| route preference | Which source of a route wins | a ranking | administrative distance | administrative distance |

## 4. Easy to mix up

- `show configuration` in operational mode shows the **active** configuration. `show` in configuration mode shows the
  **candidate** where you stand. They differ while you have changes that are not committed.
- A plain `configure` **shares** one candidate with everyone else in plain `configure`. Their uncommitted changes are yours too,
  and a commit by either of you commits both. IOS XR gives every session its own target configuration. Junos does that only with
  `configure private`.
- An address goes on the **logical unit** (`et-0/0/0 unit 0`), not on the physical interface. Protocols name the unit too:
  `et-0/0/0.0`.
- Preference values are not the administrative distances you know: OSPF internal routes are 10, static routes 5, BGP 170.
- A static route's next hop must be on a directly connected network unless you say otherwise.

## 5. On the lab board

The diagram of the board is in [the Practice section of the page on writing configuration](01-j0-config-tree.html#s4).

| Device | Role in JNT-01 | What you practise |
|---|---|---|
| JUN01 | Empty Junos router at one end | Writing the tree: addresses, OSPF |
| JUN02 | Empty Junos router in the middle | The same, a change on probation (J0-3), a static route (J0-4) |
| FRR1 | Configured router of another vendor, with servers behind it | Nothing to configure. It is the neighbour you cannot change |

FRR1 is the reason J0-3 exists: a change on your side can break a neighbour you cannot touch, and `commit confirmed` is how you
try it without staying broken.

:::note
Sources: Juniper Networks, *CLI User Guide for Junos OS* (published 2026-06-18), sections on the commit model, the forms of the
configure command and returning to a previous configuration; *Junos OS Routing Protocols Overview* (2026-06-23), table of default
route preferences. The outputs on these pages were taken on vJunos-Evolved, Junos OS Evolved 26.2R1.7, in containerlab.
:::
