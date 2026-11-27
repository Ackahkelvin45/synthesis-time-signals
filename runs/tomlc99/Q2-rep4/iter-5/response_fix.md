```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # exclude surrogates
    blacklist_characters="\x00",  # never emit raw NUL
)

_ascii_letters_digits = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"

_unquoted_key_chars = st.sampled_from(
    list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")
)

_unquoted_key = st.text(_unquoted_key_chars, min_size=1, max_size=12)

_basic_string_char = st.one_of(
    _safe_chars.filter(lambda c: c not in '"\\\n\r'),
    st.sampled_from(["\\n", "\\t", "\\r", '\\"', "\\\\", "\\/", "\\b", "\\f"]),
    st.integers(min_value=0, max_value=0x10FFFF)
    .filter(lambda n: not (0xD800 <= n <= 0xDFFF))
    .map(lambda n: "\\u%04X" % n if n <= 0xFFFF else "\\U%08X" % n),
)

_basic_string = st.builds(
    lambda parts: '"' + "".join(parts) + '"',
    st.lists(_basic_string_char, max_size=10),
)

_literal_string_char = _safe_chars.filter(lambda c: c not in "'\n")
_literal_string = st.builds(
    lambda parts: "'" + "".join(parts) + "'",
    st.lists(_literal_string_char, max_size=10),
)

_ml_basic_string = st.builds(
    lambda parts: '"""' + "".join(parts) + '"""',
    st.lists(
        st.one_of(_basic_string_char, st.just("\n")),
        max_size=8,
    ),
)

_ml_literal_string = st.builds(
    lambda parts: "'''" + "".join(parts) + "'''",
    st.lists(
        st.one_of(_literal_string_char, st.just("\n")),
        max_size=8,
    ),
)

_string_value = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string
)

# ---------- numbers ----------

_dec_int_digits = st.text("0123456789", min_size=1, max_size=25)
_dec_int = st.builds(
    lambda sign, digits: sign + digits,
    st.sampled_from(["", "+", "-"]),
    _dec_int_digits,
)

_hex_int = st.builds(
    lambda digits: "0x" + digits,
    st.text("0123456789abcdefABCDEF", min_size=1, max_size=20),
)
_oct_int = st.builds(
    lambda digits: "0o" + digits,
    st.text("01234567", min_size=1, max_size=20),
)
_bin_int = st.builds(
    lambda digits: "0b" + digits,
    st.text("01", min_size=1, max_size=32),
)

_integer_value = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_frac = st.builds(
    lambda digits: "." + digits,
    st.text("0123456789", min_size=0, max_size=18),
)

_exp = st.builds(
    lambda e, sign, digits: e + sign + digits,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.text("0123456789", min_size=1, max_size=6),
)

_float_value = st.one_of(
    st.builds(
        lambda sign, ip, fp, ex: sign + ip + fp + ex,
        st.sampled_from(["", "+", "-"]),
        st.text("0123456789", min_size=0, max_size=18),
        _frac,
        st.one_of(st.just(""), _exp),
    ),
    st.builds(
        lambda sign, ip, ex: sign + ip + ex,
        st.sampled_from(["", "+", "-"]),
        st.text("0123456789", min_size=1, max_size=18),
        _exp,
    ),
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
)

# ---------- booleans ----------
_bool_value = st.sampled_from(["true", "false"])

# ---------- dates ----------

_d2 = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_d4 = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)

_full_date = st.builds(
    lambda y, m, d: y + "-" + m + "-" + d, _d4, _d2, _d2
)
_partial_time = st.builds(
    lambda h, m, s, frac: h + ":" + m + ":" + s + frac,
    _d2,
    _d2,
    _d2,
    st.one_of(st.just(""), st.builds(lambda d: "." + d, st.text("0123456789", min_size=1, max_size=9))),
)
_offset = st.one_of(
    st.just("Z"),
    st.builds(
        lambda sign, h, m: sign + h + ":" + m,
        st.sampled_from(["+", "-"]),
        _d2,
        _d2,
    ),
)
_delim = st.sampled_from(["T", "t", " "])

_offset_date_time = st.builds(
    lambda d, sep, t, off: d + sep + t + off,
    _full_date,
    _delim,
    _partial_time,
    _offset,
)
_local_date_time = st.builds(
    lambda d, sep, t: d + sep + t, _full_date, _delim, _partial_time
)
_local_date = _full_date
_local_time = _partial_time

_date_value = st.one_of(
    _offset_date_time, _local_date_time, _local_date, _local_time
)

# ---------- recursive values ----------

_key_simple = st.one_of(_unquoted_key, _basic_string, _literal_string)
_dotted_key = st.builds(
    lambda parts: ".".join(parts),
    st.lists(_key_simple, min_size=2, max_size=3),
)
_key = st.one_of(_key_simple, _dotted_key)

_ws = st.text(" \t", min_size=0, max_size=2)
_comment = st.builds(
    lambda body: "#" + body,
    st.text(_safe_chars.filter(lambda c: c not in "\n\r"), max_size=20),
)


def _value_strategy(draw, depth):
    if depth <= 0:
        return draw(
            st.one_of(
                _string_value,
                _integer_value,
                _float_value,
                _bool_value,
                _date_value,
            )
        )
    choice = draw(st.integers(min_value=0, max_value=4))
    if choice <= 1:
        return draw(
            st.one_of(
                _string_value,
                _integer_value,
                _float_value,
                _bool_value,
                _date_value,
            )
        )
    if choice == 2:
        # array
        n = draw(st.integers(min_value=0, max_value=3))
        elems = [
            draw(st.deferred(lambda d, dep=depth - 1: _value_strategy(d, dep)))
            for _ in range(n)
        ]
        trailing = draw(st.booleans())
        inner = ", ".join(elems)
        if elems and trailing:
            inner += ","
        return "[" + inner + "]"
    if choice == 3:
        # inline table
        n = draw(st.integers(min_value=0, max_value=3))
        pairs = []
        for _ in range(n):
            k = draw(_key)
            v = draw(st.deferred(lambda d, dep=depth - 1: _value_strategy(d, dep)))
            pairs.append(k + " = " + v)
        trailing = draw(st.booleans())
        inner = ", ".join(pairs)
        if pairs and trailing:
            inner += ","
        return "{" + inner + "}"
    # deep array to reach recursion band
    levels = draw(st.integers(min_value=0, max_value=8))
    inner = draw(
        st.deferred(lambda d, dep=depth - 1: _value_strategy(d, dep))
        if depth > 1
        else st.one_of(_integer_value, _bool_value)
    )
    return "[" * levels + inner + "]" * levels


_value = st.deferred(lambda: st.builds(_value_strategy, st.integers(min_value=0, max_value=4)))


@st.composite
def _key_value_line(draw):
    k = draw(_key)
    v = draw(_value)
    return k + " = " + v


@st.composite
def _table_line(draw):
    k = draw(_key)
    arr = draw(st.booleans())
    if arr:
        return "[[" + k + "]]"
    return "[" + k + "]"


@st.composite
def _line(draw):
    choice = draw(st.integers(min_value=0, max_value=5))
    if choice <= 2:
        return draw(_key_value_line())
    if choice == 3:
        return draw(_table_line())
    if choice == 4:
        return draw(_comment)
    return ""


_line_strategy = st.builds(_line)


@st.composite
def _document(draw):
    n = draw(st.integers(min_value=0, max_value=8))
    lines = [draw(_line_strategy) for _ in range(n)]
    nl = draw(st.sampled_from(["\n", "\r\n"]))
    doc = nl.join(lines)
    if draw(st.booleans()):
        doc += nl
    return doc


# ---------- malformed variants ----------

_malformed = st.one_of(
    # unterminated string
    st.builds(lambda s: s, st.sampled_from(['a = "abc', "a = 'abc", 'a = """abc', "a = '''abc"])),
    # missing closing bracket on table
    st.builds(lambda k: "[" + k, _unquoted_key),
    # doubled delimiter
    st.builds(lambda k: "[" + k + "]]", _unquoted_key),
    # stray token
    st.builds(lambda k: k + " = @", _unquoted_key),
    # missing equals
    st.builds(lambda k, v: k + " " + v, _unquoted_key, _integer_value),
    # invalid escape
    st.builds(lambda k: k + ' = "\\q"', _unquoted_key),
    # newline inside inline table
    st.builds(lambda k: k + " = {a = 1,\nb = 2}", _unquoted_key),
    # value on next line
    st.builds(lambda k: k + " =\n1", _unquoted_key),
    # non-ascii bare key
    st.builds(lambda k: k + "\u00e9 = 1", _unquoted_key),
    # duplicate key
    st.builds(lambda k: k + " = 1\n" + k + " = 2", _unquoted_key),
    # stray bracket
    st.builds(lambda: "]"),
    # empty key with value (valid) vs bare
    st.builds(lambda k: "[" + k + "]\n" + k + " = 1", _unquoted_key),
    # additional malformed cases to broaden coverage
    # unterminated inline table
    st.builds(lambda k: k + " = {a = 1", _unquoted_key),
    # unterminated array
    st.builds(lambda k: k + " = [1, 2", _unquoted_key),
    # bare CR inside basic string
    st.builds(lambda k: k + ' = "a\rb"', _unquoted_key),
    # control char in string
    st.builds(lambda k: k + ' = "a\x01b"', _unquoted_key),
    # leading zero integer
    st.builds(lambda k: k + " = 007", _unquoted_key),
    # bare key with space
    st.builds(lambda k: k + " = 1", _unquoted_key),
    # bad date
    st.builds(lambda k: k + " = 2020-13-45", _unquoted_key),
    # bad time
    st.builds(lambda k: k + " = 25:61:61", _unquoted_key),
    # table with trailing junk
    st.builds(lambda k: "[" + k + "] junk", _unquoted_key),
    # array-of-tables with junk
    st.builds(lambda k: "[[" + k + "]] junk", _unquoted_key),
    # unterminated multiline string
    st.builds(lambda k: k + ' = """abc', _unquoted_key),
    # empty table header
    st.builds(lambda: "[]"),
    # empty array-of-tables header
    st.builds(lambda: "[[]]"),
)


@st.composite
def _final(draw):
    if draw(st.integers(min_value=0, max_value=3)) == 0:
        return draw(_malformed)
    return draw(_document)


strategy = _final()
```