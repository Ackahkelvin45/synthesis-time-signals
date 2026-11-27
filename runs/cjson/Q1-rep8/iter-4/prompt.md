Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- basic lexical pieces ----------

_safe = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\',
).filter(lambda c: ord(c) >= 0x20)

_control = st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"])

_hex = st.sampled_from("0123456789abcdefABCDEF")

_unicode_escape = st.builds(
    lambda h: "\\u" + h,
    st.lists(_hex, min_size=4, max_size=4).map("".join),
)

_surrogate_escape = st.builds(
    lambda h: "\\u" + h,
    st.lists(st.sampled_from("dD"), min_size=1, max_size=1)
    .flatmap(lambda p: st.lists(_hex, min_size=3, max_size=3).map(lambda r: p[0] + "".join(r)))
    .filter(lambda s: True),
)

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_string_piece = st.one_of(
    _safe.map(lambda c: c),
    _simple_escapes,
    _unicode_escape,
    _control,
    st.just("\x00"),
)

def _make_string():
    return st.lists(_string_piece, min_size=0, max_size=8).map(lambda parts: '"' + "".join(parts) + '"')

_json_string = _make_string()

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=0, max_value=99).map(lambda n: "0" + str(n)),  # leading zeros
)

_frac_part = st.one_of(
    st.just("."),
    st.integers(min_value=0, max_value=10**12).map(lambda n: "." + str(n)),
)

_exp_part = st.one_of(
    st.just(""),
    st.integers(min_value=-400, max_value=400).map(lambda n: "e" + str(n)),
    st.integers(min_value=0, max_value=400).map(lambda n: "E+" + str(n)),
    st.just("e309"),
    st.just("E+309"),
    st.just("e-400"),
)

_sign = st.one_of(st.just(""), st.just("-"))

_number = st.builds(
    lambda s, i, f, e: s + i + f + e,
    _sign, _int_part, _frac_part, _exp_part,
)

# ---------- recursive values ----------

_key = _json_string

def _pair_str(key, val):
    return key + ":" + val

def _obj_from_pairs(pairs):
    return "{" + ",".join(pairs) + "}"

def _arr_from_vals(vals):
    return "[" + ",".join(vals) + "]"

_json_null = st.just("null")
_json_true = st.just("true")
_json_false = st.just("false")

_value = st.recursive(
    st.one_of(
        _json_string,
        _number,
        _json_null,
        _json_true,
        _json_false,
    ),
    lambda children: st.one_of(
        st.lists(
            st.tuples(_key, children).map(lambda kv: _pair_str(kv[0], kv[1])),
            min_size=0,
            max_size=4,
        ).map(_obj_from_pairs),
        st.lists(children, min_size=0, max_size=4).map(_arr_from_vals),
    ),
    max_leaves=12,
)

# ---------- deep nesting near the 1000 limit ----------

def _nest(depth, open_c, close_c):
    return open_c * depth + "0" + close_c * depth

_deep = st.one_of(
    st.integers(min_value=990, max_value=1010).map(lambda d: _nest(d, "[", "]")),
    st.integers(min_value=990, max_value=1010).map(lambda d: _nest(d, '{"a":', "}")),
    st.integers(min_value=1, max_value=50).map(lambda d: _nest(d, "[", "]")),
)

# ---------- malformed / near-valid inputs ----------

_malformed = st.one_of(
    st.just("[,]"),
    st.just("[1,,2]"),
    st.just('{"a":1,}'),
    st.just("[1,2,]"),
    st.just('{"a" 1}'),
    st.just('{"a":}'),
    st.just('{"a"}'),
    st.just('"unterminated'),
    st.just('"abc'),
    st.just("+1"),
    st.just(".5"),
    st.just("-"),
    st.just("NaN"),
    st.just("Infinity"),
    st.just("01"),
    st.just("1."),
    st.just("0x10"),
    st.just(""),
    st.just("   "),
    st.just('"\\ud800"'),
    st.just('"\\udfff"'),
    st.just('"\\uD800"'),
    st.just("'single'"),
    st.just("{a:1}"),
    st.just("[}"),
    st.just("]"),
    st.just("}"),
    st.just('{"a":1 "b":2}'),
    st.just("[1 2]"),
    st.just('{"a":1}{"b":2}'),
    st.just("1abc"),
    st.just("1 2"),
    st.just("\ufeff1"),
    st.just("\x001"),
    st.just('"\x00"'),
    st.just('"a\x00b"'),
    st.just('{"a":1}\x00'),
    st.just('"\t"'),
    st.just('"a\nb"'),
    st.just('"\\x41"'),
    st.just('"\\u12"'),
    st.just('"\\u123g"'),
)

# ---------- trailing garbage / concatenation fuzzing ----------

_trailing_garbage = st.one_of(
    st.just(""),
    st.just("x"),
    st.just(" "),
    st.just("\x00"),
    st.just("}"),
    st.just("]"),
    st.just(","),
    st.just(":"),
    st.just("0"),
    st.just("null"),
    st.just('"s"'),
    st.just("{}"),
    st.just("[]"),
    st.just("1 2"),
    st.just("//comment"),
    st.just("/*c*/"),
    st.just("\n"),
    st.just("\r\n"),
)

_with_garbage = st.tuples(_value, _trailing_garbage).map(lambda t: t[0] + t[1])

# ---------- combine ----------

strategy = st.one_of(
    _value,
    _with_garbage,
    _deep,
    _malformed,
    _json_string,
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 291,
    "reject": 59
  },
  "acceptance_rate": 0.831,
  "max_nesting_depth": 1010,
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
  "novelty": 28,
  "divergences": 178,
  "divergence_examples": [
    "b'\"a\\x00b\"'",
    "b'\"\\t\"'",
    "b'\"\\x00\"'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.