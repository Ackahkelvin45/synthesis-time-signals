```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _join(parts):
    return "".join(parts)

# --- key generation --------------------------------------------------------

_unquoted_char = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)

_unquoted_key = st.lists(_unquoted_char, min_size=1, max_size=12).map(_join)

def _basic_key_body():
    # characters allowed inside a basic key (no quotes, backslash, newline)
    return st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters='"\\\n\r',
        ),
        min_size=0,
        max_size=10,
    )

_basic_quoted_key = _basic_key_body().map(lambda s: '"' + s + '"')

_literal_quoted_key = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="'\n\r",
    ),
    min_size=0,
    max_size=10,
).map(lambda s: "'" + s + "'")

_quoted_key = st.one_of(_basic_quoted_key, _literal_quoted_key)

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda xs: ".".join(xs))

_key = st.one_of(_simple_key, _dotted_key)

# --- string values ---------------------------------------------------------

_escape = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    st.integers(min_value=0, max_value=0xFFFF).map(
        lambda n: "\\u%04X" % n
    ),
    st.integers(min_value=0, max_value=0x10FFFF).map(
        lambda n: "\\U%08X" % n
    ),
)

_basic_char = st.one_of(
    st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters='"\\\n',
        ),
        min_size=1,
        max_size=1,
    ),
    _escape,
)

_basic_string = st.lists(_basic_char, min_size=0, max_size=12).map(
    lambda xs: '"' + "".join(xs) + '"'
)

_literal_string = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="'\n",
    ),
    min_size=0,
    max_size=12,
).map(lambda s: "'" + s + "'")

_ml_basic_string = st.lists(
    st.one_of(
        st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs",),
                blacklist_characters='"\\',
            ),
            min_size=1,
            max_size=1,
        ),
        _escape,
        st.sampled_from(["\n", "\r\n", "\t"]),
    ),
    min_size=0,
    max_size=10,
).map(lambda xs: '"""' + "".join(xs) + '"""')

_ml_literal_string = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="'",
    ),
    min_size=0,
    max_size=12,
).map(lambda s: "'''" + s + "'''")

_string_value = st.one_of(
    _basic_string,
    _literal_string,
    _ml_basic_string,
    _ml_literal_string,
)

# --- numbers ---------------------------------------------------------------

_digit = st.sampled_from("0123456789")

_dec_int = st.one_of(
    st.integers(min_value=-(2**63), max_value=2**64 - 1).map(str),
    st.integers(min_value=0, max_value=10**40).map(str),
    st.lists(_digit, min_size=1, max_size=20).map(_join),
    st.just("007"),
    st.just("0"),
    st.just("-0"),
    st.just("+0"),
)

_hex_digit = st.sampled_from("0123456789abcdefABCDEF")
_hex_int = st.lists(_hex_digit, min_size=1, max_size=16).map(
    lambda xs: "0x" + "".join(xs)
)
_oct_int = st.lists(st.sampled_from("01234567"), min_size=1, max_size=20).map(
    lambda xs: "0o" + "".join(xs)
)
_bin_int = st.lists(st.sampled_from("01"), min_size=1, max_size=40).map(
    lambda xs: "0b" + "".join(xs)
)

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_frac = st.lists(_digit, min_size=1, max_size=12).map(_join)
_exp = st.tuples(
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.lists(_digit, min_size=1, max_size=4).map(_join),
).map(_join)

_float = st.one_of(
    st.tuples(
        st.one_of(st.just(""), st.sampled_from(["+", "-"])),
        st.lists(_digit, min_size=1, max_size=10).map(_join),
        st.just("."),
        _frac,
    ).map(_join),
    st.tuples(
        st.one_of(st.just(""), st.sampled_from(["+", "-"])),
        st.just("."),
        _frac,
    ).map(_join),
    st.tuples(
        st.one_of(st.just(""), st.sampled_from(["+", "-"])),
        st.lists(_digit, min_size=1, max_size=10).map(_join),
        _exp,
    ).map(_join),
    st.tuples(
        st.one_of(st.just(""), st.sampled_from(["+", "-"])),
        st.lists(_digit, min_size=1, max_size=10).map(_join),
        st.just("."),
        _frac,
        _exp,
    ).map(_join),
    st.just("1."),
    st.just(".5"),
    st.just("1e309"),
    st.just("-1e309"),
)

_inf_nan = st.one_of(
    st.just("inf"),
    st.just("+inf"),
    st.just("-inf"),
    st.just("nan"),
    st.just("+nan"),
    st.just("-nan"),
)

_floating_point = st.one_of(_float, _inf_nan)

# --- booleans --------------------------------------------------------------

_bool = st.sampled_from(["true", "false"])

# --- dates -----------------------------------------------------------------

_year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
_month = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_day = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_hour = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_minute = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_second = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)

_full_date = st.tuples(_year, _month, _day).map(
    lambda t: "%s-%s-%s" % t
)

_secfrac = st.lists(_digit, min_size=1, max_size=9).map(_join)

_partial_time = st.tuples(
    _hour, _minute, _second,
    st.one_of(st.just(""), _secfrac.map(lambda s: "." + s)),
).map(lambda t: "%s:%s:%s%s" % t)

_offset = st.one_of(
    st.just("Z"),
    st.just("z"),
    st.tuples(
        st.sampled_from(["+", "-"]), _hour, _minute
    ).map(lambda t: "%s%s:%s" % t),
)

_delim = st.sampled_from(["T", "t", " "])

_offset_date_time = st.tuples(
    _full_date, _delim, _partial_time, _offset
).map(lambda t: "%s%s%s%s" % t)

_local_date_time = st.tuples(
    _full_date, _delim, _partial_time
).map(lambda t: "%s%s%s" % t)

_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(
    _offset_date_time,
    _local_date_time,
    _local_date,
    _local_time,
    st.just("1979-02-30"),
)

# --- recursive values ------------------------------------------------------

_scalar_value = st.one_of(
    _string_value,
    _integer,
    _floating_point,
    _bool,
    _date_time,
)

_comment_text = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="\n\r",
    ),
    min_size=0,
    max_size=20,
)


def _array_from(value_strategy):
    def build(value):
        elements = st.lists(
            st.tuples(
                value,
                st.one_of(
                    st.just(""),
                    st.just(" "),
                    st.just("\n"),
                    st.just(" # c\n"),
                ),
            ).map(lambda t: t[0] + t[1]),
            min_size=0,
            max_size=4,
        )
        return elements.map(
            lambda xs: "[" + ", ".join(xs) + "]"
        )
    return build


def _inline_table_from(value_strategy):
    def build(value):
        def kv(k):
            return st.tuples(k, value).map(lambda t: "%s = %s" % t)

        pairs = st.lists(
            _key.flatmap(kv),
            min_size=0,
            max_size=4,
        )
        return pairs.map(
            lambda ps: "{" + ", ".join(ps) + "}"
        )
    return build


def _value_strategy():
    return st.recursive(
        _scalar_value,
        lambda children: st.one_of(
            _array_from(children),
            _inline_table_from(children),
        ),
        max_leaves=40,
    )


_value = _value_strategy()

# --- document structure ----------------------------------------------------

_key_value = st.tuples(
    _key,
    _value,
    st.one_of(st.just(""), _comment_text.map(lambda c: " #" + c)),
).map(lambda t: "%s = %s%s" % t)

_standard_table = st.tuples(
    _key,
    st.one_of(st.just(""), _comment_text.map(lambda c: " #" + c)),
).map(lambda t: "[%s]%s" % t)

_array_table = st.tuples(
    _key,
    st.one_of(st.just(""), _comment_text.map(lambda c: " #" + c)),
).map(lambda t: "[[%s]]%s" % t)

_expression = st.one_of(
    _key_value,
    _standard_table,
    _array_table,
    _comment_text.map(lambda c: "#" + c),
)


def _deep_array(depth):
    return "[" * depth + "]" * depth


def _document():
    lines = st.lists(_expression, min_size=0, max_size=6)
    return lines.map(lambda xs: "\n".join(xs))


def _malformed():
    return st.one_of(
        # missing closing delimiter
        st.tuples(_key, _value).map(lambda t: "%s = %s" % t),
        # unterminated string
        st.tuples(_key, _basic_string).map(
            lambda t: "%s = %s" % (t[0], t[1][:-1])
        ),
        # doubled equals
        st.tuples(_key, _value).map(lambda t: "%s == %s" % t),
        # stray token
        st.tuples(_key, _value).map(lambda t: "%s = %s %s" % (t[0], t[1], t[1])),
        # missing bracket
        _key.map(lambda k: "[" + k),
        # doubled bracket
        _key.map(lambda k: "[[" + k + "]]]"),
        # newline inside inline table
        st.tuples(_key, _value).map(
            lambda t: "a = {" + t[0] + " = " + t[1] + ",\n}"
        ),
        # invalid escape
        _key.map(lambda k: k + ' = "\\q"'),
        # value on next line
        _key.map(lambda k: k + " =\n1"),
        # bare unicode key
        st.just("\u00e9 = 1"),
    )


_top = st.one_of(
    _document(),
    _malformed(),
    st.integers(min_value=1500, max_value=2048).map(_deep_array),
    st.just(""),
    st.just("# only a comment"),
    st.just('"" = 1'),
    st.just("a = {b = 1,}"),
    st.just("a = [1, 2, 3,]"),
    st.just("a = [\n # c\n 1,\n 2\n]"),
    st.just('a = "x\x01y"'),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just("a = 1979-02-30"),
    st.just("a = 1\r\nb = 2"),
    st.just("\ta = 1"),
    st.just("a = \"" + "k" * 10000 + "\""),
    st.just("a = 1"),
)

strategy = _top
```