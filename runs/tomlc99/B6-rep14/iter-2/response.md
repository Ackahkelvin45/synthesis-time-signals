```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join_list(parts):
    return "".join(parts)

# ---------- basic lexical atoms ----------

_ascii_letter = st.characters(min_codepoint=65, max_codepoint=90).union(
    st.characters(min_codepoint=97, max_codepoint=122)
)
_digit = st.characters(min_codepoint=48, max_codepoint=57)
_hex = st.characters(min_codepoint=48, max_codepoint=57).union(
    st.characters(min_codepoint=65, max_codepoint=70)
).union(st.characters(min_codepoint=97, max_codepoint=102))

_unquoted_key_char = st.sampled_from(
    list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
)

_unquoted_key = st.lists(_unquoted_key_char, min_size=1, max_size=12).map("".join)

# control chars allowed raw (except NUL)
_raw_ctrl = st.integers(min_value=1, max_value=31).map(chr)
_raw_del = st.just("\x7f")

# printable-ish chars for strings
_string_char = st.one_of(
    st.characters(min_codepoint=32, max_codepoint=126),
    st.characters(min_codepoint=0x80, max_codepoint=0x2FFF),
    _raw_ctrl,
    _raw_del,
    st.just("\t"),
)

# ---------- escapes ----------

_simple_escape = st.sampled_from(["\\\"", "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t", "\\/"])

def _hex_escape(n):
    return st.lists(_hex, min_size=n, max_size=n).map(lambda cs: "\\u" + "".join(cs))

def _hex_escape_U(n):
    return st.lists(_hex, min_size=n, max_size=n).map(lambda cs: "\\U" + "".join(cs))

_unicode_escape = st.one_of(
    _hex_escape(4),
    _hex_escape_U(8),
)

_escape = st.one_of(_simple_escape, _unicode_escape)

# a basic-string body item: either a plain char or an escape
_basic_body_item = st.one_of(_escape, _string_char)

_basic_string_body = st.lists(_basic_body_item, min_size=0, max_size=10).map("".join)

# literal string body: no backslash, no quote, no newline
_literal_char = st.one_of(
    st.characters(min_codepoint=32, max_codepoint=126).filter(lambda c: c not in "'\\"),
    st.characters(min_codepoint=0x80, max_codepoint=0x2FFF),
    _raw_ctrl,
    _raw_del,
    st.just("\t"),
)

_literal_body = st.lists(_literal_char, min_size=0, max_size=10).map("".join)

# multiline bodies: allow newlines
_ml_basic_item = st.one_of(
    _escape,
    st.just("\n"),
    st.just("\r\n"),
    st.characters(min_codepoint=32, max_codepoint=126).filter(lambda c: c not in '"\\'),
    st.characters(min_codepoint=0x80, max_codepoint=0x2FFF),
    _raw_ctrl,
    st.just("\t"),
)

_ml_basic_body = st.lists(_ml_basic_item, min_size=0, max_size=8).map("".join)

_ml_literal_item = st.one_of(
    st.just("\n"),
    st.just("\r\n"),
    st.characters(min_codepoint=32, max_codepoint=126).filter(lambda c: c != "'"),
    st.characters(min_codepoint=0x80, max_codepoint=0x2FFF),
    _raw_ctrl,
    st.just("\t"),
)

_ml_literal_body = st.lists(_ml_literal_item, min_size=0, max_size=8).map("".join)

_basic_string = _basic_string_body.map(lambda b: '"' + b + '"')
_literal_string = _literal_body.map(lambda b: "'" + b + "'")
_ml_basic_string = _ml_basic_body.map(lambda b: '"""' + b + '"""')
_ml_literal_string = _ml_literal_body.map(lambda b: "'''" + b + "'''")

_any_string = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string
)

# quoted key
_quoted_key = st.one_of(_basic_string, _literal_string)

# ---------- numbers ----------

_dec_digits = st.lists(_digit, min_size=1, max_size=20).map("".join)

def _dec_int():
    sign = st.sampled_from(["", "+", "-"])
    body = st.one_of(
        _dec_digits,
        st.lists(_digit, min_size=1, max_size=3).map("".join),  # leading zeros ok
        st.just("0"),
        st.just("007"),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])

_hex_body = st.lists(_hex, min_size=1, max_size=20).map("".join)
_oct_body = st.lists(st.sampled_from(list("01234567")), min_size=1, max_size=20).map("".join)
_bin_body = st.lists(st.sampled_from(list("01")), min_size=1, max_size=20).map("".join)

_hex_int = _hex_body.map(lambda b: "0x" + b)
_oct_int = _oct_body.map(lambda b: "0o" + b)
_bin_int = _bin_body.map(lambda b: "0b" + b)

_any_int = st.one_of(_dec_int(), _hex_int, _oct_int, _bin_int)

def _float():
    sign = st.sampled_from(["", "+", "-"])
    frac = _dec_digits
    expo = st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        _dec_digits,
    ).map(lambda t: t[0] + t[1] + t[2])
    forms = st.one_of(
        # int.frac
        st.tuples(_dec_digits, st.just("."), frac).map(lambda t: t[0] + t[1] + t[2]),
        # int. (no frac)
        _dec_digits.map(lambda d: d + "."),
        # .frac
        frac.map(lambda f: "." + f),
        # int exp
        st.tuples(_dec_digits, expo).map(lambda t: t[0] + t[1]),
        # int.frac exp
        st.tuples(_dec_digits, st.just("."), frac, expo).map(
            lambda t: t[0] + t[1] + t[2] + t[3]
        ),
    )
    return st.tuples(sign, forms).map(lambda t: t[0] + t[1])

_inf = st.sampled_from(["inf", "+inf", "-inf"])
_nan = st.sampled_from(["nan", "+nan", "-nan"])

_any_float = st.one_of(_float(), _inf, _nan)

# ---------- booleans ----------

_boolean = st.sampled_from(["true", "false"])

# ---------- dates ----------

def _num(n):
    return st.lists(_digit, min_size=n, max_size=n).map("".join)

_year = _num(4)
_month = _num(2)
_day = _num(2)
_hour = _num(2)
_minute = _num(2)
_second = _num(2)
_secfrac = st.tuples(st.just("."), st.lists(_digit, min_size=1, max_size=6)).map(
    lambda t: t[0] + "".join(t[1])
)

_full_date = st.tuples(_year, st.just("-"), _month, st.just("-"), _day).map(
    lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
)

_partial_time = st.tuples(
    _hour, st.just(":"), _minute, st.just(":"), _second,
    st.one_of(st.just(""), _secfrac),
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5])

_delim = st.sampled_from(["T", "t", " "])

_offset = st.one_of(
    st.just("Z"),
    st.tuples(
        st.sampled_from(["+", "-"]), _hour, st.just(":"), _minute
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
)

_full_time = st.tuples(_partial_time, _offset).map(lambda t: t[0] + t[1])

_offset_date_time = st.tuples(_full_date, _delim, _full_time).map(
    lambda t: t[0] + t[1] + t[2]
)
_local_date_time = st.tuples(_full_date, _delim, _partial_time).map(
    lambda t: t[0] + t[1] + t[2]
)
_local_date = _full_date
_local_time = _partial_time

_any_datetime = st.one_of(
    _offset_date_time, _local_date_time, _local_date, _local_time
)

# ---------- recursive values ----------

def _make_value(depth):
    scalars = st.one_of(
        _any_string,
        _any_int,
        _any_float,
        _boolean,
        _any_datetime,
    )
    if depth <= 0:
        return scalars
    sub = _make_value(depth - 1)
    # array
    array = st.tuples(
        st.just("["),
        st.one_of(
            st.just(""),
            st.tuples(
                sub,
                st.lists(
                    st.tuples(st.sampled_from([", ", ",", " , "]), sub),
                    min_size=0,
                    max_size=3,
                ).map(lambda pairs: "".join(p[0] + p[1] for p in pairs)),
                st.one_of(st.just(""), st.just(",")),
            ).map(lambda t: t[0] + t[1] + t[2]),
        ),
        st.just("]"),
    ).map(lambda t: t[0] + t[1] + t[2])
    # inline table
    inline = st.tuples(
        st.just("{"),
        st.one_of(
            st.just(""),
            st.tuples(
                _key,
                st.just(" = "),
                sub,
                st.lists(
                    st.tuples(st.just(", "), _key, st.just(" = "), sub),
                    min_size=0,
                    max_size=2,
                ).map(lambda pairs: "".join(p[0] + p[1] + p[2] + p[3] for p in pairs)),
                st.one_of(st.just(""), st.just(",")),
            ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
        ),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(scalars, array, inline)

# ---------- keys ----------

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.tuples(
    _simple_key,
    st.lists(
        st.tuples(st.just("."), _simple_key),
        min_size=1,
        max_size=3,
    ).map(lambda pairs: "".join(p[0] + p[1] for p in pairs)),
).map(lambda t: t[0] + t[1])

_key = st.one_of(_simple_key, _dotted_key)

# ---------- values (top-level with recursion) ----------

_value = st.recursive(
    st.one_of(_any_string, _any_int, _any_float, _boolean, _any_datetime),
    lambda children: st.one_of(
        st.tuples(
            st.just("["),
            st.one_of(
                st.just(""),
                st.tuples(
                    children,
                    st.lists(
                        st.tuples(st.sampled_from([", ", ",", " , "]), children),
                        min_size=0,
                        max_size=3,
                    ).map(lambda pairs: "".join(p[0] + p[1] for p in pairs)),
                    st.one_of(st.just(""), st.just(",")),
                ).map(lambda t: t[0] + t[1] + t[2]),
            ),
            st.just("]"),
        ).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(
            st.just("{"),
            st.one_of(
                st.just(""),
                st.tuples(
                    _key,
                    st.just(" = "),
                    children,
                    st.lists(
                        st.tuples(st.just(", "), _key, st.just(" = "), children),
                        min_size=0,
                        max_size=2,
                    ).map(lambda pairs: "".join(p[0] + p[1] + p[2] + p[3] for p in pairs)),
                    st.one_of(st.just(""), st.just(",")),
                ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
            ),
            st.just("}"),
        ).map(lambda t: t[0] + t[1] + t[2]),
    ),
    max_leaves=20,
)

# ---------- lines / documents ----------

_comment = st.lists(
    st.one_of(
        st.characters(min_codepoint=32, max_codepoint=126),
        st.characters(min_codepoint=0x80, max_codepoint=0x2FFF),
        _raw_ctrl,
        st.just("\t"),
    ),
    min_size=0,
    max_size=12,
).map(lambda cs: "#" + "".join(cs))

_key_value = st.tuples(_key, st.just(" = "), _value).map(lambda t: t[0] + t[1] + t[2])

_standard_table = st.tuples(st.just("["), _key, st.just("]")).map(
    lambda t: t[0] + t[1] + t[2]
)
_array_table = st.tuples(st.just("[["), _key, st.just("]]")).map(
    lambda t: t[0] + t[1] + t[2]
)

_expression = st.one_of(
    _key_value,
    _standard_table,
    _array_table,
    _comment,
)

_nl = st.sampled_from(["\n", "\r\n"])

_document = st.tuples(
    st.lists(
        st.tuples(_expression, st.one_of(_comment, st.just(""))).map(
            lambda t: t[0] + t[1]
        ),
        min_size=0,
        max_size=6,
    ).map(lambda lines: "\n".join(lines)),
    st.one_of(st.just(""), st.just("\n")),
).map(lambda t: t[0] + t[1])

# ---------- malformed near-valid inputs ----------

def _mutate(doc):
    return doc

_malformed = st.one_of(
    # unterminated basic string
    _basic_string_body.map(lambda b: 'a = "' + b),
    # unterminated literal string
    _literal_body.map(lambda b: "a = '" + b),
    # missing closing bracket
    _key.map(lambda k: "[" + k),
    # doubled closing bracket
    _key.map(lambda k: "[" + k + "]]"),
    # stray token
    st.just("a = = 1"),
    st.just("= 1"),
    st.just("a ="),
    st.just("a 1"),
    # newline inside inline table
    st.tuples(_key, st.just(" = {"), _key, st.just(" = "), _value).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + "\n}"
    ),
    # doubled equals
    st.tuples(_key, st.just(" == "), _value).map(lambda t: t[0] + t[1] + t[2]),
    # invalid escape
    st.just('a = "\\q"'),
    # non-ascii bare key
    st.just("é = 1"),
    # unterminated array
    st.tuples(st.just("a = ["), _value).map(lambda t: t[0] + t[1]),
)

# ---------- deep nesting ----------

def _deep_array(n):
    return "[" * n + "]" * n

_deep = st.integers(min_value=1, max_value=2048).map(
    lambda n: "a = " + _deep_array(n)
)

_deep_inline = st.integers(min_value=1, max_value=512).map(
    lambda n: "a = " + "{b = " * n + "1" + "}" * n
)

# ---------- final strategy ----------

strategy = st.one_of(
    _document,
    _malformed,
    _deep,
    _deep_inline,
    st.just(""),
    st.just("# only a comment"),
    st.just("[t]\n"),
    st.just("[[a]]\n"),
    st.just('"" = 1'),
    st.just("a = {b = 1,}"),
    st.just("a = 1979-02-30"),
    st.just("a = 1e309"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just("a = 007"),
    st.just('a = "x\x01y"'),
    st.just("a = 1\nb = 2"),
    st.just("a = 1\r\nb = 2"),
)
```