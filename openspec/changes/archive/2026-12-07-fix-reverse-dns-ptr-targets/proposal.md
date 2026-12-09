# Proposal

## Why

The nameserver role currently publishes relative PTR targets, which resolve
under the reverse zone rather than to the managed host's fully qualified
domain name. Ceph's IdM preparation exposed this mismatch even though forward
DNS succeeds and existing tests pass.

## What Changes

- Publish fully qualified PTR targets and repair previously managed malformed
  targets without removing unrelated records.
- Exercise actual IP-to-hostname lookups, migration of existing records, and
  idempotence in the nameserver tests.
- Preserve the existing forward DNS, reverse-zone, and stale-IP behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `role-idempotence`: Specify repair and verification of correct,
  fully qualified reverse-DNS targets while retaining idempotent convergence.

## Impact

- Nameserver client DNS reconciliation and its Molecule tests.
- Existing consumers will receive corrected reverse-DNS answers on reconverge;
  forward records and DNS zones remain unchanged.
- No Ceph or other sibling-role implementation changes are included.
