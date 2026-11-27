Here is the current Hypothesis strategy:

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

# Bias depths toward the cap region where the parser behavior is most
# interesting (cap_distance_mass was low at 0.093).
_DEPTHS = st.one_of(
    st.sampled_from([1, 2, 3, 5, 10, 50, 100, 500, 1000]),
    st.integers(min_value=2000, max_value=2050),
    st.integers(min_value=2040, max_value=2052),
    st.integers(min_value=2045, max_value=2055),
    st.integers(min_value=2048, max_value=2052),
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

# ---- deep, unterminated nesting near/over the cap ------------------------

def _deep_unterminated(depth):
    return st.one_of(
        st.just("[" * depth),
        st.just('{"k":' * depth),
        st.tuples(st.just("[" * depth), _value(0)).map(_join),
        st.tuples(st.just('{"k":' * depth), _value(0)).map(_join),
        st.tuples(st.just("[" * depth), _value(0), st.just("]" * (depth - 1))).map(_join),
        st.tuples(st.just("[" * depth), _value(0), st.just("]" * (depth + 2))).map(_join),
        st.tuples(st.just('{"k":' * depth), _value(0), st.just("}" * (depth - 1))).map(_join),
    )

_DEEP_UNTERM_DEPTHS = st.one_of(
    st.integers(min_value=1, max_value=8),
    st.integers(min_value=100, max_value=2050),
    st.integers(min_value=2040, max_value=2060),
    st.integers(min_value=2045, max_value=2055),
)

_deep_unterminated = _DEEP_UNTERM_DEPTHS.flatmap(_deep_unterminated)

# ---- near-valid mutations of deep nesting (new) -------------------------

def _deep_near_valid(depth):
    # Same nesting depth but with a small, structurally interesting defect
    # placed at the innermost position or at the cap boundary. These target
    # divergences where deep-but-valid and deep-but-rejected differ.
    inner = st.one_of(
        _value(0),
        st.just(""),
        st.just("["),
        st.just("{"),
        st.just("]"),
        st.just("}"),
        st.just(","),
        st.just(":"),
    )
    return st.one_of(
        # missing final closer
        st.tuples(st.just("[" * depth), inner, st.just("]" * (depth - 1))).map(_join),
        # one extra closer
        st.tuples(st.just("[" * depth), inner, st.just("]" * (depth + 1))).map(_join),
        # mixed brackets at the boundary
        st.tuples(st.just("[" * depth), inner, st.just("}" * depth)).map(_join),
        st.tuples(st.just('{"k":' * depth), inner, st.just("]" * depth)).map(_join),
        # trailing garbage after a balanced deep value
        st.tuples(
            st.just("[" * depth), _value(0), st.just("]" * depth),
            st.sampled_from(["x", ",", "]", "}", "[]", "{}"]),
        ).map(_join),
        # missing closer on the object form
        st.tuples(st.just('{"k":' * depth), inner, st.just("}" * (depth - 1))).map(_join),
    )

_DEEP_NEAR_DEPTHS = st.one_of(
    st.integers(min_value=2, max_value=20),
    st.integers(min_value=1000, max_value=2050),
    st.integers(min_value=2040, max_value=2055),
    st.integers(min_value=2046, max_value=2052),
)

_deep_near_valid = _DEEP_NEAR_DEPTHS.flatmap(_deep_near_valid)

strategy = st.one_of(
    _regular_value,
    _deep_value,
    _deep_unterminated,
    _deep_near_valid,
    _MALFORMED,
    st.tuples(_regular_value, st.sampled_from(["", " ", "x", "garbage", "[]", "{}"])).map(_join),
    _string,
    _number(),
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 159,
    "reject": 191
  },
  "acceptance_rate": 0.454,
  "max_nesting_depth": 2054,
  "productions_accepted": [
    "NUMBER",
    "STRING",
    "arr",
    "false",
    "json",
    "null",
    "obj",
    "pair",
    "true",
    "value"
  ],
  "productions_gap": [],
  "cap_distance_mass": 0.189,
  "novelty": 20,
  "divergences": 88,
  "divergence_examples": [
    "b'0E+7'",
    "b'[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[['",
    "b'{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":{\"k\":'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.