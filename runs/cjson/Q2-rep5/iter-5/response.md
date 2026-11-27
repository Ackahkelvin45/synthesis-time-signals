```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------

_SAFE_CHARS = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789"
    " _-.,:;!?@#$%^&*()+=<>/|~`"
)

_CONTROL_CHARS = "".join(chr(i) for i in range(0x00, 0x20)) + "\x7f"

_SPECIAL = '"\\/\b\f\n\r\t'


def _string_body_char():
    return st.one_of(
        st.sampled_from(_SAFE_CHARS),
        st.sampled_from(_SPECIAL),
        st.sampled_from(_CONTROL_CHARS),
        st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF),
    )


def _escape_seq():
    simple = st.sampled_from('"\\/bfnrt')
    hexdig = st.sampled_from("0123456789abcdefABCDEF")
    unicode_esc = st.tuples(
        st.just("u"),
        hexdig, hexdig, hexdig, hexdig,
    ).map(lambda t: "".join(t))
    lone_surrogates = st.sampled_from(
        ["ud800", "udbff", "udc00", "udfff", "uD800"]
    )
    short_unicode = st.sampled_from(["u12", "uZZZZ", "u000", "u"])
    bad_escape = st.sampled_from(["x", "q", "U1234", "0", " "])
    return st.one_of(
        simple.map(lambda c: "\\" + c),
        unicode_esc.map(lambda s: "\\" + s),
        lone_surrogates.map(lambda s: "\\" + s),
        short_unicode.map(lambda s: "\\" + s),
        bad_escape.map(lambda s: "\\" + s),
    )


def _string_inner_piece():
    return st.one_of(
        _string_body_char().map(lambda c: c),
        _escape_seq(),
    )


def _json_string():
    body = st.lists(_string_inner_piece(), max_size=12).map("".join)
    return body.map(lambda s: '"' + s + '"')


def _broken_string():
    body = st.lists(_string_inner_piece(), max_size=8).map("".join)
    return st.one_of(
        body.map(lambda s: '"' + s),
        body.map(lambda s: s + '"'),
        st.sampled_from(["'abc'", '"a"b"', '"\\"', '"\\u12"', '"\\ud800"']),
    )


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

def _number():
    digits = st.text("0123456789", min_size=1, max_size=6)
    sign = st.sampled_from(["", "-"])

    int_part = st.one_of(
        st.just("0"),
        digits,
    )

    frac = st.one_of(
        st.just(""),
        digits.map(lambda d: "." + d),
        st.just("."),
    )

    exp = st.one_of(
        st.just(""),
        st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            digits,
        ).map(lambda t: "".join(t)),
        st.sampled_from(["e309", "E309", "e-309", "e9999", "e+9999",
                         "e308", "e-324", "E400"]),
    )

    normal = st.tuples(sign, int_part, frac, exp).map(lambda t: "".join(t))

    special = st.sampled_from([
        "0x10", "0xDEADBEEF", "0X1f", "1.", ".5", "+1", "-", "+",
        "01", "007", "-01", "1e", "1e+", "1.e5", "0x", "--1",
        "1e309", "1e-400", "9" * 20, "-" + "9" * 30,
    ])

    return st.one_of(normal, special)


# ---------------------------------------------------------------------------
# Whitespace
# ---------------------------------------------------------------------------

_ws = st.text(" \t\n\r", max_size=3)


# ---------------------------------------------------------------------------
# Recursive value / object / array
# ---------------------------------------------------------------------------

def _scalar():
    return st.one_of(
        _json_string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        st.sampled_from([
            "NaN", "Infinity", "-Infinity", "TRUE", "Null", "nul",
            "tru", "fals", "undefined",
        ]),
    )


def _obj_from_values(value_strat):
    pair = st.tuples(_json_string(), _ws, st.just(":"), _ws, value_strat).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )
    pairs = st.lists(pair, max_size=4)

    def build(ps):
        sep = st.tuples(st.just(","), _ws).map(lambda t: t[0] + t[1])

        def assemble(separators):
            out = []
            for i, p in enumerate(ps):
                out.append(p)
                if i < len(separators):
                    out.append(separators[i])
            return "".join(out)

        nsep = max(0, len(ps) - 1)
        return st.lists(sep, min_size=nsep, max_size=nsep).map(assemble)

    empty = st.just("{}")
    nonempty = pairs.flatmap(build).map(lambda s: "{" + s + "}")
    broken = st.sampled_from([
        "{,}", '{"a":1,}', '{"a":1,,}', '{"a" 1}', '{"a":}',
        '{"a":1', "{", "}", '{"a":1 "b":2}', '{a:1}', '{"a":1,,"b":2}',
    ])
    return st.one_of(empty, nonempty, broken)


