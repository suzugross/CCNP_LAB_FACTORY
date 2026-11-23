# M13 — Automation and assurance

This unit is about managing routers from a program instead of by hand, and about watching what the network does. The
lab is XRT-15. SRV01 is the network management station (NMS), and it manages two routers: XR01 (IOS XRd) and PE2
(Catalyst 8000V, IOS XE).

Automation brings in many words at once: YANG, NETCONF, gNMI, telemetry, dial-out, TLS. What happens on this board,
though, is only seven lines between SRV01 and the routers. Each arrow points from the side that starts the connection
to the side that listens.

```mermaid
flowchart LR
  subgraph IN["SRV01 calls"]
    c1["ncclient"]
    c2["Python requests"]
    c3["gnmic"]
    c4["snmpget, snmpwalk"]
  end
  subgraph DEV["The routers"]
    s1["XR01: NETCONF"]
    s2["PE2: RESTCONF"]
    s3["XR01: gNMI"]
    s4["XR01: SNMP agent"]
    o1["XR01: telemetry"]
    o2["PE2: flows"]
    o3["XR01: SNMP traps"]
  end
  subgraph OUT["SRV01 listens"]
    r1["telegraf"]
    r2["nfcapd"]
    r3["snmptrapd"]
  end
  c1 -->|"configure"| s1
  c2 -->|"configure"| s2
  c3 -->|"read state"| s3
  c4 -->|"read state"| s4
  c4 ~~~ o1
  c4 ~~~ o2
  c4 ~~~ o3
  o1 -->|"send state"| r1
  o2 -->|"send flows"| r2
  o3 -->|"report events"| r3
```

On every line, three things are worth looking at: who calls, what the line is for, and whether it is locked. The NMS
team needs four things from XR01 and PE2.

- **Change the configuration the same way every time.** With hundreds of routers, and a change that must go into them in exactly the same way, a person cannot do it by hand.
  → [Configuring through models](e0-m13-netconf-yang.html)
- **Know the state without missing anything.** Is the core link up, and how many packets has it carried in the last ten seconds? Someone who looks at a screen every few minutes misses what happened in between.
  → [Certificates and TLS from the ground up](e15-m13-certificates.html), [Streaming state](e2-m13-gnmi-telemetry.html)
- **Know who sends what.** Which of customer A's hosts talk to whom through PE2, and how much. An interface counter says how much, but not who.
  → [Counting flows and polling](e4-m13-flow-snmp.html)
- **Hear at once when something happens.** A link goes down, for example, and the news should not wait for the next look.
  → [Counting flows and polling](e4-m13-flow-snmp.html)

The next pages deal with them in order. The six lab tasks come two at a time, after three of those pages. A page that
puts the parts side by side comes at the end.

:::note
The lab runs IOS XRd 26.1.1 on XR01, IOS XE 17.15.1a on a Catalyst 8000V on PE2, and Ubuntu 24.04 on SRV01.
:::
