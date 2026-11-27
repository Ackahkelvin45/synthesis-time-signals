Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

BARE_KEY_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"

def _join(parts):
    return "".join(parts)


# ---------------------------------------------------------------------------
# Strings: all four quoting forms, escapes, control bytes, non-ASCII
# ---------------------------------------------------------------------------

_ESC_SIMPLE = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])

@st.composite
def _unicode_escape(draw):
    kind = draw(st.sampled_from(['u', 'U']))
    n = 4 if kind == 'u' else 8
    digits = draw(st.text(alphabet="0123456789abcdefABCDEF", min_size=n, max_size=n))
    return "\\" + kind + digits

_ESCAPE = st.one_of(_ESC_SIMPLE, _unicode_escape())

# characters allowed raw in a basic string (no quote, backslash, newline, NUL)
_BASIC_CHAR = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                  blacklist_characters='"\\'),
    st.characters(min_codepoint=0x01, max_codepoint=0x1F,
                  blacklist_characters='\n\r\x00'),
    st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF),
    st.sampled_from(['\t']),
)

_BASIC_STRING_BODY = st.lists(
    st.one_of(_ESCAPE, _BASIC_CHAR), max_size=12
).map(_join)

_BASIC_STRING = _BASIC_STRING_BODY.map(lambda s: '"' + s + '"')

# literal string: no quote, no newline, no NUL
_LITERAL_CHAR = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                  blacklist_characters="'\n\r\x00"),
    st.characters(min_codepoint=0x01, max_codepoint=0x1F,
                  blacklist_characters="'\n\r\x00"),
    st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF),
    st.sampled_from(['\t']),
)
_LITERAL_STRING = st.lists(_LITERAL_CHAR, max_size=12).map(
    lambda cs: "'" + "".join(cs) + "'"
)

# multiline basic: allow newlines, escapes, but avoid triple quote
_ML_BASIC_CHAR = st.one_of(
    _ESCAPE,
    st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                  blacklist_characters='"\\'),
    st.characters(min_codepoint=0x01, max_codepoint=0x1F,
                  blacklist_characters='\x00'),
    st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF),
    st.sampled_from(['\t', '\n', '\r\n']),
)

@st.composite
def _ml_basic_string(draw):
    n = draw(st.integers(min_value=0, max_value=8))
    parts = []
    for _ in range(n):
        parts.append(draw(_ML_BASIC_CHAR))
    body = "".join(parts)
    # avoid accidental triple-quote termination
    body = body.replace('"""', '""\\"')
    return '"""' + body + '"""'

@st.composite
def _ml_literal_string(draw):
    n = draw(st.integers(min_value=0, max_value=8))
    parts = []
    for _ in range(n):
        parts.append(draw(st.one_of(
            st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                          blacklist_characters="'"),
            st.characters(min_codepoint=0x01, max_codepoint=0x1F,
                          blacklist_characters='\x00'),
            st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF),
            st.sampled_from(['\t', '\n', '\r\n', "'", "''"]),
        )))
    body = "".join(parts)
    body = body.replace("'''", "''\\'")
    return "'''" + body + "'''"

_STRING = st.one_of(
    _BASIC_STRING,
    _LITERAL_STRING,
    _ml_basic_string(),
    _ml_literal_string(),
)


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_DIGIT = st.characters(min_codepoint=ord('0'), max_codepoint=ord('9'))

def _digits_with_underscores(digits, min_len=1, max_len=8):
    @st.composite
    def _gen(draw):
        n = draw(st.integers(min_value=min_len, max_value=max_len))
        out = []
        for i in range(n):
            if i > 0 and draw(st.booleans()):
                out.append('_')
            out.append(draw(st.sampled_from(digits)))
        return "".join(out)
    return _gen()

_DEC_INT = st.one_of(
    st.just("0"),
    st.builds(lambda s, d: s + d,
              st.sampled_from(["", "+", "-"]),
              _digits_with_underscores("0123456789", 1, 8)),
    st.builds(lambda s, d: s + d,
              st.sampled_from(["", "+", "-"]),
              st.just("007")),
    st.builds(lambda s: s,
              st.sampled_from([
                  "9223372036854775807", "-9223372036854775808",
                  "9223372036854775808", "18446744073709551616",
                  "1234567890123456789012345678901234567890",
                  "0", "-0", "+0", "1_000", "1_0_0",
              ])),
)

