Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- basic character / text building blocks ----------

_raw_str_chars = st.one_of(
    st.characters(min_codepoint=1, max_codepoint=0x10FFFF),
    st.sampled_from(["\t", "\x01", "\x07", "\x1f", "\x7f", "\r"]),
)

def _text(min_size=0, max_size=20):
    return st.text(alphabet=_raw_str_chars, min_size=min_size, max_size=max_size)

_hex = st.sampled_from("0123456789abcdefABCDEF")
_hex4 = st.tuples(*([_hex] * 4)).map(lambda t: "".join(t))
_hex8 = st.tuples(*([_hex] * 8)).map(lambda t: "".join(t))

_simple_esc = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_unicode_esc = _hex4.map(lambda h: "\\u" + h)
_ex_unicode_esc = _hex8.map(lambda h: "\\U" + h)
_esc = st.one_of(_simple_esc, _unicode_esc, _ex_unicode_esc)

# ---------- strings, all four quoting forms ----------

def _basic_string_body():
    return st.one_of(
        _text(0, 12),
        _esc,
        st.tuples(_text(0, 6), _esc, _text(0, 6)).map(lambda t: "".join(t)),
    )

_basic_string = _basic_string_body().map(lambda s: '"' + s + '"')

_literal_char = st.one_of(
    st.characters(min_codepoint=1, max_codepoint=0x10FFFF).filter(
        lambda c: c not in ("'", "\n", "\x00")
    ),
    st.sampled_from(["\t", "\x01", "\r"]),
)
_literal_string = st.text(alphabet=_literal_char, max_size=15).map(
    lambda s: "'" + s + "'"
)

_ml_basic_char = st.one_of(
    st.characters(min_codepoint=1, max_codepoint=0x10FFFF).filter(
        lambda c: c not in ('"', "\\", "\x00")
    ),
    st.sampled_from(["\n", "\r", "\t", "\x01", " "]),
)
_ml_esc = st.one_of(_esc, st.sampled_from(["\\\n", "\\\r\n"]))
_ml_basic_body = st.one_of(
    st.text(alphabet=_ml_basic_char, max_size=20),
    st.tuples(
        st.text(alphabet=_ml_basic_char, max_size=8),
        _ml_esc,
        st.text(alphabet=_ml_basic_char, max_size=8),
    ).map(lambda t: "".join(t)),
)
_ml_basic_string = _ml_basic_body.map(lambda s: '"""' + s + '"""')

# multiline literal: ''' ... ''' — allow single quotes as long as no triple
_ml_lit_char = st.one_of(
    st.characters(min_codepoint=1, max_codepoint=0x10FFFF).filter(
        lambda c: c not in ("'", "\x00")
    ),
    st.sampled_from(["\n", "\r", "\t", " ", '"', "\\"]),
)
_ml_lit_body = st.one_of(
    st.text(alphabet=_ml_lit_char, max_size=20),
    st.text(alphabet=_ml_lit_char, max_size=20).map(lambda s: s + "\n" + s),
)
_ml_literal_string = _ml_lit_body.map(lambda s: "'''" + s + "'''")

_string_value = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string
)

# ---------- numbers ----------

_digit = st.sampled_from("0123456789")
_digit19 = st.sampled_from("123456789")
_hexd = st.sampled_from("0123456789abcdefABCDEF")
_octd = st.sampled_from("01234567")
_bind = st.sampled_from("01")

def _digits_with_underscores(alphabet, min_len=1, max_len=12):
    first = st.sampled_from(alphabet)
    rest = st.lists(
        st.one_of(
            st.sampled_from(alphabet),
            st.tuples(st.sampled_from(alphabet), st.sampled_from(alphabet)).map(
                lambda t: t[0] + "_" + t[1]
            ),
        ),
        min_size=0,
        max_size=max_len,
    ).map(lambda parts: "".join(parts))
    return st.tuples(first, rest).map(lambda t: t[0] + t[1])

