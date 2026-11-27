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
# Feedback: branch coverage ~74.7%, region ~92.5%.
# Focus on branches likely under-covered:
#  - number grammar sub-branches (sign/frac/exp combinations, hex edge cases)
#  - string escape sub-branches (each escape individually, \u variants)
#  - literal prefix matching (partial prefixes at each position)
#  - object/array member parsing branches (each separator/whitespace combo)
#  - depth-limit boundary (exact 999/1000/1001 nesting) with valid inner content

# --- targeted escape coverage ---
_escape_single = st.sampled_from([
    '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
    "\\u0000", "\\u001f", "\\u007f", "\\uFFFF", "\\uD83D\\uDE00",
    "\\uD800", "\\uDC00", "\\uD800x", "\\u", "\\u0", "\\u00",
    "\\u000", "\\uGGGG", "\\x", "\\q", "\\",
])

_escape_string = st.builds(
    lambda parts: '"' + "".join(parts) + '"',
    st.lists(_escape_single, min_size=1, max_size=4),
)

# --- number grammar branch coverage ---
_number_branch = st.one_of(
    # sign x int x frac x exp full cross-product sampling
    st.builds(
        lambda s, i, f, e: s + i + f + e,
        st.sampled_from(["", "-", "+", "--"]),
        st.sampled_from(["0", "1", "123", "00", "0123"]),
        st.sampled_from(["", ".", ".0", ".5", ".", ".123456789"]),
        st.sampled_from(["", "e0", "E0", "e+1", "e-1", "e", "e+", "e-",
                         "e309", "e-400", "e999999"]),
    ),
    # hex variants
    st.builds(
        lambda s, h: s + "0x" + h,
        st.sampled_from(["", "-", "+"]),
        st.sampled_from(["0", "1", "f", "F", "FF", "deadBEEF", "", "Z", "0x1", "1g"]),
    ),
    st.sampled_from([
        "-0", "0.0", "-0.0", "1e0", "1E0", "1e+0", "1e-0",
        "0e0", "0.0e0", "1.0e0", "1e308", "1e-308", "1e309",
    ]),
)

# --- literal prefix coverage (each prefix of true/false/null) ---
_literal_prefix = st.sampled_from([
    "t", "tr", "tru", "true",
    "f", "fa", "fal", "fals", "false",
    "n", "nu", "nul", "null",
    "truE", "falsE", "nulL", "true1", "false1", "null1",
    "True", "False", "Null", "NULL", "TRUE",
])

# --- container member/separator branches ---
_container_branch = st.one_of(
    st.builds(
        lambda open_, w1, m1, w2, sep, w3, m2, w4, close: (
            open_ + w1 + m1 + w2 + sep + w3 + m2 + w4 + close
        ),
        st.sampled_from(["[", "{"]),
        _ws,
        st.sampled_from(["1", '"a"', "true", "null", "[]", "{}", '"a":1']),
        _ws,
        st.sampled_from([",", ",,", " ,", ", ", ":", ""]),
        _ws,
        st.sampled_from(["2", '"b"', "false", "null", "[]", "{}", '"b":2']),
        _ws,
        st.sampled_from(["]", "}", "", "]", "}", "]]", "}}"]),
    ),
    # single-member containers with whitespace variations
    st.builds(
        lambda open_, w1, m, w2, close: open_ + w1 + m + w2 + close,
        st.sampled_from(["[", "{"]),
        _ws,
        st.sampled_from(["1", '"a"', "true", "null", "[]", "{}", '"a":1', ""]),
        _ws,
        st.sampled_from(["]", "}", "", "]", "}"]),
    ),
)

# --- depth-limit boundary with valid inner content ---
_depth_boundary = st.one_of(
    st.builds(
        lambda n, inner, close: "[" * n + inner + "]" * close,
        st.sampled_from([998, 999, 1000, 1001, 1002]),
        st.sampled_from(["1", '"x"', "true", "null", "{}", "[]"]),
        st.sampled_from([998, 999, 1000, 1001, 1002]),
    ),
    st.builds(
        lambda n, inner, close: '{"a":' * n + inner + "}" * close,
        st.sampled_from([998, 999, 1000, 1001, 1002]),
        st.sampled_from(["1", '"x"', "true", "null", "{}", "[]"]),
        st.sampled_from([998, 999, 1000, 1001, 1002]),
    ),
)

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
)

_more_edges = st.one_of(
    _escape_string,
    _number_branch,
    _literal_prefix,
    _container_branch,
    _depth_boundary,
    # nested containers with a malformed member
    st.builds(
        lambda a, b, c: a + b + c,
        st.sampled_from(["[", "{" + '"k":', "[["]),
        st.sampled_from([",", ":", "", " ", "\x00"]),
        st.sampled_from(["1", '"s"', "true", "]", "}", "", "nul"]),
    ),
    st.builds(
        lambda a, b, c, d: a + b + c + d,
        st.sampled_from(["[", "{" + '"k":']),
        st.sampled_from(["1", '"s"', "true", "null", "{}", "[]"]),
        st.sampled_from([",", ":", "", " ", "\n"]),
        st.sampled_from(["2", '"t"', "false", "]", "}", "", "tru"]),
    ),
    # whitespace / control between tokens
    st.builds(
        lambda w1, w2, w3: "[" + w1 + "1" + w2 + "," + w3 + "2]",
        _ws, _ws, _ws,
    ),
    st.builds(
        lambda w1, w2, w3: "{" + w1 + '"a"' + w2 + ":" + w3 + "1}",
        _ws, _ws, _ws,
    ),
    # string escape edge cases
    st.builds(
        lambda pre, bad, post: '"' + pre + bad + post + '"',
        st.text(max_size=3),
        st.sampled_from([
            "\\u", "\\u0", "\\u00", "\\u000", "\\uZZZZ", "\\u00g0",
            "\\", "\\x", "\\q", "\\uD800", "\\uDC00", "\\uD800\\uDC00",
        ]),
        st.text(max_size=3),
    ),
    # number edge cases
    st.sampled_from([
        "-", "+", "e1", "E-1", ".", "..", "1e", "1e+", "1e-",
        "0x", "-0x", "0xZ", "00", "0123", "-.5", "+.5", "1.2.3",
        "1e1e1", "--1", "1-", "0x1g",
    ]),
    # literal edge cases
    st.sampled_from([
        "tru", "truE", "truee", "fals", "falsee", "nul", "nullx",
        "NaN", "Infinity", "-Infinity", "undefined",
    ]),
    # truncated closers / mixed brackets
    st.builds(
        lambda o, c: o + c,
        st.sampled_from(["[", "{", "[[", "{{", '[{"a":']),
        st.sampled_from(["]", "}", "]]", "}}", "]}]", "}" * 3]),
    ),
    # empty-key / duplicate-key objects
    st.sampled_from([
        '{"":1}', '{"a":1,"a":2}', '{"a":1,"a":2,"a":3}',
        '{"":}', '{:"1"}', '{"a"::1}', '{"a":1:2}',
    ]),
    # BOM / leading whitespace with garbage
    st.builds(
        lambda b, w, g, v: b + w + g + v,
        _bom, _ws,
        st.sampled_from(["", "x", "]", "}", ",", ":", "tru", "nul"]),
        st.sampled_from(["1", "true", "null", '"x"', "[]", "{}", ""]),
    ),
)

strategy = st.one_of(_top, _empty, _malformed_container, _more_edges)
```