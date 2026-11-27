Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- small helpers ----------

def _join(parts):
    return "".join(parts)

def _join_tuple(t):
    return "".join(t)

# ---------- lexical building blocks ----------

_bare_key_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"

def _bare_key():
    return st.text(alphabet=_bare_key_chars, min_size=1, max_size=12)

# escape sequences for basic strings
_basic_escapes = [
    "\\\"", "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
]

def _hexchar():
    return st.sampled_from("0123456789abcdefABCDEF")

def _unicode_escape():
    return st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4),
    )

def _ex_unicode_escape():
    return st.builds(
        lambda h: "\\U" + h,
        st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8),
    )

def _escape():
    return st.one_of(
        st.sampled_from(_basic_escapes),
        _unicode_escape(),
        _ex_unicode_escape(),
        st.just("\\u0000"),
    )

# characters allowed raw inside a basic string (no NUL, no quote, no backslash, no newline)
_basic_raw_chars = st.characters(
    blacklist_characters='"\n\\',
    blacklist_categories=("Cs",),
    min_codepoint=0,
    max_codepoint=0x10FFFF,
)

def _basic_string_body():
    return st.one_of(
        st.text(alphabet=_basic_raw_chars, min_size=0, max_size=12),
        st.lists(
            st.one_of(_escape(), st.text(alphabet=_basic_raw_chars, min_size=0, max_size=4)),
            min_size=0,
            max_size=6,
        ).map(_join),
    )

def _basic_string():
    return st.builds(lambda b: '"' + b + '"', _basic_string_body())

def _literal_string():
    body = st.text(
        alphabet=st.characters(
            blacklist_characters="'\n",
            blacklist_categories=("Cs",),
        ),
        min_size=0,
        max_size=12,
    )
    return st.builds(lambda b: "'" + b + "'", body)

def _ml_basic_string():
    # content: no NUL concerns; allow quotes carefully (not triple), escapes, newlines
    piece = st.one_of(
        st.text(
            alphabet=st.characters(
                blacklist_characters='"\\',
                blacklist_categories=("Cs",),
            ),
            min_size=0,
            max_size=8,
        ),
        _escape(),
        st.just('"'),
        st.just('""'),
        st.just("\n"),
        st.just("\r\n"),
        st.just("\\\n"),
    )
    return st.lists(piece, min_size=0, max_size=6).map(
        lambda parts: '"""' + "".join(parts) + '"""'
    )

def _ml_literal_string():
    piece = st.one_of(
        st.text(
            alphabet=st.characters(
                blacklist_characters="'",
                blacklist_categories=("Cs",),
            ),
            min_size=0,
            max_size=8,
        ),
        st.just("'"),
        st.just("''"),
        st.just("\n"),
    )
    return st.lists(piece, min_size=0, max_size=6).map(
        lambda parts: "'''" + "".join(parts) + "'''"
    )

def _string():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )

# ---------- numbers ----------

_digit = st.sampled_from("0123456789")

def _dec_int():
    sign = st.one_of(st.just(""), st.just("+"), st.just("-"))
    # include leading zeros and underscores
    digits = st.one_of(
        st.text(alphabet="0123456789", min_size=1, max_size=20),
        st.lists(
            st.one_of(
                st.text(alphabet="0123456789", min_size=1, max_size=3),
                st.just("_"),
            ),
            min_size=1,
            max_size=8,
        ).map(_join),
        st.sampled_from(["0", "007", "00", "0000000000000000000000000000000000000001"]),
    )
    return st.builds(lambda s, d: s + d, sign, digits)

def _hex_int():
    body = st.lists(
        st.one_of(
            st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=4),
            st.just("_"),
        ),
        min_size=1,
        max_size=8,
    ).map(_join)
    return st.builds(lambda b: "0x" + b, body)

def _oct_int():
    body = st.lists(
        st.one_of(
            st.text(alphabet="01234567", min_size=1, max_size=4),
            st.just("_"),
        ),
        min_size=1,
        max_size=8,
    ).map(_join)
    return st.builds(lambda b: "0o" + b, body)

