```python
from hypothesis import strategies as st
import json

# ---------- basic pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    uni = st.tuples(st.just('\\u'),
                    st.text(alphabet=_hex, min_size=4, max_size=4)).map(lambda t: "".join(t))
    # surrogate pair escape (valid high+low)
    pair = st.tuples(st.just('\\u'),
                     st.sampled_from(['d800', 'dbff', 'dc00', 'dfff']),
                     st.just('\\u'),
                     st.sampled_from(['dc00', 'dfff'])).map(lambda t: "".join(t))
    # lone surrogate (malformed)
    lone = st.tuples(st.just('\\u'),
                     st.sampled_from(['d800', 'dbff', 'dc00', 'dfff'])).map(lambda t: "".join(t))
    return st.one_of(simple, uni, pair, lone)

def _safechar():
    # normal printable chars (avoid quote, backslash, control)
    return st.characters(blacklist_categories=('Cs',),
                         blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f'
                                               '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f')

def _string_body():
    pieces = st.one_of(_safechar(), _esc(),
                       st.sampled_from(['\x00', '\x01', '\t', '\n', '\r', '\x1f', '\x7f']))
    return st.lists(pieces, max_size=8).map(lambda xs: "".join(xs))

def _string():
    return _string_body().map(lambda b: '"' + b + '"')

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"),
              st.text(alphabet="0123456789", max_size=6)).map(lambda t: t[0] + t[1]),
    # leading zeros (parser accepts)
    st.tuples(st.just("0"), st.text(alphabet="0123456789", min_size=1, max_size=4)).map(lambda t: "".join(t)),
)

_frac = st.one_of(
    st.tuples(st.just("."), st.text(alphabet="0123456789", min_size=1, max_size=6)).map(lambda t: "".join(t)),
    st.just("."),  # trailing dot accepted
)

_exp = st.one_of(
    st.tuples(st.sampled_from("eE"),
              st.sampled_from(["", "+", "-"]),
              st.text(alphabet="0123456789", min_size=1, max_size=4)).map(lambda t: "".join(t)),
    st.just("e309"),
    st.just("E999"),
    st.just("e-999"),
)

def _number():
    core = st.one_of(
        _int_part,
        st.tuples(_int_part, _frac).map(lambda t: "".join(t)),
        st.tuples(_int_part, _exp).map(lambda t: "".join(t)),
        st.tuples(_int_part, _frac, _exp).map(lambda t: "".join(t)),
        st.just("0x10"),
        st.just("0xDEADBEEF"),
        st.just("1e309"),
        st.just("-1e309"),
        st.just("1E308"),
        st.just("0"),
        st.just("-0"),
    )
    return st.tuples(st.sampled_from(["", "-"]), core).map(lambda t: t[0] + t[1])

# ---------- malformed fragments ----------

def _malformed():
    return st.sampled_from([
        "", "-", "+1", ".5", "-.5", "NaN", "Infinity", "-Infinity",
        '"\ud800"', '"\udfff"', '"\ud800\udc00"',
        '"unterminated', "'single'", "unquoted",
        "[1,]", '{"a":1,}', "[,1]", "[1,,2]", '{"a" 1}', '{"a":}',
        "{,}", "{:1}", "[1 2]", "tru", "fals", "nul", "TRUE", "NULL",
        "1.", "01", "0x", "1e", "1e+", "--1", "- 1",
        "\x00", "{\x00}", "[\x00]", '"a\x00b"',
    ])

# ---------- recursive JSON ----------

def _value(depth):
    atom = st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _malformed(),
    )
    if depth <= 0:
        return atom
    return st.one_of(atom, _obj(depth - 1), _arr(depth - 1))

def _pair(depth):
    return st.tuples(_string(), st.just(":"), _value(depth)).map(lambda t: "".join(t))

def _obj(depth):
    empty = st.just("{}")
    nonempty = st.tuples(
        st.just("{"),
        st.lists(_pair(depth), min_size=1, max_size=3).map(lambda ps: ",".join(ps)),
        st.just("}"),
    ).map(lambda t: "".join(t))
    return st.one_of(empty, nonempty)

def _arr(depth):
    empty = st.just("[]")
    nonempty = st.tuples(
        st.just("["),
        st.lists(_value(depth), min_size=1, max_size=3).map(lambda vs: ",".join(vs)),
        st.just("]"),
    ).map(lambda t: "".join(t))
    return st.one_of(empty, nonempty)

# ---------- depth-focused builders ----------

def _deep_nesting():
    # near the 1000 limit
    def wrap(n, open_c, close_c):
        return open_c * n + "0" + close_c * n
    return st.one_of(
        st.sampled_from([999, 1000, 1001, 1002, 500, 250, 1500]),
    ).flatmap(lambda n: st.one_of(
        st.just(wrap(n, "[", "]")),
        st.just(wrap(n, '{"a":', "}")),
        st.just(wrap(n, "[", "]") + "x"),
        st.just(wrap(n, '{"k":', "}")),
    ))

def _bom_and_trailing():
    base = st.one_of(_value(2), _malformed())
    return st.tuples(base, st.sampled_from(["", " ", "1abc", " 2", "\x00", "\x00junk", "x"])).map(
        lambda t: t[0] + t[1]
    ).flatmap(lambda s: st.one_of(st.just(s), st.just("\ufeff" + s)))

# ---------- top-level strategy ----------

def _top():
    shallow = _value(3)
    deep = _deep_nesting()
    trailing = _bom_and_trailing()
    return st.one_of(shallow, deep, trailing)

strategy = st.recursive(
    _top(),
    lambda children: st.one_of(
        st.tuples(st.just("["), children, st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just('{"k":'), children, st.just("}")).map(lambda t: "".join(t)),
    ),
    max_leaves=5,
)

# improve_strategy: also exercise whitespace variants (JSON allows
# insignificant whitespace around tokens) and a few structural
# edge cases (empty key, duplicate keys) that parsers often mishandle.
# Now also: whitespace inside objects/arrays between elements, escape
# edge cases, and recursion-depth stress with whitespace.
def _ws():
    return st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

def _ws_value():
    return st.tuples(_ws(), _value(2), _ws()).map(lambda t: t[0] + t[1] + t[2])

def _ws_pair(depth):
    return st.tuples(_ws(), _string(), _ws(), st.just(":"), _ws(), _value(depth), _ws()).map(
        lambda t: "".join(t)
    )

def _ws_obj():
    inner = st.lists(_ws_pair(2), min_size=0, max_size=3).map(lambda ps: ",".join(ps))
    return st.tuples(
        _ws(), st.just("{"),
        inner,
        st.just("}"), _ws(),
    ).map(lambda t: "".join(t))

def _ws_arr():
    inner = st.lists(_ws_value(), min_size=0, max_size=3).map(lambda vs: ",".join(vs))
    return st.tuples(
        _ws(), st.just("["),
        inner,
        st.just("]"), _ws(),
    ).map(lambda t: "".join(t))

def _structural_edge():
    return st.sampled_from([
        '{"":1}', '{"a":1,"a":2}', '[]', '{}', '[[]]', '[{}]',
        '{"a":[]}', '{"a":{}}', '[[[]]]', '{"a":{"b":{}}}',
        '\t{\n"a"\r:\t1\n}\t', '  [ 1 , 2 ]  ',
        '[1 , 2]', '{"a" : 1 , "b" : 2}',
        '[1,\n2,\r\n3]', '{"a":\t[1 , 2]}',
        '["\\u0000"]', '["\\ud800\\udc00"]', '["\\ud800"]',
        '{"k":"\\/"}', '{"k":"\\\\"}',
        '[true,false,null]', '{"a":true,"b":false,"c":null}',
        '[[1,2],[3,4]]', '{"a":{"b":[1,{"c":2}]}}',
        '[1,2,3,4,5,6,7,8,9,10]',
        '{"a":1,"b":2,"c":3,"d":4}',
    ])

def _escape_edge():
    return st.one_of(
        st.just('"\\u0000"'),
        st.just('"\\ud800\\udc00"'),
        st.just('"\\udbff\\udfff"'),
        st.just('"\\ud800"'),
        st.just('"\\udfff"'),
        st.just('"\\uD800\\uDC00"'),
        st.just('"\\uG000"'),
        st.just('"\\u12"'),
        st.just('"\\x41"'),
        st.just('"\\u0041"'),
    )

# NEW: whitespace-stressed deep nesting (whitespace between every
# nesting level stresses parsers that recurse per-token / per-char).
def _deep_ws_nesting():
    def wrap_ws(n, open_c, close_c, ws):
        return (open_c + ws) * n + "0" + (ws + close_c) * n
    return st.tuples(
        st.sampled_from([250, 500, 999, 1000, 1001]),
        st.sampled_from(["", " ", "\t", "\n"]),
    ).flatmap(lambda t: st.one_of(
        st.just(wrap_ws(t[0], "[", "]", t[1])),
        st.just(wrap_ws(t[0], '{"a":', "}", t[1])),
    ))

# NEW: token-boundary fuzz — valid tokens glued to invalid bytes,
# truncated tokens, and concatenated top-level values (parsers that
# don't enforce EOF often miss these).
def _token_boundary():
    good = st.sampled_from([
        '0', '1', '-1', '1.5', '1e5', 'true', 'false', 'null',
        '"a"', '""', '[]', '{}', '[1]', '{"a":1}',
    ])
    bad = st.sampled_from([
        '', 'x', '\x00', '\xff', '+', '-', '.', 'e', '"', '[', ']',
        '{', '}', ',', ':', ' ', '\n', 'tru', 'nul', '01', '1.',
    ])
    return st.tuples(good, bad, st.booleans()).map(
        lambda t: (t[0] + t[1]) if t[2] else (t[1] + t[0])
    )

# NEW: numeric boundary values that overflow f64 / hit subnormals.
def _numeric_boundary():
    return st.sampled_from([
        '1e308', '1e309', '-1e309', '1e-308', '1e-324', '1e-325',
        '1.7976931348623157e308', '1.7976931348623159e308',
        '4.9e-324', '2.2250738585072014e-308',
        '0.00000000000000000000000000000000000001',
        '123456789012345678901234567890',
        '-0.0', '0e0', '0E-0', '1e+00000000000000000001',
    ])

# NEW: byte-level mutations of valid JSON — insert/delete/replace single
# bytes at random positions. Targets off-by-one and buffer handling bugs
# in the lexer/parser that structured generation rarely reaches.
def _byte_mutation():
    base = st.one_of(
        _value(2),
        st.sampled_from([
            '{"a":[1,2,3],"b":"x"}', '[1,2,3]', '"abc"', '12345',
            '{"k":{"n":[true,false,null]}}', '[]', '{}',
        ]),
    )
    inj = st.sampled_from([
        '\x00', '\xff', '\x7f', '"', '\\', '{', '}', '[', ']', ',',
        ':', ' ', '\n', '\t', 'e', '-', '+', '.',
    ])
    return st.tuples(base, st.integers(min_value=0, max_value=64), inj).map(
        lambda t: _mutate(t[0], t[1], t[2])
    )

def _mutate(s, pos, ins):
    if not s:
        return ins
    i = pos % (len(s) + 1)
    op = pos % 3
    if op == 0:  # insert
        return s[:i] + ins + s[i:]
    if op == 1 and i < len(s):  # replace
        return s[:i] + ins + s[i + 1:]
    # delete
    if i < len(s):
        return s[:i] + s[i + 1:]
    return s + ins

# NEW: truncated valid documents at every prefix length (parsers must
# reject cleanly at EOF, not crash). Use a small set of bases and a
# random cut position.
def _truncation():
    base = st.sampled_from([
        '{"a":[1,2,3],"b":"x"}', '[[[[1]]]]', '{"a":{"b":{"c":1}}}',
        '[true,false,null,1.5,-2e10]', '"\\ud800\\udc00"',
    ])
    return st.tuples(base, st.integers(min_value=0, max_value=64)).map(
        lambda t: t[0][: t[1] % (len(t[0]) + 1)]
    )

# NEW: duplicate-key heavy objects (parsers that use a dict may behave
# differently from ones that preserve order / reject duplicates).
def _dup_keys():
    key = st.sampled_from(['"a"', '"b"', '"c"', '""', '"a\\u0000"'])
    val = st.one_of(_value(1), st.sampled_from(['1', '2', 'null', 'true', '"x"']))
    return st.lists(st.tuples(key, val), min_size=1, max_size=5).map(
        lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}"
    )

# NEW: unicode-heavy strings — high codepoints, combining marks, and
# raw (unescaped) surrogate-category chars that should be rejected.
def _unicode_string():
    body = st.one_of(
        st.text(alphabet=st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF,
                                       blacklist_categories=('Cs',)),
                max_size=6),
        st.sampled_from(['\u00e9', '\u0301', '\u2028', '\u2029', '\uffff',
                         '\U0001F600', '\U0010FFFF']),
    )
    return body.map(lambda b: '"' + b + '"')

_improved = st.one_of(
    strategy,
    _ws_value(),
    _ws_obj(),
    _ws_arr(),
    _structural_edge(),
    _escape_edge(),
    _deep_ws_nesting(),
    _token_boundary(),
    _numeric_boundary(),
    _byte_mutation(),
    _truncation(),
    _dup_keys(),
    _unicode_string(),
)

strategy = _improved
```