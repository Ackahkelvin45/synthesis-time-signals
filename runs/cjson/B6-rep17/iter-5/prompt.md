Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- basic leaves ----------

_hex = "0123456789abcdefABCDEF"

def _num_strategy():
    # valid-ish numbers, plus deviations the parser accepts
    int_part = st.one_of(
        st.just("0"),
        st.from_regex(r"[1-9][0-9]{0,5}", fullmatch=True),
        st.from_regex(r"0[0-9]{1,5}", fullmatch=True),  # leading zeros (accepted)
    )
    frac = st.one_of(
        st.nothing(),
        st.from_regex(r"\.[0-9]{1,6}", fullmatch=True),
        st.just("."),  # trailing dot (accepted)
    )
    exp = st.one_of(
        st.nothing(),
        st.from_regex(r"[Ee][+-]?[0-9]{1,4}", fullmatch=True),
        st.sampled_from(["e309", "e-309", "E308", "e999", "e+308", "e-999"]),
    )
    sign = st.one_of(st.nothing(), st.just("-"))
    core = st.tuples(sign, int_part, frac, exp).map(lambda t: "".join(t))
    extras = st.sampled_from([
        "1e309", "-1e309", "1e999999", "0x10", "0xDEADBEEF", "1.", "-0",
        "123456789012345678901234567890", "-1.7976931348623157e308",
        "1e-400", "0.0", "-0.0",
    ])
    return st.one_of(core, extras)

def _unicode_escape():
    # \uXXXX including surrogate halves and lone surrogates (parser rejects lone,
    # but we want coverage of the decoder)
    four = st.tuples(*[st.sampled_from(_hex)] * 4).map(lambda t: "".join(t))
    surrogate = st.sampled_from([
        "d800", "dbff", "dc00", "dfff", "D800", "DC00", "d83d", "de00",
    ])
    pair = st.tuples(surrogate, st.sampled_from(["d800", "dc00", "dbff", "dfff"])) \
             .map(lambda t: "\\u" + t[0] + "\\u" + t[1])
    return st.one_of(four.map(lambda h: "\\u" + h), pair)

