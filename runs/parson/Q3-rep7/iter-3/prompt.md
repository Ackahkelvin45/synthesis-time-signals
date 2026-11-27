Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json


# ---------- leaf building blocks ----------

SAFE_CHARS = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789"
    " _-.,;:!?@#$%^&*()[]{}<>/|~`'=+"
)

# Characters safe to place raw inside a JSON string (no quote, backslash, control).
safe_text = st.text(alphabet=SAFE_CHARS, min_size=0, max_size=12)

# Escapes allowed by the grammar.
simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

hex_digits = "0123456789abcdefABCDEF"

# \uXXXX escapes, including surrogates and the NUL escape \u0000.
unicode_escape = st.builds(
    lambda h: "\\u" + h,
    st.text(alphabet=hex_digits, min_size=4, max_size=4),
)

surrogate_escape = st.sampled_from([
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD83D\\uDE00",  # valid surrogate pair
    "\\uD800\\uD800",  # lone high then lone high
    "\\uDC00\\uD800",  # reversed pair
    "\\u0000",
])

# Raw control bytes (excluding NUL) that are illegal in JSON strings but
# interesting for the tokenizer. We never emit raw NUL.
raw_control = st.sampled_from([
    "\x01", "\x07", "\x08", "\x09", "\x0a", "\x0b", "\x0c", "\x0d",
    "\x1f", "\x7f",
])

string_piece = st.one_of(
    safe_text,
    simple_escapes,
    unicode_escape,
    surrogate_escape,
    raw_control,
)


@st.composite
def json_string(draw):
    pieces = draw(st.lists(string_piece, min_size=0, max_size=8))
    return '"' + "".join(pieces) + '"'


# ---------- numbers ----------

sign = st.sampled_from(["", "-"])
int_part = st.one_of(
    st.just("0"),
    st.builds(lambda d, r: d + r,
              st.sampled_from("123456789"),
              st.text(alphabet="0123456789", min_size=0, max_size=18)),
    st.text(alphabet="0123456789", min_size=1, max_size=25),  # may have leading zeros
)

frac_part = st.one_of(
    st.just(""),
    st.builds(lambda r: "." + r, st.text(alphabet="0123456789", min_size=1, max_size=18)),
    st.just("."),  # malformed: trailing dot
)

exp_part = st.one_of(
    st.just(""),
    st.builds(lambda e, s, d: e + s + d,
              st.sampled_from("eE"),
              st.sampled_from(["", "+", "-"]),
              st.text(alphabet="0123456789", min_size=1, max_size=6)),
    st.sampled_from(["e309", "e308", "e-309", "e999", "E+400", "e0001"]),
)


@st.composite
def json_number(draw):
    return draw(sign) + draw(int_part) + draw(frac_part) + draw(exp_part)


# Malformed numeric-ish fragments the parser may tolerate or reject.
malformed_number = st.sampled_from([
    "-", "-.", "+", "+1", ".5", ".", "01", "00", "-01", "1.", "1.e5",
    "1e", "1e+", "1e-", "--1", "1..2", "0x10", "Infinity", "NaN", "-Infinity",
    "1e309", "-1e309", "1e999999",
])


# ---------- recursive structure ----------

# Depth budget: concentrate near the parser's 2048 cap.
DEPTH_CAP = 2048


@st.composite
def deep_nesting(draw):
    # Choose a depth near the limit.
    depth = draw(st.sampled_from([
        DEPTH_CAP - 1, DEPTH_CAP, DEPTH_CAP + 1, DEPTH_CAP + 2,
        DEPTH_CAP // 2, DEPTH_CAP - 5, DEPTH_CAP + 10,
    ]))
    depth = max(1, depth)
    opener, closer = draw(st.sampled_from([("[", "]"), ("{", "}")]))
    if opener == "[":
        return "[" * depth + "]" * depth
    else:
        # nested objects need keys
        return "{" + '"k":' * depth + "0" + "}" * depth


def _leaf_values():
    return st.one_of(
        json_string(),
        json_number(),
        malformed_number,
        st.sampled_from(["true", "false", "null", "tru", "nul", "falsey"]),
    )


@st.composite
def _value(draw, children):
    return draw(st.one_of(
        _leaf_values(),
        st.builds(lambda o: "{" + o + "}", _pairs(children)),
        st.builds(lambda a: "[" + a + "]", _elements(children)),
    ))


@st.composite
def _pair(draw, children):
    k = draw(json_string())
    v = draw(children)
    return k + ":" + v


def _pairs(children):
    return st.one_of(
        st.just(""),
        st.builds(lambda p: p[0] + ":" + p[1],
                  st.tuples(json_string(), children)),
        st.lists(_pair(children), min_size=1, max_size=4).map(lambda ps: ",".join(ps)),
        # duplicate keys
        st.builds(
            lambda k, v1, v2: k + ":" + v1 + "," + k + ":" + v2,
            json_string(), children, children,
        ),
    )