_HEX_INT = st.builds(
    lambda d: "0x" + d,
    _digits_with_underscores("0123456789abcdefABCDEF", 1, 10),
)
_OCT_INT = st.builds(
    lambda d: "0o" + d,
    _digits_with_underscores("01234567", 1, 10),
)
_BIN_INT = st.builds(
    lambda d: "0b" + d,
    _digits_with_underscores("01", 1, 10),
)

_INTEGER = st.one_of(_DEC_INT, _HEX_INT, _OCT_INT, _BIN_INT)

_FLOAT = st.one_of(
    st.builds(lambda s, i, f: s + i + f,
              st.sampled_from(["", "+", "-"]),
              _digits_with_underscores("0123456789", 1, 6),
              st.builds(lambda d: "." + d,
                        _digits_with_underscores("0123456789", 1, 6))),
    st.builds(lambda s, i: s + i,
              st.sampled_from(["", "+", "-"]),
              st.builds(lambda d, e: d + e,
                        _digits_with_underscores("0123456789", 1, 6),
                        st.builds(lambda es, ed: es + ed,
                                  st.sampled_from(["e", "E", "e+", "E-", "e-", "E+"]),
                                  _digits_with_underscores("0123456789", 1, 4)))),
    st.builds(lambda s, i, f, e: s + i + f + e,
              st.sampled_from(["", "+", "-"]),
              _digits_with_underscores("0123456789", 1, 6),
              st.builds(lambda d: "." + d,
                        _digits_with_underscores("0123456789", 1, 6)),
              st.builds(lambda es, ed: es + ed,
                        st.sampled_from(["e", "E", "e+", "E-", "e-", "E+"]),
                        _digits_with_underscores("0123456789", 1, 4))),
    # lenient-but-accepted deviations
    st.sampled_from(["1.", ".5", "1.e10", "007", "1e309", "-1e309",
                     "1_000.5", "0.0", "-0.0"]),
    st.just("inf"), st.just("+inf"), st.just("-inf"),
    st.just("nan"), st.just("+nan"), st.just("-nan"),
)

_BOOL = st.sampled_from(["true", "false"])


# ---------------------------------------------------------------------------
# Date-times
# ---------------------------------------------------------------------------

@st.composite
def _date(draw):
    y = draw(st.integers(min_value=0, max_value=9999))
    m = draw(st.integers(min_value=0, max_value=99))
    d = draw(st.integers(min_value=0, max_value=99))
    return "%04d-%02d-%02d" % (y, m, d)

@st.composite
def _partial_time(draw):
    h = draw(st.integers(min_value=0, max_value=99))
    mi = draw(st.integers(min_value=0, max_value=99))
    s = draw(st.integers(min_value=0, max_value=99))
    base = "%02d:%02d:%02d" % (h, mi, s)
    if draw(st.booleans()):
        frac = draw(st.text(alphabet="0123456789", min_size=1, max_size=6))
        base += "." + frac
    return base

@st.composite
def _offset(draw):
    if draw(st.booleans()):
        return "Z"
    sign = draw(st.sampled_from(["+", "-"]))
    h = draw(st.integers(min_value=0, max_value=99))
    m = draw(st.integers(min_value=0, max_value=99))
    return "%s%02d:%02d" % (sign, h, m)

_DATE_TIME = st.one_of(
    st.builds(lambda d, sep, t, o: d + sep + t + o,
              _date(),
              st.sampled_from(["T", "t", " "]),
              _partial_time(),
              _offset()),
    st.builds(lambda d, sep, t: d + sep + t,
              _date(),
              st.sampled_from(["T", "t", " "]),
              _partial_time()),
    _date(),
    _partial_time(),
    st.sampled_from(["1979-02-30", "1979-05-27 07:32:00Z",
                     "1979-05-27T07:32:00", "07:32:00"]),
)


# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

_UNQUOTED_KEY = st.text(alphabet=BARE_KEY_CHARS, min_size=1, max_size=10)
_QUOTED_KEY = st.one_of(_BASIC_STRING, _LITERAL_STRING)

_SIMPLE_KEY = st.one_of(_UNQUOTED_KEY, _QUOTED_KEY, st.just('""'))

_DOTTED_KEY = st.lists(_SIMPLE_KEY, min_size=2, max_size=4).map(
    lambda ks: ".".join(ks)
)

_KEY = st.one_of(_SIMPLE_KEY, _DOTTED_KEY)


