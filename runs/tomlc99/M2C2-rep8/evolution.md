# Strategy evolution

- iter 1: build rejected (strategy does not parse: unterminated string literal (detected at line 46) (<unknown>, line 46)) -> rollback
- iter 2: acc=0.137 novelty=20 cap_mass=0.0 score=155.0 crash=False deviations=[] -> next: add_or_upweight_production (integer)
- iter 3: acc=0.12 novelty=20 cap_mass=0.0 score=155.0 crash=False deviations=[] -> next: add_or_upweight_production (integer)
- iter 4: acc=0.097 novelty=10 cap_mass=0.0 score=125.0 crash=False deviations=[] REGRESSION->rollback next: revert_last_edit (score 125.0 < best 155.0)
- iter 5: acc=0.066 novelty=8 cap_mass=0.0 score=138.0 crash=False deviations=[] REGRESSION->rollback next: revert_last_edit (score 138.0 < best 155.0)
