Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")
_hex4 = st.tuples(_hex, _hex, _hex, _hex).map(lambda t: "".join(t))

# escape sequences valid in JSON strings
_esc_simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_esc_unicode = _hex4.map(lambda h: "\\u" + h)
_esc_unicode_interesting = st.sampled_from([
    "\\u0000", "\\u0001", "\\u001f", "\\u007f",
    "\\ud800", "\\udfff", "\\ud800\\udc00", "\\udbff\\udfff",
    "\\uD834\\uDD1E", "\\uFFFF", "\\uFFFE", "\\u00e9",
])
_esc = st.one_of(_esc_simple, _esc_unicode, _esc_unicode_interesting)

# safe code points: anything except " \ and control chars 0x00-0x1F
_safecp = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                        '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_string_piece = st.one_of(_esc, _safecp)
_string_body = st.lists(_string_piece, max_size=8).map("".join)

def _q(s):
    return '"' + s + '"'

_string = _string_body.map(_q)

# ---------- numbers ----------

_digit = st.integers(min_value=0, max_value=9).map(str)
_nonzero = st.integers(min_value=1, max_value=9).map(str)

def _int_str():
    return st.one_of(
        st.just("0"),
        st.tuples(_nonzero, st.lists(_digit, max_size=8).map("".join)).map(lambda t: t[0] + t[1]),
    )

def _frac_str():
    return st.tuples(st.just("."), st.lists(_digit, min_size=1, max_size=8).map("".join)).map(
        lambda t: t[0] + t[1]
    )

def _exp_str():
    return st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.lists(_digit, min_size=1, max_size=4).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])

_number_normal = st.tuples(
    st.sampled_from(["", "-"]),
    _int_str(),
    st.one_of(st.none(), _frac_str()),
    st.one_of(st.none(), _exp_str()),
).map(lambda t: t[0] + t[1] + (t[2] or "") + (t[3] or ""))

# extreme magnitudes / exponents (overflow -> rejected, but interesting)
_number_extreme = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-309", "1e-400", "1E+999", "1e0000000000000000001",
    "9" * 400, "-" + "9" * 400, "0." + "0" * 400 + "1",
    "1.7976931348623157e308", "1.7976931348623159e308",
    "2.2250738585072014e-308", "5e-324", "1e-324",
    "1234567890123456789012345678901234567890",
    "-0", "-0.0", "0e0", "0E-0", "1e01", "1E+01",
])

# near-valid / lenient numbers (leading +, .5, 1., lone -, etc.)
_number_malformed = st.sampled_from([
    "-", "+", "+1", ".5", "-.5", "1.", "01", "00", "-01", "+.5",
    "-", "-.", "1e", "1e+", "1e-", "1..2", "1.2.3", "--1", "1e1e1",
    ".", "+.", "1e309abc", "0x10", "NaN", "Infinity", "-Infinity",
])

_number = st.one_of(
    _number_normal, _number_extreme, _number_malformed,
    st.one_of(_number_normal, _number_extreme),
)

# ---------- whitespace ----------

_ws = st.sampled_from(["", "", "", " ", "\t", "\n", "\r", " \n\t ", "\r\n"])

# ---------- recursive value ----------

