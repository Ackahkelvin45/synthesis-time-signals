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


# ---- IMPROVED: byte-level mutation fuzzing of valid documents ----

_MUT_BYTES = (
    "{}[],:\"'\\ \t\n\r0123456789.eE+-"
    "truefalsnul"
    "\x00\x01\x08\x0b\x0c\x1f\x7f"
    "uU"
)

_mut_char = st.sampled_from(list(_MUT_BYTES))


@st.composite
def _mutate(draw, seed_strategy):
    s = draw(seed_strategy)
    n_ops = draw(st.integers(min_value=1, max_value=6))
    chars = list(s)
    for _ in range(n_ops):
        op = draw(st.integers(min_value=0, max_value=4))
        if op == 0 and chars:  # delete
            del chars[draw(st.integers(min_value=0, max_value=len(chars) - 1))]
        elif op == 1:  # insert
            pos = draw(st.integers(min_value=0, max_value=len(chars)))
            chars.insert(pos, draw(_mut_char))
        elif op == 2 and chars:  # replace
            chars[draw(st.integers(min_value=0, max_value=len(chars) - 1))] = draw(_mut_char)
        elif op == 3:  # duplicate a slice
            if chars:
                i = draw(st.integers(min_value=0, max_value=len(chars) - 1))
                j = draw(st.integers(min_value=i, max_value=len(chars)))
                chars[i:i] = chars[i:j]
        else:  # swap two positions
            if len(chars) >= 2:
                i = draw(st.integers(min_value=0, max_value=len(chars) - 1))
                j = draw(st.integers(min_value=0, max_value=len(chars) - 1))
                chars[i], chars[j] = chars[j], chars[i]
    return "".join(chars)


mutated_doc = _mutate(st.one_of(value_strategy, malformed_doc))


# ---- IMPROVED: truncation of valid documents at interesting boundaries ----

@st.composite
def _truncate(draw):
    s = draw(st.one_of(value_strategy, json_doc()))
    if not s:
        return s
    # Prefer cutting at a structural boundary, else anywhere.
    cut = draw(st.integers(min_value=0, max_value=len(s)))
    return s[:cut]


truncated_doc = _truncate()


# ---- IMPROVED: concatenation / adjacent-token splicing ----

@st.composite
def _splice(draw):
    a = draw(st.one_of(value_strategy, malformed_doc))
    b = draw(st.one_of(value_strategy, malformed_doc))
    sep = draw(st.sampled_from(["", " ", ",", ":", "\n", "x"]))
    return a + sep + b


spliced_doc = _splice()


# ---- IMPROVED: whitespace / BOM / comment-style wrappers around valid docs ----

_WS = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  \t\n", "\ufeff"])

@st.composite
def _wrapped(draw):
    lead = draw(_WS)
    trail = draw(_WS)
    body = draw(st.one_of(value_strategy, malformed_doc))
    return lead + body + trail


wrapped_doc = _wrapped()


# ---- IMPROVED: string-focused documents (deep escape/surrogate coverage) ----

@st.composite
def _string_doc(draw):
    n = draw(st.integers(min_value=1, max_value=6))
    parts = [draw(json_string()) for _ in range(n)]
    sep = draw(st.sampled_from(["", ",", " ", "\n"]))
    return sep.join(parts)


string_doc = _string_doc()


# ---- IMPROVED: escape-stress documents ----

# Build documents whose strings are dominated by escapes, surrogates, and
# NUL escapes, to exercise the string decoder more densely than the generic
# recursive value strategy tends to.
_escape_pieces = st.one_of(
    simple_escapes,
    unicode_escape,
    surrogate_escape,
    st.sampled_from([
        "\\uD83D\\uDE00", "\\uD800\\uDC00", "\\uDBFF\\uDFFF",
        "\\uD800x", "\\uDC00x", "\\uD800\\uD800\\uDC00",
        "\\u0000\\u0000", "\\u00e9", "\\u00E9", "\\u20AC",
    ]),
)


@st.composite
def _escape_string(draw):
    n = draw(st.integers(min_value=1, max_value=10))
    pieces = [draw(_escape_pieces) for _ in range(n)]
    return '"' + "".join(pieces) + '"'


@st.composite
def _escape_doc(draw):
    n = draw(st.integers(min_value=1, max_value=6))
    parts = [draw(_escape_string()) for _ in range(n)]
    if draw(st.integers(min_value=0, max_value=1)) == 0:
        return "[" + ",".join(parts) + "]"
    keys = [draw(_escape_string()) for _ in range(n)]
    pairs = [k + ":" + v for k, v in zip(keys, parts)]
    return "{" + ",".join(pairs) + "}"


escape_doc = _escape_doc()


# ---- IMPROVED: number-focused documents ----

_number_doc_piece = st.one_of(json_number(), malformed_number)


@st.composite
def _number_doc(draw):
    n = draw(st.integers(min_value=1, max_value=8))
    parts = [draw(_number_doc_piece) for _ in range(n)]
    if draw(st.integers(min_value=0, max_value=1)) == 0:
        return "[" + ",".join(parts) + "]"
    return "[" + ",".join(parts) + "]"


number_doc = _number_doc()


# ---- IMPROVED: near-cap nesting via mixed brackets ----

@st.composite
def _mixed_deep_nesting(draw):
    depth = draw(st.sampled_from([
        DEPTH_CAP - 2, DEPTH_CAP - 1, DEPTH_CAP, DEPTH_CAP + 1,
        DEPTH_CAP + 3, DEPTH_CAP // 2,
    ]))
    depth = max(1, depth)
    # Build a random sequence of open brackets and close in reverse.
    opens = draw(st.lists(st.sampled_from(["[", "{"]), min_size=depth, max_size=depth))
    closes = []
    for o in reversed(opens):
        if o == "[":
            closes.append("]")
        else:
            closes.append('"k":0}')
    if opens and opens[-1] == "{":
        # innermost object needs a value after its key
        body = "0"
    else:
        body = "0"
    # Reconstruct properly: each "{" opener expects "k":<child>}
    out = []
    for o in opens:
        if o == "[":
            out.append("[")
        else:
            out.append('{"k":')
    out.append(body)
    for o in reversed(opens):
        if o == "[":
            out.append("]")
        else:
            out.append("}")
    return "".join(out)


mixed_deep_nesting = _mixed_deep_nesting()


strategy = st.one_of(
    json_doc(),
    value_strategy,
    deep_nesting(),
    mixed_deep_nesting,
    malformed_doc,
    mutated_doc,
    truncated_doc,
    spliced_doc,
    wrapped_doc,
    string_doc,
    escape_doc,
    number_doc,
)
```