Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- basic leaves ----------

_hex = "0123456789abcdefABCDEF"

def _num_strategy():
    # valid-ish numbers, plus deviations the parser accepts
    int_part = st.one_of(
        st.just("0"),
        st.from_regex(r"[1-9][0-9]{0,5}", fullmatch=True),
        st.from_regex(r"0[0-9]{1,5}", fullmatch=True),  # leading zeros (accepted)
    )
    frac = st.one_of(
        st.nothing(),
        st.from_regex(r"\.[0-9]{1,6}", fullmatch=True),
        st.just("."),  # trailing dot (accepted)
    )
    exp = st.one_of(
        st.nothing(),
        st.from_regex(r"[Ee][+-]?[0-9]{1,4}", fullmatch=True),
        st.sampled_from(["e309", "e-309", "E308", "e999", "e+308", "e-999"]),
    )
    sign = st.one_of(st.nothing(), st.just("-"))
    core = st.tuples(sign, int_part, frac, exp).map(lambda t: "".join(t))
    extras = st.sampled_from([
        "1e309", "-1e309", "1e999999", "0x10", "0xDEADBEEF", "1.", "-0",
        "123456789012345678901234567890", "-1.7976931348623157e308",
        "1e-400", "0.0", "-0.0",
    ])
    return st.one_of(core, extras)

def _unicode_escape():
    # \uXXXX including surrogate halves and lone surrogates (parser rejects lone,
    # but we want coverage of the decoder)
    four = st.tuples(*[st.sampled_from(_hex)] * 4).map(lambda t: "".join(t))
    surrogate = st.sampled_from([
        "d800", "dbff", "dc00", "dfff", "D800", "DC00", "d83d", "de00",
    ])
    pair = st.tuples(surrogate, st.sampled_from(["d800", "dc00", "dbff", "dfff"])) \
             .map(lambda t: "\\u" + t[0] + "\\u" + t[1])
    return st.one_of(four.map(lambda h: "\\u" + h), pair)

