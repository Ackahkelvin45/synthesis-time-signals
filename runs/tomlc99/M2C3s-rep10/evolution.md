# Strategy evolution

- iter 1: build rejected (dunder attribute access: __name__) -> rollback
- iter 2: build rejected (dunder attribute access: __str__) -> rollback
- iter 3: build rejected (import: TypeError: 'LazyStrategy' object is not callable) -> rollback
- iter 4: build rejected (strategy does not parse: unterminated string literal (detected at line 153) (<unknown>, line 153)) -> rollback
- iter 5: build rejected (disallowed import: random) -> rollback
