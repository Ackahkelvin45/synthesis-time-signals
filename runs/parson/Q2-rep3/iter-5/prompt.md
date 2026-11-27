Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _join(*parts):
    return "".join(parts)


# A raw NUL must never appear literally.  Control characters other than NUL are
# allowed in the output (they will be malformed JSON, which is fine), but to be
# safe and to keep the interesting cases meaningful we mostly use printable
# ASCII plus escapes.
_SAFE_CHARS = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\x00",
)

# Characters that are legal inside a JSON string without escaping.
_STRING_SAFE = st.characters(
    blacklist_categories=("Cs", "Cc"),
    blacklist_characters='"\\\x00',
)

# Control bytes that may legitimately appear embedded (as malformed input).
_CONTROL = st.sampled_from(
    ["\x01", "\x02", "\x07", "\x08", "\x0b", "\x0c", "\x1f", "\t", "\n", "\r"]
)


# ---------------------------------------------------------------------------
# String literals
# ---------------------------------------------------------------------------

_ESCAPE_SIMPLE = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_HEX = st.sampled_from("0123456789abcdefABCDEF")


def _hex4():
    return st.tuples(_HEX, _HEX, _HEX, _HEX).map(lambda t: "".join(t))


_ESCAPE_UNICODE = _hex4().map(lambda h: "\\u" + h)

# Surrogate escapes and other tricky unicode escapes.
_SURROGATE_ESCAPE = st.sampled_from(
    ["\\ud800", "\\udfff", "\\ud83d", "\\ude00", "\\ud800\\udc00", "\\uDBFF\\uDFFF"]
)

_ESCAPE = st.one_of(_ESCAPE_SIMPLE, _ESCAPE_UNICODE, _SURROGATE_ESCAPE)

_STRING_BODY_PIECE = st.one_of(
    _STRING_SAFE,
    _ESCAPE,
    _CONTROL,
    st.just("\\u0000"),  # six-char escape: fine, not a raw NUL
)

_string_body = st.lists(_STRING_BODY_PIECE, max_size=12).map(lambda xs: "".join(xs))


def _string():
    return st.tuples(st.just('"'), _string_body, st.just('"')).map(
        lambda t: t[0] + t[1] + t[2]
    )


# Unterminated / malformed string variants.
_unterminated_string = st.tuples(st.just('"'), _string_body).map(
    lambda t: t[0] + t[1]
)


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_DIGITS = st.text("0123456789", min_size=1, max_size=6)

_INT_PART = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"), _DIGITS).map(lambda t: t[0] + t[1]),
    _DIGITS,
)

_EXP_PART = st.one_of(
    st.tuples(
        st.sampled_from("eE"),
        st.one_of(st.just(""), st.sampled_from("+-")),
        _DIGITS,
    ).map(lambda t: t[0] + t[1] + t[2]),
    st.sampled_from(["e309", "e308", "E400", "e-400", "e999", "E+999"]),
)

_FRAC_PART = st.tuples(st.just("."), _DIGITS).map(lambda t: t[0] + t[1])


def _number():
    sign = st.one_of(st.just(""), st.just("-"))
    frac = st.one_of(st.just(""), _FRAC_PART)
    exp = st.one_of(st.just(""), _EXP_PART)
    return st.tuples(sign, _INT_PART, frac, exp).map(lambda t: "".join(t))


# Malformed / lenient number forms.
_bad_number = st.sampled_from(
    [
        "-",
        "-.",
        "+1",
        "+",
        ".5",
        "-.5",
        "1.",
        "01",
        "00",
        "0123",
        "1e",
        "1e+",
        "1.e5",
        "--1",
        "1..2",
        "0x10",
        "Infinity",
        "NaN",
        "-Infinity",
        "1e309",
        "-1e309",
    ]
)


# ---------------------------------------------------------------------------
# Recursive value strategy
# ---------------------------------------------------------------------------

# Leaf values (non-recursive).
_leaf = st.one_of(
    _string(),
    _number(),
    st.sampled_from(["true", "false", "null"]),
    _bad_number,
    _unterminated_string,
)


def _obj_from_values(value_strategy):
    """Build an object string from a strategy producing value strings."""
    pair = st.tuples(_string(), st.just(":"), value_strategy).map(
        lambda t: t[0] + t[1] + t[2]
    )
    pairs = st.lists(pair, min_size=0, max_size=4)

    def render(ps):
        return "{" + ",".join(ps) + "}"

    return pairs.map(render)


def _arr_from_values(value_strategy):
    elems = st.lists(value_strategy, min_size=0, max_size=4)
    return elems.map(lambda xs: "[" + ",".join(xs) + "]")


# The recursive value strategy.  Depth is bounded by Hypothesis' recursive
# machinery; we additionally provide deep-nesting generators below.
_value = st.recursive(
    _leaf,
    lambda children: st.one_of(
        _obj_from_values(children),
        _arr_from_values(children),
    ),
    max_leaves=20,
)


