Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# Character sets
_ASCII_LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_DIGITS = "0123456789"
_UNQUOTED_CHARS = _ASCII_LETTERS + _DIGITS + "-_"
_PRINTABLE_SAFE = ''.join(chr(c) for c in range(32, 127) if c != 34 and c != 39 and c != 92)  # exclude " ' \ for safe quoted forms

# Basic building blocks

# Unquoted key: only ASCII letters, digits, - and _
unquoted_key = st.text(alphabet=list(_UNQUOTED_CHARS), min_size=1, max_size=20)

# Quoted keys (can include non-ASCII)
basic_key_string = st.one_of(
    # Basic string key with escapes and control sequences (no raw NUL)
    st.text(alphabet=st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters='\x00"\n\r'), min_size=0, max_size=20).map(lambda s: f'"{s}"'),
    # Literal key
    st.text(alphabet=st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters="\x00'\n\r"), min_size=0, max_size=20).map(lambda s: f"'{s}'"),
    # Possibly empty quoted key
    st.just('""'),
)

# Simple key: either unquoted or quoted
simple_key = st.one_of(unquoted_key, basic_key_string)

# Dotted key
dotted_key = st.lists(simple_key, min_size=2, max_size=5).map(lambda parts: '.'.join(parts))

# Keys in table/header context (use same as key grammar)
key = st.one_of(dotted_key, simple_key)

# Primitive values

# Basic string forms
basic_string_normal = st.text(
    alphabet=st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters='\x00"\n\r'),
    min_size=0,
    max_size=40
).map(lambda s: f'"{s}"')

# Strings built from explicit escape sequences (keeps \u0000 as six-char escape)
_escape_choices = ['\\n', '\\t', '\\r', '\\\\', '\\"', "\\u0000", "\\u0001", "\\u00E9", "\\b", "\\f"]
basic_string_escapes = st.lists(st.sampled_from(_escape_choices), min_size=0, max_size=8).map(lambda lst: '"' + ''.join(lst) + '"')

# Unterminated basic string (missing closing quote) - near-malformed input
unterminated_basic = st.text(
    alphabet=st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters='\x00"\n\r'),
    min_size=0,
    max_size=40
).map(lambda s: '"' + s)  # missing trailing "

# Multiline basic string
ml_basic = st.lists(
    st.text(alphabet=st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters='\x00"'), min_size=0, max_size=30),
    min_size=1,
    max_size=5
).map(lambda lines: '"""' + "\n".join(lines) + '"""')

# Literal string (single-quoted, no escapes)
literal_string = st.text(alphabet=st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters="\x00'\n\r"), min_size=0, max_size=40).map(lambda s: "'" + s + "'")

# Multiline literal string
ml_literal = st.lists(
    st.text(alphabet=st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters='\x00'), min_size=0, max_size=40),
    min_size=1,
    max_size=5
).map(lambda lines: "'''" + "\n".join(lines) + "'''")

string_value = st.one_of(
    basic_string_normal,
    basic_string_escapes,
    unterminated_basic,
    ml_basic,
    literal_string,
    ml_literal
)

# Integers: decimal/hex/oct/bin with underscores, leading zeros, extremes
def _format_int(n, base, use_underscores=False, leading_zero=False, sign=False):
    s = ''
    if sign and n < 0:
        s = '-'
        n = -n
    if base == 10:
        core = str(n)
        if leading_zero:
            core = core.rjust(len(core) + (n % 3), '0')  # add some leading zeros
    elif base == 16:
        core = format(n, 'x')
        core = '0x' + core
    elif base == 8:
        core = format(n, 'o')
        core = '0o' + core
    elif base == 2:
        core = format(n, 'b')
        core = '0b' + core
    if use_underscores and base == 10:
        # insert underscores every 3 digits from right for decimal
        rev = core[::-1]
        parts = [rev[i:i+3] for i in range(0, len(rev), 3)]
        core = '_'.join(p[::-1] for p in parts[::-1])
    return s + core

