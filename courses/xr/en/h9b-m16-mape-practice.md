# M16 add-on — Practice: MAP-E from home

These are the tasks of lab **XRT-20**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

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
