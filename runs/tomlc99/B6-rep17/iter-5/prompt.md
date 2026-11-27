Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Basic character / token fragments
# ---------------------------------------------------------------------------

# Characters allowed in a bare (unquoted) key: A-Za-z0-9_-
_bare_chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"

# No raw NUL anywhere. Raw control bytes (except NUL) are allowed and interesting.
_control_chars = [chr(c) for c in range(1, 32) if c != 0] + [chr(127)]


def _no_nul(s):
    return s.replace("\x00", "")


# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

bare_key = st.text(_bare_chars, min_size=1, max_size=12)

# quoted keys: basic and literal
_quoted_key_basic = st.text(
    st.characters(blacklist_characters='"\x00\n'), min_size=0, max_size=12
).map(lambda s: '"' + s + '"')

_quoted_key_literal = st.text(
    st.characters(blacklist_characters="'\x00\n"), min_size=0, max_size=12
).map(lambda s: "'" + s + "'")

simple_key = st.one_of(bare_key, _quoted_key_basic, _quoted_key_literal)

dotted_key = st.lists(simple_key, min_size=2, max_size=4).map(lambda parts: ".".join(parts))

key = st.one_of(simple_key, dotted_key)


# ---------------------------------------------------------------------------
# Strings -- all four quoting forms with escapes / non-ASCII / control bytes
# ---------------------------------------------------------------------------

_escapes = [
    '\\"', "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t", "\\/",
    "\\u0000", "\\u00e9", "\\u4e2d", "\\U0001F600", "\\uFFFF",
]

_basic_string_body = st.one_of(
    st.text(st.characters(blacklist_characters='"\\\x00\n'), max_size=10),
    st.sampled_from(_escapes),
    st.lists(
        st.one_of(
            st.text(st.characters(blacklist_characters='"\\\x00\n'), max_size=4),
            st.sampled_from(_escapes),
        ),
        max_size=5,
    ).map(lambda xs: "".join(xs)),
    st.sampled_from(_control_chars),
)

basic_string = _basic_string_body.map(lambda s: '"' + s + '"')

_literal_body = st.one_of(
    st.text(st.characters(blacklist_characters="'\x00\n"), max_size=10),
    st.sampled_from(_control_chars),
)
literal_string = _literal_body.map(lambda s: "'" + s + "'")

# Multiline basic: allow newlines, escapes, quotes (not triple-quote).
_ml_basic_body = st.one_of(
    st.text(st.characters(blacklist_characters='"\\\x00'), max_size=15),
    st.sampled_from(_escapes + ["\\\n", "\\\r\n"]),
    st.lists(
        st.one_of(
            st.text(st.characters(blacklist_characters='"\\\x00'), max_size=5),
            st.sampled_from(_escapes),
        ),
        max_size=6,
    ).map(lambda xs: "".join(xs)),
)
ml_basic_string = _ml_basic_body.map(lambda s: '"""' + s + '"""')

_ml_literal_body = st.text(st.characters(blacklist_characters="'\x00"), max_size=20)
ml_literal_string = _ml_literal_body.map(lambda s: "'''" + s + "'''")

string_value = st.one_of(basic_string, literal_string, ml_basic_string, ml_literal_string)


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digits = st.text("0123456789", min_size=1, max_size=8)

# decimal ints, including leading zeros (accepted by parser)
dec_int = st.one_of(
    _digits,
    st.sampled_from(["+0", "-0", "007", "+007", "-007", "9223372036854775807",
                     "9223372036854775808", "-9223372036854775808",
                     "99999999999999999999999999"]),
    st.tuples(
        st.sampled_from(["", "+", "-"]),
        _digits,
    ).map(lambda t: t[0] + t[1]),
    st.tuples(
        _digits,
        st.lists(_digits, min_size=1, max_size=3),
    ).map(lambda t: t[0] + "".join("_" + x for x in t[1])),
)

hex_int = st.tuples(
    st.sampled_from(["0x", "0X"]),
    st.text("0123456789abcdefABCDEF", min_size=1, max_size=8),
).map(lambda t: t[0] + t[1])

oct_int = st.tuples(
    st.sampled_from(["0o", "0O"]),
    st.text("01234567", min_size=1, max_size=8),
).map(lambda t: t[0] + t[1])

bin_int = st.tuples(
    st.sampled_from(["0b", "0B"]),
    st.text("01", min_size=1, max_size=8),
).map(lambda t: t[0] + t[1])

integer_value = st.one_of(dec_int, hex_int, oct_int, bin_int)

_float_specials = st.sampled_from(
    ["inf", "+inf", "-inf", "nan", "+nan", "-nan",
     "1e309", "-1e309", "1e-309", "1.0e9999", "0.0", "-0.0"]
)

_frac = st.text("0123456789", min_size=1, max_size=6)

