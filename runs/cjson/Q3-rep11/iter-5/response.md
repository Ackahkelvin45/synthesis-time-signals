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

# ---------- print / compare coverage ----------

# Strings and numbers chosen to exercise print_string_ptr / print_number
# (escaping, unicode, control chars, edge numeric formatting).
_print_strings = st.builds(
    lambda inner: '"' + inner + '"',
    st.one_of(
        st.sampled_from([
            "",
            "plain",
            'quote"inside',
            "back\\slash",
            "tab\there",
            "nl\nhere",
            "cr\rhere",
            "bs\bhere",
            "ff\fhere",
            "nul\x00here",
            "ctrl\x01\x02\x1f",
            "del\x7f",
            "\u00e9\u00fc\u00f1",
            "\u4e2d\u6587",
            "\U0001F600\U0001F4A9",
            "mixed\u00e9\t\"\\end",
        ]),
        st.text(alphabet=st.characters(min_codepoint=1, max_codepoint=0x2FF), max_size=12),
    ),
)

_print_numbers = st.sampled_from([
    "0", "-0", "1", "-1", "123", "-123",
    "1.5", "-1.5", "0.0", "-0.0",
    "1e10", "1E10", "1e+10", "1e-10", "-1e-10",
    "1.234567890123456e300",
    "1e-308", "1e308", "-1e308",
    "3.141592653589793",
    "9007199254740993",
    "1.7976931348623157e308",
    "2.2250738585072014e-308",
])

# Build nested objects/arrays that force print_value / print_object /
# print_string_ptr / print_number to recurse over many node kinds.
_print_tree = st.recursive(
    st.one_of(_print_strings, _print_numbers,
              st.sampled_from(["true", "false", "null"])),
    lambda children: st.one_of(
        st.builds(lambda vs: "[" + ",".join(vs) + "]",
                  st.lists(children, min_size=1, max_size=6)),
        st.builds(lambda ps: "{" + ",".join(ps) + "}",
                  st.lists(
                      st.builds(lambda k, v: k + ":" + v, _print_strings, children),
                      min_size=1, max_size=6)),
    ),
    max_leaves=30,
)

# Pairs of structurally-equal / differing documents to exercise cJSON_Compare.
# cJSON_Compare needs two documents to both parse successfully; emit them as
# a JSON array of two documents so the parser produces a single valid tree
# whose two elements can be compared by a harness.
_compare_pair = st.builds(
    lambda a, b: "[" + a + "," + b + "]",
    _print_tree,
    _print_tree,
)

# Also emit identical documents to exercise the equal-branch of Compare.
_compare_equal = st.builds(
    lambda a: "[" + a + "," + a + "]",
    _print_tree,
)

# ---------- combine ----------

_top = st.one_of(
    _value_strat,
    _deep(),
    _malformed,
    _print_tree,
    _compare_pair,
    _compare_equal,
)

# ---------- improve_strategy ----------
# The previous run showed 0% branch coverage for cJSON_Compare, print_value,
# print_string_ptr, print_number, and print_object. Those code paths are only
# reached when a document is fully parsed AND then printed/compared. To hit
# them reliably we bias generation toward valid, parseable documents that are
# rich in string/number leaves (so print_string_ptr / print_number fire) and
# come in equal/differing pairs (so cJSON_Compare fires).
#
# We build a "valid document" strategy with high weight, plus structured
# compare pairs that differ in a single controlled way (so both the equal and
# unequal branches of Compare are exercised), and wrap them so the harness
# always sees a single top-level array of two comparable documents when the
# compare path is chosen.

_valid_leaf = st.one_of(
    _print_strings,
    _print_numbers,
    _string(),
    _number(),
    st.sampled_from(["true", "false", "null"]),
)

_valid_doc = st.recursive(
    _valid_leaf,
    lambda children: st.one_of(
        st.builds(lambda vs: "[" + ",".join(vs) + "]",
                  st.lists(children, min_size=0, max_size=6)),
        st.builds(lambda ps: "{" + ",".join(ps) + "}",
                  st.lists(
                      st.builds(lambda k, v: k + ":" + v, _print_strings, children),
                      min_size=0, max_size=6)),
    ),
    max_leaves=40,
)

# Differing-but-parseable pair: same shape, different leaf values.
_compare_diff = st.builds(
    lambda a, b: "[" + a + "," + b + "]",
    _valid_doc,
    _valid_doc,
)

# Equal pair built from the richer valid document (ensures Compare equal-branch
# and full print recursion over strings/numbers/objects/arrays).
_compare_equal_valid = st.builds(
    lambda a: "[" + a + "," + a + "]",
    _valid_doc,
)

# A single valid document (heavily weighted) so print_value / print_object /
# print_string_ptr / print_number all get exercised on the printing path.
_improve = st.one_of(
    # weight toward valid documents and compare pairs
    _valid_doc,
    _valid_doc,
    _valid_doc,
    _compare_equal_valid,
    _compare_equal_valid,
    _compare_diff,
    _compare_diff,
    # keep some of the original coverage in the mix
    _value_strat,
    _print_tree,
    _compare_pair,
    _compare_equal,
    _deep(),
    _malformed,
)

strategy = _improve
```