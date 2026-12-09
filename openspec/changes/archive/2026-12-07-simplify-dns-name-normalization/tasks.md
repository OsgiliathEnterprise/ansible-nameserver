# Tasks

## 1. Canonical facts (tasks/facts.yml)

- [x] 1.1 Add `nameserver_client_short_name` (anchored-regex prune) and rebuild
      `nameserver_client_fqdn` and `nameserver_legacy_ptr_target` from it
      (design D1); keep the explanatory comments about the trailing-dot/#1150
      history.
- [x] 1.2 Add `nameserver_reverse_zone_name` (reversed leading octets +
      `.in-addr.arpa` + `nameserver_dns_zone_suffix`) and
      `nameserver_ptr_record_name` (octets beyond the prefix, reversed) from
      `nameserver_current_host_ip` (design D2).

## 2. Consume the facts (task files)

- [x] 2.1 `tasks/ipa_dns_client.yml`: A-record `name` uses
      `nameserver_client_short_name`; both reverse `ipadnsrecord` tasks use
      `nameserver_reverse_zone_name` and `nameserver_ptr_record_name`; debug
      task uses the facts and drops the redundant
      `hostname | default(nameserver_current_host)` wrapper (design D4).
      Do not rename the task `remove legacy malformed PTR target`.
- [x] 2.2 `tasks/delete-outdated-ptr.yml`: task title and
      `ipa dnsrecord-find` argument use `nameserver_client_short_name`;
      delete task `zone_name` uses `nameserver_reverse_zone_name` while the
      record `name` stays derived from `outdated_record_ip.stdout` (design D3).
      Do not rename `Delete outdated ptr | delete existing PTR record`.

## 3. Verification (macOS → parallels)

- [x] 3.1 `uv tool run --python 3.13 --with tox tox -e lint` (yamllint/ansible-lint
      gate) passes.
- [x] 3.2 Full cycle green: `destroy` → `converge-monorepo` → `verify-monorepo`
      (15/15 testinfra, incl. `test_legacy_malformed_ptr_self_healing` and
      `test_stale_ptr_self_healing`) on `--scenario-name=parallels`.
- [x] 3.3 `idempotence-monorepo` passes with zero changed tasks on reconverge.

## Workflow follow-up

- Archive the change with `/opsx-archive` once verification is green.
