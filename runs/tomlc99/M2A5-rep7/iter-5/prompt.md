Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# Helper pieces
# Control characters except NUL (0x00)
_ctrl_chars = [chr(i) for i in range(1, 32)]
# Safe printable chars excluding quote/backslash/newline/CR for certain string forms
_basic_char = st.characters(blacklist_characters=['"', '\\', '\n', '\r', '\x00'])
_literal_char = st.characters(blacklist_characters=["'", '\n', '\r', '\x00'])
_ml_any_char = st.characters(blacklist_characters=['\x00'])  # multiline allows pretty much anything except NUL

# Key strategies: unquoted ASCII keys (parser rejects non-ASCII bare keys) and quoted keys
_unquoted_key = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')) | st.sampled_from(list('-_')),
    min_size=1,
    max_size=30
)
_long_unquoted_key = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')) | st.sampled_from(list('-_')),
    min_size=1,
    max_size=10000
)
_basic_quoted_key = st.text(alphabet=_basic_char, min_size=0, max_size=40).map(lambda s: '"' + s.replace('"', '\\"') + '"')
_literal_quoted_key = st.text(alphabet=_literal_char, min_size=0, max_size=40).map(lambda s: "'" + s + "'")

key = st.one_of(
    _unquoted_key,
    _long_unquoted_key,
    _basic_quoted_key,
    _literal_quoted_key
)

# Escape sequence generators to include interesting escapes
_escape_seq = st.one_of(
    st.sampled_from(['\\\\', '\\n', '\\r', '\\t', '\\"', "\\'", '\\b', '\\f']),
    st.text(alphabet=st.characters(blacklist_characters=['\x00']), min_size=1, max_size=6).map(lambda s: '\\u' + ('%04x' % ord(s[0]))),
    st.text(alphabet=st.characters(blacklist_characters=['\x00']), min_size=1, max_size=1).map(lambda s: '\\x%02x' % ord(s))
)

# Basic (quoted) string -> no raw newlines or CR; may include control chars (except NUL)
basic_string_content = st.lists(st.one_of(_basic_char, st.sampled_from(_ctrl_chars), _escape_seq), min_size=0, max_size=50).map(''.join)
basic_string = st.one_of(
    basic_string_content.map(lambda s: '"' + s + '"'),
    # unterminated variant
    basic_string_content.map(lambda s: '"' + s)
)

# Literal string (single quotes) -> no raw newlines or CR
literal_string_content = st.text(alphabet=_literal_char, min_size=0, max_size=50)
literal_string = st.one_of(
    literal_string_content.map(lambda s: "'" + s + "'"),
    # unterminated
    literal_string_content.map(lambda s: "'" + s)
)

# Multiline basic (triple-quoted)
ml_basic_string_content = st.text(alphabet=_ml_any_char, min_size=0, max_size=200)
ml_basic_string = st.one_of(
    ml_basic_string_content.map(lambda s: '"""' + s + '"""'),
    # unterminated multiline
    ml_basic_string_content.map(lambda s: '"""' + s)
)

# Multiline literal
ml_literal_string_content = st.text(alphabet=_ml_any_char, min_size=0, max_size=200)
ml_literal_string = st.one_of(
    ml_literal_string_content.map(lambda s: "'''" + s + "'''"),
    ml_literal_string_content.map(lambda s: "'''" + s)
)

string_value = st.one_of(basic_string, literal_string, ml_basic_string, ml_literal_string)

# Integer generation (decimal with leading zeros allowed, hex/octal/bin)
def underscores(s):
    # insert underscores in random positions (not start or end)
    if len(s) <= 2:
        return s
    # insert between digits
    parts = []
    i = 0
    while i < len(s):
        take = 1
        parts.append(s[i:i+take])
        i += take
        # randomly insert underscore with some chance using length as deterministic-ish randomness via hash
        if i < len(s) and (len(s) % 2 == 0 or i % 3 == 0):
            parts.append('_')
    res = ''.join(parts).strip('_')
    if res == '':
        return s
    return res

_dec_int = st.integers(min_value=0, max_value=10**40).map(lambda n: str(n))
_dec_int_leading = st.one_of(
    st.integers(min_value=0, max_value=999).map(lambda n: str(n).rjust(3, '0')),  # leading-zero forms like 007
    _dec_int
)
_signed_dec = st.one_of(_dec_int_leading, _dec_int).map(lambda s: s if s.startswith('-') or s.startswith('+') else s).map(lambda s: underscores(s))

_hex_int = st.integers(min_value=0, max_value=2**200).map(lambda n: hex(n).replace('0x', '0x') if n >= 0 else '-' + hex(-n).replace('0x', '0x')).map(lambda s: s.replace('0x', '0x'))  # keep 0x prefix
_oct_int = st.integers(min_value=0, max_value=2**200).map(lambda n: oct(n).replace('0o', '0o'))
_bin_int = st.integers(min_value=0, max_value=2**200).map(lambda n: bin(n).replace('0b', '0b'))