def _arr_from_values(value_strat):
    items = st.lists(value_strat, max_size=4)

    def build(vs):
        sep = st.tuples(st.just(","), _ws).map(lambda t: t[0] + t[1])

        def assemble(seps):
            out = []
            for i, v in enumerate(vs):
                out.append(v)
                if i < len(seps):
                    out.append(seps[i])
            return "".join(out)

        nsep = max(0, len(vs) - 1)
        return st.lists(sep, min_size=nsep, max_size=nsep).map(assemble)

    empty = st.just("[]")
    nonempty = items.flatmap(build).map(lambda s: "[" + s + "]")
    broken = st.sampled_from([
        "[,]", "[1,]", "[1,,2]", "[1 2]", "[", "]", "[1", "[1,2",
        "[[]", "[1,2,]", "[1,2,,]",
    ])
    return st.one_of(empty, nonempty, broken)


def _value():
    return st.recursive(
        _scalar(),
        lambda children: st.one_of(
            _obj_from_values(children),
            _arr_from_values(children),
        ),
        max_leaves=40,
    )


# ---------------------------------------------------------------------------
# Deep nesting near the ~1000-level limit
# ---------------------------------------------------------------------------

def _deep_nesting():
    depth = st.one_of(
        st.integers(min_value=990, max_value=1010),
        st.sampled_from([1, 2, 100, 500, 999, 1000, 1001, 1002]),
    )

    def build(d):
        if d <= 0:
            return "0"
        if d % 2 == 0:
            return "[" + build(d - 1) + "]"
        return '{"k":' + build(d - 1) + "}"

    return depth.map(build)


# ---------------------------------------------------------------------------
# Malformed near-valid whole documents
# ---------------------------------------------------------------------------

def _malformed_document():
    return st.sampled_from([
        "", " ", "\n", "{", "[", '"', "\\",
        "tru", "fals", "nul", "NaN", "Infinity",
        "+1", ".5", "-", "1.", "01", "0x10",
        '{"a":1,}', "[1,2,]", '{"a" 1}', '{"a":}',
        '{"a":1 "b":2}', '{"a":1,,}', "[1,,2]",
        '"\ud800"', '"\\ud800"', '"\\udbff"',
        "{,}", "[,]", '{"a":1',
        "\ufeff", "\ufeff{}", "\ufeff[]",
        "1abc", "1 2", "truefalse",
    ])


def _bom_prefixed():
    inner = _value()
    return inner.map(lambda v: "\ufeff" + v)


def _nul_containing():
    return st.one_of(
        st.just("\x00"),
        st.just('"\x00"'),
        st.just('{"a":\x001}'),
        st.just("[1,\x002]"),
        st.just("1\x00"),
        _value().map(lambda v: v + "\x00"),
        _value().map(lambda v: "\x00" + v),
    )


def _trailing_content():
    return st.tuples(_value(), st.text(max_size=6)).map(
        lambda t: t[0] + t[1]
    )


# ---------------------------------------------------------------------------
# NEW: structured mutations that exercise deeper parser branches
# ---------------------------------------------------------------------------

