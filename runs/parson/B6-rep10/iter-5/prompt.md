Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- leaf building blocks ----------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\x00"\\',
)
_safe_text = st.text(_safe_chars, max_size=8)

_hex4 = st.text(st.sampled_from("0123456789abcdefABCDEF"), min_size=4, max_size=4)

_escapes = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    _hex4.map(lambda h: "\\u" + h),
    st.sampled_from(["\\u0000", "\\uD800", "\\uDC00", "\\uDBFF", "\\uDFFF",
                     "\\uD834\\uDD1E", "\\u0001", "\\u001F", "\\u007F"]),
)

_string_body = st.lists(
    st.one_of(_safe_text, _escapes), max_size=6
).map("".join)

_strings = _string_body.map(lambda b: '"' + b + '"')

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=9).map(str),
    st.integers(min_value=10, max_value=10**18).map(str),
    st.sampled_from(["0", "1", "9", "10", "123456789012345678901234567890"]),
)

_frac = st.one_of(
    st.just(""),
    st.integers(min_value=0, max_value=10**6).map(lambda n: "." + str(n)),
    st.sampled_from([".0", ".5", ".000001", ".999999999999"]),
)

_exp = st.one_of(
    st.just(""),
    st.tuples(st.sampled_from(["e", "E"]),
              st.sampled_from(["", "+", "-"]),
              st.integers(min_value=0, max_value=400).map(str)).map("".join),
    st.sampled_from(["e309", "e-309", "e999", "e-999", "E+308", "e01", "e0"]),
)

_numbers = st.tuples(
    st.sampled_from(["", "-"]), _int_part, _frac, _exp
).map(lambda t: "".join(t))

# ---------- malformed / edge bits ----------

_malformed_numbers = st.sampled_from([
    "-", "+", "+1", ".5", "-.5", "1.", "01", "-01", "00", "1e", "1e+",
    "1..2", "--1", "0x10", "1e309", "-1e309", "Infinity", "NaN",
])

_malformed_strings = st.sampled_from([
    '"', '"abc', '"abc\\', '"\\u12"', '"\\uZZZZ"', '"a\tb"', '"a\nb"',
])

# ---------- recursive JSON values ----------

_json_null = st.just("null")
_json_bool = st.sampled_from(["true", "false"])
_json_leaf = st.one_of(_json_null, _json_bool, _strings, _numbers)

# depth control: concentrate near the 2048 cap
_deep_depth = st.one_of(
    st.integers(min_value=1, max_value=16),
    st.integers(min_value=1000, max_value=2048),
    st.sampled_from([2046, 2047, 2048, 2049, 2050]),
)


@st.composite
def _deep_nesting(draw):
    depth = draw(_deep_depth)
    open_c = draw(st.sampled_from(["[", "{"]))
    close_c = "]" if open_c == "[" else "}"
    if open_c == "[":
        inner = draw(_json_leaf)
        return open_c * depth + inner + close_c * depth
    # object: need keys; use unique short keys
    inner = '"k":' + draw(_json_leaf)
    return open_c * depth + inner + close_c * depth


def _value_children(draw):
    return draw(_json_leaf)


_json_value = st.recursive(
    _json_leaf,
    lambda children: st.one_of(
        # array
        st.lists(children, max_size=4).map(lambda xs: "[" + ",".join(xs) + "]"),
        # object with unique keys
        st.lists(
            st.tuples(_strings, children), max_size=4, unique_by=lambda kv: kv[0]
        ).map(lambda kvs: "{" + ",".join(k + ":" + v for k, v in kvs) + "}"),
        # duplicate keys (expect rejection)
        st.lists(
            st.tuples(st.just('"k"'), children), min_size=2, max_size=3
        ).map(lambda kvs: "{" + ",".join(k + ":" + v for k, v in kvs) + "}"),
    ),
    max_leaves=12,
)

# ---------- near-valid malformed whole documents ----------

_malformed_docs = st.one_of(
    st.sampled_from([
        "", " ", "{", "}", "[", "]", "{,}", "[,]", "[1,,2]", '{"a":}',
        '{"a" 1}', '{"a":1,}', "[1,2,]", '{"a":1 "b":2}', "[1 2]",
        '[1,]', '{"a":1,,"b":2}', '{"a":1', "[1,2", '{"a"', '[,1]',
        "{}[]", "[]{}", "1 2", "true false", "null null",
    ]),
    st.tuples(_json_value, st.sampled_from([
        "x", " garbage", "1abc", "]", "}", "[]", "{}", "  ", "\t\n",
    ])).map(lambda t: t[0] + t[1]),
    _json_value.map(lambda v: v + "trailing"),
)

# ---------- top-level strategy ----------

_whitespace = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

_document = st.one_of(
    _json_value,
    _deep_nesting(),
    _malformed_docs,
    _malformed_numbers,
    _malformed_strings,
    st.just("{}"),
    st.just("[]"),
    st.just('{"k":0,"k":1}'),
    st.just("1e309"),
    st.just("-"),
    st.just('"\\u0000"'),
    st.just('"\\uD800"'),
)


@st.composite
def _with_ws(draw):
    doc = draw(_document)
    lead = draw(_whitespace)
    trail = draw(_whitespace)
    return lead + doc + trail


# improved: also generate valid JSON via json.dumps of structured data,
# and inject structural mutations (truncation, byte flips) at random offsets
# to exercise parser error paths more thoroughly.

@st.composite
def _structured_json(draw):
    py_value = draw(st.recursive(
        st.one_of(
            st.none(),
            st.booleans(),
            st.integers(min_value=-(10**18), max_value=10**18),
            st.floats(allow_nan=False, allow_infinity=False),
            st.text(_safe_chars, max_size=8),
        ),
        lambda children: st.one_of(
            st.lists(children, max_size=4),
            st.dictionaries(
                st.text(_safe_chars, max_size=6), children, max_size=4
            ),
        ),
        max_leaves=12,
    ))
    return json.dumps(py_value, ensure_ascii=draw(st.booleans()))


@st.composite
def _mutated(draw):
    base = draw(_document)
    if not base:
        return base
    op = draw(st.sampled_from(["truncate", "flip", "dup", "insert"]))
    if op == "truncate":
        cut = draw(st.integers(min_value=0, max_value=len(base)))
        return base[:cut]
    if op == "flip":
        i = draw(st.integers(min_value=0, max_value=len(base) - 1))
        c = draw(st.characters(blacklist_categories=("Cs",)))
        return base[:i] + c + base[i + 1:]
    if op == "dup":
        i = draw(st.integers(min_value=0, max_value=len(base) - 1))
        return base[:i] + base[i] + base[i:]
    i = draw(st.integers(min_value=0, max_value=len(base)))
    c = draw(st.sampled_from([",", ":", "[", "]", "{", "}", '"', "\\", "0", "e"]))
    return base[:i] + c + base[i:]


_document = st.one_of(
    _document,
    _structured_json(),
    _mutated(),
)


@st.composite
def _with_ws(draw):
    doc = draw(_document)
    lead = draw(_whitespace)
    trail = draw(_whitespace)
    return lead + doc + trail


strategy = _with_ws()
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.