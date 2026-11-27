Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- building blocks ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    uni = st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet=_hex, min_size=4, max_size=4),
    )
    surrogate = st.builds(
        lambda h: "\\u" + h,
        st.sampled_from(["d800", "dbff", "dc00", "dfff", "D800", "DFFF"]),
    )
    return st.one_of(simple, uni, surrogate)

def _safe_char():
    # printable ASCII excluding quote and backslash
    return st.characters(
        blacklist_categories=("Cs", "Cc"),
        blacklist_characters='"\\',
    )

# string body: mix of safe chars, escapes, control bytes, NUL
_string_body = st.recursive(
    st.one_of(
        _safe_char(),
        _esc(),
        st.sampled_from(["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"]),
    ),
    lambda children: st.one_of(
        st.lists(children, min_size=1, max_size=8).map("".join),
    ),
    max_leaves=20,
)

def _string():
    return st.builds(lambda body: '"' + body + '"', _string_body)

# numbers: valid and edge cases
_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda s: "-" + s, st.just("0")),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=-(10**18), max_value=-1).map(str),
    # leading zeros (accepted by parser)
    st.builds(lambda d, r: "0" + d + r,
              st.sampled_from("0123456789"),
              st.text(alphabet="0123456789", max_size=5)),
    # hex (accepted)
    st.builds(lambda s: "0x" + s,
              st.text(alphabet=_hex, min_size=1, max_size=8)),
)

_frac = st.one_of(
    st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6)),
    st.just("."),  # trailing dot accepted
)

_exp = st.builds(
    lambda e, s, d: e + s + d,
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=4),
)

def _number():
    base = _int_part
    with_frac = st.tuples(base, _frac).map(lambda t: t[0] + t[1])
    with_exp = st.tuples(base, _exp).map(lambda t: t[0] + t[1])
    both = st.tuples(base, _frac, _exp).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(base, with_frac, with_exp, both)

# extreme magnitudes
_extreme_numbers = st.sampled_from([
    "1e309", "-1e309", "1e999999", "-1e999999",
    "1.7976931348623157e309",
    "1e-999999", "-1e-999999",
    "0e0", "0.0e0",
    "123456789012345678901234567890",
])

# malformed number-ish
_bad_numbers = st.sampled_from([
    "-", "+1", ".5", "-.5", "01", "00", "1e", "1e+", "1e-",
    "--1", "+-1", "1.2.3", "0x", "0xG", "1..2",
])

# ---------- recursive value ----------

def _value_strategy(depth_children):
    return st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
        depth_children,
    )

def _ws():
    return st.text(alphabet=" \t\n\r", max_size=3)

def _pair(value_strat):
    return st.tuples(_string(), _ws(), st.just(":"), _ws(), value_strat).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

