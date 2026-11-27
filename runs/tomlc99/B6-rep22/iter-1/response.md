```python
from hypothesis import strategies as st
import json

# ---------- low-level character/atom strategies ----------

_hex = "0123456789abcdefABCDEF"
_esc_simple = st.sampled_from(list('"\\/bfnrt'))
_esc_u = st.builds(
    lambda h: "\\u" + h,
    st.text(alphabet=_hex, min_size=4, max_size=4),
)
_esc_U = st.builds(
    lambda h: "\\U" + h,
    st.text(alphabet=_hex, min_size=8, max_size=8),
)
_escape = st.one_of(_esc_simple, _esc_u, _esc_U)

# control bytes allowed raw inside strings (avoid NUL)
_ctrl_chars = [chr(i) for i in range(1, 32) if i != 10] + [chr(127)]

_basic_char = st.one_of(
    st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=0x10FFFF,
                                   blacklist_categories=("Cs",),
                                   blacklist_characters='"\\\n'),
            min_size=1, max_size=6),
    st.sampled_from(_ctrl_chars),
    st.just("\t"),
)

_basic_body = st.lists(st.one_of(_basic_char, _escape), max_size=8).map("".join)

basic_string = _basic_body.map(lambda s: '"' + s + '"')

_literal_char = st.one_of(
    st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=0x10FFFF,
                                   blacklist_categories=("Cs",),
                                   blacklist_characters="'\n"),
            min_size=1, max_size=6),
    st.sampled_from(_ctrl_chars),
    st.just("\t"),
)
literal_string = st.lists(_literal_char, max_size=8).map(
    lambda xs: "'" + "".join(xs) + "'"
)

_ml_basic_char = st.one_of(
    st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=0x10FFFF,
                                   blacklist_categories=("Cs",),
                                   blacklist_characters='"\\'),
            min_size=1, max_size=6),
    st.sampled_from(_ctrl_chars),
    st.just("\n"),
    st.just("\r\n"),
    st.just("\t"),
)
_ml_basic_esc = st.one_of(_escape, st.just("\\\n"), st.just("\\\r\n"))
ml_basic_string = st.lists(st.one_of(_ml_basic_char, _ml_basic_esc), max_size=10).map(
    lambda xs: '"""' + "".join(xs) + '"""'
)

_ml_literal_char = st.one_of(
    st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=0x10FFFF,
                                   blacklist_categories=("Cs",),
                                   blacklist_characters="'"),
            min_size=1, max_size=6),
    st.sampled_from(_ctrl_chars),
    st.just("\n"),
    st.just("\t"),
)
ml_literal_string = st.lists(_ml_literal_char, max_size=10).map(
    lambda xs: "'''" + "".join(xs) + "'''"
)

any_string = st.one_of(basic_string, literal_string, ml_basic_string, ml_literal_string)

# ---------- numbers ----------

_digit = st.sampled_from("0123456789")
_d19 = st.sampled_from("123456789")
_hexd = st.sampled_from(_hex)
_octd = st.sampled_from("01234567")
_bind = st.sampled_from("01")

def _digits(d, lo=1, hi=40):
    return st.lists(d, min_size=lo, max_size=hi).map("".join)

def _grouped(d, lo=1, hi=20):
    # digit groups separated by single underscores
    return st.lists(d, min_size=lo, max_size=hi).map("_".join)

dec_int = st.one_of(
    _digits(_digit, 1, 40),
    _grouped(_digit, 1, 20),
    # leading zeros (accepted deviation)
    st.builds(lambda z, d: "0" * z + d, st.integers(1, 6), _digits(_digit, 1, 10)),
    # huge
    st.just("9" * 100),
    st.just("1" + "0" * 400),
).map(lambda s: s)  # no sign for now
dec_int_signed = st.one_of(
    dec_int,
    dec_int.map(lambda s: "-" + s),
    dec_int.map(lambda s: "+" + s),
)

hex_int = st.builds(
    lambda body: "0x" + body,
    st.one_of(_grouped(_hexd, 1, 20), st.just("f" * 64)),
)
oct_int = st.builds(lambda body: "0o" + body, _grouped(_octd, 1, 20))
bin_int = st.builds(lambda body: "0b" + body, _grouped(_bind, 1, 20))

integer = st.one_of(dec_int_signed, hex_int, oct_int, bin_int)

_exp = st.builds(
    lambda e: "e" + e,
    st.one_of(
        _grouped(_digit, 1, 4),
        _grouped(_digit, 1, 4).map(lambda s: "-" + s),
        _grouped(_digit, 1, 4).map(lambda s: "+" + s),
        st.just("309"),
        st.just("-400"),
        st.just("999999999"),
    ),
)
_frac = st.builds(lambda body: "." + body, _grouped(_digit, 1, 20))

float_val = st.one_of(
    st.builds(lambda a, b: a + b, dec_int, _frac),
    st.builds(lambda a, b, c: a + b + c, dec_int, _frac, _exp),
    st.builds(lambda a, b: a + b, dec_int, _exp),
    # deviations: trailing dot / leading dot
    dec_int.map(lambda s: s + "."),
    _grouped(_digit, 1, 10).map(lambda s: "." + s),
    st.just("1e309"),
    st.just("-1e309"),
).map(lambda s: s)
float_signed = st.one_of(
    float_val,
    float_val.map(lambda s: "-" + s),
    float_val.map(lambda s: "+" + s),
)

inf_nan = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

floating = st.one_of(float_signed, inf_nan)

# ---------- booleans ----------

boolean = st.sampled_from(["true", "false"])

# ---------- date-times ----------

def _two(lo, hi):
    return st.integers(lo, hi).map(lambda n: "%02d" % n)

_year = st.one_of(
    st.integers(0, 9999).map(lambda n: "%04d" % n),
    st.just("0000"),
)
_month = _two(0, 99)
_day = _two(0, 99)
_hour = _two(0, 99)
_minute = _two(0, 99)
_second = _two(0, 99)
_secfrac = st.builds(lambda d: "." + d, _digits(_digit, 1, 9))
_offset = st.one_of(
    st.just("Z"),
    st.just("z"),
    st.builds(lambda s, h, m: s + h + ":" + m,
              st.sampled_from("+-"), _two(0, 99), _two(0, 99)),
)
_delim = st.sampled_from(["T", "t", " "])

_partial_time = st.builds(
    lambda h, m, s, f: h + ":" + m + ":" + s + f,
    _hour, _minute, _second,
    st.one_of(st.just(""), _secfrac),
)
_full_date = st.builds(lambda y, mo, d: y + "-" + mo + "-" + d, _year, _month, _day)

offset_date_time = st.builds(
    lambda d, sep, t, off: d + sep + t + off,
    _full_date, _delim, _partial_time, _offset,
)
local_date_time = st.builds(
    lambda d, sep, t: d + sep + t,
    _full_date, _delim, _partial_time,
)
local_date = _full_date
local_time = _partial_time

date_time = st.one_of(offset_date_time, local_date_time, local_date, local_time)

# ---------- keys ----------

_unquoted_char = st.sampled_from(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
)
unquoted_key = st.lists(_unquoted_char, min_size=1, max_size=12).map("".join)
long_key = st.just("k" * 10000)
quoted_key = st.one_of(basic_string, literal_string)
simple_key = st.one_of(unquoted_key, quoted_key, long_key, st.just('""'))

def _join_dotted(parts):
    return ".".join(parts)

dotted_key = st.lists(simple_key, min_size=2, max_size=4).map(_join_dotted)

key = st.one_of(simple_key, dotted_key)

# ---------- whitespace / comments / newlines ----------

_ws = st.sampled_from(["", " ", "\t", "  ", " \t "])
_nl = st.sampled_from(["\n", "\r\n"])

_comment_char = st.one_of(
    st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=0x10FFFF,
                                   blacklist_categories=("Cs",),
                                   blacklist_characters="\n\r"),
            min_size=1, max_size=10),
    st.sampled_from(_ctrl_chars),
    st.just("\t"),
)
comment = st.lists(_comment_char, max_size=6).map(lambda xs: "#" + "".join(xs))

# ---------- recursive values: arrays and inline tables ----------

# We build values recursively. Arrays may contain newlines/comments; inline
# tables must not contain newlines.

def _array_from(elems, trailing):
    # elems: list of (value_str, nl_before_str, nl_after_str)
    parts = []
    for i, (v, pre, post) in enumerate(elems):
        is_last = i == len(elems) - 1
        sep = "," if not is_last or trailing else ""
        parts.append(pre + v + post + sep)
    return "[" + "".join(parts) + "]"

def _inline_table_from(pairs, trailing):
    parts = []
    for i, (k, v) in enumerate(pairs):
        is_last = i == len(pairs) - 1
        sep = "," if not is_last or trailing else ""
        parts.append(k + " = " + v + sep)
    return "{" + ", ".join(parts) if False else "{" + "".join(parts) + "}"

# leaf value strategies (non-recursive)
_leaf = st.one_of(
    any_string,
    integer,
    floating,
    boolean,
    date_time,
)

# recursive value builder
def _value_strategy(children):
    # children is a strategy producing value strings (one level deeper)
    array_elem = children.flatmap(
        lambda v: st.tuples(
            st.just(v),
            st.one_of(st.just(""), _ws, _nl, _ws + _nl + _ws),
            st.one_of(st.just(""), _ws, _nl, _ws + _nl + _ws),
        )
    )
    array = st.tuples(
        st.lists(array_elem, max_size=5),
        st.booleans(),
    ).map(lambda t: _array_from(t[0], t[1]))

    inline_pair = st.tuples(simple_key, children)
    inline_table = st.tuples(
        st.lists(inline_pair, max_size=5),
        st.booleans(),
    ).map(lambda t: _inline_table_from(t[0], t[1]))

    return st.one_of(_leaf, array, inline_table)

value = st.recursive(_leaf, _value_strategy, max_leaves=40)

# deep nesting: build a deeply nested array or inline table chain
def _deep_array(depth):
    return "[" * depth + "]" * depth

def _deep_inline(depth):
    return "{a = " * depth + "1" + "}" * depth

deep_value = st.one_of(
    st.integers(1500, 2048).map(_deep_array),
    st.integers(1500, 2048).map(_deep_inline),
)

# ---------- statements ----------

key_value = st.builds(
    lambda k, v: k + " = " + v,
    key,
    st.one_of(value, deep_value),
)

_comment_opt = st.one_of(st.just(""), comment.map(lambda c: " " + c))

key_value_line = st.builds(
    lambda kv, c: kv + c,
    key_value,
    _comment_opt,
)

standard_table = st.builds(
    lambda k: "[" + k + "]",
    key,
)
array_table = st.builds(
    lambda k: "[[" + k + "]]",
    key,
)

table_line = st.one_of(standard_table, array_table)

comment_line = comment

_line = st.one_of(key_value_line, table_line, comment_line, st.just(""))

# ---------- malformed / near-valid inputs ----------

def _malform(s):
    return s

malformed = st.one_of(
    # missing / doubled delimiters
    st.builds(lambda k, v: k + " = " + v, key, value).map(lambda s: s + "["),
    st.builds(lambda k, v: k + " = " + v, key, value).map(lambda s: s + "]]"),
    st.builds(lambda k: "[" + k, key),
    st.builds(lambda k: k + "]", key),
    st.builds(lambda k: "[[" + k + "]", key),
    # unterminated string
    st.builds(lambda body: 'a = "' + body, basic_string),
    st.builds(lambda body: "a = '" + body, literal_string),
    st.builds(lambda body: 'a = """' + body, basic_string),
    # stray token
    st.just("="),
    st.just("a ="),
    st.just("a = = 1"),
    st.just("a = 1 2"),
    st.just("a = [1,,2]"),
    st.just("a = {b = }"),
    st.just("a = {b = 1 c = 2}"),
    st.just("a = {b = 1\n}"),
    st.just("a = \\q"),
    st.just("a = 1\\"),
    st.just("a b = 1"),
    st.just("a = \"x\\qy\""),
    st.just("a = 'x\n y'"),
    st.just("a = 1\na = 2"),
    st.just("[t]\n[t]"),
    st.just("[[a]]\n[a]"),
    st.just("a.b = 1\na = 2"),
    st.just("a = 1 = 2"),
    st.just("a = [1, 2"),
    st.just("a = {b = 1"),
    st.just("a = 1979-05-27T"),
    st.just("a = 0x"),
    st.just("a = 0b2"),
    st.just("a = 0o8"),
    st.just("a = 1e"),
    st.just("a = 1."),
    st.just("a = ."),
    st.just("a = +"),
    st.just("a = -"),
    st.just("a = t"),
    st.just("a = truex"),
    st.just("a = \"x\" \"y\""),
    st.just("a = [1 2]"),
    st.just("a = {,}"),
    st.just("a = {b = 1,,}"),
    st.just("a = [ , ]"),
)

# ---------- documents ----------

def _join_lines(lines):
    return "\n".join(lines)

_document_body = st.lists(_line, min_size=0, max_size=12).map(_join_lines)

_document_with_nl = st.builds(
    lambda body, trailing: body + trailing,
    _document_body,
    st.one_of(st.just(""), st.just("\n"), st.just("\r\n")),
)

# CRLF variant
_crlf_body = st.lists(_line, min_size=0, max_size=8).map(lambda ls: "\r\n".join(ls))

document = st.one_of(
    _document_with_nl,
    _crlf_body,
    malformed,
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("# comment\n"),
)

strategy = document.map(lambda s: s.replace("\x00", ""))