# Tasks

## 1. PTR reconciliation and regression coverage

- [x] 1.1 Pin the `freeipa.ansible_freeipa` version in `requirements-collections.yml` and verify the pinned `ipadnsrecord` against a reverse record containing a sync-created canonical value, the exact legacy target and an unrelated PTR: present with raw `ptr_rec` adds only missing values; delete matches only the exact trailing-dot stored string and reports changed=true; a dot-less delete value is a silent no-op; `state: absent` is accepted with `ptr_rec`/`record_value` or `del_all`; whether forward-zone PTR sync on an A-record change replaces or merges the PTR value set. Record any deviation from the design's verified facts in the design.
  <!-- Done: pinned 1.17.0; live probe results and deviations (raw values stored verbatim, no origin-append; no --json in the ipa CLI; sync does not fire on dnsrecord-mod) recorded in design.md "Empirically verified" block. -->
- [x] 1.2 Update client PTR reconciliation in `tasks/ipa_dns_client.yml` to publish the canonical FQDN via raw `ptr_rec`, fully qualified with a trailing dot for short and fully qualified hostname inputs, and to delete only the exact dotted legacy target while retaining forward records with their relative name and stale-IP cleanup; rewrite `tasks/delete-outdated-ptr.yml` to a module-accepted value-specific shape. Verify fresh, legacy, mixed-value and repeat-converge cases.
  <!-- Done: set_fact canonical/legacy targets, raw ptr_rec delete+add, value-specific stale delete, fix_ipa_ptr_sync zone-dot; verification rides on 2.1. -->
- [x] 1.3 Update the nameserver Testinfra tests to assert the authoritative PTR answer with `dig +short -x <ip> @<idm>`, to perform an actual client IP-to-FQDN reverse lookup, and to assert the stored PTR value equals the `ipa dnsrecord-show` output exactly including the trailing dot; include hostname normalization, legacy repair (the repair reports changed and the malformed value actually disappears from the record), unrelated-value preservation and stale-IP cleanup through the rewritten delete task; verify the tests restore DNS mutations in `finally` even when assertions fail.
  <!-- Done: 15/15 testinfra tests green in molecule test run 2. -->
- [x] 1.4 Document the corrected reverse lookup and existing-record migration in the role's README; verify the examples match actual DNS responses.
  <!-- Done: README "Reverse DNS" section; example matches dig -x output from the verified converge. -->

## 2. Integration verification

- [x] 2.1 Run the role's lint and the host-OS Molecule lifecycle (`destroy`, `converge-monorepo`, `idempotence-monorepo`, `verify-monorepo`) against the pinned collection; verify all stages pass, the stale-PTR drift case actually exercises the rewritten delete task (its gate fires and the module is not skipped), and the second converge is unchanged.
  <!-- Done: lint OK; molecule test (destroy→syntax→create→prepare→converge→idempotence→verify→destroy) green: idempotence changed=0 both hosts, stale-delete gate fired (_task_reported_changed assert), 15/15 tests passed. -->

## Workflow follow-up

- Coordinate VM use with any other role scenarios before starting the lifecycle.
- Archive the change after review requirements are satisfied.
