```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Primitive pieces
# ---------------------------------------------------------------------------

_valid_int = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=-(10**18), max_value=-1).map(str),
)

_valid_frac = st.tuples(
    st.just("."),
    st.integers(min_value=0, max_value=10**6).map(str),
).map(lambda t: t[0] + t[1])

_valid_exp = st.tuples(
    st.sampled_from(["e", "E"]),
    st.one_of(st.just(""), st.just("+"), st.just("-")),
    st.integers(min_value=0, max_value=10**6).map(str),
).map(lambda t: t[0] + t[1] + t[2])

_valid_number = st.one_of(
    _valid_int,
    st.tuples(_valid_int, _valid_frac).map(lambda t: t[0] + t[1]),
    st.tuples(_valid_int, _valid_exp).map(lambda t: t[0] + t[1]),
    st.tuples(_valid_int, _valid_frac, _valid_exp).map(
        lambda t: t[0] + t[1] + t[2]
    ),
)

_extreme_number = st.one_of(
    st.just("1e309"),
    st.just("-1e309"),
    st.just("1e999999999"),
    st.just("1E+400"),
    st.just("9" * 20),
    st.just("-" + "9" * 20),
    st.tuples(
        st.sampled_from(["1", "-1", "123456789012345678"]),
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.integers(min_value=300, max_value=9999).map(str),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
)

_malformed_number = st.one_of(
    st.just("01"),
    st.just("-01"),
    st.just("00"),
    st.just("1."),
    st.just("-1."),
    st.just("0x10"),
    st.just("0xDEADBEEF"),
    st.just("+1"),
    st.just("+0"),
    st.just(".5"),
    st.just("-.5"),
    st.just("-"),
    st.just("--1"),
    st.just("1e"),
    st.just("1e+"),
    st.just("1e-"),
    st.just("NaN"),
    st.just("Infinity"),
    st.just("-Infinity"),
)

_number = st.one_of(_valid_number, _extreme_number, _malformed_number)

# ---------------------------------------------------------------------------
# Strings
# ---------------------------------------------------------------------------

_safe_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00',
)

_raw_control = st.sampled_from(
    ["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"]
)

_simple_escape = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.text(
    alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4
)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)

_lone_surrogate_escape = st.sampled_from(
    ["\\ud800", "\\udfff", "\\uD800", "\\uDC00", "\\ud83d"]
)

_surrogate_pair = st.tuples(
    st.sampled_from(["\\ud800", "\\ud83d", "\\udbff"]),
    st.sampled_from(["\\udc00", "\\udc01", "\\udfff"]),
).map(lambda t: t[0] + t[1])

_string_piece = st.one_of(
    _safe_char,
    _raw_control,
    _simple_escape,
    _unicode_escape,
    _lone_surrogate_escape,
    _surrogate_pair,
)

_valid_string = st.tuples(
    st.just('"'),
    st.lists(_string_piece, max_size=12).map("".join),
    st.just('"'),
).map(lambda t: t[0] + t[1] + t[2])

_malformed_string = st.one_of(
    st.tuples(
        st.just('"'),
        st.lists(_string_piece, min_size=0, max_size=6).map("".join),
    ).map(lambda t: t[0] + t[1]),
    st.just('"abc\\q"'),
    st.just('"abc\\u12"'),
    st.just('"abc\\uZZZZ"'),
    st.just("'single'"),
    st.just('"unterminated'),
)

_string = st.one_of(_valid_string, _malformed_string)

# ---------------------------------------------------------------------------
# Recursive values
# ---------------------------------------------------------------------------

_literal = st.sampled_from(["true", "false", "null"])

_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

_malformed_fragment = st.one_of(
    st.just("[,]"),
    st.just("[1,]"),
    st.just("[,1]"),
    st.just("{\"a\":1,}"),
    st.just("{,}"),
    st.just("{\"a\" 1}"),
    st.just("{\"a\":}"),
    st.just("{:1}"),
    st.just("{a:1}"),
    st.just("[1 2]"),
    st.just("{'a':1}"),
    st.just("["),
    st.just("{"),
    st.just("]"),
    st.just("}"),
)

def _depth_strategy():
    return st.one_of(
        st.integers(min_value=0, max_value=5),
        st.integers(min_value=990, max_value=1000),
        st.integers(min_value=1001, max_value=1005),
    )


@st.composite
def _value(draw, depth=None):
    if depth is None:
        depth = draw(_depth_strategy())

    leaf = st.one_of(_string, _number, _literal)

    if depth <= 0:
        return draw(leaf)

    child = _value(depth - 1)

    pair = st.tuples(
        _ws,
        _valid_string,
        _ws,
        st.just(":"),
        _ws,
        child,
        _ws,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])

    obj = st.tuples(
        st.just("{"),
        st.lists(pair, max_size=4).map(",".join),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2])

    arr = st.tuples(
        st.just("["),
        st.lists(child, max_size=4).map(",".join),
        st.just("]"),
    ).map(lambda t: t[0] + t[1] + t[2])

    return draw(st.one_of(leaf, obj, arr))


@st.composite
def _deep_nesting(draw):
    depth = draw(_depth_strategy())
    opener, closer = draw(
        st.sampled_from([("[", "]"), ("{", "}")])
    )
    if opener == "{":
        body = draw(st.one_of(_string, _number, _literal))
        for _ in range(depth):
            body = "{" + _ws_str() + '"k"' + ":" + body + "}"
        return body
    else:
        body = draw(st.one_of(_string, _number, _literal))
        for _ in range(depth):
            body = "[" + body + "]"
        return body


def _ws_str():
    return ""


# ---------------------------------------------------------------------------
# Top-level assembly
# ---------------------------------------------------------------------------

def _with_optional_noise(value):
    prefix = st.one_of(
        st.just(""),
        st.just("\ufeff"),
        st.just("\x00"),
        st.just(" "),
    )
    suffix = st.one_of(
        st.just(""),
        st.just("\x00"),
        st.just("1abc"),
        st.just(" 2"),
        st.just("\n"),
        st.just("garbage"),
    )
    return st.tuples(prefix, value, suffix).map(
        lambda t: t[0] + t[1] + t[2]
    )


_value_or_malformed = st.one_of(
    _value(),
    _deep_nesting(),
    _malformed_fragment,
    _malformed_number,
    _malformed_string,
    st.just(""),
    st.just("   "),
    st.just("null"),
    st.just("true"),
)

@st.composite
def _truncated(draw):
    base = draw(_value())
    if len(base) <= 1:
        return base
    cut = draw(st.integers(min_value=0, max_value=len(base) - 1))
    return base[:cut]


@st.composite
def _byte_garbage(draw):
    alphabet = "\x00\x01\t\n\r\x1f\x7f\"\\{}[],:0123456789.eE+-truefalsn \ufeff"
    n = draw(st.integers(min_value=0, max_value=40))
    return "".join(draw(st.sampled_from(alphabet)) for _ in range(n))


_boundary_nesting = st.integers(min_value=995, max_value=1005).flatmap(
    lambda d: st.one_of(
        st.just("[" * d + "]" * d),
        st.just("[" * d + "0" + "]" * d),
        st.just("{" + '"k":' * d + "0" + "}" * d),
    )
)

# IMPROVED (improve_strategy): bias generation toward *structurally valid*
# documents that exercise the parser's grammar and value semantics, while
# still retaining the malformed/boundary/garbage cases for error paths.
# Concretely:
#   * Use `_value()` (the recursive valid-document generator) as the dominant
#     branch so well-formed nested objects/arrays/strings/numbers are common.
#   * Add a "mutate one byte" strategy that corrupts a single position of an
#     otherwise-valid document, which tends to reach deeper parser states than
#     pure random garbage.
#   * Add a whitespace-heavy valid document variant to exercise the lexer's
#     whitespace skipping between every token.
#   * Keep boundary nesting, truncation, noise, and garbage as minority cases.
@st.composite
def _mutate_one(draw):
    base = draw(_value())
    if not base:
        return base
    pos = draw(st.integers(min_value=0, max_value=len(base) - 1))
    repl = draw(st.sampled_from(
        " \t\n\r{}[],:\"\\0123456789.eE+-truefalsn\x00\x7f"
    ))
    return base[:pos] + repl + base[pos + 1:]


@st.composite
def _spaced_value(draw):
    # Generate a valid document but interleave generous whitespace tokens
    # around structural characters to stress whitespace handling.
    inner = draw(_value())
    out = []
    for ch in inner:
        if ch in "{}[],:":
            out.append(draw(_ws))
            out.append(ch)
            out.append(draw(_ws))
        else:
            out.append(ch)
    return "".join(out)


# IMPROVED (improve_strategy): a "semantic" generator that produces documents
# whose *values* are interesting to a JSON parser even when structurally valid:
# duplicate keys, deep-but-valid structures, and value-type diversity within
# a single container. These reach value-handling code paths (last-key-wins,
# number parsing, unicode decoding) that pure random mutation rarely hits.
@st.composite
def _semantic_doc(draw):
    kind = draw(st.integers(min_value=0, max_value=3))
    if kind == 0:
        # Object with duplicate keys (last-wins semantics).
        key = draw(_valid_string)
        vals = draw(st.lists(_value(depth=1), min_size=2, max_size=4))
        pairs = ",".join(key + ":" + v for v in vals)
        return "{" + pairs + "}"
    if kind == 1:
        # Mixed-type array to exercise heterogeneous value parsing.
        vals = draw(st.lists(_value(depth=1), min_size=2, max_size=5))
        return "[" + ",".join(vals) + "]"
    if kind == 2:
        # Object with many distinct keys at one level.
        n = draw(st.integers(min_value=1, max_value=6))
        pairs = []
        for i in range(n):
            pairs.append('"k%d":' % i + draw(_value(depth=1)))
        return "{" + ",".join(pairs) + "}"
    # Nested empty containers and leaf combinations.
    return draw(st.one_of(
        st.just("{}"),
        st.just("[]"),
        st.just("[{}]"),
        st.just("[[]]"),
        st.just('{"a":{}}'),
        st.just('{"a":[]}'),
    ))


strategy = st.one_of(
    # Dominant: well-formed recursive documents.
    _value(),
    _value(),
    _value(),
    _spaced_value(),
    # Single-byte mutations of valid documents.
    _mutate_one(),
    _mutate_one(),
    # Semantically interesting valid documents.
    _semantic_doc(),
    _semantic_doc(),
    # Near-boundary nesting depths.
    _boundary_nesting,
    # Truncated valid documents (lexer/parser error paths).
    _truncated(),
    # Trivial valid leaves.
    st.just("null"),
    st.just("true"),
    st.just("false"),
    st.just("0"),
    st.just('""'),
    st.just("{}"),
    st.just("[]"),
    # Deep nesting via the dedicated generator.
    _deep_nesting(),
    # Raw garbage and noisy wrapping as minority cases.
    _byte_garbage(),
    _with_optional_noise(_value_or_malformed),
    _value_or_malformed,
).map(lambda s: s if isinstance(s, str) else "".join(s))
```