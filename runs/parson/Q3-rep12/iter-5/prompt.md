Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

MAX_DEPTH = 2048

# ---------- leaf pieces ----------

safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\x00"\\',
)

def _esc():
    simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
    hexdig = st.sampled_from("0123456789abcdefABCDEF")
    unicode_esc = st.tuples(st.just("\\u"), st.lists(hexdig, min_size=4, max_size=4)).map(
        lambda t: t[0] + "".join(t[1])
    )
    surrogate = st.sampled_from(["\\ud800", "\\udfff", "\\ud83d\\ude00", "\\uD800\\uDC00"])
    nul_esc = st.just("\\u0000")
    return st.one_of(simple, unicode_esc, surrogate, nul_esc)

def _string_body():
    return st.one_of(
        st.lists(st.one_of(safe_chars, _esc()), max_size=8).map("".join),
        st.just(""),
        st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters='\x00"\\'), max_size=6),
        st.just("\\u0000"),
        st.just("\\ud800"),
        st.just("a\\u0000b"),
    )

def _string():
    return st.tuples(st.just('"'), _string_body(), st.just('"')).map(lambda t: "".join(t))

# numbers: legal, extreme, and malformed-but-interesting
_legal_int = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=-(10**18), max_value=-1).map(str),
)

def _frac():
    return st.tuples(st.just("."), st.lists(st.sampled_from("0123456789"), min_size=1, max_size=6)).map(
        lambda t: t[0] + "".join(t[1])
    )

def _exp():
    return st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.lists(st.sampled_from("0123456789"), min_size=1, max_size=4),
    ).map(lambda t: t[0] + t[1] + "".join(t[2]))

def _number():
    sign = st.sampled_from(["", "-"])
    body = st.tuples(
        _legal_int,
        st.one_of(st.just(""), _frac()),
        st.one_of(st.just(""), _exp()),
    ).map(lambda t: t[0] + t[1] + t[2])
    extreme = st.sampled_from([
        "1e309", "-1e309", "1e999", "1e-999", "1e308", "1.7976931348623157e308",
        "1e400", "-1e400", "0e999999", "123456789012345678901234567890",
        "1e+000000000000000000001", "1E-000000000000000000001",
        "1.0e309", "9" * 40, "-" + "9" * 40,
    ])
    malformed = st.sampled_from([
        "-", "+", ".5", "+1", "01", "00", "1.", "-.5", "+.5", "1e", "1e+",
        "--1", "1..2", "0x10", "1e309abc", "-", "1e-", "0123",
    ])
    return st.one_of(
        st.tuples(sign, body).map(lambda t: t[0] + t[1]),
        extreme,
        malformed,
    )

# ---------- recursive values ----------

def _value(depth):
    if depth <= 0:
        return st.one_of(
            _string(),
            _number(),
            st.sampled_from(["true", "false", "null"]),
        )
    return st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _obj(depth - 1),
        _arr(depth - 1),
    )

def _pair(depth):
    return st.tuples(_string(), st.just(":"), _value(depth)).map(lambda t: "".join(t))

def _obj(depth):
    empty = st.just("{}")
    nonempty = st.tuples(
        st.just("{"),
        st.lists(_pair(depth), min_size=1, max_size=4),
        st.just("}"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2])
    # duplicate keys: same key twice
    dup = st.tuples(
        st.just("{"),
        _string(),
        st.just(":"),
        _value(depth),
        st.just(","),
        _string(),
        st.just(":"),
        _value(depth),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[1] + t[6] + t[7] + t[8])
    return st.one_of(empty, nonempty, dup)

def _arr(depth):
    empty = st.just("[]")
    nonempty = st.tuples(
        st.just("["),
        st.lists(_value(depth), min_size=1, max_size=4),
        st.just("]"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2])
    return st.one_of(empty, nonempty)

# ---------- deep nesting near the cap ----------

def _deep_nesting():
    # Concentrate near MAX_DEPTH: pick a depth near the limit.
    depth = st.one_of(
        st.integers(min_value=max(1, MAX_DEPTH - 8), max_value=MAX_DEPTH + 4),
        st.integers(min_value=1, max_value=64),
        st.sampled_from([MAX_DEPTH - 1, MAX_DEPTH, MAX_DEPTH + 1, 1000, 2000]),
    )
    kind = st.sampled_from(["[", "{"])
    return st.tuples(depth, kind, _value(0)).map(_build_deep)

def _build_deep(t):
    depth, opener, inner = t
    depth = max(1, depth)
    if opener == "[":
        return "[" * depth + inner + "]" * depth
    else:
        return '{"k":' * depth + inner + "}" * depth

# ---------- malformed near-valid ----------

