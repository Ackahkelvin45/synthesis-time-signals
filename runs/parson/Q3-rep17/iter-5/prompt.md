Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\x00\"\\\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
    "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
)

_escape_sequences = st.sampled_from(
    [
        '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
        "\\u0000", "\\u0001", "\\u001f", "\\u0020", "\\u007f",
        "\\u00e9", "\\u20ac", "\\uffff", "\\uFFFF",
        "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
        "\\uD834\\uDD1E",
        "\\u12ab", "\\uABCD", "\\u000a", "\\u000d",
    ]
)

_safe_run = st.text(_safe_chars, min_size=0, max_size=8)


def _string_body():
    return st.one_of(
        _safe_run,
        st.lists(
            st.one_of(_safe_run, _escape_sequences), max_size=6
        ).map("".join),
    )


_string = _string_body().map(lambda s: '"' + s + '"')


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_int_digits = st.text("0123456789", min_size=1, max_size=20)
_nonzero_lead = st.tuples(
    st.sampled_from("123456789"), st.text("0123456789", max_size=19)
).map("".join)

_int_part = st.one_of(
    st.just("0"),
    _nonzero_lead,
    _int_digits,
    st.just(""),
)

_frac_part = st.one_of(
    st.just(""),
    st.tuples(st.just("."), st.text("0123456789", min_size=1, max_size=20)).map("".join),
    st.just("."),
)

_exp_part = st.one_of(
    st.just(""),
    st.tuples(
        st.sampled_from("eE"),
        st.sampled_from(["", "+", "-"]),
        st.text("0123456789", min_size=1, max_size=6),
    ).map("".join),
)

_sign = st.one_of(st.just(""), st.just("-"), st.just("+"))

_number = st.tuples(_sign, _int_part, _frac_part, _exp_part).map("".join)

_extreme_numbers = st.sampled_from(
    [
        "1e309", "-1e309", "1e308", "1e-309", "1E400", "-1E400",
        "1.7976931348623157e308", "1.8e308", "5e-324", "1e-400",
        "0e0", "0.0", "-0", "-0.0", "1e01", "1E+01", "1e-01",
        "123456789012345678901234567890",
        "9" * 30, "0." + "0" * 20 + "1",
        ".5", "1.", "-.", "+1", "+0.5", "01", "00", "-01",
        "1e", "1e+", "1e-", ".", "-",
    ]
)

any_number = st.one_of(_number, _extreme_numbers)


# ---------------------------------------------------------------------------
# Malformed fragments
# ---------------------------------------------------------------------------

_malformed_atoms = st.sampled_from(
    [
        ",", ",,", ":", "::", "{", "}", "[", "]", "{}", "[]",
        '{"a"', '{"a":', '{"a":1', '{"a":1,', '{"a":1,}',
        '["a"', '["a",', '["a",]', "[,", "[,]", "{,}", "{:}",
        '"', '""', '"abc', '"abc\\', '\\', '\\u', '\\u12', '\\uZZZZ',
        "true", "false", "null", "tru", "fals", "nul", "True", "NULL",
        " ", "\t", "\n", "\r", "\x0b", "\x0c",
        "1abc", "[]xyz", "1 garbage", "-.5", "0x10", "1_000",
        "NaN", "Infinity", "-Infinity",
    ]
)


# ---------------------------------------------------------------------------
# Recursive JSON structure
# ---------------------------------------------------------------------------

def _make_leaf():
    return st.one_of(
        _string,
        any_number,
        st.sampled_from(["true", "false", "null"]),
    )


def _make_pair(value_strategy, key_strategy):
    return st.tuples(key_strategy, st.just(":"), value_strategy).map("".join)


def _make_obj(value_strategy, key_strategy):
    pair = _make_pair(value_strategy, key_strategy)
    nonempty = st.lists(pair, min_size=1, max_size=5).map(lambda ps: "{" + ",".join(ps) + "}")
    return st.one_of(st.just("{}"), nonempty)


