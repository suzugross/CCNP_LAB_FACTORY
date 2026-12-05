# XR Track 20 — MAP-E, IPv4 over IPv6 as seen from home

This lab is the practice part of the M16 add-on **MAP-E: IPv4 over IPv6 at home**. It follows the M16 page "Sharing addresses:
MAP-T, MAP-E and DS-Lite". Read the add-on pages, then work through the tasks here in order.

## Ground rules

- You configure **CE1** (Catalyst 8000V, IOS XE), the router of home 1.
- BR1 is the service provider's router and border relay. H1 and SRV are a PC in home 1 and a web server on the internet. CE2 is the
  router of home 2, the neighbor. Do not change them, and do not change anything that a task does not ask for.
- The tasks do not give example commands. Each task describes the behavior that is required.
- The **Tasks** tab has a **Check** button for each task. It reads the current state of the devices and, for some tasks, runs a test.
  Leave configuration mode before you press it. The tests are as follows.
  - M16E-1: pings from BR1.
  - M16E-2: downloads a file from SRV on H1 (and on the PC behind CE2), and reads the log of the web server.
  - M16E-3: uploads a file from H1 to SRV.
- Hints open one level at a time (keyword → where to look → command). Opened hints are recorded.
- Each task also has a **How to verify** button. It is an example of checking in this order: is it in → send and count → look where
  it arrives → did anything else break. You can open it at any time and it is not recorded. Try checking by hand before you press
  Check.
- **Start over** in the **Tasks** tab puts CE1 back to the state right after the lab was built.
- CE1 and BR1 run **Catalyst 8000V** 17.15. H1, CE2 and SRV are Ubuntu servers.

## Topology

| Link | Ends | IPv4 | IPv6 |
|---|---|---|---|
| ACCESS-1 | CE1 GigabitEthernet1 ─ BR1 GigabitEthernet1 | — | 2001:db8:40c8:1200::/64 (BR1 ::1, CE1 ::2) |
| HOME-1 | CE1 GigabitEthernet2 ─ H1 ens3 | 192.168.1.0/24 (CE1 .1, H1 .10) | 2001:db8:40c8:1201::/64 (CE1 ::1, H1 ::10) |
| ACCESS-2 | BR1 GigabitEthernet2 ─ CE2 ens3 | — | 2001:db8:40c8:1300::/64 (BR1 ::1, CE2 ::2) |
| INTERNET | BR1 GigabitEthernet3 ─ SRV ens3 | 203.0.113.0/24 (BR1 .254, SRV .1) | 2001:db8:f00::/64 (BR1 ::fe, SRV ::1) |

| Device | Role | Software |
|---|---|---|
| CE1 | The router of home 1. **You configure it.** It has IPv6 on both sides and IPv4 only on the home side | Catalyst 8000V 17.15 |
| BR1 | The provider's IPv6 router and MAP-E border relay. It delegated 2001:db8:40c8:1200::/56 to home 1 and 2001:db8:40c8:1300::/56 to home 2 | Catalyst 8000V 17.15 |
| H1 | A PC in home 1 | Ubuntu 24.04 |
| CE2 | The router of home 2, already working with MAP-E. A PC in home 2 (192.168.2.10) is behind it | Ubuntu 24.04 |
| SRV | A web server on the internet, on port 80 over IPv4 and IPv6: `small.txt` and `big.bin` (1 MiB) to download, and `/upload`, which accepts an HTTP PUT and answers with the number of bytes it received | Ubuntu 24.04 |

- The provider gives every home the same MAP-E rule: rule IPv6 prefix **2001:db8:4000::/40**, rule IPv4 prefix **198.51.100.0/24**,
  EA-bit length **16**, PSID offset **4** bits, and border relay **2001:db8:ff::1**. The interface identifier of a customer edge follows
  RFC 7597.
- Native IPv6 already works between the homes and SRV.

## M16 — MAP-E

### Task M16E-1

Find the MAP-E values of home 1, and make CE1 reachable at its MAP address.

- CE1 must answer on GigabitEthernet1 at the MAP IPv6 address of home 1, in addition to 2001:db8:40c8:1200::2.
- Note the shared IPv4 address, the PSID and the ports of home 1. The next tasks use them.

### Task M16E-2

Make CE1 a MAP-E customer edge, so that the PCs of home 1 reach IPv4 destinations.

- H1 must reach SRV (203.0.113.1, port 80) over IPv4. SRV must see the shared IPv4 address of home 1 and a port of home 1.
- IPv6 traffic between home 1 and SRV must not go through the tunnel.
- Home 2 must keep working.

### Task M16E-3

Downloads from SRV to H1 over IPv4 work, but large uploads do not. H1 must be able to upload a file of 1 MiB to
`http://203.0.113.1/upload` over IPv4, to the end. Do not change H1 or SRV.
