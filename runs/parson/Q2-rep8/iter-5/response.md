```python
from hypothesis import strategies as st
import json

# ---------- building blocks ----------

# Safe single characters for JSON strings (no raw NUL, no unescaped control chars).
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # no lone surrogates as raw code points
    blacklist_characters="\x00",
).filter(lambda c: c != "\\" and c != '"' and ord(c) >= 0x20)

# Escape sequences.
_hex = st.sampled_from("0123456789abcdefABCDEF")
_u_escape = st.tuples(st.just("u"), _hex, _hex, _hex, _hex).map("".join)
_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_esc = st.one_of(_simple_escapes, _u_escape.map(lambda s: "\\" + s))

# Interesting unicode escapes: NUL, control, surrogates, high planes, max.
_interesting_u = st.sampled_from([
    "\\u0000", "\\u0001", "\\u001f", "\\u0020", "\\u007f",
    "\\u0080", "\\u00ff", "\\u07ff", "\\u0800", "\\uffff",
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD834\\uDD1E",  # surrogate pair
    "\\uFFFF", "\\uFFFE",
])

_string_body = st.one_of(
    _safe_chars.map(str),
    _esc,
    _interesting_u,
)

# A proper JSON string literal.
_string = st.one_of(
    st.just('""'),
    st.lists(_string_body, min_size=0, max_size=8).map(lambda parts: '"' + "".join(parts) + '"'),
    st.lists(_string_body, min_size=1, max_size=3).map(lambda p: '"' + "".join(p) + '"'),
)

# Object keys: strings, sometimes duplicated deliberately.
_key = st.one_of(
    st.just('"k"'),
    st.just('"a"'),
    st.just('""'),
    _string,
)

# ---------- numbers ----------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_nonzero = st.text(alphabet="123456789", min_size=1, max_size=1)

_int_part = st.one_of(
    st.just("0"),
    st.tuples(_nonzero, st.text(alphabet="0123456789", min_size=0, max_size=8)).map("".join),
)

_frac = st.tuples(st.just("."), _digits).map("".join)

_exp = st.tuples(
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=4),
).map("".join)

_sign = st.sampled_from(["", "-"])

_number = st.one_of(
    # normal numbers
    st.tuples(_sign, _int_part, st.one_of(st.just(""), _frac), st.one_of(st.just(""), _exp)).map("".join),
    # extreme magnitudes / overflow
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1.7976931348623157e308",
        "1e-400", "-1e-400", "0e0", "0.0", "-0", "-0.0",
        "1E999", "123456789012345678901234567890",
        "1e+308", "1E-308", "2.2250738585072014e-308",
        "9" * 30, "-" + "9" * 30,
        "1.0e999999",
    ]),
    # lenient-but-weird (parser may accept)
    st.sampled_from(["-", "-.", "+1", ".5", "1.", "01", "-01", "+.5", "-.5"]),
)

# ---------- recursive JSON values ----------

# Leaf values.
_leaf = st.one_of(
    _string,
    _number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

# Malformed fragments used to build near-valid-but-broken inputs.
_malformed_leaf = st.one_of(
    st.just('"unterminated'),
    st.just('"bad\\q"'),
    st.just('"bad\\u12"'),
    st.just("tru"),
    st.just("fals"),
    st.just("nul"),
    st.just(""),
)

def _make_obj(pairs):
    return "{" + ",".join(pairs) + "}"

def _make_arr(items):
    return "[" + ",".join(items) + "]"

# Recursive strategy: leaves + objects/arrays.
_value = st.recursive(
    _leaf,
    lambda children: st.one_of(
        # object: list of "key:value" strings
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=0,
            max_size=3,
        ).map(_make_obj),
        # array
        st.lists(children, min_size=0, max_size=3).map(_make_arr),
        # malformed object variants
        st.lists(
            st.tuples(_key, children).map(lambda t: t[0] + t[1]),  # missing colon
            min_size=1,
            max_size=3,
        ).map(_make_obj),
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=2,
            max_size=3,
        ).map(lambda ps: "{" + ",".join(ps) + ",}"),  # trailing comma
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=1,
            max_size=2,
        ).map(lambda ps: "{" + ",,".join(ps) + "}"),  # double comma
    ),
    max_leaves=6,
)

# ---------- deep nesting near the 2048 cap ----------

def _deep_nesting():
    # Build nested arrays/objects at depths near 2048.
    depth = st.integers(min_value=1, max_value=2050)
    kind = st.sampled_from(["arr", "obj", "mixed"])
    inner = st.one_of(_leaf, st.just("0"), st.just('""'))

    def build(d, k, core):
        if k == "arr":
            return "[" * d + core + "]" * d
        elif k == "obj":
            return '{"a":' * d + core + "}" * d
        else:
            # alternate
            prefix = ""
            suffix = ""
            for i in range(d):
                if i % 2 == 0:
                    prefix += "["
                    suffix = "]" + suffix
                else:
                    prefix += '{"a":'
                    suffix = "}" + suffix
            return prefix + core + suffix

    return st.tuples(depth, kind, inner).map(lambda t: build(t[0], t[1], t[2]))

_deep = _deep_nesting()

# ---------- top-level combination ----------

# Trailing content after a complete value (accepted by parser).
_trailing = st.one_of(
    st.just(""),
    st.just("abc"),
    st.just(" garbage"),
    st.just("xyz"),
    st.just("\n\n"),
    st.just("{}"),
    st.just("[]"),
    st.just("/*c*/"),
    st.just("//c"),
)

# Whitespace wrapper.
_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

# Targeted malformed constructs to exercise error-handling branches,
# including near-miss escapes, numbers, literals, and structural errors.
_error_targets = st.sampled_from([
    # unterminated / bad strings
    '"\\', '"\\u', '"\\u1', '"\\u12', '"\\u123', '"\\u12g4"',
    '"\\x41"', '"\\U0041"', '"\\u{1F600}"',
    '"a\\', '"a\\u', '"abc',
    # bad literals / near-misses
    "t", "tr", "tru", "truee", "f", "fa", "fal", "fals", "falsee",
    "n", "nu", "nul", "nulll", "nulL", "True", "FALSE", "NULL",
    # number edge cases
    "1.", "1.e5", "1e", "1e+", "1e-", "-", "+", ".", "-.", "+.",
    "01", "-01", "00", "1.2.3", "--1", "1..2", "1e1e1",
    "0x10", "0b1", "1_000", "Infinity", "-Infinity", "NaN",
    # structural
    "[", "]", "{", "}", "[,]", "{,}", "[1,]", "[,1]", "[1 2]",
    '{"a" 1}', '{"a":}', '{:1}', '{"a":1,}', '{"a":1 "b":2}',
    "[[]", "{}}", "]]", "{{", "[[[[", "]]]]", '{"a":{"b":', '{"a":[',
    '{"a"::1}', '{"a":1,,"b":2}', '[,]', '[1,,2]',
    # control / raw bytes
    "\x00", "\x01", "\x1f", "\x7f", "\x0b", "\x0c",
    "\x00{}", '[1]\x00', '{"a":1}\x00',
    # comments / non-JSON
    "/*", "*/", "//", "/", "\\", ":", ",", "::", "'", "`",
    # top-level junk
    "1 2", "true false", "null null", "{} {}", "[] []",
])