float_value = st.one_of(
    _float_specials,
    st.tuples(
        st.one_of(_digits, st.just("")),
        st.just("."),
        _frac,
    ).map(lambda t: t[0] + t[1] + t[2]),
    st.tuples(
        _digits,
        st.just("."),
        st.one_of(_frac, st.just("")),
        st.one_of(
            st.tuples(st.sampled_from(["e", "E"]),
                      st.sampled_from(["", "+", "-"]),
                      _digits).map(lambda t: t[0] + t[1] + t[2]),
            st.just(""),
        ),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.just("1."),
    st.just(".5"),
    st.just("1.e10"),
)


# ---------------------------------------------------------------------------
# Booleans and date-times
# ---------------------------------------------------------------------------

bool_value = st.sampled_from(["true", "false"])

_two = st.text("0123456789", min_size=2, max_size=2)
_four = st.text("0123456789", min_size=4, max_size=4)

_year = st.one_of(_four, st.sampled_from(["0000", "9999", "1979", "2024"]))
_month = st.one_of(_two, st.sampled_from(["00", "13", "02", "12"]))
_day = st.one_of(_two, st.sampled_from(["00", "30", "31", "32"]))
_hour = st.one_of(_two, st.sampled_from(["00", "23", "24", "99"]))
_minute = st.one_of(_two, st.sampled_from(["00", "59", "60"]))
_second = st.one_of(_two, st.sampled_from(["00", "59", "60", "61"]))
_secfrac = st.tuples(st.just("."), st.text("0123456789", min_size=1, max_size=6)).map(
    lambda t: t[0] + t[1]
)

_full_date = st.tuples(_year, st.just("-"), _month, st.just("-"), _day).map(
    lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
)

_partial_time = st.tuples(
    _hour, st.just(":"), _minute, st.just(":"), _second,
    st.one_of(_secfrac, st.just("")),
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5])

_delim = st.sampled_from(["T", "t", " "])

