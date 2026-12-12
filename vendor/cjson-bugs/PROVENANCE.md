# cJSON ground-truth bug source (paper RQ4)

Pre-fix copy of DaveGamble/cJSON, used only for the bug campaigns
(eval/campaign.py) via `harness/build.sh MODE=bug-cve-2023-53154`. The pinned
loop target and the coverage/sanitizer builds use vendor/cjson, which is at
v1.7.18 and carries the fix.

| Bug | Class | Pre-fix source vendored here | Fix commit |
|---|---|---|---|
| cve-2023-53154 | Heap buffer over-read: `parse_object` advanced past a trailing comma without checking that a byte exists | tag `v1.7.17`, commit `87d8f0961a01bf09bef98ff89bae9fdec42181ee` (2023-12), the last release before the fix | `3ef4e4e730e5efd381be612df41e1ff3f5bb3c32` ("Fix heap buffer overflow", fixes #800, 2024-04-30) |

Files: cJSON.c, cJSON.h, byte-identical copies of that tag.

Upstream: https://github.com/DaveGamble/cJSON, MIT. The upstream licence is
vendored here as LICENSE and applies to these files; the MIT licence at the
repository root covers only this project's own work. The fuller record,
including why the pin moved from v1.7.17 to v1.7.18, is in
vendor/cjson/PROVENANCE.md.
