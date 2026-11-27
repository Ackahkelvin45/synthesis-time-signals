Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

def _esc():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    hexd = st.sampled_from('0123456789abcdefABCDEF')
    uni = st.tuples(st.just('\\u'), st.tuples(*([hexd] * 4)).map(lambda t: ''.join(t))).map(lambda t: t[0] + t[1])
    # surrogate escapes and interesting code units
    special = st.sampled_from([
        '\\u0000', '\\uD800', '\\uDC00', '\\uDBFF', '\\uDFFF',
        '\\uD834\\uDD1E', '\\uFFFF', '\\uFFFE', '\\u0001', '\\u001F',
        '\\u007F', '\\u00E9', '\\u20AC',
        # lone high surrogate followed by normal char, trailing lone surrogate
        '\\uD800a', '\\uDC00\\uD800', '\\uD834', '\\uDD1E',
        '\\uD800\\uD800', '\\uDC00\\uDC00', '\\uD83D\\uDE00',
        # high surrogate followed by non-low-surrogate escape
        '\\uD800\\u0041', '\\uDBFF\\u0000', '\\uD800\\uD800\\uDC00',
    ])
    return st.one_of(simple, uni, special)

def _safechar():
    # printable-ish safe code points, plus control chars that are NOT raw NUL
    printable = st.characters(min_codepoint=0x20, max_codepoint=0x10FFFF,
                              blacklist_categories=('Cs',),
                              blacklist_characters='"\\')
    ctrl = st.sampled_from(['\x01', '\x02', '\x07', '\x08', '\x09', '\x0a',
                            '\x0b', '\x0c', '\x0d', '\x1b', '\x1f', '\x7f'])
    return st.one_of(printable, ctrl)

def _string_body():
    parts = st.one_of(_safechar(), _esc())
    return st.lists(parts, max_size=12).map(lambda xs: ''.join(xs))

def _string():
    body = _string_body()
    # well-formed, plus unterminated / raw-control / bad-escape variants
    normal = body.map(lambda b: '"' + b + '"')
    unterminated = body.map(lambda b: '"' + b)
    bad_esc = st.sampled_from([
        '"\\x41"', '"\\u12"', '"\\u12G4"', '"\\U0001F600"',
        '"\\u"', '"\\uD8"', '"\\"', '"abc\\"', '"a\\"b"',
        '"\\uD834\\u0041"', '"\\uD800\\uD800"',
        '"\\u0000abc"', '"\\uD800\\uD800\\uDC00"',
        # raw control chars inside a string (invalid JSON)
        '"\x00"', '"a\x00b"', '"a\x1fb"', '"a\nb"', '"a\tb"',
        # raw newline / control
        '"\x01\x02"', '"a\x7fb"',
        # non-UTF8-ish / lone high byte via escape mixing
        '"\\uD800\x00"', '"\x00\\uD800"',
    ])
    return st.one_of(normal, unterminated, bad_esc)

# ---------- numbers ----------

def _int_part():
    zero = st.just('0')
    nonzero = st.tuples(
        st.sampled_from('123456789'),
        st.lists(st.sampled_from('0123456789'), max_size=20).map(lambda xs: ''.join(xs)),
    ).map(lambda t: t[0] + t[1])
    return st.one_of(zero, nonzero)

def _frac():
    return st.tuples(st.just('.'), st.lists(st.sampled_from('0123456789'), min_size=1, max_size=20)
                     .map(lambda xs: ''.join(xs))).map(lambda t: t[0] + t[1])

def _exp():
    return st.tuples(
        st.sampled_from('eE'),
        st.sampled_from(['', '+', '-']),
        st.lists(st.sampled_from('0123456789'), min_size=1, max_size=8).map(lambda xs: ''.join(xs)),
    ).map(lambda t: t[0] + t[1] + t[2])

def _number():
    sign = st.sampled_from(['', '-'])
    frac = st.one_of(st.just(''), _frac())
    exp = st.one_of(st.just(''), _exp())
    core = st.tuples(_int_part(), frac, exp).map(lambda t: t[0] + t[1] + t[2])
    normal = st.tuples(sign, core).map(lambda t: t[0] + t[1])
    # extreme magnitudes / overflow
    extreme = st.sampled_from([
        '1e309', '-1e309', '1e308', '1e-309', '1e-400', '1e999',
        '1e2147483647', '1e-2147483648', '0e999999', '-0e-999999',
        '123456789e999', '1.7976931348623157e308', '1.7976931348623159e308',
        '4.9e-324', '5e-324', '2.2250738585072014e-308',
        '0.00000000000000000000001', '1' + '0' * 300, '-' + '9' * 300,
        '1e+308', '1E-308', '-0.0', '0.0', '-0', '0',
        '1e-2147483649', '1e2147483648', '9' * 400 + 'e-999',
    ])
    # malformed-ish numeric forms (leading +, .5, 1., 01)
    malformed = st.sampled_from([
        '+1', '+0', '.5', '-.5', '1.', '-1.', '01', '00', '-01',
        '+1.5e3', '.', '-', '-.', '+', '1e', '1e+', '1e-', '0x10',
        '1.2.3', '--1', '1e1e1', 'Infinity', 'NaN',
        '0x', '0X1F', '1_000', '1,5', '1e1.5', '-e5', 'e5',
        '+.', '-0x', '1e++1', '1e--1',
    ])
    return st.one_of(normal, extreme, malformed)

# ---------- recursive structure ----------

def _scalar():
    return st.one_of(
        _string(),
        _number(),
        st.sampled_from(['true', 'false', 'null', 'True', 'FALSE', 'NULL', 'nul',
                         'tru', 'fals', 'nulll', 'truee']),
    )

