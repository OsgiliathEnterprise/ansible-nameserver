# Proposal

## Why

The trailing-dot fix (archived change `2026-12-07-fix-reverse-dns-ptr-targets`)
introduced a single canonical, trailing-dot-tolerant normalization in
`tasks/facts.yml` — an anchored `regex_replace` that prunes a trailing
`.{{ company_domain }}` suffix with an optional final dot before rebuilding the
fully qualified PTR target. The older, less precise derivations are still
duplicated at five call sites, and they disagree with the canonical one:

- `nameserver_current_host | replace('.' + company_domain, '')` (prunes **all**
  occurrences anywhere in the name, does not handle a trailing dot) is repeated
  in `tasks/ipa_dns_client.yml` (debug task, A-record `name`) and
  `tasks/delete-outdated-ptr.yml` (task title, `ipa dnsrecord-find` argument).
- The reverse-zone name expression
  `{{ nameserver_current_host_ip.split('.')[: prefix // 8][::-1] | join('.') }}.in-addr.arpa{{ suffix }}`
  is copy-pasted three times in `ipadnsrecord` tasks (`ipa_dns_client.yml` x2,
  `delete-outdated-ptr.yml` x1) and twice more in debug messages.
- The PTR record name expression
  `{{ nameserver_current_host_ip.split('.')[prefix // 8 :][::-1] | join('.') }}`
  is duplicated twice in `ipa_dns_client.yml`.

Divergent copies of the same normalization are exactly how the original
malformed-PTR defect survived review. Now that the trailing-dot-tolerant form
works for dotless and dotted domains alike, the duplicates can be collapsed
into shared facts computed once.

## What Changes

- `tasks/facts.yml` computes four reusable facts (single source of truth):
  - `nameserver_client_short_name` — the anchored-regex pruned record prefix;
    `nameserver_client_fqdn` and `nameserver_legacy_ptr_target` are rebuilt
    from it instead of re-deriving.
  - `nameserver_reverse_zone_name` — dotted reverse zone including the
    `nameserver_dns_zone_suffix` workaround.
  - `nameserver_ptr_record_name` — host octets beyond the reverse-zone prefix,
    reversed.
- `tasks/ipa_dns_client.yml` and `tasks/delete-outdated-ptr.yml` consume the
  facts; the inline `replace('.' + company_domain, '')` and the copy-pasted
  zone/PTR-name expressions are removed. The debug task in
  `ipa_dns_client.yml` also loses its redundant
  `hostname | default(nameserver_current_host)` wrapper (`nameserver_current_host`
  is already that default).
- No defaults, no public variables, no task names/notify flow, and no molecule
  topology change. Steady-state reconverge must remain all-changed=0.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This is a pure refactor: the externally observable DNS end state (A
record name, PTR zone and name, PTR target, legacy-target repair, stale-PTR
cleanup) is unchanged for all inputs the role already supported. The one
input class affected — a `hostname` override carrying a trailing dot — was
never spec-covered and only worked partially before; unifying on the
canonical normalization makes it consistent, which the existing
`role-idempotence` requirements ("Targeted stale PTR cleanup", "Fully
qualified PTR reconciliation") already mandate in spirit. No requirement text
changes, so `skip_specs: true` is set.

## Impact

- Files: `tasks/facts.yml`, `tasks/ipa_dns_client.yml`, `tasks/delete-outdated-ptr.yml`.
- Gates: `destroy → converge-monorepo → verify-monorepo → idempotence-monorepo`
  on the host-OS-matched scenario (macOS → `parallels`) must stay green, with
  zero changed tasks on reconverge.
- No other roles depend on the internal `nameserver_*` facts being computed
  anywhere other than `tasks/facts.yml`.
