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
)


# --- top-level assembly ----------------------------------------------------

_leading_bom = st.sampled_from(["", "\ufeff"])

_trailing = st.one_of(
    st.just(""),
    st.sampled_from([" ", "\n", "\x00", "abc", " 1 2", "\x00garbage", " 1"]),
)

# exercise the parser with whitespace between structural tokens
_ws_heavy = st.sampled_from(
    [
        " { } ",
        " [ ] ",
        " { \"a\" : 1 } ",
        " [ 1 , 2 , 3 ] ",
        " { \"a\" : [ 1 , { \"b\" : null } ] } ",
        " \t\n\r{ \"a\"\t:\r1\n} ",
        "[\n1,\n2\n]",
        "{\"a\":\n[\n{\"b\":\nnull}\n]}",
    ]
)

_document = st.builds(
    lambda bom, lead, val, trail: bom + lead + val + trail,
    _leading_bom,
    _ws,
    st.one_of(_value, _deep_nesting, _ws_heavy),
    _trailing,
)


strategy = st.one_of(
    _document,
    _deep_nesting,
    _ws_heavy,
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
            # additional malformed / edge-case JSON documents
            '{"a":1}extra',
            '[]\x00',
            '{"a":[1,2,{"b":[]}]}',
            '{"":""}',
            '{"a":"\\u0000"}',
            '[1 2]',
            '{"a":1 "b":2}',
            '{"a":1,,"b":2}',
            '[1,,2]',
            '{"a"::1}',
            '{"a":1}}',
            '[[1]]',
            '{"a":{"b":{"c":null}}}',
            'tru',
            'nul',
            'fals',
            '-Infinity',
            'Infinity',
            '1e-400',
            '-0.0',
            '0.0e0',
            '1234567890123456789012345678901234567890',
            '"\\uD800\\uD800"',
            '"\\uDE00"',
            '"\\/"',
            '"\\b\\f\\n\\r\\t"',
            '"a\\u00e9b"',
            '{"a":-1}',
            '[-1,0,1]',
            '{"key with spaces":1}',
            '{"a":true,"b":false,"c":null}',
            '{"a":1}\n\n',
            '\n\t\r {"a":1}',
            '{"a":1}\x01',
            '[' * 1000 + '1' + ']' * 1000,
            '{"a":' * 500 + 'null' + '}' * 500,
            # more targeted edge cases for fuzzing
            '{"a" : 1 , "b" : [ true , false , null ] }',
            '[ "\\uD834\\uDD1E" , "\\uD834" , "\\uDD1E" ]',
            '{"\\u0000":1}',
            '{"a":1}\x00\x00',
            '\x00',
            '\ufeff',
            '\ufeff\ufeff1',
            '{"a":"b"}\n{"c":"d"}',
            '[[]]',
            '[{}]',
            '{"a":{}}',
            '{"a":[]}',
            '[-]',
            '[--1]',
            '[1e]',
            '[.5]',
            '["a" "b"]',
            '{"a":"\\uD800\\uDC00"}',
            '{"a":"\\uDBFF\\uDFFF"}',
            '{"a":"\\uD800x"}',
            '{"a":1e400}',
            '{"a":-1e400}',
            '{"a":1e-400}',
            '"' + 'a' * 1000 + '"',
            '[' + '1,' * 999 + '1]',
            '{"a":' + '[' * 500 + ']' * 500 + '}',
            '[' * 500 + '{"a":1}' + ']' * 500,
            '{"a":1}\x1f',
            '{"a":\x00}',
            '[\x00]',
            '{"a":1}\t\r\n',
            '   \n\t  ',
            '\x00{"a":1}',
            '{"a":1}\x7f',
            '{"a":1}\x80',
            '{"a":"\x7f"}',
            '{"a":"\x1f"}',
            '{"a":"\x00"}',
            '[1,2,3,]',
            '{"a":1,"b":2,}',
            '{"a":1,"b":}',
            '{"a":,"b":2}',
            '{"a":1}{"b":2}',
            '[1][2]',
            'null null',
            'truefalse',
        ]
    ),
)
```