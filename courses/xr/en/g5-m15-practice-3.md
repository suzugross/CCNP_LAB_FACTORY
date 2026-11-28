# M15 — Practice 3: constraints, priority and reoptimization

These are the tasks of lab **XRT-18**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

## M15 — Traffic engineering

### Task M15-3
<p class="tolab"><a href="/_learn?id=XRT-18&amp;step=m15t3">Open in the lab workspace</a> — Read: <a href="g4-m15-constraints.html#s2-1">2.1 Explicit paths and the order of path options</a> · <a href="g4-m15-constraints.html#s2-3">2.3 Affinity: link colors and the mask</a> · <a href="g4-m15-constraints.html#s3-1">3.1 The configuration</a> · <a href="g4-m15-constraints.html#s3-3">3.3 Reading the output</a></p>


- tunnel-te10 **on PE1** must use the path PE1 → P3 → P4 → PE2, with every hop specified strictly. If this path is not available, the
  tunnel must come up on a dynamically calculated path instead.
- The link **from P1 to P2** is being kept free for maintenance. Mark this direction of the link with an attribute value. You may choose the value.
- Create **tunnel-te20** on PE1 toward PE2. It reserves **30 Mbps**, uses a dynamically calculated path and must not cross a link that
  carries this mark. It is not used for customer traffic yet.
- Tunnels that do not ask to avoid the mark must still be able to use the link from P1 to P2.

### Task M15-4
<p class="tolab"><a href="/_learn?id=XRT-18&amp;step=m15t4">Open in the lab workspace</a> — Read: <a href="g4-m15-constraints.html#s2-2">2.2 Bandwidth: a link without room is removed whole</a> · <a href="g4-m15-constraints.html#s2-5">2.5 Setup and hold priority, and preemption</a> · <a href="g4-m15-constraints.html#s2-6">2.6 Reoptimization and make-before-break</a> · <a href="g4-m15-constraints.html#s3-1">3.1 The configuration</a> · <a href="g4-m15-constraints.html#s3-3">3.3 Reading the output</a></p>


Two more tunnels from PE1 to PE2 compete for the path through P1 and P2. Neither is used for customer traffic yet, and both use
dynamically calculated paths.

- **tunnel-te50** reserves **120 Mbps** and keeps the default priorities.
- **tunnel-te40** reserves **100 Mbps**. It must get the path through P1 and P2 even when tunnel-te50 is already there. Use **4** for both
  its setup priority and its hold priority.
- When both are up, tunnel-te40 must be on PE1 → P1 → P2 → PE2, and tunnel-te50 must be on PE1 → P3 → P4 → PE2.
- PE1 must look for better paths for its tunnels every **300 seconds**.
