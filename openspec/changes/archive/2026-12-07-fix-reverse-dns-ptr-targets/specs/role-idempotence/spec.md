# Spec Delta

## ADDED Requirements

### Requirement: Fully qualified PTR reconciliation
The role SHALL reconcile each managed host's PTR target to its fully qualified domain name, stored as an absolute name ending with a trailing dot, and SHALL repair the previous malformed role-generated target without removing unrelated PTR values while coexisting with the forward zone's PTR sync.

#### Scenario: Reverse lookup of a newly configured host
- **WHEN** a managed host has an A record and the role configures its PTR record
- **THEN** an authoritative reverse lookup of that host's IP returns its fully qualified domain name and not a name relative to the reverse zone

#### Scenario: Canonical target is stored fully qualified
- **WHEN** the role configures a managed host's PTR record
- **THEN** the stored PTR value equals the host's fully qualified domain name with a trailing dot as reported by `ipa dnsrecord-show`, and a reconverge adds no reverse-zone-appended variant

#### Scenario: Existing malformed target is repaired
- **WHEN** a managed host's current IP has the malformed target produced by the previous role version
- **THEN** convergence reports the repair as changed, the malformed target is absent from the stored record in `ipa dnsrecord-show`, the host's fully qualified domain name is present, and unrelated PTR values are preserved

#### Scenario: Synced canonical value is already present
- **WHEN** forward-zone PTR sync has already created the canonical trailing-dot target for the managed IP
- **THEN** convergence reports no DNS record changes and does not delete and recreate the record

#### Scenario: Correct target is already present
- **WHEN** the current PTR has the desired fully qualified target and no malformed role-generated target
- **THEN** convergence reports no DNS record changes and preserves unrelated PTR values

#### Scenario: Short or fully qualified hostname input
- **WHEN** a managed host is configured with a short hostname or its fully qualified hostname in the configured domain
- **THEN** its reverse lookup returns the same fully qualified hostname without duplicating the domain

## MODIFIED Requirements

### Requirement: Feature coverage tests
The molecule test suite SHALL include testinfra tests covering the role's DNS features in addition to the idempotence action: the forward zone's `allow_sync_ptr` setting, the client's reverse zone, the PTR record's name and fully qualified trailing-dot target, the A record matching the client's current IP, an authoritative reverse lookup against the IPA server, a client-performed reverse lookup, legacy malformed PTR repair, and stale-PTR self-healing via the value-specific delete task.

#### Scenario: Feature tests pass after converge
- **WHEN** the molecule verify action runs against a successfully converged environment
- **THEN** the feature-coverage tests pass: the forward zone has `allow_sync_ptr` enabled, the client's reverse zone (derived from the configured prefix) exists, the PTR record named by the client IP's octets beyond the prefix points to the client's FQDN with a trailing dot, the A record matches the client's current IP, and a reverse-DNS lookup of the client's IP against the IPA server returns the client's FQDN

#### Scenario: Zone and PTR names derive from the configured prefix
- **WHEN** the feature tests compute the reverse zone and PTR record name
- **THEN** they use the `nameserver_reverse_zone_prefix` value read from the `NAMESERVER_REVERSE_ZONE_PREFIX` environment variable (defaulting to `24`), with the PTR name being the client IP's octets beyond the prefix reversed, rather than a hardcoded `/24`

#### Scenario: Mutating tests restore DNS state
- **WHEN** a feature test intentionally mutates DNS (drifted A record, drifted or stale PTR record)
- **THEN** the test restores the mutated records in its teardown even when its assertions fail

#### Scenario: Legacy PTR target self-healing
- **WHEN** the client's current PTR is drifted to the malformed target produced by the previous role version and the scenario's converge playbook is re-run
- **THEN** the correct fully qualified target is present, the malformed target is absent from the stored record, unrelated PTR values are retained, and a further converge reports no DNS changes

#### Scenario: Stale PTR self-healing
- **WHEN** the client's A record is pointed at a stale IP within the same reverse zone (same `nameserver_reverse_zone_prefix` network) and a stale PTR record is added, and then the scenario's converge playbook is re-run
- **THEN** the stale PTR record is deleted by the rewritten value-specific delete task, the A record contains the client's current IP, and the test restores the A record to the client's current IP before finishing
