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

# IMPROVED: broaden top-level generation to mix well-formed values,
# malformed fragments, and noise in more combinations, and occasionally
# concatenate multiple top-level values / garbage to stress the parser's
# top-level scanning and trailing-content handling.
# IMPROVED further: bias toward well-formed structured documents (objects
# and arrays with varied whitespace) and toward realistic JSON whitespace
# around tokens, since these exercise the parser's core grammar paths more
# thoroughly than lone leaves.

_ws_rich = st.one_of(
    st.just(""),
    st.just(" "),
    st.just("\t"),
    st.just("\n"),
    st.just("\r\n"),
    st.just("  "),
    st.just(" \t\n "),
    st.just("\n\n"),
)


@st.composite
def _structured_doc(draw):
    # Build a well-formed JSON document with rich whitespace and mixed
    # containers, favouring objects/arrays at the root.
    def build(depth):
        if depth <= 0:
            return draw(st.one_of(_string, _number, _literal))
        kind = draw(st.sampled_from(["obj", "arr", "obj", "arr", "leaf"]))
        if kind == "leaf":
            return draw(st.one_of(_string, _number, _literal))
        if kind == "arr":
            n = draw(st.integers(min_value=0, max_value=4))
            items = [build(depth - 1) for _ in range(n)]
            sep = draw(st.sampled_from([",", " ,", ", ", " , "]))
            body = sep.join(items)
            return (
                draw(_ws_rich) + "[" + draw(_ws_rich) + body
                + draw(_ws_rich) + "]" + draw(_ws_rich)
            )
        n = draw(st.integers(min_value=0, max_value=4))
        pairs = []
        for _ in range(n):
            key = draw(_valid_string)
            val = build(depth - 1)
            pairs.append(
                draw(_ws_rich) + key + draw(_ws_rich) + ":"
                + draw(_ws_rich) + val + draw(_ws_rich)
            )
        sep = draw(st.sampled_from([",", " ,", ", ", " , "]))
        body = sep.join(pairs)
        return (
            draw(_ws_rich) + "{" + draw(_ws_rich) + body
            + draw(_ws_rich) + "}" + draw(_ws_rich)
        )

    return build(draw(st.integers(min_value=1, max_value=4)))


def _multi_top_level():
    return st.lists(
        st.one_of(
            _value_or_malformed,
            st.just(""),
            st.just("\x00"),
            st.just("\ufeff"),
            st.just(" "),
            st.just("\n"),
            st.just("garbage"),
            st.just("1abc"),
            st.just(" 2"),
        ),
        min_size=1,
        max_size=4,
    ).map("".join)


strategy = st.one_of(
    _with_optional_noise(_value_or_malformed),
    _value_or_malformed,
    _multi_top_level(),
    _structured_doc(),
).map(lambda s: s if isinstance(s, str) else "".join(s))
```