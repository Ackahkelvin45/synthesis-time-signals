```python
from hypothesis import strategies as st
import json

# ---------- basic atoms ----------

def _safe_char():
    # printable ASCII except quote and backslash; no raw NUL / control bytes
    return st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                         blacklist_characters='"\\')

def _escaped_string_body():
    # fragments that are legal inside a JSON string
    plain = st.text(_safe_char(), min_size=0, max_size=8)
    esc = st.sampled_from([
        '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
        '\\u0000', '\\u001f', '\\u007f', '\\u00e9', '\\u20ac',
        '\\uD800', '\\uDC00', '\\uDFFF', '\\uD834', '\\uDD1E',
        '\\uFFFF', '\\u0001',
        # extra escapes / edge cases to stress the string parser
        '\\uDBFF', '\\uDFFF', '\\u0000', '\\uD83D', '\\uDE00',
        '\\u0022', '\\u005c', '\\u002f', '\\u007e', '\\u007f',
        '\\u0080', '\\u07ff', '\\u0800', '\\uffff', '\\ufffd',
        '\\/', '\\\\', '\\"',
    ])
    return st.one_of(plain, esc)

def _json_string():
    return st.lists(_escaped_string_body(), max_size=6).map(lambda parts: '"' + "".join(parts) + '"')

def _unterminated_string():
    # missing closing quote
    return st.lists(_escaped_string_body(), max_size=6).map(lambda parts: '"' + "".join(parts))

# ---------- numbers ----------

def _int_part():
    return st.one_of(
        st.just("0"),
        st.integers(min_value=1, max_value=9).map(str),
        st.integers(min_value=10, max_value=10**18).map(str),
        st.integers(min_value=1, max_value=9).map(str).flatmap(
            lambda first: st.integers(min_value=0, max_value=10**30).map(
                lambda rest: first + str(rest).zfill(len(str(rest))))),
    )

def _frac_part():
    return st.one_of(
        st.just(""),
        st.tuples(st.just("."), st.integers(min_value=0, max_value=10**12)).map(
            lambda t: t[0] + str(t[1])),
    )

def _exp_part():
    return st.one_of(
        st.just(""),
        st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            st.integers(min_value=0, max_value=9999),
        ).map(lambda t: t[0] + t[1] + str(t[2])),
        st.sampled_from(["e309", "E309", "e308", "e-309", "e999", "e+400",
                         "e0001", "E01", "e-01"]),
    )

def _json_number():
    return st.tuples(
        st.one_of(st.just(""), st.just("-")),
        _int_part(),
        _frac_part(),
        _exp_part(),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3])

def _malformed_number():
    return st.sampled_from([
        "01", "-01", "+1", ".5", "-.5", "1.", "-", "-.", "1e", "1e+",
        "00", "0x1", "1..2", "1.2.3", "--1", "Infinity", "NaN",
        "1e309", "-1e309", "1e-9999",
        # extra malformed numeric edge cases
        "1e+", "1e-", "+.5", "-.5e", "1.e5", "0.0.0", "1e1e1", "1ee1",
        "1.2e", "1.2e+", "1.2e-", "--", "++", ".-", "0x", "0b1", "0o7",
        "1_000", "1,000", "1e99999999999999999999", "-0", "-0.0",
        "1E+", "1E-", "1e+00", "1e-00", "1e00", "1E00",
    ])

# ---------- malformed structural fragments ----------

def _malformed_snippets():
    return st.sampled_from([
        "[,]", "[1,,2]", "[1,]", "{,}", '{"a":1,}', '{"a":1,,}',
        '{"a" 1}', '{"a":}', '{:1}', '{"a":1 "b":2}', '{"a"}',
        '{"a":1', '[1,2', '"abc', '{"a":"b}', '[[[]]',
        '{"a":1,"a":2}', '{"k":0,"k":1}', '{"x":{"y":1},"x":2}',
        'tru', 'fals', 'nul', 'True', 'NULL', 'nulll', 'truee',
        '[1] garbage', '1abc', '1 garbage', '[]xyz', '{}extra',
        '{"a":1} trailing', 'null x', '-', '-.', '.', '+', 'e5',
        # extra structural malformations
        '[,]', '[1,,]', '[,1]', '{"a":,}', '{,,"a":1}', '{"]":[}',
        '{"a":1,}', '{"a":1}}', '[[1,2]', '[[1,2]]]', '{{}}', '{{}}',
        '{"a":{"b":}}', '{"a":[1,]}', '{"a":[1,,2]}', '{"a":[]}',
        '{"a":{}}', '{"a":[]', '{"a":{}', '{"a":[]]', '{"a":{}}',
        '{"":1}', '{" ":" "}', '{"a":"b"c}', '{"a":"b" , }',
        '["a" "b"]', '["a",,"b"]', '["a",]', '[,"a"]', '[1 2]',
        '["a":"b"]', '{"a"}', '{"a":1,,"b":2}', '{"a":1,"b"}',
        '{"a":1,"b":}', '{"a":1,"b":,}', '{"a":1,,"b":2}',
        'truex', 'falsey', 'nullz', 'true false', 'null null',
        '{"a":true,"b":false,"c":null}', '{"a":tru}',
        '{"a":nul}', '{"a":fals}', '{"a":True}', '{"a":NULL}',
    ])

# ---------- recursive structure ----------

_leaf = st.one_of(
    _json_string(),
    _json_number(),
    st.sampled_from(["true", "false", "null"]),
    _malformed_number(),
)

def _value_strategy(depth):
    if depth <= 0:
        return _leaf
    return st.one_of(
        _leaf,
        _obj_strategy(depth - 1),
        _arr_strategy(depth - 1),
    )

def _obj_strategy(depth):
    # key:value pairs; keys can repeat (parser rejects dup keys - expected)
    pair = st.tuples(
        _json_string(),
        st.just(":"),
        _value_strategy(depth),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(
        st.just("{}"),
        st.lists(pair, min_size=1, max_size=4).map(lambda ps: "{" + ",".join(ps) + "}"),
        st.tuples(st.just("{"), st.lists(pair, min_size=0, max_size=3)).map(
            lambda t: t[0] + ",".join(t[1])),  # unterminated obj
        # missing colon between key and value
        st.tuples(_json_string(), _value_strategy(depth)).map(
            lambda t: "{" + t[0] + " " + t[1] + "}"),
        # trailing comma variants
        st.lists(pair, min_size=1, max_size=3).map(
            lambda ps: "{" + ",".join(ps) + ",}"),
    )

def _arr_strategy(depth):
    return st.one_of(
        st.just("[]"),
        st.lists(_value_strategy(depth), min_size=1, max_size=5).map(
            lambda vs: "[" + ",".join(vs) + "]"),
        st.tuples(st.just("["), st.lists(_value_strategy(depth), min_size=0, max_size=4)).map(
            lambda t: t[0] + ",".join(t[1])),  # unterminated arr
        # leading/trailing comma variants
        st.lists(_value_strategy(depth), min_size=1, max_size=4).map(
            lambda vs: "[" + ",".join(vs) + ",]"),
        st.lists(_value_strategy(depth), min_size=1, max_size=4).map(
            lambda vs: "[," + ",".join(vs) + "]"),
    )

# ---------- deep nesting near the 2048 cap ----------

def _deep_nesting():
    # concentrate depth near 2048 (parser rejects deeper cleanly)
    depth = st.one_of(
        st.integers(min_value=0, max_value=8),
        st.integers(min_value=1000, max_value=2100),
        st.sampled_from([2046, 2047, 2048, 2049, 2050, 4096]),
    )
    opener = st.sampled_from(["[", '{"k":'])
    closer = st.sampled_from(["]", "}"])
    inner = st.one_of(_leaf, st.just("")),
    return st.tuples(depth, opener, closer, st.one_of(_leaf, st.just(""))).map(
        lambda t: t[1] * t[0] + t[3] + t[2] * t[0]
    )

# ---------- top-level composition ----------

def _top_level():
    return st.one_of(
        _value_strategy(3),
        _malformed_snippets(),
        _unterminated_string(),
        _deep_nesting(),
        # trailing content after a valid value (parser accepts)
        st.tuples(_value_strategy(2), st.sampled_from(
            [" ", " garbage", "abc", "123", "[]", "{}", "\n", "\tzzz"]
        )).map(lambda t: t[0] + t[1]),
        # leading whitespace
        st.tuples(st.sampled_from([" ", "\t", "\n", "\r\n", "  "]),
                  _value_strategy(2)).map(lambda t: t[0] + t[1]),
        # leading + trailing whitespace around a value
        st.tuples(st.sampled_from([" ", "\t", "\n", "\r\n", "  "]),
                  _value_strategy(2),
                  st.sampled_from([" ", "\t", "\n", "\r\n", "  "])).map(
                      lambda t: t[0] + t[1] + t[2]),
        # empty / whitespace-only inputs
        st.sampled_from(["", " ", "\t", "\n", "\r\n", "  \n\t "]),
        # a bare value with surrounding junk to test top-level tolerance
        st.tuples(st.sampled_from(["", "x", "!", "\x01"]),
                  _value_strategy(2)).map(lambda t: t[0] + t[1]),
        # raw control characters and NUL bytes inside strings (parser must reject)
        st.tuples(st.just('"'),
                  st.text(st.characters(min_codepoint=0, max_codepoint=0x1F)
                          | st.just("\x7f"), min_size=1, max_size=6),
                  st.just('"')).map(lambda t: t[0] + t[1] + t[2]),
        # lone surrogates / invalid UTF-8 style bytes appended to a value
        st.tuples(_value_strategy(1), st.sampled_from(
            ["\x00", "\x1f", "\x7f", "\x80", "\xff", "\xfe"]
        )).map(lambda t: t[0] + t[1]),
        # deeply nested arrays with mixed leaf types near the cap
        st.tuples(
            st.integers(min_value=2040, max_value=2052),
            st.sampled_from(["[", "{\"a\":"])
        ).map(lambda t: t[1] * t[0] + "1" + ("]" if t[1] == "[" else "}") * t[0]),
        # structurally valid documents (round-trip / acceptance path)
        st.recursive(
            st.one_of(_json_string(), _json_number(),
                      st.sampled_from(["true", "false", "null"])),
            lambda children: st.one_of(
                st.lists(children, max_size=5).map(lambda vs: "[" + ",".join(vs) + "]"),
                st.lists(st.tuples(_json_string(), children), max_size=4).map(
                    lambda ps: "{" + ",".join(k + ":" + v for k, v in ps) + "}"),
            ),
            max_leaves=20,
        ),
        # unicode escapes that decode to structural characters
        st.tuples(st.just("["),
                  st.lists(st.sampled_from([
                      '\\u005b', '\\u005d', '\\u007b', '\\u007d',
                      '\\u0022', '\\u005c', '\\u002c', '\\u003a',
                  ]), min_size=1, max_size=5),
                  st.just("]")).map(lambda t: t[0] + ",".join(t[1]) + t[2]),
        # BOM and other leading unicode markers
        st.tuples(st.sampled_from(["\ufeff", "\u0000", "\u200b", "\u200e"]),
                  _value_strategy(1)).map(lambda t: t[0] + t[1]),
    )

strategy = _top_level()
```