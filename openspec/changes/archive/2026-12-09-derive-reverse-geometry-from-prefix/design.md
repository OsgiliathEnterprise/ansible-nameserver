# Design

## Context

See `proposal.md` — Why. The current state, in `tasks/facts.yml`:

```yaml
nameserver_reverse_octets: >-
  {{ nameserver_current_host_ip.split('.')[: nameserver_reverse_zone_prefix // 8][::-1] | join('.') }}
nameserver_ptr_record_name: >-
  {{ nameserver_current_host_ip.split('.')[nameserver_reverse_zone_prefix // 8 :][::-1] | join('.') }}
```

plus the same floor-division in `tasks/delete-outdated-ptr.yml` (on
`outdated_record_ip.stdout`), and the parallel `name_from_ip` expression
`{{ nameserver_current_host_ip | ansible.utils.ipsubnet(nameserver_reverse_zone_prefix) }}`
in `tasks/ipa_server.yml`, `tasks/ipa_dns_client.yml` and the debug task of
`tasks/facts.yml`.

Constraints:

- `8` is IPv4's bits-per-octet constant, not tunable; the only data-driven
  input is `nameserver_reverse_zone_prefix`. Any derivation must therefore
  express "how many leading octets does this prefix cover".
- The zone FreeIPA creates comes from `ipadnszone(name_from_ip=<cidr>)`, so the
  name the role writes PTR records under must be the octet-aligned reverse of
  that same network — the two expressions can only be kept consistent by
  construction, not by review.
- Probing `ansible.utils` 6.1.1 (ansible-core 2.19) for an `ipaddr`-only
  shortcut, for host `10.10.24.50`:

  | prefix | `ipsubnet(p)` | `ipsubnet(p) \| ipaddr('revdns')` | `ip \| ipaddr('revdns')` |
  |---|---|---|---|
  | 8 | `10.0.0.0/8` | `0.0.0.10.in-addr.arpa.` | `50.24.10.10.in-addr.arpa.` |
  | 16 | `10.10.0.0/16` | `0.0.10.10.in-addr.arpa.` | `50.24.10.10.in-addr.arpa.` |
  | 24 | `10.10.24.0/24` | `0.24.10.10.in-addr.arpa.` | `50.24.10.10.in-addr.arpa.` |
  | 20 | `10.10.16.0/20` | `0.16.10.10.in-addr.arpa.` | `50.24.10.10.in-addr.arpa.` |

  `ipaddr('revdns')` **ignores the prefix**: on a network it returns the
  four-octet reverse of the network address (`0.24.10.10.in-addr.arpa.`),
  which is not the zone name FreeIPA uses, and on a host it always returns the
  full `/32`-style name. So the filter can produce *a* reverse name but cannot
  tell where the zone ends and the record name begins — see D6.
- The monorepo convention (`ansible/roles/AGENTS.md`): every reusable derived
  value is a `set_fact` in `tasks/facts.yml`, referenced at all call sites; a
  Jinja expression is never copy-pasted.

## Goals / Non-Goals

**Goals:**

- Exactly one place in the role turns `nameserver_reverse_zone_prefix` into
  reverse geometry, and exactly one place builds the `name_from_ip` CIDR.
- Zone creation and PTR naming cannot drift for any accepted prefix.
- A prefix whose geometry would disagree with the created zone stops the play
  with an actionable message before any DNS module runs.
- Rendered values for prefixes 8/16/24 are byte-identical to today's.

**Non-Goals:**

- No support for sub-octet reverse zones (`/20`, `/26`, …). That would depend
  on how FreeIPA names delegated sub-octet zones and is out of scope.
- No IPv6. The geometry stays IPv4 (dotted octets, `8/16/24` accepted set);
  `ipaddr('revdns')` is the documented entry point if that changes (D6).
- No change to the forward-zone normalization, the trailing-dot PTR repair
  logic, or the stale-PTR query mechanism.
- No change to molecule topology or the testinfra oracles.

## Decisions

### D1 — One octet-count fact, `8` documented where it appears

