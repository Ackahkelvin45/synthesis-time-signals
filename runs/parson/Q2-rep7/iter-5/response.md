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


strategy = st.one_of(
    json_doc(),
    value_strategy,
    deep_nesting(),
    malformed_doc,
    # Bias toward string-heavy and whitespace/escape edge cases that exercise
    # tokenizer branches (escapes, unicode, raw control, whitespace handling).
    json_string(),
    st.builds(lambda s: s, st.text(alphabet=" \t\n\r", min_size=0, max_size=8)),
    st.builds(
        lambda pre, s, post: pre + s + post,
        st.text(alphabet=" \t\n\r", min_size=0, max_size=4),
        json_string(),
        st.text(alphabet=" \t\n\r", min_size=0, max_size=4),
    ),
    # Exercise tokenizer edge cases: whitespace interspersed around structural
    # characters, escapes at boundaries, and number/string adjacency.
    st.builds(
        lambda ws, v: ws + v + ws,
        st.text(alphabet=" \t\n\r", min_size=0, max_size=6),
        st.one_of(
            st.builds(
                lambda w, a, b: a + w + b,
                st.text(alphabet=" \t\n\r", min_size=0, max_size=3),
                st.one_of(json_number(), json_string(), st.sampled_from(["true", "false", "null"])),
                st.text(alphabet=" \t\n\r", min_size=0, max_size=3),
            ),
            st.builds(
                lambda w, o, w2, c: o + w + w2 + c,
                st.sampled_from(["[", "{"]),
                st.text(alphabet=" \t\n\r", min_size=0, max_size=3),
                st.text(alphabet=" \t\n\r", min_size=0, max_size=3),
                st.sampled_from(["]", "}"]),
            ),
        ),
    ),
    # NEW: tokenizer-focused whitespace/structural soup that stresses branch
    # coverage around separators, colons, and comma handling with empty and
    # whitespace-only containers.
    st.builds(
        lambda parts: "".join(parts),
        st.lists(
            st.one_of(
                st.sampled_from(["[", "]", "{", "}", ":", ",", " ", "\t", "\n", "\r"]),
                st.sampled_from(["0", "1", "-", ".", "e", "E", "+", '"', "\\"]),
                st.text(alphabet=" \t\n\r", min_size=0, max_size=2),
            ),
            min_size=1,
            max_size=16,
        ),
    ),
    # IMPROVED: structured token-level soup that builds balanced-ish containers
    # with mixed separators, empty/whitespace-only containers, and stray
    # punctuation. This targets the remaining uncovered parser branches around
    # colon/comma handling, empty containers, and whitespace between tokens.
    st.builds(
        lambda parts: "".join(parts),
        st.lists(
            st.one_of(
                # balanced empty / whitespace-only containers
                st.sampled_from([
                    "[]", "{}", "[ ]", "{ }", "[\t]", "{\n}",
                    "[[]]", "[{}]", "{[ ]}", "{[]}",
                ]),
                # key:value fragments with varied whitespace around colon
                st.builds(
                    lambda k, w1, w2, v: k + w1 + ":" + w2 + v,
                    json_string(),
                    st.text(alphabet=" \t\n\r", min_size=0, max_size=2),
                    st.text(alphabet=" \t\n\r", min_size=0, max_size=2),
                    st.one_of(json_number(), json_string(),
                              st.sampled_from(["true", "false", "null"])),
                ),
                # comma-separated element groups with optional whitespace
                st.builds(
                    lambda a, w1, w2, b: a + w1 + "," + w2 + b,
                    st.one_of(json_number(), json_string(), st.sampled_from(["true", "false", "null"])),
                    st.text(alphabet=" \t\n\r", min_size=0, max_size=2),
                    st.text(alphabet=" \t\n\r", min_size=0, max_size=2),
                    st.one_of(json_number(), json_string(), st.sampled_from(["true", "false", "null"])),
                ),
                # stray structural punctuation
                st.sampled_from([":", ",", "[", "]", "{", "}"]),
                # whitespace runs
                st.text(alphabet=" \t\n\r", min_size=0, max_size=3),
            ),
            min_size=1,
            max_size=12,
        ),
    ),
)
```