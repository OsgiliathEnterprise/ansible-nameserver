"""Role testing files using testinfra."""
import testinfra.utils.ansible_runner
import os
import re
import subprocess

DOMAIN = os.environ.get("MOLECULE_DOMAIN", "dns.test")


testinfra_hosts = testinfra.utils.ansible_runner.AnsibleRunner(
    os.environ["MOLECULE_INVENTORY_FILE"]
).get_hosts("ipaservers")

# Mirrors the role's ``nameserver_reverse_zone_prefix`` default (24). Set the
# environment variable when a scenario overrides the prefix in its converge.
REVERSE_ZONE_PREFIX = \
    (int(os.environ.get("NAMESERVER_REVERSE_ZONE_PREFIX", "24")))

# Query the authoritative server explicitly; defaults to this host (idm).
IDM_IP = os.environ.get("NAMESERVER_IDM_IP", "127.0.0.1")

CLIENT_FQDN = f"client.{DOMAIN}"
# The stored PTR value must be the absolute FQDN with its trailing dot.
CANONICAL_PTR = CLIENT_FQDN + "."
# An unrelated PTR value used to prove reconciliation prunes only the
# role-managed values.
UNRELATED_PTR = f"unrelated.{DOMAIN}."


def _kinit():
    return "set -o pipefail && echo '123ADMin' | kinit admin > /dev/null && "


def _client_host(host):
    return host.get_host(
        f"ansible://client.{DOMAIN}?ansible_inventory="
        + os.environ["MOLECULE_INVENTORY_FILE"]
    )


def _client_ip(client_host):
    return client_host.run(
        "ip route get 8.8.8.8 | grep -oP 'src \\K[0-9.]+' | head -1"
    ).stdout.strip()


def _zone_name(ip, prefix=REVERSE_ZONE_PREFIX):
    octets = ip.split(".")
    n = prefix // 8
    return ".".join(octets[:n][::-1]) + ".in-addr.arpa"


def _ptr_name(ip, prefix=REVERSE_ZONE_PREFIX):
    octets = ip.split(".")
    n = prefix // 8
    return ".".join(octets[n:][::-1])


def _malformed_ptr(ip):
    # The value the previous role version stored: the short name resolved
    # relative to the reverse zone, e.g. client.24.10.10.in-addr.arpa.
    return "client." + _zone_name(ip) + "."


def _a_record_all(host):
    """Every A record value of the forward client record, one per line.

    ``--raw`` is required: the default output joins multi-valued attributes
    on a single line ("A record: 10.0.0.15, 10.0.0.16"), so a value parsed
    out of it carries a trailing comma and slices into a bogus record name.
    """
    command = (
        _kinit()
        + f"ipa dnsrecord-show {DOMAIN} client --all --raw | "
        "grep '^ *arecord:' | cut -d ':' -f2- | sed 's/^ *//;s/ *$//'"
    )
    with host.sudo():
        return host.run(command).stdout


def _client_record_ip(host):
    """The address whose forward and reverse records the role manages now.

    Read from the client rather than from the first A record value:
    ``ipadnsrecord`` with state: present only adds missing values, so a host
    that changed IP keeps its previous address in the record and the first
    value may name a record the role no longer touches.
    """
    return _client_ip(_client_host(host))


def _ptr_values(host, zone, name):
    """Stored PTR values exactly as dnsrecord-show reports them, or None.

    The ipa CLI has no --json option; ``--all`` prints one
    ``PTR record: <value>`` line per stored value.
    """
    command = (
        _kinit()
        + "ipa dnsrecord-show " + zone + " " + name + " --all"
    )
    with host.sudo():
        result = host.run(command)
    if result.rc != 0:
        return None
    values = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if line.startswith("PTR record:"):
            values.extend(
                value.strip()
                for value in line.split(":", 1)[1].split(",")
                if value.strip()
            )
    return values


