```python
from hypothesis import strategies as st
import json

# ---- helpers -------------------------------------------------------------

def _join(parts):
    return "".join(parts)

# Safe string characters (no raw NUL, but allow other control chars as escapes only)
_SAFE = st.sampled_from(list("abcXYZ019 _-./:;!?@#$%^&*()[]{}<>~`|+=,"))

_ESCAPES = st.sampled_from([
    '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
    '\\u0000', '\\u001f', '\\u007f', '\\u00e9', '\\u2603',
    '\\uD800', '\\uDC00', '\\uD834', '\\uDD1E', '\\uDBFF', '\\uDFFF',
    '\\u12ab', '\\uFFFF', '\\u0001', '\\u0009',
])

def _string_body():
    return st.one_of(
        st.just(""),
        st.lists(_SAFE, min_size=1, max_size=8).map(_join),
        st.lists(_ESCAPES, min_size=1, max_size=4).map(_join),
        st.lists(st.one_of(_SAFE, _ESCAPES), min_size=1, max_size=8).map(_join),
    )

_string = _string_body().map(lambda b: '"' + b + '"')

# ---- numbers -------------------------------------------------------------

_DIGITS = st.text(alphabet="0123456789", min_size=1, max_size=6)
_INT = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"), st.text(alphabet="0123456789", max_size=6)).map(_join),
)
_FRAC = st.tuples(st.just("."), _DIGITS).map(_join)
_EXP = st.tuples(
    st.sampled_from("eE"),
    st.one_of(st.just(""), st.sampled_from("+-")),
    _DIGITS,
).map(_join)

def _number():
    base = st.tuples(
        st.one_of(st.just(""), st.just("-")),
        _INT,
        st.one_of(st.just(""), _FRAC),
        st.one_of(st.just(""), _EXP),
    ).map(_join)
    extreme = st.sampled_from([
        "1e309", "-1e309", "1e400", "-1e400", "1e999999",
        "1E+308", "1e-400", "0e0", "0e999", "-0", "-0.0",
        "123456789012345678901234567890",
        "1.7976931348623157e308", "2.2250738585072014e-308",
        "1e308", "9" * 30, "1" + "0" * 40,
        "1.0e+0000001", "0.0000000000001e300",
    ])
    lenient = st.sampled_from(["-", "-.", "+1", ".5", "1.", "01", "-01", "00", "+"])
    return st.one_of(base, extreme, lenient)

# ---- recursive values ----------------------------------------------------

def _value(depth):
    leaf = st.one_of(
        _string,
        _number(),
        st.just("true"),
        st.just("false"),
        st.just("null"),
    )
    if depth <= 0:
        return leaf
    return st.one_of(
        leaf,
        _obj(depth - 1),
        _arr(depth - 1),
    )

def _pair(depth):
    return st.tuples(
        _string,
        st.just(":"),
        _value(depth),
    ).map(_join)

def _obj(depth):
    empty = st.just("{}")
    pairs = st.lists(_pair(depth), min_size=1, max_size=4).map(
        lambda ps: "{" + ",".join(ps) + "}"
    )
    dup = st.tuples(
        _string,
        st.just(":"),
        _value(depth),
        st.just(","),
        _string,
        st.just(":"),
        _value(depth),
    ).map(lambda t: "{" + "".join(t) + "}")
    return st.one_of(empty, pairs, dup)

def _arr(depth):
    empty = st.just("[]")
    elems = st.lists(_value(depth), min_size=1, max_size=5).map(
        lambda vs: "[" + ",".join(vs) + "]"
    )
    return st.one_of(empty, elems)

# ---- deep nesting near the cap ------------------------------------------

def _deep(depth):
    return st.one_of(
        st.tuples(st.just("[" * depth), _value(0), st.just("]" * depth)).map(_join),
        st.tuples(
            st.just('{"k":' * depth),
            _value(0),
            st.just("}" * depth),
        ).map(_join),
    )

_DEPTHS = st.one_of(
    st.sampled_from([1, 2, 3, 5, 10, 50, 100, 500, 1000]),
    st.integers(min_value=2000, max_value=2050),
    st.integers(min_value=2040, max_value=2052),
)

_deep_value = _DEPTHS.flatmap(_deep)

# ---- malformed / near-valid ---------------------------------------------

_MALFORMED = st.sampled_from([
    '{"a":1,}', '{"a":1,,}', '[,]', '[1,,2]', '[1,]',
    '{"a" 1}', '{"a":}', '{:"v"}', '{"a":1 "b":2}',
    '"unterminated', '"esc\\', '"\\u12"', '"\\uZZZZ"',
    '{', '[', '{"a":', '[1,', '{"a":1',
    '}', ']', ':', ',', '{}x', '[]x', '1abc', '1 garbage',
    '[]xyz', 'nullnull', 'tru', 'fals', 'nul',
    '{"a":1}{"b":2}', '[1][2]', '01', '-01', '.5', '+1', '1.',
    '-', '-.', '{"a":-}', '[+]', '{"":1}', '{"a":1,"a":2}',
    '{"a":1,"a":2,"a":3}', '[1,2,3,]', '{"a":1,,"b":2}',
    '"\\uD800"', '"\\uDC00\\uD800"', '"\\u0000"', '"a\u0001b"',
    '"\\uD834\\uDD1E"', ' \t\n\r{ }', '{ }', '[ ]',
    '1e309', '-1e309', '1e999', 'truefalse', '0x10',
    '{"a":{"b":{"c":1}}}', '[[[[[]]]]]',
])

