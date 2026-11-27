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

# ---------- targeted coverage additions ----------

# Multi-byte UTF-8 sequences exercising toml_utf8_to_ucs decode paths.
_utf8_sequences = st.sampled_from([
    '\u00e9',          # 2-byte
    '\u20ac',          # 3-byte
    '\U0001F600',      # 4-byte
    '\u0080',          # 2-byte boundary
    '\u07ff',          # 2-byte max
    '\u0800',          # 3-byte min
    '\uffff',          # 3-byte max
    '\U00010000',      # 4-byte min
    '\U0010FFFF',      # 4-byte max
    '\u0000',          # NUL
])

# Valid documents containing multi-byte UTF-8 in strings and keys to exercise
# the UTF-8 decoder and literal-string normalizer.
_utf8_document = st.builds(
    lambda seq, k: 'a = "' + seq + '"\n' + k + ' = \'' + seq + '\'\n',
    _utf8_sequences,
    st.one_of(st.just('b'), st.just('é'), st.just('\u20ac')),
)

# Multi-line literal strings with CRLF and trailing backslashes to hit
# norm_lit_str / newline normalization branches.
_ml_literal_edge = st.builds(
    lambda body: "a = '''" + body + "'''",
    st.sampled_from([
        'line1\r\nline2',
        'line1\nline2',
        '\r\n',
        '\n',
        'a\\\r\nb',
        'a\\\nb',
        '\\\r\n',
        "''",
        "'",
        '"',
        'x' * 50,
    ]),
)

# Timestamp edge cases exercising toml_timestamp_at.
_timestamp_edge = st.sampled_from([
    'a = 1979-05-27T07:32:00Z',
    'a = 1979-05-27T00:32:00-07:00',
    'a = 1979-05-27T00:32:00.999999-07:00',
    'a = 1979-05-27 07:32:00Z',
    'a = 1979-05-27t07:32:00z',
    'a = 1979-05-27',
    'a = 07:32:00',
    'a = 00:32:00.999999',
    'a = 1979-05-27T07:32:00',
    'a = 1979-05-27T07:32:00.',
    'a = 1979-05-27T07:32:00+00:00',
    'a = 0000-01-01T00:00:00Z',
    'a = 9999-12-31T23:59:59.999999Z',
    'a = 1979-05-27T07:32:60Z',
    'a = 1979-05-27T24:00:00Z',
])

# Large / boundary documents to exercise toml_parse_file and rtos paths.
_large_document = st.builds(
    lambda n: '\n'.join('k%d = %d' % (i, i) for i in range(n)),
    st.integers(min_value=50, max_value=500),
)

# Documents ending without trailing newline and with odd whitespace, exercising
# the rtos (root terminator) branches.
_rtos_edge = st.sampled_from([
    'a = 1',
    'a = 1\n',
    'a = 1\r\n',
    'a = 1 ',
    'a = 1\t',
    'a = 1\n\n\n',
    '\n\na = 1',
    '   a = 1',
    'a = 1   ',
    '# comment only',
    '# comment only\n',
    '',
    '\n',
])

# ---------- improved: exercise toml_utf8_to_ucs / toml_ucs_to_utf8 / norm_lit_str / rtos ----------

# Raw multi-byte byte sequences embedded directly into strings to force the
# UTF-8 decoder to walk each byte (2/3/4-byte forms and boundary values).
_utf8_raw_bytes = st.sampled_from([
    '\u00e9', '\u00ff', '\u0080', '\u07ff',
    '\u0800', '\u20ac', '\uffff',
    '\U00010000', '\U0001F600', '\U0010FFFF',
])

# Strings whose bodies are built by concatenating several multi-byte chars so
# the decoder handles back-to-back sequences.
_utf8_run = st.builds(
    lambda parts: ''.join(parts),
    st.lists(_utf8_raw_bytes, min_size=1, max_size=6),
)

_utf8_heavy_document = st.builds(
    lambda s1, s2, s3: (
        'a = "' + s1 + '"\n'
        'b = \'' + s2 + '\'\n'
        'c = """' + s3 + '"""\n'
        'd = \'\'\'' + s3 + '\'\'\'\n'
    ),
    _utf8_run, _utf8_run, _utf8_run,
)

# Multi-line literal strings that specifically trigger norm_lit_str newline
# normalization: CRLF -> LF, lone CR, mixed, and leading/trailing newlines.
_ml_literal_norm = st.builds(
    lambda body: "a = '''" + body + "'''",
    st.one_of(
        st.sampled_from([
            'a\r\nb',
            'a\rb',
            'a\nb',
            'a\r\nb\r\nc',
            '\r\na',
            'a\r\n',
            '\r\n\r\n',
            'a\rb\rc',
            'a\n\rb',
        ]),
        st.builds(
            lambda parts: ''.join(parts),
            st.lists(
                st.one_of(
                    st.just('\r\n'),
                    st.just('\n'),
                    st.just('\r'),
                    _safe_chars(),
                ),
                min_size=1, max_size=8,
            ),
        ),
    ),
)

# Documents that stress toml_rtos: trailing content after the root, missing
# terminators, whitespace-only, and partial key/value at EOF.
_rtos_heavy = st.one_of(
    st.sampled_from([
        'a = 1\nb = 2',
        'a = 1\nb = 2\n',
        'a = 1\r\nb = 2\r\n',
        '\t \t',
        ' \r\n ',
        'a',
        'a =',
        'a = ',
        '[',
        '[t',
        '[[t',
        '[[t]',
        'a = [',
        'a = {',
        'a = "x',
        'a = \'x',
        'a = """x',
        'a = """x\n',
    ]),
    st.builds(
        lambda k, v, tail: k + ' = ' + v + tail,
        _unquoted_key,
        _scalar_value,
        st.sampled_from(['', '\n', '\r\n', ' ', '\t', '\n\n', '\r\n\r\n']),
    ),
)

# Multi-byte characters used as bare keys (invalid TOML but exercises decoder
# on key paths) and in table headers.
_utf8_key_document = st.builds(
    lambda s: '[' + s + ']\na = 1\n',
    _utf8_run,
)

strategy = st.one_of(
    _complete_document,
    _malformed,
    _utf8_document,
    _ml_literal_edge,
    _timestamp_edge,
    _large_document,
    _rtos_edge,
    _utf8_heavy_document,
    _ml_literal_norm,
    _rtos_heavy,
    _utf8_key_document,
)
```