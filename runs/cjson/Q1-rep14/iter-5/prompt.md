Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", " \t\n\r "])

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\\"',
)

def _string_atom():
    return st.one_of(
        st.text(_safe_chars, min_size=0, max_size=8),
        st.sampled_from([
            "", "a", "abc", "hello world", "ünïcødé", "日本語",
            "line\nbreak", "tab\there", "nul\x00byte", "\x01\x02\x1f",
            "quote\"inside", "back\\slash",
        ]),
    )

def _escape():
    return st.one_of(
        st.sampled_from([
            '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
            "\\u0000", "\\u0001", "\\u001f", "\\u0041", "\\u00e9",
            "\\uFFFF", "\\uD83D\\uDE00", "\\uD800", "\\uDC00",
            "\\uD83D", "\\uDE00", "\\uD800\\uD800",
            "\\uabcd", "\\uABCD", "\\u1234",
        ]),
    )

def _string_piece():
    return st.one_of(_string_atom(), _escape())

def _string():
    return st.lists(_string_piece(), max_size=5).map(lambda parts: '"' + "".join(parts) + '"')

# ---------- numbers ----------

def _number():
    ints = st.sampled_from([
        "0", "-0", "1", "-1", "42", "-42", "1234567890",
        "01", "-01", "007", "00",
        "9223372036854775807", "-9223372036854775808",
        "18446744073709551616", "99999999999999999999999999999",
    ])
    fracs = st.sampled_from([
        ".0", ".5", ".123", ".", "1.", ".000", "-.5", ".e5",
    ])
    exps = st.sampled_from([
        "e0", "E0", "e+1", "e-1", "e10", "E+308", "e-308",
        "e309", "e999", "e-999", "e01", "e+000",
    ])
    hexnum = st.sampled_from(["0x10", "0xDEAD", "0x", "-0x1f", "0X1F"])
    weird = st.sampled_from([
        "+1", "-", ".5", "NaN", "Infinity", "-Infinity", "1e", "1e+", "1.2.3",
        "--1", "1-2", "1 2",
    ])

    def build(t):
        base, frac, exp = t
        return base + frac + exp

    normal = st.tuples(ints, fracs, exps).map(build)
    return st.one_of(normal, ints, hexnum, weird)

# ---------- literals ----------

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

def _key():
    return _string()

def _pair():
    return st.tuples(_key(), _ws, st.sampled_from([":", "", "::"]), _ws, st.deferred(lambda: _value)).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

def _obj():
    def build(parts):
        if parts is None:
            return "{}"
        inner, trailing = parts
        body = ",".join(inner)
        if trailing:
            body = body + ","
        return "{" + body + "}"
    return st.one_of(
        st.just("{}"),
        st.tuples(
            st.lists(_pair(), min_size=1, max_size=4),
            st.booleans(),
        ).map(build),
    )

def _arr():
    def build(parts):
        if parts is None:
            return "[]"
        inner, trailing = parts
        body = ",".join(inner)
        if trailing:
            body = body + ","
        return "[" + body + "]"
    return st.one_of(
        st.just("[]"),
        st.tuples(
            st.lists(st.deferred(lambda: _value), min_size=1, max_size=5),
            st.booleans(),
        ).map(build),
    )

_value = st.recursive(
    st.one_of(_string(), _number(), _literal),
    lambda children: st.one_of(
        _arr(),
        _obj(),
    ),
    max_leaves=8,
)

# ---------- depth-focused generators ----------

def _deep_array(depth):
    return st.just("[" * depth + "]" * depth)

def _deep_object(depth):
    return st.just('{"a":' * depth + "null" + "}" * depth)

def _near_limit_depth():
    return st.sampled_from([
        1, 2, 10, 100, 500, 900, 998, 999, 1000, 1001, 1002, 1100, 2000,
    ])

_deep = _near_limit_depth().flatmap(
    lambda d: st.one_of(_deep_array(d), _deep_object(d))
)

# ---------- malformed / near-valid ----------

_malformed = st.sampled_from([
    "", "   ", ",", ",,", "[,]", "[1,,2]", "{,}", '{"a":1,}',
    '{"a"}', '{"a":}', '{"a" 1}', '{"a":1 "b":2}',
    "[1 2]", "[1,2", '{"a":1', '"unterminated', "'single'",
    "{a:1}", "[1,2,]", "\\", "\\u", '"\\u12"', '"\\uZZZZ"',
    "tru", "fals", "nul", "True", "NULL", "-", "+", "+1", ".5",
    "NaN", "Infinity", "-Infinity", "1e", "1e+", "1.2.3",
    "\x00", "1\x00", '{"a":\x00}', '"\x00"', "\x00{}",
    "1abc", "1 2", "\ufeff1", "\ufeff{}", "\ufeff",
    '"\\ud800"', '"\\udc00"', '"\\ud800\\ud800"',
    "01", "1.", "0x10", "1e309",
    "[", "]", "{", "}", ":", '"',
])

# ---------- top-level ----------

def _top():
    return st.one_of(
        _value,
        _deep,
        _malformed,
        st.tuples(_ws, _value, _ws).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(_value, st.sampled_from(["", " ", "\x00", "abc", " 1 2"])).map(
            lambda t: t[0] + t[1]
        ),
        # BOM-prefixed inputs: the previous run diverged on these, so bias
        # toward them by wrapping a wider variety of values rather than only
        # the full recursive `_value`.
        st.tuples(st.just("\ufeff"), st.one_of(_value, _literal, _number(), _string(), _arr(), _obj())).map(
            lambda t: t[0] + t[1]
        ),
        # bias toward the previously-uncovered `true` production and
        # valid top-level literals / wrappers around them
        st.one_of(
            st.just("true"),
            st.tuples(_ws, st.just("true"), _ws).map(lambda t: t[0] + t[1] + t[2]),
            st.tuples(st.just("["), st.just("true"), st.just("]")).map(lambda t: "".join(t)),
            st.tuples(st.just('{"k":'), st.just("true"), st.just("}")).map(lambda t: "".join(t)),
            st.tuples(st.just("["), _literal, st.just(","), _literal, st.just("]")).map(lambda t: "".join(t)),
            st.tuples(st.just('{"a":'), _literal, st.just(',"b":'), _literal, st.just("}")).map(lambda t: "".join(t)),
        ),
        # depth-focused divergence probes: deep-but-near-cap nesting so the
        # parser is exercised right at the depth limit (last run showed a
        # divergence on deep objects and only 0.01 mass near the cap).
        st.tuples(_near_limit_depth(), st.sampled_from(["[", '{"a":'])).flatmap(
            lambda t: st.one_of(
                _deep_array(t[0]) if t[1] == "[" else _deep_object(t[0]),
                st.just(t[1] * t[0] + ("]" * t[0] if t[1] == "[" else "}" * t[0])),
            )
        ),
    )

strategy = _top()
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 196,
    "reject": 154
  },
  "acceptance_rate": 0.56,
  "max_nesting_depth": 2000,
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
  "cap_distance_mass": 0.01,
  "novelty": 28,
  "divergences": 78,
  "divergence_examples": [
    "b'\\xef\\xbb\\xbf\"\"'",
    "b'\\xef\\xbb\\xbfnull'",
    "b'[]abc'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.