_offset = st.one_of(
    st.just("Z"),
    st.tuples(
        st.sampled_from(["+", "-"]), _hour, st.just(":"), _minute
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
)

offset_date_time = st.tuples(_full_date, _delim, _partial_time, _offset).map(
    lambda t: t[0] + t[1] + t[2] + t[3]
)
local_date_time = st.tuples(_full_date, _delim, _partial_time).map(
    lambda t: t[0] + t[1] + t[2]
)
local_date = _full_date
local_time = _partial_time

date_time_value = st.one_of(offset_date_time, local_date_time, local_date, local_time)


# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# ---------------------------------------------------------------------------

def _join_values(values, sep):
    return sep.join(values)


# Leaf values (non-recursive)
leaf_value = st.one_of(
    string_value,
    integer_value,
    float_value,
    bool_value,
    date_time_value,
)


def _array_strategy(children):
    # array: [ optional values, possibly with trailing comma, newlines ]
    inner = st.one_of(
        st.just(""),
        st.lists(children, min_size=1, max_size=5).map(
            lambda vs: ", ".join(vs) + ("," if len(vs) and vs[-1] == "" else "")
        ),
        st.lists(children, min_size=1, max_size=5).map(
            lambda vs: ", ".join(vs)
        ),
        st.lists(children, min_size=1, max_size=5).map(
            lambda vs: ",\n  ".join(vs) + ",\n"
        ),
    )
    return inner.map(lambda s: "[" + s + "]")


def _inline_table_strategy(children):
    # inline table: { key = value, ... } possibly with trailing comma
    def build(pairs):
        if not pairs:
            return "{}"
        body = ", ".join(pairs)
        return "{" + body + "}"

    pairs = st.lists(
        st.tuples(key, st.just(" = "), children).map(lambda t: t[0] + t[1] + t[2]),
        min_size=1,
        max_size=4,
    )
    trailing = st.booleans()
    return st.tuples(pairs, trailing).map(
        lambda pt: build(pt[0]) if not pt[1] else "{" + (", ".join(pt[0]) + "," if pt[0] else "") + "}"
    )


def _value_strategy(children):
    return st.one_of(
        leaf_value,
        _array_strategy(children),
        _inline_table_strategy(children),
    )


recursive_value = st.recursive(
    leaf_value,
    _value_strategy,
    max_leaves=30,
)


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

def _key_value_line(k, v):
    return k + " = " + v


key_value = st.tuples(key, recursive_value).map(lambda t: _key_value_line(t[0], t[1]))

# comments
_comment_body = st.text(
    st.characters(blacklist_characters="\x00\n"), max_size=20
)
comment = _comment_body.map(lambda s: "#" + s)

# table headers
standard_table = key.map(lambda k: "[" + k + "]")
array_table = key.map(lambda k: "[[" + k + "]]")

# expression: key_value or table or comment, with optional trailing comment
def _expr(kv_or_table):
    return st.tuples(
        kv_or_table,
        st.one_of(st.just(""), comment.map(lambda c: "  " + c)),
    ).map(lambda t: t[0] + t[1])


expr = st.one_of(
    _expr(key_value),
    _expr(standard_table),
    _expr(array_table),
    comment,
)

# document: expressions separated by newlines, possibly empty
document = st.lists(expr, min_size=0, max_size=8).map(
    lambda xs: "\n".join(xs)
)

# Add CRLF variants and trailing newline variants
def _with_line_endings(doc):
    return st.one_of(
        st.just(doc),
        st.just(doc + "\n"),
        st.just(doc.replace("\n", "\r\n")),
        st.just(doc.replace("\n", "\r\n") + "\r\n"),
    )


document_variants = document.flatmap(_with_line_endings)


# ---------------------------------------------------------------------------
# Malformed near-valid inputs
# ---------------------------------------------------------------------------

def _malformed(doc):
    # produce near-valid-but-malformed variants
    return st.one_of(
        st.just(doc + "["),
        st.just(doc + "]"),
        st.just(doc + "{"),
        st.just(doc + "}"),
        st.just(doc + ' = "unterminated'),
        st.just(doc + " = 'unterminated"),
        st.just(doc + " = 1 2 3"),
        st.just(doc + " = "),
        st.just(doc + " = {a = 1\n}"),
        st.just(doc + " = {a = 1,, b = 2}"),
        st.just(doc + " = [1,,2]"),
        st.just(doc + " = 0x"),
        st.just(doc + " = 0o8"),
        st.just(doc + " = 0b2"),
        st.just(doc + " = 1e"),
        st.just(doc + " = \\q"),
        st.just(doc + "\n  = 1"),
        st.just(doc + " = 1979-13-40"),
        st.just(doc + " = truex"),
    )


malformed_doc = st.one_of(
    document_variants,
    document_variants.flatmap(_malformed),
)


# ---------------------------------------------------------------------------
# Deep nesting: explicit construction of arrays/inline tables up to depth band
# ---------------------------------------------------------------------------

def _make_deep_array(depth):
    # Build deeply nested arrays: [[[...]]] with a leaf at center
    return "[" * depth + "1" + "]" * depth


def _make_deep_inline_table(depth):
    # {a = {a = {a = ... 1 ...}}}
    inner = "1"
    for _ in range(depth):
        inner = "{a = " + inner + "}"
    return inner


_deep_depth = st.integers(min_value=50, max_value=2048)

deep_array_doc = _deep_depth.map(
    lambda d: "deep = " + _make_deep_array(d)
)

deep_inline_doc = st.integers(min_value=10, max_value=500).map(
    lambda d: "deep = " + _make_deep_inline_table(d)
)

deep_doc = st.one_of(deep_array_doc, deep_inline_doc)


# ---------------------------------------------------------------------------
# Final strategy
# ---------------------------------------------------------------------------

# IMPROVED: bias toward a mix of realistic valid documents, deep nesting,
# and structural mutations of valid documents (rather than only appended
# garbage), which exercises parser recovery paths more effectively.
_valid_like = st.one_of(
    document_variants,
    deep_doc,
)

# Structural mutations: truncate, duplicate lines, swap delimiters, etc.
def _mutate(doc):
    if not doc:
        return st.just(doc)
    n = len(doc)
    return st.one_of(
        st.integers(min_value=0, max_value=n).map(lambda i: doc[:i]),
        st.just(doc.replace("=", ":", 1)),
        st.just(doc.replace("[", "]", 1)),
        st.just(doc.replace("]", "[", 1)),
        st.just(doc.replace("{", "}", 1)),
        st.just(doc.replace("}", "{", 1)),
        st.just(doc.replace('"', "", 1)),
        st.just(doc.replace("'", "", 1)),
        st.just(doc.replace("\n", "", 1)),
        st.just(doc + "\n" + doc),
        st.just(doc.replace(" ", "", 1)),
        st.just(doc.replace("\t", " ", 1)),
    )

mutated_doc = document_variants.flatmap(_mutate)

# IMPROVED: byte-level mutations of valid documents (insert/delete/replace
# single chars) to explore lexer/parser boundaries more finely than only
# structural delimiter swaps.
_mut_chars = st.sampled_from(
    list('=[]{}",\'#.0123456789 \n\r\t+-eE_\\')
)

def _byte_mutate(doc):
    n = len(doc)
    if n == 0:
        return st.one_of(
            st.just(""),
            _mut_chars.map(lambda c: c),
        )
    return st.one_of(
        # insert a char at a random position
        st.tuples(
            st.integers(min_value=0, max_value=n),
            _mut_chars,
        ).map(lambda t: doc[:t[0]] + t[1] + doc[t[0]:]),
        # delete a char at a random position
        st.integers(min_value=0, max_value=n - 1).map(
            lambda i: doc[:i] + doc[i + 1:]
        ),
        # replace a char at a random position
        st.tuples(
            st.integers(min_value=0, max_value=n - 1),
            _mut_chars,
        ).map(lambda t: doc[:t[0]] + t[1] + doc[t[0] + 1:]),
        # duplicate a slice
        st.tuples(
            st.integers(min_value=0, max_value=n),
            st.integers(min_value=0, max_value=n),
        ).map(lambda t: doc[:t[1]] + doc[t[0]:t[1]] + doc[t[1]:]),
    )

byte_mutated_doc = document_variants.flatmap(_byte_mutate)

strategy = st.one_of(
    _valid_like,
    malformed_doc,
    mutated_doc,
    byte_mutated_doc,
).map(_no_nul)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.