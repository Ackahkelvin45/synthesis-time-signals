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

# NEW: valid JSON documents built from the recursive value, exercising the
# parser's success paths (object/array/string/number/literal handling and
# nested traversal) which were under-covered relative to malformed inputs.
_TOP_JSON_VALID = _VALUE

# Improve coverage of under-hit branches/regions: bias generation toward
# structurally richer valid documents and a few targeted edge shapes that
# exercise error-recovery and boundary paths (whitespace, nesting, mixed
# valid/malformed boundaries).
_WS = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

_PADDED = st.tuples(_WS, _VALUE, _WS).map(_join)

# Valid document with interleaved insignificant whitespace.
_WSY_VALUE = st.recursive(
    st.one_of(
        _STRING,
        _NUMBER,
        _LITERAL,
        st.tuples(_WS, _STRING, _WS).map(_join),
        st.tuples(_WS, _NUMBER, _WS).map(_join),
        st.tuples(_WS, _LITERAL, _WS).map(_join),
    ),
    lambda children: st.one_of(
        st.tuples(
            st.just("["),
            st.lists(st.tuples(_WS, children, _WS).map(_join), max_size=4)
            .map(lambda xs: ",".join(xs)),
            st.just("]"),
        ).map(_join),
        st.tuples(
            st.just("{"),
            st.lists(
                st.tuples(
                    _STRING, _WS, st.just(":"), _WS, children
                ).map(_join),
                max_size=4,
            ).map(lambda xs: ",".join(xs)),
            st.just("}"),
        ).map(_join),
    ),
    max_leaves=10,
)

# Boundary-depth valid documents (just below/at/above typical limits).
_BOUNDARY_DEPTH = st.sampled_from([1, 2, 10, 100, 1024, 2047, 2048, 2049, 4096])

_BOUNDARY_ARR = st.tuples(
    _BOUNDARY_DEPTH, st.booleans()
).flatmap(
    lambda t: st.tuples(
        st.just("[" * t[0]),
        st.just("0" if t[1] else ""),
        st.just("]" * t[0]),
    ).map(_join)
)

# Mixed valid/malformed: valid prefix then truncation or corruption.
_TRUNCATE = st.tuples(_VALUE, st.integers(min_value=0, max_value=8)).map(
    lambda t: t[0][: max(0, len(t[0]) - t[1])] if t[0] else t[0]
)

# NEW: target uncovered parser regions -- deeply nested object chains,
# interleaved whitespace inside deep nesting, and mixed valid/invalid
# structural boundaries that exercise error-recovery branches.
_DEEP_OBJ_CHAIN = st.integers(min_value=1, max_value=2048).flatmap(
    lambda d: st.tuples(
        st.just('{"a":' * d),
        st.just("0"),
        st.just("}" * d),
    ).map(_join)
)

_DEEP_WS_ARR = st.integers(min_value=1, max_value=1024).flatmap(
    lambda d: st.tuples(
        st.just("[" * d),
        st.just(" "),
        st.just("]" * d),
    ).map(_join)
)

# Valid value followed by structural junk (error-recovery after success).
_VALID_THEN_JUNK = st.tuples(
    _VALUE, st.sampled_from(["}", "]", ",", ":", "{}", "[]", '"'])
).map(_join)

# Junk followed by valid value (error-recovery before success).
_JUNK_THEN_VALID = st.tuples(
    st.sampled_from(["}", "]", ",", ":", "{}", "[]"]), _VALUE
).map(_join)

strategy = st.one_of(
    _TOP_VALID,
    _TOP_JSON_VALID,
    _PADDED,
    _WSY_VALUE,
    _BOUNDARY_ARR,
    _TRUNCATE,
    _DEEP_OBJ_CHAIN,
    _DEEP_WS_ARR,
    _VALID_THEN_JUNK,
    _JUNK_THEN_VALID,
    _TOP_TRAILING,
    _TOP_UNTERMINATED,
    _TOP_MALFORMED,
).filter(lambda s: "\x00" not in s)
```