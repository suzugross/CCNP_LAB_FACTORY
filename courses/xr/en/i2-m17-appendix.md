# M17 — Appendix

This appendix collects what the main page leaves out: what was tried on this equipment and what was only read, two
outputs from before the origin check, what happens when the RPKI cache goes away, SLURM and ASPA in a few sentences,
and the places where the documents disagree with each other or with the device.

## 1. What was tried, and what was only read

Some parts of this unit exist on the board only as text. The table separates the two kinds of evidence. "Refused"
means that the router answered `% Invalid input detected`.

| Part | Tried | Only read |
|---|---|---|
| BGPsec | `bgpsec` and `bgp bgpsec` under `router bgp`, on IOS XRd 26.1.1 and IOS XE 17.15 (IOL): refused. The Catalyst 8000V and other places in the configuration were not tried | RFC 8205 and its companions. No description of it was found in the Cisco documents searched |
| `match rpki` on IOS XE | Nothing | The IOS XE guide |

A refusal says that this image does not take this command. It does not say that the feature is unsupported, and "not
found" says that a search ended, not that a document does not exist. Where a page has only one of the two to offer, it
says which one.

## 2. Two outputs from before the check

The [RPKI page](i0-m17-rpki.html) describes two situations in words. These are the outputs. In the first, PE1 has no
origin validation for IPv4, and X2's 203.0.113.128/25 is the best path (excerpt).

```console
RP/0/RP0/CPU0:PE1#ping 203.0.113.129 count 5
...
.....
Success rate is 0 percent (0/5)
RP/0/RP0/CPU0:PE1#show route ipv4 203.0.113.129
...
Routing entry for 203.0.113.128/25
  Known via "bgp 65000", distance 20, metric 0
  Tag 65020, type external
...
    10.0.102.2, from 10.0.102.2, BGP external
...
```

The longest match sends the ping to X2, and nothing comes back. The right route, to X1, is in the same table and
shorter.

The second is the order of the two iBGP lines on IOS XE. `announce rpki state` without `send-community extended` is
refused, and the running configuration afterwards has no line with it.

```console
XLAT1(config-router-af)#neighbor 10.255.0.1 announce rpki state
% Configure send-community extended on the same neighbor or template first
```

## 3. When the cache goes away

RFC 8210 gives the cache three numbers to tell the router, in the End of Data PDU. The countdown of the first and the
last starts when that PDU arrives.

| Timer | What it says | Range | Recommended default |
|---|---|---|---|
| Refresh | When to ask the cache again | 1 to 86,400 s | 3,600 s |
| Retry | How long to wait before repeating a failed query | 1 to 7,200 s | 600 s |
| Expire | How long the data may be used without a successful query. The router must not keep it longer | 600 to 172,800 s | 7,200 s |

The cache here starts with the recommended values.

```console
time="2026-11-30T12:53:43Z" level=info msg="StayRTR Server started (sessionID:39600, refresh:3600, retry:600, expire:7200)"
```

IOS XR shows values of its own: a refresh time, a response time and a purge time (the last one is how long the VRPs
stay after the cache has gone). `refresh-time 30` was configured, and the other two were not. The refresh time of IOS
XE is in [section 3.3 of the RPKI page](i0-m17-rpki.html#s3-3).

```console
RP/0/RP0/CPU0:PE1#show bgp rpki server 10.0.50.10
...
  Refresh  time: 30 seconds
  Response time: 30 seconds
  Purge time:     60 seconds
...
```

With the cache stopped, 192.0.2.192/26 on PE1 was still `invalid` at 40 seconds and `not-found` at 75, which agrees
with the purge time of 60 seconds. IOS XE still held all three VRPs at 110 seconds and held none at 200 seconds; the
moment in between is not known. Neither one waited for 7,200 seconds, and the RFC's limit is a limit on how long the
data may be kept, so it was not broken. The data stopped counting at two different moments, and neither router made a
speech about it.

RFC 8210 also lets a router have several caches, in an order of preference. A router that loses one should keep its
data until it has a full set from another, and must not treat data differently by source when it validates.

## 4. SLURM and ASPA

- **SLURM** (RFC 8416) is a file of local exceptions for the validator. It filters validated statements out and adds
  local ones, before the result goes to the routers over RTR. The exceptions are kept in one place, where all the
  routers see them and where they have a file name.
- **ASPA** is another signed object in RPKI: an AS lists the ASes that are its providers. It is in IETF drafts, not an
  RFC ([section 4.3 of the RPKI page](i0-m17-rpki.html#s4-3)).

## 5. Where the documents disagree

The documents speak for themselves here, and against each other. On the first point, the pages follow the device. The
others are not used as grounds for right and wrong answers.

- **The default of origin validation in IOS XE.** The configuration guide and the command reference each contain both
  statements. The guide says that an invalid prefix, by default, is not advertised to any peer and "will not be
  flagged as a bestpath", and at the `allow-invalid` option that using an invalid prefix as the best path "is the
  default behavior". The command reference says in its usage guidelines that an invalid prefix "will never be
  installed in the routing table", and gives "Invalid prefixes are allowed to be used as the best path" as the command
  default of `bgp bestpath prefix-validate`. On IOS XE 17.15, the invalid route had no best path.
- **Origin validation on ASR 9000.** One place in the guide says that it is on by default, another that it is off by
  default from 6.5.1. IOS XRd 26.1.1 starts with it off.
- **Routes from iBGP on IOS XR.** RFC 8481 says that a router must evaluate the routes of every source, iBGP included,
  unless it is configured otherwise. The white paper on IOS XR says that iBGP routes are not validated, and are
  not-found without the extended community. PE1 showed no letter for them until CGN1 sent a state.
- **Where `signal ibgp` goes.** The white paper has `bgp origin-as validation signal ibgp` under the address family.
  PE1 took it directly under `router bgp`.

:::note
Section 1 summarizes what the main page says about its sources. The refusals come from the logs of tests on boards like
the one of unit M16. Section 2 was taken on the board of unit M16, before the tasks of origin validation (IOS XRd 26.1.1
and Catalyst 8000V 17.15.1a; the core and the upstreams are configured as in this lab); the time stamps are left out,
and the prompt and the command are joined on one line. Section 3 follows RFC 8210 (sections 6 and 10). The output and
the times are from a second board (IOS XRd 26.1.1, IOS XE 17.15 (IOL) and StayRTR 0.6.4), on which the cache was
stopped and both routers, each with its own session, were read at 5, 40, 75, 110, 200 and 320 seconds. The exact
moment at which either system drops its data was not measured. Section 4 follows RFC 8416 and the IETF Datatracker on
30 November 2026. Section 5: "BGP—Origin AS Validation" (IOS XE 16), Cisco IOS IP Routing: BGP Command Reference
(`bgp bestpath prefix-validate`); Routing Configuration Guide for Cisco ASR 9000, IOS XR 7.10.x, "Implementing BGP";
white paper "BGP RPKI with XR7 on Cisco 8000" (IOS XR 7.3.1); RFC 8481 (section 4). All read in November 2026.
:::
