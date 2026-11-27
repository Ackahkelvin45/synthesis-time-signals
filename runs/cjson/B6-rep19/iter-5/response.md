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
    # surrogate pairs (valid) and lone surrogates (invalid) to stress unicode handling
    surrogate_pair = st.builds(
        lambda hi, lo: "\\u" + hi + "\\u" + lo,
        st.sampled_from(["d800", "dbff", "dc00", "dfff"]),
        st.sampled_from(["dc00", "dfff", "d800", "e000"]),
    )
    return st.one_of(simple, uni, surrogate_pair)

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

# structured mutations: take a valid value and corrupt it in a targeted way
def _mutate(s):
    ops = [
        lambda x: x[:-1] if x else x,                       # truncate last char
        lambda x: x[1:] if x else x,                        # drop first char
        lambda x: x.replace('"', "'", 1),                   # swap quote
        lambda x: x.replace(",", ",,", 1),                  # duplicate comma
        lambda x: x.replace(":", "", 1),                    # drop colon
        lambda x: x + "]",                                  # extra closer
        lambda x: "]" + x,                                  # stray closer
        lambda x: x + ",",                                  # trailing comma
        lambda x: x.replace("0", "01", 1),                  # leading zero
        lambda x: x.replace('"', '\\"', 1),                 # stray escape
    ]
    return st.tuples(st.just(s), st.sampled_from(ops)).map(lambda t: t[1](t[0]))

_mutated = _value.flatmap(_mutate)

# IMPROVEMENT: targeted deep-nesting family that stresses recursion/stack limits
# and mixes valid/invalid deep structures with varying shapes and near-limit depths.
def _deep_any():
    d = st.integers(min_value=1, max_value=1005)
    kind = st.sampled_from(["arr", "obj", "mixed", "arr_unterm", "obj_unterm", "arr_extra"])
    def build(dd, kk):
        if kk == "arr":
            return "[" * dd + "0" + "]" * dd
        if kk == "obj":
            return '{"a":' * dd + "0" + "}" * dd
        if kk == "mixed":
            opener = "".join("[{\"k\":"[i % 5] for i in range(dd))
            closer = "".join("]}"[i % 2] for i in range(dd))
            return opener + "0" + closer
        if kk == "arr_unterm":
            return "[" * dd + "0"
        if kk == "obj_unterm":
            return '{"a":' * dd + "0"
        if kk == "arr_extra":
            return "[" * dd + "0" + "]" * (dd + 3)
        return "0"
    return st.tuples(d, kind).map(lambda t: build(t[0], t[1]))

# IMPROVEMENT: string-focused stress for the parser's string scanner
def _string_stress():
    long_plain = st.integers(min_value=0, max_value=4096).map(lambda n: '"' + "a" * n + '"')
    many_escapes = st.integers(min_value=1, max_value=512).map(
        lambda n: '"' + "\\n" * n + '"'
    )
    long_unicode = st.integers(min_value=1, max_value=256).map(
        lambda n: '"' + "\\u00e9" * n + '"'
    )
    embedded_quote = st.integers(min_value=0, max_value=64).map(
        lambda n: '"' + ("a" * n) + '\\"' + ("b" * n) + '"'
    )
    return st.one_of(long_plain, many_escapes, long_unicode, embedded_quote)

# IMPROVEMENT: number stress for numeric parsing edge cases
def _number_stress():
    big_int = st.integers(min_value=1, max_value=2048).map(lambda n: "1" + "0" * n)
    big_neg = st.integers(min_value=1, max_value=2048).map(lambda n: "-1" + "0" * n)
    long_frac = st.integers(min_value=1, max_value=1024).map(lambda n: "0." + "1" * n)
    long_exp = st.integers(min_value=1, max_value=16).map(
        lambda n: "1e" + "9" * n
    )
    return st.one_of(big_int, big_neg, long_frac, long_exp)

# IMPROVEMENT (the one change): widen the near-limit depth sweep around the
# common recursion limits (127/128, 255/256, 511/512, 1023/1024) instead of
# only sweeping a single band at ~1000, and include both valid and slightly
# over-limit shapes so the parser's depth handling is exercised across the
# whole range of plausible stack guards.
def _depth_boundaries():
    depths = st.one_of(
        st.integers(min_value=1000, max_value=1030),
        st.integers(min_value=1018, max_value=1030),
        st.integers(min_value=250, max_value=260),
        st.integers(min_value=506, max_value=516),
        st.integers(min_value=120, max_value=132),
        st.integers(min_value=1, max_value=64),
    )
    shapes = st.sampled_from([
        lambda d: "[" * d + "0" + "]" * d,
        lambda d: '{"a":' * d + "0" + "}" * d,
        lambda d: "[" * d + "0" + "]" * (d + 1),
        lambda d: "[" * d + "0" + "]" * (d - 1 if d > 0 else 0),
        lambda d: "[" * d + "0",
        lambda d: '{"a":' * d + "0",
        lambda d: "[" * d + "0" + "]" * d + "x",
    ])
    return st.tuples(depths, shapes).map(lambda t: t[1](t[0]))

# IMPROVEMENT (the one change): grammar-aware "structural" generator that
# builds valid JSON from the actual grammar (objects/arrays/strings/numbers)
# with controllable nesting depth, then optionally applies a single targeted
# corruption. This yields far more deep-but-valid and near-valid documents
# than mutating a random top-level value, exercising the parser's recursive
# descent, key/value handling, and error recovery in realistic shapes.
def _structural_value():
    scalar = st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
    )
    # depth is small here; deep coverage is handled by _depth_boundaries
    return st.recursive(
        scalar,
        lambda children: st.one_of(
            st.builds(
                lambda xs: "[" + ",".join(xs) + "]",
                st.lists(children, min_size=0, max_size=5),
            ),
            st.builds(
                lambda ps: "{" + ",".join(ps) + "}",
                st.lists(
                    st.tuples(_string(), st.just(":"), children).map(
                        lambda t: t[0] + t[1] + t[2]
                    ),
                    min_size=0, max_size=5,
                ),
            ),
        ),
        max_leaves=30,
    )

def _structural_mutated():
    corruptions = st.sampled_from([
        lambda x: x[:-1] if x else x,
        lambda x: x[1:] if x else x,
        lambda x: x.replace(",", ",,", 1),
        lambda x: x.replace(":", "", 1),
        lambda x: x + ",",
        lambda x: "]" + x,
        lambda x: x.replace('"', "'", 1),
        lambda x: x.replace("[", "[,", 1),
        lambda x: x.replace("{", '{"k":', 1),
    ])
    return st.tuples(_structural_value(), corruptions).map(lambda t: t[1](t[0]))

strategy = st.one_of(
    _value,
    _deep_arrays,
    _deep_objects,
    _deep_any(),
    _depth_boundaries(),
    _malformed,
    _bad_numbers,
    _mutated,
    _string_stress(),
    _number_stress(),
    _structural_mutated(),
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