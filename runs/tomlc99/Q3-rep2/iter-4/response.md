```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(t):
    return "".join(t)

# ---------- keys ----------

_unquoted_key_chars = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)

_unquoted_key = st.text(_unquoted_key_chars, min_size=1, max_size=12)

_basic_key_esc = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_unicode_esc = st.integers(0, 0xFFFF).map(lambda n: "\\u%04X" % n)
_exunicode_esc = st.integers(0, 0x10FFFF).map(lambda n: "\\U%08X" % n)

_basic_key_body = st.one_of(
    st.text(st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)), max_size=8),
    _basic_key_esc,
    _unicode_esc,
    _exunicode_esc,
)

_basic_quoted_key = st.lists(_basic_key_body, max_size=4).map(lambda parts: '"' + "".join(parts) + '"')

_literal_quoted_key = st.text(
    st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)), max_size=8
).map(lambda s: "'" + s + "'")

_simple_key = st.one_of(_unquoted_key, _basic_quoted_key, _literal_quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=3).map(lambda ks: ".".join(ks))

_key = st.one_of(_simple_key, _dotted_key)

# ---------- strings ----------

_str_esc = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_basic_char = st.one_of(
    st.text(st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)), max_size=6),
    _str_esc,
    _unicode_esc,
    _exunicode_esc,
    st.just("\\u0000"),
)

_basic_string = st.lists(_basic_char, max_size=5).map(lambda p: '"' + "".join(p) + '"')

_literal_string = st.text(
    st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)), max_size=8
).map(lambda s: "'" + s + "'")

_ml_basic_char = st.one_of(
    st.text(st.characters(blacklist_characters='\\"', blacklist_categories=("Cs",)), max_size=6),
    _str_esc,
    _unicode_esc,
    st.just("\\\n"),
    st.just('"'),
    st.just('""'),
)

_ml_basic_string = st.lists(_ml_basic_char, max_size=4).map(lambda p: '"""' + "".join(p) + '"""')

_ml_literal_char = st.one_of(
    st.text(st.characters(blacklist_characters="'", blacklist_categories=("Cs",)), max_size=6),
    st.just("'"),
    st.just("''"),
    st.just("\n"),
)

_ml_literal_string = st.lists(_ml_literal_char, max_size=4).map(lambda p: "'''" + "".join(p) + "'''")

_string = st.one_of(_basic_string, _literal_string, _ml_basic_string, _ml_literal_string)

# ---------- integers ----------

_dec_int = st.one_of(
    st.integers(-(10**30), 10**30).map(str),
    st.just("007"),
    st.just("0"),
    st.just("+0"),
    st.just("-0"),
    st.integers(0, 10**40).map(str),
    st.just("1_000"),
    st.just("9" * 50),
)

_hex_int = st.one_of(
    st.integers(0, 2**64).map(lambda n: "0x%X" % n),
    st.just("0xdeadBEEF"),
    st.just("0x0"),
    st.just("0x1_2_3"),
)

_oct_int = st.one_of(
    st.integers(0, 2**64).map(lambda n: "0o%o" % n),
    st.just("0o0"),
    st.just("0o7_7"),
)

_bin_int = st.one_of(
    st.integers(0, 2**64).map(lambda n: "0b" + bin(n)[2:]),
    st.just("0b0"),
    st.just("0b1_0_1"),
)

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

# ---------- floats ----------

_float = st.one_of(
    st.integers(-(10**20), 10**20).map(str),
    st.sampled_from(["1.", ".5", "0.0", "-0.0", "+1.5", "1e309", "1e-309", "1E+10",
                     "6.626e-34", "1_000.5", "3.14e1_0", "1.5e-3"]),
    st.just("inf"), st.just("-inf"), st.just("+inf"),
    st.just("nan"), st.just("-nan"), st.just("+nan"),
    st.integers(-(10**10), 10**10).map(lambda n: "%d.%d" % (n, abs(n) % 1000)),
)

# ---------- booleans ----------

_bool = st.sampled_from(["true", "false"])

# ---------- date-times ----------

_date = st.one_of(
    st.just("1979-05-27"),
    st.just("1979-02-30"),
    st.just("0000-00-00"),
    st.tuples(st.integers(0, 9999), st.integers(0, 99), st.integers(0, 99)).map(
        lambda t: "%04d-%02d-%02d" % t
    ),
)

_time = st.one_of(
    st.just("07:32:00"),
    st.just("00:00:00.0"),
    st.just("23:59:59.999999"),
    st.tuples(st.integers(0, 99), st.integers(0, 99), st.integers(0, 99)).map(
        lambda t: "%02d:%02d:%02d" % t
    ),
)

_offset = st.sampled_from(["Z", "z", "+00:00", "-07:00", "+23:59"])

_offset_date_time = st.one_of(
    st.tuples(_date, st.sampled_from(["T", "t", " "]), _time, _offset).map(_join),
    st.just("1979-05-27T07:32:00Z"),
    st.just("1979-05-27 07:32:00Z"),
)

_local_date_time = st.tuples(_date, st.sampled_from(["T", "t", " "]), _time).map(_join)

_local_date = _date
_local_time = _time

_date_time = st.one_of(_offset_date_time, _local_date_time, _local_date, _local_time)

# ---------- recursive values (arrays, inline tables) ----------

def _value_strat(children):
    return st.one_of(
        _string,
        _integer,
        _float,
        _bool,
        _date_time,
        children,
    )

def _array_of(children):
    return st.lists(children, max_size=4).map(lambda vs: "[" + ", ".join(vs) + "]")

def _inline_table_of(children):
    def build(pairs):
        return "{" + ", ".join(pairs) + "}"
    return st.lists(
        st.tuples(_key, children).map(lambda t: t[0] + " = " + t[1]),
        max_size=3,
    ).map(build)

_container = st.recursive(
    st.nothing(),
    lambda children: st.one_of(_array_of(children), _inline_table_of(children)),
    max_leaves=4,
)

# Deep nesting band: 1500..2048 levels of arrays
_deep_array = st.integers(1500, 2048).map(lambda n: "[" * n + "]" * n)

_value = st.one_of(
    _string,
    _integer,
    _float,
    _bool,
    _date_time,
    _container,
    _deep_array,
)

# ---------- statements ----------

_comment_text = st.text(
    st.characters(blacklist_characters="\n", blacklist_categories=("Cs",)), max_size=10
)
_comment = st.one_of(
    st.just(""),
    _comment_text.map(lambda s: "#" + s),
    st.just("# \x01 control"),
)

_key_value = st.tuples(_key, _value, _comment).map(
    lambda t: t[0] + " = " + t[1] + ((" " + t[2]) if t[2] else "")
)

_standard_table = st.tuples(_key, _comment).map(
    lambda t: "[" + t[0] + "]" + ((" " + t[1]) if t[1] else "")
)

_array_table = st.tuples(_key, _comment).map(
    lambda t: "[[" + t[0] + "]]" + ((" " + t[1]) if t[1] else "")
)

_expression = st.one_of(_key_value, _standard_table, _array_table, _comment)

_nl = st.sampled_from(["\n", "\r\n", "\n\n"])

_document = st.lists(_expression, max_size=6).map(lambda lines: "\n".join(lines))

# ---------- malformed variants ----------

def _mutate(s):
    return st.sampled_from([
        s[:-1] if s else s,
        s + "]",
        s + "}",
        s.replace("=", "==", 1),
        s + " stray",
        s.replace('"', "", 1),
        "[" + s,
        s + "\n= 1",
    ])

_malformed = st.one_of(
    _key_value.map(lambda s: s + " stray"),
    _key_value.map(lambda s: s.replace("=", "==", 1)),
    _key_value.map(lambda s: s + "]"),
    _string.map(lambda s: s[:-1]),
    st.just('a = "unterminated'),
    st.just("a = [1, 2"),
    st.just("a = {b = 1"),
    st.just("[t"),
    st.just("[[t]"),
    st.just("a = 1\n\nb = = 2"),
    st.just("= 1"),
    st.just("a = \n1"),
    st.just("a = {b = 1\n}"),
    st.just('a = "\\q"'),
    st.just("ключ = 1"),
)

# ---------- raw / UTF-8 helper inputs ----------

_raw_bytes_to_str = st.lists(
    st.integers(0, 255),
    min_size=0,
    max_size=24,
).map(lambda bs: bytes(bs).decode("latin-1"))

_invalid_utf8 = st.sampled_from([
    "a = \"\xff\"",
    "a = \"\x80\"",
    "a = \"\xc0\x80\"",
    "a = \"\xe0\x80\x80\"",
    "a = \"\xed\xa0\x80\"",
    "a = \"\xf4\x90\x80\x80\"",
    "a = \"\xf0\x9f\x92\xa9\"",
    "a = \"\xc3\x28\"",
    "a = \"\xe2\x82\"",
    "a = \"\xf0\x9f\x92\"",
    "\xef\xbb\xbfa = 1",
    "\xef\xbb\xbf[t]",
    "a = 1\x00",
    "a\x00 = 1",
    "a = \"x\x00y\"",
    "a = \"\r\n\"",
    "a = 'x\ny'",
    "a = 'x\r\ny'",
    "a = '''x\r\ny'''",
    "a = '''x\ry'''",
    "a = \"\"\"x\ry\"\"\"",
    "a = \"\"\"x\r\ny\"\"\"",
    "a = 'x\ty'",
    "a = 1979-05-27T07:32:00.999999999999Z",
    "a = 1979-13-45T99:99:99Z",
    "a = 0000-00-00T00:00:00+99:99",
    "a = 1979-05-27T07:32:00.1234567890123456789Z",
])

_byte_soup = st.one_of(
    _raw_bytes_to_str,
    st.lists(
        st.sampled_from(list(b"[]{}=,.#\"'\\ \t\r\n0123456789abcdefxyz\x00\x7f\x80\xff")),
        min_size=0,
        max_size=40,
    ).map(lambda cs: "".join(chr(c) if isinstance(c, int) else c for c in cs)),
)

_lit_norm = st.one_of(
    st.just("a = '\\u0041'"),
    st.just("a = '\\n'"),
    st.just("a = 'tab\there'"),
    st.just("a = 'ctrl\x01\x02\x1f'"),
    st.just("a = '''\\u0041'''"),
    st.just("a = '''\n\ttab\tand\nlines\n'''"),
    st.just("a = '''\\'''"),
    st.just("a = '''''"),
    st.just("a = '''''''"),
    st.just("a = \"\"\"\\uD800\"\"\""),
    st.just("a = \"\\uD800\""),
    st.just("a = \"\\U0010FFFF\""),
    st.just("a = \"\\U00110000\""),
    st.just("a = \"\\uFFFF\""),
)

# ---------- targeted coverage inputs ----------
# Directly exercise toml_utf8_to_ucs, toml_rtots, toml_rtod_ex, toml_parse_file,
# and norm_lit_str with focused, well-formed and near-miss inputs.

# toml_utf8_to_ucs: valid multi-byte UTF-8 sequences in strings/keys and comments
_utf8_to_ucs = st.sampled_from([
    'a = "é"',
    'a = "日本語"',
    'a = "💩"',
    'a = "\\u00e9"',
    'a = "\\u65e5"',
    'a = "\\U0001F4A9"',
    'é = 1',
    '"é" = 1',
    '# comment with é and 日本\n a = 1',
    'a = "\u00e9\u00e8\u00ea"',
    'a = "\U0001F600\U0001F601"',
    'a = "ñ"',
    'a = "\\uD83D\\uDCA9"',
    'a = "\\u0000\\u001f\\u007f"',
    'a = "\\b\\t\\n\\f\\r\\"\\\\"',
    'a = "\\u00E9"',
    'a = "\\u00e9"',
    'a = "\\U000000e9"',
])

# toml_rtots: offset date-time and local date/time parsing paths
_rtots = st.one_of(
    st.sampled_from([
        "a = 1979-05-27T07:32:00Z",
        "a = 1979-05-27T00:32:00-07:00",
        "a = 1979-05-27T00:32:00.999999-07:00",
        "a = 1979-05-27 07:32:00Z",
        "a = 1979-05-27T07:32:00",
        "a = 1979-05-27T07:32:00.5",
        "a = 1979-05-27T07:32:00.123456789",
        "a = 1979-05-27",
        "a = 07:32:00",
        "a = 00:32:00.999999",
        "a = 1979-05-27T07:32:00+00:00",
        "a = 1979-05-27T07:32:00-00:00",
        "a = 1979-05-27t07:32:00z",
        "a = 1979-05-27T07:32:00.000000Z",
        "a = 2020-02-29T23:59:59.999999+23:59",
        "a = 0001-01-01T00:00:00Z",
        "a = 9999-12-31T23:59:59Z",
    ]),
    st.tuples(
        st.integers(0, 9999).map(lambda n: "%04d" % n),
        st.integers(1, 12).map(lambda n: "%02d" % n),
        st.integers(1, 28).map(lambda n: "%02d" % n),
    ).map(lambda t: "a = " + "-".join(t)),
    st.tuples(
        st.integers(0, 23).map(lambda n: "%02d" % n),
        st.integers(0, 59).map(lambda n: "%02d" % n),
        st.integers(0, 59).map(lambda n: "%02d" % n),
    ).map(lambda t: "a = " + ":".join(t)),
)

# toml_rtod_ex: extended float parsing (inf/nan, exponents, underscores)
_rtod_ex = st.one_of(
    st.sampled_from([
        "a = inf",
        "a = +inf",
        "a = -inf",
        "a = nan",
        "a = +nan",
        "a = -nan",
        "a = 1e10",
        "a = 1E10",
        "a = 1e+10",
        "a = 1e-10",
        "a = 1.5e10",
        "a = 1.5E-10",
        "a = 1_000.0",
        "a = 1_0.0_1",
        "a = 1e1_0",
        "a = 0.0",
        "a = -0.0",
        "a = +0.0",
        "a = 3.14159",
        "a = 6.626e-34",
        "a = 1e309",
        "a = 1e-309",
        "a = 9223372036854775807",
        "a = -9223372036854775808",
        "a = 0xdeadbeef",
        "a = 0xDEADBEEF",
        "a = 0o777",
        "a = 0b1010",
    ]),
    st.integers(-(10**18), 10**18).map(lambda n: "a = %d.0" % n),
    st.integers(-(10**18), 10**18).map(lambda n: "a = %de0" % n),
)

# toml_parse_file: full documents that look like real files (multi-line, BOM, comments)
_parse_file = st.one_of(
    st.sampled_from([
        "title = \"TOML Example\"\n[owner]\nname = \"Tom\"\ndob = 1979-05-27T07:32:00Z\n",
        "[a]\nb = 1\n[c]\nd = 2\n",
        "[[products]]\nname = \"Hammer\"\nsku = 738594937\n",
        "[[fruits]]\nname = \"apple\"\n[fruits.physical]\ncolor = \"red\"\n",
        "# comment\nkey = \"value\"\n# another\n",
        "\xef\xbb\xbfkey = 1\n",
        "a = 1\r\nb = 2\r\n",
        "a = [1, 2, 3]\nb = {x = 1, y = 2}\n",
        "a = \"\"\"\nmulti\nline\n\"\"\"\n",
        "a = '''\nmulti\nline\n'''\n",
        "[servers]\n  [servers.alpha]\n  ip = \"10.0.0.1\"\n  [servers.beta]\n  ip = \"10.0.0.2\"\n",
        "name = \"Orange\"\nphysical.color = \"orange\"\nphysical.shape = \"round\"\n",
        "fruit.apple.smooth = true\nfruit.orange = 2\n",
        "points = [ { x = 1, y = 2, z = 3 },\n           { x = 7, y = 8, z = 9 } ]\n",
    ]),
    st.lists(_expression, min_size=1, max_size=8).map(lambda lines: "\n".join(lines) + "\n"),
)

# norm_lit_str: literal string normalization (tabs, control chars, escapes not processed)
_norm_lit_str = st.one_of(
    st.sampled_from([
        "a = 'C:\\Users\\nodejs\\templates'",
        "a = '\\\\ServerX\\admin$\\system32\\'",
        "a = 'Tom \"Dubs\" Preston-Werner'",
        "a = '<\\i\\c*\\s*>'",
        "a = '\\u0041'",
        "a = '\\n'",
        "a = '\\t'",
        "a = 'tab\there'",
        "a = 'ctrl\x01\x02\x1f'",
        "a = 'quote\\'",
        "a = '''\\u0041'''",
        "a = '''\n\ttab\tand\nlines\n'''",
        "a = '''\\'''",
        "a = '''''",
        "a = '''''''",
        "a = '''\r\n'''",
        "a = '''a\r\nb'''",
        "a = '''a\rb'''",
        "a = '''\n\n\n'''",
        "a = ''''''",
        "a = '\\'",
        "a = 'a\tb\tc'",
        "a = '\\x00'",
    ]),
    st.text(
        st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)),
        max_size=10,
    ).map(lambda s: "a = '" + s + "'"),
    st.text(
        st.characters(blacklist_characters="'", blacklist_categories=("Cs",)),
        max_size=10,
    ).map(lambda s: "a = '''" + s + "'''"),
)

# ---------- targeted coverage: drive the least-covered functions ----------
# These functions (toml_utf8_to_ucs, toml_rtots, toml_rtod_ex, toml_parse_file,
# norm_lit_str) showed 0% branch coverage, so we generate many focused inputs
# that reach them through the parser's normal entry points.

# toml_utf8_to_ucs: a wide variety of real UTF-8 multi-byte sequences inside
# quoted strings, quoted keys, literal strings, and comments.
_utf8_codepoints = st.one_of(
    st.integers(0x80, 0x7FF),          # 2-byte
    st.integers(0x800, 0xFFFF),        # 3-byte (exclude surrogates below)
    st.integers(0x10000, 0x10FFFF),    # 4-byte
).filter(lambda n: not (0xD800 <= n <= 0xDFFF))

_utf8_char = _utf8_codepoints.map(chr)

_utf8_string_body = st.lists(
    st.one_of(
        _utf8_char,
        st.text(st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)), max_size=4),
        st.sampled_from(['\\"', "\\\\", "\\n", "\\t"]),
    ),
    min_size=1,
    max_size=6,
).map(lambda p: '"' + "".join(p) + '"')

_utf8_literal_body = st.lists(
    st.one_of(
        _utf8_char,
        st.text(st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)), max_size=4),
    ),
    min_size=1,
    max_size=6,
).map(lambda p: "'" + "".join(p) + "'")

_utf8_key = st.lists(
    st.one_of(
        _utf8_char,
        st.text(st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)), max_size=4),
    ),
    min_size=1,
    max_size=4,
).map(lambda p: '"' + "".join(p) + '"')

_utf8_comment = st.lists(
    st.one_of(
        _utf8_char,
        st.text(st.characters(blacklist_characters="\n", blacklist_categories=("Cs",)), max_size=6),
    ),
    max_size=6,
).map(lambda p: "#" + "".join(p))

_utf8_to_ucs_extra = st.one_of(
    _utf8_string_body.map(lambda s: "a = " + s),
    _utf8_literal_body.map(lambda s: "a = " + s),
    _utf8_key.map(lambda k: k + " = 1"),
    _utf8_comment,
    st.tuples(_utf8_key, _utf8_string_body).map(lambda t: t[0] + " = " + t[1]),
)

# toml_rtots: generate date/time components and offsets more systematically,
# including fractional seconds of varying length.
_frac_seconds = st.one_of(
    st.just(""),
    st.integers(0, 9).map(lambda n: "." + "0" * n),
    st.integers(0, 999999999).map(lambda n: "." + str(n)),
    st.integers(0, 10**18).map(lambda n: "." + str(n)),
)

_rtots_date = st.tuples(
    st.integers(0, 9999).map(lambda n: "%04d" % n),
    st.integers(0, 12).map(lambda n: "%02d" % n),
    st.integers(0, 31).map(lambda n: "%02d" % n),
).map(lambda t: "-".join(t))

_rtots_time = st.tuples(
    st.integers(0, 23).map(lambda n: "%02d" % n),
    st.integers(0, 59).map(lambda n: "%02d" % n),
    st.integers(0, 59).map(lambda n: "%02d" % n),
    _frac_seconds,
).map(lambda t: t[0] + ":" + t[1] + ":" + t[2] + t[3])

_rtots_offset = st.sampled_from([
    "", "Z", "z", "+00:00", "-00:00", "+07:00", "-07:00",
    "+23:59", "-23:59", "+99:99", "-99:99",
])

_rtots_extra = st.one_of(
    st.tuples(_rtots_date, st.just("T"), _rtots_time, _rtots_offset).map(_join).map(lambda s: "a = " + s),
    st.tuples(_rtots_date, st.just(" "), _rtots_time, _rtots_offset).map(_join).map(lambda s: "a = " + s),
    st.tuples(_rtots_date, st.just("T"), _rtots_time, _rtots_offset).map(_join).map(lambda s: "a = " + s),
    st.tuples(_rtots_time, _rtots_offset).map(_join).map(lambda s: "a = " + s),
    _rtots_date.map(lambda s: "a = " + s),
    _rtots_time.map(lambda s: "a = " + s),
)

# toml_rtod_ex: generate floats with underscores in various positions and
# exponents, plus special values.
_float_digits = st.text(st.sampled_from("0123456789"), min_size=1, max_size=6)
_float_underscored = st.tuples(
    _float_digits,
    st.lists(st.text(st.sampled_from("0123456789"), min_size=1, max_size=3), min_size=0, max_size=3),
).map(lambda t: t[0] + "".join("_" + d for d in t[1]))

_rtod_ex_extra = st.one_of(
    st.tuples(_float_underscored, st.just("."), _float_underscored).map(_join).map(lambda s: "a = " + s),
    st.tuples(_float_underscored, st.sampled_from(["e", "E"]), st.sampled_from(["", "+", "-"]),
              _float_underscored).map(_join).map(lambda s: "a = " + s),
    st.tuples(_float_underscored, st.just("."), _float_underscored,
              st.sampled_from(["e", "E"]), st.sampled_from(["", "+", "-"]),
              _float_underscored).map(_join).map(lambda s: "a = " + s),
    st.sampled_from([
        "a = inf", "a = +inf", "a = -inf",
        "a = nan", "a = +nan", "a = -nan",
        "a = 1e309", "a = -1e309", "a = 1e-309",
        "a = 0.0", "a = -0.0", "a = +0.0",
        "a = 1_000_000.0", "a = 1_0.0_1e1_0",
    ]),
)

# toml_parse_file: realistic multi-line documents with tables, arrays of tables,
# comments, BOM, and CRLF line endings.
_parse_file_extra = st.one_of(
    st.lists(
        st.one_of(
            _key_value,
            _standard_table,
            _array_table,
            _comment,
        ),
        min_size=1,
        max_size=10,
    ).map(lambda lines: "\n".join(lines) + "\n"),
    st.lists(
        st.one_of(_key_value, _standard_table, _array_table, _comment),
        min_size=1,
        max_size=8,
    ).map(lambda lines: "\r\n".join(lines) + "\r\n"),
    st.lists(
        st.one_of(_key_value, _standard_table, _array_table, _comment),
        min_size=1,
        max_size=8,
    ).map(lambda lines: "\xef\xbb\xbf" + "\n".join(lines) + "\n"),
    st.just("title = \"TOML Example\"\n\n[owner]\nname = \"Tom Preston-Werner\"\n"
            "dob = 1979-05-27T07:32:00-08:00\n\n[database]\nserver = \"192.168.1.1\"\n"
            "ports = [ 8001, 8001, 8002 ]\nconnection_max = 5000\nenabled = true\n"),
    st.just("[[products]]\nname = \"Hammer\"\nsku = 738594937\n\n[[products]]\n\n"
            "[[products]]\nname = \"Nail\"\nsku = 284758393\ncolor = \"gray\"\n"),
    st.just("[servers]\n\n  [servers.alpha]\n  ip = \"10.0.0.1\"\n  role = \"frontend\"\n\n"
            "  [servers.beta]\n  ip = \"10.0.0.2\"\n  role = \"backend\"\n"),
)

# norm_lit_str: literal strings with tabs, control chars, backslashes, and
# multi-line variants; exercises normalization paths.
_norm_lit_str_extra = st.one_of(
    st.text(
        st.one_of(
            st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)),
            st.sampled_from(["\t", "\\", "\x01", "\x1f", "\x7f"]),
        ),
        max_size=12,
    ).map(lambda s: "a = '" + s + "'"),
    st.text(
        st.one_of(
            st.characters(blacklist_characters="'", blacklist_categories=("Cs",)),
            st.sampled_from(["\t", "\\", "\x01", "\x1f", "\x7f", "\n", "\r\n", "\r"]),
        ),
        max_size=12,
    ).map(lambda s: "a = '''" + s + "'''"),
    st.sampled_from([
        "a = 'C:\\Users\\nodejs\\templates'",
        "a = '\\\\ServerX\\admin$\\system32\\'",
        "a = 'Tom \"Dubs\" Preston-Werner'",
        "a = '<\\i\\c*\\s*>'",
        "a = '\\u0041'",
        "a = '\\n'",
        "a = 'tab\there'",
        "a = 'ctrl\x01\x02\x1f'",
        "a = '''\\u0041'''",
        "a = '''\n\ttab\tand\nlines\n'''",
        "a = '''\\'''",
        "a = '''''",
        "a = '''''''",
        "a = '''\r\n'''",
        "a = '''a\r\nb'''",
        "a = '''a\rb'''",
        "a = '''\n\n\n'''",
        "a = ''''''",
    ]),
)

# ---------- top-level strategy ----------

strategy = st.one_of(
    _document,
    _malformed,
    _invalid_utf8,
    _byte_soup,
    _lit_norm,
    _utf8_to_ucs,
    _rtots,
    _rtod_ex,
    _parse_file,
    _norm_lit_str,
    _utf8_to_ucs_extra,
    _rtots_extra,
    _rtod_ex_extra,
    _parse_file_extra,
    _norm_lit_str_extra,
    st.just(""),
    st.just("# only a comment"),
    st