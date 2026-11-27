Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- low level character classes ----------

# Characters allowed in a quoted basic string body (no NUL, no raw newline,
# no unescaped quote / backslash handled separately).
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

# control bytes we may embed raw in strings / comments (parser accepts them)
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
        # escaped newline (line continuation)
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
    # allow leading zeros (parser accepts them)
    digits = st.one_of(
        _dec_digits,
        st.text(alphabet="0123456789", min_size=1, max_size=3).map(lambda d: "0" * 3 + d),
        st.just("0"),
        st.just("007"),
    )
    # underscores variant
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

# We build the recursive value strategy with st.recursive so nesting depth
# is controlled. Depth is biased toward the interesting 1500-2048 band by
# occasionally emitting a deeply nested array.

_scalar_value = st.one_of(
    _string,
    _integer,
    _floating_point,
    _boolean,
    _date_time,
)

def _array_from(value):
    # array contents: zero or more values, optional trailing comma,
    # newlines / comments allowed inside arrays.
    sep = st.one_of(st.just(", "), st.just(","), st.just(",\n"), st.just(" ,\n  "))
    inner = st.lists(value, max_size=4)
    def build(vals):
        if not vals:
            return "[]"
        body = ", ".join(vals)
        if st.booleans is None:  # never true; keep static analyzers quiet
            pass
        return "[" + body + "]"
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

# recursive value strategy
_value = st.recursive(
    _scalar_value,
    lambda children: st.one_of(
        _array_from(children),
        _inline_table_from(children),
    ),
    max_leaves=20,
)

# A dedicated deeply nested array generator for the depth band.
def _deep_array(depth):
    return st.just("[" * depth + "1" + "]" * depth)

_deep_array_strategy = st.integers(min_value=1500, max_value=2048).flatmap(_deep_array)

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
    doc = lines.map(build)
    # occasionally prepend a deeply nested array value line
    return st.one_of(doc, st.builds(lambda d: d, doc))

# ---------- malformed / near-valid inputs ----------

def _malformed():
    good = _key_value()
    variants = st.one_of(
        # missing closing delimiter
        good.map(lambda s: s + "["),
        good.map(lambda s: s + "{"),
        # doubled delimiter
        good.map(lambda s: s + "]]"),
        good.map(lambda s: s + "}}"),
        # unterminated string
        st.builds(lambda k: k + ' = "abc', _key),
        st.builds(lambda k: k + " = 'abc", _key),
        # stray token
        st.just("= 1"),
        st.just("[[[["),
        st.just("]]]]"),
        st.just("key = = 1"),
        st.just("key value"),
        st.just("\x01\x02\x03"),
        # invalid escape
        st.builds(lambda k: k + ' = "\\q"', _key),
        # value on next line
        st.builds(lambda k: k + " =\n1", _key),
    )
    return variants

# ---------- top-level strategy ----------

_document_strategy = _document()

strategy = st.one_of(
    _document_strategy,
    _deep_array_strategy,
    _malformed(),
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 31,
    "reject": 319
  },
  "acceptance_rate": 0.089,
  "max_nesting_depth": 6,
  "productions_accepted": [
    "BASIC_STRING",
    "COMMENT",
    "DEC_INT",
    "LITERAL_STRING",
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "NL",
    "OCT_INT",
    "UNQUOTED_KEY",
    "array_",
    "array_table",
    "array_values",
    "comment",
    "comment_or_nl",
    "document",
    "dotted_key",
    "expression",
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
    "floating_point",
    "bool_",
    "date_time",
    "BOOLEAN",
    "FLOAT",
    "INF",
    "NAN",
    "HEX_INT",
    "BIN_INT",
    "OFFSET_DATE_TIME",
    "LOCAL_DATE_TIME",
    "LOCAL_DATE",
    "LOCAL_TIME"
  ],
  "cap_distance_mass": 0.0,
  "novelty": 17,
  "divergences": 19,
  "divergence_examples": [
    "b'[[\\'\\x01\\xf2\\xb3\\x8e\\x97\\'.\\'\\x07\\'.t-]]\\n\"\" = [[+0, 0o626], 0o206, {I0 = 0o0}]\\n[[0]]'",
    "b'[[\\'\\x01\\xf2\\xb3\\x8e\\x97\\'.\\'\\x07\\'.t-]]\\n\"\" = [[+0, 0o626], 0o206, {I0 = 0o0}]\\n[[626]]'",
    "b\"[['\\x01\\xf2\\xb3\\x8e\\x97'.0]]\""
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.