Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Character / atom building blocks
# ---------------------------------------------------------------------------

# Bare keys: only ASCII letters, digits, '-' and '_' (non-ASCII bare keys are
# rejected by the parser, so we never emit them as bare keys).
bare_key_char = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)

def _str_of(chars, min_size=1, max_size=12):
    return st.lists(chars, min_size=min_size, max_size=max_size).map("".join)

unquoted_key = _str_of(bare_key_char, 1, 12)


# ---------------------------------------------------------------------------
# Strings: four quoting forms with escapes / non-ASCII / control bytes
# ---------------------------------------------------------------------------

simple_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t", "\\/"]
)

def _u_escape():
    return st.integers(min_value=0, max_value=0x10FFFF).map(
        lambda n: "\\u%04X" % n
    )

def _U_escape():
    return st.integers(min_value=0, max_value=0x10FFFF).map(
        lambda n: "\\U%08X" % n
    )

escape_seq = st.one_of(simple_escapes, _u_escape(), _U_escape())

# Characters allowed raw inside a basic string: anything except '"', '\\', '\n'.
# We allow non-ASCII and raw control chars (parser accepts them).
basic_string_char = st.one_of(
    st.characters(blacklist_categories=("Cs",), blacklist_characters='\\"\n'),
    st.characters(min_codepoint=1, max_codepoint=0x1F),  # raw control bytes
)

basic_string_body = st.lists(
    st.one_of(basic_string_char, escape_seq), min_size=0, max_size=10
).map("".join)

basic_string = basic_string_body.map(lambda b: '"' + b + '"')

# Literal string: anything except ' and newline.
literal_string_char = st.characters(
    blacklist_categories=("Cs",), blacklist_characters="'\n"
)
literal_string_body = st.lists(
    literal_string_char, min_size=0, max_size=10
).map("".join)
literal_string = literal_string_body.map(lambda b: "'" + b + "'")

# Multiline basic: """ ... """ with ML_ESC (backslash-newline) allowed.
ml_basic_char = st.one_of(
    st.characters(blacklist_categories=("Cs",), blacklist_characters='"\\'),
    escape_seq,
    st.just("\\\n"),
    st.just("\\\r\n"),
)
ml_basic_body = st.lists(ml_basic_char, min_size=0, max_size=10).map("".join)
ml_basic_string = ml_basic_body.map(lambda b: '"""' + b + '"""')

# Multiline literal: ''' anything ''' (no restriction, but avoid ''' terminator).
ml_literal_char = st.characters(blacklist_categories=("Cs",))
ml_literal_body = st.lists(ml_literal_char, min_size=0, max_size=10).map("".join)
ml_literal_string = ml_literal_body.map(lambda b: "'''" + b + "'''")

any_string = st.one_of(
    basic_string, literal_string, ml_basic_string, ml_literal_string
)


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

def _dec_int():
    sign = st.sampled_from(["", "", "+", "-"])
    digits = st.one_of(
        st.integers(min_value=0, max_value=9).map(str),
        st.lists(st.integers(min_value=0, max_value=9), min_size=2, max_size=30)
        .map(lambda ds: "".join(map(str, ds))),
        # underscores between digits
        st.lists(
            st.integers(min_value=0, max_value=9), min_size=2, max_size=20
        ).map(lambda ds: "_".join(map(str, ds))),
        # leading zeros (accepted by parser)
        st.integers(min_value=0, max_value=40).map(lambda n: "0" * n + "7"),
        # extreme magnitudes
        st.just("9" * 40),
        st.just("-" + "9" * 40),
    )
    return st.tuples(sign, digits).map(lambda t: t[0] + t[1])

hex_digit = st.sampled_from("0123456789abcdefABCDEF")
def _based_int(prefix, digitstr):
    d = st.sampled_from(digitstr)
    body = st.lists(d, min_size=1, max_size=16).map("".join)
    return body.map(lambda b: prefix + b)

hex_int = _based_int("0x", "0123456789abcdefABCDEF")
oct_int = _based_int("0o", "01234567")
bin_int = _based_int("0b", "01")

integer = st.one_of(_dec_int(), hex_int, oct_int, bin_int)

def _float():
    sign = st.sampled_from(["", "", "+", "-"])
    exp = st.one_of(
        st.just(""),
        st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            st.integers(min_value=0, max_value=400).map(str),
        ).map(lambda t: t[0] + t[1] + t[2]),
    )
    frac = st.one_of(
        st.just(""),
        st.integers(min_value=0, max_value=10**6).map(lambda n: "." + str(n)),
        st.just("."),  # accepted by parser (1.)
    )
    lead = st.one_of(
        st.integers(min_value=0, max_value=10**6).map(str),
        st.just(""),  # accepted (.5)
    )
    return st.tuples(sign, lead, frac, exp).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )

