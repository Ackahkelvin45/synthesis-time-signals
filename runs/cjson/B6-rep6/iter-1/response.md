```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

_SAFE = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\\"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
    '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_CTRL = st.sampled_from(
    ["\x00", "\x01", "\x07", "\x08", "\x09", "\x0a", "\x0b", "\x0c", "\x0d",
     "\x1f", "\x7f"]
)

_ESC_SIMPLE = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)


def _u_escape():
    return st.tuples(st.just("\\u"), _hex4).map(lambda t: t[0] + t[1])


_surrogate_hex = st.sampled_from(
    ["d800", "d801", "dbff", "dc00", "dc01", "dfff", "D800", "DFFF"]
)

_lone_surrogate_escape = st.tuples(st.just("\\u"), _surrogate_hex).map(lambda t: t[0] + t[1])

_pair_surrogate_escape = st.tuples(
    st.just("\\u"), st.sampled_from(["d800", "d801", "dbff"]),
    st.just("\\u"), st.sampled_from(["dc00", "dc01", "dfff"]),
).map(lambda t: "".join(t))

_string_piece = st.one_of(
    _SAFE,
    _CTRL,
    _ESC_SIMPLE,
    _u_escape(),
    _lone_surrogate_escape,
    _pair_surrogate_escape,
    st.just("\\u0000"),
    st.just("\\u001f"),
    st.just("\\uFFFF"),
    st.just("\\uD83D\\uDE00"),
)

_string_body = st.lists(_string_piece, min_size=0, max_size=12).map("".join)


def _quoted(body):
    return '"' + body + '"'


_string = _string_body.map(_quoted)

# unterminated string (missing closing quote)
_unterminated_string = _string_body.map(lambda b: '"' + b)

# ---------- numbers ----------

_int_digits = st.text(alphabet="0123456789", min_size=1, max_size=20)

_number = st.one_of(
    st.just("0"),
    st.just("-0"),
    _int_digits.map(lambda d: d),
    st.tuples(st.just("-"), _int_digits).map(lambda t: t[0] + t[1]),
    # leading zeros (accepted by parser)
    st.tuples(st.just("0"), st.text(alphabet="0123456789", min_size=1, max_size=6))
        .map(lambda t: t[0] + t[1]),
    st.tuples(st.just("-0"), st.text(alphabet="0123456789", min_size=1, max_size=6))
        .map(lambda t: t[0] + t[1]),
    # floats
    st.tuples(_int_digits, st.just("."), _int_digits).map(lambda t: "".join(t)),
    st.tuples(st.just("-"), _int_digits, st.just("."), _int_digits)
        .map(lambda t: "".join(t)),
    # trailing dot (accepted)
    st.tuples(_int_digits, st.just(".")).map(lambda t: t[0] + t[1]),
    # exponents
    st.tuples(_int_digits, st.sampled_from(["e", "E"]),
              st.sampled_from(["", "+", "-"]), _int_digits)
        .map(lambda t: "".join(t)),
    st.tuples(_int_digits, st.just("."), _int_digits,
              st.sampled_from(["e", "E"]), st.sampled_from(["", "+", "-"]), _int_digits)
        .map(lambda t: "".join(t)),
    # extreme magnitudes / overflow
    st.sampled_from([
        "1e309", "-1e309", "1e400", "1e-400", "1E999", "1e+308", "1e-308",
        "1.7976931348623157e308", "1.7976931348623159e308",
        "5e-324", "4.9e-324", "2.2250738585072014e-308",
        "1" + "0" * 100, "-" + "9" * 200, "0." + "0" * 50 + "1",
        "1e2147483647", "1e-2147483648", "1e99999999999999999999",
    ]),
    # hex (accepted by parser)
    st.tuples(st.just("0x"), st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=8))
        .map(lambda t: t[0] + t[1]),
    st.tuples(st.just("-0x"), st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=8))
        .map(lambda t: t[0] + t[1]),
    # malformed numbers (rejected)
    st.sampled_from([
        "-", "+1", "+0", ".5", "-.5", "1.", "01", "-01", "00", "0x", "-0x",
        "1e", "1e+", "1e-", "1.e5", "1..2", "1.2.3", "--1", "1-2", "0b101",
        "1_000", "NaN", "Infinity", "-Infinity", "nan", "inf",
    ]),
)

# ---------- malformed fragments ----------

_malformed = st.sampled_from([
    "", ",", ",,", ":", "::", "{}", "[]", "{,}", "[,]", '{"a":}', '{"a":,}',
    '{"a" 1}', '{"a":1,}', '{"a":1,,}', "[1,]", "[1,,2]", "[,1]", "{a:1}",
    "{'a':1}", "'x'", "tru", "fals", "nul", "True", "False", "Null", "TRUE",
    "{", "}", "[", "]", '"', "\\", "\\u", "\\u12", "\\u123", "\\u123g",
    '"\x00"', '"\x01\x02"', "\x00", "\x00\x00", "\ufeff", "\ufeff{}",
    "1 2", "1abc", "truefalse", "nullnull", '"a""b"', "1\x00", "{}\x00",
    "[] []", "1,2", "1:2",
])

# ---------- recursive values ----------

def _build_value(draw, children, depth):
    choice = draw(st.sampled_from(
        ["string", "number", "true", "false", "null", "obj", "arr",
         "malformed", "unterminated", "ws"]
    ))
    if choice == "string":
        return draw(_string)
    if choice == "number":
        return draw(_number)
    if choice == "true":
        return "true"
    if choice == "false":
        return "false"
    if choice == "null":
        return "null"
    if choice == "malformed":
        return draw(_malformed)
    if choice == "unterminated":
        return draw(_unterminated_string)
    if choice == "ws":
        return draw(st.sampled_from([" ", "\t", "\n", "\r", "  ", "\x00"]))
    if choice == "arr":
        n = draw(st.integers(min_value=0, max_value=4))
        if n == 0:
            return "[]"
        elems = [draw(children) for _ in range(n)]
        sep = draw(st.sampled_from([",", ", ", ",\n", ",,", ", ,"]))
        inner = sep.join(elems)
        if draw(st.booleans()):
            inner = inner + draw(st.sampled_from([",", ", ", ""]))
        return "[" + inner + "]"
    if choice == "obj":
        n = draw(st.integers(min_value=0, max_value=4))
        if n == 0:
            return "{}"
        pairs = []
        for _ in range(n):
            key = draw(_string)
            colon = draw(st.sampled_from([":", ": ", ":  ", " :", ""]))
            val = draw(children)
            pairs.append(key + colon + val)
        sep = draw(st.sampled_from([",", ", ", ",\n", ",,", ", ,"]))
        inner = sep.join(pairs)
        if draw(st.booleans()):
            inner = inner + draw(st.sampled_from([",", ", ", ""]))
        return "{" + inner + "}"
    return "null"


_value_strategy = st.recursive(
    st.one_of(_string, _number, st.sampled_from(
        ["true", "false", "null", "{}", "[]", '""', "0", "-1", "1e309"]
    )),
    lambda children: st.builds(
        lambda d: _build_value(d, children, 0), st.data()
    ) if False else st.deferred(lambda: _composite_value(children)),
    max_leaves=40,
)


@st.composite
def _composite_value(draw, children):
    return _build_value(draw, children, 0)


# ---------- deep nesting near the 1000 limit ----------

def _deep(draw):
    depth = draw(st.sampled_from([
        999, 1000, 1001, 1002, 1005, 1010, 950, 500, 1,
    ]))
    kind = draw(st.sampled_from(["arr", "obj"]))
    if kind == "arr":
        return "[" * depth + "]" * depth
    else:
        return '{"a":' * depth + "0" + "}" * depth


def _deep_with_value(draw):
    depth = draw(st.sampled_from([999, 1000, 1001, 1002]))
    inner = draw(_value_strategy)
    kind = draw(st.sampled_from(["arr", "obj"]))
    if kind == "arr":
        return "[" * depth + inner + "]" * depth
    else:
        return '{"k":' * depth + inner + "}" * depth


def _deep_unbalanced(draw):
    depth = draw(st.integers(min_value=1, max_value=1002))
    kind = draw(st.sampled_from(["arr", "obj"]))
    if kind == "arr":
        return "[" * depth
    else:
        return '{"a":' * depth


_deep_strategy = st.one_of(
    _deep(),
    _deep_with_value(),
    _deep_unbalanced(),
)

# ---------- top-level assembly ----------

_ws = st.sampled_from(["", " ", "\n", "\t", "\r", "  ", "\x00", "\ufeff"])


@st.composite
def _top(draw):
    prefix = draw(_ws)
    value = draw(_value_strategy)
    suffix = draw(_ws)
    return prefix + value + suffix


_bom = st.tuples(st.just("\ufeff"), _value_strategy).map(lambda t: t[0] + t[1])

_trailing = st.tuples(_value_strategy, st.sampled_from(
    ["abc", " 1", " 2", "\x00", " \x00junk", "{}", "[]", "x", "\n1"]
)).map(lambda t: t[0] + t[1])

_dup_keys = st.tuples(
    st.just('{"a":1,"a":2,"a":'),
    _value_strategy,
    st.just("}"),
).map(lambda t: "".join(t))

_dup_keys2 = st.tuples(
    st.just('{"x":'),
    _value_strategy,
    st.just(',"x":'),
    _value_strategy,
    st.just("}"),
).map(lambda t: "".join(t))

strategy = st.one_of(
    _top(),
    _value_strategy,
    _deep_strategy,
    _bom,
    _trailing,
    _dup_keys,
    _dup_keys2,
    _malformed,
    st.sampled_from(["\ufeff", "\ufeff1", "\ufeff[]", "\ufeff{}", "\x00", "\x001"]),
)
```