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
    return _string_body().map(lambda b: '"' + b + '"')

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
    ])
    # malformed-ish numeric forms (leading +, .5, 1., 01)
    malformed = st.sampled_from([
        '+1', '+0', '.5', '-.5', '1.', '-1.', '01', '00', '-01',
        '+1.5e3', '.', '-', '-.', '+', '1e', '1e+', '1e-', '0x10',
        '1.2.3', '--1', '1e1e1', 'Infinity', 'NaN',
    ])
    return st.one_of(normal, extreme, malformed)

# ---------- recursive structure ----------

def _scalar():
    return st.one_of(
        _string(),
        _number(),
        st.sampled_from(['true', 'false', 'null', 'True', 'FALSE', 'NULL', 'nul']),
    )

def _ws():
    return st.lists(st.sampled_from([' ', '\t', '\n', '\r']), max_size=3).map(lambda xs: ''.join(xs))

def _key():
    return _string()

def _pair(key_fn):
    colon = st.sampled_from([':', '::', '', ' : '])
    ws = _ws()
    return st.tuples(key_fn, colon, ws, st.deferred(lambda: _value())).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )

def _obj(value_fn):
    # empty, normal, duplicate-key, and malformed variants
    empty = st.just('{}')
    pair = _pair(_key())
    normal = st.tuples(
        st.just('{'),
        st.lists(pair, min_size=1, max_size=6).map(lambda xs: ','.join(xs)),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2])
    dup = st.tuples(
        st.just('{'),
        _key(),
        st.just(':'),
        value_fn,
        st.just(','),
        st.just('"k":1'),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])
    malformed = st.sampled_from([
        '{,}', '{"a":1,}', '{"a" 1}', '{"a":}', '{:1}', '{"a":1,,}',
        '{"a":1', '{', '}', '{"a":1 "b":2}', '{"a":1;}',
    ])
    return st.one_of(empty, normal, dup, malformed)

def _arr(value_fn):
    empty = st.just('[]')
    normal = st.tuples(
        st.just('['),
        st.lists(value_fn, min_size=1, max_size=6).map(lambda xs: ','.join(xs)),
        st.just(']'),
    ).map(lambda t: t[0] + t[1] + t[2])
    malformed = st.sampled_from([
        '[,]', '[1,]', '[1,,2]', '[1 2]', '[1', ']', '[', '[1;2]',
    ])
    return st.one_of(empty, normal, malformed)

def _value():
    return st.deferred(_value_impl)

def _value_impl():
    return st.one_of(_scalar(), _obj(_value()), _arr(_value()))

# ---------- deep nesting near 2048 ----------

def _deep():
    depth = st.integers(min_value=1, max_value=2100)
    def build(d):
        # build nested arrays or objects near the depth limit
        if d <= 0:
            return '0'
        o = '[' 
        c = ']'
        return o * d + '0' + c * d
    arrays = depth.map(build)
    def build_obj(d):
        if d <= 0:
            return '0'
        return '{"a":' * d + '0' + '}' * d
    objs = depth.map(build_obj)
    # mixed
    def build_mixed(d):
        if d <= 0:
            return '0'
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
    return st.one_of(arrays, objs, mixed)

# ---------- top-level ----------

def _trailing():
    return st.sampled_from([
        '', ' ', '\n', 'x', 'abc', ' garbage', '[]xyz', '}', ']', '0',
        '1abc', 'nullnull', 'truefalse',
    ])

def _top():
    val = _value()
    trailing = _trailing()
    ws = _ws()
    return st.tuples(ws, val, trailing).map(lambda t: t[0] + t[1] + t[2])

# ---------- valid-only documents (exercise serialize / copy / equals / validate) ----------

def _valid_string():
    # only well-formed escapes, no raw control chars, no lone surrogates
    printable = st.characters(min_codepoint=0x20, max_codepoint=0x10FFFF,
                              blacklist_categories=('Cs',),
                              blacklist_characters='"\\')
    esc = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
                           '\\u0041', '\\u00E9', '\\u20AC', '\\uD834\\uDD1E'])
    body = st.lists(st.one_of(printable, esc), max_size=10).map(lambda xs: ''.join(xs))
    return body.map(lambda b: '"' + b + '"')

