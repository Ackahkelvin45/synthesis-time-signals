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

# Targeted inputs for poorly-covered parser paths:
# - toml_utf8_to_ucs / norm_lit_str: exercise UTF-8 decoding and literal-string
#   normalization with multibyte chars, BOMs, and escaped/raw content.
# - toml_timestamp_at: feed a wide variety of timestamp shapes, including
#   near-miss shapes that probe the timestamp recognizer's branches.
# - toml_rtos: string-to-owner paths triggered by keys/strings with unicode.

_UTF8_SPECIALS = st.sampled_from([
    "\ufeff",          # BOM
    "\u00e9",          # 2-byte
    "\u4e2d",          # 3-byte
    "\U0001f600",      # 4-byte emoji
    "\u0080",          # boundary
    "\u07ff",          # 2-byte max
    "\u0800",          # 3-byte min
    "\uffff",          # 3-byte max
    "\U00010000",      # 4-byte min
    "\U0010ffff",      # 4-byte max
])

def _unicode_string():
    # strings carrying multibyte UTF-8 that exercise utf8_to_ucs + norm_lit_str
    return st.builds(
        lambda pre, mid, post, quote: quote + pre + mid + post + quote,
        st.text(alphabet="abcéü中", min_size=0, max_size=4),
        _UTF8_SPECIALS,
        st.text(alphabet="abcéü中\\\t", min_size=0, max_size=4),
        st.sampled_from(['"', "'"]),
    )

def _utf8_literal_string():
    # literal string with embedded multibyte chars, including CR/LF for
    # normalization paths.
    return st.builds(
        lambda body: "'" + body + "'",
        st.text(alphabet="abcéü中\t\r\n", min_size=0, max_size=12),
    )

def _timestamp_probe():
    # many timestamp shapes to hit toml_timestamp_at branches
    return st.one_of([
        # date-only with varying widths
        st.builds(
            lambda y, m, d: y + "-" + m + "-" + d,
            st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        ),
        # time-only
        st.builds(
            lambda h, m, s, f: h + ":" + m + ":" + s + f,
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.one_of(
                st.just(""),
                st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=0, max_size=9)),
            ),
        ),
        # full date-time with offset variations
        st.builds(
            lambda d, sep, t, off: d + sep + t + off,
            st.builds(
                lambda y, m, dd: y + "-" + m + "-" + dd,
                st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n),
                st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
                st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            ),
            st.sampled_from(["T", "t", " "]),
            st.builds(
                lambda h, m, s, f: h + ":" + m + ":" + s + f,
                st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
                st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
                st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
                st.one_of(st.just(""), st.builds(lambda x: "." + x, st.text(alphabet="0123456789", min_size=0, max_size=9))),
            ),
            st.one_of(
                st.just(""),
                st.just("Z"),
                st.just("z"),
                st.builds(
                    lambda sg, h, m: sg + h + ":" + m,
                    st.sampled_from(["+", "-"]),
                    st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
                    st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
                ),
                st.builds(
                    lambda sg, h: sg + h,
                    st.sampled_from(["+", "-"]),
                    st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
                ),
            ),
        ),
        # near-miss shapes: too few/many digits, wrong separators
        st.sampled_from([
            "9999-99-99T99:99:99.999999999Z",
            "0000-00-00T00:00:00.0+99:99",
            "2020-1-1",
            "2020-01-1",
            "2020-1-01",
            "20-01-01",
            "2020-01-01T",
            "2020-01-01T1",
            "2020-01-01T1:",
            "2020-01-01T1:2",
            "2020-01-01T1:2:",
            "2020-01-01T1:2:3",
            "2020-01-01T01:02:03.",
            "2020-01-01T01:02:03.1234567890123",
            "12:34",
            "12:34:56",
            "12:34:56.",
            "2020-01-01 01:02:03",
            "2020-01-01t01:02:03z",
        ]),
    ])

def _utf8_document():
    # documents exercising unicode keys/values and timestamps together
    return st.builds(
        lambda k1, v1, k2, v2, ts: (
            k1 + ' = "' + v1 + '"\n'
            + k2 + " = '" + v2 + "'\n"
            + "ts = " + ts
        ),
        st.text(alphabet="abcéü中", min_size=1, max_size=6),
        st.text(alphabet="abcéü中\\\t", min_size=0, max_size=8),
        st.text(alphabet="abcéü中", min_size=1, max_size=6),
        st.text(alphabet="abcéü中\t\r", min_size=0, max_size=8),
        _timestamp_probe(),
    )

def _unicode_heavy():
    return st.one_of([
        _unicode_string(),
        _utf8_literal_string(),
        _utf8_document(),
        st.builds(lambda k, ts: k + " = " + ts, KEY, _timestamp_probe()),
        st.builds(lambda ts: "ts = " + ts, _timestamp_probe()),
    ])

# ---------- improved targeted coverage ----------

