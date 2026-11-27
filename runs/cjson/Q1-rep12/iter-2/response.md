```python
from hypothesis import strategies as st
import json

# ---------- scalar pieces ----------

def _hex4():
    return st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

def _unicode_escape():
    return st.builds(lambda h: "\\u" + h, _hex4())

def _surrogate_escape():
    # lone surrogates: rejected by parser, but interesting
    return st.sampled_from([
        "\\ud800", "\\udbff", "\\udc00", "\\udfff",
        "\\uD800", "\\uDC00", "\\uD83D", "\\uDE00",
    ])

def _simple_escape():
    return st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_SAFE_CHARS = "abcXYZ 019_-.~!@#$%^&*()+=;:'<>?/|`{}[]"

def _safe_char():
    return st.sampled_from(list(_SAFE_CHARS))

def _raw_control_char():
    # raw control bytes incl NUL, tab, newline etc.
    return st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"])

def _string_body_piece():
    return st.one_of(
        _safe_char(),
        _simple_escape(),
        _unicode_escape(),
        _surrogate_escape(),
        _raw_control_char(),
    )

def _string_body():
    return st.lists(_string_body_piece(), max_size=12).map("".join)

def _string():
    return st.builds(lambda b: '"' + b + '"', _string_body())

def _unterminated_string():
    return st.builds(lambda b: '"' + b, _string_body())

# ---------- numbers ----------

def _digits():
    return st.text(alphabet="0123456789", min_size=1, max_size=6)

def _int_part():
    return st.one_of(
        st.just("0"),
        st.builds(lambda d: d, st.text(alphabet="123456789", min_size=1, max_size=1)
                  .flatmap(lambda first: st.text(alphabet="0123456789", max_size=6)
                           .map(lambda rest: first + rest))),
        # leading zeros (accepted by parser)
        st.builds(lambda d: "0" + d, _digits()),
    )

def _exp_part():
    return st.builds(
        lambda sign, ds: "e" + sign + ds,
        st.sampled_from(["", "+", "-"]),
        _digits(),
    )

def _fraction():
    return st.one_of(
        st.builds(lambda d: "." + d, _digits()),
        st.just("."),  # trailing dot, accepted
    )

def _number():
    return st.one_of(
        # well-formed
        st.builds(
            lambda neg, ip, frac, exp: neg + ip + frac + exp,
            st.sampled_from(["", "-"]),
            _int_part(),
            st.one_of(st.just(""), _fraction()),
            st.one_of(st.just(""), _exp_part()),
        ),
        # extreme magnitudes
        st.sampled_from([
            "1e309", "-1e309", "1e308", "1e-309", "1e999999",
            "0e0", "0e999", "-0", "-0.0", "123456789012345678901234567890",
            "1.7976931348623157e308", "5e-324",
        ]),
        # hex numbers (accepted by parser)
        st.builds(lambda h: "0x" + h,
                  st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=8)),
        # leading + (rejected), bare .5 (rejected), lone -
        st.sampled_from(["+1", "+0", ".5", "-.5", "-", "+", "1.", "01", "00"]),
    )

# ---------- recursive values ----------

def _leaf():
    return st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        # malformed leaves
        st.sampled_from([
            "NaN", "Infinity", "-Infinity",
            "True", "FALSE", "NULL", "nul",
            "'single'", "unquoted",
            _unterminated_string(),
        ]),
    )

def _value():
    return st.recursive(
        _leaf(),
        lambda children: st.one_of(
            _array(children),
            _object(children),
        ),
        max_leaves=20,
    )

def _ws():
    return st.text(alphabet=" \t\n\r", max_size=3)

def _array(children):
    return st.builds(
        lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(children, min_size=1, max_size=5)
              .flat_map(lambda xs: st.just(",".join(xs))),
        ),
        _ws(),
    )

def _pair(children):
    return st.builds(
        lambda ws1, k, ws2, ws3, v: ws1 + k + ws2 + ":" + ws3 + v,
        _ws(),
        _string(),
        _ws(),
        _ws(),
        children,
    )

def _object(children):
    return st.builds(
        lambda ws1, pairs, ws2: "{" + ws1 + pairs + ws2 + "}",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(_pair(children), min_size=1, max_size=5)
              .flat_map(lambda xs: st.just(",".join(xs))),
        ),
        _ws(),
    )

# ---------- malformed structural inputs ----------

def _malformed():
    return st.sampled_from([
        "", " ", "\x00",
        "{}", "[]", "[]]", "{}}",
        "[1,]", "[,1]", "[1,,2]", "[1 2]",
        '{"a":1,}', '{,"a":1}', '{"a" 1}', '{"a":}', '{a:1}', "{'a':1}",
        '{"a":1 "b":2}',
        '{"a"::1}', '{"a":1,,"b":2}',
        "[", "]", "{", "}", "[{", "}]",
        ",", ":", "[,]", "{,}",
        '{"a":1', '[1,2',
        '"abc', '\\', '\\u12', '\\uZZZZ',
        "tru", "fals", "nul", "truE",
        "\ufeff1",  # BOM then value (accepted)
        "1\x00", "1abc", "1 2",
        "[]\x00", "{}\x00",
        '"a\x00b"',
    ])

# ---------- deep nesting near the 1000 limit ----------

def _deep_nesting():
    depth = st.integers(min_value=990, max_value=1010)
    kind = st.sampled_from(["array", "object"])

    def build(d, k):
        if k == "array":
            return "[" * d + "]" * d
        else:
            # object nesting: {"a":{"a":...null...}}
            return '{"a":' * d + "null" + "}" * d

    return st.builds(lambda d, k: build(d, k), depth, kind)

# ---------- top-level strategy ----------

def _top_level():
    return st.one_of(
        _value(),
        _malformed(),
        _deep_nesting(),
        _leaf(),
    )

strategy = _top_level()
```