def _bin_int():
    body = st.lists(
        st.one_of(
            st.text(alphabet="01", min_size=1, max_size=4),
            st.just("_"),
        ),
        min_size=1,
        max_size=8,
    ).map(_join)
    return st.builds(lambda b: "0b" + b, body)

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _float():
    sign = st.one_of(st.just(""), st.just("+"), st.just("-"))
    intpart = st.one_of(
        st.text(alphabet="0123456789", min_size=0, max_size=6),
        st.sampled_from(["", "0", "007", "1", "123456789012345678901234567890"]),
    )
    frac = st.one_of(
        st.just(""),
        st.text(alphabet="0123456789", min_size=0, max_size=6).map(lambda d: "." + d),
    )
    exp = st.one_of(
        st.just(""),
        st.builds(
            lambda e, s, d: e + s + d,
            st.sampled_from(["e", "E"]),
            st.one_of(st.just(""), st.just("+"), st.just("-")),
            st.text(alphabet="0123456789", min_size=1, max_size=6),
        ),
    )
    special = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan", "1e309", "1e-400"])
    normal = st.builds(lambda s, i, f, e: s + i + f + e, sign, intpart, frac, exp)
    # ensure at least a dot or exponent for "normal" floats sometimes
    return st.one_of(special, normal)

# ---------- dates ----------

def _two():
    return st.text(alphabet="0123456789", min_size=2, max_size=2)

def _four():
    return st.text(alphabet="0123456789", min_size=4, max_size=4)

def _partial_time():
    return st.builds(
        lambda h, m, s, frac: h + ":" + m + ":" + s + frac,
        _two(), _two(), _two(),
        st.one_of(
            st.just(""),
            st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6)),
        ),
    )

def _full_date():
    return st.builds(
        lambda y, m, d: y + "-" + m + "-" + d,
        _four(), _two(), _two(),
    )

def _offset():
    return st.one_of(
        st.just("Z"),
        st.just("z"),
        st.builds(
            lambda s, h, m: s + h + ":" + m,
            st.sampled_from(["+", "-"]), _two(), _two(),
        ),
    )

def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    offset_dt = st.builds(
        lambda d, dl, t, o: d + dl + t + o,
        _full_date(), delim, _partial_time(), _offset(),
    )
    local_dt = st.builds(
        lambda d, dl, t: d + dl + t,
        _full_date(), delim, _partial_time(),
    )
    local_date = _full_date()
    local_time = _partial_time()
    invalid_date = st.sampled_from([
        "1979-02-30", "0000-00-00", "9999-99-99", "2021-13-01", "2021-00-10",
    ])
    return st.one_of(offset_dt, local_dt, local_date, local_time, invalid_date)

def _bool():
    return st.sampled_from(["true", "false"])

# ---------- keys ----------

def _simple_key():
    return st.one_of(
        _bare_key(),
        _basic_string(),
        _literal_string(),
        st.just('""'),
    )

def _key():
    return st.one_of(
        _simple_key(),
        st.lists(_simple_key(), min_size=2, max_size=4).map(lambda ks: ".".join(ks)),
    )

# ---------- recursive values ----------

def _scalar_value():
    return st.one_of(
        _string(),
        _integer(),
        _float(),
        _bool(),
        _date_time(),
    )

def _array_ws():
    return st.one_of(
        st.just(" "),
        st.just("\t"),
        st.just("\n"),
        st.just("\r\n"),
        st.just(" # comment\n"),
        st.just("\n# c\n"),
        st.just(""),
    )

def _build_strategy():
    def value(draw):
        return draw(_scalar_value())

    # recursive value: arrays and inline tables
    return st.recursive(
        _scalar_value(),
        lambda children: st.one_of(
            # array
            st.lists(
                st.tuples(children, _array_ws()),
                min_size=0,
                max_size=5,
            ).map(lambda items: "[" + "".join(v + w for (v, w) in items) + "]"),
            # array with trailing comma
            st.lists(
                st.tuples(children, _array_ws()),
                min_size=0,
                max_size=5,
            ).map(lambda items: "[" + ",".join(v + w for (v, w) in items) + ",]"),
            # inline table
            st.lists(
                st.tuples(_key(), children),
                min_size=0,
                max_size=4,
            ).map(
                lambda kvs: "{"
                + ", ".join(k + " = " + v for (k, v) in kvs)
                + "}"
            ),
            # inline table with trailing comma
            st.lists(
                st.tuples(_key(), children),
                min_size=0,
                max_size=4,
            ).map(
                lambda kvs: "{"
                + ", ".join(k + " = " + v for (k, v) in kvs)
                + ",}"
            ),
        ),
        max_leaves=40,
    )

_value = _build_strategy()

# ---------- statements / document ----------

