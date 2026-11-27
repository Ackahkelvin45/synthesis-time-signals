```python
from hypothesis import strategies as st
import json

# ---------- low level pieces ----------

# characters allowed in bare keys (ASCII only)
_bare_char = st.sampled_from("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")

def _bare_key():
    return st.text(_bare_char, min_size=1, max_size=12)

# escapes for basic strings
_escapes = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t", "\\/"]),
    st.integers(min_value=0, max_value=0x10FFFF).filter(
        lambda cp: not (0xD800 <= cp <= 0xDFFF)
    ).map(lambda cp: "\\u%04X" % cp),
    st.integers(min_value=0, max_value=0x10FFFF).filter(
        lambda cp: not (0xD800 <= cp <= 0xDFFF)
    ).map(lambda cp: "\\U%08X" % cp),
)

# raw characters allowed inside basic strings (no NUL, no quote, no backslash, no newline)
_basic_raw = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\n\\\x00',
)

def _basic_string():
    return st.one_of(
        st.just('""'),
        st.builds(
            lambda parts: '"' + "".join(parts) + '"',
            st.lists(st.one_of(_basic_raw, _escapes), min_size=1, max_size=10),
        ),
    )

def _literal_string():
    return st.one_of(
        st.just("''"),
        st.builds(
            lambda parts: "'" + "".join(parts) + "'",
            st.lists(
                st.characters(blacklist_characters="'\n\x00"),
                min_size=1, max_size=10,
            ),
        ),
    )

def _ml_basic_string():
    # body chars: not triple quote; allow newlines and escapes
    inner = st.one_of(
        st.characters(blacklist_characters='"\x00'),
        _escapes,
    )
    return st.builds(
        lambda parts: '"""' + "".join(parts) + '"""',
        st.lists(inner, min_size=0, max_size=8),
    )

def _ml_literal_string():
    inner = st.characters(blacklist_characters="'\x00")
    return st.builds(
        lambda parts: "'''" + "".join(parts) + "'''",
        st.lists(inner, min_size=0, max_size=8),
    )

def _any_string():
    return st.one_of(
        _basic_string(), _literal_string(), _ml_basic_string(), _ml_literal_string()
    )

# ---------- numbers ----------

_digits = st.text("0123456789", min_size=1, max_size=20)

def _dec_int():
    body = st.one_of(
        st.just("0"),
        st.builds(
            lambda sign, ds: sign + ds,
            st.sampled_from(["", "+", "-"]),
            st.one_of(
                _digits,
                # underscores
                st.builds(
                    lambda a, b: a + "_" + b,
                    _digits, _digits,
                ),
                # leading zeros (accepted deviation)
                st.builds(lambda n: "0" * n, st.integers(min_value=1, max_value=4)),
            ),
        ),
        # extremes
        st.sampled_from([
            "9223372036854775807", "-9223372036854775808",
            "99999999999999999999999999999999999999",
            "-99999999999999999999999999999999999999",
        ]),
    )
    return body

_hex_digit = st.sampled_from("0123456789abcdefABCDEF")

def _hex_int():
    return st.builds(
        lambda ds: "0x" + "".join(ds),
        st.lists(_hex_digit, min_size=1, max_size=16),
    )

def _oct_int():
    return st.builds(
        lambda ds: "0o" + "".join(ds),
        st.lists(st.sampled_from("01234567"), min_size=1, max_size=16),
    )

def _bin_int():
    return st.builds(
        lambda ds: "0b" + "".join(ds),
        st.lists(st.sampled_from("01"), min_size=1, max_size=16),
    )

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _float():
    return st.one_of(
        st.sampled_from([
            "1.", ".5", "1.0", "-0.0", "+1.5e10", "1e309", "-1e309",
            "1e-309", "6.02e23", "1_000.000_1", "3.14159",
            "1E+2", "1e-2", "0.0", "-0.0e0",
        ]),
        st.builds(
            lambda a, b: a + "." + b,
            _digits, _digits,
        ),
        st.builds(
            lambda a, e: a + "e" + e,
            _digits,
            st.builds(lambda s, d: s + d, st.sampled_from(["", "+", "-"]), _digits),
        ),
        st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
    )

# ---------- booleans ----------

_bool = st.sampled_from(["true", "false"])

# ---------- date-time ----------

def _date():
    return st.builds(
        lambda y, m, d: "%04d-%02d-%02d" % (y, m, d),
        st.integers(min_value=0, max_value=9999),
        st.integers(min_value=0, max_value=99),
        st.integers(min_value=0, max_value=99),
    )

def _time_partial():
    return st.builds(
        lambda h, m, s: "%02d:%02d:%02d" % (h, m, s),
        st.integers(min_value=0, max_value=99),
        st.integers(min_value=0, max_value=99),
        st.integers(min_value=0, max_value=99),
    )

def _date_time():
    date = _date()
    tpart = _time_partial()
    sep = st.sampled_from(["T", "t", " "])
    offset = st.one_of(
        st.just("Z"),
        st.builds(
            lambda s, h, m: "%s%02d:%02d" % (s, h, m),
            st.sampled_from(["+", "-"]),
            st.integers(min_value=0, max_value=99),
            st.integers(min_value=0, max_value=99),
        ),
    )
    frac = st.one_of(st.just(""), st.builds(lambda d: "." + d, _digits))
    return st.one_of(
        # offset date-time
        st.builds(
            lambda d, s, t, f, o: d + s + t + f + o,
            date, sep, tpart, frac, offset,
        ),
        # local date-time
        st.builds(lambda d, s, t, f: d + s + t + f, date, sep, tpart, frac),
        # local date
        date,
        # local time
        st.builds(lambda t, f: t + f, tpart, frac),
    )

# ---------- recursive values ----------

def _key():
    return st.one_of(
        _bare_key(),
        _basic_string(),
        _literal_string(),
        # dotted key
        st.builds(
            lambda parts: ".".join(parts),
            st.lists(
                st.one_of(_bare_key(), _basic_string(), _literal_string()),
                min_size=2, max_size=4,
            ),
        ),
    )

def _simple_value():
    return st.one_of(
        _any_string(),
        _integer(),
        _float(),
        _bool(),
        _date_time(),
    )

def _inline_table_nonrec(depth):
    return st.builds(
        lambda k, v: k + " = " + v,
        _key(),
        _value(depth),
    )

def _value(depth):
    if depth <= 0:
        return _simple_value()
    return st.one_of(
        _simple_value(),
        _array(depth),
        _inline_table(depth),
    )

def _array(depth):
    elem = _value(depth - 1)
    return st.one_of(
        st.just("[]"),
        st.builds(
            lambda parts: "[" + ", ".join(parts) + "]",
            st.lists(elem, min_size=1, max_size=5),
        ),
        st.builds(
            lambda parts: "[" + ", ".join(parts) + ",]",
            st.lists(elem, min_size=1, max_size=5),
        ),
        # multiline array with comments
        st.builds(
            lambda parts: "[\n" + "".join("  " + p + ",\n" for p in parts) + "]",
            st.lists(elem, min_size=1, max_size=3),
        ),
    )

def _inline_table(depth):
    kv = _inline_table_nonrec(depth - 1)
    return st.one_of(
        st.just("{}"),
        st.builds(
            lambda parts: "{" + ", ".join(parts) + "}",
            st.lists(kv, min_size=1, max_size=4),
        ),
        st.builds(
            lambda parts: "{" + ", ".join(parts) + ",}",
            st.lists(kv, min_size=1, max_size=4),
        ),
    )

# ---------- document structure ----------

def _comment():
    return st.builds(
        lambda body: "#" + body,
        st.text(
            st.characters(blacklist_characters="\n\x00"),
            max_size=20,
        ),
    )

def _key_value_line(depth):
    return st.builds(
        lambda k, v: k + " = " + v,
        _key(),
        _value(depth),
    )

def _standard_table():
    return st.builds(
        lambda k: "[" + k + "]",
        _key(),
    )

def _array_table():
    return st.builds(
        lambda k: "[[" + k + "]]",
        _key(),
    )

def _line(depth):
    return st.one_of(
        _key_value_line(depth),
        _standard_table(),
        _array_table(),
        _comment(),
    )

def _document():
    # depth band concentrated in 1500..2048 for some cases, otherwise shallow
    depth_strategy = st.one_of(
        st.integers(min_value=0, max_value=4),
        st.integers(min_value=1500, max_value=2048),
    )

    def build(depth):
        lines = st.lists(_line(depth), min_size=0, max_size=8)
        return st.builds(
            lambda ls, trailing: "\n".join(ls) + ("\n" if trailing and ls else ""),
            lines,
            st.booleans(),
        )

    return depth_strategy.flatmap(build)

# ---------- malformed / near-valid variants ----------

def _malformed():
    return st.one_of(
        # unterminated basic string
        st.builds(lambda s: 'a = "' + s, st.text(blacklist_characters='"\n\x00', max_size=5)),
        # unterminated literal string
        st.builds(lambda s: "a = '" + s, st.text(blacklist_characters="'\n\x00", max_size=5)),
        # missing closing delimiter on array
        st.builds(lambda v: "a = [" + v, _simple_value()),
        # doubled delimiter
        st.builds(lambda v: "a = [[" + v + "]", _simple_value()),
        # stray token
        st.sampled_from([
            "a = @", "a = = 1", "a = ,", "a = ]", "a = }", "a = {",
            "[t", "[[t]", "a =", "= 1", "a b = 1", "a = 1 2",
            "a = tru", "a = fals", "a = 1..2", "a = 0x", "a = 0b",
            "a = {b = 1", "a = {b = 1\n}", "a = [1 2]",
            'a = "\\q"', 'a = "\\uD800"',
        ]),
        # newline in inline table
        st.builds(lambda v: "a = {b = " + v + "\n}", _simple_value()),
        # non-ASCII bare key
        st.builds(lambda k: k + " = 1", st.text("αβγ☃", min_size=1, max_size=3)),
        # missing value after equals
        st.builds(lambda k: k + " =", _bare_key()),
        # value on next line
        st.builds(lambda k, v: k + " =\n" + v, _bare_key(), _simple_value()),
    )

def _duplicate_keys():
    return st.builds(
        lambda k, v1, v2: k + " = " + v1 + "\n" + k + " = " + v2,
        _bare_key(),
        _simple_value(),
        _simple_value(),
    )

# ---------- compose ----------

_wellformed = _document()

strategy = st.one_of(
    _wellformed,
    _malformed(),
    _duplicate_keys(),
    # control chars in strings and comments
    st.builds(
        lambda c: 'a = "x' + c + 'y"',
        st.sampled_from(["\x01", "\x07", "\x1f", "\t"]),
    ),
    st.builds(
        lambda c: "# comment " + c,
        st.sampled_from(["\x01", "\x07", "\x1f", "\t"]),
    ),
    # empty / comment-only docs
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("# c\n"),
)
```