def _dig_reverse(host, ip):
    """Authoritative reverse answers for ip, queried against the IPA server."""
    with host.sudo():
        out = host.run(
            "dig +short -x " + ip + " @" + IDM_IP
        ).stdout
    return [line.strip() for line in out.splitlines() if line.strip()]


def _converge_env():
    project_dir = os.environ["MOLECULE_PROJECT_DIRECTORY"]
    env = dict(os.environ)
    env.setdefault(
        "ANSIBLE_ROLES_PATH",
        os.pathsep.join(
            [
                os.path.join(project_dir, "..", "community"),
                os.path.join(project_dir, "..", "oss"),
                os.path.join(project_dir, ".."),
            ]
        ),
    )
    env.setdefault(
        "ANSIBLE_COLLECTIONS_PATH",
        os.pathsep.join(
            [
                os.path.join(project_dir, "..", "community-collections"),
                os.path.join(
                    os.path.expanduser("~"), ".ansible", "collections"
                ),
            ]
        ),
    )
    scenario_cfg = os.path.join(
        os.environ["MOLECULE_SCENARIO_DIRECTORY"], "ansible.cfg"
    )
    if os.path.exists(scenario_cfg):
        env["ANSIBLE_CONFIG"] = scenario_cfg
    env["ANSIBLE_NOCOLOR"] = "1"
    env["ANSIBLE_FORCE_COLOR"] = "0"
    return env


def _converge(extra_args=None):
    command = [
        "ansible-playbook",
        os.path.join(
            os.environ["MOLECULE_SCENARIO_DIRECTORY"], "converge.yml"
        ),
        "-i",
        os.environ["MOLECULE_INVENTORY_FILE"],
    ]
    if extra_args:
        command += extra_args
    proc = subprocess.run(
        command, env=_converge_env(), capture_output=True, text=True
    )
    assert proc.returncode == 0, (
        "converge failed (rc=%s)\nSTDOUT tail:\n%s\nSTDERR tail:\n%s"
        % (proc.returncode, proc.stdout[-4000:], proc.stderr[-4000:])
    )
    return proc


def _task_reported_changed(stdout, task_fragment):
    """True when the first task matching task_fragment reported changed."""
    clean = re.sub(r"\x1b\[[0-9;]*m", "", stdout)
    pattern = re.compile(
        r"TASK \[[^\]]*" + re.escape(task_fragment) + r"[^\]]*\]"
        r".*?\n(FAILED|changed|ok|skipping): \[",
        re.DOTALL,
    )
    match = pattern.search(clean)
    return bool(match) and match.group(1) == "changed"


def test_ipa_zone_is_created(host):
    command = r"""set -o pipefail && echo '123ADMin'| \
    kinit admin > /dev/null && \
    ipa dnszone-find --pkey-only | \
    egrep -c '[0-9]{1,3}\.in-addr\.arpa\.'"""
    with host.sudo():
        cmd = host.run(command)
    assert int(cmd.stdout) >= 1


def test_dns_entry_is_created(host):
    command = rf"""set -o pipefail && echo '123ADMin' | \
    kinit admin > /dev/null && \
    ipa dnsrecord-find {DOMAIN} --name="client" | \
    grep -c 'Number of entries returned 1'"""
    with host.sudo():
        cmd = host.run(command)
    assert int(cmd.stdout) >= 1


def test_rev_dns_entry_is_created(host):
    client_ip = _client_record_ip(host)
    values = _ptr_values(
        host, _zone_name(client_ip), _ptr_name(client_ip)
    )
    assert values is not None, (
        "no PTR record " + _ptr_name(client_ip) + " under "
        + _zone_name(client_ip)
    )
    assert CANONICAL_PTR in values, (
        "stored PTR values {!r} do not contain the canonical "
        "{!r}".format(values, CANONICAL_PTR)
    )


