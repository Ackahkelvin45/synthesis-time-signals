```python
from hypothesis import strategies as st
import json

# --- scalar building blocks -------------------------------------------------

_SAFE_CHARS = [chr(c) for c in range(0x20, 0x7F) if c not in (0x22, 0x5C)]

_escapes = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)

# lone surrogates (rejected by parser) and paired surrogates
_surrogate_escape = st.sampled_from(
    ["\\ud800", "\\udbff", "\\udc00", "\\udfff", "\\uD83D\\uDE00", "\\u0000"]
)

_invalid_escape = st.sampled_from(["\\x", "\\q", "\\U0041", "\\u12", "\\", "\\uZZZZ"])

_raw_control = st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"])

_char_piece = st.one_of(
    st.sampled_from(_SAFE_CHARS),
    _escapes,
    _unicode_escape,
    _surrogate_escape,
    _invalid_escape,
    _raw_control,
    st.sampled_from(["\u00e9", "\u4e2d", "\U0001F600", " ", "\t"]),
)


def _string_body():
    return st.lists(_char_piece, max_size=8).map("".join)


# well-formed-ish strings
_string = st.builds(lambda body: '"' + body + '"', _string_body())

# unterminated / malformed strings
_bad_string = st.one_of(
    _string_body().map(lambda b: '"' + b),
    st.sampled_from(['"', '""extra', '"unterminated', '"\n']),
)


# --- numbers ---------------------------------------------------------------

_int_digits = st.text(alphabet="0123456789", min_size=1, max_size=12)
_leading_zero = st.sampled_from(["01", "007", "00", "-01", "-00"])

_simple_int = st.builds(
    lambda neg, d: ("-" if neg else "") + d,
    st.booleans(),
    _int_digits,
)

_extreme_digits = st.sampled_from(
    [
        "0",
        "9" * 20,
        "1" + "0" * 30,
        "123456789012345678901234567890",
        "308",
        "309",
        "999",
    ]
)

_exp = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=4),
)

_frac = st.builds(
    lambda d: "." + d,
    st.text(alphabet="0123456789", min_size=1, max_size=8),
)

_number = st.one_of(
    _simple_int,
    _leading_zero,
    st.builds(lambda i, e: i + e, _simple_int, _exp),
    st.builds(lambda i, f: i + f, _simple_int, _frac),
    st.builds(lambda i, f, e: i + f + e, _simple_int, _frac, _exp),
    st.builds(lambda d, e: d + e, _extreme_digits, _exp),
    st.sampled_from(
        [
            "1e309",
            "-1e309",
            "1e999",
            "1E+400",
            "1.",
            "0x10",
            "-0x1f",
            "1e01",
            "-0",
        ]
    ),
    # near-valid-but-malformed numbers
    st.sampled_from(["-", "+1", ".5", "-.5", "01.5", "1..2", "1e", "1e+", "--1"]),
)


# --- literals --------------------------------------------------------------

_literal = st.sampled_from(["true", "false", "null", "NaN", "Infinity", "-Infinity"])

_ws = st.text(alphabet=" \t\n\r", max_size=2)


# --- recursive values ------------------------------------------------------

def _make_value(children):
    return st.one_of(
        _string,
        _bad_string,
        _number,
        _literal,
        children,
    )


_key = st.one_of(_string, _bad_string, st.sampled_from(['"k"', '""', '"a"', '"\\u0000"']))

_pair = st.builds(
    lambda k, c, v: k + c + v,
    _key,
    st.sampled_from([":", "", "::"]),  # missing/duplicate colon edge cases
    st.deferred(lambda: _value),
)

_bad_pair = st.sampled_from(
    ['"a" 1', '"a":', ':1', '"a"::1', '"a",1']
)


def _obj_body():
    return st.one_of(
        st.just(""),
        st.lists(_pair, min_size=1, max_size=4).map(lambda ps: ",".join(ps)),
        st.lists(_pair, min_size=1, max_size=3).map(lambda ps: ",".join(ps) + ","),
        _bad_pair,
    )


def _arr_body():
    return st.one_of(
        st.just(""),
        st.lists(st.deferred(lambda: _value), min_size=1, max_size=4).map(
            lambda vs: ",".join(vs)
        ),
        st.lists(st.deferred(lambda: _value), min_size=1, max_size=3).map(
            lambda vs: ",".join(vs) + ","
        ),
        st.lists(st.deferred(lambda: _value), min_size=2, max_size=3).map(
            lambda vs: ",".join(vs[:1] + [""] + vs[1:])
        ),
    )


_obj = st.builds(lambda body: "{" + body + "}", _obj_body())
_arr = st.builds(lambda body: "[" + body + "]", _arr_body())


_value = st.recursive(
    st.one_of(_string, _bad_string, _number, _literal),
    _make_value,
    max_leaves=6,
)


# --- deep nesting near the 1000-level limit --------------------------------

def _deep(depth, opener, closer):
    return opener * depth + closer * depth


_deep_nesting = st.one_of(
    st.integers(min_value=1, max_value=1000).map(lambda d: _deep(d, "[", "]")),
    st.integers(min_value=1, max_value=1000).map(lambda d: _deep(d, '{"a":', "}")),
    st.integers(min_value=1, max_value=1000).map(lambda d: _deep(d, "[", "]") + "1"),
    st.integers(min_value=1001, max_value=1050).map(lambda d: _deep(d, "[", "]")),
    st.integers(min_value=1, max_value=500).map(
        lambda d: _deep(d, "[", "]") + "x"
    ),
    # tighten cap-distance mass: many depths right around the 1000 boundary
    st.integers(min_value=995, max_value=1010).map(lambda d: _deep(d, "[", "]")),
    st.integers(min_value=995, max_value=1010).map(lambda d: _deep(d, '{"a":', "}")),
    st.integers(min_value=995, max_value=1010).map(
        lambda d: _deep(d, "[", "]") + "1"
    ),
    # unterminated deep nesting (truncated closers)
    st.integers(min_value=1, max_value=1000).map(
        lambda d: "[" * d + "]" * max(0, d - 1)
    ),
    # mismatched brackets deep
    st.integers(min_value=1, max_value=1000).map(
        lambda d: "[" * d + "}" * d
    ),
)


# --- top-level assembly ----------------------------------------------------

_leading_bom = st.sampled_from(["", "\ufeff"])

_trailing = st.one_of(
    st.just(""),
    st.sampled_from([" ", "\n", "\x00", "abc", " 1 2", "\x00garbage", " 1"]),
)

_document = st.builds(
    lambda bom, lead, val, trail: bom + lead + val + trail,
    _leading_bom,
    _ws,
    st.one_of(_value, _deep_nesting),
    _trailing,
)


strategy = st.one_of(
    _document,
    _deep_nesting,
    st.sampled_from(
        [
            "",
            " ",
            "{",
            "[",
            "}",
            "]",
            "{}",
            "[]",
            "null",
            "true",
            "false",
            "NaN",
            "Infinity",
            '"\\ud800"',
            '"\\uD83D\\uDE00"',
            '"\x00"',
            '{"a":1,"a":2}',
            '{"a":1,}',
            '[1,]',
            '[,1]',
            '{"a" 1}',
            '{"a":}',
            "{'a':1}",
            "{a:1}",
            "1e309",
            "0x10",
            "01",
            "1.",
            "-",
            "+1",
            ".5",
            "\ufeff1",
            "1\x00",
            "1e",
            "1e+",
            '"unterminated',
            '"\n"',
            '"a\x01b"',
            "[" * 1000 + "]" * 1000,
            "[" * 1001 + "]" * 1001,
            # trailing-garbage after a complete value (parser divergence)
            "[]1",
            "{}1",
            "null1",
            "true1",
            "false1",
            "[1]2",
            '{"a":1}2',
            '{"a":1} {"b":2}',
            "[1][2]",
            "1 2",
            "1null",
            "nullnull",
            "[] []",
            "{} {}",
            "[]{}",
            "{}[]",
            '""""',
            "1-",
            "1+",
            "1.",
            "1e",
            "truefalse",
            "nulltrue",
            # extra trailing-garbage variants to widen divergence coverage
            "[]null",
            "{}true",
            "[]-1",
            "[1]x",
            '{"a":1}[]',
            "null[]",
            "true{}",
            "1{}",
            "1[]",
            '""1',
            '"a"1',
            "false null",
            # object/pair/literal coverage gaps
            '{"a":1}',
            '{"a":1,"b":2}',
            '{"a":{"b":[1,2,3]}}',
            '{"a":true,"b":null,"c":false}',
            '{"a":[]}',
            '{"":1}',
            '{"a":1.5e3}',
            '{"a":"x","b":"y"}',
            '{"a":[{"b":1}]}',
            '{"a":1,"b":2,"c":3}',
            '{"a":true}',
            '{"a":null}',
            '{"a":false}',
            '{"a":0}',
            '{"a":-1}',
            '{"a":"\\u00e9"}',
            '{"a":"\\n"}',
            '[true]',
            '[null]',
            '[false]',
            '[true,false,null]',
            '{"a":1,"a":2,"a":3}',
            '{"a" : 1}',
            '{"a":\n1}',
            '{"a":1}\n',
            '{"a":1}\x00',
            # valid top-level literals with whitespace
            " null",
            "null ",
            " true ",
            " false\n",
            "\ttrue\t",
            # more object edge cases
            '{"key with spaces":1}',
            '{"a":[[[]]]}',
            '{"a":{}}',
            '{"a":{"b":{}}}',
            '{"a":[1,[2,[3]]]}',
        ]
    ),
)
```