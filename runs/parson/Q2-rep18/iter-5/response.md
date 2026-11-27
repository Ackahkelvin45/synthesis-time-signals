```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(*parts):
    return "".join(parts)


# ---------- leaf pieces ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")
_hex4 = st.tuples(_hex, _hex, _hex, _hex).map(lambda t: "".join(t))

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_unicode_escapes = _hex4.map(lambda h: "\\u" + h)

# surrogate halves and other interesting escapes
_surrogate_escapes = st.sampled_from([
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD83D\\uDE00",  # valid pair
    "\\uD800\\uD800",  # lone high, lone high
    "\\uDC00\\uD800",  # reversed pair
    "\\u0000",         # embedded NUL escape (fine as text)
    "\\u001f", "\\u007f", "\\uffff", "\\uFFFF",
])

_escapes = st.one_of(_simple_escapes, _unicode_escapes, _surrogate_escapes)

# safe code points: printable-ish, avoid raw NUL and control chars
_safe_chars = st.characters(
    blacklist_categories=("Cc", "Cs"),
    blacklist_characters='"\x00',
).filter(lambda c: c != "\\")

_string_body = st.one_of(
    st.lists(_safe_chars, max_size=8).map("".join),
    st.lists(st.one_of(_safe_chars, _escapes), max_size=8).map("".join),
)

_strings = _string_body.map(lambda b: '"' + b + '"')

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=1, max_value=9).map(str),
)

_frac = st.integers(min_value=0, max_value=10**18).map(lambda n: "." + str(n).zfill(1))
_frac = st.one_of(_frac, st.just(".0"), st.just(".5"))

_exp = st.tuples(
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.integers(min_value=0, max_value=400).map(str),
).map(lambda t: t[0] + t[1] + t[2])

_sign = st.sampled_from(["", "-"])

_numbers = st.builds(
    lambda s, i, f, e: s + i + f + e,
    _sign,
    _int_part,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp),
)

# extreme magnitudes / overflow like 1e309
_extreme_numbers = st.one_of(
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1e-400", "1e400", "1E999",
        "0" * 1 + "e" + "9" * 4,
        "1" + "0" * 400,
        "-0", "0.0", "-0.0", "1e0001", "1E+01", "1e-01",
        "9" * 100,
    ]),
)

_lone_sign = st.sampled_from(["-", "-.", "+", ".5", "1.", "01", "-01", "+1", "00"])

# ---------- recursive JSON values ----------

_json_leaf = st.one_of(
    _strings,
    _numbers,
    _extreme_numbers,
    st.sampled_from(["true", "false", "null"]),
)

def _obj_from_pairs(pairs):
    return "{" + ",".join(pairs) + "}"

def _arr_from_vals(vals):
    return "[" + ",".join(vals) + "]"

_pairs = st.tuples(_strings, st.deferred(lambda: _json_value)).map(lambda t: t[0] + ":" + t[1])

_json_value = st.recursive(
    _json_leaf,
    lambda children: st.one_of(
        st.lists(_pairs, max_size=4).map(_obj_from_pairs),
        st.lists(children, max_size=4).map(_arr_from_vals),
        st.lists(_pairs, min_size=1, max_size=3).map(_obj_from_pairs),
    ),
    max_leaves=12,
)

# ---------- edge case whole documents ----------

_empty_containers = st.sampled_from(["{}", "[]", " { } ", "[ ]", "{} ", " [] "])

# deep nesting near the limit
def _deep(depth, opener, closer, inner):
    return opener * depth + inner + closer * depth

_deep_nesting = st.one_of(
    st.integers(min_value=1, max_value=2047).map(lambda d: _deep(d, "[", "]", "0")),
    st.integers(min_value=1, max_value=2047).map(lambda d: _deep(d, '{"k":', "}", "0")),
    st.sampled_from([
        _deep(2048, "[", "]", "0"),
        _deep(2049, "[", "]", "0"),
        _deep(2050, "[", "]", "0"),
        _deep(2047, "[", "]", "0"),
        _deep(2048, '{"a":', "}", "0"),
        _deep(3000, "[", "]", "0"),
    ]),
)

_duplicate_keys = st.one_of(
    st.sampled_from([
        '{"k":0,"k":1}',
        '{"a":1,"a":2,"a":3}',
        '{"x":{"y":1},"x":{"y":2}}',
        '{"k":0,"k":0}',
        '{"":1,"":2}',
    ]),
)

_malformed = st.one_of(
    st.sampled_from([
        # double commas
        "[1,,2]", "[,]", "[1,2,]", '{"a":1,,"b":2}', '{"a":1,}',
        # missing colons
        '{"a" 1}', '{"a"}', '{"a":}', '{:1}', '{"a":1 "b":2}',
        # unterminated strings
        '"abc', '"', '{"a":1', '[1,2', '{"a":"b}',
        # leading + / .5 / 01
        "+1", ".5", "01", "-01", "00", "1.", "+.5", "-.5e1",
        # lone sign
        "-", "-.",
        # trailing content (accepted by parser)
        "1abc", "1 garbage", "[]xyz", "{}[]", "null null", "truex",
        # control chars in strings (raw)
        '"\x01"', '"a\x1fb"', '"\\u0000"',
        # bad escapes
        '"\\x"', '"\\u12"', '"\\uZZZZ"', '"\\"',
        # misc
        "", " ", "\n", "tru", "nul", "fals", "{", "}", "[", "]",
        "[[]", "[]]", '{"a":1}}', "{{}}",
    ]),
)

# ---------- assemble ----------

_documents = st.one_of(
    _json_value,
    _empty_containers,
    _deep_nesting,
    _duplicate_keys,
    _malformed,
    # value with trailing content
    st.tuples(_json_value, st.sampled_from(["", " ", "x", "[]", "1", "garbage"])).map(
        lambda t: t[0] + t[1]
    ),
    # whitespace padded
    st.tuples(
        st.sampled_from(["", " ", "\n", "\t", "\r\n"]),
        _json_value,
        st.sampled_from(["", " ", "\n", "\t"]),
    ).map(lambda t: t[0] + t[1] + t[2]),
    # whitespace variants interleaved between structural tokens
    st.tuples(
        st.sampled_from(["", " ", "\n", "\t", "\r\n", "  "]),
        _json_value,
    ).map(lambda t: t[1].replace(",", t[0] + "," + t[0]).replace(":", t[0] + ":" + t[0])),
    # truncated / partial documents
    _json_value.map(lambda v: v[: max(1, len(v) // 2)]),
    # documents with raw control characters and misc bytes around a value
    st.tuples(
        st.sampled_from(["\x00", "\x01", "\x1f", "\x7f", "\u2028", "\ufeff"]),
        _json_value,
    ).map(lambda t: t[1] + t[0]),
    # nested malformed: valid outer with malformed inner tokens
    st.tuples(
        st.sampled_from(["[", '{"a":', '{"k":', "[["]),
        _malformed,
        st.sampled_from(["]", "}", "]]", ""]),
    ).map(lambda t: t[0] + t[1] + t[2]),
    # malformed with trailing valid-ish content
    st.tuples(_malformed, st.sampled_from(["1", "null", "[]", "{}", '"s"'])).map(
        lambda t: t[0] + t[1]
    ),
    # whitespace-only and boundary whitespace documents
    st.sampled_from(["", " ", "\t", "\n", "\r\n", "  \t\n ", "\x0b", "\x0c"]),
    # numbers at boundaries without wrapping
    _numbers,
    _extreme_numbers,
    # strings at top level (valid JSON string documents)
    _strings,
    # lone literals and near-literals
    st.sampled_from([
        "true", "false", "null",
        "True", "FALSE", "NULL", "nulll", "truee", "falsy",
        "t", "f", "n", "tr", "fa", "nu",
    ]),
    # object/array with weird keys
    st.tuples(
        st.sampled_from([
            '"\\u0000"', '""', '"\\uD800"', '"a\\nb"', '"\\/"',
        ]),
        _json_value,
    ).map(lambda t: "{" + t[0] + ":" + t[1] + "}"),
    # improved: target parser error paths / token boundaries more directly
    st.one_of(
        # truncated numbers
        st.sampled_from([
            "1e", "1e+", "1e-", "-", "-e", "1.", "-.e", "0x", "0x1",
            "1e+", "1E-", "1.2e", "1.2e+", "1.2e-", "1.e5", ".e5",
            "-0.", "0.", "1.2.3", "1..2", "1e1e1", "1ee1",
        ]),
        # truncated literals
        st.sampled_from([
            "tr", "tru", "truee", "fals", "falsy", "nul", "nulll",
            "tRue", "FALSE", "Null", "nUlL",
        ]),
        # truncated strings / escapes at end
        st.sampled_from([
            '"\\', '"\\u', '"\\u0', '"\\u00', '"\\u000', '"\\u0000',
            '"\\uD8', '"\\uD80', '"\\uD800', '"\\uD800\\', '"\\uD800\\u',
            '"\\uD800\\uD', '"\\uD800\\uDC', '"\\uD800\\uDC0',
            '"a\\', '"ab\\u', '"abc"x', '"a"b', '"a" "b"',
        ]),
        # truncated structural tokens
        st.sampled_from([
            "[", "]", "{", "}", "[1", "[1,", "[1,2", '{"a"', '{"a":',
            '{"a":1', '{"a":1,', '{"a":1,"b"', '{"a":1,"b":', '{"a":1,"b":2',
            "[{", "[{]", '{"a":[', '{"a":[1', '{"a":[1,', '{"a":[1]}',
            "[[[[", "]]]]", "{{{{", "}}}}", "[}", "{]", "[{]}",
        ]),
        # number boundary values the parser may special-case
        st.sampled_from([
            "1e-2", "1e+2", "1E-2", "1E+2", "0e0", "0e-0", "0e+0",
            "-0e0", "1e2147483647", "1e2147483648", "1e-2147483648",
            "1e-2147483649", "1e999999999999999999999",
            "9223372036854775807", "9223372036854775808",
            "-9223372036854775808", "-9223372036854775809",
            "18446744073709551615", "18446744073709551616",
            "1.7976931348623157e308", "1.7976931348623159e308",
            "2.2250738585072014e-308", "4.9406564584124654e-324",
            "1e-323", "1e-324", "1e-325",
        ]),
        # unicode escape boundaries (surrogate pair edge cases)
        st.sampled_from([
            '"\\uD800\\uDC00"', '"\\uDBFF\\uDFFF"', '"\\uD800\\uDBFF"',
            '"\\uDC00\\uDFFF"', '"\\uD800\\uD800"', '"\\uDC00\\uDC00"',
            '"\\uD800x"', '"\\uD800\\u0041"', '"\\uDBFF\\uE000"',
            '"\\uD7FF"', '"\\uE000"', '"\\uFFFF"', '"\\uFFFE"',
        ]),
        # whitespace-only variants around tokens
        st.sampled_from([
            "\x0c", "\x0b", "\u00a0", "\u2028", "\u2029", "\ufeff",
            " \t\r\n", "\r", "\r\r", "\n\n\n",
        ]),
        # top-level misc tokens
        st.sampled_from([
            ":", ",", "::", ",,", ":,", ",:", "nul", "NaN", "Infinity",
            "-Infinity", "undefined", "None", "True", "False",
            "//comment", "/*c*/", "#c", "1//2", "[1,2,]",
        ]),
    ),
    # NEW: structured documents that exercise deeper nesting + mixed tokens,
    # value/key combinations, and container boundary transitions to push
    # branch coverage on object/array parsing paths.
    st.recursive(
        st.one_of(
            _json_leaf,
            _malformed,
            st.sampled_from(["", " ", "\n", "\t"]),
        ),
        lambda children: st.one_of(
            # object with 1-4 key/value pairs where keys and values are varied
            st.lists(
                st.tuples(
                    st.one_of(_strings, st.sampled_from(['""', '"\\u0000"', '"a\\nb"', '"k"'])),
                    st.one_of(children, _malformed, _numbers),
                ),
                min_size=1, max_size=4,
            ).map(lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}"),
            # array with 1-5 elements mixing valid and malformed
            st.lists(
                st.one_of(children, _malformed, _numbers, _strings),
                min_size=1, max_size=5,
            ).map(_arr_from_vals),
            # nested with whitespace padding between tokens
            st.tuples(
                st.sampled_from(["", " ", "\n", "\t", "\r\n"]),
                children,
            ).map(lambda t: t[0] + t[1] + t[0]),
        ),
        max_leaves=20,
    ),
)

strategy = _documents
```