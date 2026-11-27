```python
from hypothesis import strategies as st
import json

# ---------- building blocks ----------

# Characters safe inside JSON strings (no quote, no backslash, no control).
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # avoid lone surrogates from char gen
    blacklist_characters='\\"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
    '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_safe_string_body = st.text(_safe_chars, min_size=0, max_size=12)

# Escape sequences, including valid \uXXXX, high/low surrogates, and
# deliberately lone surrogates (which the parser rejects).
_hex4 = st.text(st.sampled_from("0123456789abcdefABCDEF"), min_size=4, max_size=4)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)

_simple_escape = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

# Lone surrogate escapes explicitly (parser rejects these).
_lone_surrogate_escape = st.sampled_from(
    ["\\ud800", "\\udfff", "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF"]
)

# Raw control bytes / NUL embedded in strings (parser accepts these).
_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x07", "\x08", "\x09", "\x0a", "\x0b", "\x0c", "\x0d", "\x1f"]
)

_string_piece = st.one_of(
    _safe_string_body,
    _simple_escape,
    _unicode_escape,
    _lone_surrogate_escape,
    _raw_control,
)

# A valid-ish JSON string (quoted). May contain lone surrogates / control bytes.
_string = st.lists(_string_piece, min_size=0, max_size=8).map(
    lambda parts: '"' + "".join(parts) + '"'
)

# A guaranteed-clean JSON string (no lone surrogates, no raw control).
_clean_string = st.lists(
    st.one_of(_safe_string_body, _simple_escape, _unicode_escape),
    min_size=0,
    max_size=8,
).map(lambda parts: '"' + "".join(parts) + '"')

# ---------- numbers ----------

# Integer parts: canonical, leading-zero (accepted), trailing-dot (accepted),
# hex (accepted), etc.
_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**6).map(str),
    st.integers(min_value=1, max_value=10**6).map(lambda n: "0" + str(n)),  # 01
    st.integers(min_value=0, max_value=10**6).map(lambda n: str(n) + "."),  # 1.
    st.integers(min_value=0, max_value=0xFFFFFF).map(lambda n: "0x" + format(n, "x")),
)

_sign = st.one_of(st.just(""), st.just("-"))

# Exponent: normal, huge (overflow like 1e309), leading-zero exponent.
_exp = st.one_of(
    st.integers(min_value=0, max_value=400).map(lambda n: "e" + str(n)),
    st.integers(min_value=0, max_value=400).map(lambda n: "E+" + str(n)),
    st.integers(min_value=0, max_value=400).map(lambda n: "e-" + str(n)),
    st.just("e309"),
    st.just("e999"),
    st.just("E-999"),
    st.integers(min_value=0, max_value=400).map(lambda n: "e0" + str(n)),  # e01
)

_frac = st.one_of(
    st.just(""),
    st.integers(min_value=0, max_value=10**6).map(lambda n: "." + str(n)),
)

_number = st.builds(
    lambda s, i, f, e: s + i + f + e,
    _sign,
    _int_part,
    _frac,
    _exp,
)

# Malformed number-ish tokens (parser rejects some).
_bad_number = st.sampled_from(
    ["-", "+1", ".5", "1.", "-.5", "+.5", "NaN", "Infinity", "-Infinity",
     "1e", "1e+", "1.e5", "--1", "1..2", "1.2.3"]
)

# ---------- literals ----------

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive value/obj/arr ----------

# Whitespace variants (parser skips [ \t\n\r]).
_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", "\n\t"])

# A scalar (non-recursive) value.
_scalar = st.one_of(_string, _number, _literal, _bad_number)

# Build recursive structures. We use st.recursive with a base of scalars
# and an extension that wraps values into arrays/objects.
def _extend(children):
    obj_pair = st.builds(
        lambda k, ws1, ws2, v: k + ws1 + ":" + ws2 + v,
        _clean_string,
        _ws,
        _ws,
        children,
    )
    obj = st.builds(
        lambda ws1, ws2, pairs, ws3, ws4: "{"
        + ws1
        + pairs
        + ws3
        + "}"
        + ws4,
        _ws,
        _ws,
        st.lists(obj_pair, min_size=0, max_size=4).map(lambda ps: ",".join(ps)),
        _ws,
        _ws,
    )
    arr = st.builds(
        lambda ws1, ws2, elems, ws3, ws4: "["
        + ws1
        + elems
        + ws3
        + "]"
        + ws4,
        _ws,
        _ws,
        st.lists(children, min_size=0, max_size=4).map(lambda es: ",".join(es)),
        _ws,
        _ws,
    )
    return st.one_of(obj, arr)

_value = st.recursive(_scalar, _extend, max_leaves=30)

# ---------- deep nesting near the 1000-level limit ----------

# Generate deeply nested arrays/objects with depth near 1000.
# Depth 1000 accepted, 1001 rejected. We focus near the boundary.
_deep_depth = st.integers(min_value=990, max_value=1010)

def _make_deep_array(depth):
    return "[" * depth + "]" * depth

def _make_deep_object(depth):
    # {"a":{"a":...null...}}
    return '{"a":' * depth + "null" + "}" * depth

_deep_array = _deep_depth.map(_make_deep_array)
_deep_object = _deep_depth.map(_make_deep_object)

_deep = st.one_of(_deep_array, _deep_object)

# ---------- near-valid-but-malformed inputs ----------

_malformed = st.sampled_from([
    # double commas
    "[1,,2]",
    '{"a":1,,"b":2}',
    "[,1]",
    "[1,]",
    # missing colons
    '{"a" 1}',
    '{"a"}',
    # unterminated strings
    '"abc',
    '{"a": "abc}',
    # leading +/.5/01 already covered but include
    "+1",
    ".5",
    "01",
    # trailing commas
    "[1,2,]",
    '{"a":1,}',
    # lone -
    "-",
    # NaN / Infinity
    "NaN",
    "Infinity",
    # lone surrogate
    '"\\ud800"',
    # empty input
    "",
    # unquoted key
    "{a:1}",
    # single quotes
    "{'a':1}",
    # invalid escape
    '"\\q"',
    # bare word
    "hello",
    # incomplete
    "{",
    "[",
    '{"a":',
])

# ---------- top-level ----------

# Valid-ish JSON text: optional BOM, optional WS, a value, optional trailing junk.
_bom = st.one_of(st.just(""), st.just("\ufeff"))

_trailing_junk = st.one_of(
    st.just(""),
    st.just("\x00"),
    st.just("abc"),
    st.just(" 2"),
    st.just(" 1 2"),
    _ws,
    st.text(_safe_chars, min_size=0, max_size=5),
)

_valid_doc = st.builds(
    lambda bom, ws1, v, ws2, junk: bom + ws1 + v + ws2 + junk,
    _bom,
    _ws,
    _value,
    _ws,
    _trailing_junk,
)

_deep_doc = st.builds(
    lambda bom, ws1, v, ws2: bom + ws1 + v + ws2,
    _bom,
    _ws,
    _deep,
    _ws,
)

# Malformed doc: just raw malformed text, maybe with BOM/ws.
_malformed_doc = st.builds(
    lambda bom, ws1, m, ws2: bom + ws1 + m + ws2,
    _bom,
    _ws,
    _malformed,
    _ws,
)

# Random raw bytes-ish strings (control chars, NUL, etc.) for fuzzing.
_raw_fuzz = st.text(
    st.characters(
        blacklist_categories=("Cs",),
        min_codepoint=0,
        max_codepoint=0x2FF,
    ),
    min_size=0,
    max_size=40,
)

# The print_* functions and cJSON_Compare are exercised by the round-trip
# path: parse -> print -> re-parse -> compare. We can't call the C functions
# directly, but we can feed inputs that are likely to be re-serialized and
# compared by the parser's own test harness. To bias toward that, we
# generate more structurally rich, fully-valid documents with mixed
# scalars, nested containers, and string/number variety.
_rich_scalar = st.one_of(_clean_string, _number, _literal)
_rich_value = st.recursive(
    _rich_scalar,
    lambda children: st.one_of(
        st.builds(
            lambda ws1, ws2, elems, ws3, ws4: "["
            + ws1
            + elems
            + ws3
            + "]"
            + ws4,
            _ws,
            _ws,
            st.lists(children, min_size=0, max_size=6).map(lambda es: ",".join(es)),
            _ws,
            _ws,
        ),
        st.builds(
            lambda ws1, ws2, pairs, ws3, ws4: "{"
            + ws1
            + pairs
            + ws3
            + "}"
            + ws4,
            _ws,
            _ws,
            st.lists(
                st.builds(
                    lambda k, ws1, ws2, v: k + ws1 + ":" + ws2 + v,
                    _clean_string,
                    _ws,
                    _ws,
                    children,
                ),
                min_size=0,
                max_size=6,
            ).map(lambda ps: ",".join(ps)),
            _ws,
            _ws,
        ),
    ),
    max_leaves=40,
)

_rich_doc = st.builds(
    lambda bom, ws1, v, ws2, junk: bom + ws1 + v + ws2 + junk,
    _bom,
    _ws,
    _rich_value,
    _ws,
    _trailing_junk,
)

# ---------- round-trip / print-path focused documents ----------
# The print_* and cJSON_Compare functions only run when a document is
# successfully parsed and then re-serialized/compared. To reach them we
# must produce fully-valid documents (no trailing junk, no malformed bits)
# that contain a wide variety of scalars and structures so print_string_ptr,
# print_number, print_object, print_value, and cJSON_Compare all get hit.

# Strings that exercise print_string_ptr's escaping branches: control chars,
# quotes, backslashes, unicode, and ordinary text. All fully valid JSON.
_print_string = st.one_of(
    _clean_string,
    st.lists(
        st.one_of(
            _safe_string_body,
            _simple_escape,
            _unicode_escape,
            st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
        ),
        min_size=0,
        max_size=10,
    ).map(lambda parts: '"' + "".join(parts) + '"'),
)

# Numbers that exercise print_number's formatting branches (integers, floats,
# exponents, negative zero, large/small magnitudes).
_print_number = st.one_of(
    st.integers(min_value=-(10**9), max_value=10**9).map(str),
    st.just("0"),
    st.just("-0"),
    st.just("0.0"),
    st.floats(allow_nan=False, allow_infinity=False, width=64).map(
        lambda f: repr(f) if f == f else "0.0"
    ),
    st.builds(
        lambda s, i, f, e: s + i + f + e,
        _sign,
        st.one_of(st.just("0"), st.integers(min_value=1, max_value=10**6).map(str)),
        st.one_of(
            st.just(""),
            st.integers(min_value=0, max_value=10**6).map(lambda n: "." + str(n)),
        ),
        st.one_of(
            st.just(""),
            st.integers(min_value=0, max_value=30).map(lambda n: "e" + str(n)),
            st.integers(min_value=0, max_value=30).map(lambda n: "e-" + str(n)),
        ),
    ),
)

_print_scalar = st.one_of(_print_string, _print_number, _literal)

# Build a rich valid value tree using only clean scalars so parse always
# succeeds and the print/compare path is exercised.
_print_value = st.recursive(
    _print_scalar,
    lambda children: st.one_of(
        st.builds(
            lambda ws1, ws2, elems, ws3, ws4: "["
            + ws1
            + elems
            + ws3
            + "]"
            + ws4,
            _ws,
            _ws,
            st.lists(children, min_size=0, max_size=6).map(lambda es: ",".join(es)),
            _ws,
            _ws,
        ),
        st.builds(
            lambda ws1, ws2, pairs, ws3, ws4: "{"
            + ws1
            + pairs
            + ws3
            + "}"
            + ws4,
            _ws,
            _ws,
            st.lists(
                st.builds(
                    lambda k, ws1, ws2, v: k + ws1 + ":" + ws2 + v,
                    _print_string,
                    _ws,
                    _ws,
                    children,
                ),
                min_size=0,
                max_size=6,
            ).map(lambda ps: ",".join(ps)),
            _ws,
            _ws,
        ),
    ),
    max_leaves=40,
)

# Fully valid, no trailing junk -> guaranteed to parse and go through print.
_print_doc = st.builds(
    lambda bom, ws1, v, ws2: bom + ws1 + v + ws2,
    _bom,
    _ws,
    _print_value,
    _ws,
)

# A pair of documents sharing structure so cJSON_Compare gets exercised on
# both equal and unequal inputs.
_compare_pair = st.builds(
    lambda v1, v2: v1 + "\n" + v2,
    _print_doc,
    _print_doc,
)

# ---------- targeted documents to reach print/compare paths ----------
# The instrumented run showed 0% coverage for cJSON_Compare, print_value,
# print_string_ptr, print_number, and print_object. These only run on
# *successfully parsed* documents that the harness then re-serializes and
# compares. To force those paths, we emit a large share of fully-valid,
# structurally rich documents (no trailing junk, no malformed bits), plus
# explicit equal/unequal pairs of canonical documents.

# Canonical, guaranteed-parseable documents exercising every print branch:
# - strings with all escape kinds (\", \\, \/, \b, \f, \n, \r, \t, \uXXXX)
# - numbers of every shape (int, -0, float, exponent, large magnitudes)
# - nested objects/arrays with whitespace variety
_print_string_escape_rich = st.lists(
    st.one_of(
        _safe_string_body,
        st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
        _unicode_escape,
    ),
    min_size=0,
    max_size=16,
).map(lambda parts: '"' + "".join(parts) + '"')

_print_number_rich = st.one_of(
    st.integers(min_value=-(2**31), max_value=2**31).map(str),
    st.just("0"),
    st.just("-0"),
    st.just("0.0"),
    st.just("-0.0"),
    st.just("1e308"),
    st.just("-1e308"),
    st.just("1e-308"),
    st.floats(allow_nan=False, allow_infinity=False, width=64).map(repr),
    st.builds(
        lambda s, i, f, e: s + i + f + e,
        _sign,
        st.one_of(st.just("0"), st.integers(min_value=1, max_value=10**6).map(str)),
        st.one_of(
            st.just(""),
            st.integers(min_value=0, max_value=10**6).map(lambda n: "." + str(n)),
        ),
        st.one_of(
            st.just(""),
            st.integers(min_value=0, max_value=300).map(lambda n: "e" + str(n)),
            st.integers(min_value=0, max_value=300).map(lambda n: "e-" + str(n)),
        ),
    ),
)

_print_scalar_rich = st.one_of(
    _print_string_escape_rich, _print_number_rich, _literal
)

_print_value_rich = st.recursive(
    _print_scalar_rich,
    lambda children: st.one_of(
        st.builds(
            lambda ws1, ws2, elems, ws3, ws4: "["
            + ws1
            + elems
            + ws3
            + "]"
            + ws4,
            _ws,
            _ws,
            st.lists(children, min_size=0, max_size=8).map(lambda es: ",".join(es)),
            _ws,
            _ws,
        ),
        st.builds(
            lambda ws1, ws2, pairs, ws3, ws4: "{"
            + ws1
            + pairs
            + ws3
            + "}"
            + ws4,
            _ws,
            _ws,
            st.lists(
                st.builds(
                    lambda k, ws1, ws2, v: k + ws1 + ":" + ws2 + v,
                    _print_string_escape_rich,
                    _ws,
                    _ws,
                    children,
                ),
                min_size=0,
                max_size=8,
            ).map(lambda ps: ",".join(ps)),
            _ws,
            _ws,
        ),
    ),
    max_leaves=50,
)

# Fully-valid document (no trailing junk) -> guaranteed to reach print paths.
_print_doc_rich = st.builds(
    lambda ws1, v, ws2: ws1 + v + ws2,
    _ws,
    _print_value_rich,
    _ws,
)

# Equal pair (same document twice) exercises cJSON_Compare == true path;
# unequal pair exercises the == false path. Both are fully valid.
_compare_equal = st.builds(lambda d: d + "\n" + d, _print_doc_rich)
_compare_unequal = st.builds(
    lambda a, b: a + "\n" + b,
    _print_doc_rich,
    _print_doc_rich,
).filter(lambda s: len(s) > 3)

# A small set of hand-crafted canonical documents that deterministically
# hit specific print branches (escaping, -0, floats, nested containers).
_canonical_docs = st.sampled_from([
    '{"a":1,"b":2}',
    '[1,2,3]',
    '{"s":"a\\"b\\\\c\\/d\\be\\ff\\ng\\rh\\ti"}',
    '{"u":"\\u00e9\\u4e2d\\uD83D\\uDE00"}',
    '{"n":-0}',
    '{"n":0.0}',
    '{"n":1.5e300}',
    '{"n":-1.5e-300}',
    '{"n":12345678901234567890}',
    '[]',
    '{}',
    '[{"a":[1,{"b":"c"}]}]',
    '{"nested":{"deep":{"deeper":[1,2,{"x":null}]}}}',
    # equal-pair style: two identical docs separated by newline
    '{"a":1}\n{"a":1}',
    '[1,2,3]\n[1,2,3]',
    # unequal-pair style
    '{"a":1}\n{"a":2}',
    '[1,2,3]\n[1,2,4]',
])

# ---------- top-level ----------

# Heavily weight the print/compare paths since the instrumented run showed
# 0% coverage there. These documents are fully valid so parse always
# succeeds and the harness proceeds to print/compare.
strategy = st.one_of(
    # print/compare focused (highest weight by listing multiple times)
    _print_doc_rich,
    _print_doc_rich,
    _print_doc_rich,
    _compare_equal,
    _compare_equal,
    _compare_unequal,
    _compare_unequal,
    _canonical_docs,
    _canonical_docs,
    # existing coverage
    _print_doc,
    _compare_pair,
    _rich_doc,
    _valid_doc,
    _deep_doc,
    _malformed_doc,
    _raw_fuzz,
)
```