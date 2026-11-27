Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Basic character / text strategies
# ---------------------------------------------------------------------------

_bare_key_chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"

_unquoted_key = st.text(_bare_key_chars, min_size=1, max_size=12)

# text for string bodies (no NUL raw byte ever emitted)
_basic_body_chars = (
    "abcXYZ 0123_-./:@#$%^&*()+=;,!?<>~`|{}[]'"
    "\t\r\x01\x02\x07\x0b\x0c\x1b\x7f"
    "éüñßøΩ→中文日本語"
)

_literal_body_chars = _basic_body_chars + '"'

_escape = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    st.integers(min_value=0, max_value=0x10FFFF)
    .filter(lambda c: not (0xD800 <= c <= 0xDFFF))
    .map(lambda c: "\\u%04X" % c if c <= 0xFFFF else "\\U%08X" % c),
    st.sampled_from(["\\u0000", "\\uD7FF", "\\uE000", "\\U0010FFFF", "\\u00E9"]),
)


def _basic_piece():
    return st.one_of(
        st.text(_basic_body_chars, min_size=1, max_size=8),
        _escape,
    )


_basic_string = st.lists(_basic_piece(), min_size=0, max_size=6).map(
    lambda parts: '"' + "".join(parts) + '"'
)

_literal_string = st.text(_literal_body_chars, min_size=0, max_size=12).map(
    lambda s: "'" + s + "'"
)


def _ml_piece():
    return st.one_of(
        st.text(_basic_body_chars, min_size=1, max_size=6),
        _escape,
        st.sampled_from(["\n", "\r\n", "\\\n", "\\\r\n"]),
    )


_ml_basic_string = st.lists(_ml_piece(), min_size=0, max_size=6).map(
    lambda parts: '"""' + "".join(parts) + '"""'
)

_ml_literal_body = _literal_body_chars + "\n\r"
_ml_literal_string = st.text(_ml_literal_body, min_size=0, max_size=20).map(
    lambda s: "'''" + s + "'''"
)

_string_value = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string
)

# quoted keys (basic or literal, single-line forms)
_quoted_key = st.one_of(_basic_string, _literal_string)

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda ks: ".".join(ks))

_key = st.one_of(_simple_key, _dotted_key)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_sign = st.sampled_from(["", "", "+", "-"])


def _digits_with_underscores(alphabet, min_len=1, max_len=8):
    def build(parts):
        return "".join(parts)

    return st.lists(
        st.text(alphabet, min_size=1, max_size=3),
        min_size=min_len,
        max_size=max_len,
    ).map(lambda parts: "_".join(parts))


_dec_int = st.one_of(
    st.builds(lambda s, d: s + d, _sign, st.text("0123456789", min_size=1, max_size=20)),
    st.builds(
        lambda s, d: s + d,
        _sign,
        _digits_with_underscores("0123456789", 1, 6),
    ),
    st.sampled_from(
        [
            "0",
            "007",
            "0_0",
            "9223372036854775807",
            "9223372036854775808",
            "-9223372036854775808",
            "18446744073709551616",
            "123456789012345678901234567890",
            "+0",
            "-0",
            "1_000_000",
        ]
    ),
)

_hex_int = st.builds(
    lambda body: "0x" + body,
    _digits_with_underscores("0123456789abcdefABCDEF", 1, 8),
)

_oct_int = st.builds(
    lambda body: "0o" + body,
    _digits_with_underscores("01234567", 1, 8),
)

_bin_int = st.builds(
    lambda body: "0b" + body,
    _digits_with_underscores("01", 1, 12),
)

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)


def _float_parts():
    return st.one_of(
        # standard: int . frac exp?
        st.builds(
            lambda s, i, f, e: s + i + "." + f + e,
            _sign,
            st.text("0123456789", min_size=1, max_size=10),
            st.text("0123456789", min_size=1, max_size=10),
            st.sampled_from(["", "e0", "E+5", "e-309", "e309", "e+999", "e-999"]),
        ),
        # no frac: int exp
        st.builds(
            lambda s, i, e: s + i + e,
            _sign,
            st.text("0123456789", min_size=1, max_size=10),
            st.sampled_from(["e0", "E+5", "e-309", "e309", "e+999", "e-999"]),
        ),
        # lenient forms
        st.builds(
            lambda s, i: s + i + ".",
            _sign,
            st.text("0123456789", min_size=1, max_size=10),
        ),
        st.builds(
            lambda s, f: s + "." + f,
            _sign,
            st.text("0123456789", min_size=1, max_size=10),
        ),
        st.sampled_from(
            [
                "1.",
                ".5",
                "-.5",
                "+1.",
                "1.0",
                "1e309",
                "-1e309",
                "0.0",
                "-0.0",
                "6.626e-34",
                "1_0.0_1",
                "1.0e1_0",
                "224_617.445_991_228",
            ]
        ),
    )


_float = st.one_of(
    _float_parts(),
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
)

