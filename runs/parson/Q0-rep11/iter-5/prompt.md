Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Leaf building blocks
# ---------------------------------------------------------------------------

# Safe printable characters that may appear raw inside a JSON string.
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # avoid lone surrogates in raw text
    blacklist_characters='"\x00\\',
)
_safe_text = st.text(_safe_chars, max_size=8)

# Escape sequences allowed inside strings.
_short_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_hex4 = st.text("0123456789abcdefABCDEF", min_size=4, max_size=4)
_unicode_escapes = st.builds(lambda h: "\\u" + h, _hex4)

# Surrogate escapes (lone high/low and valid pairs).
_surrogate_escapes = st.one_of(
    st.builds(lambda h: "\\u" + h, st.sampled_from(["D800", "DBFF", "DC00", "DFFF", "d800", "dc00"])),
    st.builds(
        lambda hi, lo: "\\u" + hi + "\\u" + lo,
        st.sampled_from(["D800", "D83D", "DBFF"]),
        st.sampled_from(["DC00", "DE00", "DFFF"]),
    ),
)

_escapes = st.one_of(_short_escapes, _unicode_escapes, _surrogate_escapes)

_string_piece = st.one_of(_safe_text, _escapes)

# A quoted JSON string. Sometimes the interior is empty or a lone escape.
_string = st.one_of(
    st.just('""'),
    st.builds(lambda s: '"' + s + '"', _string_piece),
    st.builds(lambda parts: '"' + "".join(parts) + '"', st.lists(_string_piece, max_size=6)),
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_int = st.one_of(
    st.just("0"),
    st.builds(lambda d, r: d + r, st.sampled_from("123456789"), st.text("0123456789", max_size=20)),
)

_frac = st.builds(lambda d: "." + d, st.text("0123456789", min_size=1, max_size=20))

_exp = st.builds(
    lambda e, s, d: e + s + d,
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text("0123456789", min_size=1, max_size=20),
)

_extreme_exponents = st.sampled_from(
    ["e308", "e309", "e-309", "e-400", "e999", "E309", "e+308", "e-323", "e308", "e400"]
)

_number = st.one_of(
    _int,
    st.builds(lambda i, f: i + f, _int, _frac),
    st.builds(lambda i, e: i + e, _int, _exp),
    st.builds(lambda i, f, e: i + f + e, _int, _frac, _exp),
    st.builds(lambda i, e: i + e, _int, _extreme_exponents),
    # overflow / extreme magnitudes
    st.sampled_from(
        ["1e309", "-1e309", "1e400", "-1e400", "1e999", "0e999", "-0e-999",
         "1.7976931348623157e308", "1.7976931348623159e308", "5e-324", "1e-400",
         "-0", "0.0", "123456789012345678901234567890"]
    ),
)

# ---------------------------------------------------------------------------
# Malformed / near-valid fragments
# ---------------------------------------------------------------------------

_malformed = st.sampled_from([
    # double commas / trailing commas
    "[1,,2]", "[1,2,]", '{"a":1,,"b":2}', '{"a":1,}',
    # missing colons
    '{"a" 1}', '{"a"1}', '{"a":}', '{:1}',
    # unterminated strings
    '"abc', '{"a":"b}', '[1,"x]',
    # leading + / .5 / 01
    "+1", ".5", "-.5", "01", "-01", "1.", "1.e5", "00", "+.5",
    # lone sign
    "-", "-.", "+", ".",
    # broken brackets
    "{", "}", "[", "]", "{{}}", "[[1]", '{"a":}',
    # trailing content (accepted by parser)
    "1abc", "1 garbage", "[]xyz", "{}trailing", "nullx", "true false",
    # stray escapes
    '"\\u12"', '"\\uZZZZ"', '"\\x"', '"\\"',
])

# ---------------------------------------------------------------------------
# Recursive grammar: value = string | number | obj | arr | true/false/null
# ---------------------------------------------------------------------------

_depth_choices = st.one_of(
    st.integers(min_value=0, max_value=6),
    st.sampled_from([2030, 2040, 2045, 2046, 2047, 2048, 2049, 2050, 2060]),
)

_key = _string

def _pair(key, value):
    return key + ":" + value

_pair_strategy = st.builds(_pair, _key, st.deferred(lambda: _value))

_obj = st.one_of(
    st.just("{}"),
    st.builds(
        lambda pairs: "{" + ",".join(pairs) + "}",
        st.lists(_pair_strategy, min_size=1, max_size=5),
    ),
)

_arr = st.one_of(
    st.just("[]"),
    st.builds(
        lambda vals: "[" + ",".join(vals) + "]",
        st.lists(st.deferred(lambda: _value), min_size=1, max_size=5),
    ),
)

_atom = st.one_of(
    _string,
    _number,
    st.sampled_from(["true", "false", "null"]),
    _malformed,
)

_value = st.one_of(_atom, _obj, _arr)

# Deep nesting near the parser cap: build "[" * d + atom + "]" * d
def _deep(d, inner):
    return "[" * d + inner + "]" * d

_deep_array = st.builds(
    _deep,
    _depth_choices,
    st.one_of(_atom, st.just("")),
)

_deep_object = st.builds(
    lambda d, inner: '{"k":' * d + inner + "}" * d,
    _depth_choices,
    st.one_of(_atom, st.just("")),
)

# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

_top_value = st.one_of(
    _value,
    _deep_array,
    _deep_object,
    st.just(""),
    st.just(" "),
)

# Occasionally append trailing content (parser ignores it).
_with_trailing = st.builds(
    lambda v, t: v + t,
    _top_value,
    st.sampled_from(["", "x", " garbage", "[]", "{}", "\n", " 1"]),
)

# IMPROVED: bias toward deeply nested near-cap structures and boundary cases,
# and include whitespace-padded variants to exercise the tokenizer.
_ws_pad = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  "])

_ws_wrapped = st.builds(
    lambda lead, v, trail: lead + v + trail,
    _ws_pad,
    _top_value,
    _ws_pad,
)

# Just-below / at / just-above the depth cap to probe recursion limits.
_boundary_depth = st.sampled_from([2046, 2047, 2048, 2049, 2050])
_boundary_deep = st.builds(
    lambda d, inner, kind: (
        "[" * d + inner + "]" * d
        if kind == 0
        else '{"k":' * d + inner + "}" * d
    ),
    _boundary_depth,
    st.one_of(_atom, st.just("")),
    st.integers(min_value=0, max_value=1),
)

# IMPROVED: mixed deep nesting (arrays wrapping objects and vice versa) near
# the cap, plus interleaved whitespace, to probe the recursive descent parser
# at structural boundaries beyond simple homogeneous nesting.
_mixed_depth = st.integers(min_value=1, max_value=1024)
_mixed_deep = st.builds(
    lambda d, inner, order: (
        "".join(("[{" if order else '{"k":[') for _ in range(d))
        + inner
        + "".join(("}]" if order else "]}" ) for _ in range(d))
    ),
    _mixed_depth,
    st.one_of(_atom, st.just("")),
    st.booleans(),
)

# IMPROVED: deep nesting with whitespace between brackets to stress the
# tokenizer's handling of insignificant whitespace at depth boundaries.
_ws_deep = st.builds(
    lambda d, inner, ws: "[" * d + ws + inner + ws + "]" * d,
    st.sampled_from([2047, 2048, 2049]),
    st.one_of(_atom, st.just("")),
    st.sampled_from(["", " ", "\n", "\t"]),
)

strategy = st.one_of(
    _top_value,
    _with_trailing,
    _ws_wrapped,
    _boundary_deep,
    _mixed_deep,
    _ws_deep,
).filter(lambda s: "\x00" not in s)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.