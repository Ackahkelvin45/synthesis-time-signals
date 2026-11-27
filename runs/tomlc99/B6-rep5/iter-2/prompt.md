Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

_ws = st.sampled_from(["", " ", "\t", "  ", " \t "])

def _join(parts):
    return st.tuples(*parts).map(lambda t: "".join(t))

def _one_of(*strategies):
    return st.one_of(*strategies)

# ---------- keys ----------

_unquoted_char = st.sampled_from(
    list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
)

unquoted_key = st.lists(_unquoted_char, min_size=1, max_size=12).map("".join)

# basic string content for keys (no newline, allow escapes)
_key_basic_esc = st.sampled_from(['\\"', "\\\\", "\\t", "\\n", "\\u00e9", "\\U0001F600"])
_key_basic_char = st.sampled_from(list("abcXYZ019 _-.:/éü"))

basic_quoted_key = _join([
    st.just('"'),
    st.lists(_one_of(_key_basic_char, _key_basic_esc), max_size=8).map("".join),
    st.just('"'),
])

literal_quoted_key = _join([
    st.just("'"),
    st.lists(st.sampled_from(list("abcXYZ019 _-.:/éü")), max_size=8).map("".join),
    st.just("'"),
])

simple_key = _one_of(unquoted_key, basic_quoted_key, literal_quoted_key)

dotted_key = st.lists(simple_key, min_size=2, max_size=4).map(lambda ks: ".".join(ks))

key = _one_of(simple_key, dotted_key)

# ---------- strings (values) ----------

_esc = st.sampled_from(
    ['\\"', "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t",
     "\\u0000", "\\u00e9", "\\uFFFF", "\\U0001F600", "\\U0010FFFF"]
)
_basic_char = st.sampled_from(list('abcXYZ019 !@#$%^&*()_-+=:;,.?/|~`éüß中'))

basic_string = _join([
    st.just('"'),
    st.lists(_one_of(_basic_char, _esc, st.just("\t")), max_size=10).map("".join),
    st.just('"'),
])

literal_string = _join([
    st.just("'"),
    st.lists(st.sampled_from(list("abcXYZ019 !@#$%^&*()_-+=:;,.?/|~`éü中\t")), max_size=10).map("".join),
    st.just("'"),
])

_ml_basic_body = st.lists(
    _one_of(
        _basic_char,
        _esc,
        st.just("\n"),
        st.just("\r\n"),
        st.just('""'),
        st.just("\t"),
    ),
    max_size=8,
).map("".join)

ml_basic_string = _join([
    st.just('"""'),
    st.just("\n"),
    _ml_basic_body,
    st.just('"""'),
])

_ml_lit_body = st.lists(
    st.one_of(
        st.sampled_from(list("abcXYZ019 !@#$%^&*()_-+=:;,.?/|~`éü中\t")),
        st.just("\n"),
        st.just("\r\n"),
        st.just("''"),
    ),
    max_size=8,
).map("".join)

ml_literal_string = _join([
    st.just("'''"),
    st.just("\n"),
    _ml_lit_body,
    st.just("'''"),
])

string_value = _one_of(basic_string, literal_string, ml_basic_string, ml_literal_string)

# ---------- numbers ----------

_dec_digit = st.sampled_from(list("0123456789"))

def _digits(min_size=1, max_size=6):
    return st.lists(_dec_digit, min_size=min_size, max_size=max_size).map("".join)

_dec_int = _join([
    st.sampled_from(["", "+", "-"]),
    st.one_of(
        _digits(1, 1),
        _digits(1, 6),
        st.just("0" * 20),
        _digits(1, 40),
        _join([_digits(1, 3), st.just("_"), _digits(1, 3)]),
    ),
])

_hex_digit = st.sampled_from(list("0123456789abcdefABCDEF"))
_oct_digit = st.sampled_from(list("01234567"))
_bin_digit = st.sampled_from(list("01"))

hex_int = _join([
    st.just("0x"),
    st.lists(_hex_digit, min_size=1, max_size=8).map("".join),
])

