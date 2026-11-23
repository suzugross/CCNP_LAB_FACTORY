# M12 — Summary: the QoS parts and how they fit

This page puts the QoS parts from the pages on marking and on policing and shaping back into one picture. The key points
of uRPF, infrastructure ACLs and RTBH are in section 2.5 of the page *Protecting the data plane*.

## 1. The picture

The circled numbers are the order in which a packet meets the QoS parts inside one router (① and ② on the input; ③, ④
and ⑤ on the output). Looking up the route and choosing the exit is not part of QoS.

```mermaid
flowchart TD
  A([A packet arrives]) --> S1
  subgraph SIN["Input interface (service-policy input)"]
    S1["① Sort into a class<br/>class-map"] --> S2["② Mark and measure<br/>set / police — nothing waits"]
  end
  S2 --> R["Route lookup: choose the exit<br/>(not part of QoS)"]
  R --> S3
  subgraph SOUT["Output interface (service-policy output)"]
    S3["③ Sort again, by the marks<br/>class-map"] --> Q1["④ Priority queue<br/>(voice)"]
    S3 --> Q2["④ Queue for the rest<br/>(class-default)"]
    Q1 --> S5["⑤ Send: the scheduler picks a queue,<br/>the shaper sets the pace"]
    Q2 --> S5
  end
  S5 --> W([The wire. The next router starts again at ①])
```

- ① **Sort (input)**: the classes are checked from the top, and the packet joins the first whose conditions it meets. A packet that meets none joins `class-default`.
- ② **Mark and measure (input)**: the DSCP or EXP is written, and a qos-group is attached inside the router. A policer measures the rate and deals with the excess at once.
- ③ **Sort again (output)**: the output policy sorts with its own classes. It sees only the marks.
- ④ **Queue (output)**: each class given a queuing action has its own queue.
- ⑤ **Send (output)**: the scheduler picks the queue that sends next, and a shaper holds the whole exit to a set rate.

The packet goes onto the wire carrying its marks, and the next router starts again at ①.

The jobs are shared out between the routers, as DiffServ intends (page *Marking and the MPLS QoS models*, section
1.3): the edge sorts and marks, the core only reads the marks, and the exits queue.

| Where | Jobs | Tasks |
|---|---|---|
| XR01, input from site 1 | ① sort (voice, business data, the rest); ② mark the EXP and the DSCP, police the business data | M12-1, M12-2 |
| P1, input from XR01 | ① sort by the EXP only, and count (`COUNT-EXP`, fixed) | — |
| XR01, input from P1 | ① sort by the EXP; ② carry it on as a qos-group | M12-3 |
| XR01, output to site 1 | ③ sort by the qos-group, and mark the DSCP; ④ queue (voice first); ⑤ shape the exit | M12-3 |
| CE1 and CE2, input | ① sort by the DSCP, and count (`COUNT-DSCP`, fixed) | — |

## 2. Three questions

**How does a class differ from a queue?** A class is a group of packets, a queue is a line at the exit, and the scheduler picks the line that sends next. A class becomes a queue only where the policy gives it a queuing action. The input and output policies of a router are linked only by the marks: the DSCP and EXP in the packet, and the qos-group inside the router.

**What do the parent and the child each do?** The parent decides how much; the child decides in what order. Queues act only when the exit is busy, so a parent shaper makes the router's own exit the busy place, and the child can then decide the order.

**How does a policer differ from a shaper?** A policer deals with the excess at once and adds no delay; a shaper makes the excess wait. The table that also shows where each one goes is in section 2.3 of the page *Policing and shaping*.

## 3. Words and parts

An airport check-in works much the same way, and the right-hand column uses it as a picture.

| Word | What it does | At an airport check-in |
|---|---|---|
| Class (`class-map`) | A name for a group of packets, with the conditions for joining it | The fare class on a boarding pass |
| `class-default` | Every packet that matched no other class | Passengers with no class on the pass |
| Mark (DSCP, EXP) | Carries the group to the **next router** | The class printed on the pass |
| qos-group | Carries the group from the input to the output **of the same router**; never on the wire | A wristband that is only valid inside this terminal |
| Policy (`policy-map`) | What to do for each class | The rules for each fare class |
| `service-policy` | Which interface, and which direction, a policy applies to | Which gate the rules are posted at |
| Queue | A line of packets waiting at the exit, one per class | The line in front of each check-in desk |
| Scheduler | Picks the queue that sends next | The agent who calls the next passenger from one of the lines |
| Policer (`police`) | Measures the rate and deals with the excess at once; nothing waits | Counting people at the entrance, and downgrading or turning away those over the limit |
| Shaper (`shape`) | Holds the exit to a rate; the excess waits in the queue | The desks handle only so many passengers a minute |
| WRED (`random-detect`) | Drops a few packets at random once a queue starts to grow | Asking a few people to take a later flight as a line starts to grow |