def _elements(children):
    return st.one_of(
        st.just(""),
        st.lists(children, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
    )


def _make_value_strategy():
    return st.recursive(
        _leaf_values(),
        lambda children: st.one_of(
            st.builds(lambda o: "{" + o + "}", _pairs(children)),
            st.builds(lambda a: "[" + a + "]", _elements(children)),
        ),
        max_leaves=8,
    )


value_strategy = _make_value_strategy()


# ---------- malformed / near-valid whole documents ----------

malformed_doc = st.sampled_from([
    '{"a":1,}',       # trailing comma in obj
    '[1,2,]',         # trailing comma in arr
    '{"a" 1}',        # missing colon
    '{"a":}',         # missing value
    '{:1}',           # missing key
    '["a",]',
    '[,]',
    '{"a":1 "b":2}',  # missing comma
    '"unterminated',
    '{"a":"unterminated}',
    "'single'",
    '{"a":1',
    '[1,2',
    '}',
    ']',
    ':',
    ',',
    '',
    '   ',
    '\t\n\r ',
    'truefalse',
    'nullnull',
    '1abc',
    '1 garbage',
    '[]xyz',
    '{}trailing',
    '{"a":1}{"b":2}',
    '[[]]extra',
    '"\\uD800"',
    '"\\uDC00"',
    '"\\uD83D\\uDE00"',
    '"\\u0000"',
    '"\\uZZZZ"',
    '"\\x41"',
    '"a\x00b"'.replace("\x00", ""),  # never raw NUL
    '{"k":0,"k":1}',
    '[1e309]',
    '{"a":1e309}',
    '-',
    '-.',
    '+1',
    '.5',
    '01',
])


# ---------- combine ----------

@st.composite
def json_doc(draw):
    choice = draw(st.integers(min_value=0, max_value=9))
    if choice == 0:
        return draw(malformed_doc)
    if choice == 1:
        return draw(deep_nesting())
    base = draw(value_strategy)
    # sometimes add trailing content (accepted by parser)
    if draw(st.integers(min_value=0, max_value=3)) == 0:
        base += draw(st.sampled_from(["", " ", "x", "junk", "[]", "{}", "1"]))
    return base


# ---------- round-trip / serialize / copy / equals / validate targets ----------

# These exercise the serializer, deep-copy, equality, and validate paths,
# which the previous run left at 0% branch coverage. The strategy just emits
# valid JSON text (the harness feeds it into the other API functions).

_roundtrip_string = st.one_of(
    st.just('""'),
    st.just('"plain"'),
    st.just('"with space"'),
    st.just('"quote\\"inside"'),
    st.just('"back\\\\slash"'),
    st.just('"\\u0000"'),
    st.just('"\\uD83D\\uDE00"'),
    st.just('"\\n\\t\\r\\b\\f"'),
    json_string(),
)

_roundtrip_number = st.one_of(
    st.just("0"),
    st.just("-0"),
    st.just("1"),
    st.just("-1"),
    st.just("123456789012345678"),
    st.just("1.5"),
    st.just("-1.5e10"),
    st.just("1E-10"),
    json_number(),
)

_roundtrip_scalar = st.one_of(
    _roundtrip_string,
    _roundtrip_number,
    st.sampled_from(["true", "false", "null"]),
)


@st.composite
def roundtrip_doc(draw):
    # Build a well-formed JSON value, suitable for json_parse -> serialize /
    # deep_copy / equals / validate round-trips.
    return draw(st.recursive(
        _roundtrip_scalar,
        lambda children: st.one_of(
            st.builds(
                lambda xs: "[" + ",".join(xs) + "]",
                st.lists(children, min_size=0, max_size=5),
            ),
            st.builds(
                lambda ps: "{" + ",".join(ps) + "}",
                st.lists(
                    st.builds(lambda k, v: k + ":" + v,
                              _roundtrip_string, children),
                    min_size=0, max_size=5,
                ),
            ),
        ),
        max_leaves=12,
    ))


# Documents designed to stress validate: valid, empty containers, whitespace
# padding, and a few near-valid-but-rejectable variants.
_validate_doc = st.one_of(
    roundtrip_doc(),
    st.sampled_from([
        "{}", "[]", "null", "true", "false", "0", '""',
        '  {"a" : 1}  ',
        '\n\t[1, 2, 3]\r\n',
        '{"nested":{"a":[1,2,{"b":null}]}}',
        '{"":""}',
        '[{},[],"",0,false,null]',
    ]),
)


strategy = st.one_of(
    json_doc(),
    value_strategy,
    deep_nesting(),
    malformed_doc,
    roundtrip_doc(),
    _validate_doc,
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 73.37,
  "region_coverage_pct": 84.58,
  "least_covered_functions": [
    "json_serialize_string (0% of branches)",
    "json_serialize_to_buffer_r (0% of branches)",
    "json_value_deep_copy (0% of branches)",
    "json_value_equals (0% of branches)",
    "json_validate (0% of branches)"
  ]
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.