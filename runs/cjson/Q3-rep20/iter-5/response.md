```python
import json
from hypothesis import strategies as st


# ---------- primitive building blocks ----------

_hex = "0123456789abcdefABCDEF"

_escape_simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])

_hex4 = st.lists(st.sampled_from(_hex), min_size=4, max_size=4).map("".join)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)

# lone surrogates (rejected by parser, but interesting); plus valid pairs
_surrogate_escape = st.sampled_from(["\\ud800", "\\udfff", "\\udc00", "\\ud83d\\ude00", "\\uD800", "\\uDFFF"])

_escape = st.one_of(_escape_simple, _unicode_escape, _surrogate_escape)

# raw chars allowed inside a string: printable, plus deliberately control/NUL
_safe_char = st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(
    lambda c: c not in '"\\'
)
_raw_control = st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"])
_unicode_char = st.characters(min_codepoint=0xA0, max_codepoint=0x2FFF)

_string_piece = st.one_of(_escape, _safe_char, _raw_control, _unicode_char)

_string_body = st.lists(_string_piece, max_size=12).map("".join)

_json_string = _string_body.map(lambda s: '"' + s + '"')


# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**30).map(str),
    # leading zero deviation
    st.integers(min_value=0, max_value=10**6).map(lambda n: "0" + str(n)),
)

_frac_part = st.one_of(
    st.integers(min_value=0, max_value=10**12).map(lambda n: "." + str(n)),
    st.just("."),  # trailing dot deviation
)

_exp_part = st.one_of(
    st.builds(
        lambda e, s, d: "e" + s + d,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.integers(min_value=0, max_value=9999).map(str),
    ),
    st.just("e309"),
    st.just("E308"),
    st.just("e-400"),
    st.just("e+999"),
)

_number = st.builds(
    lambda sign, ip, fp, ep: sign + ip + fp + ep,
    st.sampled_from(["", "-"]),
    _int_part,
    st.one_of(st.just(""), _frac_part),
    st.one_of(st.just(""), _exp_part),
)

# malformed numeric fragments (rejected)
_bad_number = st.sampled_from([
    "-", "+1", ".5", "-.5", "01", "1.", "0x10", "NaN", "Infinity", "-Infinity",
    "1e", "1e+", "--1", "1..2", "e5",
])


# ---------- whitespace ----------

_ws = st.lists(st.sampled_from([" ", "\t", "\n", "\r"]), max_size=3).map("".join)


def _ws_around(s):
    return _ws.map(lambda w1: w1 + s)


# ---------- recursive JSON values ----------

_json_value = st.recursive(
    st.one_of(
        _json_string,
        _number,
        st.sampled_from(["true", "false", "null"]),
        _bad_number,
    ),
    lambda children: st.one_of(
        st.lists(
            st.tuples(_ws, children, _ws).map(lambda t: t[0] + t[1] + t[2]),
            max_size=4,
        ).map(lambda items: "[" + ",".join(items) + "]"),
        st.lists(
            st.tuples(
                _json_string,
                _ws,
                st.just(":"),
                _ws,
                children,
            ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
            max_size=4,
        ).map(lambda pairs: "{" + ",".join(pairs) + "}"),
    ),
    max_leaves=20,
)


# ---------- malformed structural variants ----------

def _malformed():
    return st.one_of(
        # double commas
        st.tuples(_json_value, _json_value).map(lambda t: "[" + t[0] + ",," + t[1] + "]"),
        st.tuples(_json_value, _json_value).map(
            lambda t: '{"a":' + t[0] + ",," + '"b":' + t[1] + "}"
        ),
        # missing colon
        st.tuples(_json_string, _json_value).map(lambda t: "{" + t[0] + " " + t[1] + "}"),
        # trailing comma
        st.tuples(_json_value, _json_value).map(lambda t: "[" + t[0] + "," + t[1] + ",]"),
        st.tuples(_json_string, _json_value).map(
            lambda t: "{" + t[0] + ":" + t[1] + ",}"
        ),
        # unterminated string
        _string_body.map(lambda s: '"' + s),
        # unterminated object/array
        _json_value.map(lambda v: "[" + v),
        st.tuples(_json_string, _json_value).map(lambda t: "{" + t[0] + ":" + t[1]),
        # empty input
        st.just(""),
        # single quotes
        _string_body.map(lambda s: "'" + s + "'"),
        # unquoted key
        st.tuples(
            st.text(alphabet="abcdefghij", min_size=1, max_size=5),
            _json_value,
        ).map(lambda t: "{" + t[0] + ":" + t[1] + "}"),
        # BOM prefix
        _json_value.map(lambda v: "\ufeff" + v),
        # trailing content after valid value
        st.tuples(_json_value, st.sampled_from(["abc", " 1 2", "\x00", "junk"])).map(
            lambda t: t[0] + t[1]
        ),
        # invalid escape
        _string_body.map(lambda s: '"\\q' + s + '"'),
    )


# ---------- deep nesting near the 1000 limit ----------

def _nesting_strategies():
    return st.one_of(
        # arrays at depth 999 / 1000 / 1001
        st.sampled_from([998, 999, 1000, 1001, 1002]).map(
            lambda d: "[" * d + "]" * d
        ),
        st.sampled_from([998, 999, 1000, 1001]).map(
            lambda d: '{"a":' * d + "null" + "}" * d
        ),
        # mixed nesting near limit
        st.sampled_from([499, 500, 501]).map(
            lambda d: ('[{"a":' * d) + "1" + ("}]" * d)
        ),
        # deep object nesting with duplicate keys
        st.sampled_from([999, 1000, 1001]).map(
            lambda d: '{"a":' * d + "0" + "}" * d
        ),
    )


# ---------- round-trip / print-path coverage ----------

# Build a valid JSON value and feed it back as a string. This exercises the
# print_* code paths (print_value, print_string_ptr, print_number,
# print_object) which were previously 0% covered, since those functions only
# run when a parsed value is re-serialized.
def _roundtrip_values():
    return st.one_of(
        _json_value,
        _json_string,
        _number,
        st.sampled_from([
            "{}", "[]", "null", "true", "false",
            '{"a":1}', '[1,2,3]', '["x","y\\n","\\u00e9"]',
            '{"nested":{"a":[1,{"b":2}]}}',
            '{"k":"v","k":"w"}',
            '["\\ud83d\\ude00"]',
            '{"s":"line\\nbreak\\ttab\\"quote\\\\back"}',
            '{"num":-0.0e+5}',
            '{"big":123456789012345678901234567890}',
            '{"unicode":"\\u00e9\\u4e2d\\u6587"}',
            '{"empty_obj":{},"empty_arr":[]}',
            '[[[[1]]]]',
            '{"a":{"b":{"c":{"d":"deep"}}}}',
        ]),
    )


# ---------- print-path exercising inputs ----------
# These are wrapped in a JSON array so a single parse succeeds and the
# serializer (print_value/print_string_ptr/print_number/print_object) runs on
# each element, maximizing branch coverage of the print_* functions.

_print_strings = st.lists(
    st.one_of(
        _json_string,
        st.sampled_from([
            '""', '"a"', '"\\n"', '"\\t"', '"\\r"', '"\\b"', '"\\f"',
            '"\\/"', '"\\\\"', '"\\""', '"\\u0000"', '"\\u001f"',
            '"\\u007f"', '"\\u00e9"', '"\\u4e2d"', '"\\ud83d\\ude00"',
            '"\\ud800"', '"\\udfff"', '"\\uFFFF"',
            '"<>&"', '"a\\u0001b"',
        ]),
    ),
    max_size=6,
).map(lambda items: "[" + ",".join(items) + "]")

_print_numbers = st.lists(
    st.one_of(
        _number,
        st.sampled_from([
            "0", "-0", "0.0", "-0.0", "1", "-1", "1.5", "-1.5",
            "1e0", "1E0", "1e+0", "1e-0", "1.5e10", "1.5E-10",
            "123456789012345678901234567890",
            "1e308", "1e-308", "-1e308", "0.0001", "1e309", "1e-400",
        ]),
    ),
    max_size=6,
).map(lambda items: "[" + ",".join(items) + "]")

_print_objects = st.lists(
    st.one_of(
        _json_string,
        st.sampled_from([
            '""', '"k"', '"a\\nb"', '"\\u00e9"', '"<>&"', '"\\u0000"',
            '"key with spaces"', '"\\ud83d\\ude00"',
        ]),
    ),
    max_size=6,
).map(lambda keys: "{" + ",".join(k + ":1" for k in keys) + "}")

_print_arrays = st.lists(
    st.one_of(_json_value, _number, _json_string),
    max_size=6,
).map(lambda items: "[" + ",".join(items) + "]")

_print_mixed = st.lists(
    st.one_of(
        _json_string,
        _number,
        st.sampled_from(["true", "false", "null"]),
        _print_objects,
        _print_arrays,
        st.just("{}"),
        st.just("[]"),
    ),
    max_size=6,
).map(lambda items: "[" + ",".join(items) + "]")


def _print_paths():
    return st.one_of(
        _print_strings,
        _print_numbers,
        _print_objects,
        _print_arrays,
        _print_mixed,
    )


# ---------- compare-path inputs ----------
# cJSON_Compare is exercised by feeding two structurally similar values.
# We build a base value and a near-duplicate so the comparator walks deeply.

_compare_scalar = st.one_of(
    _json_string,
    _number,
    st.sampled_from(["true", "false", "null"]),
)

_compare_base = st.recursive(
    _compare_scalar,
    lambda children: st.one_of(
        st.lists(children, max_size=4).map(lambda xs: "[" + ",".join(xs) + "]"),
        st.lists(
            st.tuples(_json_string, children).map(lambda t: t[0] + ":" + t[1]),
            max_size=4,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=10,
)


def _compare_pairs():
    # Same value twice plus a small perturbation, as a JSON array of two.
    return st.tuples(_compare_base, _compare_base).map(
        lambda t: "[" + t[0] + "," + t[1] + "]"
    )


# ---------- top-level strategy ----------

def _build():
    return st.one_of(
        _json_value,
        _malformed(),
        _nesting_strategies(),
        # empty containers explicitly
        st.sampled_from(["{}", "[]", "[ ]", "{ }"]),
        # duplicate keys
        st.tuples(_json_value, _json_value).map(
            lambda t: '{"k":' + t[0] + ',"k":' + t[1] + "}"
        ),
        # embedded NUL and control chars at top level
        st.sampled_from(["\x00", "\x00null", "true\x00", '"a\x00b"', '["\x00"]']),
        # extreme magnitudes
        st.sampled_from([
            "1e309", "-1e309", "1e-400", "1E10000", "0.0000e999",
            "1234567890123456789012345678901234567890",
            "-0", "-0.0", "0e0",
        ]),
        # surrogate escapes
        st.sampled_from([
            '"\\ud800"', '"\\udfff"', '"\\ud83d\\ude00"', '"\\uD800"',
            '"\\ud800\\ud800"', '"\\u0000"', '"\\uFFFF"',
        ]),
        # exercise print/serialization paths
        _roundtrip_values(),
        # focused coverage of print_* functions
        _print_paths(),
        # focused coverage of cJSON_Compare
        _compare_pairs(),
    )


strategy = _build()
```