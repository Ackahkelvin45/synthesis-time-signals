Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)

# Characters that are never allowed raw in the output (NUL is forbidden entirely).
# We avoid embedding a literal NUL in source by using chr(0).

# ---------- keys ----------

_unquoted_key_char = st.sampled_from(
    list("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
)

unquoted_key = st.lists(_unquoted_key_char, min_size=1, max_size=12).map(_join)

# A few interesting long keys
long_unquoted_key = st.lists(_unquoted_key_char, min_size=1, max_size=2000).map(_join)

# escape fragments for basic strings
_escape = st.sampled_from([
    '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
    '\\u0041', '\\u00e9', '\\u0000', '\\uFFFF', '\\uD7FF',
    '\\U0001F600', '\\U0010FFFF',
])

# raw chars allowed inside a basic string (single-line): exclude quote, backslash, newline, NUL
_basic_raw_char = st.characters(
    blacklist_characters='\\"\n\r' + chr(0),
    blacklist_categories=None,
)

# raw chars allowed inside a literal string: exclude quote and newline, NUL
_literal_raw_char = st.characters(
    blacklist_characters="'\n\r" + chr(0),
    blacklist_categories=None,
)

# raw chars inside multiline basic string: exclude backslash and NUL (quotes handled by content)
_ml_basic_raw_char = st.characters(
    blacklist_characters='\\' + chr(0),
    blacklist_categories=None,
)

# raw chars inside multiline literal string: exclude single quote and NUL
_ml_literal_raw_char = st.characters(
    blacklist_characters="'" + chr(0),
    blacklist_categories=None,
)

# control bytes to sprinkle inside strings (accepted by parser)
_control_byte = st.sampled_from([chr(1), chr(2), chr(7), chr(8), chr(11), chr(12), chr(27), chr(31)])


def _basic_string():
    parts = st.one_of(
        st.lists(_basic_raw_char, min_size=0, max_size=10).map(_join),
        _escape,
        st.lists(_control_byte, min_size=1, max_size=3).map(_join),
    )
    return st.lists(parts, min_size=0, max_size=8).map(lambda ps: '"' + _join(ps) + '"')


def _literal_string():
    return st.lists(_literal_raw_char, min_size=0, max_size=12).map(
        lambda ps: "'" + _join(ps) + "'"
    )


def _ml_basic_string():
    parts = st.one_of(
        st.lists(_ml_basic_raw_char, min_size=0, max_size=12).map(_join),
        _escape,
        st.just("\n"),
        st.just("\r\n"),
        st.lists(_control_byte, min_size=1, max_size=3).map(_join),
    )
    return st.lists(parts, min_size=0, max_size=8).map(
        lambda ps: '"""' + _join(ps) + '"""'
    )


def _ml_literal_string():
    parts = st.one_of(
        st.lists(_ml_literal_raw_char, min_size=0, max_size=12).map(_join),
        st.just("\n"),
        st.just("\r\n"),
        st.lists(_control_byte, min_size=1, max_size=3).map(_join),
    )
    return st.lists(parts, min_size=0, max_size=8).map(
        lambda ps: "'''" + _join(ps) + "'''"
    )


string_value = st.one_of(
    _basic_string(),
    _literal_string(),
    _ml_basic_string(),
    _ml_literal_string(),
)

# ---------- numbers ----------

_digit = st.sampled_from(list("0123456789"))
_digit19 = st.sampled_from(list("123456789"))
_hexd = st.sampled_from(list("0123456789ABCDEFabcdef"))
_octd = st.sampled_from(list("01234567"))
_bind = st.sampled_from(list("01"))


def _digits(d, min_n=1, max_n=20):
    return st.lists(d, min_size=min_n, max_size=max_n).map(_join)


def _underscored(d, min_n=1, max_n=20):
    # digit (digit | '_' digit)*
    return st.lists(d, min_size=min_n, max_size=max_n).map(_join)


dec_int = st.one_of(
    _digits(_digit, 1, 25),
    st.builds(lambda s, d: s + d,
              st.sampled_from(["+", "-", ""]),
              _digits(_digit, 1, 25)),
    # leading zeros accepted
    st.builds(lambda p, d: p + d,
              st.sampled_from(["", "+", "-"]),
              _digits(_digit, 2, 20)),
    # with underscores
    st.builds(lambda p, d: p + d,
              st.sampled_from(["", "+", "-"]),
              _underscored(_digit, 2, 20)),
    # huge integers
    st.builds(lambda p: p + "9" * 40, st.sampled_from(["", "-", "+"])),
)

hex_int = st.builds(lambda d: "0x" + d, _underscored(_hexd, 1, 30))
oct_int = st.builds(lambda d: "0o" + d, _underscored(_octd, 1, 30))
bin_int = st.builds(lambda d: "0b" + d, _underscored(_bind, 1, 40))

integer_value = st.one_of(dec_int, hex_int, oct_int, bin_int)

_exp = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    _underscored(_digit, 1, 5),
)

