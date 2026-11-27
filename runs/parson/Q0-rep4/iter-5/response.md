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
    opener = st.sampled_from(['[', '{'])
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

# improved: add whitespace-interleaved structure, BOM/UTF-8 edge cases,
# and more grammar-boundary probes for the C parser.
def _ws_interleaved():
    ws = _ws()
    return st.tuples(
        ws, st.just('['), ws,
        st.lists(_value(), min_size=0, max_size=4).map(lambda xs: (',' + ws.sample() if False else ',').join(xs)),
        ws, st.just(']'), ws,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])

def _bom_and_encoding():
    return st.sampled_from([
        '\ufeffnull', '\ufeff{"a":1}', '\ufeff[1]', '\ufeff',
        '\ufeff\ufeffnull', '\u0000null', 'null\u0000',
        '\xef\xbb\xbfnull',
        '{"a":"\u0000"}', '["\u0000"]',
        '"\xc3\x28"', '"\xed\xa0\x80"',
    ])

def _boundary_probes():
    return st.sampled_from([
        '9' * 19, '9' * 20, '9' * 21,
        '-' + '9' * 19, '1' + '0' * 18, '1' + '0' * 19,
        '9223372036854775807', '9223372036854775808',
        '-9223372036854775808', '-9223372036854775809',
        '18446744073709551615', '18446744073709551616',
        '"' + 'a' * 4096 + '"',
        '[' + ','.join(['0'] * 1000) + ']',
        '{"' + 'k' * 1000 + '":0}',
        '"' + '\\u0000' * 500 + '"',
        '[' * 2047 + ']' * 2047,
        '[' * 2048 + ']' * 2048,
        '[' * 2049 + ']' * 2049,
        '{' * 2047 + '}' * 2047,
        '[' * 4096 + ']' * 4096,
    ])

# NEW: whitespace-interleaved objects/arrays with varied colon/comma spacing
def _ws_structured():
    ws = _ws()
    def interleave(items):
        # join items with comma that may be surrounded by whitespace
        if not items:
            return ''
        out = [items[0]]
        for it in items[1:]:
            out.append(',')
            out.append(it)
        return ''.join(out)
    obj = st.tuples(
        ws, st.just('{'), ws,
        st.lists(
            st.tuples(_key(), ws, st.sampled_from([':', ': ', ' :', ' : ']), ws, _value()).map(
                lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
            ),
            min_size=0, max_size=5,
        ).map(interleave),
        ws, st.just('}'), ws,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])
    arr = st.tuples(
        ws, st.just('['), ws,
        st.lists(_value(), min_size=0, max_size=5).map(interleave),
        ws, st.just(']'), ws,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])
    return st.one_of(obj, arr)

# NEW (improve_strategy): token-soup generator that recombines JSON grammar
# tokens in arbitrary (often invalid) order to stress the C tokenizer/parser.
def _token_soup():
    tokens = st.sampled_from([
        '{', '}', '[', ']', ',', ':', ' ', '\t', '\n', '\r',
        '"a"', '"k"', '""', '"\\u0000"', '"\\n"', '"\\"',
        '0', '1', '-1', '1.5', '1e3', '-0', 'true', 'false', 'null',
        '"a":1', '1,', ',1', '[]', '{}', ':', ',', '"x"',
    ])
    return st.lists(tokens, min_size=1, max_size=24).map(lambda xs: ''.join(xs))

strategy = st.one_of(
    _top(),
    _deep(),
    _ws_interleaved(),
    _ws_structured(),
    _bom_and_encoding(),
    _boundary_probes(),
    _token_soup(),
    st.sampled_from([
        '', ' ', '\n', 'null', 'true', 'false', '0', '-', '{}', '[]',
        '"\\u0000"', '"\\uD800"', '"\\uD834\\uDD1E"',
        '1e309', '{"k":0,"k":1}', '[1,2,3]xyz',
        '{"a":1,"a":2}', '[', '{', '"', '"unterminated',
        '{"a":1,}', '[1,]', '[,]', '01', '+1', '.5', '1.',
    ]),
)
```