def test_forward_zone_allow_sync_ptr(host):
    command = (
        _kinit()
        + f"ipa dnszone-find --all {DOMAIN}"
        " | grep -i 'allow ptr sync' | grep -ci 'true'"
    )
    with host.sudo():
        cmd = host.run(command)
    assert int(cmd.stdout) >= 1


def test_client_reverse_zone_exists(host):
    zone = _zone_name(_client_record_ip(host))
    command = (
        _kinit()
        + "ipa dnszone-find "
        + zone
        + " | grep -c "
        + "'Zone name:'"
    )
    with host.sudo():
        cmd = host.run(command)
    assert int(cmd.stdout) >= 1


def test_ptr_record_named_by_zone_octets(host):
    client_ip = _client_record_ip(host)
    expected_name = _ptr_name(client_ip)
    command = (
        _kinit()
        + "ipa dnsrecord-find "
        + _zone_name(client_ip)
        + " --pkey-only"
        + " | grep 'Record name:' | sed 's/.*Record name: *//'"
    )
    with host.sudo():
        out = host.run(command).stdout
    found_names = [line.strip() for line in out.splitlines() if line.strip()]
    assert found_names is not None, "reverse record find failed"
    assert expected_name in found_names, (
        "record named by the client IP octets beyond the prefix "
        + expected_name
        + " not found; records: "
        + repr(found_names)
    )
    values = _ptr_values(host, _zone_name(client_ip), expected_name) or []
    assert CANONICAL_PTR in values


def test_ptr_stored_value_is_absolute(host):
    client_ip = _client_record_ip(host)
    zone = _zone_name(client_ip)
    values = _ptr_values(host, zone, _ptr_name(client_ip)) or []
    assert CANONICAL_PTR in values, (
        "canonical trailing-dot value missing: " + repr(values)
    )
    for value in values:
        assert value.endswith("."), (
            "stored PTR value " + repr(value) + " is not absolute"
        )
        assert value != _malformed_ptr(client_ip), (
            "legacy reverse-zone-appended value "
            + repr(value)
            + " is still stored"
        )
        assert not value.startswith(CANONICAL_PTR + _zone_name(client_ip)), (
            "origin-appended variant of the canonical target stored: "
            + repr(value)
        )


def test_authoritative_reverse_lookup(host):
    client_ip = _client_record_ip(host)
    answers = _dig_reverse(host, client_ip)
    assert CANONICAL_PTR in answers, (
        "authoritative dig -x " + client_ip + " returned "
        + repr(answers)
    )
    malformed = _malformed_ptr(client_ip)
    assert malformed not in answers, (
        "authoritative dig -x " + client_ip
        + " still returns the malformed target"
    )


def test_a_record_matches_client_ip(host):
    client_host = _client_host(host)
    client_ip = _client_ip(client_host)
    values = _a_record_all(host).split()
    assert client_ip in values, (
        "A record values {!r} do not contain the client default-route IP "
        "{!r}".format(values, client_ip)
    )


def test_hostname_input_normalization(host):
    client_ip = _client_record_ip(host)
    zone = _zone_name(client_ip)
    name = _ptr_name(client_ip)
    for host_name_input in ("client", CLIENT_FQDN):
        _converge(["-e", "hostname=" + host_name_input])
        values = _ptr_values(host, zone, name) or []
        assert CANONICAL_PTR in values, (
            "hostname input " + repr(host_name_input)
            + " did not publish the canonical PTR target: " + repr(values)
        )
        assert _malformed_ptr(client_ip) not in values, (
            "hostname input " + repr(host_name_input)
            + " produced the malformed PTR target"
        )
        assert CANONICAL_PTR in _dig_reverse(host, client_ip), (
            "hostname input " + repr(host_name_input)
            + " did not resolve via authoritative reverse lookup"
        )


