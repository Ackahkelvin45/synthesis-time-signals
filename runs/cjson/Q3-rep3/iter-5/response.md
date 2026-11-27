```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Primitive building blocks
# ---------------------------------------------------------------------------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                         '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f\\',
)

_control_chars = st.sampled_from(
    [chr(i) for i in range(0x00, 0x20)] + ["\x7f"]
)

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_hex_digits = st.sampled_from("0123456789abcdefABCDEF")


def _hex4():
    return st.tuples(*([_hex_digits] * 4)).map(lambda t: "".join(t))


_unicode_escape = st.tuples(st.just("\\u"), _hex4()).map(lambda t: t[0] + t[1])

_high_surrogate = st.integers(min_value=0xD800, max_value=0xDBFF)
_low_surrogate = st.integers(min_value=0xDC00, max_value=0xDFFF)


def _u_escape_from_cp(cp):
    return "\\u%04x" % cp


_lone_surrogate_escape = st.one_of(_high_surrogate, _low_surrogate).map(_u_escape_from_cp)
_paired_surrogate_escape = st.tuples(_high_surrogate, _low_surrogate).map(
    lambda t: _u_escape_from_cp(t[0]) + _u_escape_from_cp(t[1])
)

_string_atom = st.one_of(
    _safe_chars,
    _control_chars,
    _simple_escapes,
    _unicode_escape,
    _lone_surrogate_escape,
    _paired_surrogate_escape,
)

_string_body = st.lists(_string_atom, max_size=12).map(lambda xs: "".join(xs))

_string = st.tuples(st.just('"'), _string_body, st.just('"')).map(
    lambda t: t[0] + t[1] + t[2]
)

_unterminated_string = st.tuples(st.just('"'), _string_body).map(lambda t: t[0] + t[1])

_single_quoted_string = st.tuples(st.just("'"), _string_body, st.just("'")).map(
    lambda t: t[0] + t[1] + t[2]
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_nonzero_digits = st.text(alphabet="123456789", min_size=1, max_size=6)

_int_part = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"), st.text(alphabet="0123456789", max_size=6)).map(
        lambda t: t[0] + t[1]
    ),
)

_frac_part = st.tuples(st.just("."), _digits).map(lambda t: t[0] + t[1])

_exp_part = st.tuples(
    st.sampled_from("eE"),
    st.one_of(st.just(""), st.sampled_from("+-")),
    _digits,
).map(lambda t: t[0] + t[1] + t[2])

_optional_sign = st.one_of(st.just(""), st.just("-"))

_valid_number = st.tuples(
    _optional_sign,
    _int_part,
    st.one_of(st.just(""), _frac_part),
    st.one_of(st.just(""), _exp_part),
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_extreme_number = st.sampled_from(
    ["1e309", "-1e309", "1e-9999", "1E+9999", "0e0", "1e000000000000000000000",
     "9" * 40, "-" + "9" * 40, "1" + "0" * 100, "0." + "0" * 50 + "1"]
)

_malformed_number = st.sampled_from(
    ["+1", ".5", "-.5", "1.", "01", "-", "+", "--1", "1..2", "1e", "1e+", "1e-",
     "0x10", "0X1F", "NaN", "Infinity", "-Infinity", "1 2", "1abc", "0x", "1.e5"]
)

_number = st.one_of(_valid_number, _extreme_number, _malformed_number)

# ---------------------------------------------------------------------------
# Literals and malformed tokens
# ---------------------------------------------------------------------------

_literal = st.sampled_from(["true", "false", "null"])

_malformed_token = st.sampled_from(
    ["tru", "fals", "nul", "True", "FALSE", "NULL", "NaN", "Infinity", "-Infinity"]
)

# ---------------------------------------------------------------------------
# Recursive JSON values
# ---------------------------------------------------------------------------

_MAX_DEPTH = 1000

_key = st.one_of(_string, _single_quoted_string)

_leaf = st.one_of(
    _string,
    _unterminated_string,
    _single_quoted_string,
    _number,
    _literal,
    _malformed_token,
    _control_chars.map(lambda c: '"' + c + '"'),
)

_malformed_frag = st.sampled_from(
    ["", ",", ",,", ":", "::", "{", "}", "[", "]", '{"a"', '["', '{"a":',
     '{"a":,}', "[,]", "[1,]", '{"a":1,}', '"unterminated', "1,2", "{}extra"]
)


def _build_value(depth):
    if depth <= 0:
        return _leaf

    inner = st.deferred(lambda: _build_value(depth - 1))

    pair = st.tuples(_key, st.just(":"), inner).map(lambda t: t[0] + t[1] + t[2])
    pairs = st.lists(pair, min_size=1, max_size=3).map(lambda xs: ",".join(xs))
    obj_full = st.tuples(st.just("{"), pairs, st.just("}")).map(lambda t: t[0] + t[1] + t[2])
    obj_empty = st.just("{}")
    obj = st.one_of(obj_full, obj_empty)

    arr_items = st.lists(inner, min_size=1, max_size=3).map(lambda xs: ",".join(xs))
    arr_full = st.tuples(st.just("["), arr_items, st.just("]")).map(lambda t: t[0] + t[1] + t[2])
    arr_empty = st.just("[]")
    arr = st.one_of(arr_full, arr_empty)

    return st.one_of(inner, obj, arr, _malformed_frag)


_shallow_value = _build_value(4)


def _deep_nesting_strategy():
    def make(depth, opener, closer):
        return opener * depth + "0" + closer * depth

    return st.integers(min_value=900, max_value=1005).flatmap(
        lambda d: st.one_of(
            st.just(make(d, "[", "]")),
            st.just(make(d, '{"a":' , "}")),
        )
    )


_deep_value = _deep_nesting_strategy()

# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

_bom_prefixed = _shallow_value.map(lambda v: "\ufeff" + v)

_trailing_junk = st.tuples(
    _shallow_value,
    st.sampled_from(["abc", " 1 2", "\x00", "xyz", "[]", "{}", "null"]),
).map(lambda t: t[0] + t[1])

_nul_after = _shallow_value.map(lambda v: v + "\x00")

_valid_json = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(min_value=-10**6, max_value=10**6),
        st.floats(allow_nan=False, allow_infinity=False),
        st.text(max_size=10),
    ),
    lambda children: st.one_of(
        st.lists(children, max_size=3),
        st.dictionaries(st.text(max_size=5), children, max_size=3),
    ),
    max_leaves=20,
).map(json.dumps)

# ---------------------------------------------------------------------------
# Print / round-trip value generators (targets cJSON_Print*, cJSON_Compare)
# ---------------------------------------------------------------------------

_print_safe_string_chars = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\x00',
    ),
    max_size=8,
)

_print_string = st.one_of(
    _string,
    _print_safe_string_chars.map(lambda s: json.dumps(s)),
)

_print_number = st.one_of(
    _valid_number,
    st.floats(allow_nan=False, allow_infinity=False).map(
        lambda f: json.dumps(f) if f == f else "0"
    ),
    st.integers(min_value=-(2**53), max_value=2**53).map(str),
    st.sampled_from(["1e308", "-1e308", "5e-324", "1.7976931348623157e308",
                     "0.0", "-0.0", "1.5", "-1.5", "9007199254740992"]),
)

_print_leaf = st.one_of(
    _print_string,
    _print_number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

_print_value = st.recursive(
    _print_leaf,
    lambda children: st.one_of(
        st.lists(children, max_size=4).map(
            lambda xs: "[" + ",".join(xs) + "]"
        ),
        st.lists(
            st.tuples(_print_string, children), max_size=4
        ).map(
            lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}"
        ),
    ),
    max_leaves=30,
)

_print_roundtrip = _print_value.flatmap(
    lambda v: st.one_of(
        st.just(v),
        st.just(v + v),
        st.just("[" + v + "," + v + "]"),
        st.just('{"a":' + v + ',"b":' + v + "}"),
    )
)

_print_string_stress = st.lists(
    st.one_of(
        st.sampled_from(["\\n", "\\t", "\\\"", "\\\\", "\\/", "\\u0041",
                         "\\u00e9", "\\u4e2d", "\\ud83d\\ude00"]),
        _print_safe_string_chars,
    ),
    max_size=10,
).map(lambda xs: '"' + "".join(xs) + '"').map(
    lambda s: "[" + s + "," + s + "]"
)

_print_only = _print_value.map(lambda v: v)

_valid_printable = st.one_of(
    _print_value,
    _print_value.map(lambda v: "[" + v + "]"),
    _print_value.map(lambda v: '{"k":' + v + "}"),
)

_compare_pair = _print_value.flatmap(
    lambda v: st.one_of(
        st.just(v + "\n" + v),
        st.just(v + "\n" + v + " "),
        st.just("[" + v + "]\n[" + v + "]"),
    )
)

# ---------------------------------------------------------------------------
# Printing / comparison driver
# ---------------------------------------------------------------------------

_print_object = st.lists(
    st.tuples(_print_string, _print_value), min_size=1, max_size=6
).map(lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}")

_print_array = st.lists(_print_value, min_size=1, max_size=6).map(
    lambda xs: "[" + ",".join(xs) + "]"
)

_print_nested = _print_value.flatmap(
    lambda v: st.one_of(
        st.just('{"outer":' + v + ',"inner":' + v + "}"),
        st.just("[" + v + ",[" + v + "]," + v + "]"),
        st.just('{"a":[' + v + '],"b":{"c":' + v + "}}"),
    )
)

_print_string_ptr_driver = st.lists(
    st.one_of(
        st.just('"\\""'),
        st.just('"\\\\"'),
        st.just('"\\n\\t\\r\\b\\f"'),
        st.just('"\\u0000"'),
        st.just('"\\u001f"'),
        st.just('"\\u007f"'),
        st.just('"\\u00e9"'),
        st.just('"\\u4e2d"'),
        st.just('"\\ud83d\\ude00"'),
        _print_safe_string_chars.map(lambda s: json.dumps(s)),
    ),
    min_size=1,
    max_size=8,
).map(lambda xs: "[" + ",".join(xs) + "]")


def _print_driver():
    doc = st.one_of(
        _print_value,
        _print_object,
        _print_array,
        _print_nested,
        _print_string_ptr_driver,
    )

    def wrap(v):
        return st.one_of(
            st.just(v),
            st.just(v + "\n" + v),
            st.just(v + " " + v),
        )

    return doc.flatmap(wrap)


_print_driver_strategy = _print_driver()

# ---------------------------------------------------------------------------
# IMPROVEMENT: guaranteed-valid top-level documents that reach print/compare
# ---------------------------------------------------------------------------
# The uncovered functions (print_value, print_string_ptr, print_number,
# print_object, cJSON_Compare) require the input to parse successfully first.
# The previous strategy biased toward malformed fragments which the parser
# rejects before reaching print/compare.  Here we generate documents that are
# ALWAYS valid JSON, with top-level objects/arrays, deep nesting within the
# parse limit, and every string-escape / number class represented.

# A single guaranteed-valid JSON string literal with interesting escapes.
_valid_string_literal = st.one_of(
    st.just('"\\""'),
    st.just('"\\\\"'),
    st.just('"\\n\\t\\r\\b\\f"'),
    st.just('"\\u0000"'),
    st.just('"\\u001f"'),
    st.just('"\\u007f"'),
    st.just('"\\u00e9"'),
    st.just('"\\u4e2d"'),
    st.just('"\\ud83d\\ude00"'),
    st.just('"\\ud83d\\ude00\\ud83d\\ude00"'),
    _print_safe_string_chars.map(json.dumps),
)

# A guaranteed-valid JSON number literal spanning the double range.
_valid_number_literal = st.one_of(
    _valid_number,
    st.floats(allow_nan=False, allow_infinity=False).map(json.dumps),
    st.integers(min_value=-(2**53), max_value=2**53).map(str),
    st.sampled_from(["1e308", "-1e308", "5e-324", "1.7976931348623157e308",
                     "0.0", "-0.0", "1.5", "-1.5", "9007199254740992",
                     "1e-308", "123456789012345678"]),
)

_valid_scalar = st.one_of(
    _valid_string_literal,
    _valid_number_literal,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

# A guaranteed-valid JSON value (recursive), built from valid literals only.
_valid_json_value = st.recursive(
    _valid_scalar,
    lambda children: st.one_of(
        st.lists(children, max_size=4).map(lambda xs: "[" + ",".join(xs) + "]"),
        st.lists(
            st.tuples(_valid_string_literal, children), max_size=4
        ).map(lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}"),
    ),
    max_leaves=20,
)

# Guaranteed-valid top-level documents: object / array / scalar.
_valid_document = st.one_of(
    _valid_json_value,
    st.lists(_valid_json_value, min_size=1, max_size=6).map(
        lambda xs: "[" + ",".join(xs) + "]"
    ),
    st.lists(
        st.tuples(_valid_string_literal, _valid_json_value), min_size=1, max_size=6
    ).map(lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}"),
)

# Deep-but-valid nesting within cJSON's default parse limit (1000), to
# exercise recursion in print_value / print_object / print_array.
_deep_valid = st.integers(min_value=1, max_value=900).flatmap(
    lambda d: st.one_of(
        st.just("[" * d + "0" + "]" * d),
        st.just('{"a":' * d + "0" + "}" * d),
        st.just("[" * d + '"x"' + "]" * d),
    )
)

# Duplicate a valid document so cJSON_Compare is invoked on equal values.
_valid_compare = _valid_document.flatmap(
    lambda v: st.one_of(
        st.just(v + "\n" + v),
        st.just(v + " " + v),
        st.just("[" + v + "]\n[" + v + "]"),
    )
)

# A document containing every escape class, to drive all print_string_ptr
# branches, embedded in a valid top-level array.
_all_escapes_doc = st.just(
    "[" + ",".join([
        '"\\""', '"\\\\"', '"\\n\\t\\r\\b\\f"',
        '"\\u0000"', '"\\u001f"', '"\\u007f"',
        '"\\u00e9"', '"\\u4e2d"', '"\\ud83d\\ude00"',
    ]) + "]"
)

# A document with a full sweep of number formats for print_number.
_all_numbers_doc = st.just(
    "[" + ",".join([
        "0", "-0", "1", "-1", "1.5", "-1.5",
        "1e308", "-1e308", "5e-324",
        "1.7976931348623157e308", "9007199254740992",
        "1e-308", "123456789012345678",
    ]) + "]"
)

# A large flat object to exercise print_object iteration over many keys.
_large_object_doc = st.lists(
    st.tuples(_valid_string_literal, _valid_scalar), min_size=1, max_size=20
).map(lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}")

# A large flat array to exercise print_value dispatch over many elements.
_large_array_doc = st.lists(
    _valid_scalar, min_size=1, max_size=20
).map(lambda xs: "[" + ",".join(xs) + "]")

# Combine print-focused drivers; every branch here parses successfully.
_print_focused = st.one_of(
    _valid_document,
    _deep_valid,
    _valid_compare,
    _all_escapes_doc,
    _all_numbers_doc,
    _large_object_doc,
    _large_array_doc,
)

strategy = st.one_of(
    _shallow_value,
    _deep_value,
    _bom_prefixed,
    _trailing_junk,
    _nul_after,
    _valid_json,
    _malformed_token,
    _malformed_number,
    _unterminated_string,
    _single_quoted_string,
    _string,
    _print_roundtrip,
    _print_string_stress,
    _valid_printable,
    _compare_pair,
    _print_driver_strategy,
    _print_focused,
)
```