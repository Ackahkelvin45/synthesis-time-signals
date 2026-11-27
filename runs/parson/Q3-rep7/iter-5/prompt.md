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


# ---------- richer valid documents for serialize / copy / equals / validate ----------
# The previous run left json_serialize_string, json_serialize_to_buffer_r,
# json_value_deep_copy, json_value_equals, and json_validate at 0% branch
# coverage. Those functions only get exercised when the harness successfully
# parses a document and then walks the resulting tree. To hit their internal
# branches we need *valid* JSON that stresses:
#   * every string escape form (serialize_string branch per escape char)
#   * long strings (buffer growth / chunking loops in serialize_to_buffer_r)
#   * deeply-but-legally nested containers (recursion in copy/equals/serialize)
#   * mixed-type arrays / objects (equals type-mismatch branches)
#   * empty vs non-empty containers (equals length branches)

# Strings that exercise every escape arm of json_serialize_string.
_serialize_string = st.one_of(
    st.just('"\\""'),
    st.just('"\\\\"'),
    st.just('"\\/"'),
    st.just('"\\b"'),
    st.just('"\\f"'),
    st.just('"\\n"'),
    st.just('"\\r"'),
    st.just('"\\t"'),
    st.just('"\\u0000"'),
    st.just('"\\u001f"'),
    st.just('"\\u007f"'),
    st.just('"\\u00e9"'),
    st.just('"\\u20ac"'),
    st.just('"\\uD83D\\uDE00"'),
    st.just('"\\uD800"'),
    st.just('"\\uDC00"'),
    # long strings to drive buffer-growth / chunk loops
    st.builds(lambda s: '"' + s + '"',
              st.text(alphabet=SAFE_CHARS, min_size=64, max_size=4096)),
    st.builds(lambda s: '"' + s + '"',
              st.text(alphabet=SAFE_CHARS, min_size=1, max_size=8)),
    json_string(),
)

_serialize_number = st.one_of(
    st.just("0"),
    st.just("-0"),
    st.just("0.0"),
    st.just("-0.0"),
    st.just("1e0"),
    st.just("1E+10"),
    st.just("-1.5e-10"),
    st.just("2147483647"),
    st.just("-2147483648"),
    st.just("9223372036854775807"),
    st.just("-9223372036854775808"),
    st.just("1.7976931348623157e308"),
    st.just("5e-324"),
    json_number(),
)

_serialize_scalar = st.one_of(
    _serialize_string,
    _serialize_number,
    st.sampled_from(["true", "false", "null"]),
)


@st.composite
def _valid_nested(draw):
    # Valid, possibly deeply nested JSON. Depth is chosen from a spread that
    # includes values that exercise recursion in copy/equals/serialize but
    # stays within the parser's 2048 limit.
    depth = draw(st.sampled_from([1, 2, 3, 5, 8, 16, 64, 256, 1000, 2047]))
    kind = draw(st.sampled_from(["array", "object", "mixed"]))
    if kind == "array":
        return "[" * depth + "0" + "]" * depth
    if kind == "object":
        return "{" + '"k":' * depth + "0" + "}" * depth
    # mixed: alternate [ and {
    opens = []
    closes = []
    for i in range(depth):
        if i % 2 == 0:
            opens.append("[")
            closes.append("]")
        else:
            opens.append('{"k":')
            closes.append("}")
    return "".join(opens) + "0" + "".join(reversed(closes))


@st.composite
def _valid_doc(draw):
    # A valid document that exercises serialize / copy / equals / validate.
    choice = draw(st.integers(min_value=0, max_value=6))
    if choice == 0:
        return draw(_serialize_scalar)
    if choice == 1:
        return draw(_valid_nested())
    if choice == 2:
        # empty containers and whitespace padding
        return draw(st.sampled_from([
            "{}", "[]", "  {}  ", "\n[]\t", ' { "a" : [ ] } ',
            '{"a":{}}', '[[],[[]]]', '{"a":{"b":{"c":[]}}}',
        ]))
    if choice == 3:
        # arrays of mixed types (equals type-mismatch branches)
        return draw(st.builds(
            lambda xs: "[" + ",".join(xs) + "]",
            st.lists(_serialize_scalar, min_size=1, max_size=8),
        ))
    if choice == 4:
        # objects with varied keys/values (equals key-match branches)
        return draw(st.builds(
            lambda ps: "{" + ",".join(ps) + "}",
            st.lists(
                st.builds(lambda k, v: k + ":" + v,
                          _serialize_string, _serialize_scalar),
                min_size=1, max_size=8,
            ),
        ))
    if choice == 5:
        # nested valid structure with mixed leaves
        return draw(st.recursive(
            _serialize_scalar,
            lambda children: st.one_of(
                st.builds(lambda xs: "[" + ",".join(xs) + "]",
                          st.lists(children, min_size=0, max_size=6)),
                st.builds(lambda ps: "{" + ",".join(ps) + "}",
                          st.lists(
                              st.builds(lambda k, v: k + ":" + v,
                                        _serialize_string, children),
                              min_size=0, max_size=6,
                          )),
            ),
            max_leaves=20,
        ))
    # choice == 6: long string payloads inside a container
    return draw(st.builds(
        lambda s: '{"big":"' + s + '","arr":["' + s + '"]}',
        st.text(alphabet=SAFE_CHARS, min_size=256, max_size=8192),
    ))