def _mutated_document():
    """Take a valid-ish document and apply a small structural mutation."""
    base = _value()

    def mutate(v):
        mutations = [
            lambda s: s + ",",
            lambda s: "," + s,
            lambda s: s.replace(":", "", 1),
            lambda s: s.replace(",", "", 1),
            lambda s: s.replace('"', "", 1),
            lambda s: s.replace("[", "[[", 1),
            lambda s: s.replace("]", "]]", 1),
            lambda s: s.replace("{", "{{", 1),
            lambda s: s.replace("}", "}}", 1),
            lambda s: s[: len(s) // 2] + s[len(s) // 2:],  # no-op-ish
            lambda s: s + " ",
            lambda s: s + "\n",
            lambda s: s.replace("true", "tru", 1),
            lambda s: s.replace("null", "nul", 1),
            lambda s: s.replace("false", "fals", 1),
            lambda s: s + s,  # doubled document
            lambda s: s[: len(s) // 2],  # truncated
        ]
        return st.sampled_from(mutations).map(lambda f: f(v))

    return base.flatmap(mutate)


def _key_value_edges():
    """Objects with edge-case keys (empty, unicode, escapes, long)."""
    key = st.one_of(
        st.just('""'),
        st.just('"\\u0000"'),
        st.just('"\\ud800"'),
        st.just('"\\"'),
        st.just('"a\\/b"'),
        st.text(max_size=8).map(lambda s: '"' + s.replace('"', '') + '"'),
    )
    val = _value()
    return st.tuples(key, val).map(lambda t: "{" + t[0] + ":" + t[1] + "}")


def _whitespace_heavy():
    """Valid values padded with lots of whitespace in tricky positions."""
    big_ws = st.text(" \t\n\r", min_size=0, max_size=20)
    return st.tuples(big_ws, _value(), big_ws).map(
        lambda t: t[0] + t[1] + t[2]
    )


def _array_object_mix():
    """Nested arrays/objects with mixed separators and whitespace."""
    inner = st.one_of(
        st.just("[1,2,3]"),
        st.just('{"a":1,"b":2}'),
        st.just('[[[[]]]]'),
        st.just('{"a":{"b":{"c":[]}}}'),
        st.just('[{"a":[1,{"b":2}]}]'),
    )
    return st.tuples(inner, _ws, inner).map(lambda t: t[0] + t[1] + t[2])


# ---------------------------------------------------------------------------
# NEW: target low-coverage parser branches
# ---------------------------------------------------------------------------

def _string_escape_edges():
    """Strings stressing escape decoding: valid, invalid, surrogate pairs,
    truncated unicode, and boundary code points."""
    pieces = [
        '"\\u0000"', '"\\uFFFF"', '"\\uD834\\uDD1E"',
        '"\\uD834"', '"\\uDD1E"', '"\\uD834\\u0041"',
        '"\\u0041\\uD834"', '"\\uD834\\uD834"',
        '"\\uDBFF\\uDFFF"', '"\\uDC00"', '"\\uDBFF"',
        '"\\u00"', '"\\u0"', '"\\u"', '"\\u0G00"',
        '"\\u12345"', '"\\u1234\\u"',
        '"\\\\"', '"\\/"', '"\\b\\f\\n\\r\\t"',
        '"\\a"', '"\\v"', '"\\\'"', '"\\0"',
        '"a\\u0062c"', '"\\u0022"', '"\\u005C"',
        '"\\u002F"', '"\\u0020"',
    ]
    return st.sampled_from(pieces)


def _number_edges():
    """Numbers stressing the numeric conversion branches: int/uint overflow,
    subnormals, negative zero, exponent boundaries, leading zeros."""
    return st.sampled_from([
        "0", "-0", "0.0", "-0.0",
        "2147483647", "2147483648", "-2147483648", "-2147483649",
        "4294967295", "4294967296", "-4294967296",
        "9223372036854775807", "9223372036854775808",
        "-9223372036854775808", "-9223372036854775809",
        "18446744073709551615", "18446744073709551616",
        "1e308", "1e309", "-1e309", "1e-308", "1e-324", "1e-325",
        "2.2250738585072014e-308",
        "1.7976931348623157e308", "1.7976931348623159e308",
        "4.9406564584124654e-324",
        "1E308", "1E-308", "1e+308", "1e-0",
        "0e0", "0e999", "-0e-999",
        "123456789012345678901234567890",
        "1.0000000000000000000001",
    ])


def _utf8_edges():
    """Strings containing UTF-8 boundary and multibyte sequences, including
    encoded surrogates and overlong forms as raw bytes-in-str."""
    chars = [
        "\x00", "\x7f", "\x80", "\xbf", "\xc0", "\xc1", "\xc2",
        "\xdf", "\xe0", "\xed", "\xef", "\xf0", "\xf4", "\xf5", "\xff",
        "\u0080", "\u07ff", "\u0800", "\ud7ff", "\ue000", "\uffff",
        "\U00010000", "\U0010ffff",
        "\u00e9", "\u4e2d", "\U0001F600",
    ]
    body = st.lists(st.sampled_from(chars), max_size=6).map("".join)
    return body.map(lambda s: '"' + s.replace('"', '\\"') + '"')


def _literal_edges():
    """Literal token edge cases that hit keyword-matching branches."""
    return st.sampled_from([
        "true", "false", "null",
        "true ", "false ", "null ",
        "truex", "falsey", "nullz",
        "t", "tr", "tru", "f", "fa", "fal", "fals",
        "n", "nu", "nul",
        "True", "False", "None", "NULL", "TRUE", "FALSE",
        "nan", "inf", "-inf", "+inf", "infinity", "-infinity",
    ])


def _structure_edges():
    """Container edge cases targeting object/array state-machine branches."""
    return st.sampled_from([
        "{}", "[]", "[[[]]]", "{{}}",
        '{"":1}', '{"a":{}}', '{"a":[]}',
        '{"a":1,"a":2}', '{"a":1,"b":2,"c":3}',
        '[1]', '[1,2]', '[1,[2,[3]]]',
        '[{"a":1},{"b":2}]',
        '{"a":[{"b":[{"c":1}]}]}',
        '{"a":true,"b":false,"c":null}',
        '{"a":1} {"b":2}',
        '[1][2]',
        '{"a":1}{"b":2}',
        '{"a":1}\n[2]',
    ])


def _comment_and_noise():
    """Comment-like and noise tokens that often trip parsers."""
    return st.sampled_from([
        "//", "/*", "*/", "//x", "/*x*/",
        "#", "##", "%", "&",
        "{}//", "[]//",
        "1//", "true//",
        "\x00\x00", "\xff\xfe",
    ])


# ---------------------------------------------------------------------------
# NEW: token-level fuzzing targeting parser state-machine branches
# ---------------------------------------------------------------------------

def _token_soup():
    """Random sequences of JSON-ish tokens joined by random whitespace.

    This directly targets the parser's token-dispatch and error-recovery
    branches, which are the main source of missed branch coverage.
    """
    tokens = st.sampled_from([
        "{", "}", "[", "]", ",", ":", " ", "\t", "\n", "\r",
        '"a"', '""', '"\\u0041"', '"\\n"',
        "0", "1", "-1", "1.5", "1e10", "-0", "01", "1.", ".5",
        "true", "false", "null", "tru", "fals", "nul",
        "NaN", "Infinity", "-Infinity",
        "//", "/*", "*/", "#",
        "\\", "'", "\x00", "\ufeff",
    ])
    return st.lists(tokens, min_size=1, max_size=12).map("".join)


def _pair_soup():
    """Two-token combinations that exercise token-boundary branches."""
    a = st.sampled_from([
        "{", "[", '"a"', "1", "-", "1.", ".", "e", "E", "+", "true",
        "false", "null", "tru", "\\", "\x00", "\ufeff", "//", "/*",
    ])
    b = st.sampled_from([
        "}", "]", '"b"', "2", "0", "e5", "-", "+", ":", ",", " ",
        "\x00", "\\", "/", "*", "\ufeff",
    ])
    return st.tuples(a, b).map(lambda t: t[0] + t[1])


# ---------------------------------------------------------------------------
# NEW: recursive token-tree fuzzing (improves branch coverage)
# ---------------------------------------------------------------------------

def _token_tree():
    """Recursively assemble a token stream that closely mimics real JSON
    syntax but with controlled corruption at each level. This targets the
    parser's recursive descent / state-machine branches much more densely
    than flat token soup, while remaining cheap to shrink."""
    atom = st.one_of(
        st.sampled_from([
            "0", "1", "-1", "1.5", "1e10", "-0", "01", "1.", ".5",
            "true", "false", "null", "tru", "fals", "nul",
            '"a"', '""', '"\\u0041"', '"\\n"', '"\\ud800"',
            "NaN", "Infinity",
        ]),
        _token_soup(),
    )

    def container(children):
        item = children
        arr = st.lists(item, max_size=3).map(lambda xs: "[" + ",".join(xs) + "]")
        obj = st.lists(
            st.tuples(_json_string(), item).map(lambda t: t[0] + ":" + t[1]),
            max_size=3,
        ).map(lambda ps: "{" + ",".join(ps) + "}")
        # Corrupted container variants
        arr_bad = st.lists(item, max_size=3).map(
            lambda xs: "[" + ",".join(xs) + st.sampled_from([",", "", " "]).example() + "]"
        ) if False else st.lists(item, max_size=3).map(
            lambda xs: "[" + ",,".join(xs) + "]"
        )
        obj_bad = st.lists(
            st.tuples(_json_string(), item).map(lambda t: t[0] + " " + t[1]),
            max_size=3,
        ).map(lambda ps: "{" + ",".join(ps) + "}")
        return st.one_of(arr, obj, arr_bad, obj_bad)

    return st.recursive(atom, container, max_leaves=12)


# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

_value_strategy = _value()

strategy = st.one_of(
    _value_strategy,
    _deep_nesting(),
    _malformed_document(),
    _bom_prefixed(),
    _nul_containing(),
    _trailing_content(),
    _broken_string(),
    _mutated_document(),
    _key_value_edges(),
    _whitespace_heavy(),
    _array_object_mix(),
    _string_escape_edges(),
    _number_edges(),
    _utf8_edges(),
    _literal_edges(),
    _structure_edges(),
    _comment_and_noise(),
    _token_soup(),
    _pair_soup(),
    _token_tree(),
)
```