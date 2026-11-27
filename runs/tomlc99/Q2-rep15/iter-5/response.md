```python
from hypothesis import strategies as st

# ---------- small helpers ----------

def _join(parts):
    return "".join(parts)


_bare_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"

_bare_key = st.text(alphabet=_bare_chars, min_size=1, max_size=12)

# quoted keys: basic and literal
_basic_key_chars = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\\\n\r',
    ),
    max_size=8,
)
_literal_key_chars = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="'\n\r"),
    max_size=8,
)

_quoted_key = st.one_of(
    st.builds(lambda s: '"' + s + '"', _basic_key_chars),
    st.builds(lambda s: "'" + s + "'", _literal_key_chars),
)

_simple_key = st.one_of(_bare_key, _quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(".".join)

_key = st.one_of(_simple_key, _dotted_key)

# ---------- strings ----------

_esc_short = st.sampled_from(["\\b", "\\t", "\\n", "\\f", "\\r", '\\"', "\\\\", "\\/"])

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)

_unicode_esc = st.one_of(
    st.builds(lambda h: "\\u" + h, _hex4),
    st.builds(lambda h: "\\U" + h, _hex8),
)

_escape = st.one_of(_esc_short, _unicode_esc)

# allowed raw chars in basic string: not quote, backslash, newline; allow control
_basic_raw = st.characters(blacklist_characters='"\\\n\r', blacklist_categories=("Cs",))

_basic_string_body = st.lists(
    st.one_of(_escape, _basic_raw), max_size=10
).map("".join)

_basic_string = _basic_string_body.map(lambda s: '"' + s + '"')

_literal_raw = st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",))
_literal_string = st.lists(_literal_raw, max_size=10).map(
    lambda cs: "'" + "".join(cs) + "'"
)

_ml_basic_raw = st.characters(blacklist_characters='"\\', blacklist_categories=("Cs",))
_ml_basic_body = st.lists(
    st.one_of(_escape, _ml_basic_raw, st.just("\n")), max_size=10
).map("".join)
_ml_basic_string = _ml_basic_body.map(lambda s: '"""' + s + '"""')

_ml_literal_raw = st.characters(blacklist_characters="'", blacklist_categories=("Cs",))
_ml_literal_body = st.lists(
    st.one_of(_ml_literal_raw, st.just("\n")), max_size=10
).map("".join)
_ml_literal_string = _ml_literal_body.map(lambda s: "'''" + s + "'''")

_string = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string
)

# ---------- numbers ----------

_digit = st.sampled_from("0123456789")
_hexd = st.sampled_from("0123456789abcdefABCDEF")
_octd = st.sampled_from("01234567")
_bind = st.sampled_from("01")

_dec_digits = st.lists(_digit, min_size=1, max_size=20).map("".join)
_dec_int = st.builds(
    lambda sign, d: sign + d,
    st.sampled_from(["", "+", "-"]),
    _dec_digits,
)

_hex_int = st.builds(
    lambda ds: "0x" + "".join(ds),
    st.lists(_hexd, min_size=1, max_size=16),
)
_oct_int = st.builds(
    lambda ds: "0o" + "".join(ds),
    st.lists(_octd, min_size=1, max_size=16),
)
_bin_int = st.builds(
    lambda ds: "0b" + "".join(ds),
    st.lists(_bind, min_size=1, max_size=16),
)

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_float_frac = st.builds(
    lambda ds: "." + "".join(ds),
    st.lists(_digit, min_size=1, max_size=10),
)
_exp_part = st.builds(
    lambda e, sign, ds: e + sign + "".join(ds),
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.lists(_digit, min_size=1, max_size=6),
)
_float = st.one_of(
    st.builds(lambda d: d + ".", _dec_digits),
    st.builds(lambda f: "." + f[1:], _float_frac),
    st.builds(lambda d, f: d + f, _dec_digits, _float_frac),
    st.builds(lambda d, e: d + e, _dec_digits, _exp_part),
    st.builds(lambda d, f, e: d + f + e, _dec_digits, _float_frac, _exp_part),
)

_inf = st.sampled_from(["inf", "+inf", "-inf"])
_nan = st.sampled_from(["nan", "+nan", "-nan"])

_floating = st.one_of(_float, _inf, _nan)

# ---------- booleans ----------

_bool = st.sampled_from(["true", "false"])

# ---------- dates ----------

_y = st.text(alphabet="0123456789", min_size=4, max_size=4)
_mo = st.text(alphabet="0123456789", min_size=2, max_size=2)
_d = st.text(alphabet="0123456789", min_size=2, max_size=2)
_h = st.text(alphabet="0123456789", min_size=2, max_size=2)
_mi = st.text(alphabet="0123456789", min_size=2, max_size=2)
_s = st.text(alphabet="0123456789", min_size=2, max_size=2)
_secfrac = st.builds(
    lambda ds: "." + "".join(ds), st.lists(_digit, min_size=1, max_size=6)
)
_partial_time = st.one_of(
    st.builds(lambda h, m, s: h + ":" + m + ":" + s, _h, _mi, _s),
    st.builds(lambda h, m, s, f: h + ":" + m + ":" + s + f, _h, _mi, _s, _secfrac),
)
_full_date = st.builds(lambda y, mo, d: y + "-" + mo + "-" + d, _y, _mo, _d)
_delim = st.sampled_from(["T", "t", " "])
_offset = st.one_of(
    st.just("Z"),
    st.builds(lambda s, h, m: s + h + ":" + m, st.sampled_from(["+", "-"]), _h, _mi),
)
_offset_datetime = st.builds(
    lambda fd, dl, pt, off: fd + dl + pt + off, _full_date, _delim, _partial_time, _offset
)
_local_datetime = st.builds(
    lambda fd, dl, pt: fd + dl + pt, _full_date, _delim, _partial_time
)
_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(
    _offset_datetime, _local_datetime, _local_date, _local_time
)

# ---------- recursive values ----------

_scalar_value = st.one_of(
    _string, _integer, _floating, _bool, _date_time
)

# we build arrays and inline tables recursively
_value = st.recursive(
    _scalar_value,
    lambda children: st.one_of(
        # array: possibly empty, with optional trailing comma / newlines / comments
        st.builds(
            lambda items, trail, nl: "["
            + nl
            + ", ".join(items)
            + ("," if (trail and items) else "")
            + nl
            + "]",
            st.lists(children, max_size=4),
            st.booleans(),
            st.sampled_from(["", "\n", "\n# c\n"]),
        ),
        # inline table: possibly empty, with optional trailing comma
        st.builds(
            lambda kvs, trail: "{"
            + ", ".join(kvs)
            + ("," if (trail and kvs) else "")
            + "}",
            st.lists(
                st.builds(
                    lambda k, v: k + " = " + v,
                    _key,
                    children,
                ),
                max_size=4,
            ),
            st.booleans(),
        ),
    ),
)

# ---------- document structure ----------

_comment = st.builds(
    lambda body: "#" + body,
    st.text(
        alphabet=st.characters(blacklist_characters="\n", blacklist_categories=("Cs",)),
        max_size=20,
    ),
)

_key_value = st.builds(
    lambda k, v: k + " = " + v, _key, _value
)

_standard_table = st.builds(lambda k: "[" + k + "]", _key)
_array_table = st.builds(lambda k: "[[" + k + "]]", _key)

_expression = st.one_of(
    _key_value,
    _standard_table,
    _array_table,
    _comment,
)

_document = st.lists(
    st.one_of(_expression, _comment), max_size=8
).map(lambda lines: "\n".join(lines))

# ---------- malformed / near-valid variants ----------

_unterminated_basic = st.builds(
    lambda s: '"' + s, _basic_string_body
)
_unterminated_literal = st.builds(
    lambda cs: "'" + "".join(cs), st.lists(_literal_raw, max_size=8)
)
_stray = st.sampled_from(["]", "}", ",", "=", "[[", "]]", "{{", "}}"]) 

_malformed = st.one_of(
    # one missing / doubled delimiter
    st.builds(lambda k, v: k + " = [" + v, _key, _value),
    st.builds(lambda k, v: k + " = " + v + "]", _key, _value),
    st.builds(lambda k, v: k + " = {" + v, _key, _value),
    st.builds(lambda k, v: k + " = " + v + "}", _key, _value),
    st.builds(lambda k: "[" + k, _key),
    st.builds(lambda k: k + "]", _key),
    st.builds(lambda k: "[[" + k + "]", _key),
    # unterminated strings
    st.builds(lambda k, s: k + " = " + s, _key, _unterminated_basic),
    st.builds(lambda k, s: k + " = " + s, _key, _unterminated_literal),
    # stray token
    st.builds(lambda k, s: k + " = " + s, _key, _stray),
    st.builds(lambda s: s, _stray),
    # missing value
    st.builds(lambda k: k + " =", _key),
    # duplicate key lines
    st.builds(lambda k, v1, v2: k + " = " + v1 + "\n" + k + " = " + v2, _key, _value, _value),
    # newline inside inline table
    st.builds(lambda k, k2, v: k + " = {" + k2 + " = " + v + "\n}", _key, _key, _value),
)

# ---------- deep nesting band ----------

def _deep_array(depth):
    return "a = " + "[" * depth + "]" * depth

_deep = st.integers(min_value=1, max_value=60).map(_deep_array)

# ---------- top-level strategy ----------

# Extra targeted probes to reach parser branches not covered by the
# generic document/malformed generators: table redefinitions, dotted
# table headers, control chars in strings, bad escapes, unicode edge
# cases, numeric edge cases, and mixed table/array-of-table documents.
_targeted = st.one_of(
    # table redefinition / conflicts
    st.just("a = 1\na = 2"),
    st.just("[a]\nb = 1\n[a]\nc = 2"),
    st.just("a = 1\n[a]\nb = 2"),
    st.just("[a]\nb = 1\n[[a]]\nc = 2"),
    st.just("[[a]]\n[[a]]"),
    st.just("[a.b]\nc = 1\n[a]\nd = 2"),
    st.just("[a]\nb = 1\n[a.b]\nc = 2"),
    # dotted keys with tables
    st.just("a.b.c = 1"),
    st.just("a.b = 1\na.c = 2"),
    st.just('"a.b" = 1'),
    st.just("a . b = 1"),
    st.just("a. b = 1"),
    # multiline string edge cases
    st.just('a = """\\\n   x"""'),
    st.just("a = '''\n\n'''"),
    st.just('a = """\n"""'),
    # bad escapes / control chars
    st.just('a = "\\x41"'),
    st.just('a = "\\q"'),
    st.just('a = "\\uD800"'),
    st.just('a = "\\U00110000"'),
    st.just('a = "\\u12"'),
    st.just('a = "a\x00b"'),
    st.just('a = "a\x7fb"'),
    # numeric edge cases
    st.just("a = 0x"),
    st.just("a = 0o8"),
    st.just("a = 0b2"),
    st.just("a = 1__2"),
    st.just("a = 01"),
    st.just("a = +0"),
    st.just("a = 1e"),
    st.just("a = 1.e5"),
    st.just("a = .e5"),
    st.just("a = 0x_1"),
    st.just("a = 1e+"),
    # date edge cases
    st.just("a = 1979-13-01"),
    st.just("a = 1979-01-32"),
    st.just("a = 1979-01-01T25:00:00Z"),
    st.just("a = 1979-01-01T00:60:00Z"),
    st.just("a = 1979-01-01T00:00:61Z"),
    st.just("a = 1979-01-01T00:00:00+25:00"),
    st.just("a = 1979-01-01"),
    st.just("a = 00:00:00"),
    # structure edge cases
    st.just("[ ]"),
    st.just("[[]]"),
    st.just("[]"),
    st.just("[[a]"),
    st.just("a = { }"),
    st.just("a = {,}"),
    st.just("a = [,]"),
    st.just("a = [1,,2]"),
    st.just("a = {b = 1,,}"),
    st.just("\ufeffa = 1"),
    st.just("a = 1\r\nb = 2"),
    st.just("a = 1\rb = 2"),
    st.just("a\u00a0= 1"),
    st.just("a = tru"),
    st.just("a = truex"),
    st.just("a = nan1"),
    st.just("a = infx"),
    st.just("a = 1 #comment\nb = 2"),
    st.just("#c\na = 1 #c2"),
    st.just("[a] #c\nb = 1"),
    st.just("[[a]] #c\nb = 1"),
)

strategy = st.one_of(
    _document,
    _malformed,
    _deep,
    _targeted,
    st.just(""),
    st.just("\n"),
    st.just("# only comment"),
    st.just('"" = 1'),
    st.just("a = 1979-02-30"),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just("a = 1e309"),
    st.just("a = {b = 1,}"),
    st.just('a = "\\u0000"'),
    st.just("a = \"x\x01y\""),
)
```