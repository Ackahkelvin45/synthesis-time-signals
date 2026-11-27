Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- low level character classes ----------

_basic_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\x00\"\\\n\r",
)

_literal_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\x00'\n\r",
)

_ml_basic_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\x00\\",
)

_ml_literal_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\x00",
)

_control_byte = st.sampled_from(["\x01", "\x02", "\x07", "\x08", "\x0b", "\x0c", "\x1b", "\x1f", "\x7f"])

# ---------- escapes ----------

_short_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)

_unicode_escape = st.one_of(
    _hex4.map(lambda h: "\\u" + h),
    _hex8.map(lambda h: "\\U" + h),
)

_escape = st.one_of(_short_escapes, _unicode_escape)

# ---------- strings (four quoting forms) ----------

def _basic_string():
    body = st.one_of(
        _basic_char,
        _escape,
        _control_byte,
        st.just("\t"),
    )
    inner = st.lists(body, max_size=8).map("".join)
    return inner.map(lambda s: '"' + s + '"')

def _literal_string():
    body = st.one_of(_literal_char, _control_byte, st.just("\t"))
    inner = st.lists(body, max_size=8).map("".join)
    return inner.map(lambda s: "'" + s + "'")

def _ml_basic_string():
    body = st.one_of(
        _ml_basic_char,
        _escape,
        _control_byte,
        st.just("\t"),
        st.just("\n"),
        st.just("\r\n"),
        st.just("\\\n"),
        st.just("\\\r\n"),
    )
    inner = st.lists(body, max_size=10).map("".join)
    return inner.map(lambda s: '"""' + s + '"""')

def _ml_literal_string():
    body = st.one_of(
        _ml_literal_char,
        _control_byte,
        st.just("\t"),
        st.just("\n"),
        st.just("\r\n"),
    )
    inner = st.lists(body, max_size=10).map("".join)
    return inner.map(lambda s: "'''" + s + "'''")

_string = st.one_of(
    _basic_string(),
    _literal_string(),
    _ml_basic_string(),
    _ml_literal_string(),
)

# ---------- integers ----------

_dec_digits = st.text(alphabet="0123456789", min_size=1, max_size=20)

def _dec_int():
    sign = st.sampled_from(["", "", "+", "-"])
    digits = st.one_of(
        _dec_digits,
        st.text(alphabet="0123456789", min_size=1, max_size=3).map(lambda d: "0" * 3 + d),
        st.just("0"),
        st.just("007"),
    )
    under = st.builds(
        lambda a, b: a + "_" + b,
        st.text(alphabet="123456789", min_size=1, max_size=6),
        st.text(alphabet="0123456789", min_size=1, max_size=6),
    )
    return st.tuples(sign, st.one_of(digits, under)).map(lambda t: t[0] + t[1])

def _hex_int():
    body = st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=20)
    return body.map(lambda b: "0x" + b)

def _oct_int():
    body = st.text(alphabet="01234567", min_size=1, max_size=20)
    return body.map(lambda b: "0o" + b)

def _bin_int():
    body = st.text(alphabet="01", min_size=1, max_size=20)
    return body.map(lambda b: "0b" + b)

_integer = st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

# ---------- floats ----------

def _float():
    sign = st.sampled_from(["", "", "+", "-"])
    frac = st.builds(
        lambda a, b: a + "." + b,
        st.text(alphabet="0123456789", min_size=0, max_size=6),
        st.text(alphabet="0123456789", min_size=0, max_size=6),
    )
    exp = st.builds(
        lambda e, s, d: e + s + d,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.text(alphabet="0123456789", min_size=1, max_size=3),
    )
    base = st.one_of(
        frac,
        st.builds(lambda f, e: f + e, frac, exp),
        st.builds(lambda a, e: a + e, st.text(alphabet="0123456789", min_size=1, max_size=3), exp),
        st.just("1."),
        st.just(".5"),
        st.just("1e309"),
        st.just("0.0"),
    )
    return st.tuples(sign, base).map(lambda t: t[0] + t[1])

_inf_nan = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

_floating_point = st.one_of(_float(), _inf_nan)

# ---------- booleans ----------

_boolean = st.sampled_from(["true", "false"])

# ---------- date-times ----------

