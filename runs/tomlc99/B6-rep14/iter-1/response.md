```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Basic character alphabets (never emit raw NUL: harness skips NUL-terminated)
# ---------------------------------------------------------------------------

def _ch(*ranges):
    out = []
    for a, b in ranges:
        out.extend(chr(c) for c in range(ord(a), ord(b) + 1))
    return out

BARE_KEY_CHARS = _ch(("a", "z"), ("A", "Z"), ("0", "9")) + ["-", "_"]

# Characters safe inside a basic (double-quoted) string, excluding " \ and NL.
BASIC_STRING_SAFE = (
    _ch(("a", "z"), ("A", "Z"), ("0", "9"))
    + [" ", "\t", "#", "'", ".", ",", "=", "[", "]", "{", "}", ":", "-", "_", "/", "!", "?"]
    + [chr(c) for c in range(0x01, 0x20) if c not in (0x0A, 0x0D)]  # raw controls (accepted)
    + [chr(c) for c in range(0x7F, 0x100)]
    + ["é", "ß", "Ω", "中", "文", "🎉", "😀", "\u00ff", "\u07ff", "\uffff"]
)

# Characters safe inside a literal (single-quoted) string: no ' and no NL.
LITERAL_STRING_SAFE = (
    _ch(("a", "z"), ("A", "Z"), ("0", "9"))
    + [" ", "\t", '"', "#", ".", ",", "=", "[", "]", "{", "}", ":", "-", "_", "\\", "/", "!"]
    + [chr(c) for c in range(0x01, 0x20) if c not in (0x0A, 0x0D)]
    + ["é", "Ω", "中", "🎉"]
)

ML_BASIC_SAFE = BASIC_STRING_SAFE + ["\n", "\r\n", '"', '""', "\\", "\\n", "\\t", '\\"', "\\\\"]

# ---------------------------------------------------------------------------
# Escape sequences
# ---------------------------------------------------------------------------

HEX = "0123456789abcdefABCDEF"

def _hex(n):
    return "".join(st.sampled_from(HEX) for _ in range(n))

escapes = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    st.builds(lambda h: "\\u" + h, _hex(4)),
    st.builds(lambda h: "\\U" + h, _hex(8)),
    # \u0000 escape is fine (not a raw NUL byte)
    st.just("\\u0000"),
)

# ---------------------------------------------------------------------------
# Strings: all four quoting forms
# ---------------------------------------------------------------------------

def _basic_string():
    body = st.one_of(
        st.lists(st.sampled_from(BASIC_STRING_SAFE), max_size=12).map("".join),
        st.lists(escapes, max_size=6).map("".join),
    )
    return st.builds(lambda b: '"' + b + '"', body)

def _literal_string():
    body = st.lists(st.sampled_from(LITERAL_STRING_SAFE), max_size=12).map("".join)
    return st.builds(lambda b: "'" + b + "'", body)

def _ml_basic_string():
    body = st.one_of(
        st.lists(st.sampled_from(ML_BASIC_SAFE), max_size=14).map("".join),
        st.lists(escapes, max_size=6).map("".join),
    )
    return st.builds(lambda b: '"""' + b + '"""', body)

def _ml_literal_string():
    body = st.lists(
        st.sampled_from(LITERAL_STRING_SAFE + ["\n", "'", "''", "\r\n"]),
        max_size=14,
    ).map("".join)
    return st.builds(lambda b: "'''" + b + "'''", body)

string_strategy = st.one_of(
    _basic_string(), _literal_string(), _ml_basic_string(), _ml_literal_string()
)

# ---------------------------------------------------------------------------
# Integers: all bases, underscores, extremes
# ---------------------------------------------------------------------------

def _dec_int():
    digits = st.sampled_from("0123456789")
    sign = st.sampled_from(["", "", "", "+", "-"])
    body = st.one_of(
        st.lists(digits, min_size=1, max_size=1).map("".join),
        st.lists(digits, min_size=1, max_size=25).map("".join),
        st.lists(
            st.tuples(digits, st.sampled_from(["", "_"])).map(lambda t: t[0] + t[1]),
            min_size=1, max_size=20,
        ).map("".join),
        st.just("0" * 30),  # leading zeros accepted
        st.just("9" * 40),   # beyond 64 bits
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])

def _based_int(prefix, alphabet):
    digits = st.sampled_from(alphabet)
    body = st.one_of(
        st.lists(digits, min_size=1, max_size=24).map("".join),
        st.lists(
            st.tuples(digits, st.sampled_from(["", "_"])).map(lambda t: t[0] + t[1]),
            min_size=1, max_size=20,
        ).map("".join),
    )
    return st.builds(lambda b: prefix + b, body)

integer_strategy = st.one_of(
    _dec_int(),
    _based_int("0x", HEX),
    _based_int("0o", "01234567"),
    _based_int("0b", "01"),
)

# ---------------------------------------------------------------------------
# Floats incl. inf/nan and extremes
# ---------------------------------------------------------------------------

def _float():
    digits = st.sampled_from("0123456789")
    sign = st.sampled_from(["", "", "+", "-"])
    exp_sign = st.sampled_from(["", "+", "-"])
    intpart = st.one_of(
        st.lists(digits, min_size=1, max_size=20).map("".join),
        st.just(""),
    )
    fracpart = st.lists(digits, min_size=0, max_size=20).map("".join)
    exp = st.tuples(exp_sign, st.lists(digits, min_size=1, max_size=4).map("".join)).map(
        lambda t: "e" + t[0] + t[1]
    )
    body = st.one_of(
        st.tuples(intpart, fracpart).map(lambda t: t[0] + "." + t[1]),
        st.tuples(intpart, fracpart, exp).map(lambda t: t[0] + "." + t[1] + t[2]),
        st.tuples(intpart, exp).map(lambda t: t[0] + t[1]),
        st.just("1e309"),
        st.just("1" + "0" * 400),
        st.just("." + "5"),
        st.just("1."),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])

float_strategy = st.one_of(
    _float(),
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
)

# ---------------------------------------------------------------------------
# Booleans
# ---------------------------------------------------------------------------

bool_strategy = st.sampled_from(["true", "false"])

# ---------------------------------------------------------------------------
# Date-times: all four forms, including calendar-invalid
# ---------------------------------------------------------------------------

def _num(n):
    return st.integers(min_value=0, max_value=10 ** n - 1).map(lambda v: str(v).zfill(n))

def _date():
    return st.tuples(_num(4), _num(2), _num(2)).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])

def _partial_time():
    frac = st.one_of(st.just(""), _num(3).map(lambda f: "." + f))
    base = st.tuples(_num(2), _num(2), _num(2)).map(lambda t: t[0] + ":" + t[1] + ":" + t[2])
    return st.tuples(base, frac).map(lambda t: t[0] + t[1])

def _offset():
    return st.one_of(
        st.just("Z"),
        st.tuples(st.sampled_from(["+", "-"]), _num(2), _num(2)).map(
            lambda t: t[0] + t[1] + ":" + t[2]
        ),
    )

def _full_time():
    return st.tuples(_partial_time(), _offset()).map(lambda t: t[0] + t[1])

def _delim():
    return st.sampled_from(["T", "t", " "])

datetime_strategy = st.one_of(
    st.tuples(_date(), _delim(), _full_time()).map(lambda t: t[0] + t[1] + t[2]),
    st.tuples(_date(), _delim(), _partial_time()).map(lambda t: t[0] + t[1] + t[2]),
    _date(),
    _partial_time(),
    st.just("1979-02-30"),  # calendar-invalid accepted
    st.just("1979-05-27 07:32:00Z"),
)

# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

def _unquoted_key():
    return st.lists(st.sampled_from(BARE_KEY_CHARS), min_size=1, max_size=12).map("".join)

def _quoted_key():
    return st.one_of(_basic_string(), _literal_string())

simple_key = st.one_of(_unquoted_key(), _quoted_key(), st.just('""'))

def _dotted_key():
    return st.lists(simple_key, min_size=2, max_size=4).map(lambda ks: ".".join(ks))

key_strategy = st.one_of(simple_key, _dotted_key(), st.just("a" * 10000))

# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables (depth in the 1500-2048 band)
# ---------------------------------------------------------------------------

scalar_value = st.one_of(
    string_strategy, integer_strategy, float_strategy, bool_strategy, datetime_strategy
)

def _nest_array(depth):
    """An array nested exactly `depth` levels around a scalar/empty core."""
    inner = st.one_of(scalar_value, st.just(""))
    for _ in range(depth):
        inner = st.tuples(inner).map(lambda s: "[" + s + "]")
    return inner

def _nest_inline_table(depth):
    inner = scalar_value
    for _ in range(depth):
        inner = st.tuples(inner).map(lambda s: "{k = " + s + "}")
    return inner

def _array_contents(inner):
    return st.one_of(
        st.just(""),
        inner,
        st.lists(inner, min_size=1, max_size=5).map(lambda xs: ", ".join(xs)),
        st.lists(inner, min_size=1, max_size=5).map(lambda xs: ", ".join(xs) + ","),
        # multiline array with comments
        st.lists(inner, min_size=1, max_size=4).map(
            lambda xs: "\n  # c\n  " + ",\n  ".join(xs) + ",\n"
        ),
    )

def _inline_table_contents(inner):
    def entry(s):
        return "b = " + s
    return st.one_of(
        st.just(""),
        st.tuples(inner).map(lambda t: "b = " + t[0]),
        st.lists(inner, min_size=1, max_size=4).map(
            lambda xs: ", ".join("b%d = %s" % (i, x) for i, x in enumerate(xs))
        ),
        st.tuples(inner).map(lambda t: "b = " + t[0] + ","),  # trailing comma accepted
    )

def _recursive_value():
    return st.recursive(
        scalar_value,
        lambda children: st.one_of(
            _array_contents(children).map(lambda s: "[" + s + "]"),
            _inline_table_contents(children).map(lambda s: "{" + s + "}"),
        ),
        max_leaves=6,
    )

def _deep_value():
    depth = st.integers(min_value=1500, max_value=2048)
    return st.one_of(
        depth.flatmap(_nest_array),
        depth.flatmap(_nest_inline_table),
    )

value_strategy = st.one_of(_recursive_value(), _deep_value())

# ---------------------------------------------------------------------------
# Lines: key/value, tables, comments
# ---------------------------------------------------------------------------

def _comment():
    chars = st.sampled_from(
        _ch(("a", "z"), ("A", "Z"), ("0", "9"))
        + [" ", "\t", "#", "!", "?", "-", "_", "."]
        + [chr(c) for c in range(0x01, 0x20) if c not in (0x0A, 0x0D)]
        + ["é", "中"]
    )
    return st.lists(chars, max_size=20).map(lambda cs: "#" + "".join(cs))

def _key_value():
    return st.tuples(key_strategy, value_strategy).map(lambda t: t[0] + " = " + t[1])

def _standard_table():
    return st.tuples(key_strategy).map(lambda t: "[" + t[0] + "]")

def _array_table():
    return st.tuples(key_strategy).map(lambda t: "[[" + t[0] + "]]")

line_strategy = st.one_of(
    _key_value(),
    _standard_table(),
    _array_table(),
    _comment(),
    st.just(""),
)

# ---------------------------------------------------------------------------
# Malformed near-misses (one broken delimiter, unterminated string, stray token)
# ---------------------------------------------------------------------------

malformed_strategy = st.one_of(
    # missing closing delimiter
    st.tuples(key_strategy, value_strategy).map(lambda t: t[0] + " = [" + t[1]),
    st.tuples(key_strategy, value_strategy).map(lambda t: t[0] + " = {" + t[1]),
    st.tuples(key_strategy).map(lambda t: "[" + t[0]),
    st.tuples(key_strategy).map(lambda t: "[[" + t[0] + "]"),
    # doubled delimiter
    st.tuples(key_strategy, value_strategy).map(lambda t: t[0] + " = [[" + t[1] + "]]"),
    st.tuples(key_strategy).map(lambda t: "[" + t[0] + "]]"),
    st.tuples(key_strategy).map(lambda t: "[[" + t[0] + "]]]"),
    # unterminated strings
    st.tuples(key_strategy).map(lambda t: t[0] + ' = "abc'),
    st.tuples(key_strategy).map(lambda t: t[0] + " = 'abc"),
    st.tuples(key_strategy).map(lambda t: t[0] + ' = """abc'),
    # invalid escape
    st.tuples(key_strategy).map(lambda t: t[0] + ' = "\\q"'),
    # value on next line
    st.tuples(key_strategy, value_strategy).map(lambda t: t[0] + " =\n" + t[1]),
    # newline inside inline table
    st.tuples(key_strategy, value_strategy).map(lambda t: t[0] + " = {b =\n" + t[1] + "}"),
    # duplicate key
    st.tuples(key_strategy, value_strategy).map(
        lambda t: t[0] + " = " + t[1] + "\n" + t[0] + " = " + t[1]
    ),
    # stray token
    st.sampled_from(["=", "]", "}", ",", ".", "=", "]]", "[[", "= 1", "a b"]),
    # bare unicode key
    st.tuples(value_strategy).map(lambda t: "ключ = " + t[0]),
)

# ---------------------------------------------------------------------------
# Document assembly
# ---------------------------------------------------------------------------

def _document():
    body = st.one_of(
        st.lists(line_strategy, min_size=0, max_size=8).map("\n".join),
        st.lists(line_strategy, min_size=1, max_size=6).map(lambda ls: "\r\n".join(ls)),
        st.just(""),
        st.just("# comment only"),
        st.lists(line_strategy, min_size=1, max_size=4).map(lambda ls: "\n".join(ls) + "\n"),
        malformed_strategy,
    )
    return body

strategy = _document()
```