def _comment():
    return st.builds(
        lambda c: "#" + c,
        st.text(
            alphabet=st.characters(
                blacklist_characters="\n",
                blacklist_categories=("Cs",),
            ),
            min_size=0,
            max_size=20,
        ),
    )

def _key_value():
    return st.builds(
        lambda k, v: k + " = " + v,
        _key(),
        _value,
    )

def _standard_table():
    return st.builds(lambda k: "[" + k + "]", _key())

def _array_table():
    return st.builds(lambda k: "[[" + k + "]]", _key())

def _statement():
    return st.one_of(
        _key_value(),
        _standard_table(),
        _array_table(),
        _comment(),
        st.just(""),
    )

def _document():
    return st.lists(_statement(), min_size=0, max_size=8).map(
        lambda lines: "\n".join(lines)
    )

# ---------- malformed / near-valid variants ----------

def _malformed():
    return st.one_of(
        # missing closing delimiter
        st.builds(lambda k, v: k + " = [" + v, _key(), _scalar_value()),
        st.builds(lambda k, v: k + " = {" + v, _key(), _scalar_value()),
        st.builds(lambda k: "[" + k, _key()),
        st.builds(lambda k: "[[" + k, _key()),
        # doubled delimiter
        st.builds(lambda k, v: k + " = [" + v + "]]", _key(), _scalar_value()),
        st.builds(lambda k, v: k + " = {" + v + "}}", _key(), _scalar_value()),
        st.builds(lambda k: "[" + k + "]]", _key()),
        st.builds(lambda k: "[[" + k + "]", _key()),
        # unterminated string
        st.builds(lambda k: k + ' = "abc', _key()),
        st.builds(lambda k: k + " = 'abc", _key()),
        st.builds(lambda k: k + ' = """abc', _key()),
        st.builds(lambda k: k + " = '''abc", _key()),
        # stray tokens
        st.builds(lambda k: k + " = ", _key()),
        st.builds(lambda k: "= " + k, _key()),
        st.builds(lambda k: k + " == 1", _key()),
        st.just("="),
        st.just("[]"),
        st.just("{}"),
        st.just("[t] extra"),
        st.just("a = 1 b = 2"),
        st.just("a = {b = 1\nc = 2}"),
        st.just("a = [1 2]"),
        st.just("a = 1\n\n\n= 2"),
        # invalid escape
        st.builds(lambda k: k + ' = "\\q"', _key()),
        # unicode bare key
        st.just("héllo = 1"),
    )

# ---------- depth stress ----------

def _deep_nesting():
    depth = st.integers(min_value=1, max_value=2048)
    kind = st.sampled_from(["array", "inline"])

    def build(d, k):
        if k == "array":
            return "[" * d + "]" * d
        return "{a = " * d + "1" + "}" * d

    return st.builds(
        lambda d, k: "a = " + build(d, k),
        depth,
        kind,
    )

# ---------- utf-8 / encoding edge cases ----------

def _utf8_edge():
    # exercise toml_utf8_to_ucs: multi-byte sequences, overlongs, surrogates,
    # truncated sequences, BOM, lone continuation bytes, max codepoint.
    return st.one_of(
        st.just("\ufeffa = 1"),                       # BOM
        st.just("\ufeff\ufeffa = 1"),                 # doubled BOM
        st.just("a = \"\U0001F600\""),                # emoji (4-byte utf8)
        st.just("a = \"\u00e9\u00e8\u00ea\""),        # 2-byte utf8
        st.just("a = \"\u4e2d\u6587\""),              # 3-byte utf8
        st.just("a = \"\u07ff\""),                    # 2-byte boundary
        st.just("a = \"\u0800\""),                    # 3-byte boundary
        st.just("a = \"\uffff\""),                    # BMP max
        st.just("a = \"\U0010FFFF\""),                # max codepoint
        st.just("a = \"\U0000D800\""),                # surrogate (invalid)
        st.just("a = \"\U0000DFFF\""),                # surrogate (invalid)
        st.just("a = \"\u0080\""),                    # overlong candidate
        st.just("a = \"\u00ff\""),
        st.just("a = \"\U00010000\""),
        st.just("# \U0001F4A9 comment\nb = 1"),
        st.just("k\u00e9y = 1"),
        st.just("\u00e9 = 1"),
        st.just("a = \"\\uD800\""),                   # escape surrogate
        st.just("a = \"\\U00110000\""),               # escape out of range
        st.just("a = \"\\uFFFF\""),
        st.just("a = \"\\U0001F600\""),
        st.just("a = \"\\u00\""),                     # truncated escape
        st.just("a = \"\\U0001F60\""),                # truncated escape
        st.just("a = \"\\uZZZZ\""),                   # bad hex
        # raw bytes that look like invalid utf8 via latin-1 surrogates is not
        # possible through str; use explicit control chars instead.
        st.just("a = \"\x00\""),
        st.just("\x00"),
        st.just("a\x00= 1"),
        st.just("a = 1\x00"),
        st.just("\x7f = 1"),
        st.just("a = \"\x7f\""),
        # exercise toml_utf8_to_ucs with multibyte sequences surrounded by
        # other tokens (parser must walk the whole buffer).
        st.just("\U0001F600 = 1"),
        st.just("a = 1 # \U0001F600"),
        st.just("a = '\U0001F600'"),
        st.just("a = \"\U0001F600\"\nb = 2"),
        st.just("[\U0001F600]"),
        st.just("a = \"\u00e9\"\nb = \"\u4e2d\""),
        st.just("\u00e9\u00e8\u00ea = 1"),
        st.just("a = \"\U00010000\U0001F600\U0010FFFF\""),
        st.just("\U0001F600"),
        st.just("a = \"x\" # \u00e9\r\nb = \"\u4e2d\""),
        st.just("a = '\u00e9\x00\u4e2d'"),
    )

