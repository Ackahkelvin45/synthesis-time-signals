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
        lambda t: t[0] + ",".join(t[1]) + t[2]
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


def _value():
    # Bounded-depth recursive value generation to avoid RecursionError.
    scalar = st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _MALFORMED_NUMBER,
    )

    def _nested(max_leaves):
        if max_leaves <= 0:
            return scalar
        inner = _nested(max_leaves - 1)
        return st.one_of(scalar, _obj(inner), _arr(inner))

    return st.recursive(
        scalar,
        lambda children: st.one_of(_obj(children), _arr(children)),
        max_leaves=6,
    )


# ---------- well-formed JSON via json.dumps ----------

# A JSON-native Python value generator (no NaN/Infinity, no surrogates),
# rendered through json.dumps to guarantee grammatically valid documents.
_JSON_SCALAR = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(2 ** 63), max_value=2 ** 64),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(
        alphabet=st.characters(
            min_codepoint=0x20,
            max_codepoint=0x10FFFF,
            blacklist_categories=("Cs",),
        ),
        max_size=12,
    ),
)


def _json_native():
    return st.recursive(
        _JSON_SCALAR,
        lambda children: st.one_of(
            st.lists(children, max_size=5),
            st.dictionaries(
                st.text(
                    alphabet=st.characters(
                        min_codepoint=0x20,
                        max_codepoint=0x10FFFF,
                        blacklist_categories=("Cs",),
                    ),
                    max_size=8,
                ),
                children,
                max_size=5,
            ),
        ),
        max_leaves=8,
    )


def _valid_json():
    return _json_native().map(
        lambda v: json.dumps(v, ensure_ascii=False, allow_nan=False)
    )


# ---------- mutation of valid JSON to explore parser edge cases ----------

# Interesting bytes to splice into otherwise-valid documents to probe the
# parser's error handling and boundary conditions.
_MUTATION_TOKENS = [
    '"', "\\", "{", "}", "[", "]", ":", ",", " ", "\t", "\n", "\r",
    "\x00", "\x01", "\x1f", "\x7f", "\xff", "\xfe",
    "\\u0000", "\\ud800", "\\udfff", "\\ud800\\udc00",
    "true", "false", "null", "NaN", "Infinity", "-Infinity",
    "1e309", "-0", "0x1", "01", "+1", ".5", "1.",
    "\u2028", "\u2029", "\ufeff", "\u00e9", "\U0001f600",
    "//", "/*", "*/", "#", "NaN", "undefined",
]


def _mutate_json():
    """Take a valid JSON document and splice in a mutation token at a random
    position, exercising the parser's error paths and boundary handling."""
    return st.tuples(
        _valid_json(),
        st.integers(min_value=0, max_value=64),
        st.sampled_from(_MUTATION_TOKENS),
    ).map(lambda t: _splice(t[0], t[1], t[2]))


def _splice(s, pos, tok):
    if pos > len(s):
        pos = len(s)
    return s[:pos] + tok + s[pos:]


# ---------- prefix/suffix junk around a valid document ----------

_JUNK = st.text(
    st.characters(min_codepoint=0x00, max_codepoint=0x7E),
    max_size=4,
)


def _wrapped_json():
    return st.tuples(_JUNK, _valid_json(), _JUNK).map(
        lambda t: t[0] + t[1] + t[2]
    )


# ---------- byte-level / encoding edge cases ----------

_ENCODING_PROBES = st.sampled_from(
    [
        '"\ufeff"',          # BOM inside string
        "\ufeff{}",           # BOM before document
        '"\u2028"',           # line separator
        '"\u2029"',           # paragraph separator
        '"\x00"',             # raw NUL byte in string
        '"\xff\xfe"',         # invalid UTF-8 bytes (as latin-1 chars)
        '"\\ud800"',          # lone high surrogate escape
        '"\\udc00"',          # lone low surrogate escape
        '"\\ud800\\udc00"',   # valid surrogate pair escape
        '"\\ud800\\ud800"',   # invalid surrogate pair escape
        '"\\u0000\\u0000"',   # multiple NUL escapes
        '"\\uffff"',          # max BMP
        '"\\ufffe"',          # non-character
        '"\\uDBFF\\uDFFF"',   # max code point via surrogates
    ]
)


def _structural_mutations():
    """Take a valid JSON document and apply bracket/brace/quote imbalance
    mutations that specifically stress depth tracking and structural parsing:
    truncation, duplicated openers, deleted closers, and unbalanced quotes."""
    return st.tuples(
        _valid_json(),
        st.sampled_from(
            [
                "truncate",
                "dup_open",
                "del_close",
                "swap_brackets",
                "unbalanced_quote",
                "extra_close",
            ]
        ),
        st.integers(min_value=0, max_value=32),
    ).map(lambda t: _structural_mutate(t[0], t[1], t[2]))


def _structural_mutate(s, kind, n):
    if kind == "truncate":
        return s[: max(0, len(s) - n)]
    if kind == "dup_open":
        # duplicate the first opening bracket/brace many times
        for i, ch in enumerate(s):
            if ch in "[{":
                return ch * (n + 1) + s
        return s
    if kind == "del_close":
        # remove the last closing bracket/brace
        for i in range(len(s) - 1, -1, -1):
            if s[i] in "]}":
                return s[:i] + s[i + 1:]
        return s
    if kind == "swap_brackets":
        return s.replace("[", "{", n).replace("]", "}", n)
    if kind == "unbalanced_quote":
        return s + '"' * (n % 3 + 1)
    if kind == "extra_close":
        return s + "]" * (n % 4 + 1) + "}" * (n % 4 + 1)
    return s


strategy = st.one_of(
    _value(),
    _valid_json(),
    _deep_nesting(),
    _malformed(),
    _trailing(),
    _mutate_json(),
    _wrapped_json(),
    _ENCODING_PROBES,
    _structural_mutations(),
    st.just("{}"),
    st.just("[]"),
)
```