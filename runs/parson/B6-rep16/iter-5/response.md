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

# ---- improved: mutation & boundary fuzzing ------------------------------

# Byte-level mutations of otherwise-valid documents, which is where real
# parser bugs (off-by-one, buffer boundaries, state-machine glitches) hide.
_MUTATION_ALPHABET = st.sampled_from(
    list('[]{}",:\\0123456789.eE+-truefalsn \t\n\r\x00\x01\x7f') +
    ["\\u", "\\", "/", "\xff"]
)

def _mutate(s):
    """Apply a random-ish structural mutation; deterministic given input."""
    if not s:
        return s
    # derive pseudo-random choices from the string itself
    h = 0
    for ch in s:
        h = (h * 131 + ord(ch)) & 0xFFFFFFFF
    pos = h % len(s)
    kind = (h >> 8) % 5
    if kind == 0:          # delete a char
        return s[:pos] + s[pos + 1:]
    if kind == 1:          # duplicate a char
        return s[:pos] + s[pos] + s[pos:]
    if kind == 2:          # truncate
        return s[:pos]
    if kind == 3:          # insert a structural char
        ins = '[]{}",:\\0123456789.eE+- \t\n\x00'[(h >> 16) % 25]
        return s[:pos] + ins + s[pos:]
    # replace with a structural char
    rep = '[]{}",:\\0123456789.eE+- \t\n\x00'[(h >> 16) % 25]
    return s[:pos] + rep + s[pos + 1:]

_mutated_valid = _value.map(_mutate)

_mutated_deep = _deep.map(_mutate)

# Boundary-length documents around common buffer sizes.
def _pad_to(n, base):
    s = base
    if len(s) >= n:
        return s[:n]
    return s + " " * (n - len(s))

_BOUNDARY_LEN = st.sampled_from([0, 1, 2, 15, 16, 31, 32, 63, 64, 127, 128,
                                 255, 256, 511, 512, 1023, 1024, 2047, 2048,
                                 4095, 4096, 8191, 8192, 65535, 65536])

_boundary_doc = st.tuples(
    _value,
    _BOUNDARY_LEN,
).map(lambda t: _pad_to(t[1], t[0]))

# Strings with many escapes / surrogate pairs to stress UTF-8 decoding.
_escape_heavy_string = st.lists(
    st.one_of(_ESCAPES, _UNICODE_ESCAPES, _SURROGATE_ESCAPES, _NUL_ESCAPE),
    min_size=1, max_size=64,
).map(lambda ts: '"' + "".join(ts) + '"')

_escape_heavy_doc = st.lists(
    _escape_heavy_string, min_size=1, max_size=8,
).map(lambda ss: "[" + ",".join(ss) + "]")

# Whitespace torture: legal JSON whitespace inserted between tokens.
_WS = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", "\t\n", "\n\t\r "])

def _wsify(tokens):
    out = []
    for i, tok in enumerate(tokens):
        out.append(tok)
        if i < len(tokens) - 1:
            out.append(_WS.example() if hasattr(_WS, "example") else "")
    return "".join(out)

_ws_padded = st.tuples(_value, _WS, _WS, _WS).map(
    lambda t: t[1] + t[0] + t[2] if t[0] else t[2]
)

# Duplicate keys with many repetitions (hash-table / dict stress).
_many_dup_keys = st.tuples(
    _STRING,
    _value,
    st.integers(min_value=2, max_value=50),
).map(lambda t: "{" + ",".join([t[0] + ":" + t[1]] * t[2]) + "}")

# Large homogeneous arrays/objects.
_big_array = st.tuples(
    _value,
    st.integers(min_value=1, max_value=1000),
).map(lambda t: "[" + ",".join([t[0]] * t[1]) + "]")

# ---- improved: structural-depth boundary & token-soup fuzzing -----------

# Depth boundary torture: nest arrays/objects right at and around the cap,
# with mismatched closers to stress the depth counter in both directions.
def _deep_unbalanced(depth, opener, closer):
    return opener * depth + "0" + closer * max(0, depth - 1)

def _deep_mismatch(depth):
    # alternate array/object openers but close everything with the wrong kind
    openers = "".join("[" if i % 2 == 0 else '{"k":' for i in range(depth))
    closers = "".join("}" if i % 2 == 0 else "]" for i in range(depth))
    return openers + "0" + closers

_DEPTH_BOUNDARY = st.one_of(
    st.sampled_from([2046, 2047, 2048, 2049, 2050, 2051, 4095, 4096, 4097]),
    st.integers(min_value=1020, max_value=1030),
    st.integers(min_value=510, max_value=515),
)

_deep_unbalanced = st.tuples(
    _DEPTH_BOUNDARY,
    st.sampled_from(["[", '{"k":']),
    st.sampled_from(["]", "}"]),
).map(lambda t: _deep_unbalanced(t[0], t[1], t[2]))

_deep_mismatch_doc = _DEPTH_BOUNDARY.map(_deep_mismatch)

# Token soup: random concatenation of grammar fragments, exercising the
# lexer/parser state machine on adversarial token sequences.
_SOUP_TOKEN = st.sampled_from([
    "[", "]", "{", "}", ",", ":", '"a"', '"', "1", "-", "0", ".", "e",
    "true", "false", "null", " ", "\t", "\n", "\\", "\\u", "\\n",
    '"\\uD800"', '"\\uDC00"', "1e999", "-0", "01", "+1", ".5",
])

_token_soup = st.lists(
    _SOUP_TOKEN, min_size=1, max_size=40,
).map(lambda ts: "".join(ts))

# ---- improved: nested escape / unicode stress ---------------------------

# Deeply nested arrays of surrogate-bearing strings to stress recursive
# descent combined with UTF-8 decoding at every level.
def _nest_around(inner, depth):
    return "[" * depth + inner + "]" * depth

_nested_escapes = st.tuples(
    _escape_heavy_string,
    st.integers(min_value=0, max_value=64),
).map(lambda t: _nest_around(t[0], t[1]))

# ---- improved: numeric edge combinations --------------------------------

# Numbers at the exact boundaries of IEEE-754 double and int64/uint64 ranges.
_NUM_EDGE = st.sampled_from([
    "0", "-0", "0.0", "-0.0", "1e-323", "1e-324", "5e-324", "4.9e-324",
    "2.2250738585072014e-308", "2.2250738585072011e-308",
    "1.7976931348623157e308", "1.7976931348623159e308",
    "9223372036854775807", "-9223372036854775808",
    "18446744073709551615", "18446744073709551616",
    "2147483647", "-2147483648", "4294967295", "4294967296",
    "9007199254740993", "9007199254740992",
    "1e2147483647", "1e-2147483648",
])

_num_edge_doc = st.lists(
    _NUM_EDGE, min_size=1, max_size=8,
).map(lambda ns: "[" + ",".join(ns) + "]")

# ---- top-level strategy -------------------------------------------------

strategy = st.one_of(
    _value,
    _top,
    _dup_key_obj,
    _malformed_struct,
    _deep,
    _EXTREME_NUMBER,
    _MALFORMED_NUM,
    _MALFORMED_STRING,
    _mutated_valid,
    _mutated_deep,
    _boundary_doc,
    _escape_heavy_doc,
    _ws_padded,
    _many_dup_keys,
    _big_array,
    _deep_unbalanced,
    _deep_mismatch_doc,
    _token_soup,
    _nested_escapes,
    _num_edge_doc,
)
```