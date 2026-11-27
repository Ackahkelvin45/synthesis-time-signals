```python
from hypothesis import strategies as st
import json


# ---------- helpers ----------

def _join(parts):
    return "".join(parts)


# ---------- strings ----------

_SAFE_ASCII = st.characters(
    min_codepoint=0x20, max_codepoint=0x7E, blacklist_characters='"\\'
)

_SAFE_UNICODE = st.characters(
    blacklist_categories=("Cs",),  # no surrogates
    blacklist_characters='"\\\x00',
    min_codepoint=0x20,
)

_ESCAPE = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_HEX = st.sampled_from("0123456789abcdefABCDEF")

_UNICODE_ESCAPE = st.builds(
    lambda a, b, c, d: "\\u" + a + b + c + d, _HEX, _HEX, _HEX, _HEX
)

# Surrogate escapes (lone / paired) - valid text, decoded value may be odd.
_SURROGATE_ESCAPE = st.sampled_from(
    [
        "\\uD800",
        "\\uDBFF",
        "\\uDC00",
        "\\uDFFF",
        "\\uD83D\\uDE00",  # valid pair (emoji)
        "\\uD800\\uD800",  # two highs
        "\\uDC00\\uDC00",  # two lows
        "\\u0000",         # escaped NUL - fine as text
        "\\u0001",
        "\\u001f",
        "\\u007f",
        "\\uFFFF",
        "\\u0000\\u0000",
    ]
)

_STRING_PIECE = st.one_of(
    _SAFE_ASCII,
    _SAFE_UNICODE,
    _ESCAPE,
    _UNICODE_ESCAPE,
    _SURROGATE_ESCAPE,
)

_STRING_BODY = st.lists(_STRING_PIECE, max_size=12).map(_join)

json_string = st.builds(lambda b: '"' + b + '"', _STRING_BODY)


# ---------- numbers ----------

_DIGITS = st.text("0123456789", min_size=1, max_size=20)
_NONZERO_DIGITS = st.text("0123456789", min_size=1, max_size=20)

_INT = st.one_of(
    st.just("0"),
    st.builds(lambda a, b: a + b, st.sampled_from("123456789"), _DIGITS),
)

_EXP = st.builds(
    lambda e, s, d: e + s + d,
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    _DIGITS,
)

_FRAC = st.builds(lambda d: "." + d, _DIGITS)

_NUMBER_BODY = st.builds(
    lambda sign, i, f, e: sign + i + f + e,
    st.sampled_from(["", "-"]),
    _INT,
    st.one_of(st.just(""), _FRAC),
    st.one_of(st.just(""), _EXP),
)

# Extreme magnitudes / exponents
_EXTREME_NUMBER = st.sampled_from(
    [
        "1e309", "-1e309", "1e308", "1e-308", "1e-400",
        "1.7976931348623157e308", "1.7976931348623159e308",
        "2.2250738585072014e-308", "5e-324", "4.9e-324",
        "1e999999", "-1e999999", "0e999999",
        "1234567890123456789012345678901234567890",
        "-1234567890123456789012345678901234567890",
        "1e0000000001", "1E+01", "1E-01",
        "0.0", "-0", "-0.0", "0e0", "0E0",
        "1.0e1", "1.0E-1",
        "9007199254740993", "9007199254740992",
    ]
)

# Malformed / lenient numbers (parser quirks)
_MALFORMED_NUMBER = st.sampled_from(
    [
        "-", "-.", "+1", "+", ".5", "-.5", "1.", "01", "-01", "00",
        "1e", "1e+", "1e-", "1.2.3", "--1", "1..2", "1e1e1", "0x10",
        "Infinity", "-Infinity", "NaN", "1,2",
    ]
)

json_number = st.one_of(
    _NUMBER_BODY,
    _EXTREME_NUMBER,
    _MALFORMED_NUMBER,
)


# ---------- literals ----------

json_literal = st.sampled_from(["true", "false", "null"])


# ---------- recursive values ----------

def _build_value(children):
    scalar = st.one_of(json_string, json_number, json_literal)
    return st.one_of(scalar, children)


# We must build obj/arr mutually recursively. Use st.recursive with a
# deferred children strategy.
_value_children = st.deferred(lambda: _value_children_impl())


def _value_children_impl():
    return st.one_of(_obj_strategy(), _arr_strategy())


json_value = st.recursive(
    st.one_of(json_string, json_number, json_literal),
    lambda children: st.one_of(_obj_from(children), _arr_from(children)),
    max_leaves=30,
)


# ---------- objects ----------

def _pair(key_strategy, value_strategy):
    return st.builds(
        lambda k, v: k + ":" + v, key_strategy, value_strategy
    )


def _obj_from(value_strategy):
    pair = _pair(json_string, value_strategy)
    body = st.lists(pair, min_size=0, max_size=6).map(lambda ps: ",".join(ps))
    return st.builds(lambda b: "{" + b + "}", body)


def _arr_from(value_strategy):
    body = st.lists(value_strategy, min_size=0, max_size=8).map(
        lambda vs: ",".join(vs)
    )
    return st.builds(lambda b: "[" + b + "]", body)


_obj_strategy = lambda: _obj_from(json_value)
_arr_strategy = lambda: _arr_from(json_value)


# ---------- deep nesting near the 2048 cap ----------

def _deep_nesting():
    # depth concentrated near but not far beyond ~2048
    depth = st.one_of(
        st.integers(min_value=1, max_value=64),
        st.integers(min_value=1900, max_value=2048),
        st.integers(min_value=2049, max_value=2060),
        st.just(2048),
    )
    open_char = st.sampled_from(["[", "{"])
    close_char = st.sampled_from(["]", "}"])

    def make(_d, oc, cc):
        return oc * _d + cc * _d

    return st.builds(make, depth, open_char, close_char)


_deep = _deep_nesting()


# ---------- malformed whole-document variants ----------

_MALFORMED = st.sampled_from(
    [
        "{}",
        "[]",
        "{,}",
        "[,]",
        "[1,,2]",
        "[1,2,]",
        '{"a":1,}',
        '{"a":1,,}',
        '{"a" 1}',
        '{"a":}',
        '{"a"}',
        '{"a":1 "b":2}',
        '{:1}',
        '["a" "b"]',
        '"unterminated',
        '"unterminated\\',
        '"\\u12"',
        '"\\uZZZZ"',
        '"\\x41"',
        '{"a":1}{"b":2}',
        '[1][2]',
        'true false',
        'nullnull',
        '1abc',
        '1 garbage',
        '[]xyz',
        '{}trailing',
        'nul',
        'tru',
        'fals',
        '{"a":1}extra',
        '[1,2]more',
        '   ',
        '',
        '{',
        '[',
        '}',
        ']',
        '{"a":',
        '[1,',
        '{"a":1',
        '"a":1',
        '1:2',
        ',',
        ':',
        '{"a":1,,"b":2}',
        '[,1]',
        '[1,]',
        '{"":1}',
        '{"a":1,"a":2}',  # duplicate keys (expect reject)
        '{"a":1,"a":2,"b":3}',
        '{"x":{"x":{"x":1}}}',
        '[[[[[]]]]]',
        '{"\\u0000":1}',
        '["\\u0000"]',
        '["\\uD800"]',
        '["\\uDC00\\uDC00"]',
    ]
)


# ---------- assemble top-level ----------

_top = st.one_of(
    json_value,
    _deep,
    _MALFORMED,
    # trailing content after complete value (parser accepts)
    st.builds(lambda v, t: v + t, json_value, st.sampled_from(
        ["", " ", "garbage", "1abc", "[]xyz", "\n", "/*c*/", "//c\n"]
    )),
    # whitespace-padded values
    st.builds(
        lambda l, v, r: l + v + r,
        st.sampled_from(["", " ", "\t", "\n", "  "]),
        json_value,
        st.sampled_from(["", " ", "\t", "\n", "  "]),
    ),
)


def _strip_nul(s):
    return s.replace("\x00", "")


strategy = _top.map(_strip_nul)
```