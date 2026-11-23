# J2 — Summary: the parts and how they fit

This page puts the parts from the last three pages back into one picture.

## 1. The picture

The circled numbers are the places where a packet meets a filter.

```mermaid
flowchart LR
  IN["A packet comes in<br>et-0/0/1"] --> IF_IN{{"① Input filter<br>(input)"}}
  IF_IN --> RT["Look up the<br>routing table"]
  RT -- "Forward elsewhere (transit)" --> IF_OUT{{"② Output filter<br>(output)"}}
  IF_OUT --> OUT["The packet goes out<br>et-0/0/0"]
  RT -- "For this router" --> LO{{"③ Input filter on lo0"}}
  LO --> RE["RE<br>(BGP, OSPF, SSH and so on)"]
  RE -- "The RE sends" --> IF_OUT
```

- ① The input filter of the interface a packet came in on. Transit packets and packets for the RE both pass it.
- ② The output filter of the interface a packet leaves through. Transit packets and packets that the RE sends both pass it.
- ③ The input filter on lo0. Only packets for the RE pass it. A packet for the RE passes both ① and ③.

## 2. Three questions

**Where does a filter go?** Write a filter once and apply it as input or output of an interface. To protect the RE, apply it to lo0.

**Which term decides?** Terms are checked from the top and stop at a terminating action. A packet that matches none is dropped.

**What do you have to write yourself?** Filters are stateless. Replies and traffic to the router itself pass only if you write them in.

## 3. Words and parts

The words of this unit.

| Junos term | What it is | Everyday picture | In IOS | In IOS XR |
|---|---|---|---|---|
| firewall filter | A named set of packet rules, written under `firewall family inet` | the rules at a gate | extended ACL | ACL (`ipv4 access-list`) |
| term | One rule in a filter. Checked from the top | one item of the rules | one line of an ACL | one line of an ACL |
| from | The conditions to match (addresses, protocol, ports and so on) | "for packets that..." | the conditions in a line | the conditions in a line |
| then | What to do on a match | "do this" | permit, deny | permit, deny |
| accept, discard, reject | Actions that end the evaluation (terminating actions): pass, drop silently, drop and send ICMP | let through, stop, stop and say so | permit, deny | permit, deny |
| count, log, syslog | Actions that count or record. They do not end the evaluation | keep a record of who passed | per-line ACL counters, `log` | the same |
| implicit discard at the end | The rule that drops packets matching no term | not on the list, not let in | implicit deny | implicit deny |
| input, output | The direction a filter is applied in | the entrance gate, the exit gate | `ip access-group … in`, `out` | `ipv4 access-group … ingress`, `egress` |
| lo0 filter | A filter on the packets that reach the RE | the reception desk at head office | CoPP, `access-class` on the vty | LPTS, MPP |
| filter list | Several filters listed in one direction (`input-list`) | two gates one after the other | — (one per place) | — (one per place) |

## 4. Easy to mix up

- **Routing policy and firewall filters are different things.** A policy chooses routes; a filter chooses packets. Both have terms,
  from and then, but they are written in different places (`policy-options` and `firewall`) and applied in different places. Even
  `reject` differs: in a policy it means "do not accept the route", in a filter it means "drop and send ICMP".
- **Packets that match nothing are dropped.** Unlike the default policies of J1, the end of a filter is an implicit discard whatever
  the protocol. To count what is dropped, write a last term with `count` and `discard` yourself.
- **Replies do not pass by themselves.** Filters are stateless, so the reply (SYN and ACK) to a TCP connection started from the inside
  is judged by the filter in the incoming direction, too.
- **Packets for the RE pass both the interface filter and the lo0 filter.** If one lets them through and the other drops them, they do not arrive.
- **A term added with `set` goes to the end.** If a term that drops "everything else" is already there, a term added later is never
  reached. Reorder with `insert`, as with the policies of J1.

## 5. Who does what in the topology

| Device | Role in JNT-03 | What you practise |
|---|---|---|
| JUN01 | An inside router, connected to the server network (172.16.10.0/24) | The configuration examples of these pages are built here |
| JUN02 | The border with the ISP | The entrance from the ISP (J2-1, J2-2, J2-4), protecting the RE (J2-3), recording (J2-5) |
| FRR1 | The ISP. You cannot change it | Runs BGP with JUN02. Forwards to NET1 |
| NET1 | A host on the Internet. You cannot change it | Sends traffic from outside, using four different sources. Serves the web on port 8080 |
| SRV1 | A server. You cannot change it | Serves the web on ports 80 and 443 and SSH on port 22. Sends traffic from the inside out |

## 6. Where each part is configured

The configuration examples are on each page. This table only shows where each part is written.

| Part | Where it is written |
|---|---|
| The filter | Terms listed under `firewall family inet filter name` |
| Applying it to an interface | `input` or `output` under `interfaces … unit 0 family inet filter` |
| A filter list | `input-list [ A B ]` or `output-list` under `interfaces … unit 0 family inet filter` |
| Protecting the RE | `input` under `interfaces lo0 unit 0 family inet filter` |
| A filter on the management port (Junos OS Evolved) | The logical unit of `re0:mgmt-0` |
| A list of addresses | `policy-options prefix-list name`. To take it from the configuration, `apply-path "…"` |
| Receiving syslog messages | `system syslog file name firewall any` |
| A policer | Make `firewall policer name`, and use it with `then policer name` in a term |

:::note
Sources: Juniper Networks, *Routing Policies, Firewall Filters, and Traffic Policers User Guide* (published 2026-06-23), the sections on
the components of a stateless firewall filter, the order of evaluation (an implicit accept when a term has no action, an implicit discard
at the end) and applying a filter to an interface and to lo0. IOS XR behaviour is from M2 and M12 of the IOS XR track.
The outputs and measurements are sourced on each page.
:::