def _string_body_char():
    return st.one_of(
        st.sampled_from(list('abcXYZ 0123_-./~!@#$%^&*()[]{}<>?;:')),
        st.just('"').map(lambda c: '\\"'),
        st.just("\\\\"),
        st.sampled_from(["\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
        st.just("\x00"),          # raw NUL inside string (accepted)
        st.just("\t"),
        st.just("\n"),
        st.just("\x01"),
        st.just("\x1f"),
        st.just("\x7f"),
        st.sampled_from(["é", "ü", "€", "𝄞", "\u00a0", "\u2028"]),
        _unicode_escape(),
    )

def _string_strategy():
    body = st.lists(_string_body_char(), min_size=0, max_size=12).map("".join)
    return body.map(lambda b: '"' + b + '"')

# ---------- recursive values ----------

def _leaf():
    return st.one_of(
        _num_strategy(),
        _string_strategy(),
        st.sampled_from(["true", "false", "null"]),
    )

_bom = st.one_of(st.nothing(), st.just("\ufeff"))

def _pair(key_st, val_st):
    return st.tuples(key_st, st.just(":"), val_st).map(lambda t: t[0] + t[1] + t[2])

def _make_value(depth_budget):
    # depth_budget controls recursive depth; used to bias near the 1000 limit
    return st.recursive(
        _leaf(),
        lambda children: st.one_of(
            st.lists(children, min_size=0, max_size=4)
              .map(lambda xs: "[" + ",".join(xs) + "]"),
            st.lists(_pair(_string_strategy(), children), min_size=0, max_size=4)
              .map(lambda ps: "{" + ",".join(ps) + "}"),
        ),
        max_leaves=8,
    )

_base_value = _make_value(None)

# ---------- explicit deep nesting near the limit ----------

def _depth_strategy():
    # depths clustered near 1000
    return st.sampled_from([
        0, 1, 2, 5, 100, 500, 990, 998, 999, 1000, 1001, 1002, 1010, 1100,
    ])

def _deep(depth):
    # build a deeply nested array or object string
    return st.tuples(
        st.sampled_from(["[", "{"]),
        st.just(depth),
    ).map(lambda t: (t[0], t[1]))

def _deep_value():
    def build(kind, depth):
        if kind == "[":
            return "[" * depth + "]" * depth
        else:
            return '{"a":' * depth + "0" + "}" * depth

    return st.tuples(st.sampled_from(["[", "{"]), _depth_strategy()).map(
        lambda t: build(t[0], t[1])
    )

# ---------- malformed / near-valid inputs ----------

_malformed = st.sampled_from([
    "",                       # empty input (rejected)
    "   ",
    "[1,]",                   # trailing comma
    '{"a":1,}',               # trailing comma in object
    "[,]",                    # double comma
    "[1,,2]",
    '{"a" 1}',                # missing colon
    '{"a":}',                 # missing value
    "{a:1}",                  # unquoted key
    "'a'",                    # single quotes
    '"unterminated',          # unterminated string
    '"abc',                   
    "-",                      # lone minus (rejected)
    "+1",                     # leading plus (rejected)
    ".5",                     # bare dot (rejected)
    "NaN",                    # rejected
    "Infinity",               # rejected
    "-Infinity",
    '{"a":1',
    "[1,2",
    "tru",
    "fals",
    "nul",
    '[1 2]',
    '{"a":1 "b":2}',
    '"\\ud800"',              # lone surrogate (rejected)
    '"\\uZZZZ"',              # invalid hex escape
    '"\\x41"',                # invalid escape
    "01",                     # leading zero (accepted)
    "1.",                     # trailing dot (accepted)
    "0x10",                   # hex (accepted)
    "1abc",                   # trailing content (accepted)
    "1 2",                    # two top-level values (accepted)
    "\x00",                   # raw NUL
    '"\x00"',                 # NUL inside string (accepted)
    '{"a":1}\x00',
    "\ufeff1",                # BOM + value (accepted)
    "\ufeff[1,2,3]",
    "[" * 1001 + "]" * 1001,  # too deep (rejected)
])

# ---------- combining ----------

def _with_trailing(v):
    return st.tuples(v, st.sampled_from(["", "\x00", "abc", " 1 2", "\n"])).map(
        lambda t: t[0] + t[1]
    )

# A small set of structural corruptions applied to otherwise-valid values, to
# exercise error paths around commas/colons/brackets rather than only at the
# top level.
def _corrupt(v):
    return st.tuples(
        v,
        st.integers(min_value=0, max_value=3),
        st.sampled_from([",", ":", "[", "]", "{", "}", '"', " ", "\x00"]),
    ).map(lambda t: _apply_corruption(t[0], t[1], t[2]))

def _apply_corruption(s, kind, ch):
    if not s:
        return ch
    n = len(s)
    if kind == 0:  # insert at a random-ish position
        pos = (hash(s) % (n + 1)) if n else 0
        return s[:pos] + ch + s[pos:]
    if kind == 1:  # delete a char
        pos = (hash(s) % n) if n else 0
        return s[:pos] + s[pos + 1:]
    if kind == 2:  # replace a char
        pos = (hash(s) % n) if n else 0
        return s[:pos] + ch + s[pos + 1:]
    # duplicate a char
    pos = (hash(s) % n) if n else 0
    return s[:pos] + s[pos:pos + 1] + s[pos:]

_corrupted = _corrupt(_base_value)

# Deep nesting with a trailing byte / corruption, to hit depth checks that
# happen after the nesting is fully parsed.
_deep_corrupted = _corrupt(_deep_value())

# Structured near-misses around the depth limit: deep nesting where the
# innermost value is a real leaf and the outermost gets a trailing byte, so
# parsers that check depth *after* parsing the whole tree (or that short-circuit
# on trailing content) are exercised. Also produce unbalanced deep nesting and
# deep nesting of objects with string values.
def _deep_structured():
    def build(kind, depth, inner, trail):
        if kind == "[":
            return "[" * depth + inner + "]" * depth + trail
        else:
            return '{"a":' * depth + inner + "}" * depth + trail

    return st.tuples(
        st.sampled_from(["[", "{"]),
        _depth_strategy(),
        st.sampled_from(["0", '"x"', "null", "true", "[]", "{}", "1e309"]),
        st.sampled_from(["", "\x00", " ", "abc", "1"]),
    ).map(lambda t: build(t[0], t[1], t[2], t[3]))

# Unbalanced deep nesting: many openers, few closers (and vice versa), to hit
# depth-limit checks that fire before a matching close is found.
def _deep_unbalanced():
    def build(kind, depth, close_extra):
        opens = kind * depth
        closes = ("]" if kind == "[" else "}") * max(0, depth + close_extra)
        return opens + closes

    return st.tuples(
        st.sampled_from(["[", "{"]),
        _depth_strategy(),
        st.sampled_from([-3, -1, 0, 1, 3]),
    ).map(lambda t: build(t[0], t[1], t[2]))

# Deep nesting inside a string / after a value, to test whether the depth
# counter is reset or leaks across values.
def _deep_after_value():
    return st.tuples(
        _base_value,
        st.sampled_from([" ", "\x00", "\n"]),
        _deep_value(),
    ).map(lambda t: t[0] + t[1] + t[2])

# Whitespace-padded deep nesting: leading/trailing whitespace changes the
# byte offsets the parser sees but must not change depth accounting.
def _deep_padded():
    return st.tuples(
        st.sampled_from(["", " ", "\n", "\t", "  \n\t"]),
        _deep_value(),
        st.sampled_from(["", " ", "\n", "\x00"]),
    ).map(lambda t: t[0] + t[1] + t[2])

# Alternative deep nesting using arrays of arrays with mixed separators and
# whitespace, plus alternating array/object nesting. These exercise depth
# accounting across different container transitions and whitespace placement
# (e.g. whitespace between opener and next opener) which the pure `[[[...]]]`
# and `{"a":{"a":...}}` forms do not cover.
def _deep_mixed():
    def build(depth, mode, ws):
        out = []
        for i in range(depth):
            if mode == 0:
                out.append("[")
            elif mode == 1:
                out.append('{"k":')
            else:
                out.append("[" if i % 2 == 0 else '{"k":')
            out.append(ws)
        out.append("0")
        for i in reversed(range(depth)):
            if mode == 0:
                out.append("]")
            elif mode == 1:
                out.append("}")
            else:
                out.append("]" if i % 2 == 0 else "}")
            out.append(ws)
        return "".join(out)

    return st.tuples(
        _depth_strategy(),
        st.sampled_from([0, 1, 2]),
        st.sampled_from(["", " ", "\n", "\t"]),
    ).map(lambda t: build(t[0], t[1], t[2]))

# Deep nesting where the innermost content is itself a small valid value with
# trailing garbage before the closers, to test error recovery and whether a
# parse failure deep inside still trips the depth guard.
def _deep_inner_garbage():
    def build(kind, depth, inner):
        if kind == "[":
            return "[" * depth + inner + "]" * depth
        else:
            return '{"a":' * depth + inner + "}" * depth

    return st.tuples(
        st.sampled_from(["[", "{"]),
        _depth_strategy(),
        st.sampled_from([",", ",]", "1,", "1 2", "true false", '"a" "b"',
                         "1,2,", "{}[]", "]", "}"]),
    ).map(lambda t: build(t[0], t[1], t[2]))

_top = st.one_of(
    _bom.map(lambda b: b) .flatmap(lambda b: _base_value.map(lambda v: b + v)),
    _base_value,
    _deep_value(),
    _malformed,
    _with_trailing(_base_value),
    _with_trailing(_deep_value()),
    _corrupted,
    _deep_corrupted,
    _deep_structured(),
    _deep_unbalanced(),
    _deep_after_value(),
    _deep_padded(),
    _deep_mixed(),
    _deep_inner_garbage(),
)

strategy = _top
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.