# ---------------------------------------------------------------------------
# Values (recursive)
# ---------------------------------------------------------------------------

def _value_strategy():
    return st.recursive(
        st.one_of(
            _STRING,
            _INTEGER,
            _FLOAT,
            _BOOL,
            _DATE_TIME,
        ),
        lambda children: st.one_of(
            _array(children),
            _inline_table(children),
        ),
        max_leaves=20,
    )


@st.composite
def _array(draw, children):
    n = draw(st.integers(min_value=0, max_value=6))
    if n == 0:
        return "[]"
    items = [draw(children) for _ in range(n)]
    multiline = draw(st.booleans())
    trailing = draw(st.booleans())
    if multiline:
        sep = draw(st.sampled_from([",\n", ",\n  ", " ,\n", ",\n# c\n"]))
        body = sep.join(items)
        if trailing:
            body += ","
        return "[\n" + body + "\n]"
    else:
        body = ", ".join(items)
        if trailing:
            body += ","
        return "[" + body + "]"


@st.composite
def _inline_table(draw, children):
    n = draw(st.integers(min_value=0, max_value=5))
    pairs = []
    for _ in range(n):
        k = draw(_KEY)
        v = draw(children)
        pairs.append(k + " = " + v)
    trailing = draw(st.booleans())
    body = ", ".join(pairs)
    if trailing and pairs:
        body += ","
    return "{" + body + "}"


_VALUE = _value_strategy()


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

_COMMENT = st.builds(
    lambda body: "#" + body,
    st.text(
        alphabet=st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                               blacklist_characters="\n\r"),
        max_size=20,
    ),
)

_COMMENT_OR_EMPTY = st.one_of(st.just(""), _COMMENT)

_KEY_VALUE_LINE = st.builds(
    lambda k, c, v: k + " = " + v + c,
    _KEY,
    st.builds(lambda c: ("  " + c) if c else "", _COMMENT_OR_EMPTY),
    _VALUE,
)

_STANDARD_TABLE = st.builds(
    lambda k, c: "[" + k + "]" + (("  " + c) if c else ""),
    _KEY,
    _COMMENT_OR_EMPTY,
)

_ARRAY_TABLE = st.builds(
    lambda k, c: "[[" + k + "]]" + (("  " + c) if c else ""),
    _KEY,
    _COMMENT_OR_EMPTY,
)

_STATEMENT = st.one_of(
    _KEY_VALUE_LINE,
    _STANDARD_TABLE,
    _ARRAY_TABLE,
    _COMMENT,
)

_NL = st.sampled_from(["\n", "\r\n"])


@st.composite
def _document(draw):
    n = draw(st.integers(min_value=0, max_value=8))
    lines = []
    for _ in range(n):
        lines.append(draw(_STATEMENT))
    nl = draw(_NL)
    doc = nl.join(lines)
    if lines and draw(st.booleans()):
        doc += nl
    return doc


# ---------------------------------------------------------------------------
# Near-valid-but-malformed inputs
# ---------------------------------------------------------------------------

_MALFORMED = st.one_of(
    # unterminated basic string
    st.builds(lambda s: "a = \"" + s, _BASIC_STRING_BODY),
    # unterminated literal string
    st.builds(lambda s: "a = '" + s,
              st.text(alphabet=BARE_KEY_CHARS, max_size=8)),
    # missing closing bracket in array
    st.builds(lambda v: "a = [" + v, _VALUE),
    # doubled closing bracket
    st.builds(lambda v: "a = [" + v + "]]", _VALUE),
    # missing closing brace in inline table
    st.builds(lambda k, v: "a = {" + k + " = " + v, _KEY, _VALUE),
    # doubled closing brace
    st.builds(lambda k, v: "a = {" + k + " = " + v + "}}", _KEY, _VALUE),
    # missing equals
    st.builds(lambda k, v: k + " " + v, _KEY, _VALUE),
    # doubled equals
    st.builds(lambda k, v: k + " == " + v, _KEY, _VALUE),
    # missing table close
    st.builds(lambda k: "[" + k, _KEY),
    # doubled table close
    st.builds(lambda k: "[" + k + "]]", _KEY),
    # stray token
    st.sampled_from(["a = 1 @@", "= 1", "a =", "a", "[", "]", "[[", "]]",
                     "a = {b = 1\n}", "a = \"\\q\"", "a = \"x", "\x01",
                     "a = 1 b = 2"]),
    # newline inside inline table
    st.builds(lambda k, v: "a = {" + k + " = " + v + ",\n}",
              _KEY, _VALUE),
)


# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

# Targeted productions. Bias toward grammar paths that previously showed
# gaps (inline_table_keyvals_non_empty, OCT_INT, OFFSET_DATE_TIME,
# LOCAL_DATE_TIME) plus other key productions.
_TARGETED = st.one_of(
    # ML_BASIC_STRING (bare + leading newline form)
    st.builds(lambda s: "a = " + s, _ml_basic_string()),
    st.builds(lambda s: "a = " + s, _ml_basic_string().map(lambda b: '"""\n' + b[3:])),
    # ML_LITERAL_STRING (bare + leading newline form)
    st.builds(lambda s: "a = " + s, _ml_literal_string()),
    st.builds(lambda s: "a = " + s, _ml_literal_string().map(lambda b: "'''\n" + b[3:])),
    # BOOLEAN
    st.sampled_from(["a = true", "a = false"]),
    # INF
    st.sampled_from(["a = inf", "a = +inf", "a = -inf"]),
    # NAN variants
    st.sampled_from(["a = nan", "a = +nan", "a = -nan"]),
    # HEX / OCT / BIN integers
    st.builds(lambda v: "a = " + v, _HEX_INT),
    st.builds(lambda v: "a = " + v, _OCT_INT),
    st.builds(lambda v: "a = " + v, _BIN_INT),
    # LOCAL_DATE
    st.builds(lambda d: "a = " + d, _date()),
    # LOCAL_TIME
    st.builds(lambda t: "a = " + t, _partial_time()),
    # OFFSET_DATE_TIME
    st.builds(lambda d, t, o: "a = " + d + "T" + t + o,
              _date(), _partial_time(), _offset()),
    # LOCAL_DATE_TIME
    st.builds(lambda d, t: "a = " + d + "T" + t,
              _date(), _partial_time()),
    # inline_table_keyvals_non_empty: non-empty inline tables
    st.builds(lambda k, v: "a = {" + k + " = " + v + "}",
              _KEY, _VALUE),
    st.builds(lambda k1, v1, k2, v2: "a = {" + k1 + " = " + v1 + ", "
              + k2 + " = " + v2 + "}",
              _KEY, _VALUE, _KEY, _VALUE),
)


@st.composite
def _gen(draw):
    kind = draw(st.sampled_from(
        ["valid", "valid", "valid", "malformed", "deep", "targeted", "targeted",
         "targeted"]
    ))
    if kind == "malformed":
        return draw(_MALFORMED)
    if kind == "deep":
        depth = draw(st.integers(min_value=1, max_value=1800))
        inner = draw(_VALUE)
        return "a = " + ("[" * depth) + inner + ("]" * depth)
    if kind == "targeted":
        return draw(_TARGETED)
    return draw(_document())


strategy = _gen()
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 122,
    "reject": 228
  },
  "acceptance_rate": 0.349,
  "max_nesting_depth": 1799,
  "productions_accepted": [
    "BASIC_STRING",
    "BIN_INT",
    "BOOLEAN",
    "COMMENT",
    "DEC_INT",
    "FLOAT",
    "HEX_INT",
    "INF",
    "LITERAL_STRING",
    "LOCAL_DATE",
    "LOCAL_DATE_TIME",
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "NAN",
    "NL",
    "OCT_INT",
    "OFFSET_DATE_TIME",
    "UNQUOTED_KEY",
    "array_",
    "array_table",
    "array_values",
    "bool_",
    "comment",
    "comment_or_nl",
    "date_time",
    "document",
    "dotted_key",
    "expression",
    "floating_point",
    "inline_table",
    "inline_table_keyvals",
    "inline_table_keyvals_non_empty",
    "integer",
    "key",
    "key_value",
    "nl_or_comment",
    "quoted_key",
    "simple_key",
    "standard_table",
    "string",
    "table",
    "unquoted_key",
    "value"
  ],
  "productions_gap": [
    "LOCAL_TIME"
  ],
  "cap_distance_mass": 0.016,
  "novelty": 47,
  "divergences": 59,
  "divergence_examples": [
    "b'a = 1192-25-03T65:90:55.1Z'",
    "b'a = 0000-00-00'",
    "b'a = 4700-31-91'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.