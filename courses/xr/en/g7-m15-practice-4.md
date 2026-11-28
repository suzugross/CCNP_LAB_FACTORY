# M15 — Practice 4: Fast Reroute

These are the tasks of lab **XRT-18**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

## M15 — Traffic engineering

### Task M15-5
<p class="tolab"><a href="/_learn?id=XRT-18&amp;step=m15t5">Open in the lab workspace</a> — Read: <a href="g2-m15-rsvp-tunnel.html#s2-8">2.8 Static routes: one destination at a time</a> · <a href="g6-m15-frr.html#s2-1">2.1 PLR and MP</a> · <a href="g6-m15-frr.html#s2-2">2.2 NHOP and NNHOP: what is being protected</a> · <a href="g6-m15-frr.html#s2-4">2.4 The labels, hop by hop: link protection</a> · <a href="g6-m15-frr.html#s2-5">2.5 The labels for node protection: the next-next hop's label</a> · <a href="g6-m15-frr.html#s3-1">3.1 The FRR configuration</a> · <a href="g6-m15-frr.html#s3-3">3.3 Reading the output</a></p>


A premium service at 172.17.2.0/24 behind CE2 needs protection against failures in the core.

- Create **tunnel-te30** on PE1 toward PE2. It reserves **30 Mbps** and uses the path PE1 → P1 → P2 → PE2, with every hop specified
  strictly. It must request Fast Reroute with **node protection**.
- On PE1, send the traffic to 172.17.2.0/24 into tunnel-te30. Do not advertise this route.
- **P1** must protect tunnel-te30 against a failure of the **link from P1 to P2**, with a backup tunnel to P2 through P3 and P4.
- **PE1** must protect tunnel-te30 against a failure of the **node P1**, with a backup tunnel to P2 through P3 and P4.
- Backup tunnels reserve no bandwidth.