# ---------------------------------------------------------------------------
# Booleans and dates
# ---------------------------------------------------------------------------

_boolean = st.sampled_from(["true", "false"])

_two = st.text("0123456789", min_size=2, max_size=2)
_four = st.text("0123456789", min_size=4, max_size=4)

_date = st.builds(
    lambda y, m, d: y + "-" + m + "-" + d,
    _four,
    _two,
    _two,
)

_time = st.builds(
    lambda h, mi, s, frac: h + ":" + mi + ":" + s + frac,
    _two,
    _two,
    _two,
    st.sampled_from(["", ".0", ".999", ".123456789", "." + "9" * 30]),
)

_offset = st.one_of(
    st.sampled_from(["Z", "z"]),
    st.builds(lambda s, h, m: s + h + ":" + m, st.sampled_from(["+", "-"]), _two, _two),
)

_delim = st.sampled_from(["T", "t", " "])

_offset_date_time = st.builds(
    lambda d, dl, t, o: d + dl + t + o, _date, _delim, _time, _offset
)

_local_date_time = st.builds(lambda d, dl, t: d + dl + t, _date, _delim, _time)

_local_date = _date

_local_time = _time

_date_time = st.one_of(_offset_date_time, _local_date_time, _local_date, _local_time)

# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# ---------------------------------------------------------------------------

_scalar_value = st.one_of(
    _string_value, _integer, _float, _boolean, _date_time
)

_ws_inline = st.sampled_from([" ", "  ", "\t"])


def _array_from(value):
    def build(parts):
        return "[" + parts + "]"

    inner = st.lists(
        st.builds(
            lambda v, c: v + c,
            value,
            st.sampled_from([",", ", ", " ,", ",\n", ",\n# c\n", ",\r\n"]),
        ),
        min_size=0,
        max_size=5,
    ).map(lambda items: "".join(items))

    trailing = st.sampled_from([",", ""])

    return st.builds(lambda items, t: build(items + t), inner, trailing)


def _inline_table_from(value):
    def build(pairs):
        return "{" + pairs + "}"

    def pair(v):
        return st.builds(
            lambda k, w1, w2, c: k + w1 + "=" + w2 + v + c,
            _key,
            _ws_inline,
            _ws_inline,
            st.sampled_from([",", ", ", " ,"]),
        )

    body = st.lists(pair(value), min_size=0, max_size=4).map(
        lambda items: "".join(items)
    )
    trailing = st.sampled_from(["", ","])
    return st.builds(lambda b, t: build(b + t), body, trailing)


_value = st.recursive(
    _scalar_value,
    lambda children: st.one_of(_array_from(children), _inline_table_from(children)),
    max_leaves=40,
)

# ---------------------------------------------------------------------------
# Deep nesting stress (band 1500-2048)
# ---------------------------------------------------------------------------

_deep_depth = st.integers(min_value=1500, max_value=2048)


def _deep_array(depth):
    return "[" * depth + "1" + "]" * depth


def _deep_inline(depth):
    return "a = " + "{a=" * depth + "1" + "}" * depth


_deep_nested = st.one_of(
    st.builds(_deep_array, _deep_depth),
    st.builds(_deep_inline, _deep_depth),
)

# ---------------------------------------------------------------------------
# Document assembly
# ---------------------------------------------------------------------------

_comment_text = st.text(
    _basic_body_chars + "\x00".replace("\x00", ""),
    min_size=0,
    max_size=20,
)


def _comment():
    return st.builds(lambda t: "#" + t, _comment_text)


_eol = st.sampled_from(["\n", "\n", "\r\n"])


def _key_value_line(k, v, c, e):
    return k + " = " + v + c + e


_key_value = st.builds(
    _key_value_line,
    _key,
    _value,
    st.one_of(st.just(""), st.builds(lambda t: " #" + t, _comment_text)),
    _eol,
)

_table_header = st.builds(
    lambda k, c, e: "[" + k + "]" + c + e,
    _key,
    st.one_of(st.just(""), st.builds(lambda t: " #" + t, _comment_text)),
    _eol,
)

_array_table_header = st.builds(
    lambda k, c, e: "[[" + k + "]]" + c + e,
    _key,
    st.one_of(st.just(""), st.builds(lambda t: " #" + t, _comment_text)),
    _eol,
)

_comment_line = st.builds(lambda c, e: c + e, _comment(), _eol)

_blank_line = st.builds(lambda e: e, _eol)

_entry = st.one_of(
    _key_value,
    _table_header,
    _array_table_header,
    _comment_line,
    _blank_line,
)


def _document(entries):
    return "".join(entries)


_document = st.lists(_entry, min_size=0, max_size=8).map(_document)

# ---------------------------------------------------------------------------
# Malformed / near-valid inputs
# ---------------------------------------------------------------------------

