```python
from hypothesis import strategies as st
import json

# ---------- leaf strategies ----------

_safe_chars = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789"
    " _-.,:;!?@#$%&*()[]{}<>/|~`^+= "
)

_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x08", "\x09", "\x0a", "\x0b", "\x0c", "\x0d",
     "\x1f", "\x7f"]
)

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

_unicode_escape = st.tuples(st.just("\\u"), _hex4).map(lambda t: t[0] + t[1])

# lone surrogates (parser rejects) and valid surrogate pairs
_surrogate_escape = st.sampled_from(
    ["\\ud800", "\\udfff", "\\udc00", "\\ud83d\\ude00", "\\uD834\\uDD1E"]
)

_weird_unicode = st.sampled_from(
    ["\\u0000", "\\u001f", "\\u007f", "\\uffff", "\\u0001"]
)

_string_piece = st.one_of(
    st.text(alphabet=_safe_chars, min_size=0, max_size=8),
    _raw_control,
    _escapes,
    _unicode_escape,
    _surrogate_escape,
    _weird_unicode,
)

_string_body = st.lists(_string_piece, min_size=0, max_size=6).map("".join)

_json_string = st.tuples(st.just('"'), _string_body, st.just('"')).map(
    lambda t: t[0] + t[1] + t[2]
)

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=9).map(str),
    st.integers(min_value=1, max_value=10**30).map(str),
    st.sampled_from(["01", "007", "00"]),  # leading zeros (accepted)
)

_frac_part = st.one_of(
    st.just("."),
    st.tuples(st.just("."), st.text(alphabet="0123456789", min_size=1, max_size=10)).map(
        lambda t: t[0] + t[1]
    ),
)

_exp_part = st.one_of(
    st.just("e"),
    st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.text(alphabet="0123456789", min_size=1, max_size=6),
    ).map(lambda t: t[0] + t[1] + t[2]),
    st.sampled_from(["e309", "e308", "e-309", "e999", "E+999", "e01"]),
)

_sign = st.sampled_from(["", "-"])

_number = st.tuples(_sign, _int_part, _frac_part, _exp_part).map(
    lambda t: t[0] + t[1] + t[2] + t[3]
)

_hex_number = st.tuples(
    st.sampled_from(["", "-"]),
    st.just("0x"),
    st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=8),
).map(lambda t: t[0] + t[1] + t[2])

# malformed numbers the parser rejects
_bad_number = st.sampled_from(
    ["-", "+1", ".5", "-.5", "01.", "NaN", "Infinity", "-Infinity", "1e", "1e+", "0x", "-0x"]
)

# ---------- whitespace ----------

_ws = st.text(alphabet=" \t\n\r", min_size=0, max_size=3)

# ---------- recursive structure ----------

def _build_value(draw, children_or_leaf, max_depth):
    return draw(children_or_leaf)

_leaf = st.one_of(
    _json_string,
    _number,
    _hex_number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
    _bad_number,
)

def _make_recursive():
    return st.recursive(
        _leaf,
        lambda children: st.one_of(
            _make_array(children),
            _make_object(children),
        ),
        max_leaves=40,
    )

def _make_array(children):
    inner = st.lists(children, min_size=0, max_size=4)
    return st.tuples(
        st.just("["),
        inner,
        st.just("]"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2])

def _make_object(children):
    key = _json_string
    pair = st.tuples(key, st.just(":"), children).map(
        lambda t: t[0] + t[1] + t[2]
    )
    inner = st.lists(pair, min_size=0, max_size=4)
    return st.tuples(
        st.just("{"),
        inner,
        st.just("}"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2])

_value = _make_recursive()

# ---------- deep nesting near the 1000 limit ----------

def _deep_nesting():
    depth = st.integers(min_value=990, max_value=1010)
    opener = st.sampled_from(["[", "{"])
    return st.tuples(depth, opener).map(
        lambda t: _render_deep(t[0], t[1])
    )

def _render_deep(depth, opener):
    if opener == "[":
        return "[" * depth + "]" * depth
    # object nesting: {"a":{"a": ... null ... }}
    return '{"a":' * depth + "null" + "}" * depth

# ---------- malformed structural inputs ----------

