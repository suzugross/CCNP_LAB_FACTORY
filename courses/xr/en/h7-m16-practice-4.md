# M16 — Practice 4: origin validation

These are the tasks of lab **XRT-19**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

## M16 — IPv6 transition and origin validation

### Task M16-4
<p class="tolab"><a href="/_learn?id=XRT-19&amp;step=m16t4">Open in the lab workspace</a> — Read: <a href="h6-m16-rpki.html#s2-1">2.1 From the address holder to the router</a> · <a href="h6-m16-rpki.html#s2-2">2.2 The three states</a> · <a href="h6-m16-rpki.html#s3-1">3.1 The cache, the states and the best path</a></p>


Make PE1 check the origin of IPv4 routes.

- PE1 must use the RPKI cache on SRV (10.0.50.10, TCP port 8282). It must ask the cache for changes every **60** seconds, and must go on
  using the data for **300** seconds if the cache is lost.
- PE1 must not select any IPv4 route whose origin is invalid. The invalid routes must stay in the BGP table of PE1.
- Routes whose origin cannot be checked must continue to be used.
- After this, PE1 must reach 203.0.113.129 even though X2 advertises 203.0.113.128/25.

### Task M16-5
<p class="tolab"><a href="/_learn?id=XRT-19&amp;step=m16t5">Open in the lab workspace</a> — Read: <a href="h6-m16-rpki.html#s3-2">3.2 Dropping on receipt</a> · <a href="h6-m16-rpki.html#s3-3">3.3 Carrying the result over iBGP</a></p>


- PE1 must discard the IPv4 routes with invalid origin that it receives **from X2** when it receives them. Routes received from other
  neighbors must not be discarded.
- For the IPv4 routes from X2 whose origin cannot be checked, PE1 must prefer another path to the same destination when there is one.
  Use local preference **80**.
- CGN1 and XLAT1 do not connect to the RPKI cache. They must learn the result of the check that PE1 made, over iBGP, and show it in their
  own BGP tables.

### Task M16-6
<p class="tolab"><a href="/_learn?id=XRT-19&amp;step=m16t6">Open in the lab workspace</a> — Read: <a href="h6-m16-rpki.html#s3-1">3.1 The cache, the states and the best path</a> · <a href="h6-m16-rpki.html#s3-4">3.4 IPv6 and the router's own authorizations</a></p>


Your predecessor on PE1 tried to add origin validation for IPv6. IPv4 is being checked, but traffic to 2001:db8:f00:8000::1 (X1) is still
carried to X2, which advertises 2001:db8:f00:8000::/49.

- PE1 must reach 2001:db8:f00:8000::1.
- The route that carries the traffic to X2 must stay in the BGP table of PE1. It must not be selected.
- The checks for IPv4 and every route that is not involved must not change.
