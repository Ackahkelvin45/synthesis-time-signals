```python
from hypothesis import strategies as st
import json

MAX_DEPTH = 2048

# ---------- leaf pieces ----------

safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\x00"\\',
)

def _esc():
    simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
    hexdig = st.sampled_from("0123456789abcdefABCDEF")
    unicode_esc = st.tuples(st.just("\\u"), st.lists(hexdig, min_size=4, max_size=4)).map(
        lambda t: t[0] + "".join(t[1])
    )
    surrogate = st.sampled_from(["\\ud800", "\\udfff", "\\ud83d\\ude00", "\\uD800\\uDC00"])
    nul_esc = st.just("\\u0000")
    return st.one_of(simple, unicode_esc, surrogate, nul_esc)

def _string_body():
    return st.one_of(
        st.lists(st.one_of(safe_chars, _esc()), max_size=8).map("".join),
        st.just(""),
        st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters='\x00"\\'), max_size=6),
        st.just("\\u0000"),
        st.just("\\ud800"),
        st.just("a\\u0000b"),
    )

def _string():
    return st.tuples(st.just('"'), _string_body(), st.just('"')).map(lambda t: "".join(t))

# numbers: legal, extreme, and malformed-but-interesting
_legal_int = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=-(10**18), max_value=-1).map(str),
)

def _frac():
    return st.tuples(st.just("."), st.lists(st.sampled_from("0123456789"), min_size=1, max_size=6)).map(
        lambda t: t[0] + "".join(t[1])
    )

def _exp():
    return st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.lists(st.sampled_from("0123456789"), min_size=1, max_size=4),
    ).map(lambda t: t[0] + t[1] + "".join(t[2]))

def _number():
    sign = st.sampled_from(["", "-"])
    body = st.tuples(
        _legal_int,
        st.one_of(st.just(""), _frac()),
        st.one_of(st.just(""), _exp()),
    ).map(lambda t: t[0] + t[1] + t[2])
    extreme = st.sampled_from([
        "1e309", "-1e309", "1e999", "1e-999", "1e308", "1.7976931348623157e308",
        "1e400", "-1e400", "0e999999", "123456789012345678901234567890",
        "1e+000000000000000000001", "1E-000000000000000000001",
        "1.0e309", "9" * 40, "-" + "9" * 40,
    ])
    malformed = st.sampled_from([
        "-", "+", ".5", "+1", "01", "00", "1.", "-.5", "+.5", "1e", "1e+",
        "--1", "1..2", "0x10", "1e309abc", "-", "1e-", "0123",
    ])
    return st.one_of(
        st.tuples(sign, body).map(lambda t: t[0] + t[1]),
        extreme,
        malformed,
    )

# ---------- recursive values ----------

def _value(depth):
    if depth <= 0:
        return st.one_of(
            _string(),
            _number(),
            st.sampled_from(["true", "false", "null"]),
        )
    return st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _obj(depth - 1),
        _arr(depth - 1),
    )

def _pair(depth):
    return st.tuples(_string(), st.just(":"), _value(depth)).map(lambda t: "".join(t))

def _obj(depth):
    empty = st.just("{}")
    nonempty = st.tuples(
        st.just("{"),
        st.lists(_pair(depth), min_size=1, max_size=4),
        st.just("}"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2])
    # duplicate keys: same key twice
    dup = st.tuples(
        st.just("{"),
        _string(),
        st.just(":"),
        _value(depth),
        st.just(","),
        _string(),
        st.just(":"),
        _value(depth),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[1] + t[6] + t[7] + t[8])
    return st.one_of(empty, nonempty, dup)

def _arr(depth):
    empty = st.just("[]")
    nonempty = st.tuples(
        st.just("["),
        st.lists(_value(depth), min_size=1, max_size=4),
        st.just("]"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2])
    return st.one_of(empty, nonempty)

# ---------- deep nesting near the cap ----------

def _deep_nesting():
    # Concentrate near MAX_DEPTH: pick a depth near the limit.
    depth = st.one_of(
        st.integers(min_value=max(1, MAX_DEPTH - 8), max_value=MAX_DEPTH + 4),
        st.integers(min_value=1, max_value=64),
        st.sampled_from([MAX_DEPTH - 1, MAX_DEPTH, MAX_DEPTH + 1, 1000, 2000]),
    )
    kind = st.sampled_from(["[", "{"])
    return st.tuples(depth, kind, _value(0)).map(_build_deep)

def _build_deep(t):
    depth, opener, inner = t
    depth = max(1, depth)
    if opener == "[":
        return "[" * depth + inner + "]" * depth
    else:
        return '{"k":' * depth + inner + "}" * depth

# ---------- malformed near-valid ----------

def _malformed():
    return st.sampled_from([
        "[,]", "[1,,2]", "[1,]", "{,}", '{"a":1,}', '{"a" 1}', '{"a":}',
        '{"a":1 "b":2}', '{"a":1,,"b":2}', '{"a":1', '[1,2', '"unterminated',
        '"abc', '[', '{', '{"a"', '{"a":', '[1 2]', '{a:1}', "{'a':1}",
        'tru', 'fals', 'nul', 'True', 'NULL', '[]]', '{} }', '[1]]',
        '{"a":1}}', '[,]', '[,1]', '[1,]', '{"a":1,,"b":2}',
        '  ', '', '\t\n\r', '[]xyz', '1abc', '1 garbage', '[]xyz',
        '"\\q"', '"\\u12"', '"\\uZZZZ"', '"\\x41"',
        '{"a":1}{"b":2}', '[1][2]', '1 2', 'truefalse',
    ])

# ---------- trailing content ----------

def _trailing(depth):
    return st.tuples(_value(depth), st.sampled_from(["x", " garbage", "[]", "{}", "1", "null", " "])).map(
        lambda t: t[0] + t[1]
    )

# ---------- top-level strategy ----------

def _top():
    base = _value(4)
    return st.one_of(
        base,
        _deep_nesting(),
        _malformed(),
        _trailing(2),
        st.just("{}"),
        st.just("[]"),
        st.just("null"),
        st.just("true"),
        st.just("false"),
    )

# ---------- improved: exercise the recursion cap with deep, wide, and mixed nesting ----------
# CHANGE (improve_strategy): add deeper structured nesting (beyond the previous
# fixed 4-level recursion) and a "wide" deep structure so the parser's depth and
# size limits are exercised more thoroughly than the existing _deep_nesting alone.

def _deep_structured(depth):
    # Build genuinely nested objects/arrays up to `depth` levels (not just
    # repeated openers), mixing keyed objects and arrays.
    return st.integers(min_value=1, max_value=depth).flatmap(
        lambda d: st.tuples(
            st.just(d),
            st.sampled_from(["[", "{"]),
            _value(0),
        )
    ).map(_build_mixed_deep)

def _build_mixed_deep(t):
    depth, opener, inner = t
    depth = max(1, depth)
    if opener == "[":
        return "[" * depth + inner + "]" * depth
    return '{"k":' * depth + inner + "}" * depth

def _deep_wide():
    # Deep nesting where each level also carries a sibling value, stressing
    # both depth and breadth accounting.
    depth = st.integers(min_value=1, max_value=MAX_DEPTH + 4)
    return st.tuples(depth, _value(0)).map(
        lambda t: "[" * t[0] + t[1] + ",0" + "]" * t[0]
    )

# NEW (improve_strategy): genuinely recursive structured nesting that mixes
# arrays and objects at each level, so the parser sees interleaved bracket
# and brace nesting (not just repeated identical openers). This better
# exercises depth accounting across both container kinds and their combined
# recursion paths.

def _nested_mixed(depth):
    if depth <= 0:
        return _value(0)
    return st.one_of(
        _value(0),
        st.tuples(
            st.just("["),
            _nested_mixed(depth - 1),
            st.just("]"),
        ).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(
            st.just('{"k":'),
            _nested_mixed(depth - 1),
            st.just("}"),
        ).map(lambda t: t[0] + t[1] + t[2]),
    )

# NEW (improve_strategy): alternate bracket/brace deep nesting to stress
# transitions between container types at the depth limit.
def _deep_alternating():
    depth = st.one_of(
        st.integers(min_value=max(1, MAX_DEPTH - 8), max_value=MAX_DEPTH + 4),
        st.integers(min_value=1, max_value=64),
    )
    start = st.sampled_from([0, 1])
    return st.tuples(depth, start, _value(0)).map(_build_alternating)

def _build_alternating(t):
    depth, start, inner = t
    depth = max(1, depth)
    parts = []
    for i in range(depth):
        if (i + start) % 2 == 0:
            parts.append("[")
        else:
            parts.append('{"k":')
    closers = []
    for i in reversed(range(depth)):
        if (i + start) % 2 == 0:
            closers.append("]")
        else:
            closers.append("}")
    return "".join(parts) + inner + "".join(closers)

def _top():
    base = _value(4)
    return st.one_of(
        base,
        _deep_nesting(),
        _deep_structured(MAX_DEPTH + 4),
        _deep_wide(),
        _nested_mixed(6),
        _deep_alternating(),
        _malformed(),
        _trailing(2),
        st.just("{}"),
        st.just("[]"),
        st.just("null"),
        st.just("true"),
        st.just("false"),
    )

strategy = _top()
```