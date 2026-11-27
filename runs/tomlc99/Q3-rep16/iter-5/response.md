```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Low-level character / fragment strategies
# ---------------------------------------------------------------------------

_ascii_letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_digits = "0123456789"
_bare_key_chars = _ascii_letters + _digits + "-_"

# Characters that may appear raw inside a basic string (per grammar: not " \ newline).
# We deliberately include raw control bytes (except NUL, which the harness skips).
def _basic_string_body_char():
    # Avoid NUL (0x00) entirely; allow other control bytes, tabs, high unicode.
    return st.characters(
        blacklist_characters='"\n\\\x00',
        blacklist_categories=(),  # allow everything else incl. control
    )

def _literal_string_body_char():
    return st.characters(
        blacklist_characters="'\n\x00",
        blacklist_categories=(),
    )

def _ml_basic_string_body_char():
    # Multiline basic: raw newlines allowed, but not a lone backslash or quote triples.
    return st.characters(
        blacklist_characters='\\\x00',
        blacklist_categories=(),
    )

def _ml_literal_string_body_char():
    return st.characters(
        blacklist_characters="\x00",
        blacklist_categories=(),
    )

# Escape sequences valid in basic strings.
_escapes = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    st.integers(min_value=0, max_value=0x10FFFF).map(
        lambda n: "\\u%04x" % n if n <= 0xFFFF else "\\U%08x" % n
    ),
    # embedded NUL escape is explicitly fine
    st.just("\\u0000"),
)

def _basic_string_fragment():
    return st.one_of(
        _basic_string_body_char(),
        _escapes,
        st.just("\\\n"),  # line-ending backslash in ML basic string
    )

# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

_unquoted_key = st.text(alphabet=_bare_key_chars, min_size=1, max_size=12)

def _quoted_key_basic():
    return st.lists(_basic_string_fragment(), max_size=8).map(lambda xs: '"' + "".join(xs) + '"')

def _quoted_key_literal():
    return st.lists(_literal_string_body_char(), max_size=8).map(
        lambda xs: "'" + "".join(xs) + "'"
    )

_simple_key = st.one_of(_unquoted_key, _quoted_key_basic(), _quoted_key_literal())

def _dotted_key():
    return st.lists(_simple_key, min_size=2, max_size=4).map(lambda xs: ".".join(xs))

_key = st.one_of(_simple_key, _dotted_key())

# ---------------------------------------------------------------------------
# Scalars
# ---------------------------------------------------------------------------

def _decimal_int():
    return st.one_of(
        st.integers(min_value=-(10**30), max_value=10**30).map(str),
        st.integers(min_value=-(2**63) - 1, max_value=2**64).map(str),
        # leading zeros (accepted deviation)
        st.integers(min_value=0, max_value=10**6).map(lambda n: "00" + str(n)),
        st.just("0"),
        st.just("+0"),
        st.just("-0"),
    )

def _underscored_int():
    digits = st.integers(min_value=0, max_value=9).map(str)
    return st.lists(digits, min_size=2, max_size=8).map(lambda ds: "_".join(ds))

_hex_int = st.lists(
    st.sampled_from("0123456789abcdefABCDEF"), min_size=1, max_size=16
).map(lambda ds: "0x" + "".join(ds))

_oct_int = st.lists(
    st.sampled_from("01234567"), min_size=1, max_size=16
).map(lambda ds: "0o" + "".join(ds))

_bin_int = st.lists(
    st.sampled_from("01"), min_size=1, max_size=32
).map(lambda ds: "0b" + "".join(ds))

_integer = st.one_of(
    _decimal_int(),
    _underscored_int(),
    _hex_int,
    _oct_int,
    _bin_int,
)

def _float():
    sign = st.sampled_from(["", "+", "-"])
    exp = st.one_of(
        st.just(""),
        st.integers(min_value=-400, max_value=400).map(lambda n: "e%d" % n if n >= 0 else "e-%d" % (-n)),
    )
    frac_digits = st.lists(st.sampled_from(_digits), min_size=1, max_size=8).map("".join)
    int_digits = st.lists(st.sampled_from(_digits), min_size=1, max_size=8).map("".join)

    well_formed = st.builds(
        lambda s, i, f, e: s + i + "." + f + e,
        sign, int_digits, frac_digits, exp,
    )
    # deviations: trailing dot, leading dot
    trailing_dot = st.builds(lambda s, i, e: s + i + "." + e, sign, int_digits, exp)
    leading_dot = st.builds(lambda s, f, e: s + "." + f + e, sign, frac_digits, exp)
    huge_exp = st.builds(lambda s, i, f: s + i + "." + f + "e309", sign, int_digits, frac_digits)

    return st.one_of(
        well_formed,
        trailing_dot,
        leading_dot,
        huge_exp,
        st.just("1e309"),
        st.just("-1e309"),
        st.just("0.0"),
        st.just("-0.0"),
    )

_inf_nan = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

_floating_point = st.one_of(_float(), _inf_nan)

_boolean = st.sampled_from(["true", "false"])

# ---------------------------------------------------------------------------
# Date-times
# ---------------------------------------------------------------------------

def _two_digits():
    return st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)

def _year():
    return st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)

_full_date = st.builds(
    lambda y, m, d: "%s-%s-%s" % (y, m, d),
    _year(), _two_digits(), _two_digits(),
)

_partial_time = st.builds(
    lambda h, m, s, f: "%s:%s:%s%s" % (h, m, s, f),
    _two_digits(), _two_digits(), _two_digits(),
    st.one_of(st.just(""), st.lists(st.sampled_from(_digits), min_size=1, max_size=6)
              .map(lambda ds: "." + "".join(ds))),
)

_offset = st.one_of(
    st.just("Z"),
    st.builds(lambda s, h, m: "%s%s:%s" % (s, h, m),
              st.sampled_from(["+", "-"]), _two_digits(), _two_digits()),
)

_delim = st.sampled_from(["T", "t", " "])

_offset_date_time = st.builds(
    lambda d, delim, t, off: "%s%s%s%s" % (d, delim, t, off),
    _full_date, _delim, _partial_time, _offset,
)

_local_date_time = st.builds(
    lambda d, delim, t: "%s%s%s" % (d, delim, t),
    _full_date, _delim, _partial_time,
)

_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(
    _offset_date_time, _local_date_time, _local_date, _local_time,
)

# ---------------------------------------------------------------------------
# Strings
# ---------------------------------------------------------------------------

_basic_string = st.lists(_basic_string_fragment(), max_size=10).map(
    lambda xs: '"' + "".join(xs) + '"'
)

_literal_string = st.lists(_literal_string_body_char(), max_size=10).map(
    lambda xs: "'" + "".join(xs) + "'"
)

_ml_basic_string = st.lists(
    st.one_of(_ml_basic_string_body_char(), _escapes, st.just("\\\n")),
    max_size=12,
).map(lambda xs: '"""' + "".join(xs) + '"""')

_ml_literal_string = st.lists(_ml_literal_string_body_char(), max_size=12).map(
    lambda xs: "'''" + "".join(xs) + "'''"
)

_string = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string,
    st.just('""'), st.just("''"),
)

# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# ---------------------------------------------------------------------------

def _scalar():
    return st.one_of(
        _string, _integer, _floating_point, _boolean, _date_time,
    )

def _value_strategy(draw_scalar, draw_array, draw_inline):
    return st.one_of(draw_scalar, draw_array, draw_inline)

def _array_elements(value):
    # values separated by comma, optional whitespace/newlines/comments
    sep = st.one_of(
        st.just(", "),
        st.just(","),
        st.just(",\n"),
        st.just(" ,\n  "),
        st.just(",\n# comment\n"),
    )
    return st.lists(
        st.tuples(sep, value).map(lambda t: t[0] + t[1]),
        max_size=4,
    )

def _make_array(value):
    def build(inner):
        elems = _array_elements(value)
        return st.one_of(
            st.just("[]"),
            st.just("[ ]"),
            st.just("[\n]"),
            elems.map(lambda xs: "[" + "".join(xs) + "]"),
            elems.map(lambda xs: "[" + "".join(xs) + ",]"),
            elems.map(lambda xs: "[\n" + "".join(xs) + "\n]"),
            st.tuples(st.just("["), inner, st.just("]")).map(lambda t: t[0] + t[1] + t[2]),
        )
    return build

def _make_inline_table(value, key):
    def build(inner):
        def entry(k):
            return st.tuples(k, value).map(lambda t: t[0] + " = " + t[1])
        pairs = st.lists(
            st.tuples(entry(key), st.just(", ")).map(lambda t: t[0] + t[1]),
            max_size=3,
        )
        return st.one_of(
            st.just("{}"),
            st.just("{ }"),
            pairs.map(lambda xs: "{" + "".join(xs) + "}"),
            pairs.map(lambda xs: "{" + "".join(xs) + ",}"),
            st.tuples(st.just("{"), inner, st.just("}")).map(lambda t: t[0] + t[1] + t[2]),
        )
    return build

# Build the recursive value strategy.
_value = st.recursive(
    _scalar(),
    lambda children: st.one_of(
        _make_array(children)(children),
        _make_inline_table(children, _key)(children),
    ),
    max_leaves=20,
)

# A separate deep-nesting focus: arrays nested up to ~2000 levels.
def _deep_array_value():
    depth = st.integers(min_value=1500, max_value=2048)
    inner = st.one_of(_scalar(), st.just("[]"))
    return st.builds(
        lambda d, v: "[" * d + v + "]" * d,
        depth, inner,
    )

def _deep_inline_value():
    depth = st.integers(min_value=100, max_value=1500)
    return st.builds(
        lambda d: "{" + ("a = " * 0) + "a = " + "{" * 0 + "" + "}" * 0 + "}",
        depth,
    )

# ---------------------------------------------------------------------------
# Document structure: key/value lines, tables, arrays of tables
# ---------------------------------------------------------------------------

def _comment():
    return st.one_of(
        st.just(""),
        st.lists(
            st.characters(blacklist_characters="\n\x00", blacklist_categories=()),
            max_size=12,
        ).map(lambda xs: "#" + "".join(xs)),
    )

def _line_ending():
    return st.sampled_from(["\n", "\r\n", "\n", "\n"])

def _key_value_line():
    return st.tuples(_key, _value, _comment(), _line_ending()).map(
        lambda t: t[0] + " = " + t[1] + t[2] + t[3]
    )

def _table_header():
    return st.tuples(
        st.just("["), _key, st.just("]"), _comment(), _line_ending()
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])

def _array_table_header():
    return st.tuples(
        st.just("[["), _key, st.just("]]"), _comment(), _line_ending()
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])

def _empty_table():
    return st.tuples(st.just("["), _key, st.just("]"), _line_ending()).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )

def _expression():
    return st.one_of(
        _key_value_line(),
        _table_header(),
        _array_table_header(),
        _comment().map(lambda c: c + "\n"),
        st.just("\n"),
    )

def _document():
    return st.lists(_expression(), max_size=8).map(lambda xs: "".join(xs))

# ---------------------------------------------------------------------------
# Malformed / near-valid inputs
# ---------------------------------------------------------------------------

def _malformed():
    return st.one_of(
        # unterminated basic string
        st.just('a = "unterminated'),
        st.just('a = "x\\'),
        # unterminated literal string
        st.just("a = 'unterminated"),
        # unterminated multiline
        st.just('a = """abc'),
        st.just("a = '''abc"),
        # missing equals
        st.just("a 1"),
        st.just("a = "),
        st.just("= 1"),
        # doubled delimiters
        st.just("a = [[1]]"),
        st.just("a = {b = 1}}"),
        st.just("[t]]"),
        st.just("[[t]"),
        st.just("[t"),
        st.just("a = [1, 2"),
        st.just("a = {b = 1"),
        # stray tokens
        st.just("a = @"),
        st.just("a = 1 2"),
        st.just("a = true false"),
        st.just("@ = 1"),
        st.just("a = 1\n@"),
        # newline inside inline table (rejected)
        st.just("a = {b = 1,\nc = 2}"),
        st.just("a = {\nb = 1}"),
        # invalid escape
        st.just('a = "\\q"'),
        # value on next line
        st.just("a =\n1"),
        # duplicate keys
        st.just("a = 1\na = 2"),
        st.just("[t]\na = 1\n[t]\nb = 2"),
        st.just("[[t]]\n[[t]]\n[t]"),
        # non-ASCII bare key
        st.just("caf\u00e9 = 1"),
        # bare key with invalid char
        st.just("a.b c = 1"),
        st.just("a$ = 1"),
        # empty key
        st.just(" = 1"),
        st.just("= 1"),
        # doubled comma
        st.just("a = [1,,2]"),
        st.just("a = {b = 1,, c = 2}"),
        # missing comma in array
        st.just("a = [1 2]"),
        # trailing junk after value
        st.just("a = 1 junk"),
        st.just("a = 1 # ok\njunk"),
    )

# ---------------------------------------------------------------------------
# Compose final strategy
# ---------------------------------------------------------------------------

def _edge_case_documents():
    return st.one_of(
        st.just(""),
        st.just("\n"),
        st.just("# only a comment\n"),
        st.just("# comment without newline"),
        st.just("[t]\n"),
        st.just("[[a]]\n"),
        st.just('"" = 1\n'),
        st.just("a = 007\n"),
        st.just("a = 1.\n"),
        st.just("a = .5\n"),
        st.just("a = 1979-02-30\n"),
        st.just("a = {b = 1,}\n"),
        st.just('a = "x\x01y"\n'),
        st.just("# control \x01 in comment\n"),
        st.just("a = 1_000\n"),
        st.just("a = 1e309\n"),
        st.just("a = inf\n"),
        st.just("a = -nan\n"),
        st.just("a = 0x1_F\n"),
        st.just("a = 0o7_7\n"),
        st.just("a = 0b1_0\n"),
        st.just("a = 1979-05-27 07:32:00Z\n"),
        st.just("a = 07:32:00.999\n"),
        st.just("a = 1979-05-27T07:32:00\n"),
        st.just("a = 1979-05-27\n"),
        st.just("a = [1, 'two', 3.0, true]\n"),
        st.just("a = []\n"),
        st.just("a = {}\n"),
        st.just("a = { }\n"),
        st.just("a = {b = {c = {d = 1}}}\n"),
        st.just("a = [[[[1]]]]\n"),
        st.just("a = [\n  1,\n  # comment\n  2,\n]\n"),
        st.just("a = '''\nmulti\nline'''\n"),
        st.just('a = """\nmulti\\\nline"""\n'),
        st.just('a = "\\u0000"\n'),
        st.just('a = "\\U0001F600"\n'),
        st.just("a.b.c = 1\n"),
        st.just("[a.b.c]\nd = 1\n"),
        st.just("[[a.b]]\n"),
        st.just("a = 1"),  # no trailing newline
        st.just("a = \t1\t\n"),
        st.just("a\t=\t1\n"),
        st.just("\ta = 1\n"),
        st.just("a = 1\r\n"),
        _deep_array_value(),
    )

# ---------------------------------------------------------------------------
# IMPROVEMENT: target under-covered functions with focused inputs.
#   - toml_utf8_to_ucs / norm_lit_str: exercise raw UTF-8 bytes, BOM,
#     multi-byte sequences, invalid UTF-8, and literal strings with
#     backslashes that must NOT be unescaped.
#   - toml_rtos / toml_timestamp_at: exercise full/partial timestamps
#     with fractional seconds, offsets, and out-of-range components.
# ---------------------------------------------------------------------------

_utf8_bytes = st.one_of(
    st.just(b"\xef\xbb\xbf"),               # UTF-8 BOM
    st.just(b"\xff"),                       # invalid lead byte
    st.just(b"\xc3"),                       # truncated 2-byte seq
    st.just(b"\xe2\x82"),                   # truncated 3-byte seq
    st.just(b"\xf0\x9f\x98"),               # truncated 4-byte seq
    st.just(b"\xed\xa0\x80"),               # UTF-16 surrogate (invalid UTF-8)
    st.just(b"\xc0\xaf"),                   # overlong encoding
    st.just(b"\xf4\x90\x80\x80"),           # > U+10FFFF
    st.integers(min_value=0x80, max_value=0xFF).map(bytes),
    st.tuples(
        st.integers(min_value=0xC2, max_value=0xDF),
        st.integers(min_value=0x80, max_value=0xBF),
    ).map(lambda t: bytes(t)),
    st.tuples(
        st.integers(min_value=0xE0, max_value=0xEF),
        st.integers(min_value=0x80, max_value=0xBF),
        st.integers(min_value=0x80, max_value=0xBF),
    ).map(lambda t: bytes(t)),
    st.tuples(
        st.integers(min_value=0xF0, max_value=0xF4),
        st.integers(min_value=0x80, max_value=0xBF),
        st.integers(min_value=0x80, max_value=0xBF),
        st.integers(min_value=0x80, max_value=0xBF),
    ).map(lambda t: bytes(t)),
)

def _utf8_focused():
    # Embed raw byte sequences inside otherwise-valid documents. We use
    # latin-1 decoding so the resulting str carries the exact bytes when
    # re-encoded by the harness (a common fuzzing convention).
    payload = st.lists(_utf8_bytes, min_size=1, max_size=6).map(b"".join)
    return payload.map(
        lambda b: (b"k = \"" + b + b"\"\n").decode("latin-1")
    )

def _literal_str_focused():
    # Literal strings must not process escapes: backslashes stay raw.
    body = st.lists(
        st.one_of(
            st.sampled_from(["\\", "\\\\", "\\n", "\\u0041", "\\t", "'", '"', " "]),
            st.characters(blacklist_characters="'\n\x00", blacklist_categories=()),
        ),
        min_size=1, max_size=12,
    ).map(lambda xs: "".join(xs))
    return st.builds(
        lambda b: "k = '" + b + "'\n",
        body,
    )

def _timestamp_focused():
    # Exercise the timestamp parser specifically: fractional seconds,
    # offsets, and boundary / out-of-range components.
    year = st.one_of(
        st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n),
        st.just("0000"), st.just("9999"), st.just("10000"),
    )
    month = st.one_of(
        st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        st.just("00"), st.just("13"), st.just("12"),
    )
    day = st.one_of(
        st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        st.just("00"), st.just("31"), st.just("32"),
    )
    hh = st.one_of(
        st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        st.just("23"), st.just("24"),
    )
    mm = st.one_of(
        st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        st.just("59"), st.just("60"),
    )
    ss = st.one_of(
        st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        st.just("59"), st.just("60"),
    )
    frac = st.one_of(
        st.just(""),
        st.lists(st.sampled_from(_digits), min_size=1, max_size=12)
          .map(lambda ds: "." + "".join(ds)),
    )
    off = st.one_of(
        st.just(""),
        st.just("Z"), st.just("z"),
        st.builds(
            lambda s, h, m: "%s%s:%s" % (s, h, m),
            st.sampled_from(["+", "-"]), hh, mm,
        ),
        st.just("+99:99"),
        st.just("-00:00"),
    )
    delim = st.sampled_from(["T", "t", " "])
    full = st.builds(
        lambda y, mo, d, dl, h, mi, s, f, o:
            "%s-%s-%s%s%s:%s:%s%s%s" % (y, mo, d, dl, h, mi, s, f, o),
        year, month, day, delim, hh, mm, ss, frac, off,
    )
    date_only = st.builds(
        lambda y, mo, d: "%s-%s-%s" % (y, mo, d),
        year, month, day,
    )
    time_only = st.builds(
        lambda h, mi, s, f: "%s:%s:%s%s" % (h, mi, s, f),
        hh, mm, ss, frac,
    )
    return st.one_of(full, date_only, time_only).map(
        lambda v: "ts = " + v + "\n"
    )

# --- Additional focused generators targeting zero-coverage functions ---

def _norm_lit_str_focused():
    # Hit norm_lit_str: literal strings with raw backslashes, embedded
    # quotes, control chars, and multi-line literal strings where the
    # normalizer must strip leading newline and preserve backslashes.
    raw_backslashes = st.lists(
        st.sampled_from(["\\", "\\\\", "\\n", "\\t", "\\u0041", "\\x00"]),
        min_size=1, max_size=6,
    ).map(lambda xs: "".join(xs))
    inner = st.one_of(
        raw_backslashes,
        st.lists(_literal_string_body_char(), min_size=1, max_size=8)
          .map(lambda xs: "".join(xs)),
        st.just(""),
    )
    single = st.builds(lambda b: "k = '" + b + "'\n", inner)
    # Multi-line literal: leading newline trim path.
    ml_body = st.lists(
        st.one_of(
            st.just("\n"),
            st.just("\\"),
            st.just("\\\\"),
            st.just("'"),
            st.characters(blacklist_characters="\x00", blacklist_categories=()),
        ),
        min_size=0, max_size=10,
    ).map(lambda xs: "".join(xs))
    ml = st.builds(
        lambda b: "k = '''" + b + "'''\n",
        ml_body,
    )
    return st.one_of(single, ml)

def _toml_rtos_focused():
    # Hit toml_rtos: parse ints/floats/bools/datetimes from strings.
    # Target the string-to-scalar conversion path with many shapes.
    ints = st.one_of(
        st.integers(min_value=-(2**63), max_value=2**63).map(str),
        st.just("0x7fffffffffffffff"),
        st.just("-0x8000000000000000"),
        st.just("0xFFFFFFFFFFFFFFFF"),
        st.just("0o777777777777777777777"),
        st.just("0b1111111111111111111111111111111111111111111111111111111111111111"),
        st.just("+9223372036854775807"),
        st.just("-9223372036854775808"),
    )
    floats = st.one_of(
        st.just("1.0"), st.just("-0.0"), st.just("+1.5e10"),
        st.just("6.626e-34"), st.just("1e308"), st.just("1e-308"),
        st.just("inf"), st.just("-inf"), st.just("nan"),
        st.just("+inf"), st.just("-nan"),
    )
    bools = st.sampled_from(["true", "false"])
    dts = st.one_of(
        st.just("1979-05-27T07:32:00Z"),
        st.just("1979-05-27T00:32:00-07:00"),
        st.just("1979-05-27T00:32:00.999999-07:00"),
        st.just("1979-05-27 07:32:00Z"),
        st.just("1979-05-27T07:32:00"),
        st.just("1979-05-27"),
        st.just("07:32:00"),
        st.just("00:32:00.999999"),
    )
    val = st.one_of(ints, floats, bools, dts)
    return st.builds(lambda v: "x = " + v + "\n", val)

def _toml_rtots_focused():
    # Hit toml_rtots: parse timestamp strings into struct tm.
    # Vary fractional precision and offset presence/absence.
    year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
    mo = st.integers(min_value=1, max_value=12).map(lambda n: "%02d" % n)
    dy = st.integers(min_value=1, max_value=28).map(lambda n: "%02d" % n)
    hh = st.integers(min_value=0, max_value=23).map(lambda n: "%02d" % n)
    mi = st.integers(min_value=0, max_value=59).map(lambda n: "%02d" % n)
    ss = st.integers(min_value=0, max_value=59).map(lambda n: "%02d" % n)
    frac = st.one_of(
        st.just(""),
        st.integers(min_value=0, max_value=999999999)
          .map(lambda n: "." + ("%09d" % n)),
        st.just(".1"), st.just(".123456"), st.just(".123456789"),
    )
    off = st.one_of(
        st.just(""),
        st.just("Z"),
        st.builds(lambda s, h, m: "%s%s:%s" % (s, h, m),
                  st.sampled_from(["+", "-"]), hh, mi),
    )
    delim = st.sampled_from(["T", "t", " "])
    full = st.builds(
        lambda y, m, d, dl, h, mi_, s, f, o:
            "%s-%s-%s%s%s:%s:%s%s%s" % (y, m, d, dl, h, mi_, s, f, o),
        year, mo, dy, delim, hh, mi, ss, frac, off,
    )
    date_only = st.builds(lambda y, m, d: "%s-%s-%s" % (y, m, d), year, mo, dy)
    time_only = st.builds(
        lambda h, mi_, s, f: "%s:%s:%s%s" % (h, mi_, s, f),
        hh, mi, ss, frac,
    )
    return st.one_of(full, date_only, time_only).map(lambda v: "t = " + v + "\n")

def _toml_parse_file_focused():
    # Hit toml_parse_file: full documents with many top-level constructs,
    # tables, arrays of tables, comments, and mixed value types.
    def kvline():
        k = st.one_of(
            _unquoted_key,
            st.just('"quoted key"'),
            st.just("'literal key'"),
            st.just("a.b.c"),
        )
        v = st.one_of(
            _integer, _floating_point, _boolean, _string, _date_time,
            st.just("[]"), st.just("{}"),
            st.just("[1, 2, 3]"),
            st.just("{x = 1, y = 2}"),
        )
        return st.tuples(k, v).map(lambda t: t[0] + " = " + t[1] + "\n")
    def header():
        return st.one_of(
            st.just("[table]\n"),
            st.just("[table.sub]\n"),
            st.just("[[array]]\n"),
            st.just("[[array.sub]]\n"),
            st.just("[a.b.c]\n"),
        )
    def comment():
        return st.one_of(
            st.just("# comment\n"),
            st.just("#\n"),
            st.just("  # indented comment\n"),
        )
    line = st.one_of(kvline(), header(), comment(), st.just("\n"))
    return st.lists(line, min_size=1, max_size=10).map(lambda xs: "".join(xs))

def _improvement_strategy():
    # Rebalanced to focus heavily on the zero-coverage functions reported
    # by the last run: toml_utf8_to_ucs, toml_rtots, toml_parse_file,
    # norm_lit_str, toml_rtos. Each is weighted via a repeated entry so
    # Hypothesis spends more budget on the uncovered paths.
    return st.one_of(
        # toml_utf8_to_ucs: raw byte / BOM / multibyte / invalid UTF-8
        _utf8_focused(),
        _utf8_focused(),
        _utf8_focused(),
        # norm_lit_str: literal string normalization (backslashes raw)
        _norm_lit_str_focused(),
        _norm_lit_str_focused(),
        _norm_lit_str_focused(),
        # toml_rtots: timestamp -> struct tm
        _toml_rtots_focused(),
        _toml_rtots_focused(),
        _toml_rtots_focused(),
        # toml_rtos: string -> scalar conversion
        _toml_rtos_focused(),
        _toml_rtos_focused(),
        _toml_rtos_focused(),
        # toml_parse_file: full-document parse path
        _toml_parse_file_focused(),
        _toml_parse_file_focused(),
        _toml_parse_file_focused(),
        # keep the broader timestamp and literal generators too
        _timestamp_focused(),
        _literal_str_focused(),
        # full multi-line literal & basic strings to reach norm paths
        st