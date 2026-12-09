# Proposal

## Why

The reverse-DNS geometry (which octets of the host IP form the reverse zone and
which form the PTR record name) is computed by dividing the configured CIDR
prefix by the bits-per-octet constant: `nameserver_reverse_zone_prefix // 8`.
That derivation is correct — it *is* the reverse information of
`nameserver_reverse_zone_prefix` (`24` -> 3 reversed octets `24.10.10`, the
zone name; the remaining octets `50`, the PTR name) — but it is copy-pasted as
inline Jinja at three call sites (`tasks/facts.yml` x2,
`tasks/delete-outdated-ptr.yml` x1) and the same is true of the
`name_from_ip` CIDR expression `ip | ansible.utils.ipsubnet(prefix)` (three
sites). Worse, the floor-division truncates silently: a `nameserver_reverse_zone_prefix: 20`
override yields zone `10.10.in-addr.arpa.` and PTR name `50.24`, which do not
match the zone `ipadnszone` creates from `name_from_ip=10.10.16.0/20`, so the
PTR tasks silently target a record FreeIPA never created. Duplicated
derivations are exactly the failure mode that let the original malformed-PTR
defect survive review (archived change
`2026-12-07-simplify-dns-name-normalization`).

## What Changes

- `tasks/facts.yml` owns the reverse geometry as named facts, derived from
  `nameserver_reverse_zone_prefix` and nothing else:
  - `nameserver_reverse_zone_octets` — the one place bits-per-octet (`8`)
    appears, documented as the prefix-to-octet conversion.
  - `nameserver_reverse_octets` / `nameserver_reverse_zone_name` and
    `nameserver_ptr_record_name` — computed from that fact.
  - `nameserver_reverse_zone_cidr` — the `ipsubnet(prefix)` network passed to
    `ipadnszone` as `name_from_ip`, normalized through
    `ansible.utils.ipaddr('address')` so a masked host IP cannot turn the value
    into `ipsubnet`'s subnet-count integer, so zone creation and zone/PTR
    naming come from a single expression.
- `tasks/ipa_server.yml`, `tasks/ipa_dns_client.yml` and
  `tasks/delete-outdated-ptr.yml` consume those facts instead of re-deriving
  them inline; the stale-IP delete keeps deriving the record name from
  `outdated_record_ip.stdout` but uses the shared octet fact.
- A new validation task in `tasks/facts.yml` fails the play with an actionable
  message when `nameserver_reverse_zone_prefix` is not an octet boundary
  (accepted: `8`, `16`, `24`), instead of producing zone/PTR names that
  disagree with the zone created from `name_from_ip`. It runs unconditionally
  (not behind `skip_nameserver_assert`, which gates hardware/network asserts).
- `README.md` and `defaults/main.yml` document that the prefix must be an
  octet boundary and that the geometry is derived from it.
- No new public variables, no molecule topology change, no task renames. For
  every prefix the role accepted before (`8`, `16`, `24`) the rendered zone
  name, PTR record name, PTR target and `name_from_ip` value are unchanged, so
  steady-state reconverge must stay all-changed=0.

## Capabilities

### New Capabilities

- `reverse-dns-geometry`: the role's reverse zone, PTR record name and
  `name_from_ip` network are a single derivation of
  `nameserver_reverse_zone_prefix`, and prefixes whose geometry cannot match
  the zone FreeIPA creates are rejected before any DNS task runs.

### Modified Capabilities

None. The existing `role-idempotence` requirements ("Targeted stale PTR
cleanup", "Feature coverage tests") already state that the reverse-zone size is
controlled by `nameserver_reverse_zone_prefix`; this change makes the
implementation satisfy that in one place and adds the validation that the
`reverse-dns-geometry` capability now owns. No existing requirement text
changes.

## Impact

- Files: `tasks/facts.yml`, `tasks/ipa_server.yml`, `tasks/ipa_dns_client.yml`,
  `tasks/delete-outdated-ptr.yml`, `defaults/main.yml`, `README.md`.
- Gates for this change (agreed): `uv tool run --python 3.13 --with tox tox -e
  lint` plus an offline Jinja check that renders the facts for prefixes
  8/16/24 and an invalid one. The molecule `parallels` cycle
  (`destroy → converge-monorepo → verify-monorepo → idempotence-monorepo`) is
  deferred and remains required before archive.
- No other role consumes these internal `nameserver_*` facts; they are role
  internals set in `tasks/facts.yml` per the monorepo derived-facts convention.