def _two():
    return st.text(alphabet="0123456789", min_size=2, max_size=2)

def _four():
    return st.text(alphabet="0123456789", min_size=4, max_size=4)

_date = st.builds(
    lambda y, m, d: y + "-" + m + "-" + d,
    _four(), _two(), _two(),
)

_time_partial = st.builds(
    lambda h, mi, s: h + ":" + mi + ":" + s,
    _two(), _two(), _two(),
)

_secfrac = st.builds(
    lambda d: "." + d,
    st.text(alphabet="0123456789", min_size=1, max_size=6),
)

_offset = st.one_of(
    st.just("Z"),
    st.builds(
        lambda s, h, m: s + h + ":" + m,
        st.sampled_from(["+", "-"]), _two(), _two(),
    ),
)

_local_date = _date
_local_time = st.builds(
    lambda t, f: t + f,
    _time_partial,
    st.one_of(st.just(""), _secfrac),
)
_local_date_time = st.builds(
    lambda d, sep, t: d + sep + t,
    _date,
    st.sampled_from(["T", "t", " "]),
    _local_time,
)
_offset_date_time = st.builds(
    lambda d, sep, t, o: d + sep + t + o,
    _date,
    st.sampled_from(["T", "t", " "]),
    st.builds(lambda tp, f: tp + f, _time_partial, st.one_of(st.just(""), _secfrac)),
    _offset,
)

_date_time = st.one_of(
    _offset_date_time,
    _local_date_time,
    _local_date,
    _local_time,
)

# ---------- keys ----------

_unquoted_key_char = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)

_unquoted_key = st.text(alphabet=_unquoted_key_char, min_size=1, max_size=8)

_quoted_key = st.one_of(_basic_string(), _literal_string())

_simple_key = st.one_of(_unquoted_key, _quoted_key)

def _dotted_key():
    return st.lists(_simple_key, min_size=2, max_size=3).map(lambda ks: ".".join(ks))

_key = st.one_of(_simple_key, _dotted_key())

# ---------- recursive values (arrays / inline tables) ----------

_scalar_value = st.one_of(
    _string,
    _integer,
    _floating_point,
    _boolean,
    _date_time,
)

def _array_from(value):
    inner = st.lists(value, max_size=4)
    def build(vals):
        if not vals:
            return "[]"
        return "[" + ", ".join(vals) + "]"
    return inner.map(build)

def _inline_table_from(value):
    def entry():
        return st.builds(
            lambda k, v: k + " = " + v,
            _key,
            value,
        )
    entries = st.lists(entry(), max_size=4)
    def build(es):
        if not es:
            return "{}"
        return "{" + ", ".join(es) + "}"
    return entries.map(build)

_value = st.recursive(
    _scalar_value,
    lambda children: st.one_of(
        _array_from(children),
        _inline_table_from(children),
    ),
    max_leaves=20,
)

# ---------- key/value lines, tables, documents ----------

def _key_value():
    return st.builds(
        lambda k, v: k + " = " + v,
        _key,
        _value,
    )

def _comment():
    body = st.text(
        alphabet=st.characters(
            blacklist_characters="\x00\n\r",
            blacklist_categories=("Cs",),
        ),
        max_size=10,
    )
    return body.map(lambda b: "#" + b)

def _standard_table():
    return st.builds(lambda k: "[" + k + "]", _key)

def _array_table():
    return st.builds(lambda k: "[[" + k + "]]", _key)

def _line():
    return st.one_of(
        _key_value(),
        _standard_table(),
        _array_table(),
        _comment(),
    )

def _document():
    lines = st.lists(_line(), min_size=0, max_size=6)
    def build(ls):
        if not ls:
            return ""
        return "\n".join(ls)
    return lines.map(build)

# ---------- malformed / near-valid inputs ----------

def _malformed():
    good = _key_value()
    variants = st.one_of(
        good.map(lambda s: s + "["),
        good.map(lambda s: s + "{"),
        good.map(lambda s: s + "]]"),
        good.map(lambda s: s + "}}"),
        st.builds(lambda k: k + ' = "abc', _key),
        st.builds(lambda k: k + " = 'abc", _key),
        st.just("= 1"),
        st.just("[[[["),
        st.just("]]]]"),
        st.just("key = = 1"),
        st.just("key value"),
        st.just("\x01\x02\x03"),
        st.builds(lambda k: k + ' = "\\q"', _key),
        st.builds(lambda k: k + " =\n1", _key),
    )
    return variants

