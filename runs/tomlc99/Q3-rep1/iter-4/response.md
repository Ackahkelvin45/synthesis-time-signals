```python
from hypothesis import strategies as st
import json

# ---------- basic character/atom strategies ----------

def _no_nul(s):
    return s.replace("\x00", "")

# Characters allowed in a basic string (avoid raw NUL, unescaped quote/backslash/newline)
_basic_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E, blacklist_characters='"\\'),
    st.characters(min_codepoint=0x01, max_codepoint=0x1F),  # raw control bytes (parser accepts)
    st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF, blacklist_categories=("Cs",)),
)

# Escape sequences for basic strings
_hex4 = st.integers(min_value=0, max_value=0xFFFF).map(lambda n: "%04X" % n)
_hex8 = st.integers(min_value=0, max_value=0x10FFFF).map(lambda n: "%08X" % n)

_escape = st.one_of(
    st.sampled_from(['\\"', '\\\\', '\\b', '\\f', '\\n', '\\r', '\\t', '\\/']),
    _hex4.map(lambda h: "\\u" + h),
    _hex8.map(lambda h: "\\U" + h),
    st.just("\\u0000"),  # escaped NUL is fine
)

_basic_body_char = st.one_of(_basic_char, _escape)

def _basic_string():
    return st.lists(_basic_body_char, max_size=12).map(lambda cs: '"' + "".join(cs) + '"')

def _literal_string():
    body = st.lists(
        st.characters(min_codepoint=0x01, max_codepoint=0x10FFFF,
                      blacklist_characters="'\n",
                      blacklist_categories=("Cs",)),
        max_size=12,
    ).map(lambda cs: "'" + "".join(cs) + "'")
    return body

def _ml_basic_string():
    # content excludes triple quote and backslash handling; allow newlines
    body = st.lists(
        st.one_of(
            st.characters(min_codepoint=0x01, max_codepoint=0x10FFFF,
                          blacklist_characters='"\\', blacklist_categories=("Cs",)),
            st.sampled_from(['\n', '\r\n', '\t']),
            _escape,
        ),
        max_size=10,
    ).map(lambda cs: '"""' + "".join(cs) + '"""')
    return body

def _ml_literal_string():
    body = st.lists(
        st.one_of(
            st.characters(min_codepoint=0x01, max_codepoint=0x10FFFF,
                          blacklist_characters="'", blacklist_categories=("Cs",)),
            st.sampled_from(['\n', '\r\n', '\t']),
        ),
        max_size=10,
    ).map(lambda cs: "'''" + "".join(cs) + "'''")
    return body

def _any_string():
    return st.one_of(_basic_string(), _literal_string(),
                     _ml_basic_string(), _ml_literal_string())

# ---------- numbers ----------

_digits = st.text("0123456789", min_size=1, max_size=6)

def _underscored(digits, max_len=6):
    # produce e.g. 1_000 style
    return st.lists(digits, min_size=1, max_size=max_len).map(lambda ds: "_".join(ds))

_dec_int = st.one_of(
    st.sampled_from(['0', '+0', '-0', '007', '00', '0_0']),
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.tuples(st.sampled_from(['', '+', '-']),
              st.lists(st.sampled_from('0123456789'), min_size=1, max_size=8)
              .map(lambda ds: "_".join(ds) if len(ds) > 1 else ds[0]))
    .map(lambda t: t[0] + t[1]),
    st.integers(min_value=0, max_value=2**128).map(str),
)

_hex_int = st.tuples(
    st.lists(st.sampled_from("0123456789abcdefABCDEF"), min_size=1, max_size=8)
    .map(lambda ds: "_".join(ds) if len(ds) > 1 else ds[0]),
).map(lambda t: "0x" + t[0])

_oct_int = st.lists(st.sampled_from("01234567"), min_size=1, max_size=8).map(
    lambda ds: "0o" + ("_".join(ds) if len(ds) > 1 else ds[0]))

_bin_int = st.lists(st.sampled_from("01"), min_size=1, max_size=8).map(
    lambda ds: "0b" + ("_".join(ds) if len(ds) > 1 else ds[0]))

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_float = st.one_of(
    st.sampled_from(['1.', '.5', '0.0', '1e309', '-1e309', '1E10', '+1.5e-10',
                     '3.14', '1_0.0_1', '1.5_0e1_0', '007.1', '0e0']),
    st.tuples(
        st.sampled_from(['', '+', '-']),
        st.integers(min_value=0, max_value=10**6).map(str),
        st.sampled_from(['.', '']),
        st.integers(min_value=0, max_value=10**6).map(str),
        st.one_of(st.just(''), st.tuples(
            st.sampled_from(['e', 'E']),
            st.sampled_from(['', '+', '-']),
            st.integers(min_value=0, max_value=400).map(str),
        ).map(lambda t: "".join(t))),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
    st.sampled_from(['inf', '+inf', '-inf', 'nan', '+nan', '-nan']),
)

# ---------- date-time ----------

def _pad(n, w=2):
    return str(n).zfill(w)

_date = st.tuples(
    st.integers(min_value=0, max_value=9999),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
).map(lambda t: _pad(t[0], 4) + "-" + _pad(t[1]) + "-" + _pad(t[2]))

_time = st.tuples(
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
    st.one_of(st.just(''), st.integers(min_value=0, max_value=999999).map(lambda n: "." + str(n))),
).map(lambda t: _pad(t[0]) + ":" + _pad(t[1]) + ":" + _pad(t[2]) + t[3])

_offset = st.one_of(
    st.just('Z'),
    st.just('z'),
    st.tuples(st.sampled_from(['+', '-']),
              st.integers(min_value=0, max_value=99).map(_pad),
              st.integers(min_value=0, max_value=99).map(_pad))
    .map(lambda t: t[0] + t[1] + ":" + t[2]),
)

_delim = st.sampled_from(['T', 't', ' '])

_local_date = _date
_local_time = _time
_local_date_time = st.tuples(_date, _delim, _time).map(lambda t: t[0] + t[1] + t[2])
_offset_date_time = st.tuples(_date, _delim, _time, _offset).map(
    lambda t: t[0] + t[1] + t[2] + t[3])

_date_time = st.one_of(_local_date, _local_time, _local_date_time, _offset_date_time)

_bool = st.sampled_from(['true', 'false'])

# ---------- keys ----------

_unquoted_key = st.text("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_",
                        min_size=1, max_size=10)

_quoted_key = st.one_of(_basic_string(), _literal_string())

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda ks: ".".join(ks))

_key = st.one_of(_simple_key, _dotted_key)

# ---------- recursive values ----------

def _value(depth):
    if depth <= 0:
        return st.one_of(_any_string(), _integer, _float, _bool, _date_time)
    return st.one_of(
        _any_string(), _integer, _float, _bool, _date_time,
        _array(depth - 1),
        _inline_table(depth - 1),
    )

def _array(depth):
    inner = _value(depth)
    return st.one_of(
        st.just('[]'),
        st.lists(inner, min_size=1, max_size=4).map(lambda vs: "[" + ", ".join(vs) + "]"),
        st.lists(inner, min_size=1, max_size=4).map(lambda vs: "[" + ", ".join(vs) + ",]"),
        # multiline array with comments
        st.lists(inner, min_size=1, max_size=3).map(
            lambda vs: "[\n  " + ",\n  ".join(vs) + ",\n]"),
        st.lists(inner, min_size=1, max_size=3).map(
            lambda vs: "[\n  # c\n  " + ",\n  ".join(vs) + " # t\n]"),
    )

def _inline_table(depth):
    kv = st.tuples(_key, _value(depth)).map(lambda t: t[0] + " = " + t[1])
    return st.one_of(
        st.just('{}'),
        st.lists(kv, min_size=1, max_size=3).map(lambda xs: "{" + ", ".join(xs) + "}"),
        st.lists(kv, min_size=1, max_size=3).map(lambda xs: "{" + ", ".join(xs) + ",}"),
    )

_value_top = _value(3)

# ---------- malformed variants ----------

def _malformed():
    good = _value_top
    return st.one_of(
        # unterminated string
        st.lists(_basic_body_char, max_size=6).map(lambda cs: '"' + "".join(cs)),
        st.lists(_basic_body_char, max_size=6).map(lambda cs: '"' + "".join(cs) + "'"),
        # missing/doubled delimiters
        _array(1).map(lambda s: s[:-1]),
        _array(1).map(lambda s: s + "]"),
        _inline_table(1).map(lambda s: s[:-1]),
        _inline_table(1).map(lambda s: s + "}"),
        # bad escape
        st.just('"a\\q"'),
        st.just('"\\u12"'),
        # stray token / value on next line
        st.just('a =\n1'),
        st.just('a = '),
        st.just('= 1'),
        st.just('a 1'),
        st.just('a = [1 2]'),
        st.just('a = {b = 1 c = 2}'),
        st.just('a = 1 b = 2'),
        st.just('a = [1, 2'),
        st.just('[t'),
        st.just('[[t]'),
        # non-ASCII bare key
        st.just('\u00e9 = 1'),
        st.just('k\u00e9y = 1'),
        # newline inside inline table
        st.just('a = {b = 1,\nc = 2}'),
        # duplicate key
        st.just('a = 1\na = 2'),
        st.just('[t]\na = 1\n[t]\nb = 2'),
        # invalid escape in multiline
        st.just('a = """x\\qy"""'),
    )

# ---------- comments ----------

_comment = st.lists(
    st.characters(min_codepoint=0x01, max_codepoint=0x10FFFF,
                  blacklist_characters='\n', blacklist_categories=("Cs",)),
    max_size=10,
).map(lambda cs: "#" + "".join(cs))

# ---------- key/value lines & tables ----------

_kv_line = st.tuples(_key, _value_top, st.one_of(st.just(''), _comment)).map(
    lambda t: t[0] + " = " + t[1] + ((" " + t[2]) if t[2] else ""))

_standard_table = st.tuples(st.just('['), _key, st.just(']')).map(
    lambda t: t[0] + t[1] + t[2])

_array_table = st.tuples(st.just('[['), _key, st.just(']]')).map(
    lambda t: t[0] + t[1] + t[2])

# ---------- document assembly ----------

def _line():
    return st.one_of(
        _kv_line,
        _standard_table,
        _array_table,
        _comment,
        st.just(''),
        _malformed(),
    )

def _document():
    return st.one_of(
        st.just(''),
        _comment,
        st.lists(_line(), min_size=1, max_size=6).map(lambda ls: "\n".join(ls)),
        st.lists(_line(), min_size=1, max_size=6).map(lambda ls: "\r\n".join(ls)),
        st.lists(_line(), min_size=1, max_size=6).map(lambda ls: "\n".join(ls) + "\n"),
        st.lists(_line(), min_size=1, max_size=6).map(lambda ls: "\n".join(ls) + "\r\n"),
        # tab-indented
        st.lists(_line(), min_size=1, max_size=4).map(lambda ls: "\n".join("\t" + l for l in ls)),
    )

# ---------- deep nesting band (1500-2048) ----------

def _deep_nesting():
    d = st.integers(min_value=1500, max_value=2048)
    return st.tuples(d, st.sampled_from(['array', 'inline'])).map(
        lambda t: (
            "a = " + "[" * t[0] + "]" * t[0] if t[1] == 'array'
            else "a = " + "{b = " * t[0] + "1" + "}" * t[0]
        )
    )

# ---------- empty containers / extremes ----------

_extremes = st.one_of(
    st.just('a = []'),
    st.just('a = {}'),
    st.just('[t]'),
    st.just('[[a]]'),
    st.just('"" = 1'),
    st.just("'' = 1"),
    st.just('a = 1979-02-30'),
    st.just('a = 1979-05-27 07:32:00Z'),
    st.just('a = 1979-05-27T07:32:00.999999+23:59'),
    st.just('a = 07:32:00'),
    st.just('a = 1e309'),
    st.just('a = 0xFFFFFFFFFFFFFFFFFFFF'),
    st.just('a = 999999999999999999999999999999999999999'),
    st.just('a = ' + 'k' * 10000 + ' = 1'),
    st.just('a = "x\x01y"'),
    st.just('# \x02 control in comment'),
    st.just('a = {b = 1,}'),
    st.just('[t]\n[t.sub]\n[t]'),
    st.just('[t.sub]\n[t]'),
    st.just('a = [1, "two", 3.0, true, 1979-05-27, [1], {x = 1}]'),
)

# ---------- UTF-8 / unicode exercises ----------

# Multi-byte UTF-8 sequences to exercise toml_utf8_to_ucs and toml_ucs_to_utf8.
# Cover 2-, 3-, and 4-byte encodings plus boundary codepoints.
_unicode_cp = st.one_of(
    st.sampled_from([
        0x80, 0x7FF, 0x800, 0xFFFF, 0x10000, 0x10FFFF,
        0x00E9, 0x00FF, 0x0100, 0x07FF, 0x0800, 0x20AC,
        0x3042, 0x4E2D, 0x1F600, 0x1F4A9,
    ]),
    st.integers(min_value=0x80, max_value=0x10FFFF),
).filter(lambda n: not (0xD800 <= n <= 0xDFFF))

def _u_char(cp):
    return chr(cp)

_unicode_char = _unicode_cp.map(_u_char)

# Basic string with raw multi-byte UTF-8 content (exercises utf8->ucs path)
_utf8_basic_string = st.lists(
    st.one_of(_unicode_char, _basic_body_char),
    min_size=1, max_size=8,
).map(lambda cs: '"' + "".join(cs) + '"')

# Literal string with raw multi-byte UTF-8
_utf8_literal_string = st.lists(
    st.one_of(
        _unicode_char,
        st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                      blacklist_characters="'\n"),
    ),
    min_size=1, max_size=8,
).map(lambda cs: "'" + "".join(cs) + "'")

# Multiline basic string with multi-byte UTF-8
_utf8_ml_basic = st.lists(
    st.one_of(_unicode_char, st.just('\n'), st.just('\t')),
    min_size=1, max_size=8,
).map(lambda cs: '"""' + "".join(cs) + '"""')

# Multiline literal string with multi-byte UTF-8 (exercises norm_lit_str)
_utf8_ml_literal = st.lists(
    st.one_of(_unicode_char, st.just('\n'), st.just('\t'), st.just('\r\n')),
    min_size=1, max_size=8,
).map(lambda cs: "'''" + "".join(cs) + "'''")

# Escaped unicode in basic string (exercises ucs->utf8 on output)
_escaped_unicode_string = st.lists(
    st.one_of(
        _unicode_cp.filter(lambda n: n <= 0xFFFF).map(lambda n: "\\u%04X" % n),
        _unicode_cp.map(lambda n: "\\U%08X" % n),
        _basic_body_char,
    ),
    min_size=1, max_size=8,
).map(lambda cs: '"' + "".join(cs) + '"')

# Quoted keys with multi-byte UTF-8
_utf8_quoted_key = st.one_of(_utf8_basic_string, _utf8_literal_string)

# Comments with multi-byte UTF-8
_utf8_comment = st.lists(
    st.one_of(_unicode_char, st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                                           blacklist_characters='\n')),
    min_size=1, max_size=8,
).map(lambda cs: "#" + "".join(cs))

# Document with UTF-8 content in strings, keys, comments
_utf8_document = st.one_of(
    st.tuples(_utf8_quoted_key, _utf8_basic_string).map(
        lambda t: t[0] + " = " + t[1]),
    st.tuples(_utf8_quoted_key, _utf8_literal_string).map(
        lambda t: t[0] + " = " + t[1]),
    st.tuples(_utf8_quoted_key, _utf8_ml_basic).map(
        lambda t: t[0] + " = " + t[1]),
    st.tuples(_utf8_quoted_key, _utf8_ml_literal).map(
        lambda t: t[0] + " = " + t[1]),
    st.tuples(_utf8_quoted_key, _escaped_unicode_string).map(
        lambda t: t[0] + " = " + t[1]),
    st.tuples(_utf8_comment, st.just('a = 1')).map(
        lambda t: t[0] + "\n" + t[1]),
    # array of UTF-8 strings
    st.lists(_utf8_basic_string, min_size=1, max_size=4).map(
        lambda vs: "a = [" + ", ".join(vs) + "]"),
    # multiline literal with CRLF (line-ending normalization in norm_lit_str)
    st.lists(_utf8_ml_literal, min_size=1, max_size=2).map(
        lambda vs: "a = " + vs[0]),
    # raw UTF-8 inside a basic string with surrounding ASCII
    st.tuples(_utf8_basic_string, _utf8_literal_string).map(
        lambda t: "a = " + t[0] + "\nb = " + t[1]),
    st.just('a = "\u00e9\u20ac\U0001F600"'),
    st.just("a = '\u00e9\u20ac\U0001F600'"),
    st.just('a = """\u00e9\n\u20ac"""'),
    st.just("a = '''\u00e9\r\n\u20ac'''"),
    st.just('"\u00e9" = 1'),
    st.just('# \u00e9\u20ac\U0001F600'),
)

# ---------- coverage-targeted exercises ----------

# Target toml_rtos / toml_utf8_to_ucs: strings that begin with a raw multi-byte
# UTF-8 sequence (2-, 3-, and 4-byte leads), including right at the start of
# the string body and immediately after the opening quote.
_lead_byte_string = st.sampled_from([
    '"' + "\u00e9" + 'x"',
    '"' + "\u20ac" + 'x"',
    '"' + "\U0001F600" + 'x"',
    '"' + "\u0080" + 'x"',
    '"' + "\u07FF" + 'x"',
    '"' + "\u0800" + 'x"',
    "'" + "\u00e9" + "x'",
    "'" + "\u20ac" + "x'",
    "'" + "\U0001F600" + "x'",
    '"""' + "\u00e9" + 'x"""',
    "'''" + "\u00e9" + "x'''",
    "'''" + "\u20ac" + "\r\n" + "x'''",
    'a = "' + "\u00e9" + '"\n',
    'a = "' + "\u20ac" + '"\n',
    'a = "' + "\U0001F600" + '"\n',
    'a = "' + "\u00e9" + '"\r\n',
    'a = "' + "\u00e9" + '"\r\n\r\n',
])

# Target toml_timestamp_at: many timestamp shapes that exercise the
# "at offset" parsing paths, including edge/fractional/offset combos.
_timestamp_at = st.one_of(
    st.sampled_from([
        'a = 1979-05-27T07:32:00Z',
        'a = 1979-05-27T07:32:00.999999Z',
        'a = 1979-05-27T07:32:00.1Z',
        'a = 1979-05-27T07:32:00+00:00',
        'a = 1979-05-27T07:32:00-00:00',
        'a = 1979-05-27T07:32:00.123456789+05:30',
        'a = 1979-05-27t07:32:00z',
        'a = 1979-05-27 07:32:00Z',
        'a = 0000-01-01T00:00:00Z',
        'a = 9999-12-31T23:59:59.999999-23:59',
        'a = 1979-05-27T07:32:00.0000001Z',
        'a = 1979-05-27T07:32:00.999999999999Z',
        'a = 1979-05-27T07:32:00+23:59',
        'a = 1979-05-27T07:32:00-23:59',
        'a = 1979-05-27T07:32:00',
        'a = 1979-05-27 07:32:00',
        'a = 07:32:00.999999',
        'a = 00:00:00',
        'a = 23:59:59.999999',
        'a = 1979-05-27',
        'a = 1979-13-40',
        'a = 1979-05-27T25:99:99Z',
        'a = 1979-05-27T07:32:00.Z',
        'a = 1979-05-27T07:32:00+24:00',
        'a = 1979-05-27T07:32:00+05:60',
    ]),
    st.tuples(_date, _delim, _time, _offset).map(
        lambda t: "a = " + t[0] + t[1] + t[2] + t[3]),
)

# Target norm_lit_str: multiline literal strings with CRLF, embedded quotes,
# leading newline trimming, and trailing newline handling.
_norm_lit_str = st.one_of(
    st.sampled_from([
        "a = '''\r\nx'''",
        "a = '''\r\n\r\nx'''",
        "a = '''\r\n'''",
        "a = '''x\r\ny'''",
        "a = '''x\r\ny\r\nz'''",
        "a = '''x\ny'''",
        "a = '''x'y'''",
        "a = ''''x'''",
        "a = '''''x'''",
        "a = '''x'''''",
        "a = '''\r\n\r\nline1\r\nline2\r\n'''",
        "a = '''a\r\nb\rc\nd'''",
        "a = '''\u00e9\r\n\u20ac'''",
        "a = '''\r\n\r\n'''",
        "a = '''x\r'''",
        "a = '''x\r\n\r\ny'''",
    ]),
    st.lists(
        st.one_of(
            _unicode_char,
            st.sampled_from(['\r\n', '\n', '\r', '\t', 'x', ' ', "'"]),
        ),
        min_size=1, max_size=8,
    ).map(lambda cs: "a = '''" + "".join(cs) + "'''"),
)

# Target toml_rtos / toml_rtob more broadly: raw byte sequences that stress
# the string->value dispatch, including strings that look like other types.
_rtos_dispatch = st.one_of(
    st.sampled_from([
        'a = "true"',
        'a = "false"',
        'a = "1"',
        'a = "1.5"',
        'a = "0x10"',
        'a = "1979-05-27"',
        'a = "[1,2]"',
        'a = "{b=1}"',
        'a = ""',
        "a = ''",
        'a = """  """',
        "a = '''  '''",
        'a = """\r\n"""',
        "a = '''\r\n'''",
        'a = "\\u00e9"',
        'a = "\\U0001F600"',
        'a = "\\uD800"',
        'a = "\\U00110000"',
        'a = "\\uFFFF"',
        'a = "\\U0010FFFF"',
    ]),
)

# ---------- targeted coverage boosters for least-covered functions ----------

# toml_rtos: exercise the string->value dispatch directly on bare string
# values in many shapes (basic, literal, multiline, with escapes and UTF-8).
_rtos_boost = st.one_of(
    # bare basic string values
    _basic_string().map(lambda s: "a = " + s),
    _literal_string().map(lambda s: "a = " + s),
    _ml_basic_string().map(lambda s: "a = " + s),
    _ml_literal_string().map(lambda s: "a = " + s),
    # basic string with many escapes
    st.lists(_escape, min_size=1, max_size=6).map(
        lambda es: 'a = "' + "".join(es) + '"'),
    # string with raw control bytes
    st.lists(st.characters(min_codepoint=0x01, max_codepoint=0x1F),
             min_size=1, max_size=6).map(
        lambda cs: 'a = "' + "".join(cs) + '"'),
    # string with leading/trailing whitespace variants
    st.sampled_from([
        'a = " x "',
        'a = "  "',
        'a = "\t"',
        'a = "x\ty"',
        'a = "\r"',
        'a = "\n"',
        'a = "\r\n"',
        'a = "\\t\\n\\r"',
        'a = "\\b\\f"',
        'a = "\\/"',
        'a = "\\\\"',
        'a = "\\""',
        'a = "\\u0000"',
        'a = "\\u0001"',
        'a = "\\u001F"',
        'a = "\\u007F"',
        'a = "\\u0080"',
        'a = "\\u07FF"',
        'a = "\\u0800"',
        'a = "\\uFFFF"',
        'a = "\\U00010000"',
        'a = "\\U0010FFFF"',
    ]),
)

# toml_utf8_to_ucs: strings beginning with raw multibyte sequences at every
# byte-length boundary, both as values and keys.
_utf8_to_ucs_boost = st.one_of(
    st.sampled_from([
        'a = "' + "\u0080" + '"',
        'a = "' + "\u07FF" + '"',
        'a = "' + "\u0800" + '"',
        'a = "' + "\uFFFF" + '"',
        'a = "' + "\U00010000" + '"',
        'a = "' + "\U0010FFFF" + '"',
        'a = "' + "\u0080\u0080" + '"',
        'a = "' + "\u07FF\u0800" + '"',
        'a = "' + "\u0800\uFFFF" + '"',
        'a = "' + "\U00010000\U0010FFFF" + '"',
        '"' + "\u0080" + '" = 1',
        '"' + "\U0010FFFF" + '" = 1',
        "'" + "\u0080" + "' = 1",
        "'" + "\U0010FFFF" + "' = 1",
        'a = """' + "\u0080" + '"""',
        'a = """' + "\U0010FFFF" + '"""',
        "a = '''" + "\u0080" + "'''",
        "a = '''" + "\U0010FFFF" + "'''",
        '# ' + "\u0080",
        '# ' + "\U0010FFFF",
    ]),
    st.lists(_unicode_char, min_size=1, max_size=6).map(
        lambda cs: 'a = "' + "".join(cs) + '"'),
    st.lists(_unicode_char, min_size=1, max_size=6).map(
        lambda cs: '"' + "".join(cs) + '" = 1'),
)

# norm_lit_str: heavy focus on multiline literal strings with CRLF, embedded
# single quotes, and leading/trailing newline trimming.
_norm_lit_str_boost = st.one_of(
    st.sampled_from([
        "a = ''''''",
        "a = '''\r\n'''",
        "a = '''\n'''",
        "a = '''\r\n\r\n'''",
        "a = '''\n\n'''",
        "a = '''\r\nx\r\n'''",
        "a = '''\nx\n'''",
        "a = '''x\r\n'''",
        "a = '''x\n'''",
        "a = '''\r\nx'''",
        "a = '''\nx'''",
        "a = '''x\r\ny\r\nz\r\n'''",
        "a = '''x\ny\nz\n'''",
        "a = '''\r\n\r\nx\r\n\r\n'''",
        "a = '''\r\r\n'''",
        "a = '''\r\n\r'''",
        "a = ''''''''",  # 8 quotes - tricky
        "a = '''''''''",  # 9 quotes - tricky
        "a = '''x''y'''",
        "a = '''x'''y'''",
        "a = '''\u00e9\r\n\u20ac\r\n\U0001F600'''",
        "a = '''\r\n\r\n\r\n'''",
        "a = '''\r\n \r\n'''",
        "a = '''\r\n\t\r\n'''",
        "a = '''\r\nx\r\n\r\ny'''",
    ]),
    st.lists(
        st.one_of(
            _unicode_char,
            st.sampled_from(['\r\n', '\n', '\r', '\t', ' ', "'", 'x', 'y']),
        ),
        min_size=0, max_size=8,
    ).map(lambda cs: "a = '''" + "".join(cs) + "'''"),
)

# toml_timestamp_at: dense timestamp coverage with valid/invalid combos,
# focusing on the fractional-second and offset boundaries