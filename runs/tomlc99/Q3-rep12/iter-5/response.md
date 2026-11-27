```python
import json
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Low level character / text fragments
# ---------------------------------------------------------------------------

# Characters that are legal inside a basic string body (no quote, backslash, newline).
_basic_body_chars = st.characters(
    blacklist_categories=("Cs",),  # no surrogates
    blacklist_characters='"\\\n\r\x00',
)

# Characters legal in a literal string body (no single quote, no newline).
_literal_body_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="'\n\r\x00",
)

_escape = st.one_of(
    st.sampled_from(["\\\"", "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    st.integers(min_value=0, max_value=0x10FFFF)
    .filter(lambda n: not (0xD800 <= n <= 0xDFFF))
    .map(lambda n: "\\u%04X" % n),
    st.integers(min_value=0, max_value=0x10FFFF)
    .filter(lambda n: not (0xD800 <= n <= 0xDFFF))
    .map(lambda n: "\\U%08X" % n),
)

# A basic-string body piece: either a plain char or an escape sequence.
_basic_piece = st.one_of(_basic_body_chars.map(str), _escape)

_basic_string = st.lists(_basic_piece, max_size=8).map(lambda xs: '"' + "".join(xs) + '"')

_literal_string = (
    st.lists(_literal_body_chars.map(str), max_size=8)
    .map(lambda xs: "'" + "".join(xs) + "'")
)

# Multiline basic string: body may contain newlines, quotes (but not """).
_ml_basic_piece = st.one_of(
    st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="\\\x00",
    ).map(str),
    _escape,
    st.sampled_from(["\n", "\r\n"]),
)

_ml_basic_string = st.lists(_ml_basic_piece, max_size=6).map(
    lambda xs: '"""' + "".join(xs) + '"""'
)

_ml_literal_piece = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="'\x00",
).map(str)

_ml_literal_string = st.lists(_ml_literal_piece, max_size=6).map(
    lambda xs: "'''" + "".join(xs) + "'''"
)

_string_value = st.one_of(
    _basic_string,
    _literal_string,
    _ml_basic_string,
    _ml_literal_string,
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digits = st.sampled_from("0123456789")

_dec_int = st.one_of(
    st.integers(min_value=-10**30, max_value=10**30).map(str),
    st.integers(min_value=0, max_value=9).map(str),
    st.sampled_from(["007", "0000", "+0", "-0", "123456789012345678901234567890"]),
    st.builds(
        lambda sign, a, b: sign + a + "_" + b,
        st.sampled_from(["", "+", "-"]),
        st.integers(min_value=1, max_value=9999).map(str),
        st.integers(min_value=0, max_value=9999).map(str),
    ),
)

_hex_int = st.builds(
    lambda body: "0x" + body,
    st.one_of(
        st.integers(min_value=0, max_value=0xFFFF).map(lambda n: "%X" % n),
        st.sampled_from(["deadBEEF", "0", "F_F", "abc_def"]),
    ),
)

_oct_int = st.builds(
    lambda body: "0o" + body,
    st.one_of(
        st.integers(min_value=0, max_value=0o7777).map(lambda n: "%o" % n),
        st.sampled_from(["0", "7_7", "123"]),
    ),
)

_bin_int = st.builds(
    lambda body: "0b" + body,
    st.one_of(
        st.integers(min_value=0, max_value=255).map(lambda n: bin(n)[2:]),
        st.sampled_from(["0", "1_0_1", "11111111"]),
    ),
)

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_float = st.one_of(
    st.sampled_from(
        [
            "1.0", "-1.5", "3.14159", "1e10", "1E-10", "6.02e23",
            "1.", ".5", "1_000.0", "1.0e1_0", "0.0", "-0.0",
            "1e309", "1e-309", "123456789012345678901234567890.0",
            "inf", "+inf", "-inf", "nan", "+nan", "-nan",
        ]
    ),
    st.builds(
        lambda a, b, c: a + "." + b + "e" + c,
        st.integers(min_value=-999, max_value=999).map(str),
        st.integers(min_value=0, max_value=999).map(str),
        st.integers(min_value=-320, max_value=320).map(str),
    ),
)

# ---------------------------------------------------------------------------
# Booleans and date-times
# ---------------------------------------------------------------------------

_boolean = st.sampled_from(["true", "false"])

_date = st.builds(
    lambda y, m, d: "%04d-%02d-%02d" % (y, m, d),
    st.integers(min_value=0, max_value=9999),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
)

_time = st.builds(
    lambda h, mi, s: "%02d:%02d:%02d" % (h, mi, s),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
)

_secfrac = st.integers(min_value=0, max_value=999999).map(lambda n: ".%d" % n)

_partial_time = st.builds(
    lambda t, frac: t + frac,
    _time,
    st.one_of(st.just(""), _secfrac),
)

_offset = st.one_of(
    st.just("Z"),
    st.just("z"),
    st.builds(
        lambda sign, h, m: "%s%02d:%02d" % (sign, h, m),
        st.sampled_from(["+", "-"]),
        st.integers(min_value=0, max_value=23),
        st.integers(min_value=0, max_value=59),
    ),
)

_delim = st.sampled_from(["T", "t", " "])

_offset_date_time = st.builds(
    lambda d, dl, t, o: d + dl + t + o,
    _date, _delim, _partial_time, _offset,
)

_local_date_time = st.builds(
    lambda d, dl, t: d + dl + t,
    _date, _delim, _partial_time,
)

_local_date = _date
_local_time = _partial_time

_date_time = st.one_of(
    _offset_date_time,
    _local_date_time,
    _local_date,
    _local_time,
    st.sampled_from(["1979-02-30", "1979-05-27 07:32:00Z", "0000-00-00"]),
)

# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

_unquoted_key_char = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
)

_unquoted_key = st.lists(_unquoted_key_char, min_size=1, max_size=10).map(
    lambda xs: "".join(xs)
)

_quoted_key = st.one_of(_basic_string, _literal_string, st.just('""'))

_simple_key = st.one_of(_quoted_key, _unquoted_key)

_dotted_key = (
    st.lists(_simple_key, min_size=2, max_size=4)
    .map(lambda xs: ".".join(xs))
)

_key = st.one_of(_simple_key, _dotted_key)

# ---------------------------------------------------------------------------
# Recursive values (arrays / inline tables)
# ---------------------------------------------------------------------------

_scalar_value = st.one_of(
    _string_value,
    _integer,
    _float,
    _boolean,
    _date_time,
)

def _value_strategy(draw, children):
    """Draw a value: either a scalar or (with modest probability) a container."""
    if children is not None and draw(st.integers(min_value=0, max_value=3)) == 0:
        return draw(children)
    return draw(_scalar_value)


@st.composite
def _array(draw, children):
    n = draw(st.integers(min_value=0, max_value=4))
    items = [draw(children) for _ in range(n)]
    sep = draw(st.sampled_from([", ", ",", ",\n  ", " , "]))
    inner = sep.join(items)
    if items and draw(st.integers(min_value=0, max_value=3)) == 0:
        inner = inner + ","
    if draw(st.integers(min_value=0, max_value=5)) == 0:
        return "[\n  " + inner + "\n]"
    return "[" + inner + "]"


@st.composite
def _inline_table(draw, children):
    n = draw(st.integers(min_value=0, max_value=3))
    parts = []
    for _ in range(n):
        k = draw(_simple_key)
        v = draw(children)
        parts.append(k + " = " + v)
    trailing = ""
    if parts and draw(st.integers(min_value=0, max_value=3)) == 0:
        trailing = ","
    return "{" + ", ".join(parts) + trailing + "}"


_container = st.recursive(
    _scalar_value,
    lambda children: st.one_of(_array(children), _inline_table(children)),
    max_leaves=20,
)

# ---------------------------------------------------------------------------
# Deep nesting (concentrated in the 1500-2048 band)
# ---------------------------------------------------------------------------

@st.composite
def _deep_array(draw):
    depth = draw(st.integers(min_value=1500, max_value=2048))
    opener = "[" * depth
    closer = "]" * depth
    inner = draw(_scalar_value)
    return opener + inner + closer


@st.composite
def _deep_inline_table(draw):
    depth = draw(st.integers(min_value=1500, max_value=2048))
    parts = []
    for i in range(depth):
        parts.append("a%d = {" % i)
    parts.append("x = 1")
    parts.append("}" * depth)
    return "".join(parts)

# ---------------------------------------------------------------------------
# Statements / documents
# ---------------------------------------------------------------------------

_comment = st.one_of(
    st.just(""),
    st.lists(
        st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="\n\r\x00",
        ).map(str),
        max_size=12,
    ).map(lambda xs: "#" + "".join(xs)),
)

_keyval = st.builds(
    lambda k, v, c: k + " = " + v + c,
    _key,
    _container,
    _comment.map(lambda c: ("  " + c) if c else ""),
)

_standard_table = st.builds(
    lambda k, c: "[" + k + "]" + (("  " + c) if c else ""),
    _key,
    _comment,
)

_array_table = st.builds(
    lambda k, c: "[[" + k + "]]" + (("  " + c) if c else ""),
    _key,
    _comment,
)

_statement = st.one_of(
    _keyval,
    _standard_table,
    _array_table,
    _comment.filter(lambda c: c != ""),
)

_document = (
    st.lists(_statement, max_size=6)
    .map(lambda xs: "\n".join(xs))
)

# ---------------------------------------------------------------------------
# Near-valid-but-malformed inputs
# ---------------------------------------------------------------------------

_malformed = st.one_of(
    # missing closing delimiter
    st.builds(lambda k, v: k + " = [" + v, _unquoted_key, _scalar_value),
    st.builds(lambda k, v: k + " = {" + k + " = " + v,
              _unquoted_key, _scalar_value),
    # doubled delimiter
    st.builds(lambda k, v: k + " = [[" + v + "]", _unquoted_key, _scalar_value),
    st.builds(lambda k, v: k + " = {{" + v + "}", _unquoted_key, _scalar_value),
    # unterminated string
    st.builds(lambda k, s: k + ' = "' + s, _unquoted_key,
              _basic_body_chars.map(str).map(lambda c: c * 3)),
    st.builds(lambda k, s: k + " = '" + s, _unquoted_key,
              _literal_body_chars.map(str).map(lambda c: c * 3)),
    # stray token
    st.builds(lambda k: k + " = ?", _unquoted_key),
    st.builds(lambda k: k + " = @", _unquoted_key),
    st.builds(lambda k: k + " =", _unquoted_key),
    # invalid escape
    st.builds(lambda k: k + ' = "\\q"', _unquoted_key),
    # newline inside inline table
    st.builds(lambda k: k + " = {a = 1,\nb = 2}", _unquoted_key),
    # duplicate keys
    st.builds(lambda k, v: k + " = " + v + "\n" + k + " = " + v,
              _unquoted_key, _scalar_value),
    # value on next line
    st.builds(lambda k, v: k + " =\n" + v, _unquoted_key, _scalar_value),
    # non-ASCII bare key
    st.builds(lambda v: "\u00e9 = " + v, _scalar_value),
)

# ---------------------------------------------------------------------------
# Edge cases / special documents
# ---------------------------------------------------------------------------

_edge = st.sampled_from(
    [
        "",
        "\n",
        "# only a comment",
        "# comment\n# another\n",
        "[t]\n",
        "[[a]]\n",
        "[[a]]\n[[a]]\n",
        '"" = 1\n',
        "a = []\n",
        "a = {}\n",
        "a = [[]]\n",
        "a = [{}]\n",
        "a = [{}, {}]\n",
        "a = [1, 2, 3,]\n",
        "a = {b = 1,}\n",
        "a = 007\n",
        "a = 1.\n",
        "a = .5\n",
        "a = 1979-02-30\n",
        "a = 1979-05-27 07:32:00Z\n",
        "a = \"x\x01y\"\n",
        "# control \x01 char\n",
        "a = 1e309\n",
        "a = inf\n",
        "a = -nan\n",
        "a = 0xDEAD_BEEF\n",
        "a = 0o777\n",
        "a = 0b1010\n",
        "a.b.c = 1\n",
        "a = \"\\u00e9\\U0001F600\"\n",
        "a = '''multi\nline'''\n",
        'a = """multi\nline"""\n',
        "a = 1\r\nb = 2\r\n",
        "\ta = 1\n",
        "a = " + "x" * 1000 + "\n",
        "a = 1",  # no trailing newline
        "[a]\n[b]\n[a.c]\n",
        "a = [\n  1, # one\n  2,\n]\n",
        "a = 1979-05-27\n",
        "a = 07:32:00\n",
        "a = 1979-05-27T07:32:00.999999\n",
    ]
)

# ---------------------------------------------------------------------------
# UTF-8 / encoding stress (drives toml_utf8_to_ucs, toml_ucs_to_utf8,
# norm_lit_str, toml_rtos, toml_parse_file code paths)
# ---------------------------------------------------------------------------

_utf8_char = st.characters(blacklist_categories=("Cs",))

_utf8_string = st.lists(_utf8_char, max_size=16).map(
    lambda xs: '"' + "".join(xs).replace('"', '\\"').replace("\\", "\\\\") + '"'
)

_literal_utf8_string = st.lists(
    st.characters(blacklist_categories=("Cs",), blacklist_characters="'\n\r\x00"),
    max_size=16,
).map(lambda xs: "'" + "".join(xs) + "'")

_utf8_document = st.builds(
    lambda k, v: k + " = " + v,
    _unquoted_key,
    st.one_of(
        _utf8_string,
        _literal_utf8_string,
        st.lists(_utf8_char, max_size=8).map(lambda xs: "".join(xs)),
    ),
)

# Multi-byte UTF-8 sequences specifically.
_multibyte = st.sampled_from(
    [
        "\u00e9", "\u00fc", "\u00f1", "\u4e2d", "\u6587", "\u65e5\u672c",
        "\U0001F600", "\U0001F4A9", "\u20ac", "\u00a3", "\u00a5",
        "\u0301", "\u0308", "\u0627", "\u05d0", "\u0e01", "\u3042",
    ]
)

_multibyte_document = st.builds(
    lambda k, v: k + " = " + v,
    st.lists(_multibyte, min_size=1, max_size=8).map(lambda xs: "".join(xs)),
    st.one_of(
        st.lists(_multibyte, max_size=8).map(
            lambda xs: '"' + "".join(xs) + '"'
        ),
        st.lists(_multibyte, max_size=8).map(
            lambda xs: "'" + "".join(xs) + "'"
        ),
    ),
)

# Bare UTF-8 keys (parser must reject / handle).
_bare_utf8_key = st.builds(
    lambda k, v: k + " = " + v,
    st.lists(_multibyte, min_size=1, max_size=4).map(lambda xs: "".join(xs)),
    _scalar_value,
)

# Raw byte-like content: embed control chars and high codepoints in strings.
_control_string = st.builds(
    lambda body: '"' + body + '"',
    st.lists(
        st.one_of(
            st.sampled_from(
                ["\x01", "\x02", "\x07", "\x0b", "\x0c", "\x1f", "\x7f"]
            ),
            st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF,
                          blacklist_categories=("Cs",)),
        ),
        max_size=12,
    ).map(lambda xs: "".join(xs)),
)

_control_document = st.builds(
    lambda k, v: k + " = " + v,
    _unquoted_key,
    _control_string,
)

# ---------------------------------------------------------------------------
# Encoding / file-parsing stress (drives toml_utf8_to_ucs, toml_rtos,
# norm_lit_str, toml_parse_file)
# ---------------------------------------------------------------------------

# Raw high-codepoint / multi-byte content placed directly (unquoted) so the
# parser's UTF-8 decode and re-encode paths (toml_utf8_to_ucs / toml_ucs_to_utf8)
# are exercised on the whole document body, not just inside strings.
_raw_utf8_body = st.lists(
    st.one_of(
        st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF,
                      blacklist_categories=("Cs",)),
        st.sampled_from(["\u00e9", "\u4e2d", "\U0001F600", "\u20ac", "\u0301"]),
    ),
    max_size=20,
).map(lambda xs: "".join(xs))

_raw_utf8_document = st.one_of(
    # UTF-8 content inside a basic string (round-trips through rtos/norm).
    st.builds(lambda body: 'a = "' + body + '"', _raw_utf8_body),
    # UTF-8 content inside a literal string (norm_lit_str path).
    st.builds(lambda body: "a = '" + body + "'", _raw_utf8_body),
    # Bare UTF-8 in key position.
    st.builds(lambda body: body + " = 1", _raw_utf8_body),
    # Bare UTF-8 as a value token (parser must reject).
    st.builds(lambda body: "a = " + body, _raw_utf8_body),
    # Multiline variants.
    st.builds(lambda body: 'a = """' + body + '"""', _raw_utf8_body),
    st.builds(lambda body: "a = '''" + body + "'''", _raw_utf8_body),
)

# Documents exercising the file-parsing wrapper (toml_parse_file): leading
# BOM, CRLF, trailing content, empty file, comment-only, no final newline.
_file_like = st.sampled_from(
    [
        "",
        "\ufeff",
        "\ufeffa = 1\n",
        "a = 1\r\n",
        "a = 1\r\nb = 2\r\n",
        "a = 1",  # no trailing newline
        "# c\n# d",
        "\n\n\n",
        "a = 1\n\n\n",
        "a = 1\n# trailing comment",
        "\ufeff# only comment\n",
        "a = \"\u00e9\"\n",
        "a = 1\r",
    ]
)

# Strings with raw multi-byte UTF-8 to drive toml_rtos / norm_lit_str.
_rtos_string = st.builds(
    lambda q, body: q + body + q,
    st.sampled_from(['"', "'"]),
    st.lists(
        st.one_of(
            st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF,
                          blacklist_categories=("Cs",)),
            st.sampled_from(["\u00e9", "\u4e2d", "\U0001F600", "\\n", "\\t"]),
        ),
        max_size=16,
    ).map(lambda xs: "".join(xs).replace('"', '\\"').replace("\\", "\\\\")
          if True else "".join(xs)),
)

_rtos_document = st.builds(
    lambda k, v: k + " = " + v,
    _unquoted_key,
    _rtos_string,
)

# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

strategy = st.one_of(
    _document,
    _edge,
    _malformed,
    _deep_array().map(lambda s: "a = " + s),
    _deep_inline_table().map(lambda s: "a = " + s),
    _utf8_document,
    _multibyte_document,
    _bare_utf8_key,
    _control_document,
    _raw_utf8_document,
    _file_like,
    _rtos_document,
)
```