# Ensure floats are actually float-shaped (have '.' or exponent).
def _real_float():
    return st.one_of(
        st.tuples(
            st.sampled_from(["", "+", "-"]),
            st.integers(min_value=0, max_value=10**9).map(str),
            st.just("."),
            st.integers(min_value=0, max_value=10**9).map(str),
        ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
        st.tuples(
            st.integers(min_value=0, max_value=10**6).map(str),
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            st.integers(min_value=0, max_value=400).map(str),
        ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
        st.just("1e309"),
        st.just("-1e309"),
        st.just("1."),
        st.just(".5"),
    )

inf_nan = st.sampled_from(
    ["inf", "+inf", "-inf", "nan", "+nan", "-nan"]
)

floating_point = st.one_of(_real_float(), inf_nan)


# ---------------------------------------------------------------------------
# Booleans and date-times
# ---------------------------------------------------------------------------

boolean = st.sampled_from(["true", "false"])

def _two(minv, maxv):
    return st.integers(min_value=minv, max_value=maxv).map(lambda n: "%02d" % n)

def _four(minv, maxv):
    return st.integers(min_value=minv, max_value=maxv).map(lambda n: "%04d" % n)

full_date = st.tuples(
    _four(0, 9999), _two(0, 99), _two(0, 99)
).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])

partial_time = st.tuples(
    _two(0, 99), _two(0, 99), _two(0, 99),
    st.one_of(st.just(""), st.integers(0, 999999).map(lambda n: "." + str(n))),
).map(lambda t: t[0] + ":" + t[1] + ":" + t[2] + t[3])

offset = st.one_of(
    st.just("Z"),
    st.just("z"),
    st.tuples(
        st.sampled_from(["+", "-"]), _two(0, 23), _two(0, 59)
    ).map(lambda t: t[0] + t[1] + ":" + t[2]),
)

delim = st.sampled_from(["T", "t", " "])

offset_date_time = st.tuples(full_date, delim, partial_time, offset).map(
    lambda t: t[0] + t[1] + t[2] + t[3]
)
local_date_time = st.tuples(full_date, delim, partial_time).map(
    lambda t: t[0] + t[1] + t[2]
)
local_date = full_date
local_time = partial_time

date_time = st.one_of(
    offset_date_time, local_date_time, local_date, local_time
)


# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# ---------------------------------------------------------------------------

# scalar values (no recursion)
scalar_value = st.one_of(
    any_string,
    integer,
    floating_point,
    boolean,
    date_time,
)

# We build recursive values with st.recursive, bounded so nesting stays in the
# interesting band but never explodes.  Depth handled via max_leaves.
def _extend(children):
    """Given a strategy for child values, build array / inline-table values."""
    array_of = st.lists(children, min_size=0, max_size=4).map(
        lambda xs: "[" + ", ".join(xs) + "]"
    )
    # multiline array with comments / trailing comma
    ml_array = st.lists(children, min_size=0, max_size=3).map(
        lambda xs: "[\n  "
        + ",\n  ".join(xs)
        + ("," if xs else "")
        + "\n]"
    )
    inline_pair = st.tuples(
        st.one_of(unquoted_key, basic_string, literal_string),
        children,
    ).map(lambda t: t[0] + " = " + t[1])
    inline_table = st.lists(inline_pair, min_size=0, max_size=4).map(
        lambda ps: "{" + ", ".join(ps) + "}"
    )
    inline_table_trailing = st.lists(inline_pair, min_size=1, max_size=3).map(
        lambda ps: "{" + ", ".join(ps) + ",}"
    )
    return st.one_of(array_of, ml_array, inline_table, inline_table_trailing)

value = st.recursive(
    scalar_value,
    _extend,
    max_leaves=40,
)


# ---------------------------------------------------------------------------
# Keys and key/values
# ---------------------------------------------------------------------------

simple_key = st.one_of(
    unquoted_key,
    basic_string,
    literal_string,
)

dotted_key = st.lists(simple_key, min_size=2, max_size=4).map(
    lambda ks: ".".join(ks)
)

key = st.one_of(simple_key, dotted_key)

key_value = st.tuples(key, value).map(lambda t: t[0] + " = " + t[1])


# ---------------------------------------------------------------------------
# Comments and whitespace
# ---------------------------------------------------------------------------

# Comment: '#' then anything except newline; parser accepts raw control chars.
comment_char = st.characters(blacklist_categories=("Cs",), blacklist_characters="\n")
comment = st.lists(comment_char, min_size=0, max_size=15).map(
    lambda cs: "#" + "".join(cs)
)


