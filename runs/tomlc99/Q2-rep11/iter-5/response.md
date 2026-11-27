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
# NEW: structured, multi-line documents with tables and nested values to
# exercise cross-section logic (redefinition, ordering, dotted vs table
# interactions, super-table creation, array-of-tables appends).
# ---------------------------------------------------------------------------

_section_header = st.one_of(_standard_table, _array_table)

# A header followed by zero or more key/value lines and blank/comment lines.
_section_body_line = st.one_of(
    _key_value_line,
    _comment,
    st.just(''),
)

_section = st.tuples(
    _section_header,
    st.lists(_section_body_line, max_size=5).map(lambda ls: '\n'.join(ls)),
).map(lambda t: t[0] + '\n' + t[1])

# Root keys before any header.
_root_prefix = st.lists(
    st.one_of(_key_value_line, _comment, st.just('')), max_size=4
).map(lambda ls: '\n'.join(ls))

_structured_document = st.tuples(
    _root_prefix,
    st.lists(_section, max_size=4).map(lambda ss: '\n'.join(ss)),
).map(lambda t: (t[0] + '\n' + t[1]) if t[0] else t[1])

# ---------------------------------------------------------------------------
# NEW: near-valid mutations of otherwise-valid documents.  Start from a
# small valid doc and perturb one character, to hit error-recovery branches.
# ---------------------------------------------------------------------------

_seed_valid = st.one_of(
    st.just('a = 1\n'),
    st.just('[t]\nx = "y"\n'),
    st.just('a = [1, 2, 3]\n'),
    st.just('a = {b = 1, c = 2}\n'),
    st.just('[[t]]\nx = true\n'),
    st.just('a.b = "c"\n'),
    st.just('a = 1979-05-27T07:32:00Z\n'),
)

_perturb_chars = st.sampled_from(
    list('=[]{}",.\n\r\t #\\\'0123456789abcxyz-+_')
)

def _mutate_one(s):
    # Insert a stray character at a random-ish position derived from len.
    if not s:
        return s
    pos = len(s) // 2
    return s[:pos] + '\x00'[0:0] + s[pos:]

def _mutate(s):
    # Deterministic-ish single mutation: replace middle char with a
    # punctuation/whitespace char, or truncate.
    if not s:
        return s
    mid = len(s) // 2
    return s[:mid] + s[mid + 1:]

_mutated_document = st.tuples(
    _seed_valid, _perturb_chars
).map(lambda t: _mutate(t[0]) if len(t[0]) % 2 else t[0] + t[1])

# ---------------------------------------------------------------------------
# NEW: dotted-key / table interaction documents (common parser edge cases).
# ---------------------------------------------------------------------------

_dotted_interaction = st.one_of(
    st.just('a.b = 1\n[a]\nc = 2'),
    st.just('[a]\nb = 1\n[a.c]\nd = 2'),
    st.just('[a.b]\nx = 1\n[a]\ny = 2'),
    st.just('a.b.c = 1\na.b.d = 2'),
    st.just('[a.b.c]\nx = 1'),
    st.just('a = {b.c = 1}'),
    st.just('a = [{b = 1}, {b = 2}]'),
    st.just('[[a]]\nx = 1\n[[a]]\nx = 2'),
    st.just('[[a.b]]\nx = 1\n[a.b.c]\ny = 2'),
    st.just('[a]\n[a.b]\n[a.b.c]\n[a]'),
    st.just('"a.b" = 1\n[a]\nb = 2'),
    st.just('a = {b = {c = {d = 1}}}'),
    st.just('a = [[[[1]]]]'),
    st.just('a = [{x = [1, {y = 2}]}]'),
)

# ---------------------------------------------------------------------------
# NEW: whitespace / comment placement fuzz around tokens (valid grammar).
# ---------------------------------------------------------------------------

_ws = st.sampled_from(['', ' ', '\t', '  ', ' \t '])
_opt_comment = st.one_of(st.just(''), _comment)

_spaced_kv = st.tuples(
    _ws, _key, _ws, st.just('='), _ws, _value, _opt_comment
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])

_spaced_header = st.tuples(
    _ws,
    st.sampled_from(['[', '[[']),
    _ws,
    _key,
    _ws,
    st.sampled_from([']', ']]']),
    _opt_comment,
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])

_spaced_line = st.one_of(_spaced_kv, _spaced_header, _comment, st.just(''))

_spaced_document = st.lists(_spaced_line, max_size=6).map(
    lambda ls: '\n'.join(ls)
)

# ---------------------------------------------------------------------------
# NEW: token-level mutation fuzzer.  Generate a valid document, then apply
# one or more small textual mutations (insert/delete/replace/duplicate a
# token char, splice in a stray delimiter).  This targets error-recovery
# and validation branches that pure grammar generation rarely reaches.
# ---------------------------------------------------------------------------

