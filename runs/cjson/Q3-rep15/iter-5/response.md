```python
from hypothesis import strategies as st
import json

# ---------- scalar pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['"', '\\', '/', 'b', 'f', 'n', 'r', 't'])
    uni = st.builds(
        lambda a, b, c, d: "u" + a + b + c + d,
        st.sampled_from(_hex), st.sampled_from(_hex),
        st.sampled_from(_hex), st.sampled_from(_hex),
    )
    return st.one_of(simple, uni).map(lambda e: "\\" + e)

_safe = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                          '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"]
)

# lone surrogates (rejected) and valid surrogate pairs (accepted)
_surrogate_esc = st.one_of(
    st.sampled_from(["\\ud800", "\\udfff", "\\udc00", "\\ud83d", "\\ud800\\ud800"]),
    st.builds(
        lambda a, b: "\\u" + a + "\\u" + b,
        st.sampled_from(["d800", "d83d", "dbff"]),
        st.sampled_from(["dc00", "de00", "dfff"]),
    ),
)

def _string_body():
    return st.one_of(
        _safe,
        _esc(),
        _raw_control,
        _surrogate_esc,
    )

_string = st.lists(_string_body(), max_size=12).map(lambda xs: '"' + "".join(xs) + '"')

# unterminated / malformed strings
_bad_string = st.one_of(
    st.lists(_string_body(), min_size=0, max_size=6).map(lambda xs: '"' + "".join(xs)),
    st.sampled_from(['"', '"abc', '"\\', '"\\u12', '"\\u12g4"', '"\x00']),
)

# ---------- numbers ----------

_int = st.one_of(
    st.just("0"),
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.integers(min_value=-10**6, max_value=10**6).map(str),
)

_frac = st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n))

_exp = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.one_of(
        st.integers(min_value=0, max_value=400).map(str),
        st.sampled_from(["309", "308", "999", "1000", "9999", "01", "007"]),
    ),
)

_number = st.builds(
    lambda sign, ip, fr, ex: sign + ip + fr + ex,
    st.sampled_from(["", "-"]),
    _int,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp),
)

# rejected / deviant numeric forms
_bad_number = st.sampled_from([
    "01", "007", "-01", "1.", "-1.", "0x10", "0XFF", "-0x1",
    "+1", ".5", "-.5", "-", "+", "1e", "1e+", "1e-", "1.2.3",
    "NaN", "Infinity", "-Infinity", "1e309", "-1e309", "1e99999",
    "0e0", "00", "1_000", "1,2", "e5",
])

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

def _leaf():
    return st.one_of(_string, _number, _literal, _bad_string, _bad_number)

def _ws():
    return st.sampled_from(["", "", "", " ", "\t", "\n", "\r\n", "  "])

def _build(depth):
    if depth <= 0:
        return _leaf()
    inner = st.deferred(lambda: _build(depth - 1))

    arr = st.builds(
        lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(inner, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
        ),
        _ws(),
    )

    pair = st.builds(
        lambda k, c, v: k + c + v,
        st.one_of(_string, _bad_string),
        st.one_of(st.just(":"), st.just(" : "), st.just(" "), st.just("::")),
        inner,
    )

    obj = st.builds(
        lambda ws1, items, ws2: "{" + ws1 + items + ws2 + "}",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(pair, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
        ),
        _ws(),
    )

    return st.one_of(inner, arr, obj)

# valid-ish recursive values up to moderate depth
_recursive_value = st.recursive(
    _leaf(),
    lambda children: st.one_of(
        st.builds(
            lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
            _ws(),
            st.one_of(
                st.just(""),
                st.lists(children, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
            ),
            _ws(),
        ),
        st.builds(
            lambda ws1, items, ws2: "{" + ws1 + items + ws2 + "}",
            _ws(),
            st.one_of(
                st.just(""),
                st.lists(
                    st.builds(
                        lambda k, c, v: k + c + v,
                        st.one_of(_string, _bad_string),
                        st.one_of(st.just(":"), st.just(" : "), st.just(" ")),
                        children,
                    ),
                    min_size=1, max_size=4,
                ).map(lambda xs: ",".join(xs)),
            ),
            _ws(),
        ),
    ),
    max_leaves=20,
)

# ---------- deep nesting near the 1000 limit ----------

def _deep(depth, opener, closer):
    return opener * depth + closer * depth

_deep_array = st.integers(min_value=995, max_value=1005).map(
    lambda d: _deep(d, "[", "]")
)
_deep_object = st.integers(min_value=995, max_value=1005).map(
    lambda d: _deep(d, '{"a":', "}")
)
_deep_mixed = st.integers(min_value=500, max_value=1002).map(
    lambda d: ("[{" * d) + "0" + ("}]" * d)
)
_deep_with_value = st.builds(
    lambda d, v: "[" * d + v + "]" * d,
    st.integers(min_value=990, max_value=1002),
    st.one_of(_string, _number, _literal),
)

# ---------- malformed structural inputs ----------

_malformed = st.sampled_from([
    "[1,]", "[,1]", "[1,,2]", '{"a":1,}', '{,}', '{"a" 1}', '{"a":}',
    '{:1}', '{"a":1 "b":2}', '["a" "b"]', '[', ']', '{', '}', '[,]',
    '{,}', '[}', '{]', '["a",', '{"a":', '{"a":1', '[1,2', '"a',
    '', ' ', '\x00', '\x00{}', '{}\x00', '[1]\x00', '1\x00', '\x00"x"',
    '\ufeff{"a":1}', '\ufeff[1,2]', '\ufeff1',
    '1abc', '1 2', 'truefalse', 'nullnull', '{}[]', '"a""b"',
])

# ---------- print / compare coverage ----------

# Values that exercise cJSON_Print / print_value / print_string_ptr /
# print_number / print_object and cJSON_Compare. These are valid, deeply
# varied values with rich strings, numbers, nesting, and duplicate keys,
# so the print and compare code paths get meaningful branch coverage.
_print_string = st.one_of(
    _string,
    st.text(
        alphabet=st.characters(blacklist_categories=("Cs",)),
        min_size=0, max_size=20,
    ).map(lambda s: json.dumps(s)),
)

_print_number = st.one_of(
    _number,
    st.integers().map(str),
    st.floats(allow_nan=False, allow_infinity=False).map(repr),
)

_print_leaf = st.one_of(_print_string, _print_number, _literal)

_print_value = st.recursive(
    _print_leaf,
    lambda children: st.one_of(
        st.lists(children, max_size=6).map(
            lambda xs: "[" + ",".join(xs) + "]"
        ),
        st.lists(
            st.tuples(_print_string, children),
            max_size=6,
        ).map(
            lambda kvs: "{" + ",".join(k + ":" + v for k, v in kvs) + "}"
        ),
        # duplicate keys to exercise cJSON_Compare / object lookup
        st.builds(
            lambda k, a, b: '{"' + k + '":' + a + ',"' + k + '":' + b + '}',
            st.text(
                alphabet=st.characters(blacklist_categories=("Cs",)),
                min_size=1, max_size=8,
            ).filter(lambda s: '"' not in s and "\\" not in s),
            children, children,
        ),
    ),
    max_leaves=30,
)

# ---------- compose ----------

# Wrap print-oriented values so they reach cJSON_Print / cJSON_Compare:
# a bare value is parsed then printed; a pair of identical values exercises
# cJSON_Compare; a pair of differing values exercises compare's false path.
_print_pair = st.builds(
    lambda a, sep, b: a + sep + b,
    _print_value,
    st.sampled_from(["\n", " \n", "\n\n", "\x00"]),
    _print_value,
)

_print_roundtrip = st.builds(
    lambda ws1, v, ws2: ws1 + v + ws2,
    _ws(),
    _print_value,
    _ws(),
)

# Inputs specifically aimed at the print_* functions and cJSON_Compare:
# these are valid values that the harness will parse and then print/compare,
# so they must actually reach those code paths.
_print_targeted = st.one_of(
    # strings exercising print_string_ptr escaping paths
    _string,
    # numbers exercising print_number formatting branches
    _number,
    st.integers().map(str),
    st.floats(allow_nan=False, allow_infinity=False).map(repr),
    # objects/arrays exercising print_object / print_value
    _print_value,
    st.builds(
        lambda k: '{"' + k + '":' + k + '}',
        st.text(
            alphabet=st.characters(blacklist_categories=("Cs",)),
            min_size=1, max_size=8,
        ).filter(lambda s: '"' not in s and "\\" not in s),
    ),
)

strategy = st.one_of(
    # heavily weight print/compare-oriented inputs to lift the uncovered
    # print_value / print_string_ptr / print_number / print_object /
    # cJSON_Compare branches
    _print_targeted,
    _print_targeted,
    _print_targeted,
    _print_targeted,
    _print_targeted,
    _print_value,
    _print_value,
    _print_value,
    _print_roundtrip,
    _print_roundtrip,
    _print_pair,
    _recursive_value,
    _deep_array,
    _deep_object,
    _deep_mixed,
    _deep_with_value,
    _malformed,
    _bad_string,
    _bad_number,
    _number,
    _string,
    _literal,
    st.builds(lambda a, c, b: a + c + b, _ws(), _recursive_value, _ws()),
    st.builds(lambda a, b: a + b, _recursive_value, st.sampled_from(
        ["", "\x00", "x", " ", "\n", "abc", "]"]
    )),
).map(lambda s: s if isinstance(s, str) else json.dumps(s))
```