# ---------- targeted valid-only documents ----------
# The five least-covered functions are only reached after a *successful*
# parse followed by a walk of the tree. Previously they were at 0% because
# the harness almost always fed the parser malformed input (json_doc and
# malformed_doc dominate the mixture). Bias the mixture heavily toward
# well-formed documents that exercise serialize/copy/equals/validate.

@st.composite
def _valid_biased_doc(draw):
    # Always valid JSON, chosen to hit specific internal branches.
    kind = draw(st.integers(min_value=0, max_value=9))
    if kind == 0:
        # every escape form in a single string (serialize_string arms)
        return draw(st.sampled_from([
            '"\\"\\\\\\/\\b\\f\\n\\r\\t"',
            '"\\u0000\\u001f\\u007f\\u00e9\\u20ac"',
            '"\\uD83D\\uDE00"',
            '"\\uD800"',
            '"\\uDC00"',
            '"plain ascii"',
            '""',
        ]))
    if kind == 1:
        # long strings to drive buffer growth / chunk loops
        return draw(st.builds(
            lambda s: '"' + s + '"',
            st.text(alphabet=SAFE_CHARS, min_size=1024, max_size=16384),
        ))
    if kind == 2:
        # deep-but-valid nesting (recursion in copy/equals/serialize)
        return draw(_valid_nested())
    if kind == 3:
        # arrays of mixed types (equals type-mismatch)
        return draw(st.builds(
            lambda xs: "[" + ",".join(xs) + "]",
            st.lists(_serialize_scalar, min_size=2, max_size=10),
        ))
    if kind == 4:
        # objects with varied keys/values (equals key-match / value-match)
        return draw(st.builds(
            lambda ps: "{" + ",".join(ps) + "}",
            st.lists(
                st.builds(lambda k, v: k + ":" + v,
                          _serialize_string, _serialize_scalar),
                min_size=2, max_size=10,
            ),
        ))
    if kind == 5:
        # empty vs non-empty containers (equals length branches)
        return draw(st.sampled_from([
            "[]", "{}", "[[]]", "[{}]", '{"a":[]}', '{"a":{}}',
            '[[],{},[[]],{"a":{}}]',
            '{"a":[],"b":{},"c":[{}]}',
        ]))
    if kind == 6:
        # whitespace padding around valid docs (validate path)
        return draw(st.builds(
            lambda ws, doc: ws + doc + ws,
            st.text(alphabet=" \t\n\r", min_size=0, max_size=6),
            roundtrip_doc(),
        ))
    if kind == 7:
        # big mixed container with long string payloads
        return draw(st.builds(
            lambda s, xs: '{"big":"' + s + '","arr":[' + ",".join(xs) + "]}",
            st.text(alphabet=SAFE_CHARS, min_size=256, max_size=8192),
            st.lists(_serialize_scalar, min_size=1, max_size=6),
        ))
    if kind == 8:
        # nested structure with mixed leaves (recursion + mixed types)
        return draw(st.recursive(
            _serialize_scalar,
            lambda children: st.one_of(
                st.builds(lambda xs: "[" + ",".join(xs) + "]",
                          st.lists(children, min_size=0, max_size=6)),
                st.builds(lambda ps: "{" + ",".join(ps) + "}",
                          st.lists(
                              st.builds(lambda k, v: k + ":" + v,
                                        _serialize_string, children),
                              min_size=0, max_size=6,
                          )),
            ),
            max_leaves=24,
        ))
    # kind == 9: a simple scalar (baseline)
    return draw(_serialize_scalar)


strategy = st.one_of(
    # heavily weight valid docs so serialize/copy/equals/validate get hit
    _valid_biased_doc(),
    _valid_biased_doc(),
    _valid_biased_doc(),
    _valid_biased_doc(),
    _valid_biased_doc(),
    _valid_biased_doc(),
    _valid_doc(),
    roundtrip_doc(),
    _validate_doc,
    value_strategy,
    json_doc(),
    deep_nesting(),
    malformed_doc,
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 71.47,
  "region_coverage_pct": 82.29,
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