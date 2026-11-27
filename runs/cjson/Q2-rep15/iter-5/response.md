```python
from hypothesis import strategies as st
import json

# ---------- scalar pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['"', '\\', '/', 'b', 'f', 'n', 'r', 't'])
    uni = st.builds(
        lambda a, b, c, d: "u" + a + b + c + d,
        st.sampled_from(_hex), st.sampled_from(_hex),
        st.sampled_from(_hex), st.sampled_from(_hex),
    )
    return st.one_of(simple, uni).map(lambda e: "\\" + e)

_safe = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                          '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"]
)

# lone surrogates (rejected) and valid surrogate pairs (accepted)
_surrogate_esc = st.one_of(
    st.sampled_from(["\\ud800", "\\udfff", "\\udc00", "\\ud83d", "\\ud800\\ud800"]),
    st.builds(
        lambda a, b: "\\u" + a + "\\u" + b,
        st.sampled_from(["d800", "d83d", "dbff"]),
        st.sampled_from(["dc00", "de00", "dfff"]),
    ),
)

def _string_body():
    return st.one_of(
        _safe,
        _esc(),
        _raw_control,
        _surrogate_esc,
    )

_string = st.lists(_string_body(), max_size=12).map(lambda xs: '"' + "".join(xs) + '"')

# unterminated / malformed strings
_bad_string = st.one_of(
    st.lists(_string_body(), min_size=0, max_size=6).map(lambda xs: '"' + "".join(xs)),
    st.sampled_from(['"', '"abc', '"\\', '"\\u12', '"\\u12g4"', '"\x00']),
)

# ---------- numbers ----------

_int = st.one_of(
    st.just("0"),
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.integers(min_value=-10**6, max_value=10**6).map(str),
)

_frac = st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n))

_exp = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.one_of(
        st.integers(min_value=0, max_value=400).map(str),
        st.sampled_from(["309", "308", "999", "1000", "9999", "01", "007"]),
    ),
)

_number = st.builds(
    lambda sign, ip, fr, ex: sign + ip + fr + ex,
    st.sampled_from(["", "-"]),
    _int,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp),
)

# rejected / deviant numeric forms
_bad_number = st.sampled_from([
    "01", "007", "-01", "1.", "-1.", "0x10", "0XFF", "-0x1",
    "+1", ".5", "-.5", "-", "+", "1e", "1e+", "1e-", "1.2.3",
    "NaN", "Infinity", "-Infinity", "1e309", "-1e309", "1e99999",
    "0e0", "00", "1_000", "1,2", "e5",
])

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

def _leaf():
    return st.one_of(_string, _number, _literal, _bad_string, _bad_number)

def _ws():
    return st.sampled_from(["", "", "", " ", "\t", "\n", "\r\n", "  "])

def _build(depth):
    if depth <= 0:
        return _leaf()
    inner = st.deferred(lambda: _build(depth - 1))

    arr = st.builds(
        lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(inner, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
        ),
        _ws(),
    )

    pair = st.builds(
        lambda k, c, v: k + c + v,
        st.one_of(_string, _bad_string),
        st.one_of(st.just(":"), st.just(" : "), st.just(" "), st.just("::")),
        inner,
    )

    obj = st.builds(
        lambda ws1, items, ws2: "{" + ws1 + items + ws2 + "}",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(pair, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
        ),
        _ws(),
    )

    return st.one_of(inner, arr, obj)

# valid-ish recursive values up to moderate depth
_recursive_value = st.recursive(
    _leaf(),
    lambda children: st.one_of(
        st.builds(
            lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
            _ws(),
            st.one_of(
                st.just(""),
                st.lists(children, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
            ),
            _ws(),
        ),
        st.builds(
            lambda ws1, items, ws2: "{" + ws1 + items + ws2 + "}",
            _ws(),
            st.one_of(
                st.just(""),
                st.lists(
                    st.builds(
                        lambda k, c, v: k + c + v,
                        st.one_of(_string, _bad_string),
                        st.one_of(st.just(":"), st.just(" : "), st.just(" ")),
                        children,
                    ),
                    min_size=1, max_size=4,
                ).map(lambda xs: ",".join(xs)),
            ),
            _ws(),
        ),
    ),
    max_leaves=20,
)

# ---------- deep nesting near the 1000 limit ----------

def _deep(depth, opener, closer):
    return opener * depth + closer * depth

_deep_array = st.integers(min_value=995, max_value=1005).map(
    lambda d: _deep(d, "[", "]")
)
_deep_object = st.integers(min_value=995, max_value=1005).map(
    lambda d: _deep(d, '{"a":', "}")
)
_deep_mixed = st.integers(min_value=500, max_value=1002).map(
    lambda d: ("[{" * d) + "0" + ("}]" * d)
)
_deep_with_value = st.builds(
    lambda d, v: "[" * d + v + "]" * d,
    st.integers(min_value=990, max_value=1002),
    st.one_of(_string, _number, _literal),
)

# ---------- malformed structural inputs ----------

_malformed = st.sampled_from([
    "[1,]", "[,1]", "[1,,2]", '{"a":1,}', '{,}', '{"a" 1}', '{"a":}',
    '{:1}', '{"a":1 "b":2}', '["a" "b"]', '[', ']', '{', '}', '[,]',
    '{,}', '[}', '{]', '["a",', '{"a":', '{"a":1', '[1,2', '"a',
    '', ' ', '\x00', '\x00{}', '{}\x00', '[1]\x00', '1\x00', '\x00"x"',
    '\ufeff{"a":1}', '\ufeff[1,2]', '\ufeff1',
    '1abc', '1 2', 'truefalse', 'nullnull', '{}[]', '"a""b"',
])

# ---------- compose ----------

# extra structural / parser-edge fuzzers to raise branch coverage
_edge = st.one_of(
    # trailing garbage after a valid value, various separators
    st.builds(
        lambda v, sep, tail: v + sep + tail,
        st.one_of(_recursive_value, _number, _string, _literal),
        st.sampled_from(["", " ", "\n", "\t", ",", ":", "]", "}", "/", "#"]),
        st.sampled_from(["", "x", "1", "n", "t", "f", "{}", "[]", '"', "\x00", "\\"]),
    ),
    # leading whitespace / BOM variants in front of a value
    st.builds(
        lambda pre, v: pre + v,
        st.sampled_from(["\ufeff", "\ufeff\ufeff", " ", "\t", "\n", "\r\n", "  \t"]),
        st.one_of(_recursive_value, _number, _string, _literal),
    ),
    # array/object with stray whitespace and trailing commas everywhere
    st.builds(
        lambda a, b, c, d, e: "[" + a + b + c + d + e + "]",
        _ws(),
        st.one_of(_number, _string, _literal),
        _ws(),
        st.sampled_from(["", ",", ",,"]),
        _ws(),
    ),
    st.builds(
        lambda a, k, c, v, d: "{" + a + k + c + v + d + "}",
        _ws(),
        _string,
        st.sampled_from([":", " : ", ":", " :"]),
        st.one_of(_number, _string, _literal, _recursive_value),
        st.sampled_from(["", ",", " ", ","]),
    ),
    # comments / non-JSON tokens that parsers sometimes mishandle
    st.sampled_from([
        "//c\n1", "/*c*/1", "1//c", "[1/*x*/,2]", '{"a":1}//t',
        "nan", "NAN", "inf", "-inf", "True", "False", "None",
        "0b101", "0o17", "1e", ".e1", "--1", "1..2",
        "[\u00a0]", "\u00a01", "1\u00a0",
    ]),
)

# ---------- improve_strategy: target remaining uncovered branches ----------

# Strings with every escape form interleaved with raw bytes, to exercise the
# string scanner's escape dispatch and end-of-input paths more thoroughly.
_string_stress = st.builds(
    lambda parts: '"' + parts + '"',
    st.lists(
        st.one_of(
            _safe,
            _esc(),
            _raw_control,
            _surrogate_esc,
            st.sampled_from([
                '"', '\\', '\\\\', '\\"', '\\/', '\\u', '\\u0', '\\u00',
                '\\u000', '\\u0000', '\\uD83D', '\\uDE00', '\\uD83D\\uDE00',
                '\\uD83D\\u', '\\uD83Dx', '\\x', '\\U0041', '\\a', '\\v',
                '\\0', '\\1', '\\7', '\x7f', '\x1f', '\x00',
            ]),
        ),
        min_size=1, max_size=16,
    ).map(lambda xs: "".join(xs)),
)

# Numbers at the integer/float boundary and exponent edge cases.
_number_stress = st.one_of(
    st.builds(
        lambda s, ip, fr, ex: s + ip + fr + ex,
        st.sampled_from(["", "-", "+"]),
        st.sampled_from([
            "0", "-0", "1", "-1", "9", "10", "99", "100",
            "9223372036854775807", "-9223372036854775808",
            "9223372036854775808", "18446744073709551616",
            "123456789012345678901234567890",
        ]),
        st.sampled_from([
            "", ".0", ".5", ".000", ".999999", ".123456789",
            ".0000000000000000000001", ".1", ".10", ".01",
        ]),
        st.sampled_from([
            "", "e0", "e1", "e-1", "e+1", "E0", "E1", "E-1", "E+1",
            "e308", "e309", "e-308", "e-309", "e-324", "e-325",
            "e999999", "e-999999", "e0001", "e+0001", "e-0001",
        ]),
    ),
    st.sampled_from([
        "0.0", "-0.0", "0e0", "-0e0", "0E0", "0e-0", "0e+0",
        "1e0", "-1e0", "1E0", "1e-0", "1e+0",
        "1.7976931348623157e308", "1.7976931348623159e308",
        "4.9406564584124654e-324", "2.2250738585072014e-308",
    ]),
)

# Structural boundary cases: nesting depth exactly at/around the limit,
# empty containers, and single-element variants.
_struct_stress = st.one_of(
    st.builds(
        lambda d, inner: "[" * d + inner + "]" * d,
        st.integers(min_value=1, max_value=1001),
        st.one_of(
            st.just(""), _number, _string, _literal,
            st.sampled_from(["[]", "{}", "[[]]", "[{}]", '{"a":[]}']),
        ),
    ),
    st.builds(
        lambda d, inner: '{"a":' * d + inner + "}" * d,
        st.integers(min_value=1, max_value=1001),
        st.one_of(st.just(""), _number, _string, _literal, st.just("0")),
    ),
    st.sampled_from([
        "[]", "{}", "[[]]", "[{}]", '{"a":[]}', '{"a":{}}',
        "[0]", '{"a":0}', "[[[[]]]]", '{"a":{"b":{}}}',
        "[" * 1000 + "]" * 1000,
        "[" * 1001 + "]" * 1001,
        "[" * 999 + "]" * 999,
        "[" * 1000 + "]" * 999,
        "[" * 999 + "]" * 1000,
        '{"a":' * 1000 + "0" + "}" * 1000,
        '{"a":' * 1001 + "0" + "}" * 1001,
        "[" * 1000 + "0" + "]" * 999,
        "[" * 999 + "0" + "]" * 1000,
    ]),
)

# Object key edge cases: empty keys, duplicate keys, keys with escapes,
# keys that look like numbers/literals, and missing/extra colons.
_key_stress = st.one_of(
    st.builds(
        lambda k, sep, v: "{" + k + sep + v + "}",
        st.one_of(
            st.just('""'),
            st.just('"a"'),
            st.just('"a\\u0000"'),
            st.just('"\\u0000"'),
            st.just('"\\"\\\\"'),
            st.just('"0"'),
            st.just('"true"'),
            st.just('"null"'),
            _string,
            _bad_string,
        ),
        st.sampled_from([":", " : ", ":", " :", "::", " ", ""]),
        st.one_of(_number, _string, _literal, _recursive_value, st.just("")),
    ),
    st.sampled_from([
        '{"a":1,"a":2}', '{"a":1,"a":2,"a":3}',
        '{"":1}', '{"":""}', '{"\\u0000":1}',
        '{"a":1,"b":2,"c":3,"d":4,"e":5}',
        '{"a":{"b":{"c":{"d":1}}}}',
        '{"a":[1,2,3],"b":{"c":[4,5,6]}}',
    ]),
)

# Whitespace variants in every slot, including exotic Unicode spaces and
# control characters that some parsers accept as whitespace.
_ws_stress = st.builds(
    lambda a, v, b: a + v + b,
    st.sampled_from([
        "", " ", "\t", "\n", "\r", "\r\n", "  ", "\t\t", "\n\n",
        "\x0b", "\x0c", "\x0d\x0a", "\u00a0", "\u2028", "\u2029",
        "\ufeff", " \t\n\r",
    ]),
    st.one_of(_recursive_value, _number, _string, _literal),
    st.sampled_from([
        "", " ", "\t", "\n", "\r", "\r\n", "  ", "\x0b", "\x0c",
        "\u00a0", "\u2028", "\u2029",
    ]),
)

# Truncation and corruption of otherwise-valid documents, to hit
# error-recovery and partial-parse branches.
_corrupt = st.builds(
    lambda v, i, repl: v[:i] + repl + v[i:],
    st.one_of(_recursive_value, _number, _string, _literal),
    st.integers(min_value=0, max_value=20),
    st.sampled_from([
        "", "\x00", "x", ",", ":", "[", "]", "{", "}", '"', "\\",
        "\n", " ", "1", "n", "t", "f", ".",
    ]),
)

_truncate = st.builds(
    lambda v, n: v[:n],
    st.one_of(_recursive_value, _number, _string, _literal, _deep_array, _deep_object),
    st.integers(min_value=0, max_value=50),
)

# NEW: targeted structural fuzzers to lift branch coverage in the parser's
# container/separator/error-recovery logic (the main gap at 76.7%).
_structural_stress = st.one_of(
    # nested arrays/objects with commas, colons, and stray tokens in every slot
    st.builds(
        lambda a, b, c, d, e, f, g: "[" + a + b + c + d + e + f + g + "]",
        _ws(),
        st.one_of(_number, _string, _literal, _bad_string),
        st.sampled_from([",", ", ", " ,", ",,", " ", "", ":", ";;"]),
        st.one_of(_number, _string, _literal, _bad_number),
        st.sampled_from([",", "", " ", ",,", ":"]),
        _ws(),
        st.sampled_from(["", ",", " ", ",,", "]"]),
    ),
    # object pairs with varied separators and missing/extra pieces
    st.builds(
        lambda a, k, c, v, d, e: "{" + a + k + c + v + d + e + "}",
        _ws(),
        st.one_of(_string, _bad_string, st.just("")),
        st.sampled_from([":", " : ", ":", " :", " ", "", "::"]),
        st.one_of(_number, _string, _literal, _bad_number, st.just("")),
        st.sampled_from(["", ",", ", ", " ,", ",,", " ", ":"]),
        _ws(),
    ),
    # mismatched brackets / interleaved openers and closers
    st.builds(
        lambda openers, mid, closers: openers + mid + closers,
        st.sampled_from(["[", "{", "[{", "{[", "[[", "{{", "[{["]),
        st.one_of(st.just(""), _number, _string, _literal, st.just("0")),
        st.sampled_from(["]", "}", "]}", "}]", "]]", "}}", "]}]"]),
    ),
    # deep-ish nesting with a corrupted inner region
    st.builds(
        lambda d, inner: "[" * d + inner + "]" * d,
        st.integers(min_value=1, max_value=50),
        st.one_of(
            st.just(""), st.just(","), st.just("["), st.just("]"),
            _number, _string, _literal, _bad_number, _bad_string,
            st.sampled_from(["[", "]", "{", "}", ":", ",", "[]", "{}"]),
        ),
    ),
    # valid structure truncated at a random interior boundary
    st.builds(
        lambda v, n: v[:n],
        st.one_of(_recursive_value, st.just('[1,2,3]'), st.just('{"a":1,"b":2}')),
        st.integers(min_value=0, max_value=25),
    ),
    # empty / whitespace-only / single-token documents and bare separators
    st.sampled_from([
        "", " ", "\n", "\t", ",", ":", "[", "]", "{", "}",
        "[ ]", "{ }", "[,]", "{,}", "[:]", "[::]", "[\n]",
        "[]", "{}", "null", "true", "false", "0",
    ]),
)

_improve_strategy = st.one_of(
    _string_stress,
    _number_stress,
    _struct_stress,
    _key_stress,
    _ws_stress,
    _corrupt,
    _truncate,
    _structural_stress,
)

strategy = st.one_of(
    _recursive_value,
    _deep_array,
    _deep_object,
    _deep_mixed,
    _deep_with_value,
    _malformed,
    _bad_string,
    _bad_number,
    _number,
    _string,
    _literal,
    _edge,
    _improve_strategy,
    st.builds(lambda a, c, b: a + c + b, _ws(), _recursive_value, _ws()),
    st.builds(lambda a, b: a + b, _recursive_value, st.sampled_from(
        ["", "\x00", "x", " ", "\n", "abc", "]"]
    )),
).map(lambda s: s if isinstance(s, str) else json.dumps(s))
```