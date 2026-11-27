Here is the current Hypothesis strategy:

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
# Targeted coverage documents
# ---------------------------------------------------------------------------

_booleans = st.sampled_from(['true', 'false'])

_oct_ints = st.tuples(
    st.just('0o'),
    st.lists(_oct_digit, min_size=1, max_size=12).map(''.join),
    st.one_of(st.just(''), st.just(' ')),
).map(lambda t: t[0] + t[1] + t[2])

_offsets = st.one_of(
    st.just('Z'),
    st.just('z'),
    st.tuples(
        st.sampled_from(['+', '-']), _two, st.just(':'), _two
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(
        st.sampled_from(['+', '-']), _two
    ).map(lambda t: t[0] + t[1]),
)

_times = st.one_of(
    st.tuples(_two, st.just(':'), _two, st.just(':'), _two).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
    st.tuples(_two, st.just(':'), _two, st.just(':'), _two,
              st.just('.'), st.lists(_digit, min_size=1, max_size=9).map(''.join)).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6]),
    st.tuples(_two, st.just(':'), _two).map(lambda t: t[0] + t[1] + t[2]),
)

_dates = st.one_of(
    _full_date,
    st.tuples(_four, st.just('-'), _two).map(lambda t: t[0] + t[1] + t[2]),
    _two.map(lambda s: '19' + s + '-02-30'),
)

_delims = st.sampled_from(['T', 't', ' '])

_odt = st.tuples(
    _dates, _delims, _times, _offsets
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_ldt = st.tuples(
    _dates, _delims, _times
).map(lambda t: t[0] + t[1] + t[2])

_lt = _times

_coverage_values = st.one_of(
    _boolean,
    _oct_ints,
    _bin_int,
    _odt,
    _ldt,
    _lt,
)

_coverage_docs = st.lists(
    st.tuples(
        st.just('k'),
        st.lists(_digit, max_size=6).map(''.join),
        st.just(' = '),
        _coverage_values,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    min_size=1,
    max_size=6,
).map('\n'.join)

# Dedicated OCT_INT / LOCAL_TIME documents to close the coverage gap.
_gap_docs = st.one_of(
    st.tuples(
        st.just('o = '),
        st.sampled_from(['', '+', '-']),
        st.just('0o'),
        st.lists(_oct_digit, min_size=1, max_size=16).map(''.join),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(
        st.just('o = 0o'),
        st.lists(_oct_digit, min_size=1, max_size=16).map(''.join),
        st.just('\nlt = '),
        _times,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(
        st.just('lt = '), _times,
    ).map(lambda t: t[0] + t[1]),
    st.tuples(
        st.just('dt = '), _full_date, _delims, _times
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(
        st.just('dt = '), _dates, _delims, _times
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(
        st.just('b = '),
        st.sampled_from(['', '+', '-']),
        st.just('0b'),
        st.lists(_bin_digit, min_size=1, max_size=16).map(''.join),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(
        st.just('b = 0b'),
        st.lists(_bin_digit, min_size=1, max_size=16).map(''.join),
        st.just('\ndt = '),
        _full_date, _delims, _times,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5]),
)

# Divergence-focused documents
_divergence_docs = st.one_of(
    st.just('d = 1979-02-30'),
    st.just('d = 1979-02-29'),
    st.just('d = 2021-02-29'),
    st.just('d = 2020-02-29'),
    st.just('d = 9999-99-99'),
    st.just('d = 0000-00-00'),
    st.just('t = 25:61:61'),
    st.just('t = 23:59:60'),
    st.just('dt = 1979-02-30T00:00:00Z'),
    st.just('dt = 2020-02-29T23:59:59+00:00'),
    st.just('dt = 2020-02-29T23:59:59-23:59'),
    st.just('# comment with \x01 control'),
    st.just('# comment with \x00'),
    st.just('# comment with \r control'),
    st.just('a = "\\u00e9"'),
    st.just('a = "\\uD800"'),
    st.just('a = "\\uDFFF"'),
    st.just('a = "\\U00110000"'),
    st.just('a = "\\UFFFFFFFF"'),
    st.just('a = "\\u0000"'),
    st.just('a = "\\u007f"'),
    st.just('a = "\\t\\n\\r\\\\\\""'),
    st.just('a = "\\x41"'),
    st.just('a = "\\e"'),
    st.just('a = "\\ "'),
)

# ---------------------------------------------------------------------------
# Final strategy
# ---------------------------------------------------------------------------

strategy = st.one_of(
    _document,
    _edge_documents,
    _malformed,
    _coverage_docs,
    _gap_docs,
    _divergence_docs,
    _deep_nested.map(lambda s: 'a = ' + s),
    _deep_inline.map(lambda s: 'a = ' + s),
    _line,
    _value,
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 237,
    "reject": 111,
    "skip": 2
  },
  "acceptance_rate": 0.681,
  "max_nesting_depth": 1991,
  "productions_accepted": [
    "BASIC_STRING",
    "BIN_INT",
    "COMMENT",
    "DEC_INT",
    "FLOAT",
    "HEX_INT",
    "INF",
    "LITERAL_STRING",
    "LOCAL_DATE",
    "LOCAL_DATE_TIME",
    "LOCAL_TIME",
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "NAN",
    "NL",
    "OCT_INT",
    "OFFSET_DATE_TIME",
    "UNQUOTED_KEY",
    "array_",
    "array_table",
    "array_values",
    "comment",
    "comment_or_nl",
    "date_time",
    "document",
    "dotted_key",
    "expression",
    "floating_point",
    "inline_table",
    "inline_table_keyvals",
    "inline_table_keyvals_non_empty",
    "integer",
    "key",
    "key_value",
    "nl_or_comment",
    "quoted_key",
    "simple_key",
    "standard_table",
    "string",
    "table",
    "unquoted_key",
    "value"
  ],
  "productions_gap": [
    "bool_",
    "BOOLEAN"
  ],
  "cap_distance_mass": 0.118,
  "novelty": 49,
  "divergences": 144,
  "divergence_examples": [
    "b'dt = 0000-00-00T00:00:00'",
    "b'dt = 3016-01-52t00:41:96'",
    "b'dt = 4000-00-00T00:00:00'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.