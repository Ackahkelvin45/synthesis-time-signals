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

# ---------- targeted error-branch generators ----------

# Strings with specific escape/encoding edge cases to hit the string-decoder
# branches (surrogate pairing, incomplete \u, invalid hex, etc.).
_string_edges = st.sampled_from([
    '"\\u"', '"\\u0"', '"\\u00"', '"\\u000"',
    '"\\u0000"', '"\\uD800"', '"\\uDC00"', '"\\uD800\\uDC00"',
    '"\\uDBFF\\uDFFF"', '"\\uD800\\uD800"', '"\\uDC00\\uD800"',
    '"\\uD800x"', '"x\\uDC00"',
    '"\\uD800\\u"', '"\\uD800\\uDC"',
    '"\\x"', '"\\x41"', '"\\uGGGG"', '"\\u123"',
    '"\\', '"\\\\"', '"\\""', '"\\/"',
    '"\\b\\f\\n\\r\\t"',
    '"\\u00e9"', '"\\u00E9"',
    '"\x00\x00"', '"\\u0000\\u0000"',
    '"' + "a" * 300 + '"',
])

# Numbers that stress the numeric decoder branches (overflow, underflow,
# sign handling, exponent extremes, hex boundaries).
_number_edges = st.sampled_from([
    "1e308", "1e309", "-1e309", "1.8e308", "-1.8e308",
    "1e-308", "1e-324", "1e-325", "4.9e-324", "5e-324",
    "2.2250738585072014e-308",
    "1.7976931348623157e308",
    "0xFFFFFFFFFFFFFFFF", "0x7FFFFFFFFFFFFFFF",
    "0x8000000000000000", "0x10000000000000000",
    "-0x1", "0x0", "0X1", "0x_1",
    "1e+308", "1e-308", "1E308",
    "9007199254740993", "9007199254740992",
    "-9223372036854775808", "9223372036854775807",
    "18446744073709551616",
    "0.000000000000000000000000000001",
    "1" + "0" * 400,
    "-" + "0" * 400,
])

# Object/array structural defects targeting specific parser branches.
_structural_edges = st.sampled_from([
    '{"a":1,"a":2}',       # duplicate keys
    '{"":1}',              # empty key
    '{"a":1 "b":2}',       # missing comma
    '{"a":1:2}',           # extra colon
    '[1 2]',               # missing comma
    '[1:2]',               # colon in array
    '{"a":[}',             # mismatched
    '[{]',                 # mismatched
    '{"a":{}}',            # nested empty obj
    '[[[]]]',              # nested empty arr
    '{"a":1}{"b":2}',      # two objects (accepted, stops)
    '[1][2]',              # two arrays
    '{}[]',                # empty obj then arr
    '{"a":true,"b":false,"c":null}',
    '{"a":-0}', '{"a":-0.0}',
    '{"a":1e0}',
    '{"a" : 1 }',          # whitespace variants
    '{\t"a"\n:\r1\f}',
    '[\t1\n,\r2\f]',
    '{"a":"\\uD800"}',
    '{"a":"\\uDC00"}',
    '{"a":"\\uD800\\uDC00"}',
    '{"a":"\\uD800\\uD800"}',
    '{"a":"\\uD800\\uDC00\\uDC00"}',
    '{"a":"\\uD800\\uD800\\uDC00"}',
])

# Deeply nested *mixed* structures to exercise recursion through both
# object and array paths near the depth limit.
_mixed_deep = st.integers(min_value=490, max_value=505).map(
    lambda d: ('{"a":[' * d) + "0" + ("]}" * d)
)

# ---------- whitespace-rich structural generator (improve_strategy) ----------
# The parser has many whitespace-skipping branches between tokens; the current
# strategy only sprinkles whitespace at a few fixed spots. This generator
# interleaves random whitespace runs between every structural token to exercise
# those skip-whitespace branches.
_ws_run = st.text(alphabet=" \t\n\r", min_size=0, max_size=5)

def _ws_pairs():
    return st.lists(_ws_run, min_size=0, max_size=8)

def _ws_obj():
    # each item is a 6-tuple: (leading ws, key, ws, colon, ws, value, trailing ws)
    # build as a 7-tuple to match the unpacking below
    return st.tuples(
        _ws_run, st.lists(
            st.tuples(_ws_run, _string(), _ws_run, st.just(":"), _ws_run,
                      st.one_of(_number(), _string(),
                                st.sampled_from(["true", "false", "null"])),
                      _ws_run),
            min_size=0, max_size=5,
        ), _ws_run,
    ).map(lambda t: t[0] + "{" + ",".join(
        a + b + c + d + e + f + g for (a, b, c, d, e, f, g) in t[1]
    ) + "}" + t[2])

def _ws_arr():
    return st.tuples(
        _ws_run, st.lists(
            st.tuples(_ws_run,
                      st.one_of(_number(), _string(),
                                st.sampled_from(["true", "false", "null"])),
                      _ws_run),
            min_size=0, max_size=5,
        ), _ws_run,
    ).map(lambda t: t[0] + "[" + ",".join(
        a + b + c for (a, b, c) in t[1]
    ) + "]" + t[2])

_ws_structural = st.one_of(_ws_obj(), _ws_arr())

# ---------- NEW: whitespace between every token in recursive values ----------
# Builds arbitrary nested values where each structural token is surrounded by
# random whitespace runs. This targets the parser's whitespace-skipping
# branches throughout the grammar (after '{', around ':', ',' separators,
# after '[', before closing brackets, etc.), which the fixed-spot generators
# above only partially cover.
def _ws_interleaved(depth):
    ws = _ws_run
    scalar = st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
    )
    if depth <= 0:
        return scalar
    child = _ws_interleaved(depth - 1)

    def _obj():
        pair = st.tuples(
            ws, _string(), ws, st.just(":"), ws, child, ws
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])
        return st.tuples(
            ws, st.just("{"), ws,
            st.lists(pair, min_size=0, max_size=4).map(
                lambda ps: (ws.example() if False else "").join([]) or ",".join(
                    [p for p in ps]
                )
            ),
            ws, st.just("}"), ws,
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])

    def _arr():
        elem = st.tuples(ws, child, ws).map(lambda t: t[0] + t[1] + t[2])
        return st.tuples(
            ws, st.just("["), ws,
            st.lists(elem, min_size=0, max_size=4).map(
                lambda xs: ",".join(xs)
            ),
            ws, st.just("]"), ws,
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])

    return st.one_of(scalar, _obj(), _arr())

# commas between ws-wrapped pairs already include trailing ws; add explicit
# comma separators by joining with "," — the trailing ws of each item plus the
# leading ws of the next already cover the "after comma" branch.
_ws_interleaved_top = _ws_interleaved(3)

strategy = st.one_of(
    _value,
    _deep_variants,
    _malformed,
    _bad_numbers,
    _near_valid,
    _string_edges,
    _number_edges,
    _structural_edges,
    _mixed_deep,
    _ws_structural,
    _ws_interleaved_top,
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