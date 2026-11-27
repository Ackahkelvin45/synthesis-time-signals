Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- low-level atom builders (all produce str) ----------

def _escape():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    hex4 = st.text(alphabet='0123456789abcdefABCDEF', min_size=4, max_size=4)
    unicode_esc = st.builds(lambda h: '\\u' + h, hex4)
    # lone surrogates (rejected by parser) and valid ones
    surrogates = st.sampled_from([
        '\\ud800', '\\udfff', '\\ud834', '\\udc00', '\\uD83D',
        '\\ud834\\udd1e', '\\udbff\\udfff', '\\ud800\\udc00',
        '\\ud834\\u0041', '\\u0041\\ud834', '\\ud834\\ud834',
    ])
    return st.one_of(simple, unicode_esc, surrogates)

# safe characters that need no escaping
_safe_chars = st.characters(
    blacklist_categories=('Cs',),
    blacklist_characters='"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                         '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f\\',
)

# raw control / NUL bytes that the parser tolerates inside strings
_control_chars = st.sampled_from(
    ['\x00', '\x01', '\x07', '\x08', '\x09', '\x0a', '\x0b', '\x0c', '\x0d',
     '\x1f', '\x7f']
)

def _string():
    parts = st.one_of(
        _safe_chars,
        _escape(),
        _control_chars,
    )
    body = st.lists(parts, max_size=12).map(''.join)
    return st.builds(lambda b: '"' + b + '"', body)

# unterminated / malformed string fragments
def _bad_string():
    return st.one_of(
        st.just('"'),
        st.builds(lambda b: '"' + b, st.text(alphabet='abc\\"', max_size=6)),
        st.just('"\\'),
        st.just('"\\u12'),
        st.just('"\\uZZZZ"'),
        st.just('"\\u"'),
        st.just('"\\u123"'),
        st.just('"\\u12345"'),
        st.just('"\\x41"'),
        st.just('"\\U0041"'),
        st.just("'single'"),
        st.just('"a\nb"'),
        st.just('"a\rb"'),
    )

# ---------- numbers ----------

def _digit():
    return st.text(alphabet='0123456789', min_size=1, max_size=1)

def _int_part():
    zero = st.just('0')
    nonzero = st.builds(
        lambda a, b: a + b,
        st.text(alphabet='123456789', min_size=1, max_size=1),
        st.text(alphabet='0123456789', max_size=6),
    )
    leading_zero = st.builds(
        lambda a, b: '0' + a + b,
        st.text(alphabet='0123456789', min_size=1, max_size=6),
        st.text(alphabet='0123456789', max_size=4),
    )
    return st.one_of(zero, nonzero, leading_zero)

def _frac():
    return st.builds(
        lambda a: '.' + a,
        st.text(alphabet='0123456789', min_size=1, max_size=8),
    )

def _trailing_dot():
    return st.just('.')

def _exp():
    sign = st.sampled_from(['', '+', '-'])
    digits = st.text(alphabet='0123456789', min_size=1, max_size=4)
    echar = st.sampled_from(['e', 'E'])
    return st.builds(lambda e, s, d: e + s + d, echar, sign, digits)

def _huge_exp():
    return st.builds(
        lambda e, s, d: e + s + d,
        st.sampled_from(['e', 'E']),
        st.sampled_from(['', '+', '-']),
        st.sampled_from(['309', '400', '999', '1000', '9999', '308', '307']),
    )

def _number():
    sign = st.sampled_from(['', '-'])
    int_part = _int_part()
    frac = st.one_of(st.none(), _frac(), _trailing_dot())
    exp = st.one_of(st.none(), _exp(), _huge_exp())

    def build(s, i, f, e):
        return s + i + (f or '') + (e or '')

    return st.builds(build, sign, int_part, frac, exp)

def _bad_number():
    return st.sampled_from([
        '-', '+1', '.5', '-.5', '1..2', '1e', '1e+', '1e-', '--1', '0x', '1.2.3',
        'NaN', 'Infinity', '-Infinity', 'nan', 'inf', '-inf', '+inf',
        '+', 'e5', '.', '1.e5', '1e5e5', '00', '-0', '-0.0', '0e0',
        '1_000', '0b11', '0o7', '1e+_5',
    ])

# ---------- literals ----------

def _literal():
    return st.sampled_from(['true', 'false', 'null'])

def _bad_literal():
    return st.sampled_from([
        'True', 'FALSE', 'Null', 'nul', 'tru', 'fals',
        'TRUE', 'False', 'NULL', 'undefined', 'None',
    ])

def _ws():
    return st.text(alphabet=' \t\n\r', max_size=3)

# ---------- recursive value ----------