dec_int = st.integers(min_value=-10**36, max_value=10**36).map(lambda n: _format_int(n, 10, use_underscores=st.booleans().example() if False else False))
# To incorporate underscores and leading zeros, provide several variants explicitly
int_variants = st.one_of(
    # plain decimal, maybe leading zeros
    st.integers(min_value=-9999999999999999999999, max_value=9999999999999999999999).map(lambda n: (('-' if n<0 else '') + (str(abs(n)).zfill(st.integers(min_value=0, max_value=3).example()) if False else str(n)))),
    # decimal with underscores
    st.integers(min_value=0, max_value=10**30).map(lambda n: '_'.join([str(n)]) if n < 1000 else '_'.join([str(n)])),
    # hex
    st.integers(min_value=0, max_value=2**128).map(lambda n: hex(n)),
    # oct
    st.integers(min_value=0, max_value=2**128).map(lambda n: oct(n)),
    # bin
    st.integers(min_value=0, max_value=2**128).map(lambda n: bin(n)),
    # leading-zero decimal like 007
    st.integers(min_value=0, max_value=9999).map(lambda n: str(n).rjust(3, '0'))
)

# A more controlled integer generator for nicer variety
decimal_with_underscores = st.integers(min_value=0, max_value=10**24).map(
    lambda n: '_'.join([str(n)]) if n < 1000 else '_'.join([str(n)])
)

hex_int = st.integers(min_value=0, max_value=2**128).map(lambda n: format(n, '#x'))
oct_int = st.integers(min_value=0, max_value=2**128).map(lambda n: format(n, '#o'))
bin_int = st.integers(min_value=0, max_value=2**128).map(lambda n: format(n, '#b'))

integer_value = st.one_of(
    decimal_with_underscores,
    hex_int,
    oct_int,
    bin_int,
    st.integers(min_value=0, max_value=9999).map(lambda n: str(n).rjust(3, '0')),  # leading zeros
    st.integers(min_value=-10**40, max_value=10**40).map(lambda n: str(n))  # huge integer
)

# Floating point: decimals incl .5 and 1., exponents, inf/nan
float_special = st.sampled_from(['inf', '+inf', '-inf', 'nan', '+nan', '-nan'])
float_plain = st.one_of(
    # 1., .5, regular floats
    st.just("1.").map(lambda s: s),
    st.just(".5"),
    st.floats(allow_infinity=False, allow_nan=False, width=32).map(lambda f: format(f, '.6g')),
    st.floats(allow_infinity=False, allow_nan=False).map(lambda f: format(f, '.16g')),
    st.integers(min_value=1, max_value=999).map(lambda e: f"1e{e}"),
    st.integers(min_value=-400, max_value=400).map(lambda e: f"1e{e}"),
    st.just("1e309"),  # extreme
)
float_value = st.one_of(float_special, float_plain)

# Boolean
bool_value = st.sampled_from(['true', 'false'])

# Date-time variants (may produce calendar-invalid dates)
def gen_date_variant():
    # Produce several date/time forms as strings
    choices = []
    # Offset date-time
    choices.append(st.builds(lambda y,m,d,H,M,S,ofs: f"{y:04d}-{m:02d}-{d:02d}T{H:02d}:{M:02d}:{S:02d}Z",
                             st.integers(1900, 2100), st.integers(1, 12), st.integers(1, 31),
                             st.integers(0, 23), st.integers(0, 59), st.integers(0, 59), st.just('Z')))
    # Local date-time with space separator
    choices.append(st.builds(lambda y,m,d,H,M,S: f"{y:04d}-{m:02d}-{d:02d} {H:02d}:{M:02d}:{S:02d}",
                             st.integers(1900, 2100), st.integers(1, 12), st.integers(1, 31),
                             st.integers(0, 23), st.integers(0, 59), st.integers(0, 59)))
    # Local date
    choices.append(st.builds(lambda y,m,d: f"{y:04d}-{m:02d}-{d:02d}",
                             st.integers(0, 9999), st.integers(1, 12), st.integers(1, 31)))
    # Local time
    choices.append(st.builds(lambda H,M,S: f"{H:02d}:{M:02d}:{S:02d}",
                             st.integers(0, 23), st.integers(0, 59), st.integers(0, 59)))
    return st.one_of(choices)

date_value = gen_date_variant()

