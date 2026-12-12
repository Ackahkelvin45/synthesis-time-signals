# tomlc99 ground-truth bug source (paper RQ4)

Pre-fix copy of cktan/tomlc99, used only for the bug campaigns
(eval/campaign.py) via `harness/build.sh MODE=bug-issue50`. The pinned loop
target and the coverage/sanitizer builds use vendor/tomlc99 at its pinned HEAD.

| Bug | Class | Pre-fix source vendored here | Fix commit |
|---|---|---|---|
| issue50 | NULL dereference: missing NULL check on `subtabstr` in `parse_keyval` | PRE-FIX commit `c5d2e37` | `fd82018f7939df1c6fd4c5a064d28221ddbec0d3` ("fix #50: crash on input") |

Files: toml.c, toml.h, byte-identical copies of that commit. Reproducer from
the issue: `[0]\n0.0=[]\n+.\n`.

tomlc99's second ground-truth bug, the recursion stack overflow in
`parse_array` / `parse_keyval` / `parse_inline_table` (issues #94, #95, #97,
#99; CVE-2026-16634), is UNFIXED at the pinned HEAD, so it needs no pre-fix
copy and none is vendored here.

Upstream: https://github.com/cktan/tomlc99, MIT; the repo is marked obsolete
upstream in favour of tomlc17. The upstream licence is vendored here as
LICENSE and applies to these files; the MIT licence at the repository root
covers only this project's own work. The fuller record is in
vendor/tomlc99/PROVENANCE.md.
