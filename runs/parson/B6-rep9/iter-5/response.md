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

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)


def _unicode_escape():
    # \uXXXX including surrogates and \u0000 (the six-char escape is fine)
    special = st.sampled_from(
        ["0000", "d800", "dbff", "dc00", "dfff", "D800", "DC00", "FFFF", "00e9"]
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


# Improvment: emit mutation-driven strings that splice well-formed values
# with injected corruption at random byte offsets. This exercises the
# parser's error-recovery paths far more densely than the static
# `_malformed` fragments alone.
_MUTATION_TOKENS = st.sampled_from(
    [
        '"', "\\", "\\u", "\\uD800", "\\uDC00", "{", "}", "[", "]", ",",
        ":", " ", "\t", "\n", "\r", "0", "9", "-", "+", ".", "e", "E",
        "null", "true", "false", "\x00", "\x7f", "é", "€",
    ]
)


@st.composite
def _mutated(draw):
    base = draw(_value)
    n_mut = draw(st.integers(min_value=1, max_value=4))
    s = base
    for _ in range(n_mut):
        op = draw(st.sampled_from(["insert", "delete", "replace"]))
        pos = draw(st.integers(min_value=0, max_value=len(s)))
        if op == "insert":
            s = s[:pos] + draw(_MUTATION_TOKENS) + s[pos:]
        elif op == "delete" and s:
            end = min(len(s), pos + draw(st.integers(min_value=1, max_value=3)))
            s = s[:pos] + s[end:]
        elif op == "replace" and s:
            end = min(len(s), pos + draw(st.integers(min_value=1, max_value=3)))
            s = s[:pos] + draw(_MUTATION_TOKENS) + s[end:]
    return s


# Improvment: exercise the parser's scanner with strings that are long runs
# of a single structural / escape character, plus truncations of a valid
# value at every prefix length. These stress tokenizer boundaries and
# buffer-length handling more directly than random mutations do.
_RUN_CHARS = st.sampled_from(['"', "\\", "[", "]", "{", "}", ",", ":", "0", " ", "\\u"])


def _char_runs():
    def build(t):
        ch, n = t
        return ch * n

    return st.tuples(
        _RUN_CHARS,
        st.one_of(
            st.integers(min_value=1, max_value=8),
            st.integers(min_value=1000, max_value=2100),
        ),
    ).map(build)


@st.composite
def _truncated(draw):
    base = draw(_value)
    if not base:
        return base
    n = draw(st.integers(min_value=0, max_value=len(base)))
    return base[:n]


# Improvment: exercise number parsing edge cases densely — boundary
# magnitudes, long mantissas/exponents, and sign/zero corner cases — since
# numeric conversion is a common source of overflow/UB bugs in C parsers.
@st.composite
def _numeric_boundary(draw):
    kind = draw(st.sampled_from(["huge_int", "tiny_frac", "long_exp", "mixed"]))
    if kind == "huge_int":
        n = draw(st.integers(min_value=300, max_value=400))
        sign = draw(st.sampled_from(["", "-"]))
        return sign + "9" * n
    if kind == "tiny_frac":
        n = draw(st.integers(min_value=300, max_value=400))
        sign = draw(st.sampled_from(["", "-"]))
        return sign + "0." + "0" * (n - 1) + "1"
    if kind == "long_exp":
        mant = draw(st.sampled_from(["1", "9", "1.5", "0.1", "123456789"]))
        sign = draw(st.sampled_from(["", "-", "+"]))
        exp = draw(st.integers(min_value=300, max_value=999))
        return mant + "e" + sign + str(exp)
    # mixed: many digits with fraction and exponent
    ip = "9" * draw(st.integers(min_value=1, max_value=40))
    fp = "0" * draw(st.integers(min_value=1, max_value=40)) + "1"
    es = draw(st.sampled_from(["", "-"]))
    ee = draw(st.integers(min_value=1, max_value=400))
    return ip + "." + fp + "e" + es + str(ee)


# Improvment: target the string scanner with pathological escape sequences
# and surrogate pairs, including lone/unpaired surrogates and very long
# escape runs, which frequently trip UTF-8 validation and buffer sizing.
@st.composite
def _string_edge(draw):
    kind = draw(st.sampled_from(["surrogates", "escape_run", "long_plain", "nul_escape"]))
    if kind == "surrogates":
        hi = draw(st.sampled_from(["\\ud800", "\\udbff", "\\uD800", "\\uDBFF"]))
        lo = draw(st.sampled_from(["\\udc00", "\\udfff", "\\uDC00", "\\uDFFF"]))
        sep = draw(st.sampled_from(["", "a", "\\u0041"]))
        return '"' + hi + sep + lo + '"'
    if kind == "escape_run":
        n = draw(st.integers(min_value=1, max_value=2000))
        esc = draw(st.sampled_from(['\\n', '\\t', '\\"', '\\\\', '\\u0041']))
        return '"' + esc * n + '"'
    if kind == "long_plain":
        n = draw(st.integers(min_value=500, max_value=4000))
        ch = draw(st.sampled_from(['a', 'Z', ' ', 'é', '€']))
        return '"' + ch * n + '"'
    # nul_escape
    return draw(st.sampled_from(['"\\u0000"', '"a\\u0000b"', '"\\u0000\\u0000"']))


# Improvment: exercise key-parsing and duplicate-key handling with
# escaped keys, empty keys, and keys containing structural characters.
@st.composite
def _object_edges(draw):
    n = draw(st.integers(min_value=1, max_value=6))
    pairs = []
    for _ in range(n):
        key = draw(st.one_of(
            st.just('""'),
            st.just('"a\\u0000b"'),
            st.just('"\\u0000"'),
            st.just('"a:b,c[]{}"'),
            _string(),
        ))
        val = draw(_value)
        pairs.append(key + ":" + val)
    return "{" + ",".join(pairs) + "}"


# Improvment: generate structurally valid JSON with unusual but legal
# whitespace placement (between every token), which stresses the tokenizer
# and whitespace-skipping logic that pure-value generation rarely hits.
@st.composite
def _ws_heavy(draw):
    ws = st.text(alphabet=" \t\n\r", min_size=0, max_size=3)
    n = draw(st.integers(min_value=0, max_value=4))
    if n == 0:
        return draw(_value)
    items = [draw(_value) for _ in range(n)]
    sep = draw(ws) + "," + draw(ws)
    return "[" + draw(ws) + sep.join(items) + draw(ws) + "]"


# Improvment: combine deep nesting with mutation so the parser's nesting
# limit interacts with error recovery (e.g. hitting the cap mid-structure).
@st.composite
def _deep_mutated(draw):
    d = draw(st.integers(min_value=1000, max_value=2060))
    kind = draw(st.sampled_from(["arr", "obj"]))
    if kind == "arr":
        s = "[" * d + "0" + "]" * d
    else:
        s = '{"a":' * d + "0" + "}" * d
    # corrupt near the middle to trigger recovery inside deep structure
    if s:
        pos = draw(st.integers(min_value=0, max_value=len(s)))
        s = s[:pos] + draw(_MUTATION_TOKENS) + s[pos:]
    return s


strategy = st.one_of(
    _value,               # well-formed-ish JSON values
    _leaf_values(),       # bare scalars / malformed fragments
    _with_trailing(),     # trailing content after complete value
    _with_ws(),           # whitespace padding
    _deep_nesting(),      # depth near 2048 cap
    _deep_malformed(),    # deep but unterminated
    _malformed,           # raw near-valid-but-broken
    _mutated(),           # mutated well-formed values
    _char_runs(),         # long runs of structural / escape characters
    _truncated(),         # valid value truncated at arbitrary prefix
    _numeric_boundary(),  # numeric conversion edge cases
    _string_edge(),       # pathological string / escape sequences
    _object_edges(),      # object key parsing edge cases
    _ws_heavy(),          # structurally valid JSON with heavy whitespace
    _deep_mutated(),      # deep nesting corrupted mid-structure
)
```