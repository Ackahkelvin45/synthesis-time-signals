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

# Build a whitespace interleaver: sprinkle optional whitespace tokens
# around structural punctuation to exercise skip-whitespace branches.
_WS = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  ", "\n\t "])

def _ws_value(depth):
    # Returns a strategy producing a value with random whitespace inserted
    # around structural characters, improving coverage of whitespace-skipping.
    if depth <= 0:
        return st.one_of(_string, _number(), st.just("true"),
                         st.just("false"), st.just("null"))
    leaf = st.one_of(_string, _number(), st.just("true"),
                     st.just("false"), st.just("null"))
    arr = st.tuples(
        st.just("["), _WS,
        st.lists(_ws_value(depth - 1), min_size=0, max_size=3).map(
            lambda vs: ("," + " ").join(vs) if False else None
        ),
    )
    # Simpler composition using tuples of (ws, elem, ws, comma)
    def _arr_str(items):
        parts = ["["]
        for i, it in enumerate(items):
            if i:
                parts.append(",")
            parts.append(it)
        parts.append("]")
        return "".join(parts)
    def _obj_str(pairs):
        parts = ["{"]
        for i, p in enumerate(pairs):
            if i:
                parts.append(",")
            parts.append(p)
        parts.append("}")
        return "".join(parts)
    arr_s = st.lists(
        st.tuples(_WS, _ws_value(depth - 1), _WS).map(lambda t: t[0] + t[1] + t[2]),
        min_size=0, max_size=3,
    ).map(_arr_str)
    obj_s = st.lists(
        st.tuples(
            _WS, _string, _WS, st.just(":"), _WS, _ws_value(depth - 1), _WS
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6]),
        min_size=0, max_size=3,
    ).map(_obj_str)
    return st.one_of(leaf, arr_s, obj_s)

_ws_value_top = _ws_value(3)

# IMPROVED: add targeted strategies for under-covered branches:
#  - scalar whitespace boundaries and CRLF/tab-only separators inside containers
#  - numbers with whitespace around sign/exponent (skip-ws in number lexing)
#  - strings with whitespace-padded keys and trailing whitespace before closers
#  - deeply nested whitespace-heavy structures to hit skip-ws + depth together
#  - assorted near-miss tokens after valid prefixes to exercise error recovery
_WS_STRICT = st.sampled_from([" ", "\t", "\n", "\r", "\r\n", " \t", "\n\r", "\t\n "])

_number_ws = st.tuples(
    st.one_of(st.just(""), st.just("-")),
    _WS_STRICT,
    st.one_of(st.just(""), _INT),
    st.one_of(st.just(""), st.tuples(st.just("."), _WS_STRICT, _DIGITS).map(_join)),
    st.one_of(st.just(""), st.tuples(
        st.sampled_from("eE"), st.one_of(st.just(""), st.sampled_from("+-")),
        _WS_STRICT, _DIGITS,
    ).map(_join)),
).map(_join)

_ws_container_edges = st.one_of(
    st.tuples(st.just("["), _WS_STRICT, st.just("]")).map(_join),
    st.tuples(st.just("["), _WS_STRICT, _regular_value, _WS_STRICT, st.just("]")).map(_join),
    st.tuples(st.just("{"), _WS_STRICT, st.just("}")).map(_join),
    st.tuples(
        st.just("{"), _WS_STRICT, _string, _WS_STRICT, st.just(":"),
        _WS_STRICT, _regular_value, _WS_STRICT, st.just("}"),
    ).map(_join),
    st.tuples(
        st.just("["), _WS_STRICT, _regular_value, _WS_STRICT, st.just(","),
        _WS_STRICT, _regular_value, _WS_STRICT, st.just("]"),
    ).map(_join),
)

_trailing_garbage = st.sampled_from([
    "", " ", "\t", "\n", "x", "garbage", "[]", "{}", "0", "null",
    ":", ",", "]", "}", "}{", "][", "/*", "//", "#", "\x00",
])

strategy = st.one_of(
    _regular_value,
    _deep_value,
    _MALFORMED,
    st.tuples(_regular_value, _trailing_garbage).map(_join),
    _string,
    _number(),
    # bias toward whitespace-heavy and structurally rich documents to hit
    # skip-whitespace / nested-container branches more often
    st.tuples(
        st.sampled_from([" ", "\t", "\n", "\r\n", "  "]),
        _regular_value,
        st.sampled_from([" ", "\t", "\n", "\r\n", "  "]),
    ).map(_join),
    st.lists(_regular_value, min_size=2, max_size=6).map(lambda vs: "[" + ",".join(vs) + "]"),
    st.lists(
        st.tuples(_string, st.just(":"), _regular_value).map(_join),
        min_size=2, max_size=6,
    ).map(lambda ps: "{" + ",".join(ps) + "}"),
    # whitespace-interleaved structures to exercise skip-whitespace paths
    _ws_value_top,
    # bare whitespace prefixes/suffixes around documents
    st.tuples(_WS, _regular_value, _WS).map(_join),
    # deep whitespace-interleaved nesting to hit skip-whitespace + depth
    # branches together, plus trailing-garbage variants to exercise error paths
    st.tuples(
        st.just("["), _WS, _ws_value(2), _WS,
        st.sampled_from(["]", "", "]", "]x", "],"]),
    ).map(_join),
    st.tuples(
        st.just("{"), _WS, _string, _WS, st.just(":"), _WS, _ws_value(2), _WS,
        st.sampled_from(["}", "", "}", "}x", "},", "}{}"]),
    ).map(_join),
    # whitespace-only and BOM-ish prefixes around malformed inputs
    st.tuples(
        st.sampled_from(["", " ", "\t", "\n", "\r\n", " \t\n\r "]),
        _MALFORMED,
        st.sampled_from(["", " ", "\t", "\n", " \n"]),
    ).map(_join),
    # IMPROVEMENT: target under-covered skip-whitespace and number branches
    _number_ws,
    _ws_container_edges,
    # whitespace around punctuation in nested structures
    st.tuples(
        st.just("["), _WS_STRICT, _regular_value, _WS_STRICT, st.just(","),
        _WS_STRICT, _ws_value(2), _WS_STRICT, st.just("]"),
    ).map(_join),
    st.tuples(
        st.just("{"), _WS_STRICT, _string, _WS_STRICT, st.just(":"),
        _WS_STRICT, _ws_value(2), _WS_STRICT, st.just(","),
        _WS_STRICT, _string, _WS_STRICT, st.just(":"),
        _WS_STRICT, _regular_value, _WS_STRICT, st.just("}"),
    ).map(_join),
    # deep whitespace-heavy arrays/objects to combine depth + skip-ws
    st.tuples(
        st.just("[ " * 20), _regular_value, st.just(" ]" * 20),
    ).map(_join),
    st.tuples(
        st.just('{"k" : ' * 20), _regular_value, st.just(" }" * 20),
    ).map(_join),
)
```