def _leaf():
    return st.one_of(
        _string(),
        _number(),
        _literal(),
        _bad_string(),
        _bad_number(),
        _bad_literal(),
    )

def _value(depth_budget):
    # depth_budget: how many more nesting levels we may open
    if depth_budget <= 0:
        return _leaf()
    return st.recursive(
        _leaf(),
        lambda children: st.one_of(
            _array(children, depth_budget),
            _object(children, depth_budget),
        ),
        max_leaves=6,
    )

def _array(children, depth_budget):
    # children already has reduced budget baked in by caller; here we just
    # wrap with brackets. We allow empty arrays and comma separated lists.
    def mk(items):
        return '[' + ','.join(items) + ']'
    empty = st.just('[]')
    nonempty = st.lists(children, min_size=1, max_size=4).map(mk)
    # malformed variants
    trailing_comma = st.lists(children, min_size=1, max_size=3).map(
        lambda xs: '[' + ','.join(xs) + ',]'
    )
    double_comma = st.lists(children, min_size=1, max_size=3).map(
        lambda xs: '[' + ','.join(xs) + ',,]'
    )
    unterminated = st.lists(children, min_size=1, max_size=3).map(
        lambda xs: '[' + ','.join(xs)
    )
    leading_comma = st.lists(children, min_size=1, max_size=3).map(
        lambda xs: '[, ' + ','.join(xs) + ']'
    )
    return st.one_of(empty, nonempty, trailing_comma, double_comma,
                     unterminated, leading_comma)

def _object(children, depth_budget):
    key = st.one_of(_string(), _bad_string())
    pair = st.builds(lambda k, v: k + ':' + v, key, children)
    ws = _ws()

    def mk(pairs):
        return '{' + ','.join(pairs) + '}'

    empty = st.just('{}')
    nonempty = st.lists(pair, min_size=1, max_size=4).map(mk)
    trailing_comma = st.lists(pair, min_size=1, max_size=3).map(
        lambda ps: '{' + ','.join(ps) + ',}'
    )
    missing_colon = st.builds(
        lambda k, v: '{' + k + v + '}',
        key, children,
    )
    unterminated = st.lists(pair, min_size=1, max_size=3).map(
        lambda ps: '{' + ','.join(ps)
    )
    dup_keys = st.builds(
        lambda k, v1, v2: '{' + k + ':' + v1 + ',' + k + ':' + v2 + '}',
        key, children, children,
    )
    missing_value = st.builds(
        lambda k: '{' + k + ':}',
        key,
    )
    missing_key = st.builds(
        lambda v: '{:' + v + '}',
        children,
    )
    leading_comma = st.lists(pair, min_size=1, max_size=3).map(
        lambda ps: '{, ' + ','.join(ps) + '}'
    )
    return st.one_of(empty, nonempty, trailing_comma, missing_colon,
                     unterminated, dup_keys, missing_value, missing_key,
                     leading_comma)

# ---------- depth control ----------
# Build nested structures near the parser's 1000-level limit. We generate a
# small "depth choice" and then build that many nested arrays/objects around
# a leaf value.

def _nesting_depth():
    return st.one_of(
        st.integers(min_value=0, max_value=5),
        st.integers(min_value=990, max_value=1000),
        st.integers(min_value=1001, max_value=1005),
        st.sampled_from([999, 1000, 1001]),
    )

def _wrap(depth, inner, opener, closer):
    # iterative wrapping; each level is one array or object
    out = inner
    for _ in range(depth):
        out = opener + out + closer
    return out

def _deep_value():
    depth = _nesting_depth()
    inner = _leaf()

    def build(d, v):
        # alternate arrays/objects deterministically for variety
        if d % 2 == 0:
            return _wrap(d, v, '[', ']')
        return _wrap(d, v, '{"k":', '}')

    return st.builds(build, depth, inner)

# ---------- top-level ----------

def _bom():
    return st.sampled_from(['', '\ufeff'])

def _trailing():
    return st.one_of(
        st.just(''),
        st.text(alphabet='abc \t\n\r0123456789', max_size=8),
        st.just('\x00'),
        st.just(' 1 2'),
        st.just('abc'),
        st.just('{}'),
        st.just('[]'),
        st.just('null'),
        st.just('true'),
        st.just('false'),
        st.just('123'),
        st.just('"x"'),
        st.just('//comment'),
        st.just('/*comment*/'),
        st.just('#comment'),
    )

def _top():
    ws = _ws()
    bom = _bom()
    value = st.one_of(
        _leaf(),
        _deep_value(),
        _value(3),
    )
    trailing = _trailing()

    def build(b, w1, v, w2, t):
        return b + w1 + v + w2 + t

    return st.builds(build, bom, ws, value, ws, trailing)

