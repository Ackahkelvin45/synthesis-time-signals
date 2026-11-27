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
        # raw control character inside a string (unescaped)
        st.tuples(_string_body, _raw_control, _string_body).map(
            lambda t: '"' + t[0] + t[1] + t[2] + '"'
        ),
        # truncated unicode escape inside string
        st.sampled_from(['"\\u"', '"\\u1"', '"\\u12"', '"\\u123"', '"\\uZZZZ"', '"\\u12G4"']),
        # truncated / malformed number at EOF
        st.sampled_from(["1e", "1e+", "1e-", "-", "1.", "0.", "-0.", "1E+", "1E-"]),
        # value followed by only whitespace then EOF (valid-ish)
        st.tuples(_json_value, _ws).map(lambda t: t[0] + t[1]),
        # object with colon but no value at EOF
        _json_string.map(lambda s: "{" + s + ":"),
        # array with a single comma
        st.just("[,]"),
        # nested empty containers
        st.sampled_from(["{{}}", "[[[]]]", "[{},[]]", '{"a":{}}', '{"a":[]}']),
        # key without quotes in array context
        st.just("[a:1]"),
        # multiple top-level values
        st.tuples(_json_value, _json_value).map(lambda t: t[0] + " " + t[1]),
        # number immediately followed by letter
        st.tuples(_number, st.sampled_from(["a", "x", "e", "true"])).map(
            lambda t: t[0] + t[1]
        ),
        # string immediately followed by junk
        st.tuples(_json_string, st.sampled_from(["x", "1", '"', "]"])).map(
            lambda t: t[0] + t[1]
        ),
        # literal truncated
        st.sampled_from(["tru", "fals", "nul", "truE", "TRUE", "Null", "nulll"]),
        # literal followed by junk
        st.tuples(st.sampled_from(["true", "false", "null"]), st.sampled_from(["x", "1", "e"])).map(
            lambda t: t[0] + t[1]
        ),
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
        # additional structural edge cases to lift branch coverage
        st.sampled_from([
            # empty object/array with whitespace variants
            "{,}", "[,]", '{"a":}', '{"a"::1}', '{"a" 1}',
            # mismatched brackets
            "[}", "{]", "[[]", "{{}}", "[[[]]", '{"a":[}',
            # colon/comma placement errors
            "[:1]", "[1:]", "{:}", '{"a":1,,"b":2}', '{"a":1 "b":2}',
            # nested unterminated
            '{"a":{"b":', "[[[", '{"a":[1,2',
            # valid-but-tricky escapes
            '"\\u0041"', '"\\u00e9"', '"\\u20AC"', '"\\uD83D\\uDE00"',
            # numbers adjacent to structure
            "1[", "1{", "1]", "1}", "true]", "null}",
            # empty key
            '{"":1}', '{"":""}', '{"":null}',
            # whitespace-only
            " ", "\n", "\t\r\n", "   ",
            # deeply nested but shallow leaves
            "[[[[[[[[[[]]]]]]]]]]",
            # numbers with sign edge cases
            "-0e0", "-0.0e-0", "0.0e+0", "00", "000", "0e", "0.",
        ]),
        # object key edge cases (escapes, control, unicode)
        st.tuples(_json_string, _json_value).map(lambda t: "{" + t[0] + ":" + t[1] + "}"),
        # arrays with mixed whitespace around commas
        st.lists(_json_value, min_size=2, max_size=3).map(
            lambda vs: "[" + ",".join(vs) + "]"
        ),
        # NEW: numeric boundary and exponent edge values to exercise parser branches
        st.sampled_from([
            "1e-999", "1e-324", "1e-323", "1e308", "1e-308", "1.7976931348623157e308",
            "-1.7976931348623157e308", "4.9e-324", "2.2250738585072014e-308",
            "1e2147483647", "1e-2147483648", "1e999999999999", "1e-999999999999",
            "0e-999999", "0e999999", "-0e-0", "12345678901234567890123456789012345e-10",
            "1.0e+308", "1.0e-308", "1.0E+00", "1.0E-00",
            "9" * 40, "-" + "9" * 40, "0." + "0" * 40 + "1",
            "1." + "0" * 40 + "e1",
        ]),
        # NEW: string escape boundary cases (surrogate pairing, hex boundaries)
        st.sampled_from([
            '"\\udbff\\udfff"', '"\\ud800\\udc00"', '"\\udbff\\udc00"',
            '"\\ud800\\udbff"', '"\\udc00\\ud800"', '"\\uD834\\uDD1E"',
            '"\\u0001\\u001f"', '"\\u007f\\u0080"', '"\\u07ff\\u0800"',
            '"\\uffff\\ufffe"', '"\\uFEFF"', '"\\u0000\\u0000"',
            '"a\\u0000b"', '"\\u0000"', '"\\ud800x"', '"x\\udc00"',
            '"\\u"', '"\\u1"', '"\\u12"', '"\\u123"', '"\\u123G"',
        ]),
        # NEW: whitespace permutations around tokens
        st.builds(
            lambda a, b, c, d, e: a + b + c + d + e,
            _ws,
            st.sampled_from(["[", "{"]),
            _ws,
            st.sampled_from(["1", '"k"', "null", "true"]),
            _ws,
        ),
        # NEW: object/array with whitespace between every token
        st.builds(
            lambda w1, w2, w3, w4, w5: w1 + "[" + w2 + "1" + w3 + "," + w4 + "2" + w5 + "]",
            _ws, _ws, _ws, _ws, _ws,
        ),
        st.builds(
            lambda w1, w2, w3, w4, w5, w6, w7: (
                w1 + "{" + w2 + '"a"' + w3 + ":" + w4 + "1" + w5 + "," + w6 + '"b":2' + w7 + "}"
            ),
            _ws, _ws, _ws, _ws, _ws, _ws, _ws,
        ),
        # NEW: top-level whitespace wrapping valid values
        st.tuples(_ws, _json_value, _ws).map(lambda t: t[0] + t[1] + t[2]),
        # NEW: control characters in various positions
        st.sampled_from([
            "\x00{}", "{\x00}", "{}\x00", "[\x00]", "[\x00,1]", "[1,\x00]",
            "\x00\x00\x00", "\x0a\x0d\x09\x20", "\x7f", "\x1f\x20\x1f",
            "{\x0a\"a\"\x0a:\x0a1\x0a}", "[\x0a1\x0a,\x0a2\x0a]",
        ]),
        # NEW: very long homogeneous tokens to hit length limits
        st.sampled_from([
            '"' + "a" * 1000 + '"',
            '"' + "\\n" * 500 + '"',
            "[" + ",".join(["1"] * 500) + "]",
            "{" + ",".join('"k%d":%d' % (i, i) for i in range(200)) + "}",
            "0" * 1000,
            "-" + "9" * 1000,
            "1e" + "9" * 100,
        ]),
        # NEW: escapes at string boundaries
        st.sampled_from([
            '"\\"', '"\\\\"', '"\\/"', '"\\b\\f\\n\\r\\t"',
            '"\\',  # truncated escape at EOF
            '"\\u',  # truncated unicode at EOF
            '"\\u1234',  # unicode escape without closing quote
            '\\"',  # stray escape outside string
            '\\u0041',  # escape outside string
        ]),
        # NEW: numbers adjacent to each other / signs
        st.sampled_from([
            "1-2", "1+2", "1e1e1", "1..1", "1.2.3", "1ee1", "1e++1", "1e--1",
            "- 1", "-  1", "+ 1", "-- 1", "0 -1", "1 - 2",
        ]),
        # NEW: literal prefix collisions
        st.sampled_from([
            "truefalse", "nullnull", "truefalse null", "nulll", "truee",
            "falsetrue", "null true", "tru", "fals", "nul",
            "t", "f", "n", "tr", "fa", "nu", "tru", "fals", "nul",
        ]),
    )


strategy = _build()
```