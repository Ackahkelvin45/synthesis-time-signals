```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", " \t\n\r "])

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\\"',
)

def _string_atom():
    return st.one_of(
        st.text(_safe_chars, min_size=0, max_size=8),
        st.sampled_from([
            "", "a", "abc", "hello world", "ünïcødé", "日本語",
            "line\nbreak", "tab\there", "nul\x00byte", "\x01\x02\x1f",
            "quote\"inside", "back\\slash",
        ]),
    )

def _escape():
    return st.one_of(
        st.sampled_from([
            '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
            "\\u0000", "\\u0001", "\\u001f", "\\u0041", "\\u00e9",
            "\\uFFFF", "\\uD83D\\uDE00", "\\uD800", "\\uDC00",
            "\\uD83D", "\\uDE00", "\\uD800\\uD800",
            "\\uabcd", "\\uABCD", "\\u1234",
        ]),
    )

def _string_piece():
    return st.one_of(_string_atom(), _escape())

def _string():
    return st.lists(_string_piece(), max_size=5).map(lambda parts: '"' + "".join(parts) + '"')

# ---------- numbers ----------

def _number():
    ints = st.sampled_from([
        "0", "-0", "1", "-1", "42", "-42", "1234567890",
        "01", "-01", "007", "00",
        "9223372036854775807", "-9223372036854775808",
        "18446744073709551616", "99999999999999999999999999999",
    ])
    fracs = st.sampled_from([
        ".0", ".5", ".123", ".", "1.", ".000", "-.5", ".e5",
    ])
    exps = st.sampled_from([
        "e0", "E0", "e+1", "e-1", "e10", "E+308", "e-308",
        "e309", "e999", "e-999", "e01", "e+000",
    ])
    hexnum = st.sampled_from(["0x10", "0xDEAD", "0x", "-0x1f", "0X1F"])
    weird = st.sampled_from([
        "+1", "-", ".5", "NaN", "Infinity", "-Infinity", "1e", "1e+", "1.2.3",
        "--1", "1-2", "1 2",
    ])

    def build(t):
        base, frac, exp = t
        return base + frac + exp

    normal = st.tuples(ints, fracs, exps).map(build)
    return st.one_of(normal, ints, hexnum, weird)

# ---------- literals ----------

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

def _key():
    return _string()

def _pair():
    return st.tuples(_key(), _ws, st.sampled_from([":", "", "::"]), _ws, st.deferred(lambda: _value)).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

def _obj():
    def build(parts):
        if parts is None:
            return "{}"
        inner, trailing = parts
        body = ",".join(inner)
        if trailing:
            body = body + ","
        return "{" + body + "}"
    return st.one_of(
        st.just("{}"),
        st.tuples(
            st.lists(_pair(), min_size=1, max_size=4),
            st.booleans(),
        ).map(build),
    )

def _arr():
    def build(parts):
        if parts is None:
            return "[]"
        inner, trailing = parts
        body = ",".join(inner)
        if trailing:
            body = body + ","
        return "[" + body + "]"
    return st.one_of(
        st.just("[]"),
        st.tuples(
            st.lists(st.deferred(lambda: _value), min_size=1, max_size=5),
            st.booleans(),
        ).map(build),
    )

_value = st.recursive(
    st.one_of(_string(), _number(), _literal),
    lambda children: st.one_of(
        _arr(),
        _obj(),
    ),
    max_leaves=8,
)

# ---------- depth-focused generators ----------

def _deep_array(depth):
    return st.just("[" * depth + "]" * depth)

def _deep_object(depth):
    return st.just('{"a":' * depth + "null" + "}" * depth)

def _near_limit_depth():
    return st.sampled_from([
        1, 2, 10, 100, 500, 900, 998, 999, 1000, 1001, 1002, 1100, 2000,
    ])

_deep = _near_limit_depth().flatmap(
    lambda d: st.one_of(_deep_array(d), _deep_object(d))
)

# ---------- malformed / near-valid ----------

_malformed = st.sampled_from([
    "", "   ", ",", ",,", "[,]", "[1,,2]", "{,}", '{"a":1,}',
    '{"a"}', '{"a":}', '{"a" 1}', '{"a":1 "b":2}',
    "[1 2]", "[1,2", '{"a":1', '"unterminated', "'single'",
    "{a:1}", "[1,2,]", "\\", "\\u", '"\\u12"', '"\\uZZZZ"',
    "tru", "fals", "nul", "True", "NULL", "-", "+", "+1", ".5",
    "NaN", "Infinity", "-Infinity", "1e", "1e+", "1.2.3",
    "\x00", "1\x00", '{"a":\x00}', '"\x00"', "\x00{}",
    "1abc", "1 2", "\ufeff1", "\ufeff{}", "\ufeff",
    '"\\ud800"', '"\\udc00"', '"\\ud800\\ud800"',
    "01", "1.", "0x10", "1e309",
    "[", "]", "{", "}", ":", '"',
])

# ---------- top-level ----------

def _top():
    return st.one_of(
        _value,
        _deep,
        _malformed,
        st.tuples(_ws, _value, _ws).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(_value, st.sampled_from(["", " ", "\x00", "abc", " 1 2"])).map(
            lambda t: t[0] + t[1]
        ),
        st.tuples(st.just("\ufeff"), _value).map(lambda t: t[0] + t[1]),
    )

def _mutate(s):
    # byte-level mutations to explore parser edge cases around valid inputs
    def apply(t):
        text, op = t
        if not text:
            return text
        i = op[1] % len(text)
        kind = op[0]
        if kind == 0:  # delete a char
            return text[:i] + text[i + 1:]
        elif kind == 1:  # duplicate a char
            return text[:i] + text[i] + text[i:]
        elif kind == 2:  # insert a structural char
            return text[:i] + op[2] + text[i:]
        elif kind == 3:  # replace a char
            return text[:i] + op[2] + text[i + 1:]
        elif kind == 4:  # truncate
            return text[:i]
        else:  # swap adjacent
            if i + 1 < len(text):
                return text[:i] + text[i + 1] + text[i] + text[i + 2:]
            return text
    ops = st.tuples(
        st.integers(min_value=0, max_value=5),
        st.integers(min_value=0, max_value=10 ** 6),
        st.sampled_from([",", ":", "[", "]", "{", "}", '"', "\\", " ", "\x00", "-", "."]),
    )
    return st.tuples(_value, ops).map(apply)

def _multi_mutate(s):
    # apply several mutations in sequence to reach deeper structural corruption
    def apply(t):
        text, ops = t
        for kind, pos, ch in ops:
            if not text:
                break
            i = pos % len(text)
            if kind == 0:
                text = text[:i] + text[i + 1:]
            elif kind == 1:
                text = text[:i] + text[i] + text[i:]
            elif kind == 2:
                text = text[:i] + ch + text[i:]
            elif kind == 3:
                text = text[:i] + ch + text[i + 1:]
            elif kind == 4:
                text = text[:i]
            else:
                if i + 1 < len(text):
                    text = text[:i] + text[i + 1] + text[i] + text[i + 2:]
        return text
    op = st.tuples(
        st.integers(min_value=0, max_value=5),
        st.integers(min_value=0, max_value=10 ** 6),
        st.sampled_from([",", ":", "[", "]", "{", "}", '"', "\\", " ", "\x00", "-", "."]),
    )
    return st.tuples(_value, st.lists(op, min_size=1, max_size=4)).map(apply)

def _top_final():
    return st.one_of(
        _top(),
        _mutate(_value),
        _multi_mutate(_value),
        st.tuples(_ws, _mutate(_value), _ws).map(lambda t: t[0] + t[1] + t[2]),
        # deep structures with mutations applied at the leaves to stress
        # recursion-depth handling combined with structural corruption
        st.tuples(_near_limit_depth(), st.booleans(), st.integers(min_value=0, max_value=5)).map(
            lambda t: (
                ("[" * t[0] + "]" * t[0]) if t[1] else ('{"a":' * t[0] + "null" + "}" * t[0])
            )[:-1] + ("," if t[2] % 2 == 0 else "") + (
                ("[" * t[0] + "]" * t[0]) if t[1] else ('{"a":' * t[0] + "null" + "}" * t[0])
            )[-1:]
        ),
    )

strategy = _top_final()
```