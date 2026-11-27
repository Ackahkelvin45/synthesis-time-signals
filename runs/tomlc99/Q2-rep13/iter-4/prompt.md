Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# --------------------------------------------------------------------------
# Basic character classes
# --------------------------------------------------------------------------

_bare_key_chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"

_control_chars = "".join(chr(c) for c in range(1, 32) if c != 10) + "\x7f"

_non_ascii = "".join(
    chr(c) for c in list(range(0xA0, 0x200)) + [0x2028, 0x2029, 0x3000, 0xFEFF]
) + "\U0001F600\U0001F4A9\U0001D11E"


def _escape_sequences():
    simple = ["\\\"", "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t", "\\/"]
    return st.one_of(
        st.sampled_from(simple),
        st.integers(min_value=0, max_value=0xFFFF).map(
            lambda n: "\\u%04X" % n
        ),
        st.integers(min_value=0, max_value=0x10FFFF).map(
            lambda n: "\\U%08X" % n
        ),
        st.sampled_from(["\\x41", "\\u12", "\\U0011", "\\", "\\q", "\\uD800"]),
    )


def _basic_string_body_chars():
    printable = "".join(
        chr(c)
        for c in range(0x20, 0x7F)
        if c not in (0x22, 0x5C)
    )
    return st.one_of(
        st.sampled_from(printable),
        st.sampled_from(" \t"),
        st.sampled_from(_non_ascii),
        st.sampled_from(_control_chars),
    )


def _literal_string_body_chars():
    printable = "".join(
        chr(c) for c in range(0x20, 0x7F) if c != 0x27
    )
    return st.one_of(
        st.sampled_from(printable),
        st.sampled_from(" \t"),
        st.sampled_from(_non_ascii),
        st.sampled_from(_control_chars),
    )


# --------------------------------------------------------------------------
# Strings (all four quoting forms)
# --------------------------------------------------------------------------

def _basic_string():
    body = st.one_of(
        _basic_string_body_chars(),
        _escape_sequences(),
    )
    return st.lists(body, max_size=12).map(lambda parts: '"' + "".join(parts) + '"')


def _literal_string():
    return st.lists(_literal_string_body_chars(), max_size=12).map(
        lambda parts: "'" + "".join(parts) + "'"
    )


def _ml_basic_string():
    body = st.one_of(
        _basic_string_body_chars(),
        _escape_sequences(),
        st.sampled_from(["\n", "\r\n", "\\\n"]),
    )
    return st.lists(body, max_size=12).map(
        lambda parts: '"""' + "".join(parts) + '"""'
    )


def _ml_literal_string():
    body = st.one_of(
        _literal_string_body_chars(),
        st.sampled_from(["\n", "\r\n"]),
    )
    return st.lists(body, max_size=12).map(
        lambda parts: "'''" + "".join(parts) + "'''"
    )


def _string_value():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )


# --------------------------------------------------------------------------
# Numbers
# --------------------------------------------------------------------------

def _dec_int():
    digits = st.sampled_from("0123456789")
    lead = st.sampled_from(["+", "-", ""])
    body = st.one_of(
        digits,
        st.lists(
            st.one_of(digits, st.sampled_from("_")), min_size=1, max_size=40
        ).map("".join),
        st.integers(min_value=0, max_value=10**40).map(str),
    )
    return st.tuples(lead, body).map(lambda t: t[0] + t[1])


def _base_int(prefix, alphabet):
    digits = st.sampled_from(alphabet)
    body = st.lists(
        st.one_of(digits, st.sampled_from("_")), min_size=1, max_size=30
    ).map("".join)
    return body.map(lambda b: prefix + b)


def _hex_int():
    return _base_int("0x", "0123456789abcdefABCDEF")


def _oct_int():
    return _base_int("0o", "01234567")


def _bin_int():
    return _base_int("0b", "01")


def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())


def _float():
    digits = st.sampled_from("0123456789")
    sign = st.sampled_from(["+", "-", ""])

    frac = st.lists(
        st.one_of(digits, st.sampled_from("_")), min_size=0, max_size=20
    ).map("".join)
    intpart = st.lists(digits, min_size=0, max_size=20).map("".join)
    exp = st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["+", "-", ""]),
        st.lists(digits, min_size=1, max_size=4).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])

    core = st.one_of(
        st.tuples(intpart, frac).map(lambda t: t[0] + "." + t[1]),
        st.tuples(intpart, frac, exp).map(lambda t: t[0] + "." + t[1] + t[2]),
        st.tuples(intpart, exp).map(lambda t: t[0] + t[1]),
        st.just("1."),
        st.just(".5"),
        st.just("1e309"),
        st.just("-1e-400"),
        st.just("1._"),
        st.just("._1"),
        st.just("1e"),
        st.just("1e+"),
        st.just("1..2"),
    )
    return st.tuples(sign, core).map(lambda t: t[0] + t[1])