oct_int = _join([
    st.just("0o"),
    st.lists(_oct_digit, min_size=1, max_size=8).map("".join),
])

bin_int = _join([
    st.just("0b"),
    st.lists(_bin_digit, min_size=1, max_size=8).map("".join),
])

integer_value = _one_of(_dec_int, hex_int, oct_int, bin_int)

_exp_part = _join([
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    _digits(1, 4),
])

_frac_part = _join([
    st.just("."),
    st.one_of(_digits(0, 4), _digits(1, 4)),
])

float_value = _one_of(
    _join([_dec_int, _exp_part]),
    _join([_dec_int, _frac_part, st.one_of(st.just(""), _exp_part)]),
    st.just("1."),
    st.just(".5"),
    st.just("1e309"),
    st.just("-1e309"),
    st.just("1.7976931348623157e308"),
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
)

# ---------- booleans ----------

bool_value = st.sampled_from(["true", "false"])

# ---------- dates ----------

_two = st.lists(_dec_digit, min_size=2, max_size=2).map("".join)
_four = st.lists(_dec_digit, min_size=4, max_size=4).map("".join)

_date = _join([_four, st.just("-"), _two, st.just("-"), _two])
_time = _join([_two, st.just(":"), _two, st.just(":"), _two,
               st.one_of(st.just(""), _join([st.just("."), _digits(1, 6)]))])
_offset = st.one_of(
    st.just("Z"),
    st.just("z"),
    _join([st.sampled_from(["+", "-"]), _two, st.just(":"), _two]),
)

offset_date_time = _join([_date, st.sampled_from(["T", "t", " "]), _time, _offset])
local_date_time = _join([_date, st.sampled_from(["T", "t", " "]), _time])
local_date = _date
local_time = _time

date_time_value = _one_of(offset_date_time, local_date_time, local_date, local_time)

# invalid calendar dates (accepted by parser)
invalid_date = st.sampled_from([
    "1979-02-30", "2000-13-01", "2021-00-10", "2021-01-00", "9999-99-99",
])

date_time_value = _one_of(date_time_value, invalid_date)

# ---------- recursive values (arrays, inline tables) ----------

def _value_strategy(depth_band):
    # depth_band: list of nested strategies, index by recursion
    return st.deferred(lambda: value_strategy)

# Build with st.recursive for arrays & inline tables.
_leaf = _one_of(string_value, integer_value, float_value, bool_value, date_time_value)

def _make_value(depth):
    # depth: strategy for the recursive child; here we just compose
    return _one_of(
        _leaf,
        _array(depth),
        _inline_table(depth),
    )

def _array(child):
    # child is a strategy for a value
    inner = st.lists(child, max_size=4).map(lambda xs: ", ".join(xs))
    trailing = st.one_of(st.just(""), st.just(","))
    body = st.tuples(inner, trailing).map(lambda t: t[0] + t[1])
    return _join([
        st.just("["),
        st.one_of(st.just(""), body),
        st.just("]"),
    ])

def _inline_table(child):
    def kv(k):
        return st.tuples(key, st.just(" = "), k).map(lambda t: "".join(t))
    pairs = st.lists(kv(child), max_size=3).map(lambda ps: ", ".join(ps))
    trailing = st.one_of(st.just(""), st.just(","))
    body = st.tuples(pairs, trailing).map(lambda t: t[0] + t[1])
    return _join([
        st.just("{"),
        st.one_of(st.just(""), body),
        st.just("}"),
    ])

# recursive value with controlled depth
value_strategy = st.recursive(
    _leaf,
    lambda children: st.one_of(_array(children), _inline_table(children)),
    max_leaves=8,
)

# deep nesting generator (1500-2048) using st.integers band
deep_depth = st.integers(min_value=1500, max_value=2048)

def _deep_array(d):
    return "[" * d + "1" + "]" * d

deep_array_value = deep_depth.map(_deep_array)

def _deep_inline(d):
    # nested inline tables: {a = {a = {... }}}
    return "{" * d + "a = 1" + "}" * d

