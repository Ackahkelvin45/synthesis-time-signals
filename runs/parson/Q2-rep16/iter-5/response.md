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
#
# Bounded recursion: instead of unbounded st.deferred recursion (which can
# exceed Python's recursion limit during generation), we build values up to a
# fixed nesting depth using an explicit iterative expansion.

def _scalar():
    return st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _MALFORMED_NUMBER,
    )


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


# Build a bounded-depth value strategy without recursive deferred references.
_MAX_DEPTH = 4


def _value_at_depth(depth):
    if depth <= 0:
        return _scalar()
    child = _value_at_depth(depth - 1)
    return st.one_of(_scalar(), _obj(child), _arr(child))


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
    return _value_at_depth(_MAX_DEPTH)


# Structural / lenient-grammar fuzzing: containers with missing commas/colons,
# stray whitespace, comments, multiple top-level values, and mixed nesting.
def _structural():
    return st.one_of(
        # missing commas between items
        st.lists(_scalar(), min_size=2, max_size=4).map(
            lambda xs: "[" + " ".join(xs) + "]"
        ),
        # colon variations
        st.tuples(_string(), _scalar()).map(lambda t: "{" + t[0] + t[1] + "}"),
        st.tuples(_string(), _scalar()).map(lambda t: "{" + t[0] + " : " + t[1] + "}"),
        # comments (JSON5-ish / lenient)
        st.tuples(_scalar(), _scalar()).map(
            lambda t: t[0] + " // comment\n" + t[1]
        ),
        st.tuples(_scalar(), _scalar()).map(
            lambda t: t[0] + " /* c */ " + t[1]
        ),
        # multiple top-level values
        st.lists(_scalar(), min_size=2, max_size=4).map(" ".join),
        # trailing garbage / whitespace variants
        st.tuples(_scalar(), _ws()).map(lambda t: t[0] + t[1]),
        st.tuples(_ws(), _scalar()).map(lambda t: t[0] + t[1]),
        # deeply mixed nesting: alternating [ and { with scalar leaf
        st.integers(min_value=1, max_value=64).map(
            lambda d: "[" * d + "{" * d + "0" + "}" * d + "]" * d
        ),
        # empty/whitespace-only containers
        st.tuples(st.just("{"), _ws(), st.just("}")).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(st.just("["), _ws(), st.just("]")).map(lambda t: t[0] + t[1] + t[2]),
    )


# ---------- targeted grammar edge cases (improve_strategy) ----------
#
# The run feedback showed branch coverage lagging region coverage, indicating
# missing *decision* paths rather than missing text. We add targeted generators
# that exercise specific parser branches: unicode escape boundaries, number
# state-machine transitions, whitespace placement, and container error paths.

def _unicode_edge_strings():
    escapes = st.sampled_from(
        [
            "\\u0000",
            "\\u0001",
            "\\u001F",
            "\\u0020",
            "\\u007F",
            "\\u0080",
            "\\u07FF",
            "\\u0800",
            "\\uD7FF",
            "\\uD800",
            "\\uDBFF",
            "\\uDC00",
            "\\uDFFF",
            "\\uE000",
            "\\uFFFF",
            "\\uFFFE",
            "\\uD800\\uDC00",
            "\\uDBFF\\uDFFF",
            "\\uD800\\uD800",
            "\\uDC00\\uDC00",
            "\\uD800x",
            "\\uD800\\n",
            "\\u",
            "\\u0",
            "\\u00",
            "\\u000",
            "\\u000g",
            "\\U0041",
            "\\u{41}",
            "\\u0041\\u0042",
        ]
    )
    body = st.lists(
        st.one_of(escapes, _SAFE_ASCII, _simple_escape()), max_size=4
    ).map("".join)
    return st.tuples(st.just('"'), body, st.just('"')).map(
        lambda t: t[0] + t[1] + t[2]
    )


