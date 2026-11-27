```python
from hypothesis import strategies as st
import json

# ---------- leaf fragments ----------

BARE_SAFE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"

def _bare_key():
    return st.text(alphabet=BARE_SAFE, min_size=1, max_size=12)

def _quoted_key():
    return st.one_of(
        st.text(alphabet="abcXYZ019 _-", min_size=0, max_size=8).map(lambda s: '"' + s + '"'),
        st.text(alphabet="abcXYZ019 _-", min_size=0, max_size=8).map(lambda s: "'" + s + "'"),
    )

def _simple_key():
    return st.one_of(_bare_key(), _quoted_key())

def _key():
    return st.one_of(
        _simple_key(),
        st.lists(_simple_key(), min_size=2, max_size=3).map(lambda xs: ".".join(xs)),
    )

# ---------- strings ----------

_ESC = st.sampled_from(['\\"', "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t", "\\/",
                        "\\u00e9", "\\u0000", "\\uFFFF", "\\U0001F600"])

def _basic_char():
    return st.one_of(
        st.text(alphabet="abcXYZ019 _-.,;:", min_size=0, max_size=6),
        _ESC,
        st.sampled_from(["\t", "\x01", "\x7f"]),
        st.text(alphabet="éüñ漢字", min_size=0, max_size=3),
    )

def _basic_string():
    return st.lists(_basic_char(), max_size=5).map(lambda xs: '"' + "".join(xs) + '"')

def _literal_string():
    return st.text(alphabet="abcXYZ019 _-.,;:\t\x01", max_size=8).map(lambda s: "'" + s + "'")

def _ml_basic_string():
    inner = st.lists(
        st.one_of(
            st.text(alphabet="abcXYZ019 _-\n\t", max_size=6),
            _ESC,
            st.just("\\\n"),
        ),
        max_size=4,
    ).map(lambda xs: "".join(xs))
    return inner.map(lambda s: '"""' + s + '"""')

def _ml_literal_string():
    return st.text(alphabet="abcXYZ019 _-\n\t'", max_size=10).map(lambda s: "'''" + s + "'''")

def _string():
    return st.one_of(_basic_string(), _literal_string(), _ml_basic_string(), _ml_literal_string())

# ---------- numbers ----------

def _dec_int():
    return st.one_of(
        st.integers(min_value=-(2**70), max_value=2**70).map(str),
        st.just("007"),
        st.just("+0"),
        st.just("-0"),
        st.integers(min_value=0, max_value=10**6).map(lambda n: format(n, "_d") if n else "0"),
        st.just("1_000"),
    )

def _hex_int():
    return st.one_of(
        st.integers(min_value=0, max_value=2**128).map(lambda n: "0x" + format(n, "x")),
        st.just("0xdead_beef"),
        st.just("0x0"),
    )

def _oct_int():
    return st.integers(min_value=0, max_value=2**64).map(lambda n: "0o" + format(n, "o"))

def _bin_int():
    return st.integers(min_value=0, max_value=2**64).map(lambda n: "0b" + format(n, "b"))

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _float():
    return st.one_of(
        st.floats(allow_nan=False, allow_infinity=False).map(repr),
        st.sampled_from(["1.", ".5", "1e309", "-1e309", "1e-400", "6.626e-34",
                         "3_1.4_1", "0.0", "-0.0", "1E10", "1e+10"]),
        st.integers(min_value=-10**6, max_value=10**6).map(lambda n: "%d.%d" % (n, abs(n) % 1000)),
    )

def _inf_nan():
    return st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

# ---------- dates ----------

def _date():
    y = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
    m = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    d = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    return st.tuples(y, m, d).map(lambda t: "%s-%s-%s" % t)

def _partial_time():
    hh = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    mm = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    ss = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    frac = st.one_of(st.none(), st.integers(min_value=0, max_value=10**6).map(lambda n: ".%d" % n))
    return st.tuples(hh, mm, ss, frac).map(
        lambda t: "%s:%s:%s%s" % (t[0], t[1], t[2], t[3] or "")
    )

def _offset():
    return st.one_of(
        st.just("Z"),
        st.tuples(
            st.sampled_from(["+", "-"]),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        ).map(lambda t: t[0] + t[1] + ":" + t[2]),
    )

def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    return st.one_of(
        _date(),
        _partial_time(),
        st.tuples(_date(), delim, _partial_time()).map(lambda t: "".join(t)),
        st.tuples(_date(), delim, _partial_time(), _offset()).map(lambda t: "".join(t)),
        st.just("1979-02-30"),
        st.just("1979-05-27 07:32:00Z"),
    )

# ---------- recursive values ----------

def _leaf_value():
    return st.one_of(
        _string(),
        _integer(),
        _float(),
        _inf_nan(),
        st.sampled_from(["true", "false"]),
        _date_time(),
    )

def _value(draw_depth):
    def base():
        return _leaf_value()

    def extend(children):
        def mk_array():
            inner = st.one_of(
                st.none(),
                st.lists(children, max_size=4).map(lambda xs: ", ".join(xs)),
                st.lists(children, max_size=4).map(lambda xs: ", ".join(xs) + ","),
            )
            return inner.map(lambda s: "[" + (s or "") + "]")

        def mk_inline():
            def kv(v):
                return st.tuples(_key(), v).map(lambda t: t[0] + " = " + t[1])
            pairs = st.lists(kv(children), max_size=3)
            return st.one_of(
                pairs.map(lambda ps: "{" + ", ".join(ps) + "}"),
                pairs.map(lambda ps: "{" + ", ".join(ps) + ",}" if ps else "{}"),
            )

        return st.one_of(mk_array(), mk_inline())

    if draw_depth <= 0:
        return base()
    return st.one_of(base(), extend(_value(draw_depth - 1)))

def _value_with_depth():
    depth = st.one_of(
        st.integers(min_value=0, max_value=3),
        st.integers(min_value=4, max_value=12),
    )
    return depth.flatmap(lambda d: _value(d))

# ---------- documents ----------

def _comment():
    return st.text(alphabet="abcXYZ019 _-.,;:\t\x01", max_size=10).map(lambda s: "#" + s)

def _key_value():
    return st.tuples(_key(), _value_with_depth()).map(lambda t: t[0] + " = " + t[1])

def _table_header():
    return _key().map(lambda k: "[" + k + "]")

def _array_table_header():
    return _key().map(lambda k: "[[" + k + "]]")

def _line():
    return st.one_of(
        _key_value(),
        _table_header(),
        _array_table_header(),
        _comment(),
    )

def _maybe_comment_line(line):
    return st.tuples(line, st.one_of(st.none(), _comment())).map(
        lambda t: t[0] + ((" " + t[1]) if t[1] else "")
    )

def _document():
    lines = st.lists(_maybe_comment_line(_line()), max_size=6)
    return lines.map(lambda ls: "\n".join(ls))

# ---------- malformed near-valid inputs ----------

def _malformed():
    return st.one_of(
        st.just('a = "unterminated'),
        st.just("a = 'unterminated"),
        st.just('a = """unterminated'),
        st.just("a = [1, 2"),
        st.just("a = [1, 2]]"),
        st.just("a = {b = 1"),
        st.just("a = {b = 1}}"),
        st.just("[t"),
        st.just("[t]]"),
        st.just("[[t]"),
        st.just("[[t]]]"),
        st.just("a = 1 2"),
        st.just("a = @"),
        st.just("a = "),
        st.just("= 1"),
        st.just("a 1"),
        st.just("a =\n1"),
        st.just('a = "\\q"'),
        st.just("a = {b = 1,\nc = 2}"),
        st.just("a = 1\na = 2"),
        st.just("[t]\n[t]"),
        st.just("é = 1"),
    )

def _complete_document():
    return st.one_of(_document(), _malformed())

# ---------- byte-level / encoding edge cases ----------

def _raw_bytes_as_str():
    return st.binary(min_size=0, max_size=24).map(lambda b: b.decode("latin-1"))

def _byte_document():
    pre = st.sampled_from(["", "a = ", "a = \"", "a = '", "[", "[[", "a = ", "#"])
    post = st.sampled_from(["", "\n", "]", "]]", "\"", "'", "\"\"\"", "'''"])
    mid = _raw_bytes_as_str()
    return st.tuples(pre, mid, post).map(lambda t: t[0] + t[1] + t[2])

def _bom_document():
    return st.tuples(
        st.sampled_from(["\ufeff", "\ufeff\ufeff", ""]),
        _document(),
    ).map(lambda t: t[0] + t[1])

def _nul_document():
    return st.tuples(
        st.sampled_from(["a", "[t]", "a.b", "[[t]]"]),
        st.just("\x00"),
        st.sampled_from(["= 1", " = \"x\"", ""]),
    ).map(lambda t: "".join(t))

def _literal_string_edges():
    payloads = st.sampled_from([
        "1979-05-27T07:32:00Z",
        "1979-05-27 07:32:00",
        "1979-05-27",
        "07:32:00",
        "1979-05-27T00:32:00.999999-07:00",
        "0x10", "-0", "nan", "inf", "true", "1_000",
        "\\", "\\n", "\\u00e9", "\\\\",
        "line1\nline2",
        "trailing\\\n   continued",
        "with 'quote'",
        "",
    ])
    return st.one_of(
        payloads.map(lambda s: "'" + s + "'"),
        payloads.map(lambda s: "'''" + s + "'''"),
    )

def _string_edge_document():
    return st.tuples(
        st.one_of(_bare_key(), st.just("a")),
        st.just(" = "),
        _literal_string_edges(),
    ).map(lambda t: "".join(t))

def _file_like_document():
    header = st.one_of(
        st.just(""),
        st.just("[table]\n"),
        st.just("[[array]]\n"),
        st.just("[a.b.c]\n"),
    )
    body = st.lists(_maybe_comment_line(_line()), min_size=1, max_size=8).map(
        lambda ls: "\n".join(ls)
    )
    return st.tuples(header, body).map(lambda t: t[0] + t[1])

# ---------- targeted coverage of uncovered functions ----------

def _valid_utf8_string_document():
    chars = st.sampled_from([
        "a", "Z", "0", " ", "é", "ü", "ñ", "漢", "字", "€", "𝄞",
        "\u00e9", "\u20ac", "\U0001F600", "\u007f", "\u0080", "\u07ff",
        "\u0800", "\uffff",
    ])
    inner = st.lists(chars, max_size=8).map(lambda xs: "".join(xs))
    return st.tuples(
        st.one_of(_bare_key(), st.just("a")),
        st.just(" = \""),
        inner,
        st.just("\""),
    ).map(lambda t: "".join(t))

def _timestamp_value_document():
    ts = st.one_of(
        _date_time(),
        st.sampled_from([
            "1979-05-27T07:32:00Z",
            "1979-05-27T00:32:00.999999-07:00",
            "1979-05-27T00:32:00.999999+07:00",
            "1979-05-27 07:32:00",
            "1979-05-27",
            "07:32:00",
            "00:32:00.999999",
            "1979-13-45T99:99:99Z",
            "0000-00-00T00:00:00Z",
        ]),
    )
    return st.tuples(
        st.one_of(_bare_key(), st.just("a")),
        st.just(" = "),
        ts,
    ).map(lambda t: "".join(t))

def _number_value_document():
    num = st.one_of(
        _float(),
        _integer(),
        st.sampled_from([
            "1.0", "-0.0", "3.14", "1e10", "1E-10", "6.626e-34",
            "0.0", "9.999999", "1_000.000_1", "0x1p4",
        ]),
    )
    return st.tuples(
        st.one_of(_bare_key(), st.just("a")),
        st.just(" = "),
        num,
    ).map(lambda t: "".join(t))

def _multiline_literal_norm_document():
    body = st.sampled_from([
        "\nfoo\nbar\n",
        "\r\nfoo\r\nbar\r\n",
        "\\n\\t literal \\\\ backslash",
        "line1\nline2\nline3",
        "  leading spaces\n  more",
        "trailing spaces   \n",
        "'''nested'''",
        "''",
        "",
        "\n",
        "a\nb\nc\nd\ne",
    ])
    return st.tuples(
        st.one_of(_bare_key(), st.just("a")),
        st.just(" = '''"),
        body,
        st.just("'''"),
    ).map(lambda t: "".join(t))

def _multiline_basic_norm_document():
    body = st.sampled_from([
        "\nfoo\nbar\n",
        "\r\nfoo\r\nbar\r\n",
        "line1\\\n   continued",
        "esc \\u00e9 \\n \\t",
        "  leading\n  more",
        "",
        "\n",
        "a\\\n\nb",
    ])
    return st.tuples(
        st.one_of(_bare_key(), st.just("a")),
        st.just(" = \"\"\""),
        body,
        st.just("\"\"\""),
    ).map(lambda t: "".join(t))

def _parse_file_like_document():
    header = st.one_of(
        st.just(""),
        st.just("# leading comment\n"),
        st.just("[server]\n"),
        st.just("[[products]]\n"),
        st.just("[a.b.c]\n"),
    )
    section = st.one_of(
        _key_value(),
        _maybe_comment_line(_line()),
        st.just(""),
    )
    body = st.lists(section, min_size=2, max_size=10).map(lambda ls: "\n".join(ls))
    trailer = st.one_of(st.just(""), st.just("\n"), st.just("\n# end\n"))
    return st.tuples(header, body, trailer).map(lambda t: "".join(t))

# ---------- NEW: targeted generators for still-uncovered functions ----------

def _complete_valid_file():
    def kv_line():
        k = _bare_key()
        v = st.one_of(
            _integer(),
            _float(),
            st.sampled_from(["true", "false"]),
            st.text(alphabet="abcXYZ019 _-", max_size=6).map(lambda s: '"' + s + '"'),
            _date_time(),
        )
        return st.tuples(k, v).map(lambda t: t[0] + " = " + t[1])

    def table_block():
        hdr = st.one_of(
            _bare_key().map(lambda k: "[" + k + "]"),
            _bare_key().map(lambda k: "[[" + k + "]]"),
        )
        body = st.lists(kv_line(), min_size=0, max_size=3).map(lambda ls: "\n".join(ls))
        return st.tuples(hdr, body).map(lambda t: t[0] + ("\n" + t[1] if t[1] else ""))

    def doc():
        top = st.lists(kv_line(), min_size=0, max_size=3).map(lambda ls: "\n".join(ls))
        blocks = st.lists(table_block(), min_size=0, max_size=3).map(lambda ls: "\n".join(ls))
        return st.tuples(top, blocks).map(
            lambda t: ("\n".join(x for x in (t[0], t[1]) if x)) + "\n"
        )

    return doc()

def _unicode_escape_document():
    esc = st.one_of(
        st.sampled_from([
            "\\u0000", "\\u007f", "\\u0080", "\\u07ff", "\\u0800",
            "\\uffff", "\\uFFFF", "\\uD800", "\\uDFFF", "\\u00e9",
            "\\U00000000", "\\U0000FFFF", "\\U00010000",
            "\\U0010FFFF", "\\U00110000", "\\U0001F600",
        ]),
        st.integers(min_value=0, max_value=0x10FFFF).map(
            lambda n: "\\u%04x" % n if n <= 0xFFFF else "\\U%08x" % n
        ),
    )
    inner = st.lists(esc, min_size=1, max_size=4).map(lambda xs: "".join(xs))
    return st.tuples(
        st.one_of(_bare_key(), st.just("a")),
        st.just(" = \""),
        inner,
        st.just("\""),
    ).map(lambda t: "".join(t))

def _ucs_roundtrip_document():
    cp = st.integers(min_value=0, max_value=0x10FFFF)
    def mk(n):
        if n <= 0xFFFF:
            return "\\u%04x" % n
        return "\\U%08x" % n
    esc = cp.map(mk)
    body = st.lists(
        st.one_of(esc, st.text(alphabet="abcXYZ019 _-\n", max_size=4)),
        min_size=1, max_size=5,
    ).map(lambda xs: "".join(xs))
    return st.tuples(
        _bare_key(),
        st.just(" = \"\"\""),
        body,
        st.just("\"\"\""),
    ).map(lambda t: "".join(t))

# ---------- NEW: force toml_parse_file / toml_rtos / toml_utf8_to_ucs / norm_lit_str ----------

# toml_parse_file: complete valid docs. Bias toward *only* valid content
# with a trailing newline and no malformed tails, so the file-level loop
# reaches EOF cleanly. Use only the safest value forms.
def _safe_kv():
    k = _bare_key()
    v = st.one_of(
        st.sampled_from(["0", "1", "-1", "true", "false", "1.5", "0.0"]),
        st.text(alphabet="abcXYZ019 _-", max_size=6).map(lambda s: '"' + s + '"'),
        st.text(alphabet="abcXYZ019 _-", max_size=6).map(lambda s: "'" + s + "'"),
    )
    return st.tuples(k, v).map(lambda t: t[0] + " = " + t[1])

def _always_valid_file():
    def block():
        hdr = st.one_of(
            _bare_key().map(lambda k: "[" + k + "]"),
            _bare_key().map(lambda k: "[[" + k + "]]"),
        )
        body = st.lists(_safe_kv(), min_size=0, max_size=2).map(lambda ls: "\n".join(ls))
        return st.tuples(hdr, body).map(lambda t: t[0] + ("\n" + t[1] if t[1] else ""))
    top = st.lists(_safe_kv(), min_size=0, max_size=2).map(lambda ls: "\n".join(ls))
    blocks = st.lists(block(), min_size=0, max_size=2).map(lambda ls: "\n".join(ls))
    return st.tuples(top, blocks).map(
        lambda t: ("\n".join(x for x in (t[0], t[1]) if x)) + "\n"
    )

# toml_rtos: reached when parsing *literal* strings (single-quoted and
# multiline-literal). Bias toward literal strings with content that
# exercises the copy loop, including multiline literal with newlines.
def _literal_string_parse_document():
    simple = st.text(
        alphabet="abcXYZ019 _-.,;:\t!@$%^&*()",
        min_size=0, max_size=10,
    ).map(lambda s: "'" + s + "'")
    ml = st.text(
        alphabet="abcXYZ019 _-\n\t'",
        min_size=0, max_size=20,
    ).map(lambda s: "'''" + s + "'''")
    return st.tuples(
        _bare_key(),
        st.just(" = "),
        st.one_of(simple, ml),
    ).map(lambda t: "".join(t))

# toml_utf8_to_ucs: reached when parsing *basic* strings containing
# raw multibyte UTF-8 (not escapes). Bias toward raw non-ASCII bytes
# spanning 1/2/3/4-byte UTF-8 sequences.
def _raw_utf8_basic_string_document():
    chars = st.sampled_from([
        "a", "Z", "0", " ",
        "é", "ü", "ñ", "ÿ",           # 2-byte
        "Ā", "€", "漢", "字", "あ",   # 3-byte
        "𝄞", "\U0001F600", "\U0010FFFF",  # 4-byte
        "\u0080", "\u07ff", "\u0800", "\uffff",
    ])
    inner = st.lists(chars, min_size=1, max_size=8).map(lambda xs: "".join(xs))
    return st.tuples(
        _bare_key(),
        st.just(" = \""),
        inner,
        st.just("\""),
    ).map(lambda t: "".join(t))

# norm_lit_str: normalizes literal strings — reached for literal strings
# inside arrays/tables and as values. Bias toward literal strings with
# CRLF, tabs, and embedded quotes.
def _norm_lit_str_document():
    payload = st.sampled_from([
        "plain",
        "with\ttab",
        "with\rcr",
        "with\r\ncrlf",
        "line1\nline2",
        "  leading",
        "trailing  ",
        "a'b",
        "''",
        "",
        "\n",
        "\r\n",
        "mixed \r\n and \n",
        "unicode é ü ñ",
    ])
    simple = payload.map(lambda s: "'" + s + "'")
    ml = payload.map(lambda s: "'''" + s + "'''")
    return st.tuples(
        _bare_key(),
        st.just(" = "),
        st.one_of(simple, ml),
    ).map(lambda t: "".join(t))

# toml_ucs_to_utf8: encoder path. Reached when decoded codepoints are
# re-emitted (e.g. keys with escapes get normalized). Bias toward
# escaped keys and escaped multiline basic strings.
def _ucs_encode_document():
    cp = st.integers(min_value=0, max_value=0x10FFFF)
    def mk(n):
        if n <= 0xFFFF:
            return "\\u%04x" % n
        return "\\U%08x" % n
    esc = cp.map(mk)
    # escaped key (quoted key with escape) -> forces decoding then re-encoding
    key = st.lists(esc, min_size=1, max_size=2).map(
        lambda xs: '"' + "".join(xs) + '"'
    )
    val = st.one_of(
        st.lists(esc, min_size=1, max_size=3).map(lambda xs: '"' + "".join(xs) + '"'),
        st.lists(esc, min_size=1, max_size=3).map(lambda xs: '"' + "".join(xs) + '"'),
    )
    return st.tuples(key, st.just(" = "), val).map(lambda t: "".join(t))

strategy = st.one_of(
    _complete_document(),
    _byte_document(),
    _bom_document(),
    _nul_document(),
    _string_edge_document(),
    _file_like_document(),
    _valid_utf8_string_document(),
    _timestamp_value_document(),
    _number_value_document(),
    _multiline_literal_norm_document(),
    _multiline_basic_norm_document(),
    _parse_file_like_document(),
    _complete_valid_file(),
    _unicode_escape_document(),
    _ucs_roundtrip_document(),
    # New targeted generators for uncovered functions:
    _always_valid_file(),
    _literal_string_parse_document(),
    _raw_utf8_basic_string_document(),
    _norm_lit_str_document(),
    _ucs_encode_document(),
)
```