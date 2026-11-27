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

# A safe set of characters for unquoted keys (parser accepts A-Za-z0-9_-).
UNQUOTED_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"

# Characters that may appear raw in strings (no NUL, avoid breaking quoting).
# Include control chars, high non-ASCII, tabs, etc.
RAW_STRING_CHARS = (
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    " !@#$%^&*()_-+=[]{};:',.<>/?|`~"
    "\t\r\x01\x02\x07\x1b\x7f"
    "éüñ中文日本語Ωλπ→←±"
)

# Escape sequences allowed in basic strings.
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
    # literal strings: no ' and no newline
    return st.text(
        alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        " \"\\\t\r\x01\x02éü中文",
        min_size=0,
        max_size=12,
    )

LITERAL_STRING = st.builds(lambda b: "'" + b + "'", _literal_body())

# Multiline basic string: content between """ ... """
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
    # literal: can contain almost anything except '''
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
    # produce digits with optional underscores between them
    return st.lists(digits, min_size=min_len, max_size=max_len).map(
        lambda ds: "_".join(ds) if len(ds) > 1 else ds[0]
    )

DEC_DIGITS = st.sampled_from("0123456789")

DEC_INT = st.one_of(
    st.integers(min_value=-(2**80), max_value=2**80).map(str),
    st.builds(lambda s, d: s + d, st.sampled_from(["+", "-", ""]), _underscored(DEC_DIGITS, 1, 30)),
    # leading zeros accepted by parser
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
    # digits . digits (exp?)
    st.builds(
        lambda i, f, e: i + f + e,
        _underscored(DEC_DIGITS, 1, 10),
        _frac(),
        st.one_of(st.just(""), _exp()),
    ),
    # digits exp
    st.builds(
        lambda i, e: i + e,
        _underscored(DEC_DIGITS, 1, 10),
        _exp(),
    ),
    # parser-accepted forms: 1. and .5
    st.builds(lambda i: i + ".", _underscored(DEC_DIGITS, 1, 10)),
    st.builds(lambda f: "." + f, _underscored(DEC_DIGITS, 1, 10)),
    # extremes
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

# We build values recursively. Arrays and inline tables recurse.
# Use st.recursive with a leaf set of scalars.

SCALAR = st.one_of([
    STRING,
    INTEGER,
    FLOATING,
    BOOLEAN,
    DATE_TIME,
])

def _array_from(value_strategy):
    # array: '[' (comment_or_nl value nl_or_comment (',' ...)?) ']'
    # To keep things manageable we build elements joined with commas, optionally
    # with trailing comma, optional whitespace/newlines/comments.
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
    # { key = value, ... }  (no newlines inside; trailing comma allowed by parser)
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
    # depth-bounded recursive value
    if depth <= 0:
        return SCALAR
    inner = _value_rec(depth - 1)
    return st.one_of([
        SCALAR,
        _array_from(inner),
        _inline_table_from(inner),
    ])

# Depth band concentrated in 1..40 for values, plus a rare deep case.
VALUE = st.one_of([
    _value_rec(3),
    _value_rec(8),
    _value_rec(20),
])

# A "deep" value: nested arrays up to ~1500-2048 deep (rare).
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
        # unterminated basic string
        st.builds(lambda k, s: k + ' = "' + s, KEY, _basic_string_body()),
        # unterminated literal string
        st.builds(lambda k, s: k + " = '" + s, KEY, _literal_body()),
        # missing closing bracket in array
        st.builds(lambda k, v: k + " = [" + v, KEY, value),
        # doubled delimiters
        st.builds(lambda k, v: k + " = [" + v + "]]", KEY, value),
        st.builds(lambda k, v: k + " = [[" + v + "]", KEY, value),
        # missing equals
        st.builds(lambda k, v: k + " " + v, KEY, value),
        # stray token
        st.builds(lambda k, v: k + " = " + v + " @", KEY, value),
        # newline inside inline table
        st.builds(lambda k, v: k + " = {a = " + v + "\n}", KEY, value),
        # invalid escape
        st.builds(lambda k: k + ' = "\\q"', KEY),
        # bare unicode key
        st.builds(lambda v: "é = " + v, value),
        # value on next line
        st.builds(lambda k, v: k + " =\n" + v, KEY, value),
        # duplicate key (two lines)
        st.builds(lambda k, v: k + " = " + v + "\n" + k + " = " + v, KEY, value),
        # duplicate table
        st.builds(lambda k: "[" + k + "]\n[" + k + "]", KEY),
    ])

# ---------- assemble the top-level strategy ----------

def _full_document():
    body = st.one_of([
        _document_body(2),
        _document_body(5),
        _document_body(10),
    ])
    # occasionally a deep value
    deep = st.builds(lambda k, d: k + " = " + d, KEY, DEEP_VALUE)
    return st.one_of([body, deep])