int_value = st.one_of(
    # decimal with optional sign and underscores and very large numbers
    st.one_of(
        st.integers(min_value=-10**40, max_value=10**40).map(lambda n: str(n)),
        st.integers(min_value=0, max_value=10**40).map(lambda n: str(n)).map(underscores),
        _dec_int_leading
    ),
    # bases
    _hex_int,
    _oct_int,
    _bin_int
)

# Float generation: normal, .5, 1., exponents, inf/nan
_frac_float = st.one_of(
    st.floats(allow_nan=False, allow_infinity=False, width=64).map(lambda f: repr(float(f))),
    st.integers(min_value=0, max_value=10**308).map(lambda n: str(n) + '.'),
    st.integers(min_value=0, max_value=10**308).map(lambda n: '.' + str(n % 10))
)
_exp_float = st.one_of(
    st.floats(allow_nan=False, allow_infinity=False, width=64).map(lambda f: format(float(f), '.6e')),
    st.integers(min_value=-1000, max_value=1000).map(lambda e: '1e' + str(e)),
    st.integers(min_value=0, max_value=400).map(lambda e: '1e' + str(e).zfill(3))
)
_inf_nan = st.sampled_from(['inf', '-inf', '+inf', 'nan', '-nan', '+nan'])

float_value = st.one_of(_frac_float, _exp_float, _inf_nan)

# Boolean
bool_value = st.sampled_from(['true', 'false'])

# Date/time formats
year = st.integers(min_value=0, max_value=9999).map(lambda y: str(y).zfill(4))
month = st.integers(min_value=1, max_value=12).map(lambda m: str(m).zfill(2))
day = st.integers(min_value=1, max_value=31).map(lambda d: str(d).zfill(2))
hour = st.integers(min_value=0, max_value=23).map(lambda h: str(h).zfill(2))
minute = st.integers(min_value=0, max_value=59).map(lambda m: str(m).zfill(2))
second = st.integers(min_value=0, max_value=60).map(lambda s: str(s).zfill(2))
secfrac = st.one_of(st.just(''), st.integers(min_value=1, max_value=999999999).map(lambda x: '.' + str(x)))
offset = st.one_of(st.just('Z'), st.integers(min_value=-12, max_value=14).map(lambda tz: ('+' if tz >= 0 else '') + str(abs(tz)).zfill(2) + ':00'))

offset_date_time = st.tuples(year, month, day, st.sampled_from(['T', 't', ' ']), hour, minute, second, secfrac, offset).map(
    lambda parts: parts[0] + '-' + parts[1] + '-' + parts[2] + parts[3] + parts[4] + ':' + parts[5] + ':' + parts[6] + parts[7] + parts[8]
)
local_date_time = st.tuples(year, month, day, st.sampled_from(['T', 't', ' ']), hour, minute, second, secfrac).map(
    lambda p: p[0] + '-' + p[1] + '-' + p[2] + p[3] + p[4] + ':' + p[5] + ':' + p[6] + p[7]
)
local_date = st.tuples(year, month, day).map(lambda p: p[0] + '-' + p[1] + '-' + p[2])
local_time = st.tuples(hour, minute, second, secfrac).map(lambda p: p[0] + ':' + p[1] + ':' + p[2] + p[3])

datetime_value = st.one_of(offset_date_time, local_date_time, local_date, local_time)

# Atomic value strategy (non-container)
atomic_value = st.one_of(
    string_value,
    int_value,
    float_value,
    bool_value,
    datetime_value,
    st.sampled_from(['null', 'nil', 'none'])
)

# Now recursive containers: arrays and inline tables
# We will use st.recursive to allow nested arrays and inline tables up to large depth.
def array_builder(children):
    # elements can be separated with optional comments/newlines and allow trailing comma
    elements = st.lists(children, min_size=0, max_size=6)
    def mk_array(elts):
        # insert comments/newlines randomly between elements deterministically-like
        parts = []
        for i, e in enumerate(elts):
            parts.append(e)
            # occasionally insert a comment or newline
            if i % 2 == 1:
                parts.append(' # comment')
            if i != len(elts) - 1:
                parts.append(', ')
        if len(elts) == 0:
            return '[]'
        # optional trailing comma
        if len(elts) > 0 and len(elts) % 2 == 0:
            parts.append(',')
        return '[' + ''.join(parts) + ']'
    return elements.map(mk_array)

def inline_table_builder(children):
    # inline table: { key = value, ... } ; allow trailing comma and optionally stray newline (malformed)
    kv = st.lists(st.tuples(key, children), min_size=0, max_size=6)
    def mk_inline(kvlist):
        if len(kvlist) == 0:
            return '{}'
        parts = []
        for i, (k, v) in enumerate(kvlist):
            parts.append(k + ' = ' + v)
            if i != len(kvlist) - 1:
                parts.append(', ')
        # sometimes include trailing comma
        if len(kvlist) > 0 and len(kvlist) % 2 == 0:
            parts.append(',')
        # sometimes inject an internal newline to create a near-invalid input (parser rejects newline inside inline tables)
        if len(kvlist) > 0 and len(kvlist) % 3 == 0:
            return '{' + '\n'.join(''.join(parts).split(', ')) + '}'
        return '{' + ''.join(parts) + '}'
    return kv.map(mk_inline)

