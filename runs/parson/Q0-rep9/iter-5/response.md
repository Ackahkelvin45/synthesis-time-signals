```python
import json
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Primitive pieces
# ---------------------------------------------------------------------------

_digits = "0123456789"
_hexdigits = "0123456789abcdefABCDEF"

# Safe characters for string bodies (no raw NUL, no control chars, no quote/backslash)
_safe_chars = (
    [chr(c) for c in range(0x20, 0x7F) if c not in (0x22, 0x5C)]
    + [chr(c) for c in range(0xA0, 0x2000) if c not in (0x22, 0x5C)]
)

# Raw control characters and quote/backslash that may appear unescaped
# inside a string body to stress the parser's raw-byte handling.
_raw_edge_chars = [chr(c) for c in range(0x00, 0x20)] + ['"', "\\", "\x7f"]

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)


def _unicode_escape():
    # \uXXXX including surrogates and \u0000 (the six-char escape is fine)
    special = st.sampled_from(
        ["0000", "d800", "dbff", "dc00", "dfff", "D800", "DC00", "FFFF", "00e9",
         "d83d", "de00", "d83dde00"]
    )
    generic = st.text(alphabet=_hexdigits, min_size=4, max_size=4)
    return st.one_of(special, generic).map(lambda h: "\\u" + h)


_string_body = st.recursive(
    st.one_of(
        st.sampled_from(_safe_chars),
        _escapes,
        _unicode_escape(),
    ),
    lambda children: st.lists(children, min_size=0, max_size=8).map("".join),
    max_leaves=12,
)


def _string():
    # Valid JSON string: quote + body + quote
    return _string_body.map(lambda b: '"' + b + '"')


def _raw_string():
    # String containing raw control chars / quotes / backslashes, possibly
    # unterminated. Stresses the raw-byte path of the parser.
    body = st.text(alphabet=_raw_edge_chars, min_size=0, max_size=16)
    return body.map(lambda b: '"' + b)


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

def _int_part():
    zero = st.just("0")
    nonzero = st.tuples(
        st.sampled_from("123456789"),
        st.text(alphabet=_digits, min_size=0, max_size=18),
    ).map(lambda t: t[0] + t[1])
    return st.one_of(zero, nonzero)


def _frac_part():
    return st.tuples(
        st.just("."),
        st.text(alphabet=_digits, min_size=1, max_size=18),
    ).map(lambda t: t[0] + t[1])


def _exp_part():
    return st.tuples(
        st.sampled_from("eE"),
        st.sampled_from(["", "+", "-"]),
        st.text(alphabet=_digits, min_size=1, max_size=5),
    ).map(lambda t: t[0] + t[1] + t[2])


def _number():
    sign = st.sampled_from(["", "-"])
    frac = st.one_of(st.none(), _frac_part())
    exp = st.one_of(st.none(), _exp_part())

    def build(t):
        s, i, f, e = t
        return s + i + (f or "") + (e or "")

    return st.tuples(sign, _int_part(), frac, exp).map(build)


def _extreme_number():
    # Overflow / underflow / tiny / huge magnitudes
    return st.sampled_from(
        [
            "1e309", "-1e309", "1e-400", "-1e-400", "1e308", "1.7976931348623157e308",
            "1e999999", "0e0", "-0", "-0.0", "9" * 40, "-" + "9" * 40,
            "1e+308", "1e-308", "123456789012345678901234567890",
            "0.0000000000000000000000001", "1E400", "-1E400",
            # long digit strings / many exponent digits / leading zeros
            "0" * 50, "1" + "0" * 300, "1e" + "9" * 20, "-" + "0" * 30 + "1",
            "0.00000000000000000000000000000000000000000000000001",
            "1e-999999", "1e308", "2.2250738585072014e-308",
        ]
    )


# ---------------------------------------------------------------------------
# Malformed fragments (near-valid-but-broken)
# ---------------------------------------------------------------------------

_malformed = st.sampled_from(
    [
        # leading + / bad numbers
        "+1", ".5", "-.5", "1.", "01", "-01", "00", "1.e5", "1e", "1e+",
        "0x10", "Infinity", "-Infinity", "NaN", "--1", "1..2",
        # lone sign (parser accepts as 0)
        "-", "-.",
        # broken strings
        '"unterminated', '"', '""extra', '"\\', '"\\u12"', '"\\uZZZZ"',
        '"\\x41"', '"\\q"',
        # broken structures
        "{", "}", "[", "]", "{,}", "[,]", '{"a"}', '{"a":}', '{"a":1,}',
        '[,1]', '[1,]', '[1,,2]', '{"a":1 "b":2}', '{:1}', '{"a"::1}',
        "{'a':1}", "{a:1}", "[1 2]", "tru", "fals", "nul", "True", "NULL",
        # trailing content after complete value (parser accepts)
        "1abc", "1 garbage", "[]xyz", "{}trailing", "nullx", "truefalse",
        # whitespace-only / empty
        "", " ", "\t\n\r ",
        # mismatched brackets and stray closers
        "[}", "{]", "[[[]}", '{"a":[}', "]]]]", "}}}}", "{[}]",
        # bad escapes / lone backslash
        '"\\u"', '"\\"', '"\\u123"', '"\\u123g"',
        # surrogate-pair edge cases
        '"\\ud83d"', '"\\ude00"', '"\\ud83d\\ude00"', '"\\ud83d\\ud83d"',
        '"\\ud83dx"', '"\\ud83d\\u"', '"\\ud83d\\uZZZZ"',
        # embedded NUL escape and raw
        '"\\u0000"', '"a\u0000b"',
    ]
)


# ---------------------------------------------------------------------------
# Recursive value / obj / arr
# ---------------------------------------------------------------------------

# Depth control: concentrate near the 2048 cap. We generate nesting via
# st.recursive with a bounded depth, plus a separate deep-nesting generator.
_MAX_RECURSIVE_DEPTH = 6


@st.composite
def _obj(draw, value_strategy):
    n = draw(st.integers(min_value=0, max_value=6))
    if n == 0:
        return "{}"
    pairs = []
    used_keys = set()
    for _ in range(n):
        # Occasionally force a duplicate key
        if used_keys and draw(st.booleans()):
            key = draw(st.sampled_from(sorted(used_keys)))
        else:
            key = draw(_string())
            used_keys.add(key)
        val = draw(value_strategy)
        pairs.append(key + ":" + val)
    return "{" + ",".join(pairs) + "}"


@st.composite
def _arr(draw, value_strategy):
    n = draw(st.integers(min_value=0, max_value=6))
    if n == 0:
        return "[]"
    items = [draw(value_strategy) for _ in range(n)]
    return "[" + ",".join(items) + "]"


def _leaf_values():
    return st.one_of(
        _string(),
        _raw_string(),
        _number(),
        _extreme_number(),
        st.sampled_from(["true", "false", "null"]),
        _malformed,
    )


_value = st.recursive(
    _leaf_values(),
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=20,
)


# ---------------------------------------------------------------------------
# Deep nesting near the 2048 cap
# ---------------------------------------------------------------------------

def _deep_nesting():
    # Generate a nesting depth near 2048 (the parser's MAX_NESTING).
    depth = st.one_of(
        st.integers(min_value=1, max_value=20),
        st.integers(min_value=2000, max_value=2060),
        st.integers(min_value=2040, max_value=2056),
    )
    kind = st.sampled_from(["arr", "obj"])

    def build(t):
        d, k = t
        if k == "arr":
            # [ [ [ ... 0 ... ] ] ]
            return "[" * d + "0" + "]" * d
        else:
            # {"a":{"a":{...0...}}}
            return '{"a":' * d + "0" + "}" * d

    return st.tuples(depth, kind).map(build)


def _deep_malformed():
    # Deep but truncated / unbalanced
    depth = st.integers(min_value=2000, max_value=2060)

    def build(d):
        if d % 2 == 0:
            return "[" * d  # unterminated
        return '{"a":' * d  # unterminated obj

    return depth.map(build)


def _deep_mixed():
    # Deep nesting that alternates array/object and is closed incorrectly,
    # exercising the parser's nesting counter with mismatched closers.
    depth = st.integers(min_value=1000, max_value=2060)

    def build(d):
        opens = "".join("[" if i % 2 == 0 else '{"a":' for i in range(d))
        # Close everything as arrays regardless of what was opened.
        return opens + "]" * d

    return depth.map(build)


# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

def _with_trailing():
    # Complete value plus trailing garbage (parser ignores trailing content)
    return st.tuples(
        _value,
        st.sampled_from(["", " ", "x", "123", "[]", "garbage", "\n\t"]),
    ).map(lambda t: t[0] + t[1])


def _with_ws():
    # Surround a value with insignificant whitespace
    def build(t):
        pre, v, post = t
        return pre + v + post

    return st.tuples(
        st.text(alphabet=" \t\n\r", min_size=0, max_size=4),
        _value,
        st.text(alphabet=" \t\n\r", min_size=0, max_size=4),
    ).map(build)


def _with_nul():
    # Embed NUL / control bytes in and around a value to stress raw bytes.
    def build(t):
        pre, v, post = t
        return pre + v + post

    return st.tuples(
        st.text(alphabet="\x00\x01\x0b\x0c", min_size=0, max_size=4),
        _value,
        st.text(alphabet="\x00\x01\x0b\x0c", min_size=0, max_size=4),
    ).map(build)


def _surrogate_pairs():
    # Build strings with valid and invalid surrogate escapes / raw surrogates
    # to stress UTF-8 / UTF-16 handling in the parser.
    hi = st.sampled_from(["\\ud800", "\\ud83d", "\\udbff"])
    lo = st.sampled_from(["\\udc00", "\\ude00", "\\udfff"])
    bad_hi = st.sampled_from(["\\ud800", "\\udbff"])
    bad_lo = st.sampled_from(["\\udc00", "\\udfff"])

    def build(t):
        kind, a, b = t
        if kind == 0:
            return '"' + a + b + '"'           # valid pair
        if kind == 1:
            return '"' + a + '"'               # lone high
        if kind == 2:
            return '"' + b + '"'               # lone low
        if kind == 3:
            return '"' + a + a + '"'           # two highs
        return '"' + a + b + a + '"'           # hi-lo-hi

    return st.tuples(
        st.integers(min_value=0, max_value=4),
        st.one_of(hi, bad_hi),
        st.one_of(lo, bad_lo),
    ).map(build)


def _long_strings():
    # Very long strings (parser may have length limits / buffer growth).
    n = st.one_of(
        st.integers(min_value=1000, max_value=5000),
        st.integers(min_value=60000, max_value=70000),
    )
    ch = st.sampled_from(['a', '\\n', '\\u00e9', '\\\\'])

    def build(t):
        length, c = t
        return '"' + c * length + '"'

    return st.tuples(n, ch).map(build)


def _many_items():
    # Arrays/objects with many entries to stress growth and duplicate keys.
    n = st.integers(min_value=100, max_value=2000)
    kind = st.sampled_from(["arr", "obj"])

    def build(t):
        count, k = t
        if k == "arr":
            return "[" + ",".join(["0"] * count) + "]"
        return "{" + ",".join('"k%d":0' % i for i in range(count)) + "}"

    return st.tuples(n, kind).map(build)


# ---------------------------------------------------------------------------
# NEW: structured cross-product generators for richer coverage
# ---------------------------------------------------------------------------

# A complete, well-formed JSON value generator (no malformed leaves).
_well_formed_leaf = st.one_of(
    _string(),
    _number(),
    _extreme_number(),
    st.sampled_from(["true", "false", "null"]),
)

_well_formed_value = st.recursive(
    _well_formed_leaf,
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=20,
)


def _bracketed_combos():
    # Combine balanced and unbalanced bracket runs at various lengths to hit
    # the parser's nesting counter and error paths.
    def build(t):
        opens, closes = t
        return opens + closes

    return st.tuples(
        st.text(alphabet="[{", min_size=0, max_size=64),
        st.text(alphabet="]}", min_size=0, max_size=64),
    ).map(build)


def _key_value_mutations():
    # Well-formed value with a single injected mutation at a random position.
    mutations = st.sampled_from(
        ["", ",", ":", "{", "}", "[", "]", '"', "\\", "\x00", " ", "\n",
         "1", "true", "null", ":", ",,", "::"]
    )

    def build(t):
        v, m, pos = t
        if not v:
            return m
        i = pos % (len(v) + 1)
        return v[:i] + m + v[i:]

    return st.tuples(
        _well_formed_value,
        mutations,
        st.integers(min_value=0, max_value=100000),
    ).map(build)


# ---------------------------------------------------------------------------
# NEW: targeted generators for uncovered grammar edges
# ---------------------------------------------------------------------------

def _whitespace_heavy():
    # Valid JSON with lots of interspersed whitespace including all forms.
    ws = st.text(alphabet=" \t\n\r", min_size=0, max_size=8)

    def build(t):
        a, b, c, d, e = t
        return a + "{" + b + '"k"' + c + ":" + d + "[1,2,3]" + e + "}"

    return st.tuples(ws, ws, ws, ws, ws).map(build)


def _nested_strings():
    # Strings containing JSON-looking content to stress string scanning.
    inner = st.sampled_from(
        ['{"a":1}', "[1,2,3]", '\\"', '\\\\', '{"x":', '[]', 'null',
         '\\u0041', '\\ud83d\\ude00', 'a,b:c', '{[()]}']
    )
    n = st.integers(min_value=1, max_value=4)

    def build(t):
        count, s = t
        return '"' + (s * count) + '"'

    return st.tuples(n, inner).map(build)


def _depth_boundary():
    # Probe exactly around the 2048 nesting limit with all bracket styles.
    depth = st.sampled_from([2046, 2047, 2048, 2049, 2050, 4096])
    style = st.sampled_from(["arr", "obj", "mixed"])

    def build(t):
        d, s = t
        if s == "arr":
            return "[" * d + "]" * d
        if s == "obj":
            return '{"a":' * d + "1" + "}" * d
        # mixed alternating
        opens = "".join("[" if i % 2 == 0 else '{"a":' for i in range(d))
        closes = "".join("]" if i % 2 == 0 else "}" for i in range(d))
        return opens + "0" + closes

    return st.tuples(depth, style).map(build)


def _empty_and_ws_only():
    # Whitespace-only and empty inputs of varied lengths.
    n = st.integers(min_value=0, max_value=200)
    return st.tuples(n, st.sampled_from(" \t\n\r")).map(lambda t: t[1] * t[0])


def _number_edges():
    # Numbers at the boundaries of the number grammar.
    return st.sampled_from([
        "0", "-0", "0.0", "-0.0", "0e0", "0E0", "0e+0", "0e-0",
        "1e-0", "1e+0", "1E+0", "1E-0",
        "12345678901234567890123456789012345678901234567890",
        "-12345678901234567890123456789012345678901234567890",
        "0." + "0" * 100 + "1",
        "1" + "0" * 100,
        "1e" + "0" * 100,
        "1e-" + "0" * 100,
        "1e+" + "0" * 100,
        "0e999999", "0e-999999",
        "9" * 1000,
    ])


def _key_edges():
    # Object keys at the edges of the string grammar.
    keys = st.one_of(
        st.just('""'),
        _string(),
        st.sampled_from([
            '"\\u0000"', '"\\ud800"', '"\\udfff"', '"a\\u0000b"',
            '"' + "k" * 1000 + '"', '"\\n"', '"\\t"', '" "',
        ]),
    )

    def build(k):
        return "{" + k + ":0}"

    return keys.map(build)


strategy = st.one_of(
    _value,               # well-formed-ish JSON values
    _well_formed_value,   # strictly well-formed values
    _leaf_values(),       # bare scalars / malformed fragments
    _with_trailing(),     # trailing content after complete value
    _with_ws(),           # whitespace padding
    _with_nul(),          # NUL / control byte padding
    _deep_nesting(),      # depth near 2048 cap
    _deep_malformed(),    # deep but unterminated
    _deep_mixed(),        # deep with mismatched closers
    _malformed,           # raw near-valid-but-broken
    _surrogate_pairs(),   # surrogate escape edge cases
    _long_strings(),      # very long string bodies
    _many_items(),        # large arrays / objects
    _bracketed_combos(),  # bracket-run combinations
    _key_value_mutations(),  # single-point mutation of a valid value
    _whitespace_heavy(),  # whitespace interspersed in structure
    _nested_strings(),    # JSON-looking content inside strings
    _depth_boundary(),    # exact nesting-limit probing
    _empty_and_ws_only(), # empty / whitespace-only inputs
    _number_edges(),      # number grammar boundaries
    _key_edges(),         # object key edge cases
)
```