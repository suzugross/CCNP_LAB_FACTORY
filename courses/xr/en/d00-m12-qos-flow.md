# M12 — Data-plane protection and QoS

This unit is about treating the packets that cross the provider's core differently, and about protecting the core
from the packets that should not be there.

The lab is XRT-14. XR01 and PE2 are the provider edges (PEs), on either side of P1. Customer A joins its two sites with
an L3VPN, and voice for the phones at site 1 and bulk data for its PCs leave XR01 through the same exit.

QoS brings in many parts at once, but in the order a packet passes through one router they look like this.

```mermaid
flowchart LR
  subgraph SIN["Input"]
    direction LR
    S1["Sort"] --> S2["Mark and<br>measure"]
  end
  S2 --> R["Look up the route,<br>choose the exit"]
  R --> S3
  subgraph SOUT["Output"]
    direction LR
    S3["Sort<br>again"] --> S4["Queue"] --> S5["Send"]
  end
```

This board has three problems.

- **The router cannot tell urgent packets from patient ones.** When the exit is busy, voice waits behind the bulk data and is dropped just like it.
  → [Marking and the MPLS QoS models](d0-m12-marking.html)
- **Nothing holds traffic to the contracted rate.** A customer's CE can send at line rate. When a 1 Gbps port has a 2 Mbps contract behind it, the equipment further on drops voice and data alike.
  → [Policing and shaping](d2-m12-police-shape.html)
- **Packets that should not be there are carried too.** Packets with forged sources, packets aimed at the provider's infrastructure, and packets for a destination under attack.
  → [Protecting the data plane](d4-m12-protect.html)

The next pages deal with them one at a time, each followed by lab tasks. A page that puts the parts side by side comes
at the end.

:::note
The lab runs IOS XRv 9000 26.1.1 on XR01, IOS XRd 26.1.1 on RR1, and IOS XE 17.15 (IOL) on the other routers.
:::
