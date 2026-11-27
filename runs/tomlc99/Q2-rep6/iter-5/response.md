```python
from hypothesis import strategies as st
import json

# ---------- basic character / text fragments ----------

def _safe_chars():
    # printable ASCII except backslash, quote, newline, and NUL
    return st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(
        lambda c: c not in '\\"\'\n\r'
    )

_ascii_plain = _safe_chars()
_nonascii = st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF).filter(
    lambda c: c not in '\x00'
)
_ctl = st.sampled_from(['\x01', '\x02', '\x07', '\x08', '\x0b', '\x0c', '\x1f', '\t'])

# escapes valid in basic strings
_esc = st.sampled_from(['\\"', '\\\\', '\\b', '\\f', '\\n', '\\r', '\\t', '\\/', '\\u0000', '\\u00e9', '\\U0001F600', '\\uFFFF'])

_basic_body_char = st.one_of(
    _ascii_plain,
    _nonascii,
    _ctl,
    _esc,
)

_literal_body_char = st.one_of(
    _safe_chars(),
    _nonascii,
    _ctl.filter(lambda c: c != '\n'),
)

# ---------- strings ----------

_basic_string = st.builds(
    lambda body: '"' + body + '"',
    st.lists(_basic_body_char, max_size=8).map(''.join),
)

_literal_string = st.builds(
    lambda body: "'" + body + "'",
    st.lists(_literal_body_char, max_size=8).map(''.join),
)

_ml_basic_inner = st.one_of(
    _basic_body_char,
    st.just('\n'),
    st.just('\r\n'),
    st.just('\\\n'),  # line-ending backslash
)

_ml_basic_string = st.builds(
    lambda body: '"""' + body + '"""',
    st.lists(_ml_basic_inner, max_size=10).map(''.join),
)

_ml_literal_inner = st.one_of(
    _literal_body_char,
    st.just('\n'),
    st.just('\r\n'),
    st.just('"'),
    st.just("''"),
)

_ml_literal_string = st.builds(
    lambda body: "'''" + body + "'''",
    st.lists(_ml_literal_inner, max_size=10).map(''.join),
)

_string = st.one_of(_basic_string, _literal_string, _ml_basic_string, _ml_literal_string)

# ---------- numbers ----------

_digits = st.text('0123456789', min_size=1, max_size=20)
_hexdigits = st.text('0123456789abcdefABCDEF', min_size=1, max_size=20)
_octdigits = st.text('01234567', min_size=1, max_size=20)
_bindigits = st.text('01', min_size=1, max_size=20)

_sign = st.sampled_from(['', '+', '-'])

_dec_int = st.builds(
    lambda s, d: s + d,
    _sign,
    st.one_of(
        _digits,
        st.just('007'),
        st.just('0'),
        st.just('9223372036854775808'),
        st.just('123456789012345678901234567890'),
        st.builds(lambda a, b: a + '_' + b, _digits, _digits),
    ),
)

_hex_int = st.builds(lambda d: '0x' + d, st.one_of(
    _hexdigits, st.builds(lambda a, b: a + '_' + b, _hexdigits, _hexdigits)))
_oct_int = st.builds(lambda d: '0o' + d, st.one_of(
    _octdigits, st.builds(lambda a, b: a + '_' + b, _octdigits, _octdigits)))
_bin_int = st.builds(lambda d: '0b' + d, st.one_of(
    _bindigits, st.builds(lambda a, b: a + '_' + b, _bindigits, _bindigits)))

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_frac = st.builds(lambda d: '.' + d, _digits)
_exp = st.builds(lambda e, s, d: e + s + d, st.sampled_from(['e', 'E']), _sign, _digits)

_float = st.one_of(
    st.builds(lambda s, i, f, e: s + i + f + e, _sign, _digits, _frac, st.one_of(st.just(''), _exp)),
    st.builds(lambda s, i, e: s + i + e, _sign, _digits, _exp),
    st.builds(lambda s, i: s + i + '.', _sign, _digits),
    st.builds(lambda s, f: s + f, _sign, _frac),
    st.builds(lambda s: s + 'inf', _sign),
    st.builds(lambda s: s + 'nan', _sign),
    st.just('1e309'),
    st.just('-1e309'),
)

# ---------- booleans / dates ----------

_boolean = st.sampled_from(['true', 'false'])

_year = st.text('0123456789', min_size=4, max_size=4)
_month = st.text('0123456789', min_size=2, max_size=2)
_day = st.text('0123456789', min_size=2, max_size=2)
_hour = st.text('0123456789', min_size=2, max_size=2)
_minute = st.text('0123456789', min_size=2, max_size=2)
_second = st.text('0123456789', min_size=2, max_size=2)
_secfrac = st.builds(lambda d: '.' + d, _digits)
_offset = st.one_of(
    st.just('Z'),
    st.builds(lambda s: s + '00:00', st.sampled_from(['+', '-'])),
    st.builds(lambda s, h, m: s + h + ':' + m, st.sampled_from(['+', '-']), _hour, _minute),
)

_full_date = st.builds(lambda y, m, d: y + '-' + m + '-' + d, _year, _month, _day)
_partial_time = st.builds(
    lambda h, m, s, f: h + ':' + m + ':' + s + f,
    _hour, _minute, _second, st.one_of(st.just(''), _secfrac))
_full_time = st.builds(lambda p, o: p + o, _partial_time, _offset)
_delim = st.sampled_from(['T', 't', ' '])

_offset_datetime = st.builds(lambda d, dl, t: d + dl + t, _full_date, _delim, _full_time)
_local_datetime = st.builds(lambda d, dl, t: d + dl + t, _full_date, _delim, _partial_time)
_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(_offset_datetime, _local_datetime, _local_date, _local_time)

# also include calendar-invalid dates
_invalid_date = st.sampled_from(['1979-02-30', '2000-13-01', '9999-00-00', '0000-00-00'])

# ---------- keys ----------

_unquoted_key = st.one_of(
    st.text('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-', min_size=1, max_size=12),
    st.just('a'),
    st.just('_'),
    st.just('-'),
    st.just('1'),
    st.just('x' * 10000),
)

_quoted_key = st.one_of(_basic_string, _literal_string, st.just('""'))

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.builds(
    lambda parts: '.'.join(parts),
    st.lists(_simple_key, min_size=2, max_size=4),
)

_key = st.one_of(_simple_key, _dotted_key)

# ---------- recursive values: arrays and inline tables ----------

_comment_text = st.one_of(
    st.text(st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != '\n'), max_size=10),
    st.just(''),
    st.just('x' + '\x01'),
)

_comment = st.builds(lambda t: '#' + t, _comment_text)

_scalar_value = st.one_of(
    _string, _integer, _float, _boolean, _date_time, _invalid_date,
)

# We'll build recursive values with st.recursive.
def _array_from(value_strategy):
    def make_elems(vals):
        if not vals:
            return '[]'
        sep = st.just(', ')
        # build joined array; allow trailing comma
        return '[' + ', '.join(vals) + ']'
    return st.lists(value_strategy, max_size=4).map(make_elems)

def _inline_table_from(value_strategy):
    def make(kvs):
        if not kvs:
            return '{}'
        return '{' + ', '.join(k + ' = ' + v for k, v in kvs) + '}'
    return st.lists(st.tuples(_key, value_strategy), max_size=3).map(make)

_value = st.recursive(
    _scalar_value,
    lambda children: st.one_of(
        _array_from(children),
        _inline_table_from(children),
    ),
    max_leaves=12,
)

# A deep array specifically targeting the 1500-2048 nesting band.
def _deep_array(depth):
    return '[' * depth + '1' + ']' * depth

_deep_array_strategy = st.integers(min_value=1500, max_value=2048).map(_deep_array)

_deep_inline = st.integers(min_value=1500, max_value=2048).map(
    lambda d: '{a=' * d + '1' + '}' * d
)

# ---------- document structure ----------

_ws = st.sampled_from(['', ' ', '\t', '  '])

def _kv_line(k, v):
    return k + ' = ' + v

_key_value = st.builds(
    lambda k, v, c: _kv_line(k, v) + ((' ' + c) if c else ''),
    _key, _value, st.one_of(st.just(''), _comment),
)

_table_header = st.builds(
    lambda k, c: '[' + k + ']' + ((' ' + c) if c else ''),
    _key, st.one_of(st.just(''), _comment),
)

_array_table_header = st.builds(
    lambda k, c: '[[' + k + ']]' + ((' ' + c) if c else ''),
    _key, st.one_of(st.just(''), _comment),
)

_comment_line = _comment

_expression = st.one_of(
    _key_value,
    _table_header,
    _array_table_header,
    _comment_line,
)

_nl = st.sampled_from(['\n', '\r\n'])

def _join_lines(lines, nl):
    return nl.join(lines)

_document = st.builds(
    lambda lines, nl, trailing: _join_lines(lines, nl) + (nl if trailing and lines else ''),
    st.lists(_expression, min_size=0, max_size=8),
    _nl,
    st.booleans(),
)

# ---------- malformed / near-valid inputs ----------

_malformed = st.one_of(
    # missing closing bracket
    st.builds(lambda k: '[' + k, _unquoted_key),
    # doubled delimiter
    st.just('[[a]]]'),
    st.just('a = [1, 2]]'),
    st.just('a = {b = 1}}'),
    # unterminated strings
    st.builds(lambda s: 'a = "' + s, _ascii_plain.map(str)),
    st.just("a = 'unterminated"),
    st.just('a = """unterminated'),
    # stray token
    st.just('a = 1 2'),
    st.just('a = = 1'),
    st.just('a = ,'),
    st.just('= 1'),
    st.just('a b = 1'),
    # missing equals
    st.builds(lambda k: k + ' 1', _unquoted_key),
    # value on next line
    st.just('a =\n1'),
    # newline inside inline table
    st.just('a = {b = 1,\nc = 2}'),
    # invalid escape
    st.just('a = "\\q"'),
    # duplicate keys
    st.just('a = 1\na = 2\n'),
    # duplicate tables
    st.just('[t]\n[t]\n'),
    # bare unicode key
    st.just('é = 1'),
    # empty quoted key (valid actually but edge)
    st.just('"" = 1'),
)

# ---------- combine ----------

_complete_document = st.one_of(
    _document,
    _deep_array_strategy.map(lambda s: 'a = ' + s),
    _deep_inline.map(lambda s: 'a = ' + s),
)

# ---------- error-recovery / truncation fuzzers (improve_strategy) ----------

# Generate a valid document, then truncate it at an arbitrary point or
# mutate a single byte, to exercise parser error-recovery and partial-input
# handling paths that the well-formed generators rarely reach.

def _truncate(text, n):
    if n <= 0:
        return ''
    return text[:n]

_truncated_document = st.builds(
    _truncate,
    _document,
    st.integers(min_value=0, max_value=64),
)

def _mutate_one(text, pos, ch):
    if not text:
        return ch
    i = pos % len(text)
    return text[:i] + ch + text[i + 1:]

_mutated_document = st.builds(
    _mutate_one,
    _document,
    st.integers(min_value=0, max_value=1000),
    st.one_of(
        st.sampled_from(list('[]{}=,."\'#\n\r\t\\ abc0123456789')),
        _nonascii,
        _ctl,
    ),
)

# Spliced documents: concatenate two documents to hit cross-document states.
_spliced_document = st.builds(
    lambda a, b: a + b,
    _document,
    _document,
)

# Whitespace / comment-only and empty-ish edge inputs.
_whitespace_only = st.builds(
    lambda parts: ''.join(parts),
    st.lists(st.sampled_from([' ', '\t', '\n', '\r\n', '#c\n', '']), max_size=8),
)

_error_recovery = st.one_of(
    _truncated_document,
    _mutated_document,
    _spliced_document,
    _whitespace_only,
)

# ---------- improve_strategy: targeted structural fuzzers ----------

# Multi-byte truncation/splice over the full document family (incl. deep arrays)
# to reach EOF-in-the-middle-of-token and deep-nesting error paths.
def _truncate_at(text, n):
    if n <= 0:
        return ''
    return text[:n]

_deep_truncated = st.builds(
    _truncate_at,
    st.one_of(_deep_array_strategy.map(lambda s: 'a = ' + s),
              _deep_inline.map(lambda s: 'a = ' + s)),
    st.integers(min_value=0, max_value=4096),
)

# Insert a structural token at a random position of a valid document.
def _insert_at(text, pos, tok):
    if not text:
        return tok
    i = pos % (len(text) + 1)
    return text[:i] + tok + text[i:]

_inserted_token = st.builds(
    _insert_at,
    _document,
    st.integers(min_value=0, max_value=1000),
    st.sampled_from(['[', ']', '[[', ']]', '{', '}', '=', ',', '.',
                     '"', "'", '"""', "'''", '#', '\n', '\r\n', '\\',
                     'true', 'inf', 'nan', '0x', '1e', 'T', 'Z']),
)

# Delete a slice of a valid document.
def _delete_slice(text, start, length):
    if not text:
        return ''
    i = start % len(text)
    j = min(len(text), i + length)
    return text[:i] + text[j:]

_deleted_slice = st.builds(
    _delete_slice,
    _document,
    st.integers(min_value=0, max_value=1000),
    st.integers(min_value=1, max_value=16),
)

# Duplicate a slice to create unbalanced brackets / repeated headers.
def _duplicate_slice(text, start, length):
    if not text:
        return ''
    i = start % len(text)
    j = min(len(text), i + length)
    return text[:j] + text[i:j] + text[j:]

_duplicated_slice = st.builds(
    _duplicate_slice,
    _document,
    st.integers(min_value=0, max_value=1000),
    st.integers(min_value=1, max_value=16),
)

# Structured unbalanced bracket/brace sequences with values in between.
def _unbalanced(open_tok, close_tok, depth, gap):
    return open_tok * depth + gap + close_tok * max(0, depth - 1)

_unbalanced_arrays = st.builds(
    lambda d, g: 'a = ' + _unbalanced('[', ']', d, g),
    st.integers(min_value=1, max_value=64),
    st.sampled_from(['1', '1,', '1,2', '"s"', '']),
)

_unbalanced_inline = st.builds(
    lambda d, g: 'a = ' + _unbalanced('{b=', '}', d, g),
    st.integers(min_value=1, max_value=64),
    st.sampled_from(['1', '1,', '"s"', '']),
)

# Table-header edge cases: empty parts, dotted, nested, array-of-tables.
_table_edge = st.one_of(
    st.just('[a]\n[b]\n[a]\n'),
    st.just('[[a]]\n[[a]]\n'),
    st.just('[a.b.c]\nx = 1\n'),
    st.just('[a]\n[a.b]\n[a]\n'),
    st.just('[ ]\n'),
    st.just('[[]]\n'),
    st.just('[a.]\n'),
    st.just('[.a]\n'),
    st.just('[a..b]\n'),
    st.just('[[a]\n'),
    st.just('[a]]\n'),
    st.just('[[a.b]]\n[a.b.c]\n'),
    st.builds(lambda k: '[' + k + ']\n' + k + ' = 1\n', _unquoted_key),
)

# Key/value edge cases: dotted keys, quoted keys, whitespace around =.
_kv_edge = st.one_of(
    st.just('a.b.c = 1\n'),
    st.just('"a" = 1\n'),
    st.just("'a' = 1\n"),
    st.just('a=1\n'),
    st.just('a\t=\t1\n'),
    st.just('a = \n'),
    st.just(' = 1\n'),
    st.just('. = 1\n'),
    st.just('a. = 1\n'),
    st.just('a..b = 1\n'),
    st.builds(lambda k: k + ' = 1\n', _dotted_key),
)

# Comment and whitespace placement edge cases.
_comment_edge = st.one_of(
    st.just('#\n'),
    st.just('# comment\n'),
    st.just('a = 1 # c\n'),
    st.just('a = 1#c\n'),
    st.just('[t] # c\n'),
    st.just('# c\r\n'),
    st.just('a = 1\r\n# c\r\nb = 2'),
)

_targeted = st.one_of(
    _deep_truncated,
    _inserted_token,
    _deleted_slice,
    _duplicated_slice,
    _unbalanced_arrays,
    _unbalanced_inline,
    _table_edge,
    _kv_edge,
    _comment_edge,
)

# ---------- improve_strategy: additional coverage-oriented fuzzers ----------

# Token-level fuzzing: build documents from a stream of grammar tokens.
# This reaches lexer and parser states (keyword recognition, number
# scanning, string escapes, comment handling) that the structured
# generators rarely exercise because they emit only valid combinations.
def _token_stream(tokens):
    return ''.join(tokens)

_token = st.one_of(
    st.sampled_from([
        '[', ']', '[[', ']]', '{', '}', '=', ',', '.',
        '"', "'", '"""', "'''", '#', '\n', '\r\n', '\r', '\t',
        ' ', '  ', '\\', '\\n', '\\u', '\\U', '\\x',
        'true', 'false', 'inf', 'nan', '+inf', '-inf', '+nan',
        '0x', '0o', '0b', '1e', '1E', 'e+', 'e-', 'T', 't', 'Z',
        ':', '-', '+', '_',
    ]),
    st.text('abcXYZ019_-', min_size=1, max_size=6),
    _digits,
    _hexdigits.map(lambda s: '0x' + s),
    _basic_string,
    _literal_string,
    _ml_basic_string,
    _ml_literal_string,
)

_token_fuzz = st.builds(
    _token_stream,
    st.lists(_token, min_size=1, max_size=20),
)

# Line-oriented fuzz: assemble a document from random near-valid lines,
# including partial table headers, key=value fragments, and comments.
def _line_fuzz(lines):
    return '\n'.join(lines)

_line = st.one_of(
    st.just(''),
    _comment,
    st.builds(lambda k: '[' + k + ']', _key),
    st.builds(lambda k: '[[' + k + ']]', _key),
    st.builds(lambda k, v: k + ' = ' + v, _key, _value),
    st.builds(lambda k, v: k + '=' + v, _key, _value),
    st.builds(lambda k, v: k + '\t=\t' + v, _key, _value),
    st.builds(lambda k: k + ' =', _key),
    st.builds(lambda v: '= ' + v, _value),
    st.builds(lambda k: '[' + k, _key),
    st.builds(lambda k: k + ']', _key),
    st.builds(lambda k: '[[' + k, _key),
    st.builds(lambda k: k + ']]', _key),
    st.builds(lambda k: k + '.', _key),
    st.builds(lambda k: '.' + k, _key),
    st.builds(lambda s: s + ' # c', _basic_string),
)

_line_fuzz_doc = st.builds(
    _line_fuzz,
    st.lists(_line, min_size=0, max_size=10),
)

# Escape-sequence focused fuzzing for the string scanner.
_escape_frag = st.one_of(
    st.sampled_from(['\\', '\\\\', '\\"', '\\n', '\\t', '\\r', '\\b', '\\f',
                     '\\/', '\\u', '\\U', '\\u0', '\\u00', '\\u000',
                     '\\u0000', '\\U00010000', '\\UFFFFFFFF', '\\q', '\\x41']),
    _ascii_plain,
    _nonascii,
    _ctl,
)

_string_fuzz_body = st.builds(
    lambda parts: ''.join(parts),
    st.lists(_escape_frag, max_size=10),
)

_string_fuzz = st.one_of(
    st.builds(lambda b: '"' + b + '"', _string_fuzz_body),
    st.builds(lambda b: "'" + b + "'", _string_fuzz_body),
    st.builds(lambda b: '"""' + b + '"""', _string_fuzz_body),
    st.builds(lambda b: "'''" + b + "'''", _string_fuzz_body),
    # unterminated variants
    st.builds(lambda b: '"' + b, _string_fuzz_body),
    st.builds(lambda b: "'" + b, _string_fuzz_body),
    st.builds(lambda b: '"""' + b, _string_fuzz_body),
    st.builds(lambda b: "'''" + b, _string_fuzz_body),
)

# Number scanner fuzzing: assemble numeric-looking tokens from pieces,
# including malformed separators, missing digits, and bad prefixes.
_num_frag = st.sampled_from([
    '0', '1', '9', '0x', '0o', '0b', 'e', 'E', '+', '-', '.', '_',
    'inf', 'nan', 'x', 'X', 'o', 'b', '1e', '1E', '1.', '.1',
])

_number_fuzz = st.builds(
    lambda parts: ''.join(parts),
    st.lists(_num_frag, min_size=1, max_size=8),
)

# Date/time scanner fuzzing.
_date_frag = st.sampled_from([
    '0000', '9999', '1979', '2000', '-', ':', 'T', 't', ' ', 'Z', '+',
    '.', '00', '13', '02', '30', '60', '99', 'e',
])

_date_fuzz = st.builds(
    lambda parts: ''.join(parts),
    st.lists(_date_frag, min_size=1, max_size=10),
)

# Bare-token fuzzing: random short strings of structural and identifier
# characters, to hit default branches in the lexer/parser.
_bare_chars = '[]{}=,."\'#\n\r\t\\ abcXYZ019_-+.:'
_bare_fuzz = st.text(_bare_chars, min_size=0, max_size=40)

# NUL and control-character injection at document boundaries.
def _inject_ctrl(text, pos, ch):
    if not text:
        return ch
    i = pos % (len(text) + 1)
    return text[:i] + ch + text[i:]

_ctrl_injected = st.builds(
    _inject_ctrl,
    _document,
    st.integers(min_value=0, max_value=1000),
    st.one_of(_ctl, st.just('\x00'), st.just('\x7f')),
)

# Long runs of a single structural character (bracket/brace/quote/comment).
_run_char = st.sampled_from(['[', ']', '{', '}', '"', "'", '#', '.', '=', ','])
_long_run = st.builds(
    lambda c, n: c * n,
    _run_char,
    st.integers(min_value=1, max_value=200),
)

# Key/value with pathological whitespace to stress the whitespace scanner.
_ws_stress = st.builds(
    lambda a, b, c: a + '=' + b + '1' + c,
    st.text(' \t\r\n', max_size=8),
    st.text(' \t\r\n', max_size=8),
    st.text(' \t\r\n', max_size=8),
)

# Bare-key/value with control chars and unicode to hit key validation.
_key_stress = st.builds(
    lambda k: k + ' = 1\n',
    st.one_of(
        st.text(st.characters(min_codepoint=0x01, max_codepoint=0x7f), max_size=8),
        st.text(st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF), max_size=8),
    ),
)

_targeted2 = st.one_of(
    _token_fuzz,
    _line_fuzz_doc,
    _string_fuzz,
    _number_fuzz,
    _date_fuzz,
    _bare_fuzz,
    _ctrl_injected,
    _long_run,
    _ws_stress,
    _key_stress,
)

# ---------- improve_strategy: grammar-aware recombination fuzzers ----------
# The previous run reached ~70% branch coverage. To push past that we add
# generators that emit *structurally meaningful but subtly wrong* documents
# targeting specific parser branches: table/array-table state transitions,
# key path resolution, value-type dispatch, and comment/whitespace handling
# in the middle of productions rather than only at line boundaries.

# Table state-machine fuzzing: sequences of headers and key-values that
# exercise redefinition, nesting, and array-of-tables promotion paths.
def _table_state_doc(parts):
    return '\n'.join(parts) + '\n'

_table_part = st.one_of(
    st.builds(lambda k: '[' + k + ']', _key),
    st.builds(lambda k: '[[' + k + ']]', _key),
    st.builds(lambda k, v: k + ' = ' + v, _key, _scalar_value),
    st.builds(lambda k: k + ' = {}', _key),
    st.builds(lambda k: k + ' = []', _key),
    st.just(''),
    _comment,
)

_table_state_fuzz = st.builds(
    _table_state_doc,
    st.lists(_table_part, min_size=1, max_size=12),
)

# Key-path resolution fuzzing: dotted keys and quoted segments interleaved
# with headers to exercise the path-building and conflict-detection code.
_key_seg = st.one_of(
    st.text('abcXYZ019_-', min_size=1, max_size=4),
    _basic_string,
    _literal_string,
)

def _join_dotted(segs):
    return '.'.join(segs)

_path_fuzz_key = st.builds(_join_dotted, st.lists(_key_seg, min_size=1, max_size=5))

_path_fuzz = st.builds(
    lambda k1, k2, v: '[' + k1 + ']\n' + k2 + ' = ' + v + '\n',
    _path_fuzz_key, _path_fuzz_key, _scalar_value,
)

# Value-dispatch fuzzing: inline tables and arrays with mixed/edge values at
# varying nesting to hit the recursive value parser's type branches.
def _mixed_container(vals):
    if not vals:
        return '[]'
    return '[' + ', '.join(vals) + ']'

def _mixed_inline(pairs):
    if not pairs:
        return '{}'
    return '{' + ', '.join(k + ' = ' + v for k, v in pairs) + '}'

_value_mix = st.one_of(
    _scalar_value,
    st.builds(_mixed_container,
              st.lists(_scalar_value, min_size=0, max_size=4)),
    st.builds(_mixed_inline,
              st.lists(st.tuples(_key, _scalar_value), min_size=0, max_size=3)),
)

_value_dispatch_fuzz = st.builds(
    lambda k, v: k + ' = ' + v + '\n',
    _key,
    st.one_of(
        _value_mix,
        st.builds(_mixed_container,
                  st.lists(_value_mix, min_size=0, max_size=3)),
        st.builds(_mixed_inline,
                  st.lists(st.tuples(_key, _value_mix), min_size=0, max_size=2)),
    ),
)

# Comment/whitespace placement fuzzing *inside* productions: comments after
# values, between key and '=', and inside arrays (which is illegal but
# exercises error branches).
def _kv_ws_variant(k, sep, v, tail):
    return k + sep + v + tail + '\n'

_kv_ws_fuzz = st.builds(
    _kv_ws_variant,
    _key,
    st.sampled_from([' = ', '=', ' =', '= ', ' \t= ', ' =\t ']),
    st.one_of(_scalar_value, _value_mix),
    st.one_of(st.just(''), st.just(' # c'), st.just('#c'), st.just(' '), st.just('\t')),
)

# Array with comments/newlines inside (invalid in TOML but common parser
# branch); and arrays with trailing/multiple commas.
_array_inner_fuzz = st.builds(
    lambda elems: 'a = [' + ''.join(elems) + ']',
    st.lists(
        st.one_of(
            st.builds(lambda v: v + ',', _scalar_value),
            st.just(','),
            st.just('\n'),
            st.just(' # c\n'),
            st.just(' '),
        ),
        min_size=0, max_size=8,
    ),
)

# Boolean/date/number keyword-prefix fuzzing: values that start like a
# keyword but diverge, to hit the scanner's lookahead/backtrack paths.
_keyword_prefix = st.one_of(
    st.sampled_from([
        'tru', 'truE', 'truex', 'fals', 'falsey', 'FALSE',
        'in', 'inff', 'na', 'nann', 'Inf', 'NaN',
        '0x', '0xg', '0o', '0o8', '0b', '0b2', '0_', '1_', '_1',
        '1__2', '1_', '01', '00', '0.', '.0', '.', '+', '-', '+.',
        '1e', '1e+', '1e-', '1.e5', '1.2.3', '1e5e5',
        '1979-02', '1979-02-30T', '1979-02-30T25:00:00',
        '1979-02-30T00:00:00.', '1979-02-30T00:00:00+',
        '1979-02-30T00:00:00Zx', 'T00:00:00', '00:00:00Z',
    ]),
)

_keyword_value_fuzz = st.builds(
    lambda k, v: k + ' = ' + v + '\n',
    _key,
    _keyword_prefix,
)

_targeted3 = st.one_of(
    _table_state_fuzz,
    _path_fuzz,
    _value_dispatch_fuzz,
    _kv_ws_fuzz,
    _array_inner_fuzz,
    _keyword_value_fuzz,
)

strategy = st.one_of(
    _complete_document,
    _malformed,
    _error_recovery,
    _targeted,
    _targeted2,
    _targeted3,
)
```