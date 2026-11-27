```python
from hypothesis import strategies as st
import json

# ---------- leaf pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
    uni = st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet=_hex, min_size=4, max_size=4),
    )
    return st.one_of(simple, uni)

# raw chars allowed inside strings (including control / NUL, since parser is lenient)
_safe = st.characters(min_codepoint=0, max_codepoint=0x10FFFF).filter(
    lambda c: c not in '"\\'
)

def _string():
    parts = st.one_of(_safe, _esc())
    return st.builds(
        lambda inner: '"' + inner + '"',
        st.lists(parts, max_size=8).map("".join),
    )

# ---------- numbers ----------

def _int_part():
    return st.one_of(
        st.just("0"),
        st.builds(lambda d, r: d + r,
                  st.sampled_from("123456789"),
                  st.text(alphabet="0123456789", max_size=6)),
        # lenient: leading zeros
        st.builds(lambda r: "0" + r,
                  st.text(alphabet="0123456789", min_size=1, max_size=4)),
    )

def _frac_part():
    return st.one_of(
        st.builds(lambda r: "." + r, st.text(alphabet="0123456789", min_size=1, max_size=6)),
        st.just("."),  # lenient trailing dot
    )

def _exp_part():
    return st.builds(
        lambda e, s, d: e + s + d,
        st.sampled_from("eE"),
        st.sampled_from(["", "+", "-"]),
        st.text(alphabet="0123456789", min_size=1, max_size=4),
    )

def _number():
    base = st.builds(
        lambda neg, i, f, e: neg + i + f + e,
        st.sampled_from(["", "-"]),
        _int_part(),
        st.one_of(st.just(""), _frac_part()),
        st.one_of(st.just(""), _exp_part()),
    )
    extras = st.one_of(
        st.just("1e309"),
        st.just("-1e309"),
        st.just("1e-9999"),
        st.just("0x10"),
        st.just("0xDEADBEEF"),
        st.just("1e01"),
        st.just("-0"),
    )
    return st.one_of(base, extras)

# ---------- recursive structure ----------

_json_leaf = st.one_of(
    _string(),
    _number(),
    st.sampled_from(["true", "false", "null"]),
)

def _value(draw_strategy):
    return st.one_of(draw_strategy, _json_leaf)

def _pair(value_strategy):
    return st.builds(
        lambda k, v: k + ":" + v,
        _string(),
        value_strategy,
    )

def _obj(value_strategy):
    empty = st.just("{}")
    nonempty = st.builds(
        lambda ps: "{" + ",".join(ps) + "}",
        st.lists(_pair(value_strategy), min_size=1, max_size=5),
    )
    # duplicate keys
    dup = st.builds(
        lambda k, v1, v2: "{" + k + ":" + v1 + "," + k + ":" + v2 + "}",
        _string(),
        value_strategy,
        value_strategy,
    )
    return st.one_of(empty, nonempty, dup)

def _arr(value_strategy):
    empty = st.just("[]")
    nonempty = st.builds(
        lambda vs: "[" + ",".join(vs) + "]",
        st.lists(value_strategy, min_size=1, max_size=5),
    )
    return st.one_of(empty, nonempty)

_value_strat = st.recursive(
    _json_leaf,
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=20,
)

# ---------- deep nesting near the 1000 limit ----------

def _deep():
    depth = st.integers(min_value=990, max_value=1005)
    kind = st.sampled_from(["[", "{"])

    def build(d, k):
        if k == "[":
            return "[" * d + "]" * d
        # object nesting: {"a":{"a": ... null ...}}
        return '{"a":' * d + "null" + "}" * d

    return st.builds(build, depth, kind)

# ---------- malformed / near-valid ----------

_malformed = st.sampled_from([
    "[1,,2]",
    "[1,2,]",
    '{"a":1,}',
    '{"a" 1}',
    '{"a":}',
    "{,}",
    "[,]",
    '"unterminated',
    '"abc',
    "-",
    "+1",
    ".5",
    "01",
    "NaN",
    "Infinity",
    "-Infinity",
    '"\\ud800"',
    '"\\udc00"',
    '"\\uD83D"',
    '"\\uZZZZ"',
    '"\\x41"',
    "'single'",
    "{unquoted:1}",
    "tru",
    "nul",
    "fals",
    "",
    "   ",
    "\x00",
    '"a\x00b"',
    '"tab\there"',
    '"nl\nhere"',
    "\ufeff1",
    "1abc",
    "1 2",
    "[1]garbage",
    "{}[]",
])

# ---------- combine ----------

_top = st.one_of(
    _value_strat,
    _deep(),
    _malformed,
)

# improve_strategy: bias toward structured, nestable inputs with trailing junk
# and whitespace wrapping, which are common real-world parser crash vectors.
# Improved: also exercise mid-stream junk injection, comment-like tokens,
# deep-but-valid nesting with junk, and byte-level noise around valid values.
# Further improved: target state-machine & recovery bugs by injecting junk at
# token boundaries inside objects/arrays, splitting numbers/exponents, breaking
# string escapes, and stressing depth-limit + recovery with junk mid-nest.
# Final improvement: bias toward truncation-at-depth, unicode/escape edge cases
# in keys, and numeric/string state splits that commonly trip lenient parsers.
_ws = st.text(alphabet=" \t\n\r\f\v", max_size=4)
_junk = st.sampled_from(
    ["", "", "", "x", "]", "}", ",", "\x00", "null", "1", "/", "//", "/*",
     "*/", "\\", "\xff", "\x7f", "\u2028", "e", ".", "+", "-", ":", '"']
)

_improve_structured = st.builds(
    lambda ws1, v, ws2, junk: ws1 + v + ws2 + junk,
    _ws,
    _value_strat,
    _ws,
    _junk,
)

_improve_nested_junk = st.builds(
    lambda pre, v, post: pre + v + post,
    st.sampled_from(["", "[", "{", '{"a":', "[[", '{"a":[', "[{" ]),
    _value_strat,
    st.sampled_from(["", "]", "}", "]", ",", "]]", "}}", "}]", "],", "},", "x"]),
)

# inject junk *inside* a valid structure (between tokens) to hit state-machine bugs
_improve_interior = st.builds(
    lambda a, j1, b, j2, c: a + j1 + b + j2 + c,
    st.sampled_from(["[", "{", '{"k":', "[["]),
    _junk,
    _value_strat,
    _junk,
    st.sampled_from(["]", "}", "]", "]]", ",", "x"]),
)

# deep valid nesting with trailing/leading junk to stress depth + recovery
_improve_deep_junk = st.builds(
    lambda pre, d, post: pre + d + post,
    _ws,
    _deep(),
    st.one_of(st.just(""), _junk),
)

# token-boundary junk injection inside arrays and objects
_improve_token_boundary = st.builds(
    lambda opener, items, closer: opener + items + closer,
    st.sampled_from(["[", "{"]),
    st.lists(
        st.builds(
            lambda v, sep: v + sep,
            _value_strat,
            st.sampled_from([",", ",,", ", ", ",", "\x00", ",x", ",]"]),
        ),
        min_size=1,
        max_size=4,
    ).map("".join),
    st.sampled_from(["]", "}", "", ",]", ",}"]),
)

# split numbers / exponents / escapes to hit numeric & string state machines
_improve_split_tokens = st.builds(
    lambda a, mid, b: a + mid + b,
    st.sampled_from(["1", "-1", "1e", "0.", "1E+", '"a', '"\\u', '"\\']),
    st.sampled_from(["\x00", "x", " ", ".", "e", "+", "-", "\\", '"', "/", "u"]),
    st.sampled_from(["0", "5", "e10", 'b"', "123", "\\n", 'cd"', "00"]),
)

# deep valid nesting with junk injected in the middle (depth + recovery)
_improve_deep_interior = st.builds(
    lambda d, mid, tail: ("[" * d) + mid + ("]" * d) + tail,
    st.integers(min_value=990, max_value=1005),
    st.sampled_from([",", "x", "\x00", "]", "1", ",,", "//", "/*", "null"]),
    st.one_of(st.just(""), _junk),
)

# comment-like and BOM/unicode-noise wrappers around structures
_improve_comments = st.builds(
    lambda pre, v, post: pre + v + post,
    st.sampled_from(["", "//", "/*", "/**/", "/*x*/", "\ufeff", "\u2028"]),
    _value_strat,
    st.sampled_from(["", "*/", "//", "\x00", "\u2028", "*/x"]),
)

# NEW: truncate a valid nested structure mid-token to stress EOF handling
_improve_truncate = st.builds(
    lambda v, cut: v[:cut] if cut < len(v) else v,
    _value_strat,
    st.integers(min_value=0, max_value=40),
)

# NEW: unicode / escape edge cases inside object keys
_improve_key_edges = st.builds(
    lambda k, v: "{" + k + ":" + v + "}",
    st.sampled_from([
        '""', '"\\u0000"', '"\\ud800"', '"\\udc00"', '"\\uD83D\\uDE00"',
        '"\\uZZZZ"', '"\\"', '"\\\\"', '"\\/"', '"a\x00b"', '"\\uFFFF"',
    ]),
    _value_strat,
)

# NEW: numeric state-machine splits across array boundaries
_improve_num_split = st.builds(
    lambda a, b: "[" + a + "," + b + "]",
    st.sampled_from(["1e", "-", "0.", "1E+", "01", "1", "0x1", "1e309"]),
    st.sampled_from(["5", "e10", "0", "-1", "x", "", "1e-", "9"]),
)

strategy = st.one_of(
    _top,
    _improve_structured,
    _improve_nested_junk,
    _improve_interior,
    _improve_deep_junk,
    _improve_token_boundary,
    _improve_split_tokens,
    _improve_deep_interior,
    _improve_comments,
    _improve_truncate,
    _improve_key_edges,
    _improve_num_split,
)
```