_frac = st.builds(lambda d: "." + d, _underscored(_digit, 1, 10))


def _float():
    base = _digits(_digit, 1, 15)
    return st.one_of(
        st.builds(lambda b, e: b + e, base, _exp),
        st.builds(lambda b, f: b + f, base, _frac),
        st.builds(lambda b, f, e: b + f + e, base, _frac, _exp),
        # deviations: no digit after dot, no leading digit
        st.builds(lambda b: b + ".", base),
        st.builds(lambda f: f, _frac),
        st.builds(lambda s, f: s + f, st.sampled_from(["+", "-"]), _frac),
        # extreme exponent
        st.builds(lambda b: b + "e309", base),
        st.builds(lambda b: b + "e-999", base),
    )


float_value = st.one_of(
    _float(),
    st.sampled_from(["+inf", "-inf", "inf", "+nan", "-nan", "nan"]),
)

bool_value = st.sampled_from(["true", "false"])

# ---------- dates ----------

def _n_digits(n, d=_digit):
    return st.lists(d, min_size=n, max_size=n).map(_join)


_year = _n_digits(4)
_month = st.one_of(_n_digits(2), st.sampled_from(["00", "13", "99"]))
_day = st.one_of(_n_digits(2), st.sampled_from(["00", "30", "31", "32", "99"]))
_hour = st.one_of(_n_digits(2), st.sampled_from(["00", "23", "24", "99"]))
_minute = st.one_of(_n_digits(2), st.sampled_from(["00", "59", "60", "99"]))
_second = st.one_of(_n_digits(2), st.sampled_from(["00", "59", "60", "61", "99"]))
_secfrac = st.builds(lambda d: "." + d, _digits(_digit, 1, 9))
_offset = st.one_of(
    st.just("Z"),
    st.builds(lambda s, h, m: s + h + ":" + m,
              st.sampled_from(["+", "-"]), _hour, _minute),
)

_full_date = st.builds(lambda y, m, d: y + "-" + m + "-" + d, _year, _month, _day)
_partial_time = st.builds(lambda h, m, s: h + ":" + m + ":" + s, _hour, _minute, _second)
_partial_time_frac = st.builds(
    lambda h, m, s, f: h + ":" + m + ":" + s + f, _hour, _minute, _second, _secfrac
)
_delim = st.sampled_from(["T", "t", " "])

offset_date_time = st.builds(
    lambda d, dl, t, o: d + dl + t + o, _full_date, _delim, _partial_time, _offset
)
local_date_time = st.builds(
    lambda d, dl, t: d + dl + t, _full_date, _delim,
    st.one_of(_partial_time, _partial_time_frac)
)
local_date = _full_date
local_time = st.one_of(_partial_time, _partial_time_frac)

date_time_value = st.one_of(
    offset_date_time, local_date_time, local_date, local_time
)

# ---------- recursive values (arrays, inline tables) ----------

# We use st.recursive over a shared value strategy.
# Base values: scalar kinds. Recursive: arrays and inline tables.

scalar_value = st.one_of(
    string_value,
    integer_value,
    float_value,
    bool_value,
    date_time_value,
)


def _ws():
    return st.lists(st.sampled_from([" ", "\t"]), min_size=0, max_size=3).map(_join)