def _obj(value_strat):
    empty = st.just("{}")
    nonempty = st.tuples(
        st.just("{"),
        st.lists(_pair(value_strat), min_size=1, max_size=6).map(lambda ps: ",".join(ps)),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(empty, nonempty)

def _arr(value_strat):
    empty = st.just("[]")
    nonempty = st.tuples(
        st.just("["),
        st.lists(value_strat, min_size=1, max_size=6).map(lambda xs: ",".join(xs)),
        st.just("]"),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(empty, nonempty)

# recursive with modest default depth
_value = st.recursive(
    st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
    ),
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=40,
)

# ---------- depth-targeted generator near 1000 ----------

def _deep(depth, opener, closer):
    return st.just(opener * depth + "0" + closer * depth)

_deep_arrays = st.integers(min_value=990, max_value=1005).map(
    lambda d: "[" * d + "0" + "]" * d
)
_deep_objects = st.integers(min_value=990, max_value=1005).map(
    lambda d: '{"a":' * d + "0" + "}" * d
)

# ---------- malformed "near valid" ----------

_malformed = st.sampled_from([
    '{"a":1,}',           # trailing comma in obj
    '[1,2,]',             # trailing comma in arr
    '{"a" 1}',            # missing colon
    '{"a":}',             # missing value
    '[,]',                # double comma
    '[1,,2]',             # double comma
    '{"a":1,, }',
    '"unterminated',      # unterminated string
    "'single'",           # single quotes
    '{a:1}',              # unquoted key
    '{"a":1',             # unterminated obj
    '[1,2',               # unterminated arr
    '{"a":"\\ud800"}',    # lone surrogate
    '{"a":"\\uZZZZ"}',    # invalid escape
    '{"a":"\\q"}',        # invalid escape
    'NaN',
    'Infinity',
    '-Infinity',
    'tru',
    'nul',
    '',
    '   ',
    '\x00',
    '\ufeff{"a":1}',      # BOM prefix (accepted)
    '1abc',               # trailing content (accepted)
    '1 2',                # two values (accepted)
    '\x00{"a":1}',        # NUL prefix
    '{"a":1}\x00',        # NUL suffix
])

# ---------- top-level combination ----------

_ws_top = st.text(alphabet=" \t\n\r", max_size=4)

def _with_ws(s):
    return st.tuples(_ws_top, st.just(s), _ws_top).map(lambda t: t[0] + t[1] + t[2])

# Deeply nested near-1000 structures with trailing/junk variants to hit
# recursion-depth and error branches that plain _deep misses.
_deep_variants = st.one_of(
    _deep_arrays,
    _deep_objects,
    st.integers(min_value=990, max_value=1005).map(
        lambda d: "[" * d + "0"  # unterminated deep array
    ),
    st.integers(min_value=990, max_value=1005).map(
        lambda d: "[" * d + "0" + "]" * (d - 1)  # one short
    ),
    st.integers(min_value=990, max_value=1005).map(
        lambda d: '{"a":' * d + "0" + "}" * (d - 1)  # unterminated deep obj
    ),
    st.integers(min_value=990, max_value=1005).map(
        lambda d: "[" * d + "]" * d  # empty nested
    ),
    st.integers(min_value=990, max_value=1005).map(
        lambda d: "[" * d + "1," + "]" * d  # trailing comma deep
    ),
    st.integers(min_value=990, max_value=1005).map(
        lambda d: "[" * d + "0" + "]" * d + "\x00"  # NUL suffix deep
    ),
)

# Structured near-valid mutations: valid value with one syntactic defect,
# to exercise error-recovery branches more systematically.
_near_valid = st.one_of(
    # valid value with a stray comma inserted at end of container
    st.tuples(_value, st.just(",")).map(lambda t: t[0] + t[1]),
    # valid value with a stray colon
    st.tuples(_value, st.just(":")).map(lambda t: t[0] + t[1]),
    # valid value wrapped in extra brackets (unbalanced)
    st.tuples(st.just("["), _value).map(lambda t: t[0] + t[1]),
    st.tuples(_value, st.just("]")).map(lambda t: t[0] + t[1]),
    st.tuples(st.just("{"), _value).map(lambda t: t[0] + t[1]),
    st.tuples(_value, st.just("}")).map(lambda t: t[0] + t[1]),
    # valid value with a raw control byte embedded
    st.tuples(_value, st.sampled_from(["\x01", "\x1f", "\x7f"])).map(
        lambda t: t[0] + t[1]
    ),
    # BOM-prefixed valid value
    st.tuples(st.just("\ufeff"), _value).map(lambda t: t[0] + t[1]),
)

strategy = st.one_of(
    _value,
    _deep_variants,
    _malformed,
    _bad_numbers,
    _near_valid,
    # valid value with surrounding whitespace
    st.tuples(_ws_top, _value, _ws_top).map(lambda t: t[0] + t[1] + t[2]),
    # valid value followed by junk (accepted: parser stops)
    st.tuples(_value, st.sampled_from(['abc', '\x00', ' 2', 'xyz', '\n'])).map(
        lambda t: t[0] + t[1]
    ),
    # valid value with NUL after
    st.tuples(_value, st.just("\x00")).map(lambda t: t[0] + t[1]),
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 78.41,
  "region_coverage_pct": 94.95
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.