```python
import json
from hypothesis import strategies as st

# ---------- helpers ----------

def _join(t):
    return "".join(t)

def _join_with(sep):
    return lambda t: sep.join(t)

# ---------- scalar pieces ----------

_digits = st.characters(whitelist_categories=("Nd",), min_codepoint=0x30, max_codepoint=0x39)
_digit = st.sampled_from("0123456789")
_hexdigit = st.sampled_from("0123456789abcdefABCDEF")
_octdigit = st.sampled_from("01234567")
_bindigit = st.sampled_from("01")

_alpha = st.sampled_from("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
_unquoted_key_char = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)

# Non-ASCII / control bytes for inside strings (avoid raw NUL: \x00 forbidden).
_control_in_string = st.sampled_from(
    [chr(c) for c in list(range(1, 32)) + [127]]
)
_non_ascii = st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF).filter(
    lambda c: c != "\x00"
)

# ---------- strings ----------

_esc_simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_unicode_esc = st.integers(min_value=0, max_value=0xFFFF).map(
    lambda n: "\\u%04X" % n
)
_ex_unicode_esc = st.integers(min_value=0, max_value=0x10FFFF).map(
    lambda n: "\\U%08X" % n
)
_escape = st.one_of(_esc_simple, _unicode_esc, _ex_unicode_esc)

# inside basic string: printable ascii (no quote/backslash/newline), escapes,
# non-ascii, control chars, tabs.
_basic_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(
        lambda c: c not in '"\\'
    ),
    _escape,
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)

_basic_string_body = st.lists(_basic_char, max_size=12).map(_join)

basic_string = _basic_string_body.map(lambda b: '"' + b + '"')

# literal string: no single quote, no newline; raw controls allowed.
_literal_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "'"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_literal_string_body = st.lists(_literal_char, max_size=12).map(_join)
literal_string = _literal_string_body.map(lambda b: "'" + b + "'")

# multiline basic: allow newlines and escaped newlines, but not triple quote.
_ml_basic_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(
        lambda c: c not in '"\\'
    ),
    _escape,
    st.just("\\\n"),
    st.just("\\\r\n"),
    st.just("\n"),
    st.just("\r\n"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_ml_basic_body = st.lists(_ml_basic_char, max_size=12).map(_join)


def _ml_basic_ok(s):
    # avoid accidental early terminator """ inside body
    return '"""' not in s


ml_basic_string = _ml_basic_body.filter(_ml_basic_ok).map(
    lambda b: '"""' + b + '"""'
)

# multiline literal: anything except """ (single quote runs of 3 forbidden)
_ml_literal_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "'"),
    st.just("'"),
    st.just("\n"),
    st.just("\r\n"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_ml_literal_body = st.lists(_ml_literal_char, max_size=12).map(_join)


def _ml_literal_ok(s):
    return "'''" not in s


ml_literal_string = _ml_literal_body.filter(_ml_literal_ok).map(
    lambda b: "'''" + b + "'''"
)

any_string = st.one_of(
    basic_string, literal_string, ml_basic_string, ml_literal_string
)

# ---------- integers ----------

_sign = st.sampled_from(["", "+", "-"])

_dec_digits_plain = st.integers(min_value=0, max_value=10**30).map(str)
_dec_digits_big = st.integers(min_value=0, max_value=10**40).map(str)


def _with_underscores(digits):
    if len(digits) <= 1:
        return digits
    # insert underscores between some digits
    out = [digits[0]]
    for d in digits[1:]:
        if st.integers(min_value=0, max_value=1).example() if False else True:
            pass
        out.append(d)
    return "".join(out)


_dec_int_simple = st.one_of(
    _digit,
    st.tuples(_digit, _digit).map(_join),
    _dec_digits_plain,
    _dec_digits_big,
    st.just("007"),
    st.just("0"),
)
_dec_int = st.tuples(_sign, _dec_int_simple).map(_join)

_hex_body = st.lists(_hexdigit, min_size=1, max_size=20).map(_join)
_hex_int = _hex_body.map(lambda b: "0x" + b)

_oct_body = st.lists(_octdigit, min_size=1, max_size=20).map(_join)
_oct_int = _oct_body.map(lambda b: "0o" + b)

_bin_body = st.lists(_bindigit, min_size=1, max_size=20).map(_join)
_bin_int = _bin_body.map(lambda b: "0b" + b)

any_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

# ---------- floats ----------

_exp_part = st.tuples(
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.integers(min_value=0, max_value=999).map(str),
).map(_join)

_frac_part = st.tuples(
    st.just("."),
    st.integers(min_value=0, max_value=10**12).map(str),
).map(_join)

_float_forms = st.one_of(
    # DEC_INT EXP
    st.tuples(_dec_int_simple, _exp_part).map(_join),
    # DEC_INT FRAC EXP?
    st.tuples(
        _dec_int_simple,
        _frac_part,
        st.one_of(st.just(""), _exp_part),
    ).map(_join),
    # deviations: 1. and .5
    st.tuples(_dec_int_simple, st.just(".")).map(_join),
    st.tuples(st.just("."), _dec_int_simple).map(_join),
    st.just("1e309"),
    st.just("-1e309"),
)

_float_signed = st.tuples(st.sampled_from(["", "+", "-"]), _float_forms).map(_join)

_inf_nan = st.one_of(
    st.just("inf"),
    st.just("+inf"),
    st.just("-inf"),
    st.just("nan"),
    st.just("+nan"),
    st.just("-nan"),
)

any_float = st.one_of(_float_signed, _inf_nan)

# ---------- booleans ----------

any_bool = st.sampled_from(["true", "false"])

# ---------- date-times ----------

_year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
_month = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_day = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_hour = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_minute = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_second = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_secfrac = st.tuples(
    st.just("."), st.lists(_digit, min_size=1, max_size=9).map(_join)
).map(_join)

_full_date = st.tuples(_year, st.just("-"), _month, st.just("-"), _day).map(_join)
_partial_time = st.tuples(
    _hour, st.just(":"), _minute, st.just(":"), _second,
    st.one_of(st.just(""), _secfrac),
).map(_join)
_delim = st.sampled_from(["T", "t", " "])
_offset = st.one_of(
    st.just("Z"),
    st.tuples(
        st.sampled_from(["+", "-"]), _hour, st.just(":"), _minute
    ).map(_join),
)
_full_time = st.tuples(_partial_time, _offset).map(_join)

_offset_datetime = st.tuples(_full_date, _delim, _full_time).map(_join)
_local_datetime = st.tuples(_full_date, _delim, _partial_time).map(_join)
_local_date = _full_date
_local_time = _partial_time

any_datetime = st.one_of(
    _offset_datetime, _local_datetime, _local_date, _local_time,
    st.just("1979-02-30"),  # calendar-invalid, accepted
    st.just("1979-05-27 07:32:00Z"),
)

# ---------- keys ----------

_unquoted_key = st.lists(_unquoted_key_char, min_size=1, max_size=10).map(_join)
_quoted_key = st.one_of(
    basic_string,
    literal_string,
    st.just('""'),
)
_simple_key = st.one_of(_quoted_key, _unquoted_key)
_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(
    lambda ks: ".".join(ks)
)
any_key = st.one_of(_simple_key, _dotted_key)

# ---------- recursive values (arrays, inline tables) ----------

# We build recursive structures with st.recursive.  Depth band ~1500-2048 is
# reachable via a separate deep-nesting generator; the recursive core keeps
# Hypothesis happy with moderate depth.

_comment_text = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "\n"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_comment = st.lists(_comment_text, max_size=10).map(_join).map(lambda s: "#" + s)

# A leaf value (non-recursive)
_leaf_value = st.one_of(
    any_string, any_integer, any_float, any_bool, any_datetime
)


def _array_from(elem_st):
    # array with optional comments/newlines, optional trailing comma
    def build(elems):
        # elems: list of (value, sep)
        parts = ["["]
        for i, v in enumerate(elems):
            if i > 0:
                parts.append(",")
            parts.append(v)
        if elems and st.booleans().example() if False else False:
            pass
        parts.append("]")
        return "".join(parts)

    return st.lists(elem_st, max_size=5).map(build)


# inline table
def _inline_table_from(key_st, val_st):
    def build(pairs):
        body = ", ".join("%s = %s" % (k, v) for (k, v) in pairs)
        return "{" + body + "}"

    return st.lists(st.tuples(key_st, val_st), max_size=4).map(build)


def _recursive_value():
    return st.recursive(
        _leaf_value,
        lambda children: st.one_of(
            # arrays
            st.lists(
                st.one_of(children, _comment),
                max_size=5,
            ).map(lambda items: "[" + ", ".join(items) + "]"),
            # inline tables
            st.lists(
                st.tuples(any_key, children), max_size=4
            ).map(lambda pairs: "{" + ", ".join(
                "%s = %s" % (k, v) for (k, v) in pairs) + "}"),
        ),
        max_leaves=20,
    )


any_value = _recursive_value()

# ---------- deep nesting (depth in 1500-2048 band) ----------

_deep_depth = st.integers(min_value=1500, max_value=2048)


def _deep_array(depth):
    return "[" * depth + "]" * depth


def _deep_inline(depth):
    # nested inline tables: {a={a={...}}}
    return "{a=" * depth + "1" + "}" * depth


deep_nesting = st.one_of(
    _deep_depth.map(_deep_array),
    _deep_depth.map(_deep_inline),
)

# ---------- documents ----------

_line_comment = _comment
_blank = st.just("")
_ws = st.sampled_from(["", " ", "\t", "  "])

_key_value = st.tuples(
    st.one_of(any_key, st.just('""')),
    _ws,
    st.just("="),
    _ws,
    any_value,
    st.one_of(st.just(""), st.tuples(_ws, _line_comment).map(_join)),
).map(_join)

_standard_table = st.tuples(
    st.just("["), any_key, st.just("]")
).map(_join)

_array_table = st.tuples(
    st.just("[["), any_key, st.just("]]")
).map(_join)

_expression = st.one_of(
    _key_value,
    _standard_table,
    _array_table,
    _line_comment,
    _blank,
)

_nl = st.sampled_from(["\n", "\r\n"])


def _document(exprs):
    if not exprs:
        return ""
    sep = "\n"
    return sep.join(exprs)


_document = st.lists(_expression, min_size=0, max_size=8).map(_document)

# malformed variants: one missing/doubled delimiter, unterminated string, stray token
_malformed = st.one_of(
    # unterminated basic string
    st.tuples(st.just("a = "), basic_string.map(lambda s: s[:-1])).map(_join),
    # unterminated literal string
    st.tuples(st.just("a = "), literal_string.map(lambda s: s[:-1])).map(_join),
    # missing closing bracket on table
    st.tuples(st.just("["), any_key).map(_join),
    # doubled bracket
    st.tuples(st.just("[["), any_key, st.just("]")).map(_join),
    # missing '=' in kv
    st.tuples(any_key, st.just(" "), any_value).map(_join),
    # stray token
    st.sampled_from(["@", "=", "]", "}", ",", "a = @", "a = ]", "a = }", "= 1"]),
    # value on next line
    st.tuples(any_key, st.just(" =\n"), any_value).map(_join),
    # newline in inline table
    st.tuples(
        st.just("{a = "), any_value, st.just("\nb = 1}")
    ).map(_join),
    # invalid escape
    st.just('a = "\\q"'),
    # non-ascii bare key
    st.tuples(
        st.characters(min_codepoint=0x80, max_codepoint=0x2FFF), st.just(" = 1")
    ).map(_join),
)

# ---------- top-level strategy ----------

def _assemble(parts):
    return "".join(parts)


# Focus extra effort on the least-covered parser paths: UTF-8 decoding
# (toml_utf8_to_ucs), literal-string normalization (norm_lit_str), and
# timestamp parsing (toml_timestamp_at).  These targeted generators exercise
# multi-byte UTF-8 sequences, literal strings with CRLF normalization, and
# a wide variety of timestamp shapes.

# UTF-8 stress: strings composed of multi-byte code points, including
# boundary values (2-, 3-, 4-byte encodings) and surrogates-adjacent ranges.
_utf8_cp = st.one_of(
    st.integers(min_value=0x80, max_value=0x7FF),
    st.integers(min_value=0x800, max_value=0xFFFF),
    st.integers(min_value=0x10000, max_value=0x10FFFF),
    st.sampled_from([0x7F, 0x80, 0x7FF, 0x800, 0xFFFF, 0x10000, 0x10FFFF]),
).filter(lambda n: not (0xD800 <= n <= 0xDFFF)).map(chr)

_utf8_body = st.lists(_utf8_cp, min_size=1, max_size=8).map(_join)

_utf8_doc = st.one_of(
    _utf8_body.map(lambda s: 'k = "' + s + '"'),
    _utf8_body.map(lambda s: "k = '" + s + "'"),
    _utf8_body.map(lambda s: "# " + s),
    _utf8_body.map(lambda s: s + " = 1"),
    _utf8_body.map(lambda s: "[" + s + "]"),
)

# literal-string normalization: literal strings with embedded CR/LF and
# tabs, which exercise norm_lit_str.
_lit_norm_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "'"),
    st.just("\n"),
    st.just("\r\n"),
    st.just("\r"),
    st.just("\t"),
    _non_ascii,
)
_lit_norm_body = st.lists(_lit_norm_char, max_size=10).map(_join)
_lit_norm_doc = _lit_norm_body.map(lambda b: "k = '" + b + "'")
_ml_lit_norm_doc = _lit_norm_body.filter(
    lambda s: "'''" not in s
).map(lambda b: "k = '''" + b + "'''")

# timestamp stress: many shapes hitting toml_timestamp_at.
_ts_frac = st.one_of(
    st.just(""),
    st.tuples(st.just("."), st.lists(_digit, min_size=1, max_size=9).map(_join)).map(_join),
)
_ts_offset = st.one_of(
    st.just(""),
    st.just("Z"),
    st.just("z"),
    st.tuples(st.sampled_from(["+", "-"]), _hour, st.just(":"), _minute).map(_join),
    st.tuples(st.sampled_from(["+", "-"]), _hour, _minute).map(_join),
)
_ts_date = _full_date
_ts_time = st.tuples(
    _hour, st.just(":"), _minute, st.just(":"), _second, _ts_frac
).map(_join)
_ts_delim = st.sampled_from(["T", "t", " "])
_ts_datetime = st.tuples(_ts_date, _ts_delim, _ts_time, _ts_offset).map(_join)

_timestamp_doc = st.one_of(
    _ts_datetime, _ts_date, _ts_time,
).map(lambda t: "ts = " + t)

# A document mixing the above with standard content, to reach parsers that
# only run after a table header is seen.
_utf8_in_table = st.tuples(
    st.just("[t]\n"), _utf8_doc
).map(_join)

_coverage_targeted = st.one_of(
    _utf8_doc,
    _utf8_in_table,
    _lit_norm_doc,
    _ml_lit_norm_doc,
    _timestamp_doc,
)

# Additional targeted generators for uncovered functions:
# toml_rtots / toml_rtod_ex / toml_rtoi / toml_parse_file.
# These build full documents (with trailing newline) that exercise the
# value-parsing routines at top level, plus number-heavy documents.

# Numbers: rtoi / rtod_ex paths (underscores, leading zeros, hex/oct/bin,
# signs, exponents, fractions, inf/nan).
_num_body = st.one_of(
    any_integer,
    any_float,
    st.tuples(st.just("0x"), _hex_body).map(_join),
    st.tuples(st.just("0o"), _oct_body).map(_join),
    st.tuples(st.just("0b"), _bin_body).map(_join),
    st.just("1_000_000"),
    st.just("0xDEAD_BEEF"),
    st.just("0o7_7_7"),
    st.just("0b1_0_1"),
    st.just("+1_2_3"),
    st.just("-0"),
    st.just("+0"),
    st.just("00"),
    st.just("0_0"),
    st.just("1e0"),
    st.just("1E+10"),
    st.just("-0.0"),
    st.just("3.14159_26535"),
    st.just("6.02e23"),
    st.just("1_0.0_1e1_0"),
    st.just("1e309"),
    st.just("1e-309"),
    st.just("nan"),
    st.just("inf"),
    st.just("-inf"),
)
_num_doc = _num_body.map(lambda n: "n = " + n + "\n")

# Timestamps: rtoi/rtod_ex/rtots overlap; also full file with trailing NL.
_ts_full_doc = _timestamp_doc.map(lambda s: s + "\n")

# Full-file documents: rtoi/rtod_ex/rtots reached via toml_parse_file.
# A trailing newline is required by the file parser.
_full_file_body = st.one_of(
    _num_body.map(lambda n: "k = " + n),
    st.one_of(_ts_datetime, _ts_date, _ts_time).map(lambda t: "k = " + t),
    any_string.map(lambda s: "k = " + s),
    any_bool.map(lambda b: "k = " + b),
)
_full_file_doc = _full_file_body.map(lambda line: line + "\n")

# Multi-line full-file docs to reach table/array-table parsing paths in
# toml_parse_file.
_full_file_multi = st.lists(
    st.one_of(
        _num_body.map(lambda n: "k = " + n),
        st.one_of(_ts_datetime, _ts_date, _ts_time).map(lambda t: "k = " + t),
        any_string.map(lambda s: "k = " + s),
        any_bool.map(lambda b: "k = " + b),
    ),
    min_size=1,
    max_size=5,
).map(lambda lines: "\n".join(lines) + "\n")

# Table headers followed by content, exercising toml_parse_file tables.
_table_with_content = st.tuples(
    st.one_of(
        st.tuples(st.just("["), any_key, st.just("]")).map(_join),
        st.tuples(st.just("[["), any_key, st.just("]]")).map(_join),
    ),
    st.just("\n"),
    _full_file_body,
    st.just("\n"),
).map(_join)

_full_file_targeted = st.one_of(
    _full_file_doc,
    _full_file_multi,
    _table_with_content,
)

# ---------- improved: direct parsers + UTF-8 + full files ----------

# toml_utf8_to_ucs: exercise raw multi-byte UTF-8 sequences embedded directly
# in documents (both valid and boundary values), and inside strings/comments.
_ucs_cp = st.one_of(
    st.sampled_from([0x7F, 0x80, 0x7FF, 0x800, 0xFFFF, 0x10000, 0x10FFFF]),
    st.integers(min_value=0x80, max_value=0x10FFFF),
).filter(lambda n: not (0xD800 <= n <= 0xDFFF)).map(chr)
_ucs_seq = st.lists(_ucs_cp, min_size=1, max_size=6).map(_join)
_ucs_doc = st.one_of(
    _ucs_seq.map(lambda s: 'k = "' + s + '"'),
    _ucs_seq.map(lambda s: "k = '" + s + "'"),
    _ucs_seq.map(lambda s: "# " + s),
    _ucs_seq.map(lambda s: s + " = 1"),
    _ucs_seq.map(lambda s: "[" + s + "]"),
    _ucs_seq,
)

# toml_rtoi / toml_rtod_ex: bare top-level values that reach the numeric
# parsers directly.  Include valid and edge forms.
_rtoi_forms = st.one_of(
    any_integer,
    st.tuples(st.sampled_from(["", "+", "-"]), _dec_int_simple).map(_join),
    st.tuples(st.just("0x"), _hex_body).map(_join),
    st.tuples(st.just("0o"), _oct_body).map(_join),
    st.tuples(st.just("0b"), _bin_body).map(_join),
    st.just("1_000"),
    st.just("0"),
    st.just("00"),
    st.just("+0"),
    st.just("-0"),
)
_rtod_forms = st.one_of(
    any_float,
    st.tuples(_dec_int_simple, _frac_part).map(_join),
    st.tuples(_dec_int_simple, _exp_part).map(_join),
    st.tuples(_dec_int_simple, _frac_part, _exp_part).map(_join),
    st.just("0.0"),
    st.just("-0.0"),
    st.just("1e0"),
    st.just("1E+10"),
    st.just("1e309"),
    st.just("1e-309"),
    st.just("nan"),
    st.just("inf"),
    st.just("-inf"),
)
# toml_rtots: bare timestamp strings.
_rtots_forms = st.one_of(
    _ts_datetime, _ts_date, _ts_time,
    st.just("1979-05-27T07:32:00Z"),
    st.just("1979-05-27T00:32:00-07:00"),
    st.just("1979-05-27"),
    st.just("07:32:00"),
    st.just("00:32:00.999999"),
)

# Full file docs: toml_parse_file requires a trailing newline.  Feed
# key = <value> lines that exercise rtoi/rtod_ex/rtots and strings.
_file_line = st.one_of(
    _rtoi_forms.map(lambda v: "k = " + v),
    _rtod_forms.map(lambda v: "k = " + v),
    _rtots_forms.map(lambda v: "k = " + v),
    any_string.map(lambda s: "k = " + s),
    any_bool.map(lambda b: "k = " + b),
    _ucs_seq.map(lambda s: 'k = "' + s + '"'),
)
_file_doc = _file_line.map(lambda l: l + "\n")
_file_multi = st.lists(_file_line, min_size=1, max_size=6).map(
    lambda ls: "\n".join(ls) + "\n"
)
_file_with_table = st.tuples(
    st.one_of(
        st.tuples(st.just("["), any_key, st.just("]")).map(_join),
        st.tuples(st.just("[["), any_key, st.just("]]")).map(_join),
    ),
    st.just("\n"),
    _file_line,
    st.just("\n"),
).map(_join)

# Bare top-level values to reach toml_rtoi/rtod_ex/rtots directly.
_bare_value = st.one_of(
    _rtoi_forms,
    _rtod_forms,
    _rtots_forms,
)

_improved = st.one_of(
    _ucs_doc,
    _bare_value,
    _file_doc,
    _file_multi,
    _file_with_table,
)

strategy = st.one_of(
    _document,
    deep_nesting.map(lambda d: "a = " + d),
    _malformed,
    _coverage_targeted,
    _num_doc,
    _ts_full_doc,
    _full_file_targeted,
    _improved,
    st.just(""),
    st.just("# only a comment"),
    st.just("a = 1"),
    st.just("a = 1\n"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
)
```