def _string_body_char():
    return st.one_of(
        st.sampled_from(list('abcXYZ 0123_-./~!@#$%^&*()[]{}<>?;:')),
        st.just('"').map(lambda c: '\\"'),
        st.just("\\\\"),
        st.sampled_from(["\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
        st.just("\x00"),          # raw NUL inside string (accepted)
        st.just("\t"),
        st.just("\n"),
        st.just("\x01"),
        st.just("\x1f"),
        st.just("\x7f"),
        st.sampled_from(["é", "ü", "€", "𝄞", "\u00a0", "\u2028"]),
        _unicode_escape(),
    )

def _string_strategy():
    body = st.lists(_string_body_char(), min_size=0, max_size=12).map("".join)
    return body.map(lambda b: '"' + b + '"')

# ---------- recursive values ----------

def _leaf():
    return st.one_of(
        _num_strategy(),
        _string_strategy(),
        st.sampled_from(["true", "false", "null"]),
    )

_bom = st.one_of(st.nothing(), st.just("\ufeff"))

def _pair(key_st, val_st):
    return st.tuples(key_st, st.just(":"), val_st).map(lambda t: t[0] + t[1] + t[2])

def _make_value(depth_budget):
    # depth_budget controls recursive depth; used to bias near the 1000 limit
    return st.recursive(
        _leaf(),
        lambda children: st.one_of(
            st.lists(children, min_size=0, max_size=4)
              .map(lambda xs: "[" + ",".join(xs) + "]"),
            st.lists(_pair(_string_strategy(), children), min_size=0, max_size=4)
              .map(lambda ps: "{" + ",".join(ps) + "}"),
        ),
        max_leaves=8,
    )

_base_value = _make_value(None)

# ---------- explicit deep nesting near the limit ----------

def _depth_strategy():
    # depths clustered near 1000
    return st.sampled_from([
        0, 1, 2, 5, 100, 500, 990, 998, 999, 1000, 1001, 1002, 1010, 1100,
    ])

def _deep(depth):
    # build a deeply nested array or object string
    return st.tuples(
        st.sampled_from(["[", "{"]),
        st.just(depth),
    ).map(lambda t: (t[0], t[1]))

def _deep_value():
    def build(kind, depth):
        if kind == "[":
            return "[" * depth + "]" * depth
        else:
            return '{"a":' * depth + "0" + "}" * depth

    return st.tuples(st.sampled_from(["[", "{"]), _depth_strategy()).map(
        lambda t: build(t[0], t[1])
    )

# ---------- malformed / near-valid inputs ----------

_malformed = st.sampled_from([
    "",                       # empty input (rejected)
    "   ",
    "[1,]",                   # trailing comma
    '{"a":1,}',               # trailing comma in object
    "[,]",                    # double comma
    "[1,,2]",
    '{"a" 1}',                # missing colon
    '{"a":}',                 # missing value
    "{a:1}",                  # unquoted key
    "'a'",                    # single quotes
    '"unterminated',          # unterminated string
    '"abc',                   
    "-",                      # lone minus (rejected)
    "+1",                     # leading plus (rejected)
    ".5",                     # bare dot (rejected)
    "NaN",                    # rejected
    "Infinity",               # rejected
    "-Infinity",
    '{"a":1',
    "[1,2",
    "tru",
    "fals",
    "nul",
    '[1 2]',
    '{"a":1 "b":2}',
    '"\\ud800"',              # lone surrogate (rejected)
    '"\\uZZZZ"',              # invalid hex escape
    '"\\x41"',                # invalid escape
    "01",                     # leading zero (accepted)
    "1.",                     # trailing dot (accepted)
    "0x10",                   # hex (accepted)
    "1abc",                   # trailing content (accepted)
    "1 2",                    # two top-level values (accepted)
    "\x00",                   # raw NUL
    '"\x00"',                 # NUL inside string (accepted)
    '{"a":1}\x00',
    "\ufeff1",                # BOM + value (accepted)
    "\ufeff[1,2,3]",
    "[" * 1001 + "]" * 1001,  # too deep (rejected)
])

# ---------- combining ----------

def _with_trailing(v):
    return st.tuples(v, st.sampled_from(["", "\x00", "abc", " 1 2", "\n"])).map(
        lambda t: t[0] + t[1]
    )

def _with_leading_bom(v):
    return st.tuples(_bom, v).map(lambda t: t[0] + t[1])

# Deep-but-accepted nesting: depth near/at the cap (1000) with valid content,
# plus deep nesting with trailing garbage to exercise cap-boundary handling.
def _deep_valid_with_trailer():
    return st.tuples(_deep_value(), st.sampled_from(["", "\x00", "abc", " 1 2"])).map(
        lambda t: t[0] + t[1]
    )

def _deep_mixed():
    # alternating array/object nesting near the cap
    depth = st.sampled_from([998, 999, 1000, 1001])
    return depth.map(lambda d: "[" * d + "0" + "]" * d)

# ---------- cap-boundary generators (targeted) ----------

def _cap_boundary():
    # Generate nesting at/around the depth cap with varied leaf content and
    # mixed array/object framing to probe off-by-one behavior at the boundary.
    depth = st.sampled_from([997, 998, 999, 1000, 1001, 1002])
    kind = st.sampled_from(["arr", "obj", "mixed"])
    leaf = st.one_of(
        st.just("0"),
        st.just("null"),
        st.just("true"),
        st.just('"x"'),
        st.just("[]"),
        st.just("{}"),
    )

    def build(kind, depth, leaf):
        if kind == "arr":
            return "[" * depth + leaf + "]" * depth
        if kind == "obj":
            return '{"a":' * depth + leaf + "}" * depth
        # mixed: alternate array/object openers, close in reverse
        opens = []
        closes = []
        for i in range(depth):
            if i % 2 == 0:
                opens.append("[")
                closes.append("]")
            else:
                opens.append('{"a":')
                closes.append("}")
        return "".join(opens) + leaf + "".join(reversed(closes))

    return st.tuples(kind, depth, leaf).map(lambda t: build(t[0], t[1], t[2]))

def _cap_boundary_with_trailer():
    return st.tuples(
        _cap_boundary(),
        st.sampled_from(["", "\x00", "abc", " 1 2", "\n", "1"]),
    ).map(lambda t: t[0] + t[1])

# ---------- top-level valid document generator ----------

def _valid_document():
    # Small, fully valid documents to keep acceptance rate healthy and exercise
    # the full grammar (all productions) at modest depth.
    return st.recursive(
        st.one_of(
            _num_strategy(),
            _string_strategy(),
            st.sampled_from(["true", "false", "null"]),
        ),
        lambda children: st.one_of(
            st.lists(children, min_size=0, max_size=5)
              .map(lambda xs: "[" + ",".join(xs) + "]"),
            st.lists(
                st.tuples(_string_strategy(), st.just(":"), children),
                min_size=0, max_size=5,
            ).map(lambda ps: "{" + ",".join("".join(p) for p in ps) + "}"),
        ),
        max_leaves=10,
    )

_top = st.one_of(
    _with_leading_bom(_base_value),
    _base_value,
    _valid_document(),
    _deep_value(),
    _deep_valid_with_trailer(),
    _deep_mixed(),
    _cap_boundary(),
    _cap_boundary_with_trailer(),
    _malformed,
    _with_trailing(_base_value),
    _with_trailing(_deep_value()),
)

strategy = _top
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 208,
    "reject": 142
  },
  "acceptance_rate": 0.594,
  "max_nesting_depth": 1100,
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
  "novelty": 27,
  "divergences": 144,
  "divergence_examples": [
    "b'\\xef\\xbb\\xbf-0.0E0'",
    "b'[] 1 2'",
    "b'{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":{\"a\":'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.