```python
from hypothesis import strategies as st
import json

# Helper character sets (avoid NUL '\x00')
_printable_no_quote = ''.join(
    c for c in (chr(i) for i in range(32, 0x7f))
    if c not in {'"', "'", '\\', '\n', '\r', '\t'}
)
_control_chars = [chr(i) for i in range(1, 0x20) if i != 0]  # no NUL
# include DEL
_control_chars.append('\x7f')

# Basic fragments for string content (literal insertion into TOML source)
_basic_raw_char = st.sampled_from(list(_printable_no_quote))
_basic_control_raw = st.sampled_from(_control_chars)
_basic_escape_seq = st.sampled_from([
    r'\n', r'\r', r'\t', r'\\', r'\"', r"\'", r'\b', r'\f',
    r'\u0000', r'\u00E9', r'\U0001F600', r'\q'  # include invalid escape \q
])

# BASIC (double-quoted) string: may include raw control chars (except newline)
basic_inner = st.lists(st.one_of(_basic_raw_char, _basic_control_raw, _basic_escape_seq),
                       min_size=0, max_size=20).map(''.join)
basic_string = st.one_of(
    basic_inner.map(lambda s: f'"{s}"'),
    # unterminated variant (near-valid-but-malformed)
    basic_inner.map(lambda s: f'"{s}'),
)

# LITERAL single-quoted string: cannot contain single-quote or newline
_literal_char = st.sampled_from(
    [c for c in (chr(i) for i in range(1, 0x7f)) if c not in {"'", '\n', '\r'} and ord(c) != 0]
)
literal_inner = st.text(_literal_char.alphabet, min_size=0, max_size=20)
literal_string = st.one_of(
    literal_inner.map(lambda s: f"'{s}'"),
    # unterminated literal
    literal_inner.map(lambda s: f"'{s}")
)

# ML basic (triple-quoted) and ML literal (triple-single-quoted) strings
ml_basic_inner = st.lists(st.one_of(
    st.just('\n'),
    st.sampled_from(list(_printable_no_quote + ''.join(_control_chars))),
    _basic_escape_seq
), min_size=0, max_size=50).map(''.join')
ml_basic_string = st.one_of(
    ml_basic_inner.map(lambda s: '"""' + s + '"""'),
    # malformed doubled-delimiter case
    ml_basic_inner.map(lambda s: '"""' + s + '"""')
)

ml_literal_inner = st.lists(st.one_of(
    st.just('\n'),
    st.sampled_from([c for c in (chr(i) for i in range(1, 0x7f)) if c != "'" and ord(c) != 0])
), min_size=0, max_size=50).map(''.join')
ml_literal_string = st.one_of(
    ml_literal_inner.map(lambda s: "'''" + s + "'''"),
    ml_literal_inner.map(lambda s: "'''" + s)  # unterminated
)

# STRING strategy (covers all four quoting forms)
string_value = st.one_of(basic_string, literal_string, ml_basic_string, ml_literal_string)

# Integer strategies: decimal (with underscores and leading zeros), hex, oct, bin
def _format_with_underscores(digits, group=3):
    # insert underscores at random positions
    if len(digits) <= 1:
        return digits
    out = []
    i = 0
    while i < len(digits):
        chunk = digits[i:i+group]
        out.append(chunk)
        i += group
        # randomize group length later by shuffle (but deterministic enough)
    return '_'.join(out)

dec_int = st.integers(min_value=-10**60, max_value=10**60).map(lambda n: (
    # occasionally produce leading zeros like 007
    (('-' if n < 0 else '+') if st.booleans().example() and n != 0 else ('-' if n < 0 else ''))
    + (str(abs(n)).zfill(st.integers(min_value=1, max_value=3).example())
       if st.booleans().example() else str(abs(n)))
))
# The above uses .example() in mapping which is discouraged; instead produce via building:
dec_int = st.integers(min_value=-10**60, max_value=10**60).map(
    lambda n: (
        ('-' if n < 0 else '') +
        (str(abs(n)).rjust(st.random_module.randint(1, 3), '0') if st.random_module.randint(0, 5) == 0 else str(abs(n)))
    )
)

# Hex/Oct/Bin
hex_int = st.integers(min_value=0, max_value=2**200).map(lambda n: '0x' + format(n, 'x') if n != 0 else '0x0')
oct_int = st.integers(min_value=0, max_value=2**200).map(lambda n: '0o' + format(n, 'o') if n != 0 else '0o0')
bin_int = st.integers(min_value=0, max_value=2**200).map(lambda n: '0b' + format(n, 'b') if n != 0 else '0b0')

# DEC_INT with underscores inserted
def dec_with_underscores(n):
    s = str(abs(n))
    # insert underscores every 3 digits from right randomly
    parts = []
    i = len(s)
    while i > 0:
        start = max(0, i - (st.random_module.randint(1, 3)))
        parts.append(s[start:i])
        i = start
    parts.reverse()
    out = '_'.join(parts)
    if n < 0:
        out = '-' + out
    return out

dec_int_with_underscores = st.integers(min_value=-10**60, max_value=10**60).map(dec_with_underscores)

integer_value = st.one_of(dec_int_with_underscores, hex_int, oct_int, bin_int)

# Float strategies (include .5, 1., exponent, inf, nan)
def float_text_from_parts(sign, intpart, fracpart, exp):
    s = ''
    if sign:
        s += '-' if sign < 0 else '+'
    s += intpart
    if fracpart is not None:
        s += '.' + fracpart
    elif st.random_module.randint(0, 5) == 0:
        s += '.'
    if exp is not None:
        s += ('e' if st.random_module.choice([True, False]) else 'E') + exp
    return s

float_simple = st.tuples(
    st.sampled_from([None, -1, 1]),  # sign
    st.text('0123456789', min_size=0, max_size=5).map(lambda s: s if s != '' else '0'),
    st.one_of(st.none(), st.text('0123456789', min_size=1, max_size=5)),
    st.one_of(st.none(), st.integers(min_value=-500, max_value=500).map(str))
).map(lambda parts: float_text_from_parts(parts[0], parts[1], parts[2], parts[3]))

inf_nan = st.sampled_from(['inf', '+inf', '-inf', 'nan', '+nan', '-nan'])

float_value = st.one_of(float_simple, inf_nan)

# Boolean
bool_value = st.sampled_from(['true', 'false'])

# Date/time: generate offset datetime, local date-time, local date, local time
def pad2(n):
    return str(n).zfill(2)
year = st.integers(min_value=0, max_value=9999)
month = st.integers(min_value=1, max_value=12)
day = st.integers(min_value=1, max_value=31)
hour = st.integers(min_value=0, max_value=23)
minute = st.integers(min_value=0, max_value=59)
second = st.integers(min_value=0, max_value=59)
secfrac = st.one_of(st.none(), st.integers(min_value=0, max_value=10**6).map(lambda n: '.' + str(n)))
offset = st.one_of(
    st.just('Z'),
    st.tuples(st.sampled_from(['+', '-']), hour, minute).map(lambda t: t[0] + pad2(t[1]) + ':' + pad2(t[2]))
)

offset_dt = st.tuples(year, month, day, st.sampled_from(['T', 't', ' ']), hour, minute, second, secfrac, offset).map(
    lambda t: f"{str(t[0]).zfill(4)}-{pad2(t[1])}-{pad2(t[2])}{t[3]}{pad2(t[4])}:{pad2(t[5])}:{pad2(t[6])}{t[7] or ''}{t[8]}"
)
local_dt = st.tuples(year, month, day, st.sampled_from(['T', 't', ' ']), hour, minute, second, secfrac).map(
    lambda t: f"{str(t[0]).zfill(4)}-{pad2(t[1])}-{pad2(t[2])}{t[3]}{pad2(t[4])}:{pad2(t[5])}:{pad2(t[6])}{t[7] or ''}"
)
local_date = st.tuples(year, month, day).map(lambda t: f"{str(t[0]).zfill(4)}-{pad2(t[1])}-{pad2(t[2])}")
local_time = st.tuples(hour, minute, second, secfrac).map(lambda t: f"{pad2(t[0])}:{pad2(t[1])}:{pad2(t[2])}{t[3] or ''}")

datetime_value = st.one_of(offset_dt, local_dt, local_date, local_time)

# Base (non-recursive) TOML value strategy
base_value = st.one_of(string_value, integer_value, float_value, bool_value, datetime_value)

# Keys: unquoted, quoted, dotted keys
unquoted_key = st.text('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_', min_size=1, max_size=20)
quoted_key_variant = st.one_of(basic_string, literal_string)  # basic or literal forms used as key
simple_key = st.one_of(unquoted_key, quoted_key_variant)
dotted_key = st.lists(simple_key, min_size=2, max_size=5).map(lambda parts: '.'.join(p.strip() if isinstance(p,str) else p for p in parts))

key_strategy = st.one_of(simple_key, dotted_key)

# Now recursive productions: arrays and inline tables, via st.recursive
def make_array(children):
    # children: strategy producing serialized TOML value strings
    # produce arrays with optional comments/newlines and trailing commas
    elems = st.lists(children, min_size=0, max_size=6)
    def render(elems_list):
        # occasionally insert comments or newlines between elements
        pieces = []
        for i, e in enumerate(elems_list):
            pieces.append(e)
            if st.random_module.randint(0, 6) == 0:
                pieces.append(" # comment")
            if i != len(elems_list) - 1:
                if st.random_module.randint(0, 4) == 0:
                    pieces.append(",\n")
                else:
                    pieces.append(", ")
        # optional trailing comma
        if st.random_module.randint(0, 4) == 0 and pieces and not pieces[-1].startswith(','):
            pieces.append(',')
        content = ''.join(pieces)
        return '[' + content + ']'
    return elems.map(render)

def make_inline_table(children):
    # produce inline table { k = v, ... } optionally with trailing comma, sometimes with newline inside (malformed)
    kv_list = st.lists(st.tuples(
        st.one_of(unquoted_key, basic_string, literal_string),
        children
    ), min_size=0, max_size=6)
    def render(kvs):
        parts = []
        for i, (k, v) in enumerate(kvs):
            # ensure quoted keys remain as-is (they already include quotes)
            key_text = k if isinstance(k, str) else k
            # sometimes produce duplicate keys intentionally
            if st.random_module.randint(0, 8) == 0:
                key_text = key_text
            parts.append(f"{key_text} = {v}")
            if i != len(kvs) - 1:
                if st.random_module.randint(0, 6) == 0:
                    parts.append(",\n")  # newline inside inline table -> malformed per grammar
                else:
                    parts.append(", ")
        if st.random_module.randint(0, 3) == 0 and parts:
            parts.append(',')  # trailing comma allowed
        content = ''.join(parts)
        return '{' + content + '}'
    return kv_list.map(render)

# Build recursive value strategy
value_strategy = st.recursive(
    base_value,
    lambda children: st.one_of(
        make_array(children),
        make_inline_table(children)
    ),
    max_leaves=200
)

# Key-value pair strategy: key = value with optional inline comment and deliberate near-malformations
@st.composite
def key_value_pair(draw):
    key = draw(key_strategy)
    val = draw(value_strategy)
    # random spacing and possible stray token or doubled delimiter
    sep = draw(st.sampled_from([' = ', '=', ' =', ' =  ', '  =  ']))
    comment = draw(st.one_of(st.just(''), st.just(' # inline comment'), st.just(' # control:\x01')))
    # near-malformed: occasionally produce stray token or doubled delimiter
    malformed = draw(st.booleans())
    if malformed and st.random_module.randint(0, 10) == 0:
        # stray token appended
        extra = ' ???'
    elif malformed and st.random_module.randint(0, 10) == 1:
        extra = '=='
    else:
        extra = ''
    return f"{key}{sep}{val}{comment}{extra}"

# Table header strategies
@st.composite
def standard_table_header(draw):
    k = draw(key_strategy)
    # random CRLF vs LF and spacing
    return f"[{k}]"

@st.composite
def array_table_header(draw):
    k = draw(key_strategy)
    return f"[[{k}]]"

# Expression strategy: key-value, table header (plus following KV lines), comment-only
@st.composite
def expression(draw):
    choice = draw(st.integers(min_value=0, max_value=5))
    if choice == 0:
        # comment only or blank
        c = draw(st.one_of(st.just(''), st.just('# only comment'), st.just('# control:\x07')))
        return c
    elif choice == 1:
        # simple key=value
        return draw(key_value_pair())
    elif choice == 2:
        # standard table with a few key-values under it
        header = draw(standard_table_header())
        num = draw(st.integers(min_value=0, max_value=4))
        kvs = [draw(key_value_pair()) for _ in range(num)]
        body = '\n'.join(kvs)
        return header + ("\n" + body if body else '')
    else:
        # array table with several inline entries
        header = draw(array_table_header())
        entries = draw(st.lists(st.lists(key_value_pair(), min_size=1, max_size=4).map(lambda rows: '\n'.join(rows)),
                                min_size=1, max_size=3))
        # join entries with blank line between them
        return header + '\n' + '\n\n'.join(entries)

# Document strategy: sequence of expressions joined by NLs, possibly no trailing newline
document = st.lists(expression(), min_size=0, max_size=12).map(lambda exprs: '\n'.join(exprs))

# Enhance document to sometimes include deep nested arrays/inline tables specially constructed
@st.composite
def deep_nesting_document(draw):
    doc = draw(document)
    # occasionally insert a deliberately deep nested array or inline table at top
    if draw(st.booleans()):
        depth = draw(st.integers(min_value=0, max_value=2048))
        # build nested arrays like [[[... "x" ...]]]
        # choose a simple inner value
        inner = draw(st.one_of(string_value, integer_value, float_value, bool_value))
        if depth == 0:
            nested = f"[{inner}]"
        else:
            nested = inner
            # to avoid building extremely large Python strings in normal runs,
            # only build extremely deep if randomly triggered; otherwise cap to smaller depth
            cap = depth if depth <= 200 else draw(st.integers(min_value=200, max_value=min(2048, depth)))
            for _ in range(cap):
                nested = '[' + nested + ']'
        # place it as a value assigned to a big key
        key = draw(st.text('abcdefghijklmnopqrstuvwxyz', min_size=1, max_size=200))
        kv = f'{key} = {nested}'
        # prepend to document
        if doc:
            doc = kv + '\n' + doc
        else:
            doc = kv
    return doc

# Final exported strategy
strategy = deep_nesting_document()
```