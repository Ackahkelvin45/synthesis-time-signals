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
    return st.one_of(simple, uni)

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
# Generate both well-formed deep nesting (brackets balanced) and truncated
# deep prefixes, which exercise the parser's depth-cap boundary handling.

def _deep():
    depth = st.integers(min_value=990, max_value=1005)
    kind = st.sampled_from(["[", "{", "mixed"])

    def build(d, k):
        if k == "[":
            return "[" * d + "]" * d
        if k == "mixed":
            return ("[{" * (d // 2 + 1))[:d] + ("}]" * (d // 2 + 1))[:d]
        # object nesting: {"a":{"a": ... null ...}}
        return '{"a":' * d + "null" + "}" * d

    balanced = st.builds(build, depth, kind)
    # truncated prefix near the cap (no closing) — stresses depth limit path
    trunc = st.builds(
        lambda d, ch: ch * d,
        depth,
        st.sampled_from(["[", "{", '{"a":']),
    )
    return st.one_of(balanced, trunc)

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
    # trailing-dot / leading-zero number edge cases observed in divergences
    '{"":-06581.}',
    '{"a":-0.}',
    '{"a":0.}',
    '{"a":-01.}',
    '{"a":1.}',
    '{"a":-1.}',
])

# ---------- combine ----------
# Weight malformed / boundary inputs higher so the parser's divergence-prone
# paths (depth cap, lenient numbers, trailing garbage) get more coverage.
# Add explicit 'true' coverage since it was the only missing production.

_top = st.one_of(
    _value_strat,
    _deep(),
    _malformed,
    _malformed,
    st.sampled_from(["true", "[true]", '{"a":true}', "[true,false,null]"]),
)

strategy = _top
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 166,
    "reject": 184
  },
  "acceptance_rate": 0.474,
  "max_nesting_depth": 1005,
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
  "novelty": 21,
  "divergences": 84,
  "divergence_examples": [
    "b'{\"a\":-01.}'",
    "b'1 2'",
    "b'1abc'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.