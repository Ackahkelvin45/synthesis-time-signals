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


# improve_strategy: broaden coverage of the parser's edge cases. We keep the
# malformed and deep-nesting bias but add generators for: malformed documents
# with surrounding whitespace, deep nesting mixed with trailing junk, and
# deeply nested values that exceed the recursion cap using valid leaf content.
@st.composite
def _deep_with_junk(draw):
    doc = draw(deep_nesting())
    junk = draw(st.sampled_from(["", " ", "x", "junk", "[]", "{}", "1", ",", ":"]))
    return doc + junk


@st.composite
def _padded_malformed(draw):
    doc = draw(malformed_doc)
    pre = draw(st.text(alphabet=" \t\n\r", min_size=0, max_size=4))
    post = draw(st.text(alphabet=" \t\n\r", min_size=0, max_size=4))
    return pre + doc + post


@st.composite
def _deep_valid(draw):
    # Deeply nested arrays/objects filled with varied leaves, near the cap.
    depth = draw(st.sampled_from([
        DEPTH_CAP - 2, DEPTH_CAP - 1, DEPTH_CAP, DEPTH_CAP + 1,
        DEPTH_CAP // 2, 100, 1000,
    ]))
    depth = max(1, depth)
    leaf = draw(_leaf_values())
    opener, closer = draw(st.sampled_from([("[", "]"), ("{", "}")]))
    if opener == "[":
        return "[" * depth + leaf + "]" * depth
    else:
        return "{" + '"k":' * depth + leaf + "}" * depth


# NEW: near-valid documents produced by mutating a valid value in one small way.
# This concentrates mutations at structural boundaries (commas, colons, brackets,
# quotes) which are the most productive fuzzing targets for a JSON parser.
_MUTATIONS = [
    lambda s: s + draw_comma(),
]


def draw_comma():
    return ","


@st.composite
def _mutated_valid(draw):
    base = draw(value_strategy)
    # Sometimes pad with whitespace.
    if draw(st.integers(min_value=0, max_value=4)) == 0:
        pad = draw(st.text(alphabet=" \t\n\r", min_size=1, max_size=3))
        base = pad + base + pad
    # Pick a random position to inject a structural mutation.
    if len(base) == 0:
        return base
    pos = draw(st.integers(min_value=0, max_value=len(base)))
    kind = draw(st.integers(min_value=0, max_value=6))
    if kind == 0:
        return base[:pos] + "," + base[pos:]
    if kind == 1:
        return base[:pos] + ":" + base[pos:]
    if kind == 2:
        return base[:pos] + "]" + base[pos:]
    if kind == 3:
        return base[:pos] + "}" + base[pos:]
    if kind == 4:
        return base[:pos] + '"' + base[pos:]
    if kind == 5:
        return base[:pos] + "\\" + base[pos:]
    # kind == 6: delete a character
    if pos < len(base):
        return base[:pos] + base[pos + 1:]
    return base


# NEW: long flat arrays/objects with many elements to stress tokenizer buffers
# and comma handling at scale.
@st.composite
def _wide_document(draw):
    n = draw(st.sampled_from([64, 128, 256, 512, 1024, 4096]))
    kind = draw(st.integers(min_value=0, max_value=2))
    if kind == 0:
        leaf = draw(_leaf_values())
        return "[" + ",".join([leaf] * n) + "]"
    if kind == 1:
        key = draw(json_string())
        val = draw(_leaf_values())
        return "{" + ",".join([key + ":" + val] * n) + "}"
    # mixed with occasional malformed element
    leaves = [draw(_leaf_values()) for _ in range(min(n, 32))]
    return "[" + ",".join(leaves) + "," + draw(malformed_number) + "]"


# NEW: documents built around a specific structural "hot spot" so that the
# parser is exercised at bracket/comma/colon/quote boundaries with valid
# neighbours on both sides. This targets off-by-one and state-machine bugs.
_HOTSPOT_PREFIXES = [
    "", "[", "[1,", "[1,2,", '{"a":', '{"a":1,', '{"a":1,"b":', '[{"a":',
    '[[', '{"a":[', '{"a":{"b":', '[1,[2,',
]
_HOTSPOT_TOKENS = [
    "", ",", ":", "]", "}", '"', "\\", " ", "\t", "\n", "\r",
    '"x"', "1", "true", "null", "[]", "{}", ",]", ",}", ":]", ":,",
    '"\\uD800"', '"\\uDC00"', "\\u0000", "-", ".", "e",
]
_HOTSPOT_SUFFIXES = [
    "", "]", "}", "]", "]}", "]]", "}}", ",1]", ',"b":2}',
    "1", "true", "null", '"x"',
]


@st.composite
def _hotspot_document(draw):
    pre = draw(st.sampled_from(_HOTSPOT_PREFIXES))
    tok = draw(st.sampled_from(_HOTSPOT_TOKENS))
    suf = draw(st.sampled_from(_HOTSPOT_SUFFIXES))
    return pre + tok + suf


# NEW: whitespace-varied valid documents. JSON allows arbitrary whitespace
# between tokens; a C parser must skip it correctly everywhere.
_WS = st.text(alphabet=" \t\n\r", min_size=0, max_size=3)


@st.composite
def _whitespace_document(draw):
    parts = []
    parts.append(draw(_WS))
    parts.append(draw(st.sampled_from(["[", "{"])))
    parts.append(draw(_WS))
    if parts[-2] == "{":
        parts.append(draw(json_string()))
        parts.append(draw(_WS))
        parts.append(":")
        parts.append(draw(_WS))
    parts.append(draw(_leaf_values()))
    parts.append(draw(_WS))
    parts.append(draw(st.sampled_from(["]", "}"])))
    parts.append(draw(_WS))
    return "".join(parts)


# NEW: string-focused documents stressing escapes, surrogates, and controls
# inside a valid container.
@st.composite
def _string_stress(draw):
    pieces = draw(st.lists(
        st.one_of(simple_escapes, unicode_escape, surrogate_escape,
                  raw_control, safe_text),
        min_size=1, max_size=16,
    ))
    s = '"' + "".join(pieces) + '"'
    if draw(st.integers(min_value=0, max_value=1)) == 0:
        return "[" + s + "]"
    return '{"k":' + s + "}"


improved_doc = st.one_of(
    malformed_doc,
    malformed_doc,
    _padded_malformed(),
    deep_nesting(),
    deep_nesting(),
    _deep_with_junk(),
    _deep_valid(),
    _mutated_valid(),
    _mutated_valid(),
    _wide_document(),
    _hotspot_document(),
    _hotspot_document(),
    _whitespace_document(),
    _string_stress(),
    json_doc(),
    value_strategy,
)

strategy = improved_doc
```