_dec_int = st.one_of(
    _digits_with_underscores("0123456789", 1, 15),
    st.tuples(_digit19, _digits_with_underscores("0123456789", 1, 15)).map(
        lambda t: t[0] + t[1]
    ),
    st.tuples(st.just("0"), _digits_with_underscores("0123456789", 1, 6)).map(
        lambda t: t[0] + t[1]
    ),
    st.sampled_from(
        [
            "0",
            "1",
            "-1",
            "+1",
            "9223372036854775807",
            "-9223372036854775808",
            "9223372036854775808",
            "-9223372036854775809",
            "123456789012345678901234567890",
            "0" * 20,
            "007",
            "000",
        ]
    ),
)
_signed_dec_int = st.one_of(
    _dec_int,
    st.tuples(st.sampled_from(["+", "-"]), _dec_int).map(lambda t: t[0] + t[1]),
)

_hex_int = st.tuples(
    st.just("0x"), _digits_with_underscores("0123456789abcdefABCDEF", 1, 16)
).map(lambda t: t[0] + t[1])
_oct_int = st.tuples(
    st.just("0o"), _digits_with_underscores("01234567", 1, 16)
).map(lambda t: t[0] + t[1])
_bin_int = st.tuples(
    st.just("0b"), _digits_with_underscores("01", 1, 16)
).map(lambda t: t[0] + t[1])

_integer_value = st.one_of(_signed_dec_int, _hex_int, _oct_int, _bin_int)

_exp_part = st.tuples(
    st.sampled_from(["e", "E"]),
    st.one_of(st.just(""), st.sampled_from(["+", "-"])),
    _digits_with_underscores("0123456789", 1, 6),
).map(lambda t: t[0] + t[1] + t[2])

_frac_part = st.tuples(
    st.just("."), _digits_with_underscores("0123456789", 1, 10)
).map(lambda t: t[0] + t[1])

_float_value = st.one_of(
    st.tuples(_signed_dec_int, _exp_part).map(lambda t: t[0] + t[1]),
    st.tuples(_signed_dec_int, _frac_part).map(lambda t: t[0] + t[1]),
    st.tuples(_signed_dec_int, _frac_part, _exp_part).map(
        lambda t: t[0] + t[1] + t[2]
    ),
    st.tuples(_signed_dec_int, st.just(".")).map(lambda t: t[0] + t[1]),
    st.tuples(st.just("."), _digits_with_underscores("0123456789", 1, 6)).map(
        lambda t: t[0] + t[1]
    ),
    st.sampled_from(["1e309", "-1e309", "1e-400", "0.0", "-0.0", "1_000.5"]),
)

_inf_nan = st.one_of(
    st.just("inf"),
    st.just("+inf"),
    st.just("-inf"),
    st.just("nan"),
    st.just("+nan"),
    st.just("-nan"),
)

# ---------- booleans ----------

_bool_value = st.sampled_from(["true", "false"])

# ---------- date-times ----------

_d2 = st.tuples(_digit, _digit).map(lambda t: t[0] + t[1])
_d4 = st.tuples(_digit, _digit, _digit, _digit).map(lambda t: "".join(t))

_year = st.one_of(_d4, st.sampled_from(["0000", "1979", "9999"]))
_month = st.one_of(_d2, st.sampled_from(["00", "01", "12", "13", "99"]))
_day = st.one_of(_d2, st.sampled_from(["00", "01", "28", "30", "31", "32", "99"]))
_hour = st.one_of(_d2, st.sampled_from(["00", "23", "24", "99"]))
_minute = st.one_of(_d2, st.sampled_from(["00", "59", "60", "99"]))
_second = st.one_of(_d2, st.sampled_from(["00", "59", "60", "99"]))

_full_date = st.tuples(_year, st.just("-"), _month, st.just("-"), _day).map(
    lambda t: "".join(t)
)
_secfrac = st.tuples(
    st.just("."), st.lists(_digit, min_size=1, max_size=9).map("".join)
).map(lambda t: t[0] + t[1])
_partial_time = st.tuples(
    _hour, st.just(":"), _minute, st.just(":"), _second, st.one_of(st.just(""), _secfrac)
).map(lambda t: "".join(t))
_offset = st.one_of(
    st.just("Z"),
    st.just("z"),
    st.tuples(
        st.sampled_from(["+", "-"]), _hour, st.just(":"), _minute
    ).map(lambda t: "".join(t)),
)
_delim = st.sampled_from(["T", "t", " "])