deep_inline_value = deep_depth.map(_deep_inline)

# ---------- line / document assembly ----------

_comment_text = st.lists(
    st.sampled_from(list("abcXYZ019 !@#$%^&*()_-+=:;,.?/|~`éü中\t\x01\x02")),
    max_size=12,
).map("".join)

comment = st.tuples(st.just("#"), _comment_text).map(lambda t: "".join(t))

def _line_kv(k, v):
    return st.tuples(k, st.just(" = "), v, st.one_of(st.just(""), _join([st.just(" "), comment]))).map(
        lambda t: "".join(t)
    )

key_value_line = st.tuples(key, value_strategy).map(lambda t: t[0] + " = " + t[1])

def _table_line(k):
    return st.tuples(st.just("["), k, st.just("]")).map(lambda t: "".join(t))

def _array_table_line(k):
    return st.tuples(st.just("[["), k, st.just("]]")).map(lambda t: "".join(t))

table_line = key.map(_table_line)
array_table_line = key.map(_array_table_line)

expression = _one_of(
    key_value_line,
    table_line,
    array_table_line,
    comment,
    st.just(""),
)

def _join_lines(lines):
    return "\n".join(lines)

_document_body = st.lists(expression, max_size=10).map(_join_lines)

def _with_optional_nl(s):
    return st.one_of(st.just(s), st.just(s + "\n"))

document = _document_body.map(lambda b: b)

# add CRLF variant
def _crlf(s):
    return s.replace("\n", "\r\n")

document = st.one_of(
    document,
    document.map(_crlf),
    document.map(lambda s: s + "\n"),
)

# ---------- malformed near-valid inputs ----------

def _mutate(s):
    # apply one of several single-character mutations
    return st.one_of(
        st.just(s),
        st.just(s + "]"),
        st.just(s + "}"),
        st.just(s + '"'),
        st.just(s + "'"),
        st.just(s + " ="),
        st.just(s + " = 1"),
        st.just("[" + s),
        st.just("{" + s),
        st.just(s.rstrip("]")),
        st.just(s.rstrip("}")),
    )

malformed = st.one_of(
    st.just('a = "unterminated'),
    st.just("a = 'unterminated"),
    st.just('a = """unterminated'),
    st.just("a = '''unterminated"),
    st.just("a = [1, 2"),
    st.just("a = {b = 1"),
    st.just("a = {b = 1, }"),
    st.just("[t"),
    st.just("[[t]"),
    st.just("a = \\q"),
    st.just("a = 1 b = 2"),
    st.just("a ="),
    st.just("= 1"),
    st.just("a = 1\n\n\nb = 2"),
    st.just("a = 1\r\nb = 2\r\n"),
    st.just("[a]\n[a]"),
    st.just("a = 1\na = 2"),
    st.just("a = {b = 1\n}"),
    st.just("a = [1,\n2]"),
    st.just("a = 1 # comment\n"),
    st.just("\ufeffa = 1"),
    st.just("a = 1\u0000"),
)

# ---------- combine ----------

_all_values = st.one_of(value_strategy, deep_array_value, deep_inline_value)

_key_value_line = st.tuples(key, _all_values).map(lambda t: t[0] + " = " + t[1])

_expression = st.one_of(
    _key_value_line,
    table_line,
    array_table_line,
    comment,
    st.just(""),
)

_doc_body = st.lists(_expression, max_size=10).map(_join_lines)

_doc = st.one_of(
    _doc_body,
    _doc_body.map(lambda s: s + "\n"),
    _doc_body.map(lambda s: s.replace("\n", "\r\n")),
    st.just(""),
    st.just("\n"),
)

strategy = st.one_of(
    _doc,
    malformed,
    st.just("a = " + "[" * 2000 + "]" * 2000),
    st.just("a = " + "{" * 2000 + "a = 1" + "}" * 2000),
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **fix_generator_error** — TypeError: sequence item 0: expected str instance, LazyStrategy found.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.