# Security policy

This is a private, local-first Home Assistant App. Please report a suspected
vulnerability through a private GitHub security advisory for this repository;
do not include Home Assistant tokens, exported diagnostics, database files, or
personal meditation history in an issue.

Supported release: `1.x`. Security fixes are applied to the latest release.

The App requests only Home Assistant Core API proxy access. It does not request
host networking, privileged capabilities, host filesystem mounts, Docker
access, or Supervisor API access. See [docs/security.md](docs/security.md) for
the threat model and verification checklist.