_offset_date_time = st.tuples(
    _full_date, _delim, _partial_time, _offset
).map(lambda t: "".join(t))
_local_date_time = st.tuples(_full_date, _delim, _partial_time).map(
    lambda t: "".join(t)
)
_local_date = _full_date
_local_time = _partial_time

_date_time_value = st.one_of(
    _offset_date_time, _local_date_time, _local_date, _local_time
)

# ---------- keys ----------

_unquoted_key_char = st.sampled_from(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
)
_unquoted_key = st.text(alphabet=_unquoted_key_char, min_size=1, max_size=20)

_quoted_key = st.one_of(_basic_string, _literal_string)

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(
    lambda ks: ".".join(ks)
)

_key = st.one_of(_simple_key, _dotted_key)

# ---------- recursive values ----------

_simple_value = st.one_of(
    _string_value,
    _integer_value,
    _float_value,
    _inf_nan,
    _bool_value,
    _date_time_value,
)

def _value_strategy():
    return st.recursive(
        _simple_value,
        lambda children: st.one_of(
            _array_from(children),
            _inline_table_from(children),
        ),
        max_leaves=40,
    )

def _array_from(children):
    many = st.lists(children, min_size=0, max_size=5)
    trailing = st.booleans()
    return st.tuples(many, trailing).map(
        lambda t: _array_join(t[0], t[1])
    )

def _array_join(items, trailing_comma):
    if not items:
        return "[]"
    body = ", ".join(items)
    if trailing_comma:
        body += ","
    return "[" + body + "]"

def _inline_table_from(children):
    pair = st.tuples(_key, children).map(lambda t: t[0] + " = " + t[1])
    pairs = st.lists(pair, min_size=0, max_size=4)
    trailing = st.booleans()
    return st.tuples(pairs, trailing).map(
        lambda t: _inline_join(t[0], t[1])
    )

def _inline_join(pairs, trailing_comma):
    if not pairs:
        return "{}"
    body = ", ".join(pairs)
    if trailing_comma:
        body += ","
    return "{" + body + "}"

_value = _value_strategy()

# ---------- statements / document ----------

_comment = st.one_of(
    st.just(""),
    st.text(
        alphabet=st.characters(min_codepoint=1, max_codepoint=0x10FFFF).filter(
            lambda c: c != "\n" and c != "\x00"
        ),
        max_size=30,
    ).map(lambda s: "#" + s),
)

_key_value = st.tuples(_key, _value, _comment).map(
    lambda t: t[0] + " = " + t[1] + ((" " + t[2]) if t[2] else "")
)

_standard_table = _key.map(lambda k: "[" + k + "]")
_array_table = _key.map(lambda k: "[[" + k + "]]")

_expression = st.one_of(
    _key_value,
    _standard_table,
    _array_table,
    _comment,
)

def _join_lines(lines):
    return "\n".join(lines)

_document = st.lists(_expression, min_size=0, max_size=8).map(_join_lines)

# ---------- targeted value documents (ensure every value production) ----------

def _value_doc(v):
    return "k = " + v

_targeted_values = st.sampled_from([
    # HEX_INT
    "0x0", "0x1", "0xDEADBEEF", "0xdead_beef", "0xFFFFFFFFFFFFFFFF",
    # OCT_INT
    "0o0", "0o7", "0o755", "0o7_5_5", "0o7777777777777777",
    # BIN_INT
    "0b0", "0b1", "0b1010", "0b1_0_1", "0b1111111111111111",
    # FLOAT
    "1.0", "0.0", "-0.0", "1e10", "1E10", "1e+10", "1e-10",
    "3.14", "-3.14", "1.5e3", "1.5E-3", "1_000.5", "6.626e-34",
    "1e309", "-1e309", "1e-400", "0.1", "1.", ".5",
    # INF / NAN
    "inf", "+inf", "-inf", "nan", "+nan", "-nan",
    # BOOLEAN
    "true", "false",
    # date-times
    "1979-05-27T07:32:00Z",
    "1979-05-27T00:32:00-07:00",
    "1979-05-27T00:32:00.999999-07:00",
    "1979-05-27 07:32:00Z",
    "1979-05-27t07:32:00z",
    "1979-05-27T07:32:00",
    "1979-05-27",
    "07:32:00",
    "07:32:00.5",
    # ML_LITERAL_STRING
    "'''abc'''",
    "'''line1\nline2'''",
    "'''quote ' inside'''",
    # ML_BASIC_STRING
    '"""abc"""',
    '"""line1\nline2"""',
    '"""esc \\t \\u00e9"""',
    # BASIC_STRING
    '"hello"', '"\\u00e9"', '"\\U0001F600"', '"a\\tb"',
    # LITERAL_STRING
    "'hello'", "'a b c'",
    # arrays / inline
    "[]", "[1, 2, 3]", "[1, [2, [3]]]", "{}", "{a = 1}", "{a = 1, b = 2}",
])