# ---------- timestamp / date-time edge cases ----------

def _timestamp_edge():
    return st.one_of(
        st.just("a = 1979-05-27T07:32:00Z"),
        st.just("a = 1979-05-27T00:32:00-07:00"),
        st.just("a = 1979-05-27T00:32:00.999999-07:00"),
        st.just("a = 1979-05-27 07:32:00Z"),
        st.just("a = 1979-05-27T07:32:00"),
        st.just("a = 1979-05-27T07:32:00.1"),
        st.just("a = 1979-05-27T07:32:00.123456789"),
        st.just("a = 1979-05-27"),
        st.just("a = 07:32:00"),
        st.just("a = 07:32:00.999"),
        st.just("a = 1979-05-27t07:32:00z"),
        st.just("a = 1979-05-27T07:32:00+00:00"),
        st.just("a = 1979-05-27T07:32:00-00:00"),
        st.just("a = 1979-05-27T24:00:00Z"),          # invalid hour
        st.just("a = 1979-05-27T07:60:00Z"),          # invalid minute
        st.just("a = 1979-05-27T07:32:61Z"),          # invalid second (leap)
        st.just("a = 1979-05-27T07:32:00+24:00"),     # invalid offset
        st.just("a = 1979-05-27T07:32:00+07:60"),     # invalid offset min
        st.just("a = 9999-12-31T23:59:59Z"),
        st.just("a = 0000-01-01T00:00:00Z"),
        st.just("a = 1979-05-27T07:32:00.Z"),         # trailing dot
        st.just("a = 1979-05-27T07:32Z"),             # missing seconds
        st.just("a = 1979-05-27T07Z"),                # missing min/sec
        st.just("a = 1979-05-27T"),                   # missing time
        st.just("a = 1979-05-27T07:32:00+"),          # missing offset digits
        st.just("a = 1979-05-27T07:32:00+07"),        # missing offset min
        st.just("a = 1979-05-27T07:32:00.123+07:00"),
        st.just("a = 1979-13-01"),                    # bad month
        st.just("a = 1979-00-01"),                    # bad month
        st.just("a = 1979-02-30"),                    # bad day
        st.just("a = 1979-02-29"),                    # non-leap
        st.just("a = 2000-02-29"),                    # leap
        st.just("a = 1979-05-27 "),                   # trailing space
        st.just("a = 1979-05-27T07:32:00 Z"),         # space before Z
        # exercise toml_timestamp_at: timestamps in arrays, inline tables,
        # as values of multiple keys, and with surrounding whitespace.
        st.just("a = [1979-05-27T07:32:00Z, 1979-05-27T07:32:00Z]"),
        st.just("a = {t = 1979-05-27T07:32:00Z}"),
        st.just("a = 1979-05-27T07:32:00Z\nb = 1979-05-27T07:32:00Z"),
        st.just("a = 1979-05-27T07:32:00Z # c\nb = 07:32:00"),
        st.just("a =   1979-05-27T07:32:00Z"),
        st.just("a = 1979-05-27T07:32:00Z   "),
        st.just("a = 1979-05-27T07:32:00Z\r\nb = 1979-05-27"),
        st.just("a = [1979-05-27, 07:32:00, 1979-05-27T07:32:00Z]"),
        st.just("a = 1979-05-27T07:32:00.0Z"),
        st.just("a = 1979-05-27T07:32:00.000000000Z"),
        st.just("a = 1979-05-27T07:32:00-23:59"),
        st.just("a = 1979-05-27T07:32:00+23:59"),
        st.just("a = 1979-05-27T00:00:00Z"),
        st.just("a = 1979-05-27T23:59:59Z"),
    )

