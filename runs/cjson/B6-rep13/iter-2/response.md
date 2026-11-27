```python
import json
from hypothesis import strategies as st

# ---------- primitives ----------

hex_chars = "0123456789abcdefABCDEF"

def _hex4():
    return st.lists(st.sampled_from(hex_chars), min_size=4, max_size=4).map("".join)

def _unicode_escape():
    return st.tuples(st.just("\\u"), _hex4()).map(lambda t: t[0] + t[1])

def _simple_escape():
    return st.sampled_from(["\\\"", "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

def _escaped_char():
    return st.one_of(_simple_escape(), _unicode_escape())

# Safe code points: anything except quote, backslash, and control chars,
# but we also deliberately include raw control/NUL bytes (parser accepts them).
def _safe_codepoint():
    return st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='\\"',
        min_codepoint=0x20,
        max_codepoint=0x10FFFF,
    )

def _raw_control_codepoint():
    # raw control bytes and NUL are accepted by the parser inside strings
    return st.sampled_from(
        [chr(i) for i in range(0x00, 0x20)] + ["\x7f"]
    )

def _string_char():
    return st.one_of(_safe_codepoint(), _raw_control_codepoint(), _escaped_char())

def _string_body():
    return st.lists(_string_char(), min_size=0, max_size=12).map("".join)

def _string():
    return _string_body().map(lambda s: '"' + s + '"')

# ---------- numbers ----------

_digits = st.lists(st.sampled_from("0123456789"), min_size=1, max_size=6).map("".join)

def _int_part():
    return st.one_of(
        st.just("0"),
        st.tuples(st.sampled_from("123456789"), _digits).map(lambda t: t[0] + t[1]),
    )

def _frac_part():
    return st.tuples(st.just("."), _digits).map(lambda t: t[0] + t[1])

def _exp_part():
    return st.tuples(
        st.sampled_from("eE"),
        st.sampled_from(["", "+", "-"]),
        _digits,
    ).map(lambda t: t[0] + t[1] + t[2])

def _number():
    sign = st.sampled_from(["", "-"])
    frac = st.one_of(st.just(""), _frac_part())
    exp = st.one_of(st.just(""), _exp_part())
    # extreme exponents / magnitudes
    extreme = st.sampled_from(
        ["1e309", "-1e309", "1e9999", "0e0", "1e-9999",
         "123456789012345678901234567890", "-0", "0.0", "1.0e10"]
    )
    composed = st.tuples(sign, _int_part(), frac, exp).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )
    return st.one_of(composed, extreme)

# ---------- malformed near-valid fragments ----------

def _malformed_number():
    return st.sampled_from([
        "+1", ".5", "-", "01", "007", "1.", "0x10", "1abc",
        "NaN", "Infinity", "-Infinity", "1e", "1e+", "--1",
    ])

def _malformed_string():
    return st.sampled_from([
        '"unterminated',
        '"bad \\x escape"',
        '"lone \\ud800"',
        '"\\u12"',
        "'single'",
        '"unterminated \\',
    ])

def _malformed_fragment():
    return st.one_of(
        st.sampled_from([",", ",,", ":", "::", "}", "]", "{", "["]),
        _malformed_number(),
        _malformed_string(),
    )

# ---------- recursive value ----------

json_value = st.recursive(
    st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
    ),
    lambda children: st.one_of(
        _array(children),
        _object(children),
    ),
    max_leaves=20,
)

def _array(children):
    def build(items):
        return "[" + ",".join(items) + "]"

    return st.one_of(
        st.just("[]"),
        st.lists(children, min_size=1, max_size=5).map(build),
    )

def _object(children):
    def pair(v):
        return _string().map(lambda k: k + ":" + v)

    def build(pairs):
        return "{" + ",".join(pairs) + "}"

    return st.one_of(
        st.just("{}"),
        children.flatmap(
            lambda v: st.lists(pair(v), min_size=1, max_size=4)
        ).map(build),
    )

# ---------- depth-focused generators near the 1000 limit ----------

def _deep_array(depth):
    return "[" * depth + "]" * depth

def _deep_object(depth):
    return '{"a":' * depth + "null" + "}" * depth

_deep = st.integers(min_value=990, max_value=1010).flatmap(
    lambda d: st.one_of(
        st.just(_deep_array(d)),
        st.just(_deep_object(d)),
        st.just(_deep_array(d - 1)),
    )
)

# ---------- top-level strategy ----------

def _assemble():
    ws = st.sampled_from(["", " ", "\n", "\t", "\r\n"])
    bom = st.sampled_from(["", "\ufeff"])

    valid = st.tuples(bom, ws, json_value, ws).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )

    trailing = st.tuples(json_value, st.sampled_from(["", " ", "abc", " 1 2", "\x00"])).map(
        lambda t: t[0] + t[1]
    )

    malformed = st.lists(_malformed_fragment(), min_size=1, max_size=4).map(
        "".join
    )

    return st.one_of(
        valid,
        trailing,
        _deep,
        malformed,
        st.just(""),
        st.just("{}"),
        st.just("[]"),
        st.just('{"a":1,"a":2}'),
        st.just('"\x00"'),
        st.just('"\t\n"'),
        st.just('"\\ud800"'),
        st.just("1e309"),
        st.just("01"),
        st.just("1."),
        st.just("0x10"),
        st.just("\ufeff1"),
    )

strategy = _assemble()
```