# Strategy evolution

- iter 1: acc=0.146 novelty=28 cap_mass=0.039 score=57.8 crash=False deviations=[] -> next: increase_branch_coverage (branch coverage is 57.8%; reach parser code the current inputs never execute)
- iter 2: acc=0.111 novelty=24 cap_mass=0.026 score=61.6 crash=False deviations=[] -> next: increase_branch_coverage (branch coverage is 61.6%; reach parser code the current inputs never execute)
- iter 3: acc=0.083 novelty=18 cap_mass=0.069 score=57.1 crash=False deviations=[] -> next: increase_branch_coverage (branch coverage is 57.1%; reach parser code the current inputs never execute)
- iter 4: acc=0.08 novelty=16 cap_mass=0.036 score=47.1 crash=False deviations=[] REGRESSION->rollback next: revert_last_edit (score 47.1 < best 61.6)
- iter 5: acc=0.14 novelty=16 cap_mass=0.0 score=47.9 crash=False deviations=[] REGRESSION->rollback next: revert_last_edit (score 47.9 < best 61.6)
