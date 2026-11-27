Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- scalar pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['"', '\\', '/', 'b', 'f', 'n', 'r', 't'])
    uni = st.builds(
        lambda a, b, c, d: "u" + a + b + c + d,
        st.sampled_from(_hex), st.sampled_from(_hex),
        st.sampled_from(_hex), st.sampled_from(_hex),
    )
    return st.one_of(simple, uni).map(lambda e: "\\" + e)

_safe = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                          '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"]
)

# lone surrogates (rejected) and valid surrogate pairs (accepted)
_surrogate_esc = st.one_of(
    st.sampled_from(["\\ud800", "\\udfff", "\\udc00", "\\ud83d", "\\ud800\\ud800"]),
    st.builds(
        lambda a, b: "\\u" + a + "\\u" + b,
        st.sampled_from(["d800", "d83d", "dbff"]),
        st.sampled_from(["dc00", "de00", "dfff"]),
    ),
)

def _string_body():
    return st.one_of(
        _safe,
        _esc(),
        _raw_control,
        _surrogate_esc,
    )

_string = st.lists(_string_body(), max_size=12).map(lambda xs: '"' + "".join(xs) + '"')

# unterminated / malformed strings
_bad_string = st.one_of(
    st.lists(_string_body(), min_size=0, max_size=6).map(lambda xs: '"' + "".join(xs)),
    st.sampled_from(['"', '"abc', '"\\', '"\\u12', '"\\u12g4"', '"\x00']),
)

# ---------- numbers ----------

_int = st.one_of(
    st.just("0"),
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.integers(min_value=-10**6, max_value=10**6).map(str),
)

_frac = st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n))

_exp = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.one_of(
        st.integers(min_value=0, max_value=400).map(str),
        st.sampled_from(["309", "308", "999", "1000", "9999", "01", "007"]),
    ),
)

_number = st.builds(
    lambda sign, ip, fr, ex: sign + ip + fr + ex,
    st.sampled_from(["", "-"]),
    _int,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp),
)

# rejected / deviant numeric forms
_bad_number = st.sampled_from([
    "01", "007", "-01", "1.", "-1.", "0x10", "0XFF", "-0x1",
    "+1", ".5", "-.5", "-", "+", "1e", "1e+", "1e-", "1.2.3",
    "NaN", "Infinity", "-Infinity", "1e309", "-1e309", "1e99999",
    "0e0", "00", "1_000", "1,2", "e5",
])

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

def _leaf():
    return st.one_of(_string, _number, _literal, _bad_string, _bad_number)

def _ws():
    return st.sampled_from(["", "", "", " ", "\t", "\n", "\r\n", "  "])

def _build(depth):
    if depth <= 0:
        return _leaf()
    inner = st.deferred(lambda: _build(depth - 1))

    arr = st.builds(
        lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(inner, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
        ),
        _ws(),
    )

    pair = st.builds(
        lambda k, c, v: k + c + v,
        st.one_of(_string, _bad_string),
        st.one_of(st.just(":"), st.just(" : "), st.just(" "), st.just("::")),
        inner,
    )

    obj = st.builds(
        lambda ws1, items, ws2: "{" + ws1 + items + ws2 + "}",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(pair, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
        ),
        _ws(),
    )

    return st.one_of(inner, arr, obj)

