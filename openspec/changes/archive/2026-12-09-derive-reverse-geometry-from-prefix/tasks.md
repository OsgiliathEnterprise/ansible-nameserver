# Tasks

## 1. Prefix validation and geometry facts (tasks/facts.yml)

- [x] 1.1 Add the `nameserver_reverse_zone_prefix` validation assert as the
      first task of `tasks/facts.yml` (design D3: string/int round-trip plus
      `| int in [8, 16, 24]`, with a `fail_msg` naming the variable and the
      accepted values) and verify with the offline Jinja playbook of task 4.2
      that `8`, `16`, `24` pass and `0`, `20`, `26`, `32`, `"24.0"`, `"abc"`
      each fail with that message.
- [x] 1.2 Add `nameserver_reverse_zone_octets` (design D1) and
      `nameserver_reverse_zone_cidr` (design D2, normalized through
      `ansible.utils.ipaddr('address')` before `ipsubnet`) facts, and compute
      `nameserver_reverse_octets` and `nameserver_ptr_record_name` from the
      octet-count fact instead of inline `// 8`; verify by rendering them with
      the offline Jinja playbook of task 4.2.

## 2. Consume the facts at the call sites

- [x] 2.1 `tasks/ipa_server.yml` and `tasks/ipa_dns_client.yml`: `name_from_ip`
      uses `nameserver_reverse_zone_cidr`; fix the stale `/8` wording of the
      `ipa_server.yml` comment to refer to the variable (design D2), and verify
      `ansible-lint` reports no `jinja[invalid]`/`risky-file-permissions`
      findings for those files.
- [x] 2.2 `tasks/delete-outdated-ptr.yml`: the delete task's record `name`
      slices `outdated_record_ip.stdout` with
      `nameserver_reverse_zone_octets` (design D4) while keeping the
      stale-IP-specific source; verify the rendered name for a stale IP differs
      from the host's own with the offline Jinja playbook of task 4.2.
- [x] 2.3 `tasks/facts.yml` debug task prints
      `nameserver_reverse_zone_cidr` instead of re-running `ipsubnet`; verify
      with `--check`-style rendering that no `ipsubnet` call remains outside
      the fact (grep for `ipsubnet` finds exactly one site).

## 3. Documentation

- [x] 3.1 Document the accepted values and the derivation in `README.md`
      (Reverse DNS section and the variable block) and in the
      `nameserver_reverse_zone_prefix` comment of `defaults/main.yml`; verify by
      re-reading both files that the accepted values (`8`, `16`, `24`) and the
      fail-fast behavior are stated.

## 4. Verification (offline gate agreed for this change)

- [x] 4.1 `uv tool run --python 3.13 --with tox tox -e lint` (yamllint, flake8,
      ansible-lint) passes.
- [x] 4.2 Run a local `ansible-playbook -i localhost, -c local` probe that sets
      `nameserver_current_host_ip` and each accepted prefix and renders
      `nameserver_reverse_zone_name`, `nameserver_ptr_record_name`,
      `nameserver_reverse_zone_cidr` and `nameserver_legacy_ptr_target`, and
      assert the values equal today's output for `10.10.24.50`
      (`24.10.10.in-addr.arpa.` / `50` / `10.10.24.0/24`) and the expected
      values for `16` and `8`; include `10.10.24.50/32` and `10.10.24.50/24` as
      `nameserver_current_host_ip` to prove `nameserver_reverse_zone_cidr`
      stays a CIDR string (design D2, risk of `ipsubnet` returning the
      subnet-count integer rank); keep the probe in the system temp directory
      (not committed).

## Workflow follow-up

- Before archiving: full molecule cycle on the host-OS-matched scenario
  (macOS -> `parallels`) — `destroy` -> `converge-monorepo` ->
  `verify-monorepo` -> `idempotence-monorepo` with zero changed tasks — the
  gate deferred by agreement for this change.
- Archive with `/opsx-archive` once that cycle is green.
