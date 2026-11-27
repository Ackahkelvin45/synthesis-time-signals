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


# ---------------------------------------------------------------------------
# Targeted divergence probes: lone-surrogate escapes, duplicate keys with
# extreme values, and trailing-content variants observed to diverge.
# ---------------------------------------------------------------------------

def _surrogate_strings():
    # Lone / paired surrogate escapes at various positions in a string
    surr = st.sampled_from(
        ["\\uD800", "\\uDC00", "\\uDBFF", "\\uDFFF", "\\uD800\\uDC00",
         "\\uDC00\\uD800", "\\uD834\\uDD1E"]
    )
    pre = st.text(alphabet="abcXYZ", min_size=0, max_size=3)
    post = st.text(alphabet="abcXYZ", min_size=0, max_size=3)
    return st.tuples(pre, surr, post).map(
        lambda t: '"' + t[0] + t[1] + t[2] + '"'
    )


def _dup_key_extreme():
    # Duplicate keys where the second value is an extreme number or empty arr
    key = st.sampled_from(['""', '"a"', '"k"'])
    val2 = st.one_of(_extreme_number(), st.just("[]"), st.just("{}"), _number())
    val1 = st.one_of(_number(), st.just("[]"), st.just("null"))
    return st.tuples(key, val1, val2).map(
        lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[2] + "}"
    )


def _trailing_probe():
    base = st.sampled_from(["[]", "{}", "null", "true", "false", "0", '""'])
    tail = st.sampled_from(["garbage", "x", "[]", "{}", "0", "null", "true"])
    return st.tuples(base, tail).map(lambda t: t[0] + t[1])


# ---------------------------------------------------------------------------
# Divergence-focused probes: the last run showed 127 divergences dominated by
# lone-surrogate string escapes and duplicate-key objects. We bias toward
# these forms (and embed them inside containers) to increase the yield of
# divergence-producing inputs while keeping valid inputs in the mix.
# ---------------------------------------------------------------------------

def _surrogate_probe_rich():
    # Lone surrogates mixed with regular escapes and characters, in strings
    # that are then embedded directly or inside containers.
    surr = st.sampled_from(
        ["\\uD800", "\\uDC00", "\\uDBFF", "\\uDFFF",
         "\\uD800\\uDC00", "\\uDC00\\uD800", "\\uD834\\uDD1E",
         "\\uD800a", "a\\uDC00", "\\uD800\\uD800", "\\uDC00\\uDC00"]
    )
    filler = st.one_of(
        st.just(""),
        st.sampled_from(["abc", "XYZ", "\\n", "\\t", "\\\"", "\\\\", "\\u00e9"]),
        st.text(alphabet="abcXYZ0123", min_size=0, max_size=4),
    )

    def build(t):
        a, s, b = t
        return '"' + a + s + b + '"'

    core = st.tuples(filler, surr, filler).map(build)

    def embed(s):
        return st.one_of(
            st.just(s),
            st.just("[" + s + "]"),
            st.just("[" + s + "," + s + "]"),
            st.just('{"k":' + s + "}"),
            st.just('{"k":' + s + ',"j":' + s + "}"),
        )

    return core.flatmap(embed)


def _dup_key_probe_rich():
    # Duplicate keys with extreme values, sometimes nested in arrays/objects.
    key = st.sampled_from(['""', '"a"', '"k"', '"\\uD800"', '"\\uDC00"'])
    val = st.one_of(
        _extreme_number(),
        _number(),
        st.just("[]"),
        st.just("{}"),
        st.just("null"),
        st.just("true"),
        st.just('"\\uD800"'),
    )

    def build(t):
        k, v1, v2 = t
        obj = "{" + k + ":" + v1 + "," + k + ":" + v2 + "}"
        return obj

    core = st.tuples(key, val, val).map(build)

    def embed(o):
        return st.one_of(
            st.just(o),
            st.just("[" + o + "]"),
            st.just('{"w":' + o + "}"),
        )

    return core.flatmap(embed)


# ---------------------------------------------------------------------------
# NEW: fill the remaining grammar coverage gap. The last run accepted every
# production, but the acceptance rate (0.374) was low and reject mass was
# high. We add a strongly-weighted "well-formed" generator that produces
# structurally valid JSON (with the divergence-prone string/dup-key features
# embedded but always syntactically complete) so more draws land in the
# accepted region and exercise deeper parser paths.
# ---------------------------------------------------------------------------

_well_string = st.one_of(
    _string(),
    st.sampled_from(
        ['""', '"a"', '"k"', '"\\uD800"', '"\\uDC00"',
         '"\\uD800\\uDC00"', '"\\uD834\\uDD1E"', '"abc"']
    ),
)


def _well_number():
    return st.one_of(_number(), _extreme_number())


def _well_leaf():
    return st.one_of(
        _well_string,
        _well_number(),
        st.sampled_from(["true", "false", "null"]),
    )


@st.composite
def _well_obj(draw, value_strategy):
    n = draw(st.integers(min_value=0, max_value=5))
    pairs = []
    for _ in range(n):
        k = draw(_well_string)
        v = draw(value_strategy)
        pairs.append(k + ":" + v)
    # Occasionally append a duplicate key with an extreme value.
    if pairs and draw(st.booleans()):
        dup_key = draw(st.sampled_from(['""', '"a"', '"k"']))
        dup_val = draw(st.one_of(_extreme_number(), st.just("[]"), st.just("{}")))
        pairs.append(dup_key + ":" + dup_val)
    return "{" + ",".join(pairs) + "}"


@st.composite
def _well_arr(draw, value_strategy):
    n = draw(st.integers(min_value=0, max_value=5))
    items = [draw(value_strategy) for _ in range(n)]
    return "[" + ",".join(items) + "]"


_well_value = st.recursive(
    _well_leaf(),
    lambda children: st.one_of(_well_obj(children), _well_arr(children)),
    max_leaves=16,
)


def _well_ws():
    return st.tuples(
        st.text(alphabet=" \t\n\r", min_size=0, max_size=3),
        _well_value,
        st.text(alphabet=" \t\n\r", min_size=0, max_size=3),
    ).map(lambda t: t[0] + t[1] + t[2])


strategy = st.one_of(
    # Heavily weight well-formed inputs to raise acceptance rate and reach
    # deeper parser paths.
    _well_value,
    _well_ws(),
    _well_value,
    _well_ws(),
    _well_value,
    _value,                    # well-formed-ish JSON values
    _leaf_values(),            # bare scalars / malformed fragments
    _with_trailing(),          # trailing content after complete value
    _with_ws(),                # whitespace padding
    _deep_nesting(),           # depth near 2048 cap
    _deep_malformed(),         # deep but unterminated
    _malformed,                # raw near-valid-but-broken
    _surrogate_strings(),      # lone / paired surrogate escape probes
    _dup_key_extreme(),        # duplicate keys with extreme values
    _trailing_probe(),         # trailing-content divergence probes
    _surrogate_probe_rich(),   # divergence-biased surrogate embedding
    _dup_key_probe_rich(),     # divergence-biased duplicate-key embedding
)
```