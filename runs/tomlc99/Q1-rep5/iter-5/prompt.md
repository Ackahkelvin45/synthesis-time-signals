Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st

# ---------- low level character pools ----------

_bare_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
_bare_key = st.text(alphabet=_bare_chars, min_size=1, max_size=12)

_quoted_key_basic = st.text(
    alphabet=st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)),
    max_size=8,
).map(lambda s: '"' + s + '"')

_quoted_key_literal = st.text(
    alphabet=st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)),
    max_size=8,
).map(lambda s: "'" + s + "'")

_simple_key = st.one_of(_bare_key, _quoted_key_basic, _quoted_key_literal)


def _join(parts):
    return "".join(parts)


_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda xs: ".".join(xs))

_key = st.one_of(_simple_key, _dotted_key)


# ---------- strings ----------

_esc_simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)
_esc_uni = _hex4.map(lambda h: "\\u" + h)
_esc_exuni = _hex8.map(lambda h: "\\U" + h)
_esc = st.one_of(_esc_simple, _esc_uni, _esc_exuni)

_basic_char = st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",))
_basic_body = st.one_of(_basic_char, _esc)

_basic_string = st.lists(_basic_body, max_size=10).map(lambda xs: '"' + "".join(xs) + '"')

_literal_char = st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",))
_literal_string = st.lists(_literal_char, max_size=10).map(lambda xs: "'" + "".join(xs) + "'")

_ml_basic_char = st.characters(blacklist_characters='\\"', blacklist_categories=("Cs",))
_ml_basic_body = st.one_of(_ml_basic_char, _esc, st.just("\n"), st.just("\r\n"))
_ml_basic_string = st.lists(_ml_basic_body, max_size=10).map(
    lambda xs: '"""' + "".join(xs) + '"""'
)

_ml_literal_char = st.characters(blacklist_characters="'", blacklist_categories=("Cs",))
_ml_literal_string = st.lists(_ml_literal_char, max_size=10).map(
    lambda xs: "'''" + "".join(xs) + "'''"
)

_string = st.one_of(_basic_string, _literal_string, _ml_basic_string, _ml_literal_string)


# ---------- numbers ----------

_sign = st.sampled_from(["", "+", "-"])

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_underscored_digits = st.lists(
    st.text(alphabet="0123456789", min_size=1, max_size=3), min_size=1, max_size=4
).map(lambda xs: "_".join(xs))

_dec_int = st.builds(
    lambda s, d: s + d,
    _sign,
    st.one_of(_digits, _underscored_digits),
)

