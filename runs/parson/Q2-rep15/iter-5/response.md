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

# ---- whitespace / structural edge cases (new coverage) ------------------

# JSON allows arbitrary whitespace between tokens; many parsers have distinct
# code paths for whitespace skipping at each grammar position.  Emit values
# with whitespace interleaved at every structural boundary.
_WS = st.sampled_from(["", " ", "\t", "\n", "\r", "\r\n", "  ", "\t\n "])

def _ws_array(children):
    return "[" + ",".join(children) + "]"

_WS_LEAF = st.one_of(_NUMBER, _STRING, _LITERAL)

_ws_value = st.recursive(
    _WS_LEAF,
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=4).map(
            lambda xs: "[" + ",".join(xs) + "]"),
        st.lists(
            st.tuples(_STRING, children).map(lambda t: t[0] + ":" + t[1]),
            min_size=0, max_size=4,
        ).map(lambda ps: "{" + ",".join(ps) + "}"),
    ),
    max_leaves=12,
)

_ws_padded = st.tuples(_WS, _ws_value, _WS).map(lambda t: t[0] + t[1] + t[2])

# Structural variants that stress whitespace skipping and error paths.
_ws_struct = st.one_of(
    st.just("[ 1 , 2 ]"),
    st.just("[1,2,]"),
    st.just('{ "a" : 1 }'),
    st.just('{"a":1,"b":2}'),
    st.just('[ ]'),
    st.just('{ }'),
    st.just('[\n\t1\r\n,\n2\t]'),
    st.just('{\t"a"\t:\t1\t}'),
    st.just('["a" "b"]'),
    st.just('{"a":1 "b":2}'),
    st.just('[1 2]'),
    st.just('{"a":1 "b"}'),
    st.just('[\x00]'),
    st.just('{"a":\x00}'),
    st.just('[\x0b1]'),
    st.just('[\x0c1]'),
)

# Bare-value with leading/trailing whitespace, plus multi-value streams
# (some parsers accept concatenated values).
_multi_value = st.lists(
    st.one_of(_NUMBER, _STRING, _LITERAL, st.just("[]"), st.just("{}")),
    min_size=1, max_size=4,
).map(lambda xs: " ".join(xs))

# NEW: interleave whitespace at every structural boundary of a real value.
# This exercises whitespace-skip code paths at each grammar position
# (before/after commas, colons, brackets) which the fixed _ws_struct cases
# only cover sparsely.
_ws_inserter = st.tuples(_WS, _WS, _WS, _WS, _WS)

def _wsify(value, ws5):
    """Re-emit `value` with whitespace tokens interleaved at boundaries."""
    out = []
    i = 0
    n = len(value)
    # indices for whitespace insertion: at each structural punctuation
    while i < n:
        ch = value[i]
        if ch in "[{":
            out.append(ch)
            out.append(ws5[0])
        elif ch == ",":
            out.append(ws5[1])
            out.append(ch)
            out.append(ws5[2])
        elif ch == ":":
            out.append(ws5[3])
            out.append(ch)
            out.append(ws5[4])
        else:
            out.append(ch)
        i += 1
    return "".join(out)

_ws_interleaved = st.tuples(_ws_value, _ws_inserter).map(
    lambda t: _wsify(t[0], t[1]))

# ---- NEW: grammar-position-aware malformed structures -------------------
# Systematically break a valid document at each grammar position to hit
# distinct parser error branches (region coverage feedback showed many
# error branches still uncovered).
_positions = st.sampled_from([
    "[1,2,3]",
    '{"a":1,"b":2}',
    '[[1],[2]]',
    '[{"a":[1,2]},{"b":3}]',
    '{"a":{"b":{"c":1}}}',
])

def _mutate_at(doc, idx, replacement):
    if idx < 0 or idx > len(doc):
        idx = max(0, min(len(doc), idx))
    return doc[:idx] + replacement + doc[idx:]

