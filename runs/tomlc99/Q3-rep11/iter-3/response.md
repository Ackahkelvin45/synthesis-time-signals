```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Basic lexical building blocks
# ---------------------------------------------------------------------------

_basic_raw = st.characters(
    blacklist_categories=(), blacklist_characters='"\n\\'
).filter(lambda c: c != '\x00')

_literal_raw = st.characters(
    blacklist_categories=(), blacklist_characters="'\n"
).filter(lambda c: c != '\x00')

_ml_basic_raw = st.characters(
    blacklist_categories=(), blacklist_characters='"\\'
).filter(lambda c: c != '\x00')
_ml_literal_raw = st.characters(
    blacklist_categories=(), blacklist_characters="'"
).filter(lambda c: c != '\x00')

_hex = st.sampled_from('0123456789abcdefABCDEF')
_hex4 = st.tuples(*([_hex] * 4)).map(lambda t: ''.join(t))
_hex8 = st.tuples(*([_hex] * 8)).map(lambda t: ''.join(t))

_esc_simple = st.sampled_from(['"', '\\', '/', 'b', 'f', 'n', 'r', 't'])
_esc_unicode = st.tuples(st.just('u'), _hex4).map(lambda t: t[0] + t[1])
_esc_exunicode = st.tuples(st.just('U'), _hex8).map(lambda t: t[0] + t[1])
_escapes = st.one_of(_esc_simple, _esc_unicode, _esc_exunicode).map(
    lambda e: '\\' + e
)

_basic_atom = st.one_of(_basic_raw, _escapes)
_ml_basic_atom = st.one_of(_ml_basic_raw, _escapes,
                           st.just('\\\n'), st.just('\\\r\n'))

# ---------------------------------------------------------------------------
# Strings (all four quoting forms)
# ---------------------------------------------------------------------------

_basic_string = st.tuples(
    st.just('"'),
    st.lists(_basic_atom, max_size=12).map(''.join),
    st.just('"'),
).map(''.join)

_literal_string = st.tuples(
    st.just("'"),
    st.lists(_literal_raw, max_size=12).map(''.join),
    st.just("'"),
).map(''.join)

_ml_basic_string = st.tuples(
    st.just('"""'),
    st.lists(_ml_basic_atom, max_size=12).map(''.join),
    st.just('"""'),
).map(''.join)

_ml_literal_string = st.tuples(
    st.just("'''"),
    st.lists(_ml_literal_raw, max_size=12).map(''.join),
    st.just("'''"),
).map(''.join)

_string = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digit = st.sampled_from('0123456789')
_digit19 = st.sampled_from('123456789')
_hex_digit = st.sampled_from('0123456789abcdefABCDEF')
_oct_digit = st.sampled_from('01234567')
_bin_digit = st.sampled_from('01')

_dec_digits = st.tuples(_digit, st.lists(_digit, max_size=20)).map(
    lambda t: t[0] + ''.join(t[1])
)
_dec_int = st.tuples(
    st.sampled_from(['', '+', '-']), _dec_digits
).map(lambda t: t[0] + t[1])

_dec_leading_zero = st.tuples(
    st.sampled_from(['', '+', '-']),
    st.just('0'),
    st.lists(_digit, min_size=1, max_size=6).map(''.join),
).map(lambda t: t[0] + t[1] + t[2])

_hex_int = st.tuples(
    st.sampled_from(['', '+', '-']),
    st.just('0x'),
    st.lists(_hex_digit, min_size=1, max_size=16).map(''.join),
).map(lambda t: t[0] + t[1] + t[2])

_oct_int = st.tuples(
    st.sampled_from(['', '+', '-']),
    st.just('0o'),
    st.lists(_oct_digit, min_size=1, max_size=16).map(''.join),
).map(lambda t: t[0] + t[1] + t[2])

_bin_int = st.tuples(
    st.sampled_from(['', '+', '-']),
    st.just('0b'),
    st.lists(_bin_digit, min_size=1, max_size=16).map(''.join),
).map(lambda t: t[0] + t[1] + t[2])

_integer = st.one_of(_dec_int, _dec_leading_zero, _hex_int, _oct_int, _bin_int)

_exp_part = st.tuples(
    st.sampled_from(['e', 'E']),
    st.sampled_from(['', '+', '-']),
    st.lists(_digit, min_size=1, max_size=4).map(''.join),
).map(lambda t: t[0] + t[1] + t[2])

_frac_part = st.tuples(
    st.just('.'),
    st.lists(_digit, min_size=0, max_size=10).map(''.join),
).map(lambda t: t[0] + t[1])

_float_normal = st.tuples(
    st.sampled_from(['', '+', '-']),
    st.lists(_digit, min_size=1, max_size=10).map(''.join),
    _frac_part,
    st.one_of(st.just(''), _exp_part),
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_float_no_lead = st.tuples(
    st.sampled_from(['', '+', '-']),
    _frac_part,
    st.one_of(st.just(''), _exp_part),
).map(lambda t: t[0] + t[1] + t[2])

_float_no_frac = st.tuples(
    st.sampled_from(['', '+', '-']),
    st.lists(_digit, min_size=1, max_size=10).map(''.join),
    _exp_part,
).map(lambda t: t[0] + t[1] + t[2])

_float_big_exp = st.tuples(
    st.sampled_from(['', '+', '-']),
    st.lists(_digit, min_size=1, max_size=6).map(''.join),
    st.just('.'),
    st.lists(_digit, min_size=0, max_size=6).map(''.join),
    st.sampled_from(['e', 'E']),
    st.sampled_from(['', '+', '-']),
    st.sampled_from(['309', '400', '999', '1000', '2147483648']),
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])

_float_special = st.sampled_from(
    ['inf', '+inf', '-inf', 'nan', '+nan', '-nan']
)

_floating = st.one_of(
    _float_normal, _float_no_lead, _float_no_frac, _float_big_exp,
    _float_special,
)

# ---------------------------------------------------------------------------
# Booleans and date-times
# ---------------------------------------------------------------------------

_boolean = st.sampled_from(['true', 'false'])

_two = st.tuples(_digit, _digit).map(lambda t: t[0] + t[1])
_four = st.tuples(*([_digit] * 4)).map(lambda t: ''.join(t))

_full_date = st.tuples(
    _four, st.just('-'), _two, st.just('-'), _two
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])

_partial_time = st.tuples(
    _two, st.just(':'), _two, st.just(':'), _two,
    st.one_of(st.just(''), st.tuples(st.just('.'), st.lists(_digit, min_size=1, max_size=6).map(''.join)).map(lambda t: t[0] + t[1])),
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5])

_offset = st.one_of(
    st.just('Z'),
    st.tuples(
        st.sampled_from(['+', '-']), _two, st.just(':'), _two
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
)

_delim = st.sampled_from(['T', 't', ' '])

_offset_date_time = st.tuples(
    _full_date, _delim, _partial_time, _offset
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_local_date_time = st.tuples(
    _full_date, _delim, _partial_time
).map(lambda t: t[0] + t[1] + t[2])

_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(
    _offset_date_time, _local_date_time, _local_date, _local_time
)

# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

_unquoted_key = st.text(
    alphabet=st.sampled_from(
        'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_'
    ),
    min_size=1,
    max_size=10,
)

_quoted_key = st.one_of(_basic_string, _literal_string)

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map('.'.join)

_key = st.one_of(_simple_key, _dotted_key)

# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# ---------------------------------------------------------------------------

def _value_strategy(depth):
    if depth <= 0:
        return st.one_of(
            _string, _integer, _floating, _boolean, _date_time
        )
    scalar = st.one_of(
        _string, _integer, _floating, _boolean, _date_time
    )
    array = _array_strategy(depth - 1)
    inline = _inline_table_strategy(depth - 1)
    return st.one_of(scalar, array, inline)


def _array_strategy(depth):
    if depth <= 0:
        elem = st.one_of(_string, _integer, _floating, _boolean, _date_time)
    else:
        elem = _value_strategy(depth - 1)
    ws = st.sampled_from(['', ' ', '\t', '\n', ' \n ', '\n#c\n'])
    elems = st.lists(
        st.tuples(ws, elem, ws), max_size=5
    ).map(lambda xs: ','.join(a + b + c for (a, b, c) in xs))
    return st.tuples(
        st.just('['),
        st.one_of(st.just(''), elems),
        st.one_of(st.just(''), st.just(',')),
        st.just(']'),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3])


def _inline_table_strategy(depth):
    if depth <= 0:
        val = st.one_of(_string, _integer, _floating, _boolean, _date_time)
    else:
        val = _value_strategy(depth - 1)
    pair = st.tuples(_key, st.just(' = '), val).map(
        lambda t: t[0] + t[1] + t[2]
    )
    body = st.lists(pair, max_size=4).map(', '.join)
    return st.tuples(
        st.just('{'),
        body,
        st.one_of(st.just(''), st.just(',')),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3])


_value = st.recursive(
    st.one_of(_string, _integer, _floating, _boolean, _date_time),
    lambda children: st.one_of(
        st.tuples(
            st.just('['),
            st.lists(children, max_size=5).map(
                lambda xs: ', '.join(xs)
            ),
            st.one_of(st.just(''), st.just(',')),
            st.just(']'),
        ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
        st.tuples(
            st.just('{'),
            st.lists(
                st.tuples(_key, st.just(' = '), children).map(
                    lambda t: t[0] + t[1] + t[2]
                ),
                max_size=4,
            ).map(', '.join),
            st.one_of(st.just(''), st.just(',')),
            st.just('}'),
        ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    ),
    max_leaves=40,
)

# ---------------------------------------------------------------------------
# Deep nesting stress: arrays nested 1500-2048 deep
# ---------------------------------------------------------------------------

_deep_depth = st.integers(min_value=1500, max_value=2048)


def _deep_array(depth):
    inner = st.one_of(_string, _integer, _boolean)
    return st.tuples(
        st.just('[' * depth),
        inner,
        st.just(']' * depth),
    ).map(lambda t: t[0] + t[1] + t[2])


_deep_nested = _deep_depth.flatmap(_deep_array)

_deep_inline = _deep_depth.filter(lambda d: d <= 1800).flatmap(
    lambda d: st.tuples(
        st.just('{a = ' * d),
        st.one_of(_string, _integer),
        st.just('}' * d),
    ).map(lambda t: t[0] + t[1] + t[2])
)

# ---------------------------------------------------------------------------
# Document structure
# ---------------------------------------------------------------------------

_comment = st.tuples(
    st.just('#'),
    st.lists(
        st.characters(
            blacklist_categories=(), blacklist_characters='\n'
        ).filter(lambda c: c != '\x00'),
        max_size=20,
    ).map(''.join),
).map(lambda t: t[0] + t[1])

_nl = st.sampled_from(['\n', '\r\n', '\n\n', '\r\n\r\n'])

_key_value_line = st.tuples(
    _key, st.just(' = '), _value, st.one_of(st.just(''), _comment)
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_standard_table = st.tuples(
    st.just('['), _key, st.just(']'), st.one_of(st.just(''), _comment)
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_array_table = st.tuples(
    st.just('[['), _key, st.just(']]'), st.one_of(st.just(''), _comment)
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_line = st.one_of(_key_value_line, _standard_table, _array_table, _comment,
                  st.just(''))

_document = st.lists(_line, max_size=8).map(lambda ls: '\n'.join(ls))

# ---------------------------------------------------------------------------
# Malformed / near-valid inputs
# ---------------------------------------------------------------------------

_malformed = st.one_of(
    st.tuples(st.just('a = "'), st.text(max_size=5)).map(lambda t: t[0] + t[1]),
    st.tuples(st.just("a = '"), st.text(max_size=5)).map(lambda t: t[0] + t[1]),
    st.just('a = """unterminated'),
    st.just("a = '''unterminated"),
    st.just('[t'),
    st.just('[[t]'),
    st.just('a = [1, 2'),
    st.just('a = {b = 1'),
    st.just('[[t]]]'),
    st.just('a = ]'),
    st.just('a = [1,,2]'),
    st.just('a = {b = 1,, c = 2}'),
    st.just('a == 1'),
    st.just('a = = 1'),
    st.just('a = 1 b = 2'),
    st.just('='),
    st.just('a'),
    st.just('a = '),
    st.just('a = \n'),
    st.just('[]'),
    st.just('[[]]'),
    st.just('a = "\\q"'),
    st.just('a = "\\u12"'),
    st.just('ключ = 1'),
    st.just('a = "x" y'),
    st.just('a = 1\na = 2'),
    st.just('[t]\n[t]'),
    st.just('[[a]]\n[a]'),
    st.just('a = {b = 1,\nc = 2}'),
)

# ---------------------------------------------------------------------------
# Edge-case specific documents
# ---------------------------------------------------------------------------

_edge_documents = st.one_of(
    st.just(''),
    st.just('\n'),
    st.just('# only a comment'),
    st.just('# c1\n# c2\n'),
    st.just('a = []'),
    st.just('a = {}'),
    st.just('[t]'),
    st.just('[[a]]'),
    st.just('a = [[]]'),
    st.just('a = {b = {}}'),
    st.just('"" = 1'),
    st.just('a = 007'),
    st.just('a = 1.'),
    st.just('a = .5'),
    st.just('a = 1e309'),
    st.just('a = -1e309'),
    st.just('a = 99999999999999999999999999999999999999'),
    st.just('a = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF'),
    st.just('a = 1_000_000'),
    st.just('a = inf'),
    st.just('a = nan'),
    st.just('a = -inf'),
    st.just('a = 1979-02-30'),
    st.just('a = 9999-99-99'),
    st.just('a = "\\u0000"'),
    st.just('a = "\\u00e9"'),
    st.just('a = "\\U0001F600"'),
    st.just('a = "caf\u00e9"'),
    st.just('a = "tab\there"'),
    st.just('a = "raw\x01ctrl"'),
    st.just('# comment with \x01 control'),
    st.just('a = 1\r\nb = 2\r\n'),
    st.just('\ta = 1\n'),
    st.just('a' * 10000 + ' = 1'),
    st.just('[a.b]\nx = 1\n[a]\ny = 2'),
    st.just('a.b.c = 1'),
    st.just('"a b".c = 1'),
    st.just('a = """line1\nline2"""'),
    st.just("a = '''line1\nline2'''"),
    st.just('a = 1'),
)

# ---------------------------------------------------------------------------
# UTF-8 / unicode decoding stress (targets toml_utf8_to_ucs, toml_rtots,
# toml_rtod_ex, norm_lit_str and other low-coverage functions)
# ---------------------------------------------------------------------------

# Valid multi-byte UTF-8 sequences embedded in strings and bare text.
# These exercise the UTF-8 decoder across 1/2/3/4-byte boundaries.
_utf8_chars = st.sampled_from([
    'é', 'ñ', 'ü', 'ß', 'Ω', 'π', 'Ж', 'д', '中', '文', '日', '本',
    'あ', 'ア', '한', '국', '😀', '🚀', '🎉', '\u07ff', '\u0800',
    '\uFFFF', '\U00010000', '\U0010FFFF',
])

# Raw (unescaped) UTF-8 inside strings.
_utf8_string = st.tuples(
    st.just('"'),
    st.lists(st.one_of(_utf8_chars, _basic_atom), max_size=10).map(''.join),
    st.just('"'),
).map(''.join)

_utf8_literal_string = st.tuples(
    st.just("'"),
    st.lists(st.one_of(_utf8_chars, _literal_raw), max_size=10).map(''.join),
    st.just("'"),
).map(''.join)

_utf8_ml_string = st.tuples(
    st.just('"""'),
    st.lists(st.one_of(_utf8_chars, _ml_basic_atom), max_size=10).map(''.join),
    st.just('"""'),
).map(''.join)

# Unicode escapes at every boundary, including surrogate-range and
# out-of-range code points (parser must reject the latter).
_esc_boundary = st.sampled_from([
    'u0000', 'u007f', 'u0080', 'u07ff', 'u0800', 'ud7ff', 'ud800',
    'udbff', 'udc00', 'udfff', 'ue000', 'uffff',
    'U00000000', 'U0000007f', 'U00000080', 'U000007ff', 'U00000800',
    'U0000d7ff', 'U0000d800', 'U0000dfff', 'U0000e000', 'U0000ffff',
    'U00010000', 'U0010ffff', 'U00110000', 'Uffffffff',
]).map(lambda e: '\\' + e)

_utf8_esc_string = st.tuples(
    st.just('"'),
    st.lists(st.one_of(_esc_boundary, _utf8_chars, _basic_raw),
             max_size=8).map(''.join),
    st.just('"'),
).map(''.join)

# Bare keys with unicode (invalid) and quoted keys with unicode (valid).
_utf8_key = st.tuples(
    st.just('"'),
    st.lists(_utf8_chars, min_size=1, max_size=6).map(''.join),
    st.just('"'),
).map(''.join)

_utf8_kv = st.tuples(
    _utf8_key, st.just(' = '), _utf8_string
).map(lambda t: t[0] + t[1] + t[2])

# Date/time with unicode escapes nearby, to hit toml_rtots paths.
_rtots_probe = st.sampled_from([
    'a = 1979-05-27T07:32:00Z',
    'a = 1979-05-27T00:32:00-07:00',
    'a = 1979-05-27T00:32:00.999999-07:00',
    'a = 1979-05-27 07:32:00Z',
    'a = 1979-05-27t07:32:00z',
    'a = 1979-05-27',
    'a = 07:32:00',
    'a = 07:32:00.999999',
    'a = 00:00:00',
    'a = 23:59:60',
    'a = 1979-05-27T07:32:00',
    'a = 1979-05-27T07:32:00+00:00',
    'a = 1979-05-27T07:32:00.1Z',
    'a = 1979-05-27T07:32:00.123456789Z',
    'a = 0000-00-00',
    'a = 1979-05-27T24:00:00Z',
    'a = 1979-05-27T07:60:00Z',
    'a = 1979-05-27T07:32:61Z',
])

# Float parsing edge cases targeting toml_rtod_ex (underscores, huge exps).
_rtod_probe = st.sampled_from([
    'a = 1_000.000_1',
    'a = 1e1_0',
    'a = 1.0e1_0',
    'a = 3.141_592',
    'a = 0.0',
    'a = -0.0',
    'a = +0.0',
    'a = 1e-999',
    'a = 1e999',
    'a = 1.7976931348623157e308',
    'a = 1.8e308',
    'a = 4.9e-324',
    'a = 5e-324',
    'a = 1e-400',
    'a = 0e0',
    'a = 00.0',
    'a = 1_0.0_1e1_0',
    'a = .0e0',
    'a = 1.e1',
    'a = 1__0',
    'a = 1_.0',
    'a = 1._0',
    'a = _1.0',
    'a = 1.0_',
    'a = 1e_1',
    'a = 1e1_',
])

# Literal-string normalization probes (norm_lit_str): control chars,
# tabs, CRLF within multi-line literal strings.
_norm_lit_probe = st.sampled_from([
    "a = '''\r\nfoo'''",
    "a = '''\nfoo'''",
    "a = '''foo\r\nbar'''",
    "a = '''foo\rbar'''",
    "a = '''\r\n'''",
    "a = '''\t'''",
    "a = '''a\tb'''",
    "a = '''a\x01b'''",
    "a = '''\\'''",
    "a = '''a''b'''",
    "a = '''a'''b'''",
    "a = '''\r\n\r\n'''",
    "a = '''\n\n'''",
    "a = ''''''",
    "a = ''' ''''",
    "a = '''a''' '''",
    'a = """\r\nfoo"""',
    'a = """a\r\nb"""',
    'a = """a\\\r\nb"""',
    'a = """a\\\nb"""',
    'a = """\\\n"""',
    'a = """\\"""',
    'a = """a""""b"""',
    'a = """"""',
    'a = """ """"',
    'a = """a""" """',
])

# Raw byte sequences that may or may not be valid UTF-8, fed as Python str
# of high code points to exercise the decoder's handling of boundary bytes.
_utf8_stress_doc = st.one_of(
    st.just('a = "' + '\u0080' + '"'),
    st.just('a = "' + '\u07ff' + '"'),
    st.just('a = "' + '\u0800' + '"'),
    st.just('a = "' + '\uffff' + '"'),
    st.just('a = "' + '\U00010000' + '"'),
    st.just('a = "' + '\U0010ffff' + '"'),
    st.just('"' + '\u00e9' + '" = 1'),
    st.just('#' + '\u00e9' + '\n'),
    st.just('a = "\\u00e9\\u00e9\\u00e9"'),
    st.just('a = "\\U0001F600\\U0001F601"'),
)

_utf8_documents = st.one_of(
    _utf8_string.map(lambda s: 'a = ' + s),
    _utf8_literal_string.map(lambda s: 'a = ' + s),
    _utf8_ml_string.map(lambda s: 'a = ' + s),
    _utf8_esc_string.map(lambda s: 'a = ' + s),
    _utf8_kv,
    _rtots_probe,
    _rtod_probe,
    _norm_lit_probe,
    _utf8_stress_doc,
)

# ---------------------------------------------------------------------------
# Low-coverage function targeting (toml_utf8_to_ucs, toml_ucs_to_utf8,
# norm_lit_str, toml_rtos)
# ---------------------------------------------------------------------------

# Directly exercise toml_utf8_to_ucs / toml_ucs_to_utf8 round-trips by
# placing raw multi-byte UTF-8 at every UTF-8 length boundary in strings,
# bare positions, comments, and keys. Use full-width and 4-byte chars at
# sequence boundaries and mixed with ASCII.
_utf8_boundary_chars = st.sampled_from([
    '\u0001', '\u007f', '\u0080', '\u07ff', '\u0800', '\uffff',
    '\U00010000', '\U0010ffff', '\u00e9', '\u4e2d', '\U0001F600',
])

_utf8_seq = st.lists(_utf8_boundary_chars, min_size=1, max_size=8).map(
    ''.join
)

_utf8_roundtrip_doc = st.one_of(
    st.tuples(st.just('a = "'), _utf8_seq, st.just('"')).map(
        lambda t: t[0] + t[1] + t[2]),
    st.tuples(st.just("a = '"), _utf8_seq, st.just("'")).map(
        lambda t: t[0] + t[1] + t[2]),
    st.tuples(st.just('a = """'), _utf8_seq, st.just('"""')).map(
        lambda t: t[0] + t[1] + t[2]),
    st.tuples(st.just("a = '''"), _utf8_seq, st.just("'''")).map(
        lambda t: t[0] + t[1] + t[2]),
    st.tuples(st.just('"'), _utf8_seq, st.just('" = 1')).map(
        lambda t: t[0] + t[1] + t[2]),
    st.tuples(st.just('#'), _utf8_seq, st.just('\n')).map(
        lambda t: t[0] + t[1] + t[2]),
    st.tuples(st.just('['), _utf8_seq, st.just(']')).map(
        lambda t: t[0] + t[1] + t[2]),
)

# norm_lit_str: focus on multi-line literal strings with CRLF, tabs,
# control chars, and backslash sequences at the start and end.
_norm_lit_chars = st.sampled_from([
    '\r', '\n', '\r\n', '\t', '\x01', ' ', 'a', '\\', "'", '\u00e9',
])
_norm_lit_body = st.lists(_norm_lit_chars, min_size=0, max_size=10).map(
    ''.join
)
_norm_lit_targeted = st.tuples(
    st.just("a = '''"),
    _norm_lit_body,
    st.just("'''"),
).map(lambda t: t[0] + t[1] + t[2])

# toml_rtos: date/time parsing. Produce many varied date/time strings,
# including ones embedded in arrays and with offsets, to drive the
# date/time path deeply.
_rtos_date = st.tuples(
    st.sampled_from(['0000', '0001', '0999', '1979', '2000', '9999']),
    st.just('-'),
    st.sampled_from(['00', '01', '02', '05', '12', '13', '30', '31', '99']),
    st.just('-'),
    st.sampled_from(['00', '01', '05', '27', '28', '29', '30', '31', '99']),
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])

_rtos_time = st.tuples(
    st.sampled_from(['00', '01', '07', '12', '23', '24', '99']),
    st.just(':'),
    st.sampled_from(['00', '01', '30', '32', '59', '60', '99']),
    st.just(':'),
    st.sampled_from(['00', '01', '30', '59', '60', '61', '99']),
    st.one_of(
        st.just(''),
        st.tuples(st.just('.'), st.lists(_digit, min_size=1, max_size=9).map(''.join)).map(lambda t: t[0] + t[1]),
    ),
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5])

_rtos_offset = st.one_of(
    st.just('Z'),
    st.just('z'),
    st.tuples(
        st.sampled_from(['+', '-']),
        st.sampled_from(['00', '05', '12', '23', '99']),
        st.just(':'),
        st.sampled_from(['00', '30', '59', '99']),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
)

_rtos_datetime = st.one_of(
    _rtos_date,
    _rtos_time,
    st.tuples(_rtos_date, st.sampled_from(['T', 't', ' ']), _rtos_time).map(
        lambda t: t[0] + t[1] + t[2]),
    st.tuples(_rtos_date, st.sampled_from(['T', 't', ' ']), _rtos_time,
              _rtos_offset).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(_rtos_time, _rtos_offset).map(lambda t: t[0] + t[1]),
)

_rtos_doc = st.tuples(
    st.just('a = '), _rtos_datetime
).map(lambda t: t[0] + t[1])

_rtos_array_doc = st.tuples(
    st.just('a = ['),
    st.lists(_rtos_datetime, min_size=1, max_size=4).map(', '.join),
    st.just(']'),
).map(lambda t: t[0] + t[1] + t[2])

# ---------------------------------------------------------------------------
# Final strategy
# ---------------------------------------------------------------------------

strategy =