`tasks/facts.yml` gains `nameserver_reverse_zone_octets` computed as
`nameserver_reverse_zone_prefix // 8`, with an adjacent comment stating that
`8` is the bits-per-octet constant of IPv4 and that the fact is "how many
leading octets the prefix covers" (24 -> 3). `nameserver_reverse_octets`,
`nameserver_ptr_record_name` and the stale-IP record name slice on that fact.

Alternative considered: keep the inline `// 8` and only rename — rejected, the
divergence risk is the duplication itself (the pattern the archived
`simplify-dns-name-normalization` change removed).

Alternative considered: derive the zone name from
`ipsubnet(prefix) | ipaddr('revdns')` — rejected, see the probe in Context;
it also cannot express the PTR record name.

### D2 — `nameserver_reverse_zone_cidr` fact for `name_from_ip`

The `ipsubnet` expression becomes a fact consumed by both `ipadnszone` tasks
(server and client) and the debug task, so the zone the role creates and the
zone name the record tasks use are read from the same source of truth.

The fact normalizes the address first —
`nameserver_current_host_ip | ansible.utils.ipaddr('address') | ansible.utils.ipsubnet(prefix)` —
because `ipsubnet` is documented (and measured) to change its return *type*
when the input is already a subnet of the requested size:

```text
'10.10.24.50'     | ipsubnet(24) -> '10.10.24.0/24'
'10.10.24.50/32'  | ipsubnet(24) -> '10.10.24.0/24'
'10.10.24.50/24'  | ipsubnet(24) -> 1          # int: "how many /24 fit"
```

`ipaddr('address')` collapses any `/mask` the host facts or an inventory
override might carry back to a bare address (verified for `/32` and `/24`
inputs), so `name_from_ip` is always a CIDR string and never the integer
subnet-count rank. Both the CIDR and the octet slices need that normalized
address, so it is a fact of its own, `nameserver_host_address`, set in the
geometry task and read by `nameserver_reverse_zone_cidr` and by both slices;
`ansible.utils.ipsubnet` then appears exactly once under `tasks/`.

The derivations are layered across separate `set_fact` tasks rather than
gathered into one: a `set_fact` resolves all of its own values before assigning
any of them, so a key cannot read a sibling key. Measured — consuming
`nameserver_reverse_octets` in the task that sets it fails with
`'nameserver_reverse_octets' is undefined`, which is why the octet prefix and
the zone network sit in a task between the geometry facts and the names that
consume them.

### D3 — Validation as the first task of `tasks/facts.yml`

An `ansible.builtin.assert` on the prefix:

```yaml
that:
  - (nameserver_reverse_zone_prefix | string) == (nameserver_reverse_zone_prefix | int | string)
  - nameserver_reverse_zone_prefix | int in [8, 16, 24]
fail_msg: >-
  nameserver_reverse_zone_prefix must be an octet boundary of an IPv4
  network (8, 16 or 24); got {{ nameserver_reverse_zone_prefix }}.
```

The string/int round-trip rejects non-numeric, boolean and fractional overrides
without relying on Python-only methods; the membership check rejects
non-octet-aligned and out-of-range values. It sits in `tasks/facts.yml`, not
`tasks/assert.yml`, because `assert.yml` is skipped by `skip_nameserver_assert`
(a gate for the NIC-facts asserts) and runs before the host IP is known — the
prefix check needs no gathered facts and must not be skippable (spec:
"Validation is not skippable").

Alternative considered: `assert.yml` — rejected for the skip reason. Alternative:
`ansible.builtin.validate_argument_spec`/`meta/argument_specs.yml` — would add a
new validation surface for one variable and does not run for the role's current
`include_role` consumers without touching `meta/`; noted as the place to grow
this if more variables need constraints.

### D4 — Stale-IP delete keeps its own IP source

