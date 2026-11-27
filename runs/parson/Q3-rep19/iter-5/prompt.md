Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- leaf strategies ----------

_hex = "0123456789abcdefABCDEF"

def _unicode_escape():
    # \uXXXX with a bias toward surrogate code units and edge code points
    specials = [
        "0000", "0001", "001F", "007F", "0080", "00FF",
        "D800", "DBFF", "DC00", "DFFF", "FFFD", "FFFF",
        "1F600", "10FFFF", "000A", "000D", "0022", "005C",
    ]
    return st.one_of(
        st.sampled_from([u"\\u" + s for s in specials]),
        st.tuples(*([st.sampled_from(_hex)] * 4)).map(lambda t: "\\u" + "".join(t)),
    )

def _string_char():
    simple = st.sampled_from(
        ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
    )
    safe = st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f'
        "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
    )
    return st.one_of(simple, _unicode_escape(), safe)

_string_body = st.lists(_string_char(), max_size=12).map("".join)

def _valid_string():
    return _string_body.map(lambda b: '"' + b + '"')

# ---------- numbers ----------

def _valid_number():
    int_part = st.one_of(
        st.just("0"),
        st.integers(min_value=1, max_value=9).map(str).flatmap(
            lambda h: st.lists(
                st.integers(min_value=0, max_value=9).map(str), max_size=18
            ).map(lambda d: h + "".join(d))
        ),
        st.integers(min_value=1, max_value=10 ** 18).map(str),
    )
    frac = st.one_of(
        st.just(""),
        st.lists(
            st.integers(min_value=0, max_value=9).map(str),
            min_size=1, max_size=18,
        ).map(lambda d: "." + "".join(d)),
    )
    exp = st.one_of(
        st.just(""),
        st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            st.lists(
                st.integers(min_value=0, max_value=9).map(str),
                min_size=1, max_size=4,
            ).map("".join),
        ).map(lambda t: t[0] + t[1] + t[2]),
    )
    sign = st.sampled_from(["", "-"])
    extreme = st.sampled_from([
        "1e309", "1E309", "-1e309", "1e-400", "1e999999", "1e-999999",
        "0e0", "-0", "0.0", "123456789012345678901234567890",
        "1.7976931348623157e308", "2.2250738585072014e-308",
        "5e-324", "1e308", "-1e308", "1e-308",
    ])
    composed = st.tuples(sign, int_part, frac, exp).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )
    return st.one_of(composed, extreme)

# ---------- malformed fragments ----------

def _malformed_scalar():
    return st.sampled_from([
        "+1", "+0", ".5", "-.5", "1.", "01", "-01", "00", "1e", "1e+",
        "1e-", "-", "-.", "e5", ".", "+", "--1", "1..2", "1e1e1",
        "0x10", "Infinity", "-Infinity", "NaN", "1_000", "1,2",
        "tru", "fals", "nul", "True", "NULL", "TRUE", "undefined",
        "1 2", "1abc", "[]xyz", "1 garbage",
    ])

# ---------- recursive structure ----------

def _ws():
    return st.lists(
        st.sampled_from([" ", "\t", "\n", "\r"]), max_size=2
    ).map("".join)

def _value(depth):
    if depth <= 0:
        return st.one_of(_valid_string(), _valid_number(),
                         st.sampled_from(["true", "false", "null"]))
    return st.one_of(
        _valid_string(),
        _valid_number(),
        st.sampled_from(["true", "false", "null"]),
        _obj(depth - 1),
        _arr(depth - 1),
    )

def _pair(depth):
    return st.tuples(
        _valid_string(), st.just(":"), _value(depth)
    ).map(lambda t: t[0] + t[1] + t[2])

def _obj(depth):
    empty = st.just("{}")
    nonempty = st.lists(_pair(depth), min_size=1, max_size=4).map(
        lambda ps: "{" + ",".join(ps) + "}"
    )
    return st.one_of(empty, nonempty)

