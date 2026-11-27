Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)


# ---------- atomic JSON tokens ----------

_SAFE = st.characters(
    blacklist_categories=("Cs",),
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

_SURROGATE_ESC = st.tuples(
    st.just("\\u"),
    st.sampled_from(["d800", "dbff", "dc00", "dfff", "D800", "DC00", "d83d", "de00"]),
).map(_join)

_NUL_ESC = st.just("\\u0000")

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

# Numbers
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

_NUMBER_MALFORMED = st.sampled_from(
    ["+1", ".5", "-.5", "01", "00", "1.", "-", "-.", "+.5", "1e", "1e+", "0x1f"]
)

_NUMBER = st.one_of(_NUMBER_VALID, _NUMBER_EXTREME, _NUMBER_MALFORMED)

_LITERAL = st.sampled_from(["true", "false", "null"])

_MALFORMED_FRAGMENT = st.sampled_from(
    [",", ",,", ":", "::", "", " ", '"', "}", "]", "{", "["]
)

_UNTERMINATED_STRING = st.tuples(
    st.just('"'), _STRING_BODY
).map(_join)

# ---------- recursive structure ----------

def _wrap_depth(depth):
    return st.integers(min_value=0, max_value=depth)


def _deep_nest(open_ch, close_ch, depth):
    return st.just(open_ch * depth + close_ch * depth)


def _deep_nest_with_value(open_ch, close_ch, depth):
    return st.tuples(
        st.just(open_ch * depth),
        st.just("0"),
        st.just(close_ch * depth),
    ).map(_join)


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
        st.tuples(
            st.just("["),
            items.map(lambda xs: ",".join(xs) + "," if xs else ","),
            st.just("]"),
        ).map(_join),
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
        st.tuples(
            st.just("{"),
            dup_pairs.map(lambda xs: ",".join(xs)),
            st.just("}"),
        ).map(_join),
        st.tuples(
            st.just("{"),
            st.tuples(_STRING, children).map(lambda t: t[0] + t[1]),
            st.just("}"),
        ).map(_join),
        st.tuples(
            st.just("{"),
            pairs.map(lambda xs: ",".join(xs) + "," if xs else ","),
            st.just("}"),
        ).map(_join),
        _DEEP_OBJ,
    )


_VALUE = _value_strategy()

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

_TOP_LITERAL = _LITERAL

# Weight toward valid documents (acceptance rate is low at 0.137), while
# keeping malformed/trailing probes and deep nesting for boundary coverage.
strategy = st.one_of(
    _TOP_VALID,
    _TOP_VALID,
    _TOP_VALID,
    _TOP_VALID,
    _TOP_VALID,
    _TOP_LITERAL,
    _TOP_LITERAL,
    _TOP_TRAILING,
    _TOP_UNTERMINATED,
    _TOP_MALFORMED,
).filter(lambda s: "\x00" not in s)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 51,
    "reject": 299
  },
  "acceptance_rate": 0.146,
  "max_nesting_depth": 2049,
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
  "cap_distance_mass": 0.078,
  "novelty": 14,
  "divergences": 19,
  "divergence_examples": [
    "b'\"\",'",
    "b'{},'",
    "b'{}:'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.