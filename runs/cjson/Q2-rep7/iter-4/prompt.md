Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Primitive pieces
# ---------------------------------------------------------------------------

# Characters that may appear raw inside a JSON string (SAFECODEPOINT minus
# the quote/backslash, plus deliberately-included raw control chars and NUL).
_safe_chars = (
    [chr(c) for c in range(0x20, 0x7F) if chr(c) not in '"\\']
    + [' ', '\t', '\n', '\r', '\x00', '\x01', '\x1f', '\x7f']
    + ['é', 'ß', 'Ω', '中', '😀', '\uffff', '\ufffd']
)

_safe_char = st.sampled_from(_safe_chars)

# Escape sequences: simple ones plus \uXXXX forms.
_simple_esc = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n',
                               '\\r', '\\t'])

_hex = st.sampled_from('0123456789abcdefABCDEF')

_u_escape = st.tuples(st.just('\\u'),
                      _hex, _hex, _hex, _hex).map(lambda t: ''.join(t))

# Surrogate escapes: lone high, lone low, and valid pairs.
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
    _digits,                                   # leading zeros: accepted
)

_frac_part = st.one_of(
    st.tuples(st.just('.'), _digits).map(lambda t: t[0] + t[1]),
    st.just('.'),                              # trailing dot: accepted
)

_exp_part = st.tuples(
    st.sampled_from('eE'),
    st.one_of(st.just(''), st.sampled_from(['+', '-'])),
    _digits,
).map(lambda t: t[0] + t[1] + t[2])

_extreme_exp = st.sampled_from(['e309', 'e999', 'e-999', 'E+400', 'e308',
                                'e-400', 'e000'])

_number = st.one_of(
    # ordinary well-formed numbers
    st.tuples(
        st.one_of(st.just(''), st.just('-')),
        _int_part,
        st.one_of(st.just(''), _frac_part),
        st.one_of(st.just(''), _exp_part),
    ).map(lambda t: ''.join(t)),
    # extreme magnitudes
    st.tuples(
        st.one_of(st.just(''), st.just('-')),
        _digits,
        _extreme_exp,
    ).map(lambda t: ''.join(t)),
    # hex numbers (accepted)
    st.tuples(
        st.one_of(st.just(''), st.just('-')),
        st.just('0x'),
        st.text(alphabet='0123456789abcdefABCDEF', min_size=1, max_size=8),
    ).map(lambda t: ''.join(t)),
    # malformed-but-near numbers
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

# Leaf values (no recursion).
_leaf = st.one_of(_json_string, _number, _literal, _malformed)

# Depth control: concentrate near the 1000-level parser limit.
_DEEP_DEPTHS = [1, 2, 3, 5, 10, 50, 100, 500, 998, 999, 1000, 1001, 1002]


def _wrap_array(inner):
    return '[' + inner + ']'


def _wrap_object(inner):
    return '{"k":' + inner + '}'


def _deep_nesting():
    """Build nested arrays/objects at a chosen depth."""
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


# Recursive construction for general (shallow-ish) structures.
_value = st.recursive(
    _leaf,
    lambda children: st.one_of(
        # arrays
        st.lists(children, max_size=4).map(
            lambda xs: '[' + ','.join(xs) + ']'
        ),
        st.just('[]'),
        # objects
        st.lists(
            st.tuples(_json_string, st.just(':'), children).map(
                lambda t: t[0] + t[1] + t[2]
            ),
            max_size=4,
        ).map(lambda ps: '{' + ','.join(ps) + '}'),
        st.just('{}'),
        # near-valid malformed containers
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
    # empty containers and empty/whitespace-only inputs
    st.sampled_from(['{}', '[]', '', ' ', '\n', '\t\r\n', '\x00']),
    # duplicate keys
    st.just('{"a":1,"a":2,"a":3}'),
    st.just('{"x":{"x":{"x":1}}}'),
    # BOM-prefixed values
    st.tuples(st.just('\ufeff'), _value).map(lambda t: t[0] + t[1]),
    # values with embedded NUL / control bytes
    st.tuples(_value, st.sampled_from(['\x00', '\x01', '\x1f'])).map(
        lambda t: t[0] + t[1]
    ),
    # trailing content after a complete value (accepted)
    st.tuples(_value, st.sampled_from(['abc', ' 2', '\x00', '{}'])).map(
        lambda t: t[0] + t[1]
    ),
    # whitespace around values (exercises skip-ws branches in the parser)
    st.tuples(
        st.sampled_from(['', ' ', '\t', '\n', '\r\n', '  \t\n']),
        _value,
        st.sampled_from(['', ' ', '\t', '\n', '\r\n', '  \t\n']),
    ).map(lambda t: t[0] + t[1] + t[2]),
    # whitespace interleaved inside containers (comma/colon skip-ws paths)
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
    # --- added: exercise deeper parser branches missed by current coverage ---
    # nested empty containers (skip-ws + empty-container recursion paths)
    st.recursive(
        st.just('[]'),
        lambda c: st.one_of(
            st.tuples(st.just('['), c, st.just(']')).map(lambda t: ''.join(t)),
            st.tuples(st.just('{"k":'), c, st.just('}')).map(lambda t: ''.join(t)),
        ),
        max_leaves=1,
    ),
    # containers with only whitespace inside (empty-after-ws branches)
    st.sampled_from([
        '[ ]', '[\t]', '[\n\r]', '{ }', '{\t}', '{\n\r}', '[  , ]',
        '{  }', '[ \t\n\r ]', '{ \t\n\r }',
    ]),
    # deeply nested empties near depth limit
    st.integers(min_value=1, max_value=1002).map(
        lambda d: '[' * d + ']' * d
    ),
    st.integers(min_value=1, max_value=1002).map(
        lambda d: '{"k":' * d + 'null' + '}' * d
    ),
)

strategy = _top_value
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 73.86,
  "region_coverage_pct": 93.38
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.