```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Character / text building blocks
# ---------------------------------------------------------------------------

# Printable-ish ASCII plus space, tab. Avoid raw NUL (harness skips). Raw
# control chars are allowed by the parser but keep them modest.
_ascii_printable = st.characters(min_codepoint=0x20, max_codepoint=0x7E)
_ascii_safe = st.characters(
    whitelist_categories=("Lu", "Ll", "Nd", "Pc", "Pd", "Po", "Zs"),
    min_codepoint=0x20,
    max_codepoint=0x7E,
)
_non_ascii = st.characters(min_codepoint=0x80, max_codepoint=0x2FFF)
_raw_control = st.sampled_from(["\t", "\r", "\x01", "\x02", "\x7f", "\x1f"])

_text_char = st.one_of(_ascii_printable, _non_ascii, _raw_control)

# A safe bare-key-ish char set
_bare_char = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
)

# ---------------------------------------------------------------------------
# Escapes
# ---------------------------------------------------------------------------

_simple_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)


def _u_escape():
    return st.builds(lambda h: "\\u" + h, _hex4)


def _U_escape():
    return st.builds(lambda h: "\\U" + h, _hex8)


_unicode_escapes = st.one_of(_u_escape(), _U_escape())

_escape = st.one_of(_simple_escapes, _unicode_escapes)

# A "bad" escape to intentionally produce malformed strings occasionally.
_bad_escape = st.builds(lambda c: "\\" + c, st.sampled_from("qzyxwvp"))


# ---------------------------------------------------------------------------
# Strings (all four quoting forms)
# ---------------------------------------------------------------------------

def _basic_string_body_char():
    # not a quote, not backslash, not newline (raw control ok per parser)
    return st.one_of(
        st.characters(min_codepoint=0x01, max_codepoint=0x7E).filter(
            lambda c: c not in '"\\' and c != "\n"
        ),
        _non_ascii,
    )


_basic_body_piece = st.one_of(_basic_string_body_char(), _escape)


def _basic_string():
    body = st.lists(_basic_body_piece, max_size=12).map("".join)
    return st.builds(lambda b: '"' + b + '"', body)


def _literal_string_body_char():
    return st.one_of(
        st.characters(min_codepoint=0x01, max_codepoint=0x7E).filter(
            lambda c: c not in "'\n"
        ),
        _non_ascii,
    )


def _literal_string():
    body = st.lists(_literal_string_body_char(), max_size=12).map("".join)
    return st.builds(lambda b: "'" + b + "'", body)


_ml_basic_piece = st.one_of(
    st.characters(min_codepoint=0x01, max_codepoint=0x7E).filter(
        lambda c: c not in '"\\'
    ),
    _escape,
    st.sampled_from(['\\\n', '\\\r\n']),
    _non_ascii,
)


def _ml_basic_string():
    body = st.lists(_ml_basic_piece, max_size=10).map("".join)
    return st.builds(lambda b: '"""' + b + '"""', body)


_ml_literal_piece = st.one_of(
    st.characters(min_codepoint=0x01, max_codepoint=0x7E),
    _non_ascii,
    st.just("\n"),
)


def _ml_literal_string():
    body = st.lists(_ml_literal_piece, max_size=10).map("".join)
    return st.builds(lambda b: "'''" + b + "'''", body)


_string = st.one_of(
    _basic_string(),
    _literal_string(),
    _ml_basic_string(),
    _ml_literal_string(),
)

# Malformed string variants (unterminated, bad escapes)
_bad_string = st.one_of(
    st.builds(lambda b: '"' + b, st.text(_ascii_safe, max_size=8)),
    st.builds(lambda b: "'" + b, st.text(_ascii_safe, max_size=8)),
    st.builds(
        lambda esc, b: '"' + esc + b + '"',
        _bad_escape,
        st.text(_ascii_safe, max_size=6),
    ),
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_dec_digit = st.sampled_from("0123456789")


def _underscored_digits(alphabet, min_len=1, max_len=8):
    # produce digit groups optionally separated by single underscores
    return st.builds(
        lambda n, ds: ds[0] + "".join(
            ("_" if (i % 2 == 0) else "") + ds[i] for i in range(1, n)
        ),
        st.integers(min_value=min_len, max_value=max_len),
        st.lists(st.sampled_from(alphabet), min_size=max_len, max_size=max_len),
    )


def _dec_int():
    sign = st.sampled_from(["", "+", "-"])
    digits = st.one_of(
        st.text(_dec_digit, min_size=1, max_size=20),
        _underscored_digits("0123456789", 2, 8),
        # leading zeros (accepted by parser)
        st.builds(lambda n: "0" * n + "7", st.integers(min_value=1, max_value=5)),
        # extreme magnitudes
        st.just("9" * 30),
        st.just("1" + "0" * 40),
    )
    return st.builds(lambda s, d: s + d, sign, digits)


def _hex_int():
    return st.builds(
        lambda body: "0x" + body,
        st.one_of(
            st.text("0123456789abcdefABCDEF", min_size=1, max_size=16),
            _underscored_digits("0123456789abcdef", 2, 8),
            st.just("F" * 20),
        ),
    )


def _oct_int():
    return st.builds(
        lambda body: "0o" + body,
        st.one_of(
            st.text("01234567", min_size=1, max_size=16),
            _underscored_digits("01234567", 2, 8),
        ),
    )


def _bin_int():
    return st.builds(
        lambda body: "0b" + body,
        st.one_of(
            st.text("01", min_size=1, max_size=16),
            _underscored_digits("01", 2, 8),
        ),
    )


_integer = st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())


def _float():
    sign = st.sampled_from(["", "+", "-"])
    mantissa = st.one_of(
        st.text(_dec_digit, min_size=1, max_size=10),
        st.just("0"),
    )
    frac = st.one_of(
        st.text(_dec_digit, min_size=1, max_size=10),
        st.just(""),  # allows 1.  (accepted)
    )
    exp = st.one_of(
        st.builds(lambda s, d: s + d, st.sampled_from(["e", "E", "e+", "e-", "E+", "E-"]),
                  st.text(_dec_digit, min_size=1, max_size=4)),
        st.just("e309"),
        st.just("e-400"),
        st.just(""),
    )
    dot = st.sampled_from([".", ""])
    # ensure at least one of frac/exp makes it a float when dot empty
    return st.builds(
        lambda s, m, d, f, e: s + m + d + f + e,
        sign, mantissa, dot, frac, exp,
    ).filter(lambda x: "." in x or "e" in x or "E" in x)


_inf_nan = st.sampled_from(
    ["inf", "+inf", "-inf", "nan", "+nan", "-nan"]
)

_floating_point = st.one_of(_float(), _inf_nan)

# ---------------------------------------------------------------------------
# Booleans & date-times
# ---------------------------------------------------------------------------

_boolean = st.sampled_from(["true", "false"])

_d2 = st.text(_dec_digit, min_size=2, max_size=2)
_d4 = st.text(_dec_digit, min_size=4, max_size=4)


def _full_date():
    return st.builds(
        lambda y, m, d: y + "-" + m + "-" + d, _d4, _d2, _d2
    )


def _partial_time():
    secfrac = st.one_of(
        st.just(""),
        st.builds(lambda f: "." + f, st.text(_dec_digit, min_size=1, max_size=6)),
    )
    return st.builds(
        lambda h, mi, s, f: h + ":" + mi + ":" + s + f, _d2, _d2, _d2, secfrac
    )


def _offset():
    return st.one_of(
        st.just("Z"),
        st.builds(
            lambda s, h, m: s + h + ":" + m,
            st.sampled_from(["+", "-"]),
            _d2,
            _d2,
        ),
    )


_delim = st.sampled_from(["T", "t", " "])

_date_time = st.one_of(
    st.builds(lambda d, dl, t, o: d + dl + t + o, _full_date(), _delim, _partial_time(), _offset()),
    st.builds(lambda d, dl, t: d + dl + t, _full_date(), _delim, _partial_time()),
    _full_date(),
    _partial_time(),
)

# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

_unquoted_key = st.builds(
    lambda s: s,
    st.text(_bare_char, min_size=1, max_size=10),
)

_quoted_key = st.one_of(_basic_string(), _literal_string())

_simple_key = st.one_of(_unquoted_key, _quoted_key)


def _dotted_key():
    return st.builds(
        lambda parts: ".".join(parts),
        st.lists(_simple_key, min_size=2, max_size=4),
    )


_key = st.one_of(_simple_key, _dotted_key())

# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# ---------------------------------------------------------------------------

# Depth band: concentrate interesting depth in 1500-2048 for arrays.
# But per-value random depth is exponential in output size; instead we
# generate shallow grammar recursion generally, and separately emit a few
# deep-array documents via a dedicated constructor.

_ws = st.sampled_from([" ", "\t", "  "])
_comment_text = st.text(
    st.characters(min_codepoint=0x01, max_codepoint=0x7E).filter(lambda c: c != "\n"),
    max_size=20,
)
_comment = st.builds(lambda t: "#" + t, _comment_text)


def _scalar_value():
    return st.one_of(
        _string,
        _integer,
        _floating_point,
        _boolean,
        _date_time,
    )


# Recursive value strategy
_value = st.recursive(
    _scalar_value(),
    lambda children: st.one_of(
        _array(children),
        _inline_table(children),
    ),
    max_leaves=20,
)


def _array(child):
    # array with optional comments/newlines, trailing comma allowed
    sep = st.one_of(
        st.just(", "),
        st.just(","),
        st.builds(lambda nl, c: "," + nl + c, st.sampled_from(["\n", "\r\n"]), _comment),
    )
    def build(items):
        inner = ""
        for i, it in enumerate(items):
            inner += it
            if i != len(items) - 1:
                inner += ", "
        if items:
            inner += ","
        return "[" + inner + "]"
    return st.builds(build, st.lists(child, max_size=4))


def _inline_table(child):
    def build(pairs):
        inner = ", ".join(pairs)
        return "{" + inner + "}"
    pair = st.builds(
        lambda k, v: k + " = " + v,
        _simple_key,
        child,
    )
    return st.builds(build, st.lists(pair, max_size=4))


# ---------------------------------------------------------------------------
# Key-value lines, tables, documents
# ---------------------------------------------------------------------------

_kv_line = st.builds(
    lambda k, v, c: k + " = " + v + c,
    _key,
    _value,
    st.one_of(st.just(""), st.builds(lambda c: " " + c, _comment)),
)

_standard_table = st.builds(
    lambda k, c: "[" + k + "]" + c,
    _key,
    st.one_of(st.just(""), st.builds(lambda c: " " + c, _comment)),
)

_array_table = st.builds(
    lambda k, c: "[[" + k + "]]" + c,
    _key,
    st.one_of(st.just(""), st.builds(lambda c: " " + c, _comment)),
)

_line = st.one_of(_kv_line, _standard_table, _array_table, _comment, st.just(""))


def _document():
    return st.builds(
        lambda lines: "\n".join(lines),
        st.lists(_line, max_size=8),
    )


# ---------------------------------------------------------------------------
# Malformed / near-valid inputs
# ---------------------------------------------------------------------------

def _malformed():
    return st.one_of(
        # missing closing bracket
        st.builds(lambda k: "[" + k, _unquoted_key),
        # doubled delimiter
        st.builds(lambda k: "[[" + k + "]", _unquoted_key),
        # stray token
        st.sampled_from(["]", "}", "=", "[[", "]]", "{{", ",", "a = ", "= 1"]),
        # unterminated string value
        _bad_string,
        # value on next line
        st.builds(lambda k: k + " =\n1", _unquoted_key),
        # invalid escape
        st.builds(lambda k: k + ' = "\\q"', _unquoted_key),
        # bare non-ascii key (rejected)
        st.builds(lambda k: k + " = 1", st.text(_non_ascii, min_size=1, max_size=4)),
        # newline inside inline table (rejected)
        st.just("a = {b = 1,\nc = 2}"),
        # duplicate keys
        st.builds(lambda k: k + " = 1\n" + k + " = 2", _unquoted_key),
    )


# ---------------------------------------------------------------------------
# Deep-array documents (depth in 1500-2048 band)
# ---------------------------------------------------------------------------

def _deep_array_doc(depth):
    # a = [[[...]]] with given depth, empty innermost
    inner = "[" * depth + "]" * depth
    return "a = " + inner


_deep_array = st.builds(
    _deep_array_doc,
    st.integers(min_value=1500, max_value=2048),
)


# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

strategy = st.one_of(
    _document(),
    _malformed(),
    _deep_array,
    # empty document
    st.just(""),
    # comment-only document
    st.builds(lambda c: c, _comment),
    # no trailing newline variants are naturally covered by _document
    # CRLF document
    st.builds(lambda lines: "\r\n".join(lines), st.lists(_line, max_size=5)),
    # empty table / empty array of tables
    st.sampled_from(["[t]", "[[a]]", "a = []", "a = {}", '"" = 1']),
)
```