# ---------------------------------------------------------------------------
# Document assembly
# ---------------------------------------------------------------------------

def _table():
    return st.tuples(
        st.lists(simple_key, min_size=1, max_size=3).map(lambda ks: ".".join(ks)),
        st.one_of(st.just(""), comment),
    ).map(lambda t: "[" + t[0] + "]" + ((" " + t[1]) if t[1] else ""))

def _array_table():
    return st.tuples(
        st.lists(simple_key, min_size=1, max_size=3).map(lambda ks: ".".join(ks)),
        st.one_of(st.just(""), comment),
    ).map(lambda t: "[[" + t[0] + "]]" + ((" " + t[1]) if t[1] else ""))

table = st.one_of(_table(), _array_table())

# A line is a key/value, a table header, or a bare comment.
line = st.one_of(
    key_value,
    table,
    comment,
    st.just(""),  # blank line
)

def _doc():
    return st.lists(
        st.tuples(line, st.one_of(st.just("\n"), st.just("\r\n"))),
        min_size=0,
        max_size=8,
    ).map(lambda pairs: "".join(a + b for a, b in pairs))

# Whole valid document (may lack trailing newline).
valid_document = _doc()


# ---------------------------------------------------------------------------
# Near-valid-but-malformed mutations
# ---------------------------------------------------------------------------

def _mutate(s):
    """Apply a single structural corruption to a valid document."""
    mutations = [
        # drop last char (may unterminate a string / remove delimiter)
        lambda x: x[:-1] if x else x,
        # doubled delimiter somewhere
        lambda x: x + "]" if x else "]",
        lambda x: x + "}" if x else "}",
        lambda x: x + '"' if x else '"',
        # stray token appended
        lambda x: x + " = ",
        lambda x: x + " = = 1",
        # unterminated string appended
        lambda x: x + '\nbad = "unterminated',
        # doubled equals
        lambda x: x.replace(" = ", " == ", 1),
        # stray bracket
        lambda x: "[" + x,
        # trailing garbage
        lambda x: x + "\n@@@",
    ]
    return st.sampled_from(mutations).map(lambda f: f(s))

malformed_document = valid_document.flatmap(_mutate)


# ---------------------------------------------------------------------------
# Edge-case documents: empty containers, deep nesting, duplicate keys, etc.
# ---------------------------------------------------------------------------

edge_documents = st.one_of(
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("a = []"),
    st.just("a = {}"),
    st.just("a = [[]]"),
    st.just("a = [{}]"),
    st.just("a = {b = {}}"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just("a = 1e309"),
    st.just("a = 1979-02-30"),
    st.just("a = {b = 1,}"),
    # duplicate keys (parser rejects; still interesting)
    st.just("a = 1\na = 2"),
    # duplicate tables
    st.just("[t]\n[t]"),
    # newline inside inline table (rejected)
    st.just("a = {b = 1,\nc = 2}"),
    # invalid escape
    st.just('a = "\\q"'),
    # unterminated string
    st.just('a = "unterminated'),
    # non-ASCII bare key (rejected)
    st.just("k\u00e9y = 1"),
    # embedded \u0000 escape inside a string (fine)
    st.just('a = "x\\u0000y"'),
    # CRLF document
    st.just("a = 1\r\nb = 2\r\n"),
    # tab indentation
    st.just("\ta = 1"),
    # long key
    st.just("k" * 10000 + " = 1"),
    # super-table after sub-table
    st.just("[a.b]\nx = 1\n[a]\ny = 2"),
    # mixed-type array
    st.just('a = [1, "x", true, 1.5, 1979-05-27]'),
    # multiline array with comments
    st.just("a = [\n  1, # one\n  2,\n]"),
    # space separator date-time
    st.just("a = 1979-05-27 07:32:00Z"),
)


# ---------------------------------------------------------------------------
# Deep nesting band (concentrate interesting depth 1500-2048)
# ---------------------------------------------------------------------------

def _deep_array():
    depth = st.integers(min_value=1500, max_value=2048)
    return depth.map(lambda d: "a = " + "[" * d + "]" * d)

def _deep_inline():
    depth = st.integers(min_value=1500, max_value=2048)
    return depth.map(
        lambda d: "a = " + "{b = " * d + "1" + "}" * d
    )

deep_document = st.one_of(_deep_array(), _deep_inline())


# ---------------------------------------------------------------------------
# Final strategy
# ---------------------------------------------------------------------------

strategy = st.one_of(
    valid_document,
    malformed_document,
    edge_documents,
    deep_document,
    # a single key/value as a minimal document
    key_value,
    # single table
    table,
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.