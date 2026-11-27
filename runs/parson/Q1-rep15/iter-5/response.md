```python
from hypothesis import strategies as st
import json

# ---- helpers -------------------------------------------------------------

def _join(*parts):
    return "".join(parts)

# Safe string characters (no raw NUL, no raw control bytes, no quote/backslash
# unless escaped).  We build string *contents* and then wrap in quotes.
_SAFE = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\x00"\\',
)

# Escape sequences that are legal inside a JSON string.
_ESCAPES = st.sampled_from([
    '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
])

def _hex4():
    return st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

_UNICODE_ESCAPES = _hex4().map(lambda h: "\\u" + h)

# Surrogate escapes (lone high, lone low, and valid pairs).
_SURROGATE_ESCAPES = st.one_of(
    st.integers(min_value=0xD800, max_value=0xDBFF).map(lambda n: "\\u%04X" % n),
    st.integers(min_value=0xDC00, max_value=0xDFFF).map(lambda n: "\\u%04X" % n),
    st.tuples(
        st.integers(min_value=0xD800, max_value=0xDBFF),
        st.integers(min_value=0xDC00, max_value=0xDFFF),
    ).map(lambda t: "\\u%04X\\u%04X" % t),
)

# Embedded NUL escape is fine as text.
_NUL_ESCAPE = st.just("\\u0000")

# A single string-body token.
_STRING_TOKEN = st.one_of(
    _SAFE,
    _ESCAPES,
    _UNICODE_ESCAPES,
    _SURROGATE_ESCAPES,
    _NUL_ESCAPE,
)

# A quoted JSON string.  Occasionally empty; sometimes just escapes.
_STRING = st.one_of(
    st.just('""'),
    st.lists(_STRING_TOKEN, min_size=0, max_size=12).map(lambda ts: '"' + "".join(ts) + '"'),
    st.lists(st.one_of(_ESCAPES, _UNICODE_ESCAPES, _SURROGATE_ESCAPES, _NUL_ESCAPE),
             min_size=1, max_size=6).map(lambda ts: '"' + "".join(ts) + '"'),
)

# ---- numbers -------------------------------------------------------------

_INT_PART = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=9).map(str),
    st.integers(min_value=10, max_value=10**20).map(str),
    st.integers(min_value=1, max_value=9).map(lambda d: str(d) + "0" * 30),
)

_FRAC = st.one_of(
    st.just(""),
    st.integers(min_value=0, max_value=10**12).map(lambda n: "." + str(n)),
    st.just(".0"),
)

_EXP = st.one_of(
    st.just(""),
    st.integers(min_value=-400, max_value=400).map(lambda n: "e" + str(n)),
    st.integers(min_value=-400, max_value=400).map(lambda n: "E+" + str(n)),
    st.integers(min_value=0, max_value=400).map(lambda n: "e-" + str(n)),
    st.just("e309"), st.just("e308"), st.just("e-999"), st.just("E308"),
)

_SIGN = st.one_of(st.just(""), st.just("-"))

_NUMBER = st.tuples(_SIGN, _INT_PART, _FRAC, _EXP).map(lambda t: "".join(t))

# Extreme-magnitude / overflow-flavoured numbers.
_EXTREME_NUMBER = st.one_of(
    st.just("1e309"), st.just("-1e309"), st.just("1e400"), st.just("1e-400"),
    st.just("1.7976931348623157e309"), st.just("0e999999"),
    st.just("9" * 400), st.just("-" + "9" * 400),
    st.just("1" + "0" * 308), st.just("1e" + "9" * 5),
)

# ---- malformed / near-valid fragments (leaf level) -----------------------

_LEADING_PLUS = st.one_of(st.just("+1"), st.just("+0"), st.just("+.5"))
_LEADING_DOT = st.one_of(st.just(".5"), st.just("."), st.just("-.5"), st.just("-."))
_LEADING_ZERO = st.one_of(st.just("01"), st.just("-01"), st.just("00"), st.just("0123"))
_LONE_SIGN = st.one_of(st.just("-"), st.just("+"))
_MALFORMED_NUM = st.one_of(_LEADING_PLUS, _LEADING_DOT, _LEADING_ZERO, _LONE_SIGN)

# Unterminated / weird strings.
_MALFORMED_STRING = st.one_of(
    st.just('"'),
    st.just('"abc'),
    st.just('"abc\\'),
    st.just('"\\u12"'),
    st.just('"\\uZZZZ"'),
    st.just("'abc'"),
    st.just('"a\x01b"'),      # raw control (not NUL)
    st.just('"a\tb"'),
)

# ---- literal leaves ------------------------------------------------------

_LITERAL = st.sampled_from(["true", "false", "null", "True", "NULL", "nul", "tru"])

_LEAF = st.one_of(
    _STRING,
    _NUMBER,
    _EXTREME_NUMBER,
    _LITERAL,
    _MALFORMED_NUM,
    _MALFORMED_STRING,
)

# ---- recursive value strategy -------------------------------------------

# Depth control: concentrate near the parser cap (~2048) but also cover
# shallow structure.  We keep recursion bounded; deep nesting is produced by
# explicit "deep" generators below rather than unbounded recursion.
_value = st.recursive(
    _LEAF,
    lambda children: st.one_of(
        # arrays
        st.lists(children, min_size=0, max_size=6).map(lambda xs: "[" + ",".join(xs) + "]"),
        # objects with unique keys (parser rejects duplicates, but we also
        # deliberately emit duplicates separately below)
        st.lists(
            st.tuples(_STRING, children).map(lambda t: t[0] + ":" + t[1]),
            min_size=0, max_size=6,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=40,
)

# ---- deliberate duplicate-key objects -----------------------------------

_dup_key_obj = st.tuples(
    _STRING,
    _value,
    _value,
).map(lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[2] + "}")

# ---- malformed structural variants --------------------------------------

_malformed_struct = st.one_of(
    # double commas
    st.just("[1,,2]"),
    st.just('{"a":1,,"b":2}'),
    st.just("[,]"),
    st.just("[,1]"),
    st.just("[1,]"),
    st.just('{"a":1,}'),
    # missing colon
    st.just('{"a" 1}'),
    st.just('{"a"}'),
    st.just('{"a":}'),
    # missing braces / brackets
    st.just("[1,2"),
    st.just('{"a":1'),
    st.just("1,2"),
    st.just("}"),
    st.just("]"),
    # trailing content (parser accepts)
    st.just("1abc"),
    st.just("[]xyz"),
    st.just('{"a":1} trailing'),
    st.just("null null"),
    st.just("truefalse"),
    # empty
    st.just("{}"),
    st.just("[]"),
    st.just(""),
    st.just(" "),
    st.just("\t\n\r "),
)

# ---- deep nesting near the cap ------------------------------------------

# Build a nested array/object chain of controllable depth.
def _deep_array(depth):
    return "[" * depth + "0" + "]" * depth

def _deep_object(depth):
    return "".join('{"k":' for _ in range(depth)) + "0" + "}" * depth

def _deep_mixed(depth):
    out = []
    for i in range(depth):
        out.append("[" if i % 2 == 0 else '{"k":')
    out.append("null")
    for i in reversed(range(depth)):
        out.append("]" if i % 2 == 0 else "}")
    return "".join(out)

_DEPTHS = st.one_of(
    st.integers(min_value=1, max_value=16),
    st.integers(min_value=2000, max_value=2050),
    st.sampled_from([2047, 2048, 2049, 2050, 4096]),
)

_deep = st.tuples(
    st.sampled_from([_deep_array, _deep_object, _deep_mixed]),
    _DEPTHS,
).map(lambda t: t[0](t[1]))

# ---- top-level assembly -------------------------------------------------

# A value optionally followed by trailing garbage (parser ignores it).
_trailing = st.one_of(
    st.just(""),
    st.just(" "),
    st.just("garbage"),
    st.just("\x01\x02"),
    st.just("{}[]"),
    st.just("\t\n"),
)

_top = st.tuples(_value, _trailing).map(lambda t: t[0] + t[1])

# ---- boolean-focused coverage (fill productions_gap) --------------------

# The last run showed `true`/`false` productions were never accepted, so
# bias heavily toward top-level booleans and boolean-bearing structures.
_BOOL_LEAF = st.sampled_from(["true", "false"])

_bool_focused = st.one_of(
    _BOOL_LEAF,
    st.lists(_BOOL_LEAF, min_size=1, max_size=8).map(lambda xs: "[" + ",".join(xs) + "]"),
    st.lists(
        st.tuples(_STRING, _BOOL_LEAF).map(lambda t: t[0] + ":" + t[1]),
        min_size=1, max_size=6,
    ).map(lambda ps: "{" + ",".join(ps) + "}"),
    st.tuples(_BOOL_LEAF, _BOOL_LEAF).map(lambda t: "[" + t[0] + "," + t[1] + "]"),
    st.tuples(_STRING, _BOOL_LEAF).map(lambda t: "{" + t[0] + ":" + t[1] + "}"),
)

# ---- valid-value bias (raise acceptance rate) ---------------------------

# The last run had a low acceptance rate (0.194) and many divergences from
# malformed leaves at the top level.  Bias toward well-formed values so more
# inputs exercise the parser's deep paths.
_valid_top = st.one_of(
    _value,
    st.lists(_value, min_size=0, max_size=6).map(lambda xs: "[" + ",".join(xs) + "]"),
    st.lists(
        st.tuples(_STRING, _value).map(lambda t: t[0] + ":" + t[1]),
        min_size=0, max_size=6,
    ).map(lambda ps: "{" + ",".join(ps) + "}"),
)

# ---- near-cap deep nesting with valid innards ---------------------------

# cap_distance_mass was low (0.036) and max depth hit the cap, but many deep
# cases were the trivial "[[[...0...]]]" form.  Add deep chains whose innermost
# value is a richer valid value (string, number, object, bool) so the parser's
# deep path is exercised with non-trivial leaves and near-cap boundaries.
def _deep_with_leaf(prefix_kind, depth, leaf):
    if prefix_kind == 0:
        return "[" * depth + leaf + "]" * depth
    if prefix_kind == 1:
        return '{"k":' * depth + leaf + "}" * depth
    # mixed
    out = []
    for i in range(depth):
        out.append("[" if i % 2 == 0 else '{"k":')
    out.append(leaf)
    for i in reversed(range(depth)):
        out.append("]" if i % 2 == 0 else "}")
    return "".join(out)

_DEEP_LEAF = st.one_of(
    st.just("0"),
    st.just("null"),
    st.just("true"),
    st.just('""'),
    _NUMBER,
    _STRING,
    st.just('{"a":1}'),
    st.just("[1,2,3]"),
)

_DEEP_DEPTHS = st.one_of(
    st.integers(min_value=2000, max_value=2050),
    st.sampled_from([2046, 2047, 2048, 2049, 2050, 2051, 4096]),
)

_deep_rich = st.tuples(
    st.integers(min_value=0, max_value=2),
    _DEEP_DEPTHS,
    _DEEP_LEAF,
).map(lambda t: _deep_with_leaf(t[0], t[1], t[2]))

# ---- top-level container bias -------------------------------------------

# Bias toward top-level arrays/objects with valid innards so the parser's
# arr/obj/pair productions get more non-trivial coverage.
_top_container = st.one_of(
    st.lists(_value, min_size=0, max_size=8).map(lambda xs: "[" + ",".join(xs) + "]"),
    st.lists(
        st.tuples(_STRING, _value).map(lambda t: t[0] + ":" + t[1]),
        min_size=0, max_size=8,
    ).map(lambda ps: "{" + ",".join(ps) + "}"),
)

strategy = st.one_of(
    _valid_top,
    _bool_focused,
    _top_container,
    _deep_rich,
    _top,
    _dup_key_obj,
    _malformed_struct,
    _deep,
    _EXTREME_NUMBER,
    _MALFORMED_NUM,
    _MALFORMED_STRING,
)
```