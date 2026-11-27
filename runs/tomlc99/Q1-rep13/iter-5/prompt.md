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
# Strings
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

    return st.one_of(offset_dt, local_dt, local_date, local_time)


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

    return st.one_of(
        base,
        base.map(tweak),
        base.map(drop_delim),
        base.map(double_delim),
        base.map(unterminated),
        base.map(stray),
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
        return "{" + "a=" * 0 + "{" * d + "}" * d + "}"

    return st.tuples(depth, kind).map(lambda t: make_deep(t[0], t[1]))


def _deep_document():
    return st.tuples(st.just("deep = "), _deep_nesting()).map(
        lambda t: t[0] + t[1]
    )


# --------------------------------------------------------------------------
# Scalar-focused values (fills the productions gap)
# --------------------------------------------------------------------------

def _scalar_value():
    return st.one_of(
        _integer(),
        _floating_point(),
        _boolean(),
        _date_time(),
    )


def _scalar_key_value():
    return st.tuples(_key(), _scalar_value()).map(
        lambda t: t[0] + " = " + t[1]
    )


def _scalar_array():
    return st.lists(
        st.tuples(
            st.one_of(st.just(""), st.just(" ")),
            _scalar_value(),
        ).map(lambda t: t[0] + t[1]),
        min_size=0,
        max_size=8,
    ).map(lambda elems: "[" + ", ".join(elems) + "]")


# --------------------------------------------------------------------------
# Focused productions that were missing from coverage
# --------------------------------------------------------------------------

def _valid_date_time():
    # Constrain numeric fields to valid ranges so date_time productions
    # (LOCAL_DATE, LOCAL_DATE_TIME, OFFSET_DATE_TIME, LOCAL_TIME) are accepted.
    year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
    month = st.integers(min_value=1, max_value=12).map(lambda n: "%02d" % n)
    day = st.integers(min_value=1, max_value=28).map(lambda n: "%02d" % n)
    hour = st.integers(min_value=0, max_value=23).map(lambda n: "%02d" % n)
    minute = st.integers(min_value=0, max_value=59).map(lambda n: "%02d" % n)
    second = st.integers(min_value=0, max_value=59).map(lambda n: "%02d" % n)
    secfrac = st.lists(
        st.sampled_from("0123456789"), min_size=1, max_size=9
    ).map(lambda d: "." + "".join(d))
    delim = st.sampled_from(["T", "t", " "])
    offset = st.one_of(
        st.just("Z"),
        st.tuples(
            st.sampled_from(["+", "-"]), hour, minute
        ).map(lambda t: t[0] + t[1] + ":" + t[2]),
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

    return st.one_of(offset_dt, local_dt, local_date, local_time)


def _valid_float():
    # Well-formed FLOAT / INF / NAN that the parser will accept.
    digits = st.sampled_from("0123456789")
    sign = st.sampled_from(["+", "-", ""])
    intpart = st.lists(digits, min_size=1, max_size=10).map("".join)
    frac = st.lists(digits, min_size=1, max_size=10).map("".join)
    exp = st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["+", "-", ""]),
        st.lists(digits, min_size=1, max_size=4).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])
    core = st.one_of(
        st.tuples(intpart, frac).map(lambda t: t[0] + "." + t[1]),
        st.tuples(intpart, frac, exp).map(lambda t: t[0] + "." + t[1] + t[2]),
        st.tuples(intpart, exp).map(lambda t: t[0] + t[1]),
    )
    return st.tuples(sign, core).map(lambda t: t[0] + t[1])


def _valid_special_float():
    return st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])


def _valid_bin_int():
    digits = st.sampled_from("01")
    body = st.lists(
        st.one_of(digits, st.sampled_from("_")), min_size=1, max_size=30
    ).map("".join)
    return body.map(lambda b: "0b" + b)


def _valid_ml_basic_string():
    body = st.one_of(
        _basic_string_body_chars(),
        _escape_sequences(),
        st.sampled_from(["\n", "\r\n", "\\\n"]),
    )
    return st.lists(body, min_size=1, max_size=12).map(
        lambda parts: '"""' + "".join(parts) + '"""'
    )


def _valid_array_table():
    return st.tuples(_key()).map(lambda t: "[[" + t[0] + "]]")


def _gap_focused_document():
    def build(lines):
        return "\n".join(lines)

    key_val = st.tuples(_key(), st.one_of(
        _valid_float(),
        _valid_special_float(),
        _valid_bin_int(),
        _valid_ml_basic_string(),
        _valid_date_time(),
    )).map(lambda t: t[0] + " = " + t[1])

    lines = st.lists(
        st.one_of(key_val, _valid_array_table()),
        min_size=1,
        max_size=6,
    )
    return lines.map(build)


# --------------------------------------------------------------------------
# Top-level strategy
# --------------------------------------------------------------------------

strategy = st.one_of(
    _document(),
    _malformed(),
    _deep_document(),
    _key_value_line(),
    _value_strategy(),
    _scalar_key_value(),
    _scalar_array(),
    _scalar_value(),
    _gap_focused_document(),
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 59,
    "reject": 291
  },
  "acceptance_rate": 0.169,
  "max_nesting_depth": 1693,
  "productions_accepted": [
    "BASIC_STRING",
    "BIN_INT",
    "BOOLEAN",
    "COMMENT",
    "DEC_INT",
    "FLOAT",
    "LITERAL_STRING",
    "NL",
    "OFFSET_DATE_TIME",
    "UNQUOTED_KEY",
    "array_",
    "array_table",
    "array_values",
    "bool_",
    "comment",
    "comment_or_nl",
    "date_time",
    "document",
    "dotted_key",
    "expression",
    "floating_point",
    "inline_table",
    "inline_table_keyvals",
    "integer",
    "key",
    "key_value",
    "nl_or_comment",
    "quoted_key",
    "simple_key",
    "standard_table",
    "string",
    "table",
    "unquoted_key",
    "value"
  ],
  "productions_gap": [
    "inline_table_keyvals_non_empty",
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "INF",
    "NAN",
    "HEX_INT",
    "OCT_INT",
    "LOCAL_DATE_TIME",
    "LOCAL_DATE",
    "LOCAL_TIME"
  ],
  "cap_distance_mass": 0.034,
  "novelty": 21,
  "divergences": 20,
  "divergence_examples": [
    "b'deep = [[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[['",
    "b'deep = [[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[['",
    "b\"[['\\x0c\\x02']]\""
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.