# Generate random byte-level mutations of valid documents to hit
# lexer/parser branches that fixed fragments miss (e.g. truncated tokens,
# off-by-one in escape scanning, partial UTF-8 sequences).
_mutation_seeds = st.sampled_from([
    '{"a":1,"b":[true,false,null],"c":"x\\u0041y"}',
    '[1,2,3,{"k":"v"},[[]],{}]',
    '"hello\\n\\t\\"world\\""',
    '{"nested":{"deep":{"deeper":[1,2,{"x":"y"}]}}}',
    '123.456e-7',
    '["\\uD834\\uDD1E","\\u0000"]',
])

_mut_byte = st.integers(min_value=0, max_value=255)
_mut_pos = st.integers(min_value=0, max_value=40)

def _mutate(seed, pos, byte):
    if not seed:
        return seed
    p = pos % len(seed)
    return seed[:p] + chr(byte) + seed[p + 1:]

_mutated = st.tuples(_mutation_seeds, _mut_pos, _mut_byte).map(lambda t: _mutate(*t))

# Truncations of valid documents: exercise EOF / partial-token handling.
_truncated = st.tuples(_mutation_seeds, st.integers(min_value=0, max_value=40)).map(
    lambda t: t[0][: t[1] % (len(t[0]) + 1)]
)