_pos_mutation = st.tuples(
    _positions,
    st.integers(min_value=0, max_value=40),
    st.sampled_from([
        "", ",", ":", "[", "]", "{", "}", '"', "\\", " ", "\x00",
        "tru", "nul", "fals", "-", ".", "e", "+", "01", "\\u", "\\uD800",
    ]),
).map(lambda t: _mutate_at(t[0], t[1], t[2]))

# Deletion mutation at a position (missing token).
_pos_deletion = st.tuples(
    _positions,
    st.integers(min_value=0, max_value=40),
    st.integers(min_value=1, max_value=3),
).map(lambda t: t[0][:t[1]] + t[0][t[1] + t[2]:])

# ---- NEW: byte-level fuzz of a valid template --------------------------
# Take a valid document and replace a small number of characters with
# arbitrary bytes to hit lexer/error paths uniformly.
_BYTE = st.sampled_from(
    list('[]{}:,"\\ 0123456789.eE+-trufalsn') +
    ["\x00", "\x01", "\x0b", "\x0c", "\x7f", "\x1f"]
)

_bytes_fuzz = st.tuples(
    _positions,
    st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=40),
            _BYTE,
        ),
        min_size=1, max_size=4,
    ),
).map(lambda t: _apply_byte_edits(t[0], t[1]))

def _apply_byte_edits(doc, edits):
    chars = list(doc)
    for idx, b in edits:
        if not chars:
            chars = [b]
        else:
            idx = idx % len(chars)
            chars[idx] = b
    return "".join(chars)

# ---- NEW: key-string stress (keys share string parser with values) ------
_key_stress = st.tuples(
    _STRING,
    st.one_of(_NUMBER, _STRING, _LITERAL),
).map(lambda t: "{" + t[0] + ":" + t[1] + "}")

# ---- NEW: empty / minimal containers with whitespace --------------------
_empty_ws = st.tuples(_WS, _WS, _WS).map(
    lambda t: t[0] + "[" + t[1] + "]" + t[2])

# ---- NEW: nested-with-whitespace at depth -------------------------------
def _nested_ws(depth, ws):
    return (ws + "[" + ws) * depth + "0" + (ws + "]" + ws) * depth

_nested_ws_strat = st.tuples(
    st.integers(min_value=1, max_value=8),
    _WS,
).map(lambda t: _nested_ws(t[0], t[1]))

# ---- IMPROVEMENT: systematic single-token deletion over valid docs ------
# Delete exactly one grammar-significant character from a valid document to
# hit "unexpected EOF" / "expected X" error branches the random mutators miss.
_delete_positions = st.sampled_from([
    "[1,2,3]",
    '{"a":1,"b":2}',
    '[[1],[2]]',
    '[{"a":[1,2]},{"b":3}]',
    '{"a":{"b":{"c":1}}}',
    '{"k":[true,false,null]}',
    '[1.5e10,-0.25,"x\\ny"]',
])

_del_one = st.tuples(
    _delete_positions,
    st.integers(min_value=0, max_value=40),
).map(lambda t: t[0][:t[1] % max(1, len(t[0]))] + t[0][t[1] % max(1, len(t[0])) + 1:])

# ---- IMPROVEMENT: truncation at every position --------------------------
_truncate = st.tuples(
    _delete_positions,
    st.integers(min_value=0, max_value=40),
).map(lambda t: t[0][:t[1] % max(1, len(t[0]) + 1)])

strategy = st.one_of(
    _value,
    _top,
    _dup_key_obj,
    _malformed_struct,
    _deep,
    _EXTREME_NUMBER,
    _MALFORMED_NUM,
    _MALFORMED_STRING,
    _ws_padded,
    _ws_struct,
    _multi_value,
    _ws_interleaved,
    _pos_mutation,
    _pos_deletion,
    _bytes_fuzz,
    _key_stress,
    _empty_ws,
    _nested_ws_strat,
    _del_one,
    _truncate,
)
```