# ---------------------------------------------------------------------------
# Edge case: empty containers and duplicate keys
# ---------------------------------------------------------------------------

_empty_containers = st.sampled_from(["{}", "[]", "{ }", "[ ]", "{\n}", "[\t]"])

_duplicate_keys = st.tuples(
    _string(),
    st.just(":0,"),
    st.just(""),  # placeholder
).flatmap(
    lambda t: st.tuples(
        st.just(t[0]),
        st.just(":0,"),
        st.just(t[0]),
        st.just(":1"),
    ).map(lambda u: "{" + u[0] + u[1] + u[2] + u[3] + "}")
)


# ---------------------------------------------------------------------------
# Deep nesting near the 2048 limit
# ---------------------------------------------------------------------------

def _deep_nesting():
    # Concentrate depths near the cap: 2000..2050 plus a few over the cap.
    depth = st.one_of(
        st.integers(min_value=1, max_value=8),
        st.integers(min_value=2000, max_value=2050),
        st.sampled_from([2047, 2048, 2049, 2100, 3000]),
    )
    kind = st.sampled_from(["arr", "obj"])
    inner = st.one_of(st.just("0"), st.just("null"), st.just('"x"'))

    def build(t):
        d, k, val = t
        if k == "arr":
            return "[" * d + val + "]" * d
        else:
            # {"a":{"a":...val...}}
            return '{"a":' * d + val + "}" * d

    return st.tuples(depth, kind, inner).map(build)


# ---------------------------------------------------------------------------
# Near-valid-but-malformed whole documents
# ---------------------------------------------------------------------------

_malformed = st.sampled_from(
    [
        "[1,]",
        "[,1]",
        "[1,,2]",
        "{,}",
        '{"a":1,}',
        '{"a" 1}',
        '{"a":}',
        '{"a":1 "b":2}',
        '{"a"}',
        "{:1}",
        "[",
        "]",
        "{",
        "}",
        '{"a":1',
        "[1,2",
        '"abc',
        "tru",
        "fals",
        "nul",
        "truex",
        "nullx",
        "1abc",
        "1 garbage",
        "[]xyz",
        "{}extra",
        "[1][2]",
        '{"a":1}{"b":2}',
        "  ",
        "",
        "\t\n\r ",
        "/* comment */ 1",
        "// comment\n1",
    ]
)


# Trailing content after a complete value (accepted by the parser).
_trailing = st.tuples(
    _value,
    st.text(min_size=1, max_size=8),
).map(lambda t: t[0] + t[1])


# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

_document = st.one_of(
    _value,
    _empty_containers,
    _duplicate_keys,
    _deep_nesting(),
    _malformed,
    _trailing,
    _bad_number,
    _unterminated_string,
    # Whitespace-padded values
    st.tuples(
        st.text(" \t\n\r", max_size=4),
        _value,
        st.text(" \t\n\r", max_size=4),
    ).map(lambda t: t[0] + t[1] + t[2]),
)


# ---------------------------------------------------------------------------
# Structured mutations of valid documents: recombine valid values with
# malformed edits (delete/insert/mutate a byte) to hit lenient-parser branches
# that pure generators miss.
# ---------------------------------------------------------------------------

_MUTATION_CHARS = st.sampled_from(
    list("{}[],:\"\\0123456789.eE+-truefalsnul \t\n\r/")
)


def _mutate(s):
    if not s:
        return st.just(s)

    def delete(i):
        return s[:i] + s[i + 1:]

    def insert(i):
        return st.just(s[:i] + s[i:]).flatmap(
            lambda base: _MUTATION_CHARS.map(lambda c: base[:i] + c + base[i:])
        )

    def replace(i):
        return _MUTATION_CHARS.map(lambda c: s[:i] + c + s[i + 1:])

    idx = st.integers(min_value=0, max_value=len(s) - 1)
    return st.one_of(
        idx.map(delete),
        idx.flatmap(insert),
        idx.flatmap(replace),
        st.just(s + s),
        st.just(s[: len(s) // 2]),
    )


_mutated = _value.flatmap(_mutate)


# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

# Apply multiple successive mutations to a valid document to reach deeper,
# compounded lenient-parser branches that single-byte edits miss.
_multi_mutated = _value.flatmap(
    lambda s: st.integers(min_value=2, max_value=4).flatmap(
        lambda n: st.tuples(*([st.just(s)] + [_mutate_placeholder for _ in range(0)]))
        .map(lambda t: t[0])
        .flatmap(lambda base: _chain_mutate(base, n))
    )
) if False else _value.flatmap(lambda s: _chain_mutate(s, 3))


def _chain_mutate(s, n):
    if n <= 0:
        return st.just(s)
    return _mutate(s).flatmap(lambda t: _chain_mutate(t, n - 1))


strategy = st.one_of(
    _document,
    _mutated,
    _multi_mutated,
).filter(lambda s: "\x00" not in s)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 74.46,
  "region_coverage_pct": 85.65
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.