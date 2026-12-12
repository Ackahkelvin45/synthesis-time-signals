# Strategy evolution

- iter 1: acc=0.119 novelty=9 cap_mass=0.0 score=84.0 crash=False deviations=[] -> next: add_or_upweight_production (key_value)
- iter 2: acc=0.103 novelty=11 cap_mass=0.0 score=91.0 crash=False deviations=[] -> next: add_or_upweight_production (key_value)
- iter 3: acc=0.097 novelty=10 cap_mass=0.0 score=100.0 crash=False deviations=[] -> next: add_or_upweight_production (dotted_key)
- iter 4: acc=0.086 novelty=11 cap_mass=0.0 score=86.0 crash=False deviations=[] REGRESSION->rollback next: revert_last_edit (score 86.0 < best 100.0)
- iter 5: acc=0.127 novelty=14 cap_mass=0.0 score=174.0 crash=False deviations=[] -> next: add_or_upweight_production (integer)