## 4. Easy to mix up

- **Give the parent only `class-default`**: the classes go in the child, under the parent's `class-default`. A
  packet that matches another class in the parent never passes through the child and never enters the priority queue.
  The commit goes through, so the mistake is easy to miss (page *Policing and shaping*, section 2.5).
- **An output class cannot read an input class**: what the output needs to know has to be carried as a mark. A
  qos-group is set on the input and read on the output, never the other way round (page *Marking and the MPLS QoS
  models*, section 3.5).
- **The priority queue needs a cap**: without a policer, it could take the whole exit and leave no turn for the other
  queues (page *Policing and shaping*, section 2.4).

## 5. Where each part is configured

The configuration examples are on each page; this table shows only where each job is written.

| Job | Where it is written |
|---|---|
| Sort | `class-map` (`match …`), and the order of the classes in the `policy-map` |
| Mark | `set dscp`, `set mpls experimental …`, `set qos-group` in a class |
| Measure | `police` in a class |
| Queue | `priority level 1`, `bandwidth remaining`, `queue-limit` in a class of the output policy |
| Send | The scheduler follows the queuing actions; `shape average` in the parent's `class-default` sets the pace |
| Apply | `service-policy input` or `output` on an interface |

The whole input policy is in section 3.1 of the page *Policing and shaping*. The output policy is followed here with the
numbers of the figure in section 1. The output on XR01 to site 1 shapes the whole exit to 100 kbps, and within it sends voice first.

The figure follows the voice and the data of the test in section 2.5 of the page *Policing and shaping* through the exit
to site 1 (the "section 2.5" inside the figure is that section). Rest the pointer on a number (or tap it on a phone) to
see the configuration for that job.

:::walk
rows:
  - {node: P1, say: ["~Voice (EF) and a stream of 1000-byte data for site 1 arrive"]}
  - {wire: "[[IP EF]] [[IP data]] [[IP data]] [[IP data]]"}
  - panel: XR01
    sub: exit to site 1 (Gi0/0/0/1 output)
    items:
      - ref: 3
        head: "**Sort again** with the classes of the child `CE-OUT-CHILD`"
        say: ["The input's classes are not visible here, only the marks (DSCP, EXP, qos-group)"]
        match:
          - ["class VOICE  match dscp ef", true, "EF matches"]
          - ["class class-default", true, "the data matches"]
      - ref: 4
        head: "**Queue** a queue per class"
        then:
          - "[[IP EF]] priority queue (`priority level 1`): always sent first; capped at 32 kbps"
          - "[[IP data]] [[IP data]] queue for the rest (`queue-limit 20 packets`): tail drop when full"
      - ref: 5
        head: "**Send** the parent `CE-OUT`: `shape average 100 kbps`"
        say: ["The scheduler takes the priority queue first; the shaper keeps the exit at 100 kbps"]
  - {wire: "[[IP EF]] [[IP data]] _100 kbps in all"}
  - {node: CE1, kind: host, say: ["~Site 1"]}
  - aside: "An example result (the test in section 2.5, about 25 seconds)"
    say:
      - "~Voice, 50 packets: 47 sent; the policer dropped the 3 above 32 kbps; none tail-dropped"
      - "~Data, 12533 packets: 242 sent; 12291 tail-dropped in the queue for the rest"
:::

:::config fold XR01 — shape the exit to site 1 and send voice first
policy-map CE-OUT-CHILD                       ## the child: the order within the parent's rate
 class VOICE                                  ## ③ sort again, with the output's own classes
  priority level 1                            ## ④ the priority queue: sent first whenever it holds a packet
  police rate 32 kbps                         ## a cap, so that the priority queue cannot take the whole exit
  !
 !
 class class-default
  queue-limit 20 packets                      ## ④ the queue for the rest: at most 20 packets wait
 !
 end-policy-map
!
policy-map CE-OUT                             ## the parent: how much. class-default only
 class class-default
  shape average 100 kbps                      ## ⑤ the whole exit at 100 kbps; the excess waits
  service-policy CE-OUT-CHILD                 ## the child decides the order (no input/output keyword)
 !
 end-policy-map
!
interface GigabitEthernet0/0/0/1
 service-policy output CE-OUT                 ## apply it to the output
:::

:::note
The output in this unit was taken on IOS XRv 9000 26.1.1 (XR01), IOS XRd 26.1.1 (RR1) and IOS XE 17.15 on IOL (the
other routers). Sources: RFC 2475 (section 2). The ASR 9000 Modular QoS Configuration Guide (IOS XR 24.x: hierarchical policies, the
priority queue and its policer, the directions of qos-group), checked in November 2026. The pings and counts of
sections 2.4 and 2.5 of the page *Policing and shaping*, the `show qos interface` output and the counter delay were measured on the PoC board (the same
shape as XRT-14). The sources of the other output and measurements are on each page.
:::