def _near_valid():
    value = _value_rec(3)
    return _malformed(value)

# Targeted structural documents to exercise table/array-table and key parsing.
def _structured_document():
    header = _table_line()
    kv = _keyval_line(_value_rec(4))
    line = st.one_of([header, kv, COMMENT])
    return st.builds(
        lambda lines: "\n".join(lines),
        st.lists(line, min_size=1, max_size=10),
    )

# Documents that exercise table scoping: a table header followed by keyvals,
# and array-of-tables followed by keyvals.
def _scoped_document():
    def build(hdr, kvs, hdr2, kvs2):
        parts = [hdr] + kvs
        if hdr2:
            parts += [hdr2] + kvs2
        return "\n".join(parts)
    kv = _keyval_line(_value_rec(3))
    return st.builds(
        build,
        _table_line(),
        st.lists(kv, min_size=0, max_size=5),
        st.one_of(st.just(""), _table_line()),
        st.lists(kv, min_size=0, max_size=5),
    )

# NEW: richer documents that mix tables, array-of-tables, nested dotted keys,
# comments, and blank lines to exercise more parser branches.
def _rich_document():
    def kv():
        return _keyval_line(_value_rec(4))
    def hdr():
        return _table_line()
    def line():
        return st.one_of([
            kv(),
            hdr(),
            COMMENT,
            st.just(""),
        ])
    return st.builds(
        lambda lines, nl: nl.join(lines),
        st.lists(line(), min_size=2, max_size=20),
        st.sampled_from(["\n", "\r\n"]),
    )

# NEW: nested table / array-of-table interleavings with dotted keys.
def _nested_tables_document():
    def build(parts):
        return "\n".join(parts)
    def seg():
        return st.one_of([
            _table_line(),
            _array_table_header(),
            _keyval_line(_value_rec(3)),
            COMMENT,
        ])
    return st.builds(
        build,
        st.lists(seg(), min_size=3, max_size=15),
    )

# IMPROVEMENT: generate more structurally diverse documents that exercise
# table scoping, dotted keys, array-of-tables, inline tables, and nested
# arrays together, which are the branches most likely to be under-covered.
def _grammar_document():
    def kv():
        return _keyval_line(_value_rec(4))

    def header():
        return _table_line()

    def section():
        # a table/array-table header followed by 0..4 keyvals
        return st.builds(
            lambda h, kvs: [h] + kvs,
            header(),
            st.lists(kv(), min_size=0, max_size=4),
        )

    def top_kv():
        return kv()

    def build(prefix_kvs, sections, suffix_kvs):
        lines = list(prefix_kvs)
        for sec in sections:
            lines.extend(sec)
        lines.extend(suffix_kvs)
        return "\n".join(lines)

    return st.builds(
        build,
        st.lists(top_kv(), min_size=0, max_size=3),
        st.lists(section(), min_size=0, max_size=4),
        st.lists(top_kv(), min_size=0, max_size=2),
    )

# IMPROVEMENT: documents that stress dotted keys and inline tables together
# with arrays, which exercise the most complex parsing paths.
def _dotted_inline_document():
    def dotted_kv():
        return st.builds(
            lambda k, v: k + " = " + v,
            DOTTED_KEY,
            _value_rec(4),
        )

    def inline_table_value():
        return _inline_table_from(_value_rec(3))

    def array_value():
        return _array_from(_value_rec(3))

    def line():
        return st.one_of([
            dotted_kv(),
            st.builds(lambda k, v: k + " = " + v, KEY, inline_table_value()),
            st.builds(lambda k, v: k + " = " + v, KEY, array_value()),
            COMMENT,
            st.just(""),
        ])

    return st.builds(
        lambda lines: "\n".join(lines),
        st.lists(line(), min_size=1, max_size=15),
    )

strategy = st.one_of([
    _full_document(),
    _near_valid(),
    # empty document
    st.just(""),
    # comment-only
    COMMENT,
    # document with no trailing newline (already covered) / CRLF
    st.builds(lambda b: b.replace("\n", "\r\n"), _document_body(3)),
    # a single key/value with an extreme value
    st.builds(lambda k, v: k + " = " + v, KEY, VALUE),
    # top-level deep array value
    st.builds(lambda k, d: k + " = " + d, KEY, DEEP_VALUE),
    # NEW: targeted structural / scoping documents for better branch coverage
    _structured_document(),
    _scoped_document(),
    # NEW: richer documents mixing tables, array-of-tables, comments, blanks
    _rich_document(),
    _nested_tables_document(),
    # NEW: grammar-shaped documents with sections and dotted keys
    _grammar_document(),
    _dotted_inline_document(),
])
```