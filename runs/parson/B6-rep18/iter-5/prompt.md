Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------

# Safe code points for strings (no raw NUL, no unescaped control chars).
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # avoid lone surrogates in Python str
    blacklist_characters="\x00\"\\\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
    "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
)

_escape_sequences = st.sampled_from(
    [
        '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
        "\\u0000", "\\u0001", "\\u001f", "\\u0020", "\\u007f",
        "\\u00e9", "\\u20ac", "\\uffff", "\\uFFFF",
        "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",  # surrogate escapes
        "\\uD834\\uDD1E",  # valid surrogate pair
        "\\u12ab", "\\uABCD", "\\u000a", "\\u000d",
        "\\uD800\\uD800", "\\uDC00\\uD800",  # invalid surrogate orderings
        "\\uD800\\u0041", "\\uDC00\\u0041",  # lone surrogate followed by BMP
        "\\u", "\\u0", "\\u00", "\\u000",  # truncated unicode escapes
        "\\uZZZZ", "\\uGGGG", "\\u 123", "\\u-123",  # invalid hex
        "\\U0041", "\\U00000041",  # uppercase U escape
        "\\x41", "\\xZZ", "\\0", "\\a", "\\v", "\\'",  # invalid escapes
        "\\",  # trailing backslash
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
    _int_digits,  # may include leading zeros -> exercise reject path
    st.just(""),
)

_frac_part = st.one_of(
    st.just(""),
    st.tuples(st.just("."), st.text("0123456789", min_size=1, max_size=20)).map("".join),
    st.just("."),  # trailing dot, malformed-ish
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

# Extreme magnitudes / overflow values.
_extreme_numbers = st.sampled_from(
    [
        "1e309", "-1e309", "1e308", "1e-309", "1E400", "-1E400",
        "1.7976931348623157e308", "1.8e308", "5e-324", "1e-400",
        "0e0", "0.0", "-0", "-0.0", "1e01", "1E+01", "1e-01",
        "123456789012345678901234567890",
        "9" * 30, "0." + "0" * 20 + "1",
        ".5", "1.", "-.", "+1", "+0.5", "01", "00", "-01",
        "1e", "1e+", "1e-", ".", "-",
        "1e999999999999", "-1e999999999999",  # huge exponent digits
        "0e999999999999", "1.0e-999999999999",
        "1" + "0" * 400,  # 400-digit integer
        "0." + "9" * 400,  # long fraction
        "1e" + "0" * 100,  # long exponent
        "-0e-0", "+0e+0", "00.00e00",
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
        # BOM and other unicode oddities
        "\ufeff", "\u2028", "\u2029", "\u00a0",
        # comments (not valid JSON)
        "//", "/*", "*/", "//x\n", "/*x*/",
        # single quotes
        "'a'", "{'a':1}", "['a']",
        # trailing garbage after valid value
        "1 2", "{} {}", "[] []", "true false",
        # duplicate-ish structural
        "{{}}", "[[]]", "{[]}", "[{}]",
        # stray escapes outside strings
        "\\n", "\\t", "\\u0041",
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
        # concentrate near the limit but keep some variety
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
# Top-level strategy
# ---------------------------------------------------------------------------

strategy = st.one_of(
    _value,
    _deep,
    _malformed,
    _extreme_numbers,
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
            '{"a":1,"a":2}',  # duplicate keys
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
            # UTF-8 BOM prefix
            "\ufeff{}",
            "\ufeff[]",
            # UTF-16/32 BOM bytes represented as latin-1 chars
            "\xff\xfe{\x00}\x00",
            "\xfe\xff\x00{\x00}",
            "\x00\x00\xfe\xff\x00\x00\x00{",
            # NUL byte inside a document
            "{\x00}",
            "[\x001]",
            "\x001",
            # Very long string without escapes
            '"' + "a" * 5000 + '"',
            # Very long key
            '{"' + "k" * 5000 + '":1}',
            # Many siblings
            "[" + ",".join(["0"] * 1000) + "]",
            # Mixed-type array
            '[1,"a",true,false,null,{},[],1.5e10]',
            # Nested empty containers
            "[[[[[[]]]]]]",
            "{{{{{{}}}}}}",
            # Whitespace-heavy
            "  {\n\t\"a\" : \r\n 1 }  ",
            # Trailing newline / whitespace
            "{}\n",
            "[]\n\n",
            "1\n",
            # Numbers with all whitespace
            " \t\r\n 1 \t\r\n ",
            # Lone structural chars
            "{", "}", "[", "]", ":", ",",
            # Repeated structural chars
            "{{{{", "}}}}", "[[[[", "]]]]", "::::", ",,,,",
            # Strings with all escape types
            '"\\"\\\\\\/\\b\\f\\n\\r\\t"',
            # String with embedded quote
            '"a\\"b"',
            # Empty key
            '{"":0}',
            # Empty string value
            '{"a":""}',
        ]
    ),
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.