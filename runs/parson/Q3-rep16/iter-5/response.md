```python
from hypothesis import strategies as st
import json


# ---------- small building blocks ----------

_SAFE_ASCII = st.characters(
    min_codepoint=0x20,
    max_codepoint=0x7E,
    blacklist_characters='"\\',
)

# Characters that may appear raw inside a JSON string (no quote, backslash,
# no control chars, no NUL).
_SAFE_UNICODE = st.characters(
    min_codepoint=0x20,
    max_codepoint=0x10FFFF,
    blacklist_categories=("Cs",),  # surrogates
    blacklist_characters='"\\',
)

_HEX = "0123456789abcdefABCDEF"


def _hex_escape():
    return st.tuples(
        st.just("\\u"),
        st.tuples(*([st.sampled_from(_HEX)] * 4)),
    ).map(lambda t: t[0] + "".join(t[1]))


def _surrogate_escape():
    # Lone / paired surrogate escapes as literal text.
    hi = st.tuples(
        st.just("\\u"),
        st.just("D"),
        st.sampled_from("89ABab"),
        st.tuples(*([st.sampled_from(_HEX)] * 2)),
    ).map(lambda t: t[0] + t[1] + t[2] + "".join(t[3]))
    lo = st.tuples(
        st.just("\\u"),
        st.just("D"),
        st.sampled_from("CDEFcdef"),
        st.tuples(*([st.sampled_from(_HEX)] * 2)),
    ).map(lambda t: t[0] + t[1] + t[2] + "".join(t[3]))
    return st.one_of(hi, lo, st.tuples(hi, lo).map(lambda t: t[0] + t[1]))


def _simple_escape():
    return st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])


def _nul_escape():
    return st.just("\\u0000")


# A raw control byte (0x01-0x1F) — legal *inside* a JSON string per grammar is
# NOT allowed; but the parser may be lenient. We include them as malformed-ish
# raw content occasionally. Never NUL (0x00).
_RAW_CONTROL = st.sampled_from([chr(c) for c in range(1, 0x20)])


def _string_char():
    return st.one_of(
        _SAFE_ASCII,
        _SAFE_UNICODE,
        _simple_escape(),
        _hex_escape(),
        _surrogate_escape(),
        _nul_escape(),
        _RAW_CONTROL,
    )


def _string_body():
    return st.lists(_string_char(), max_size=8).map("".join)


def _string():
    return st.tuples(st.just('"'), _string_body(), st.just('"')).map(
        lambda t: t[0] + t[1] + t[2]
    )


# ---------- numbers ----------

_INT = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"), st.text("0123456789", max_size=8)).map(
        lambda t: t[0] + t[1]
    ),
)

_EXTREME_INT = st.sampled_from(
    [
        "0",
        "-0",
        "1",
        "-1",
        "9" * 20,
        "-" + "9" * 20,
        "1" + "0" * 308,
        "1" + "0" * 309,
        "1" + "0" * 400,
        "2147483647",
        "-2147483648",
        "9223372036854775807",
        "-9223372036854775808",
        "18446744073709551616",
    ]
)

_FRACTION = st.tuples(st.just("."), st.text("0123456789", min_size=1, max_size=8)).map(
    lambda t: t[0] + t[1]
)

_EXPONENT = st.tuples(
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text("0123456789", min_size=1, max_size=4),
).map(lambda t: t[0] + t[1] + t[2])

_EXTREME_EXP = st.sampled_from(
    ["e308", "e309", "e400", "e-400", "E+999", "e-999", "e2147483647", "e-2147483648"]
)


def _number():
    base = st.one_of(_INT, _EXTREME_INT)
    frac = st.one_of(st.none(), _FRACTION)
    exp = st.one_of(st.none(), _EXPONENT, _EXTREME_EXP)
    neg = st.booleans()

    def build(t):
        b, f, e, n = t
        s = b
        if f is not None:
            s += f
        if e is not None:
            s += e
        if n:
            s = "-" + s
        return s

    return st.tuples(base, frac, exp, neg).map(build)


# Malformed / lenient numbers
_MALFORMED_NUMBER = st.sampled_from(
    [
        "-",
        "-.",
        "+",
        "+1",
        "+.5",
        ".5",
        "-.5",
        "1.",
        "01",
        "00",
        "-01",
        "1e",
        "1e+",
        "1e-",
        "1.e5",
        ".e5",
        "0x10",
        "1_000",
        "Infinity",
        "-Infinity",
        "NaN",
        "1e309",
        "-1e309",
        "1e999999999",
    ]
)


# ---------- whitespace ----------

_WS = st.text(" \t\n\r", max_size=3)


def _ws():
    return _WS


# ---------- recursive value/obj/arr ----------

def _json_value(children):
    scalar = st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _MALFORMED_NUMBER,
    )
    return st.one_of(scalar, children)


def _pair(value):
    return st.tuples(_string(), _ws(), st.just(":"), _ws(), value).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )


def _obj(value):
    empty = st.just("{}")
    # duplicate-key objects: same key twice
    dup = st.tuples(_string(), value).map(
        lambda t: "{" + t[0] + ":0," + t[0] + ":" + t[1] + "}"
    )
    pairs = st.lists(_pair(value), min_size=1, max_size=4)
    normal = st.tuples(st.just("{"), pairs, st.just("}")).map(
        lambda t: t[0] + ("," + _ws().example() if False else ",").join(t[1]) + t[2]
    )
    return st.one_of(empty, normal, dup)


def _arr(value):
    empty = st.just("[]")
    items = st.lists(value, min_size=1, max_size=4)
    normal = st.tuples(st.just("["), items, st.just("]")).map(
        lambda t: t[0] + ",".join(t[1]) + t[2]
    )
    return st.one_of(empty, normal)


# Depth-aware deep nesting near the 2048 cap.

def _deep_nesting():
    # Build nested arrays/objects with depth concentrated near 2048.
    depths = st.one_of(
        st.integers(min_value=1, max_value=16),
        st.integers(min_value=2000, max_value=2050),
        st.sampled_from([2047, 2048, 2049, 2050, 1024, 512]),
    )

    def build(d):
        # alternate brackets somewhat
        opener = "[" * d
        closer = "]" * d
        return opener + "0" + closer

    def build_obj(d):
        return "{" + '"a":' * d + "0" + "}" * d

    return st.one_of(depths.map(build), depths.map(build_obj))


def _malformed():
    return st.sampled_from(
        [
            "",
            " ",
            "{",
            "}",
            "[",
            "]",
            "[,]",
            "[1,]",
            "[,1]",
            "[1,,2]",
            "{,}",
            '{"a":1,}',
            '{"a"}',
            '{"a":}',
            '{"a" 1}',
            '{"a":1 "b":2}',
            '{"a":1,,}',
            '"unterminated',
            '"\\',
            '"\\u12"',
            '"\\uZZZZ"',
            '"\\x41"',
            "tru",
            "fals",
            "nul",
            "True",
            "NULL",
            "[]trailing",
            "1abc",
            "1 garbage",
            "{}[]",
            "nullnull",
        ]
    )


def _trailing():
    value = st.one_of(
        _string(), _number(), st.sampled_from(["true", "false", "null", "{}", "[]"])
    )
    junk = st.text(
        st.characters(min_codepoint=0x20, max_codepoint=0x7E), max_size=6
    )
    return st.tuples(value, junk).map(lambda t: t[0] + t[1])


def _build_strategy():
    base = _json_value(st.nothing())
    children = st.deferred(lambda: _value())
    value = st.one_of(base, _obj(children), _arr(children))
    return value


def _value():
    scalar = st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _MALFORMED_NUMBER,
    )
    children = st.deferred(lambda: _value())
    return st.one_of(scalar, _obj(children), _arr(children))


# Documents that exercise serialize / deep_copy / equals / validate paths.
# These are valid JSON values that round-trip through the library API, so the
# serializer, copier, comparator and validator all get exercised.
def _roundtrip_doc():
    # A moderately rich but valid document built from valid pieces only.
    valid_str = st.tuples(
        st.just('"'),
        st.lists(
            st.one_of(_SAFE_ASCII, _SAFE_UNICODE, _simple_escape(), _hex_escape()),
            max_size=6,
        ).map("".join),
        st.just('"'),
    ).map(lambda t: t[0] + t[1] + t[2])

    valid_num = st.one_of(_INT, st.sampled_from(["0", "-1", "1", "3.14", "-2.5e10"]))

    valid_scalar = st.one_of(
        valid_str, valid_num, st.sampled_from(["true", "false", "null"])
    )

    def _valid_value():
        children = st.deferred(_valid_value)
        return st.one_of(
            valid_scalar,
            st.lists(children, max_size=4).map(
                lambda xs: "[" + ",".join(xs) + "]"
            ),
            st.lists(
                st.tuples(valid_str, children), max_size=4
            ).map(
                lambda kvs: "{"
                + ",".join(k + ":" + v for k, v in kvs)
                + "}"
            ),
        )

    return _valid_value()


# Valid-API round-trip documents: exercise serialize_string, serialize_to_buffer_r,
# deep_copy, equals, and validate by feeding well-formed values through the
# full library pipeline. These are deliberately valid so the higher-level
# functions (not just the parser) get driven.
def _api_roundtrip_doc():
    special_str = st.sampled_from(
        [
            '""',
            '"a"',
            '"hello world"',
            '"\\u0000"',
            '"\\u0041"',
            '"\\n\\t\\r\\b\\f"',
            '"\\\\\\""',
            '"\\ud83d\\ude00"',
            '"line1\\nline2"',
            '"tab\\there"',
            '"quote\\"inside"',
            '"back\\\\slash"',
            '"\\u00e9\\u00e8\\u00ea"',
            '"\u00e9\u4e2d\u6587"',
            '"\\u001f"',
            '"\\u007f"',
            '"\\u0080"',
            '"\\uffff"',
        ]
    )
    special_num = st.sampled_from(
        [
            "0",
            "-0",
            "1",
            "-1",
            "3.14",
            "-2.5e10",
            "1e308",
            "1e-308",
            "123456789012345678901234567890",
            "0.0001",
            "1.7976931348623157e308",
            "2.2250738585072014e-308",
        ]
    )
    special_scalar = st.one_of(
        special_str,
        special_num,
        st.sampled_from(["true", "false", "null"]),
    )

    def _doc():
        children = st.deferred(_doc)
        return st.one_of(
            special_scalar,
            st.lists(children, min_size=0, max_size=5).map(
                lambda xs: "[" + ",".join(xs) + "]"
            ),
            st.lists(
                st.tuples(special_str, children), min_size=0, max_size=5
            ).map(
                lambda kvs: "{"
                + ",".join(k + ":" + v for k, v in kvs)
                + "}"
            ),
        )

    return _doc()


# A document that mixes valid values with escaped strings at every level so
# the serializer's string-escaping path (json_serialize_string) is hit hard.
def _serialize_stress_doc():
    tricky = st.sampled_from(
        [
            '"\\u0000\\u0001\\u001f"',
            '"\\ud800"',
            '"\\udc00"',
            '"\\ud83d\\ude00"',
            '"\\"\\\\/\\b\\f\\n\\r\\t"',
            '"' + "a" * 64 + '"',
            '"\\u0000' + "b" * 32 + '\\u001f"',
        ]
    )
    scalar = st.one_of(
        tricky,
        st.sampled_from(["true", "false", "null", "0", "-1", "1.5"]),
    )

    def _doc():
        children = st.deferred(_doc)
        return st.one_of(
            scalar,
            st.lists(children, min_size=2, max_size=4).map(
                lambda xs: "[" + ",".join(xs) + "]"
            ),
            st.lists(
                st.tuples(tricky, children), min_size=2, max_size=4
            ).map(
                lambda kvs: "{"
                + ",".join(k + ":" + v for k, v in kvs)
                + "}"
            ),
        )

    return _doc()


# ---------- API-pipeline drivers ----------
#
# The coverage report shows the parser is well-covered but the higher-level
# library functions (json_serialize_string, json_serialize_to_buffer_r,
# json_value_deep_copy, json_value_equals, json_validate) are at 0%. Those
# functions only run on *valid* documents that successfully parse and then
# get passed through the full API. The strategies below generate exclusively
# well-formed JSON strings (no malformed pieces, no raw control chars, no
# lenient numbers) so the parser succeeds and the downstream API is exercised.

_VALID_STRING_ESCAPE = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)


def _valid_string():
    # A strictly valid JSON string: raw safe chars plus well-formed escapes.
    raw = st.one_of(_SAFE_ASCII, _SAFE_UNICODE)
    esc = st.one_of(_VALID_STRING_ESCAPE, _hex_escape())
    body = st.lists(st.one_of(raw, esc), min_size=0, max_size=10).map("".join)
    return st.tuples(st.just('"'), body, st.just('"')).map(
        lambda t: t[0] + t[1] + t[2]
    )


_VALID_NUMBER = st.one_of(
    st.just("0"),
    st.tuples(
        st.sampled_from(["", "-"]),
        st.sampled_from("123456789"),
        st.text("0123456789", max_size=6),
        st.one_of(st.none(), _FRACTION),
        st.one_of(st.none(), _EXPONENT),
    ).map(
        lambda t: t[0]
        + t[1]
        + t[2]
        + (t[3] or "")
        + (t[4] or "")
    ),
)


def _valid_scalar():
    return st.one_of(
        _valid_string(),
        _VALID_NUMBER,
        st.sampled_from(["true", "false", "null"]),
    )


def _valid_document():
    # Strictly valid JSON. Every generated value parses cleanly, so the
    # resulting document flows through serialize / deep_copy / equals /
    # validate. Strings are biased toward content that stresses the
    # serializer's escaping code path.
    def _value():
        children = st.deferred(_value)
        return st.one_of(
            _valid_scalar(),
            st.lists(children, min_size=0, max_size=4).map(
                lambda xs: "[" + ",".join(xs) + "]"
            ),
            st.lists(
                st.tuples(_valid_string(), children), min_size=0, max_size=4
            ).map(
                lambda kvs: "{"
                + ",".join(k + ":" + v for k, v in kvs)
                + "}"
            ),
        )

    return _value()


# A dedicated string-only strategy for the serializer's string path. These
# are complete JSON documents that are bare strings, so json_serialize_string
# is invoked directly on each generated value.
def _string_document():
    return _valid_string()


# Deeply-nested but valid documents to stress json_value_deep_copy and
# json_value_equals recursion, plus json_validate recursion.
def _deep_valid_document():
    depths = st.one_of(
        st.integers(min_value=1, max_value=8),
        st.sampled_from([64, 128, 256, 512]),
    )

    def build_arr(d):
        return "[" * d + "0" + "]" * d

    def build_obj(d):
        return "{" + '"k":' * d + "0" + "}" * d

    def build_mixed(d):
        # alternate [ { [ { ... 0 ... } ] } ]
        opens = "".join("[" if i % 2 == 0 else '{"k":' for i in range(d))
        closes = "".join("]" if i % 2 == 0 else "}" for i in reversed(range(d)))
        return opens + "0" + closes

    return st.one_of(
        depths.map(build_arr),
        depths.map(build_obj),
        depths.map(build_mixed),
    )


# IMPROVEMENT: The API-pipeline functions (json_serialize_string,
# json_serialize_to_buffer_r, json_value_deep_copy, json_value_equals,
# json_validate) are still at 0%. To reliably drive them we must produce
# *guaranteed-valid* documents that are also rich enough to exercise the
# serializer's escaping, the copier's recursion, and the comparator's
# equality paths. This strategy emits a broad mix of valid documents,
# including bare strings with every escape class, deeply nested values,
# and objects/arrays with duplicate keys and repeated values (to hit both
# the equal and not-equal branches of json_value_equals and the deep_copy
# recursion).
def _api_pipeline_doc():
    # Every escape class the serializer must handle, as complete strings.
    escape_strings = st.sampled_from(
        [
            '""',
            '"plain ascii"',
            '"\\u0000"',
            '"\\u0001\\u001f\\u007f"',
            '"\\"quoted\\""',
            '"back\\\\slash"',
            '"slash\\/here"',
            '"\\b\\f\\n\\r\\t"',
            '"\\ud83d\\ude00"',
            '"\\u00e9\\u4e2d\\u6587\\uffff"',
            '"\u00e9\u4e2d\u6587"',
            '"' + "x" * 100 + '"',
            '"\\u0000' + "y" * 50 + '\\u001f"',
        ]
    )

    # Numbers that round-trip through double conversion.
    numbers = st.sampled_from(
        [
            "0",
            "-0",
            "1",
            "-1",
            "42",
            "-42",
            "3.14",
            "-2.5e10",
            "1e308",
            "1e-308",
            "0.0001",
            "1.7976931348623157e308",
            "2.2250738585072014e-308",
            "123456789012345678901234567890",
        ]
    )

    scalar = st.one_of(
        escape_strings,
        numbers,
        st.sampled_from(["true", "false", "null"]),
    )

    def _value():
        children = st.deferred(_value)
        scalar_v = scalar
        # Arrays: mix of repeated identical items (equals TRUE branches)
        # and distinct items (equals FALSE branches).
        arr = st.one_of(
            st.lists(children, min_size=0, max_size=5).map(
                lambda xs: "[" + ",".join(xs) + "]"
            ),
            # repeated identical item
            children.map(lambda v: "[" + ",".join([v] * 3) + "]"),
        )
        # Objects: normal, duplicate keys, and repeated identical values.
        obj = st.one_of(
            st.lists(
                st.tuples(escape_strings, children), min_size=0, max_size=5
            ).map(
                lambda kvs: "{"
                + ",".join(k + ":" + v for k, v in kvs)
                + "}"
            ),
            # duplicate key
            st.tuples(escape_strings, children).map(
                lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[1] + "}"
            ),
        )
        return st.one_of(scalar_v, arr, obj)

    return _value()


strategy = st.one_of(
    st.recursive(
        st.one_of(
            _string(),
            _number(),
            st.sampled_from(["true", "false", "null"]),
            _MALFORMED_NUMBER,
        ),
        lambda children: st.one_of(_obj(children), _arr(children)),
        max_leaves=20,
    ),
    _deep_nesting(),
    _malformed(),
    _trailing(),
    _roundtrip_doc(),
    _api_roundtrip_doc(),
    _serialize_stress_doc(),
    # New: strictly-valid documents so the API pipeline (serialize / deep_copy /
    # equals / validate) is exercised instead of only the parser.
    _valid_document(),
    _string_document(),
    _deep_valid_document(),
    # IMPROVEMENT: guaranteed-valid documents that stress escaping, recursion,
    # and equality branches of the downstream API functions.
    _api_pipeline_doc(),
    st.just("{}"),
    st.just("[]"),
)
```