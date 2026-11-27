```python
from hypothesis import strategies as st
import json

# ---------- primitive fragments ----------

# Safe string characters (no quote, no backslash, no raw control) plus some
# deliberately raw control / NUL bytes that the target accepts inside strings.
_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\',
)
_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x07", "\x08", "\x09", "\x0a", "\x0b", "\x0c",
     "\x0d", "\x1f", "\x7f", "\x00"]
)

_escape = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

# \uXXXX escapes: normal, surrogate-range, and lone-surrogate (rejected) cases.
_unicode_escape = st.one_of(
    _hex4.map(lambda h: "\\u" + h),
    # high surrogate followed by low surrogate (valid pair)
    st.tuples(
        st.integers(min_value=0xD800, max_value=0xDBFF),
        st.integers(min_value=0xDC00, max_value=0xDFFF),
    ).map(lambda t: "\\u%04x\\u%04x" % t),
    # lone surrogates (rejected by target)
    st.integers(min_value=0xD800, max_value=0xDFFF).map(lambda n: "\\u%04x" % n),
    st.sampled_from(["\\u0000", "\\uFFFF", "\\u00e9", "\\uD83D\\uDE00"]),
)

_string_char = st.one_of(_safe_chars, _raw_control, _escape, _unicode_escape)

_string_body = st.lists(_string_char, max_size=20).map("".join)

# A proper quoted string.
_json_string = _string_body.map(lambda body: '"' + body + '"')

# Malformed / unterminated string variants.
_bad_string = st.one_of(
    _json_string,
    _string_body.map(lambda b: '"' + b),            # unterminated
    _string_body.map(lambda b: "'" + b + "'"),      # single quotes
    _string_body.map(lambda b: b),                  # unquoted
    _string_body.map(lambda b: '"' + b + "\\"),     # dangling backslash
)

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=0, max_value=10**6).map(lambda n: "0" + str(n)),  # leading zero
    st.sampled_from(["0x10", "0XFF", "0xdeadBEEF"]),                         # hex
)

_frac_part = st.one_of(
    st.just(""),
    st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n)),
    st.just("."),  # trailing dot
)

_exp_part = st.one_of(
    st.just(""),
    st.integers(min_value=-400, max_value=400).map(lambda n: "e" + str(n)),
    st.integers(min_value=-400, max_value=400).map(lambda n: "E+" + str(abs(n))),
    st.sampled_from(["e309", "e-309", "e9999", "E+308", "e01", "E-0"]),
)

_sign = st.sampled_from(["", "-"])

_number = st.tuples(_sign, _int_part, _frac_part, _exp_part).map(
    lambda t: t[0] + t[1] + t[2] + t[3]
)

# Malformed numbers the target rejects.
_bad_number = st.sampled_from(
    ["-", "+1", ".5", "-.5", "1e", "1e+", "--1", "1..2", "NaN", "Infinity",
     "-Infinity", "0x", "1.2.3", "+", "e5"]
)

# ---------- recursive value / obj / arr ----------

_json_value = st.recursive(
    st.one_of(
        _json_string,
        _number,
        st.sampled_from(["true", "false", "null"]),
        _bad_string,
        _bad_number,
    ),
    lambda children: st.one_of(
        _obj(children),
        _arr(children),
    ),
    max_leaves=30,
)


def _obj(children):
    key = _json_string
    pair = st.tuples(key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2])
    pairs = st.lists(pair, max_size=5).map(lambda ps: ",".join(ps))
    return st.tuples(st.just("{"), pairs, st.just("}")).map("".join)


def _arr(children):
    elems = st.lists(children, max_size=5).map(lambda xs: ",".join(xs))
    return st.tuples(st.just("["), elems, st.just("]")).map("".join)


# ---------- near-valid malformed structures ----------

_malformed = st.one_of(
    # double commas
    st.tuples(st.just("["), _json_value, st.just(",,"), _json_value, st.just("]")).map("".join),
    st.tuples(st.just("{"), _json_string, st.just(":"), _json_value, st.just(",,"),
              _json_string, st.just(":"), _json_value, st.just("}")).map("".join),
    # trailing commas (rejected)
    st.tuples(st.just("["), _json_value, st.just(",]")).map("".join),
    st.tuples(st.just("{"), _json_string, st.just(":"), _json_value, st.just(",}")).map("".join),
    # missing colon
    st.tuples(st.just("{"), _json_string, _json_value, st.just("}")).map("".join),
    # unterminated containers
    st.tuples(st.just("["), _json_value).map("".join),
    st.tuples(st.just("{"), _json_string, st.just(":"), _json_value).map("".join),
    # empty-ish / bare
    st.sampled_from(["", " ", "\n", "{", "}", "[", "]", ":", ",", "{}", "[]"]),
)

# ---------- depth around the 1000-level limit ----------

def _nested(depth, opener, closer):
    return opener * depth + closer * depth

_depth = st.one_of(
    st.integers(min_value=0, max_value=50),
    st.sampled_from([990, 999, 1000, 1001, 1002, 1010]),
)

_deep = st.tuples(
    _depth,
    st.sampled_from([("[", "]"), ("{", "}")]),
).map(lambda t: _nested(t[0], t[1][0], t[1][1]))

_deep_with_value = st.tuples(
    _depth,
    st.sampled_from([("[", "]"), ("{", "}")]),
    _json_value,
).map(lambda t: t[1][0] * t[0] + t[2] + t[1][1] * t[0])

# ---------- top-level assembly ----------

_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

_bom = st.sampled_from(["", "\ufeff"])

# Trailing content after a complete value (accepted by target).
_trailing = st.one_of(
    st.just(""),
    st.sampled_from(["abc", " 1 2", "\x00", " junk", "\n{}", "x"]),
)

_top_value = st.one_of(
    _json_value,
    _malformed,
    _deep,
    _deep_with_value,
    _bad_number,
)

strategy = st.tuples(_bom, _ws, _top_value, _ws, _trailing).map(
    lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
)
```