# ---- top-level composition ----------------------------------------------

_regular_value = st.recursive(
    st.one_of(_string, _number(), st.just("true"), st.just("false"), st.just("null")),
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=4).map(
            lambda vs: "[" + ",".join(vs) + "]"
        ),
        st.lists(
            st.tuples(_string, st.just(":"), children).map(_join),
            min_size=0, max_size=4,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=12,
)

# Improved: bias toward whitespace-riddled and BOM/UTF-8 edge inputs,
# plus truncations of valid documents to stress partial-parse paths.
_WS = st.sampled_from([" ", "\t", "\n", "\r", "\r\n", "  ", "\n\n"])

def _sprinkle_ws(doc):
    return st.tuples(
        _WS,
        st.just(doc),
        _WS,
    ).map(_join)

def _truncate(doc):
    return st.integers(min_value=0, max_value=len(doc)).map(lambda n: doc[:n])

_ws_wrapped = _regular_value.flatmap(
    lambda d: st.one_of(
        _sprinkle_ws(d),
        st.just("\ufeff" + d),
        st.just(d + "\ufeff"),
        st.just(d + "\x00"),
        st.just(d + " "),
        st.just(" " + d),
    )
)

_truncated = _regular_value.flatmap(_truncate)

_utf8_edge = st.sampled_from([
    '"\u00e9"', '"\u2603"', '"\U0001F600"', '"\uffff"',
    '"\ud7ff"', '"\ue000"', '"\U0010FFFF"',
    '{"\u00e9":1}', '["\u2603"]',
    '"\x7f"', '"\x1f"', '"\x00"',
    '{"a":"\u00e9\u2603"}',
])

# ---- structural mutation of valid documents -----------------------------

def _mutate(doc):
    """Apply a small structural mutation to a valid JSON document."""
    def apply(t):
        kind, pos, ins = t
        if kind == "insert":
            return doc[:pos] + ins + doc[pos:]
        if kind == "delete":
            return doc[:pos] + doc[pos + 1:]
        if kind == "replace":
            return doc[:pos] + ins + doc[pos + 1:]
        return doc
    return st.tuples(
        st.sampled_from(["insert", "delete", "replace"]),
        st.integers(min_value=0, max_value=max(len(doc), 1)),
        st.sampled_from([
            "", ",", ":", "{", "}", "[", "]", '"', "\\", "0", "x",
            "null", "true", " ", "\n", "-", ".", "e", "\\u",
        ]),
    ).map(apply)

_mutated = _regular_value.flatmap(
    lambda d: st.one_of(
        _mutate(d),
        st.lists(_mutate(d), min_size=1, max_size=3).map(lambda fs: fs[0] if len(fs) == 1 else d),
    )
)

# ---- duplicate-key and whitespace-heavy objects -------------------------

_ws_heavy = st.lists(
    st.tuples(
        _WS,
        _string,
        _WS,
        st.just(":"),
        _WS,
        _value(1),
        _WS,
    ).map(_join),
    min_size=0, max_size=4,
).map(lambda ps: "{" + ",".join(ps) + "}")

# ---- improved: fuzz string-escape and number-lexing edge cases ----------
# These target specific parser hot spots: escape decoding (surrogates,
# truncated \u, invalid hex) and number tokenization (long digit runs,
# leading zeros, exponents without digits, sign-only).

def _escape_fuzz():
    def build(t):
        parts = ['"']
        for kind, payload in t:
            if kind == "esc":
                parts.append(payload)
            else:
                parts.append(payload)
        parts.append('"')
        return "".join(parts)
    pieces = st.one_of(
        st.tuples(st.just("esc"), _ESCAPES),
        st.tuples(st.just("raw"), _SAFE),
        st.tuples(st.just("esc"), st.sampled_from([
            '\\u', '\\u0', '\\u00', '\\u000', '\\u000G', '\\uGGGG',
            '\\uD8', '\\uDBFF', '\\uDC00', '\\x', '\\', '\\q',
        ])),
    )
    return st.lists(pieces, min_size=0, max_size=10).map(build)

def _number_fuzz():
    return st.one_of(
        st.tuples(
            st.one_of(st.just(""), st.just("-"), st.just("+")),
            st.text(alphabet="0123456789", min_size=0, max_size=25),
            st.one_of(st.just(""), st.just(".")),
            st.text(alphabet="0123456789", min_size=0, max_size=25),
            st.one_of(st.just(""), st.tuples(
                st.sampled_from("eE"),
                st.one_of(st.just(""), st.sampled_from("+-")),
                st.text(alphabet="0123456789", min_size=0, max_size=8),
            ).map(_join)),
        ).map(_join),
        st.sampled_from([
            "0" * 30, "-" + "0" * 30, "1" + "0" * 400,
            "1e", "1e+", "1e-", "1E", "-1e", "1.0e", "1.e5",
            "0.0e0", "00.0", "-00", "+-1", "1..2", "1.2.3",
            "1e1e1", "1ee1", "1e+-1",
        ]),
    )

# ---- top-level composition ----------------------------------------------

strategy = st.one_of(
    _regular_value,
    _deep_value,
    _MALFORMED,
    st.tuples(_regular_value, st.sampled_from(["", " ", "x", "garbage", "[]", "{}"])).map(_join),
    _string,
    _number(),
    _ws_wrapped,
    _truncated,
    _utf8_edge,
    _mutated,
    _ws_heavy,
    _escape_fuzz(),
    _number_fuzz(),
)
```