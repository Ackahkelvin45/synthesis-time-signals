```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)


# ---------- scalar leaves ----------

# Valid-ish numbers, including extreme magnitudes / exponents / overflow.
_valid_numbers = st.one_of(
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.integers(min_value=0, max_value=9).map(str),
    st.sampled_from([
        "0", "-0", "1", "-1", "42", "-42",
        "1e309", "-1e309", "1e-309", "1E308", "1e+308",
        "123456789012345678901234567890",
        "1.7976931348623157e308",
        "5e-324", "0.0", "-0.0",
        "3.141592653589793",
        "1e01", "1E-01", "2.5e+10",
    ]),
    # fractional / exponent combos
    st.tuples(
        st.integers(min_value=-10**9, max_value=10**9).map(str),
        st.integers(min_value=0, max_value=10**12).map(str),
    ).map(lambda t: t[0] + "." + t[1]),
    st.tuples(
        st.integers(min_value=1, max_value=10**6).map(str),
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.integers(min_value=0, max_value=400).map(str),
    ).map(_join),
)

# Numbers that are accepted by the lenient parser but not strict JSON.
_lenient_numbers = st.sampled_from([
    "01", "-01", "007", "1.", "-1.", "0x10", "0XFF", "0xdeadbeef",
    "00", "0123",
])

# Numbers rejected by the parser (malformed).
_malformed_numbers = st.sampled_from([
    "-", "+1", ".5", "-.5", "1e", "1e+", "1e-", "1.2.3",
    "--1", "1..2", "0x", "0xG", "1e1e1",
])

# Strings: valid escapes, \uXXXX, surrogate escapes, raw control/NUL.
_safe_chars = st.sampled_from(
    list("abcXYZ0123456789 _-./:;!@#$%^&*()[]{}<>?|~`'")
)

_unicode_escape = st.tuples(
    st.sampled_from(["\\u", "\\U"]).filter(lambda s: s == "\\u"),
    st.integers(min_value=0, max_value=0xFFFF).map(lambda n: format(n, "04x")),
).map(_join)

_hex4 = st.integers(min_value=0, max_value=0xFFFF).map(lambda n: format(n, "04x"))

# Surrogate escapes (lone -> rejected; paired high/low -> maybe ok)
_surrogate_escape = st.one_of(
    st.tuples(st.sampled_from(["d", "D"]), _hex4).map(lambda t: "\\u" + t[0] + t[1][1:]),
    st.tuples(st.sampled_from(["d", "D"]), _hex4).map(lambda t: "\\u" + t[0] + t[1][1:]),
)

_escaped_char = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_string_piece = st.one_of(
    _safe_chars,
    _escaped_char,
    _unicode_escape,
    _surrogate_escape,
    st.sampled_from(["\x00", "\x01", "\x1f", "\t", "\n", "\r"]),
)

_string_body = st.lists(_string_piece, max_size=12).map(_join)

_valid_string = _string_body.map(lambda s: '"' + s + '"')

# Malformed strings (unterminated, bad escapes, single quotes, unquoted keys)
_malformed_string = st.one_of(
    _string_body.map(lambda s: '"' + s),                # unterminated
    st.sampled_from([
        "'abc'", '"\\x41"', '"\\u12"', '"\\uZZZZ"',
        'abc', '""extra', '"a"b',
    ]),
)

# ---------- recursive obj/arr ----------

# key: valid string or duplicate-prone
_key = st.one_of(
    _valid_string,
    st.sampled_from(['"a"', '"key"', '"dup"', '""']),
)

_ws = st.sampled_from(["", " ", "\n", "\t", "  ", "\r\n"])


def _make_value(draw, depth, max_depth):
    # leaf-heavy near max depth to control recursion
    if depth >= max_depth:
        return draw(st.one_of(
            _valid_numbers,
            _lenient_numbers,
            _valid_string,
            st.sampled_from(["true", "false", "null"]),
        ))
    return draw(_value_strategy(depth, max_depth))


def _value_strategy(depth, max_depth):
    return st.recursive(
        st.one_of(
            _valid_numbers,
            _lenient_numbers,
            _valid_string,
            st.sampled_from(["true", "false", "null"]),
            _malformed_numbers,
            _malformed_string,
        ),
        lambda children: st.one_of(
            _arr(children),
            _obj(children),
        ),
        max_leaves=20,
    )


def _arr(children):
    return st.one_of(
        st.just("[]"),
        st.tuples(
            st.just("["),
            _ws,
            st.lists(children, min_size=1, max_size=5),
            st.just("]"),
        ).map(lambda t: t[0] + t[1] + ",".join(t[2]) + t[3]),
        # malformed arrays
        st.tuples(
            st.just("["),
            st.lists(children, min_size=1, max_size=3),
            st.just(",]"),
        ).map(lambda t: t[0] + ",".join(t[1]) + t[2]),
        st.tuples(
            st.just("["),
            st.lists(children, min_size=1, max_size=3),
        ).map(lambda t: t[0] + ",".join(t[1])),  # unterminated
    )


