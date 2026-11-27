```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(*parts):
    return "".join(parts)

# ---------- strings (JSON STRING) ----------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\',
).filter(lambda c: not ("\u0000" <= c <= "\u001f"))

_hex = st.sampled_from("0123456789abcdefABCDEF")

_unicode_escape = st.builds(
    lambda a, b, c, d: "\\u" + a + b + c + d,
    _hex, _hex, _hex, _hex,
)

# surrogate escapes: sometimes lone (parser rejects), sometimes valid pairs
_surrogate_escape = st.builds(
    lambda a, b, c, d: "\\u" + a + b + c + d,
    st.sampled_from("dD"), st.sampled_from("89abAB"), _hex, _hex,
)

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

# raw control / NUL byte inside a string (parser accepts)
_raw_control = st.sampled_from(["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"])

_string_piece = st.one_of(
    _safe_chars,
    _simple_escapes,
    _unicode_escape,
    _surrogate_escape,
    _raw_control,
)

_json_string = st.builds(
    lambda pieces: '"' + "".join(pieces) + '"',
    st.lists(_string_piece, max_size=8),
)

# malformed strings (unterminated)
_unterminated_string = st.builds(
    lambda pieces: '"' + "".join(pieces),
    st.lists(_string_piece, min_size=0, max_size=6),
)

# ---------- numbers ----------

_digits = st.sampled_from("0123456789")
_nonzero = st.sampled_from("123456789")

_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda a, b: a + b, _nonzero, st.text(_digits, max_size=18)),
    # leading zeros (accepted by parser)
    st.builds(lambda a, b: a + b, _digits, st.text(_digits, min_size=1, max_size=10)),
)

_frac_part = st.one_of(
    st.builds(lambda a: "." + a, st.text(_digits, min_size=1, max_size=10)),
    st.just("."),  # trailing dot (accepted)
)

_exp_part = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(_digits, min_size=1, max_size=6),
)

# extreme exponents incl overflow
_extreme_exp = st.sampled_from(
    ["e309", "e400", "e-400", "E999", "e+308", "e-308", "e999999", "e-999999"]
)

_sign = st.sampled_from(["", "-"])

_number = st.one_of(
    st.builds(lambda s, i: s + i, _sign, _int_part),
    st.builds(lambda s, i, f: s + i + f, _sign, _int_part, _frac_part),
    st.builds(lambda s, i, e: s + i + e, _sign, _int_part, _exp_part),
    st.builds(lambda s, i, f, e: s + i + f + e, _sign, _int_part, _frac_part, _exp_part),
    st.builds(lambda s, i, e: s + i + e, _sign, _int_part, _extreme_exp),
    # hex number (accepted by parser)
    st.builds(lambda s, d: s + "0x" + d, _sign, st.text(_hex, min_size=1, max_size=8)),
    # malformed numbers
    st.just("-"),
    st.just("+1"),
    st.just(".5"),
    st.just("01"),
    st.just("1."),
)

# ---------- recursive value / obj / arr ----------

_literals = st.sampled_from(["true", "false", "null"])
_bad_literals = st.sampled_from(["NaN", "Infinity", "-Infinity", "nul", "tru"])

_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", "\x00"])

def _ws_wrap(inner):
    return st.builds(lambda a, v, b: a + v + b, _ws, inner, _ws)

# malformed fragments usable at value position
_malformed_value = st.one_of(
    _bad_literals,
    _unterminated_string,
    st.just(""),
    st.just(","),
    st.just(":"),
    st.just("}"),
    st.just("]"),
)

# We build the recursive strategy.
# value := string | number | literal | obj | arr | malformed

def _make_value(children):
    return st.one_of(
        _json_string,
        _number,
        _literals,
        children,
    )

def _make_obj(value):
    pair = st.builds(
        lambda k, ws1, ws2, v: k + ws1 + ":" + ws2 + v,
        _json_string, _ws, _ws, value,
    )
    # malformed pair: missing colon
    bad_pair = st.builds(
        lambda k, ws1, v: k + ws1 + v,
        _json_string, _ws, value,
    )
    any_pair = st.one_of(pair, bad_pair)
    pairs = st.lists(any_pair, max_size=4)
    sep = st.sampled_from([",", ",,", ", ", " ,"])
    body = st.builds(
        lambda ps, sep: sep.join(ps),
        pairs, sep,
    )
    return st.builds(
        lambda a, b, c: "{" + a + b + c,
        _ws, body, _ws,
    ).map(lambda s: s + "}")

def _make_arr(value):
    elems = st.lists(value, max_size=4)
    sep = st.sampled_from([",", ",,", ", ", " ,"])
    body = st.builds(lambda es, sep: sep.join(es), elems, sep)
    return st.builds(
        lambda a, b, c: "[" + a + b + c,
        _ws, body, _ws,
    ).map(lambda s: s + "]")

# Deep nesting near the 1000 limit.
_deep_arr = st.integers(min_value=0, max_value=1005).map(
    lambda n: "[" * n + "]" * n
)
_deep_obj = st.integers(min_value=0, max_value=1005).map(
    lambda n: '{"a":' * n + "1" + "}" * n
)

_base_value = st.one_of(
    _json_string,
    _number,
    _literals,
    _malformed_value,
    _deep_arr,
    _deep_obj,
)

_recursive_value = st.recursive(
    _base_value,
    lambda children: st.one_of(
        _make_obj(children),
        _make_arr(children),
    ),
    max_leaves=20,
)

# ---------- top-level assembly ----------

_bom = st.sampled_from(["", "\ufeff"])

# trailing content after a complete value (parser accepts, stops early)
_trailing = st.one_of(
    st.just(""),
    st.text(max_size=8),
    st.just("abc"),
    st.just(" 1 2"),
    st.just("\x00"),
)

_top = st.builds(
    lambda bom, ws1, v, ws2, t: bom + ws1 + v + ws2 + t,
    _bom, _ws, _recursive_value, _ws, _trailing,
)

# empty / whitespace-only inputs (rejected)
_empty = st.one_of(
    st.just(""),
    st.text(" \t\n\r\x00", max_size=4),
)

# ---------- improve_strategy ----------
# Add structured edge-case generators to hit more parser branches:
# - container-specific malformed shapes (missing separators, unbalanced brackets)
# - deep nesting with trailing garbage / truncated closers
# - concatenated / truncated top-level values
# - object key edge cases (empty keys, duplicate keys, missing values)
# - array edge cases (leading/trailing/double commas, empty slots)
# - number/string boundary edge cases and whitespace-only separators
# - exact-boundary nesting depths (around typical recursion limits)

_malformed_container = st.one_of(
    # unbalanced brackets/braces
    st.builds(lambda n: "[" * n, st.integers(min_value=1, max_value=50)),
    st.builds(lambda n: "]" * n, st.integers(min_value=1, max_value=50)),
    st.builds(lambda n: "{" * n, st.integers(min_value=1, max_value=50)),
    st.builds(lambda n: "}" * n, st.integers(min_value=1, max_value=50)),
    # truncated deep nesting
    st.builds(
        lambda n: "[" * n + "1",
        st.integers(min_value=1, max_value=1000),
    ),
    st.builds(
        lambda n: '{"a":' * n + "1",
        st.integers(min_value=1, max_value=1000),
    ),
    # deep nesting with trailing garbage
    st.builds(
        lambda n, g: "[" * n + "]" * n + g,
        st.integers(min_value=0, max_value=1000),
        st.sampled_from(["x", "]", "}", ",", "1", "\x00", " {}"]),
    ),
    # object with missing colon/value
    st.builds(
        lambda k, w: "{" + k + w + "}",
        _json_string, _ws,
    ),
    st.builds(
        lambda k: "{" + k + ":}",
        _json_string,
    ),
    # array edge cases
    st.just("[,]"),
    st.just("[1,]"),
    st.just("[,1]"),
    st.just("[1,,2]"),
    st.just("[]"),
    st.just("{}"),
    st.just("{,}"),
    st.just('{"a":1,}'),
    st.just('{"a":1 "b":2}'),
    # concatenated top-level values
    st.builds(
        lambda a, b: a + b,
        st.sampled_from(["1", "true", "null", '"x"', "[]", "{}"]),
        st.sampled_from(["1", "true", "null", '"x"', "[]", "{}", "x", "}"]),
    ),
    # leading garbage before a value
    st.builds(
        lambda g, v: g + v,
        st.sampled_from(["x", "]", "}", ",", ":", "nul", "tru"]),
        st.sampled_from(["1", "true", "null", '"x"', "[]", "{}"]),
    ),
    # NEW: exact-boundary nesting depths (recursion-limit transitions)
    st.builds(
        lambda n: "[" * n + "]" * n,
        st.sampled_from([1, 2, 63, 64, 127, 128, 255, 256, 511, 512, 999, 1000, 1001]),
    ),
    st.builds(
        lambda n: '{"a":' * n + "1" + "}" * n,
        st.sampled_from([1, 2, 63, 64, 127, 128, 255, 256, 511, 512, 999, 1000, 1001]),
    ),
    # NEW: mixed open/close imbalance with content
    st.builds(
        lambda a, b: "[" * a + "1" + "]" * b,
        st.integers(min_value=0, max_value=20),
        st.integers(min_value=0, max_value=20),
    ),
    st.builds(
        lambda a, b: '{"a":' * a + "1" + "}" * b,
        st.integers(min_value=0, max_value=20),
        st.integers(min_value=0, max_value=20),
    ),
    # NEW: object key edge cases
    st.just('{"":1}'),
    st.just('{"":""}'),
    st.just('{"a":1,"a":2}'),
    st.just('{"a":1,"a":2,"a":3}'),
    st.just('{"a"}'),
    st.just('{"a":}'),
    st.just('{:1}'),
    st.just('{"a"::1}'),
    st.just('{"a":1:2}'),
    st.just('{"a":1,,"b":2}'),
    st.just('{"a" 1}'),
    st.builds(
        lambda k: "{" + k + "}",
        _json_string,
    ),
    # NEW: array edge cases
    st.just("[,]"),
    st.just("[,,]"),
    st.just("[,,,]"),
    st.just("[1 2]"),
    st.just("[1 2 3]"),
    st.just("[1,,,]"),
    st.just("[,]"),
    st.builds(
        lambda es: "[" + es + "]",
        st.text(st.sampled_from(", 1"), max_size=8),
    ),
    # NEW: whitespace-only separators inside containers
    st.builds(
        lambda a, b, c: "{" + a + ":" + b + "}",
        _json_string, _ws,
    ),
    # NEW: number boundary edge cases at top level
    st.sampled_from([
        "1e308", "1e309", "-1e309", "1e-308", "1e-400",
        "0.0000000000000000001", "1" * 40, "0" + "0" * 20,
        "-0", "-0.0", "-0e0", "0x0", "-0x0", "0x" + "f" * 16,
        "1E+308", "1E-308", "123456789012345678901234567890",
    ]),
    # NEW: string boundary edge cases at top level
    st.sampled_from([
        '"\\u0000"', '"\\uD800"', '"\\uDC00"', '"\\uD800\\uDC00"',
        '"\\uD800\\uD800"', '"\\uDBFF\\uDFFF"', '"\\uFFFF"',
        '"\\u"', '"\\u1"', '"\\u12"', '"\\u123"',
        '"\\x41"', '"\\q"', '"\\"', '"\\\\"',
        '"\x00"', '"\x1f"', '"' + "a" * 100 + '"',
    ]),
    # NEW: BOM / whitespace-prefixed malformed values
    st.builds(
        lambda p, v: p + v,
        st.sampled_from(["\ufeff", " ", "\t", "\n", "\r", "\ufeff "]),
        st.sampled_from(["", "1", "x", "{", "[", '"', "null", "nul"]),
    ),
    # NEW: truncated containers (open without close, with content)
    st.builds(
        lambda n: "[" * n + "1,2,3",
        st.integers(min_value=1, max_value=10),
    ),
    st.builds(
        lambda n: '{"a":' * n + '{"b":1',
        st.integers(min_value=1, max_value=10),
    ),
    # NEW: nested empty containers with trailing
    st.builds(
        lambda n, g: "[]" * n + g,
        st.integers(min_value=0, max_value=5),
        st.sampled_from(["", "x", "]", "}", ",", "1"]),
    ),
    st.builds(
        lambda n, g: "{}" * n + g,
        st.integers(min_value=0, max_value=5),
        st.sampled_from(["", "x", "]", "}", ",", "1"]),
    ),
)

strategy = st.one_of(_top, _empty, _malformed_container)
```