def _number_edge():
    # Number state-machine transitions: sign -> int -> dot -> frac -> exp.
    parts = st.one_of(
        st.sampled_from(
            [
                "0",
                "-0",
                "0.0",
                "-0.0",
                "0e0",
                "0E0",
                "0e+0",
                "0e-0",
                "1e0",
                "1E0",
                "1e+0",
                "1e-0",
                "1.0e0",
                "1.0E0",
                "1.0e+0",
                "1.0e-0",
                "-1.5e-10",
                "-0e-0",
                "0.0000000001",
                "123456789012345678901234567890",
                "1e-308",
                "1e-309",
                "1e-324",
                "1e-325",
                "1e308",
                "1e309",
                "1e400",
                "2.2250738585072014e-308",
                "1.7976931348623157e308",
                "4.9406564584124654e-324",
                "0.1",
                "0.2",
                "0.30000000000000004",
                "9007199254740993",
                "-9007199254740993",
                "1" + "0" * 1000,
                "1." + "0" * 1000,
                "1e" + "9" * 100,
            ]
        ),
        # structured generation across the transitions
        st.tuples(
            st.sampled_from(["", "-"]),
            st.sampled_from(["0", "1", "9", "10", "123"]),
            st.sampled_from(["", ".", ".0", ".5", ".000"]),
            st.sampled_from(["", "e", "E", "e+", "e-", "E+", "E-"]),
            st.sampled_from(["", "0", "1", "10", "308", "309", "999"]),
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
    )
    return parts


def _whitespace_variants():
    # Whitespace in every legal position (and a few illegal ones).
    ws = st.sampled_from(["", " ", "\t", "\n", "\r", " \t\n\r", "\r\n", "  "])
    scalar = st.one_of(
        _string(), _number(), st.sampled_from(["true", "false", "null"])
    )

    def obj(t):
        w1, k, w2, w3, v, w4, w5 = t
        return "{" + w1 + k + w2 + ":" + w3 + v + w4 + w5 + "}"

    def arr(t):
        w1, v1, w2, w3, v2, w4 = t
        return "[" + w1 + v1 + w2 + "," + w3 + v2 + w4 + "]"

    return st.one_of(
        st.tuples(ws, _string(), ws, ws, scalar, ws, ws).map(obj),
        st.tuples(ws, scalar, ws, ws, scalar, ws).map(arr),
        st.tuples(ws, scalar, ws).map(lambda t: t[0] + t[1] + t[2]),
    )


def _container_errors():
    # Container error paths: missing closers, mismatched delimiters, etc.
    scalar = st.one_of(
        _string(), _number(), st.sampled_from(["true", "false", "null"])
    )
    return st.one_of(
        st.tuples(st.just("["), scalar).map(lambda t: t[0] + t[1]),
        st.tuples(st.just("{"), _string(), st.just(":"), scalar).map(
            lambda t: t[0] + t[1] + t[2] + t[3]
        ),
        st.tuples(st.just("["), scalar, st.just("}")).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        st.tuples(st.just("{"), _string(), st.just(":"), scalar, st.just("]")).map(
            lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
        ),
        st.lists(scalar, min_size=1, max_size=3).map(
            lambda xs: "[" + ",".join(xs) + ",]"
        ),
        st.lists(scalar, min_size=1, max_size=3).map(
            lambda xs: "[," + ",".join(xs) + "]"
        ),
        st.just("[["),
        st.just("{{"),
        st.just("[]]"),
        st.just("{}}"),
        st.just("[{]"),
        st.just("[}]"),
        st.just("{)"),
        st.just('{"a":1,"a":2,"a":3}'),
    )


def _literals_edge():
    return st.sampled_from(
        [
            "true",
            "false",
            "null",
            "true ",
            " true",
            "truex",
            "true1",
            "True",
            "TRUE",
            "truE",
            "falsey",
            "nullx",
            "nulll",
            "nul",
            "t",
            "f",
            "n",
            "tru",
            "fals",
            "nul",
        ]
    )


# ---------- NEW: decision-path fuzzing (improve_strategy) ----------
#
# The coverage report shows branch coverage (73.9%) lagging region coverage
# (84.7%) by ~11 points. That gap means many *branches* (if/else in the
# tokenizer, string-escape decoder, number state machine, and the
# container/pair state machine) are never taken even though the bytes they
# need are reachable. The generators below are deliberately constructed to
# drive individual decision points: each produces a value that forces the
# parser down a specific branch, then combines them into small documents so
# the parser has to transition between states.

def _decision_strings():
    # Force each string-decoder branch: plain char, escaped char, hex escape,
    # truncated escape, bad escape, unicode boundary, surrogate pair, and the
    # closing-quote / end-of-input branches.
    fragments = st.sampled_from(
        [
            "",              # empty string -> immediate close branch
            "a",             # plain char branch
            "\\n",           # simple escape branch
            "\\t",
            "\\\"",
            "\\\\",
            "\\/",
            "\\u0041",       # full hex escape branch
            "\\u00",         # truncated hex -> error branch
            "\\u0",          # truncated
            "\\u",           # truncated
            "\\uZZZZ",       # invalid hex -> error branch
            "\\uD800\\uDC00",# valid surrogate pair
            "\\uDC00",       # lone low surrogate branch
            "\\uD800",       # lone high surrogate branch
            "\\uD800\\u0041",# high surrogate not followed by low
            "\\x",           # unknown escape -> error branch
            "\\",            # trailing backslash -> EOF-in-string branch
            "\x01",          # raw control byte branch
            "\x1f",
            "\x7f",          # DEL boundary
            chr(0x80),       # 2-byte UTF-8 lead
            chr(0x7ff),
            chr(0x800),      # 3-byte lead
            chr(0xffff),
            chr(0x10000),    # 4-byte lead
        ]
    )

    def wrap(t):
        a, b = t
        return '"' + a + b + '"'

    return st.one_of(
        fragments.map(lambda s: '"' + s + '"'),
        st.tuples(fragments, fragments).map(wrap),
    )


def _decision_numbers():
    # Force each number state-machine transition and its error edges.
    return st.sampled_from(
        [
            "0", "-0", "1", "-1",          # int accept
            "0.", "1.",                    # dot then EOF (error branch)
            "0.0", "1.5",                  # fraction accept
            "0e", "1E",                    # exp then EOF (error branch)
            "0e+", "1e-",                  # exp sign then EOF (error)
            "0e0", "1e0", "1E+0", "1e-0",  # exp accept
            "0x", "0x1",                   # hex-ish reject
            "01", "-01",                   # leading zero reject
            "+1", "+0",                    # plus reject
            ".5", "-.5",                   # leading dot reject
            "1..2", "1e1e1",               # double dot / double exp
            "1e+1e1",                      # exp then junk
            "1.0.0",                       # multiple dots
            "-",                           # sign then EOF
            "--1", "-+1",                  # double sign
            "1e-", "1e+",                  # exp sign then EOF
            "1E308", "1e309",              # overflow branch
            "1e-324", "1e-325",            # underflow branch
            "1" + "0" * 400,               # huge int
        ]
    )


def _decision_literals():
    # Each literal has a per-character accept branch plus a mismatch branch.
    return st.sampled_from(
        [
            "t", "tr", "tru", "true", "truex", "true1",
            "f", "fa", "fal", "fals", "false", "falsey",
            "n", "nu", "nul", "null", "nullx",
            "T", "F", "N", "True", "False", "NULL",
        ]
    )


def _decision_containers():
    # Force each container state-machine branch: after-open, after-value,
    # after-comma, after-key, after-colon, and each error edge.
    scalar = st.one_of(
        _decision_numbers(),
        _decision_literals(),
        _decision_strings(),
    )
    return st.one_of(
        # array: value then EOF (missing comma / missing close)
        st.tuples(st.just("["), scalar).map(lambda t: t[0] + t[1]),
        # array: value then wrong closer
        st.tuples(st.just("["), scalar, st.just("}")).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        # array: comma then closer (trailing comma branch)
        st.tuples(st.just("["), scalar, st.just(",]")).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        # array: leading comma branch
        st.tuples(st.just("[, "), scalar, st.just("]")).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        # array: double comma branch
        st.tuples(st.just("["), scalar, st.just(",,"), scalar, st.just("]")).map(
            lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
        ),
        # object: key then EOF (missing colon branch)
        st.tuples(st.just("{"), _decision_strings()).map(
            lambda t: t[0] + t[1]
        ),
        # object: key colon then EOF (missing value branch)
        st.tuples(st.just("{"), _decision_strings(), st.just(":")).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        # object: value then EOF (missing comma/close branch)
        st.tuples(st.just("{"), _decision_strings(), st.just(":"), scalar).map(
            lambda t: t[0] + t[1] + t[2] + t[3]
        ),
        # object: value then wrong closer
        st.tuples(
            st.just("{"), _decision_strings(), st.just(":"), scalar, st.just("]")
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
        # object: trailing comma branch
        st.tuples(
            st.just("{"), _decision_strings(), st.just(":"), scalar, st.just(",}")
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
        # object: leading comma branch
        st.tuples(st.just("{, "), _decision_strings(), st.just(":0}")).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        # object: double comma branch
        st.tuples(
            st.just("{"), _decision_strings(), st.just(":0,,"),
            _decision_strings(), st.just(":0}"),
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
        # object: colon missing (key value juxtaposed)
        st.tuples(
            st.just("{"), _decision_strings(), st.just(" "), scalar, st.just("}")
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
        # object: non-string key branch
        st.tuples(st.just("{"), scalar, st.just(":0}")).map(
            lambda t: t[0] + t[1] + t[2]
        ),
    )


def _decision_whitespace():
    # Force the whitespace-skip branch at every decision point, including
    # whitespace right before EOF (the "skip then EOF" branch).
    ws = st.sampled_from([" ", "\t", "\n", "\r", " \t\n\r"])
    scalar = st.one_of(_decision_numbers(), _decision_literals())
    return st.one_of(
        st.tuples(ws, scalar).map(lambda t: t[0] + t[1]),
        st.tuples(scalar, ws).map(lambda t: t[0] + t[1]),
        st.tuples(st.just("["), ws, scalar, ws, st.just("]")).map(
            lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
        ),
        st.tuples(
            st.just("{"), ws, _decision_strings(), ws, st.just(":"),
            ws, scalar, ws, st.just("}"),
        ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6] + t[7] + t[8]),
        # whitespace-only inputs (skip then EOF branch)
        ws.map(lambda w: w),
        ws.map(lambda w: w + w),
    )


def _decision_documents():
    # Combine decision-path fragments into multi-element documents so the
    # parser must transition between states, hitting the "comma handling",
    # "value after comma", and "close after value" branches in sequence.
    item = st.one_of(
        _decision_numbers(),
        _decision_literals(),
        _decision_strings(),
    )
    return st.one_of(
        st.lists(item, min_size=2, max_size=5).map(
            lambda xs: "[" + ",".join(xs) + "]"
        ),
        st.lists(item, min_size=2, max_size=5).map(
            lambda xs: "[" + " ".join(xs) + "]"
        ),
        st.lists(item, min_size=2, max_size=4).map(
            lambda xs: "[" + ",".join(xs) + ",]"
        ),
        st.lists(item, min_size=2, max_size=4).map(
            lambda xs: "{" + ",".join(
                '"k%d":%s' % (i, v) for i, v in enumerate(xs)
            ) + "}"
        ),
    )


strategy = st.one_of(
    _value(),
    _deep_nesting(),
    _malformed(),
    _trailing(),
    _structural(),
    st.just("{}"),
    st.just("[]"),
    _unicode_edge_strings(),
    _number_edge(),
    _whitespace_variants(),
    _container_errors(),
    _literals_edge(),
    # decision-path targeting (added to close the branch/region coverage gap)
    _decision_strings(),
    _decision_numbers(),
    _decision_literals(),
    _decision_containers(),
    _decision_whitespace(),
    _decision_documents(),
)
```