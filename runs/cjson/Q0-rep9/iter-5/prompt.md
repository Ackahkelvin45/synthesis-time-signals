Here is the current Hypothesis strategy:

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

# Structured mutation fuzzing: take a valid document and apply random
# byte-level perturbations (insert/delete/replace) to explore the parser's
# error handling around otherwise-valid inputs.
_mutate_char = st.characters(
    blacklist_categories=("Cs",),
    min_codepoint=0,
    max_codepoint=0x2FF,
)

# Build mutation as a strategy over (base, edits) where edits is a list of
# (position_fraction, kind, char). We apply edits to the base string.
_edit = st.tuples(
    st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    st.sampled_from(["insert", "delete", "replace"]),
    _mutate_char,
)

def _apply_edits(base, edits):
    chars = list(base)
    for frac, kind, ch in edits:
        if kind == "insert":
            pos = int(frac * (len(chars) + 1))
            chars.insert(pos, ch)
        elif kind == "delete":
            if chars:
                pos = int(frac * len(chars))
                if pos >= len(chars):
                    pos = len(chars) - 1
                del chars[pos]
        else:  # replace
            if chars:
                pos = int(frac * len(chars))
                if pos >= len(chars):
                    pos = len(chars) - 1
                chars[pos] = ch
    return "".join(chars)

# Bias mutations toward JSON-significant characters so edits are more likely
# to land on structurally meaningful boundaries (brackets, quotes, commas,
# colons, digits) rather than only random low codepoints.
_json_significant = st.sampled_from(
    list('{}[],:"\\0123456789.-+eE \t\n\r') + ["\x00", "\x1f", "\ufeff"]
)

_mutate_char_biased = st.one_of(_json_significant, _mutate_char)

_edit_biased = st.tuples(
    st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    st.sampled_from(["insert", "delete", "replace"]),
    _mutate_char_biased,
)

_mutated_doc = st.builds(
    _apply_edits,
    _valid_doc,
    st.lists(_edit_biased, min_size=1, max_size=6),
)

# Structured mutation of the deeply nested documents: perturb near the
# depth boundary (e.g. drop a bracket, insert a stray char) to probe
# off-by-one handling of the recursion limit.
_deep_mutated_doc = st.builds(
    _apply_edits,
    _deep_doc,
    st.lists(_edit_biased, min_size=1, max_size=4),
)

strategy = st.one_of(
    _valid_doc,
    _deep_doc,
    _malformed_doc,
    _raw_fuzz,
    _mutated_doc,
    _deep_mutated_doc,
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.