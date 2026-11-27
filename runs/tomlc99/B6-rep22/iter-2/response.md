```python
from hypothesis import strategies as st

# ---------- basic character/material helpers ----------

def _join(parts):
    return "".join(parts)


_bare_key_chars = st.sampled_from(
    list("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
)

_unquoted_key = st.lists(_bare_key_chars, min_size=1, max_size=8).map(_join)

# characters usable inside basic strings (avoid raw NUL, unescaped quote/backslash/newline)
_basic_inner_chars = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E, blacklist_characters='"\\'),
    st.characters(min_codepoint=0x01, max_codepoint=0x7F, blacklist_characters='"\\\n\r'),
    st.characters(min_codepoint=0x80, max_codepoint=0x2FFF, blacklist_characters='"\\'),
    st.sampled_from(["\t", " ", "é", "€", "λ", "中", "😀"]),
)

# characters usable inside literal strings (no quote, no newline; NUL excluded)
_literal_inner_chars = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E, blacklist_characters="'"),
    st.characters(min_codepoint=0x01, max_codepoint=0x7F, blacklist_characters="'\n\r"),
    st.characters(min_codepoint=0x80, max_codepoint=0x2FFF, blacklist_characters="'"),
    st.sampled_from(["\t", " ", "é", "€", "λ", "中"]),
)

_escape = st.sampled_from(
    ['\\"', "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t", "\\/"]
)

_unicode_escape = st.integers(min_value=0, max_value=0x10FFFF).map(
    lambda n: "\\u%04X" % (n & 0xFFFF)
)

_ex_unicode_escape = st.integers(min_value=0, max_value=0x10FFFF).map(
    lambda n: "\\U%08X" % n
)

_esc_or_char = st.one_of(_escape, _unicode_escape, _ex_unicode_escape, _basic_inner_chars)


def _basic_string():
    return st.lists(_esc_or_char, max_size=10).map(
        lambda xs: '"' + "".join(xs) + '"'
    )


def _literal_string():
    return st.lists(_literal_inner_chars, max_size=10).map(
        lambda xs: "'" + "".join(xs) + "'"
    )


_ml_basic_inner = st.one_of(
    _esc_or_char,
    st.sampled_from(["\n", "\r\n", " ", "\t"]),
    st.just("\\\n"),
)


def _ml_basic_string():
    return st.lists(_ml_basic_inner, max_size=10).map(
        lambda xs: '"""' + "".join(xs) + '"""'
    )


_ml_literal_inner = st.one_of(
    _literal_inner_chars,
    st.sampled_from(["\n", "\r\n", " ", "\t"]),
)


def _ml_literal_string():
    return st.lists(_ml_literal_inner, max_size=10).map(
        lambda xs: "'''" + "".join(xs) + "'''"
    )


_string = st.one_of(
    _basic_string(),
    _literal_string(),
    _ml_basic_string(),
    _ml_literal_string(),
)

# ---------- numbers ----------

_digit = st.sampled_from(list("0123456789"))
_digit_1_9 = st.sampled_from(list("123456789"))
_hex_digit = st.sampled_from(list("0123456789abcdefABCDEF"))
_oct_digit = st.sampled_from(list("01234567"))
_bin_digit = st.sampled_from(list("01"))


def _underscored(digits_strat, min_len=1, max_len=12):
    def build(ds):
        parts = []
        for i, d in enumerate(ds):
            if i > 0 and i % 3 == 0:
                parts.append("_")
            parts.append(d)
        return "".join(parts)

    return st.lists(digits_strat, min_size=min_len, max_size=max_len).map(build)


_sign = st.sampled_from(["", "", "", "+", "-"])


def _dec_int():
    body = st.one_of(
        _digit,
        st.lists(_digit, min_size=1, max_size=20).map(_join),
        _underscored(_digit, min_len=2, max_len=20),
        st.just("007"),
        st.just("0000"),
        st.lists(_digit, min_size=25, max_size=60).map(_join),
    )
    return st.tuples(_sign, body).map(lambda t: t[0] + t[1])


def _hex_int():
    body = st.one_of(
        _hex_digit,
        _underscored(_hex_digit, min_len=1, max_len=30),
    )
    return body.map(lambda b: "0x" + b)


def _oct_int():
    body = st.one_of(
        _oct_digit,
        _underscored(_oct_digit, min_len=1, max_len=30),
    )
    return body.map(lambda b: "0o" + b)


def _bin_int():
    body = st.one_of(
        _bin_digit,
        _underscored(_bin_digit, min_len=1, max_len=40),
    )
    return body.map(lambda b: "0b" + b)


_integer = st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())


def _float():
    digit_run = st.lists(_digit, min_size=1, max_size=6).map(_join)
    frac = digit_run
    exp = st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.lists(_digit, min_size=1, max_size=4).map(_join),
    ).map(lambda t: t[0] + t[1] + t[2])

    simple = st.tuples(_sign, digit_run, st.just("."), frac).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )
    with_exp = st.tuples(_sign, digit_run, st.just("."), frac, exp).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )
    int_exp = st.tuples(_sign, digit_run, exp).map(
        lambda t: t[0] + t[1] + t[2]
    )
    trailing_dot = st.tuples(_sign, digit_run, st.just(".")).map(
        lambda t: t[0] + t[1] + t[2]
    )
    leading_dot = st.tuples(_sign, st.just("."), frac).map(
        lambda t: t[0] + t[1] + t[2]
    )
    special = st.sampled_from(
        ["inf", "+inf", "-inf", "nan", "+nan", "-nan"]
    )
    big_exp = st.tuples(_sign, digit_run, st.just("e"), st.sampled_from(["308", "309", "310", "999"])).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )
    return st.one_of(
        simple, with_exp, int_exp, trailing_dot, leading_dot, special, big_exp
    )


# ---------- dates ----------

_2d = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)


def _full_date():
    return st.tuples(_year, _2d, _2d).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])


def _partial_time():
    secfrac = st.one_of(
        st.just(""),
        st.lists(_digit, min_size=1, max_size=6).map(lambda ds: "." + "".join(ds)),
    )
    return st.tuples(_2d, _2d, _2d, secfrac).map(
        lambda t: t[0] + ":" + t[1] + ":" + t[2] + t[3]
    )


_offset = st.one_of(
    st.just("Z"),
    st.tuples(st.sampled_from(["+", "-"]), _2d, st.just(":"), _2d).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    ),
)

_delim = st.sampled_from(["T", "t", " "])


def _offset_date_time():
    return st.tuples(_full_date(), _delim, _partial_time(), _offset).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )


def _local_date_time():
    return st.tuples(_full_date(), _delim, _partial_time()).map(
        lambda t: t[0] + t[1] + t[2]
    )


def _local_date():
    return _full_date()


def _local_time():
    return _partial_time()


_date_time = st.one_of(
    _offset_date_time(),
    _local_date_time(),
    _local_date(),
    _local_time(),
    st.sampled_from(["1979-02-30", "0000-00-00", "9999-99-99"]),
)

_bool = st.sampled_from(["true", "false"])

# ---------- keys ----------

_quoted_key = st.one_of(_basic_string(), _literal_string())


def _simple_key():
    return st.one_of(_unquoted_key, _quoted_key, st.just('""'))


def _key():
    dotted = st.lists(_simple_key(), min_size=2, max_size=4).map(
        lambda ks: ".".join(ks)
    )
    return st.one_of(_simple_key(), dotted)


# ---------- recursive values ----------

_comment = st.one_of(
    st.just(""),
    st.lists(
        st.one_of(
            st.characters(min_codepoint=0x01, max_codepoint=0x7E, blacklist_characters="\n\r"),
            st.characters(min_codepoint=0x80, max_codepoint=0x2FFF),
        ),
        max_size=12,
    ).map(lambda xs: "#" + "".join(xs)),
)

_ws = st.sampled_from(["", " ", "  ", "\t", " \t "])
_nl = st.sampled_from(["\n", "\r\n"])


def _scalar_value():
    return st.one_of(
        _string,
        _integer,
        _float,
        _bool,
        _date_time,
    )


def _value(draw_depth):
    # depth controls recursion; we build via st.recursive below
    raise NotImplementedError


_value_strategy = st.deferred(lambda: _value_strategy_impl)


def _inline_table(depth):
    def pair():
        return st.tuples(_key(), st.just(" = "), _value_strategy).map(
            lambda t: t[0] + t[1] + t[2]
        )

    def build(pairs):
        body = ", ".join(pairs)
        trailing = ", " if pairs else ""
        return "{ " + body + trailing + "}"

    return st.lists(pair(), min_size=0, max_size=4).map(build)


def _array(depth):
    def elem():
        return _value_strategy

    def build(elems):
        if not elems:
            return "[]"
        return "[" + ", ".join(elems) + "]"

    return st.lists(elem(), min_size=0, max_size=5).map(build)


def _value_strategy_impl():
    return st.one_of(
        _scalar_value(),
        _array(1),
        _inline_table(1),
    )


# Depth via recursive: build nested arrays/inline tables up to a band.
def _deep_value():
    leaf = _scalar_value()

    def extend(children):
        arr = st.lists(children, min_size=0, max_size=3).map(
            lambda xs: "[" + ", ".join(xs) + "]"
        )
        tbl = st.lists(
            st.tuples(_key(), children).map(lambda t: t[0] + " = " + t[1]),
            min_size=0,
            max_size=3,
        ).map(lambda xs: "{ " + ", ".join(xs) + " }")
        return st.one_of(arr, tbl)

    return st.recursive(leaf, extend, max_leaves=8)


_value_strategy = st.one_of(
    _scalar_value(),
    _array(1),
    _inline_table(1),
    _deep_value(),
)


# ---------- key/value lines and tables ----------

def _key_value_line():
    return st.tuples(_key(), _ws, st.just("="), _ws, _value_strategy, _comment).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5]
    )


def _standard_table():
    return st.tuples(st.just("["), _key(), st.just("]"), _comment).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )


def _array_table():
    return st.tuples(st.just("[["), _key(), st.just("]]"), _comment).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )


def _table():
    return st.one_of(_standard_table(), _array_table())


# ---------- malformed near-valid inputs ----------

def _malformed():
    base = _key_value_line()
    return st.one_of(
        # missing closing quote
        st.tuples(_key(), st.just(" = "), st.just('"abc')).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        # doubled delimiter
        st.tuples(_key(), st.just(" = [["), _value_strategy, st.just("]")).map(
            lambda t: t[0] + t[1] + t[2] + t[3]
        ),
        # stray token
        st.tuples(_key(), st.just(" = "), _value_strategy, st.just(" @")).map(
            lambda t: t[0] + t[1] + t[2] + t[3]
        ),
        # missing '='
        st.tuples(_key(), st.just(" "), _value_strategy).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        # invalid escape
        st.tuples(_key(), st.just(' = "\\q"')).map(lambda t: t[0] + t[1]),
        # newline inside inline table
        st.tuples(_key(), st.just(' = {a = 1,\nb = 2}')).map(lambda t: t[0] + t[1]),
        # bare unicode key
        st.tuples(st.just("ключ"), st.just(" = 1")).map(lambda t: t[0] + t[1]),
        # unterminated multiline
        st.tuples(_key(), st.just(' = """unterminated')).map(lambda t: t[0] + t[1]),
        # value on next line
        st.tuples(_key(), st.just(" =\n1")).map(lambda t: t[0] + t[1]),
        # random garbage line
        base,
    )


# ---------- document assembly ----------

_expression = st.one_of(
    _key_value_line(),
    _table(),
    _comment,
    _malformed(),
)


def _document():
    def build(exprs):
        if not exprs:
            return ""
        return "\n".join(exprs)

    return st.lists(_expression, min_size=0, max_size=8).map(build)


# small chance of an empty / comment-only document
_document = st.one_of(
    _document(),
    st.just(""),
    st.just("# only a comment"),
    st.just("# comment\n"),
)

strategy = _document
```