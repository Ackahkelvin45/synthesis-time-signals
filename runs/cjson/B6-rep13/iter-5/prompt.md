Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

_safe = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\u0000\u0001\u0002\u0003\u0004\u0005\u0006\u0007'
    "\u0008\u0009\u000a\u000b\u000c\u000d\u000e\u000f"
    "\u0010\u0011\u0012\u0013\u0014\u0015\u0016\u0017"
    "\u0018\u0019\u001a\u001b\u001c\u001d\u001e\u001f",
)

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex = st.sampled_from("0123456789abcdefABCDEF")


@st.composite
def _unicode_escape(draw):
    h = draw(st.lists(_hex, min_size=4, max_size=4))
    return "\\u" + "".join(h)


@st.composite
def _surrogate_escape(draw):
    # lone surrogate escapes (parser rejects) and valid pairs
    lead = draw(st.sampled_from(["d800", "dbff", "dc00", "dfff", "D800", "DC00"]))
    if draw(st.booleans()):
        return "\\u" + lead
    trail = draw(st.sampled_from(["dc00", "dfff", "DC00", "DFFF"]))
    return "\\u" + lead + "\\u" + trail


_control = st.sampled_from(
    ["\u0000", "\u0001", "\u0007", "\u0008", "\u0009", "\u000a",
     "\u000b", "\u000c", "\u000d", "\u001f", "\u007f"]
)

_string_piece = st.one_of(
    _safe,
    _escapes,
    _unicode_escape(),
    _surrogate_escape(),
    _control,
)


@st.composite
def _string(draw):
    body = draw(st.lists(_string_piece, max_size=8))
    return '"' + "".join(body) + '"'


# ---------- numbers ----------

_digits = st.text("0123456789", min_size=1, max_size=6)


@st.composite
def _number(draw):
    kind = draw(st.integers(min_value=0, max_value=9))
    if kind == 0:
        return "0"
    if kind == 1:
        return "-0"
    if kind == 2:
        return draw(_digits)
    if kind == 3:
        return "-" + draw(_digits)
    if kind == 4:
        return draw(_digits) + "." + draw(_digits)
    if kind == 5:
        return draw(_digits) + "." + draw(_digits) + draw(
            st.sampled_from(["e", "E"])
        ) + draw(st.sampled_from(["", "+", "-"])) + draw(_digits)
    if kind == 6:
        return draw(st.sampled_from(
            ["1e309", "-1e309", "1e999", "1e-999", "1e308",
             "1e400", "9e9999", "1e0000000001"]
        ))
    if kind == 7:
        # leading zeros (parser accepts)
        return draw(st.sampled_from(["01", "00", "-01", "007", "0123"]))
    if kind == 8:
        # trailing dot (parser accepts)
        return draw(st.sampled_from(["1.", "-1.", "0.", "123."]))
    # hex (parser accepts)
    return draw(st.sampled_from(["0x10", "0x0", "0xDEADBEEF", "-0xff"]))


# ---------- recursive values ----------

_leaf = st.one_of(
    _string(),
    _number(),
    st.sampled_from(["true", "false", "null"]),
    # malformed leaves that should be rejected
    st.sampled_from([
        "NaN", "Infinity", "-Infinity",
        "-", "+1", ".5", "-.5", "+", ".",
        "'x'", "tru", "nul", "True", "NULL",
        "0x", "1e", "1e+", "1.e5",
    ]),
)


@st.composite
def _pair(draw):
    key = draw(st.one_of(_string(), st.sampled_from(['"a"', '"a"', '"dup"'])))
    colon = draw(st.sampled_from([":", ":", ":", "", " ", "::"]))
    val = draw(_value())
    return key + colon + val


def _value():
    return st.recursive(
        _leaf,
        lambda children: st.one_of(
            st.builds(
                lambda xs: "[" + ",".join(xs) + "]",
                st.lists(children, max_size=4),
            ),
            st.builds(
                lambda xs: "{" + ",".join(xs) + "}",
                st.lists(_pair(), max_size=4),
            ),
            # malformed containers
            st.builds(
                lambda xs: "[" + ",".join(xs) + "," + "]",
                st.lists(children, max_size=3),
            ),
            st.builds(
                lambda xs: "{" + ",".join(xs) + ",}",
                st.lists(_pair(), max_size=3),
            ),
        ),
        max_leaves=12,
    )


# ---------- deep nesting near the 1000 limit ----------

@st.composite
def _deep(draw):
    depth = draw(st.integers(min_value=990, max_value=1005))
    opener, closer = draw(st.sampled_from([("[", "]"), ("{", "}")]))
    if opener == "[":
        inner = "0"
        return opener * depth + inner + closer * depth
    inner = '"k":0'
    return opener * depth + inner + closer * depth


# ---------- near-valid malformed top-level inputs ----------

_malformed = st.sampled_from([
    "",
    " ",
    "\n",
    "{",
    "[",
    "}",
    "]",
    "[1,]",
    "[,1]",
    "[1,,2]",
    "{\"a\":1,}",
    "{\"a\"}",
    "{\"a\" 1}",
    "{\"a\":}",
    "{:\"a\"}",
    "{\"a\":1 \"b\":2}",
    '{"a":1,"b":2,}',
    '"unterminated',
    '"bad\\q"',
    '"\\u12"',
    '"\\uZZZZ"',
    "\"\\ud800\"",
    "\"\\ud800\\ud800\"",
    "+1",
    ".5",
    "-",
    "NaN",
    "Infinity",
    "0x",
    "1e",
    "[1 2]",
    "[1,2",
    '{"a":1',
    "\ufeff",  # BOM alone
    "\ufeff0",  # BOM + value (accepted)
    "\x001",  # raw NUL before value
])


@st.composite
def _top(draw):
    r = draw(st.integers(min_value=0, max_value=9))
    if r == 0:
        return draw(_deep())
    if r == 1:
        return draw(_malformed)
    if r == 2:
        # empty containers
        return draw(st.sampled_from(["{}", "[]", " { } ", "[ ]", "{}\n", "[]\t"]))
    if r == 3:
        # duplicate keys
        return draw(st.sampled_from([
            '{"a":1,"a":2}',
            '{"a":1,"a":2,"a":3}',
            '{"k":{"k":{"k":0}}}',
        ]))
    if r == 4:
        # trailing content after a complete value (accepted)
        v = draw(_value())
        return v + draw(st.sampled_from(["abc", " 1 2", "\x00", "xyz", "[]"]))
    if r == 5:
        # whitespace-heavy
        v = draw(_value())
        return draw(st.sampled_from([" ", "\t", "\n", "\r\n"])) + v + draw(
            st.sampled_from([" ", "\t", "\n"])
        )
    if r == 6:
        v = draw(_value())
        return v
    if r == 7:
        # BOM + valid
        return "\ufeff" + draw(_value())
    if r == 8:
        # NUL embedded
        return draw(st.sampled_from(['"\x00"', '{"a":"\x00"}', '["\x00"]', "\x00"]))
    return draw(_value())


strategy = _top()
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.