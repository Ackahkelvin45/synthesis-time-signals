Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- leaf strategies ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")

def _hex4():
    return st.tuples(_hex, _hex, _hex, _hex).map(lambda t: "".join(t))

# escapes that are valid per grammar
_simple_esc = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])

_unicode_esc = _hex4().map(lambda h: "\\u" + h)

# lone surrogate escapes (parser rejects, but useful to cover)
_lone_surrogate = st.sampled_from([
    "\\ud800", "\\udbff", "\\udc00", "\\udfff",
    "\\uD800", "\\uDC00",
])

# surrogate pair escapes (valid)
_surrogate_pair = st.tuples(
    st.sampled_from(["\\ud800", "\\ud801", "\\udbff", "\\uD83D"]),
    st.sampled_from(["\\udc00", "\\udc01", "\\udfff", "\\uDE00"]),
).map(lambda t: t[0] + t[1])

# invalid escapes
_bad_esc = st.sampled_from(["\\x", "\\u12", "\\u", "\\", "\\q", "\\U0041"])

# raw control / NUL bytes inside strings
_raw_ctrl = st.sampled_from([
    "\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f",
])

# safe printable characters
_safe_chars = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
    ),
    max_size=6,
)

_string_piece = st.one_of(
    _safe_chars,
    _simple_esc,
    _unicode_esc,
    _surrogate_pair,
    _lone_surrogate,
    _bad_esc,
    _raw_ctrl,
)

def _string_body():
    return st.lists(_string_piece, max_size=4).map(lambda xs: "".join(xs))

_string = _string_body().map(lambda s: '"' + s + '"')

# unterminated string
_unterminated_string = _string_body().map(lambda s: '"' + s)

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**20).map(str),
    st.just("01"),
    st.just("007"),
    st.just("00"),
)

_frac_part = st.one_of(
    st.integers(min_value=0, max_value=10**10).map(lambda n: "." + str(n)),
    st.just("."),
    st.just(".0"),
)

_exp_part = st.one_of(
    st.integers(min_value=-400, max_value=400).map(lambda n: "e" + str(n)),
    st.integers(min_value=-400, max_value=400).map(lambda n: "E+" + str(n)),
    st.just("e309"),
    st.just("e-309"),
    st.just("e9999"),
    st.just("e+000"),
)

_sign = st.one_of(st.just(""), st.just("-"))

_number = st.tuples(_sign, _int_part, _frac_part, _exp_part).map(
    lambda t: t[0] + t[1] + t[2] + t[3]
)

# malformed numbers
_bad_number = st.one_of(
    st.just("-"),
    st.just("+1"),
    st.just(".5"),
    st.just("-.5"),
    st.just("01"),
    st.just("0x10"),
    st.just("0x"),
    st.just("1."),
    st.just("1.e5"),
    st.just("1e"),
    st.just("1e+"),
    st.just("NaN"),
    st.just("Infinity"),
    st.just("-Infinity"),
    st.just("1e309"),
    st.just("--1"),
)

# ---------- recursive obj/arr ----------

MAX_DEPTH = 1000
NEAR_DEPTH = 995

def _depth_choice():
    # concentrate near the limit
    return st.one_of(
        st.integers(min_value=0, max_value=8),
        st.integers(min_value=NEAR_DEPTH - 3, max_value=MAX_DEPTH + 2),
    )

# We build the recursive value strategy. Depth control via a composite.

@st.composite
def _value(draw, depth=0):
    if depth > MAX_DEPTH + 2:
        # fall back to a scalar to terminate
        return draw(st.one_of(
            _string, _number, st.sampled_from(["true", "false", "null"]),
        ))
    kind = draw(st.integers(min_value=0, max_value=6))
    if kind == 0:
        return draw(_string)
    if kind == 1:
        return draw(_number)
    if kind == 2:
        return draw(st.sampled_from(["true", "false", "null"]))
    if kind == 3 and depth < MAX_DEPTH + 2:
        n = draw(st.integers(min_value=0, max_value=3))
        elems = [draw(_value(depth=depth + 1)) for _ in range(n)]
        return "[" + ",".join(elems) + "]"
    if kind == 4 and depth < MAX_DEPTH + 2:
        n = draw(st.integers(min_value=0, max_value=3))
        pairs = []
        for _ in range(n):
            k = draw(_string)
            v = draw(_value(depth=depth + 1))
            pairs.append(k + ":" + v)
        return "{" + ",".join(pairs) + "}"
    if kind == 5:
        return draw(_bad_number)
    return draw(_unterminated_string)

# deep nesting generators: arrays and objects near the limit
_deep_array = st.integers(min_value=NEAR_DEPTH - 3, max_value=MAX_DEPTH + 2).map(
    lambda d: "[" * d + "]" * d
)
_deep_object = st.integers(min_value=NEAR_DEPTH - 3, max_value=MAX_DEPTH + 2).map(
    lambda d: '{"a":' * d + "0" + "}" * d
)
_deep_mixed = st.integers(min_value=NEAR_DEPTH - 3, max_value=MAX_DEPTH + 2).map(
    lambda d: "".join("[" if i % 2 == 0 else '{"k":' for i in range(d))
    + "1"
    + "".join("]" if i % 2 == 0 else "}" for i in reversed(range(d)))
)

# ---------- malformed structures ----------

_malformed = st.one_of(
    st.just("[,]"),
    st.just("[1,,2]"),
    st.just("{,}"),
    st.just('{"a":1,}'),
    st.just("[1,2,]"),
    st.just('{"a" 1}'),
    st.just('{"a":}'),
    st.just('{:1}'),
    st.just('{a:1}'),
    st.just("'single'"),
    st.just("[1 2]"),
    st.just('{"a":1 "b":2}'),
    st.just("{"),
    st.just("["),
    st.just("]"),
    st.just("}"),
    st.just(""),
    st.just("   "),
    st.just("\ufeff"),
    st.just("\ufeff1"),
    st.just("\ufeff{}"),
)

# ---------- top-level ----------

@st.composite
def _top(draw):
    kind = draw(st.integers(min_value=0, max_value=9))
    if kind == 0:
        return draw(_value(depth=0))
    if kind == 1:
        return draw(_deep_array)
    if kind == 2:
        return draw(_deep_object)
    if kind == 3:
        return draw(_deep_mixed)
    if kind == 4:
        return draw(_malformed)
    if kind == 5:
        # trailing content after a valid value
        v = draw(_value(depth=0))
        junk = draw(st.text(max_size=8))
        return v + junk
    if kind == 6:
        # two top-level values
        return draw(_value(depth=0)) + " " + draw(_value(depth=0))
    if kind == 7:
        # BOM prefix
        return "\ufeff" + draw(_value(depth=0))
    if kind == 8:
        # raw NUL after value
        return draw(_value(depth=0)) + "\x00"
    return draw(st.one_of(
        _string, _number, _bad_number, _unterminated_string,
        st.sampled_from(["true", "false", "null"]),
    ))

strategy = _top()
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.