def _inf_nan():
    return st.sampled_from(
        ["inf", "+inf", "-inf", "nan", "+nan", "-nan"]
    )


def _floating_point():
    return st.one_of(_float(), _inf_nan())


# --------------------------------------------------------------------------
# Booleans, dates
# --------------------------------------------------------------------------

def _boolean():
    return st.sampled_from(["true", "false"])


def _two_digits(lo=0, hi=99):
    return st.integers(min_value=lo, max_value=hi).map(lambda n: "%02d" % n)


def _date_time():
    year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
    month = _two_digits(0, 99)
    day = _two_digits(0, 99)
    hour = _two_digits(0, 99)
    minute = _two_digits(0, 99)
    second = _two_digits(0, 99)
    secfrac = st.lists(
        st.sampled_from("0123456789"), min_size=1, max_size=9
    ).map(lambda d: "." + "".join(d))
    delim = st.sampled_from(["T", "t", " "])
    offset = st.one_of(
        st.just("Z"),
        st.tuples(
            st.sampled_from(["+", "-"]), hour, minute
        ).map(lambda t: t[0] + t[1] + ":" + t[2]),
        st.just("+"),
        st.just("Z+01:00"),
        st.just("+1:00"),
    )

    full_date = st.tuples(year, month, day).map(
        lambda t: t[0] + "-" + t[1] + "-" + t[2]
    )
    partial_time = st.tuples(hour, minute, second).map(
        lambda t: t[0] + ":" + t[1] + ":" + t[2]
    )
    partial_time_frac = st.tuples(partial_time, secfrac).map(
        lambda t: t[0] + t[1]
    )
    full_time = st.tuples(partial_time_frac, offset).map(
        lambda t: t[0] + t[1]
    )

    offset_dt = st.tuples(full_date, delim, full_time).map(
        lambda t: t[0] + t[1] + t[2]
    )
    local_dt = st.tuples(full_date, delim, partial_time_frac).map(
        lambda t: t[0] + t[1] + t[2]
    )
    local_date = full_date
    local_time = partial_time_frac

    malformed = st.sampled_from([
        "2020-13-40",
        "2020-00-00",
        "25:61:61",
        "2020-01-01T",
        "2020-01",
        "T00:00:00",
        "2020-01-01T00:00:00.",
    ])

    return st.one_of(offset_dt, local_dt, local_date, local_time, malformed)


# --------------------------------------------------------------------------
# Keys
# --------------------------------------------------------------------------

def _unquoted_key():
    return st.lists(
        st.sampled_from(_bare_key_chars), min_size=1, max_size=20
    ).map("".join)


def _quoted_key():
    return st.one_of(_basic_string(), _literal_string())


def _simple_key():
    return st.one_of(_unquoted_key(), _quoted_key())


def _dotted_key():
    return st.lists(_simple_key(), min_size=2, max_size=4).map(
        lambda ks: ".".join(ks)
    )


def _key():
    return st.one_of(_simple_key(), _dotted_key())


# --------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# --------------------------------------------------------------------------

def _leaf_value():
    return st.one_of(
        _string_value(),
        _integer(),
        _floating_point(),
        _boolean(),
        _date_time(),
    )


def _array_body(value_strategy):
    sep_ws = st.one_of(
        st.just(" "),
        st.just(""),
        st.just("\n"),
        st.just("\r\n"),
        st.just(" # c\n"),
        st.just("\t"),
    )

    def make_array(elem):
        def build(elems):
            if not elems:
                return "[]"
            parts = []
            for i, e in enumerate(elems):
                parts.append(e)
                parts.append(",")
            return "[" + "".join(parts) + "]"

        elems = st.lists(
            st.tuples(sep_ws, elem).map(lambda t: t[0] + t[1]),
            min_size=0,
            max_size=5,
        )
        return elems.map(build)

    return make_array(value_strategy)


def _inline_table_body(value_strategy):
    def make_inline(elem):
        def build(pairs):
            if not pairs:
                return "{}"
            rendered = []
            for k, v in pairs:
                rendered.append(k + " = " + v)
            return "{" + ", ".join(rendered) + "}"

        pair = st.tuples(_key(), elem).map(lambda t: (t[0], t[1]))
        pairs = st.lists(pair, min_size=0, max_size=4)
        return pairs.map(build)

    return make_inline(value_strategy)