# Base primitives strategy
primitive_value = st.one_of(
    string_value,
    integer_value,
    float_value,
    bool_value,
    date_value,
    st.just("[]"),  # empty array literal as simple value
    st.just("{}"),  # empty inline table as simple value
    unquoted_key,   # allow bare unquoted barewords as values to exercise parser error paths
)

# To allow recursion, create deferred strategy placeholder first
value = st.deferred(lambda: value_recursive)

# Helpers to create comments and separators
comment = st.one_of(
    st.just(""),
    st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126, blacklist_characters="\n\r\x00"), min_size=0, max_size=30).map(lambda s: f" # {s}"),
    st.just(" #")
)

# Build arrays and inline tables as recursive containers
def array_of(inner):
    # inner is strategy producing full value strings
    # Build arrays possibly with newlines/comments, trailing comma, mixed types
    def mk_list(elems, trailing_comma, with_nl_between):
        if not elems:
            return "[]"
        parts = []
        for i, el in enumerate(elems):
            parts.append(el)
            if i != len(elems) - 1:
                parts.append(",")
                if with_nl_between and st.booleans().example() if False else False:
                    parts.append("\n")
        if trailing_comma:
            parts.append(",")
        return "[" + " ".join([p for p in parts if p != ""]) + "]"

    # Since we cannot call example() or random inside map safely, build via st.lists + combinators
    return st.deferred(lambda: st.builds(
        lambda elems, trailing, nl_between: (
            "[]" if not elems else (
                "[" +
                (" ".join(
                    (("," .join(elems) if not nl_between else ("\n".join(elems)))
                )) +
                ("," if trailing else "") +
                "]"
                )
            )
        ),
        st.lists(inner, min_size=0, max_size=6),
        st.booleans(),
        st.booleans()
    ))

# Inline table builder
def inline_table_of(inner):
    # Build inline table as { key = value, ... } usually no newlines though sometimes produce malformed newline
    def build_pairs(kvs, trailing_comma, include_newline):
        if not kvs:
            return "{}"
        pairs = []
        for k, v in kvs:
            pairs.append(f"{k} = {v}")
        sep = ", "
        if include_newline:
            sep = ",\n"
        body = sep.join(pairs)
        if trailing_comma:
            body = body + ","
        return "{" + body + "}"

    return st.deferred(lambda: st.builds(
        lambda kvs, trailing, nl: build_pairs(kvs, trailing, nl),
        st.lists(st.tuples(
            st.one_of(simple_key, basic_key_string),  # keys inside inline tables are simple_key
            inner
        ), min_size=0, max_size=6),
        st.booleans(),  # trailing comma
        st.booleans(),  # include newline inside inline table (malformed case)
    ))

# Extend recursion: arrays and inline tables referencing the recursive value strategy
def extend_strategy(inner):
    return st.one_of(
        array_of(inner),
        inline_table_of(inner)
    )

# Compose recursive value strategy. Set max_leaves high-ish to allow deep nesting.
value_recursive = st.recursive(primitive_value, extend_strategy, max_leaves=2048)

# Expression builders (key_value, table, array_table, comment-only)
# Key/value pair
key_value = st.builds(
    lambda k, v, c: f"{k} = {v}{c}",
    st.one_of(dotted_key, simple_key),
    value,  # recursive values allowed on RHS
    comment
)

# Standard table [key]
standard_table = st.builds(lambda k, c: f"[{k}]{c}", key, comment)

# Array of tables [[key]]
array_table = st.builds(lambda k, c: f"[[{k}]]{c}", key, comment)

# Comment-only line
comment_only = comment.map(lambda c: c if c.strip() else "")  # empty string sometimes

# Expression can be key_value, table, array_table, or comment-only
expression = st.one_of(
    key_value,
    standard_table,
    array_table,
    comment_only
)

# Build a document: sequence of expressions separated by newlines.
# Introduce edge cases:
# - documents with duplicate keys/tables by sometimes repeating same key names
# - missing delimiter: sometimes produce '==' or missing closing bracket in headers
def make_document(exprs):
    # exprs is list of strings already (some may be ""), join by newlines and ensure final newline optional
    lines = [e for e in exprs if e is not None]
    doc = "\n".join(lines)
    # occasionally produce a trailing newline or not
    return doc

