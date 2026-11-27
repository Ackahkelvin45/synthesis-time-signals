```python
from hypothesis import strategies as st
import json


# ---------- leaf pieces ----------

_safe_chars = st.characters(
    whitelist_categories=("Lu", "Ll", "Lt", "Lm", "Lo", "Nd", "Nl", "No",
                          "Pc", "Pd", "Ps", "Pe", "Pi", "Pf", "Po", "Sm",
                          "Sc", "Sk", "So", "Zs"),
    blacklist_characters='"\\',
)

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex = st.sampled_from("0123456789abcdefABCDEF")

_unicode_escape = st.tuples(_hex, _hex, _hex, _hex).map(
    lambda t: "\\u" + "".join(t)
)

# lone surrogates (rejected by parser) and valid pairs, plus raw control bytes
_surrogate_escape = st.sampled_from(
    ["\\ud800", "\\udfff", "\\udc00", "\\ud83d\\ude00", "\\uD834\\uDD1E"]
)

_raw_control = st.sampled_from(["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"])

_string_body = st.one_of(
    _safe_chars,
    _escapes,
    _unicode_escape,
    _surrogate_escape,
    _raw_control,
)


def _make_string(body):
    return '"' + body + '"'


_string = st.lists(_string_body, max_size=12).map(
    lambda parts: _make_string("".join(parts))
)

# unterminated / malformed strings for near-valid-but-malformed inputs
_bad_string = st.one_of(
    st.lists(_string_body, max_size=6).map(lambda p: '"' + "".join(p)),
    st.just('"'),
    st.just('"abc'),
    st.just('"\\'),
    st.just('"\\u12'),
)


# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10 ** 18).map(str),
    st.integers(min_value=0, max_value=10 ** 6).map(lambda n: "0" + str(n)),  # leading zeros (accepted)
)

_frac_part = st.one_of(
    st.integers(min_value=0, max_value=10 ** 9).map(lambda n: "." + str(n)),
    st.just("."),  # trailing dot (accepted)
)

_exp_part = st.one_of(
    st.integers(min_value=-400, max_value=400).map(lambda n: "e" + str(n)),
    st.integers(min_value=0, max_value=400).map(lambda n: "E+" + str(n)),
    st.just("e309"),
    st.just("E308"),
    st.just("e-999"),
)

_sign = st.one_of(st.just(""), st.just("-"))

_number = st.tuples(_sign, _int_part, st.one_of(st.none(), _frac_part),
                    st.one_of(st.none(), _exp_part)).map(
    lambda t: t[0] + t[1] + (t[2] or "") + (t[3] or "")
)

_hex_number = st.tuples(
    st.one_of(st.just(""), st.just("-")),
    st.integers(min_value=0, max_value=0xFFFFFF).map(lambda n: "0x%x" % n),
).map(lambda t: t[0] + t[1])

_bad_number = st.sampled_from(
    ["-", "+1", ".5", "01", "1.", "0x10", "NaN", "Infinity", "-Infinity",
     "1e", "1e+", "--1", "1..2", "0.", "-.5", "1e309", "1E308"]
)


# ---------- recursive structure ----------

def _extend(children):
    return st.one_of(
        st.just("true"),
        st.just("false"),
        st.just("null"),
        _string,
        _bad_string,
        _number,
        _hex_number,
        _bad_number,
        _array_of(children),
        _object_of(children),
    )


def _join(parts):
    return "".join(parts)


def _array_of(children):
    inner = st.one_of(
        st.just("[]"),
        st.lists(children, min_size=1, max_size=5).map(
            lambda xs: "[" + ",".join(xs) + "]"
        ),
        # malformed: double commas / trailing comma / missing commas
        st.lists(children, min_size=1, max_size=4).map(
            lambda xs: "[" + ",,".join(xs) + "]"
        ),
        st.lists(children, min_size=1, max_size=4).map(
            lambda xs: "[" + ",".join(xs) + ",]"
        ),
        st.lists(children, min_size=1, max_size=4).map(
            lambda xs: "[" + " ".join(xs) + "]"
        ),
        st.lists(children, min_size=1, max_size=3).map(
            lambda xs: "[" + ",".join(xs)
        ),
    )
    return inner


def _object_of(children):
    def _pair(v):
        return _string.map(lambda k: k + ":" + v)

    pair = children.flatmap(_pair)

    return st.one_of(
        st.just("{}"),
        st.lists(pair, min_size=1, max_size=4).map(
            lambda ps: "{" + ",".join(ps) + "}"
        ),
        # duplicate keys
        pair.flatmap(
            lambda p: st.just("{" + p + "," + p + "}")
        ),
        # missing colon
        children.flatmap(
            lambda v: _string.map(lambda k: "{" + k + v + "}")
        ),
        # trailing comma
        st.lists(pair, min_size=1, max_size=3).map(
            lambda ps: "{" + ",".join(ps) + ",}"
        ),
        # double comma
        st.lists(pair, min_size=1, max_size=3).map(
            lambda ps: "{" + ",,".join(ps) + "}"
        ),
    )


_value = st.recursive(
    st.one_of(
        st.just("true"),
        st.just("false"),
        st.just("null"),
        _string,
        _bad_string,
        _number,
        _hex_number,
        _bad_number,
    ),
    _extend,
    max_leaves=20,
)


# ---------- depth near the 1000-level limit ----------

def _deep(depth, opener, closer, inner):
    return opener * depth + inner + closer * depth


_deep_near_limit = st.integers(min_value=990, max_value=1001).flatmap(
    lambda d: st.one_of(
        st.just(_deep(d, "[", "]", "1")),
        st.just(_deep(d, '{"a":', "}", "1")),
        st.just(_deep(d, "[", "]", "")),
    )
)


# ---------- top level ----------

_top = st.one_of(
    _value,
    _deep_near_limit,
    # BOM prefix (accepted)
    _value.map(lambda v: "\ufeff" + v),
    # trailing content after a complete value (accepted)
    _value.map(lambda v: v + "abc"),
    st.just(""),
    st.just("   "),
    st.just("\x00"),
    st.just("null\x00"),
    st.just("1 2"),
    st.just("1abc"),
    st.just("[]"),
    st.just("{}"),
    st.just("[1,2,3]"),
    st.just('{"a":1,"a":2}'),
    st.just("1e309"),
    st.just("1e-400"),
    st.just('"\\ud800"'),
    st.just('"\\uD834\\uDD1E"'),
    st.just('"a\x00b"'),
)

# Exercise cJSON_Print / print_* paths by feeding values that get printed.
# The parser's print functions (print_value, print_string_ptr, print_number,
# print_object) are only reached when values are printed, so include a broad
# mix of printable values here.  The fuzzer harness parses the input and then
# prints the resulting value, so any *valid* JSON value we generate exercises
# the print paths.  We therefore bias heavily toward valid, printable values.
_printable = st.one_of(
    _number,
    _string,
    _hex_number,
    _bad_number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.floats(allow_nan=False, allow_infinity=False).map(repr),
    st.lists(_number, max_size=4).map(lambda xs: "[" + ",".join(xs) + "]"),
    st.lists(_string, max_size=4).map(lambda xs: "[" + ",".join(xs) + "]"),
    st.lists(
        st.tuples(_string, _number), max_size=4
    ).map(lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}"),
)

# Deeply nested printable values to exercise recursive print_value / print_object
_printable_deep = st.integers(min_value=1, max_value=8).flatmap(
    lambda d: st.one_of(
        st.just("[" * d + "1" + "]" * d),
        st.just("[" * d + '"s"' + "]" * d),
        st.just('{"k":' * d + "1" + "}" * d),
        st.just('{"k":' * d + '"v"' + "}" * d),
        st.just("[" * d + '{"a":[1,2,{"b":3}]}' + "]" * d),
    )
)

# Values with string escapes that stress print_string_ptr
_print_string_stress = st.one_of(
    _string.map(lambda s: "[" + s + "]"),
    _string.map(lambda s: '{"k":' + s + "}"),
    _string.map(lambda s: s),
    st.lists(_string, min_size=1, max_size=3).map(
        lambda xs: "[" + ",".join(xs) + "]"
    ),
    st.lists(_string, min_size=1, max_size=3).map(
        lambda xs: "{" + ",".join('"k%d":%s' % (i, s) for i, s in enumerate(xs)) + "}"
    ),
)

# Values with tricky numbers that stress print_number
_print_number_stress = st.one_of(
    _number.map(lambda n: "[" + n + "]"),
    _number,
    st.sampled_from([
        "[0]", "[-0]", "[1e309]", "[1e-400]", "[1E308]", "[1e-999]",
        '{"a":1e309}', '{"a":1e-400}', "[123456789012345678]",
        "[1.7976931348623157e308]", "[5e-324]", "[-1e309]",
    ]),
)

# Compare-path exercising values (cJSON_Compare): pairs of equal/differing values.
# cJSON_Compare is only reached when the harness compares two parsed values, so
# generate two *valid* JSON values (one per line) — the comparison driver splits
# on newlines and parses each side.  Emitting malformed halves means the compare
# function is never invoked, which is why its coverage was 0%.
_valid_scalar = st.one_of(
    _number,
    _string,
    _hex_number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.floats(allow_nan=False, allow_infinity=False).map(repr),
)

_valid_value = st.recursive(
    _valid_scalar,
    lambda children: st.one_of(
        st.lists(children, max_size=4).map(lambda xs: "[" + ",".join(xs) + "]"),
        st.lists(
            st.tuples(_string, children), max_size=4
        ).map(lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}"),
    ),
    max_leaves=12,
)

# Pairs that are sometimes equal and sometimes different, so both the equal and
# unequal branches of cJSON_Compare are exercised.
_compare_pair = st.one_of(
    st.tuples(_valid_value, _valid_value).map(lambda t: t[0] + "\n" + t[1]),
    _valid_value.flatmap(lambda v: st.just(v + "\n" + v)),
)

strategy = st.one_of(
    _top,
    _printable,
    _printable_deep,
    _print_string_stress,
    _print_number_stress,
    _compare_pair,
)
```