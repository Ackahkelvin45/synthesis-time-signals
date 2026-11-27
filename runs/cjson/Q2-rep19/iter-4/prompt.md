Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Primitive pieces
# ---------------------------------------------------------------------------

# Numbers: valid ones plus the deliberate deviations the parser accepts.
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

# Extreme magnitudes / exponents, including overflow like 1e309.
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

# Numbers that are near-valid-but-malformed (the parser rejects these).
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

# Raw control bytes / NUL that the parser accepts inside strings.
_raw_control = st.sampled_from(
    ["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"]
)

# Valid escapes.
_simple_escape = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.text(
    alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4
)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)

# Lone surrogate escapes (parser rejects these).
_lone_surrogate_escape = st.sampled_from(
    ["\\ud800", "\\udfff", "\\uD800", "\\uDC00", "\\ud83d"]
)

# Surrogate pairs expressed as two escapes.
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

# Malformed strings: unterminated, bad escapes, single quotes.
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

# Whitespace sometimes woven in to stress the lexer.
_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

# Malformed structural fragments used to build near-valid-but-broken inputs.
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

# Depth budget: interesting depths cluster near but below the parser's 1000
# level limit, with occasional shallow values.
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

    # Object / array productions with optional whitespace and duplicate keys.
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


# A separate strategy that forces deep nesting of a single container type,
# to reliably probe the 1000-level boundary.
@st.composite
def _deep_nesting(draw):
    depth = draw(_depth_strategy())
    opener, closer = draw(
        st.sampled_from([("[", "]"), ("{", "}")])
    )
    if opener == "{":
        # Build nested objects with a key each level.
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
        st.just("\ufeff"),          # BOM (accepted)
        st.just("\x00"),            # NUL before value
        st.just(" "),
    )
    suffix = st.one_of(
        st.just(""),
        st.just("\x00"),            # NUL after value
        st.just("1abc"),            # trailing content (accepted)
        st.just(" 2"),              # second top-level value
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

# ---------------------------------------------------------------------------
# Structured near-valid mutations: take a valid value and inject a single
# syntactic defect at a random position. This exercises error-recovery
# branches in the parser that pure random fragments rarely reach.
# ---------------------------------------------------------------------------

@st.composite
def _mutated_value(draw):
    base = draw(_value())
    # Ensure there is at least some content to mutate.
    if not base:
        return base
    kind = draw(st.sampled_from([
        "drop_comma",
        "extra_comma",
        "drop_colon",
        "bad_quote",
        "truncate",
        "swap_bracket",
        "insert_garbage",
        "duplicate_key",
        "replace_literal",
    ]))
    n = len(base)
    pos = draw(st.integers(min_value=0, max_value=n))

    if kind == "drop_comma":
        # Remove the first comma if any.
        idx = base.find(",")
        return base[:idx] + base[idx + 1:] if idx >= 0 else base
    if kind == "extra_comma":
        return base[:pos] + "," + base[pos:]
    if kind == "drop_colon":
        idx = base.find(":")
        return base[:idx] + base[idx + 1:] if idx >= 0 else base
    if kind == "bad_quote":
        idx = base.find('"')
        if idx >= 0 and idx + 1 < n:
            return base[:idx + 1] + "'" + base[idx + 2:]
        return base
    if kind == "truncate":
        return base[:pos]
    if kind == "swap_bracket":
        for a, b in (("[", "]"), ("{", "}")):
            idx = base.find(a)
            if idx >= 0:
                return base[:idx] + b + base[idx + 1:]
        return base
    if kind == "insert_garbage":
        junk = draw(st.sampled_from(["x", "\\", ":", ",", "]", "}", "\x00"]))
        return base[:pos] + junk + base[pos:]
    if kind == "duplicate_key":
        idx = base.find('"')
        if idx >= 0:
            end = base.find('"', idx + 1)
            if end >= 0:
                key = base[idx:end + 1]
                return base[:end + 1] + "," + key + ":0" + base[end + 1:]
        return base
    if kind == "replace_literal":
        for lit in ("true", "false", "null"):
            idx = base.find(lit)
            if idx >= 0:
                repl = draw(st.sampled_from(["tru", "TRUE", "nul", "0"]))
                return base[:idx] + repl + base[idx + len(lit):]
        return base
    return base


# ---------------------------------------------------------------------------
# Multi-defect mutations: apply several independent defects so that error
# recovery / resynchronisation paths (which need a defect *after* an earlier
# one) are actually reached. This targets the branch-coverage gap.
# ---------------------------------------------------------------------------

@st.composite
def _multi_mutated_value(draw):
    base = draw(_value())
    if not base:
        return base
    num = draw(st.integers(min_value=2, max_value=4))
    kinds = draw(
        st.lists(
            st.sampled_from([
                "drop_comma",
                "extra_comma",
                "drop_colon",
                "bad_quote",
                "swap_bracket",
                "insert_garbage",
                "replace_literal",
                "drop_brace",
                "dup_key",
                "bad_escape",
            ]),
            min_size=num,
            max_size=num,
        )
    )
    s = base
    for kind in kinds:
        if not s:
            break
        n = len(s)
        pos = draw(st.integers(min_value=0, max_value=n))
        if kind == "drop_comma":
            idx = s.find(",")
            if idx >= 0:
                s = s[:idx] + s[idx + 1:]
        elif kind == "extra_comma":
            s = s[:pos] + "," + s[pos:]
        elif kind == "drop_colon":
            idx = s.find(":")
            if idx >= 0:
                s = s[:idx] + s[idx + 1:]
        elif kind == "bad_quote":
            idx = s.find('"')
            if idx >= 0 and idx + 1 < n:
                s = s[:idx + 1] + "'" + s[idx + 2:]
        elif kind == "swap_bracket":
            for a, b in (("[", "]"), ("{", "}")):
                idx = s.find(a)
                if idx >= 0:
                    s = s[:idx] + b + s[idx + 1:]
                    break
        elif kind == "insert_garbage":
            junk = draw(
                st.sampled_from(["x", "\\", ":", ",", "]", "}", "\x00", "e"])
            )
            s = s[:pos] + junk + s[pos:]
        elif kind == "replace_literal":
            for lit in ("true", "false", "null"):
                idx = s.find(lit)
                if idx >= 0:
                    repl = draw(
                        st.sampled_from(["tru", "TRUE", "nul", "0", "fals"])
                    )
                    s = s[:idx] + repl + s[idx + len(lit):]
                    break
        elif kind == "drop_brace":
            idx = s.find("{")
            if idx >= 0:
                s = s[:idx] + s[idx + 1:]
            else:
                idx = s.find("[")
                if idx >= 0:
                    s = s[:idx] + s[idx + 1:]
        elif kind == "dup_key":
            idx = s.find('"')
            if idx >= 0:
                end = s.find('"', idx + 1)
                if end >= 0:
                    key = s[idx:end + 1]
                    s = s[:end + 1] + "," + key + ":0" + s[end + 1:]
        elif kind == "bad_escape":
            idx = s.find("\\")
            if idx >= 0 and idx + 1 < n:
                s = s[:idx + 1] + draw(
                    st.sampled_from(["q", "u", "x", "0"])
                ) + s[idx + 2:]
    return s


# ---------------------------------------------------------------------------
# Container-shape fuzzing: many siblings, duplicate keys, mixed nesting,
# varied whitespace — to hit object/array member iteration branches.
# ---------------------------------------------------------------------------

@st.composite
def _container_shapes(draw):
    kind = draw(st.sampled_from(["array", "object"]))
    count = draw(
        st.one_of(
            st.integers(min_value=0, max_value=3),
            st.integers(min_value=4, max_value=40),
        )
    )
    ws_choices = ["", " ", "\t", "\n", "\r\n", "  "]
    if kind == "array":
        elems = [draw(st.one_of(_string, _number, _literal))
                 for _ in range(count)]
        sep = draw(st.sampled_from([",", ", ", " ,", ",\n"]))
        lead = draw(st.sampled_from(ws_choices))
        trail = draw(st.sampled_from(ws_choices))
        return "[" + lead + sep.join(elems) + trail + "]"
    else:
        keys = draw(
            st.lists(
                st.one_of(
                    _valid_string,
                    st.sampled_from(['"a"', '"b"', '"k"', '"a"', '"a"']),
                ),
                min_size=count,
                max_size=count,
            )
        )
        vals = [draw(st.one_of(_string, _number, _literal))
                for _ in range(count)]
        ws = draw(st.sampled_from(ws_choices))
        sep = draw(st.sampled_from([",", ", ", " ,", ",\n"]))
        pairs = [
            ws + k + ws + ":" + ws + v + ws
            for k, v in zip(keys, vals)
        ]
        return "{" + sep.join(pairs) + "}"


strategy = st.one_of(
    _with_optional_noise(_value_or_malformed),
    _value_or_malformed,
    _mutated_value(),
    _multi_mutated_value(),
    _container_shapes(),
).map(lambda s: s if isinstance(s, str) else "".join(s))
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 78.12,
  "region_coverage_pct": 94.77
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.