# ---------- whitespace-interleaved structural generator ----------
# The base generator mostly emits compact JSON, which under-exercises the
# parser's whitespace-skipping branches between structural tokens. This
# generator sprinkles whitespace (including newlines/tabs/CR) at every
# token boundary to drive those branches.

def _wsi():
    return st.text(alphabet=' \t\n\r', max_size=2)

def _ws_value(depth):
    leaf = st.one_of(_string(), _number(), _literal())
    if depth <= 0:
        return leaf
    return st.recursive(
        leaf,
        lambda children: st.one_of(
            _ws_array(children, depth),
            _ws_object(children, depth),
        ),
        max_leaves=5,
    )

def _ws_array(children, depth):
    def mk(parts):
        return '[' + ''.join(parts) + ']'
    empty = st.builds(lambda a, b: '[' + a + b + ']', _wsi(), _wsi())
    nonempty = st.builds(
        lambda w1, items, w2: '[' + w1 + ','.join(items) + w2 + ']',
        _wsi(),
        st.lists(
            st.builds(lambda c, w: c + w, children, _wsi()),
            min_size=1, max_size=4,
        ),
        _wsi(),
    )
    return st.one_of(empty, nonempty)

def _ws_object(children, depth):
    key = _string()
    pair = st.builds(
        lambda k, w1, w2, v: k + w1 + ':' + w2 + v,
        key, _wsi(), _wsi(), children,
    )
    empty = st.builds(lambda a, b: '{' + a + b + '}', _wsi(), _wsi())
    nonempty = st.builds(
        lambda w1, items, w2: '{' + w1 + ','.join(items) + w2 + '}',
        _wsi(),
        st.lists(
            st.builds(lambda p, w: p + w, pair, _wsi()),
            min_size=1, max_size=4,
        ),
        _wsi(),
    )
    return st.one_of(empty, nonempty)

def _ws_document():
    value = _ws_value(3)
    return st.builds(
        lambda b, w1, v, w2: b + w1 + v + w2,
        _bom(), _wsi(), value, _wsi(),
    )

strategy = st.one_of(
    _top(),
    _ws_document(),
    # explicit edge cases
    st.sampled_from([
        '', ' ', '\ufeff', '\x00',
        '{}', '[]', '{} ', ' [] ',
        '{"a":1,"a":2}',
        '1e309', '-1e309', '1e-9999', '1E+400',
        '"\\ud800"', '"\\ud834\\udd1e"', '"\\u0000"',
        '"a\x00b"', '"a\tb"', '"a\nb"',
        '01', '1.', '0x10', '1abc', '1 2',
        '[1,]', '{"a":1,}', '[,]', '{,}',
        '{"a" 1}', '{"a":}', '{:1}', '{:}', '{"a"}',
        '"+1"', '.5', '-', '+1', 'NaN', 'Infinity',
        '"unterminated', "'single'", '{a:1}',
        '[' * 1000 + ']' * 1000,
        '[' * 1001 + ']' * 1001,
        '{"a":' * 1000 + '1' + '}' * 1000,
        '{"a":' * 1001 + '1' + '}' * 1001,
        '[' * 1000,
        '{"a":' * 1000,
        '[' * 999 + '1' + ']' * 1000,
        '[' * 1001 + '1' + ']' * 1000,
        '{"a":' * 1001 + '1' + '}' * 1000,
        '["\\ud834\\udd1e"]',
        '{"\\ud834\\udd1e":1}',
        'true false', 'null null', '1 1',
        '\ufeff{}', '\ufeff[]', '\ufeff1',
        '{"a":1}{"b":2}', '[1][2]',
        '{"a":1,"b":2,"a":3}',
        '[[[[]]]]', '{"a":{"b":{"c":1}}}',
        '1e', '1e+', '1e-', '1.e5', '1e5e5',
        '0e0', '-0', '-0.0', '00',
        'truex', 'nullx', 'falsex',
        '"\\u"', '"\\u123"', '"\\u12345"', '"\\x41"',
        '"\\ud800\\ud800"', '"\\udc00\\udc00"',
        '{"a":1,,"b":2}', '[,1]', '[1,,2]',
        '{"a"::1}', '{"a":1:2}',
        '[] []', '{} {}',
        ' \t\n\r{} \t\n\r',
        '[\n1,\n2\n]', '{\n"a":\n1\n}',
        # whitespace-at-boundaries edge cases
        '[\n\t 1\r\n,\t2 ]',
        '{\n"a"\t:\r1\n}',
        '{\n\t}',
        '[\r\n]',
        '\n\t\r [ \n1\n ] \n\t\r',
        '[1\n,\n2]', '{"a"\n:\n1}',
    ]),
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 76.42,
  "region_coverage_pct": 94.25
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.