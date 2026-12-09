Nameserver
=========

* Galaxy: [![Ansible Galaxy](https://img.shields.io/badge/galaxy-tcharl.ansible_nameserver-660198.svg?style=flat)](https://galaxy.ansible.com/tcharl/ansible_nameserver)
* Lint,  & requirements: ![Molecule](https://github.com/OsgiliathEnterprise/ansible-nameserver/workflows/Molecule/badge.svg)
* Tests: [![Build Status](https://travis-ci.com/OsgiliathEnterprise/ansible-nameserver.svg?branch=master)](https://travis-ci.com/OsgiliathEnterprise/ansible-nameserver)
* Chat: [![Join the chat at https://gitter.im/OsgiliathEnterprise/platform](https://badges.gitter.im/OsgiliathEnterprise/platform.svg)](https://gitter.im/OsgiliathEnterprise/platform?utm_source=badge&utm_medium=badge&utm_campaign=pr-badge&utm_content=badge)

Registers dns entries for client machine in freeipa

Requirements
------------

Unix machine :-)
A freeipa server running somewhere (using the freeipa_server role for example) and the securehost role to have the host joined to the freeipa domain
Look at [requirements.txt](./requirements.txt) and [requirements-dev.txt](./requirements-dev.txt)

Role Variables
--------------

Configuring DNS reverse zone and DNS record for freeipa (triggered when your host is in the 'ipaclients' ansible group) and ensure that there is a dns entry for the hostname, but be sure that ipa is correctly configured before (for example using the tcharl.securehost role)

```
preferred_nic: eth0 # optional, to compute ip, otherwise will take the default_ipv4
company_realm_password: admin123 # Freeipa admin password
company_domain: osgiliath.test
nameserver_reverse_zone_prefix: 24 # CIDR prefix of the host's reverse zone: 8, 16 or 24
```

Reverse DNS
-----------

Each managed host's PTR record is published as its fully qualified domain
name with a trailing dot (e.g. `client.osgiliath.test.`) in the reverse zone
derived from `nameserver_reverse_zone_prefix`. A short hostname or a
hostname already ending in `company_domain` both resolve to that canonical
target; the forward A record keeps its relative name under `company_domain`.

The zone itself is named by `nameserver_reverse_zone_prefix`, the CIDR prefix
of the network the host belongs to: the leading `prefix / 8` octets of the host
address, reversed. With `10.10.24.50`, `24` yields the zone
`24.10.10.in-addr.arpa.` and the record name `50`; `16` yields
`10.10.in-addr.arpa.` and `50.24`; `8` yields `10.in-addr.arpa.` and `50.24.10`.
The same prefix sizes the zone FreeIPA creates from the host's network, so it
has to fall on an octet boundary — `8`, `16` or `24`. A value in between (say
`20`) would create `10.10.16.0/20` while the role managed records under
`10.10.in-addr.arpa.`, so the converge stops with an assert naming the variable
rather than writing a PTR record no zone owns.

Existing records created by earlier versions stored the target without the
trailing dot, so FreeIPA resolved it relative to the reverse zone
(e.g. `client.24.10.10.in-addr.arpa.`). The first converge after upgrading
repairs those records: the malformed value is deleted, the canonical one is
added, and unrelated PTR values in the same record are preserved. Note that
this changes the reverse answer for consumers that had come to rely on the
malformed name. The forward zone keeps `allow_sync_ptr` enabled, but the
role manages the PTR value itself because sync only fires when the A record
changes.

Dependencies
------------

see [requirements file](./requirements-standalone.yml) and [requirement collection file](./requirements-collections.yml)

License
-------

[Apache-2](https://www.apache.org/licenses/LICENSE-2.0)

Author Information
------------------

* Twitter [@tcharl](https://twitter.com/Tcharl)
* Github [@tcharl](https://github.com/Tcharl)
* LinkedIn [Charlie Mordant](https://www.linkedin.com/in/charlie-mordant-51796a97/)
