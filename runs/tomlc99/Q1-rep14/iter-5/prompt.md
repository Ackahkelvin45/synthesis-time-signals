Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- low-level pieces ----------

DIGIT = st.integers(min_value=0, max_value=9).map(str)
HEX = st.sampled_from("0123456789abcdefABCDEF")
OCT = st.sampled_from("01234567")
BIN = st.sampled_from("01")
ALPHA = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
)

UNQUOTED_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"

RAW_STRING_CHARS = (
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    " !@#$%^&*()_-+=[]{};:',.<>/?|`~"
    "\t\r\x01\x02\x07\x1b\x7f"
    "éüñ中文日本語Ωλπ→←±"
)

ESC_SIMPLE = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

def _hex_escape(n):
    return st.lists(HEX, min_size=n, max_size=n).map("".join)

ESC_UNICODE = _hex_escape(4).map(lambda h: "\\u" + h)
ESC_EX_UNICODE = _hex_escape(8).map(lambda h: "\\U" + h)

ESC = st.one_of([ESC_SIMPLE, ESC_UNICODE, ESC_EX_UNICODE])

def _basic_string_body():
    return st.one_of(
        st.text(alphabet=RAW_STRING_CHARS, min_size=0, max_size=12),
        st.lists(ESC, min_size=0, max_size=6).map("".join),
        st.lists(
            st.one_of(
                st.text(alphabet=RAW_STRING_CHARS, min_size=0, max_size=6),
                ESC,
            ),
            min_size=0,
            max_size=6,
        ).map("".join),
    )

BASIC_STRING = st.builds(lambda b: '"' + b + '"', _basic_string_body())

def _literal_body():
    return st.text(
        alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        " \"\\\t\r\x01\x02éü中文",
        min_size=0,
        max_size=12,
    )

LITERAL_STRING = st.builds(lambda b: "'" + b + "'", _literal_body())

def _ml_basic_body():
    inner = st.one_of(
        st.text(alphabet=RAW_STRING_CHARS, min_size=0, max_size=20),
        st.lists(
            st.one_of(
                st.text(alphabet=RAW_STRING_CHARS, min_size=0, max_size=8),
                ESC,
                st.just("\\\n"),
                st.just("\\\r\n"),
            ),
            min_size=0,
            max_size=8,
        ).map("".join),
    )
    return inner

ML_BASIC_STRING = st.builds(lambda b: '"""' + b + '"""', _ml_basic_body())

def _ml_literal_body():
    return st.text(
        alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        " \"\\\t\r\n\x01\x02éü中文'",
        min_size=0,
        max_size=20,
    )

ML_LITERAL_STRING = st.builds(lambda b: "'''" + b + "'''", _ml_literal_body())

STRING = st.one_of([BASIC_STRING, LITERAL_STRING, ML_BASIC_STRING, ML_LITERAL_STRING])

# ---------- numbers ----------

def _underscored(digits, min_len=1, max_len=8):
    return st.lists(digits, min_size=min_len, max_size=max_len).map(
        lambda ds: "_".join(ds) if len(ds) > 1 else ds[0]
    )

DEC_DIGITS = st.sampled_from("0123456789")

DEC_INT = st.one_of(
    st.integers(min_value=-(2**80), max_value=2**80).map(str),
    st.builds(lambda s, d: s + d, st.sampled_from(["+", "-", ""]), _underscored(DEC_DIGITS, 1, 30)),
    st.builds(lambda s, d: s + d, st.sampled_from(["+", "-", ""]), st.just("007")),
    st.builds(lambda s, d: s + d, st.sampled_from(["+", "-", ""]), st.just("0")),
)

HEX_INT = st.builds(
    lambda d: "0x" + d,
    _underscored(HEX, 1, 20),
)

OCT_INT = st.builds(
    lambda d: "0o" + d,
    _underscored(OCT, 1, 20),
)

BIN_INT = st.builds(
    lambda d: "0b" + d,
    _underscored(BIN, 1, 20),
)