def _array(values):
    # array with optional comment/nl and comma
    def make(inner):
        # inner: list of strings already joined
        return inner

    def build_array():
        # empty array
        empty = st.just("[]")
        # single value
        single = values.map(lambda v: "[" + v + "]")
        # trailing comma
        trailing = values.map(lambda v: "[" + v + ",]")
        # multiple values
        multi = st.lists(values, min_size=2, max_size=5).map(
            lambda vs: "[" + ", ".join(vs) + "]"
        )
        # multiline with comments
        multiline = st.lists(values, min_size=1, max_size=4).map(
            lambda vs: "[\n  " + ",\n  ".join(vs) + "\n]"
        )
        # with comment
        commented = st.builds(
            lambda v, c: "[" + v + " # " + c + "\n]",
            values,
            st.lists(
                st.characters(blacklist_characters="\n\r" + chr(0), blacklist_categories=None),
                min_size=0, max_size=10,
            ).map(_join),
        )
        return st.one_of(empty, single, trailing, multi, multiline, commented)

    return build_array()


def _inline_table(values, keys):
    # inline table: { k = v, ... }
    def build():
        empty = st.just("{}")
        single = st.builds(lambda k, v: "{" + k + " = " + v + "}", keys, values)
        trailing = st.builds(lambda k, v: "{" + k + " = " + v + ",}", keys, values)
        multi = st.builds(
            lambda kvs: "{" + ", ".join(kvs) + "}",
            st.lists(
                st.builds(lambda k, v: k + " = " + v, keys, values),
                min_size=2, max_size=4,
            ),
        )
        return st.one_of(empty, single, trailing, multi)

    return build()


# Recursive value construction.
def _value_tree():
    # keys used in inline tables (mix quoted and unquoted)
    inline_keys = st.one_of(
        unquoted_key,
        _basic_string(),
        _literal_string(),
    )

    def extend(children):
        return st.one_of(
            _array(children),
            _inline_table(children, inline_keys),
        )

    return st.recursive(scalar_value, extend, max_leaves=40)


value = _value_tree()

# ---------- malformed / near-valid fragments ----------

malformed_value = st.one_of(
    # unterminated basic string
    st.lists(_basic_raw_char, min_size=0, max_size=8).map(lambda ps: '"' + _join(ps)),
    # unterminated literal string
    st.lists(_literal_raw_char, min_size=0, max_size=8).map(lambda ps: "'" + _join(ps)),
    # invalid escape
    st.just('"bad \\q escape"'),
    # stray token
    st.sampled_from(["@", "$", "?", "&", "%", "!", "~", "`", "^"]),
    # missing closing bracket
    value.map(lambda v: "[" + v),
    # doubled bracket
    value.map(lambda v: "[" + v + "]]"),
    # missing closing brace
    value.map(lambda v: "{" + v),
    # doubled brace
    value.map(lambda v: "{" + v + "}}"),
    # unterminated multiline basic string
    st.just('"""abc'),
    # unterminated multiline literal string
    st.just("'''abc"),
)

# ---------- keys and key/value lines ----------

def _simple_key():
    return st.one_of(
        unquoted_key,
        long_unquoted_key,
        _basic_string(),
        _literal_string(),
        st.just('""'),  # empty quoted key
    )


def _key():
    simple = _simple_key()
    dotted = st.lists(simple, min_size=2, max_size=4).map(lambda ks: ".".join(ks))
    return st.one_of(simple, dotted)


key = _key()

# ---------- comments ----------

_comment_char = st.characters(
    blacklist_characters="\n\r" + chr(0),
    blacklist_categories=None,
)

comment = st.lists(_comment_char, min_size=0, max_size=20).map(lambda cs: "#" + _join(cs))

# ---------- line endings ----------

def _nl():
    return st.sampled_from(["\n", "\r\n"])


def _line_ending():
    return st.one_of(_nl(), _nl() + _nl())


# ---------- expressions ----------

def _key_value():
    return st.builds(
        lambda k, v: k + " = " + v,
        key,
        st.one_of(value, malformed_value),
    )


key_value = _key_value()

standard_table = st.builds(
    lambda k: "[" + k + "]",
    key,
)

array_table = st.builds(
    lambda k: "[[" + k + "]]",
    key,
)

# ---------- document ----------

def _expression():
    kv = key_value
    tbl = standard_table
    atbl = array_table
    cmt = comment
    return st.one_of(kv, tbl, atbl, cmt)


expression = _expression()

# A document is one or more expressions separated by newlines.
# We allow empty document and comment-only documents too.
_doc_lines = st.lists(expression, min_size=0, max_size=8)


