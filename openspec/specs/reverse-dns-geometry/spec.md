# reverse-dns-geometry Specification

## Purpose

Governs how the `tcharl.ansible_nameserver` role turns `nameserver_reverse_zone_prefix` into the reverse DNS geometry it manages — the reverse zone name, the PTR record name and the `name_from_ip` network handed to the DNS zone module — and what happens when an override cannot produce a geometry that matches the zone FreeIPA creates.

## Requirements

### Requirement: Reverse geometry derives from the configured prefix

The reverse zone name, the managed host's PTR record name, and the
`name_from_ip` network used to create the reverse zone SHALL all be produced by
one derivation of `nameserver_reverse_zone_prefix` (and the host's own IP), and
no task outside that single derivation SHALL recompute the geometry or assume a
fixed prefix or octet count.

#### Scenario: Default prefix

- **WHEN** the role converges with the default `nameserver_reverse_zone_prefix: 24`
  for a host whose IP is `10.10.24.50`
- **THEN** the reverse zone it manages is `24.10.10.in-addr.arpa.`, the PTR
  record name is `50`, and the `name_from_ip` value creates the `10.10.24.0/24`
  zone

#### Scenario: Octet-aligned override

- **WHEN** an inventory overrides `nameserver_reverse_zone_prefix` to `16` for a
  host whose IP is `10.10.24.50`
- **THEN** the managed reverse zone is `10.10.in-addr.arpa.`, the PTR record
  name is `50.24`, and the created zone is `10.10.0.0/16` — with no task edit
  beyond the variable override

#### Scenario: Zone creation and record naming agree

- **WHEN** the role creates the reverse zone and then writes or deletes the
  host's PTR record in the same run
- **THEN** the zone name used by the record tasks is the zone the zone module
  created from the same prefix, so every PTR operation addresses a record that
  actually exists

#### Scenario: Host IP carries a prefix

- **WHEN** the host IP the role derives is written with a prefix, e.g.
  `10.10.24.50/24`
- **THEN** the `name_from_ip` value is still the network `10.10.24.0/24` (not a
  subnet-count number) and the managed zone name and PTR record name are those
  of `10.10.24.50`

#### Scenario: Steady state is unchanged

- **WHEN** the role is converged a second time with any prefix it accepts
- **THEN** the rendered zone name, PTR record name, PTR target and `name_from_ip`
  value are identical to the first run and no DNS task reports change

### Requirement: Unsupported prefixes are rejected before DNS is touched

The role SHALL validate `nameserver_reverse_zone_prefix` before any DNS zone or
record task runs, and SHALL fail with a message naming the variable and the
accepted values when it is not an octet boundary of an IPv4 address (`8`, `16`,
`24`). This validation SHALL NOT be skippable by `skip_nameserver_assert`.

#### Scenario: Non-octet-aligned override

- **WHEN** an inventory overrides `nameserver_reverse_zone_prefix` to `20`
- **THEN** the play fails before any `ipadnszone` or `ipadnsrecord` task runs,
  with a message naming `nameserver_reverse_zone_prefix` and the accepted
  values, rather than creating a `10.10.16.0/20` zone while managing records
  under `10.10.in-addr.arpa.`

#### Scenario: Non-numeric or out-of-range override

- **WHEN** an inventory overrides `nameserver_reverse_zone_prefix` to a value
  that is not a number, or below `8` or above `24`
- **THEN** the play fails with the same actionable message instead of a Jinja/filter error

#### Scenario: Validation is not skippable

- **WHEN** the role runs with `skip_nameserver_assert: true` and an unsupported
  `nameserver_reverse_zone_prefix`
- **THEN** the play still fails on the unsupported prefix

#### Scenario: Accepted prefixes converge

- **WHEN** the role runs with `nameserver_reverse_zone_prefix` set to `8`, `16`
  or `24`
- **THEN** the validation passes silently and the DNS tasks proceed