def _value_strategy():
    return st.recursive(
        _leaf_value(),
        lambda children: st.one_of(
            _array_body(children),
            _inline_table_body(children),
        ),
        max_leaves=50,
    )


# --------------------------------------------------------------------------
# Documents: key/value lines, tables, arrays of tables, comments
# --------------------------------------------------------------------------

def _comment():
    body = st.one_of(
        st.sampled_from("abcdefghij ABCDEFG0123456789_-.,=[]{}"),
        st.sampled_from(_non_ascii),
        st.sampled_from(_control_chars),
    )
    return st.lists(body, max_size=20).map(lambda cs: "#" + "".join(cs))


def _key_value_line():
    val = _value_strategy()
    return st.tuples(_key(), val).map(lambda t: t[0] + " = " + t[1])


def _standard_table():
    return st.tuples(_key()).map(lambda t: "[" + t[0] + "]")


def _array_table():
    return st.tuples(_key()).map(lambda t: "[[" + t[0] + "]]")


def _line():
    return st.one_of(
        _key_value_line(),
        _standard_table(),
        _array_table(),
        _comment(),
        st.just(""),
    )


def _document():
    def build(lines):
        if not lines:
            return ""
        text = "\n".join(lines)
        return text

    lines = st.lists(_line(), min_size=0, max_size=10)
    return st.tuples(lines).map(lambda t: build(t[0]))


# --------------------------------------------------------------------------
# Structured documents
# --------------------------------------------------------------------------

def _structured_document():
    header = st.one_of(
        st.just(""),
        _standard_table().map(lambda s: s + "\n"),
        _array_table().map(lambda s: s + "\n"),
    )
    body_line = st.one_of(
        _key_value_line(),
        _standard_table(),
        _array_table(),
        _comment(),
        st.just(""),
    )
    body = st.lists(body_line, min_size=0, max_size=8).map(
        lambda ls: "\n".join(ls)
    )
    return st.tuples(header, body).map(lambda t: t[0] + t[1])


def _duplicate_key_document():
    key = _key()
    val = _leaf_value()

    def build(t):
        k, v = t
        n = 2
        return "\n".join([k + " = " + v] * n)

    return st.tuples(key, val).map(build)


def _redefined_table_document():
    tbl = _standard_table()
    arr = _array_table()

    def build(t):
        t1, t2 = t
        return t1 + "\n" + t2 + "\n"

    return st.tuples(
        st.one_of(tbl, arr), st.one_of(tbl, arr)
    ).map(build)


# --------------------------------------------------------------------------
# Malformed / near-valid variants
# --------------------------------------------------------------------------

