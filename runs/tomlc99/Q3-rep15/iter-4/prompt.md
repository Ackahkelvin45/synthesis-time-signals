Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st

# ---------- small helpers ----------

def _join(parts):
    return "".join(parts)

# Basic building blocks for text content (never raw NUL).
_ascii_print = st.characters(min_codepoint=0x20, max_codepoint=0x7E)
_ctrl = st.characters(min_codepoint=0x00, max_codepoint=0x1F)
_nonascii = st.characters(min_codepoint=0xA0, max_codepoint=0x2FFF)
_unicode_high = st.characters(min_codepoint=0x10000, max_codepoint=0x10FFFF)

def _no_nul_chars():
    return st.one_of(_ascii_print, _ctrl, _nonascii, _unicode_high).filter(
        lambda c: c != "\x00"
    )

_safe_char = _no_nul_chars()

# ---------- strings ----------

_esc_simple = st.sampled_from(list('"\\/bfnrt'))
_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)

_escape = st.one_of(
    _esc_simple.map(lambda c: "\\" + c),
    _hex4.map(lambda h: "\\u" + h),
    _hex8.map(lambda h: "\\U" + h),
    st.just("\\u0000"),
)

_basic_inner_char = st.one_of(
    _safe_char.filter(lambda c: c not in '"\\\n'),
    _escape,
)

_basic_string = st.builds(
    lambda inner: '"' + inner + '"',
    st.lists(_basic_inner_char, max_size=12).map(_join),
)

_literal_inner_char = _safe_char.filter(lambda c: c not in "'\n")
_literal_string = st.builds(
    lambda inner: "'" + inner + "'",
    st.lists(_literal_inner_char, max_size=12).map(_join),
)

_ml_basic_inner_char = st.one_of(
    _safe_char.filter(lambda c: c not in '"\\'),
    _escape,
    st.just("\\\n"),
    st.just('"'),
    st.just('""'),
)
_ml_basic_string = st.builds(
    lambda inner: '"""' + inner + '"""',
    st.lists(_ml_basic_inner_char, max_size=8).map(_join),
)

_ml_literal_inner_char = st.one_of(
    _safe_char.filter(lambda c: c != "'"),
    st.just("'"),
    st.just("''"),
)
_ml_literal_string = st.builds(
    lambda inner: "'''" + inner + "'''",
    st.lists(_ml_literal_inner_char, max_size=8).map(_join),
)

_any_string = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string
)

# ---------- keys ----------

_unquoted_key = st.text(
    alphabet=st.characters(
        whitelist_categories=("Lu", "Ll", "Nd"),
    ).filter(lambda c: c.isascii()),
    min_size=1,
    max_size=8,
).filter(lambda s: all(ch.isalnum() or ch in "-_" for ch in s))

_quoted_key = st.one_of(_basic_string, _literal_string)

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.builds(
    lambda parts: ".".join(parts),
    st.lists(_simple_key, min_size=2, max_size=3),
)

_key = st.one_of(_simple_key, _dotted_key)

# ---------- numbers ----------

_digit = st.integers(min_value=0, max_value=9).map(str)
_digit_1_9 = st.integers(min_value=1, max_value=9).map(str)

_dec_simple = st.one_of(
    _digit,
    st.builds(lambda a, b: a + b, _digit_1_9, st.lists(_digit, min_size=1, max_size=6).map(_join)),
)

_dec_underscore = st.builds(
    lambda head, tail: head + "_" + "_".join(tail),
    _digit_1_9,
    st.lists(_digit, min_size=1, max_size=5),
)

_dec_int_body = st.one_of(_dec_simple, _dec_underscore)

_dec_int = st.builds(
    lambda sign, body: sign + body,
    st.sampled_from(["", "+", "-"]),
    _dec_int_body,
)

_dec_int_leading_zero = st.builds(
    lambda sign, body: sign + body,
    st.sampled_from(["", "+", "-"]),
    st.lists(_digit, min_size=1, max_size=6).map(_join),
)