`tasks/delete-outdated-ptr.yml` keeps deriving the record name from
`outdated_record_ip.stdout` (that is the point: the record may name an IP other
than the host's current one) but slices with
`nameserver_reverse_zone_octets` instead of its own `// 8`.

### D5 — Testinfra mirrors stay independent

`molecule/*/tests/test_server.py` keeps its own `prefix // 8` helpers
(`_zone_name`, `_ptr_name`) as an independent oracle for the role's derivation;
its comment already documents that `NAMESERVER_REVERSE_ZONE_PREFIX` must match
the role's variable.

### D6 — Why the octet arithmetic stays although `ipaddr` covers reverse DNS

`ansible.utils.ipaddr('revdns')` was evaluated as a replacement for the
`split('.')`/`[::-1]` geometry (the natural reading of the "use the filter"
suggestion). Measured, it is not simpler for this problem:

- It ignores the prefix (see the probe table in Context), so it can return
  `50.24.10.10.in-addr.arpa.` but never the zone/record split point.
- Using it for the names means reversing once with the filter and then slicing
  the **other** end of the label list —
  `(ip | ipaddr('revdns')).split('.')[:4]` then `[4 - octets:]` for the zone and
  `[: 4 - octets]` for the record — i.e. it keeps the `// 8`, adds a
  `[:4]`, and flips the reading order from "leading octets of the address" to
  "trailing labels of the reversed name". An equivalence harness over prefixes
  8/16/24 confirmed both formulations produce identical strings, and for `/20`
  they degrade identically (`10.10.in-addr.arpa.` / `50.24`), which shows the
  filter cannot rescue the non-octet case either: the split point is still
  `p // 8`.
- The current pair of slices is self-evidently complementary —
  `[:n][::-1]` and `[n:][::-1]` on the same list, one index — so the zone name
  and the record name cannot overlap or drop an octet.
- The `ipaddr` netmask/prefix queries cannot replace `// 8` either, and are
  actively misleading for these inputs: `24 | ipaddr('netmask')` returns
  `255.255.255.255` (the int is read as an address) and
  `'255.255.255.0' | ipaddr('prefix')` returns `32`, so counting `255` octets
  would be both longer and easier to get wrong than the documented constant.

What the filter family *does* buy, and is adopted: `ipsubnet(p)` for the
`name_from_ip` network (already the role's choice, kept in one fact) and
`ipaddr('address')` to harden its input (D2). `ipaddr('revdns')` becomes the
right tool if this role ever gains IPv6: it emits `ip6.arpa` nibble names,
which the dotted-octet slicing cannot. That is recorded as a non-goal here
rather than designed for now, since FreeIPA reverse zones, the `8/16/24`
accepted set and the molecule suite are all IPv4-shaped.

## Risks / Trade-offs

- [A previously "accepted" non-octet override now fails the play] → Intended:
  it never produced a consistent PTR record (proposal.md — Why). `README.md`
  and `defaults/main.yml` state the accepted values, and `fail_msg` names the
  variable and the values.
- [`/32` is rejected although `ipaddr('revdns')` could name such a zone] →
  `ipsubnet` itself raises `list index out of range` on a bare host address, so
  `/32` could never have converged; documenting 8/16/24 is truthful.
- [`ipsubnet` returns an integer (subnet-count rank) when its input already
  carries the configured prefix, silently corrupting `name_from_ip`] → D2
  normalizes with `ipaddr('address')` first; task 4.2 renders the fact for the
  bare, `/32` and `/24` forms of the host IP and requires the CIDR string each
  time.
- [Three extra `set_fact` evaluations on every host, including hosts in neither
  IPA group] → Negligible: pure Jinja over already-gathered facts, no module
  round-trip, and `changed_when`-free facts do not affect idempotence.
- [Facts set in one `set_fact` task consumed by a later task] → The octet fact
  is produced in its own task (or the normalization task) and consumed in the
  following task, never in the same `set_fact` mapping, so no intra-task
  evaluation-order dependency.

## Migration Plan

Additive refactor of internal facts plus a new precondition: existing inventories
using the default or an octet-aligned override need no change and converge to
the identical DNS end state. An inventory that overrode the prefix to a
non-octet value must move to `8`, `16` or `24` (or stop overriding). Rollback is
a revert of the touched task files; no state is persisted by the new facts.

## Open Questions

None.
