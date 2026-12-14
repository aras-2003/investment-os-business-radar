# Investment OS — Business Radar

Deterministic, three-layer decision-support architecture.

**Status:** engineering bootstrap; production source and business metric catalog
are not fully reconciled. Whole-platform release remains blocked; qualified packages
follow the scoped main-only release policy.

## Architecture

| Layer | Responsibility |
| --- | --- |
| Bronze | Authorized source captures and technical evidence |
| Silver | Qualified canonical facts and elementary metrics |
| Gold | Consolidated business states, scores and report products |

The control plane coordinates dependencies, retries and audit evidence.
It is not a fourth data layer.

## Repository layout

See [component inventory](architecture/repository-layout.json) and the
[business-radar tree](business-radar/README.md). Planned directories contain
only reviewed documentation; they are not implemented or released components.

## Engineering entry points

- [Agent instructions](AGENTS.md)
- [Federated SDLC v3.0 and protected release policy](architecture/RELEASE-POLICY.md)
- [Architecture contract](architecture/README.md)
- [Quality gates](architecture/HARDENING.md)
- [Human-readable code standard](architecture/READABILITY.md)
- [Private deployment reconciliation](architecture/RECONCILIATION.md)
- [Private inventory reconciliation](architecture/PRIVATE-INVENTORY.md)
- [Machine-readable quality matrix](architecture/quality-matrix.json)

## Local checks

Use Python 3.12 and the pinned dependencies and tools specified by the CI workflow.

```sh
python3 scripts/check_architecture.py
python3 scripts/check_quality.py
python3 -m unittest discover -s tests -v
```

Use the reviewed pre-push hook after installing the approved local tools.
The public repository contains only reviewed code and synthetic test fixtures.
It does not contain production data, credentials, private source configuration
or a complete production deployment.

See the Actions tab for real execution evidence. A package can be promoted only through its qualified protected release workflow.
The generic readiness workflow does not deploy.