def _make_arr(value_strategy):
    nonempty = st.lists(value_strategy, min_size=1, max_size=5).map(
        lambda vs: "[" + ",".join(vs) + "]"
    )
    return st.one_of(st.just("[]"), nonempty)


_value = st.recursive(
    _make_leaf(),
    lambda children: st.one_of(
        _make_obj(children, _string),
        _make_arr(children),
    ),
    max_leaves=12,
)


# ---------------------------------------------------------------------------
# Deep nesting near the 2048 cap
# ---------------------------------------------------------------------------

def _deep_nesting():
    depth = st.integers(min_value=1, max_value=2100)
    opener = st.sampled_from(["[", "{"])
    closer = st.sampled_from(["]", "}"])

    def build(d, o, c):
        if d > 2048:
            return o * d + "0" + c * d
        return o * d + "0" + c * d

    return st.tuples(depth, opener, closer).map(
        lambda t: build(t[0], t[1], t[2])
    )


_deep = _deep_nesting()


# ---------------------------------------------------------------------------
# Malformed whole documents
# ---------------------------------------------------------------------------

def _malformed_doc():
    parts = st.lists(_malformed_atoms, min_size=1, max_size=6).map("".join)
    return parts


_malformed = _malformed_doc()


# ---------------------------------------------------------------------------
# Round-trip / API-exercising documents
# ---------------------------------------------------------------------------
# The parser is instrumented together with serialize / copy / equals / validate
# entry points. Feed structurally rich documents that exercise those paths:
# nested containers, mixed types, unicode strings (incl. escapes), and
# duplicate keys (which exercise equals / deep-copy on objects).

_rt_string = st.one_of(
    _string,
    st.sampled_from(
        [
            '"\\uD834\\uDD1E"',
            '"\\uD800\\uDC00"',
            '"\\uD800"',
            '"\\uDC00"',
            '"\\u0000"',
            '"\\u001f"',
            '"\\u007f"',
            '"\\u00e9\\u20ac"',
            '""',
            '"a\\nb\\tc\\"d\\\\e"',
            '"' + "x" * 64 + '"',
        ]
    ),
)

_rt_value = st.recursive(
    st.one_of(
        _rt_string,
        any_number,
        st.sampled_from(["true", "false", "null"]),
    ),
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=5).map(
            lambda vs: "[" + ",".join(vs) + "]"
        ),
        st.lists(
            st.tuples(_rt_string, st.just(":"), children).map("".join),
            min_size=0,
            max_size=5,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=20,
)


# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

strategy = st.one_of(
    _value,
    _deep,
    _malformed,
    _extreme_numbers,
    _rt_value,
    st.sampled_from(
        [
            "",
            " ",
            "\t\n\r ",
            "-",
            "+",
            ".",
            "1e309",
            "{}",
            "[]",
            '{"a":1,"a":2}',
            '{"k":0,"k":1}',
            '{"a":1,}',
            '{"a" 1}',
            '["a",,]',
            '["a" "b"]',
            '"unterminated',
            '"\\uD800"',
            '"\\uD800\\uDC00"',
            '"\\u0000"',
            '"\x01\x02"',
            "1abc",
            "[]xyz",
            "1 garbage",
            "-.",
            ".5",
            "1.",
            "01",
            "+1",
            # Round-trip / API exercising seeds
            '{"a":{"b":{"c":[1,2,3,{"d":"\\u00e9"}]}}}',
            '[{"x":1},{"x":1},{"x":2}]',
            '{"dup":1,"dup":1,"dup":2}',
            '[[[[[["deep"]]]]]]',
            '{"s":"\\uD834\\uDD1E","n":-0.0,"b":true,"z":null}',
            '{"a":[],"b":{},"c":[[]],"d":{"e":{}}}',
        ]
    ),
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 74.46,
  "region_coverage_pct": 85.19,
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