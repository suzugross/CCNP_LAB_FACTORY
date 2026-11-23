# J2 — Firewall filters

In J1 you chose which **routes** come in and go out with routing policy. In this unit you choose **packets**: which packets pass,
which are dropped, and how the dropped ones are counted and recorded. Junos does this with firewall filters. Their shape is close to
the policies of J1: you line up terms, match with `from` and decide with `then`.

A filter sits on the path a packet takes: in the incoming (input) or outgoing (output) direction of an interface, or on lo0, in front
of the router itself (its RE).

```mermaid
flowchart LR
  IN["A packet comes in"] --> IF_IN{{"input"}}
  IF_IN --> RT["Look up the<br>routing table"]
  RT -- "Transit" --> IF_OUT{{"output"}}
  IF_OUT --> OUT["The packet goes out"]
  RT -- "For this router" --> LO{{"lo0"}}
  LO --> RE["RE"]
```

The lab is JNT-03. Two Junos routers, JUN01 and JUN02, sit between a server, SRV1, and NET1, a host on the Internet beyond the ISP.
J1 put the routes in order, so NET1 can now reach anything inside. It reaches too much. This board has three problems.

- **More than the web is reachable from outside.** TCP from NET1 connects not only to the web on the server, but also to SSH on the server.
  → [Firewall filters: terms and actions](21-j2-filter.html)
- **The router itself accepts anyone.** NET1 also connects to SSH on JUN01 and JUN02.
  → [Protecting the RE](23-j2-protect-re.html)
- **Decisions with different purposes end up in one filter.** Mixed together, the source check has to be copied into the filter of every entrance. You may also want to see later what was dropped.
  → [Lists and logging](25-j2-lists-logging.html)

The next pages deal with them one at a time, each followed by lab tasks. A page that puts the parts side by side comes at the end.

:::note
JUN01 and JUN02 in the lab are vJunos-Evolved (Junos OS Evolved 26.2R1.7). The sources are at the end of each page.
:::
