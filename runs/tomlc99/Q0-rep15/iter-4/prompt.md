Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- basic atoms ----------
digits = st.characters(min_codepoint=48, max_codepoint=57)
hexd = st.characters(min_codepoint=48, max_codepoint=57) | st.characters(min_codepoint=97, max_codepoint=102) | st.characters(min_codepoint=65, max_codepoint=70)
alpha = st.characters(min_codepoint=65, max_codepoint=90) | st.characters(min_codepoint=97, max_codepoint=122)
unquoted_chars = alpha | digits | st.sampled_from("-_")

def _digits(n):
    return st.lists(digits, min_size=n, max_size=n).map("".join)

def _digit_range(lo, hi, n):
    return st.lists(st.integers(min_value=lo, max_value=hi), min_size=n, max_size=n).map(
        lambda ds: "".join(chr(d) for d in ds)
    )

# ---------- keys ----------
unquoted_key = st.lists(unquoted_chars, min_size=1, max_size=12).map("".join)
empty_or_unquoted = st.one_of(st.just(""), unquoted_key)

def _basic_string_body():
    # avoid quotes, backslashes, newlines, and raw NUL
    safe = st.characters(blacklist_categories=("Cs",), blacklist_characters='\\"\n\r\x00')
    esc = st.one_of(
        st.sampled_from(['\\"', '\\\\', '\\b', '\\f', '\\n', '\\r', '\\t', '\\/', '\\u0000']),
        st.builds(lambda h: "\\u" + h, _digit_range(0, 15, 4).map(lambda s: s)),
        st.builds(lambda h: "\\U" + h, _digit_range(0, 15, 8)),
        st.just("\\u00e9"),
        st.just("\\U0001F600"),
    )
    parts = st.one_of(safe, esc)
    return st.lists(parts, max_size=8).map("".join)

def _literal_string_body():
    safe = st.characters(blacklist_categories=("Cs",), blacklist_characters="'\n\r\x00")
    return st.lists(safe, max_size=8).map("".join)

basic_string = _basic_string_body().map(lambda s: '"' + s + '"')
literal_string = _literal_string_body().map(lambda s: "'" + s + "'")
ml_basic_body = st.one_of(
    st.characters(blacklist_categories=("Cs",), blacklist_characters='\\"\x00'),
    st.sampled_from(['\\"', '\\\\', '\\n', '\\t', '\\u0041']),
    st.just("\n"),
)
ml_basic_string = st.lists(ml_basic_body, max_size=10).map(lambda xs: '"""' + "".join(xs) + '"""')
ml_literal_body = st.one_of(
    st.characters(blacklist_categories=("Cs",), blacklist_characters="'\x00"),
    st.just("\n"),
)
ml_literal_string = st.lists(ml_literal_body, max_size=10).map(lambda xs: "'''" + "".join(xs) + "'''")

any_string = st.one_of(basic_string, literal_string, ml_basic_string, ml_literal_string)

quoted_key = st.one_of(basic_string, literal_string)
simple_key = st.one_of(quoted_key, unquoted_key, st.just('""'))
dotted_key = st.lists(simple_key, min_size=2, max_size=4).map(".".join)
key = st.one_of(simple_key, dotted_key)

# ---------- numbers ----------
def _dec_int():
    sign = st.sampled_from(["", "+", "-"])
    body = st.one_of(
        _digit_range(0, 9, 1),
        st.lists(digits, min_size=1, max_size=20).map("".join),
        st.just("007"),
        st.just("0"),
        st.just("1_000"),
        st.just("9" * 40),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])

hex_int = st.lists(hexd, min_size=1, max_size=16).map(lambda xs: "0x" + "".join(xs))
oct_int = st.lists(st.characters(min_codepoint=48, max_codepoint=55), min_size=1, max_size=16).map(
    lambda xs: "0o" + "".join(xs)
)
bin_int = st.lists(st.sampled_from("01"), min_size=1, max_size=16).map(lambda xs: "0b" + "".join(xs))
integer = st.one_of(_dec_int(), hex_int, oct_int, bin_int)

def _float():
    sign = st.sampled_from(["", "+", "-"])
    frac = st.one_of(
        st.just("."),
        st.builds(lambda d: "." + d, _digit_range(0, 9, 1)),
        st.just(".5"),
        st.just(".0"),
    )
    exp = st.one_of(
        st.just(""),
        st.builds(lambda s, e: "e" + s + e,
                  st.sampled_from(["", "+", "-"]),
                  _digit_range(0, 9, 3)),
        st.just("e309"),
        st.just("E-10"),
    )
    mant = st.one_of(st.just("1"), _digit_range(0, 9, 1), st.just("123"))
    return st.tuples(sign, mant, frac, exp).map(lambda t: t[0] + t[1] + t[2] + t[3])

inf_nan = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])
floating_point = st.one_of(_float(), inf_nan)

# ---------- dates ----------
def _date():
    y = _digit_range(0, 9, 4)
    m = _digit_range(0, 9, 2)
    d = _digit_range(0, 9, 2)
    return st.tuples(y, m, d).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])

def _partial_time():
    h = _digit_range(0, 9, 2)
    mi = _digit_range(0, 9, 2)
    s = _digit_range(0, 9, 2)
    frac = st.one_of(st.just(""), st.builds(lambda d: "." + d, _digit_range(0, 9, 3)))
    return st.tuples(h, mi, s, frac).map(lambda t: t[0] + ":" + t[1] + ":" + t[2] + t[3])

