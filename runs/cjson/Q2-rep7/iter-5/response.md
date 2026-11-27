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


def _deep_nesting():
    depth = st.sampled_from(_DEEP_DEPTHS)
    kind = st.sampled_from(['arr', 'obj', 'mix'])
    inner = st.one_of(_json_string, _number, _literal)

    def build(t):
        d, k = t
        s = None
        for i in range(d):
            use_obj = (k == 'obj') or (k == 'mix' and (i % 2 == 0))
            s = _wrap_object(s) if use_obj else _wrap_array(s)
        return s

    return st.tuples(depth, kind).flatmap(
        lambda t: inner.map(lambda leaf: _wrap_leaf(t, leaf))
    )


def _wrap_leaf(t, leaf):
    d, k = t
    s = leaf
    for i in range(d):
        use_obj = (k == 'obj') or (k == 'mix' and (i % 2 == 0))
        s = _wrap_object(s) if use_obj else _wrap_array(s)
    return s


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

_top_value = st.one_of(
    _value,
    _deep_nesting(),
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
    st.tuples(
        st.sampled_from(['', ' ', '\t', '\n', '\r\n', '  \t\n']),
        _value,
        st.sampled_from(['', ' ', '\t', '\n', '\r\n', '  \t\n']),
    ).map(lambda t: t[0] + t[1] + t[2]),
    st.tuples(
        st.sampled_from(['', ' ', '\t', '\n']),
        _value,
        st.sampled_from(['', ' ', '\t', '\n']),
        _value,
    ).map(lambda t: '[' + t[0] + t[1] + ',' + t[2] + t[3] + ']'),
    st.tuples(
        st.sampled_from(['', ' ', '\t', '\n']),
        _json_string,
        st.sampled_from(['', ' ', '\t', '\n']),
        _value,
    ).map(lambda t: '{' + t[0] + t[1] + t[2] + ':' + t[3] + '}'),
    st.recursive(
        st.just('[]'),
        lambda c: st.one_of(
            st.tuples(st.just('['), c, st.just(']')).map(lambda t: ''.join(t)),
            st.tuples(st.just('{"k":'), c, st.just('}')).map(lambda t: ''.join(t)),
        ),
        max_leaves=1,
    ),
    st.sampled_from([
        '[ ]', '[\t]', '[\n\r]', '{ }', '{\t}', '{\n\r}', '[  , ]',
        '{  }', '[ \t\n\r ]', '{ \t\n\r }',
    ]),
    st.integers(min_value=1, max_value=1002).map(
        lambda d: '[' * d + ']' * d
    ),
    st.integers(min_value=1, max_value=1002).map(
        lambda d: '{"k":' * d + 'null' + '}' * d
    ),
    # --- added: target remaining uncovered branches ---
    # whitespace-only variants around all container separators/colons
    st.tuples(
        st.sampled_from(['', ' ', '\t', '\n', '\r\n']),
        _json_string,
        st.sampled_from(['', ' ', '\t', '\n', '\r\n']),
        st.just(':'),
        st.sampled_from(['', ' ', '\t', '\n', '\r\n']),
        _value,
        st.sampled_from(['', ' ', '\t', '\n', '\r\n']),
    ).map(lambda t: '{' + ''.join(t) + '}'),
    st.tuples(
        st.sampled_from(['', ' ', '\t', '\n', '\r\n']),
        _value,
        st.sampled_from(['', ' ', '\t', '\n', '\r\n']),
        st.just(','),
        st.sampled_from(['', ' ', '\t', '\n', '\r\n']),
        _value,
        st.sampled_from(['', ' ', '\t', '\n', '\r\n']),
    ).map(lambda t: '[' + ''.join(t) + ']'),
    # truncated / unterminated containers and strings (EOF branches)
    st.sampled_from([
        '[', '{', '"', '{"a"', '{"a":', '{"a":1', '[1', '[1,', '[[[',
        '{"a":{"b"', '"abc', '"\\', '"\\u', '"\\u12', '[1,2', '{"k":[]',
    ]),
    # trailing garbage after valid values (post-parse skip branches)
    st.tuples(
        _value,
        st.sampled_from(['x', '}{', ']', ',', ':', '\x00\x00', 'true',
                         '"s"', '1', '  \n  \t', 'nullnull']),
    ).map(lambda t: t[0] + t[1]),
    # objects with empty keys and unusual key contents
    st.tuples(
        st.sampled_from(['""', '"\\u0000"', '"\\n"', '"\\"\\\\"', '" "']),
        st.just(':'),
        _value,
    ).map(lambda t: '{' + ''.join(t) + '}'),
    # arrays of many elements (loop-iteration branches)
    st.lists(_leaf, min_size=0, max_size=20).map(
        lambda xs: '[' + ','.join(xs) + ']'
    ),
)

strategy = _top_value
```