_mut_insert = st.sampled_from(
    list('=[]{}",.\n\r\t #\\\'0123456789abcxyz-+_')
)
_mut_pos = st.integers(min_value=0, max_value=200)

def _apply_mutation(doc, kind, pos, ch):
    if not doc:
        return ch + doc
    p = pos % (len(doc) + 1)
    if kind == 0:       # insert
        return doc[:p] + ch + doc[p:]
    if kind == 1:       # delete
        if p >= len(doc):
            return doc[:-1] if doc else doc
        return doc[:p] + doc[p + 1:]
    if kind == 2:       # replace
        if p >= len(doc):
            return doc[:-1] + ch if doc else ch
        return doc[:p] + ch + doc[p + 1:]
    if kind == 3:       # duplicate a slice
        q = min(len(doc), p + 1 + (pos % 3))
        return doc[:q] + doc[p:q] + doc[q:]
    # truncate
    return doc[:p]

_mutation_kind = st.integers(min_value=0, max_value=4)

_token_mutation = st.tuples(
    _seed_valid,
    _mutation_kind,
    _mut_pos,
    _mut_insert,
).map(
    lambda t: _apply_mutation(t[0], t[1], t[2], t[3])
)

# A richer multi-mutation variant built on top of the structured doc.
_multi_mutation = st.tuples(
    _structured_document,
    st.lists(
        st.tuples(_mutation_kind, _mut_pos, _mut_insert), max_size=3
    ),
).map(
    lambda t: _fold(t[0], t[1])
)

def _fold(doc, mutations):
    out = doc
    for (k, p, c) in mutations:
        out = _apply_mutation(out, k, p, c)
    return out

# ---------------------------------------------------------------------------
# NEW: bracket/quote balance stress and stray-token sequences to exercise
# tokenizer and structural-validation error paths.
# ---------------------------------------------------------------------------

_stray_tokens = st.lists(
    st.sampled_from([
        '[', ']', '[[', ']]', '{', '}', '=', ',', '.', '"', "'",
        '"""', "'''", 'a', '1', ' ', '\n', '\t', '#', '\\', 'true',
        'false', 'inf', 'nan', '0x', '0o', '0b', ':', '-', '+',
    ]),
    max_size=20,
).map(''.join)

_balanced_brackets = st.tuples(
    st.lists(st.just('['), max_size=8).map(''.join),
    st.one_of(st.just(''), _value),
    st.lists(st.just(']'), max_size=8).map(''.join),
).map(lambda t: 'a = ' + t[0] + t[1] + t[2])

# ---------------------------------------------------------------------------
# NEW: multi-line table documents exercising redefinition / ordering and
# super-table creation, plus arrays-of-tables with nested sub-tables.  These
# target parser branches around table bookkeeping that single-line seeds and
# pure grammar generation tend to miss.
# ---------------------------------------------------------------------------

_table_sequence = st.tuples(
    st.lists(
        st.one_of(
            _standard_table,
            _array_table,
            _key_value_line,
            _comment,
            st.just(''),
        ),
        min_size=2,
        max_size=10,
    ).map(lambda ls: '\n'.join(ls)),
)

_redefinition_docs = st.one_of(
    st.just('[a]\nx = 1\n[a]\ny = 2'),
    st.just('[a.b]\nx = 1\n[a.b]\ny = 2'),
    st.just('[[a]]\nx = 1\n[a]\ny = 2'),
    st.just('[a]\nx = 1\n[[a]]\ny = 2'),
    st.just('[a.b.c]\nx = 1\n[a.b]\ny = 2'),
    st.just('[a]\nb = 1\n[a.b.c]\nd = 2\n[a.b]\ne = 3'),
    st.just('a = 1\n[a]\nb = 2'),
    st.just('[a]\nb = 1\n[a.b]\nc = 2\n[a.b.c]\nd = 3\n[a]\ne = 4'),
    st.just('[[a.b]]\nx = 1\n[[a.b]]\ny = 2\n[a.b.c]\nz = 3'),
    st.just('[[a]]\n[a.b]\nx = 1\n[[a]]\n[a.b]\ny = 2'),
    st.just('[a]\n[a]\n[a]'),
    st.just('[[a]]\n[[a]]\n[[a]]'),
    st.just('a = {}\n[a]\nb = 1'),
    st.just('a = []\n[[a]]\nb = 1'),
    st.just('a = [{}]\n[[a]]\nb = 1'),
)

# ---------------------------------------------------------------------------
# Final strategy
# ---------------------------------------------------------------------------

strategy = st.one_of(
    _document,
    _structured_document,
    _spaced_document,
    _dotted_interaction,
    _mutated_document,
    _token_mutation,
    _multi_mutation,
    _stray_tokens,
    _balanced_brackets,
    _edge_documents,
    _malformed,
    _deep_nested.map(lambda s: 'a = ' + s),
    _deep_inline.map(lambda s: 'a = ' + s),
    _line,
    _value,
    _table_sequence,
    _redefinition_docs,
)
```