def _malformed():
    base = _document()

    def tweak(text):
        if not text:
            return text
        idx = len(text) // 2
        return text[:idx] + "=" + text[idx:]

    def drop_delim(text):
        for ch in "[]{}\"'":
            i = text.find(ch)
            if i >= 0:
                return text[:i] + text[i + 1:]
        return text

    def double_delim(text):
        for ch in "[]{}\"'":
            i = text.find(ch)
            if i >= 0:
                return text[:i] + ch + text[i:]
        return text

    def unterminated(text):
        return text + '"'

    def stray(text):
        return text + " @@@"

    def truncate(text):
        if len(text) < 2:
            return text
        return text[: len(text) // 2]

    def bad_header(text):
        return "[[" + text + "]]"

    def lone_brackets(text):
        return "[" + text + "]"

    return st.one_of(
        base,
        base.map(tweak),
        base.map(drop_delim),
        base.map(double_delim),
        base.map(unterminated),
        base.map(stray),
        base.map(truncate),
        base.map(bad_header),
        base.map(lone_brackets),
    )


# --------------------------------------------------------------------------
# Deep nesting band (1500-2048 levels)
# --------------------------------------------------------------------------

def _deep_nesting():
    depth = st.integers(min_value=1500, max_value=2048)
    kind = st.sampled_from(["array", "inline"])

    def make_deep(d, k):
        if k == "array":
            return "[" * d + "]" * d
        return "{" * 0 + "a=" * 0 + "{" * d + "}" * d

    return st.tuples(depth, kind).map(lambda t: make_deep(t[0], t[1]))


def _deep_document():
    return st.tuples(st.just("deep = "), _deep_nesting()).map(
        lambda t: t[0] + t[1]
    )


# --------------------------------------------------------------------------
# Top-level strategy
# --------------------------------------------------------------------------

# IMPROVEMENT: add targeted generators that exercise parser state-machine
# branches not reached by the previous mix (75.4% branch / 74.77% region).
# Specifically:
#   * key/value pairs placed *after* table headers and array-of-tables
#     headers (context-sensitive assignment paths),
#   * redefinitions of dotted keys and super-tables (already-defined
#     branches),
#   * values whose types conflict with prior definitions (type-mismatch
#     branches),
#   * inline tables containing dotted keys and nested subtables,
#   * array-of-tables with interspersed values and comments (stateful
#     append-to-last-element paths),
#   * whitespace/comment-only documents and CRLF variants,
#   * headers with quoted / dotted keys and malformed spacing.

def _kv_after_table_document():
    def build(t):
        header, kv = t
        return header + "\n" + kv + "\n"
    header = st.one_of(_standard_table(), _array_table())
    kv = _key_value_line()
    return st.tuples(header, kv).map(build)


def _kv_after_aot_document():
    def build(t):
        header, kvs = t
        return header + "\n" + "\n".join(kvs) + "\n"
    header = _array_table()
    kvs = st.lists(_key_value_line(), min_size=1, max_size=4)
    return st.tuples(header, kvs).map(build)


def _dotted_key_redefinition_document():
    def build(t):
        dk, v1, v2 = t
        return dk + " = " + v1 + "\n" + dk + " = " + v2 + "\n"
    dk = _dotted_key()
    v1 = _leaf_value()
    v2 = _leaf_value()
    return st.tuples(dk, v1, v2).map(build)


def _supertable_redefinition_document():
    def build(t):
        a, b, c = t
        return (
            "[" + a + "]\n"
            + "x = 1\n"
            + "[" + a + "." + b + "]\n"
            + "y = 2\n"
            + "[" + a + "]\n"
            + "z = 3\n"
        )
    a = _unquoted_key()
    b = _unquoted_key()
    c = _unquoted_key()
    return st.tuples(a, b, c).map(build)


def _type_conflict_document():
    def build(t):
        k, v1, v2 = t
        return k + " = " + v1 + "\n" + k + " = " + v2 + "\n"
    k = _unquoted_key()
    # Force different value *kinds* so the parser hits type-mismatch paths.
    scalars = st.one_of(
        _boolean(), _integer(), _floating_point(), _string_value()
    )
    pairs = st.tuples(scalars, scalars)
    return st.tuples(k, pairs).map(lambda t: build((t[0], t[1][0], t[1][1])))


def _inline_with_dotted_keys():
    def build(pairs):
        rendered = [k + " = " + v for k, v in pairs]
        return "t = {" + ", ".join(rendered) + "}"
    pair = st.tuples(_dotted_key(), _leaf_value())
    pairs = st.lists(pair, min_size=1, max_size=4)
    return pairs.map(build)


def _inline_with_nested():
    inner = _inline_table_body(_leaf_value())
    outer = _inline_table_body(inner)
    return outer.map(lambda s: "t = " + s)


def _aot_with_values_and_comments():
    def build(items):
        return "\n".join(items) + "\n"
    item = st.one_of(
        _array_table(),
        _key_value_line(),
        _comment(),
        st.just(""),
    )
    return st.lists(item, min_size=1, max_size=8).map(build)


def _whitespace_and_comment_docs():
    ws = st.sampled_from([" ", "\t", "\r\n", "\n", ""])
    line = st.one_of(_comment(), st.just(""), ws.map(lambda s: s))
    return st.lists(line, min_size=0, max_size=6).map(lambda ls: "\n".join(ls))


def _crlf_document():
    def build(lines):
        return "\r\n".join(lines) + "\r\n"
    lines = st.lists(_line(), min_size=0, max_size=8)
    return lines.map(build)


def _quoted_header_document():
    def build(t):
        h, kv = t
        return "[" + h + "]\n" + kv + "\n"
    h = _quoted_key()
    kv = _key_value_line()
    return st.tuples(h, kv).map(build)


def _improved_extras():
    return st.one_of(
        _kv_after_table_document(),
        _kv_after_aot_document(),
        _dotted_key_redefinition_document(),
        _supertable_redefinition_document(),
        _type_conflict_document(),
        _inline_with_dotted_keys(),
        _inline_with_nested(),
        _aot_with_values_and_comments(),
        _whitespace_and_comment_docs(),
        _crlf_document(),
        _quoted_header_document(),
    )


strategy = st.one_of(
    _document(),
    _structured_document(),
    _duplicate_key_document(),
    _redefined_table_document(),
    _malformed(),
    _deep_document(),
    _key_value_line(),
    _value_strategy(),
    _improved_extras(),
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 71.59,
  "region_coverage_pct": 72.3
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.