def test_legacy_malformed_ptr_self_healing(host):
    client_ip = _client_record_ip(host)
    zone = _zone_name(client_ip)
    name = _ptr_name(client_ip)
    malformed = _malformed_ptr(client_ip)
    try:
        # setup: replace the record with the legacy malformed target and an
        # unrelated value the role must not prune.
        with host.sudo():
            host.run(
                _kinit() + "ipa dnsrecord-mod " + zone + " " + name
                + " --ptr-rec=" + malformed
            )
            host.run(
                _kinit() + "ipa dnsrecord-add " + zone + " " + name
                + " --ptr-rec=" + UNRELATED_PTR
            )
        seeded = _ptr_values(host, zone, name) or []
        assert malformed in seeded, (
            "test setup failed: malformed target not seeded, "
            + repr(seeded)
        )

        proc = _converge()

        assert _task_reported_changed(
            proc.stdout, "remove legacy malformed PTR target"
        ), "the legacy-target repair did not report a change"
        values = _ptr_values(host, zone, name) or []
        assert malformed not in values, (
            "malformed target survived the repair: " + repr(values)
        )
        assert CANONICAL_PTR in values, (
            "canonical target missing after repair: " + repr(values)
        )
        assert UNRELATED_PTR in values, (
            "unrelated PTR value was not preserved: " + repr(values)
        )
    finally:
        # teardown: restore the record to exactly the converged state.
        with host.sudo():
            host.run(
                _kinit() + "ipa dnsrecord-mod " + zone + " " + name
                + " --ptr-rec=" + CANONICAL_PTR
            )


def test_stale_ptr_self_healing(host):
    client_host = _client_host(host)
    current_ip = _client_ip(client_host)
    octets = current_ip.split(".")
    current_last = int(octets[3])
    stale_last = current_last + 1 if current_last < 254 else current_last - 1
    stale_ip = ".".join(octets[:3] + [str(stale_last)])
    reverse_zone = _zone_name(current_ip)
    stale_ptr_name = _ptr_name(stale_ip)

    try:
        # setup: drift the client's A record so it holds the stale IP
        # alongside the current one, then add a stale PTR for the stale IP.
        # Both addresses stay in the record because that is how a real
        # address change leaves it: the role's A-record task only adds
        # missing values, never prunes, so an abandoned address remains and
        # the CLI prints both on one comma-separated line. The delete task
        # has to find the stale address inside that multi-valued record and
        # target its PTR name.
        with host.sudo():
            host.run(
                _kinit()
                + f"ipa dnsrecord-mod {DOMAIN} client"
                " --a-rec=" + current_ip
            )
            host.run(
                _kinit()
                + f"ipa dnsrecord-add {DOMAIN} client"
                " --a-rec=" + stale_ip
            )
            host.run(
                _kinit()
                + "ipa dnsrecord-add "
                + reverse_zone
                + " "
                + stale_ptr_name
                + " --ptr-rec=" + CANONICAL_PTR
            )
        assert stale_ip in _a_record_all(host).split(), (
            "test setup failed: A record not drifted to " + stale_ip
        )

        proc = _converge()

        stale_values = _ptr_values(host, reverse_zone, stale_ptr_name)
        assert not stale_values, (
            "stale PTR still present after converge: "
            + repr(stale_values)
        )
        assert current_ip in _a_record_all(host), (
            "A record does not contain the client's current IP " + current_ip
        )
        assert _task_reported_changed(
            proc.stdout, "Delete outdated ptr | delete existing PTR record"
        ), "the stale-IP delete task did not fire (skipped or unchanged)"
    finally:
        # teardown: restore the A record to the client's current IP and
        # remove any stale PTR record the test created.
        with host.sudo():
            host.run(
                _kinit()
                + f"ipa dnsrecord-mod {DOMAIN} client"
                " --a-rec=" + current_ip
            )
            host.run(
                _kinit()
                + "ipa dnsrecord-del "
                + reverse_zone
                + " "
                + stale_ptr_name
                + " --force"
            )
