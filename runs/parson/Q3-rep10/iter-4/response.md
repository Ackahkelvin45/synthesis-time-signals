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


# ---------- round-trip documents to exercise serialize / copy / equals / validate ----------

@st.composite
def _roundtrip_doc(draw):
    # Build a structured JSON value, render as text, and ensure it parses cleanly
    # so downstream serialize/copy/equals/validate paths get exercised.
    kind = draw(st.sampled_from(["scalar", "array", "object", "nested", "dupkey"]))
    if kind == "scalar":
        v = draw(st.one_of(_json_null, _json_bool, _numbers, _strings))
        return v
    if kind == "array":
        n = draw(st.integers(min_value=0, max_value=5))
        items = [draw(st.one_of(_json_null, _json_bool, _numbers, _strings)) for _ in range(n)]
        return "[" + ",".join(items) + "]"
    if kind == "object":
        n = draw(st.integers(min_value=0, max_value=5))
        keys = draw(st.lists(_strings, min_size=n, max_size=n, unique=True))
        vals = [draw(st.one_of(_json_null, _json_bool, _numbers, _strings)) for _ in range(n)]
        return "{" + ",".join(k + ":" + v for k, v in zip(keys, vals)) + "}"
    if kind == "nested":
        depth = draw(st.integers(min_value=1, max_value=6))
        inner = draw(st.one_of(_json_null, _json_bool, _numbers, _strings))
        return "[" * depth + inner + "]" * depth
    # dupkey: valid JSON text with duplicate keys, to exercise equals/copy on dup keys
    return '{"k":' + draw(st.one_of(_json_null, _json_bool, _numbers, _strings)) + \
           ',"k":' + draw(st.one_of(_json_null, _json_bool, _numbers, _strings)) + "}"


# ---------- valid documents to drive serialize / copy / equals / validate ----------

@st.composite
def _valid_value_text(draw, depth=0):
    # Build a guaranteed-valid JSON text, biased toward nested structures with
    # diverse strings (including escapes) and numbers so serialize_string,
    # serialize_to_buffer_r, deep_copy, equals, and validate all get exercised.
    choices = ["null", "bool", "num", "str"]
    if depth < 4:
        choices += ["array", "object"]
    kind = draw(st.sampled_from(choices))
    if kind == "null":
        return "null"
    if kind == "bool":
        return draw(_json_bool)
    if kind == "num":
        return draw(_numbers)
    if kind == "str":
        return draw(_strings)
    if kind == "array":
        n = draw(st.integers(min_value=0, max_value=4))
        items = [_valid_value_text(depth + 1) for _ in range(n)]
        return "[" + ",".join(draw(i) for i in items) + "]"
    # object with unique keys
    n = draw(st.integers(min_value=0, max_value=4))
    keys = draw(st.lists(_strings, min_size=n, max_size=n, unique=True))
    vals = [_valid_value_text(depth + 1) for _ in range(n)]
    return "{" + ",".join(k + ":" + draw(v) for k, v in zip(keys, vals)) + "}"


@st.composite
def _serialize_roundtrip(draw):
    # Strictly valid JSON text with surrounding whitespace, suitable for the
    # full parse -> serialize/copy/equals/validate pipeline.
    doc = draw(_valid_value_text())
    lead = draw(_whitespace)
    trail = draw(_whitespace)
    return lead + doc + trail


# ---------- focused drivers for serialize / copy / equals / validate ----------

@st.composite
def _serialize_stress(draw):
    # Build valid JSON with strings containing every escape flavor and numbers
    # spanning the full range, to heavily exercise json_serialize_string and
    # json_serialize_to_buffer_r.
    n = draw(st.integers(min_value=1, max_value=6))
    parts = []
    for _ in range(n):
        kind = draw(st.sampled_from(["str", "num", "esc", "unicode"]))
        if kind == "str":
            parts.append(draw(_strings))
        elif kind == "num":
            parts.append(draw(_numbers))
        elif kind == "esc":
            body = draw(st.lists(_escapes, min_size=1, max_size=4)).__iter__()
            parts.append('"' + "".join(body) + '"')
        else:
            # unicode escapes and raw safe text mixed
            body = draw(st.lists(
                st.one_of(_safe_text, _hex4.map(lambda h: "\\u" + h)),
                min_size=1, max_size=5,
            ))
            parts.append('"' + "".join(body) + '"')
    return "[" + ",".join(parts) + "]"


@st.composite
def _validate_stress(draw):
    # Generate valid JSON with diverse structures, then optionally wrap it in
    # a structure that must be validated (arrays/objects nested several levels).
    inner = draw(_valid_value_text())
    depth = draw(st.integers(min_value=0, max_value=3))
    if depth == 0:
        return inner
    open_c = draw(st.sampled_from(["array", "object"]))
    if open_c == "array":
        return "[" * depth + inner + "]" * depth
    # object nesting with keys
    key = draw(_strings)
    return "{" + ",".join('"k%d":' % i for i in range(depth)) + key + ":" + inner + "}" * 1 if depth == 1 else \
           "{" + ",".join('"k%d":' % i for i in range(depth)) + key + ":" + inner + "}" * 1


strategy = st.one_of(
    _with_ws(),
    _roundtrip_doc(),
    _serialize_roundtrip(),
    _serialize_stress(),
    _validate_stress(),
)
```