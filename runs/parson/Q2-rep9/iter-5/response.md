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

# Raw control characters that a real parser must handle inside strings.
_raw_controls = [chr(c) for c in range(0x00, 0x20)]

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


def _surrogate_pair():
    # Explicit high+low surrogate pair (valid UTF-16 escape sequence)
    hi = st.sampled_from(["d800", "dbff", "d83d", "D800"])
    lo = st.sampled_from(["dc00", "dfff", "de00", "DC00"])
    return st.tuples(hi, lo).map(lambda t: "\\u" + t[0] + "\\u" + t[1])


_string_body = st.recursive(
    st.one_of(
        st.sampled_from(_safe_chars),
        st.sampled_from(_raw_controls),   # raw control chars inside strings
        _escapes,
        _unicode_escape(),
        _surrogate_pair(),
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
            # boundary-ish integer magnitudes
            "9223372036854775807", "-9223372036854775808",
            "9223372036854775808", "-9223372036854775809",
            "18446744073709551615", "2147483647", "-2147483648",
            "2147483648", "-2147483649", "4294967295", "4294967296",
            "1e-323", "5e-324", "2.2250738585072014e-308",
            "3.4028234663852886e38", "1.1754943508222875e-38",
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
        '"\\x41"', '"\\q"', '"\\u"', '"\\uD800"', '"\\uDC00"',
        '"\\uD800\\uD800"', '"\\uDC00\\uD800"', '"a\x00b"', '"\x01\x02"',
        '"\\uD83D\\u0041"',
        # broken structures
        "{", "}", "[", "]", "{,}", "[,]", '{"a"}', '{"a":}', '{"a":1,}',
        '[,1]', '[1,]', '[1,,2]', '{"a":1 "b":2}', '{:1}', '{"a"::1}',
        "{'a':1}", "{a:1}", "[1 2]", "tru", "fals", "nul", "True", "NULL",
        "{]","[}", "{{}}", "[[]]", "{[}", "}]",
        # trailing content after complete value (parser accepts)
        "1abc", "1 garbage", "[]xyz", "{}trailing", "nullx", "truefalse",
        # whitespace-only / empty
        "", " ", "\t\n\r ",
        # BOM / unusual leading bytes
        "\ufeff1", "\ufeff{}",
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
    kind = st.sampled_from(["arr", "obj", "mixed"])

    def build(t):
        d, k = t
        if k == "arr":
            # [ [ [ ... 0 ... ] ] ]
            return "[" * d + "0" + "]" * d
        elif k == "obj":
            # {"a":{"a":{...0...}}}
            return '{"a":' * d + "0" + "}" * d
        else:
            # alternate containers: [{"a":[{"a":...0...}]}]
            opens = []
            closes = []
            for i in range(d):
                if i % 2 == 0:
                    opens.append("[")
                    closes.append("]")
                else:
                    opens.append('{"a":')
                    closes.append("}")
            return "".join(opens) + "0" + "".join(reversed(closes))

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
# Structured edge-case generator (improves branch coverage)
# ---------------------------------------------------------------------------

@st.composite
def _structured_edge(draw):
    # Build a container with a mix of interesting members: duplicate keys,
    # empty containers, control-char strings, extreme numbers, nested empties,
    # and key-only / value-only malformed members, plus assorted separators.
    n = draw(st.integers(min_value=1, max_value=6))
    is_obj = draw(st.booleans())

    member_pool = st.one_of(
        _string(),
        _number(),
        _extreme_number(),
        st.sampled_from(["true", "false", "null", "{}", "[]", '""']),
        st.sampled_from(['"a\x00b"', '"\x01"', '"\\u0000"', '"\\uD800"']),
    )

    if is_obj:
        members = []
        keys = ['"a"', '"b"', '""', '"a\x00"', '"\\u0000"', '"dup"']
        for _ in range(n):
            k = draw(st.sampled_from(keys))
            v = draw(member_pool)
            members.append(k + ":" + v)
        # occasionally break with missing value / key
        if draw(st.booleans()):
            members.append(draw(st.sampled_from(['"k"', ':', '"k":', '"k"::1'])))
        sep = draw(st.sampled_from([",", ", ", " ,", ",,", ",,"]))
        body = sep.join(members)
        # occasionally trailing comma
        if draw(st.booleans()):
            body += ","
        return "{" + body + "}"
    else:
        members = [draw(member_pool) for _ in range(n)]
        if draw(st.booleans()):
            members.append(draw(st.sampled_from(["", "1", "null", "[]", "{}"])))
        sep = draw(st.sampled_from([",", ", ", " ,", ",,"]))
        body = sep.join(members)
        if draw(st.booleans()):
            body += ","
        return "[" + body + "]"


# ---------------------------------------------------------------------------
# NEW: targeted coverage boosters (strings / numbers / whitespace / keys)
# ---------------------------------------------------------------------------

# Strings exercising escape decoding, surrogate handling, and length edges.
_string_edges = st.sampled_from(
    [
        '""',
        '"\\\\"',
        '"\\""',
        '"\\/"',
        '"\\b\\f\\n\\r\\t"',
        '"\\u0000"',
        '"\\uD800"',
        '"\\uDC00"',
        '"\\uD800\\uDC00"',
        '"\\uDBFF\\uDFFF"',
        '"\\uD83D\\uDE00"',
        '"\\uD800\\uD800"',
        '"\\uDC00\\uD800"',
        '"\\uZZZZ"',
        '"\\u12"',
        '"\\u123"',
        '"\\u12345"',
        '"\\x41"',
        '"\\q"',
        '"a\x00b"',
        '"\x1f"',
        '"\x7f"',
        '"' + "a" * 64 + '"',
        '"' + "a" * 1024 + '"',
        '"' + "\\n" * 32 + '"',
        '"' + "é" * 32 + '"',
    ]
)

# Numbers exercising the full numeric grammar and its edges.
_number_edges = st.sampled_from(
    [
        "0", "-0", "0.0", "-0.0", "0e0", "0E0", "0e+0", "0e-0",
        "1", "-1", "10", "-10", "1234567890",
        "1.0", "-1.0", "0.5", "-0.5", "1.5e10", "1.5E+10", "1.5e-10",
        "1e0", "1E0", "1e+0", "1e-0",
        "9007199254740993", "9007199254740992",
        "1" * 30, "-" + "1" * 30,
        "1." + "0" * 30,
        "1e" + "9" * 6, "-1e" + "9" * 6,
    ]
)

# Whitespace variations between tokens.
_ws = st.sampled_from(["", " ", "\t", "\n", "\r", " \t\n\r", "\n\n", "\r\n"])

# Keys exercising escape decoding in object keys.
_key_edges = st.sampled_from(
    [
        '""',
        '"a"',
        '"a\\u0000"',
        '"\\uD800"',
        '"\\uD800\\uDC00"',
        '"\\n"',
        '"\\\\"',
        '"' + "k" * 64 + '"',
    ]
)


@st.composite
def _ws_structured(draw):
    # Object/array with whitespace sprinkled between every token.
    is_obj = draw(st.booleans())
    n = draw(st.integers(min_value=0, max_value=5))
    if is_obj:
        if n == 0:
            return "{" + draw(_ws) + "}"
        parts = []
        for _ in range(n):
            parts.append(
                draw(_ws) + draw(_key_edges) + draw(_ws) + ":" + draw(_ws)
                + draw(member_value()) + draw(_ws)
            )
        return "{" + ",".join(parts) + "}"
    else:
        if n == 0:
            return "[" + draw(_ws) + "]"
        parts = [draw(_ws) + draw(member_value()) + draw(_ws) for _ in range(n)]
        return "[" + ",".join(parts) + "]"


def member_value():
    return st.one_of(
        _string_edges,
        _number_edges,
        st.sampled_from(["true", "false", "null", "{}", "[]"]),
    )


# ---------------------------------------------------------------------------
# NEW: top-level whitespace / BOM / trailing variants
# ---------------------------------------------------------------------------

_top_ws = st.sampled_from(
    ["", " ", "\t", "\n", "\r", " \t\n\r", "\ufeff", "\ufeff ", " \ufeff"]
)


def _top_level_edges():
    return st.tuples(
        _top_ws,
        st.one_of(_value, _string_edges, _number_edges,
                  st.sampled_from(["true", "false", "null", "{}", "[]"])),
        _top_ws,
        st.sampled_from(["", " ", "x", "[]", "{}", "1", "\n", "\t", "garbage"]),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3])


strategy = st.one_of(
    _value,               # well-formed-ish JSON values
    _leaf_values(),       # bare scalars / malformed fragments
    _with_trailing(),     # trailing content after complete value
    _with_ws(),           # whitespace padding
    _deep_nesting(),      # depth near 2048 cap
    _deep_malformed(),    # deep but unterminated
    _malformed,           # raw near-valid-but-broken
    _structured_edge(),   # structured edge-case containers
    _string_edges,        # targeted string/escape coverage
    _number_edges,        # targeted number-grammar coverage
    _ws_structured(),     # whitespace between every token
    _top_level_edges(),   # BOM / leading+trailing whitespace / trailing junk
)
```