_hex_digit = st.sampled_from(list("0123456789abcdefABCDEF"))
_hex_int = st.builds(
    lambda body: "0x" + body,
    st.lists(_hex_digit, min_size=1, max_size=8).map(_join),
)

_oct_digit = st.sampled_from(list("01234567"))
_oct_int = st.builds(
    lambda body: "0o" + body,
    st.lists(_oct_digit, min_size=1, max_size=8).map(_join),
)

_bin_digit = st.sampled_from(list("01"))
_bin_int = st.builds(
    lambda body: "0b" + body,
    st.lists(_bin_digit, min_size=1, max_size=8).map(_join),
)

_integer = st.one_of(_dec_int, _dec_int_leading_zero, _hex_int, _oct_int, _bin_int)

# floats
_frac_digits = st.lists(_digit, min_size=1, max_size=5).map(_join)
_exp_part = st.builds(
    lambda e, sign, digits: e + sign + digits,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.lists(_digit, min_size=1, max_size=4).map(_join),
)

_float_forms = st.one_of(
    st.builds(lambda i, f: i + "." + f, _dec_int_body, _frac_digits),
    st.builds(lambda i, f, e: i + "." + f + e, _dec_int_body, _frac_digits, _exp_part),
    st.builds(lambda i, e: i + e, _dec_int_body, _exp_part),
    st.builds(lambda i: i + ".", _dec_int_body),
    st.builds(lambda f: "." + f, _frac_digits),
)

_float = st.one_of(
    _float_forms,
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
)

# ---------- booleans ----------

_boolean = st.sampled_from(["true", "false"])

# ---------- date-times ----------

_year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
_month = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_day = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_hour = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_minute = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_second = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)

_full_date = st.builds(lambda y, m, d: y + "-" + m + "-" + d, _year, _month, _day)
_partial_time = st.builds(
    lambda h, mi, s: h + ":" + mi + ":" + s, _hour, _minute, _second
)
_secfrac = st.builds(
    lambda digits: "." + digits,
    st.lists(_digit, min_size=1, max_size=6).map(_join),
)
_partial_time_frac = st.builds(
    lambda pt, sf: pt + sf, _partial_time, _secfrac
)
_partial_time_any = st.one_of(_partial_time, _partial_time_frac)
_time_delim = st.sampled_from(["T", "t", " "])
_offset = st.one_of(
    st.just("Z"),
    st.builds(lambda s, h, m: s + h + ":" + m, st.sampled_from(["+", "-"]), _hour, _minute),
)

_offset_date_time = st.builds(
    lambda d, delim, pt, off: d + delim + pt + off,
    _full_date, _time_delim, _partial_time_any, _offset,
)
_local_date_time = st.builds(
    lambda d, delim, pt: d + delim + pt,
    _full_date, _time_delim, _partial_time_any,
)
_local_date = _full_date
_local_time = _partial_time_any

_date_time = st.one_of(
    _offset_date_time, _local_date_time, _local_date, _local_time
)

# ---------- recursive values: arrays and inline tables ----------

_scalar_value = st.one_of(
    _any_string, _integer, _float, _boolean, _date_time
)

def _extend_value(children):
    array = st.builds(
        lambda items: "[" + items + "]",
        st.lists(
            st.one_of(children, _scalar_value),
            max_size=6,
        ).map(lambda xs: ", ".join(xs)),
    )
    array_trailing = st.builds(
        lambda items: "[" + items + ",]",
        st.lists(
            st.one_of(children, _scalar_value),
            min_size=1,
            max_size=6,
        ).map(lambda xs: ", ".join(xs)),
    )
    inline_table = st.builds(
        lambda pairs: "{" + pairs + "}",
        st.lists(
            st.builds(
                lambda k, v: k + " = " + v,
                _simple_key,
                st.one_of(children, _scalar_value),
            ),
            max_size=4,
        ).map(lambda ps: ", ".join(ps)),
    )
    inline_table_trailing = st.builds(
        lambda pairs: "{" + pairs + ",}",
        st.lists(
            st.builds(
                lambda k, v: k + " = " + v,
                _simple_key,
                st.one_of(children, _scalar_value),
            ),
            min_size=1,
            max_size=4,
        ).map(lambda ps: ", ".join(ps)),
    )
    return st.one_of(array, array_trailing, inline_table, inline_table_trailing)