# ---------- literal-string / norm_lit_str edge cases ----------

def _literal_edge():
    return st.one_of(
        st.just("a = ''"),
        st.just("a = '' '"),
        st.just("a = 'x'"),
        st.just("a = 'x y'"),
        st.just("a = '\\\\'"),
        st.just("a = '\\n'"),         # literal backslash-n, not newline
        st.just("a = '\\t'"),
        st.just("a = '\\''"),         # escaped quote in literal
        st.just("a = 'can''t'"),      # adjacent literals? invalid
        st.just("a = '''"),
        st.just("a = ''''''"),
        st.just("a = '''x'''"),
        st.just("a = '''x''y'''"),
        st.just("a = '''x''''"),      # 4 quotes at end
        st.just("a = '''''x'''"),     # 5 quotes at start
        st.just("a = '''\nline1\nline2'''"),
        st.just("a = '''\r\nline'''"),
        st.just("a = '''\\'''"),
        st.just("a = '''a''b'''"),
        st.just("a = ''''"),          # unterminated-ish
        st.just("a = '\\u0041'"),     # escape not interpreted in literal
        st.just("a = '\x01'"),        # control char in literal
        st.just("a = '''\x01'''"),
        # exercise norm_lit_str: literal strings with CRLF, backslashes,
        # embedded quotes, and multiline bodies that require normalization.
        st.just("a = '\\'"),
        st.just("a = '\\\\\\'"),
        st.just("a = 'a\\tb'"),
        st.just("a = 'a\\nb'"),
        st.just("a = 'a\\rb'"),
        st.just("a = 'a\\\\b'"),
        st.just("a = 'a\"b'"),
        st.just("a = 'a\"b\\c'"),
        st.just("a = '''\r\n'''"),
        st.just("a = '''line1\r\nline2'''"),
        st.just("a = '''line1\rline2'''"),
        st.just("a = '''\n\n\n'''"),
        st.just("a = '''\\n\\t\\r'''"),
        st.just("a = '''a\\'''"),
        st.just("a = '''a\\\\b'''"),
        st.just("a = '''a\\\nb'''"),
        st.just("a = '''\r\nx\r\n'''"),
        st.just("a = '''x\r\n'''"),
        st.just("a = '''\r\nx'''"),
        st.just("a = '''\r\n\r\n'''"),
        st.just("a = '''\\\r\n'''"),
        st.just("a = '''\\\n'''"),
        st.just("a = '''\\ \n'''"),
        st.just("a = 'x'\nb = 'y'"),
        st.just("a = '''x'''\nb = '''y'''"),
        st.just("[\"k\"]\na = 'v'"),
        st.just("['k']\na = 'v'"),
        st.just("a.b = 'v'"),
        st.just("a = '\\x41'"),
        st.just("a = '\\0'"),
        st.just("a = '\\'\\''"),
        st.just("a = '''\\'''\\''''"),
        st.just("a = '''''''"),
        st.just("a = ''''''''"),
        st.just("a = '''\t'''"),
        st.just("a = '''\x00'''"),
        st.just("a = '\x7f'"),
    )

# ---------- top-level strategy ----------

_document_strategy = st.one_of(
    _document(),
    _malformed(),
    _deep_nesting(),
    _utf8_edge(),
    _timestamp_edge(),
    _literal_edge(),
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
    st.just("a = []"),
    st.just("a = {}"),
    st.just("a = [1,]"),
    st.just("a = {b = 1,}"),
    st.just("a = 1979-05-27 07:32:00Z"),
    st.just("a = 1e309"),
    st.just("a = -inf"),
    st.just("a = nan"),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just('a = "x\x01y"'),
    st.just("# control \x02 char comment"),
    st.just("a = 1\r\nb = 2"),
    st.just("\ta = 1"),
    st.just("a = 1"),
    st.just("a = 1\n"),
)

strategy = _document_strategy
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 69.25,
  "region_coverage_pct": 70.25,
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