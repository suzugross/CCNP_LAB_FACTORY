# M16 — Practice 3: the MAP-T border relay

These are the tasks of lab **XRT-19**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

## M16 — IPv6 transition and origin validation

### Task M16-3
<p class="tolab"><a href="/_learn?id=XRT-19&amp;step=m16t3">Open in the lab workspace</a> — Read: <a href="h4-m16-map-t.html#s2-1">2.1 Out and back, with nothing to look up</a> · <a href="h4-m16-map-t.html#s2-2">2.2 The arithmetic</a> · <a href="h4-m16-map-t.html#s3-1">3.1 The border relay</a></p>


Make XLAT1 the border relay (BR) of a MAP-T domain, so that IPv4 packets for 198.51.100.96/28 reach the customer edges.

- **8** customer edges share each IPv4 address of 198.51.100.96/28. Every customer edge gets the same number of ports, and ports below 1024
  are not used.
- The customer edge on CE6 has the IPv4 address 198.51.100.101 and **port set identifier (PSID) 3**. Its end-user IPv6 prefix is
  2001:db8:200:2b::/64, and the customer edges follow the addressing of RFC 7597.
- The IPv6 prefix that XLAT1 uses for destinations outside the domain is 2001:db8:4646::/64.
- A TCP connection from X1 to port 5510 of 198.51.100.101 must arrive at the MAP address of this customer edge.
- Connections to the ports of other customer edges must not arrive at that address. They must leave for the other end-user prefixes.
