Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- leaf building blocks ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    uni = st.tuples(*([st.sampled_from(_hex)] * 4)).map(lambda t: "\\u" + "".join(t))
    # surrogate escapes (some lone => rejected, pairs may or may not be valid)
    surr = st.tuples(st.just("\\u"), st.sampled_from("dD"), st.sampled_from(_hex), st.sampled_from(_hex), st.sampled_from(_hex)).map(
        lambda t: "\\u" + t[1] + t[2] + t[3] + t[4]
    )
    return st.one_of(simple, uni, surr)

_safe_char = st.characters(
    blacklist_categories=("Cs",),  # avoid lone surrogate codepoints in source
    blacklist_characters='"\\',
).filter(lambda c: not (0 <= ord(c) <= 0x1F))

_control_char = st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f"])

def _string_body():
    return st.one_of(_safe_char, _esc(), _control_char)

def _quoted():
    return st.lists(_string_body(), max_size=8).map(lambda parts: '"' + "".join(parts) + '"')

def _unterminated():
    return st.lists(_string_body(), min_size=0, max_size=6).map(lambda parts: '"' + "".join(parts))

# ---------- numbers ----------

def _number():
    digits = st.text("0123456789", min_size=1, max_size=6)
    int_part = st.one_of(
        st.just("0"),
        st.tuples(st.sampled_from("123456789"), digits).map(lambda t: t[0] + t[1]),
        # leading zeros (accepted by parser)
        digits,
    )
    frac = st.one_of(
        st.just(""),
        st.tuples(st.just("."), digits).map(lambda t: t[0] + t[1]),
        st.just("."),  # trailing dot accepted
    )
    exp_digits = st.text("0123456789", min_size=1, max_size=4)
    exp = st.one_of(
        st.just(""),
        st.tuples(st.sampled_from("eE"), st.one_of(st.just(""), st.sampled_from("+-")), exp_digits).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        # extreme exponents
        st.sampled_from(["e309", "e9999", "E+308", "e-400", "e01"]),
    )
    sign = st.one_of(st.just(""), st.just("-"))
    return st.tuples(sign, int_part, frac, exp).map(lambda t: t[0] + t[1] + t[2] + t[3])

def _number_edge():
    return st.sampled_from([
        "1e309", "-1e309", "1e999999", "0", "-0", "01", "007", "0x10", "0XFF",
        "1.", "-1.", "1.0", "1E+10", "1e-10", "123456789012345678901234567890",
        "-", "+1", ".5", "-.5", "NaN", "Infinity", "-Infinity",
    ])

# ---------- recursive values ----------

def _leaf():
    return st.one_of(
        _quoted(),
        _number(),
        _number_edge(),
        st.sampled_from(["true", "false", "null"]),
        _unterminated(),
    )

def _pair(value_st):
    key = _quoted()
    colon = st.one_of(st.just(":"), st.just(""), st.just("::"))
    return st.tuples(key, colon, value_st).map(lambda t: t[0] + t[1] + t[2])

def _obj(value_st):
    pair = _pair(value_st)
    sep = st.one_of(st.just(","), st.just(",,"), st.just(" , "))
    body = st.one_of(
        st.just(""),
        pair,
        st.tuples(pair, st.lists(st.tuples(sep, pair).map(lambda t: t[0] + t[1]), max_size=3)).map(
            lambda t: t[0] + "".join(t[1])
        ),
        # trailing comma (rejected)
        st.tuples(pair, st.just(",")).map(lambda t: t[0] + t[1]),
    )
    return st.tuples(st.just("{"), body, st.just("}")).map(lambda t: t[0] + t[1] + t[2])

def _arr(value_st):
    sep = st.one_of(st.just(","), st.just(",,"), st.just(" , "))
    body = st.one_of(
        st.just(""),
        value_st,
        st.tuples(value_st, st.lists(st.tuples(sep, value_st).map(lambda t: t[0] + t[1]), max_size=3)).map(
            lambda t: t[0] + "".join(t[1])
        ),
        st.tuples(value_st, st.just(",")).map(lambda t: t[0] + t[1]),  # trailing comma
    )
    return st.tuples(st.just("["), body, st.just("]")).map(lambda t: t[0] + t[1] + t[2])

def _value():
    return st.recursive(
        _leaf(),
        lambda children: st.one_of(_obj(children), _arr(children)),
        max_leaves=12,
    )