_malformed = st.one_of(
    # missing closing delimiter
    st.builds(lambda v: "a = [" + v, _value),
    st.builds(lambda v: "a = {" + v, _value),
    st.builds(lambda k: "[" + k, _key),
    st.builds(lambda k: "[[" + k + "]", _key),
    # doubled delimiters
    st.builds(lambda v: "a = [[" + v + "]", _value),
    st.builds(lambda v: "a = {{" + v + "}", _value),
    st.builds(lambda k: "[[" + k + "]", _key),
    # unterminated strings
    st.builds(lambda s: 'a = "' + s, st.text(_basic_body_chars, max_size=10)),
    st.builds(lambda s: "a = '" + s, st.text(_literal_body_chars, max_size=10)),
    st.builds(lambda s: 'a = """' + s, st.text(_basic_body_chars, max_size=10)),
    st.builds(lambda s: "a = '''" + s, st.text(_ml_literal_body, max_size=10)),
    # stray tokens
    st.sampled_from(
        [
            "a = = 1\n",
            "a 1\n",
            "= 1\n",
            "a = \n",
            "a =\n1\n",
            "a = 1 b = 2\n",
            "]\n",
            "}\n",
            "a = 1,\n",
            "a = {b = 1\n",
            "a = [1 2]\n",
            "a = {b = 1 c = 2}\n",
            "a = 1 # comment\n= 2\n",
            "a = \"\\q\"\n",
            "a = 1\n\n[b]\n[b]\n",
            "a = 1\na = 2\n",
            "[[a]]\n[a]\n",
            "a.b = 1\na.b = 2\n",
            "a = {b = 1\nc = 2}\n",
            "a = 1\nb\n",
            "a = tru\n",
            "a = 1e\n",
            "a = 0x\n",
            "a = 1979-13-45\n",
            "a = 1_000_\n",
            "a = _1\n",
            "a = 1__0\n",
            "a = +-1\n",
            "a = 1.2.3\n",
            "a = \"x\"y\n",
            "a = [1,,2]\n",
            "a = {,}\n",
            "a = {b = 1,,}\n",
            "a = 1\r",
            "a = 1\rb = 2\n",
            "a = \"\\u12\"\n",
            "a = \"\\U0011FFFF\"\n",
            "a = 1\n[b\n",
            "a = 1\n[]\n",
            "a = 1\n[[]]\n",
            "a = 1\n[[b]\n",
        ]
    ),
    # non-ASCII bare key (rejected)
    st.builds(lambda k: k + " = 1\n", st.text("éüñΩ中", min_size=1, max_size=4)),
    # newline inside inline table
    st.builds(lambda v: "a = {b = " + v + "\nc = 1}\n", _value),
)

# ---------------------------------------------------------------------------
# Root strategy: complete documents plus targeted edge cases
# ---------------------------------------------------------------------------

_edge_documents = st.sampled_from(
    [
        "",
        "\n",
        "\r\n",
        "# just a comment",
        "# comment\n",
        "[t]\n",
        "[[a]]\n",
        "[[a]]\n[[a]]\n",
        '"" = 1\n',
        "a = {}\n",
        "a = []\n",
        "a = {b = 1,}\n",
        "a = [1,2,3,]\n",
        "a = [\n 1,\n # c\n 2,\n]\n",
        "a = 007\n",
        "a = 1.\n",
        "a = .5\n",
        "a = 1e309\n",
        "a = 1979-02-30\n",
        "a = 1979-05-27 07:32:00Z\n",
        "a = 1979-05-27T07:32:00.999999-07:00\n",
        "a = 07:32:00\n",
        "a = 1979-05-27\n",
        "a = \"x\x01y\"\n",
        "a = \"\\u0000\"\n",
        "a = \"é中→\"\n",
        "a = '''\nml\n'''\n",
        'a = """\nml\n"""\n',
        "a = true\nb = false\n",
        "a = inf\nb = -inf\nc = nan\n",
        "a = 0xDEAD_BEEF\nb = 0o755\nc = 0b1010\n",
        "a = 9223372036854775808\n",
        "a.b.c = 1\n",
        "[a.b.c]\nx = 1\n",
        "[a]\n[a.b]\n[a.b.c]\n",
        "a = 1",
        "a = 1 # c\n# c2\n",
        "\t a = 1\n",
        "a = 1\r\nb = 2\r\n",
        "a = {b = {c = {d = 1}}}\n",
        "a = [[[[1]]]]\n",
        "a = [{b = [1, {c = 2}]}]\n",
    ]
)


def _wrap_deep(s):
    if s.startswith("a = "):
        return s + "\n"
    return "a = " + s + "\n"


_full = st.one_of(
    _document,
    _edge_documents,
    _malformed,
    _deep_nested.map(_wrap_deep),
)

# ensure str, never containing raw NUL
strategy = _full.map(lambda s: s.replace("\x00", "") if "\x00" in s else s)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **fix_generator_error** — TypeError: can only concatenate str (not "LimitedStrategy") to str.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.