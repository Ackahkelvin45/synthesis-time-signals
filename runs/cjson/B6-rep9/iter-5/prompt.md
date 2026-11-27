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

# Structured mutations of valid documents: take a valid doc and inject a
# random mutation (delete/insert/duplicate/swap a char) to hit parser edges
# around the accept/reject boundary.
_mutation_ops = st.sampled_from(["del", "dup", "swap", "insert", "truncate"])

_mutation_char = st.one_of(
    st.sampled_from(list('{}[],:"\\ \t\n\r0123456789abcdefnulltruefalse-+.eE')),
    st.characters(blacklist_categories=("Cs",), min_codepoint=0, max_codepoint=0x7F),
)

def _apply_mutation(doc, op, ch):
    if not doc:
        return ch
    n = len(doc)
    i = (hash(doc) + ord(ch)) % n if n else 0
    if op == "del":
        return doc[:i] + doc[i + 1:]
    if op == "dup":
        return doc[:i] + doc[i] + doc[i:]
    if op == "swap" and n > 1:
        j = (i + 1) % n
        chars = list(doc)
        chars[i], chars[j] = chars[j], chars[i]
        return "".join(chars)
    if op == "insert":
        return doc[:i] + ch + doc[i:]
    if op == "truncate":
        return doc[:i]
    return doc

_mutated_doc = st.builds(
    _apply_mutation,
    _valid_doc,
    _mutation_ops,
    _mutation_char,
)

# ---------- grammar-shaped valid documents (parser-accepting) ----------

# Valid JSON strings with proper surrogate pairing, no raw control bytes.
_valid_unicode_escape = st.one_of(
    _hex4.map(lambda h: "\\u" + h),
    st.builds(
        lambda hi, lo: "\\u" + hi + "\\u" + lo,
        st.sampled_from(["d800", "d801", "dbff", "D800", "DBFF"]),
        st.sampled_from(["dc00", "dc01", "dfff", "DC00", "DFFF"]),
    ),
)

_valid_string_piece = st.one_of(
    _safe_string_body,
    _simple_escape,
    _valid_unicode_escape,
)

_valid_string = st.lists(_valid_string_piece, min_size=0, max_size=8).map(
    lambda parts: '"' + "".join(parts) + '"'
)

# Strictly valid numbers per JSON grammar.
_valid_number = st.builds(
    lambda s, i, f, e: s + i + f + e,
    st.one_of(st.just(""), st.just("-")),
    st.one_of(
        st.just("0"),
        st.integers(min_value=1, max_value=10**9).map(str),
    ),
    st.one_of(
        st.just(""),
        st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n)),
    ),
    st.one_of(
        st.just(""),
        st.integers(min_value=0, max_value=308).map(lambda n: "e" + str(n)),
        st.integers(min_value=0, max_value=308).map(lambda n: "E-" + str(n)),
    ),
)

_valid_scalar = st.one_of(_valid_string, _valid_number, _literal)

def _valid_extend(children):
    obj_pair = st.builds(
        lambda k, ws1, ws2, v: k + ws1 + ":" + ws2 + v,
        _valid_string,
        _ws,
        _ws,
        children,
    )
    obj = st.builds(
        lambda ws1, pairs, ws3: "{" + ws1 + pairs + ws3 + "}",
        _ws,
        st.lists(obj_pair, min_size=0, max_size=5).map(lambda ps: ",".join(ps)),
        _ws,
    )
    arr = st.builds(
        lambda ws1, elems, ws3: "[" + ws1 + elems + ws3 + "]",
        _ws,
        st.lists(children, min_size=0, max_size=5).map(lambda es: ",".join(es)),
        _ws,
    )
    return st.one_of(obj, arr)

_valid_value = st.recursive(_valid_scalar, _valid_extend, max_leaves=40)

_valid_json_doc = st.builds(
    lambda ws1, v, ws2: ws1 + v + ws2,
    _ws,
    _valid_value,
    _ws,
)

# ---------- top-level ----------

strategy = st.one_of(
    _valid_doc,
    _valid_json_doc,
    _deep_doc,
    _malformed_doc,
    _raw_fuzz,
    _mutated_doc,
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.