# ---------- deep nesting near the 1000 limit ----------

def _deep(draw):
    kind = draw(st.sampled_from(["arr", "obj"]))
    depth = draw(st.integers(min_value=990, max_value=1002))
    if kind == "arr":
        return "[" * depth + "]" * depth
    # nested objects with a key each level
    inner = "0"
    return "{" + '"k":' * depth + inner + "}" * depth

_deep_strategy = st.builds(_deep)  # placeholder to keep name; replaced below

# proper composite for deep nesting
@st.composite
def _deep_value(draw):
    kind = draw(st.sampled_from(["arr", "obj"]))
    depth = draw(st.integers(min_value=985, max_value=1002))
    if kind == "arr":
        return "[" * depth + "]" * depth
    return "{" + '"k":' * depth + "0" + "}" * depth

# ---------- malformed / structural edges ----------

def _malformed():
    return st.sampled_from([
        "", " ", "\n", "\t",
        "{", "}", "[", "]", "{}", "[]",
        '{"a"}', '{"a" "b"}', '{"a":}', '{:1}',
        "[1,]", "[,1]", "[1,,2]", "[,]",
        '{"a":1,}', '{"a":1,,}',
        '{"a":1 "b":2}',
        '"abc', "'abc'", "abc",
        "tru", "fals", "nul", "TRUE", "True",
        "1abc", "1 2", "null junk",
        "\ufeff1", "\ufeff{}",  # BOM
        "\x00", "1\x00", '"\x00"', '{"a":"\x00b"}',
        '{"a":1}\x00',
    ])

def _unicode_edges():
    return st.sampled_from([
        '"\\u0000"', '"\\uD800"', '"\\uDC00"', '"\\uD800\\uDC00"',
        '"\\uD834\\uDD1E"', '"\\uZZZZ"', '"\\u12"', '"\\u"',
        '"\\x41"', '"\\q"', '"\\"', '"\\\\"',
    ])

# ---------- top-level strategy ----------

@st.composite
def _top(draw):
    which = draw(st.integers(min_value=0, max_value=9))
    if which == 0:
        return draw(_deep_value())
    if which == 1:
        return draw(_malformed())
    if which == 2:
        return draw(_unicode_edges())
    if which == 3:
        # trailing content after a valid value (accepted)
        base = draw(_value())
        tail = draw(st.sampled_from(["", "abc", " 1 2", "\x00", " junk", "{}"]))
        return base + tail
    if which == 4:
        # BOM prefix
        return "\ufeff" + draw(_value())
    if which == 5:
        # explicitly exercise boolean literals, especially "true"
        lit = draw(st.sampled_from(["true", "false", "null", "true", "true"]))
        wrapper = draw(st.integers(min_value=0, max_value=3))
        if wrapper == 0:
            return lit
        if wrapper == 1:
            return "[" + lit + "]"
        if wrapper == 2:
            return '{"k":' + lit + "}"
        return "[" + lit + "," + lit + "]"
    if which == 6:
        # valid structural document with deep-ish but legal nesting to raise
        # acceptance rate and exercise more productions together
        depth = draw(st.integers(min_value=1, max_value=8))
        kind = draw(st.sampled_from(["arr", "obj"]))
        v = draw(_value())
        if kind == "arr":
            return "[" * depth + v + "]" * depth
        return "{" + '"k":' * depth + v + "}" * depth
    if which == 7:
        # whitespace-tolerant valid document (leading/trailing ws)
        ws = draw(st.sampled_from(["", " ", "\n", "\t", " \n\t "]))
        return ws + draw(_value()) + ws
    if which == 8:
        # object with multiple pairs (more pair/obj coverage)
        n = draw(st.integers(min_value=1, max_value=4))
        keys = [draw(_quoted()) for _ in range(n)]
        vals = [draw(_value()) for _ in range(n)]
        return "{" + ",".join(k + ":" + v for k, v in zip(keys, vals)) + "}"
    return draw(_value())

strategy = _top()
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 129,
    "reject": 221
  },
  "acceptance_rate": 0.369,
  "max_nesting_depth": 1000,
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
  "cap_distance_mass": 0.0,
  "novelty": 24,
  "divergences": 66,
  "divergence_examples": [
    "b'\\xef\\xbb\\xbf\"\"'",
    "b'{\"a\":1}\\x00'",
    "b'0{}'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.