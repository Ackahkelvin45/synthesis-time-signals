```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Basic lexical pieces
# ---------------------------------------------------------------------------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                         '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f'
                         '\\',
)

_hex = "0123456789abcdefABCDEF"

def _hex4():
    return st.text(alphabet=_hex, min_size=4, max_size=4)

_unicode_escape = _hex4().map(lambda h: "\\u" + h)

_surrogate_escape = st.sampled_from([
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD800\\uDC00",
    "\\uDBFF\\uDFFF",
    "\\uD800\\uD800",
])

_simple_escape = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_escape = st.one_of(_simple_escape, _unicode_escape, _surrogate_escape)

_string_char = st.one_of(_safe_chars, _escape)

_string_body = st.lists(_string_char, max_size=12).map("".join)

_string = _string_body.map(lambda b: '"' + b + '"')

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digit = st.integers(min_value=0, max_value=9).map(str)
_nonzero_digit = st.integers(min_value=1, max_value=9).map(str)

_int_part = st.one_of(
    st.just("0"),
    _nonzero_digit.flatmap(lambda d: st.lists(_digit, min_size=0, max_size=18).map(lambda ds: d + "".join(ds))),
)

_frac_part = st.lists(_digit, min_size=1, max_size=18).map(lambda ds: "." + "".join(ds))

_exp_part = st.builds(
    lambda e, sign, digits: e + sign + digits,
    e=st.sampled_from(["e", "E"]),
    sign=st.sampled_from(["", "+", "-"]),
    digits=st.lists(_digit, min_size=1, max_size=5).map("".join),
)

_number = st.builds(
    lambda sign, ip, fp, ep: sign + ip + fp + ep,
    sign=st.sampled_from(["", "-"]),
    ip=_int_part,
    fp=st.one_of(st.just(""), _frac_part),
    ep=st.one_of(st.just(""), _exp_part),
)

_extreme_number = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-309", "1e999999", "-1e999999",
    "1" + "0" * 400, "-" + "9" * 400,
    "0.0000" + "0" * 300 + "1",
    "1e+0000000001", "1E-0000000001",
    "123456789012345678901234567890",
])

_malformed_number = st.sampled_from([
    "+1", ".5", "-.5", "1.", "01", "-01", "00", "1e", "1e+", "1E-",
    "-", "-.", "+", "0x10", "1_000", "Infinity", "NaN", "-Infinity",
    "1.2.3", "1e1e1", "--1", "+-1",
])

# ---------------------------------------------------------------------------
# Malformed fragments
# ---------------------------------------------------------------------------

_unterminated_string = _string_body.map(lambda b: '"' + b)

_malformed_value = st.one_of(
    _malformed_number,
    _unterminated_string,
    st.just("tru"), st.just("fals"), st.just("nul"),
    st.just("True"), st.just("NULL"),
    st.just("'single'"),
    st.just(""),
)

# ---------------------------------------------------------------------------
# Recursive JSON values
# ---------------------------------------------------------------------------

_leaf = st.one_of(
    _string,
    _number,
    _extreme_number,
    st.sampled_from(["true", "false", "null"]),
    _malformed_value,
)

_key = st.one_of(_string, _unterminated_string)

def _join(parts):
    return "".join(parts)

@st.composite
def _json_value(draw, depth):
    if depth <= 0:
        return draw(_leaf)

    kind = draw(st.integers(min_value=0, max_value=4))
    if kind <= 1:
        return draw(_leaf)
    elif kind == 2:
        n = draw(st.integers(min_value=0, max_value=4))
        pairs = []
        for _ in range(n):
            k = draw(_key)
            v = draw(_json_value(depth - 1))
            pairs.append(k + ":" + v)
        if pairs and draw(st.booleans()):
            pairs.append(draw(st.sampled_from(pairs)))
        return "{" + ",".join(pairs) + "}"
    else:
        n = draw(st.integers(min_value=0, max_value=5))
        items = [draw(_json_value(depth - 1)) for _ in range(n)]
        return "[" + ",".join(items) + "]"


_value = st.integers(min_value=0, max_value=6).flatmap(lambda d: _json_value(d))

# ---------------------------------------------------------------------------
# Deep nesting near the parser's 2048 cap
# ---------------------------------------------------------------------------

def _deep_nesting(depth, opener, closer, inner):
    return opener * depth + inner + closer * depth

_deep_depth = st.one_of(
    st.integers(min_value=1, max_value=10),
    st.integers(min_value=1000, max_value=2048),
    st.integers(min_value=2040, max_value=2060),
    st.integers(min_value=2049, max_value=2100),
)

_deep_array = st.builds(
    lambda d, inner: _deep_nesting(d, "[", "]", inner),
    d=_deep_depth,
    inner=st.one_of(st.just("0"), st.just('"x"'), st.just("null"), st.just(""), st.just("1e309")),
)

_deep_object = st.builds(
    lambda d, inner: _deep_nesting(d, '{"k":', "}", inner),
    d=_deep_depth,
    inner=st.one_of(st.just("0"), st.just('"x"'), st.just("null"), st.just("")),
)

# ---------------------------------------------------------------------------
# Edge-case literals
# ---------------------------------------------------------------------------

_edge_literals = st.sampled_from([
    "{}", "[]", "null", "true", "false", "0", "-0", '""',
    '{"":0}', '{"a":{}}', '[[]]', '[{}]', '[[[]]]',
    '{"a":1,"a":2}',
    '{"a":1,"b":2,"a":3}',
    '{"k":0,"k":1}',
    '{"a":1,}',
    '[1,2,]',
    '[1,,2]',
    '[,]',
    '{"a" 1}',
    '{"a":}',
    '{:1}',
    '{"a":1',
    '[1,2',
    '"unterminated',
    '"\\u0000"',
    '"\\uD800"',
    '"\\uD800\\uDC00"',
    '"\\uD800\\uD800"',
    '"\\uZZZZ"',
    '"\\q"',
    '"a\x01b"',
    '"a\tb"',
    '1abc',
    '1 garbage',
    '[]xyz',
    'null null',
    '-',
    '-.',
    '1e309',
    '-1e309',
    '1e-309',
    '0.1e1',
    '1E+2',
    '1e01',
    '100000000000000000000000',
    '01',
    '-01',
    '+1',
    '.5',
    '1.',
    '"\\/"',
    '"\\\\"',
    '"\\b\\f\\n\\r\\t"',
])

# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

_core = st.one_of(
    _value,
    _deep_array,
    _deep_object,
    _edge_literals,
    _malformed_value,
)

_trailing = st.one_of(
    st.just(""),
    st.just(" "),
    st.just("\n"),
    st.just(" garbage"),
    st.just("abc"),
    st.just(" null"),
    st.just("\t\r "),
)

_leading_ws = st.one_of(st.just(""), st.just(" "), st.just("\n\t"), st.just("  "))

def _assemble(lead, core, trail):
    return lead + core + trail

# ---------------------------------------------------------------------------
# Round-trip / serialize / validate coverage: produce strings that exercise
# json_serialize_* and json_validate paths by re-serializing parsed values.
# ---------------------------------------------------------------------------

_serialize_string = _string.map(lambda s: s)

_roundtrip_value = st.one_of(
    _string,
    _number,
    st.just("true"), st.just("false"), st.just("null"),
    st.builds(lambda a, b: "[" + a + "," + b + "]",
              a=st.one_of(_string, _number, st.just("true"), st.just("null")),
              b=st.one_of(_string, _number, st.just("false"), st.just("null"))),
    st.builds(lambda k, v: "{" + k + ":" + v + "}",
              k=_string,
              v=st.one_of(_string, _number, st.just("true"), st.just("null"))),
)

# ---------------------------------------------------------------------------
# Canonical scalars
# ---------------------------------------------------------------------------

_canonical_scalar = st.one_of(
    _string,
    _number,
    st.sampled_from(["true", "false", "null"]),
    st.just("0"), st.just("-0"), st.just("1"), st.just('""'),
    st.just('"\\\\"'), st.just('"\\""'), st.just('"\\/"'),
    st.just('"\\b\\f\\n\\r\\t"'),
    st.just('"\\u0000"'), st.just('"\\uD800\\uDC00"'),
    st.just('"\\uD800"'),
    st.just('"\\u00e9"'), st.just('"\\u20AC"'),
    st.just('"\\uD834\\uDD1E"'),
    st.just("1e309"), st.just("-1e309"), st.just("1e-309"),
    st.just("123456789012345678901234567890"),
)

@st.composite
def _canonical_doc(draw, depth):
    if depth <= 0:
        return draw(_canonical_scalar)

    kind = draw(st.integers(min_value=0, max_value=3))
    if kind == 0:
        return draw(_canonical_scalar)
    elif kind == 1:
        n = draw(st.integers(min_value=0, max_value=4))
        items = [draw(_canonical_doc(depth - 1)) for _ in range(n)]
        return "[" + ",".join(items) + "]"
    elif kind == 2:
        n = draw(st.integers(min_value=0, max_value=4))
        pairs = []
        for _ in range(n):
            k = draw(_string)
            v = draw(_canonical_doc(depth - 1))
            pairs.append(k + ":" + v)
        return "{" + ",".join(pairs) + "}"
    else:
        k = draw(_string)
        v = draw(_canonical_doc(depth - 1))
        return "{" + k + ":" + v + "," + k + ":" + v + "}"

_canonical_value = st.integers(min_value=0, max_value=5).flatmap(
    lambda d: _canonical_doc(d)
)

_canonical_deep = st.one_of(
    st.builds(lambda d, inner: _deep_nesting(d, "[", "]", inner),
              d=st.integers(min_value=1, max_value=64),
              inner=_canonical_scalar),
    st.builds(lambda d, inner: _deep_nesting(d, '{"k":', "}", inner),
              d=st.integers(min_value=1, max_value=64),
              inner=_canonical_scalar),
)

# ---------------------------------------------------------------------------
# Strings that force json_serialize_string through every escape branch.
# ---------------------------------------------------------------------------

_serialize_strings = st.one_of(
    st.just('""'),
    st.just('"a"'),
    st.just('"hello world"'),
    st.just('"\\""'),
    st.just('"\\\\"'),
    st.just('"\\/"'),
    st.just('"\\b\\f\\n\\r\\t"'),
    st.just('"\\u0000"'),
    st.just('"\\u001f"'),
    st.just('"\\u007f"'),
    st.just('"\\u00e9"'),
    st.just('"\\u20AC"'),
    st.just('"\\uD834\\uDD1E"'),
    st.just('"\\uD800\\uDC00"'),
    st.just('"\\uDBFF\\uDFFF"'),
    st.just('"\\uD800"'),
    st.just('"\\uDFFF"'),
    _string,
)

# ---------------------------------------------------------------------------
# Rich canonical docs that drive serializer / validator / deep-copy /
# equality branches.
# ---------------------------------------------------------------------------

@st.composite
def _rich_canonical_doc(draw, depth):
    if depth <= 0:
        if draw(st.booleans()):
            return draw(_serialize_strings)
        return draw(_canonical_scalar)

    kind = draw(st.integers(min_value=0, max_value=6))
    if kind == 0:
        return draw(_serialize_strings)
    elif kind == 1:
        return draw(_canonical_scalar)
    elif kind == 2:
        return draw(st.sampled_from(["[]", "{}"]))
    elif kind == 3:
        n = draw(st.integers(min_value=0, max_value=5))
        items = [draw(_rich_canonical_doc(depth - 1)) for _ in range(n)]
        return "[" + ",".join(items) + "]"
    elif kind == 4:
        n = draw(st.integers(min_value=0, max_value=5))
        pairs = []
        for _ in range(n):
            k = draw(_serialize_strings)
            v = draw(_rich_canonical_doc(depth - 1))
            pairs.append(k + ":" + v)
        return "{" + ",".join(pairs) + "}"
    elif kind == 5:
        k = draw(_serialize_strings)
        v = draw(_rich_canonical_doc(depth - 1))
        return "{" + k + ":" + v + "," + k + ":" + v + "}"
    else:
        n = draw(st.integers(min_value=1, max_value=4))
        items = []
        for _ in range(n):
            if draw(st.booleans()):
                k = draw(_serialize_strings)
                items.append("{" + k + ":" + draw(_rich_canonical_doc(depth - 1)) + "}")
            else:
                items.append(draw(_rich_canonical_doc(depth - 1)))
        return "[" + ",".join(items) + "]"

_rich_canonical_value = st.integers(min_value=0, max_value=6).flatmap(
    lambda d: _rich_canonical_doc(d)
)

_rich_canonical_deep = st.one_of(
    st.builds(lambda d, inner: _deep_nesting(d, "[", "]", inner),
              d=st.integers(min_value=1, max_value=64),
              inner=st.one_of(_serialize_strings, _canonical_scalar)),
    st.builds(lambda d, inner: _deep_nesting(d, '{"k":', "}", inner),
              d=st.integers(min_value=1, max_value=64),
              inner=st.one_of(_serialize_strings, _canonical_scalar)),
)

# ---------------------------------------------------------------------------
# IMPROVEMENT: force the validate/serialize/deep-copy/equals paths.
#
# The coverage report shows json_validate, json_serialize_to_buffer_r,
# json_serialize_string, json_value_deep_copy and json_value_equals all at
# 0% branches. Those functions are only reached when the parser is driven
# with a fully canonical, structurally rich, parser-accepted document.
# The previous top-level strategy diluted canonical docs with malformed
# _core inputs, so we now bias generation strongly toward rich canonical
# docs and add explicit top-level wrappers (arrays/objects) around the
# rich canonical value to guarantee the parser commits to those paths.
# ---------------------------------------------------------------------------

# Fully-canonical documents wrapped in a top-level container so the parser
# always enters the container recursion in json_validate / serialize.
_wrapped_canonical = st.one_of(
    _rich_canonical_value.map(lambda v: "[" + v + "]"),
    _rich_canonical_value.map(lambda v: "[" + v + "," + v + "]"),
    _rich_canonical_value.map(lambda v: '{"a":' + v + "}"),
    _rich_canonical_value.map(lambda v: '{"a":' + v + ',"b":' + v + "}"),
)

strategy = st.builds(
    _assemble,
    lead=_leading_ws,
    core=st.one_of(
        _wrapped_canonical,
        _wrapped_canonical,
        _rich_canonical_value,
        _rich_canonical_value,
        _rich_canonical_deep,
        _canonical_deep,
        _canonical_value,
        _roundtrip_value,
        _core,
    ),
    trail=_trailing,
).filter(lambda s: "\x00" not in s)
```