_value = st.recursive(
    _scalar_value,
    _extend_value,
    max_leaves=40,
)

# ---------- document structure ----------

_comment = st.builds(
    lambda body: "#" + body,
    st.lists(
        _safe_char.filter(lambda c: c != "\n" and c != "\r"),
        max_size=20,
    ).map(_join),
)

_optional_comment = st.one_of(st.just(""), _comment)

_key_value_line = st.builds(
    lambda k, v, c: k + " = " + v + c,
    _key,
    _value,
    st.one_of(st.just(""), _comment.map(lambda c: " " + c)),
)

_table_name = st.one_of(_simple_key, _dotted_key)

_standard_table = st.builds(
    lambda k, c: "[" + k + "]" + c,
    _table_name,
    st.one_of(st.just(""), _comment.map(lambda c: " " + c)),
)

_array_table = st.builds(
    lambda k, c: "[[" + k + "]]" + c,
    _table_name,
    st.one_of(st.just(""), _comment.map(lambda c: " " + c)),
)

_expression = st.one_of(
    _key_value_line,
    _standard_table,
    _array_table,
    _comment,
)

_document = st.builds(
    lambda lines, trailing: "\n".join(lines) + trailing,
    st.lists(_expression, max_size=8),
    st.sampled_from(["", "\n"]),
)

# ---------- deep nesting in the 1500-2048 band ----------

def _deep_array(depth):
    return "[" * depth + "]" * depth

def _deep_inline(depth):
    inner = "1"
    for _ in range(depth):
        inner = "{a = " + inner + "}"
    return inner

_deep_document = st.builds(
    lambda depth, kind: "k = " + (kind(depth)),
    st.integers(min_value=1500, max_value=2048),
    st.sampled_from([_deep_array, _deep_inline]),
)

# ---------- malformed near-valid inputs ----------

_unterminated_basic = st.builds(
    lambda inner: '"' + inner,
    st.lists(_basic_inner_char, max_size=8).map(_join),
)
_unterminated_literal = st.builds(
    lambda inner: "'" + inner,
    st.lists(_literal_inner_char, max_size=8).map(_join),
)
_missing_bracket = st.builds(
    lambda k: "[" + k,
    _table_name,
)
_doubled_delim = st.builds(
    lambda k: "[[" + k + "]",
    _table_name,
)
_stray_token = st.sampled_from(["@", "$", "%", "&", "!", "?", "~", "`", "\\", "=", ","])
_stray_line = st.builds(lambda t: t, _stray_token)
_missing_value = st.builds(lambda k: k + " =", _key)
_doubled_equals = st.builds(lambda k, v: k + " == " + v, _key, _scalar_value)
_bad_escape = st.builds(
    lambda k: k + ' = "\\q"',
    _key,
)

_malformed = st.one_of(
    _unterminated_basic,
    _unterminated_literal,
    _missing_bracket,
    _doubled_delim,
    _stray_line,
    _missing_value,
    _doubled_equals,
    _bad_escape,
)

_malformed_document = st.builds(
    lambda good, bad: good + "\n" + bad,
    _document,
    _malformed,
)

# ---------- UTF-8 edge cases (targets toml_utf8_to_ucs / norm_lit_str) ----------

# Raw UTF-8 byte sequences, including invalid/truncated/overlong forms, are
# surfaced to the parser via latin-1 round-tripping so that the resulting
# `str` still contains the exact byte values a C parser would see.
def _raw_bytes(b):
    return b.decode("latin-1")

