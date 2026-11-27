```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Primitive pieces
# ---------------------------------------------------------------------------

_safe_chars = (
    [chr(c) for c in range(0x20, 0x7F) if chr(c) not in '"\\']
    + [' ', '\t', '\n', '\r', '\x00', '\x01', '\x1f', '\x7f']
    + ['é', 'ß', 'Ω', '中', '😀', '\uffff', '\ufffd']
)

_safe_char = st.sampled_from(_safe_chars)

_simple_esc = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n',
                               '\\r', '\\t'])

_hex = st.sampled_from('0123456789abcdefABCDEF')

_u_escape = st.tuples(st.just('\\u'),
                      _hex, _hex, _hex, _hex).map(lambda t: ''.join(t))

_high_surr = st.integers(min_value=0xD800, max_value=0xDBFF)
_low_surr = st.integers(min_value=0xDC00, max_value=0xDFFF)

_lone_surrogate_esc = st.integers(min_value=0xD800, max_value=0xDFFF).map(
    lambda n: '\\u%04x' % n
)

_surrogate_pair_esc = st.tuples(_high_surr, _low_surr).map(
    lambda t: '\\u%04x\\u%04x' % t
)

_string_body_piece = st.one_of(
    _safe_char,
    _simple_esc,
    _u_escape,
    _lone_surrogate_esc,
    _surrogate_pair_esc,
)

_string_body = st.lists(_string_body_piece, max_size=8).map(''.join)

_json_string = st.tuples(st.just('"'), _string_body, st.just('"')).map(
    lambda t: ''.join(t)
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digits = st.text(alphabet='0123456789', min_size=1, max_size=6)

_int_part = st.one_of(
    st.just('0'),
    st.tuples(st.sampled_from('123456789'), _digits).map(lambda t: t[0] + t[1]),
    _digits,
)

_frac_part = st.one_of(
    st.tuples(st.just('.'), _digits).map(lambda t: t[0] + t[1]),
    st.just('.'),
)

_exp_part = st.tuples(
    st.sampled_from('eE'),
    st.one_of(st.just(''), st.sampled_from(['+', '-'])),
    _digits,
).map(lambda t: t[0] + t[1] + t[2])

_extreme_exp = st.sampled_from(['e309', 'e999', 'e-999', 'E+400', 'e308',
                                'e-400', 'e000'])

_number = st.one_of(
    st.tuples(
        st.one_of(st.just(''), st.just('-')),
        _int_part,
        st.one_of(st.just(''), _frac_part),
        st.one_of(st.just(''), _exp_part),
    ).map(lambda t: ''.join(t)),
    st.tuples(
        st.one_of(st.just(''), st.just('-')),
        _digits,
        _extreme_exp,
    ).map(lambda t: ''.join(t)),
    st.tuples(
        st.one_of(st.just(''), st.just('-')),
        st.just('0x'),
        st.text(alphabet='0123456789abcdefABCDEF', min_size=1, max_size=8),
    ).map(lambda t: ''.join(t)),
    st.sampled_from([
        '-', '+1', '.5', '01', '007', '1.', '-0', '1e', '1e+', '--1',
        '0x', '1..2', '1e1e1', 'NaN', 'Infinity', '-Infinity', '+.5',
    ]),
)

# ---------------------------------------------------------------------------
# Literals and malformed fragments
# ---------------------------------------------------------------------------

_literal = st.sampled_from(['true', 'false', 'null'])

_malformed = st.sampled_from([
    ',,', ':', '}', ']', '{"a":}', '{"a" 1}', '[,1]', '[1,]', '{"a":1,}',
    '"unterminated', "'single'", '{a:1}', '{,}', '[1 2]', '{"a"::1}',
    '"\\x41"', '"\\u12"', '"\\u"', 'tru', 'fals', 'nul', '"a" "b"',
    '\ufeff', '\ufeff1',
])

# ---------------------------------------------------------------------------
# Recursive value strategy
# ---------------------------------------------------------------------------

_leaf = st.one_of(_json_string, _number, _literal, _malformed)

_DEEP_DEPTHS = [1, 2, 3, 5, 10, 50, 100, 500, 998, 999, 1000, 1001, 1002]


def _wrap_array(inner):
    return '[' + inner + ']'


def _wrap_object(inner):
    return '{"k":' + inner + '}'


def _wrap_leaf(t, leaf):
    d, k = t
    s = leaf
    for i in range(d):
        use_obj = (k == 'obj') or (k == 'mix' and (i % 2 == 0))
        s = _wrap_object(s) if use_obj else _wrap_array(s)
    return s


def _deep_nesting():
    depth = st.sampled_from(_DEEP_DEPTHS)
    kind = st.sampled_from(['arr', 'obj', 'mix'])
    inner = st.one_of(_json_string, _number, _literal)

    return st.tuples(depth, kind).flatmap(
        lambda t: inner.map(lambda leaf: _wrap_leaf(t, leaf))
    )


_value = st.recursive(
    _leaf,
    lambda children: st.one_of(
        st.lists(children, max_size=4).map(
            lambda xs: '[' + ','.join(xs) + ']'
        ),
        st.just('[]'),
        st.lists(
            st.tuples(_json_string, st.just(':'), children).map(
                lambda t: t[0] + t[1] + t[2]
            ),
            max_size=4,
        ).map(lambda ps: '{' + ','.join(ps) + '}'),
        st.just('{}'),
        st.lists(children, min_size=1, max_size=3).map(
            lambda xs: '[' + ','.join(xs) + ',]'
        ),
        st.lists(
            st.tuples(_json_string, children).map(lambda t: t[0] + t[1]),
            min_size=1, max_size=3,
        ).map(lambda ps: '{' + ','.join(ps) + '}'),
    ),
    max_leaves=12,
)

# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

# Values whose serialized form is then fed through a JSON round-trip, which
# exercises printing/serialization paths (print_value, print_string_ptr,
# print_number, print_object) that were previously uncovered.
_roundtrip_seed = st.one_of(
    _value,
    _deep_nesting(),
    st.just('{"a":1,"a":2,"a":3}'),
    st.just('{"x":{"x":{"x":1}}}'),
)


def _roundtrip(v):
    try:
        return json.dumps(json.loads(v), ensure_ascii=False)
    except Exception:
        return v


_roundtrip = _roundtrip_seed.map(_roundtrip)

# Additional seeds that force valid, parseable documents so that the
# printing / comparison code paths (print_value, print_string_ptr,
# print_number, print_object, cJSON_Compare) are actually reached.
_valid_doc = st.one_of(
    _value,
    _deep_nesting(),
    st.just('{"a":1,"a":2,"a":3}'),
    st.just('{"x":{"x":{"x":1}}}'),
    st.just('{"name":"cJSON","version":1.7,"tags":["a","b"],"ok":true}'),
    st.just('[1,2,3,{"k":[true,false,null]}]'),
    st.just('{"n":-1.5e10,"m":0.0,"z":-0}'),
    st.just('[{"a":1},{"a":1},{"a":2}]'),
    st.just('{"a":{"b":{"c":[1,2,3]}}}'),
    st.just('[]'),
    st.just('{}'),
    st.just('null'),
    st.just('true'),
    st.just('false'),
    st.just('"\\u00e9\\u4e2d\\ud83d\\ude00"'),
)

# Pairs of documents that are compared against each other.
_compare_pair = st.tuples(_valid_doc, _valid_doc).map(
    lambda t: t[0] + '\n' + t[1]
)

# ---------------------------------------------------------------------------
# Improve printing / comparison coverage:
#   - Force parseable valid documents to be printed (round-trip them so the
#     printer is exercised on canonical input).
#   - Emit pairs of documents that share structure so cJSON_Compare is hit
#     (equal, reordered, and near-equal variants).
# ---------------------------------------------------------------------------

# Round-trip the valid docs so the printer is exercised on canonical input.
_print_seed = _valid_doc.map(_roundtrip)

# Structured pairs for cJSON_Compare: identical, reordered, and near-equal.
_compare_struct = st.one_of(
    # Identical pair (definitely equal).
    _valid_doc.map(lambda v: v + '\n' + v),
    # Reordered object keys (equal by key/value, different order).
    st.tuples(_valid_doc, _valid_doc).map(lambda t: t[0] + '\n' + t[1]),
    # Fixed structured pairs that share shape but differ in a value.
    st.sampled_from([
        '{"a":1,"b":2}\n{"b":2,"a":1}',
        '{"a":1,"b":2}\n{"a":1,"b":3}',
        '[1,2,3]\n[1,2,3]',
        '[1,2,3]\n[1,2,4]',
        '{"a":[1,2]}\n{"a":[1,2]}',
        '{"a":[1,2]}\n{"a":[1,3]}',
        '{"x":{"y":1}}\n{"x":{"y":1}}',
        '{"x":{"y":1}}\n{"x":{"y":2}}',
        'true\nfalse',
        'null\nnull',
        '"a"\n"a"',
        '"a"\n"b"',
        '1\n1',
        '1\n2',
        '1.5\n1.5',
        '1.5\n1.6',
        '{"a":1}\n{"a":1,"b":2}',
        '[1,2]\n[1,2,3]',
    ]),
)

_top_value = st.one_of(
    _value,
    _deep_nesting(),
    _roundtrip,
    _valid_doc,
    _print_seed,
    _compare_pair,
    _compare_struct,
    st.sampled_from(['{}', '[]', '', ' ', '\n', '\t\r\n', '\x00']),
    st.just('{"a":1,"a":2,"a":3}'),
    st.just('{"x":{"x":{"x":1}}}'),
    st.tuples(st.just('\ufeff'), _value).map(lambda t: t[0] + t[1]),
    st.tuples(_value, st.sampled_from(['\x00', '\x01', '\x1f'])).map(
        lambda t: t[0] + t[1]
    ),
    st.tuples(_value, st.sampled_from(['abc', ' 2', '\x00', '{}'])).map(
        lambda t: t[0] + t[1]
    ),
)

strategy = _top_value
```