def _obj(children):
    def pair(children_s):
        return st.tuples(
            _key,
            st.just(":"),
            children_s,
        ).map(_join)

    pair_s = pair(children)

    return st.one_of(
        st.just("{}"),
        st.tuples(
            st.just("{"),
            st.lists(pair_s, min_size=1, max_size=5),
            st.just("}"),
        ).map(lambda t: t[0] + ",".join(t[1]) + t[2]),
        # duplicate keys
        st.tuples(
            st.just('{"dup":'),
            children,
            st.just(',"dup":'),
            children,
            st.just("}"),
        ).map(_join),
        # malformed: trailing comma
        st.tuples(
            st.just("{"),
            st.lists(pair_s, min_size=1, max_size=3),
            st.just(",}"),
        ).map(lambda t: t[0] + ",".join(t[1]) + t[2]),
        # malformed: missing colon
        st.tuples(
            st.just("{"),
            _key,
            children,
            st.just("}"),
        ).map(_join),
        # unterminated object
        st.tuples(
            st.just("{"),
            st.lists(pair_s, min_size=1, max_size=3),
        ).map(lambda t: t[0] + ",".join(t[1])),
    )


# ---------- deep nesting near the 1000 limit ----------

def _deep_nesting():
    # Concentrate depth near 1000: 990..1005
    return st.integers(min_value=990, max_value=1005).flatmap(
        lambda depth: st.sampled_from(["arr", "obj"]).map(
            lambda kind: _build_deep(kind, depth)
        )
    )


def _build_deep(kind, depth):
    if kind == "arr":
        return "[" * depth + "]" * depth
    # nested objects
    return '{"a":' * depth + "null" + "}" * depth


# ---------- top-level ----------

_value_top = st.recursive(
    st.one_of(
        _valid_numbers,
        _lenient_numbers,
        _valid_string,
        st.sampled_from(["true", "false", "null"]),
        _malformed_numbers,
        _malformed_string,
    ),
    lambda children: st.one_of(
        _arr(children),
        _obj(children),
    ),
    max_leaves=25,
)

_bom = st.sampled_from(["", "\ufeff"])

_trailing = st.sampled_from(["", " ", "abc", "\x00", " 1 2", "\n"])

# improved: bias toward structured, mutation-flavoured inputs and
# boundary lengths that stress buffer/stack handling in the C parser.
_long_string = st.integers(min_value=1, max_value=64).map(
    lambda n: '"' + "a" * n + '"'
)

_whitespace_run = st.integers(min_value=0, max_value=32).map(
    lambda n: " " * n
)

_mutated = st.tuples(
    _value_top,
    st.sampled_from(["", " ", "\x00", ",", "]", "}", ":", '"', "\\"]),
    st.sampled_from(["", " ", "\x00", ",", "]", "}", ":", '"', "\\"]),
).map(lambda t: t[0] + t[1] + t[2])

# NEW: boundary-length strings around common buffer thresholds (e.g. 256/1024/4096)
_boundary_string = st.sampled_from([
    127, 128, 129, 255, 256, 257, 511, 512, 513, 1023, 1024, 1025,
    2047, 2048, 2049, 4095, 4096, 4097,
]).map(lambda n: '"' + "a" * n + '"')

# NEW: unicode escape that decodes to a multibyte UTF-8 sequence (\u0080..\u07ff -> 2 bytes)
_multibyte_escape = st.one_of(
    st.integers(min_value=0x80, max_value=0x7FF).map(lambda n: '"\\u' + format(n, "04x") + '"'),
    st.integers(min_value=0x800, max_value=0xFFFD).filter(lambda n: not (0xD800 <= n <= 0xDFFF)).map(
        lambda n: '"\\u' + format(n, "04x") + '"'
    ),
)

# NEW: structural truncations of valid values to probe error paths where the
# parser must detect premature EOF mid-token / mid-structure.
_truncation = _value_top.flatmap(
    lambda s: st.integers(min_value=0, max_value=len(s)).map(lambda k: s[:k])
)

# NEW: deep nesting combined with trailing garbage to exercise depth-limit
# recovery plus error reporting.
_deep_with_junk = _deep_nesting().flatmap(
    lambda s: st.sampled_from(["", "x", "\x00", "]", "}", ",", "1"]).map(
        lambda j: s + j
    )
)

strategy = st.one_of(
    # normal recursive values
    st.tuples(
        _bom,
        _value_top,
        _trailing,
    ).map(_join),
    # deep nesting near the limit
    _deep_nesting(),
    # long strings and whitespace runs (buffer/stack stress)
    _long_string,
    _whitespace_run,
    # mutation-flavoured: value with injected junk around it
    _mutated,
    # boundary-length strings and multibyte escapes
    _boundary_string,
    _multibyte_escape,
    # structural truncations and deep+junk combinations
    _truncation,
    _deep_with_junk,
    # explicit edge cases
    st.sampled_from([
        "{}", "[]", "", " ", "null", "true", "false",
        "1e309", "-1e309", "0x10", "01", "1.", "-", "+1", ".5",
        "NaN", "Infinity", '"\ud800"', '"\\ud800"', '"\\udc00"',
        '"\\ud83d\\ude00"', '"a\x00b"', '"a\tb"',
        "1abc", "1 2", "\ufeff1", "\ufeff{}",
        "[1,]", '{"a":1,}', '{"a" 1}', '{"a":1',
        '"unterminated', "'single'", "{}extra",
        "[1,2,3]", '{"a":1,"a":2}',
        "[[]]", '[{}]', '{"a":[]}',
        "1e999999", "-1e-999999",
    ]),
)
```