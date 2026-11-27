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
    out = [digits[0]]
    for d in digits[1:]:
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
    st.tuples(_dec_int_simple, _exp_part).map(_join),
    st.tuples(
        _dec_int_simple,
        _frac_part,
        st.one_of(st.just(""), _exp_part),
    ).map(_join),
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
    st.just("1979-02-30"),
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

_comment_text = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "\n"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_comment = st.lists(_comment_text, max_size=10).map(_join).map(lambda s: "#" + s)

_leaf_value = st.one_of(
    any_string, any_integer, any_float, any_bool, any_datetime
)


def _array_from(elem_st):
    def build(elems):
        parts = ["["]
        for i, v in enumerate(elems):
            if i > 0:
                parts.append(",")
            parts.append(v)
        parts.append("]")
        return "".join(parts)

    return st.lists(elem_st, max_size=5).map(build)


def _inline_table_from(key_st, val_st):
    def build(pairs):
        body = ", ".join("%s = %s" % (k, v) for (k, v) in pairs)
        return "{" + body + "}"

    return st.lists(st.tuples(key_st, val_st), max_size=4).map(build)


def _recursive_value():
    return st.recursive(
        _leaf_value,
        lambda children: st.one_of(
            st.lists(
                st.one_of(children, _comment),
                max_size=5,
            ).map(lambda items: "[" + ", ".join(items) + "]"),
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

_malformed = st.one_of(
    st.tuples(st.just("a = "), basic_string.map(lambda s: s[:-1])).map(_join),
    st.tuples(st.just("a = "), literal_string.map(lambda s: s[:-1])).map(_join),
    st.tuples(st.just("["), any_key).map(_join),
    st.tuples(st.just("[["), any_key, st.just("]")).map(_join),
    st.tuples(any_key, st.just(" "), any_value).map(_join),
    st.sampled_from(["@", "=", "]", "}", ",", "a = @", "a = ]", "a = }", "= 1"]),
    st.tuples(any_key, st.just(" =\n"), any_value).map(_join),
    st.tuples(
        st.just("{a = "), any_value, st.just("\nb = 1}")
    ).map(_join),
    st.just('a = "\\q"'),
    st.tuples(
        st.characters(min_codepoint=0x80, max_codepoint=0x2FFF), st.just(" = 1")
    ).map(_join),
)

# ---------- top-level strategy ----------

def _assemble(parts):
    return "".join(parts)


_structured_doc = st.one_of(
    st.tuples(
        st.just("[a]\n"), any_key, st.just(" = "), any_value
    ).map(_join),
    st.tuples(
        st.just("[[a]]\n"), any_key, st.just(" = "), any_value,
        st.just("\n[a.b]\n"), any_key, st.just(" = "), any_value,
    ).map(_join),
    st.tuples(
        st.just("[a]\nx = 1\n[a]\ny = 2")
    ).map(_join),
    st.tuples(
        st.just("a.b.c = 1\n[a.b]\nd = 2")
    ).map(_join),
    st.tuples(
        st.just("a = 1\n[a]")
    ).map(_join),
    st.tuples(
        st.just("[[a]]\n[a]")
    ).map(_join),
    st.just("[]"),
    st.just("[[]]"),
    st.just("[a.]"),
    st.just("[.a]"),
    st.just("a..b = 1"),
    st.just("a. = 1"),
    st.just(".a = 1"),
    st.just("a = {}"),
    st.just("a = []"),
    st.just("a = {b = {c = 1}}"),
    st.just("a = {b = 1,}"),
    st.just("a = [1, 2,]"),
    st.tuples(
        st.just("a = "), ml_basic_string
    ).map(_join),
    st.tuples(
        st.just("a = "), ml_literal_string
    ).map(_join),
    st.just("   \n\t\n# c\n"),
    st.just("a = 1\r\nb = 2\r\n"),
    st.just("a = [1, # c\n 2]"),
    st.tuples(
        st.just("["), any_key, st.just("."), any_key, st.just("]")
    ).map(_join),
)

# ---------- improved structural documents (targeted coverage) ----------

# Build a document from a sequence of "sections": header + key/value lines.
# This lets us generate realistic multi-table files that exercise the
# table-definition / redefinition / array-of-tables / dotted-key resolution
# paths in the parser far more often than random leaf values can.

_ident = st.lists(_unquoted_key_char, min_size=1, max_size=6).map(_join)


def _kv_line(key, val):
    return "%s = %s" % (key, val)


def _section(header, body_lines):
    if header is None:
        return "\n".join(body_lines)
    return header + "\n" + "\n".join(body_lines)


_table_header = st.tuples(
    st.just("["), _ident, st.just("]")
).map(_join)

_array_table_header = st.tuples(
    st.just("[["), _ident, st.just("]]")
).map(_join)

_sub_table_header = st.tuples(
    st.just("["), _ident, st.just("."), _ident, st.just("]")
).map(_join)

_sub_array_table_header = st.tuples(
    st.just("[["), _ident, st.just("."), _ident, st.just("]]")
).map(_join)

_dotted_kv = st.tuples(
    _ident, st.just("."), _ident, st.just(" = "), any_value
).map(_join)

_plain_kv = st.tuples(
    _ident, st.just(" = "), any_value
).map(_join)

_body_line = st.one_of(_plain_kv, _dotted_kv, _line_comment, _blank)


def _build_doc(sections):
    return "\n".join(sections)


_structured_section = st.one_of(
    st.tuples(
        _table_header,
        st.lists(_body_line, min_size=0, max_size=4).map(_join_with("\n")),
    ).map(lambda t: _section(t[0], [t[1]] if t[1] else [])),
    st.tuples(
        _array_table_header,
        st.lists(_body_line, min_size=0, max_size=4).map(_join_with("\n")),
    ).map(lambda t: _section(t[0], [t[1]] if t[1] else [])),
    st.tuples(
        _sub_table_header,
        st.lists(_body_line, min_size=0, max_size=4).map(_join_with("\n")),
    ).map(lambda t: _section(t[0], [t[1]] if t[1] else [])),
    st.tuples(
        _sub_array_table_header,
        st.lists(_body_line, min_size=0, max_size=4).map(_join_with("\n")),
    ).map(lambda t: _section(t[0], [t[1]] if t[1] else [])),
    st.lists(_body_line, min_size=1, max_size=4).map(_join_with("\n")),
)

_multi_section_doc = st.lists(
    _structured_section, min_size=1, max_size=5
).map(_build_doc)

# Conflict / redefinition scenarios constructed from shared identifiers so
# that the parser actually reaches the conflict-handling branches.
_shared_a = _ident
_shared_b = _ident

_conflict_doc = st.one_of(
    # duplicate table
    st.tuples(
        st.just("["), _shared_a, st.just("]\nx = 1\n["),
        _shared_a, st.just("]\ny = 2"),
    ).map(_join),
    # array of tables then table with same name
    st.tuples(
        st.just("[[a]]\nx = 1\n["), _shared_a, st.just("]"),
    ).map(_join),
    # table then array of tables with same name
    st.tuples(
        st.just("["), _shared_a, st.just("]\n[[a]]"),
    ).map(_join),
    # key then table conflict
    st.tuples(
        _shared_a, st.just(" = 1\n["), _shared_a, st.just("]"),
    ).map(_join),
    # table then key conflict
    st.tuples(
        st.just("["), _shared_a, st.just("]\n"), _shared_a, st.just(" = 1"),
    ).map(_join),
    # dotted key then table
    st.tuples(
        _shared_a, st.just("."), _shared_b, st.just(" = 1\n["),
        _shared_a, st.just("]"),
    ).map(_join),
    # table then dotted key into it
    st.tuples(
        st.just("["), _shared_a, st.just("]\n"), _shared_b,
        st.just(" = 1"),
    ).map(_join),
    # array of tables with sub-table
    st.tuples(
        st.just("[[a]]\nx = 1\n[a.b]\ny = 2\n[[a]]\nx = 3"),
    ).map(_join),
    # nested array of tables
    st.just("[[a.b]]\nx = 1\n[[a.b]]\ny = 2"),
    # array-of-tables element then dotted key
    st.just("[[a]]\nb.c = 1"),
)

# Whitespace / comment placement variants that exercise the lexer.
_ws_comment_doc = st.one_of(
    st.just("# comment at start\na = 1"),
    st.just("a = 1 # trailing comment"),
    st.just("  a = 1"),
    st.just("\ta = 1"),
    st.just("a\t=\t1"),
    st.just("a = 1\n\n\nb = 2"),
    st.just("[a]\n\n# comment\n\nb = 1"),
    st.just("a = [1,\n 2,\n 3]"),
    st.just("a = [\n1,\n2,\n]"),
    st.just("a = {b = 1, c = 2}"),
    st.just("a = [1, [2, [3]]]"),
    st.just("a = {b = {c = {d = 1}}}"),
    st.just("a = \"\"\"\nline1\nline2\n\"\"\""),
    st.just("a = '''\nline1\nline2\n'''"),
    st.just("a = \"\"\"\\\n  continued\"\"\""),
    st.just("a = \"\\u00e9\""),
    st.just("a = \"\\U0001F600\""),
    st.just("a = \"\\t\\n\\r\\\\\""),
    st.just("a = 0xDEADBEEF"),
    st.just("a = 0o777"),
    st.just("a = 0b1010"),
    st.just("a = 1_000_000"),
    st.just("a = 1e10"),
    st.just("a = 1.5e-10"),
    st.just("a = -0.0"),
    st.just("a = +inf"),
    st.just("a = nan"),
    st.just("a = 1979-05-27T07:32:00Z"),
    st.just("a = 1979-05-27T00:32:00-07:00"),
    st.just("a = 1979-05-27T00:32:00.999999-07:00"),
    st.just("a = 07:32:00"),
    st.just("a = 1979-05-27"),
    st.just("a = true"),
    st.just("a = false"),
    st.just('"a b" = 1'),
    st.just("'a b' = 1"),
    st.just('a."b.c".d = 1'),
)

# Numeric / string edge cases that hit conversion and validation branches.
_edge_value_doc = st.one_of(
    st.just("a = 9223372036854775807"),
    st.just("a = 9223372036854775808"),
    st.just("a = -9223372036854775808"),
    st.just("a = -9223372036854775809"),
    st.just("a = 1.7976931348623157e308"),
    st.just("a = 5e-324"),
    st.just("a = 0.1"),
    st.just("a = 00"),
    st.just("a = 01"),
    st.just("a = 0x"),
    st.just("a = 0o8"),
    st.just("a = 0b2"),
    st.just("a = 1__0"),
    st.just("a = _1"),
    st.just("a = 1_"),
    st.just("a = .5"),
    st.just("a = 5."),
    st.just("a = 1.e10"),
    st.just("a = 1e"),
    st.just("a = 1e+"),
    st.just("a = 1979-13-01"),
    st.just("a = 1979-00-01"),
    st.just("a = 1979-01-32"),
    st.just("a = 24:00:00"),
    st.just("a = 00:60:00"),
    st.just("a = 00:00:61"),
    st.just("a = 1979-05-27T25:00:00Z"),
    st.just('a = "\\uD800"'),
    st.just('a = "\\uDFFF"'),
    st.just('a = "\\U00110000"'),
    st.just('a = "\\x41"'),
)

# ---------- extra targeted generators (improve_strategy) ----------

# Generate full multi-table documents with shared identifiers so that the
# parser's table-definition / redefinition / array-of-tables resolution
# branches are exercised consistently. Identifiers are drawn from a small
# pool so collisions (and thus conflict branches) actually occur.
_pool_ids = st.sampled_from(["a", "b", "c", "a.b", "a.b.c", "x.y"])

_pool_header = st.one_of(
    st.tuples(st.just("["), _pool_ids, st.just("]")).map(_join),
    st.tuples(st.just("[["), _pool_ids, st.just("]]")).map(_join),
)

_pool_kv = st.tuples(
    st.sampled_from(["k1", "k2", "k3", "a", "b", "c", "x", "y"]),
    st.just(" = "),
    st.one_of(
        st.sampled_from(["1", "2", "true", "false", '"s"', "[1,2]", "{k=1}"]),
    ),
).map(_join)

_pool_line = st.one_of(_pool_kv, _line_comment, _blank)


def _pool_doc(parts):
    out = []
    for header, lines in parts:
        out.append(header)
        out.extend(lines)
    return "\n".join(out)


_pool_section = st.tuples(
    _pool_header,
    st.lists(_pool_line, min_size=0, max_size=3),
)

_pool_doc_strategy = st.lists(
    _pool_section, min_size=1, max_size=6
).map(_pool_doc)

# Key-value then table conflict with shared pool ids.
_pool_conflict = st.one_of(
    st.tuples(
        _pool_ids, st.just(" = 1\n["), _pool_ids, st.just("]")
    ).map(_join),
    st.tuples(
        st.just("["), _pool_ids, st.just("]\n"), _pool_ids, st.just(" = 1")
    ).map(_join),
    st.tuples(
        st.just("[["), _pool_ids, st.just("]]\n["), _pool_ids, st.just("]")
    ).map(_join),
    st.tuples(
        st.just("["), _pool_ids, st.just("]\n[["), _pool_ids, st.just("]]")
    ).map(_join),
    st.tuples(
        _pool_ids, st.just("."), _pool_ids, st.just(" = 1\n["),
        _pool_ids, st.just("]")
    ).map(_join),
)

# ---------- top-level strategy ----------

strategy = st.one_of(
    _document,
    _structured_doc,
    _multi_section_doc,
    _conflict_doc,
    _ws_comment_doc,
    _edge_value_doc,
    _pool_doc_strategy,
    _pool_conflict,
    deep_nesting.map(lambda d: "a = " + d),
    _malformed,
    st.just(""),
    st.just("# only a comment"),
    st.just("a = 1"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
)
```