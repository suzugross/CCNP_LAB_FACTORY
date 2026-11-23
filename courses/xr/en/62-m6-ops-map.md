# M6 supplement — BGP operations

M6 covered how BGP is put together. This supplement is about running it: how to be ready when something breaks, and
when something unwanted arrives from outside.

The lab is XRT-17. A provider, AS 65000, carries packets from a customer, CE1, to a destination T in another AS,
AS 65100. There are two exits to AS 65100, PE2 and PE3, and traffic normally leaves through PE2.

:::topo
nodes:
  CE1: [0, 1]
  PE1: {at: [1.5, 1], label: "PE1 (ingress)"}
  P1: [3.15, 1]
  RR1: {at: [3.15, 2.4], label: "RR1 (route reflector)"}
  PE2: {at: [4.65, 0], label: "PE2 (primary exit)"}
  PE3: {at: [4.65, 2], label: "PE3 (backup exit)"}
  X1: [6.25, 0]
  X2: [6.25, 2]
  T: {at: [7.45, 1], kind: host, label: "T"}
links:
  - {a: CE1, b: PE1}
  - {a: PE1, b: P1}
  - {a: P1, b: PE2}
  - {a: P1, b: PE3}
  - {a: P1, b: RR1}
  - {a: PE2, b: X1}
  - {a: PE3, b: X2}
  - {a: X1, b: T}
  - {a: X2, b: T}
  - {a: X1, b: X2}
frames:
  - {label: "AS 65001", nodes: [CE1]}
  - {label: "AS 65000", nodes: [PE1, P1, RR1, PE2, PE3]}
  - {label: "AS 65100", nodes: [X1, X2, T]}
:::


This board has three problems.

- **When PE2 fails, traffic stops for about 3 seconds.** There is a backup exit, PE3, and only PE3 knows the way to it.
  → [Handing out a backup path](63-m6-add-path-pic.html)
- **The sessions with the outside are unprotected.** Nothing checks that an arriving packet really came from the neighbor.
  → [Protecting the session](65-m6-protect-session.html)
- **Nothing limits the routes accepted.** If a customer misconfigures its router and sends a flood of routes, they are all accepted.
  → [Not taking too much](67-m6-limit-damp-agg.html)

The next pages deal with them one at a time, each followed by lab tasks. A page that puts the parts side by side comes
at the end.

:::note
The lab runs IOS XRv 9000 26.1.1 on PE1; IOS XRd 26.1.1 on PE2, PE3, P1 and RR1; and IOS XE 17.15 (IOL) on CE1, X1, X2 and T.
How the gaps were measured is in the sources of the page "Handing out a backup path".
:::
