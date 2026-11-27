```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)


# ---------- atomic JSON tokens ----------

# Strings: safe codepoints, escapes, \uXXXX incl. surrogates, embedded NUL escape.
_SAFE = st.characters(
    blacklist_categories=("Cs",),  # no lone surrogates as raw text
    blacklist_characters='"\x00',
).filter(lambda c: ord(c) >= 0x20)

_ESCAPE = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_HEX = st.sampled_from("0123456789abcdefABCDEF")
_UNICODE_ESC = st.tuples(
    st.just("\\u"),
    st.tuples(_HEX, _HEX, _HEX, _HEX).map(_join),
).map(_join)

# Surrogate escapes (lone or paired) -- textually valid escape sequences.
_SURROGATE_ESC = st.tuples(
    st.just("\\u"),
    st.sampled_from(["d800", "dbff", "dc00", "dfff", "D800", "DC00", "d83d", "de00"]),
).map(_join)

_NUL_ESC = st.just("\\u0000")

# Raw control bytes that are NOT NUL (allowed in output; parser may reject).
_RAW_CONTROL = st.sampled_from(
    [chr(c) for c in range(1, 0x20)] + [chr(0x7f)]
)

_STRING_BODY_PIECE = st.one_of(
    _SAFE,
    _ESCAPE,
    _UNICODE_ESC,
    _SURROGATE_ESC,
    _NUL_ESC,
    _RAW_CONTROL,
)

_STRING_BODY = st.lists(_STRING_BODY_PIECE, max_size=8).map(_join)

_STRING = st.tuples(st.just('"'), _STRING_BODY, st.just('"')).map(_join)

# Numbers: normal, extreme exponents, overflow, near-valid malformed forms.
def _num_str(sign, intpart, frac, exp):
    return sign + intpart + frac + exp

_INT_NORMAL = st.one_of(
    st.just("0"),
    st.from_regex(r"[1-9][0-9]{0,20}", fullmatch=True),
)

_FRAC = st.one_of(
    st.just(""),
    st.tuples(st.just("."), st.from_regex(r"[0-9]{1,20}", fullmatch=True)).map(_join),
)

_EXP = st.one_of(
    st.just(""),
    st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.from_regex(r"[0-9]{1,4}", fullmatch=True),
    ).map(_join),
)

_SIGN = st.sampled_from(["", "-"])

_NUMBER_VALID = st.tuples(_SIGN, _INT_NORMAL, _FRAC, _EXP).map(lambda t: _num_str(*t))

# Extreme magnitudes / overflow.
_NUMBER_EXTREME = st.one_of(
    st.just("1e309"),
    st.just("-1e309"),
    st.just("1e999999"),
    st.just("1E+308"),
    st.just("1e-999999"),
    st.just("1" + "0" * 400),
    st.just("-" + "9" * 400),
    st.just("1." + "0" * 300 + "e309"),
    st.just("0." + "0" * 300 + "1e400"),
)

# Near-valid-but-malformed numbers (leading +, .5, 01, 1., lone -).
_NUMBER_MALFORMED = st.sampled_from(
    ["+1", ".5", "-.5", "01", "00", "1.", "-", "-.", "+.5", "1e", "1e+", "0x1f"]
)

_NUMBER = st.one_of(_NUMBER_VALID, _NUMBER_EXTREME, _NUMBER_MALFORMED)

_LITERAL = st.sampled_from(["true", "false", "null"])

# Malformed fragments to sprinkle in.
_MALFORMED_FRAGMENT = st.sampled_from(
    [",", ",,", ":", "::", "", " ", '"', "}", "]", "{", "["]
)

_UNTERMINATED_STRING = st.tuples(
    st.just('"'), _STRING_BODY
).map(_join)

# ---------- recursive structure ----------

def _wrap_depth(depth):
    # concentrate depth near the 2048 cap
    return st.integers(min_value=0, max_value=depth)


def _deep_nest(open_ch, close_ch, depth):
    return st.just(open_ch * depth + close_ch * depth)


def _deep_nest_with_value(open_ch, close_ch, depth):
    return st.tuples(
        st.just(open_ch * depth),
        st.just("0"),
        st.just(close_ch * depth),
    ).map(_join)


# Depth strategies: mostly shallow, sometimes near 2048.
_DEPTH = st.one_of(
    st.integers(min_value=0, max_value=5),
    st.integers(min_value=2000, max_value=2048),
    st.integers(min_value=2045, max_value=2055),
    st.integers(min_value=100, max_value=500),
)

_DEEP_ARR = st.tuples(_DEPTH, st.booleans()).flatmap(
    lambda t: _deep_nest_with_value("[", "]", t[0]) if t[1]
    else _deep_nest("[", "]", t[0])
)

_DEEP_OBJ = st.tuples(_DEPTH, st.booleans()).flatmap(
    lambda t: st.tuples(
        st.just("{" * t[0]),
        st.tuples(st.just('"k":'), st.just("0")).map(_join),
        st.just("}" * t[0]),
    ).map(_join) if t[0] > 0 else st.just("{}")
)


# Recursive value strategy.
def _value_strategy():
    return st.recursive(
        st.one_of(_STRING, _NUMBER, _LITERAL),
        lambda children: st.one_of(
            _array(children),
            _object(children),
        ),
        max_leaves=12,
    )


def _array(children):
    items = st.lists(children, max_size=5)
    return st.one_of(
        st.just("[]"),
        st.tuples(
            st.just("["),
            items.map(lambda xs: ",".join(xs)),
            st.just("]"),
        ).map(_join),
        # trailing comma malformed
        st.tuples(
            st.just("["),
            items.map(lambda xs: ",".join(xs) + "," if xs else ","),
            st.just("]"),
        ).map(_join),
        # double comma malformed
        st.tuples(
            st.just("["),
            items.map(lambda xs: ",".join(xs) + ",," if xs else ",,"),
            st.just("]"),
        ).map(_join),
        _DEEP_ARR,
    )


def _object(children):
    pair = st.tuples(
        _STRING, st.just(":"), children
    ).map(_join)

    # duplicate-key pair
    dup_pair = st.tuples(
        st.just('"k"'), st.just(":"), children
    ).map(_join)

    pairs = st.lists(pair, max_size=4)
    dup_pairs = st.lists(dup_pair, min_size=1, max_size=3)

    return st.one_of(
        st.just("{}"),
        st.tuples(
            st.just("{"),
            pairs.map(lambda xs: ",".join(xs)),
            st.just("}"),
        ).map(_join),
        # duplicate keys
        st.tuples(
            st.just("{"),
            dup_pairs.map(lambda xs: ",".join(xs)),
            st.just("}"),
        ).map(_join),
        # missing colon
        st.tuples(
            st.just("{"),
            st.tuples(_STRING, children).map(lambda t: t[0] + t[1]),
            st.just("}"),
        ).map(_join),
        # trailing comma
        st.tuples(
            st.just("{"),
            pairs.map(lambda xs: ",".join(xs) + "," if xs else ","),
            st.just("}"),
        ).map(_join),
        _DEEP_OBJ,
    )


_VALUE = _value_strategy()

# Top-level: valid values, trailing content, unterminated strings, malformed.
_TOP_VALID = _VALUE

_TOP_TRAILING = st.tuples(_VALUE, _MALFORMED_FRAGMENT).map(_join)

_TOP_UNTERMINATED = _UNTERMINATED_STRING

_TOP_MALFORMED = st.one_of(
    st.just(""),
    st.just(","),
    st.just(":"),
    st.just("{"),
    st.just("["),
    st.just("}"),
    st.just("]"),
    _MALFORMED_FRAGMENT,
    st.tuples(st.just("{"), _STRING, st.just("}")).map(_join),
    st.tuples(st.just("["), st.just(","), st.just("]")).map(_join),
)

# Round-trip / serialization-focused top-level values: valid JSON that
# exercises serialize/copy/equals/validate paths (strings with escapes,
# deep valid nesting, objects with many members, numeric variety).
_SERIALIZE_STRING = st.tuples(
    st.just('"'),
    st.lists(
        st.one_of(_SAFE, _ESCAPE, _UNICODE_ESC, _SURROGATE_ESC),
        min_size=0,
        max_size=20,
    ).map(_join),
    st.just('"'),
).map(_join)

_SERIALIZE_OBJ = st.tuples(
    st.just("{"),
    st.lists(
        st.tuples(_SERIALIZE_STRING, st.just(":"), _VALUE).map(_join),
        min_size=0,
        max_size=8,
    ).map(lambda xs: ",".join(xs)),
    st.just("}"),
).map(_join)

_SERIALIZE_ARR = st.tuples(
    st.just("["),
    st.lists(_VALUE, min_size=0, max_size=8).map(lambda xs: ",".join(xs)),
    st.just("]"),
).map(_join)

_SERIALIZE_DEEP_VALID = st.tuples(
    st.integers(min_value=1, max_value=2048),
    st.booleans(),
).flatmap(
    lambda t: st.tuples(
        st.just("[" * t[0]),
        st.just("0"),
        st.just("]" * t[0]),
    ).map(_join) if t[1] else st.tuples(
        st.just("{" * t[0]),
        st.just('"k":0'),
        st.just("}" * t[0]),
    ).map(_join)
)

_TOP_SERIALIZE = st.one_of(
    _SERIALIZE_STRING,
    _SERIALIZE_OBJ,
    _SERIALIZE_ARR,
    _SERIALIZE_DEEP_VALID,
    _NUMBER_VALID,
    _LITERAL,
)

# Improve: bias heavily toward valid, well-formed JSON that exercises the
# serialize / deep-copy / equals / validate paths (currently 0% coverage).
# Build a richer canonical-value generator and use it as the primary source,
# while still including the malformed/edge-case inputs at lower weight.
_CANONICAL_STRING_CHAR = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\x00\\',
    min_codepoint=0x20,
)

_CANONICAL_STRING_PIECE = st.one_of(
    _CANONICAL_STRING_CHAR,
    _ESCAPE,
    _UNICODE_ESC,
)

_CANONICAL_STRING = st.tuples(
    st.just('"'),
    st.lists(_CANONICAL_STRING_PIECE, max_size=16).map(_join),
    st.just('"'),
).map(_join)

_CANONICAL_NUMBER = st.tuples(
    _SIGN,
    st.one_of(
        st.just("0"),
        st.from_regex(r"[1-9][0-9]{0,10}", fullmatch=True),
    ),
    _FRAC,
    _EXP,
).map(lambda t: _num_str(*t))

_CANONICAL_LITERAL = _LITERAL


def _canonical_value():
    return st.recursive(
        st.one_of(_CANONICAL_STRING, _CANONICAL_NUMBER, _CANONICAL_LITERAL),
        lambda children: st.one_of(
            # arrays
            st.tuples(
                st.just("["),
                st.lists(children, max_size=6).map(lambda xs: ",".join(xs)),
                st.just("]"),
            ).map(_join),
            # objects with distinct-ish keys
            st.tuples(
                st.just("{"),
                st.lists(
                    st.tuples(_CANONICAL_STRING, st.just(":"), children).map(_join),
                    max_size=6,
                ).map(lambda xs: ",".join(xs)),
                st.just("}"),
            ).map(_join),
        ),
        max_leaves=16,
    )


_CANONICAL_VALUE = _canonical_value()

# Deep-but-valid structures for serialize/validate recursion paths.
_CANONICAL_DEEP = st.tuples(
    st.integers(min_value=1, max_value=2048),
    st.booleans(),
).flatmap(
    lambda t: st.tuples(
        st.just("[" * t[0]),
        st.just("0"),
        st.just("]" * t[0]),
    ).map(_join) if t[1] else st.tuples(
        st.just("{" * t[0]),
        st.just('"k":0'),
        st.just("}" * t[0]),
    ).map(_join)
)

# Wide objects/arrays to stress serialize/equals/copy of large values.
_CANONICAL_WIDE = st.one_of(
    st.tuples(
        st.just("{"),
        st.lists(
            st.tuples(_CANONICAL_STRING, st.just(":"), _CANONICAL_VALUE).map(_join),
            min_size=8,
            max_size=64,
        ).map(lambda xs: ",".join(xs)),
        st.just("}"),
    ).map(_join),
    st.tuples(
        st.just("["),
        st.lists(_CANONICAL_VALUE, min_size=8, max_size=64).map(lambda xs: ",".join(xs)),
        st.just("]"),
    ).map(_join),
)

_TOP_CANONICAL = st.one_of(
    _CANONICAL_VALUE,
    _CANONICAL_DEEP,
    _CANONICAL_WIDE,
)

# Weighted combination: emphasize canonical valid JSON so serialize / copy /
# equals / validate functions get exercised, but keep the malformed and
# edge-case generators so branch/region coverage doesn't regress.
#
# Improve: the serialize/copy/equals/validate functions still show 0% branch
# coverage, meaning the harness needs *more* well-formed inputs whose shape
# specifically reaches those code paths. Add dedicated generators for the
# shapes those routines walk (strings with every escape kind, nested
# containers, mixed-type values) and weight them heavily.
_SERIALIZE_STRESS_STRING = st.tuples(
    st.just('"'),
    st.lists(
        st.one_of(_ESCAPE, _UNICODE_ESC, _SURROGATE_ESC, _CANONICAL_STRING_CHAR),
        min_size=1,
        max_size=32,
    ).map(_join),
    st.just('"'),
).map(_join)

_SERIALIZE_STRESS_VALUE = st.recursive(
    st.one_of(
        _SERIALIZE_STRESS_STRING,
        _CANONICAL_NUMBER,
        _CANONICAL_LITERAL,
    ),
    lambda children: st.one_of(
        st.tuples(
            st.just("["),
            st.lists(children, min_size=1, max_size=6).map(lambda xs: ",".join(xs)),
            st.just("]"),
        ).map(_join),
        st.tuples(
            st.just("{"),
            st.lists(
                st.tuples(_SERIALIZE_STRESS_STRING, st.just(":"), children).map(_join),
                min_size=1,
                max_size=6,
            ).map(lambda xs: ",".join(xs)),
            st.just("}"),
        ).map(_join),
    ),
    max_leaves=10,
)

# Improve: the serialize/copy/equals/validate functions remain at 0% branch
# coverage. These routines are only reachable when the harness parses a
# *fully valid* document and then walks it, so the dominant input must be
# well-formed JSON. Build a large, valid, mixed-shape document generator
# (the exact kind of tree those routines recurse over) and weight it very
# heavily, while keeping the malformed/edge generators for coverage of the
# parser itself.
_VALID_STRING_FOR_WALK = st.tuples(
    st.just('"'),
    st.lists(
        st.one_of(
            _CANONICAL_STRING_CHAR,
            _ESCAPE,
            _UNICODE_ESC,
            _SURROGATE_ESC,
            _NUL_ESC,
        ),
        min_size=0,
        max_size=24,
    ).map(_join),
    st.just('"'),
).map(_join)

_VALID_NUMBER_FOR_WALK = st.one_of(
    _CANONICAL_NUMBER,
    st.just("0"),
    st.just("-0"),
    st.just("1.5"),
    st.just("1e10"),
    st.just("1E-10"),
    st.just("12345678901234567890"),
)


def _valid_walk_value():
    return st.recursive(
        st.one_of(
            _VALID_STRING_FOR_WALK,
            _VALID_NUMBER_FOR_WALK,
            _CANONICAL_LITERAL,
        ),
        lambda children: st.one_of(
            st.tuples(
                st.just("["),
                st.lists(children, min_size=0, max_size=8).map(
                    lambda xs: ",".join(xs)
                ),
                st.just("]"),
            ).map(_join),
            st.tuples(
                st.just("{"),
                st.lists(
                    st.tuples(
                        _VALID_STRING_FOR_WALK, st.just(":"), children
                    ).map(_join),
                    min_size=0,
                    max_size=8,
                ).map(lambda xs: ",".join(xs)),
                st.just("}"),
            ).map(_join),
        ),
        max_leaves=24,
    )


_VALID_WALK_VALUE = _valid_walk_value()

# Deep, fully valid documents that force the recursive walkers to recurse.
_VALID_WALK_DEEP = st.tuples(
    st.integers(min_value=1, max_value=2048),
    st.booleans(),
).flatmap(
    lambda t: st.tuples(
        st.just("[" * t[0]),
        st.just("0"),
        st.just("]" * t[0]),
    ).map(_join) if t[1] else st.tuples(
        st.just("{" * t[0]),
        st.just('"k":0'),
        st.just("}" * t[0]),
    ).map(_join)
)

# Wide, fully valid documents that stress serialize/copy/equals on big trees.
_VALID_WALK_WIDE = st.one_of(
    st.tuples(
        st.just("{"),
        st.lists(
            st.tuples(
                _VALID_STRING_FOR_WALK, st.just(":"), _VALID_WALK_VALUE
            ).map(_join),
            min_size=16,
            max_size=128,
        ).map(lambda xs: ",".join(xs)),
        st.just("}"),
    ).map(_join),
    st.tuples(
        st.just("["),
        st.lists(_VALID_WALK_VALUE, min_size=16, max_size=128).map(
            lambda xs: ",".join(xs)
        ),
        st.just("]"),
    ).map(_join),
)

_TOP_VALID_WALK = st.one_of(
    _VALID_WALK_VALUE,
    _VALID_WALK_DEEP,
    _VALID_WALK_WIDE,
)

strategy = st.one_of(
    _TOP_VALID_WALK,
    _TOP_VALID_WALK,
    _TOP_VALID_WALK,
    _TOP_VALID_WALK,
    _SERIALIZE_STRESS_VALUE,
    _SERIALIZE_STRESS_VALUE,
    _TOP_CANONICAL,
    _TOP_CANONICAL,
    _TOP_CANONICAL,
    _TOP_SERIALIZE,
    _TOP_VALID,
    _TOP_TRAILING,
    _TOP_UNTERMINATED,
    _TOP_MALFORMED,
).filter(lambda s: "\x00" not in s)
```