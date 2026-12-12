```python
from hypothesis import strategies as st
import json

# Avoid emitting raw NUL (U+0000) anywhere. Use characters starting at 0x01.
_non_nul_char = st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters="\x00", blacklist_categories=("Cs",))

# A narrower set for single-line basic/literal strings (no raw newlines)
_singleline_chars = st.characters(min_codepoint=1, max_codepoint=0x10FFFF, blacklist_characters="\x00\n\r", blacklist_categories=("Cs",))

# Control bytes (except NUL) and common escapes to include in basic strings.
_control_chars = st.one_of(
    st.sampled_from([chr(i) for i in range(1, 0x20) if i != 0]),  # control chars excluding NUL
    st.sampled_from(["\t", "\b", "\f", "\r"])  # commonly escaped controls
)

# Escape sequences to produce inside basic strings (valid + some invalid for near-malformed)
_escape_seq = st.one_of(
    st.sampled_from(['\\n', '\\t', '\\r', '\\b', '\\f', '\\\"', "\\'", '\\\\', '\\/']),
    st.text(alphabet=st.characters(min_codepoint=0x20, max_codepoint=0x7E), min_size=1, max_size=6).map(lambda s: '\\u' + ''.join(f"{ord(c):04x}" for c in (s if len(s)>4 else (s + '\u0020'* (4-len(s)))) )[:4]),  # produce \uXXXX-ish
    st.text(alphabet=st.characters(min_codepoint=0x10000, max_codepoint=0x10FFFF), min_size=1, max_size=1).map(lambda s: '\\U' + f"{ord(s):08x}"),  # \UXXXXXXXX
    st.sampled_from(['\\q', '\\xZZ'])  # intentionally invalid escapes
)

# Basic (quoted) string generator. Can include raw control bytes (except NUL).
_basic_string = st.lists(st.one_of(
    _singleline_chars,
    _control_chars,
    _escape_seq
), min_size=0, max_size=40).map(lambda lst: '"' + ''.join(lst) + '"')

# Multiline basic string (triple quotes). Can include newlines and escapes.
_ml_basic_string = st.lists(st.one_of(
    _non_nul_char,
    st.sampled_from(['\\n', '\\t', '\\r', '\\\\', '\\"', '\\u0000'])  # allow \u0000 escape text
), min_size=0, max_size=150).map(lambda lst: '"""' + ''.join(lst) + '"""')

# Literal string (single quotes) - raw contents, no escapes interpreted.
_literal_string = st.lists(_singleline_chars, min_size=0, max_size=40).map(lambda lst: "'" + ''.join(lst) + "'")

# Multiline literal string (triple single quotes)
_ml_literal_string = st.lists(_non_nul_char, min_size=0, max_size=150).map(lambda lst: "'''" + ''.join(lst) + "'''")

# Malformed string variants: unterminated basic, doubled quote, stray characters
_malformed_string = st.one_of(
    st.lists(st.one_of(_singleline_chars, _escape_seq, _control_chars), min_size=1, max_size=60).map(lambda lst: '"' + ''.join(lst)),  # unterminated
    st.lists(_singleline_chars, min_size=1, max_size=20).map(lambda lst: '"' + ''.join(lst) + '""' ),  # doubled quote at end
    st.just('"' ),  # just an opening quote
    st.just("'''not_closed"),  # unterminated multiline-literal
)

string_value = st.one_of(_basic_string, _ml_basic_string, _literal_string, _ml_literal_string, _malformed_string)

# Integer generators covering decimal (with leading zeros and underscores), hex, oct, bin, extremes
_dec_int = st.one_of(
    st.integers(min_value=-10**30, max_value=10**30).map(lambda i: str(i)),  # large magnitudes
    st.integers(min_value=0, max_value=10**20).map(lambda i: ("+" if i%2==0 else "") + str(i)),  # mix signs
    st.integers(min_value=0, max_value=9999999).map(lambda i: str(i).rjust(3,'0') if st.randoms().example().random() % 3 == 0 else str(i)),  # sometimes leading zeros - using randomness only for variety
).filter(lambda s: '\x00' not in s)

_hex_int = st.integers(min_value=0, max_value=2**128).map(lambda i: '0x' + format(i, 'x').replace('', '_')[1:-1] if False else '0x' + format(i, 'x'))  # simple hex
_oct_int = st.integers(min_value=0, max_value=2**64).map(lambda i: '0o' + format(i, 'o'))
_bin_int = st.integers(min_value=0, max_value=2**64).map(lambda i: '0b' + format(i, 'b'))

# Add underscore variants for decimal and floats
def with_underscores(s):
    # insert underscores occasionally between digits
    import math, random
    if len(s) > 3 and s.lstrip("+-").isdigit():
        parts = list(s)
        for i in range(1, len(parts)-1):
            if random.random() < 0.15 and parts[i].isdigit() and parts[i-1].isdigit():
                parts[i] = '_' + parts[i]
        return ''.join(parts)
    return s

_dec_int_with_unders = st.one_of(_dec_int, _dec_int.map(with_underscores))

integer_value = st.one_of(_dec_int_with_unders, _hex_int, _oct_int, _bin_int)

# Floating point: include forms like 1., .5, exponents, inf/nan
_float_basic = st.one_of(
    st.floats(min_value=-1e308, max_value=1e308, allow_nan=False, allow_infinity=False).map(lambda f: str(f)),
    st.integers(min_value=0, max_value=10**6).map(lambda i: f"{i}."),  # 1.
    st.integers(min_value=0, max_value=10**6).map(lambda i: f".{i}"),  # .5
    st.integers(min_value=-10**3, max_value=10**3).map(lambda i: str(i) + "e" + str(i%10)),  # exponent
    st.sampled_from(['inf', '+inf', '-inf', 'nan', '+nan', '-nan']),
    st.just('1e309')  # extreme exponent
)

float_value = _float_basic

# Booleans
bool_value = st.sampled_from(['true', 'false'])

# Date/time forms (not necessarily calendar-valid)
_year = st.integers(min_value=0, max_value=9999).map(lambda y: f"{y:04d}")
_month = st.integers(min_value=1, max_value=12).map(lambda m: f"{m:02d}")
_day = st.integers(min_value=1, max_value=31).map(lambda d: f"{d:02d}")
_hour = st.integers(min_value=0, max_value=23).map(lambda h: f"{h:02d}")
_minute = st.integers(min_value=0, max_value=59).map(lambda m: f"{m:02d}")
_second = st.integers(min_value=0, max_value=59).map(lambda s: f"{s:02d}")
_frac = st.one_of(st.just(''), st.integers(min_value=1, max_value=999999999).map(lambda s: '.' + str(s)))
_offset = st.one_of(st.just('Z'), st.integers(min_value=-12, max_value=14).map(lambda o: ('+' if o>=0 else '') + f"{abs(o):02d}:00"))

offset_date_time = st.tuples(_year, _month, _day, st.sampled_from(['T', 't', ' ']), _hour, _minute, _second, _frac, _offset).map(
    lambda t: f"{t[0]}-{t[1]}-{t[2]}{t[3]}{t[4]}:{t[5]}:{t[6]}{t[7]}{t[8]}"
)

local_date_time = st.tuples(_year, _month, _day, st.sampled_from(['T', 't', ' ']), _hour, _minute, _second, _frac).map(
    lambda t: f"{t[0]}-{t[1]}-{t[2]}{t[3]}{t[4]}:{t[5]}:{t[6]}{t[7]}"
)

local_date = st.tuples(_year, _month, _day).map(lambda t: f"{t[0]}-{t[1]}-{t[2]}")
local_time = st.tuples(_hour, _minute, _second, _frac).map(lambda t: f"{t[0]}:{t[1]}:{t[2]}{t[3]}")

date_time_value = st.one_of(offset_date_time, local_date_time, local_date, local_time)

# Bare (unquoted) keys (ASCII only by parser realities)
_unquoted_key = st.text(alphabet=st.characters(min_codepoint=ord('0'), max_codepoint=127, whitelist_categories=('Nd','Lu','Ll'), blacklist_characters='\x00', blacklist_categories=("Cs",)), min_size=1, max_size=100).filter(lambda s: all(c.isalnum() or c in '-_' for c in s))

# Quoted keys
_quoted_key_basic = _basic_string
_quoted_key_literal = _literal_string
key_simple = st.one_of(_unquoted_key.map(lambda s: s), _quoted_key_basic, _quoted_key_literal)

# Dotted key: simple_key (DOT simple_key)+
dotted_key = st.deferred()

dotted_key_base = st.one_of(
    key_simple,
    _unquoted_key  # plain unquoted
)

dotted_key = st.one_of(
    st.tuples(dotted_key_base, st.lists(dotted_key_base, min_size=1, max_size=4)).map(lambda t: '.'.join([t[0]] + t[1])),
    key_simple,
)

# Near-malformed fragments to inject (missing/doubled delimiter, stray token)
_near_malformed_fragment = st.one_of(
    st.just('=='),           # doubled equals
    st.just('['),            # missing bracket
    st.just(']]'),           # stray token
    st.just('??'),           # stray token
    st.just('='),            # lone equals
    st.just(',,'),           # doubled comma
)

# Base non-recursive value types
base_value = st.one_of(
    string_value,
    integer_value,
    float_value,
    bool_value,
    date_time_value
)

# Now recursive value: arrays and inline tables (which can nest)
def _array_of(v):
    # Arrays may include comments/newlines, trailing commas, mixed types
    # Compose a list of values (v), join with comma+space, maybe trailing comma, maybe newlines/comments
    elems = st.lists(v, min_size=0, max_size=6)
    def build(lst):
        # Randomly insert comments/newlines between elements
        parts = []
        for i, e in enumerate(lst):
            parts.append(e)
            if i != len(lst) - 1:
                # Occasionally insert newline or comment
                parts.append(st.sampled_from([", ", ",\n", ", # comment\n", ", /* */ "]).example())
        # trailing comma sometimes
        if len(lst) == 0:
            inner = ''
        else:
            inner = ''.join(parts)
            if st.booleans().example():
                inner = inner + ','
        return '[' + inner + ']'
    return elems.map(build)

def _inline_table_of(v):
    # Inline tables must not contain raw newlines inside braces (parser rejects them).
    # Build small key=value pairs separated by commas, allow trailing comma.
    def make_entry(_):
        k = st.one_of(_unquoted_key.map(lambda s: s), _quoted_key_basic, _quoted_key_literal).example()
        val = v.example()
        return f"{k} = {val}"
    # We cannot call .example() in strategies in general, but to avoid using .example we instead construct via mapping.
    entries = st.lists(st.tuples(st.one_of(_unquoted_key.map(lambda s: s), _quoted_key_basic, _quoted_key_literal), v), min_size=0, max_size=6)
    def build(entries):
        parts = []
        for k, val in entries:
            parts.append(f"{k} = {val}")
        inner = ', '.join(parts)
        if parts and st.booleans().example():
            inner = inner + ','
        return '{' + inner + '}'
    # We need to avoid calling .example() during strategy definition; use .map with runtime random decisions limited.
    def build_safe(entries):
        parts = []
        for k, val in entries:
            parts.append(f"{k} = {val}")
        inner = ', '.join(parts)
        # Deterministically vary trailing comma based on length to avoid .example()
        if parts and (len(parts) % 2 == 0):
            inner = inner + ','
        return '{' + inner + '}'
    return entries.map(build_safe)

# Use st.recursive to allow arrays and inline tables to nest. Values are strings representing TOML values.
value = st.recursive(
    base_value,
    lambda children: st.one_of(
        # arrays: produce bracketed list of children elements; allow nested arrays via children
        st.lists(children, min_size=0, max_size=6).map(lambda lst: '[' + (', '.join(lst) if lst else '') + (',' if lst and (len(lst)%2==0) else '') + ']'),
        # inline tables: produce { key = value, ... } without newlines
        st.lists(st.tuples(st.one_of(_unquoted_key.map(lambda s: s), _quoted_key_basic, _quoted_key_literal), children), min_size=0, max_size=6).map(
            lambda entries: '{' + (', '.join(f"{k} = {v}" for k, v in entries) if entries else '') + (',' if entries and (len(entries) % 2 == 0) else '') + '}'
        ),
        # nested arrays start (explicit nested bracket start to encourage deep nesting)
        st.just('[')  # include stray unmatched bracket sometimes as near-malformed, handled later in expressions
    ),
    max_leaves=300
)

# Key-value line
def key_value_line():
    # Choose key (dotted or simple), produce '=' and a value or near-malformed variant sometimes
    kv = st.tuples(st.one_of(dotted_key, key_simple, st.just('""')), st.sampled_from([' = ', '= ', ' =', '=']), st.one_of(value, _near_malformed_fragment))
    # Map tuple to string ensuring join correctness
    return kv.map(lambda t: t[0] + t[1] + t[2])

key_value = key_value_line()

# Table header (standard or array of tables), sometimes malformed (missing bracket)
def table_header():
    base = st.one_of(
        st.tuples(st.just('['), dotted_key, st.just(']')).map(lambda t: '[' + t[1] + ']'),
        st.tuples(st.just('[['), dotted_key, st.just(']]')).map(lambda t: '[[' + t[1] + ']]'),
        # malformed possibilities
        st.one_of(
            st.tuples(st.just('['), dotted_key).map(lambda t: '[' + t[1]),  # missing closing bracket
            st.tuples(dotted_key, st.just(']')).map(lambda t: t[0] + ']'),  # missing opening bracket
        )
    )
    return base

table_hdr = table_header()

# A table with following key_value lines (0..4)
def table_with_body():
    return st.tuples(table_hdr, st.lists(key_value, min_size=0, max_size=4)).map(lambda t: t[0] + '\n' + '\n'.join(t[1]) if t[1] else t[0])

# Expression is key_value, table, comment-only, or stray/malformed
expression = st.one_of(
    key_value,
    table_with_body(),
    st.just('# comment-only line'),
    st.one_of(_near_malformed_fragment, st.just(''))  # stray tokens or empty expression
)

# Document: sequence of expressions separated by newlines, maybe no trailing newline
document = st.lists(expression, min_size=0, max_size=12).map(lambda lst: '\n'.join(lst))

# To hit edge-cases more, construct a top-level strategy that sometimes forces specific patterns:
# - Duplicate keys: repeat same key multiple times
# - Deeply nested arrays/inline tables: build long nested strings up to a configurable depth
def duplicated_keys_doc():
    key = _unquoted_key
    # produce two identical key-value lines
    pair = st.tuples(key, value).map(lambda kv: f"{kv[0]} = {kv[1]}")
    return st.tuples(pair, pair, st.lists(expression, min_size=0, max_size=6)).map(lambda t: '\n'.join([t[0], t[1]] + t[2]))

def deep_nested_arrays_doc():
    # build deep nested arrays like [[[...  value ... ]]] with varying depth up to 50-500
    # Limit depth to avoid huge outputs but include large depths often
    depth = st.integers(min_value=1, max_value=200).map(int)
    def build(d):
        inner = "1"
        for _ in range(d):
            inner = "[" + inner + "]"
        return "a = " + inner
    return depth.map(lambda d: build(d))

def deep_inline_tables_doc():
    depth = st.integers(min_value=1, max_value=200).map(int)
    def build(d):
        inner = "1"
        for i in range(d):
            inner = "{" + f"k{i} = " + inner + "}"
        return "t = " + inner
    return depth.map(lambda d: build(d))

# Combine document strategies including edge-case specialized ones and near-malformed docs
strategy = st.one_of(
    document,
    duplicated_keys_doc(),
    deep_nested_arrays_doc(),
    deep_inline_tables_doc(),
    # ensure we sometimes produce comment-only or empty documents
    st.just(''),
    st.just('# only a comment'),
    # a document explicitly containing a variety of value kinds
    st.tuples(
        key_simple, st.just(' = '), st.one_of(string_value, integer_value, float_value, bool_value, date_time_value, value)
    ).map(lambda t: t[0] + t[1] + t[2])
).map(lambda s: s if isinstance(s, str) else str(s))
```