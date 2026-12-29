"""Role testing files using testinfra."""
import os
import re
import testinfra.utils.ansible_runner

DOMAIN = os.environ.get("MOLECULE_DOMAIN", "dns.test")

testinfra_hosts = testinfra.utils.ansible_runner.AnsibleRunner(
    os.environ["MOLECULE_INVENTORY_FILE"]
).get_hosts("ipaclients")

CLIENT_FQDN = f"client.{DOMAIN}"


def test_resolv_conf_updated(host):
    dom_re = re.escape(DOMAIN)
    command = (
        "set -o pipefail && "
        f"resolvectl status | grep -cE 'DNS Domain.*{dom_re}'"
    )
    cmd = host.run(command)
    assert int(cmd.stdout) >= 1


def test_forward_dns_lookup(host):
    command = (
        "set -o pipefail && "
        "client_ip=$(ip route get 8.8.8.8 | grep -oP "
        "'src \\K[0-9.]+' | head -1) && "
        'getent hosts ' + CLIENT_FQDN + ' | grep -c "$client_ip"'
    )
    cmd = host.run(command)
    assert int(cmd.stdout) >= 1


def test_reverse_dns_lookup(host):
    # actual IP-to-FQDN reverse lookup from the client
    command = (
        "set -o pipefail && "
        "client_ip=$(ip route get 8.8.8.8 | grep -oP "
        "'src \\K[0-9.]+' | head -1) && "
        'getent hosts "$client_ip" | grep -cE '
        "'[[:space:]]" + CLIENT_FQDN + "$'"
    )
    cmd = host.run(command)
    assert int(cmd.stdout) >= 1, (
        "reverse lookup of the client's own IP did not return "
        + CLIENT_FQDN
    )