def _valid_number():
    sign = st.sampled_from(['', '-'])
    ip = st.one_of(
        st.just('0'),
        st.tuples(st.sampled_from('123456789'),
                  st.lists(st.sampled_from('0123456789'), max_size=15).map(lambda xs: ''.join(xs))
                  ).map(lambda t: t[0] + t[1]),
    )
    frac = st.one_of(st.just(''),
                     st.tuples(st.just('.'), st.lists(st.sampled_from('0123456789'), min_size=1, max_size=10)
                               .map(lambda xs: ''.join(xs))).map(lambda t: t[0] + t[1]))
    exp = st.one_of(st.just(''),
                    st.tuples(st.sampled_from('eE'), st.sampled_from(['', '+', '-']),
                              st.lists(st.sampled_from('0123456789'), min_size=1, max_size=6)
                              .map(lambda xs: ''.join(xs))).map(lambda t: t[0] + t[1] + t[2]))
    return st.tuples(sign, ip, frac, exp).map(lambda t: t[0] + t[1] + t[2] + t[3])

def _valid_value():
    return st.deferred(_valid_value_impl)

def _valid_value_impl():
    scalar = st.one_of(_valid_string(), _valid_number(),
                       st.sampled_from(['true', 'false', 'null']))
    # bounded depth to keep generation fast and always valid
    arr = st.tuples(
        st.just('['),
        st.lists(_valid_value(), max_size=5).map(lambda xs: ','.join(xs)),
        st.just(']'),
    ).map(lambda t: t[0] + t[1] + t[2])
    obj = st.tuples(
        st.just('{'),
        st.lists(
            st.tuples(_valid_string(), st.just(':'), _valid_value()).map(lambda t: t[0] + t[1] + t[2]),
            max_size=5,
        ).map(lambda xs: ','.join(xs)),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(scalar, arr, obj)

def _valid_doc():
    ws = _ws()
    return st.tuples(ws, _valid_value(), ws).map(lambda t: t[0] + t[1] + t[2])

# ---------- valid round-trip documents (drive serialize / copy / equals / validate) ----------

def _rt_string():
    # strings with characters that must be re-escaped on serialize
    pieces = st.sampled_from([
        'a', 'Z', '0', ' ', '!', '~', '\u00e9', '\u20ac', '\U0001F600',
        '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
        '\\u0000', '\\u001f', '\\u007f', '\\uD834\\uDD1E',
    ])
    body = st.lists(pieces, max_size=8).map(lambda xs: ''.join(xs))
    return body.map(lambda b: '"' + b + '"')

def _rt_value():
    return st.deferred(_rt_value_impl)

def _rt_value_impl():
    scalar = st.one_of(
        _rt_string(),
        _valid_number(),
        st.sampled_from(['true', 'false', 'null', '0', '-1', '1e10', '1.5']),
    )
    arr = st.tuples(
        st.just('['),
        st.lists(_rt_value(), max_size=4).map(lambda xs: ','.join(xs)),
        st.just(']'),
    ).map(lambda t: t[0] + t[1] + t[2])
    # include duplicate keys to exercise equals/deep-copy with collisions
    pair = st.tuples(_rt_string(), st.just(':'), _rt_value()).map(lambda t: t[0] + t[1] + t[2])
    obj = st.tuples(
        st.just('{'),
        st.lists(pair, max_size=4).map(lambda xs: ','.join(xs)),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(scalar, arr, obj)

def _rt_doc():
    return _rt_value()

# ---------- large valid documents (exercise buffer growth / serialize_to_buffer) ----------

def _big_string_piece():
    return st.sampled_from(['a', 'b', 'c', ' ', '\u00e9', '\\n', '\\"', '0', 'x'])

def _big_valid_doc():
    # a long string plus a large array plus an object with many keys
    long_str = st.lists(_big_string_piece(), min_size=50, max_size=400).map(
        lambda xs: '"' + ''.join(xs) + '"')
    big_arr = st.tuples(
        st.just('['),
        st.lists(st.one_of(_valid_number(), _valid_string(),
                           st.sampled_from(['true', 'false', 'null'])),
                 min_size=20, max_size=200).map(lambda xs: ','.join(xs)),
        st.just(']'),
    ).map(lambda t: t[0] + t[1] + t[2])
    big_obj = st.tuples(
        st.just('{'),
        st.lists(
            st.tuples(
                st.integers(min_value=0, max_value=10**6).map(lambda n: '"k%d"' % n),
                st.just(':'),
                st.one_of(_valid_number(), _valid_string(),
                          st.sampled_from(['true', 'false', 'null'])),
            ).map(lambda t: t[0] + t[1] + t[2]),
            min_size=10, max_size=120,
        ).map(lambda xs: ','.join(xs)),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(long_str, big_arr, big_obj)

# ---------- API-driving valid documents (serialize / copy / equals / validate) ----------

def _api_string():
    # mix of raw unicode, escapes that must be re-escaped, and control escapes
    pieces = st.sampled_from([
        'a', 'Z', '0', ' ', '!', '~', '\u00e9', '\u20ac', '\U0001F600',
        '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
        '\\u0000', '\\u001f', '\\u007f', '\\uD834\\uDD1E', '\\u00e9',
    ])
    body = st.lists(pieces, min_size=0, max_size=12).map(lambda xs: ''.join(xs))
    return body.map(lambda b: '"' + b + '"')

def _api_value():
    return st.deferred(_api_value_impl)

def _api_value_impl():
    scalar = st.one_of(
        _api_string(),
        _valid_number(),
        st.sampled_from(['true', 'false', 'null', '0', '-1', '1e10', '1.5', '0.0']),
    )
    # include duplicate keys to exercise equals / deep-copy with collisions
    key = st.one_of(_api_string(), st.sampled_from(['"a"', '"k"', '"x"', '""']))
    pair = st.tuples(key, st.just(':'), _api_value()).map(lambda t: t[0] + t[1] + t[2])
    arr = st.tuples(
        st.just('['),
        st.lists(_api_value(), min_size=0, max_size=5).map(lambda xs: ','.join(xs)),
        st.just(']'),
    ).map(lambda t: t[0] + t[1] + t[2])
    obj = st.tuples(
        st.just('{'),
        st.lists(pair, min_size=0, max_size=5).map(lambda xs: ','.join(xs)),
        st.just('}'),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(scalar, arr, obj)

def _api_doc():
    ws = st.sampled_from(['', ' ', '\n', '\t', '  '])
    return st.tuples(ws, _api_value(), ws).map(lambda t: t[0] + t[1] + t[2])

strategy = st.one_of(
    _top(),
    _deep(),
    _valid_doc(),
    _rt_doc(),
    _big_valid_doc(),
    _api_doc(),
    st.sampled_from([
        '', ' ', '\n', 'null', 'true', 'false', '0', '-', '{}', '[]',
        '"\\u0000"', '"\\uD800"', '"\\uD834\\uDD1E"',
        '1e309', '{"k":0,"k":1}', '[1,2,3]xyz',
        '{"a":1,"a":2}', '[', '{', '"', '"unterminated',
        '{"a":1,}', '[1,]', '[,]', '01', '+1', '.5', '1.',
        '{"a":[1,2,{"b":"c"}],"d":true}',
        '[0,1,-1,1.5,1e10,"x",null,false,{"k":[]}]',
        '"hello world"',
        # small valid docs that reliably reach serialize/copy/equals/validate
        '""', '"a"', '"\\n"', '"\\u00e9"', '"\\uD834\\uDD1E"',
        '0', '-0', '1', '1.5', '1e10', 'true', 'false', 'null',
        '[]', '{}', '[1]', '{"a":1}', '{"a":1,"a":2}',
        '{"a":[1,2,3],"b":{"c":true},"d":null}',
        '[true,false,null,0,"x",[],{}]',
    ]),
)
```