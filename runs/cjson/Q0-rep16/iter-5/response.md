```python
from hypothesis import strategies as st
import json

# ---------- basic leaves ----------

_hex = "0123456789abcdefABCDEF"

def _num_strategy():
    # valid-ish numbers, plus deviations the parser accepts
    int_part = st.one_of(
        st.just("0"),
        st.from_regex(r"[1-9][0-9]{0,5}", fullmatch=True),
        st.from_regex(r"0[0-9]{1,5}", fullmatch=True),  # leading zeros (accepted)
    )
    frac = st.one_of(
        st.nothing(),
        st.from_regex(r"\.[0-9]{1,6}", fullmatch=True),
        st.just("."),  # trailing dot (accepted)
    )
    exp = st.one_of(
        st.nothing(),
        st.from_regex(r"[Ee][+-]?[0-9]{1,4}", fullmatch=True),
        st.sampled_from(["e309", "e-309", "E308", "e999", "e+308", "e-999"]),
    )
    sign = st.one_of(st.nothing(), st.just("-"))
    core = st.tuples(sign, int_part, frac, exp).map(lambda t: "".join(t))
    extras = st.sampled_from([
        "1e309", "-1e309", "1e999999", "0x10", "0xDEADBEEF", "1.", "-0",
        "123456789012345678901234567890", "-1.7976931348623157e308",
        "1e-400", "0.0", "-0.0",
    ])
    return st.one_of(core, extras)

def _unicode_escape():
    # \uXXXX including surrogate halves and lone surrogates (parser rejects lone,
    # but we want coverage of the decoder)
    four = st.tuples(*[st.sampled_from(_hex)] * 4).map(lambda t: "".join(t))
    surrogate = st.sampled_from([
        "d800", "dbff", "dc00", "dfff", "D800", "DC00", "d83d", "de00",
    ])
    pair = st.tuples(surrogate, st.sampled_from(["d800", "dc00", "dbff", "dfff"])) \
             .map(lambda t: "\\u" + t[0] + "\\u" + t[1])
    return st.one_of(four.map(lambda h: "\\u" + h), pair)

def _string_body_char():
    return st.one_of(
        st.sampled_from(list('abcXYZ 0123_-./~!@#$%^&*()[]{}<>?;:')),
        st.just('"').map(lambda c: '\\"'),
        st.just("\\\\"),
        st.sampled_from(["\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
        st.just("\x00"),          # raw NUL inside string (accepted)
        st.just("\t"),
        st.just("\n"),
        st.just("\x01"),
        st.just("\x1f"),
        st.just("\x7f"),
        st.sampled_from(["é", "ü", "€", "𝄞", "\u00a0", "\u2028"]),
        _unicode_escape(),
    )

def _string_strategy():
    body = st.lists(_string_body_char(), min_size=0, max_size=12).map("".join)
    return body.map(lambda b: '"' + b + '"')

# ---------- recursive values ----------

def _leaf():
    return st.one_of(
        _num_strategy(),
        _string_strategy(),
        st.sampled_from(["true", "false", "null"]),
    )

_bom = st.one_of(st.nothing(), st.just("\ufeff"))

def _pair(key_st, val_st):
    return st.tuples(key_st, st.just(":"), val_st).map(lambda t: t[0] + t[1] + t[2])

def _make_value(depth_budget):
    # depth_budget controls recursive depth; used to bias near the 1000 limit
    return st.recursive(
        _leaf(),
        lambda children: st.one_of(
            st.lists(children, min_size=0, max_size=4)
              .map(lambda xs: "[" + ",".join(xs) + "]"),
            st.lists(_pair(_string_strategy(), children), min_size=0, max_size=4)
              .map(lambda ps: "{" + ",".join(ps) + "}"),
        ),
        max_leaves=8,
    )

_base_value = _make_value(None)

# ---------- explicit deep nesting near the limit ----------

def _depth_strategy():
    # depths clustered near 1000
    return st.sampled_from([
        0, 1, 2, 5, 100, 500, 990, 998, 999, 1000, 1001, 1002, 1010, 1100,
    ])

def _deep(depth):
    # build a deeply nested array or object string
    return st.tuples(
        st.sampled_from(["[", "{"]),
        st.just(depth),
    ).map(lambda t: (t[0], t[1]))

def _deep_value():
    def build(kind, depth):
        if kind == "[":
            return "[" * depth + "]" * depth
        else:
            return '{"a":' * depth + "0" + "}" * depth

    return st.tuples(st.sampled_from(["[", "{"]), _depth_strategy()).map(
        lambda t: build(t[0], t[1])
    )

# ---------- malformed / near-valid inputs ----------

_malformed = st.sampled_from([
    "",                       # empty input (rejected)
    "   ",
    "[1,]",                   # trailing comma
    '{"a":1,}',               # trailing comma in object
    "[,]",                    # double comma
    "[1,,2]",
    '{"a" 1}',                # missing colon
    '{"a":}',                 # missing value
    "{a:1}",                  # unquoted key
    "'a'",                    # single quotes
    '"unterminated',          # unterminated string
    '"abc',                   
    "-",                      # lone minus (rejected)
    "+1",                     # leading plus (rejected)
    ".5",                     # bare dot (rejected)
    "NaN",                    # rejected
    "Infinity",               # rejected
    "-Infinity",
    '{"a":1',
    "[1,2",
    "tru",
    "fals",
    "nul",
    '[1 2]',
    '{"a":1 "b":2}',
    '"\\ud800"',              # lone surrogate (rejected)
    '"\\uZZZZ"',              # invalid hex escape
    '"\\x41"',                # invalid escape
    "01",                     # leading zero (accepted)
    "1.",                     # trailing dot (accepted)
    "0x10",                   # hex (accepted)
    "1abc",                   # trailing content (accepted)
    "1 2",                    # two top-level values (accepted)
    "\x00",                   # raw NUL
    '"\x00"',                 # NUL inside string (accepted)
    '{"a":1}\x00',
    "\ufeff1",                # BOM + value (accepted)
    "\ufeff[1,2,3]",
    "[" * 1001 + "]" * 1001,  # too deep (rejected)
])

# ---------- combining ----------

def _with_trailing(v):
    return st.tuples(v, st.sampled_from(["", "\x00", "abc", " 1 2", "\n"])).map(
        lambda t: t[0] + t[1]
    )

def _deep_inner():
    # deep nesting with a non-trivial inner value / keys, to exercise the
    # parser's depth accounting on realistic payloads near the limit
    def build(kind, depth, inner):
        if kind == "[":
            return "[" * depth + inner + "]" * depth
        else:
            return '{"a":' * depth + inner + "}" * depth

    return st.tuples(
        st.sampled_from(["[", "{"]),
        _depth_strategy(),
        st.one_of(_leaf(), st.just("[1,2,3]"), st.just('{"k":null}')),
    ).map(lambda t: build(t[0], t[1], t[2]))

# ---------- structured whitespace / mixed nesting ----------

_ws = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  \n  "])

def _ws_value():
    # valid JSON with injected insignificant whitespace around tokens,
    # exercising the tokenizer's whitespace handling
    def build(ws, arr):
        parts = [ws]
        for i, x in enumerate(arr):
            if i:
                parts.append(",")
                parts.append(ws)
            parts.append(x)
        parts.append(ws)
        return "[" + "".join(parts) + "]"

    elems = st.lists(st.one_of(_leaf(), st.just("[]"), st.just("{}")),
                     min_size=0, max_size=5)
    return st.tuples(_ws, elems).map(lambda t: build(t[0], t[1]))

def _mixed_nesting():
    # alternate [ and { nesting to depth, exercising both container types
    # interleaved near the depth limit
    def build(depth, seed):
        opens = []
        closes = []
        for i in range(depth):
            if (seed >> (i % 8)) & 1:
                opens.append("{")
                closes.append("}")
            else:
                opens.append("[")
                closes.append("]")
        return "".join(opens) + "0" + "".join(reversed(closes))

    return st.tuples(
        st.integers(min_value=0, max_value=1010),
        st.integers(min_value=0, max_value=255),
    ).map(lambda t: build(t[0], t[1]))

# ---------- improved: depth-boundary exact / object-key depth ----------

def _exact_depth_boundary():
    # Exercise the precise depth limit with both container types and
    # alternating mixed nesting, at exact boundary depths.
    def build(kind, depth):
        if kind == "[":
            return "[" * depth + "0" + "]" * depth
        elif kind == "{":
            return '{"a":' * depth + "0" + "}" * depth
        else:  # alternating
            opens = "".join("[" if i % 2 == 0 else "{" for i in range(depth))
            closes = "".join("]" if i % 2 == 0 else "}" for i in range(depth))
            inner = "0"
            return opens + inner + closes[::-1]

    return st.tuples(
        st.sampled_from(["[", "{", "alt"]),
        st.sampled_from([997, 998, 999, 1000, 1001, 1002, 1003]),
    ).map(lambda t: build(t[0], t[1]))

def _object_key_depth():
    # nested objects where the key strings themselves are non-trivial,
    # exercising key handling at depth boundaries.
    def build(depth, key):
        return ('{"' + key + '":') * depth + "0" + "}" * depth

    return st.tuples(
        st.sampled_from([998, 999, 1000, 1001]),
        st.one_of(
            st.just("a"),
            st.just(""),
            st.just("\\u0041"),
            st.just("\\ud83d\\ude00"),
            st.just("a" * 20),
        ),
    ).map(lambda t: build(t[0], t[1]))

_top = st.one_of(
    _bom.map(lambda b: b) .flatmap(lambda b: _base_value.map(lambda v: b + v)),
    _base_value,
    _deep_value(),
    _deep_inner(),
    _malformed,
    _with_trailing(_base_value),
    _with_trailing(_deep_value()),
    _ws_value(),
    _mixed_nesting(),
    _exact_depth_boundary(),
    _object_key_depth(),
)

strategy = _top
```