_hex_int = st.builds(
    lambda s, d: s + "0x" + d,
    _sign,
    st.lists(st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_oct_int = st.builds(
    lambda s, d: s + "0o" + d,
    _sign,
    st.lists(st.text(alphabet="01234567", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_bin_int = st.builds(
    lambda s, d: s + "0b" + d,
    _sign,
    st.lists(st.text(alphabet="01", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_exp = st.builds(
    lambda e, s, d: e + s + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.one_of(_digits, _underscored_digits),
)
_frac = st.builds(lambda d: "." + d, st.one_of(_digits, _underscored_digits))

_float = st.builds(
    lambda s, base, tail: s + base + tail,
    _sign,
    st.one_of(_digits, _underscored_digits),
    st.one_of(
        _exp,
        st.builds(lambda f, e: f + e, _frac, _exp),
        _frac,
        st.just("."),   # 1. accepted by parser
    ),
)
_float_leading_dot = st.builds(
    lambda s, f: s + f,
    _sign,
    st.builds(lambda f, e: f + e, _frac, st.one_of(_exp, st.just(""))),
)
_inf_nan = st.builds(
    lambda s, w: s + w, _sign, st.sampled_from(["inf", "nan"])
)
_floating = st.one_of(_float, _float_leading_dot, _inf_nan)


# ---------- booleans ----------

_boolean = st.sampled_from(["true", "false"])


# ---------- dates ----------

_two = st.text(alphabet="0123456789", min_size=2, max_size=2)
_four = st.text(alphabet="0123456789", min_size=4, max_size=4)
_year = _four
_month = _two
_day = _two
_hour = _two
_minute = _two
_second = _two
_secfrac = st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6))
_partial_time = st.builds(
    lambda h, m, s, f: h + ":" + m + ":" + s + f,
    _hour, _minute, _second, st.one_of(_secfrac, st.just("")),
)
_numoffset = st.builds(
    lambda s, h, m: s + h + ":" + m,
    st.sampled_from(["+", "-"]), _hour, _minute,
)
_offset = st.one_of(st.just("Z"), _numoffset)
_full_date = st.builds(lambda y, m, d: y + "-" + m + "-" + d, _year, _month, _day)
_delim = st.sampled_from(["T", "t", " "])
_full_time = st.builds(lambda pt, off: pt + off, _partial_time, _offset)

_offset_date_time = st.builds(
    lambda d, dl, t: d + dl + t, _full_date, _delim, _full_time
)
_local_date_time = st.builds(
    lambda d, dl, t: d + dl + t, _full_date, _delim, _partial_time
)
_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(_offset_date_time, _local_date_time, _local_date, _local_time)


# ---------- recursive values: arrays and inline tables ----------

_leaf_value = st.one_of(_string, _integer, _floating, _boolean, _date_time)

_ws = st.sampled_from(["", " ", "\t"])
_nl = st.sampled_from(["\n", "\r\n"])
_comment = st.builds(
    lambda c: "#" + c,
    st.text(
        alphabet=st.characters(blacklist_characters="\n\r", blacklist_categories=("Cs",)),
        max_size=12,
    ),
)


def _array_of(inner):
    elem = st.builds(
        lambda pre, v, post: pre + v + post,
        st.one_of(_ws, _nl, st.builds(lambda c: c + "\n", _comment)),
        inner,
        st.one_of(_ws, st.builds(lambda c: " " + c, _comment)),
    )
    body = st.lists(elem, max_size=4).map(lambda xs: (",".join(xs)))
    with_trailing = st.one_of(body, body.map(lambda b: b + ","))
    return st.builds(
        lambda lb, b, rb: "[" + lb + b + rb + "]",
        st.one_of(_ws, _nl),
        with_trailing,
        st.one_of(_ws, _nl),
    )


def _inline_table_of(inner):
    pair = st.builds(
        lambda k, v: k + " = " + v, _simple_key, inner
    )
    body = st.lists(pair, max_size=3).map(lambda xs: ", ".join(xs))
    with_trailing = st.one_of(body, body.map(lambda b: b + ","))
    return st.builds(
        lambda b: "{" + b + "}",
        with_trailing,
    )


_value = st.recursive(
    _leaf_value,
    lambda children: st.one_of(_array_of(children), _inline_table_of(children)),
    max_leaves=8,
)


# ---------- deep nesting band (1500-2048) ----------

_deep_depth = st.integers(min_value=1500, max_value=2048)


def _deep_array(depth):
    return "[" * depth + "]" * depth


_deep_array_strategy = _deep_depth.map(_deep_array)

_deep_inline_depth = st.integers(min_value=300, max_value=800)


def _deep_inline(depth):
    # nested inline tables: {a = {a = {... 1 ...}}}
    return "{a = " * depth + "1" + "}" * depth


_deep_inline_strategy = _deep_inline_depth.map(_deep_inline)


# ---------- key/value lines, tables ----------

_key_value = st.builds(
    lambda k, v: k + " = " + v, _key, _value
)

_comment_line = st.one_of(_comment, st.just(""))

_standard_table = st.builds(
    lambda k: "[" + k + "]", _key
)
_array_table = st.builds(
    lambda k: "[[" + k + "]]", _key
)


def _line_with_comment(expr):
    return st.builds(
        lambda e, c: e + c,
        expr,
        st.one_of(st.just(""), st.builds(lambda c: " " + c, _comment)),
    )


_expression = st.one_of(
    _line_with_comment(_key_value),
    _line_with_comment(_standard_table),
    _line_with_comment(_array_table),
    _comment,
)


def _document(exprs):
    return exprs.map(lambda xs: "\n".join(xs))


_document_strategy = st.lists(_expression, max_size=6).map(lambda xs: "\n".join(xs))


# ---------- malformed / near-valid inputs ----------

_malformed = st.one_of(
    # unterminated strings
    st.builds(lambda s: 'a = "' + s, st.text(alphabet="abc ", max_size=5)),
    st.builds(lambda s: "a = '" + s, st.text(alphabet="abc ", max_size=5)),
    st.builds(lambda s: 'a = """' + s, st.text(alphabet="abc\n", max_size=5)),
    # one missing / doubled delimiter
    st.just("a = [1, 2"),
    st.just("a = [1, 2]]"),
    st.just("a = {b = 1"),
    st.just("a = {b = 1}}"),
    st.just("[t"),
    st.just("[[t]"),
    st.just("[t]]"),
    st.just("a = 1 = 2"),
    # stray tokens
    st.just("a = @"),
    st.just("a = 1 2"),
    st.just("= 1"),
    st.just("a ="),
    st.just("a 1"),
    # newline inside inline table (rejected)
    st.just("a = {b = 1,\nc = 2}"),
    # invalid escape
    st.just('a = "\\q"'),
    st.just('a = "\\u12"'),
    # bare unicode key
    st.just("café = 1"),
    # value on next line
    st.just("a =\n1"),
    # duplicate keys / tables (rejected)
    st.just("a = 1\na = 2"),
    st.just("[t]\n[t]"),
    st.just("[[a]]\n[a]"),
    st.just("a.b = 1\na.b = 2"),
    st.just("a = {b = 1}\na = {b = 2}"),
)


# ---------- edge-case documents ----------

_edge = st.one_of(
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("# comment\n"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just('a = "x\x01y"'),
    st.just("# control \x01 char"),
    st.just("a = {b = 1,}"),
    st.just("a = 1979-02-30"),
    st.just("a = 1979-05-27 07:32:00Z"),
    st.just("a = 1e309"),
    st.just("a = 9223372036854775808"),
    st.just("a = -inf"),
    st.just("a = +nan"),
    st.just("a = 0xdead_beef"),
    st.just("a = 0o755"),
    st.just("a = 0b1010"),
    st.just("a = 1_000"),
    st.just("a = []"),
    st.just("a = {}"),
    st.just("a = [1, 2, 3,]"),
    st.just("a = [\n1,\n2,\n]"),
    st.just("a = [\n# c\n1,\n]"),
    st.just('a = "\\u0000"'),
    st.just('a = "\\U0001F600"'),
    st.just("a = 'raw\\text'"),
    st.just('a = """multi\nline"""'),
    st.just("a = '''multi\nline'''"),
    st.just("\t a = 1"),
    st.just("a = 1\r\nb = 2"),
    st.just("a = 1"),  # no trailing newline
    st.just("a = 1\n"),
    st.just("a = " + "k" * 10000),
    st.just("[super]\n[super.sub]"),
    st.just("[super.sub]\n[super]"),
    st.just('a = "tab\there"'),
    st.just('a = "quote\\"inside"'),
    _deep_array_strategy,
    _deep_inline_strategy,
)


# ---------- targeted coverage for missing productions ----------
# The run feedback shows BOOLEAN, bool_, and LOCAL_TIME were never accepted.
# Emit them richly and in context so the parser reaches those productions.

_bool_value = st.builds(lambda v: "a = " + v, _boolean)
_bool_value_nl = st.builds(lambda v: "a = " + v + "\n", _boolean)
_bool_in_array = st.builds(
    lambda xs: "a = [" + ", ".join(xs) + "]",
    st.lists(_boolean, min_size=1, max_size=4),
)
_bool_in_table = st.builds(
    lambda xs: "[" + "t" + "]\n" + "\n".join("k%d = %s" % (i, v) for i, v in enumerate(xs)),
    st.lists(_boolean, min_size=1, max_size=4),
)
_bool_in_inline = st.builds(
    lambda xs: "a = {" + ", ".join("k%d = %s" % (i, v) for i, v in enumerate(xs)) + "}",
    st.lists(_boolean, min_size=1, max_size=3),
)

_local_time_value = st.builds(lambda v: "a = " + v, _partial_time)
_local_time_value_nl = st.builds(lambda v: "a = " + v + "\n", _partial_time)
_local_time_in_array = st.builds(
    lambda xs: "a = [" + ", ".join(xs) + "]",
    st.lists(_partial_time, min_size=1, max_size=4),
)
_local_time_in_inline = st.builds(
    lambda xs: "a = {" + ", ".join("k%d = %s" % (i, v) for i, v in enumerate(xs)) + "}",
    st.lists(_partial_time, min_size=1, max_size=3),
)
_local_time_with_secfrac = st.builds(
    lambda t: "a = " + t,
    st.builds(
        lambda h, m, s, f: h + ":" + m + ":" + s + f,
        _hour, _minute, _second, _secfrac,
    ),
)

_missing_productions = st.one_of(
    _bool_value,
    _bool_value_nl,
    _bool_in_array,
    _bool_in_table,
    _bool_in_inline,
    _local_time_value,
    _local_time_value_nl,
    _local_time_in_array,
    _local_time_in_inline,
    _local_time_with_secfrac,
)


strategy = st.one_of(
    _document_strategy,
    _edge,
    _malformed,
    _missing_productions,
    st.builds(lambda v: "a = " + v, _value),
    st.builds(lambda v: "a = " + v + "\n", _value),
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 247,
    "reject": 94,
    "skip": 9
  },
  "acceptance_rate": 0.724,
  "max_nesting_depth": 3,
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
  "productions_gap": [
    "LOCAL_DATE_TIME"
  ],
  "cap_distance_mass": 0.0,
  "novelty": 46,
  "divergences": 119,
  "divergence_examples": [
    "b'a = 1979-02-30'",
    "b'a = 02:36:74.759686'",
    "b'a = [24:06:55, 82:99:79.8690, 80:76:65.181]'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.