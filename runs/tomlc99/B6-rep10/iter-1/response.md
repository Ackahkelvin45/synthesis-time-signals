```python
import json
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Small building blocks.  Everything ends up as `str` before it is joined.
# ---------------------------------------------------------------------------

# Characters that are safe inside unquoted keys (ASCII only; non-ASCII bare
# keys are rejected by the target parser, so we only use them quoted).
_unquoted_key_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"

# A conservative set of interesting raw characters for string bodies.  We avoid
# a raw NUL byte everywhere (harness skips NUL-terminated input); "\u0000" as
# an *escape* is fine and is generated separately.
_raw_ascii = st.characters(
    min_codepoint=0x20,
    max_codepoint=0x7E,
)
_raw_control = st.sampled_from(["\t", "\x01", "\x07", "\x0b", "\x0c", "\x1b", "\x7f"])
_raw_nonascii = st.characters(
    min_codepoint=0xA0,
    max_codepoint=0x10FFFF,
    blacklist_categories=("Cs",),  # no surrogates
)
_raw_any = st.one_of(_raw_ascii, _raw_control, _raw_nonascii)

# Escape sequences allowed inside basic strings.
_escape_simple = st.sampled_from(['\\"', "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t"])
_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)
_escape_unicode = _hex4.map(lambda h: "\\u" + h)
_escape_exunicode = _hex8.map(lambda h: "\\U" + h)
_escape = st.one_of(_escape_simple, _escape_unicode, _escape_exunicode)

# A body piece for a basic string: either a raw char (not " \ or newline) or
# an escape.  We must exclude the raw quote, backslash and newline characters.
_basic_body_char = st.characters(
    min_codepoint=0x00,
    max_codepoint=0x10FFFF,
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\n\r',
)
_basic_body_piece = st.one_of(_basic_body_char, _escape)

# Body piece for literal strings: anything except a single quote and newline.
_literal_body_char = st.characters(
    min_codepoint=0x00,
    max_codepoint=0x10FFFF,
    blacklist_categories=("Cs",),
    blacklist_characters="'\n\r",
)

# Multiline bodies: allow newlines but not the closing triple-quote run.
_ml_basic_char = st.characters(
    min_codepoint=0x00,
    max_codepoint=0x10FFFF,
    blacklist_categories=("Cs",),
    blacklist_characters='\\',
)
_ml_basic_piece = st.one_of(_ml_basic_char, _escape)

_ml_literal_char = st.characters(
    min_codepoint=0x00,
    max_codepoint=0x10FFFF,
    blacklist_categories=("Cs",),
    blacklist_characters="'",
)


def _basic_string():
    return st.lists(_basic_body_piece, max_size=12).map(lambda p: '"' + "".join(p) + '"')


def _literal_string():
    return st.lists(_literal_body_char, max_size=12).map(lambda p: "'" + "".join(p) + "'")


def _ml_basic_string():
    return st.lists(_ml_basic_piece, max_size=16).map(
        lambda p: '"""' + "".join(p) + '"""'
    )


def _ml_literal_string():
    return st.lists(_ml_literal_char, max_size=16).map(
        lambda p: "'''" + "".join(p) + "'''"
    )


# ---------------------------------------------------------------------------
# Scalars: integers, floats, booleans, date-times.
# ---------------------------------------------------------------------------

_digit = st.integers(min_value=0, max_value=9).map(str)
_digit19 = st.integers(min_value=1, max_value=9).map(str)
_hexd = st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=1)
_octd = st.sampled_from("01234567")
_bind = st.sampled_from("01")


def _decimal_int():
    # Optional sign, possible leading zeros (accepted by target), underscores
    # between digits, and extremes in magnitude.
    sign = st.sampled_from(["", "+", "-"])
    body = st.one_of(
        st.lists(_digit, min_size=1, max_size=25).map("".join),
        st.lists(_digit, min_size=1, max_size=6).map("".join),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])


def _hex_int():
    body = st.lists(_hexd, min_size=1, max_size=20).map("".join)
    return body.map(lambda b: "0x" + b)


def _oct_int():
    body = st.lists(_octd, min_size=1, max_size=20).map("".join)
    return body.map(lambda b: "0o" + b)


def _bin_int():
    body = st.lists(_bind, min_size=1, max_size=20).map("".join)
    return body.map(lambda b: "0b" + b)


def _underscored_digits(alphabet, min_len, max_len):
    def build(parts):
        return "".join(parts)

    pieces = st.lists(
        st.text(alphabet=alphabet, min_size=1, max_size=3), min_size=1, max_size=max_len
    )
    return pieces.map(lambda ps: "_".join(ps))


def _integer():
    return st.one_of(_decimal_int(), _hex_int(), _oct_int(), _bin_int())


def _float():
    sign = st.sampled_from(["", "+", "-"])
    # Special values.
    special = st.sampled_from(["inf", "nan"]).map(lambda s: s)
    special_signed = st.tuples(sign, special).map(lambda t: t[0] + t[1])

    int_part = st.one_of(
        st.lists(_digit, min_size=1, max_size=8).map("".join),
        st.just(""),  # allow ".5" style
    )
    frac_part = st.lists(_digit, min_size=1, max_size=8).map("".join)
    exp_sign = st.sampled_from(["", "+", "-"])
    exp_digits = st.lists(_digit, min_size=1, max_size=4).map("".join)
    exp = st.tuples(exp_sign, exp_digits).map(lambda t: t[0] + t[1])

    # 1.5, 1.5e10, 1e10, 1., .5, .5e-3
    frac_only = st.tuples(int_part, frac_part).map(lambda t: t[0] + "." + t[1])
    with_exp = st.tuples(int_part, st.one_of(st.just("."), st.just("")), frac_part, exp).map(
        lambda t: t[0] + t[1] + t[2] + "e" + t[3]
    )
    int_exp = st.tuples(int_part, exp).map(lambda t: (t[0] or "0") + "e" + t[1])
    plain = st.tuples(int_part, frac_part).map(lambda t: (t[0] or "0") + "." + t[1])

    finite = st.one_of(frac_only, with_exp, int_exp, plain)
    signed_finite = st.tuples(sign, finite).map(lambda t: t[0] + t[1])
    return st.one_of(special_signed, signed_finite)


def _bool():
    return st.sampled_from(["true", "false"])


def _two_digits(lo=0, hi=99):
    return st.integers(min_value=lo, max_value=hi).map(lambda n: f"{n:02d}")


def _date():
    year = st.integers(min_value=0, max_value=9999).map(lambda n: f"{n:04d}")
    month = _two_digits(0, 99)
    day = _two_digits(0, 99)
    return st.tuples(year, month, day).map(lambda t: f"{t[0]}-{t[1]}-{t[2]}")


def _time_partial():
    hh = _two_digits(0, 99)
    mm = _two_digits(0, 99)
    ss = _two_digits(0, 99)
    frac = st.one_of(
        st.just(""),
        st.lists(_digit, min_size=1, max_size=9).map(lambda d: "." + "".join(d)),
    )
    return st.tuples(hh, mm, ss, frac).map(lambda t: f"{t[0]}:{t[1]}:{t[2]}{t[3]}")


def _offset():
    return st.one_of(
        st.just("Z"),
        st.tuples(
            st.sampled_from(["+", "-"]), _two_digits(0, 99), _two_digits(0, 99)
        ).map(lambda t: f"{t[0]}{t[1]}:{t[2]}"),
    )


def _delim():
    return st.sampled_from(["T", "t", " "])


def _datetime():
    date = _date()
    time = _time_partial()
    delim = _delim()
    offset = _offset()
    offset_dt = st.tuples(date, delim, time, offset).map(
        lambda t: f"{t[0]}{t[1]}{t[2]}{t[3]}"
    )
    local_dt = st.tuples(date, delim, time).map(lambda t: f"{t[0]}{t[1]}{t[2]}")
    local_time = time
    return st.one_of(offset_dt, local_dt, date, local_time)


# ---------------------------------------------------------------------------
# Keys.
# ---------------------------------------------------------------------------

def _unquoted_key():
    return st.text(alphabet=_unquoted_key_chars, min_size=1, max_size=12)


def _quoted_key():
    return st.one_of(_basic_string(), _literal_string())


def _simple_key():
    return st.one_of(_unquoted_key(), _quoted_key())


def _dotted_key():
    def join(parts):
        return ".".join(parts)

    return st.lists(_simple_key(), min_size=2, max_size=4).map(join)


def _key():
    return st.one_of(_simple_key(), _dotted_key())


# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables.
# ---------------------------------------------------------------------------

def _string():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )


def _scalar_value():
    return st.one_of(
        _string(),
        _integer(),
        _float(),
        _bool(),
        _datetime(),
    )


# Depth band: concentrate interesting depth around 1..6 but occasionally push
# far deeper (up to ~2000) to exercise the recursion band the parser supports.
def _depth_strategy():
    return st.one_of(
        st.integers(min_value=1, max_value=6),
        st.integers(min_value=7, max_value=64),
        st.integers(min_value=1500, max_value=2048),
    )


def _ws():
    return st.text(alphabet=" \t", max_size=3)


def _comment_text():
    # Comments may contain raw control chars per target; avoid newline.
    return st.text(
        alphabet=st.characters(
            min_codepoint=0x00,
            max_codepoint=0x10FFFF,
            blacklist_categories=("Cs",),
            blacklist_characters="\n\r",
        ),
        max_size=20,
    )


def _comment():
    return _comment_text().map(lambda c: "#" + c)


def _array_element(value_strategy):
    return value_strategy


def _make_array(value_strategy, depth):
    """Build an array whose elements are `value_strategy`; arrays nest via
    value_strategy itself (which is recursive)."""
    def build(elems, trailing, inner_ws, comments):
        body = ""
        if elems:
            body = ("," + inner_ws).join(elems)
            if trailing:
                body += ","
        if comments:
            body = body + inner_ws + "#" + comments
        return "[" + inner_ws + body + inner_ws + "]"

    elems = st.lists(value_strategy, max_size=4)
    trailing = st.booleans()
    inner_ws = st.text(alphabet=" \t\n\r", max_size=4)
    comments = st.one_of(st.just(""), _comment_text())
    return st.tuples(elems, trailing, inner_ws, comments).map(
        lambda t: build(t[0], t[1], t[2], t[3])
    )


def _make_inline_table(value_strategy):
    def build(pairs, trailing, inner_ws):
        if not pairs:
            return "{" + inner_ws + "}"
        body = ("," + inner_ws).join(pairs)
        if trailing:
            body += ","
        return "{" + inner_ws + body + inner_ws + "}"

    pair = st.tuples(_key(), value_strategy).map(lambda t: t[0] + "=" + t[1])
    pairs = st.lists(pair, max_size=4)
    trailing = st.booleans()
    inner_ws = st.text(alphabet=" \t", max_size=3)
    return st.tuples(pairs, trailing, inner_ws).map(
        lambda t: build(t[0], t[1], t[2])
    )


def _value():
    """Recursive TOML value: scalars, arrays, inline tables."""
    return st.recursive(
        _scalar_value(),
        lambda children: st.one_of(
            _make_array(children),
            _make_inline_table(children),
        ),
        max_leaves=12,
    )


# ---------------------------------------------------------------------------
# Document structure: key/value lines and tables.
# ---------------------------------------------------------------------------

def _key_value_line(value_strategy):
    def build(key, ws1, ws2, val, comment):
        line = key + ws1 + "=" + ws2 + val
        if comment:
            line += " " + comment
        return line

    return st.tuples(
        _key(),
        _ws(),
        _ws(),
        value_strategy,
        st.one_of(st.just(""), _comment()),
    ).map(lambda t: build(t[0], t[1], t[2], t[3], t[4]))


def _table_header():
    def build(kind, ws1, ws2, key):
        if kind == "std":
            return "[" + ws1 + key + ws2 + "]"
        return "[[" + ws1 + key + ws2 + "]]"

    return st.tuples(
        st.sampled_from(["std", "array"]),
        _ws(),
        _ws(),
        _key(),
    ).map(lambda t: build(t[0], t[1], t[2], t[3]))


def _line():
    """A single document line: comment, table header, or key/value."""
    return st.one_of(
        _comment(),
        _table_header(),
        _key_value_line(_value()),
        st.just(""),
    )


def _newline():
    return st.sampled_from(["\n", "\r\n"])


def _document():
    def build(lines, nl, trailing_nl):
        out = nl.join(lines)
        if trailing_nl and lines:
            out += nl
        return out

    lines = st.lists(_line(), min_size=0, max_size=8)
    return st.tuples(lines, _newline(), st.booleans()).map(
        lambda t: build(t[0], t[1], t[2])
    )


# ---------------------------------------------------------------------------
# Near-valid-but-malformed mutants: exactly one missing/doubled delimiter,
# unterminated string, or a stray token appended.
# ---------------------------------------------------------------------------

def _malformed():
    base = _document()

    def mutate(doc):
        # Deterministically pick a mutation based on content hash so that
        # Hypothesis shrinking still works reasonably.
        h = (sum(ord(c) for c in doc) + len(doc)) % 7
        if h == 0:
            return doc + "]"
        if h == 1:
            return doc + "}"
        if h == 2:
            return doc + ' "unterminated'
        if h == 3:
            return doc + " ="
        if h == 4:
            # doubled delimiter
            return doc + "]]"
        if h == 5:
            return doc + '"""'
        # stray token
        return doc + " stray"

    return base.map(mutate)


# ---------------------------------------------------------------------------
# Top-level strategy.
# ---------------------------------------------------------------------------

def _empty_or_comment_only():
    return st.one_of(
        st.just(""),
        st.just("\n"),
        st.just("\r\n"),
        _comment(),
        _comment().map(lambda c: c + "\n"),
    )


def _deep_nesting_case():
    # A single deeply nested array (or inline table chain) in the 1500-2048 band.
    def build(depth, kind):
        if kind == "array":
            return "a = " + "[" * depth + "]" * depth
        return "a = " + "{b=" * depth + "1" + "}" * depth

    return st.tuples(
        st.integers(min_value=1500, max_value=2048),
        st.sampled_from(["array", "table"]),
    ).map(lambda t: build(t[0], t[1]))


def _edge_case():
    return st.one_of(
        # empty containers
        st.just("a = []"),
        st.just("a = {}"),
        st.just("[t]"),
        st.just("[[a]]"),
        st.just('"" = 1'),
        # leading zeros / odd floats (accepted by target)
        st.just("a = 007"),
        st.just("a = 1."),
        st.just("a = .5"),
        st.just("a = 1e309"),
        st.just("a = -0"),
        # trailing comma in inline table (accepted by target)
        st.just("a = {b = 1,}"),
        # calendar-invalid date (accepted by target)
        st.just("a = 1979-02-30"),
        # escapes and NUL escape
        st.just('a = "\\u0000"'),
        st.just('a = "x\\u0001y"'),
        st.just('a = "\\U0001F600"'),
        # raw control char in string and comment
        st.just('a = "x\x01y"'),
        st.just("# comment with \x01 control"),
        # CRLF document
        st.just("a = 1\r\nb = 2\r\n"),
        # tab indentation
        st.just("\ta = 1"),
        # no trailing newline
        st.just("a = 1"),
        # duplicate key (rejected by target: still a valid grammar string)
        st.just("a = 1\na = 2"),
        # duplicate table
        st.just("[t]\n[t]"),
        # newline inside inline table (rejected by target)
        st.just("a = {b = 1,\nc = 2}"),
        # non-ASCII bare key (rejected by target)
        st.just("k\u00e9y = 1"),
        # invalid escape
        st.just('a = "\\q"'),
        # arrays of tables
        st.just("[[a]]\nb = 1\n[[a]]\nb = 2"),
        # super-table after sub-table
        st.just("[a.b]\nx = 1\n[a]\ny = 2"),
    )


strategy = st.one_of(
    _empty_or_comment_only(),
    _edge_case(),
    _document(),
    _malformed(),
    _deep_nesting_case(),
    # A bare key/value covering every value kind.
    _key_value_line(_value()),
)
```