```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(*parts):
    return "".join(parts)


# ---------- leaf pieces ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")
_hex4 = st.tuples(_hex, _hex, _hex, _hex).map(lambda t: "".join(t))

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_unicode_escapes = _hex4.map(lambda h: "\\u" + h)

# surrogate halves and other interesting escapes
_surrogate_escapes = st.sampled_from([
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD83D\\uDE00",  # valid pair
    "\\uD800\\uD800",  # lone high, lone high
    "\\uDC00\\uD800",  # reversed pair
    "\\u0000",         # embedded NUL escape (fine as text)
    "\\u001f", "\\u007f", "\\uffff", "\\uFFFF",
    # more serialize/validate exercise: surrogate pairs, BMP edges, escapes
    "\\uD834\\uDD1E", "\\u0001", "\\u007e", "\\u0080",
    "\\u07FF", "\\u0800", "\\uFFFF\\u0000",
])

_escapes = st.one_of(_simple_escapes, _unicode_escapes, _surrogate_escapes)

# safe code points: printable-ish, avoid raw NUL and control chars
_safe_chars = st.characters(
    blacklist_categories=("Cc", "Cs"),
    blacklist_characters='"\x00',
).filter(lambda c: c != "\\")

_string_body = st.one_of(
    st.lists(_safe_chars, max_size=8).map("".join),
    st.lists(st.one_of(_safe_chars, _escapes), max_size=8).map("".join),
)

_strings = _string_body.map(lambda b: '"' + b + '"')

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=1, max_value=9).map(str),
)

_frac = st.integers(min_value=0, max_value=10**18).map(lambda n: "." + str(n).zfill(1))
_frac = st.one_of(_frac, st.just(".0"), st.just(".5"))

_exp = st.tuples(
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.integers(min_value=0, max_value=400).map(str),
).map(lambda t: t[0] + t[1] + t[2])

_sign = st.sampled_from(["", "-"])

_numbers = st.builds(
    lambda s, i, f, e: s + i + f + e,
    _sign,
    _int_part,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp),
)

# extreme magnitudes / overflow like 1e309
_extreme_numbers = st.one_of(
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1e-400", "1e400", "1E999",
        "0" * 1 + "e" + "9" * 4,
        "1" + "0" * 400,
        "-0", "0.0", "-0.0", "1e0001", "1E+01", "1e-01",
        "9" * 100,
    ]),
)

_lone_sign = st.sampled_from(["-", "-.", "+", ".5", "1.", "01", "-01", "+1", "00"])

# ---------- recursive JSON values ----------

_json_leaf = st.one_of(
    _strings,
    _numbers,
    _extreme_numbers,
    st.sampled_from(["true", "false", "null"]),
)

def _obj_from_pairs(pairs):
    return "{" + ",".join(pairs) + "}"

def _arr_from_vals(vals):
    return "[" + ",".join(vals) + "]"

_pairs = st.tuples(_strings, st.deferred(lambda: _json_value)).map(lambda t: t[0] + ":" + t[1])

_json_value = st.recursive(
    _json_leaf,
    lambda children: st.one_of(
        st.lists(_pairs, max_size=4).map(_obj_from_pairs),
        st.lists(children, max_size=4).map(_arr_from_vals),
        st.lists(_pairs, min_size=1, max_size=3).map(_obj_from_pairs),
    ),
    max_leaves=12,
)

# ---------- edge case whole documents ----------

_empty_containers = st.sampled_from(["{}", "[]", " { } ", "[ ]", "{} ", " [] "])

# deep nesting near the limit
def _deep(depth, opener, closer, inner):
    return opener * depth + inner + closer * depth

_deep_nesting = st.one_of(
    st.integers(min_value=1, max_value=2047).map(lambda d: _deep(d, "[", "]", "0")),
    st.integers(min_value=1, max_value=2047).map(lambda d: _deep(d, '{"k":', "}", "0")),
    st.sampled_from([
        _deep(2048, "[", "]", "0"),
        _deep(2049, "[", "]", "0"),
        _deep(2050, "[", "]", "0"),
        _deep(2047, "[", "]", "0"),
        _deep(2048, '{"a":', "}", "0"),
        _deep(3000, "[", "]", "0"),
    ]),
)

_duplicate_keys = st.one_of(
    st.sampled_from([
        '{"k":0,"k":1}',
        '{"a":1,"a":2,"a":3}',
        '{"x":{"y":1},"x":{"y":2}}',
        '{"k":0,"k":0}',
        '{"":1,"":2}',
        # nested/duplicate structures to exercise equals/deep_copy
        '{"a":[1,{"b":2}],"a":[1,{"b":2}]}',
        '{"a":[1,2,3],"a":[1,2,3]}',
        '[{"a":1},{"a":1}]',
    ]),
)

_malformed = st.one_of(
    st.sampled_from([
        # double commas
        "[1,,2]", "[,]", "[1,2,]", '{"a":1,,"b":2}', '{"a":1,}',
        # missing colons
        '{"a" 1}', '{"a"}', '{"a":}', '{:1}', '{"a":1 "b":2}',
        # unterminated strings
        '"abc', '"', '{"a":1', '[1,2', '{"a":"b}',
        # leading + / .5 / 01
        "+1", ".5", "01", "-01", "00", "1.", "+.5", "-.5e1",
        # lone sign
        "-", "-.",
        # trailing content (accepted by parser)
        "1abc", "1 garbage", "[]xyz", "{}[]", "null null", "truex",
        # control chars in strings (raw)
        '"\x01"', '"a\x1fb"', '"\\u0000"',
        # bad escapes
        '"\\x"', '"\\u12"', '"\\uZZZZ"', '"\\"',
        # misc
        "", " ", "\n", "tru", "nul", "fals", "{", "}", "[", "]",
        "[[]", "[]]", '{"a":1}}', "{{}}",
    ]),
)

# ---------- valid round-trip / serialize / equals / deep-copy oriented docs ----------

# Valid documents with nested objects/arrays, duplicate keys, unicode escapes,
# and shared-looking subtrees. These exercise json_validate, json_value_equals,
# json_value_deep_copy, and the serialize_* routines. Keep them *valid* so the
# parser (and downstream serialize/copy/equals code paths) get exercised.
_valid_roundtrip = st.one_of(
    st.sampled_from([
        '{"a":1,"a":1}',                       # equal duplicate values
        '{"a":1,"a":2}',                       # unequal duplicate values
        '{"a":{"b":{"c":[1,2,3]}},"d":[{"e":true}]}',
        '[[[[[[[[1]]]]]]]]',
        '{"emoji":"\\uD83D\\uDE00"}',
        '{"nul":"\\u0000"}',
        '{"k":"\\uD800"}',                     # lone surrogate escape
        '{"k":"\\uDC00"}',
        '{"k":"line\\nbreak\\ttab"}',
        '{"a":1,"b":[true,false,null],"c":{"d":"x"}}',
        '{"n":[0,-0,0.0,-0.0,1e309,-1e309]}',
        '{"big":"' + "x" * 64 + '"}',
        '[{"a":1},{"a":1},{"a":1}]',
        '{"arr":[[],[[]],[[[]]]]}',
        '{"obj":{"obj":{"obj":{}}}}',
    ]),
    # structured valid docs with shared subtrees (for equals/deep_copy)
    st.tuples(
        st.sampled_from(['{"a":', '{"x":{"y":', '{"k":']),
        st.sampled_from(['[1,2,3]', '{"p":1,"q":2}', '"str"', 'true', 'null', '123']),
        st.sampled_from(['}', '}}', ',"b":1}']),
    ).map(lambda t: t[0] + t[1] + t[2]),
    # valid docs padded with whitespace (serialize must handle)
    st.tuples(
        st.sampled_from(["", " ", "\n", "\t", "\r\n"]),
        st.sampled_from([
            '{"a":1}', '[1,2,3]', '"\\uD83D\\uDE00"', '{"k":"v"}',
        ]),
        st.sampled_from(["", " ", "\n", "\t"]),
    ).map(lambda t: t[0] + t[1] + t[2]),
)

# ---------- assemble ----------

_documents = st.one_of(
    _json_value,
    _empty_containers,
    _deep_nesting,
    _duplicate_keys,
    _malformed,
    _valid_roundtrip,
    # value with trailing content
    st.tuples(_json_value, st.sampled_from(["", " ", "x", "[]", "1", "garbage"])).map(
        lambda t: t[0] + t[1]
    ),
    # whitespace padded
    st.tuples(
        st.sampled_from(["", " ", "\n", "\t", "\r\n"]),
        _json_value,
        st.sampled_from(["", " ", "\n", "\t"]),
    ).map(lambda t: t[0] + t[1] + t[2]),
)

# ---------- coverage-focused additions (serialize / equals / copy / validate) ----------

# Strings that stress json_serialize_string: every escape, control chars,
# high unicode, embedded quotes/backslashes, and long runs.
_serialize_string_cases = st.one_of(
    st.sampled_from([
        '"\\uD83D\\uDE00"',
        '"\\u0000\\u0001\\u001f\\u007f"',
        '"\\"\\\\\\/\\b\\f\\n\\r\\t"',
        '"' + "a" * 100 + '"',
        '"\\uD800"',
        '"\\uDC00\\uD800"',
        '"\\uFFFF\\uFFFE"',
        '"tab\\there"',
        '"quote\\"inside"',
        '"back\\\\slash"',
        '""',
    ]),
    st.lists(
        st.one_of(_safe_chars, _escapes), min_size=1, max_size=16
    ).map(lambda cs: '"' + "".join(cs) + '"'),
)

# Documents designed to exercise json_value_equals and json_value_deep_copy:
# identical subtrees, nested identical, differing only deep inside.
_equals_copy_cases = st.one_of(
    st.sampled_from([
        '{"a":{"b":{"c":1}},"d":{"b":{"c":1}}}',
        '{"a":[1,[2,[3,[4]]]],"b":[1,[2,[3,[4]]]]}',
        '{"a":{"x":1},"b":{"x":2}}',
        '[[[[[{"k":"v"}]]]]]',
        '{"a":"\\uD83D\\uDE00","b":"\\uD83D\\uDE00"}',
        '{"a":1,"a":1,"a":1,"a":1}',
        '{"n":[1,2,3],"m":[1,2,3],"o":[1,2,4]}',
        '{"deep":{"deep":{"deep":{"deep":{"deep":true}}}}}',
    ]),
    st.tuples(
        st.sampled_from(['{"a":', '{"k":', '{"x":{"y":']),
        st.sampled_from(['[1,[2,[3]]]', '{"p":{"q":1}}', '"\\u0041"', '1.5e10', 'false']),
        st.sampled_from([',"b":', ',"z":']),
        st.sampled_from(['[1,[2,[3]]]', '{"p":{"q":1}}', '"\\u0041"', '1.5e10', 'false']),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
)

# Valid documents that json_validate should accept, covering all grammar
# productions plus whitespace variants and deep-but-legal nesting.
_validate_cases = st.one_of(
    st.sampled_from([
        '{"a":1}',
        '[true,false,null]',
        '{"s":"x","n":-1.5e-3,"b":true,"z":null,"arr":[],"obj":{}}',
        '  [ 1 , 2 , 3 ]  ',
        '\n\t{"k"\t:\r\n"v"}\t\n',
        '"\\uD83D\\uDE00"',
        '-0',
        '0',
        '1e309',
        '{"a":{"b":{"c":{"d":{"e":1}}}}}',
    ]),
    st.tuples(
        st.sampled_from(["", " ", "\n", "\t"]),
        st.lists(
            st.one_of(
                _strings,
                _numbers,
                st.sampled_from(["true", "false", "null"]),
                st.lists(st.just("1"), max_size=3).map(_arr_from_vals),
            ),
            max_size=5,
        ).map(_arr_from_vals),
        st.sampled_from(["", " ", "\n", "\t"]),
    ).map(lambda t: t[0] + t[1] + t[2]),
)

_documents = st.one_of(
    _documents,
    _serialize_string_cases,
    _equals_copy_cases,
    _validate_cases,
)

# ---------- improve_strategy: wrap valid docs so they actually reach the
# downstream serialize/equals/copy/validate routines instead of failing early
# in the parser. The prior run showed 0% coverage in json_serialize_string,
# json_serialize_to_buffer_r, json_value_deep_copy, json_value_equals, and
# json_validate -- meaning the harness likely only invokes those routines on
# documents that parse *successfully*. Bias the strategy toward documents that
# are guaranteed-valid JSON (so the parser accepts them and the downstream
# functions get called), while still keeping the malformed/edge cases for
# parser robustness.

# A guaranteed-valid value generator built from well-formed pieces only.
_valid_string = st.lists(
    st.one_of(_safe_chars, _escapes), max_size=8
).map(lambda cs: '"' + "".join(cs) + '"')

_valid_number = st.one_of(
    _numbers,
    st.sampled_from(["0", "-0", "1", "-1", "3.14", "1e10", "-2.5E-3", "1e309", "-1e309"]),
)

_valid_leaf = st.one_of(
    _valid_string,
    _valid_number,
    st.sampled_from(["true", "false", "null"]),
)

_valid_pairs = st.tuples(_valid_string, st.deferred(lambda: _valid_value)).map(
    lambda t: t[0] + ":" + t[1]
)

_valid_value = st.recursive(
    _valid_leaf,
    lambda children: st.one_of(
        st.lists(_valid_pairs, max_size=4).map(_obj_from_pairs),
        st.lists(children, max_size=4).map(_arr_from_vals),
    ),
    max_leaves=10,
)

# Wrap valid values with optional surrounding whitespace; these are the docs
# that should exercise serialize/copy/equals/validate end-to-end.
_valid_wrapped = st.tuples(
    st.sampled_from(["", " ", "\n", "\t", "\r\n"]),
    _valid_value,
    st.sampled_from(["", " ", "\n", "\t"]),
).map(lambda t: t[0] + t[1] + t[2])

# Crafted valid docs that specifically hit the uncovered functions with
# interesting shapes (deep copies, equal/unequal duplicates, string escaping).
_valid_targeted = st.one_of(
    st.sampled_from([
        # deep-copy / equals stress
        '{"a":{"b":{"c":{"d":{"e":[1,2,3]}}}},"f":{"b":{"c":{"d":{"e":[1,2,3]}}}}}',
        '[{"x":1},{"x":1},{"x":2}]',
        '{"k":"\\uD83D\\uDE00","k2":"\\uD83D\\uDE00","k3":"\\uD83D\\uDE01"}',
        '{"s":"\\u0000\\u001f\\u007f\\u0080\\u07FF\\u0800\\uFFFF"}',
        '{"esc":"\\"\\\\\\/\\b\\f\\n\\r\\t"}',
        '{"long":"' + "z" * 200 + '"}',
        '[[[[[[[[[[1]]]]]]]]]]',
        '{"a":1,"a":1,"a":1}',
        '{"a":1,"a":2,"a":3}',
        '{"nested":{"arr":[{"x":true},{"x":true}]}}',
        '{"u":"\\uD834\\uDD1E"}',
        '{"lone":"\\uD800"}',
        '[]',
        '{}',
        '0',
        '""',
        'true',
        'null',
    ]),
)

_documents = st.one_of(
    _documents,
    _valid_wrapped,
    _valid_targeted,
)

# ---------- improve_strategy (this run): the uncovered functions are only
# reached on *successfully parsed* documents, and the prior mix still drowned
# them in malformed/deep-nesting/edge cases that fail early. Add a dedicated
# "always valid" arm that builds documents guaranteed to parse, biased toward
# the downstream routines: every string is a legal JSON string (so
# json_serialize_string / _to_buffer_r run), objects deliberately repeat keys
# with equal and unequal values (json_value_equals / deep_copy), and shapes
# nest several levels (deep_copy / validate). This arm is OR'd in last so it
# gets a substantial share of examples without removing existing coverage.

# Legal JSON string guaranteed to parse and stress the serializer.
_ser_string = st.one_of(
    st.lists(st.one_of(_safe_chars, _escapes), max_size=12).map(
        lambda cs: '"' + "".join(cs) + '"'
    ),
    st.sampled_from([
        '"\\uD83D\\uDE00"',
        '"\\u0000\\u001f\\u007f"',
        '"\\"\\\\\\/\\b\\f\\n\\r\\t"',
        '"\\uD800"',
        '"\\uDC00\\uD800"',
        '""',
    ]),
)

_ser_number = st.sampled_from(
    ["0", "-0", "1", "-1", "3.14", "1e10", "-2.5E-3", "1e309", "-1e309", "123456789"]
)

_ser_leaf = st.one_of(_ser_string, _ser_number, st.sampled_from(["true", "false", "null"]))

# Object whose keys repeat with equal values (equals/copy hit the equal path).
def _dup_obj(inner):
    return '{"k":' + inner + ',"k":' + inner + '}'

def _dup_obj_diff(inner, other):
    return '{"k":' + inner + ',"k":' + other + '}'

_ser_pairs = st.tuples(_ser_string, st.deferred(lambda: _ser_value)).map(
    lambda t: t[0] + ":" + t[1]
)

_ser_value = st.recursive(
    _ser_leaf,
    lambda children: st.one_of(
        st.lists(_ser_pairs, max_size=4).map(_obj_from_pairs),
        st.lists(children, max_size=4).map(_arr_from_vals),
        children.map(_dup_obj),
        st.tuples(children, children).map(lambda t: _dup_obj_diff(t[0], t[1])),
    ),
    max_leaves=10,
)

_guaranteed_valid = st.tuples(
    st.sampled_from(["", " ", "\n", "\t", "\r\n"]),
    _ser_value,
    st.sampled_from(["", " ", "\n", "\t"]),
).map(lambda t: t[0] + t[1] + t[2])

# A guaranteed-valid object with duplicate keys and nested shared subtrees,
# specifically to drive equals / deep_copy / serialize on parsed input.
_guaranteed_valid_structured = st.tuples(
    _ser_value,
    _ser_value,
).map(lambda t: '{"a":' + t[0] + ',"b":' + t[1] + ',"a":' + t[0] + '}')

_documents = st.one_of(
    _documents,
    _guaranteed_valid,
    _guaranteed_valid_structured,
)

strategy = _documents
```