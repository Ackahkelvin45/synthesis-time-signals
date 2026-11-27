```python
from hypothesis import strategies as st
import json

# ---- helpers -------------------------------------------------------------

def _join(*parts):
    return "".join(parts)

# Safe string characters (no raw NUL, no raw control bytes, no quote/backslash
# unless escaped).  We build string *contents* and then wrap in quotes.
_SAFE = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\x00"\\',
)

# Escape sequences that are legal inside a JSON string.
_ESCAPES = st.sampled_from([
    '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
])

def _hex4():
    return st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

_UNICODE_ESCAPES = _hex4().map(lambda h: "\\u" + h)

# Surrogate escapes (lone high, lone low, and valid pairs).
_SURROGATE_ESCAPES = st.one_of(
    st.integers(min_value=0xD800, max_value=0xDBFF).map(lambda n: "\\u%04X" % n),
    st.integers(min_value=0xDC00, max_value=0xDFFF).map(lambda n: "\\u%04X" % n),
    st.tuples(
        st.integers(min_value=0xD800, max_value=0xDBFF),
        st.integers(min_value=0xDC00, max_value=0xDFFF),
    ).map(lambda t: "\\u%04X\\u%04X" % t),
)

# Embedded NUL escape is fine as text.
_NUL_ESCAPE = st.just("\\u0000")

# A single string-body token.
_STRING_TOKEN = st.one_of(
    _SAFE,
    _ESCAPES,
    _UNICODE_ESCAPES,
    _SURROGATE_ESCAPES,
    _NUL_ESCAPE,
)

# A quoted JSON string.  Occasionally empty; sometimes just escapes.
_STRING = st.one_of(
    st.just('""'),
    st.lists(_STRING_TOKEN, min_size=0, max_size=12).map(lambda ts: '"' + "".join(ts) + '"'),
    st.lists(st.one_of(_ESCAPES, _UNICODE_ESCAPES, _SURROGATE_ESCAPES, _NUL_ESCAPE),
             min_size=1, max_size=6).map(lambda ts: '"' + "".join(ts) + '"'),
)

# ---- numbers -------------------------------------------------------------

_INT_PART = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=9).map(str),
    st.integers(min_value=10, max_value=10**20).map(str),
    st.integers(min_value=1, max_value=9).map(lambda d: str(d) + "0" * 30),
)

_FRAC = st.one_of(
    st.just(""),
    st.integers(min_value=0, max_value=10**12).map(lambda n: "." + str(n)),
    st.just(".0"),
)

_EXP = st.one_of(
    st.just(""),
    st.integers(min_value=-400, max_value=400).map(lambda n: "e" + str(n)),
    st.integers(min_value=-400, max_value=400).map(lambda n: "E+" + str(n)),
    st.integers(min_value=0, max_value=400).map(lambda n: "e-" + str(n)),
    st.just("e309"), st.just("e308"), st.just("e-999"), st.just("E308"),
)

_SIGN = st.one_of(st.just(""), st.just("-"))

_NUMBER = st.tuples(_SIGN, _INT_PART, _FRAC, _EXP).map(lambda t: "".join(t))

# Extreme-magnitude / overflow-flavoured numbers.
_EXTREME_NUMBER = st.one_of(
    st.just("1e309"), st.just("-1e309"), st.just("1e400"), st.just("1e-400"),
    st.just("1.7976931348623157e309"), st.just("0e999999"),
    st.just("9" * 400), st.just("-" + "9" * 400),
    st.just("1" + "0" * 308), st.just("1e" + "9" * 5),
)

# ---- malformed / near-valid fragments (leaf level) -----------------------

_LEADING_PLUS = st.one_of(st.just("+1"), st.just("+0"), st.just("+.5"))
_LEADING_DOT = st.one_of(st.just(".5"), st.just("."), st.just("-.5"), st.just("-."))
_LEADING_ZERO = st.one_of(st.just("01"), st.just("-01"), st.just("00"), st.just("0123"))
_LONE_SIGN = st.one_of(st.just("-"), st.just("+"))
_MALFORMED_NUM = st.one_of(_LEADING_PLUS, _LEADING_DOT, _LEADING_ZERO, _LONE_SIGN)

# Unterminated / weird strings.
_MALFORMED_STRING = st.one_of(
    st.just('"'),
    st.just('"abc'),
    st.just('"abc\\'),
    st.just('"\\u12"'),
    st.just('"\\uZZZZ"'),
    st.just("'abc'"),
    st.just('"a\x01b"'),      # raw control (not NUL)
    st.just('"a\tb"'),
)

# ---- literal leaves ------------------------------------------------------

_LITERAL = st.sampled_from(["true", "false", "null", "True", "NULL", "nul", "tru"])

_LEAF = st.one_of(
    _STRING,
    _NUMBER,
    _EXTREME_NUMBER,
    _LITERAL,
    _MALFORMED_NUM,
    _MALFORMED_STRING,
)

# ---- recursive value strategy -------------------------------------------

# Depth control: concentrate near the parser cap (~2048) but also cover
# shallow structure.  We keep recursion bounded; deep nesting is produced by
# explicit "deep" generators below rather than unbounded recursion.
_value = st.recursive(
    _LEAF,
    lambda children: st.one_of(
        # arrays
        st.lists(children, min_size=0, max_size=6).map(lambda xs: "[" + ",".join(xs) + "]"),
        # objects with unique keys (parser rejects duplicates, but we also
        # deliberately emit duplicates separately below)
        st.lists(
            st.tuples(_STRING, children).map(lambda t: t[0] + ":" + t[1]),
            min_size=0, max_size=6,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=40,
)

# ---- deliberate duplicate-key objects -----------------------------------

_dup_key_obj = st.tuples(
    _STRING,
    _value,
    _value,
).map(lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[2] + "}")

# ---- malformed structural variants --------------------------------------

_malformed_struct = st.one_of(
    # double commas
    st.just("[1,,2]"),
    st.just('{"a":1,,"b":2}'),
    st.just("[,]"),
    st.just("[,1]"),
    st.just("[1,]"),
    st.just('{"a":1,}'),
    # missing colon
    st.just('{"a" 1}'),
    st.just('{"a"}'),
    st.just('{"a":}'),
    # missing braces / brackets
    st.just("[1,2"),
    st.just('{"a":1'),
    st.just("1,2"),
    st.just("}"),
    st.just("]"),
    # trailing content (parser accepts)
    st.just("1abc"),
    st.just("[]xyz"),
    st.just('{"a":1} trailing'),
    st.just("null null"),
    st.just("truefalse"),
    # empty
    st.just("{}"),
    st.just("[]"),
    st.just(""),
    st.just(" "),
    st.just("\t\n\r "),
)

# ---- deep nesting near the cap ------------------------------------------

# Build a nested array/object chain of controllable depth.
def _deep_array(depth):
    return "[" * depth + "0" + "]" * depth

def _deep_object(depth):
    return "".join('{"k":' for _ in range(depth)) + "0" + "}" * depth

def _deep_mixed(depth):
    out = []
    for i in range(depth):
        out.append("[" if i % 2 == 0 else '{"k":')
    out.append("null")
    for i in reversed(range(depth)):
        out.append("]" if i % 2 == 0 else "}")
    return "".join(out)

_DEPTHS = st.one_of(
    st.integers(min_value=1, max_value=16),
    st.integers(min_value=2000, max_value=2050),
    st.sampled_from([2047, 2048, 2049, 2050, 4096]),
)

_deep = st.tuples(
    st.sampled_from([_deep_array, _deep_object, _deep_mixed]),
    _DEPTHS,
).map(lambda t: t[0](t[1]))

# ---- top-level assembly -------------------------------------------------

# A value optionally followed by trailing garbage (parser ignores it).
_trailing = st.one_of(
    st.just(""),
    st.just(" "),
    st.just("garbage"),
    st.just("\x01\x02"),
    st.just("{}[]"),
    st.just("\t\n"),
)

_top = st.tuples(_value, _trailing).map(lambda t: t[0] + t[1])

# ---- serialization / round-trip oriented documents ----------------------
# Exercise json_serialize_string, json_serialize_to_buffer_r and the
# validate / equals / deep_copy paths by producing valid, well-formed
# documents that the parser accepts and then re-emits.

def _ser_string_body():
    return st.one_of(
        st.lists(_STRING_TOKEN, min_size=0, max_size=24).map(lambda ts: "".join(ts)),
        st.just(""),
        st.just("plain ascii text"),
        st.just("with \"quotes\" and \\backslash\\"),
        st.just("tab\tnewline\ncr\r"),
        st.just("\u00e9\u00fc\u4e2d\u6587"),
        st.just("\\u0000\\u001f\\u007f"),
        st.just("emoji \U0001F600"),
    )

_ser_string = _ser_string_body().map(lambda s: json.dumps(s))

def _ser_leaf():
    return st.one_of(
        _ser_string,
        st.integers(min_value=-(2**53), max_value=2**53).map(str),
        st.floats(allow_nan=False, allow_infinity=False, width=64).map(repr),
        st.sampled_from(["true", "false", "null"]),
    )

_ser_value = st.recursive(
    _ser_leaf(),
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=5),
        st.dictionaries(_ser_string, children, min_size=0, max_size=5),
    ),
    max_leaves=30,
)

# Serialize a python value back into a JSON string using json.dumps so the
# parser receives a semantically valid document.
_valid_doc = _ser_value.map(lambda v: json.dumps(v))

# Same document, but with a trailing token to exercise "extra data" handling.
_valid_doc_trailing = st.tuples(_valid_doc, _trailing).map(lambda t: t[0] + t[1])

# Whitespace-decorated valid document (exercise whitespace skipping in
# json_serialize_to_buffer_r / json_validate).
_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  \n\t "])

_ws_doc = st.tuples(_ws, _valid_doc, _ws).map(lambda t: t[0] + t[1] + t[2])

# ---- improved coverage of serialize / validate / equals / deep_copy -----
# The previous run showed 0% branch coverage on json_serialize_string,
# json_serialize_to_buffer_r, json_value_deep_copy, json_value_equals and
# json_validate.  These functions are only reached when the parser produces
# a valid document that is subsequently round-tripped.  We add generators
# that produce structurally rich but strictly valid documents, including
# strings with every escape class, deep-but-valid nesting, and duplicate
# keys (which exercise equals/deep_copy paths).

# Rich, valid string bodies covering all escape classes and lengths.
def _rich_string_body():
    return st.one_of(
        st.just(""),
        st.just("ascii"),
        st.just("quote\"inside"),
        st.just("back\\slash"),
        st.just("controls\x01\x02\x1f"),
        st.just("slash/here"),
        st.just("\u0000nul"),
        st.just("\u00e9\u00fc\u4e2d\u6587\u4e2d"),
        st.just("\U0001F600\U0001F680"),
        st.lists(
            st.one_of(
                _SAFE,
                _ESCAPES,
                _UNICODE_ESCAPES,
                _SURROGATE_ESCAPES,
            ),
            min_size=0, max_size=40,
        ).map(lambda ts: "".join(ts)),
    )

_rich_string = _rich_string_body().map(json.dumps)

_rich_leaf = st.one_of(
    _rich_string,
    st.integers(min_value=-(2**63), max_value=2**63).map(str),
    st.floats(allow_nan=False, allow_infinity=False, width=64).map(repr),
    st.sampled_from(["true", "false", "null"]),
)

_rich_value = st.recursive(
    _rich_leaf,
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=8),
        st.lists(
            st.tuples(_rich_string, children).map(lambda t: (t[0], t[1])),
            min_size=0, max_size=8,
        ).map(dict),
    ),
    max_leaves=60,
)

# Valid document with rich strings (exercises json_serialize_string).
_rich_doc = _rich_value.map(json.dumps)

# Duplicate-key document built from valid pieces (exercises equals/deep_copy).
_dup_valid_doc = st.tuples(
    _rich_string, _rich_value, _rich_value,
).map(lambda t: "{" + t[0] + ":" + json.dumps(t[1]) + "," + t[0] + ":" + json.dumps(t[2]) + "}")

# Deep but strictly valid nesting (exercises deep_copy recursion).
_valid_deep_depth = st.one_of(
    st.integers(min_value=1, max_value=32),
    st.integers(min_value=200, max_value=600),
    st.sampled_from([1024, 2047, 2048, 2049]),
)

_valid_deep_array = _valid_deep_depth.map(lambda d: "[" * d + "0" + "]" * d)
_valid_deep_object = _valid_deep_depth.map(
    lambda d: "".join('{"k":' for _ in range(d)) + "0" + "}" * d
)

# Whitespace-heavy valid docs (exercises whitespace skipping in validate).
_ws_heavy = st.tuples(
    st.sampled_from(["", " ", "\t", "\n", "\r\n", "  \n\t "]),
    _rich_doc,
    st.sampled_from(["", " ", "\t", "\n", "\r\n"]),
).map(lambda t: t[0] + t[1] + t[2])

# Document with trailing whitespace/newlines (validate path).
_valid_with_ws_tail = st.tuples(
    _rich_doc,
    st.sampled_from(["", " ", "\n", "\t\r\n", "  \n\n  "]),
).map(lambda t: t[0] + t[1])

# ---- improved: guarantee reachability of serialize/validate/equals -------
# The prior run still showed 0% on the round-trip functions, which only run
# when the parser returns a valid document that is then re-serialized,
# compared, or deep-copied.  The most reliable way to hit those paths is to
# feed strictly-valid documents built directly as JSON text (not via
# json.dumps of Python values, which can emit escapes the C parser rejects,
# e.g. lone surrogates or non-ASCII), so we hand-assemble them.

def _valid_string_text():
    # A JSON string literal whose body is always parser-acceptable.
    return st.one_of(
        st.just('""'),
        st.just('"a"'),
        st.just('"hello world"'),
        st.just('"quote\\"inside"'),
        st.just('"back\\\\slash"'),
        st.just('"tab\\tnl\\ncr\\r"'),
        st.just('"slash\\/"'),
        st.just('"\\u0000\\u001f\\u007f"'),
        st.just('"\\u00e9\\u4e2d\\u6587"'),
        st.just('"\\ud83d\\ude00"'),
        st.lists(
            st.one_of(_SAFE, _ESCAPES, _UNICODE_ESCAPES),
            min_size=0, max_size=24,
        ).map(lambda ts: '"' + "".join(ts) + '"'),
    )

_valid_str = _valid_string_text()

_valid_leaf_text = st.one_of(
    _valid_str,
    st.integers(min_value=-(2**63), max_value=2**63).map(str),
    st.floats(allow_nan=False, allow_infinity=False, width=64).map(repr),
    st.sampled_from(["true", "false", "null"]),
)

_valid_value_text = st.recursive(
    _valid_leaf_text,
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=6).map(
            lambda xs: "[" + ",".join(xs) + "]"
        ),
        st.lists(
            st.tuples(_valid_str, children).map(lambda t: t[0] + ":" + t[1]),
            min_size=0, max_size=6,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=40,
)

# Strictly valid document assembled as text (guaranteed parser-accepted).
_valid_text_doc = _valid_value_text

# Valid document with trailing whitespace and/or newline (validate path).
_valid_text_doc_ws = st.tuples(
    st.sampled_from(["", " ", "\t", "\n", "\r\n"]),
    _valid_text_doc,
    st.sampled_from(["", " ", "\t", "\n", "\r\n", "  \n\t "]),
).map(lambda t: t[0] + t[1] + t[2])

# Valid document with duplicate keys (equals/deep_copy path).
_dup_text_doc = st.tuples(
    _valid_str, _valid_value_text, _valid_value_text,
).map(lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[2] + "}")

# Valid deeply-nested text (deep_copy recursion).
_valid_text_deep = st.tuples(
    st.sampled_from(["array", "object", "mixed"]),
    st.sampled_from([1, 2, 3, 8, 16, 64, 256, 1024, 2047, 2048]),
).map(lambda t: (
    "[" * t[1] + "0" + "]" * t[1] if t[0] == "array"
    else "".join('{"k":' for _ in range(t[1])) + "0" + "}" * t[1] if t[0] == "object"
    else _deep_mixed(t[1])
))

# Array of many small values (exercises serialize_to_buffer_r loops).
_valid_text_array = st.lists(
    _valid_leaf_text, min_size=0, max_size=20,
).map(lambda xs: "[" + ",".join(xs) + "]")

# Object with many keys (exercises serialize_to_buffer_r loops).
_valid_text_object = st.lists(
    st.tuples(_valid_str, _valid_leaf_text).map(lambda t: t[0] + ":" + t[1]),
    min_size=0, max_size=20,
).map(lambda ps: "{" + ",".join(ps) + "}")

# ---- improved: guarantee round-trip reachability -----------------------
# The run still reported 0% on the round-trip functions.  These functions are
# only exercised when a *strictly valid* document is fed to the parser AND the
# harness then calls serialize/validate/equals/deep_copy.  To maximize the
# probability that a generated example is strictly valid (and thus round-trips),
# we bias the top-level strategy heavily toward strictly-valid text documents.
# We also add a few additional strictly-valid shapes that stress the serializer
# (nested containers of rich strings, and objects with many duplicate keys).

# Nested containers filled with rich, parser-safe string literals.
_valid_nested_rich = st.recursive(
    st.one_of(_valid_str, _valid_leaf_text),
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=5).map(
            lambda xs: "[" + ",".join(xs) + "]"
        ),
        st.lists(
            st.tuples(_valid_str, children).map(lambda t: t[0] + ":" + t[1]),
            min_size=0, max_size=5,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=50,
)

# Object with several duplicate keys (repeatedly exercises equals/deep_copy).
_valid_multi_dup = st.tuples(
    _valid_str,
    st.lists(_valid_leaf_text, min_size=2, max_size=5),
).map(lambda t: "{" + ",".join(t[0] + ":" + v for v in t[1]) + "}")

# A single strictly-valid document, weighted toward round-trip-friendly shapes.
_valid_roundtrip = st.one_of(
    _valid_text_doc,
    _valid_text_doc_ws,
    _dup_text_doc,
    _valid_text_deep,
    _valid_text_array,
    _valid_text_object,
    _valid_nested_rich,
    _valid_multi_dup,
    _rich_doc,
    _ws_heavy,
    _valid_with_ws_tail,
)

# Bias the overall strategy toward strictly-valid round-trip documents so the
# serialize/validate/equals/deep_copy paths are actually reached, while still
# retaining the malformed and deep-nesting fuzzers for parser coverage.
strategy = st.one_of(
    # Heavily weighted: strictly-valid documents that round-trip.
    _valid_roundtrip,
    _valid_roundtrip,
    _valid_roundtrip,
    # Malformed / structural fuzzers for parser branch coverage.
    _value,
    _top,
    _dup_key_obj,
    _malformed_struct,
    _deep,
    _EXTREME_NUMBER,
    _MALFORMED_NUM,
    _MALFORMED_STRING,
)
```