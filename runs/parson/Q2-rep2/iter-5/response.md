```python
from hypothesis import strategies as st
import json

# --- leaf strategies -------------------------------------------------------

def _safe_chars():
    # printable ASCII excluding quote and backslash, plus a few unicode
    return st.one_of(
        st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                      blacklist_characters='"\\'),
        st.characters(min_codepoint=0xA0, max_codepoint=0x2FFF,
                      blacklist_categories=("Cs",)),
    )

_escapes = st.sampled_from([
    '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
    '\\u0000', '\\u001f', '\\u007f',
    '\\uD800', '\\uDBFF', '\\uDC00', '\\uDFFF', '\\uFFFE',
    '\\u00e9', '\\u20ac', '\\u4e2d',
])

_str_body = st.recursive(
    st.one_of(_safe_chars(), _escapes),
    lambda children: st.lists(children, min_size=2, max_size=6).map("".join),
    max_leaves=12,
)

_string = st.builds(
    lambda body: '"' + body + '"',
    _str_body,
).map(str)

# --- numbers ---------------------------------------------------------------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=9).map(str),
    st.integers(min_value=10, max_value=10**18).map(str),
)

_frac_part = st.one_of(
    st.just(""),
    st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n)),
)

_exp_part = st.one_of(
    st.just(""),
    st.builds(
        lambda e, sign, digits: e + sign + digits,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.one_of(
            st.just("0"),
            st.integers(min_value=1, max_value=9).map(str),
            st.integers(min_value=10, max_value=400).map(str),
            st.just("309"),
            st.just("308"),
            st.just("9999"),
        ),
    ),
)

_number = st.builds(
    lambda neg, ip, fp, ep: neg + ip + fp + ep,
    st.sampled_from(["", "-"]),
    _int_part,
    _frac_part,
    _exp_part,
)

# malformed-ish numbers (leading +, leading 0, bare dot)
_bad_number = st.sampled_from([
    "+1", "+0", ".5", "-.5", "1.", "-.", "01", "00", "007",
    "-01", "1e", "1e+", "1e-", "-", "+", ".", "1..2", "1.2.3",
    "0x10", "Infinity", "-Infinity", "NaN",
])

# --- recursive structure ---------------------------------------------------

def _make_value(draw, children):
    return draw(st.one_of(
        _string,
        _number,
        st.just("true"),
        st.just("false"),
        st.just("null"),
        children,
    ))

_string_or_number = st.one_of(_string, _number)

def _obj(children):
    pair = st.tuples(_string, st.just(":"), children).map("".join)
    body = st.one_of(
        st.just(""),
        st.lists(pair, min_size=1, max_size=4).map(lambda ps: ",".join(ps)),
    )
    return st.tuples(st.just("{"), body, st.just("}")).map("".join)

def _arr(children):
    body = st.one_of(
        st.just(""),
        st.lists(children, min_size=1, max_size=5).map(lambda vs: ",".join(vs)),
    )
    return st.tuples(st.just("["), body, st.just("]")).map("".join)

_value = st.recursive(
    st.one_of(_string, _number, st.just("true"), st.just("false"), st.just("null")),
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=20,
)

# --- edge case builders ----------------------------------------------------

def _deep_nesting():
    # depth near the 2048 cap
    depth = st.one_of(
        st.integers(min_value=1, max_value=16),
        st.integers(min_value=2000, max_value=2050),
        st.integers(min_value=2040, max_value=2048),
    )
    bracket = st.sampled_from(["[", "{"])
    def build(d, b):
        if b == "[":
            return "[" * d + "]" * d
        return "{" * d + "}" * d
    return st.builds(build, depth, bracket)

def _deep_mixed():
    depth = st.integers(min_value=1000, max_value=2050)
    def build(d):
        open_b = "".join("[" if i % 2 == 0 else "{" for i in range(d))
        close_b = "".join("]" if i % 2 == 0 else "}" for i in range(d))
        return open_b + close_b
    return st.builds(build, depth)

_empty = st.sampled_from(["{}", "[]", " { } ", "[ ]", "\n{}\n", "\t[]\t"])

_duplicate_keys = st.builds(
    lambda k, v1, v2: '{"' + k + '":' + v1 + ',"' + k + '":' + v2 + '}',
    st.one_of(
        st.just("a"), st.just("k"), st.just("key"),
        st.text(alphabet="abcxyz", min_size=1, max_size=4),
    ),
    _string_or_number,
    _string_or_number,
)

_extreme_numbers = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-309", "1e-400",
    "1.7976931348623157e308", "2.2250738585072014e-308",
    "1e999999", "-1e999999", "0e0", "-0", "-0.0",
    "1" + "0" * 300, "0." + "0" * 300 + "1",
    "123456789012345678901234567890",
])

_surrogates = st.sampled_from([
    '"\\uD800"', '"\\uDC00"', '"\\uD800\\uDC00"',
    '"\\uDBFF\\uDFFF"', '"\\uD83D\\uDE00"',
    '"\\uD800x"', '"\\uDC00\\uD800"',
    '"\\u0000"', '"\\u0001\\u001f"',
    '"a\\u0000b"',
])

_malformed = st.sampled_from([
    '{"a":1,}', '[1,2,]', '{"a" 1}', '{"a":}', '{:"v"}',
    '{"a":1 "b":2}', '[1 2]', '[,]', '{,}', '[,1]',
    '{"a":1,,}', '[1,,2]', '{,,"a":1}',
    'tru', 'fals', 'nul', 'True', 'NULL', 'FALSE',
    '{"a":1', '[1,2', '"unterminated',
    '"bad\\', '"\\q"', '"\\u12"', '"\\uZZZZ"',
    '{}extra', '[]xyz', '1abc', '1 garbage',
    '{"a":1}{"b":2}', '[][][]',
    '-', '-.', '+', '.',
    '  ', '\n\n', '\t',
    '{"a":1,"a":2}',
])

# --- combine ---------------------------------------------------------------

_top = st.one_of(
    _value,
    _empty,
    _deep_nesting(),
    _deep_mixed(),
    _duplicate_keys,
    _extreme_numbers,
    _surrogates,
    _malformed,
    _bad_number,
)

# occasionally wrap a value with trailing content (accepted by parser)
_with_trailing = st.builds(
    lambda v, t: v + t,
    _top,
    st.sampled_from(["", " ", "\n", "x", "garbage", "[]", "{}", "1", '"s"']),
)

# NEW: whitespace / formatting variants around otherwise-valid structures,
# to exercise the parser's whitespace-skipping code paths in many positions.
_ws = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  ", " \n "])

def _ws_value():
    return st.builds(
        lambda a, b, c, d, e: a + b + c + d + e,
        _ws,
        st.one_of(_string, _number, st.just("true"), st.just("false"), st.just("null")),
        _ws,
        st.one_of(st.just(""), st.just(",")),
        _ws,
    )

def _ws_obj():
    # object with whitespace around keys, colons, values, commas, braces
    pair = st.builds(
        lambda w1, k, w2, w3, v, w4: w1 + k + w2 + ":" + w3 + v + w4,
        _ws, _string, _ws, _ws, _string_or_number, _ws,
    )
    body = st.one_of(
        st.just(""),
        st.lists(pair, min_size=1, max_size=4).map(lambda ps: ",".join(ps)),
    )
    return st.builds(
        lambda w1, w2, b, w3, w4: w1 + "{" + w2 + b + w3 + "}" + w4,
        _ws, _ws, body, _ws, _ws,
    )

def _ws_arr():
    item = st.builds(
        lambda w1, v, w2: w1 + v + w2,
        _ws, _string_or_number, _ws,
    )
    body = st.one_of(
        st.just(""),
        st.lists(item, min_size=1, max_size=5).map(lambda vs: ",".join(vs)),
    )
    return st.builds(
        lambda w1, w2, b, w3, w4: w1 + "[" + w2 + b + w3 + "]" + w4,
        _ws, _ws, body, _ws, _ws,
    )

_whitespace_structured = st.one_of(_ws_obj(), _ws_arr(), _ws_value())

# NEW: nested whitespace-heavy structures (recursive) to hit whitespace-skip
# branches inside nested containers, plus whitespace inside string escapes.
def _ws_nested(children):
    pair = st.builds(
        lambda w1, k, w2, w3, v, w4: w1 + k + w2 + ":" + w3 + v + w4,
        _ws, _string, _ws, _ws, children, _ws,
    )
    obj_body = st.one_of(
        st.just(""),
        st.lists(pair, min_size=1, max_size=3).map(lambda ps: ",".join(ps)),
    )
    obj = st.builds(
        lambda w1, w2, b, w3, w4: w1 + "{" + w2 + b + w3 + "}" + w4,
        _ws, _ws, obj_body, _ws, _ws,
    )
    arr_body = st.one_of(
        st.just(""),
        st.lists(
            st.builds(lambda w1, v, w2: w1 + v + w2, _ws, children, _ws),
            min_size=1, max_size=4,
        ).map(lambda vs: ",".join(vs)),
    )
    arr = st.builds(
        lambda w1, w2, b, w3, w4: w1 + "[" + w2 + b + w3 + "]" + w4,
        _ws, _ws, arr_body, _ws, _ws,
    )
    return st.one_of(obj, arr)

_ws_deep = st.recursive(
    st.one_of(_string, _number, st.just("true"), st.just("false"), st.just("null")),
    _ws_nested,
    max_leaves=12,
)

_whitespace_structured = st.one_of(
    _ws_obj(), _ws_arr(), _ws_value(), _ws_deep,
)

# NEW: targeted structural edge cases to raise branch coverage in the
# parser's state machine (mismatched brackets, truncation, key/value
# type confusion, control chars and BOM/whitespace variants).
_structural_edges = st.sampled_from([
    '[}', '{]', '[1,2}', '{"a":1]', '[{"a":1}]', '{"a":[1,2]}',
    '[[[[]]]]', '{"a":{"b":{"c":1}}}',
    '{"a":true}', '{"a":false}', '{"a":null}',
    '[true,false,null]', '[true false]', '[null,null]',
    '{"a":"b","c":"d","e":"f"}',
    '{"":1}', '{"a":""}', '{"a":{}}', '{"a":[]}',
    '[{}]', '[[]]', '[{},{}]', '[[],[]]',
    '{"a":1,"b":2,"c":3,"d":4,"e":5}',
    '[1,2,3,4,5,6,7,8,9,0]',
    '{"a":[{"b":[{"c":[]}]}]}',
    '{"\\u0000":1}', '{"\\t":1}', '{"\\n":1}',
    '["\\u0000","\\t","\\n"]',
    '{"a":1} ',
    ' [1] ',
    '\r\n[1]\r\n',
    '\xef\xbb\xbf{}',
    '\xef\xbb\xbf[]',
    '\xef\xbb\xbf1',
    '{"a":1}\x00',
    '[1]\x00',
    '1\x00',
    '"a"\x00',
    '{"a":"\\uD83D\\uDE00"}',
    '{"a":"\\ud83d\\ude00"}',
    '["\\uD83D\\uDE00"]',
    '{"a":-0}', '[-0,-0.0,0e0]',
    '{"a":1e400}',
    '[1e400,-1e400]',
    '{"a":"\\/"}',
    '["\\b\\f\\n\\r\\t"]',
    '{"a":"\\u0000\\u001f\\u007f"}',
    '{"a":1,"a":2,"a":3}',
    '{"a":1,"A":2}',
    '[[],{},[],{}]',
    '{"a":[],"b":{}}',
    '{"a":1,"b":[2,{"c":3}]}',
    '{"a" : 1 , "b" : 2 }',
    '[ 1 , 2 , 3 ]',
    '{\n"a"\n:\n1\n}',
    '[\n1\n,\n2\n]',
    '{"a":\n1}',
    '[\n]',
    '{\n}',
])

# NEW: combinations of a valid value with structural garbage that often
# trips up parsers (extra close brackets, stray colons/commas, etc.).
_garbage_around = st.builds(
    lambda pre, v, post: pre + v + post,
    st.sampled_from(["", " ", "\n", "x", "]", "}", ",", ":", "0", "null"]),
    st.one_of(_string, _number, st.just("true"), st.just("false"),
              st.just("null"), st.just("{}"), st.just("[]")),
    st.sampled_from(["", " ", "\n", "]", "}", ",", ":", "x", "1", "garbage"]),
)

_top = st.one_of(
    _top,
    _structural_edges,
    _garbage_around,
)

# NEW: recursive containers with trailing/leading garbage injected at
# *every* level (not just the top), to hit error-recovery branches inside
# nested parse states (mismatched close brackets, stray tokens, truncation).
def _dirty_nested(children):
    # a child wrapped with random junk before/after it
    dirty_child = st.builds(
        lambda pre, v, post: pre + v + post,
        st.sampled_from(["", " ", "\n", ",", ":", "]", "}", "x"]),
        children,
        st.sampled_from(["", " ", "\n", ",", ":", "]", "}", "x", "0"]),
    )
    # object with possibly-malformed pairs and stray separators
    pair = st.builds(
        lambda k, sep, v: k + sep + v,
        _string,
        st.sampled_from([":", " ", "::", ""]),
        st.one_of(children, dirty_child),
    )
    obj_inner = st.one_of(
        st.just(""),
        st.lists(pair, min_size=1, max_size=4).map(
            lambda ps: st.sampled_from([",", " ", ",,", " :"]).example() .join(ps)
            if False else ",".join(ps)
        ),
    )
    # occasionally drop a closing bracket or inject an extra one
    obj = st.builds(
        lambda l, b, r: l + b + r,
        st.sampled_from(["{", "{", "{", ""]),
        obj_inner,
        st.sampled_from(["}", "}", "}", "]", "", "}}"]),
    )
    arr_inner = st.one_of(
        st.just(""),
        st.lists(dirty_child, min_size=1, max_size=5).map(lambda vs: ",".join(vs)),
    )
    arr = st.builds(
        lambda l, b, r: l + b + r,
        st.sampled_from(["[", "[", "[", ""]),
        arr_inner,
        st.sampled_from(["]", "]", "]", "}", "", "]]"]),
    )
    return st.one_of(obj, arr)

_dirty_deep = st.recursive(
    st.one_of(_string, _number, st.just("true"), st.just("false"), st.just("null")),
    _dirty_nested,
    max_leaves=14,
)

strategy = st.one_of(
    _top,
    _with_trailing,
    _whitespace_structured,
    _dirty_deep,
).map(str)
```