offset = st.one_of(st.just("Z"), st.builds(
    lambda s, h, m: s + h + ":" + m,
    st.sampled_from(["+", "-"]),
    _digit_range(0, 9, 2),
    _digit_range(0, 9, 2),
))
local_date = _date()
local_time = _partial_time()
local_date_time = st.tuples(_date(), st.sampled_from(["T", "t", " "]), _partial_time()).map(
    lambda t: t[0] + t[1] + t[2]
)
offset_date_time = st.tuples(_date(), st.sampled_from(["T", "t", " "]), _partial_time(), offset).map(
    lambda t: t[0] + t[1] + t[2] + t[3]
)
date_time = st.one_of(local_date, local_time, local_date_time, offset_date_time)

bool_ = st.sampled_from(["true", "false"])

# ---------- recursive values ----------
scalar = st.one_of(any_string, integer, floating_point, bool_, date_time)

def _array_items():
    # array elements separated by commas, optional whitespace/newlines/comments
    sep = st.one_of(st.just(", "), st.just(","), st.just(",\n"), st.just(" , "))
    elem = st.one_of(scalar, st.just(""))  # empty element unlikely; keep simple
    return st.lists(elem, max_size=4).map(lambda xs: sep.join(xs))

def _inline_table_items():
    kv = st.tuples(key, st.one_of(scalar, st.just("1"))).map(lambda t: t[0] + " = " + t[1])
    return st.lists(kv, max_size=3).map(lambda xs: ", ".join(xs))

def _bracket_array(items):
    return "[" + items + "]"

def _brace_table(items):
    return "{" + items + "}"

# Use recursive for nesting; depth band 1500-2048 is handled via a separate deep strategy.
def _value_leaf():
    return scalar

def _value_rec():
    return st.one_of(
        scalar,
        st.builds(_bracket_array, _array_items()),
        st.builds(_brace_table, _inline_table_items()),
    )

value = st.recursive(
    _value_leaf(),
    lambda children: st.one_of(
        st.lists(children, max_size=4).map(lambda xs: "[" + ", ".join(xs) + "]"),
        st.lists(children, max_size=3).map(lambda xs: "{" + ", ".join("k%d = %s" % (i, v) for i, v in enumerate(xs)) + "}"),
    ),
    max_leaves=8,
)

# Deep nesting strategy: arrays nested to depth in 1500-2048
deep_depth = st.integers(min_value=1500, max_value=2048)
def _deep_array(depth):
    return "[" * depth + "1" + "]" * depth
deep_array = deep_depth.map(_deep_array)

# ---------- documents ----------
def _comment():
    body = st.lists(
        st.characters(blacklist_categories=("Cs",), blacklist_characters="\n\r\x00"),
        max_size=20,
    ).map("".join)
    return body.map(lambda s: "#" + s)

def _key_value():
    return st.tuples(key, value).map(lambda t: t[0] + " = " + t[1] + "\n")

def _table_header():
    return key.map(lambda k: "[" + k + "]\n")

def _array_table_header():
    return key.map(lambda k: "[[" + k + "]]\n")

def _line():
    return st.one_of(
        _key_value(),
        _table_header(),
        _array_table_header(),
        _comment().map(lambda c: c + "\n"),
        st.just("\n"),
        st.just("\r\n"),
    )

document = st.lists(_line(), max_size=8).map("".join)

# ---------- malformed near-valid inputs ----------
malformed = st.one_of(
    # missing closing bracket
    st.tuples(key, scalar).map(lambda t: t[0] + " = [" + t[1]),
    # doubled delimiter
    st.tuples(key, scalar).map(lambda t: t[0] + " = [[" + t[1] + "]]"),
    # unterminated basic string
    st.tuples(key, _basic_string_body()).map(lambda t: t[0] + ' = "' + t[1]),
    # unterminated literal string
    st.tuples(key, _literal_string_body()).map(lambda t: t[0] + " = '" + t[1]),
    # stray token
    st.just("stray_token\n"),
    st.just("[unclosed\n"),
    st.just("key = \n"),
    st.just("= value\n"),
    st.just("key = {a = 1\n"),
    st.just("key = 1 2\n"),
    # missing equals
    st.tuples(key, scalar).map(lambda t: t[0] + " " + t[1] + "\n"),
)

# ---------- combined strategy ----------
strategy = st.one_of(
    document,
    deep_array.map(lambda a: "deep = " + a + "\n"),
    malformed,
    # empty / comment-only documents
    st.just(""),
    st.just("\n"),
    _comment(),
    # duplicate keys deliberately (parser rejects; expected)
    st.tuples(unquoted_key, scalar).map(lambda t: t[0] + " = " + t[1] + "\n" + t[0] + " = " + t[1] + "\n"),
    # extreme numbers
    st.just("big = 1e309\n"),
    st.just("huge = " + "9" * 100 + "\n"),
    st.just("neg = -" + "9" * 100 + "\n"),
    # control chars in strings/comments
    st.just('ctl = "x\x01y"\n'),
    st.just("# comment \x01\n"),
    st.just('nul = "\\u0000"\n'),
    # calendar-invalid date
    st.just("d = 1979-02-30\n"),
    # leading zeros, odd floats
    st.just("z = 007\n"),
    st.just("f1 = 1.\n"),
    st.just("f2 = .5\n"),
    # trailing comma in inline table
    st.just("t = {a = 1,}\n"),
    # empty quoted key
    st.just('"" = 1\n'),
    # long key
    st.just("k" * 10000 + " = 1\n"),
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.