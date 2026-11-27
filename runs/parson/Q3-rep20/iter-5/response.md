```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")
_hex4 = st.tuples(_hex, _hex, _hex, _hex).map(lambda t: "".join(t))

# escape sequences valid in JSON strings
_esc_simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_esc_unicode = _hex4.map(lambda h: "\\u" + h)
_esc_unicode_interesting = st.sampled_from([
    "\\u0000", "\\u0001", "\\u001f", "\\u007f",
    "\\ud800", "\\udfff", "\\ud800\\udc00", "\\udbff\\udfff",
    "\\uD834\\uDD1E", "\\uFFFF", "\\uFFFE", "\\u00e9",
])
_esc = st.one_of(_esc_simple, _esc_unicode, _esc_unicode_interesting)

# safe code points: anything except " \ and control chars 0x00-0x1F
_safecp = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                        '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_string_piece = st.one_of(_esc, _safecp)
_string_body = st.lists(_string_piece, max_size=8).map("".join)

def _q(s):
    return '"' + s + '"'

_string = _string_body.map(_q)

# ---------- numbers ----------

_digit = st.integers(min_value=0, max_value=9).map(str)
_nonzero = st.integers(min_value=1, max_value=9).map(str)

def _int_str():
    return st.one_of(
        st.just("0"),
        st.tuples(_nonzero, st.lists(_digit, max_size=8).map("".join)).map(lambda t: t[0] + t[1]),
    )

def _frac_str():
    return st.tuples(st.just("."), st.lists(_digit, min_size=1, max_size=8).map("".join)).map(
        lambda t: t[0] + t[1]
    )

def _exp_str():
    return st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.lists(_digit, min_size=1, max_size=4).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])

_number_normal = st.tuples(
    st.sampled_from(["", "-"]),
    _int_str(),
    st.one_of(st.none(), _frac_str()),
    st.one_of(st.none(), _exp_str()),
).map(lambda t: t[0] + t[1] + (t[2] or "") + (t[3] or ""))

# extreme magnitudes / exponents (overflow -> rejected, but interesting)
_number_extreme = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-309", "1e-400", "1E+999", "1e0000000000000000001",
    "9" * 400, "-" + "9" * 400, "0." + "0" * 400 + "1",
    "1.7976931348623157e308", "1.7976931348623159e308",
    "2.2250738585072014e-308", "5e-324", "1e-324",
    "1234567890123456789012345678901234567890",
    "-0", "-0.0", "0e0", "0E-0", "1e01", "1E+01",
])

# near-valid / lenient numbers (leading +, .5, 1., lone -, etc.)
_number_malformed = st.sampled_from([
    "-", "+", "+1", ".5", "-.5", "1.", "01", "00", "-01", "+.5",
    "-", "-.", "1e", "1e+", "1e-", "1..2", "1.2.3", "--1", "1e1e1",
    ".", "+.", "1e309abc", "0x10", "NaN", "Infinity", "-Infinity",
])

_number = st.one_of(
    _number_normal, _number_extreme, _number_malformed,
    st.one_of(_number_normal, _number_extreme),
)

# ---------- whitespace ----------

_ws = st.sampled_from(["", "", "", " ", "\t", "\n", "\r", " \n\t ", "\r\n"])

# ---------- recursive value ----------

_leaf = st.one_of(
    _string,
    _number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

def _obj_from_pairs(pairs):
    return "{" + ",".join(pairs) + "}"

def _arr_from_vals(vals):
    return "[" + ",".join(vals) + "]"

def _pair(value_str):
    # pair: STRING ':' value
    key = _string
    return st.tuples(key, _ws, st.just(":"), _ws, st.just(value_str)).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

# Build the recursive strategy using st.recursive over strings.
# We use a composite to keep recursion structured.

@st.composite
def _value(draw, depth):
    # depth here is "budget"; leaf or recurse
    if depth <= 0:
        return draw(_leaf)
    choice = draw(st.integers(min_value=0, max_value=3))
    if choice == 0:
        return draw(_leaf)
    elif choice == 1:
        # array
        n = draw(st.integers(min_value=0, max_value=4))
        vals = [draw(_value(depth - 1)) for _ in range(n)]
        return _arr_from_vals(vals)
    elif choice == 2:
        # object
        n = draw(st.integers(min_value=0, max_value=4))
        pairs = []
        for _ in range(n):
            k = draw(_string)
            v = draw(_value(depth - 1))
            pairs.append(k + draw(_ws) + ":" + draw(_ws) + v)
        return _obj_from_pairs(pairs)
    else:
        # duplicate-key object (expect rejection) or empty
        if draw(st.booleans()):
            return "{}"
        k = draw(_string)
        v1 = draw(_value(depth - 1))
        v2 = draw(_value(depth - 1))
        return "{" + k + ":" + v1 + "," + k + ":" + v2 + "}"

_value_strategy = _value(3)

# ---------- deep nesting near the 2048 cap ----------

def _deep(depth, opener, closer, inner):
    # build nested arrays/objects to a given depth
    return opener * depth + inner + closer * depth

_deep_depth = st.one_of(
    st.integers(min_value=1, max_value=16),
    st.integers(min_value=2000, max_value=2050),
    st.integers(min_value=2048, max_value=2048),
    st.integers(min_value=2049, max_value=2100),
    st.sampled_from([2047, 2048, 2049, 2050, 4096]),
)

_deep_input = st.tuples(
    _deep_depth,
    st.sampled_from([
        ("[", "]", "0"),
        ("[", "]", '""'),
        ("{", "}", '"k":0'),
        ("[", "]", "[]"),
        ("{", "}", "{}"),
    ]),
).map(lambda t: _deep(t[0], t[1][0], t[1][1], t[1][2]))

# ---------- near-valid malformed ----------

_malformed = st.sampled_from([
    # double commas / trailing commas
    "[,]", "[1,,2]", "[1,]", "[,1]", "[1,2,]", '{"a":1,}', '{"a":1,,}',
    '{,}', '{"a":1,"b":2,}',
    # missing colons
    '{"a" 1}', '{"a"}', '{"a":}', '{"a"::1}', '{:1}', '{"a":1 "b":2}',
    # unterminated strings
    '"abc', '{"a": "b', '["x', '"', '{"a":"b}',
    # leading + / .5 / 01
    "+1", ".5", "01", "-.5", "1.", "+.5", "-", "-.",
    # brackets mismatched
    "[}", "{]", "[[[]]", "{{}}", "[1,2", '{"a":1', "]",
    # trailing content (accepted by parser)
    "1abc", "1 garbage", "[]xyz", "trueXYZ", "null!", '{}extra',
    # stray colons/commas
    ":", ",", "::", ",,", "[] ,", "{} :",
    # nested malformed
    '[{"a":}]', '{"a":[1,]}', '[{},{]',
    # whitespace weirdness
    "  [ 1 , 2 ]  ", "\n{\n}\n", "\t[]\t",
    # empty / whitespace-only
    "", " ", "\n\t\r", "   ",
])

# ---------- top-level assembly ----------

_top = st.one_of(
    _value_strategy,
    _deep_input,
    _malformed,
    # empty containers
    st.just("{}"),
    st.just("[]"),
    st.just(" {} "),
    st.just(" [] "),
    # trailing content after a complete value (accepted)
    st.tuples(_value_strategy, st.sampled_from(["x", " garbage", "}]", "\nnull"])).map(
        lambda t: t[0] + t[1]
    ),
    # leading whitespace
    st.tuples(_ws, _value_strategy, _ws).map(lambda t: t[0] + t[1] + t[2]),
)

# ---------- improve_strategy: bias toward uncovered serialize/copy/equals/validate paths ----------

# Strings with tricky content to exercise json_serialize_string escaping
# (control chars, quotes, backslashes, unicode, surrogates, long runs).
_serialize_string = st.one_of(
    st.sampled_from([
        '""', '"a"', '"\\u0000"', '"\\u001f"', '"\\ud834\\udd1e"',
        '"\\ud800"', '"\\udfff"', '"\\"\\\\\\/\\b\\f\\n\\r\\t"',
        '"' + "a" * 200 + '"', '"' + "\\n" * 50 + '"',
        '"\\u00e9\\u00e8\\u00ea"', '"\\uffff"', '"\\ufffe"',
    ]),
    _string_body.map(lambda s: _q(s)),
)

# Values designed to round-trip through serialize/copy/equals.
_roundtrip_leaf = st.one_of(
    _serialize_string,
    _number_normal,
    st.just("true"), st.just("false"), st.just("null"),
)

@st.composite
def _roundtrip_value(draw, depth):
    if depth <= 0:
        return draw(_roundtrip_leaf)
    choice = draw(st.integers(min_value=0, max_value=2))
    if choice == 0:
        return draw(_roundtrip_leaf)
    elif choice == 1:
        n = draw(st.integers(min_value=0, max_value=4))
        return "[" + ",".join(draw(_roundtrip_value(depth - 1)) for _ in range(n)) + "]"
    else:
        n = draw(st.integers(min_value=0, max_value=4))
        parts = []
        for _ in range(n):
            k = draw(_serialize_string)
            v = draw(_roundtrip_value(depth - 1))
            parts.append(k + ":" + v)
        return "{" + ",".join(parts) + "}"

_roundtrip = _roundtrip_value(3)

# Valid documents (json_validate should accept) plus a few near-valid ones.
_validate_valid = st.one_of(
    _roundtrip,
    st.just("{}"), st.just("[]"), st.just("null"), st.just("true"),
    st.just("0"), st.just("-0.0"), st.just('"\\u0000"'),
    st.tuples(_ws, _roundtrip, _ws).map(lambda t: t[0] + t[1] + t[2]),
)

# Documents that should fail json_validate (to exercise rejection branches).
_validate_invalid = st.sampled_from([
    "", " ", "\n", "{", "}", "[", "]", '{"a"}', '{"a":}',
    "[1,]", "[,1]", '{"a":1,}', "01", "+1", ".5", "1.",
    '"abc', "truefalse", "nul", "tru", "fals",
    "[1 2]", '{"a" 1}', '{"a":1 "b":2}',
    "1e", "1e+", "-", "-.", "NaN", "Infinity",
])

# ---------- targeted drivers for the uncovered functions ----------
# These directly target the five functions still at 0% branch coverage by
# exercising their distinctive inputs: serialize-string escaping edge cases,
# deep copy / equals over rich structures, and validate over valid+invalid.

# Strings that stress json_serialize_string's escape/unicode branches.
_serialize_stress = st.one_of(
    # every simple escape and a sample of unicode escapes
    _esc,
    # raw control chars cannot appear in valid JSON, but try the escaped forms
    st.sampled_from([
        '"\\u0000\\u0001\\u0002\\u001f"',
        '"\\u007f\\u0080\\u009f"',
        '"\\ud800\\udc00\\udbff\\udfff"',
        '"\\ud834\\udd1e\\uD834\\uDD1E"',
        '"\\uFFFF\\uFFFE\\uFFFD"',
        '"\\"\\"\\"\\"\\"\\""',
        '"' + "\\\\" * 100 + '"',
        '"' + "\\/" * 100 + '"',
        '"' + "\\t\\r\\n\\b\\f" * 20 + '"',
        '"' + "é" * 300 + '"',
        '"' + "\\u00e9" * 100 + '"',
        '"\\u0000' + "a" * 100 + '\\u0000"',
    ]),
    _string_body.map(lambda s: _q(s)),
)

# Rich structures that exercise deep-copy and equals over every node kind.
@st.composite
def _copy_equals_value(draw, depth):
    if depth <= 0:
        return draw(st.one_of(_serialize_stress, _number_normal,
                              st.just("true"), st.just("false"), st.just("null")))
    choice = draw(st.integers(min_value=0, max_value=3))
    if choice == 0:
        return draw(st.one_of(_serialize_stress, _number_normal,
                              st.just("true"), st.just("false"), st.just("null")))
    elif choice == 1:
        n = draw(st.integers(min_value=0, max_value=5))
        return "[" + ",".join(draw(_copy_equals_value(depth - 1)) for _ in range(n)) + "]"
    elif choice == 2:
        n = draw(st.integers(min_value=0, max_value=5))
        parts = []
        for _ in range(n):
            k = draw(_serialize_stress)
            v = draw(_copy_equals_value(depth - 1))
            parts.append(k + ":" + v)
        return "{" + ",".join(parts) + "}"
    else:
        # object with a repeated key (exercises equals on duplicate keys)
        k = draw(_serialize_stress)
        v1 = draw(_copy_equals_value(depth - 1))
        v2 = draw(_copy_equals_value(depth - 1))
        return "{" + k + ":" + v1 + "," + k + ":" + v2 + "}"

_copy_equals = _copy_equals_value(3)

# Valid docs guaranteed to parse so validate's accept branch is hit.
_valid_accept = st.one_of(
    _copy_equals,
    _roundtrip,
    st.just("{}"), st.just("[]"), st.just("null"), st.just("true"),
    st.just("false"), st.just("0"), st.just("-1.5e10"),
    st.just('"\\u0000"'), st.just('"\\ud834\\udd1e"'),
    st.tuples(_ws, _copy_equals, _ws).map(lambda t: t[0] + t[1] + t[2]),
)

# Invalid docs guaranteed to fail so validate's reject branch is hit.
_invalid_reject = st.sampled_from([
    "", " ", "\n", "{", "}", "[", "]", '{"a"}', '{"a":}',
    "[1,]", "[,1]", '{"a":1,}', "01", "+1", ".5", "1.",
    '"abc', "truefalse", "nul", "tru", "fals",
    "[1 2]", '{"a" 1}', '{"a":1 "b":2}',
    "1e", "1e+", "-", "-.", "NaN", "Infinity",
    '"\\ud800"', '"\\udc00"', "/*c*/", "//c", "[]]", "{}}",
])

# ---------- serialize/copy/equals/validate targeted combinators ----------
# Build documents that are guaranteed to be valid so the parser produces a
# tree that json_serialize_*, json_value_deep_copy and json_value_equals can
# then walk. Combine a valid tree with string-heavy leaves and duplicate keys.

# A valid string value whose *content* forces every escape branch in
# json_serialize_string: control chars, quote, backslash, solidus, and
# non-ASCII / surrogate pairs (via \\u escapes, which are valid JSON).
_serialize_leaf_string = st.one_of(
    st.just('"\\u0000"'),
    st.just('"\\u0001\\u0002\\u0003\\u0004\\u0005\\u0006\\u0007"'),
    st.just('"\\u000b\\u000c\\u000e\\u000f\\u0010\\u0011\\u0012\\u0013"'),
    st.just('"\\u0014\\u0015\\u0016\\u0017\\u0018\\u0019\\u001a\\u001b"'),
    st.just('"\\u001c\\u001d\\u001e\\u001f\\u007f"'),
    st.just('"\\"\\\\\\/"'),
    st.just('"\\b\\f\\n\\r\\t"'),
    st.just('"\\u00e9\\u00e8\\u00ea\\u00eb"'),
    st.just('"\\u20ac\\u2603\\u2764"'),
    st.just('"\\ud834\\udd1e"'),
    st.just('"\\udbff\\udfff"'),
    st.just('"\\ud83d\\ude00"'),
    st.just('"\\uffff"'),
    st.just('"\\ufffe"'),
    st.just('"' + "a" * 500 + '"'),
    st.just('"' + "\\n" * 200 + '"'),
    st.just('"' + "\\u0000" * 100 + '"'),
    _serialize_string,
)

@st.composite
def _serialize_tree(draw, depth):
    """A guaranteed-valid JSON value built to maximize serialize branches."""
    if depth <= 0:
        return draw(st.one_of(
            _serialize_leaf_string,
            _number_normal,
            st.just("true"), st.just("false"), st.just("null"),
        ))
    choice = draw(st.integers(min_value=0, max_value=3))
    if choice == 0:
        return draw(st.one_of(
            _serialize_leaf_string,
            _number_normal,
            st.just("true"), st.just("false"), st.just("null"),
        ))
    elif choice == 1:
        n = draw(st.integers(min_value=0, max_value=6))
        return "[" + ",".join(draw(_serialize_tree(depth - 1)) for _ in range(n)) + "]"
    elif choice == 2:
        n = draw(st.integers(min_value=0, max_value=6))
        parts = []
        for _ in range(n):
            k = draw(_serialize_leaf_string)
            v = draw(_serialize_tree(depth - 1))
            parts.append(k + ":" + v)
        return "{" + ",".join(parts) + "}"
    else:
        # duplicate keys: json_value_equals must compare duplicate-key handling
        k = draw(_serialize_leaf_string)
        v1 = draw(_serialize_tree(depth - 1))
        v2 = draw(_serialize_tree(depth - 1))
        return "{" + k + ":" + v1 + "," + k + ":" + v2 + "}"

_serialize_tree_doc = _serialize_tree(3)

# Objects whose keys are equal after unescaping but differ textually — this
# forces json_value_equals to compare decoded key strings, not raw bytes.
_equals_key_variants = st.sampled_from([
    '{"a":1,"\\u0061":2}',
    '{"\\u0061":1,"a":2}',
    '{"\\u00e9":1,"é":2}',
    '{"\\ud834\\udd1e":1,"\\uD834\\uDD1E":2}',
    '{"x":[1,2,{"y":null}],"x":[1,2,{"y":null}]}',
    '{"k":1.0,"k":1.0}',
    '{"k":1e0,"k":1.0}',
    '{"k":-0,"k":0}',
    '[1,2,3]',
    '[[],[[]],[[[]]]]',
    '{"a":{"b":{"c":{"d":[]}}}}',
])

# Valid docs that specifically exercise copy/equals/validate accept paths.
_improved = st.one_of(
    # keep the broad top-level coverage
    _top,
    # targeted drivers for the five functions still at 0% branches
    _serialize_stress,
    _copy_equals,
    _valid_accept,
    _invalid_reject,
    # round-trip and validate-oriented documents
    _roundtrip,
    _validate_valid,
    _validate_invalid,
    # NEW: guaranteed-valid serialize/copy/equals trees
    _serialize_tree_doc,
    _equals_key_variants,
    # NEW: wrap valid trees in whitespace to also hit validate's ws handling
    st.tuples(_ws, _serialize_tree_doc, _ws).map(lambda t: t[0] + t[1] + t[2]),
)

# ---------- improve_strategy: bias toward the five 0%-coverage functions ----------
# The previous run showed json_serialize_string, json_serialize_to_buffer_r,
# json_value_deep_copy, json_value_equals and json_validate still at 0%.
# Likely causes: (a) the harness only calls these on documents that fully
# parse, so malformed-heavy sampling starves them; (b) serialize-to-buffer
# needs long outputs (buffer growth / flush branches); (c) deep-copy and
# equals need structurally rich trees.  We therefore add a heavily weighted
# guaranteed-valid driver, plus very large documents, plus more key-aliasing
# cases for equals.

# Long, guaranteed-valid documents to exercise serialize_to_buffer_r growth.
_long_string_leaf = st.one_of(
    st.just('"' + "x" * 4000 + '"'),
    st.just('"' + "\\n" * 2000 + '"'),
    st.just('"' + "\\u00e9" * 1000 + '"'),
    st.just('"' + "\\ud834\\udd1e" * 500 + '"'),
    st.just('"' + "\\u0000" * 1000 + '"'),
    _serialize_leaf_string,
)

@st.composite
def _big_serialize_tree(draw):
    n = draw(st.integers(min_value=50, max_value=300))
    parts = []
    for _ in range(n):
        if draw(st.booleans()):
            parts.append(draw(_long_string_leaf))
        else:
            parts.append(draw(_number_normal))
    return "[" + ",".join(parts) + "]"

@st.composite
def _big_object(draw):
    n = draw(st.integers(min_value=50, max_value=300))
    parts = []
    for _ in range(n):
        k = draw(_serialize_leaf_string)
        v = draw(st.one_of(_long_string_leaf, _number_normal,
                           st.just("true"), st.just("false"), st.just("null")))
        parts.append(k + ":" + v)
    return "{" + ",".join(parts) + "}"

_big_valid = st.one_of(_big_serialize_tree(), _big_object())

# Guaranteed-valid documents of every shape, to feed the parse->walk pipeline.
_guaranteed_valid = st.one_of(
    _serialize_tree_doc,
    _roundtrip,
    _copy_equals,
    _big_valid,
    st.tuples(_ws, _serialize_tree_doc, _ws).map(lambda t: t[0] + t[1] + t[2]),
    st.tuples(_ws, _big_valid, _ws).map(lambda t: t[0] + t[1] + t[2]),
)

# Extra equals-key aliasing cases (same decoded key, different encoding).
_equals_key_extra = st.sampled_from([
    '{"a\\u0000":1,"a\\u0000":2}',
    '{"\\u0000":1,"\\u0000":2}',
    '{"\\/":1,"/":2}',
    '{"\\b":1,"\\u0008":2}',
    '{"\\t":1,"\\u0009":2}',
    '{"\\n":1,"\\u000a":2}',
    '{"\\r":1,"\\u000d":2}',
    '{"\\f":1,"\\u000c":2}',
    '{"\\"":1,"\\u0022":2}',
    '{"\\\\":1,"\\u005c":2}',
    '{"":1,"":2}',
    '{"k":[{"a":1}],"k":[{"a":1}]}',
    '{"k":{"a":[1,2,3]},"k":{"a":[1,2,3]}}',
    '[[1,[2,[3,[4]]]],[[1,[2,[3,[4]]]]]]',
])

# Final improved strategy: keep broad coverage but heavily weight
# guaranteed-valid documents so the walk functions are exercised.
strategy = st.one_of(
    # ~half weight on guaranteed-valid inputs
    _guaranteed_valid,
    _guaranteed_valid,
    # targeted drivers
    _serialize_stress,
    _serialize_tree_doc,
    _equals_key_variants,
    _equals_key_extra,
    _valid_accept,
    _invalid_reject,
    _validate_valid,
    _validate_invalid,
    # broad coverage
    _top,
)
```