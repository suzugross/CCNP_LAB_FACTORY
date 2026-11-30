# M16 — Practice 2: NAT64 and DNS64

These are the tasks of lab **XRT-19**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

## M16 — IPv6 transition and origin validation

### Task M16-2
<p class="tolab"><a href="/_learn?id=XRT-19&amp;step=m16t2">Open in the lab workspace</a> — Read: <a href="h2-m16-nat64.html#s2-1">2.1 From a name to a packet</a> · <a href="h2-m16-nat64.html#s2-2">2.2 The table: why only the IPv6 side starts a session</a> · <a href="h2-m16-nat64.html#s3-1">3.1 NAT64 on XLAT1, DNS64 on SRV</a></p>


The subscribers of access segment B have IPv6 only. Let V6H reach IPv4 servers by name.

- V6H must reach `www.lab.example`, whose only address is the IPv4 address 203.0.113.1.
- Translate only the traffic of V6H, to the IPv4 addresses 198.51.100.81 to 198.51.100.94. CE6 is on the same segment, and its traffic
  must not be translated.
- Use the same IPv6 prefix for IPv4 addresses that the DNS64 service on SRV uses.
- The IPv4 addresses must be reachable from the upstreams.
