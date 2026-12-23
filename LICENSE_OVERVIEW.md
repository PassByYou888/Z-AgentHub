# Z-AgentHub License Overview

This file summarizes licensing facts for Z-AgentHub. It does not replace the authoritative root `LICENSE` or third-party license texts, and it is not legal advice.

## Quick Summary

- Project: Z-AgentHub (`PassByYou888/Z-AgentHub`)
- Root license: MIT
- SPDX identifier: `MIT`
- Copyright: Copyright (c) 2026 老张 (PassByYou888)
- Root license text: `LICENSE`
- Third-party registry: `THIRD_PARTY_NOTICES.md` and `LICENSES/`
- Commercial distribution attention: low to medium; review third-party notices and external runtime licenses before redistribution

## Original Work

Z-AgentHub Python runtime, hub modules, LingoFuse server adapter, tests, documentation, diagrams, and configuration examples are released under the root MIT license.

## Third-Party and Related Components

- `src/lingofuse/`: LingoFuse Python runtime bindings from the author's LingoFuse project, distributed under MIT.
- `src/lingofuse/json_repair/`: JSON repair utility derived from the upstream `json_repair` project, MIT license; see `LICENSES/MIT-json_repair.txt`.
- LingoFuse native runtime library: external dependency from the LingoFuse project, MIT; not bundled in this repository.
- Model weights, API keys, and third-party model services: not bundled; governed by their respective providers.

## Distribution Obligations

- Keep the root `LICENSE`, copyright notices, and third-party license texts when redistributing.
- Preserve upstream notices when modifying third-party code and document changes.
- Do not imply endorsement by upstream authors or model providers.
- Review model licenses, terms of service, and data rules before commercial or public deployment.
- When in doubt about legal or compliance risk, consult qualified counsel before distribution.