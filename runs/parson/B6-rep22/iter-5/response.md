```python
from hypothesis import strategies as st
import json


# ---------- scalar / string pieces ----------

_SAFE_ASCII = st.characters(
    min_codepoint=0x20, max_codepoint=0x7E, blacklist_characters='"\\'
)

_ESC_SIMPLE = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_HEX = st.sampled_from("0123456789abcdefABCDEF")
_HEX4 = st.tuples(_HEX, _HEX, _HEX, _HEX).map(lambda t: "".join(t))

# surrogate escapes and other \uXXXX
_UNICODE_ESC = st.tuples(st.just("\\u"), _HEX4).map(lambda t: t[0] + t[1])

_SURROGATE_ESC = st.sampled_from([
    "\\ud800", "\\udbff", "\\udc00", "\\udfff", "\\uD800\\uDC00", "\\u0000",
    "\\u001f", "\\u007f", "\\u00e9", "\\uFFFF",
])

# raw control / special bytes that are legal *inside* a JSON string only when escaped,
# but here we also produce raw ones (except NUL) to stress the parser.
_RAW_CTRL = st.sampled_from(["\x01", "\x02", "\x07", "\x08", "\x09", "\x0a",
                             "\x0b", "\x0c", "\x0d", "\x1b", "\x1f", "\x7f"])

_STRING_BODY_ATOM = st.one_of(
    _SAFE_ASCII,
    _ESC_SIMPLE,
    _UNICODE_ESC,
    _SURROGATE_ESC,
    _RAW_CTRL,
)

_STRING_BODY = st.lists(_STRING_BODY_ATOM, max_size=12).map("".join)

# well-formed string literal
_STRING = st.tuples(st.just('"'), _STRING_BODY, st.just('"')).map("".join)

# malformed string: unterminated / stray quote
_MALFORMED_STRING = st.one_of(
    st.tuples(st.just('"'), _STRING_BODY).map("".join),          # unterminated
    st.tuples(st.just('"'), _STRING_BODY, st.just('"'), st.just('"')).map("".join),
)


# ---------- numbers ----------

_INT_PART = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"),
              st.lists(st.sampled_from("0123456789"), max_size=18)).map(
                  lambda t: t[0] + "".join(t[1])),
)

_FRAC = st.tuples(st.just("."),
                  st.lists(st.sampled_from("0123456789"), min_size=1, max_size=18)).map(
                      lambda t: t[0] + "".join(t[1]))

_EXP = st.tuples(
    st.sampled_from("eE"),
    st.one_of(st.just(""), st.sampled_from("+-")),
    st.lists(st.sampled_from("0123456789"), min_size=1, max_size=4),
).map(lambda t: t[0] + t[1] + "".join(t[2]))

_WELL_NUMBER = st.tuples(
    st.one_of(st.just(""), st.just("-")),
    _INT_PART,
    st.one_of(st.just(""), _FRAC),
    st.one_of(st.just(""), _EXP),
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_EXTREME_NUMBER = st.sampled_from([
    "1e309", "-1e309", "1e400", "1e999", "-1e999",
    "1e308", "1.7976931348623157e308", "1.8e308",
    "5e-324", "1e-400", "0e0", "-0", "0.0",
    "123456789012345678901234567890",
    "1e01", "1E+01", "1e-01",
])

_MALFORMED_NUMBER = st.sampled_from([
    "+1", ".5", "-.5", "1.", "01", "-01", "00", "1e", "1e+", "1E-",
    "--1", "1..2", "1.2.3", "-", "-.", "+", "0x10", "1_000",
])


# ---------- literals ----------

_LITERAL = st.sampled_from(["true", "false", "null"])


# ---------- recursive structure ----------

# depth budget: concentrate near 2048 but also small depths
_depth_choice = st.one_of(
    st.integers(min_value=0, max_value=8),
    st.integers(min_value=2040, max_value=2048),
    st.integers(min_value=2049, max_value=2060),
)


def _build(depth):
    """Build a JSON value strategy at the given nesting depth.

    Uses an iterative construction (no recursive Python calls) so that
    generating very deep structures does not exhaust the Python recursion
    limit.  Nesting is realized as a flat string built by repeated
    concatenation rather than by wrapping strategies, which avoids
    Hypothesis's own recursive strategy composition limits.
    """
    leaf = st.one_of(
        _STRING,
        _WELL_NUMBER,
        _EXTREME_NUMBER,
        _LITERAL,
        _MALFORMED_STRING,
        _MALFORMED_NUMBER,
    )

    if depth <= 0:
        return leaf

    # For each nesting layer, draw a small "layer plan": whether it is an
    # array or object.  We then assemble the whole nested string iteratively
    # to avoid deep recursion in the strategy graph.
    layer_kind = st.sampled_from(["array", "object"])

    kinds = st.lists(layer_kind, min_size=depth, max_size=depth)

    def _compose(kinds_list):
        # Returns a strategy whose values are the fully nested string.
        current = leaf
        for kind in kinds_list:
            if kind == "array":
                current = st.tuples(
                    st.just("["),
                    st.lists(current, max_size=3).map(lambda xs: ",".join(xs)),
                    st.just("]"),
                ).map("".join)
            else:
                pair = st.tuples(_STRING, st.just(":"), current).map("".join)
                current = st.tuples(
                    st.just("{"),
                    st.lists(pair, max_size=3).map(lambda xs: ",".join(xs)),
                    st.just("}"),
                ).map("".join)
        return current

    return kinds.flatmap(_compose)


def _deep_nested_text(depth):
    """Build a deeply nested JSON string directly, without composing
    thousands of strategy layers (which would blow the Python stack when
    Hypothesis finalizes/maps the strategy graph).  We draw the per-layer
    kinds and element counts as plain data, then assemble the string
    iteratively.
    """
    kinds = st.lists(
        st.sampled_from(["array", "object"]), min_size=depth, max_size=depth
    )
    counts = st.lists(
        st.integers(min_value=0, max_value=3), min_size=depth, max_size=depth
    )
    leaf = st.one_of(
        _STRING,
        _WELL_NUMBER,
        _EXTREME_NUMBER,
        _LITERAL,
        _MALFORMED_STRING,
        _MALFORMED_NUMBER,
    )

    def _assemble(args):
        kinds_list, counts_list, leaf_val = args
        # Build from innermost layer outward, iteratively.
        out = leaf_val
        for kind, n in zip(reversed(kinds_list), reversed(counts_list)):
            if kind == "array":
                out = "[" + ",".join([out] * n) + "]"
            else:
                pair = _STRING.example() if False else '"k":' + out
                out = "{" + ",".join([pair] * n) + "}"
        return out

    return st.tuples(kinds, counts, leaf).map(_assemble)


@st.composite
def _json_text(draw):
    depth = draw(_depth_choice)
    if depth > 16:
        # Deep case: assemble directly to avoid deep strategy nesting.
        value = draw(_deep_nested_text(depth))
    else:
        value = draw(_build(depth))

    # occasionally append trailing content (parser accepts it)
    trailing = draw(st.one_of(
        st.just(""),
        st.just(" "),
        st.just("garbage"),
        st.just("1abc"),
        st.just("xyz"),
        st.just("\n"),
    ))

    # occasionally wrap with leading whitespace
    lead = draw(st.one_of(st.just(""), st.just(" "), st.just("\t"), st.just("\n")))

    return lead + value + trailing


# ---------- malformed top-level variants ----------

_MALFORMED_TOP = st.sampled_from([
    "{,}", "[,]", "[1,,2]", "{\"a\":1,}", "[1,2,]",
    "{\"a\" 1}", "{\"a\":}", "{:1}", "{\"a\":1 \"b\":2}",
    "[", "]", "{", "}", "[1", "{\"a\":1",
    "'x'", "tru", "fals", "nul", "True", "NULL",
    "", " ", "\t\n",
    "{\"a\":1}{\"b\":2}",
    "[] []",
    "1 2 3",
    "-",
    "-.",
    "+1",
    ".5",
    "01",
    "1.",
])


strategy = st.one_of(
    _json_text(),
    _MALFORMED_TOP,
    _MALFORMED_STRING,
    _MALFORMED_NUMBER,
    _EXTREME_NUMBER,
)
```