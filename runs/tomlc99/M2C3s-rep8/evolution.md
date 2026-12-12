# Strategy evolution

- iter 1: build rejected (disallowed import: math) -> rollback
- iter 2: build rejected (disallowed import: random) -> rollback
- iter 3: acc=0.083 novelty=11 cap_mass=0.0 score=65.4 crash=False deviations=[] -> next: increase_branch_coverage (branch coverage is 65.4%; reach parser code the current inputs never execute)
- iter 4: acc=0.043 novelty=3 cap_mass=0.067 score=62.4 crash=False deviations=[] -> next: increase_branch_coverage (branch coverage is 62.4%; reach parser code the current inputs never execute)
- iter 5: acc=0.054 novelty=7 cap_mass=0.0 score=58.4 crash=False deviations=[] REGRESSION->rollback next: revert_last_edit (score 58.4 < best 65.4)