INTEGER = st.one_of([DEC_INT, HEX_INT, OCT_INT, BIN_INT])

def _frac():
    return st.builds(
        lambda d: "." + d,
        _underscored(DEC_DIGITS, 1, 12),
    )

def _exp():
    return st.builds(
        lambda e, s, d: e + s + d,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["+", "-", ""]),
        _underscored(DEC_DIGITS, 1, 12),
    )

FLOAT = st.one_of(
    st.builds(
        lambda i, f, e: i + f + e,
        _underscored(DEC_DIGITS, 1, 10),
        _frac(),
        st.one_of(st.just(""), _exp()),
    ),
    st.builds(
        lambda i, e: i + e,
        _underscored(DEC_DIGITS, 1, 10),
        _exp(),
    ),
    st.builds(lambda i: i + ".", _underscored(DEC_DIGITS, 1, 10)),
    st.builds(lambda f: "." + f, _underscored(DEC_DIGITS, 1, 10)),
    st.just("1e309"),
    st.just("-1e309"),
    st.just("1e-400"),
    st.just("0.0"),
)

INF = st.sampled_from(["inf", "+inf", "-inf"])
NAN = st.sampled_from(["nan", "+nan", "-nan"])

FLOATING = st.one_of([FLOAT, INF, NAN])

# ---------- dates ----------

YEAR = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
MONTH = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
DAY = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
HOUR = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
MINUTE = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
SECOND = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
SECFRAC = st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=9))

FULL_DATE = st.builds(lambda y, m, d: y + "-" + m + "-" + d, YEAR, MONTH, DAY)
PARTIAL_TIME = st.builds(
    lambda h, m, s, f: h + ":" + m + ":" + s + f,
    HOUR, MINUTE, SECOND, st.one_of(st.just(""), SECFRAC),
)
DELIM = st.sampled_from(["T", "t", " "])
OFFSET = st.one_of(
    st.just("Z"),
    st.builds(lambda s, h, m: s + h + ":" + m, st.sampled_from(["+", "-"]), HOUR, MINUTE),
)
FULL_TIME = st.builds(lambda pt, o: pt + o, PARTIAL_TIME, OFFSET)

OFFSET_DATE_TIME = st.builds(lambda d, dl, t: d + dl + t, FULL_DATE, DELIM, FULL_TIME)
LOCAL_DATE_TIME = st.builds(lambda d, dl, t: d + dl + t, FULL_DATE, DELIM, PARTIAL_TIME)
LOCAL_DATE = FULL_DATE
LOCAL_TIME = PARTIAL_TIME

DATE_TIME = st.one_of([OFFSET_DATE_TIME, LOCAL_DATE_TIME, LOCAL_DATE, LOCAL_TIME])

BOOLEAN = st.sampled_from(["true", "false"])

# ---------- keys ----------

UNQUOTED_KEY = st.text(alphabet=UNQUOTED_CHARS, min_size=1, max_size=10)
QUOTED_KEY = st.one_of([BASIC_STRING, LITERAL_STRING])
SIMPLE_KEY = st.one_of([UNQUOTED_KEY, QUOTED_KEY])

DOTTED_KEY = st.lists(SIMPLE_KEY, min_size=2, max_size=4).map(lambda ks: ".".join(ks))
KEY = st.one_of([SIMPLE_KEY, DOTTED_KEY])

# ---------- recursive values ----------

SCALAR = st.one_of([
    STRING,
    INTEGER,
    FLOATING,
    BOOLEAN,
    DATE_TIME,
])

def _array_from(value_strategy):
    ws = st.sampled_from(["", " ", "\t", "\n", " # c\n", "\r\n", " \n "])
    def build(elems, lead, trail, trailing_comma):
        body = ("," + trail).join(elems)
        if trailing_comma and elems:
            body = body + ","
        return "[" + lead + body + trail + "]"
    return st.builds(
        build,
        st.lists(value_strategy, min_size=0, max_size=5),
        ws,
        ws,
        st.booleans(),
    )