# ---------- multi-edit mutations (improved fuzzing) ----------

# Apply several byte-level edits (insert/delete/replace) to a seed to reach
# deeper parser branches that single-byte mutations miss.
_edit_kind = st.sampled_from(["replace", "insert", "delete"])
_edit_pos = st.integers(min_value=0, max_value=64)
_edit_byte = st.integers(min_value=0, max_value=255)
_edit = st.tuples(_edit_kind, _edit_pos, _edit_byte)

def _apply_edit(s, kind, pos, byte):
    if kind == "replace":
        if not s:
            return chr(byte)
        p = pos % len(s)
        return s[:p] + chr(byte) + s[p + 1:]
    elif kind == "insert":
        p = pos % (len(s) + 1)
        return s[:p] + chr(byte) + s[p:]
    else:  # delete
        if not s:
            return s
        p = pos % len(s)
        return s[:p] + s[p + 1:]

def _apply_edits(seed, edits):
    s = seed
    for kind, pos, byte in edits:
        s = _apply_edit(s, kind, pos, byte)
        if len(s) > 200:
            s = s[:200]
    return s

_multi_mutated = st.tuples(
    _mutation_seeds,
    st.lists(_edit, min_size=1, max_size=4),
).map(lambda t: _apply_edits(t[0], t[1]))

# Splice two seeds together at random cut points.
def _splice(a, b, ca, cb):
    pa = ca % (len(a) + 1)
    pb = cb % (len(b) + 1)
    return a[:pa] + b[pb:]

_spliced = st.tuples(
    _mutation_seeds, _mutation_seeds,
    st.integers(min_value=0, max_value=64),
    st.integers(min_value=0, max_value=64),
).map(lambda t: _splice(*t))

_top = st.one_of(
    # well-formed-ish values
    st.tuples(_ws, _value, _ws, _trailing).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    # deep nesting
    st.tuples(_ws, _deep, _ws).map(lambda t: t[0] + t[1] + t[2]),
    # empty containers explicitly
    st.sampled_from(["{}", "[]", " {}", "[] ", "{}[]", "[]{}", "{ }", "[ ]"]),
    # malformed-only leaves
    st.tuples(_ws, _malformed_leaf, _ws).map(lambda t: t[0] + t[1] + t[2]),
    # duplicate keys
    st.sampled_from([
        '{"k":0,"k":1}',
        '{"a":1,"a":2,"b":3}',
        '{"":1,"":2}',
        '{"k":{},"k":[]}',
    ]),
    # extreme numbers
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1e-400", "0", "-0",
        "1E999", "-1.", "+1", ".5", "01", "-",
    ]),
    # surrogate escapes
    st.sampled_from([
        '"\\uD800"', '"\\uDC00"', '"\\uD834\\uDD1E"',
        '"\\u0000"', '"\\u001f"', '"a\\u0000b"',
    ]),
    # structural / syntactic error cases that hit parser error branches
    st.sampled_from([
        "[", "]", "{", "}", "[,]", "{,}", "[1,]", "[,1]",
        "[1 2]", '{"a" 1}', '{"a":}', '{:1}', '{"a":1,}',
        '{"a":1 "b":2}', "[[]", "{}}", "]]", "{{",
        "nulll", "truefalse", "truex", "falsey", "nullz",
        "NaN", "Infinity", "-Infinity", "undefined",
        '"', "'", "`", "\\", "/", ":", ",", "::",
        "[[[[", "]]]]", '{"a":{"b":', '{"a":[',
        "\x00", "\x01", "\x1f", "\x7f",
        '{"a":1}\x00', '[1]\x00', '\x00{}',
        "1 2", "true false", "null null",
    ]),
    # targeted error-handling branches
    _error_targets,
    # mutated valid documents (byte-level)
    _mutated,
    # truncated valid documents (EOF handling)
    _truncated,
    # multi-edit mutations: reach deeper parser states
    _multi_mutated,
    # spliced seeds: combine token fragments in new ways
    _spliced,
)

strategy = _top
```