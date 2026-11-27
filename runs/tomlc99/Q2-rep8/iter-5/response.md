```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Low-level character / token strategies
# ---------------------------------------------------------------------------

_plain_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\x00",
)

_bare_char = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)

_bare_key = st.text(_bare_char, min_size=1, max_size=12)

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_hex4 = st.text(st.sampled_from("0123456789abcdefABCDEF"), min_size=4, max_size=4)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)
_exunicode_escape = st.text(
    st.sampled_from("0123456789abcdefABCDEF"), min_size=8, max_size=8
).map(lambda h: "\\U" + h)

_escapes = st.one_of(_simple_escapes, _unicode_escape, _exunicode_escape)


def _basic_string_body():
    body_char = st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\x00\n',
    )
    body_char = body_char.filter(lambda c: c != "\\")
    piece = st.one_of(body_char, _escapes)
    return st.lists(piece, min_size=0, max_size=8).map("".join)


_basic_string = _basic_string_body().map(lambda b: '"' + b + '"')


def _literal_string_body():
    body_char = st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="'\x00\n",
    )
    return st.lists(body_char, min_size=0, max_size=8).map("".join)


_literal_string = _literal_string_body().map(lambda b: "'" + b + "'")


def _ml_basic_string_body():
    body_char = st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\x00',
    )
    body_char = body_char.filter(lambda c: c != "\\")
    piece = st.one_of(body_char, _escapes, st.just("\n"), st.just("\r\n"))
    return st.lists(piece, min_size=0, max_size=12).map("".join)


_ml_basic_string = _ml_basic_string_body().map(lambda b: '"""' + b + '"""')


def _ml_literal_string_body():
    body_char = st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="'\x00",
    )
    return st.lists(body_char, min_size=0, max_size=12).map("".join)


_ml_literal_string = _ml_literal_string_body().map(lambda b: "'''" + b + "'''")

_any_string = st.one_of(
    _basic_string,
    _literal_string,
    _ml_basic_string,
    _ml_literal_string,
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digit = st.sampled_from("0123456789")
_digit_1_9 = st.sampled_from("123456789")
_hex_digit = st.sampled_from("0123456789abcdefABCDEF")
_oct_digit = st.sampled_from("01234567")
_bin_digit = st.sampled_from("01")


def _underscored(digit_strat, min_len=1, max_len=18):
    def build(groups):
        return "_".join(groups)

    return st.lists(
        st.text(digit_strat, min_size=min_len, max_size=min_len),
        min_size=1,
        max_size=max_len,
    ).map(build)


_dec_int = st.one_of(
    st.builds(
        lambda sign, digits: sign + digits,
        st.sampled_from(["", "+", "-"]),
        st.text(_digit, min_size=1, max_size=20),
    ),
    st.builds(
        lambda sign, digits: sign + digits,
        st.sampled_from(["", "+", "-"]),
        _underscored(_digit, 1, 10),
    ),
    st.sampled_from([
        "0",
        "007",
        "123456789012345678901234567890",
        "-9223372036854775808",
        "9223372036854775807",
        "18446744073709551616",
        "-18446744073709551617",
        "1_000_000",
        "+0",
        "-0",
    ]),
)

_hex_int = st.builds(
    lambda body: "0x" + body,
    _underscored(_hex_digit, 1, 10),
)

_oct_int = st.builds(
    lambda body: "0o" + body,
    _underscored(_oct_digit, 1, 10),
)

_bin_int = st.builds(
    lambda body: "0b" + body,
    _underscored(_bin_digit, 1, 10),
)

_any_int = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)


def _float_strat():
    frac = st.builds(
        lambda d: "." + d,
        st.text(_digit, min_size=1, max_size=10),
    )
    exp = st.builds(
        lambda e, sign, d: e + sign + d,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.text(_digit, min_size=1, max_size=6),
    )
    return st.one_of(
        st.builds(
            lambda i, f, e: i + f + e,
            st.text(_digit, min_size=1, max_size=10),
            frac,
            exp,
        ),
        st.builds(
            lambda i, e: i + e,
            st.text(_digit, min_size=1, max_size=10),
            exp,
        ),
        st.sampled_from([
            "1.",
            ".5",
            "-.5",
            "+1.",
            "1e309",
            "1e-309",
            "1e+309",
            "0.0",
            "-0.0",
            "3.141592653589793",
            "1_000.000_1",
            "6.02e23",
            "1E10",
            "1e-10",
        ]),
        st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
    )


_any_float = _float_strat()

# ---------------------------------------------------------------------------
# Booleans
# ---------------------------------------------------------------------------

_boolean = st.sampled_from(["true", "false"])

# ---------------------------------------------------------------------------
# Date-times
# ---------------------------------------------------------------------------

_year = st.text(_digit, min_size=4, max_size=4)
_month = st.text(_digit, min_size=2, max_size=2)
_day = st.text(_digit, min_size=2, max_size=2)
_hour = st.text(_digit, min_size=2, max_size=2)
_minute = st.text(_digit, min_size=2, max_size=2)
_second = st.text(_digit, min_size=2, max_size=2)


def _full_date():
    return st.builds(
        lambda y, m, d: y + "-" + m + "-" + d,
        _year,
        _month,
        _day,
    )


def _partial_time():
    secfrac = st.one_of(
        st.just(""),
        st.builds(lambda d: "." + d, st.text(_digit, min_size=1, max_size=6)),
    )
    return st.builds(
        lambda h, mi, s, sf: h + ":" + mi + ":" + s + sf,
        _hour,
        _minute,
        _second,
        secfrac,
    )


def _offset():
    return st.one_of(
        st.just("Z"),
        st.builds(
            lambda sign, h, mi: sign + h + ":" + mi,
            st.sampled_from(["+", "-"]),
            _hour,
            _minute,
        ),
    )


_local_date = _full_date()
_local_time = _partial_time()
_local_date_time = st.builds(
    lambda d, sep, t: d + sep + t,
    _full_date(),
    st.sampled_from(["T", "t", " "]),
    _partial_time(),
)
_offset_date_time = st.builds(
    lambda d, sep, t, o: d + sep + t + o,
    _full_date(),
    st.sampled_from(["T", "t", " "]),
    _partial_time(),
    _offset(),
)

_any_datetime = st.one_of(
    _offset_date_time,
    _local_date_time,
    _local_date,
    _local_time,
    st.sampled_from([
        "1979-02-30",
        "2023-13-01",
        "2023-00-00",
        "0000-00-00",
        "9999-99-99",
    ]),
)

# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

_quoted_key = st.one_of(
    _basic_string_body().map(lambda b: '"' + b + '"'),
    _literal_string_body().map(lambda b: "'" + b + "'"),
    st.just('""'),
)

_simple_key = st.one_of(_bare_key, _quoted_key)

_dotted_key = st.lists(
    _simple_key, min_size=2, max_size=4
).map(lambda parts: ".".join(parts))

_any_key = st.one_of(_simple_key, _dotted_key)

# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# ---------------------------------------------------------------------------

_base_value = st.one_of(
    _any_string,
    _any_int,
    _any_float,
    _boolean,
    _any_datetime,
)

_array_ws = st.sampled_from(["", " ", "\t", "  "])
_array_nl = st.sampled_from(["\n", "\r\n", "\n\n"])
_array_comment = st.builds(
    lambda c: "#" + c,
    st.text(
        st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00\n"),
        min_size=0,
        max_size=10,
    ),
)

_array_sep = st.one_of(
    st.just(" "),
    st.just("\n"),
    st.just("\r\n"),
    st.just("\n  "),
    st.just(" # comment\n"),
)


def _array_element_trailing():
    return st.one_of(
        st.just(""),
        st.just(","),
        st.just(" ,"),
        st.just(",\n"),
        st.just(",\n  "),
        st.just(" # c\n"),
    )


def _build_array_from_elems(elems):
    if not elems:
        return "[]"
    parts = []
    for i, e in enumerate(elems):
        parts.append(e)
        if i < len(elems) - 1:
            parts.append(",")
            parts.append(" ")
    return "[" + "".join(parts) + "]"


def _build_array_multiline(elems):
    if not elems:
        return "[]"
    inner = ",\n  ".join(elems)
    return "[\n  " + inner + ",\n]"


_array_strategy_holder = {}


def _make_array(depth):
    if depth <= 0:
        elems = st.lists(_base_value, min_size=0, max_size=4)
    else:
        child = st.one_of(
            _base_value,
            _make_array(depth - 1),
            _make_inline_table(depth - 1),
        )
        elems = st.lists(child, min_size=0, max_size=4)

    return elems.flatmap(
        lambda es: st.one_of(
            st.just(_build_array_from_elems(es)),
            st.just(_build_array_multiline(es)),
            st.just(
                "["
                + "".join(e + ", " for e in es)
                + "]"
            ) if es else st.just("[]"),
        )
    )


def _make_inline_table(depth):
    if depth <= 0:
        val = _base_value
    else:
        val = st.one_of(
            _base_value,
            _make_array(depth - 1),
            _make_inline_table(depth - 1),
        )

    def build_pairs(pairs):
        if not pairs:
            return "{}"
        body = ", ".join(k + " = " + v for k, v in pairs)
        return "{" + body + "}"

    def build_pairs_trailing(pairs):
        if not pairs:
            return "{}"
        body = ", ".join(k + " = " + v for k, v in pairs)
        return "{" + body + ",}"

    pair = st.tuples(_simple_key, val)
    pairs = st.lists(pair, min_size=0, max_size=4)

    return pairs.flatmap(
        lambda ps: st.one_of(
            st.just(build_pairs(ps)),
            st.just(build_pairs_trailing(ps)),
        )
    )


_value = st.one_of(
    _base_value,
    _make_array(2),
    _make_inline_table(2),
)

# ---------------------------------------------------------------------------
# Malformed / near-valid inputs
# ---------------------------------------------------------------------------

_malformed_fragments = st.sampled_from([
    "[",
    "]",
    "[[",
    "]]",
    "{",
    "}",
    "[1, 2",
    "[1, 2]]",
    "{a = 1",
    "{a = 1}}",
    'a = "unterminated',
    "a = 'unterminated",
    'a = """unterminated',
    "a = @",
    "a = $",
    "a = %",
    "a = &",
    "a = !",
    "= 1",
    "a =",
    "a = ",
    "a == 1",
    "a = 1 2",
    'a = "\\q"',
    "a = {b = 1\n}",
    "a =\n1",
    "a = 1\na = 2",
    "é = 1",
    "",
    "\n",
    "# comment only",
    "# comment\n",
    "   ",
    "\t",
    "\r\n",
    "[t]\n",
    "[[a]]\n",
    "[t]\nx = 1\n[t]\ny = 2\n",
    "[[a]]\n[[a]]\n",
    "[a.b.c]\n",
    '["quoted key"]\n',
    "['literal key']\n",
    "[t] # comment\n",
    "a.b.c = 1\n",
    'a."b.c".d = 1\n',
    '"" = 1\n',
    "a = " + "[" * 50 + "]" * 50,
    "a = " + "[[" * 10 + "]]" * 10,
    'a = "x\x01y"',
    'a = "x\ty"',
    "a = 1\t\n",
    "a = 1\r\nb = 2\r\n",
])

# ---------------------------------------------------------------------------
# Document assembly
# ---------------------------------------------------------------------------

_comment = st.builds(
    lambda c: "#" + c,
    st.text(
        st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00\n"),
        min_size=0,
        max_size=20,
    ),
)

_optional_comment = st.one_of(st.just(""), _comment)


def _key_value_line():
    return st.builds(
        lambda k, v, c: k + " = " + v + c,
        _any_key,
        _value,
        st.one_of(st.just(""), st.builds(lambda c: " #" + c, st.text(_plain_chars, max_size=10))),
    )


def _standard_table_line():
    return st.builds(
        lambda k: "[" + k + "]",
        _any_key,
    )


def _array_table_line():
    return st.builds(
        lambda k: "[[" + k + "]]",
        _any_key,
    )


_line = st.one_of(
    _key_value_line(),
    _standard_table_line(),
    _array_table_line(),
    _comment,
    st.just(""),
)

_document = st.lists(_line, min_size=0, max_size=12).map("\n".join)


def _nested_table_document():
    return st.builds(
        lambda header, kv1, sub, kv2, arr, arr_kv: (
            header + "\n"
            + kv1 + "\n"
            + sub + "\n"
            + kv2 + "\n"
            + arr + "\n"
            + arr_kv + "\n"
        ),
        st.builds(lambda k: "[" + k + "]", _any_key),
        st.builds(lambda k, v: k + " = " + v, _any_key, _value),
        st.builds(lambda k: "[" + k + "]", _dotted_key),
        st.builds(lambda k, v: k + " = " + v, _any_key, _value),
        st.builds(lambda k: "[[" + k + "]]", _any_key),
        st.builds(lambda k, v: k + " = " + v, _any_key, _value),
    )


# ---------------------------------------------------------------------------
# NEW: richer hierarchical documents targeting the table state machine.
# The parser's table-header / sub-table / array-of-tables handling is the
# largest source of uncovered branches, so we build multi-section documents
# that exercise redefinition, nesting, and interleaved array tables.
# ---------------------------------------------------------------------------

def _kv_line():
    return st.builds(lambda k, v: k + " = " + v, _any_key, _value)


def _section_document():
    """A document made of several table sections with interleaved kv pairs."""
    def build(sections):
        if not sections:
            return ""
        return "\n".join(sections) + "\n"

    def make_section(depth):
        header = st.one_of(
            st.builds(lambda k: "[" + k + "]", _any_key),
            st.builds(lambda k: "[[" + k + "]]", _any_key),
            st.builds(lambda k: "[" + k + "]", _dotted_key),
            st.builds(lambda k: "[[" + k + "]]", _dotted_key),
        )
        body = st.lists(_kv_line(), min_size=0, max_size=4)
        return st.builds(
            lambda h, lines: "\n".join([h] + lines),
            header,
            body,
        )

    sections = st.lists(make_section(0), min_size=1, max_size=6)
    return sections.map(build)


def _deep_dotted_table_document():
    """Documents that create sub-tables via dotted headers and re-open them."""
    def build(header1, kv1, header2, kv2, header3, kv3):
        return "\n".join([header1, kv1, header2, kv2, header3, kv3]) + "\n"

    dotted_hdr = st.builds(
        lambda parts: "[" + ".".join(parts) + "]",
        st.lists(_simple_key, min_size=1, max_size=5),
    )
    array_hdr = st.builds(
        lambda parts: "[[" + ".".join(parts) + "]]",
        st.lists(_simple_key, min_size=1, max_size=5),
    )
    hdr = st.one_of(dotted_hdr, array_hdr)
    return st.builds(
        build,
        hdr, _kv_line(),
        hdr, _kv_line(),
        hdr, _kv_line(),
    )


def _array_of_tables_document():
    """Multiple [[table]] entries with kv pairs, plus a sibling table."""
    def build(arr_hdr, items, sibling_hdr, sibling_kv):
        parts = []
        for kv in items:
            parts.append(arr_hdr)
            parts.append(kv)
        parts.append(sibling_hdr)
        parts.append(sibling_kv)
        return "\n".join(parts) + "\n"

    arr_hdr = st.builds(
        lambda k: "[[" + k + "]]",
        st.one_of(_bare_key, _dotted_key),
    )
    sibling_hdr = st.builds(
        lambda k: "[" + k + "]",
        st.one_of(_bare_key, _dotted_key),
    )
    items = st.lists(_kv_line(), min_size=1, max_size=5)
    return st.builds(
        build,
        arr_hdr,
        items,
        sibling_hdr,
        _kv_line(),
    )


# ---------------------------------------------------------------------------
# NEW: shared-name documents to drive table redefinition / duplicate-key
# state machine branches.  The parser's "already defined" checks are a big
# source of uncovered regions, so we reuse the same key across sections.
# ---------------------------------------------------------------------------

def _shared_key_document():
    def build(name, first_kv, arr_count, sub_kv, dup_kv):
        parts = ["[" + name + "]", first_kv]
        for _ in range(arr_count):
            parts.append("[[sub]]")
            parts.append(sub_kv)
        parts.append("[" + name + "]")
        parts.append(dup_kv)
        return "\n".join(parts) + "\n"

    return st.builds(
        build,
        _bare_key,
        _kv_line(),
        st.integers(min_value=0, max_value=3),
        _kv_line(),
        _kv_line(),
    )


def _conflict_document():
    """Documents that intentionally redefine tables / keys."""
    templates = [
        "[a]\nx = 1\n[a]\ny = 2\n",
        "[a]\nx = 1\n[a.b]\ny = 2\n[a]\nz = 3\n",
        "a = 1\n[a]\nb = 2\n",
        "[a]\nb = 1\n[a.b]\nc = 2\n",
        "a.b = 1\n[a]\nc = 2\n",
        "[[a]]\nx = 1\n[a]\ny = 2\n",
        "[a]\nx = 1\n[[a]]\ny = 2\n",
        "[[a]]\n[a.b]\nx = 1\n[[a]]\n[a.b]\ny = 2\n",
        "[a.b]\nx = 1\n[a]\ny = 2\n",
        "[a]\nb.c = 1\n[a.b]\nd = 2\n",
        "[a]\n[a.b]\n[a.b.c]\nx = 1\n",
        "[[a.b]]\nx = 1\n[[a.b]]\ny = 2\n[a]\nz = 3\n",
        "[a]\nx = 1\nx = 2\n",
        "x = 1\nx = 2\n",
        "[a]\nb = 1\n[a.b]\nc = 1\n[a.b.c]\nd = 1\n",
        "[[a]]\n[[a.b]]\nx = 1\n[[a]]\n[[a.b]]\ny = 2\n",
        "[a]\n[b]\n[a]\n",
        "[a]\n[[a]]\n[a]\n",
    ]
    return st.sampled_from(templates)


strategy = st.one_of(
    _document,
    _nested_table_document(),
    _malformed_fragments,
    st.builds(lambda v: "v = " + v, _value),
    _make_array(3).map(lambda a: "v = " + a),
    _make_inline_table(3).map(lambda t: "v = " + t),
    _section_document(),
    _deep_dotted_table_document(),
    _array_of_tables_document(),
    _shared_key_document(),
    _conflict_document(),
)
```