```python
from hypothesis import strategies as st
import json

# ---------- small helpers ----------

def _join(parts):
    return "".join(parts)

_ws = st.sampled_from(["", " ", "\t", "  "])
_nl = st.sampled_from(["\n", "\r\n"])

def _comment():
    body = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="\x00\n\r",
        ),
        max_size=20,
    )
    return st.builds(lambda b: "#" + b, body)

# ---------- strings ----------

def _esc():
    simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
    uni = st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4),
    )
    exuni = st.builds(
        lambda h: "\\U" + h,
        st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8),
    )
    return st.one_of(simple, uni, exuni)

_basic_char = st.one_of(
    st.characters(blacklist_categories=("Cs",), blacklist_characters='"\x00\n\r\\'),
    _esc(),
    st.just("\x00".replace("\x00", "\\u0000")),
    st.just("\x01"),
    st.just("\x7f"),
)

def _basic_string():
    inner = st.lists(_basic_char, max_size=8).map(_join)
    return st.builds(lambda s: '"' + s + '"', inner)

def _literal_string():
    inner = st.text(
        alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="'\x00\n\r"),
        max_size=8,
    )
    return st.builds(lambda s: "'" + s + "'", inner)

def _ml_basic_string():
    piece = st.one_of(
        st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
        _esc(),
        st.just("\n"),
        st.just("\r\n"),
        st.just("\\\n"),
    )
    inner = st.lists(piece, max_size=10).map(_join)
    return st.builds(lambda s: '"""' + s + '"""', inner)

def _ml_literal_string():
    inner = st.text(
        alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
        max_size=10,
    )
    return st.builds(lambda s: "'''" + s + "'''", inner)

def _string():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )

# ---------- numbers ----------

_digit = st.sampled_from("0123456789")
_hexd = st.sampled_from("0123456789abcdefABCDEF")
_octd = st.sampled_from("01234567")
_bind = st.sampled_from("01")

def _digits_with_underscores(alphabet, min_len=1, max_len=6):
    chunk = st.one_of(
        alphabet.map(lambda c: c),
        st.tuples(st.just("_"), alphabet).map(lambda t: t[0] + t[1]),
    )
    return st.builds(
        lambda first, rest: first + "".join(rest),
        alphabet,
        st.lists(chunk, min_size=min_len - 1, max_size=max_len - 1),
    )

def _dec_int():
    sign = st.sampled_from(["", "+", "-"])
    body = st.one_of(
        st.just("0"),
        st.builds(
            lambda first, rest: first + "".join(rest),
            st.sampled_from("123456789"),
            st.lists(
                st.one_of(
                    _digit,
                    st.tuples(st.just("_"), _digit).map(lambda t: t[0] + t[1]),
                ),
                max_size=5,
            ),
        ),
        st.just("007"),
        st.just("000123"),
        st.just("9" * 25),
        st.just("1" + "_0" * 10),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])

def _hex_int():
    return st.builds(
        lambda body: "0x" + body,
        _digits_with_underscores(_hexd),
    )

def _oct_int():
    return st.builds(
        lambda body: "0o" + body,
        _digits_with_underscores(_octd),
    )

def _bin_int():
    return st.builds(
        lambda body: "0b" + body,
        _digits_with_underscores(_bind),
    )

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _exp():
    sign = st.sampled_from(["", "+", "-"])
    body = _digits_with_underscores(_digit, 1, 4)
    return st.tuples(st.sampled_from(["e", "E"]), sign, body).map(lambda t: t[0] + t[1] + t[2])

def _float():
    sign = st.sampled_from(["", "+", "-"])
    intpart = st.one_of(
        st.just("0"),
        st.sampled_from(["1", "12", "123", "1_000", "9" * 20]),
        st.just("007"),
    )
    frac = st.builds(
        lambda body: "." + body,
        st.one_of(
            _digits_with_underscores(_digit, 1, 4),
            st.just(""),
        ),
    )
    exp = st.one_of(st.just(""), _exp())
    core = st.tuples(intpart, frac, exp).map(lambda t: t[0] + t[1] + t[2])
    special = st.sampled_from(["inf", "nan", "1e309", "1.E5", ".5", "1."])
    return st.tuples(sign, st.one_of(core, special)).map(lambda t: t[0] + t[1])

def _bool():
    return st.sampled_from(["true", "false"])

# ---------- date-times ----------

_two = st.text(alphabet="0123456789", min_size=2, max_size=2)
_four = st.text(alphabet="0123456789", min_size=4, max_size=4)

def _date():
    return st.tuples(_four, _two, _two).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])

def _partial_time():
    secfrac = st.one_of(st.just(""), st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=3)))
    return st.tuples(_two, _two, _two, secfrac).map(
        lambda t: t[0] + ":" + t[1] + ":" + t[2] + t[3]
    )

def _offset():
    return st.one_of(
        st.just("Z"),
        st.tuples(st.sampled_from(["+", "-"]), _two, _two).map(
            lambda t: t[0] + t[1] + ":" + t[2]
        ),
    )

def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    offset_dt = st.tuples(_date(), delim, _partial_time(), _offset()).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )
    local_dt = st.tuples(_date(), delim, _partial_time()).map(
        lambda t: t[0] + t[1] + t[2]
    )
    local_date = _date()
    local_time = _partial_time()
    weird = st.sampled_from(["1979-02-30", "1979-05-27 07:32:00Z", "0000-00-00"])
    return st.one_of(offset_dt, local_dt, local_date, local_time, weird)

# ---------- keys ----------

_unquoted_char = st.sampled_from(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
)

def _unquoted_key():
    return st.builds(
        lambda first, rest: first + "".join(rest),
        _unquoted_char,
        st.lists(_unquoted_char, max_size=8),
    )

def _quoted_key():
    return st.one_of(_basic_string(), _literal_string())

def _simple_key():
    return st.one_of(_unquoted_key(), _quoted_key())

def _dotted_key():
    return st.lists(_simple_key(), min_size=2, max_size=3).map(lambda ks: ".".join(ks))

def _key():
    return st.one_of(_simple_key(), _dotted_key())

# ---------- recursive values ----------

def _leaf_value():
    return st.one_of(
        _string(),
        _integer(),
        _float(),
        _bool(),
        _date_time(),
    )

def _value(draw_depth):
    return st.recursive(
        _leaf_value(),
        lambda children: st.one_of(
            _array(children),
            _inline_table(children),
        ),
        max_leaves=20,
    )

def _array(children):
    def assemble(items):
        if not items:
            return "[]"
        out = []
        for i, it in enumerate(items):
            out.append(it)
        joined = ", ".join(out)
        return "[" + joined + "]"
    return st.builds(assemble, st.lists(children, max_size=5))

def _inline_table(children):
    def assemble(pairs):
        if not pairs:
            return "{}"
        body = ", ".join(k + " = " + v for k, v in pairs)
        return "{" + body + "}"
    pair = st.tuples(_key(), children)
    return st.builds(assemble, st.lists(pair, max_size=4))

_value_s = _value(0)

# ---------- document structure ----------

def _key_value_line():
    return st.tuples(_key(), _value_s).map(lambda t: t[0] + " = " + t[1])

def _table_header():
    return st.builds(lambda k: "[" + k + "]", _key())

def _array_table_header():
    return st.builds(lambda k: "[[" + k + "]]", _key())

def _expression():
    kv = _key_value_line()
    tbl = _table_header()
    atbl = _array_table_header()
    cmt = _comment()
    return st.one_of(kv, tbl, atbl, cmt)

def _document():
    exprs = st.lists(_expression(), max_size=6)
    trailing = st.one_of(st.just(""), _nl)
    def assemble(lines):
        if not lines:
            return trailing.example() if False else ""
        return "\n".join(lines) + "\n"
    return st.builds(assemble, exprs)

# ---------- malformed / edge cases ----------

def _malformed():
    return st.sampled_from([
        'a = "unterminated',
        "a = 'unterminated",
        'a = """unterminated',
        "a = '''unterminated",
        "a = [1, 2",
        "a = [1, 2,]",
        "a = {b = 1,}",
        "a = {b = 1",
        "a = {b = 1\n}",
        "a = 1\na = 1",
        "[t]\n[t]",
        "a = \\q",
        "a =\n1",
        "a = 1 2",
        "= 1",
        "a =",
        "[t",
        "[[t]",
        "a = 1_",
        "a = 0x",
        "a = 1e",
        "a = .",
        "a = 1979-05-27T",
        '"" = 1',
        "a = true false",
        "a = [1,,2]",
        "a = {,}",
        "a = {b}",
        "a = {b = }",
        "a = [}",
        "a = {]",
        "a = 1 # comment\nb = 2",
        "a = 1\r\nb = 2",
        "a.b.c = 1",
        "[a.b]\nc = 1",
        "a = 1 # ctrl\x01\n",
        'a = "x\x01y"',
        "a = 007",
        "a = 1.",
        "a = .5",
        "a = 1979-02-30",
        "a = 1e309",
        "a = -inf",
        "a = nan",
        "a = 0xFFFFFFFFFFFFFFFFFFFF",
        "a = 1_000_000",
        "a = []",
        "a = {}",
        "[t]\n[[a]]",
        "a = [1, [2, [3, [4]]]]",
        "a = {b = {c = {d = 1}}}",
    ])

def _deep_array(depth):
    def gen(d):
        return "[" * d + "]" * d
    return st.integers(min_value=1, max_value=2048).map(gen)

def _deep_inline(depth):
    def gen(d):
        s = "1"
        for i in range(d):
            s = "{a = " + s + "}"
        return s
    return st.integers(min_value=1, max_value=200).map(gen)

# ---------- utf8 / unicode edge cases ----------

def _utf8_edge():
    hi = st.text(
        alphabet=st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF,
                               blacklist_categories=("Cs",)),
        min_size=1, max_size=4,
    )
    def mk_basic(s):
        return 'a = "' + s + '"'
    def mk_lit(s):
        return "a = '" + s + "'"
    def mk_ml_basic(s):
        return 'a = """' + s + '"""'
    def mk_ml_lit(s):
        return "a = '''" + s + "'''"
    def mk_key(s):
        return '"' + s + '" = 1'
    def mk_table(s):
        return '["' + s + '"]\nx = 1'
    raw_bytes = st.sampled_from([
        'a = "\u00e9"',
        'a = "\u20ac"',
        'a = "\U0001F600"',
        'a = "\u0000"',
        'a = "\u007f"',
        'a = "\u0080"',
        'a = "\U0010FFFF"',
        'a = "\\u00e9"',
        'a = "\\U0001F600"',
        'a = "\\uD800"',
        'a = "\\uDFFF"',
        'a = "\\U00110000"',
        'a = "\\u12"',
        'a = "\\U0001F60"',
        'a = "\\uZZZZ"',
        'a = "\\UZZZZZZZZ"',
        'a = "\\x41"',
        'a = "\\u00e9\\u00e9"',
        'a = """\u00e9\n\u20ac"""',
        "a = '''\u00e9\n\u20ac'''",
        '"\u00e9" = 1',
        '["\u00e9"]\nx = 1',
        'a = 1979-05-27T07:32:00.\u00e9',
        'a = 1979-05-27T07:32:00+00:\u00e9\u00e9',
        'a = 1\u00e9',
        'a = 0x\u00e9',
        'a = 1e\u00e9',
        'a = 1.\u00e9',
        'a = \u00e9',
        '\u00ef\u00bb\u00bfa = 1',
        'a = 1\n\u00ef\u00bb\u00bf',
        'a = "\xff\xfe"',
        'a = "\xc3"',
        'a = "\xc3\x28"',
        'a = "\xe2\x82"',
        'a = "\xf0\x9f\x98"',
        'a = "\xed\xa0\x80"',
        'a = "\xc0\xaf"',
        'a = "\xf4\x90\x80\x80"',
    ])
    return st.one_of(
        raw_bytes,
        st.builds(mk_basic, hi),
        st.builds(mk_lit, hi),
        st.builds(mk_ml_basic, hi),
        st.builds(mk_ml_lit, hi),
        st.builds(mk_key, hi),
        st.builds(mk_table, hi),
    )

# ---------- targeted coverage improvements ----------

def _utf8_ucs_targeted():
    hi = st.text(
        alphabet=st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF,
                               blacklist_categories=("Cs",)),
        min_size=1, max_size=6,
    )
    def lit(s):
        return "a = '" + s + "'"
    def ml_lit(s):
        return "a = '''" + s + "'''"
    def lit_key(s):
        return "'" + s + "' = 1"
    def lit_table(s):
        return "['" + s + "']\nx = 1"
    def dt_frac(s):
        return "a = 1979-05-27T07:32:00." + s
    def dt_off(s):
        return "a = 1979-05-27T07:32:00+" + s
    def date_uni(s):
        return "a = " + s + "-05-27"
    def time_uni(s):
        return "a = 07:" + s + ":00"
    return st.one_of(
        st.builds(lit, hi),
        st.builds(ml_lit, hi),
        st.builds(lit_key, hi),
        st.builds(lit_table, hi),
        st.builds(dt_frac, hi),
        st.builds(dt_off, hi),
        st.builds(date_uni, hi),
        st.builds(time_uni, hi),
    )

def _datetime_targeted():
    def _mk(s):
        return "a = " + s
    samples = st.sampled_from([
        "1979-05-27T07:32:00Z",
        "1979-05-27T00:32:00-07:00",
        "1979-05-27T00:32:00.999999-07:00",
        "1979-05-27 07:32:00Z",
        "1979-05-27t07:32:00z",
        "1979-05-27T07:32:00",
        "1979-05-27T07:32:00.5",
        "1979-05-27T07:32:00.123456789",
        "1979-05-27T07:32:00+00:00",
        "1979-05-27T07:32:00-00:00",
        "0000-01-01T00:00:00Z",
        "9999-12-31T23:59:59Z",
        "1979-05-27",
        "07:32:00",
        "07:32:00.999",
        "1979-05-27T07:32:00+23:59",
        "1979-05-27T07:32:00-23:59",
        "1979-05-27T24:00:00",
        "1979-13-01",
        "1979-00-01",
        "1979-01-00",
        "1979-01-32",
        "1979-05-27T07:60:00",
        "1979-05-27T07:32:60",
    ])
    return samples.map(_mk)

# ---------- NEW: targeted coverage for uncovered functions ----------

def _norm_lit_str_targeted():
    # norm_lit_str is hit by literal strings; drive it with raw bytes,
    # varied lengths, embedded quotes, backslashes, and control chars.
    # Use raw byte strings (latin-1 encoded) to exercise toml_utf8_to_ucs
    # decoding paths inside norm_lit_str.
    raw = st.binary(min_size=1, max_size=8).map(lambda b: b.decode("latin-1"))
    def lit(s):
        # escape single quotes so the literal string is well-formed
        return "a = '" + s.replace("'", "''") + "'"
    def ml_lit(s):
        return "a = '''" + s + "'''"
    def lit_key(s):
        return "'" + s.replace("'", "''") + "' = 1"
    # Byte sequences specifically chosen to stress UTF-8 decoding
    byte_seqs = st.sampled_from([
        b"\xe9", b"\xc3\xa9", b"\xe2\x82\xac", b"\xf0\x9f\x98\x80",
        b"\x80", b"\xbf", b"\xc0\x80", b"\xe0\x80\x80",
        b"\xf0\x80\x80\x80", b"\xf4\x8f\xbf\xbf", b"\xf4\x90\x80\x80",
        b"\xed\xa0\x80", b"\xed\xbf\xbf", b"\xc2", b"\xc2\x80",
        b"\xff", b"\xfe", b"\x00", b"\x7f", b"\x80\x80",
        b"\xf5\x80\x80\x80", b"\xc1\xbf",
    ]).map(lambda b: b.decode("latin-1"))
    def lit_raw(s):
        return "a = '" + s + "'"
    def ml_lit_raw(s):
        return "a = '''" + s + "'''"
    return st.one_of(
        st.builds(lit, raw),
        st.builds(ml_lit, raw),
        st.builds(lit_key, raw),
        st.builds(lit_raw, byte_seqs),
        st.builds(ml_lit_raw, byte_seqs),
    )

def _rtos_targeted():
    # toml_rtos parses datetime strings; also covers toml_timestamp_at.
    # Mix valid shapes with boundary/invalid ones and raw byte fragments.
    valid = st.sampled_from([
        "1979-05-27T07:32:00Z",
        "1979-05-27T07:32:00.999999Z",
        "1979-05-27T07:32:00+07:00",
        "1979-05-27T07:32:00-07:00",
        "1979-05-27 07:32:00",
        "1979-05-27",
        "07:32:00",
        "07:32:00.5",
        "0000-01-01",
        "9999-12-31T23:59:59.999999Z",
    ])
    invalid = st.sampled_from([
        "1979-05-27T",
        "1979-05-27T07:32",
        "1979-05-27T07:32:00.",
        "1979-05-27T07:32:00+",
        "1979-05-27T07:32:00+07",
        "1979-05",
        "1979",
        "1979-5-27",
        "79-05-27",
        "1979-05-27T7:32:00",
        "1979-05-27T07:32:0Z",
        "1979-05-27T07:32:00.Z",
        "1979-05-27T07:32:00+7:00",
        "1979-05-27T07:32:00+07:0",
        "1979-05-27T07:32:00Zx",
        "1979-05-27T07:32:00+07:00x",
        "1979-05-27T07:32:00.1234567890",
        "1979-05-27T07:32:00.123456789012",
        "1979-05-27T07:32:00+07:00:00",
        "1979-05-27T07:32:00-",
        "1979-05-27T07:32:00+",
        "1979-05-27T07:32:00Z ",
        " 1979-05-27",
        "1979-05-27 ",
        "1979-05-27T07:32:00.000000000Z",
        "1979-05-27T07:32:00.0000000000000Z",
        "1979-05-27T07:32:00+00:00 ",
        "1979-05-27T07:32:00+00:0",
        "1979-05-27T07:32:00+0:00",
        "1979-05-27T07:32:00+0000",
        "1979-05-27T07:32:00Z+07:00",
        "1979-05-27T07:32:00.123+07:00",
        "1979-05-27T07:32:00.123",
        "1979-05-27T07:32:00.123456789012345",
        "1979-05-27T07:32:00.",
        "1979-05-27T07:32:00,",
        "1979-05-27T07:32:00:",
        "1979-05-27T07:32:00/",
        "1979-05-27T07:32:00Z/",
        "1979-05-27T07:32:00+07:00Z",
        "1979-05-27T07:32:00-07:00Z",
        "1979-05-27T07:32:00+07:00-07:00",
        "1979-05-27T07:32:00.123456789+07:00",
        "1979-05-27T07:32:00.123456789-07:00",
        "1979-05-27T07:32:00.1234567890123456789Z",
        "1979-05-27T07:32:00.1234567890123456789+07:00",
        "1979-05-27T07:32:00.1234567890123456789-07:00",
        "1979-05-27T07:32:00.1234567890123456789",
        "1979-05-27T07:32:00.1234567890123456789+",
        "1979-05-27T07:32:00.1234567890123456789-",
        "1979-05-27T07:32:00.1234567890123456789+0",
        "1979-05-27T07:32:00.1234567890123456789+00",
        "1979-05-27T07:32:00.1234567890123456789+00:",
        "1979-05-27T07:32:00.1234567890123456789+00:0",
        "1979-05-27T07:32:00.1234567890123456789+00:00",
        "1979-05-27T07:32:00.1234567890123456789+00:00Z",
        "1979-05-27T07:32:00.1234567890123456789+00:00-00:00",
        "1979-05-27T07:32:00.1234567890123456789+00:00+00:00",
        "1979-05-27T07:32:00.1234567890123456789+00:00:00",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.00000000000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.000000000000000000000000000000000000000000000000000",
        "1979-05-27T07:32:00.1234567890123456789+00:00.0000000000000000000000000000000000000000000000000000",
        "1979-05