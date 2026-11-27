Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(*parts):
    return "".join(parts)

# ---------- strings (JSON STRING) ----------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\',
).filter(lambda c: not ("\u0000" <= c <= "\u001f"))

_hex = st.sampled_from("0123456789abcdefABCDEF")

_unicode_escape = st.builds(
    lambda a, b, c, d: "\\u" + a + b + c + d,
    _hex, _hex, _hex, _hex,
)

# surrogate escapes: sometimes lone (parser rejects), sometimes valid pairs
_surrogate_escape = st.builds(
    lambda a, b, c, d: "\\u" + a + b + c + d,
    st.sampled_from("dD"), st.sampled_from("89abAB"), _hex, _hex,
)

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

# raw control / NUL byte inside a string (parser accepts)
_raw_control = st.sampled_from(["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"])

_string_piece = st.one_of(
    _safe_chars,
    _simple_escapes,
    _unicode_escape,
    _surrogate_escape,
    _raw_control,
)

_json_string = st.builds(
    lambda pieces: '"' + "".join(pieces) + '"',
    st.lists(_string_piece, max_size=8),
)

# malformed strings (unterminated)
_unterminated_string = st.builds(
    lambda pieces: '"' + "".join(pieces),
    st.lists(_string_piece, min_size=0, max_size=6),
)

# ---------- numbers ----------

_digits = st.sampled_from("0123456789")
_nonzero = st.sampled_from("123456789")

_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda a, b: a + b, _nonzero, st.text(_digits, max_size=18)),
    # leading zeros (accepted by parser)
    st.builds(lambda a, b: a + b, _digits, st.text(_digits, min_size=1, max_size=10)),
)

_frac_part = st.one_of(
    st.builds(lambda a: "." + a, st.text(_digits, min_size=1, max_size=10)),
    st.just("."),  # trailing dot (accepted)
)

_exp_part = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(_digits, min_size=1, max_size=6),
)

# extreme exponents incl overflow
_extreme_exp = st.sampled_from(
    ["e309", "e400", "e-400", "E999", "e+308", "e-308", "e999999", "e-999999"]
)

_sign = st.sampled_from(["", "-"])

_number = st.one_of(
    st.builds(lambda s, i: s + i, _sign, _int_part),
    st.builds(lambda s, i, f: s + i + f, _sign, _int_part, _frac_part),
    st.builds(lambda s, i, e: s + i + e, _sign, _int_part, _exp_part),
    st.builds(lambda s, i, f, e: s + i + f + e, _sign, _int_part, _frac_part, _exp_part),
    st.builds(lambda s, i, e: s + i + e, _sign, _int_part, _extreme_exp),
    # hex number (accepted by parser)
    st.builds(lambda s, d: s + "0x" + d, _sign, st.text(_hex, min_size=1, max_size=8)),
    # malformed numbers
    st.just("-"),
    st.just("+1"),
    st.just(".5"),
    st.just("01"),
    st.just("1."),
)

# ---------- recursive value / obj / arr ----------

_literals = st.sampled_from(["true", "false", "null"])
_bad_literals = st.sampled_from(["NaN", "Infinity", "-Infinity", "nul", "tru"])

_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", "\x00"])

def _ws_wrap(inner):
    return st.builds(lambda a, v, b: a + v + b, _ws, inner, _ws)

# malformed fragments usable at value position
_malformed_value = st.one_of(
    _bad_literals,
    _unterminated_string,
    st.just(""),
    st.just(","),
    st.just(":"),
    st.just("}"),
    st.just("]"),
)

# We build the recursive strategy.
# value := string | number | literal | obj | arr | malformed

def _make_value(children):
    return st.one_of(
        _json_string,
        _number,
        _literals,
        children,
    )

