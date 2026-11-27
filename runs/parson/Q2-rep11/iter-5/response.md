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

# Occasionally sprinkle whitespace.
def _ws_wrap(s):
    return s

# improve_strategy: bias generation toward structured documents that exercise
# more parser branches (mixed-type objects/arrays, whitespace, escapes) while
# retaining the existing malformed/deep/edge cases.
_ws_junk = st.sampled_from([" ", "\t", "\n", "\r\n", "  "])

def _interleave_ws(items, ws):
    # Join items with alternating whitespace around separators.
    out = []
    for i, it in enumerate(items):
        if i:
            out.append(ws)
            out.append(",")
            out.append(ws)
        else:
            out.append(it)
            continue
        out.append(it)
    return "".join(out)

def _build_obj(pairs, ws):
    if not pairs:
        return "{" + ws + "}"
    body = []
    for i, (k, v) in enumerate(pairs):
        if i:
            body.append(ws + "," + ws)
        body.append(k + ws + ":" + ws + v)
    return "{" + ws + "".join(body) + ws + "}"

def _build_arr(vals, ws):
    if not vals:
        return "[" + ws + "]"
    return "[" + ws + (ws + "," + ws).join(vals) + ws + "]"

_structured_value = st.recursive(
    _atom,
    lambda children: st.one_of(
        st.builds(
            _build_arr,
            st.lists(children, min_size=1, max_size=5),
            _ws_junk,
        ),
        st.builds(
            _build_obj,
            st.lists(
                st.tuples(_key, children),
                min_size=1,
                max_size=5,
            ),
            _ws_junk,
        ),
    ),
    max_leaves=20,
)

# improve_strategy: add a grammar-driven document generator that biases toward
# mixed-type containers, varied whitespace, and edge-case scalars to exercise
# additional parser branches (improving branch/region coverage).

_edge_scalars = st.one_of(
    _string,
    _number,
    st.sampled_from(["true", "false", "null"]),
    st.sampled_from(["", " ", "-0", "0", "1e309", "1e-400", '"\\uD800"', '"\\uD83D\\uDE00"']),
    _malformed,
)

def _scalar_or_container(children, ws):
    return st.one_of(
        st.builds(_build_arr, st.lists(children, min_size=0, max_size=6), ws),
        st.builds(
            _build_obj,
            st.lists(st.tuples(_key, children), min_size=0, max_size=6),
            ws,
        ),
    )

_doc_value = st.recursive(
    _edge_scalars,
    lambda children: _scalar_or_container(children, _ws_junk),
    max_leaves=25,
)

# Wrap top-level in optional leading/trailing whitespace.
_ws_lead = st.sampled_from(["", " ", "\n", "\t", "  ", "\r\n"])
_ws_trail = st.sampled_from(["", " ", "\n", "\t", "  ", "\r\n"])

_doc = st.builds(
    lambda lead, body, trail: lead + body + trail,
    _ws_lead,
    _doc_value,
    _ws_trail,
)

# Mixed-type array/object explicitly to hit type-dispatch branches.
_mixed_arr = st.builds(
    _build_arr,
    st.lists(_edge_scalars, min_size=2, max_size=8),
    _ws_junk,
)

_mixed_obj = st.builds(
    _build_obj,
    st.lists(st.tuples(_key, _edge_scalars), min_size=2, max_size=8),
    _ws_junk,
)

# improve_strategy: bias toward deeper-but-valid nesting near the parser's
# depth cap and toward objects with many keys, to exercise recursion-limit
# and key-handling branches that dominate the remaining uncovered regions.
_deep_valid = st.builds(
    lambda d, inner: "[" * d + inner + "]" * d,
    st.one_of(
        st.integers(min_value=1, max_value=8),
        st.sampled_from([2000, 2040, 2045, 2046, 2047, 2048, 2049]),
    ),
    st.one_of(_edge_scalars, st.just("0"), st.just('"x"')),
)

_deep_valid_obj = st.builds(
    lambda d, inner: '{"k":' * d + inner + "}" * d,
    st.one_of(
        st.integers(min_value=1, max_value=8),
        st.sampled_from([2000, 2040, 2045, 2046, 2047, 2048, 2049]),
    ),
    st.one_of(_edge_scalars, st.just("0"), st.just('"x"')),
)

_many_keys_obj = st.builds(
    _build_obj,
    st.lists(st.tuples(_key, _edge_scalars), min_size=6, max_size=20),
    _ws_junk,
)

_nested_mixed = st.builds(
    _build_arr,
    st.lists(
        st.one_of(_mixed_arr, _mixed_obj, _edge_scalars),
        min_size=2,
        max_size=6,
    ),
    _ws_junk,
)