# Use recursive strategy: children represent value textual forms
value_recursive = st.recursive(
    atomic_value,
    lambda children: st.one_of(
        array_builder(children),
        inline_table_builder(children)
    ),
    max_leaves=2048
)

# For assembling key-value lines with optional weird edge-cases
def kv_line_builder():
    # Choose a key (possibly quoted), an equals sign (sometimes doubled), whitespace variants
    eq = st.one_of(st.just(' = '), st.just('='), st.just(' == '), st.just(' =  = '))
    # Sometimes produce a stray token line or missing value (malformed)
    def make_kv(kv):
        k, e, v = kv
        # stray token case
        if k == '??STRAY??':
            return '@@@'
        # duplicate keys are handled at doc composition level
        return k + e + v
    return st.tuples(
        st.one_of(key, st.just('??STRAY??')),
        eq,
        value_recursive
    ).map(make_kv)

kv_line = kv_line_builder()

# Table header builder with possible malformed variants
def table_header_builder():
    # normal table [key] or array-table [[key]] or malformed variants
    def mk_header(t):
        typ, k = t
        if typ == 'std':
            # sometimes missing closing bracket or doubled bracket
            if k.endswith('MAL'):
                return '[' + k[:-3]
            if len(k) > 0 and len(k) % 5 == 0:
                return '[[' + k + ']]'
            return '[' + k + ']'
        else:
            # array table
            if len(k) > 0 and len(k) % 7 == 0:
                return '[[[' + k + ']]'
            return '[[' + k + ']]'
    return st.tuples(st.sampled_from(['std', 'array']), key).map(mk_header)

table_header = table_header_builder()

# Comment line
comment_line = st.one_of(
    st.just('#'),
    st.text(alphabet=st.characters(blacklist_characters=['\x00', '\n', '\r']), min_size=0, max_size=80).map(lambda s: '# ' + s),
    st.just('')
)

# Document-level composition: a sequence of expressions (key_value, table header, comments)
def document_builder():
    # Choose number of expressions
    expr_count = st.integers(min_value=0, max_value=12)
    def mk_doc(n_and_list):
        n, exprs = n_and_list
        # exprs is a list of expression strings
        # Occasionally insert duplicate keys: repeat some kv lines
        out = []
        for e in exprs:
            out.append(e)
        # sometimes prepend a table header with no following key-values
        if len(exprs) > 0 and len(exprs) % 4 == 0:
            out.insert(0, '[emptytable]')
        # sometimes add array-table group
        if len(exprs) > 1 and len(exprs) % 3 == 0:
            out.append('[[arr]]')
            out.append('[[arr]]')
            out.append('name = "duplicate-table-test"')
        # Remove NUL if any (defensive)
        doc = '\n'.join(out)
        # sometimes end without newline
        if len(doc) > 0 and len(doc) % 2 == 0:
            return doc
        # sometimes use CRLF endings
        return doc.replace('\n', '\r\n')
    # expression choice
    expr = st.one_of(
        # comments
        comment_line,
        # table header
        table_header,
        # key-value line
        kv_line,
        # stray token line
        st.just('@'),
        # empty line
        st.just('')
    )
    exprs = st.lists(expr, min_size=0, max_size=64)
    return st.tuples(expr_count, exprs).map(mk_doc)

document = document_builder()

# Ensure that at least sometimes we emit a document with key-value lines that use inline tables and arrays as values
def enriched_document():
    # mix of curated expressions including guaranteed coverage of keys and value kinds
    kvs = st.lists(st.tuples(key, st.just(' = '), value_recursive), min_size=0, max_size=6).map(
        lambda kvs: [''.join([k, e, v]) for (k, e, v) in kvs]
    )
    tables = st.lists(table_header, min_size=0, max_size=4)
    comments = st.lists(comment_line, min_size=0, max_size=4)
    def mk(parts):
        klist, tlist, clist = parts
        all_parts = []
        # interleave
        for i in range(max(len(klist), len(tlist), len(clist))):
            if i < len(clist):
                all_parts.append(clist[i])
            if i < len(tlist):
                all_parts.append(tlist[i])
            if i < len(klist):
                all_parts.append(klist[i])
        # inject near-malformed constructs
        if len(all_parts) == 0:
            return ''
        # duplicate keys: duplicate first kv sometimes
        if any('=' in p for p in all_parts) and len(all_parts) % 2 == 0:
            for idx, p in enumerate(all_parts):
                if '=' in p:
                    all_parts.insert(idx + 1, p)
                    break
        # stray token insertion
        if len(all_parts) % 5 == 0:
            all_parts.insert(0, '???')
        doc = '\n'.join(all_parts)
        # occasionally omit closing bracket from a table header to create near-malformed
        if '[emptytable' in doc:
            doc = doc.replace('[emptytable]', '[emptytable')
        return doc
    return st.tuples(kvs, tables, comments).map(mk)

# Combine document strategies ensuring coverage variety
strategy = st.one_of(
    document,
    enriched_document(),
    st.builds(lambda a, b: (a + '\n' + b).strip('\n'), document, enriched_document())
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.