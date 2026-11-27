```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------

# A pool of "interesting" characters that appear in JSON text and edges.
_SAFE_CHARS = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789"
    " _-.,:;!?@#$%^&*()+=<>/|~`"
)

# Raw control / NUL bytes are accepted inside strings by the target parser.
_CONTROL_CHARS = "".join(chr(i) for i in range(0x00, 0x20)) + "\x7f"

# Characters that need escaping in valid JSON, plus a few tricky ones.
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
    # Deliberately include lone-surrogate escapes and malformed escapes.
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


# A well-formed-ish JSON string literal (may contain raw control chars,
# lone surrogate escapes, etc. -- all accepted by the target).
def _json_string():
    body = st.lists(_string_inner_piece(), max_size=12).map("".join)
    return body.map(lambda s: '"' + s + '"')


# Malformed / unterminated strings.
def _broken_string():
    body = st.lists(_string_inner_piece(), max_size=8).map("".join)
    return st.one_of(
        body.map(lambda s: '"' + s),               # unterminated
        body.map(lambda s: s + '"'),               # missing open quote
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
        digits,                                    # may have leading zeros
    )

    frac = st.one_of(
        st.just(""),
        digits.map(lambda d: "." + d),
        st.just("."),                              # trailing dot
    )

    exp = st.one_of(
        st.just(""),
        st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            digits,
        ).map(lambda t: "".join(t)),
        # extreme exponents incl. overflow magnitudes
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


def _ws_join(*parts):
    """Join a tuple of (text, ws) pieces into a single string."""
    return st.tuples(*parts).map(lambda t: "".join(t))


# ---------------------------------------------------------------------------
# Recursive value / object / array
# ---------------------------------------------------------------------------

def _scalar():
    return st.one_of(
        _json_string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        # near-valid-but-malformed scalars
        st.sampled_from([
            "NaN", "Infinity", "-Infinity", "TRUE", "Null", "nul",
            "tru", "fals", "undefined",
        ]),
    )


def _pair():
    # key : value  (with optional whitespace, occasionally missing colon)
    key = _json_string()
    colon = st.one_of(st.just(":"), st.just(""), st.just("::"))
    return st.tuples(
        key, _ws, colon, _ws,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]).flatmap(
        lambda prefix: _value().map(lambda v: prefix + v)
    )


def _obj_from_values(value_strat):
    pair = st.tuples(_json_string(), _ws, st.just(":"), _ws, value_strat).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )
    pairs = st.lists(pair, max_size=4)

    def build(ps):
        inner = st.tuples(
            st.just(","), _ws,
        ).map(lambda t: t[0] + t[1])
        sep = inner
        joined = st.tuples(
            st.just(""),  # placeholder
        )

        # Build with separators between pairs.
        def assemble(separators):
            out = []
            for i, p in enumerate(ps):
                out.append(p)
                if i < len(separators):
                    out.append(separators[i])
            return "".join(out)

        return st.lists(sep, min_size=max(0, len(ps) - 1),
                        max_size=max(0, len(ps) - 1)).map(assemble)

    empty = st.just("{}")
    nonempty = pairs.flatmap(build).map(lambda s: "{" + s + "}")
    # malformed object variants
    broken = st.sampled_from([
        "{,}", "{,}", '{"a":1,}', '{"a":1,,}', '{"a" 1}', '{"a":}',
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
    # Recursive: scalars at the leaves, obj/arr as the recursive branches.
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
    # Depth concentrated near the 1000-level limit.
    depth = st.one_of(
        st.integers(min_value=990, max_value=1010),
        st.sampled_from([1, 2, 100, 500, 999, 1000, 1001, 1002]),
    )

    def build(d):
        if d <= 0:
            return "0"
        # alternate array/object wrappers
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
        "{,}", "[,]", "{,}", '{"a":1',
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
# Top-level strategy
# ---------------------------------------------------------------------------

_value_strategy = _value()

# Structured mutation of valid documents: take a well-formed value and
# introduce a single localized corruption, exercising error-recovery paths
# more densely than fully random generation.
_CORRUPTIONS = [
    lambda s: s[:-1] if s else s,                  # truncate last char
    lambda s: s + ",",
    lambda s: s + ":",
    lambda s: s.replace(",", ",,", 1),
    lambda s: s.replace(":", "::", 1),
    lambda s: s.replace('"', "", 1),
    lambda s: s.replace("[", "[[", 1),
    lambda s: s.replace("{", "{{", 1),
    lambda s: s + "x",
    lambda s: "x" + s,
]


def _mutated_value():
    corrupt = st.sampled_from(_CORRUPTIONS)
    return st.tuples(_value_strategy, corrupt).map(lambda t: t[1](t[0]))


# IMPROVEMENT: build a strategy that yields a *valid* JSON document by
# round-tripping through json.dumps on a randomly generated Python object.
# This exercises the parser's happy path and deep/wide structures with
# correct syntax, complementing the hand-rolled near-valid generators.
_json_scalar = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=12),
)


def _python_value():
    return st.recursive(
        _json_scalar,
        lambda children: st.one_of(
            st.lists(children, max_size=4),
            st.dictionaries(st.text(max_size=8), children, max_size=4),
        ),
        max_leaves=30,
    )


def _valid_json_document():
    return _python_value().map(
        lambda v: json.dumps(v, ensure_ascii=False, allow_nan=False)
    )


# IMPROVEMENT: multi-byte UTF-8 / astral plane and overlong-ish sequences
# encoded as raw text, to stress the parser's UTF-8 decoding paths.
_utf8_edge = st.sampled_from([
    "\u00e9", "\u20ac", "\uffff", "\ud7ff",
    "\U0001f600", "\U0010ffff", "\U00010000",
    "\u0080", "\u07ff", "\u0800",
    "\ufeff", "\ufffd",
])


def _utf8_string():
    pieces = st.lists(
        st.one_of(_utf8_edge, _string_inner_piece()), max_size=8
    ).map("".join)
    return pieces.map(lambda s: '"' + s + '"')


def _utf8_document():
    return st.one_of(
        _utf8_string(),
        st.tuples(st.just("["), _utf8_string(), st.just("]")).map(
            lambda t: "".join(t)
        ),
        st.tuples(st.just('{"k":'), _utf8_string(), st.just("}")).map(
            lambda t: "".join(t)
        ),
    )


strategy = st.one_of(
    _value_strategy,
    _mutated_value(),
    _deep_nesting(),
    _malformed_document(),
    _bom_prefixed(),
    _nul_containing(),
    _trailing_content(),
    _broken_string(),
    _valid_json_document(),
    _utf8_document(),
)
```