_utf8_valid = st.builds(
    _raw_bytes,
    st.one_of(
        # 2-byte
        st.builds(lambda a, c: bytes([0xC2 + (a % 0x1E), 0x80 + (c % 0x40)]),
                  st.integers(0, 255), st.integers(0, 255)),
        # 3-byte (BMP)
        st.builds(lambda a, b, c: bytes([0xE0 + (a % 0x10), 0x80 + (b % 0x40), 0x80 + (c % 0x40)]),
                  st.integers(0, 255), st.integers(0, 255), st.integers(0, 255)),
        # 4-byte (supplementary)
        st.builds(lambda a, b, c, d: bytes([0xF0 + (a % 0x08), 0x80 + (b % 0x40), 0x80 + (c % 0x40), 0x80 + (d % 0x40)]),
                  st.integers(0, 255), st.integers(0, 255), st.integers(0, 255), st.integers(0, 255)),
    ),
)

_utf8_invalid = st.builds(
    _raw_bytes,
    st.one_of(
        st.just(b"\x80"),                       # lone continuation
        st.just(b"\xC0\x80"),                   # overlong NUL
        st.just(b"\xC1\xBF"),                   # overlong
        st.just(b"\xE0\x80\x80"),               # overlong
        st.just(b"\xF0\x80\x80\x80"),           # overlong
        st.just(b"\xF5\x80\x80\x80"),           # out of range
        st.just(b"\xFE"),                       # invalid start
        st.just(b"\xFF"),                       # invalid start
        st.builds(lambda a: bytes([0xC2 + (a % 0x1E)]), st.integers(0, 255)),  # truncated 2-byte
        st.builds(lambda a, b: bytes([0xE0 + (a % 0x10), 0x80 + (b % 0x40)]),
                  st.integers(0, 255), st.integers(0, 255)),                  # truncated 3-byte
        st.builds(lambda a, b, c: bytes([0xF0 + (a % 0x08), 0x80 + (b % 0x40), 0x80 + (c % 0x40)]),
                  st.integers(0, 255), st.integers(0, 255), st.integers(0, 255)),  # truncated 4-byte
        st.builds(lambda a, b: bytes([0x80 + (a % 0x40), 0x80 + (b % 0x40)]),
                  st.integers(0, 255), st.integers(0, 255)),                  # stray continuations
    ),
)

_utf8_any = st.one_of(_utf8_valid, _utf8_invalid)

_utf8_in_string = st.builds(
    lambda k, body: k + ' = "' + body + '"',
    _key,
    st.lists(_utf8_any, max_size=6).map(_join),
)

_utf8_in_literal = st.builds(
    lambda k, body: k + " = '" + body + "'",
    _key,
    st.lists(_utf8_any, max_size=6).map(_join),
)

_utf8_in_comment = st.builds(
    lambda body: "#" + body,
    st.lists(_utf8_any, max_size=6).map(_join),
)

_utf8_in_key = st.builds(
    lambda body, v: '"' + body + '" = ' + v,
    st.lists(_utf8_any, min_size=1, max_size=4).map(_join),
    _scalar_value,
)

# ---------- final strategy ----------

strategy = st.one_of(
    _document,
    _deep_document,
    _malformed_document,
    _utf8_in_string,
    _utf8_in_literal,
    _utf8_in_comment,
    _utf8_in_key,
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just('"" = 1'),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just("a = {b = 1,}"),
    st.just("a = 1979-02-30"),
    st.just('a = "x\x01y"'),
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 51.54,
  "region_coverage_pct": 54.2,
  "least_covered_functions": [
    "toml_utf8_to_ucs (0% of branches)",
    "toml_rtots (0% of branches)",
    "toml_rtod_ex (0% of branches)",
    "toml_rtoi (0% of branches)",
    "toml_parse_file (0% of branches)"
  ]
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.