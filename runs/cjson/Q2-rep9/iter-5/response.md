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

# Structured near-miss documents: take a valid value and mutate one structural
# element (delete/duplicate/swap a bracket, brace, comma, colon, or quote).
# This targets parser branches around structural error handling.
_struct_tokens = ["[", "]", "{", "}", ",", ":", '"']

def _mutate_structural(s):
    if not s:
        return s
    idx = (hash(s) % len(s)) if s else 0
    op = hash(s) % 4
    if op == 0:
        return s[:idx] + s[idx + 1:]
    if op == 1:
        return s[:idx] + s[idx] + s[idx:]
    if op == 2:
        return s[:idx] + s[idx + 1:] + s[idx] + s[idx + 1:] if idx + 1 < len(s) else s
    return s[:idx] + "[" + s[idx + 1:] if s[idx] in "]}," else s[:idx] + "}" + s[idx + 1:]

_struct_mutated = _valid_doc.map(_mutate_structural)

# Empty/whitespace-only and BOM-only documents (edge cases for top-level parse).
_trivial_doc = st.builds(
    lambda bom, ws: bom + ws,
    _bom,
    st.text(st.sampled_from([" ", "\t", "\n", "\r"]), min_size=0, max_size=6),
)

# Truncation at every offset of valid documents: exercises parser error paths
# at each structural boundary (unterminated strings, arrays, objects, numbers).
def _truncations(s):
    if not s:
        return [""]
    n = len(s)
    if n <= 1:
        return [s[:0], s]
    # sample a handful of cut points including the very ends
    points = sorted({0, 1, n // 3, n // 2, (2 * n) // 3, n - 1, n})
    return [s[:p] for p in points]

_truncated = _valid_doc.flatmap(lambda s: st.sampled_from(_truncations(s)))

# Single-character prefix/suffix injections at structural boundaries: tests
# the lexer's handling of stray tokens before/after a value.
_boundary_noise = st.sampled_from(["", ",", ":", "]", "}", '"', "\\", "/", "e", ".", "+", "-"])

_boundary_injected = st.builds(
    lambda pre, v, post: pre + v + post,
    _boundary_noise,
    _valid_doc,
    _boundary_noise,
)

# NEW: multi-character boundary injections combining several noise tokens
# before/after a value. This exercises lexer/parser recovery paths that
# single-character injections miss (e.g. stray runs of structural tokens,
# repeated quotes, escaped-quote lookalikes) and was added to push branch
# coverage on error-handling code.
_multi_noise = st.lists(_boundary_noise, min_size=1, max_size=4).map("".join)

_multi_boundary_injected = st.builds(
    lambda pre, v, post: pre + v + post,
    _multi_noise,
    _valid_doc,
    _multi_noise,
)

# NEW: escape-sequence fuzzing inside strings. Targets the string-unescape
# branch (valid \uXXXX, high/low surrogate pairs, lone surrogates, invalid
# escapes, truncated \u). These exercise the string decoder's branch paths
# that generic string generation rarely hits with the right shapes.
_escape_units = st.one_of(
    st.just("\\u0041"),                      # plain BMP
    st.just("\\u00e9"),                      # non-ASCII BMP
    st.just("\\uD83D\\uDE00"),               # valid surrogate pair (emoji)
    st.just("\\uD800\\uDC00"),               # valid pair, low boundary
    st.just("\\uDBFF\\uDFFF"),               # valid pair, high boundary
    st.just("\\uD83D"),                      # lone high surrogate
    st.just("\\uDE00"),                      # lone low surrogate
    st.just("\\uD83Dx"),                     # high surrogate + non-low
    st.just("\\u12"),                        # truncated \u
    st.just("\\u"),                          # bare \u
    st.just("\\uZZZZ"),                      # non-hex digits
    st.just("\\q"),                          # invalid escape
    st.just("\\"),                           # trailing backslash
    _simple_escape,
    _safe_string_body,
)

_escape_string = st.lists(_escape_units, min_size=1, max_size=6).map(
    lambda parts: '"' + "".join(parts) + '"'
)

_escape_doc = st.builds(
    lambda ws1, s, ws2: ws1 + s + ws2,
    _ws,
    _escape_string,
    _ws,
)

_escape_in_obj = st.builds(
    lambda k, v: '{"k":' + k + ',"v":' + v + "}",
    _escape_string,
    _escape_string,
)

strategy = st.one_of(
    _valid_doc,
    _deep_doc,
    _malformed_doc,
    _struct_mutated,
    _truncated,
    _boundary_injected,
    _multi_boundary_injected,
    _trivial_doc,
    _raw_fuzz,
    _escape_doc,
    _escape_in_obj,
)
```