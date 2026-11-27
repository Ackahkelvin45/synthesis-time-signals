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
        # invalid / edge escapes to exercise error paths
        st.sampled_from([
            "\\u", "\\u12", "\\uZZZZ", "\\U0000", "\\U0000000",
            "\\x", "\\x41", "\\q", "\\'", "\\", "\\uD800", "\\uDFFF",
        ]),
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
        st.just('""""'),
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
        st.just("''''"),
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
        st.sampled_from([
            "0", "007", "00", "0000000000000000000000000000000000000001",
            "9223372036854775807", "9223372036854775808",
            "-9223372036854775808", "-9223372036854775809",
            "18446744073709551615", "18446744073709551616",
            "_1", "1_", "1__2", "0_0",
        ]),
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
    special = st.sampled_from([
        "inf", "+inf", "-inf", "nan", "+nan", "-nan", "1e309", "1e-400",
        "-0.0", "-0", "+0", "0e0", "1e+0", "1_0.0", "1.0_0", "1e1_0",
    ])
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
        st.just("+00:00"),
        st.just("-23:59"),
        st.just("+24:00"),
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
        "2021-02-29", "1900-02-29", "2021-04-31", "2021-1-1", "2021-01-1",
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
        st.just("  \t  "),
        st.just("\r"),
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
            # array with newlines between elements
            st.lists(
                children,
                min_size=0,
                max_size=5,
            ).map(lambda items: "[\n" + ",\n".join(items) + "\n]"),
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
            # inline table with newlines
            st.lists(
                st.tuples(_key(), children),
                min_size=0,
                max_size=4,
            ).map(
                lambda kvs: "{\n"
                + "\n".join(k + " = " + v for (k, v) in kvs)
                + "\n}"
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
        # duplicate / ordering issues
        st.just("[a]\n[a]"),
        st.just("a = 1\na = 2"),
        st.just("[a]\nb = 1\n[a]\nc = 2"),
        st.just("a.b = 1\na = 2"),
        st.just("a = 1\na.b = 2"),
        st.just("[[a]]\n[a]"),
        st.just("[a]\n[[a]]"),
        # control chars / weird whitespace
        st.just("a = 1\x00"),
        st.just("\x00a = 1"),
        st.just("a\x0b= 1"),
        st.just("a = 1\x0c"),
        st.just("a\x00.b = 1"),
        # numbers / dates edge
        st.just("a = 0x"),
        st.just("a = 0b"),
        st.just("a = 0o"),
        st.just("a = 0x_"),
        st.just("a = 1__2"),
        st.just("a = 1_"),
        st.just("a = _1"),
        st.just("a = 1e"),
        st.just("a = 1e+"),
        st.just("a = ."),
        st.just("a = +"),
        st.just("a = -"),
        st.just("a = 2021-13-01T25:61:61Z"),
        st.just("a = 2021-01-01T00:00:00+25:00"),
        # key edge
        st.just('"" = 1'),
        st.just("'' = 1"),
        st.just('a."b" = 1'),
        st.just('a . b = 1'),
        st.just(".a = 1"),
        st.just("a. = 1"),
        st.just("a..b = 1"),
        # comments
        st.just("#"),
        st.just("a = 1 # trailing"),
        st.just("a = 1#no-space"),
        st.just("[a] # comment"),
        st.just("[[a]] # comment"),
        # BOM
        st.just("\ufeffa = 1"),
    )

# ---------- depth stress ----------

def _deep_nesting():
    depth = st.integers(min_value=1, max_value=2048)
    kind = st.sampled_from(["array", "inline", "mixed", "table"])

    def build(d, k):
        if k == "array":
            return "[" * d + "]" * d
        if k == "inline":
            return "{a = " * d + "1" + "}" * d
        if k == "mixed":
            return "[{a = " * d + "1" + "}]" * d
        return "[" * d

    return st.builds(
        lambda d, k: "a = " + build(d, k),
        depth,
        kind,
    )

# ---------- top-level strategy ----------

# Structured documents generated from the grammar, with varying
# separators and whitespace to exercise the parser more thoroughly.
def _structured_document():
    sep = st.sampled_from(["\n", "\r\n", "\r", "\n\n", "\r\n\r\n", "\n \n", "\n# c\n"])
    leading = st.one_of(st.just(""), st.just("\n"), st.just("\r\n"),
                        st.just(" "), st.just("\t"), st.just("# header\n"))
    trailing = st.one_of(st.just(""), st.just("\n"), st.just("\r\n"),
                         st.just(" # tail"), st.just("\n# tail\n"))
    return st.builds(
        lambda lead, parts, s, trail: lead + s.join(parts) + trail,
        leading,
        st.lists(_statement(), min_size=0, max_size=10),
        sep,
        trailing,
    )

_document_strategy = st.one_of(
    _document(),
    _structured_document(),
    _malformed(),
    _deep_nesting(),
    st.just(""),
    st.just("\n"),
    st.just("\r\n"),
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
    st.just("a = 1\r\n"),
    st.just("a = 1\r"),
    st.just("a = 1\n\r\n"),
    st.just("a = 1 #\n"),
    st.just("a = 1 #x"),
    st.just("a = true"),
    st.just("a = false"),
    st.just("a = TRUE"),
    st.just("a = True"),
    st.just("a = null"),
    st.just("a = nil"),
)

strategy = _document_strategy
```