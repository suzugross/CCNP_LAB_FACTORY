# J0 — From IOS and IOS XR to Junos

The Junos track is for an engineer who works on IOS and IOS XE, and has met IOS XR, and is now sitting in front of Junos.
You read a unit, then practise it in the lab workspace.

The first unit, J0, looks at how Junos is written and how a change reaches the router, comparing each step with IOS and IOS XR.
The routing itself (addresses, OSPF, static routes) is CCNA material, and the lab uses it to practise the Junos way.

On Junos, nothing you edit reaches the router until you commit it. A change takes this path:

```mermaid
flowchart LR
  CAND["candidate configuration<br>(you edit this)"] -- commit --> ACT["active configuration<br>(the router runs this)"]
```

This unit deals with three problems.

- **You end up hunting for where a line lives.** The IOS configuration is a list of lines, and the meaning of a line depends on the mode above it.
  → [Writing configuration: the tree and the interfaces](01-j0-config-tree.html)
- **A change in flight is visible to the network.** On IOS every line you type is live, and if you cut off your own access, you wait for a reload you scheduled in advance.
  → [Commit: check, confirm, roll back](03-j0-commit.html)
- **Routes are picked the same way, but the numbers and defaults differ.** They catch you with a static route that does not appear, a backup route that wins when it should not, and a route that a protocol refuses to advertise.
  → [The routing table and the default policies](05-j0-routing-table.html)

The next pages deal with them one at a time, each followed by tasks in lab JNT-01. A page that puts the parts side by side
comes at the end.

:::note
The Junos routers in the lab are vJunos-Evolved, Junos OS Evolved 26.2R1.7. The sources are at the end of each page.
:::
