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

# ---------- improved: mutation-based fuzzing of valid values ----------
# Take a valid value and apply 1-3 small structural mutations to hit
# error-handling branches (truncation, deletion, duplication, substitution).

_MUTATION_CHARS = "[]{},:\"\\ \t\n\r0123456789.eE+-truefalsn"

def _mutate(s):
    # deterministic-but-varied mutations driven by the drawn string itself
    if not s:
        return s
    out = s
    seed = sum(ord(c) for c in s)
    kind = seed % 6
    if kind == 0 and len(out) > 1:
        # delete a char
        i = seed % len(out)
        out = out[:i] + out[i + 1:]
    elif kind == 1:
        # duplicate a char
        i = seed % len(out)
        out = out[:i] + out[i] + out[i:]
    elif kind == 2:
        # truncate
        i = seed % len(out)
        out = out[:i]
    elif kind == 3:
        # insert a structural char
        i = seed % (len(out) + 1)
        c = _MUTATION_CHARS[seed % len(_MUTATION_CHARS)]
        out = out[:i] + c + out[i:]
    elif kind == 4:
        # substitute a structural char
        i = seed % len(out)
        c = _MUTATION_CHARS[seed % len(_MUTATION_CHARS)]
        out = out[:i] + c + out[i + 1:]
    else:
        # drop last char
        out = out[:-1]
    return out

_mutated = _value_strategy.map(_mutate).map(_mutate)

# ---------- improved: token-level splicing / boundary fuzzing ----------
# Splice multiple valid tokens together at structural boundaries to reach
# parser states that single-token mutations miss (e.g. adjacent values,
# interleaved containers, mismatched delimiters around real content).

_tok = st.one_of(
    _string,
    _number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
    st.just("{"),
    st.just("}"),
    st.just("["),
    st.just("]"),
    st.just(","),
    st.just(":"),
    st.just(""),
    st.just(" "),
    st.just("\n"),
)

_spliced = st.lists(_tok, min_size=1, max_size=10).map("".join)

# wrap a valid value with mismatched or partial delimiters around it
_wrapped_partial = st.tuples(
    st.sampled_from(["", "[", "{", "[{", "[[", "{{", "[{["]),
    _value_strategy,
    st.sampled_from(["", "]", "}", "]}", "]]", "}}", "]}]"]),
).map(lambda t: t[0] + t[1] + t[2])

# concatenation of two values (often rejected, hits "trailing content" paths)
_two_values = st.tuples(_value_strategy, _value_strategy).map(lambda t: t[0] + t[1])

# value with a colon/comma injected at a random structural position
def _inject_sep(s):
    if not s:
        return s
    seed = sum(ord(c) for c in s)
    i = seed % (len(s) + 1)
    c = ",:"[seed % 2]
    return s[:i] + c + s[i:]

_injected = _value_strategy.map(_inject_sep)

# ---------- improved: numeric boundary stress ----------
# Focus on the float/int boundary paths the parser likely branches on.

_num_boundary = st.sampled_from([
    "2147483647", "2147483648", "-2147483648", "-2147483649",
    "4294967295", "4294967296", "9223372036854775807",
    "9223372036854775808", "-9223372036854775808", "-9223372036854775809",
    "18446744073709551615", "18446744073709551616",
    "1e-308", "1e-323", "1e-324", "2.2250738585072014e-308",
    "1.7976931348623157e308", "1.7976931348623158e308",
    "0.0", "-0.0", "0e-0", "0e+0",
    "1.0000000000000001", "0.9999999999999999",
    "1e2147483647", "1e-2147483648", "1e99999999999999999999",
])

# ---------- improved: string boundary stress ----------
# Long strings, many escapes, and surrogate-pair edge cases.

_str_long = st.integers(min_value=1, max_value=64).flatmap(
    lambda n: st.lists(_string_piece, min_size=n, max_size=n).map("".join)
).map(_q)

_str_escapes = st.lists(_esc, min_size=1, max_size=16).map("".join).map(_q)

_str_surrogates = st.sampled_from([
    '"\\ud800"', '"\\udc00"', '"\\ud800\\ud800"', '"\\udc00\\ud800"',
    '"\\ud800\\u0041"', '"\\ud800x"', '"\\ud83d\\ude00"',
    '"\\u0000"', '"\\u0000\\u0000"', '"a\\u0000b"',
])

# ---------- improved: key/value structural fuzz ----------
# Objects with odd keys, missing values, and unusual separators.

_obj_fuzz = st.tuples(
    st.lists(
        st.tuples(
            st.one_of(_string, st.just('""'), st.just('"\\u0000"')),
            st.sampled_from([":", "::", "", " : "]),
            st.one_of(_leaf, st.just(""), _value_strategy),
        ),
        max_size=5,
    ),
    st.sampled_from([",", ",,", " , ", ""]),
    st.sampled_from(["{", "{ ", " {"]),
    st.sampled_from(["}", " }", "} "]),
).map(lambda t: t[2] + t[1].join(k + s + v for (k, s, v) in t[0]) + t[3])

_arr_fuzz = st.tuples(
    st.lists(st.one_of(_leaf, st.just(""), _value_strategy), max_size=6),
    st.sampled_from([",", ",,", " , ", ""]),
).map(lambda t: "[" + t[1].join(t[0]) + "]")

# ---------- improved: literal/number token boundary stress ----------
# Target the lexer branches for partial keywords and number prefixes.

_literal_boundary = st.sampled_from([
    "t", "tr", "tru", "true", "truex", "true1",
    "f", "fa", "fal", "fals", "false", "falsey",
    "n", "nu", "nul", "null", "nullx", "nulll",
    "truE", "True", "FALSE", "Null", "nUll",
    "-true", "0true", "1null",
])

# ---------- improved: structural partial-prefix stress ----------
# Valid value with a single structural character removed from the middle,
# targeting the specific state that fails to advance.

def _drop_one_structural(s):
    if not s:
        return s
    positions = [i for i, c in enumerate(s) if c in "[]{},:"]
    if not positions:
        return s
    seed = sum(ord(c) for c in s)
    i = positions[seed % len(positions)]
    return s[:i] + s[i + 1:]

_dropped_structural = _value_strategy.map(_drop_one_structural)

# ---------- improved: top-level assembly ----------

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
    # new coverage-oriented pieces
    _spliced,
    _wrapped_partial,
    _two_values,
    _injected,
    _num_boundary,
    _str_long,
    _str_escapes,
    _str_surrogates,
    _obj_fuzz,
    _arr_fuzz,
    _literal_boundary,
    _dropped_structural,
)

_mutated = _value_strategy.map(_mutate).map(_mutate)

strategy = st.one_of(_top, _mutated)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 75.0,
  "region_coverage_pct": 86.26
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.