def _malformed():
    return st.sampled_from([
        "[,]", "[1,,2]", "[1,]", "{,}", '{"a":1,}', '{"a" 1}', '{"a":}',
        '{"a":1 "b":2}', '{"a":1,,"b":2}', '{"a":1', '[1,2', '"unterminated',
        '"abc', '[', '{', '{"a"', '{"a":', '[1 2]', '{a:1}', "{'a':1}",
        'tru', 'fals', 'nul', 'True', 'NULL', '[]]', '{} }', '[1]]',
        '{"a":1}}', '[,]', '[,1]', '[1,]', '{"a":1,,"b":2}',
        '  ', '', '\t\n\r', '[]xyz', '1abc', '1 garbage', '[]xyz',
        '"\\q"', '"\\u12"', '"\\uZZZZ"', '"\\x41"',
        '{"a":1}{"b":2}', '[1][2]', '1 2', 'truefalse',
    ])

# ---------- trailing content ----------

def _trailing(depth):
    return st.tuples(_value(depth), st.sampled_from(["x", " garbage", "[]", "{}", "1", "null", " "])).map(
        lambda t: t[0] + t[1]
    )

# ---------- round-trip / serialize / copy / equals / validate exercises ----------

def _roundtrip():
    # Valid documents that exercise serialize/copy/equals/validate paths.
    # Build a value, then optionally re-parse via json to force serializer paths.
    doc = st.one_of(
        _value(3),
        st.tuples(st.just("["), st.lists(_value(2), min_size=0, max_size=5), st.just("]")).map(
            lambda t: t[0] + ",".join(t[1]) + t[2]
        ),
        st.tuples(st.just("{"), st.lists(_pair(2), min_size=0, max_size=5), st.just("}")).map(
            lambda t: t[0] + ",".join(t[1]) + t[2]
        ),
    )
    return doc

def _serialize_targets():
    # Strings/keys that stress json_serialize_string: control chars,
    # unicode, escapes, and long runs.
    pieces = st.one_of(
        st.just("\\u0000"),
        st.just("\\u001f"),
        st.just("\\u007f"),
        st.just("\\u0080"),
        st.just("\\u00ff"),
        st.just("\\u07ff"),
        st.just("\\u0800"),
        st.just("\\uffff"),
        st.just("\\ud83d\\ude00"),
        st.just("\\ud800"),
        st.just("\\udfff"),
        st.just("\\\\"),
        st.just('\\"'),
        st.just("\\n\\t\\r\\b\\f"),
        st.just("\\/"),
        st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters='\x00"\\'), min_size=0, max_size=32),
    )
    return st.lists(pieces, min_size=0, max_size=6).map(lambda xs: '"' + "".join(xs) + '"')

def _serialize_doc():
    # Documents whose keys and string values are chosen to hit
    # json_serialize_string and json_serialize_to_buffer_r branches.
    key = _serialize_targets()
    val = st.one_of(
        _serialize_targets(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        st.just("[]"),
        st.just("{}"),
    )
    return st.tuples(key, st.just(":"), val).map(lambda t: t[0] + t[1] + t[2])

def _serialize_object():
    return st.tuples(
        st.just("{"),
        st.lists(_serialize_doc(), min_size=0, max_size=6),
        st.just("}"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2])

def _serialize_array():
    return st.tuples(
        st.just("["),
        st.lists(st.one_of(_serialize_targets(), _number(), _serialize_object()), min_size=0, max_size=6),
        st.just("]"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2])

def _validate_candidates():
    # Valid-looking and invalid-looking inputs to exercise json_validate.
    return st.one_of(
        _roundtrip(),
        _serialize_object(),
        _serialize_array(),
        _malformed(),
        st.sampled_from([
            '{"a":1,"a":2}',
            '{"a":1,"b":2,"a":3}',
            '{"":1}',
            '{"k":1,"k":2,"k":3}',
            '[1,2,3,4,5,6,7,8,9,10]',
            '{"nested":{"deep":{"deeper":[1,2,3]}}}',
            ' \t\n{"a":1}\r\n ',
            '{"a":"\\u0000"}',
            '{"a":"\\ud83d\\ude00"}',
            '{"a":"\\ud800"}',
            '{"a":1e309}',
            '{"a":-0}',
            '{"a":0.0}',
            '{"a":1.0e-10}',
            '[]',
            '{}',
            'null',
            'true',
            'false',
            '""',
            '0',
        ]),
    )

# ---------- top-level strategy ----------

def _top():
    base = _value(4)
    return st.one_of(
        base,
        _deep_nesting(),
        _malformed(),
        _trailing(2),
        st.just("{}"),
        st.just("[]"),
        st.just("null"),
        st.just("true"),
        st.just("false"),
        # New: exercise serialize/copy/equals/validate paths.
        _roundtrip(),
        _serialize_object(),
        _serialize_array(),
        _serialize_targets(),
        _validate_candidates(),
    )

strategy = _top()
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 73.37,
  "region_coverage_pct": 83.66,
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