_targeted_doc = _targeted_values.map(_value_doc)

# ---------- malformed / near-valid variants ----------

_malformed = st.one_of(
    _text(0, 10).map(lambda s: 'k = "' + s),
    _text(0, 10).map(lambda s: "k = '" + s),
    _value.map(lambda v: "k = [" + v),
    _value.map(lambda v: "k = [[" + v + "]]"),
    st.sampled_from(
        [
            "k = = 1",
            "k 1",
            "= 1",
            "k = ",
            "[k",
            "[[k]",
            "k = {a = 1",
            "k = {a = 1,,}",
            "k = [1 2]",
            "k = 1 2",
            "k = tru",
            "k = \"\\q\"",
            "k = 1\nextra",
            "k = [1,\n2",
            "@@@",
            "k = 0x",
            "k = 0o8",
            "k = 0b2",
        ]
    ),
    _key_value.map(lambda kv: kv + " }").filter(lambda s: "{" in s),
)

# ---------- deep nesting band (1500-2048) ----------

def _deep_array(depth):
    return "[" * depth + "]" * depth

def _deep_inline(depth):
    return "{" + "{" * (depth - 1) + "}" * (depth - 1) + "}"

_deep = st.one_of(
    st.integers(min_value=1500, max_value=2048).map(
        lambda d: "deep = " + _deep_array(d)
    ),
    st.integers(min_value=1500, max_value=2048).map(
        lambda d: "deep = " + _deep_array(d) + "\n"
    ),
    st.integers(min_value=2, max_value=64).map(
        lambda d: "deep = " + _deep_inline(d)
    ),
)

# ---------- top-level strategy ----------

_document_variants = st.one_of(
    _document,
    _targeted_doc,
    st.tuples(_document, _deep).map(lambda t: t[0] + "\n" + t[1]),
    _deep,
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("# c1\n# c2\n"),
    _document.map(lambda d: d.replace("\n", "\r\n")),
    _document.map(lambda d: "\t" + d.replace("\n", "\n\t")),
    _document.map(lambda d: d if d.endswith("\n") else d + "\n"),
    _malformed,
    st.just("k" * 10000 + " = 1"),
    st.just('"" = 1'),
)

strategy = _document_variants
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 83,
    "reject": 267
  },
  "acceptance_rate": 0.237,
  "max_nesting_depth": 2047,
  "productions_accepted": [
    "BASIC_STRING",
    "BIN_INT",
    "COMMENT",
    "DEC_INT",
    "FLOAT",
    "HEX_INT",
    "LITERAL_STRING",
    "NAN",
    "NL",
    "OFFSET_DATE_TIME",
    "UNQUOTED_KEY",
    "array_",
    "array_table",
    "array_values",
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
    "bool_",
    "inline_table_keyvals_non_empty",
    "BOOLEAN",
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "INF",
    "OCT_INT",
    "LOCAL_DATE_TIME",
    "LOCAL_DATE",
    "LOCAL_TIME"
  ],
  "cap_distance_mass": 0.217,
  "novelty": 38,
  "divergences": 58,
  "divergence_examples": [
    "b'\\ndeep = [[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[['",
    "b'[\"\\\\uf901\"]\\r\\n\"\\xc2\\x95\\xc3\\x98p\\xc3\\x94p\\xc2\\xb2\\\\uc755TeL\\xc2\\xaa\" = [] #'",
    "b'[\"\\\\uf701\"]\\r\\n\"\\xc2\\x95\\xc3\\x98p\\xc3\\x94p\\xc2\\xb2\\\\uc755TeL\\xc2\\xaa\" = [] #'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.