# Exercise toml_utf8_to_ucs and norm_lit_str with raw multibyte content,
# BOMs, and literal strings that require normalization (CRLF, tabs).
_RAW_UTF8_BYTES = st.sampled_from([
    "\ufeff",
    "\u00e9",
    "\u4e2d",
    "\U0001f600",
    "\u0080",
    "\u07ff",
    "\u0800",
    "\uffff",
    "\U00010000",
    "\U0010ffff",
    "\u00c3\u00a9",  # mojibake-looking
    "\u00e2\u0080\u0099",
])

def _utf8_raw_string():
    # basic and literal strings containing raw multibyte sequences that
    # force toml_utf8_to_ucs to walk the byte stream.
    return st.builds(
        lambda pre, mid, post, quote: quote + pre + mid + post + quote,
        st.text(alphabet="abc", min_size=0, max_size=3),
        _RAW_UTF8_BYTES,
        st.text(alphabet="abc", min_size=0, max_size=3),
        st.sampled_from(['"', "'"]),
    )

def _norm_lit_probe():
    # literal strings whose content requires normalization: CRLF, lone CR,
    # tabs, and mixed multibyte content. norm_lit_str is exercised when
    # literal strings are processed.
    return st.one_of([
        st.builds(
            lambda body: "'" + body + "'",
            st.text(alphabet="abcéü中\r\n\t", min_size=0, max_size=16),
        ),
        st.builds(
            lambda body: "'''" + body + "'''",
            st.text(alphabet="abcéü中\r\n\t", min_size=0, max_size=24),
        ),
        st.builds(
            lambda a, b: "'" + a + "\r\n" + b + "'",
            st.text(alphabet="abcé", min_size=0, max_size=4),
            st.text(alphabet="ü中", min_size=0, max_size=4),
        ),
    ])

def _rtos_probe():
    # toml_rtos is the string-to-owner path; exercise it with keys and
    # values that carry unicode and escapes.
    return st.builds(
        lambda k, v: k + " = " + v,
        st.one_of([
            st.text(alphabet="abcéü中", min_size=1, max_size=6),
            st.builds(
                lambda pre, post: pre + "é" + post,
                st.text(alphabet="abc", min_size=0, max_size=3),
                st.text(alphabet="abc", min_size=0, max_size=3),
            ),
        ]),
        st.one_of([
            _unicode_string(),
            _utf8_raw_string(),
            _norm_lit_probe(),
        ]),
    )

def _timestamp_at_probe():
    # Concentrate on toml_timestamp_at branches: every prefix length of a
    # canonical timestamp plus near-miss shapes.
    canonical = "2020-01-02T03:04:05.678Z"
    prefixes = st.sampled_from([canonical[:i] for i in range(0, len(canonical) + 1)])
    near = st.sampled_from([
        "2020-01-02",
        "2020-01-02T",
        "2020-01-02T03",
        "2020-01-02T03:",
        "2020-01-02T03:04",
        "2020-01-02T03:04:",
        "2020-01-02T03:04:05",
        "2020-01-02T03:04:05.",
        "2020-01-02T03:04:05.6",
        "2020-01-02T03:04:05Z",
        "2020-01-02T03:04:05+00:00",
        "2020-01-02T03:04:05-00:00",
        "2020-01-02 03:04:05",
        "2020-01-02t03:04:05z",
        "03:04:05",
        "03:04:05.678",
        "03:04:05Z",
        "2020-13-40",
        "2020-01-02T25:61:61",
        "9999-12-31T23:59:59.999999999+99:99",
    ])
    return st.builds(lambda ts: "ts = " + ts, st.one_of(prefixes, near))

def _utf8_document_heavy():
    # documents that combine raw multibyte strings, literal normalization
    # probes, and timestamp probes in a single input.
    return st.builds(
        lambda k1, v1, k2, v2, ts: (
            k1 + " = " + v1 + "\n"
            + k2 + " = " + v2 + "\n"
            + "ts = " + ts
        ),
        st.text(alphabet="abcéü中", min_size=1, max_size=6),
        _utf8_raw_string(),
        st.text(alphabet="abcéü中", min_size=1, max_size=6),
        _norm_lit_probe(),
        _timestamp_probe(),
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
    # targeted coverage for utf8/timestamp/normalization paths
    _unicode_heavy(),
    # improved targeted coverage for the least-covered functions
    _utf8_raw_string(),
    _norm_lit_probe(),
    _rtos_probe(),
    _timestamp_at_probe(),
    _utf8_document_heavy(),
])
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 67.65,
  "region_coverage_pct": 68.69,
  "least_covered_functions": [
    "toml_utf8_to_ucs (0% of branches)",
    "toml_parse_file (0% of branches)",
    "norm_lit_str (0% of branches)",
    "toml_rtos (0% of branches)",
    "toml_timestamp_at (0% of branches)"
  ]
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.