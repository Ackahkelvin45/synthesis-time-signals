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
    )

def _arr_strategy(depth):
    return st.one_of(
        st.just("[]"),
        st.lists(_value_strategy(depth), min_size=1, max_size=5).map(
            lambda vs: "[" + ",".join(vs) + "]"),
        st.tuples(st.just("["), st.lists(_value_strategy(depth), min_size=0, max_size=4)).map(
            lambda t: t[0] + ",".join(t[1])),  # unterminated arr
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

def _roundtrip_document():
    # valid JSON docs that round-trip through parse -> serialize / deep_copy / equals / validate
    return st.one_of(
        _value_strategy(3),
        st.tuples(_value_strategy(2), st.just(" ")).map(lambda t: t[0]),
    )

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
        # exercise serialize / deep-copy / equals / validate paths:
        # valid values with surrounding whitespace and multiple docs
        st.tuples(
            st.sampled_from(["", " ", "\n", "\t", "  \r\n"]),
            _value_strategy(3),
            st.sampled_from(["", " ", "\n", "\t", "  \r\n"]),
        ).map(lambda t: t[0] + t[1] + t[2]),
        st.lists(_value_strategy(2), min_size=1, max_size=4).map(
            lambda vs: " ".join(vs)),
        # NEW: emphasize strictly valid documents to drive serialize/deep_copy/equals/validate
        _roundtrip_document(),
        st.tuples(
            st.sampled_from(["", " ", "\n", "\t"]),
            _roundtrip_document(),
            st.sampled_from(["", " ", "\n", "\t"]),
        ).map(lambda t: t[0] + t[1] + t[2]),
    )

strategy = _top_level()
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 73.1,
  "region_coverage_pct": 84.12,
  "least_covered_functions": [
    "json_serialize_string (0% of branches)",
    "json_serialize_to_buffer_r (0% of branches)",
    "json_value_deep_copy (0% of branches)",
    "json_value_equals (0% of branches)",
    "json_validate (0% of branches)"
  ]
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.