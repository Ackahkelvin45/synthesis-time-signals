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

# Improve fuzzing: wrap valid values with surrounding whitespace, and add
# trailing-garbage variants more likely to exercise parser error paths.
_WS = st.sampled_from(["", " ", "\t", "\n", "\r", " \t\n\r "])

def _wrap_ws(s):
    return st.tuples(_WS, st.just(s), _WS).map(_join)

# Mutation strategy: take a valid value and apply a small syntactic mutation
# to land near-valid inputs that exercise specific error paths.
_MUTATIONS = st.sampled_from([
    lambda s: s[:-1] if s else s,                    # truncate
    lambda s: s + s[:1],                             # duplicate tail char
    lambda s: s.replace(",", ",,", 1),              # double a comma
    lambda s: s.replace(":", "", 1),                # drop a colon
    lambda s: s.replace(":", " : ", 1),             # space around colon
    lambda s: s.replace('"', '', 1),                # drop a quote
    lambda s: s.replace("[", "[[", 1),              # unbalanced open
    lambda s: s.replace("]", "]]", 1),              # unbalanced close
    lambda s: s.replace("{", "", 1),                # drop open brace
    lambda s: s.replace("}", "", 1),                # drop close brace
    lambda s: s + "\x00",                            # trailing NUL
    lambda s: s + "\x1f",                            # trailing control
    lambda s: s + "x",                               # trailing garbage
    lambda s: " " + s + " ",                         # surrounding spaces
])

def _mutate(s):
    return _MUTATIONS.map(lambda f: f(s))

def _mutated_value():
    return _regular_value.flatmap(_mutate)

# Improved: apply multiple mutations in sequence to produce more diverse
# near-valid inputs (e.g. truncated + trailing garbage), and combine with
# whitespace wrapping.
def _multi_mutated_value():
    return _regular_value.flatmap(
        lambda s: st.lists(_MUTATIONS, min_size=2, max_size=3).map(
            lambda fs: _join([s]) and _apply_all(fs, s)
        )
    )

def _apply_all(fs, s):
    for f in fs:
        s = f(s)
    return s

strategy = st.one_of(
    _regular_value,
    _regular_value.flatmap(_wrap_ws),
    _deep_value,
    _MALFORMED,
    st.tuples(_regular_value, st.sampled_from(["", " ", "x", "garbage", "[]", "{}", "\x00", "\x1f", "\x7f"])).map(_join),
    _string,
    _number(),
    _mutated_value(),
    _mutated_value().flatmap(_wrap_ws),
    _multi_mutated_value(),
    _multi_mutated_value().flatmap(_wrap_ws),
    # Improve: target structural edge cases at the parser level -- empty
    # documents, lone whitespace, deeply nested unbalanced brackets, and
    # unterminated strings at depth, which are common crash triggers.
    st.sampled_from([
        "", " ", "\t\n\r", "\x00", "\x1f\x7f",
        "[" * 2050, "]" * 2050, "[" * 2050 + "]" * 2050,
        "{" * 2050, "}" * 2050, '{"a":' * 2050,
        '"' + "a" * 4096, '"' + "\\" * 4096,
        "[" * 2049 + "x" + "]" * 2049,
        "[" * 2050 + "x" + "]" * 2049,
    ]),
)
```