# improve_strategy: target the remaining uncovered regions (branch ~76%,
# region ~86%). Focus on duplicate keys, control/whitespace edge cases,
# number-boundary shapes, and string edge cases (empty keys, long strings,
# escapes at boundaries) which tend to dominate the leftover branches.
_dup_key_obj = st.builds(
    lambda k, v1, v2, ws: "{" + ws + k + ws + ":" + ws + v1 + ws + "," + ws + k + ws + ":" + ws + v2 + ws + "}",
    _key,
    _edge_scalars,
    _edge_scalars,
    _ws_junk,
)

# Number boundary shapes: sign handling, leading zeros, exponent boundaries.
_num_edge = st.sampled_from([
    "0", "-0", "0.0", "-0.0", "1", "-1",
    "1e0", "1E0", "1e+0", "1e-0", "1.0e0",
    "9007199254740993", "-9007199254740993",
    "18446744073709551615", "-9223372036854775808",
    "1.7976931348623157e308", "-1.7976931348623157e308",
    "2.2250738585072014e-308", "4.9e-324",
    "1e-323", "1e308", "1e309", "-1e309",
    "0e0", "0e-0", "0e+0", "-0e0",
    "1.000000000000000000000000000001",
    "1234567890123456789012345678901234567890",
])

# String edge cases: empty, single char, long, escape at start/end.
_str_edge = st.one_of(
    st.just('""'),
    st.just('"a"'),
    st.builds(lambda c: '"' + c + '"', st.sampled_from(["\\n", "\\t", "\\u0000", "\\uFFFF", "\\/", "\\b", "\\f", "\\r"])),
    st.builds(lambda s: '"' + s + '"', st.text(_safe_chars, min_size=100, max_size=500)),
    st.builds(lambda a, b: '"' + a + b + '"', _escapes, _safe_text),
    st.builds(lambda a, b: '"' + a + b + '"', _safe_text, _escapes),
    st.builds(lambda a, b, c: '"' + a + b + c + '"', _escapes, _safe_text, _escapes),
)

# Whitespace-heavy documents: exercise whitespace-skipping branches.
_ws_heavy = st.builds(
    lambda lead, body, trail: lead + body + trail,
    st.sampled_from(["", " ", "\n", "\t", "\r", " \t\n\r", "\x0b", "\x0c"]),
    st.one_of(
        st.builds(lambda a, b: a + b, st.just("["), st.just("]")),
        st.builds(
            lambda ws1, v, ws2: "[" + ws1 + v + ws2 + "]",
            _ws_junk, _edge_scalars, _ws_junk,
        ),
        st.builds(
            lambda ws1, k, ws2, v, ws3: "{" + ws1 + k + ws2 + ":" + v + ws3 + "}",
            _ws_junk, _key, _ws_junk, _edge_scalars, _ws_junk,
        ),
    ),
    st.sampled_from(["", " ", "\n", "\t", "\r", " \t\n\r"]),
)

# Empty key / empty value combinations.
_empty_key_obj = st.builds(
    lambda ws, v: "{" + ws + '""' + ws + ":" + ws + v + ws + "}",
    _ws_junk,
    _edge_scalars,
)

# Long flat arrays/objects to exercise linear scan loops.
_long_arr = st.builds(
    _build_arr,
    st.lists(_edge_scalars, min_size=20, max_size=100),
    _ws_junk,
)

_long_obj = st.builds(
    _build_obj,
    st.lists(st.tuples(_key, _edge_scalars), min_size=20, max_size=100),
    _ws_junk,
)

# Control-character and unusual-byte documents (parser whitespace handling).
_ctrl_chars = st.builds(
    lambda lead, body, trail: lead + body + trail,
    st.sampled_from(["", "\x00", "\x01", "\x1f", "\x7f"]),
    st.one_of(_edge_scalars, _mixed_arr, _mixed_obj),
    st.sampled_from(["", "\x00", "\x01", "\x1f", "\x7f"]),
)

# Nested containers with mixed types several levels deep.
_deep_mixed = st.recursive(
    _edge_scalars,
    lambda children: st.one_of(
        st.builds(_build_arr, st.lists(children, min_size=1, max_size=4), _ws_junk),
        st.builds(
            _build_obj,
            st.lists(st.tuples(_key, children), min_size=1, max_size=4),
            _ws_junk,
        ),
    ),
    max_leaves=40,
)

strategy = st.one_of(
    _top_value,
    _with_trailing,
    _structured_value,
    _doc,
    _mixed_arr,
    _mixed_obj,
    _deep_valid,
    _deep_valid_obj,
    _many_keys_obj,
    _nested_mixed,
    _dup_key_obj,
    st.builds(lambda v: v, _num_edge),
    st.builds(lambda v: v, _str_edge),
    _ws_heavy,
    _empty_key_obj,
    _long_arr,
    _long_obj,
    _ctrl_chars,
    _deep_mixed,
).filter(lambda s: "\x00" not in s)
```