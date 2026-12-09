# Design

## Context

See `proposal.md` - Why. Three normalization expressions are duplicated across
`tasks/ipa_dns_client.yml` and `tasks/delete-outdated-ptr.yml`; the canonical,
trailing-dot-tolerant variant already lives in `tasks/facts.yml`
(`nameserver_client_fqdn` / `nameserver_legacy_ptr_target`).

Constraints observed in the current code:

- `molecule/parallels/tests/test_server.py` greps converge stdout for the task
  names `remove legacy malformed PTR target` and
  `Delete outdated ptr | delete existing PTR record` — those titles stay as-is.
- The stale-IP delete in `delete-outdated-ptr.yml` computes its PTR record
  name from the **outdated record's IP** (`outdated_record_ip.stdout`), not
  from the current host IP, per the `role-idempotence` "Targeted stale PTR
  cleanup" requirement.
- `nameserver_dns_zone_suffix` (the `fix_ipa_ptr_sync` #1150 workaround) must
  keep applying to every zone name passed to `ipadnsrecord`.

## Goals / Non-Goals

**Goals:**
- Each normalization exists exactly once, in `tasks/facts.yml`.
- All `ipadnsrecord` zone/name arguments and the short record name render
  byte-identically to today for every input the role previously supported.
- Steady-state reconverge stays all-changed=0.

**Non-Goals:**
- No new public variables, no defaults changes, no README surface change
  beyond what the fact rename forces in examples (there are none).
- No change to the stale-IP delete semantics (still keyed on
  `outdated_record_ip.stdout`).
- No change to the scratch-cache/krb_ticket pattern in `delete-outdated-ptr.yml`.

## Decisions

**D1 — One short-name fact, anchored regex wins.**
Add `nameserver_client_short_name` in `facts.yml` computed with the existing
anchored form:
`nameserver_current_host | regex_replace('\.' ~ (company_domain | regex_escape) ~ '\.?$', '')`.
`nameserver_client_fqdn` becomes `short_name ~ '.' ~ company_domain ~ '.'` and
`nameserver_legacy_ptr_target` is rebuilt from `short_name`. All four
`replace('.' + company_domain, '')` call sites consume the fact.
*Alternative kept-both:* rejected — the divergence (`replace` prunes every
occurrence and leaves a trailing dot on dotted input) is a latent defect, not a
feature.

**D2 — Shared reverse-zone and PTR-name facts.**
Add `nameserver_reverse_zone_name` (reversed leading octets +
`.in-addr.arpa` + `nameserver_dns_zone_suffix`) and
`nameserver_ptr_record_name` (octets beyond the prefix, reversed), both from
`nameserver_current_host_ip`. The three `ipadnsrecord` zone_name arguments and
the two current-host PTR name arguments use them.
*Alternative — inline macros via `vars` per task:* rejected; facts.yml is the
role's established single-source-of-truth location (precedent: the PTR target
facts) and facts are debuggable with `molecule check`/verbose output.

**D3 — Stale-IP delete keeps its own name expression.**
`delete-outdated-ptr.yml`'s delete task keeps deriving the record **name**
from `outdated_record_ip.stdout` (required behavior, see Context), but its
`zone_name` switches to `nameserver_reverse_zone_name`, matching the creation
task by construction rather than by copy-paste.

**D4 — Debug task simplification.**
The `Ipa_dns_client | debug input params` message uses
`nameserver_client_short_name` and `nameserver_reverse_zone_name`; the
redundant `hostname | default(nameserver_current_host)` wrapper is dropped
(`nameserver_current_host` already resolves that default in `facts.yml`).

## Risks / Trade-offs

- [Legacy-target matching changes for dotted input] → The legacy malformed
  values were only ever generated from dotless hostnames, where anchored regex
  and `replace` produce the identical short name; molecule
  `test_legacy_malformed_ptr_self_healing` re-proves repair end-to-end.
- [Facts computed before `company_domain` is defined] → `facts.yml` already
  dereferences `company_domain` in the same `set_fact`; no ordering change.
- [Task-title interpolation drift] → Interpolated titles render the same value
  (short name) as before; the two test-anchored task names are untouched.

## Migration Plan

Pure in-place refactor of three task files; rollback = `git revert`. No state
migration: DNS end state is byte-identical, so an already-converged host
reconverges with zero changes.