# valid-ish recursive values up to moderate depth
_recursive_value = st.recursive(
    _leaf(),
    lambda children: st.one_of(
        st.builds(
            lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
            _ws(),
            st.one_of(
                st.just(""),
                st.lists(children, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
            ),
            _ws(),
        ),
        st.builds(
            lambda ws1, items, ws2: "{" + ws1 + items + ws2 + "}",
            _ws(),
            st.one_of(
                st.just(""),
                st.lists(
                    st.builds(
                        lambda k, c, v: k + c + v,
                        st.one_of(_string, _bad_string),
                        st.one_of(st.just(":"), st.just(" : "), st.just(" ")),
                        children,
                    ),
                    min_size=1, max_size=4,
                ).map(lambda xs: ",".join(xs)),
            ),
            _ws(),
        ),
    ),
    max_leaves=20,
)

# ---------- deep nesting near the 1000 limit ----------

def _deep(depth, opener, closer):
    return opener * depth + closer * depth

_deep_array = st.integers(min_value=995, max_value=1005).map(
    lambda d: _deep(d, "[", "]")
)
_deep_object = st.integers(min_value=995, max_value=1005).map(
    lambda d: _deep(d, '{"a":', "}")
)
_deep_mixed = st.integers(min_value=500, max_value=1002).map(
    lambda d: ("[{" * d) + "0" + ("}]" * d)
)
_deep_with_value = st.builds(
    lambda d, v: "[" * d + v + "]" * d,
    st.integers(min_value=990, max_value=1002),
    st.one_of(_string, _number, _literal),
)

# ---------- malformed structural inputs ----------

_malformed = st.sampled_from([
    "[1,]", "[,1]", "[1,,2]", '{"a":1,}', '{,}', '{"a" 1}', '{"a":}',
    '{:1}', '{"a":1 "b":2}', '["a" "b"]', '[', ']', '{', '}', '[,]',
    '{,}', '[}', '{]', '["a",', '{"a":', '{"a":1', '[1,2', '"a',
    '', ' ', '\x00', '\x00{}', '{}\x00', '[1]\x00', '1\x00', '\x00"x"',
    '\ufeff{"a":1}', '\ufeff[1,2]', '\ufeff1',
    '1abc', '1 2', 'truefalse', 'nullnull', '{}[]', '"a""b"',
])

# ---------- compose ----------

strategy = st.one_of(
    _recursive_value,
    _deep_array,
    _deep_object,
    _deep_mixed,
    _deep_with_value,
    _malformed,
    _bad_string,
    _bad_number,
    _number,
    _string,
    _literal,
    st.builds(lambda a, c, b: a + c + b, _ws(), _recursive_value, _ws()),
    st.builds(lambda a, b: a + b, _recursive_value, st.sampled_from(
        ["", "\x00", "x", " ", "\n", "abc", "]"]
    )),
).map(lambda s: s if isinstance(s, str) else json.dumps(s))

# ---------- improve_strategy ----------
# Run feedback: 62.6% acceptance, cap_distance_mass still 0.0, divergences
# dominated by trailing-']' and truncated deep arrays. We add:
#  * near-cap deep arrays with values AND trailing garbage (the divergence
#    shape we actually saw: "[...[...", "[]]"),
#  * truncated deep arrays (missing closers) to hit unterminated paths,
#  * more trailing-token variants after valid recursive values.

# Deep arrays with a value inside, probing depth accounting near 1000.
_deep_array_with_value = st.builds(
    lambda d, v: "[" * d + v + "]" * d,
    st.integers(min_value=990, max_value=1003),
    st.one_of(_number, _literal, _string),
)

# Deep objects with valid pair structure inside.
_deep_obj_with_value = st.builds(
    lambda d, v: ('{"a":' * d) + v + ("}" * d),
    st.integers(min_value=990, max_value=1003),
    st.one_of(_number, _literal, _string),
)

# Truncated deep arrays: missing some/all closers (unterminated path).
_deep_array_truncated = st.builds(
    lambda d, k: "[" * d + "]" * k,
    st.integers(min_value=990, max_value=1005),
    st.integers(min_value=0, max_value=990),
)

# Deep arrays with trailing garbage after the balanced brackets.
_deep_array_trailing = st.builds(
    lambda d, tail: "[" * d + "]" * d + tail,
    st.integers(min_value=990, max_value=1003),
    st.sampled_from(["]", "]]", "}", "x", "\x00", " ", "[]", "] ]"]),
)

_valid_pairs = st.builds(
    lambda ws1, k, c, v, ws2: "{" + ws1 + k + c + v + ws2 + "}",
    _ws(),
    _string,
    st.sampled_from([":", " : ", ":\t"]),
    st.one_of(_number, _string, _literal),
    _ws(),
)

_multi_pairs = st.builds(
    lambda k1, v1, k2, v2: '{"' + k1 + '":' + v1 + ',"' + k2 + '":' + v2 + "}",
    st.text(alphabet="abcxyz", min_size=1, max_size=4),
    st.one_of(_number, _literal),
    st.text(alphabet="abcxyz", min_size=1, max_size=4),
    st.one_of(_number, _literal),
)

_valid_heavy = st.one_of(
    _recursive_value,
    _valid_pairs,
    _multi_pairs,
    _number,
    _string,
    _literal,
    st.builds(lambda a, c, b: a + c + b, _ws(), _recursive_value, _ws()),
)

_reject_probes = st.one_of(
    _bad_string,
    _bad_number,
    _malformed,
    st.sampled_from([
        '"\\u0000"', '"\\uD834\\uDD1E"', '"\\uD834"', '"-0"', "-0.0",
        "1E+2", "1e-0", "0.0e0", "-0e-0", "1.0E10",
        '"\\/"', '"\\\\"', '"\\b\\f\\n\\r\\t"',
        '"\\u12g4"', '"\\uZZZZ"', '"\\u12"', '"\\x41"',
    ]),
)

strategy = st.one_of(
    _valid_heavy,
    _valid_heavy,
    _deep_array,
    _deep_object,
    _deep_mixed,
    _deep_with_value,
    _deep_array_with_value,
    _deep_obj_with_value,
    _deep_array_truncated,
    _deep_array_trailing,
    _reject_probes,
    st.builds(lambda a, b: a + b, _recursive_value, st.sampled_from(
        ["", "\x00", "x", " ", "\n", "abc", "]"]
    )),
).map(lambda s: s if isinstance(s, str) else json.dumps(s))
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 191,
    "reject": 159
  },
  "acceptance_rate": 0.546,
  "max_nesting_depth": 1003,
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
  "novelty": 26,
  "divergences": 76,
  "divergence_examples": [
    "b'[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[['",
    "b'[ \\n]abc'",
    "b'\"\\\\uD834\"'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.