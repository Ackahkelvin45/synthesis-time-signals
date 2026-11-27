Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- leaf pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
    uni = st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet=_hex, min_size=4, max_size=4),
    )
    # surrogate pairs
    pair = st.builds(
        lambda hi, lo: "\\u" + hi + "\\u" + lo,
        st.sampled_from(["d800", "d83d", "dbff", "D83D"]),
        st.sampled_from(["dc00", "dfff", "DC00", "DFFF"]),
    )
    return st.one_of(simple, uni, pair)

# raw chars allowed inside strings (including control / NUL, since parser is lenient)
_safe = st.characters(min_codepoint=0, max_codepoint=0x10FFFF).filter(
    lambda c: c not in '"\\'
)

def _string():
    parts = st.one_of(_safe, _esc())
    return st.builds(
        lambda inner: '"' + inner + '"',
        st.lists(parts, max_size=8).map("".join),
    )

# ---------- numbers ----------

def _int_part():
    return st.one_of(
        st.just("0"),
        st.builds(lambda d, r: d + r,
                  st.sampled_from("123456789"),
                  st.text(alphabet="0123456789", max_size=6)),
        # lenient: leading zeros
        st.builds(lambda r: "0" + r,
                  st.text(alphabet="0123456789", min_size=1, max_size=4)),
    )

def _frac_part():
    return st.one_of(
        st.builds(lambda r: "." + r, st.text(alphabet="0123456789", min_size=1, max_size=6)),
        st.just("."),  # lenient trailing dot
    )

def _exp_part():
    return st.builds(
        lambda e, s, d: e + s + d,
        st.sampled_from("eE"),
        st.sampled_from(["", "+", "-"]),
        st.text(alphabet="0123456789", min_size=1, max_size=4),
    )

def _number():
    base = st.builds(
        lambda neg, i, f, e: neg + i + f + e,
        st.sampled_from(["", "-"]),
        _int_part(),
        st.one_of(st.just(""), _frac_part()),
        st.one_of(st.just(""), _exp_part()),
    )
    extras = st.one_of(
        st.just("1e309"),
        st.just("-1e309"),
        st.just("1e-9999"),
        st.just("0x10"),
        st.just("0xDEADBEEF"),
        st.just("1e01"),
        st.just("-0"),
    )
    return st.one_of(base, extras)

# ---------- recursive structure ----------

_json_leaf = st.one_of(
    _string(),
    _number(),
    st.sampled_from(["true", "false", "null"]),
)

def _value(draw_strategy):
    return st.one_of(draw_strategy, _json_leaf)

def _pair(value_strategy):
    return st.builds(
        lambda k, v: k + ":" + v,
        _string(),
        value_strategy,
    )

def _obj(value_strategy):
    empty = st.just("{}")
    nonempty = st.builds(
        lambda ps: "{" + ",".join(ps) + "}",
        st.lists(_pair(value_strategy), min_size=1, max_size=5),
    )
    # duplicate keys
    dup = st.builds(
        lambda k, v1, v2: "{" + k + ":" + v1 + "," + k + ":" + v2 + "}",
        _string(),
        value_strategy,
        value_strategy,
    )
    return st.one_of(empty, nonempty, dup)

def _arr(value_strategy):
    empty = st.just("[]")
    nonempty = st.builds(
        lambda vs: "[" + ",".join(vs) + "]",
        st.lists(value_strategy, min_size=1, max_size=5),
    )
    return st.one_of(empty, nonempty)

_value_strat = st.recursive(
    _json_leaf,
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=20,
)

# ---------- deep nesting near the 1000 limit ----------

def _deep():
    depth = st.integers(min_value=990, max_value=1005)
    kind = st.sampled_from(["[", "{"])

    def build(d, k):
        if k == "[":
            return "[" * d + "]" * d
        # object nesting: {"a":{"a": ... null ...}}
        return '{"a":' * d + "null" + "}" * d

    return st.builds(build, depth, kind)

# ---------- malformed / near-valid ----------

_malformed = st.sampled_from([
    "[1,,2]",
    "[1,2,]",
    '{"a":1,}',
    '{"a" 1}',
    '{"a":}',
    "{,}",
    "[,]",
    '"unterminated',
    '"abc',
    "-",
    "+1",
    ".5",
    "01",
    "NaN",
    "Infinity",
    "-Infinity",
    '"\\ud800"',
    '"\\udc00"',
    '"\\uD83D"',
    '"\\uZZZZ"',
    '"\\x41"',
    "'single'",
    "{unquoted:1}",
    "tru",
    "nul",
    "fals",
    "",
    "   ",
    "\x00",
    '"a\x00b"',
    '"tab\there"',
    '"nl\nhere"',
    "\ufeff1",
    "1abc",
    "1 2",
    "[1]garbage",
    "{}[]",
])

# ---------- whitespace / trailing garbage variants ----------

_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  \t \n"])
_garbage = st.sampled_from(["", "x", "]", "}", ",", ":", "null", "1", '"z"'])

def _with_ws(value_strat):
    return st.builds(
        lambda a, v, b: a + v + b,
        _ws, value_strat, _ws,
    )

def _trailing(value_strat):
    return st.builds(
        lambda v, g: v + g,
        value_strat, _garbage,
    )

# ---------- combine ----------

_structured = st.one_of(
    _value_strat,
    _with_ws(_value_strat),
    _trailing(_value_strat),
)

_top = st.one_of(
    _structured,
    _deep(),
    _malformed,
)

# ---------- targeted branch-coverage boosters ----------
# Exercise internal whitespace between structural tokens, which the
# current generator never produces. This is the single change.

def _ws_tok():
    return st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

def _ws_string():
    return _string()

def _ws_pair(value_strategy):
    return st.builds(
        lambda k, w1, w2, v: k + w1 + ":" + w2 + v,
        _string(),
        _ws_tok(),
        _ws_tok(),
        value_strategy,
    )

def _ws_obj(value_strategy):
    nonempty = st.builds(
        lambda w1, ps, w2: "{" + w1 + ("," + w1).join(ps) + w2 + "}",
        _ws_tok(),
        st.lists(_ws_pair(value_strategy), min_size=1, max_size=4),
        _ws_tok(),
    )
    return nonempty

def _ws_arr(value_strategy):
    nonempty = st.builds(
        lambda w1, vs, w2: "[" + w1 + ("," + w1).join(vs) + w2 + "]",
        _ws_tok(),
        st.lists(value_strategy, min_size=1, max_size=4),
        _ws_tok(),
    )
    return nonempty

_ws_value_strat = st.recursive(
    _json_leaf,
    lambda children: st.one_of(_ws_obj(children), _ws_arr(children)),
    max_leaves=15,
)

_top = st.one_of(
    _structured,
    _ws_value_strat,
    _deep(),
    _malformed,
)

strategy = _top
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 75.0,
  "region_coverage_pct": 93.9
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.