def _build_document():
    def make(lines):
        if not lines:
            return ""
        # join with newlines, optionally trailing newline
        return "\n".join(lines)

    return _doc_lines.map(make)


document = _build_document()

# Also generate documents with CRLF and trailing newline variations
document_crlf = _doc_lines.map(lambda lines: "\r\n".join(lines) + "\r\n")

document_no_trailing = _doc_lines.map(lambda lines: "\n".join(lines))

document_with_trailing = _doc_lines.map(lambda lines: "\n".join(lines) + "\n")

# ---------- deep nesting band (1500-2048) ----------

def _deep_array(depth):
    # build "[[[...value...]]]" with given depth
    return st.builds(
        lambda v: "[" * depth + v + "]" * depth,
        scalar_value,
    )


def _deep_inline_table(depth):
    # nested inline tables: {a = {a = ... value ...}}
    return st.builds(
        lambda v: "{a = " * depth + v + "}" * depth,
        scalar_value,
    )


def _deep_depth():
    return st.integers(min_value=1500, max_value=2048)


deep_array = _deep_depth().flatmap(_deep_array)
deep_inline_table = _deep_depth().flatmap(_deep_inline_table)

deep_value = st.one_of(deep_array, deep_inline_table)

deep_key_value = st.builds(lambda k, v: k + " = " + v, key, deep_value)

# ---------- final strategy ----------

# Combine: normal documents, CRLF documents, deep nesting documents,
# and standalone values as documents.

deep_document = st.builds(lambda line: line, deep_key_value)

# Targeted strategies for productions missing from the last run:
# BOOLEAN, ML_LITERAL_STRING, INF, NAN, OCT_INT, BIN_INT, LOCAL_DATE_TIME, LOCAL_DATE.
# These are emitted as bare key/value documents so the parser reaches the value.
_bool_kv = st.builds(lambda v: "b = " + v, bool_value)
_ml_lit_kv = st.builds(lambda v: "s = " + v, _ml_literal_string())
_inf_nan_kv = st.builds(
    lambda v: "f = " + v,
    st.sampled_from(["inf", "-inf", "+inf", "nan", "-nan", "+nan"]),
)
_oct_bin_kv = st.builds(
    lambda v: "n = " + v,
    st.one_of(oct_int, bin_int),
)
_local_dt_kv = st.builds(
    lambda v: "d = " + v,
    st.one_of(local_date_time, local_date),
)
_scalar_kv = st.builds(lambda v: "v = " + v, scalar_value)

# Targeted strategies for productions still missing: FLOAT, OFFSET_DATE_TIME, LOCAL_TIME.
_float_kv = st.builds(lambda v: "v = " + v, _float())
_offset_dt_kv = st.builds(lambda v: "d = " + v, offset_date_time)
_local_time_kv = st.builds(lambda v: "t = " + v, local_time)

strategy = st.one_of(
    document,
    document_crlf,
    document_with_trailing,
    document_no_trailing,
    deep_document,
    # a single key/value with a value (possibly malformed)
    st.builds(lambda k, v: k + " = " + v, key, st.one_of(value, malformed_value)),
    # a single table
    standard_table,
    array_table,
    # targeted coverage boosters
    _bool_kv,
    _ml_lit_kv,
    _inf_nan_kv,
    _oct_bin_kv,
    _local_dt_kv,
    _scalar_kv,
    # targeted coverage boosters for remaining gaps
    _float_kv,
    _offset_dt_kv,
    _local_time_kv,
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 261,
    "reject": 89
  },
  "acceptance_rate": 0.746,
  "max_nesting_depth": 2000,
  "productions_accepted": [
    "BASIC_STRING",
    "BIN_INT",
    "BOOLEAN",
    "COMMENT",
    "DEC_INT",
    "FLOAT",
    "HEX_INT",
    "INF",
    "LITERAL_STRING",
    "LOCAL_DATE",
    "LOCAL_DATE_TIME",
    "LOCAL_TIME",
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "NAN",
    "NL",
    "OCT_INT",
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
    "inline_table_keyvals_non_empty",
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
  "productions_gap": [],
  "cap_distance_mass": 0.084,
  "novelty": 42,
  "divergences": 137,
  "divergence_examples": [
    "b\"s = '''\\x01'''\"",
    "b'd = 0000-00-00T00:00:00'",
    "b'd = 7749-99-27'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.