def _arr(depth):
    empty = st.just("[]")
    nonempty = st.lists(_value(depth), min_size=1, max_size=5).map(
        lambda vs: "[" + ",".join(vs) + "]"
    )
    return st.one_of(empty, nonempty)

def _deep_nesting():
    # Concentrate near the 2048 cap: depths in a band around it.
    depth = st.one_of(
        st.integers(min_value=0, max_value=8),
        st.integers(min_value=2000, max_value=2050),
        st.integers(min_value=2040, max_value=2060),
    )
    kind = st.sampled_from(["arr", "obj", "mixed"])
    filler = st.one_of(_valid_string(), _valid_number(),
                       st.sampled_from(["true", "false", "null"]))
    return st.tuples(depth, kind, filler).map(_build_deep)

def _build_deep(t):
    depth, kind, filler = t
    if kind == "arr":
        return "[" * depth + filler + "]" * depth
    if kind == "obj":
        return '{"a":' * depth + filler + "}" * depth
    # mixed alternating
    left = []
    right = []
    for i in range(depth):
        if i % 2 == 0:
            left.append("[")
            right.append("]")
        else:
            left.append('{"k":')
            right.append("}")
    return "".join(left) + filler + "".join(reversed(right))

# ---------- malformed structural variants ----------

def _malformed_structural():
    return st.sampled_from([
        "{,}", "[,]", "[1,,2]", '{"a":1,,}', '{"a" 1}',
        '{"a":}', '{:1}', '{"a":1,}', "[1,2,]", "{", "}", "[", "]",
        '{"a":1', "[1,2", '"unterminated', '"abc', '"\\', '"\\u12"',
        '"\\uZZZZ"', '"\\x41"', '"\\uD800"', '"\\uDC00"',
        '{"a":1}{"b":2}', "[1][2]", "truefalse", "nullnull",
        "{'a':1}", '{"a":1 "b":2}', '[1 2 3]', '{"a"::1}',
        '{"a":1,,"b":2}', '[,1]', '{,}',
    ])

# ---------- top-level strategy ----------

_leaf_value = st.one_of(
    _valid_string(),
    _valid_number(),
    st.sampled_from(["true", "false", "null"]),
)

_recursive_value = st.recursive(
    _leaf_value,
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=5).map(
            lambda vs: "[" + ",".join(vs) + "]"
        ),
        st.lists(
            st.tuples(_valid_string(), children).map(lambda t: t[0] + ":" + t[1]),
            min_size=0, max_size=4,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=40,
)

_ws_wrapped = st.tuples(_ws(), _recursive_value, _ws()).map(
    lambda t: t[0] + t[1] + t[2]
)

# Bias toward inputs that exercise serialize / deep-copy / equals / validate
# paths: larger documents, many duplicate keys, mixed-type arrays, and
# round-trippable values. These functions are currently at 0% coverage.
def _serializable_doc():
    key_pool = st.lists(
        _valid_string(), min_size=1, max_size=6
    )
    def _mk(keys):
        def _obj_body(children):
            # many duplicate keys to stress equals / deep_copy
            pairs = st.lists(
                st.tuples(st.sampled_from(keys), children).map(
                    lambda t: t[0] + ":" + t[1]
                ),
                min_size=0, max_size=8,
            )
            return pairs.map(lambda ps: "{" + ",".join(ps) + "}")
        def _arr_body(children):
            return st.lists(children, min_size=0, max_size=8).map(
                lambda vs: "[" + ",".join(vs) + "]"
            )
        return st.recursive(
            st.one_of(_valid_string(), _valid_number(),
                      st.sampled_from(["true", "false", "null"])),
            lambda children: st.one_of(_obj_body(children), _arr_body(children)),
            max_leaves=60,
        )
    return key_pool.flatmap(_mk)

_serializable_wrapped = st.tuples(
    _ws(), _serializable_doc(), _ws()
).map(lambda t: t[0] + t[1] + t[2])

