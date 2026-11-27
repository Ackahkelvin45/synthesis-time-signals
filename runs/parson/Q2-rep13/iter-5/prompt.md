Here is the current Hypothesis strategy:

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
        # extra escapes to exercise more decoder branches
        '\\u0041', '\\u007e', '\\u0080', '\\u07ff', '\\u0800', '\\uffff',
        '\\uD83D\\uDE00', '\\uDBFF\\uDFFF', '\\uD800\\uD800',
        '\\uDC00\\uD800', '\\U0041', '\\x41', '\\0', '\\a', '\\v',
        '\\u12', '\\u12G4', '\\u', '\\',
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
        "-0", "-0.0", "0e0", "0E-0", "1e+0", "1E+308", "-1e-308",
        "1.7976931348623157e308", "1e-324", "5e-324", "2e-308",
        "123456789012345678901234567890", "-12345678901234567890",
        "1e99999", "1e-99999", "1E+99999",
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
        # more structural edge cases
        '[', ']', '{', '}', ':', ',', '[,', '{,', '{"a":1}}', '[[1]]]',
        '{"a":1}{"b":2}', '[1][2]', '"a""b"', 'true false', 'null null',
        '{"":1}', '{"a":}', '{"a"::1}', '{"a":1:2}', '[1:2]',
        '{"a":1,"b":2,}', '[1,2,3,]', '[,1]', '{,"a":1}',
        '{"a":01}', '{"a":+1}', '{"a":.5}', '{"a":1.}', '{"a":1e}',
        '[01]', '[+1]', '[.5]', '[1.]', '[1e]',
        '{"a":tru}', '{"a":fals}', '{"a":nul}', '[tru]', '[fals]', '[nul]',
        '{"a":1 "b"}', '{"a" "b":1}', '{"a":1,"b"}',
        '\x00', '\x01', '\x1f', '\x7f', '\xff', '\u00e9',
        '{"a":"\\ud800"}', '{"a":"\\udc00"}', '{"a":"\\ud800\\ud800"}',
        '{"a":"\\udc00\\udc00"}', '{"a":"\\u12"}', '{"a":"\\uZZZZ"}',
        '{"a":"\\x41"}', '{"a":"\\U0041"}',
        '{"a":1}\n{"b":2}', '1\n2', '[]\n[]',
        '{"a":1}{', '[1,2', '{"a":', '{"a":1,', '{"a":1,"b":',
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
        st.tuples(st.just("{"), st.lists(pair, min_size=1, max_size=3),
                  st.sampled_from([",", ":", " ", ""])).map(
            lambda t: t[0] + ",".join(t[1]) + t[2]),  # trailing junk in obj
    )

def _arr_strategy(depth):
    return st.one_of(
        st.just("[]"),
        st.lists(_value_strategy(depth), min_size=1, max_size=5).map(
            lambda vs: "[" + ",".join(vs) + "]"),
        st.tuples(st.just("["), st.lists(_value_strategy(depth), min_size=0, max_size=4)).map(
            lambda t: t[0] + ",".join(t[1])),  # unterminated arr
        st.tuples(st.just("["), st.lists(_value_strategy(depth), min_size=1, max_size=4),
                  st.sampled_from([",", ":", " ", ""])).map(
            lambda t: t[0] + ",".join(t[1]) + t[2]),  # trailing junk in arr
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
        # empty and whitespace-only inputs
        st.sampled_from(["", " ", "\n", "\t", "\r\n", "   ", "\n\n\n"]),
        # multiple concatenated values (parser may accept trailing)
        st.lists(_value_strategy(1), min_size=2, max_size=3).map(
            lambda vs: "".join(vs)),
        # value surrounded by whitespace on both sides
        st.tuples(st.sampled_from([" ", "\t", "\n", "  "]),
                  _value_strategy(2),
                  st.sampled_from([" ", "\t", "\n", "\r\n"])).map(
            lambda t: t[0] + t[1] + t[2]),
        # systematic mutation of valid values to hit error-handling branches
        _value_strategy(2).flatmap(_mutate_value),
    )

def _mutate_value(s):
    # apply a single random mutation to a valid serialized value to exercise
    # error-recovery / partial-parse branches
    return st.one_of(
        st.integers(min_value=0, max_value=max(0, len(s))).map(
            lambda i: s[:i] + s[i + 1:] if i < len(s) else s),
        st.tuples(st.integers(min_value=0, max_value=len(s)),
                  st.sampled_from(['"', '\\', ',', ':', '[', ']', '{', '}',
                                   '0', ' ', 'x', '\x00'])).map(
            lambda t: s[:t[0]] + t[1] + s[t[0]:]),
        st.tuples(st.integers(min_value=0, max_value=len(s)),
                  st.sampled_from(['"', '\\', ',', ':', '[', ']', '{', '}',
                                   '0', ' ', 'x'])).map(
            lambda t: s[:t[0]] + t[1] + s[t[0] + 1:] if t[0] < len(s) else s),
    )

strategy = _top_level()
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 76.63,
  "region_coverage_pct": 84.89
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.