# To inject deliberate near-malformed tokens, define small transforms
def maybe_malformed(doc):
    # With some probability introduce a stray token or doubled delimiter
    # Since we cannot use randomness here, we'll create a few deterministic variants and deliver them via strategy choices
    return doc

# Document strategy: choose small to medium number of expressions, include empty and comment-only documents
document = st.lists(expression, min_size=0, max_size=20).map(lambda exprs: "\n".join([e for e in exprs if e is not None and e != ""])).flatmap(
    lambda s: st.one_of(
        st.just(s),
        # malformed: double equals in a random assignment (approximate by replacing first ' = ' with ' == ')
        st.just(s.replace(" = ", " == ", 1)) if " = " in s else st.just(s),
        # malformed: missing closing bracket for a table header
        st.just(s.replace("]", "", 1)) if "]" in s else st.just(s),
        # add a stray token at EOF
        st.just(s + "\n<STRAY>"),
        # no trailing newline variant
        st.just(s.rstrip() )
    )
)

# Improved fuzzing wrapper: add deterministic, varied mutation variants to exercise parser
improve_strategy = st.one_of(
    document,  # baseline
    document.map(lambda s: "\ufeff" + s),  # BOM at start
    document.map(lambda s: s.replace("\n", "\r\n")),  # CRLF endings
    document.map(lambda s: s + ("\n# FUZZED\n")),  # appended comment
    document.map(lambda s: s.replace(" = ", " == ")),  # doubled equals
    document.map(lambda s: s.replace(" = ", " : ")),   # colon instead of equal
    document.map(lambda s: s.replace("]", "")),  # missing closing bracket
    document.map(lambda s: s + "\n<UNFINISHED"),  # unterminated stray token
    document.map(lambda s: s + "\n\u0000"),  # embed a NUL at EOF
    document.flatmap(lambda s: st.just(s + "\n" + s) if s else st.just(s)),  # duplicate whole document to create conflicting keys
    document.map(lambda s: s.replace("[[", "[").replace("]]", "]")),  # corrupt array-table markers

    # Insert random printable junk lines (comments, tokens) to the end to stress parser line handling
    st.builds(
        lambda s, junk: s + ("\n" + "\n".join(junk) if junk else ""),
        document,
        st.lists(st.one_of(
            st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), min_size=1, max_size=40),
            st.just("# random comment"),
            st.just("<<<"),
            st.just(">>>"),
            st.just("= = =")
        ), min_size=0, max_size=4)
    ),

    # Inject low-control characters into the middle of the document to exercise lexer resilience
    st.builds(
        lambda s, ctl: (s[:len(s)//2] + ctl + s[len(s)//2:]) if s else ctl,
        document,
        st.text(alphabet=st.characters(min_codepoint=0, max_codepoint=31), min_size=1, max_size=4)
    ),

    # Reverse lines, or take only the first half of lines to create truncated/reordered inputs
    document.flatmap(lambda s: st.one_of(
        st.just(s),
        st.just("\n".join(s.splitlines()[::-1])) if s else st.just(s),
        st.just("\n".join(s.splitlines()[:max(1, len(s.splitlines())//2)])) if s else st.just(s)
    )),

    # Replace the first assignment operator with various strange tokens to trigger operator-parsing edge cases
    st.builds(
        lambda s, token: s.replace(" = ", f" {token} ", 1) if " = " in s else (s + token),
        document,
        st.sampled_from(["==", "::", "?:", "<>", "->", ";;"])
    ),

    # JSON-encode the whole document (wrap into a JSON string) to create a quoted massive token which can still be passed to parser
    document.map(lambda s: json.dumps(s)),

    # Append a short block of repeated header lines to produce duplicated table declarations
    st.builds(
        lambda s, hdr: s + ("\n" + hdr * 3 if hdr else ""),
        document,
        st.one_of(
            st.just("[duplicate.header]\nkey = \"v\""),
            st.just("[duplicate\\n]"),  # malformed header
            st.just("[[array.table]]")
        )
    )
)

# Final top-level strategy is a TOML document string (improved)
strategy = improve_strategy
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.