# Explicitly target serialize / deep-copy / equals / validate paths:
# a valid document followed by a trailing newline, and a valid document
# with embedded whitespace, both of which are common round-trip inputs.
def _roundtrip_doc():
    return st.tuples(_serializable_doc(), st.sampled_from(["", "\n", "\r\n", " "])).map(
        lambda t: t[0] + t[1]
    )

# ---------- serialize / equals / deep-copy / validate targeted docs ----------

# Documents designed to exercise json_serialize_string and
# json_serialize_to_buffer_r: strings with every escape class, control
# chars, lone surrogates, and long string bodies; nested docs whose
# serialization must recurse through buffers.
def _serialize_stress_string():
    pieces = st.one_of(
        st.sampled_from([
            '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
            "\\u0000", "\\u001F", "\\u007F", "\\u0080", "\\u00FF",
            "\\uD800", "\\uDC00", "\\uD83D\\uDE00", "\\uFFFF",
            "\\u0022", "\\u005C", "\\u000A", "\\u000D",
        ]),
        _unicode_escape(),
        st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f'
            "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
        ),
    )
    return st.lists(pieces, min_size=0, max_size=40).map(
        lambda ps: '"' + "".join(ps) + '"'
    )

def _serialize_doc():
    def _obj_body(children):
        return st.lists(
            st.tuples(_serialize_stress_string(), children).map(
                lambda t: t[0] + ":" + t[1]
            ),
            min_size=1, max_size=6,
        ).map(lambda ps: "{" + ",".join(ps) + "}")
    def _arr_body(children):
        return st.lists(children, min_size=1, max_size=6).map(
            lambda vs: "[" + ",".join(vs) + "]"
        )
    return st.recursive(
        st.one_of(
            _serialize_stress_string(),
            _valid_number(),
            st.sampled_from(["true", "false", "null"]),
        ),
        lambda children: st.one_of(_obj_body(children), _arr_body(children)),
        max_leaves=50,
    )

# Documents that json_value_equals must compare deeply: structurally
# identical shapes with matching and mismatching leaves, plus duplicate
# keys and reordered-but-equal objects/arrays.
def _equals_doc():
    key = st.sampled_from(['"a"', '"b"', '"c"', '"k"'])
    leaf = st.one_of(
        _valid_number(),
        st.sampled_from(["true", "false", "null"]),
        st.sampled_from(['""', '"x"', '"y"', '"xy"']),
    )
    def _obj(children):
        return st.lists(
            st.tuples(key, children).map(lambda t: t[0] + ":" + t[1]),
            min_size=0, max_size=5,
        ).map(lambda ps: "{" + ",".join(ps) + "}")
    def _arr(children):
        return st.lists(children, min_size=0, max_size=5).map(
            lambda vs: "[" + ",".join(vs) + "]"
        )
    return st.recursive(
        leaf,
        lambda c: st.one_of(_obj(c), _arr(c)),
        max_leaves=30,
    )

def _equals_pair():
    return st.tuples(_equals_doc(), _equals_doc()).map(
        lambda t: t[0] + "\n" + t[1]
    )

# json_validate accepts a document plus a schema; feed valid docs with
# a trailing newline so the validator's full scan path is reached.
def _validate_doc():
    return st.tuples(
        _serializable_doc(),
        st.sampled_from(["", "\n", " ", "\r\n", "\t"]),
    ).map(lambda t: t[0] + t[1])

strategy = st.one_of(
    _recursive_value,
    _ws_wrapped,
    _serializable_doc(),
    _serializable_wrapped,
    _roundtrip_doc(),
    _deep_nesting(),
    _malformed_scalar(),
    _malformed_structural(),
    st.tuples(_recursive_value, _malformed_scalar()).map(lambda t: t[0] + t[1]),
    st.tuples(_recursive_value, _ws()).map(lambda t: t[0] + t[1]),
    _serialize_doc(),
    _equals_pair(),
    _validate_doc(),
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 73.91,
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