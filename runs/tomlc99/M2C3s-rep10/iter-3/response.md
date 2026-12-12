```python
from hypothesis import strategies as st
import json

# Allowed character sets
_unquoted_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
# For raw content inside BASIC_STRING: avoid raw double-quote, backslash, and NUL
_basic_raw = st.characters(blacklist_characters='"\n\\\x00', min_codepoint=1, max_codepoint=0x10FFFF)
# For content where newline is not allowed (literal single-line)
_no_nl = st.characters(blacklist_characters="'\n\x00", min_codepoint=1, max_codepoint=0x10FFFF)
# For literal content allowing more (multiline literal can include anything except the closing ''' sequence,
# but we approximate by allowing many chars including quotes and newlines)
_ml_any = st.characters(blacklist_characters='\x00', min_codepoint=1, max_codepoint=0x10FFFF)

# simple helpers to compose escape sequences
_unicode_4 = st.integers(min_value=0, max_value=0xFFFF).map(lambda n: '\\u%04x' % n)
_unicode_8 = st.integers(min_value=0, max_value=0xFFFFFFFF).map(lambda n: '\\U%08x' % n)
_simple_esc = st.sampled_from(['\\\\', '\\"', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
_invalid_esc = st.sampled_from(['\\q', '\\z', '\\x'])  # near-invalid escapes for malformed cases

# BASIC_STRING pieces: raw chars or escapes; avoid raw backslash/quote/newline
basic_piece = st.one_of(
    _basic_raw.map(lambda c: c),
    _simple_esc,
    _unicode_4,
    _unicode_8,
)

# BASIC_STRING: sometimes produce unterminated (missing closing quote) for near-malformed cases
basic_string = st.one_of(
    st.lists(basic_piece, min_size=0, max_size=40).map(''.join).map(lambda s: '"' + s + '"'),
    # multiline basic string
    st.builds(lambda s: '"""' + s + '"""', st.text(min_size=0, max_size=120, alphabet=_ml_any)),
    # unterminated
    st.lists(basic_piece, min_size=1, max_size=40).map(''.join).map(lambda s: '"' + s),  # unterminated
    # include an invalid escape possibility inside quotes
    st.lists(st.one_of(basic_piece, _invalid_esc), min_size=0, max_size=40).map(''.join).map(lambda s: '"' + s + '"'),
)

# LITERAL_STRING single quoted (no newline)
literal_string = st.one_of(
    st.lists(_no_nl, min_size=0, max_size=60).map(''.join).map(lambda s: "'" + s + "'"),
    # empty quoted literal allowed
    st.just("''"),
    # multiline literal
    st.builds(lambda s: "'''" + s + "'''", st.text(min_size=0, max_size=200, alphabet=_ml_any)),
)

# Combine string kinds
string_value = st.one_of(basic_string, literal_string)

# Boolean
bool_value = st.sampled_from(['true', 'false'])

# Integer strategies for decimal/hex/oct/bin with underscores and possible leading zeros
def make_dec_int():
    # produce digits with optional underscores and optional sign
    def build(dcount, allow_leading_zero):
        def f(s):
            sign = '' if s[0] == 'p' else ('+' if s[0] == 's' else '-')
            digits = s[1]
            # allow leading zeros sometimes (parser accepts)
            if not allow_leading_zero and digits[0] == '0' and len(digits) > 1:
                digits = digits.lstrip('0') or '0'
            return sign + digits
        return f

    signs = st.sampled_from(['p', 's', 'n'])  # p=no sign, s=plus, n=minus (map later)
    digits = st.lists(st.sampled_from(list("0123456789")), min_size=1, max_size=30).map(''.join).map(
        lambda s: '_'.join([s[i:i+3] for i in range(0, len(s), 3)]) if len(s) > 6 else s
    )
    return st.tuples(signs, digits).map(lambda t: ('' if t[0] == 'p' else ('+' if t[0] == 's' else '-')) + t[1])

hex_int = st.builds(
    lambda s: '0x' + s,
    st.lists(st.characters(min_codepoint=ord('0'), max_codepoint=ord('f'),
                           whitelist_categories=('Nd',), blacklist_characters='\x00'),
             min_size=1, max_size=16).map(''.join).map(lambda s: s.replace(':', 'a'))  # prevent unexpected chars
)

# Better explicit hex/oct/bin generators:
hex_digits = st.text(alphabet='0123456789abcdefABCDEF', min_size=1, max_size=16).map(
    lambda s: '0x' + '_'.join(s[i:i+2] for i in range(0, len(s), 2))
)
oct_digits = st.text(alphabet='01234567', min_size=1, max_size=16).map(lambda s: '0o' + s)
bin_digits = st.text(alphabet='01', min_size=1, max_size=32).map(lambda s: '0b' + s)

dec_int = make_dec_int()

int_value = st.one_of(dec_int(), hex_digits, oct_digits, bin_digits)

# Floats including inf/nan and edge formats
float_value = st.one_of(
    # regular fractional and exponent forms, with some edge cases
    st.text(alphabet='0123456789+-.eE_', min_size=1, max_size=30).filter(lambda s: any(ch.isdigit() for ch in s)),
    st.sampled_from(['+inf', '-inf', 'inf', '+nan', '-nan', 'nan']),
    # explicit forms to ensure parser-accepted variants
    st.sampled_from(['1.', '.5', '1e309', '-1e10000', '0.0000000001e-1000']),
)

# Date/time forms: OFFSET_DATE_TIME, LOCAL_DATE_TIME, LOCAL_DATE, LOCAL_TIME
def date_gen():
    year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
    month = st.integers(min_value=1, max_value=12).map(lambda n: "%02d" % n)
    day = st.integers(min_value=1, max_value=31).map(lambda n: "%02d" % n)  # allow invalid dates
    hour = st.integers(min_value=0, max_value=23).map(lambda n: "%02d" % n)
    minute = st.integers(min_value=0, max_value=59).map(lambda n: "%02d" % n)
    second = st.integers(min_value=0, max_value=59).map(lambda n: "%02d" % n)
    frac = st.one_of(st.just(''), st.builds(lambda s: '.' + s, st.text(alphabet='0123456789', min_size=1, max_size=6)))
    delim = st.sampled_from(['T', 't', ' '])
    offset = st.one_of(st.just('Z'), st.builds(lambda s,h,m: ('+' if s else '-') + h + ':' + m,
                                              st.booleans(), hour, minute))
    return st.one_of(
        st.tuples(year, month, day, delim, hour, minute, second, frac, offset).map(
            lambda t: "%s-%s-%s%s%s:%s:%s%s%s" % (t[0], t[1], t[2], t[3], t[4], t[5], t[6], t[7], t[8])
        ),
        # local date-time (no offset)
        st.tuples(year, month, day, delim, hour, minute, second, frac).map(
            lambda t: "%s-%s-%s%s%s:%s:%s%s" % (t[0], t[1], t[2], t[3], t[4], t[5], t[6], t[7])
        ),
        # local date only
        st.tuples(year, month, day).map(lambda t: "%s-%s-%s" % (t[0], t[1], t[2])),
        # local time only
        st.tuples(hour, minute, second, frac).map(lambda t: "%s:%s:%s%s" % (t[0], t[1], t[2], t[3])),
    )

date_value = date_gen()

# Key generators: unquoted, quoted (basic or literal), dotted keys
unquoted_key = st.text(alphabet=_unquoted_chars, min_size=1, max_size=10000)
quoted_key_basic = st.one_of(
    st.just('""'),  # empty quoted key
    st.builds(lambda s: '"' + s + '"', st.text(alphabet=_basic_raw, min_size=0, max_size=50))
)
quoted_key_literal = st.builds(lambda s: "'" + s + "'", st.text(alphabet=_no_nl, min_size=0, max_size=50))
simple_key = st.one_of(unquoted_key, quoted_key_basic, quoted_key_literal)

dotted_key = st.lists(simple_key, min_size=2, max_size=5).map(lambda parts: '.'.join(parts))

key = st.one_of(simple_key, dotted_key)

# Comment generator
comment = st.one_of(
    st.just(''),
    st.builds(lambda c: '#' + c, st.text(alphabet=_ml_any, min_size=0, max_size=100))
)

# newline variants
nl = st.sampled_from(['\n', '\r\n'])

# Value base strategy (atomic values)
atomic_value = st.one_of(
    string_value,
    int_value,
    float_value,
    bool_value,
    date_value,
)

# We'll use st.recursive to allow arrays and inline tables to nest recursively.
# children strategy yields strings that are valid TOML values (including arrays/tables once recursion applied).
def make_array_builder(children):
    # children is a strategy producing serialized values (strings)
    # Build arrays with optional comments, newlines, trailing commas, mixed types
    def build_list(vals_with_spacers):
        # vals_with_spacers is a list of strings representing items and optional comment/newline tokens
        inner = []
        for v in vals_with_spacers:
            inner.append(v)
        # join with comma separators; sometimes include doubled comma or missing comma for malformed cases
        # Decide whether to add trailing comma sometimes
        return '[' + ', '.join(inner).replace(', ,', ',,') + ']'
    # spacer: comment or newline or whitespace
    spacer = st.one_of(
        st.just(''),
        comment.map(lambda s: ' ' + s),
        nl.map(lambda s: s)
    )
    # produce lists of children possibly interleaved with spacers
    return st.lists(st.one_of(children, spacer), min_size=0, max_size=8).map(build_list)

def make_inline_table_builder(children):
    # inline table cannot contain newlines in valid form; we'll mostly avoid newline but include malformed occasionally
    def build_it(entries):
        # entries is list of tuples (keystr, valstr) or special malformed tokens
        parts = []
        for e in entries:
            if isinstance(e, tuple):
                k, v = e
                parts.append(k + ' = ' + v)
            else:
                parts.append(e)
        # allow trailing comma sometimes
        s = '{' + ', '.join(parts)
        if st.booleans().example():  # it's okay to call .example here? Danger: deterministic; avoid .example.
            pass
        # We cannot call .example() in a strategy; instead, sometimes append trailing comma via randomized strategy upstream.
        s = s + '}'
        return s
    # build entries
    entry = st.tuples(key, st.deferred(lambda: children))
    # Also include a malformed entry possibility: newline inside inline table
    malformed = st.one_of(st.just('\n'), comment, st.just('='))
    return st.lists(st.one_of(entry, malformed), min_size=0, max_size=6).map(build_it)

# Because using .example() inside build is invalid, we will instead craft inline table builder differently using st.builds:
def inline_table_builder(children):
    # produce list of key=val pairs, optionally trailing comma, sometimes include newline inside to exercise rejection
    pair = st.tuples(key, children)
    pairs = st.lists(st.one_of(pair, comment.map(lambda c: c)), min_size=0, max_size=6)
    trailing = st.booleans().map(lambda b: ',' if b else '')
    # sometimes inject a newline inside (malformed case)
    newline_inside = st.booleans().map(lambda b: '\n' if b else '')
    return st.builds(lambda ps, t, ni: '{' + ', '.join(p if isinstance(p, str) else (p[0] + ' = ' + p[1]) for p in ps) + t + ni + '}',
                     pairs, trailing, newline_inside)

# Array builder: similar approach using st.builds
def array_builder(children):
    elems = st.lists(children | comment | nl, min_size=0, max_size=8)
    trailing = st.booleans().map(lambda b: ',' if b else '')
    # create sometimes a malformed array: missing closing bracket, doubled commas, stray tokens
    malformed_token = st.sampled_from(['', ',', ' ,', ']]', '==', '='])
    return st.builds(lambda es, tr, m: '[' + ', '.join(es) + tr + m + ']', elems, trailing, malformed_token)

# Compose the recursive value strategy (values can be atomic or arrays or inline tables)
# Use a reasonably high max_leaves to allow deep nesting (parser accepts deep nesting ~2048)
value_strategy = st.recursive(
    atomic_value,
    lambda children: st.one_of(
        array_builder(children),
        inline_table_builder(children),
    ),
    max_leaves=2048
)

# Key-value line
kv_line = st.tuples(key, st.just(' = '), value_strategy, comment).map(lambda t: t[0] + t[1] + t[2] + ('' if t[3] == '' else ' ' + t[3]))

# Table header (standard)
table_header = st.tuples(st.just('['), key, st.just(']'), comment).map(lambda t: t[0] + t[1] + t[2] + ('' if t[3] == '' else ' ' + t[3]))
array_table_header = st.tuples(st.just('[['), key, st.just(']]'), comment).map(lambda t: t[0] + t[1] + t[2] + ('' if t[3] == '' else ' ' + t[3]))

# Standalone comment line
comment_line = comment

# Malformed expression generators to create near-valid-but-malformed inputs
malformed_kv = st.one_of(
    # missing equals
    st.tuples(key, value_strategy).map(lambda t: t[0] + ' ' + t[1]),
    # doubled delimiter
    st.tuples(key, st.just(' = = '), value_strategy).map(lambda t: t[0] + t[1] + t[2]),
    # stray token
    st.just('='),
    # unterminated multiline or unclosed table
    st.builds(lambda k, v: k + ' = ' + v + '\n[[', key, value_strategy),
)

# Expression may be key_value, table, comment, or malformed
expression = st.one_of(
    kv_line,
    table_header,
    array_table_header,
    comment_line,
    malformed_kv,
)

# Document: sequence of expressions separated by newlines; include empty documents and comment-only
document_lines = st.lists(expression | nl.map(lambda s: s), min_size=0, max_size=20)

# Create the final strategy producing a TOML document as str
def compose_document(parts):
    # parts is a list mixing expressions and newline tokens
    # We'll join intelligently: if a part is a newline token, insert it; else append newline between expressions
    out = []
    prev_was_nl = False
    for p in parts:
        if p in ('\n', '\r\n'):
            out.append(p)
            prev_was_nl = True
        else:
            if out and not prev_was_nl:
                out.append('\n')
            out.append(p)
            prev_was_nl = False
    # randomly decide to include or omit trailing newline by leaving it as-is
    return ''.join(out)

strategy = document_lines.map(compose_document)
```