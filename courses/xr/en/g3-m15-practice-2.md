# M15 — Practice 2: tunnels and autoroute

These are the tasks of lab **XRT-18**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

## M15 — Traffic engineering

### Task M15-2
<p class="tolab"><a href="/_learn?id=XRT-18&amp;step=m15t2">Open in the lab workspace</a> — Read: <a href="g2-m15-rsvp-tunnel.html#s2-1">2.1 A TE tunnel is a one-way LSP</a> · <a href="g2-m15-rsvp-tunnel.html#s2-6">2.6 A tunnel that is up carries nothing</a> · <a href="g2-m15-rsvp-tunnel.html#s2-7">2.7 autoroute announce: a shortcut only the headend knows</a> · <a href="g2-m15-rsvp-tunnel.html#s2-9">2.9 Forwarding adjacency: making the tunnel an IGP link</a> · <a href="g2-m15-rsvp-tunnel.html#s3-1">3.1 The tunnel and autoroute</a> · <a href="g2-m15-rsvp-tunnel.html#s3-4">3.4 Reading the output</a></p>


Carry the traffic between CE1 and CE2 in TE tunnels.

- Create **tunnel-te10** on PE1 toward PE2 and **tunnel-te10** on PE2 toward PE1. Each one reserves **20 Mbps** and uses a dynamically
  calculated path.
- Traffic between 172.16.1.0/24 and 172.16.2.0/24 must use these tunnels in both directions, without static routes.
- The other routers must not learn the tunnels as links in IS-IS.