def _inline_table_from(value_strategy):
    def build(pairs, trailing_comma, lead, trail):
        body = ", ".join(pairs)
        if trailing_comma and pairs:
            body = body + ","
        return "{" + lead + body + trail + "}"
    pair = st.builds(lambda k, v: k + " = " + v, KEY, value_strategy)
    return st.builds(
        build,
        st.lists(pair, min_size=0, max_size=5),
        st.booleans(),
        st.sampled_from(["", " ", "\t"]),
        st.sampled_from(["", " ", "\t"]),
    )

def _value_leaf():
    return SCALAR

def _value_rec(depth):
    if depth <= 0:
        return SCALAR
    inner = _value_rec(depth - 1)
    return st.one_of([
        SCALAR,
        _array_from(inner),
        _inline_table_from(inner),
    ])

VALUE = st.one_of([
    _value_rec(3),
    _value_rec(8),
    _value_rec(20),
])

def _deep_array(depth):
    return "[" * depth + "]" * depth

DEEP_VALUE = st.integers(min_value=1500, max_value=2048).map(_deep_array)

# ---------- document structure ----------

COMMENT = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    " !@#$%^&*()_-+=[]{};:',.<>/?|`~"
    "\t\r\x01\x02\x7f"
    "éü中文",
    min_size=0,
    max_size=20,
).map(lambda c: "#" + c)

def _keyval(value_strategy):
    return st.builds(lambda k, v: k + " = " + v, KEY, value_strategy)

def _keyval_line(value_strategy):
    return st.one_of([
        _keyval(value_strategy),
        st.builds(lambda kv, c: kv + " " + c, _keyval(value_strategy), COMMENT),
    ])

def _table_header():
    return st.builds(lambda k: "[" + k + "]", KEY)

def _array_table_header():
    return st.builds(lambda k: "[[" + k + "]]", KEY)

def _table_line():
    return st.one_of([
        _table_header(),
        _array_table_header(),
        st.builds(lambda h, c: h + " " + c, _table_header(), COMMENT),
        st.builds(lambda h, c: h + " " + c, _array_table_header(), COMMENT),
    ])

def _document_body(depth):
    value = _value_rec(depth)
    line = st.one_of([
        _keyval_line(value),
        _table_line(),
        COMMENT,
        st.just(""),
    ])
    nl = st.sampled_from(["\n", "\r\n"])
    return st.builds(
        lambda lines, nl_: nl_.join(lines),
        st.lists(line, min_size=0, max_size=12),
        nl,
    )

# ---------- malformed / near-valid ----------

def _malformed(value):
    return st.one_of([
        st.builds(lambda k, s: k + ' = "' + s, KEY, _basic_string_body()),
        st.builds(lambda k, s: k + " = '" + s, KEY, _literal_body()),
        st.builds(lambda k, v: k + " = [" + v, KEY, value),
        st.builds(lambda k, v: k + " = [" + v + "]]", KEY, value),
        st.builds(lambda k, v: k + " = [[" + v + "]", KEY, value),
        st.builds(lambda k, v: k + " " + v, KEY, value),
        st.builds(lambda k, v: k + " = " + v + " @", KEY, value),
        st.builds(lambda k, v: k + " = {a = " + v + "\n}", KEY, value),
        st.builds(lambda k: k + ' = "\\q"', KEY),
        st.builds(lambda v: "é = " + v, value),
        st.builds(lambda k, v: k + " =\n" + v, KEY, value),
        st.builds(lambda k, v: k + " = " + v + "\n" + k + " = " + v, KEY, value),
        st.builds(lambda k: "[" + k + "]\n[" + k + "]", KEY),
    ])

# ---------- assemble the top-level strategy ----------

def _full_document():
    body = st.one_of([
        _document_body(2),
        _document_body(5),
        _document_body(10),
    ])
    deep = st.builds(lambda k, d: k + " = " + d, KEY, DEEP_VALUE)
    return st.one_of([body, deep])