def _make_obj(value):
    pair = st.builds(
        lambda k, ws1, ws2, v: k + ws1 + ":" + ws2 + v,
        _json_string, _ws, _ws, value,
    )
    # malformed pair: missing colon
    bad_pair = st.builds(
        lambda k, ws1, v: k + ws1 + v,
        _json_string, _ws, value,
    )
    any_pair = st.one_of(pair, bad_pair)
    pairs = st.lists(any_pair, max_size=4)
    sep = st.sampled_from([",", ",,", ", ", " ,"])
    body = st.builds(
        lambda ps, sep: sep.join(ps),
        pairs, sep,
    )
    return st.builds(
        lambda a, b, c: "{" + a + b + c,
        _ws, body, _ws,
    ).map(lambda s: s + "}")

def _make_arr(value):
    elems = st.lists(value, max_size=4)
    sep = st.sampled_from([",", ",,", ", ", " ,"])
    body = st.builds(lambda es, sep: sep.join(es), elems, sep)
    return st.builds(
        lambda a, b, c: "[" + a + b + c,
        _ws, body, _ws,
    ).map(lambda s: s + "]")

# Deep nesting near the 1000 limit.
_deep_arr = st.integers(min_value=0, max_value=1005).map(
    lambda n: "[" * n + "]" * n
)
_deep_obj = st.integers(min_value=0, max_value=1005).map(
    lambda n: '{"a":' * n + "1" + "}" * n
)

_base_value = st.one_of(
    _json_string,
    _number,
    _literals,
    _malformed_value,
    _deep_arr,
    _deep_obj,
)

_recursive_value = st.recursive(
    _base_value,
    lambda children: st.one_of(
        _make_obj(children),
        _make_arr(children),
    ),
    max_leaves=20,
)

# ---------- top-level assembly ----------

# BOM is not accepted by the parser; drop it and favour clean valid documents
# so that NUMBER / pair / true / false / null productions get exercised.
_bom = st.just("")

# trailing content after a complete value (parser accepts, stops early)
_trailing = st.one_of(
    st.just(""),
    st.text(max_size=8),
    st.just("abc"),
    st.just(" 1 2"),
    st.just("\x00"),
)

_top = st.builds(
    lambda bom, ws1, v, ws2, t: bom + ws1 + v + ws2 + t,
    _bom, _ws, _recursive_value, _ws, _trailing,
)

# empty / whitespace-only inputs (rejected)
_empty = st.one_of(
    st.just(""),
    st.text(" \t\n\r\x00", max_size=4),
)

# Bias towards well-formed top-level documents so that the parser's
# NUMBER / pair / literal productions get reached.
_valid_top = st.builds(
    lambda ws1, v, ws2: ws1 + v + ws2,
    _ws, _recursive_value, _ws,
)

# Explicitly-targeted small documents that exercise pair / true / false / null
# productions, which were previously missing from accepted coverage.
_targeted = st.one_of(
    st.just("true"),
    st.just("false"),
    st.just("null"),
    st.just('{"a":true}'),
    st.just('{"a":false}'),
    st.just('{"a":null}'),
    st.just('{"a":1,"b":true,"c":null}'),
    st.just('{"k":"v"}'),
    st.just('{"k":1}'),
    st.just('{"k":[true,false,null]}'),
    st.just('[true,false,null]'),
    st.just('[{"a":true},{"b":null}]'),
    st.just('{"a":{"b":{"c":null}}}'),
)

strategy = st.one_of(
    _targeted,
    st.tuples(st.just(0)).flatmap(lambda _: _valid_top),
    st.tuples(st.just(0)).flatmap(lambda _: _valid_top),
    _top,
    _empty,
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 137,
    "reject": 213
  },
  "acceptance_rate": 0.391,
  "max_nesting_depth": 3,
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
  "novelty": 16,
  "divergences": 54,
  "divergence_examples": [
    "b'\\r[\\n{\\x00\\r}  ] \\x00'",
    "b'[\\r{ \\t} ,[  ] ,[01, [\\t\\x00], 01] ,[\\n ]\\x00]\\r'",
    "b'[\\r{ \\t} ,[  ] ,[01, [\\t\\x00], [\\t\\x00]] ,[\\n ]\\x00]\\r'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.