_malformed = st.sampled_from([
    "",
    "[,]",
    "[1,]",
    "{,}",
    '{"a":1,}',
    '{"a" 1}',
    '{"a":}',
    "{a:1}",
    "'x'",
    '"unterminated',
    '{"a":1',
    "[1,2",
    "1 2",
    "1abc",
    "\ufeff1",
    "\x001",
])

# ---------- top-level ----------

_top = st.one_of(
    _value,
    _deep_nesting(),
    _malformed,
    st.tuples(_ws, _value, _ws).map(lambda t: t[0] + t[1] + t[2]),
    st.tuples(_value, st.text(alphabet=_safe_chars, min_size=1, max_size=5)).map(
        lambda t: t[0] + t[1]
    ),
    st.tuples(st.just("\x00"), _value).map(lambda t: t[0] + t[1]),
    # exercise whitespace handling between all structural tokens
    st.tuples(
        st.just("["), _ws, _value, _ws, st.just(","), _ws, _value, _ws, st.just("]")
    ).map(lambda t: "".join(t)),
    st.tuples(
        st.just("{"), _ws, _json_string, _ws, st.just(":"), _ws, _value, _ws, st.just("}")
    ).map(lambda t: "".join(t)),
    # exercise whitespace before/after top-level scalars and around colons/commas
    st.tuples(
        _ws, _json_string, _ws, st.just(":"), _ws, _value, _ws, st.just(","),
        _ws, _json_string, _ws, st.just(":"), _ws, _value, _ws
    ).map(lambda t: "{" + "".join(t) + "}"),
    st.tuples(
        _ws, _value, _ws, st.just(","), _ws, _value, _ws, st.just(","),
        _ws, _value, _ws
    ).map(lambda t: "[" + "".join(t) + "]"),
    # truncated / boundary structural errors
    st.sampled_from([
        "[", "]", "{", "}", "[[]", "{{}}", '{"a":1}}', "[[1,2],[3,4]",
        '{"a":{"b":{"c":null}}}', "[1,2,3,]", '{"a":1,"a":2}',
        '{"":""}', '[]', '{}', '""', "0", "-0", "1.0", "1e0",
    ]),
)

# ---------- improve_strategy: exercise unterminated strings, escapes at end,
# truncated deep nesting, and token-boundary whitespace edge cases to raise
# branch coverage on error paths. ----------

_improve_strategy = st.one_of(
    # unterminated strings and dangling escapes at EOF
    st.sampled_from([
        '"', '"abc', '"abc\\', '"abc\\"', '"\\u', '"\\u12', '"\\u123',
        '"\\u123g"', '"\\x"', '"\\q"', '"\\', '\\', '"a\x00',
    ]),
    # deep nesting that is truncated / mismatched near the limit
    st.tuples(
        st.integers(min_value=990, max_value=1010),
        st.sampled_from(["left", "mismatch", "extra_close"]),
    ).map(lambda t: _render_truncated_deep(t[0], t[1])),
    # numbers truncated at each token boundary
    st.sampled_from([
        "-", "-.", "-.e", "0.", "0.e", "0e", "0e+", "0e-", "00.",
        "1.2.3", "1e1e1", "--1", "1-", "1+", "0xG", "0x1G", "-0x",
        "1E", "1E+", "1E-", "1.0e", "1.0e+",
    ]),
    # whitespace-only and whitespace between structural tokens (edge cases)
    st.tuples(
        _ws, st.sampled_from(["", ",", ":", "[", "]", "{", "}"]), _ws
    ).map(lambda t: t[0] + t[1] + t[2]),
    # trailing garbage after a valid value
    st.tuples(
        _value, st.sampled_from([" ", ",", ":", "]", "}", "x", "\x00", "\n", "\\"])
    ).map(lambda t: t[0] + t[1]),
    # leading garbage before a valid value
    st.tuples(
        st.sampled_from([",", ":", "]", "}", "x", "\x00", "\\", "\ufeff"]), _value
    ).map(lambda t: t[0] + t[1]),
)

def _render_truncated_deep(depth, mode):
    if mode == "left":
        return "[" * depth
    if mode == "mismatch":
        return "[" * depth + "]" * (depth - 1) + "}"
    # extra_close
    return "[" * depth + "]" * (depth + 1)

_top = st.one_of(_top, _improve_strategy)

strategy = _top
```