# ---------- top-level strategy ----------

# Productions the parser previously never accepted. We construct fully
# valid documents (single key/value lines) that target exactly these
# missing productions so the parser is exercised on them.
def _targeted_line():
    return st.builds(
        lambda k, v: k + " = " + v,
        _unquoted_key,
        st.one_of(
            # BOOLEAN / bool_
            _boolean,
            # FLOAT
            st.one_of(
                st.just("1.0"),
                st.just("0.5"),
                st.just("1e10"),
                st.just("1.5e-3"),
                st.just("+1.0"),
                st.just("-0.25"),
            ),
            # NAN
            st.just("nan"),
            # INF
            st.just("inf"),
            # DEC_INT
            st.one_of(
                st.just("0"),
                st.just("42"),
                st.just("+7"),
                st.just("-3"),
                st.just("1_000"),
            ),
            # HEX_INT
            st.just("0xdeadBEEF"),
            # ML_LITERAL_STRING
            st.just("'''abc'''"),
            st.just("'''multi\nline'''"),
            # LOCAL_DATE
            st.just("1979-05-27"),
            # LOCAL_DATE_TIME
            st.just("1979-05-27T07:32:00"),
            st.just("1979-05-27T07:32:00.999"),
            # OFFSET_DATE_TIME
            st.just("1979-05-27T07:32:00Z"),
            st.just("1979-05-27T00:32:00-07:00"),
        ),
    )

def _targeted_document():
    lines = st.lists(_targeted_line(), min_size=1, max_size=4)
    return lines.map(lambda ls: "\n".join(ls))

# Weight the strategy toward well-formed documents that exercise the
# scalar productions the parser currently never accepts (floats, bools,
# date-times, hex/bin ints) while keeping some structural variety.
_rich_scalar = st.one_of(
    _floating_point,
    _boolean,
    _date_time,
    _hex_int(),
    _bin_int(),
    _integer,
    _string,
)

def _rich_key_value():
    return st.builds(
        lambda k, v: k + " = " + v,
        _key,
        st.one_of(_rich_scalar, _value),
    )

def _rich_line():
    return st.one_of(
        _rich_key_value(),
        _standard_table(),
        _array_table(),
        _comment(),
    )

def _rich_document():
    lines = st.lists(_rich_line(), min_size=1, max_size=6)
    return lines.map(lambda ls: "\n".join(ls))

strategy = st.one_of(
    _targeted_document(),
    _rich_document(),
    _document(),
    _malformed(),
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 44,
    "reject": 306
  },
  "acceptance_rate": 0.126,
  "max_nesting_depth": 7,
  "productions_accepted": [
    "BASIC_STRING",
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
    "NAN",
    "BIN_INT"
  ],
  "cap_distance_mass": 0.0,
  "novelty": 30,
  "divergences": 13,
  "divergence_examples": [
    "b'[\\'\\t\\']\\n[\\'\\xc3\\xa6\\t\\'.f.\\'\\xc3\\xa6\\t\\']\\n\\'\\xc3\\x90\\t\\x1f\\' = {\"\\\\r\" = false}\\n[[su9Pf]]\\n#\\xc2\\x9eP\\xf2\\xad\\x9c\\xad'",
    "b'[\\'\\t\\']\\n[\\'\\xc3\\xa6\\t\\'.f.\\'\\xc3\\xa6\\t\\']\\n\\'\\xc3\\xa6\\t\\x1f\\' = {\"\\\\r\" = false}\\n[[su9Pf]]\\n#\\xc2\\x9eP\\xf2\\xad\\x9c\\xad'",
    "b'[\\'\\xc3\\xa6\\t\\x1f\\']\\n[\\'\\xc3\\xa6\\t\\'.f.\\'\\xc3\\xa6\\t\\']\\n\\'\\xc3\\xa6\\t\\x1f\\' = {\"\\\\r\" = false}\\n[[su9Pf]]\\n#\\xc2\\x9eP\\xf2\\xad\\x9c\\xad'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.