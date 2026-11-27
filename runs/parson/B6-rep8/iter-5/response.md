```python
from hypothesis import strategies as st
import json

# ---------- building blocks ----------

# Safe single characters for JSON strings (no raw NUL, no unescaped control chars).
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # no lone surrogates as raw code points
    blacklist_characters="\x00",
).filter(lambda c: c != "\\" and c != '"' and ord(c) >= 0x20)

# Escape sequences.
_hex = st.sampled_from("0123456789abcdefABCDEF")
_u_escape = st.tuples(st.just("u"), _hex, _hex, _hex, _hex).map("".join)
_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_esc = st.one_of(_simple_escapes, _u_escape.map(lambda s: "\\" + s))

# Interesting unicode escapes: NUL, control, surrogates, high planes, max.
_interesting_u = st.sampled_from([
    "\\u0000", "\\u0001", "\\u001f", "\\u0020", "\\u007f",
    "\\u0080", "\\u00ff", "\\u07ff", "\\u0800", "\\uffff",
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD834\\uDD1E",  # surrogate pair
    "\\uFFFF", "\\uFFFE",
])

_string_body = st.one_of(
    _safe_chars.map(str),
    _esc,
    _interesting_u,
)

# A proper JSON string literal.
_string = st.one_of(
    st.just('""'),
    st.lists(_string_body, min_size=0, max_size=8).map(lambda parts: '"' + "".join(parts) + '"'),
    st.lists(_string_body, min_size=1, max_size=3).map(lambda p: '"' + "".join(p) + '"'),
)

# Object keys: strings, sometimes duplicated deliberately.
_key = st.one_of(
    st.just('"k"'),
    st.just('"a"'),
    st.just('""'),
    _string,
)

# ---------- numbers ----------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_nonzero = st.text(alphabet="123456789", min_size=1, max_size=1)

_int_part = st.one_of(
    st.just("0"),
    st.tuples(_nonzero, st.text(alphabet="0123456789", min_size=0, max_size=8)).map("".join),
)

_frac = st.tuples(st.just("."), _digits).map("".join)

_exp = st.tuples(
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=4),
).map("".join)

_sign = st.sampled_from(["", "-"])

_number = st.one_of(
    # normal numbers
    st.tuples(_sign, _int_part, st.one_of(st.just(""), _frac), st.one_of(st.just(""), _exp)).map("".join),
    # extreme magnitudes / overflow
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1.7976931348623157e308",
        "1e-400", "-1e-400", "0e0", "0.0", "-0", "-0.0",
        "1E999", "123456789012345678901234567890",
        "1e+308", "1E-308", "2.2250738585072014e-308",
        "9" * 30, "-" + "9" * 30,
        "1.0e999999",
    ]),
    # lenient-but-weird (parser may accept)
    st.sampled_from(["-", "-.", "+1", ".5", "1.", "01", "-01", "+.5", "-.5"]),
)

# ---------- recursive JSON values ----------

# Leaf values.
_leaf = st.one_of(
    _string,
    _number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

# Malformed fragments used to build near-valid-but-broken inputs.
_malformed_leaf = st.one_of(
    st.just('"unterminated'),
    st.just('"bad\\q"'),
    st.just('"bad\\u12"'),
    st.just("tru"),
    st.just("fals"),
    st.just("nul"),
    st.just(""),
)

def _make_obj(pairs):
    return "{" + ",".join(pairs) + "}"

def _make_arr(items):
    return "[" + ",".join(items) + "]"

# Recursive strategy: leaves + objects/arrays.
_value = st.recursive(
    _leaf,
    lambda children: st.one_of(
        # object: list of "key:value" strings
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=0,
            max_size=3,
        ).map(_make_obj),
        # array
        st.lists(children, min_size=0, max_size=3).map(_make_arr),
        # malformed object variants
        st.lists(
            st.tuples(_key, children).map(lambda t: t[0] + t[1]),  # missing colon
            min_size=1,
            max_size=3,
        ).map(_make_obj),
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=2,
            max_size=3,
        ).map(lambda ps: "{" + ",".join(ps) + ",}"),  # trailing comma
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=1,
            max_size=2,
        ).map(lambda ps: "{" + ",,".join(ps) + "}"),  # double comma
    ),
    max_leaves=6,
)

# ---------- deep nesting near the 2048 cap ----------

def _deep_nesting():
    # Build nested arrays/objects at depths near 2048.
    depth = st.integers(min_value=1, max_value=2050)
    kind = st.sampled_from(["arr", "obj", "mixed"])
    inner = st.one_of(_leaf, st.just("0"), st.just('""'))

    def build(d, k, core):
        if k == "arr":
            return "[" * d + core + "]" * d
        elif k == "obj":
            return '{"a":' * d + core + "}" * d
        else:
            # alternate
            prefix = ""
            suffix = ""
            for i in range(d):
                if i % 2 == 0:
                    prefix += "["
                    suffix = "]" + suffix
                else:
                    prefix += '{"a":'
                    suffix = "}" + suffix
            return prefix + core + suffix

    return st.tuples(depth, kind, inner).map(lambda t: build(t[0], t[1], t[2]))

_deep = _deep_nesting()

# ---------- top-level combination ----------

# Trailing content after a complete value (accepted by parser).
_trailing = st.one_of(
    st.just(""),
    st.just("abc"),
    st.just(" garbage"),
    st.just("xyz"),
    st.just("\n\n"),
    st.just("{}"),
    st.just("[]"),
    st.just("/*c*/"),
    st.just("//c"),
)

# Whitespace wrapper.
_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

_top = st.one_of(
    # well-formed-ish values
    st.tuples(_ws, _value, _ws, _trailing).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    # deep nesting
    st.tuples(_ws, _deep, _ws).map(lambda t: t[0] + t[1] + t[2]),
    # empty containers explicitly
    st.sampled_from(["{}", "[]", " {}", "[] ", "{}[]", "[]{}", "{ }", "[ ]"]),
    # malformed-only leaves
    st.tuples(_ws, _malformed_leaf, _ws).map(lambda t: t[0] + t[1] + t[2]),
    # duplicate keys
    st.sampled_from([
        '{"k":0,"k":1}',
        '{"a":1,"a":2,"b":3}',
        '{"":1,"":2}',
        '{"k":{},"k":[]}',
    ]),
    # extreme numbers
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1e-400", "0", "-0",
        "1E999", "-1.", "+1", ".5", "01", "-",
    ]),
    # surrogate escapes
    st.sampled_from([
        '"\\uD800"', '"\\uDC00"', '"\\uD834\\uDD1E"',
        '"\\u0000"', '"\\u001f"', '"a\\u0000b"',
    ]),
    # truncations of valid documents (parser robustness near EOF)
    st.sampled_from([
        "{", "[", '"', '{"a"', '{"a":', '{"a":1', "[1", "[1,", "[1,2",
        '{"a":1,', '{"a":1,"b"', '{"a":1,"b":', '{"a":1,"b":2',
        '{"a":[1,2', '{"a":[1,2]', '{"a":{"b":', '{"a":{"b":1',
        '"\\', '"\\u', '"\\uD', '"\\uD8', '"\\uD800', '"\\uD800\\',
        '"\\uD800\\u', '"\\uD800\\uD', '"\\uD800\\uDC',
        "-", "1e", "1e+", "1e-", "1.", "0x", "tru", "fals", "nul",
    ]),
    # structural corruption of otherwise valid shapes
    st.sampled_from([
        '{"a" 1}', '{"a"::1}', '{:"a"}', '{"a":1 "b":2}',
        '[1 2]', '[,]', '[1,,2]', '[,1]', '[1,]',
        '{"a":1}}', '[[1]]]', '{{"a":1}}', '{"a":[}',
        '{"a":1]', '[1,2}', '{"a":1,"b":2,}',
        '{"a":01}', '{"a":+1}', '{"a":.5}', '{"a":1.}',
        '{"a":truex}', '{"a":nullx}', '{"a":falsey}',
        '\x00', '{"a":\x00}', '"\x00"',
    ]),
    # number edge cases: leading zeros, sign oddities, huge exponents
    st.sampled_from([
        "00", "-00", "0.0e0", "-0e-0", "1e000000000000000000000",
        "1e-000000000000000000000", "1.7976931348623159e308",
        "-1.7976931348623159e308", "4.9406564584124654e-324",
        "2.2250738585072011e-308", "1e-324", "-1e-324",
        "123456789012345678901234567890.123456789012345678901234567890e+12345",
        "1E+00000000000000000000000000000001",
        "0e999999999999999999999", "-0.00000000000000000000000000000001e-999999",
        "9007199254740993", "9007199254740992", "18446744073709551616",
        "-9223372036854775809", "9223372036854775808",
    ]),
    # string escapes: incomplete, invalid, and control-char edge cases
    st.sampled_from([
        '"\\x41"', '"\\U0041"', '"\\u"', '"\\u0"', '"\\u00"', '"\\u000"',
        '"\\uD800\\uD800"', '"\\uDC00\\uDC00"', '"\\uD800x"',
        '"\\uD800\\n"', '"\\uDBFF\\uDFFF"', '"\\u0000\\u0000"',
        '"a\x01b"', '"a\x1fb"', '"a\x7fb"', '"tab\there"', '"nl\nhere"',
        '"quote\\"inside"', '"back\\\\slash"', '"slash\\/inside"',
        '"\\/"', '"\\b\\f\\n\\r\\t"', '"\\u0022"', '"\\u005c"',
    ]),
    # whitespace and separator torture
    st.sampled_from([
        " \t\r\n{ \t\r\n\"a\" \t\r\n: \t\r\n1 \t\r\n} \t\r\n",
        "[ \t\r\n1 \t\r\n, \t\r\n2 \t\r\n]",
        '{\f"a":1}', '{\v"a":1}', '[\f1]', '[\v1]',
        '\u00a0{"a":1}', '\u2028{"a":1}', '\u2029{"a":1}',
        '\ufeff{"a":1}', '{"a":1}\ufeff',
        '{"a":1}\x00', '{"a":1}\x00garbage',
        '{"a":1}\n\n\n\n\n\n\n\n\n\n',
    ]),
    # truncated deep nesting near the cap (robustness at depth limits)
    st.sampled_from([
        "[" * 2047, "[" * 2048, "[" * 2049, "[" * 2050,
        "[" * 2048 + "]", "[" * 2048 + "0" + "]" * 2048,
        '{"a":' * 2048, '{"a":' * 2048 + "0" + "}" * 2048,
        "[" * 1024 + '{"a":' * 1024 + "0" + "}" * 1024 + "]" * 1024,
        "[" * 3000, '{"a":' * 3000,
    ]),
    # UTF-8 / BOM / non-ASCII content
    st.sampled_from([
        '"\u00e9"', '"\u4e2d\u6587"', '"\U0001F600"', '"\u00e9\u4e2d\U0001F600"',
        '{"\u00e9":1}', '{"\u4e2d":1}', '{"\U0001F600":1}',
        '\u00e9', '\u4e2d', '\U0001F600',
        '{"a":"\u00e9"}', '["\u00e9"]',
    ]),
)

strategy = _top
```