def _near_valid():
    value = _value_rec(3)
    return _malformed(value)

# Focused builders for productions the run feedback flagged as gaps.

_GAP_VALUE = st.one_of([
    OFFSET_DATE_TIME,
    LOCAL_DATE_TIME,
    LOCAL_DATE,
    LOCAL_TIME,
    ML_BASIC_STRING,
    ML_LITERAL_STRING,
    HEX_INT,
    OCT_INT,
    BIN_INT,
    INF,
    _inline_table_from(_value_rec(2)),
])

_GAP_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    _GAP_VALUE,
)

_GAP_ARRAY_DOC = st.builds(
    lambda k, v: k + " = [" + v + "]\n",
    KEY,
    st.lists(_GAP_VALUE, min_size=1, max_size=4).map(", ".join),
)

_BOOL_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    BOOLEAN,
)

_NAN_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    NAN,
)

_DEC_INT_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    DEC_INT,
)

_HEX_INT_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    HEX_INT,
)

_LOCAL_DT_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    LOCAL_DATE_TIME,
)

# Inline table with guaranteed non-empty keyvals so inline_table_keyvals_non_empty
# is exercised, plus an empty one for inline_table itself.
_INLINE_TABLE_NONEMPTY = st.builds(
    lambda pairs: "{" + ", ".join(pairs) + "}",
    st.lists(
        st.builds(lambda k, v: k + " = " + v, KEY, _value_rec(2)),
        min_size=1,
        max_size=4,
    ),
)

_INLINE_TABLE_EMPTY = st.just("{}")

_INLINE_TABLE_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    st.one_of([_INLINE_TABLE_NONEMPTY, _INLINE_TABLE_EMPTY]),
)

# New targeted documents for the productions still flagged as gaps:
# inline_table_keyvals_non_empty, ML_LITERAL_STRING, INF, OCT_INT, BIN_INT,
# OFFSET_DATE_TIME, LOCAL_DATE.

_INLINE_NONEMPTY_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    _INLINE_TABLE_NONEMPTY,
)

_ML_LITERAL_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    ML_LITERAL_STRING,
)

_INF_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    INF,
)

_OCT_INT_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    OCT_INT,
)

_BIN_INT_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    BIN_INT,
)

_OFFSET_DT_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    OFFSET_DATE_TIME,
)

_LOCAL_DATE_DOC = st.builds(
    lambda k, v: k + " = " + v + "\n",
    KEY,
    LOCAL_DATE,
)

strategy = st.one_of([
    _full_document(),
    _near_valid(),
    st.just(""),
    COMMENT,
    st.builds(lambda b: b.replace("\n", "\r\n"), _document_body(3)),
    st.builds(lambda k, v: k + " = " + v, KEY, VALUE),
    st.builds(lambda k, d: k + " = " + d, KEY, DEEP_VALUE),
    _GAP_DOC,
    _GAP_ARRAY_DOC,
    _BOOL_DOC,
    _NAN_DOC,
    _DEC_INT_DOC,
    _HEX_INT_DOC,
    _LOCAL_DT_DOC,
    _INLINE_TABLE_DOC,
    # new gap-targeted documents
    _INLINE_NONEMPTY_DOC,
    _ML_LITERAL_DOC,
    _INF_DOC,
    _OCT_INT_DOC,
    _BIN_INT_DOC,
    _OFFSET_DT_DOC,
    _LOCAL_DATE_DOC,
])
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 196,
    "reject": 154
  },
  "acceptance_rate": 0.56,
  "max_nesting_depth": 1709,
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
    "LOCAL_TIME",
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
  "productions_gap": [],
  "cap_distance_mass": 0.041,
  "novelty": 66,
  "divergences": 99,
  "divergence_examples": [
    "b'0 = [[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[['",
    "b\"'\\x019\\x01Ol'.'UfRLT\\xc3\\xbc'.''.'else' = [[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[\"",
    "b'0 = 0000-00-00T00:00:00Z\\n'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.