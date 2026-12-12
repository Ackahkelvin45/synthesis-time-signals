```python
from hypothesis import strategies as st
import json

# Helper builders and alphabets
_non_nul_char = st.characters(blacklist_characters=['\x00', '\r'])  # avoid raw NUL and bare CR
_no_quote_no_backslash = st.characters(blacklist_characters=['"', "'", '\\', '\n', '\x00', '\r'])
_no_single_quote = st.characters(blacklist_characters=["'", "\n", "\x00", '\r'])
_no_triple_double = st.characters(blacklist_characters=['\x00', '\r'])
_bare_key_alpha = st.characters(whitelist_categories=('Ll', 'Lu', 'Nd'), blacklist_characters=['\x00', '\r'])  # letters+digits
_bare_key_char = st.characters(blacklist_characters=['\x00', '\r', ' '])  # more permissive, but we'll filter with regex if needed

# small utilities
def insert_underscores(s):
    # randomly insert underscores in digit runs
    import random
    out = []
    for ch in s:
        out.append(ch)
        if ch.isdigit() and random.random() < 0.15:
            out.append('_')
    return ''.join(out)

def mk_dec_int_str(n, allow_leading_zero=True):
    if n == 0:
        return "0"
    s = str(n)
    if allow_leading_zero and st.randoms().example().randint(0, 10) == 0:
        # sometimes emit leading zeros
        s = "0" + s
    # randomly add underscores
    if len(s) > 2 and st.randoms().example().randint(0, 10) < 4:
        s = insert_underscores(s)
    if st.randoms().example().randint(0, 10) < 3:
        # sometimes add sign
        s = st.sampled_from(["+", "-"]).example() + s
    return s

# Primitive value strategies
# Strings: basic, multi-line basic, literal, multi-line literal
basic_string_content = st.lists(
    st.one_of(
        st.text(alphabet=_no_quote_no_backslash, min_size=1, max_size=8),
        st.sampled_from(["\\n", "\\t", "\\r", "\\b", "\\f", "\\\"", "\\\\", "\\u0000", "\\U00000041", "\\q", "\\x01"])
    ),
    min_size=0,
    max_size=6
).map("".join)

basic_string = basic_string_content.map(lambda s: '"' + s + '"')

ml_basic_parts = st.lists(
    st.one_of(
        st.text(alphabet=_no_triple_double, min_size=0, max_size=16),
        st.sampled_from(["\\\n", "\\n", "\\t", "\n", "\r\n", "\\u263A", "\\U0001F600"])
    ),
    min_size=0,
    max_size=8
).map("".join).map(lambda s: '"""' + s + '"""')

literal_string_content = st.text(alphabet=_no_single_quote, min_size=0, max_size=12)
literal_string = literal_string_content.map(lambda s: "'" + s + "'")

ml_literal_content = st.lists(
    st.one_of(
        st.text(alphabet=st.characters(blacklist_characters=['\x00']), min_size=0, max_size=16),
        st.sampled_from(["\n", "\r\n", "'''", "''", "'''bad"])
    ),
    min_size=0,
    max_size=6
).map("".join).map(lambda s: "'''" + s + "'''")

string_value = st.one_of(basic_string, ml_basic_parts, literal_string, ml_literal_content)

# Integers
dec_int_small = st.integers(min_value=-10**6, max_value=10**6).map(lambda n: mk_dec_int_str(abs(n)) if n >= 0 else "-" + mk_dec_int_str(abs(n)))
dec_int_big = st.integers(min_value=0, max_value=10**50).map(lambda n: mk_dec_int_str(n))
hex_int = st.integers(min_value=0, max_value=2**64).map(lambda n: "0x" + insert_underscores(hex(n)[2:]))
oct_int = st.integers(min_value=0, max_value=2**50).map(lambda n: "0o" + insert_underscores(oct(n)[2:]))
bin_int = st.integers(min_value=0, max_value=2**60).map(lambda n: "0b" + insert_underscores(bin(n)[2:]))
dec_int = st.one_of(dec_int_small, dec_int_big)

integer_value = st.one_of(dec_int, hex_int, oct_int, bin_int)

# Floats
def make_float_str(f):
    if f != f:
        return "nan"
    if f == float("inf"):
        return "inf"
    if f == float("-inf"):
        return "-inf"
    # regular float; try to create forms like 1., .5, 1e10
    s = repr(f)
    # sometimes force '1.' style if integer-looking
    if '.' in s:
        return s
    if st.randoms().example().randint(0, 10) < 3:
        return s + '.'
    if st.randoms().example().randint(0, 10) < 3:
        return '.' + s
    # exponent
    return s + 'e' + str(st.randoms().example().randint(-400, 400))

float_value = st.one_of(
    st.floats(allow_nan=False, allow_infinity=False, width=32).map(make_float_str),
    st.sampled_from(["inf", "-inf", "nan", "+inf"]),
    st.floats(allow_nan=True, allow_infinity=True).map(lambda f: "nan" if f != f else ("inf" if f > 0 else "-inf" if f < 0 else "0.0"))
)

# Booleans
bool_value = st.sampled_from(["true", "false"])

# Date/time forms (may be calendar-invalid)
def fmt2(n):
    return f"{n:02d}"

date_value = st.one_of(
    # local date
    st.tuples(st.integers(0, 9999), st.integers(1, 12), st.integers(1, 31)).map(lambda t: f"{t[0]:04d}-{fmt2(t[1])}-{fmt2(t[2])}"),
    # local time
    st.tuples(st.integers(0,23), st.integers(0,59), st.integers(0,59), st.booleans(), st.integers(0,999999)).map(
        lambda t: f"{fmt2(t[0])}:{fmt2(t[1])}:{fmt2(t[2])}" + (("." + str(t[4])) if t[3] else "")
    ),
    # local date-time with space or T
    st.tuples(st.integers(0, 9999), st.integers(1,12), st.integers(1,31), st.sampled_from(["T","t"," "]), st.integers(0,23), st.integers(0,59), st.integers(0,59)).map(
        lambda t: f"{t[0]:04d}-{fmt2(t[1])}-{fmt2(t[2])}{t[3]}{fmt2(t[4])}:{fmt2(t[5])}:{fmt2(t[6])}"
    ),
    # offset date-time
    st.tuples(st.integers(0,9999), st.integers(1,12), st.integers(1,31), st.sampled_from(["T"," "]), st.integers(0,23), st.integers(0,59), st.integers(0,59), st.sampled_from(["Z","+","-"]), st.integers(0,23), st.integers(0,59)).map(
        lambda t: f"{t[0]:04d}-{fmt2(t[1])}-{fmt2(t[2])}{t[3]}{fmt2(t[4])}:{fmt2(t[5])}:{fmt2(t[6])}" + ( "Z" if t[7]=="Z" else f"{t[7]}{fmt2(t[8])}:{fmt2(t[9])}" )
    )
)

# Keys
unquoted_key = st.text(alphabet=st.characters(whitelist_categories=('Lu','Ll','Nd'), blacklist_characters=['\x00', '\r', ' ']), min_size=1, max_size=10)
quoted_key = st.one_of(basic_string, literal_string)  # keys can be quoted
simple_key = st.one_of(unquoted_key, quoted_key)

dotted_key = st.lists(simple_key, min_size=1, max_size=4).map(lambda parts: ".".join(parts))

# Comments and newline variants
comment = st.one_of(st.just(""), st.text(alphabet=st.characters(blacklist_characters=['\n', '\r', '\x00']), min_size=1, max_size=30).map(lambda s: "# " + s))
newline = st.sampled_from(["\n", "\r\n"])

# The recursive construction for arrays and inline tables
# base values (strings, numbers, bools, dates)
primitive_value = st.one_of(string_value, integer_value, float_value, bool_value, date_value)

# Deferred to be used inside recursive extensions
value_rec = st.deferred(lambda: value_strat)

# Inline table generator - must not contain newlines
def inline_table_of(inner):
    # generate 0..6 key/value pairs, possibly trailing comma
    kv = st.tuples(
        st.one_of(unquoted_key, quoted_key),
        inner
    ).map(lambda kv: kv[0] + " = " + kv[1])
    kvs = st.lists(kv, min_size=0, max_size=6).map(lambda items:
        (", ".join(items) + ("," if st.randoms().example().randint(0,10) == 0 and items else ""))
    )
    return kvs.map(lambda body: "{" + body + "}")

# Array generator - allow nested arrays and multiline with comments
def array_of(inner):
    # empty array
    empty = st.just("[]")
    # inline array with 0..6 elements, allow trailing comma
    elems = st.lists(inner, min_size=0, max_size=6).map(lambda items:
        "[" + ", ".join(items) + ("," if st.randoms().example().randint(0,10) == 0 and items else "") + "]"
    )
    # multiline array: elements separated by commas and newlines and comments, possibly with nested arrays
    def mk_multiline(items):
        # items is list of strings
        lines = []
        for it in items:
            # sometimes add inline comment to each element
            if st.randoms().example().randint(0, 6) == 0:
                lines.append("  " + it + "  # inline")
            else:
                lines.append("  " + it)
        return "[" + "\n".join(lines) + "\n]"
    multiline = st.lists(inner, min_size=1, max_size=6).map(lambda items: mk_multiline(items))
    # deep nesting generator to hit parser recursion; occasionally produce extremely deep nested empty arrays
    def deep_nested():
        # pick depth biased to small but sometimes huge
        r = st.randoms().example().randint(0, 1000)
        if r == 0:
            depth = st.randoms().example().randint(1500, 2048)
        elif r < 5:
            depth = st.randoms().example().randint(200, 1500)
        else:
            depth = st.randoms().example().randint(1, 60)
        return "[" * depth + "]" * depth
    deep = st.integers(min_value=1, max_value=300).map(lambda d: "[" * d + "]" * d)
    # assemble choices
    return st.one_of(empty, elems, multiline, deep)

# Extension function used by st.recursive
def extend_with(inner):
    return st.one_of(array_of(inner), inline_table_of(inner))

# Build value_strat using recursion: primitives extended by array and inline table (which are recursive)
value_strat = st.recursive(primitive_value, extend_with, max_leaves=200)

# Key/value line: key = value with optional comment
expr_kv = st.tuples(st.one_of(dotted_key, simple_key), value_strat, comment).map(
    lambda t: (t[0] if isinstance(t[0], str) else t[0]) + " = " + t[1] + ((" " + t[2]) if t[2] else "")
)

# Table and array-of-tables
expr_table = st.one_of(
    dotted_key.map(lambda k: "[" + k + "]"),
    dotted_key.map(lambda k: "[[" + k + "]]")
)

# Comment-only or blank lines
expr_comment = st.one_of(comment.map(lambda c: c), st.just(""))

# Expression can be key/value or table or comment
expression = st.one_of(expr_kv, expr_table, expr_comment)

# Document: sequence of expressions joined by newlines; allow documents with no trailing newline
document = st.lists(expression, min_size=0, max_size=25).map(lambda parts:
    # decide newline type
    (lambda parts: (("\n".join(parts)).rstrip() ))(parts)
)

# Final top-level strategy
strategy = document.map(lambda s: s)
```