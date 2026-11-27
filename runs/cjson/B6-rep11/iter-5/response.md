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

# Improve the fuzzer: bias toward structurally complex / boundary-crossing inputs
# by favoring recursive values and deep nesting, and by wrapping valid values
# with trailing/leading whitespace and garbage to stress the parser's
# recovery and boundary handling.
def _wrap(v):
    return st.builds(
        lambda pre, body, post: pre + body + post,
        st.sampled_from(["", " ", "\t", "\n", "\r\n", "\x00", "\ufeff"]),
        v,
        st.sampled_from(["", " ", "\t", "\n", "\x00", "x", "}", "]", ",", ":"]),
    )

# NEW: mutation-based wrapping that corrupts a valid value in place, to
# exercise the parser's error recovery on otherwise well-formed inputs.
def _mutate(v):
    def apply(s, pos, ins, delete):
        i = pos % (len(s) + 1)
        if delete and i < len(s):
            return s[:i] + s[i + 1:]
        return s[:i] + ins + s[i:]
    return st.builds(
        apply,
        v,
        st.integers(min_value=0, max_value=1000),
        st.sampled_from(["", ",", ":", "{", "}", "[", "]", '"', "\\", "0", "e", "-", "\x00"]),
        st.booleans(),
    )

_complex = st.one_of(
    _value_strat,
    _deep(),
    _wrap(_value_strat),
    _wrap(_deep()),
    _mutate(_value_strat),
    _mutate(_deep()),
)

# NEW: multi-mutation to stack multiple corruptions onto one valid value,
# exercising deeper error-recovery paths and combined boundary conditions.
def _mutate_many(v):
    def apply(s, edits):
        for pos, ins, delete in edits:
            i = pos % (len(s) + 1)
            if delete and i < len(s):
                s = s[:i] + s[i + 1:]
            else:
                s = s[:i] + ins + s[i:]
        return s
    edit = st.tuples(
        st.integers(min_value=0, max_value=1000),
        st.sampled_from(["", ",", ":", "{", "}", "[", "]", '"', "\\", "0", "e", "-", "\x00", "\n", " "]),
        st.booleans(),
    )
    return st.builds(
        apply,
        v,
        st.lists(edit, min_size=2, max_size=5),
    )

_complex = st.one_of(
    _complex,
    _mutate_many(_value_strat),
    _mutate_many(_deep()),
)

strategy = st.one_of(
    _complex,
    _malformed,
)
```