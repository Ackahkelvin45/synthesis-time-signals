```python
import json
from hypothesis import strategies as st

# ---------- low level character pools ----------

_bare_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
_bare_key = st.text(alphabet=_bare_chars, min_size=1, max_size=12)

_quoted_key_basic = st.text(
    alphabet=st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)),
    max_size=8,
).map(lambda s: '"' + s + '"')

_quoted_key_literal = st.text(
    alphabet=st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)),
    max_size=8,
).map(lambda s: "'" + s + "'")

_simple_key = st.one_of(_bare_key, _quoted_key_basic, _quoted_key_literal)


def _join(parts):
    return "".join(parts)


_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda xs: ".".join(xs))

_key = st.one_of(_simple_key, _dotted_key)


# ---------- strings ----------

_esc_simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)
_esc_uni = _hex4.map(lambda h: "\\u" + h)
_esc_exuni = _hex8.map(lambda h: "\\U" + h)
_esc = st.one_of(_esc_simple, _esc_uni, _esc_exuni)

_basic_char = st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",))
_basic_body = st.one_of(_basic_char, _esc)

_basic_string = st.lists(_basic_body, max_size=10).map(lambda xs: '"' + "".join(xs) + '"')

_literal_char = st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",))
_literal_string = st.lists(_literal_char, max_size=10).map(lambda xs: "'" + "".join(xs) + "'")

_ml_basic_char = st.characters(blacklist_characters='\\"', blacklist_categories=("Cs",))
_ml_basic_body = st.one_of(_ml_basic_char, _esc, st.just("\n"), st.just("\r\n"))
_ml_basic_string = st.lists(_ml_basic_body, max_size=10).map(
    lambda xs: '"""' + "".join(xs) + '"""'
)

_ml_literal_char = st.characters(blacklist_characters="'", blacklist_categories=("Cs",))
_ml_literal_string = st.lists(_ml_literal_char, max_size=10).map(
    lambda xs: "'''" + "".join(xs) + "'''"
)

_string = st.one_of(_basic_string, _literal_string, _ml_basic_string, _ml_literal_string)


# ---------- numbers ----------

_sign = st.sampled_from(["", "+", "-"])

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_underscored_digits = st.lists(
    st.text(alphabet="0123456789", min_size=1, max_size=3), min_size=1, max_size=4
).map(lambda xs: "_".join(xs))

_dec_int = st.builds(
    lambda s, d: s + d,
    _sign,
    st.one_of(_digits, _underscored_digits),
)

_hex_int = st.builds(
    lambda s, d: s + "0x" + d,
    _sign,
    st.lists(st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_oct_int = st.builds(
    lambda s, d: s + "0o" + d,
    _sign,
    st.lists(st.text(alphabet="01234567", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_bin_int = st.builds(
    lambda s, d: s + "0b" + d,
    _sign,
    st.lists(st.text(alphabet="01", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_exp = st.builds(
    lambda e, s, d: e + s + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.one_of(_digits, _underscored_digits),
)
_frac = st.builds(lambda d: "." + d, st.one_of(_digits, _underscored_digits))

_float = st.builds(
    lambda s, base, tail: s + base + tail,
    _sign,
    st.one_of(_digits, _underscored_digits),
    st.one_of(
        _exp,
        st.builds(lambda f, e: f + e, _frac, _exp),
        _frac,
        st.just("."),   # 1. accepted by parser
    ),
)
_float_leading_dot = st.builds(
    lambda s, f: s + f,
    _sign,
    st.builds(lambda f, e: f + e, _frac, st.one_of(_exp, st.just(""))),
)
_inf_nan = st.builds(
    lambda s, w: s + w, _sign, st.sampled_from(["inf", "nan"])
)
_floating = st.one_of(_float, _float_leading_dot, _inf_nan)


# ---------- booleans ----------

_boolean = st.sampled_from(["true", "false"])


# ---------- dates ----------

_two = st.text(alphabet="0123456789", min_size=2, max_size=2)
_four = st.text(alphabet="0123456789", min_size=4, max_size=4)
_year = _four
_month = _two
_day = _two
_hour = _two
_minute = _two
_second = _two
_secfrac = st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6))
_partial_time = st.builds(
    lambda h, m, s, f: h + ":" + m + ":" + s + f,
    _hour, _minute, _second, st.one_of(_secfrac, st.just("")),
)
_numoffset = st.builds(
    lambda s, h, m: s + h + ":" + m,
    st.sampled_from(["+", "-"]), _hour, _minute,
)
_offset = st.one_of(st.just("Z"), _numoffset)
_full_date = st.builds(lambda y, m, d: y + "-" + m + "-" + d, _year, _month, _day)
_delim = st.sampled_from(["T", "t", " "])
_full_time = st.builds(lambda pt, off: pt + off, _partial_time, _offset)

_offset_date_time = st.builds(
    lambda d, dl, t: d + dl + t, _full_date, _delim, _full_time
)
_local_date_time = st.builds(
    lambda d, dl, t: d + dl + t, _full_date, _delim, _partial_time
)
_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(_offset_date_time, _local_date_time, _local_date, _local_time)


# ---------- recursive values: arrays and inline tables ----------

_leaf_value = st.one_of(_string, _integer, _floating, _boolean, _date_time)

_ws = st.sampled_from(["", " ", "\t"])
_nl = st.sampled_from(["\n", "\r\n"])
_comment = st.builds(
    lambda c: "#" + c,
    st.text(
        alphabet=st.characters(blacklist_characters="\n\r", blacklist_categories=("Cs",)),
        max_size=12,
    ),
)


def _array_of(inner):
    elem = st.builds(
        lambda pre, v, post: pre + v + post,
        st.one_of(_ws, _nl, st.builds(lambda c: c + "\n", _comment)),
        inner,
        st.one_of(_ws, st.builds(lambda c: " " + c, _comment)),
    )
    body = st.lists(elem, max_size=4).map(lambda xs: (",".join(xs)))
    with_trailing = st.one_of(body, body.map(lambda b: b + ","))
    return st.builds(
        lambda lb, b, rb: "[" + lb + b + rb + "]",
        st.one_of(_ws, _nl),
        with_trailing,
        st.one_of(_ws, _nl),
    )


def _inline_table_of(inner):
    pair = st.builds(
        lambda k, v: k + " = " + v, _simple_key, inner
    )
    body = st.lists(pair, max_size=3).map(lambda xs: ", ".join(xs))
    with_trailing = st.one_of(body, body.map(lambda b: b + ","))
    return st.builds(
        lambda b: "{" + b + "}",
        with_trailing,
    )


_value = st.recursive(
    _leaf_value,
    lambda children: st.one_of(_array_of(children), _inline_table_of(children)),
    max_leaves=8,
)


# ---------- deep nesting band (1500-2048) ----------

_deep_depth = st.integers(min_value=1500, max_value=2048)


def _deep_array(depth):
    return "[" * depth + "]" * depth


_deep_array_strategy = _deep_depth.map(_deep_array)

_deep_inline_depth = st.integers(min_value=300, max_value=800)


def _deep_inline(depth):
    # nested inline tables: {a = {a = {... 1 ...}}}
    return "{a = " * depth + "1" + "}" * depth


_deep_inline_strategy = _deep_inline_depth.map(_deep_inline)


# ---------- key/value lines, tables ----------

_key_value = st.builds(
    lambda k, v: k + " = " + v, _key, _value
)

_comment_line = st.one_of(_comment, st.just(""))

_standard_table = st.builds(
    lambda k: "[" + k + "]", _key
)
_array_table = st.builds(
    lambda k: "[[" + k + "]]", _key
)


def _line_with_comment(expr):
    return st.builds(
        lambda e, c: e + c,
        expr,
        st.one_of(st.just(""), st.builds(lambda c: " " + c, _comment)),
    )


_expression = st.one_of(
    _line_with_comment(_key_value),
    _line_with_comment(_standard_table),
    _line_with_comment(_array_table),
    _comment,
)


def _document(exprs):
    return exprs.map(lambda xs: "\n".join(xs))


_document_strategy = st.lists(_expression, max_size=6).map(lambda xs: "\n".join(xs))


# ---------- malformed / near-valid inputs ----------

_malformed = st.one_of(
    # unterminated strings
    st.builds(lambda s: 'a = "' + s, st.text(alphabet="abc ", max_size=5)),
    st.builds(lambda s: "a = '" + s, st.text(alphabet="abc ", max_size=5)),
    st.builds(lambda s: 'a = """' + s, st.text(alphabet="abc\n", max_size=5)),
    # one missing / doubled delimiter
    st.just("a = [1, 2"),
    st.just("a = [1, 2]]"),
    st.just("a = {b = 1"),
    st.just("a = {b = 1}}"),
    st.just("[t"),
    st.just("[[t]"),
    st.just("[t]]"),
    st.just("a = 1 = 2"),
    # stray tokens
    st.just("a = @"),
    st.just("a = 1 2"),
    st.just("= 1"),
    st.just("a ="),
    st.just("a 1"),
    # newline inside inline table (rejected)
    st.just("a = {b = 1,\nc = 2}"),
    # invalid escape
    st.just('a = "\\q"'),
    st.just('a = "\\u12"'),
    # bare unicode key
    st.just("café = 1"),
    # value on next line
    st.just("a =\n1"),
    # duplicate keys / tables (rejected)
    st.just("a = 1\na = 2"),
    st.just("[t]\n[t]"),
    st.just("[[a]]\n[a]"),
    st.just("a.b = 1\na.b = 2"),
    st.just("a = {b = 1}\na = {b = 2}"),
)


# ---------- edge-case documents ----------

_edge = st.one_of(
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("# comment\n"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just('a = "x\x01y"'),
    st.just("# control \x01 char"),
    st.just("a = {b = 1,}"),
    st.just("a = 1979-02-30"),
    st.just("a = 1979-05-27 07:32:00Z"),
    st.just("a = 1e309"),
    st.just("a = 9223372036854775808"),
    st.just("a = -inf"),
    st.just("a = +nan"),
    st.just("a = 0xdead_beef"),
    st.just("a = 0o755"),
    st.just("a = 0b1010"),
    st.just("a = 1_000"),
    st.just("a = []"),
    st.just("a = {}"),
    st.just("a = [1, 2, 3,]"),
    st.just("a = [\n1,\n2,\n]"),
    st.just("a = [\n# c\n1,\n]"),
    st.just('a = "\\u0000"'),
    st.just('a = "\\U0001F600"'),
    st.just("a = 'raw\\text'"),
    st.just('a = """multi\nline"""'),
    st.just("a = '''multi\nline'''"),
    st.just("\t a = 1"),
    st.just("a = 1\r\nb = 2"),
    st.just("a = 1"),  # no trailing newline
    st.just("a = 1\n"),
    st.just("a = " + "k" * 10000),
    st.just("[super]\n[super.sub]"),
    st.just("[super.sub]\n[super]"),
    st.just('a = "tab\there"'),
    st.just('a = "quote\\"inside"'),
    _deep_array_strategy,
    _deep_inline_strategy,
)


# ---------- UTF-8 / unicode encoding band ----------
# The parser's toml_utf8_to_ucs / toml_ucs_to_utf8 / toml_rtos / norm_lit_str
# routines are exercised by non-ASCII content in strings and keys.  Generate
# multi-byte UTF-8 sequences (2, 3, and 4 byte code points), including
# boundary values, to hit the codepoint-decoding branches.

_utf8_2byte = st.integers(min_value=0x80, max_value=0x7FF).map(chr)
_utf8_3byte = st.integers(min_value=0x800, max_value=0xFFFF).filter(
    lambda c: not (0xD800 <= c <= 0xDFFF)
).map(chr)
_utf8_4byte = st.integers(min_value=0x10000, max_value=0x10FFFF).map(chr)

_utf8_edges = st.sampled_from(
    [
        "\u0080", "\u07ff",           # 2-byte boundaries
        "\u0800", "\uffff",           # 3-byte boundaries
        "\U00010000", "\U0010ffff",   # 4-byte boundaries
        "\u00e9", "\u00fc", "\u00df",  # common latin
        "\u03b1", "\u4e2d", "\u6587",  # greek / CJK
        "\U0001F600", "\U0001F1E6",   # emoji
        "\u0000", "\u007f",           # control / DEL
    ]
)

_utf8_char = st.one_of(_utf8_2byte, _utf8_3byte, _utf8_4byte, _utf8_edges)


def _utf8_string_body(chars):
    return st.lists(chars, min_size=0, max_size=8).map(lambda xs: "".join(xs))


_utf8_basic_string = st.builds(
    lambda body: '"' + body + '"',
    _utf8_string_body(st.one_of(_utf8_char, _basic_char, _esc)),
)
_utf8_literal_string = st.builds(
    lambda body: "'" + body + "'",
    _utf8_string_body(st.one_of(_utf8_char, _literal_char)),
)
_utf8_ml_basic = st.builds(
    lambda body: '"""' + body + '"""',
    _utf8_string_body(st.one_of(_utf8_char, _ml_basic_char, _esc, st.just("\n"))),
)
_utf8_ml_literal = st.builds(
    lambda body: "'''" + body + "'''",
    _utf8_string_body(st.one_of(_utf8_char, _ml_literal_char, st.just("\n"))),
)

_utf8_value = st.one_of(
    _utf8_basic_string, _utf8_literal_string, _utf8_ml_basic, _utf8_ml_literal
)

_utf8_quoted_key = st.builds(
    lambda body: '"' + body + '"',
    _utf8_string_body(st.one_of(_utf8_char, _basic_char)),
)
_utf8_literal_key = st.builds(
    lambda body: "'" + body + "'",
    _utf8_string_body(st.one_of(_utf8_char, _literal_char)),
)

_utf8_document = st.one_of(
    st.builds(lambda v: "a = " + v, _utf8_value),
    st.builds(lambda v: "a = " + v + "\n", _utf8_value),
    st.builds(lambda k, v: k + " = " + v, st.one_of(_utf8_quoted_key, _utf8_literal_key), _value),
    st.builds(lambda k: "[" + k + "]", st.one_of(_utf8_quoted_key, _utf8_literal_key)),
)


# ---------- targeted unicode escape decoding (toml_utf8_to_ucs / toml_ucs_to_utf8 / toml_rtos / norm_lit_str) ----------
# These routines were 0% covered.  Drive them with explicit \u / \U escapes
# covering each byte-length branch, plus raw multi-byte literals in both
# basic and literal strings, plus escaped unicode inside quoted keys.

_ucs_escape = st.one_of(
    # 1-byte codepoints
    st.sampled_from(["\\u0000", "\\u0041", "\\u007f"]),
    # 2-byte codepoints
    st.sampled_from(["\\u0080", "\\u00e9", "\\u07ff"]),
    # 3-byte codepoints
    st.sampled_from(["\\u0800", "\\u4e2d", "\\uffff"]),
    # 4-byte codepoints via \U
    st.sampled_from(["\\U00010000", "\\U0001F600", "\\U0010ffff"]),
    # general escaped unicode
    _esc_uni,
    _esc_exuni,
)

_ucs_basic_string = st.builds(
    lambda parts: '"' + "".join(parts) + '"',
    st.lists(st.one_of(_ucs_escape, _basic_char), min_size=1, max_size=6),
)

_ucs_literal_string = st.builds(
    lambda parts: "'" + "".join(parts) + "'",
    st.lists(st.one_of(_utf8_char, _literal_char), min_size=1, max_size=6),
)

_ucs_ml_basic = st.builds(
    lambda parts: '"""' + "".join(parts) + '"""',
    st.lists(st.one_of(_ucs_escape, _utf8_char, st.just("\n")), min_size=1, max_size=6),
)

_ucs_ml_literal = st.builds(
    lambda parts: "'''" + "".join(parts) + "'''",
    st.lists(st.one_of(_utf8_char, st.just("\n")), min_size=1, max_size=6),
)

_ucs_quoted_key = st.builds(
    lambda parts: '"' + "".join(parts) + '"',
    st.lists(st.one_of(_ucs_escape, _utf8_char, _basic_char), min_size=1, max_size=6),
)

_ucs_literal_key = st.builds(
    lambda parts: "'" + "".join(parts) + "'",
    st.lists(st.one_of(_utf8_char, _literal_char), min_size=1, max_size=6),
)

_ucs_document = st.one_of(
    st.builds(lambda v: "a = " + v, st.one_of(_ucs_basic_string, _ucs_literal_string, _ucs_ml_basic, _ucs_ml_literal)),
    st.builds(lambda k, v: k + " = " + v, st.one_of(_ucs_quoted_key, _ucs_literal_key), _value),
    st.builds(lambda k: "[" + k + "]", st.one_of(_ucs_quoted_key, _ucs_literal_key)),
    st.builds(lambda k: "[[" + k + "]]", st.one_of(_ucs_quoted_key, _ucs_literal_key)),
)


# ---------- targeted timestamp offsets (toml_timestamp_at) ----------
# toml_timestamp_at (0% coverage) is reached by offset-date-time values.
# Emit many offset date-times with varied offsets, second fractions, and
# delimiters, both as plain values and inside documents/arrays.

_ts_offset = st.one_of(
    st.just("Z"),
    st.just("z"),
    _numoffset,
    st.just("+00:00"),
    st.just("-00:00"),
    st.just("+23:59"),
    st.just("-23:59"),
)

_ts_secfrac_opt = st.one_of(
    st.just(""),
    st.just("."),
    st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=9)),
)

_ts_time = st.builds(
    lambda h, m, s, f: h + ":" + m + ":" + s + f,
    _hour, _minute, _second, _ts_secfrac_opt,
)

_ts_datetime = st.builds(
    lambda d, dl, t, off: d + dl + t + off,
    _full_date, _delim, _ts_time, _ts_offset,
)

_ts_document = st.one_of(
    st.builds(lambda v: "a = " + v, _ts_datetime),
    st.builds(lambda v: "a = " + v + "\n", _ts_datetime),
    st.builds(lambda v: "a = [" + v + "]", _ts_datetime),
    st.builds(lambda v1, v2: "a = " + v1 + "\nb = " + v2, _ts_datetime, _ts_datetime),
)


# ---------- file-input style documents (toml_parse_file) ----------
# toml_parse_file reads whole documents from a stream; emit realistic
# multi-line documents with trailing newlines, comments, and tables to
# exercise the file-level entry point.

_file_doc = st.builds(
    lambda lines: "\n".join(lines) + "\n",
    st.lists(_expression, min_size=1, max_size=8),
)

_file_doc_no_nl = st.builds(
    lambda lines: "\n".join(lines),
    st.lists(_expression, min_size=1, max_size=8),
)


# ---------- targeted coverage boosters for 0%-covered functions ----------
# Force each under-covered routine to be reached by constructing inputs that
# are guaranteed to reach the relevant code paths, rather than relying on the
# broad generators to hit them by chance.

# toml_utf8_to_ucs / toml_ucs_to_utf8: escaped unicode at every byte-length
# boundary, as the sole content of a basic string value and as a key.
_ucs_probe_value = st.sampled_from(
    [
        "a = \"\\u0000\"",
        "a = \"\\u0041\"",
        "a = \"\\u007f\"",
        "a = \"\\u0080\"",
        "a = \"\\u00e9\"",
        "a = \"\\u07ff\"",
        "a = \"\\u0800\"",
        "a = \"\\u4e2d\"",
        "a = \"\\uffff\"",
        "a = \"\\U00010000\"",
        "a = \"\\U0001F600\"",
        "a = \"\\U0010ffff\"",
        "a = \"\\u00e9\\u4e2d\\U0001F600\"",
        "a = \"x\\u4e2dy\"",
        "a = \"\\u4e2d\"\nb = 1",
        "a = \"\\u4e2d\"\n",
    ]
)

# norm_lit_str: literal strings with raw multi-byte UTF-8 content.
_lit_probe_value = st.sampled_from(
    [
        "a = '\u00e9'",
        "a = '\u4e2d\u6587'",
        "a = '\U0001F600'",
        "a = '\u00e9\u4e2d\U0001F600'",
        "a = 'x\u4e2dy'",
        "a = '''\u4e2d'''",
        "a = '''\n\u4e2d\n'''",
        "a = '\u00e9'\nb = 1",
        "a = '\u4e2d'\n",
    ]
)

# toml_rtos: string values that require escape processing / trimming.
_rtos_probe_value = st.sampled_from(
    [
        "a = \"\"",
        "a = \"x\"",
        "a = \"\\n\\t\\r\\\\\\\"\"",
        "a = \"\\u4e2d\\u6587\"",
        "a = \"\"\"\"\"\"",
        "a = \"\"\"x\"\"\"",
        "a = \"\"\"\nx\n\"\"\"",
        "a = ''''''",
        "a = '''x'''",
        "a = '''\nx\n'''",
        "a = \"\\u0000\"",
        "a = \"\"\n",
    ]
)

# toml_parse_file: whole documents fed to the file entry point, with trailing
# newline, comments, tables, and multi-line strings.
_file_probe = st.sampled_from(
    [
        "a = 1\n",
        "a = 1",
        "a = \"x\"\n",
        "[t]\na = 1\n",
        "[[t]]\na = 1\n",
        "# c\na = 1\n",
        "a = \"\"\"\nx\n\"\"\"\n",
        "a = '''\nx\n'''\n",
        "a = 1\nb = 2\n",
        "a = \"\\u4e2d\"\n",
        "a = '\u4e2d'\n",
        "[t]\n[[t]]\n",
        "\n\n\n",
        "# only\n",
    ]
)

_coverage_probe = st.one_of(
    _ucs_probe_value,
    _lit_probe_value,
    _rtos_probe_value,
    _file_probe,
)


strategy = st.one_of(
    _document_strategy,
    _edge,
    _malformed,
    _utf8_document,
    _ucs_document,
    _ts_document,
    _file_doc,
    _file_doc_no_nl,
    _coverage_probe,
    st.builds(lambda v: "a = " + v, _value),
    st.builds(lambda v: "a = " + v + "\n", _value),
)
```