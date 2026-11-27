```python
from hypothesis import strategies as st
import json

# ---------- building blocks ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    uni = st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet=_hex, min_size=4, max_size=4),
    )
    return st.one_of(simple, uni)

def _safe_char():
    # printable ASCII excluding quote and backslash
    return st.characters(
        blacklist_categories=("Cs", "Cc"),
        blacklist_characters='"\\',
    )

# string body: mix of safe chars, escapes, control bytes, NUL
_string_body = st.recursive(
    st.one_of(
        _safe_char(),
        _esc(),
        st.sampled_from(["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"]),
    ),
    lambda children: st.one_of(
        st.lists(children, min_size=1, max_size=8).map("".join),
    ),
    max_leaves=20,
)

def _string():
    return st.builds(lambda body: '"' + body + '"', _string_body)

# numbers: valid and edge cases
_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda s: "-" + s, st.just("0")),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=-(10**18), max_value=-1).map(str),
    # leading zeros (accepted by parser)
    st.builds(lambda d, r: "0" + d + r,
              st.sampled_from("0123456789"),
              st.text(alphabet="0123456789", max_size=5)),
    # hex (accepted)
    st.builds(lambda s: "0x" + s,
              st.text(alphabet=_hex, min_size=1, max_size=8)),
)

_frac = st.one_of(
    st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6)),
    st.just("."),  # trailing dot accepted
)

_exp = st.builds(
    lambda e, s, d: e + s + d,
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=4),
)

def _number():
    base = _int_part
    with_frac = st.tuples(base, _frac).map(lambda t: t[0] + t[1])
    with_exp = st.tuples(base, _exp).map(lambda t: t[0] + t[1])
    both = st.tuples(base, _frac, _exp).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(base, with_frac, with_exp, both)

# extreme magnitudes
_extreme_numbers = st.sampled_from([
    "1e309", "-1e309", "1e999999", "-1e999999",
    "1.7976931348623157e309",
    "1e-999999", "-1e-999999",
    "0e0", "0.0e0",
    "123456789012345678901234567890",
])

# malformed number-ish
_bad_numbers = st.sampled_from([
    "-", "+1", ".5", "-.5", "01", "00", "1e", "1e+", "1e-",
    "--1", "+-1", "1.2.3", "0x", "0xG", "1..2",
])

# ---------- recursive value ----------

def _value_strategy(depth_children):
    return st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
        depth_children,
    )

def _ws():
    return st.text(alphabet=" \t\n\r", max_size=3)

def _pair(value_strat):
    return st.tuples(_string(), _ws(), st.just(":"), _ws(), value_strat).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

def _obj(value_strat):
    empty = st.just("{}")
    nonempty = st.tuples(
        st.just("{"),
        st.lists(_pair(value_strat), min_size=1, max_size=6).map(lambda ps: ",".join(ps)),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(empty, nonempty)

def _arr(value_strat):
    empty = st.just("[]")
    nonempty = st.tuples(
        st.just("["),
        st.lists(value_strat, min_size=1, max_size=6).map(lambda xs: ",".join(xs)),
        st.just("]"),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(empty, nonempty)

# recursive with modest default depth
_value = st.recursive(
    st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
    ),
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=40,
)

# ---------- depth-targeted generator near 1000 ----------

def _deep(depth, opener, closer):
    return st.just(opener * depth + "0" + closer * depth)

_deep_arrays = st.integers(min_value=990, max_value=1005).map(
    lambda d: "[" * d + "0" + "]" * d
)
_deep_objects = st.integers(min_value=990, max_value=1005).map(
    lambda d: '{"a":' * d + "0" + "}" * d
)

# ---------- malformed "near valid" ----------

_malformed = st.sampled_from([
    '{"a":1,}',           # trailing comma in obj
    '[1,2,]',             # trailing comma in arr
    '{"a" 1}',            # missing colon
    '{"a":}',             # missing value
    '[,]',                # double comma
    '[1,,2]',             # double comma
    '{"a":1,, }',
    '"unterminated',      # unterminated string
    "'single'",           # single quotes
    '{a:1}',              # unquoted key
    '{"a":1',             # unterminated obj
    '[1,2',               # unterminated arr
    '{"a":"\\ud800"}',    # lone surrogate
    '{"a":"\\uZZZZ"}',    # invalid escape
    '{"a":"\\q"}',        # invalid escape
    'NaN',
    'Infinity',
    '-Infinity',
    'tru',
    'nul',
    '',
    '   ',
    '\x00',
    '\ufeff{"a":1}',      # BOM prefix (accepted)
    '1abc',               # trailing content (accepted)
    '1 2',                # two values (accepted)
    '\x00{"a":1}',        # NUL prefix
    '{"a":1}\x00',        # NUL suffix
])

# ---------- print/compare exercise values ----------

# Values designed to exercise print_value / print_number / print_string_ptr /
# print_object / cJSON_Compare paths. Includes floats, negative numbers,
# nested objects, arrays of strings, and duplicate keys for compare.
_print_exercise = st.one_of(
    st.builds(
        lambda n: '{"n":' + n + ',"s":"x","a":[1,2,3],"o":{"k":"v"}}',
        st.sampled_from([
            "0", "-0", "1", "-1", "1.5", "-1.5",
            "1e10", "-1e10", "1e-10", "3.141592653589793",
            "1.7976931348623157e308", "5e-324",
            "0.1", "0.2", "0.30000000000000004",
            "123456789", "-987654321", "1.0", "-0.0",
        ]),
    ),
    st.builds(
        lambda a, b: '{"a":' + a + ',"a":' + b + '}',
        st.sampled_from(["1", "1.0", "0", "-0", "true", "false", "null", '"x"', '"x"', '[]', '{}']),
        st.sampled_from(["1", "1.0", "0", "-0", "true", "false", "null", '"x"', '"y"', '[]', '{}']),
    ),
    st.builds(
        lambda s: '{"s":' + s + ',"t":' + s + '}',
        _string(),
    ),
)

# ---------- top-level combination ----------

_ws_top = st.text(alphabet=" \t\n\r", max_size=4)

def _with_ws(s):
    return st.tuples(_ws_top, st.just(s), _ws_top).map(lambda t: t[0] + t[1] + t[2])

# Wrapper that forces the parser to also exercise print_* and Compare paths
# by embedding a value into a structure that is printed/compared after parse.
def _printable(value_strat):
    return st.tuples(
        st.just("{"),
        value_strat,
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2]).filter(lambda s: s.startswith("{"))

# Build a JSON object whose value is a parsed subtree, so print_object,
# print_value, print_string_ptr, and print_number all get hit.
_print_wrap = st.builds(
    lambda v: '{"v":' + v + ',"dup":' + v + '}',
    _value,
)

# Force cJSON_Compare by producing two structurally-equal objects.
_compare_pair = st.builds(
    lambda v: '[' + v + ',' + v + ']',
    _value,
)

# ---------- print/compare wrappers (cover print_* and cJSON_Compare) ----------

# Helper: a fresh, independently generated value.
_fresh_value = _value

# Force print_object / print_value / print_string_ptr / print_number by
# wrapping values in objects/arrays that will be printed after parsing.
_print_object_wrap = st.builds(
    lambda v: '{"a":' + v + ',"b":' + v + ',"c":[' + v + ']}',
    _fresh_value,
)

_print_array_wrap = st.builds(
    lambda v: '[' + v + ',' + v + ',' + v + ']',
    _fresh_value,
)

# Force cJSON_Compare: two independently generated (but structurally
# comparable) values placed side by side inside an array.
_compare_array = st.builds(
    lambda a, b: '[' + a + ',' + b + ']',
    _fresh_value,
    _fresh_value,
)

_compare_object = st.builds(
    lambda a, b: '{"x":' + a + ',"y":' + b + '}',
    _fresh_value,
    _fresh_value,
)

# Force print_number with a spectrum of numeric values, including
# integers, floats, negatives, exponents, and edge magnitudes.
_print_number_exercise = st.builds(
    lambda a, b, c: '{"i":' + a + ',"f":' + b + ',"e":' + c + '}',
    st.sampled_from(["0", "1", "-1", "42", "-42", "2147483647", "-2147483648",
                     "9007199254740993", "-9007199254740993"]),
    st.sampled_from(["0.0", "1.5", "-1.5", "3.141592653589793", "2.718281828459045",
                     "0.1", "0.2", "1e-300", "1e300", "-0.0", "5e-324",
                     "1.7976931348623157e308"]),
    st.sampled_from(["0e0", "1e10", "-1e10", "1e-10", "1e309", "-1e309",
                     "1e999999", "-1e-999999"]),
)

# Force print_string_ptr with a variety of strings including escapes,
# unicode, control chars, and empty.
_print_string_exercise = st.builds(
    lambda s: '{"s1":' + s + ',"s2":"","s3":"plain"}',
    _string(),
)

# ---------- improved: dedicated print/compare coverage drivers ----------
# The previous run reported 0% branch coverage on print_* and cJSON_Compare,
# meaning those code paths were never reached. These strategies build
# structures that are guaranteed to be valid JSON and hence parsed, then
# printed/compared by the harness.

# A small pool of simple, always-valid scalar and container values used to
# assemble print/compare inputs.
_simple_scalar = st.sampled_from([
    "0", "1", "-1", "42", "-42", "1.5", "-1.5", "1e10", "-1e10",
    "3.141592653589793", "1.7976931348623157e308", "5e-324",
    "true", "false", "null", '""', '"x"', '"hello"', '"a\\nb"', '"\\u00e9"',
    '[]', '{}',
])

_simple_value = st.recursive(
    _simple_scalar,
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=3).map(
            lambda xs: "[" + ",".join(xs) + "]"
        ),
        st.lists(
            st.tuples(_string(), children).map(lambda t: t[0] + ":" + t[1]),
            min_size=0, max_size=3,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=8,
)

# Guaranteed-valid objects/arrays that force print_object, print_array,
# print_value, print_number, and print_string_ptr.
_force_print = st.one_of(
    # object with numeric and string members -> print_object + print_number
    st.builds(
        lambda a, b, c: '{"num":' + a + ',"str":' + b + ',"nested":' + c + '}',
        _simple_scalar,
        _string(),
        _simple_value,
    ),
    # array of scalars -> print_array
    st.builds(
        lambda a, b, c: '[' + a + ',' + b + ',' + c + ']',
        _simple_scalar,
        _simple_scalar,
        _simple_scalar,
    ),
    # deeply mixed object -> print_object recursion
    st.builds(
        lambda v: '{"a":' + v + ',"b":{"c":' + v + '},"d":[' + v + ',' + v + ']}',
        _simple_value,
    ),
    # strings with escapes/unicode/control chars -> print_string_ptr
    st.builds(
        lambda s: '["' + s + '","\\n\\t\\"\\\\","\\u0041"]',
        st.text(alphabet="abcXYZ 0123", min_size=0, max_size=8),
    ),
)

# Guaranteed-valid pairs that force cJSON_Compare (equal and unequal).
_force_compare = st.one_of(
    # equal structures -> compare returns true
    st.builds(
        lambda v: '[' + v + ',' + v + ']',
        _simple_value,
    ),
    # equal objects
    st.builds(
        lambda v: '{"a":' + v + ',"b":' + v + '}',
        _simple_value,
    ),
    # structurally similar but different values -> compare returns false
    st.builds(
        lambda a, b: '[' + a + ',' + b + ']',
        _simple_value,
        _simple_value,
    ),
    # numeric equality across representations: 1 vs 1.0, 0 vs -0
    st.builds(
        lambda a, b: '[' + a + ',' + b + ']',
        st.sampled_from(["1", "1.0", "1e0", "0", "-0", "0.0", "true", "false", "null"]),
        st.sampled_from(["1", "1.0", "1e0", "0", "-0", "0.0", "true", "false", "null"]),
    ),
)

strategy = st.one_of(
    _value,
    _deep_arrays,
    _deep_objects,
    _malformed,
    _print_exercise,
    _print_wrap,
    _compare_pair,
    # valid value with surrounding whitespace
    st.tuples(_ws_top, _value, _ws_top).map(lambda t: t[0] + t[1] + t[2]),
    # valid value followed by junk (accepted: parser stops)
    st.tuples(_value, st.sampled_from(['abc', '\x00', ' 2', 'xyz', '\n'])).map(
        lambda t: t[0] + t[1]
    ),
    # valid value with NUL after
    st.tuples(_value, st.just("\x00")).map(lambda t: t[0] + t[1]),
    # explicitly drive print_* and cJSON_Compare coverage
    _print_object_wrap,
    _print_array_wrap,
    _compare_array,
    _compare_object,
    _print_number_exercise,
    _print_string_exercise,
    # new: guaranteed-valid print and compare drivers
    _force_print,
    _force_compare,
)
```