_leaf = st.one_of(
    _string,
    _number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

def _obj_from_pairs(pairs):
    return "{" + ",".join(pairs) + "}"

def _arr_from_vals(vals):
    return "[" + ",".join(vals) + "]"

def _pair(value_str):
    # pair: STRING ':' value
    key = _string
    return st.tuples(key, _ws, st.just(":"), _ws, st.just(value_str)).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

# Build the recursive strategy using st.recursive over strings.
# We use a composite to keep recursion structured.

@st.composite
def _value(draw, depth):
    # depth here is "budget"; leaf or recurse
    if depth <= 0:
        return draw(_leaf)
    choice = draw(st.integers(min_value=0, max_value=3))
    if choice == 0:
        return draw(_leaf)
    elif choice == 1:
        # array
        n = draw(st.integers(min_value=0, max_value=4))
        vals = [draw(_value(depth - 1)) for _ in range(n)]
        return _arr_from_vals(vals)
    elif choice == 2:
        # object
        n = draw(st.integers(min_value=0, max_value=4))
        pairs = []
        for _ in range(n):
            k = draw(_string)
            v = draw(_value(depth - 1))
            pairs.append(k + draw(_ws) + ":" + draw(_ws) + v)
        return _obj_from_pairs(pairs)
    else:
        # duplicate-key object (expect rejection) or empty
        if draw(st.booleans()):
            return "{}"
        k = draw(_string)
        v1 = draw(_value(depth - 1))
        v2 = draw(_value(depth - 1))
        return "{" + k + ":" + v1 + "," + k + ":" + v2 + "}"

_value_strategy = _value(3)

# ---------- deep nesting near the 2048 cap ----------

def _deep(depth, opener, closer, inner):
    # build nested arrays/objects to a given depth
    return opener * depth + inner + closer * depth

_deep_depth = st.one_of(
    st.integers(min_value=1, max_value=16),
    st.integers(min_value=2000, max_value=2050),
    st.integers(min_value=2048, max_value=2048),
    st.integers(min_value=2049, max_value=2100),
    st.sampled_from([2047, 2048, 2049, 2050, 4096]),
)

_deep_input = st.tuples(
    _deep_depth,
    st.sampled_from([
        ("[", "]", "0"),
        ("[", "]", '""'),
        ("{", "}", '"k":0'),
        ("[", "]", "[]"),
        ("{", "}", "{}"),
    ]),
).map(lambda t: _deep(t[0], t[1][0], t[1][1], t[1][2]))

# ---------- near-valid malformed ----------

_malformed = st.sampled_from([
    # double commas / trailing commas
    "[,]", "[1,,2]", "[1,]", "[,1]", "[1,2,]", '{"a":1,}', '{"a":1,,}',
    '{,}', '{"a":1,"b":2,}',
    # missing colons
    '{"a" 1}', '{"a"}', '{"a":}', '{"a"::1}', '{:1}', '{"a":1 "b":2}',
    # unterminated strings
    '"abc', '{"a": "b', '["x', '"', '{"a":"b}',
    # leading + / .5 / 01
    "+1", ".5", "01", "-.5", "1.", "+.5", "-", "-.",
    # brackets mismatched
    "[}", "{]", "[[[]]", "{{}}", "[1,2", '{"a":1', "]",
    # trailing content (accepted by parser)
    "1abc", "1 garbage", "[]xyz", "trueXYZ", "null!", '{}extra',
    # stray colons/commas
    ":", ",", "::", ",,", "[] ,", "{} :",
    # nested malformed
    '[{"a":}]', '{"a":[1,]}', '[{},{]',
    # whitespace weirdness
    "  [ 1 , 2 ]  ", "\n{\n}\n", "\t[]\t",
    # empty / whitespace-only
    "", " ", "\n\t\r", "   ",
])

# ---------- top-level assembly ----------

_top = st.one_of(
    _value_strategy,
    _deep_input,
    _malformed,
    # empty containers
    st.just("{}"),
    st.just("[]"),
    st.just(" {} "),
    st.just(" [] "),
    # trailing content after a complete value (accepted)
    st.tuples(_value_strategy, st.sampled_from(["x", " garbage", "}]", "\nnull"])).map(
        lambda t: t[0] + t[1]
    ),
    # leading whitespace
    st.tuples(_ws, _value_strategy, _ws).map(lambda t: t[0] + t[1] + t[2]),
)

# ---------- divergence-targeted: duplicate keys, deep nesting, empty keys ----------

# Duplicate-key objects of varying shapes (parser diverges on these)
_dup_key = st.one_of(
    st.just('{"":""}'),
    st.just('{"":0,"":0}'),
    st.just('{"a":1,"a":2}'),
    st.just('{"a":1,"a":2,"a":3}'),
    st.just('{"k":null,"k":null}'),
    st.just('{"k":[],"k":[]}'),
    st.just('{"k":{},"k":{}}'),
    st.tuples(
        _string,
        _value(2),
        _value(2),
    ).map(lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[2] + "}"),
    st.tuples(
        _string,
        _value(2),
        _value(2),
        _value(2),
    ).map(lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[2] + "," + t[0] + ":" + t[3] + "}"),
)

# Deep nesting with the exact cap boundary and just over
_cap = 2048
_deep_cap = st.one_of(
    st.tuples(
        st.sampled_from([_cap - 1, _cap, _cap + 1, _cap + 2]),
        st.sampled_from([
            ("[", "]", "0"),
            ("[", "]", '""'),
            ("{", "}", '"k":0'),
            ("[", "]", "[]"),
            ("{", "}", "{}"),
            ("[", "]", '"x"'),
        ]),
    ).map(lambda t: _deep(t[0], t[1][0], t[1][1], t[1][2])),
    # deep nesting with a value inside that itself nests slightly
    st.tuples(
        st.sampled_from([_cap - 2, _cap - 1, _cap, _cap + 1]),
        st.sampled_from(["[", "{"]),
    ).map(lambda t: (
        t[1] * t[0] + ("[]" if t[1] == "[" else "{}") + (("]" if t[1] == "[" else "}") * t[0])
    )),
)

# Empty-key objects (parser diverges on {"":"","":""})
_empty_key_obj = st.tuples(
    st.lists(
        st.tuples(_value(1)).map(lambda t: '""' + ":" + t[0]),
        min_size=1, max_size=4,
    ),
).map(lambda t: "{" + ",".join(t[0]) + "}")

# ---------- acceptance-weighted top-level ----------

# Bias toward valid-ish inputs to raise acceptance rate above 0.42
_valid_biased = st.one_of(
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _deep_input,
    st.just("{}"),
    st.just("[]"),
    st.just("0"),
    st.just('""'),
    st.just("true"),
    st.just("false"),
    st.just("null"),
    st.tuples(_ws, _value_strategy, _ws).map(lambda t: t[0] + t[1] + t[2]),
)

# ---------- improved: bias toward acceptance while keeping divergence/cap coverage ----------

# Increase weight on valid values (acceptance was too low at 0.234).
_valid_heavy = st.one_of(
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _valid_biased,
    _valid_biased,
)

# Keep a smaller but non-trivial slice of malformed / divergence / cap inputs.
_invalid_light = st.one_of(
    _malformed,
    _malformed,
    _dup_key,
    _deep_cap,
    _empty_key_obj,
)

# ---------- improved: raise acceptance rate (was 0.191) ----------

# Strongly bias toward well-formed values. Most draws should parse cleanly.
_valid_dominant = st.one_of(
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _value_strategy,
    _valid_biased,
)

# Small but meaningful slice of malformed / divergence / cap inputs.
_edge = st.one_of(
    _malformed,
    _dup_key,
    _deep_cap,
    _empty_key_obj,
)

strategy = st.one_of(
    _valid_dominant,
    _valid_dominant,
    _valid_dominant,
    _valid_dominant,
    _valid_dominant,
    _edge,
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 78,
    "reject": 272
  },
  "acceptance_rate": 0.223,
  "max_nesting_depth": 2086,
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
  "cap_distance_mass": 0.179,
  "novelty": 23,
  "divergences": 135,
  "divergence_examples": [
    "b'{\"\":\"\",\"\":\"\"}'",
    "b'{\"\":0,\"\":0}'",
    "b'1abc'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.