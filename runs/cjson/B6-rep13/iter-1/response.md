```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

def _hex4():
    return st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

def _unicode_escape():
    return st.builds(lambda h: "\\u" + h, _hex4())

def _simple_escape():
    return st.sampled_from(["\\\"", "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

def _escape_seq():
    return st.one_of(_simple_escape(), _unicode_escape())

# safe codepoints per grammar (exclude quote, backslash, control)
_safe_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\\"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                         '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

# raw control bytes / NUL allowed by parser inside strings (deviation)
_raw_control = st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"])

_string_body_piece = st.one_of(
    _safe_char,
    _escape_seq(),
    _raw_control,
)

def _quoted_string():
    return st.builds(
        lambda parts: '"' + "".join(parts) + '"',
        st.lists(_string_body_piece, max_size=12),
    )

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda d, rest: d + rest,
              st.integers(min_value=1, max_value=9).map(str),
              st.text(alphabet="0123456789", max_size=6)),
)

_frac_part = st.one_of(
    st.just(""),
    st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6)),
)

_exp_part = st.one_of(
    st.just(""),
    st.builds(
        lambda e, sign, d: e + sign + d,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.text(alphabet="0123456789", min_size=1, max_size=4),
    ),
)

def _valid_number():
    return st.builds(
        lambda sign, i, f, e: sign + i + f + e,
        st.sampled_from(["", "-"]),
        _int_part,
        _frac_part,
        _exp_part,
    )

# extreme magnitudes / overflow
_extreme_number = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-400", "0e0", "0E+0", "-0",
    "1e999999999", "123456789012345678901234567890",
    "1.7976931348623157e308", "5e-324", "1e2147483647",
])

# malformed numbers (parser may accept some, reject others)
_bad_number = st.sampled_from([
    "+1", ".5", "-", "01", "00", "007", "1.", "0x10", "0x", "1e", "1e+",
    "NaN", "Infinity", "-Infinity", "1..2", "1.2.3", "--1", "+-1",
    "1e309x", "0b101", "1_000",
])

# ---------- recursive value ----------

_json_value = None  # filled after recursion

def _make_value_strategies():
    leaf = st.one_of(
        _quoted_string(),
        _valid_number(),
        _extreme_number(),
        st.sampled_from(["true", "false", "null"]),
    )
    return leaf

def _join(parts):
    return "".join(parts)

# We build obj/arr with recursive, using tuples mapped to strings.

def _pair():
    # STRING ':' value
    return st.builds(
        lambda k, v: k + ":" + v,
        _quoted_string(),
        _json_value,
    )

def _obj():
    pairs = st.lists(_pair(), max_size=5)
    return st.builds(
        lambda ps: "{" + ",".join(ps) + "}",
        pairs,
    )

def _arr():
    items = st.lists(_json_value, max_size=5)
    return st.builds(
        lambda xs: "[" + ",".join(xs) + "]",
        items,
    )

def _recursive_value():
    return st.recursive(
        _make_value_strategies(),
        lambda children: st.one_of(_obj(), _arr()),
        max_leaves=20,
    )

# ---------- deep nesting near the 1000 limit ----------

def _deep_array(depth):
    return "[" * depth + "]" * depth

def _deep_object(depth):
    return "{" + '"k":' * depth + "null" + "}" * depth

_deep_nesting = st.sampled_from([
    _deep_array(999),
    _deep_array(1000),
    _deep_array(1001),
    _deep_object(999),
    _deep_object(1000),
    _deep_object(1001),
    "[" * 500 + "]" * 500,
    "[" * 100 + "]" * 100,
])

# mixed deep
def _mixed_deep():
    return "[" * 500 + "{" + '"a":' * 500 + "0" + "}" * 500 + "]" * 500

_mixed_deep_strat = st.just(_mixed_deep())

# ---------- malformed near-valid ----------

_malformed = st.sampled_from([
    "", " ", "\n", ",", ":", "{", "}", "[", "]", "{}extra", "[]]",
    "{,}", "[,]", "[1,]", '{"a":1,}', '{"a" 1}', '{"a":}', '{"a"}',
    '[1 2]', '{"a":1 "b":2}', '"unterminated', '"\\', '"\\u12"',
    '"\\ud800"', '"\\udc00"', '"\\ud800\\udc00"', '"\\uD83D\\uDE00"',
    'tru', 'fals', 'nul', 'True', 'NULL',
    "'single'", "{'a':1}", "{a:1}", "{1:2}",
    '{"a":1}{"b":2}', "1 2", "1abc", "nullx",
    "\ufeff1", "\ufeff{}", "\ufeff",
    '{"a":1,"a":2}', "[1,[2,[3]]]",
    '{"":""}', '{"a":"\\u0000"}',
    '"a\x00b"', '"\x01\x02"', '"\x7f"',
    '{"a":\x00}', "[\x00]",
    '{"a":1}\x00',
    "1\x00",
    '{"a":1}\n{"b":2}',
    '{"a":01}', '{"a":.5}', '{"a":+1}', '{"a":-}',
    '{"a":1.}', '{"a":0x10}', '{"a":1e309}',
    '{"a":NaN}', '{"a":Infinity}',
    '{"a":"\\uZZZZ"}', '{"a":"\\x41"}',
    '{"a":"\\"}',
    "[1,2,3,]", '{"a":1,"b":2,}',
    '{"a":1,, "b":2}', '[1,,2]',
])

# ---------- combine ----------

_value_strat = st.one_of(
    _recursive_value(),
    _deep_nesting,
    _mixed_deep_strat,
    _bad_number,
    _malformed,
)

# top-level: value optionally followed by trailing content (accepted)
_trailing = st.one_of(
    st.just(""),
    st.just("\x00"),
    st.just("abc"),
    st.just(" 1 2"),
    st.just("\n"),
    st.text(alphabet="{}[],:\"0123456789abcdef \t\n\x00", max_size=8),
)

strategy = st.builds(
    lambda v, t: v + t,
    _value_strat,
    _trailing,
)
```