def _ws():
    return st.lists(st.sampled_from([' ', '\t', '\n', '\r', '\x0b', '\x0c']),
                    max_size=4).map(lambda xs: ''.join(xs))

def _key():
    return _string()

def _pair(key_fn):
    colon = st.sampled_from([':', '::', '', ' : ', ' :'])
    ws = _ws()
    return st.tuples(key_fn(), ws, colon, ws, st.deferred(lambda: _value())).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

def _obj(value_fn):
    # empty, normal, duplicate-key, and malformed variants
    empty = st.just('{}')
    pair = _pair(_key)
    normal = st.tuples(
        st.just('{'),
        _ws(),
        st.lists(st.one_of(pair, _ws()), min_size=1, max_size=6).map(lambda xs: ''.join(xs)),
        _ws(),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])
    dup = st.tuples(
        st.just('{'),
        _key(),
        st.just(':'),
        value_fn(),
        st.just(','),
        st.just('"k":1'),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])
    malformed = st.sampled_from([
        '{,}', '{"a":1,}', '{"a" 1}', '{"a":}', '{:1}', '{"a":1,,}',
        '{"a":1', '{', '}', '{"a":1 "b":2}', '{"a":1;}',
        '{"a"::1}', '{"a":,}', '{:}', '{"a":1:2}', '{"a":1}{',
        '{"a":1,,"b":2}', '{"a":1,"b"}', '{"a" "b"}',
        # more malformed object shapes
        '{"a":1,"a":2,"a":3}', '{"":1}', '{:1}', '{"a":1 2}',
        '{"a":1]', '{"a":[1,2}', '{"a":{"b":1}', '{"a":1,"b":2,}',
        '{"a"::1}', '{"a":1e}', '{"a":+1}', '{"a":.5}',
        '{"a":01}', '{"a":1.}', '{"a":1,}', '{"a":null,}',
        '{"a":true,}', '{"a":1}garbage', '{"a":1}\x00',
    ])
    return st.one_of(empty, normal, dup, malformed)

def _arr(value_fn):
    empty = st.just('[]')
    normal = st.tuples(
        st.just('['),
        _ws(),
        st.lists(st.one_of(value_fn(), _ws()), min_size=1, max_size=6).map(lambda xs: ''.join(xs)),
        _ws(),
        st.just(']'),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])
    malformed = st.sampled_from([
        '[,]', '[1,]', '[1,,2]', '[1 2]', '[1', ']', '[', '[1;2]',
        '[[1]', '[1]]', '[]]', '[1:2]', '[1,2,,]', '[:]',
        # more malformed array shapes
        '[,1]', '[1,]', '[1,,]', '[1  ,  2]', '[1]\x00', '[1]x',
        '[[1,2],[3,4]', '[[[[', ']]]]', '[null,true,false,]',
        '[1,2,3]garbage', '[1e,]', '[+1]', '[.5]', '[01]',
        '["a",]', '["a" "b"]', '[{"a":1},]',
    ])
    return st.one_of(empty, normal, malformed)

def _value():
    return st.deferred(_value_impl)

def _value_impl():
    return st.one_of(_scalar(), _obj(_value), _arr(_value))

# ---------- deep nesting near 2048 ----------

def _deep():
    depth = st.integers(min_value=1, max_value=2100)
    def build(d):
        return '[' * d + '0' + ']' * d
    arrays = depth.map(build)
    def build_obj(d):
        return '{"a":' * d + '0' + '}' * d
    objs = depth.map(build_obj)
    # mixed
    def build_mixed(d):
        parts_o = []
        parts_c = []
        for i in range(d):
            if i % 2 == 0:
                parts_o.append('[')
                parts_c.append(']')
            else:
                parts_o.append('{"a":')
                parts_c.append('}')
        return ''.join(parts_o) + '0' + ''.join(reversed(parts_c))
    mixed = depth.map(build_mixed)
    # deep with trailing garbage / unterminated at depth
    def build_unterminated(d):
        return '[' * d + '0'
    unterminated = depth.map(build_unterminated)
    # deep with trailing garbage after closing
    def build_trailing(d):
        return '[' * d + '0' + ']' * d + 'x'
    trailing = depth.map(build_trailing)
    # deep object unterminated
    def build_obj_unterminated(d):
        return '{"a":' * d + '0'
    obj_unterm = depth.map(build_obj_unterminated)
    return st.one_of(arrays, objs, mixed, unterminated, trailing, obj_unterm)

# ---------- top-level ----------

def _trailing():
    return st.sampled_from([
        '', ' ', '\n', 'x', 'abc', ' garbage', '[]xyz', '}', ']', '0',
        '1abc', 'nullnull', 'truefalse', '\x00', '\x00garbage',
        '[]', '{}', 'null', ' ', '  ', '\t\n',
    ])

def _top():
    val = _value()
    trailing = _trailing()
    ws = _ws()
    return st.tuples(ws, val, trailing).map(lambda t: t[0] + t[1] + t[2])

strategy = st.one_of(
    _top(),
    _deep(),
    st.sampled_from([
        '', ' ', '\n', 'null', 'true', 'false', '0', '-', '{}', '[]',
        '"\\u0000"', '"\\uD800"', '"\\uD834\\uDD1E"',
        '1e309', '{"k":0,"k":1}', '[1,2,3]xyz',
        '{"a":1,"a":2}', '[', '{', '"', '"unterminated',
        '{"a":1,}', '[1,]', '[,]', '01', '+1', '.5', '1.',
        '\x00', 'null\x00', '[1]\x00', '{"a":1}\x00',
        '"\\uD800\\uDC00"', '"\\uD800x"', '"\\uDC00"',
        '1e-400', '1e400', '-1e400',
    ]),
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 71.47,
  "region_coverage_pct": 83.21
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.