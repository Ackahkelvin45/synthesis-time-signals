```python
import json
from hypothesis import strategies as st


# ---------- scalar building blocks ----------

_safe = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\\"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f'
    "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
)

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.text("0123456789abcdefABCDEF", min_size=4, max_size=4)
_unicode_escape = _hex4.map(lambda h: "\\u" + h)

# lone surrogates: rejected by the parser but interesting
_surrogate_escape = st.sampled_from(
    ["\\ud800", "\\udfff", "\\uD800", "\\uDC00", "\\udbff"]
)

_pair_surrogate_escape = st.tuples(
    st.sampled_from(["\\ud800", "\\ud801", "\\ud83d", "\\udbff"]),
    st.sampled_from(["\\udc00", "\\udc01", "\\udfff", "\\ude00"]),
).map(lambda t: t[0] + t[1])

# raw control / NUL bytes inside strings (parser accepts these)
_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"]
)

_string_piece = st.one_of(
    _safe,
    _escapes,
    _unicode_escape,
    _surrogate_escape,
    _pair_surrogate_escape,
    _raw_control,
)

_string_body = st.lists(_string_piece, max_size=12).map("".join)

_quoted_string = _string_body.map(lambda s: '"' + s + '"')


# ---------- numbers ----------

_digits = st.text("0123456789", min_size=1, max_size=20)

_int_part = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"), st.text("0123456789", max_size=20)).map(
        lambda t: t[0] + t[1]
    ),
)

_frac_part = st.tuples(st.just("."), st.text("0123456789", min_size=1, max_size=20)).map(
    lambda t: t[0] + t[1]
)

_exp_part = st.tuples(
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text("0123456789", min_size=1, max_size=5),
).map(lambda t: t[0] + t[1] + t[2])

_sign = st.sampled_from(["", "-"])

_valid_number = st.tuples(
    _sign,
    _int_part,
    st.one_of(st.none(), _frac_part),
    st.one_of(st.none(), _exp_part),
).map(lambda t: t[0] + t[1] + (t[2] or "") + (t[3] or ""))

# extreme magnitudes / overflow
_extreme_number = st.sampled_from(
    [
        "1e309",
        "-1e309",
        "1e308",
        "1e-308",
        "1e-400",
        "-1e400",
        "1E999",
        "1e+999",
        "0e0",
        "-0",
        "0.0",
        "1.7976931348623157e308",
        "5e-324",
        "9" * 400,
        "-" + "9" * 400,
    ]
)

# malformed-ish numbers (some accepted by parser, some rejected)
_bad_number = st.sampled_from(
    [
        "01",
        "-01",
        "00",
        "1.",
        "-1.",
        "0x10",
        "0XFF",
        "0x",
        "+1",
        ".5",
        "-.5",
        "-",
        "+",
        "1e",
        "1e+",
        "1.e5",
        "1.2.3",
        "--1",
        "1-",
        "0x1p3",
    ]
)

_number = st.one_of(_valid_number, _extreme_number, _bad_number)


# ---------- literals ----------

_literal = st.sampled_from(["true", "false", "null"])

# words the parser rejects
_bad_word = st.sampled_from(["NaN", "Infinity", "-Infinity", "True", "NULL", "undefined"])


# ---------- malformed fragments ----------

_malformed_string = st.sampled_from(
    [
        '"',
        '"abc',
        '"abc\\',
        '"\\x41"',
        '"\\u12"',
        '"\\uZZZZ"',
        "'single'",
        '"unterminated',
    ]
)

_malformed_punct = st.sampled_from(
    [
        ",",
        "[,",
        "{,",
        "[1,,2]",
        '{"a":1,}',
        "[1,]",
        '{"a":1,,"b":2}',
        '{"a" 1}',
        '{"a":}',
        "{:1}",
        "{a:1}",
        "[,]",
        "{,}",
        "]",
        "}",
        "[1",
        '{"a":1',
        "[]]",
        "{}}",
    ]
)


# ---------- recursive structure ----------

def _value_strategy(depth):
    return st.one_of(
        _quoted_string,
        _number,
        _literal,
        _bad_word,
        _malformed_string,
        _malformed_punct,
        depth,
    )


def _build():
    return st.recursive(
        st.one_of(
            _quoted_string,
            _number,
            _literal,
            _bad_word,
            _malformed_string,
            _malformed_punct,
        ),
        lambda children: st.one_of(
            # arrays
            st.lists(children, max_size=6).map(lambda xs: "[" + ",".join(xs) + "]"),
            st.just("[]"),
            # objects
            st.lists(
                st.tuples(_quoted_string, children).map(lambda t: t[0] + ":" + t[1]),
                max_size=6,
            ).map(lambda ps: "{" + ",".join(ps) + "}"),
            st.just("{}"),
            # duplicate keys
            st.tuples(_quoted_string, children, children).map(
                lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[2] + "}"
            ),
        ),
        max_leaves=20,
    )


_recursive_value = _build()


# ---------- deep nesting near the 1000 limit ----------

def _wrap(depth, open_c, close_c, inner):
    return open_c * depth + inner + close_c * depth


_deep_depth = st.one_of(
    st.integers(min_value=0, max_value=5),
    st.integers(min_value=995, max_value=1000),
    st.integers(min_value=1001, max_value=1010),
    st.sampled_from([999, 1000, 1001, 1002, 500, 250]),
)

_deep_array = st.tuples(_deep_depth, _recursive_value).map(
    lambda t: _wrap(t[0], "[", "]", t[1])
)

_deep_object = st.tuples(_deep_depth, _recursive_value).map(
    lambda t: _wrap(t[0], '{"k":', "}", t[1])
)

_deep_mixed = st.tuples(
    st.integers(min_value=0, max_value=500),
    st.integers(min_value=0, max_value=500),
    _recursive_value,
).map(lambda t: "[" * t[0] + '{"a":' * t[1] + t[2] + "}" * t[1] + "]" * t[0])


# ---------- top-level extras ----------

_bom = st.just("\ufeff")
_ws = st.text(" \t\n\r", max_size=3)

_trailing = st.one_of(
    st.just(""),
    st.just("1abc"),
    st.just(" 2"),
    st.just("\x00"),
    st.just("garbage"),
    st.just("{}"),
    st.just("\x00\x00"),
)

_prefixed = st.tuples(
    st.one_of(st.just(""), _bom),
    _ws,
    st.one_of(_deep_array, _deep_object, _deep_mixed, _recursive_value),
    _ws,
    _trailing,
).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])


# ---------- improved: whitespace-aware structures & edge-case combination ----------

_ws_piece = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", "\n\t", "\r\n"])
_ws_seq = st.lists(_ws_piece, max_size=4).map("".join)

_key = st.one_of(
    _quoted_string,
    st.just('""'),
    _malformed_string,
)

# whitespace-permeated recursive structures (more realistic parser stress)
def _build_ws():
    return st.recursive(
        st.one_of(
            _quoted_string,
            _number,
            _literal,
            _bad_word,
            _malformed_string,
            _malformed_punct,
        ),
        lambda children: st.one_of(
            st.tuples(
                _ws_seq,
                st.lists(
                    st.tuples(_ws_seq, children, _ws_seq).map(
                        lambda t: t[0] + t[1] + t[2]
                    ),
                    max_size=5,
                ),
                _ws_seq,
            ).map(lambda t: "[" + t[0] + ",".join(t[1]) + t[2] + "]"),
            st.tuples(
                _ws_seq,
                st.lists(
                    st.tuples(_ws_seq, _key, _ws_seq, children, _ws_seq).map(
                        lambda t: t[0] + t[1] + t[2] + ":" + t[3] + t[4]
                    ),
                    max_size=5,
                ),
                _ws_seq,
            ).map(lambda t: "{" + t[0] + ",".join(t[1]) + t[2] + "}"),
        ),
        max_leaves=15,
    )


_ws_structured = _build_ws()


# ---------- improved: mutation-based fuzzer ----------

_valid_core = st.one_of(
    _quoted_string,
    _number,
    _literal,
    _recursive_value,
    _ws_structured,
)

_mutator = st.sampled_from(
    [
        lambda s: s + "\x00",
        lambda s: s + "garbage",
        lambda s: s[:-1] if s else s,
        lambda s: s + s[-1:] if s else s,
        lambda s: s.replace(",", ",,", 1),
        lambda s: s.replace(":", "", 1),
        lambda s: s.replace("[", "[[", 1),
        lambda s: s.replace("]", "]]", 1),
        lambda s: s.replace('"', "'", 1),
        lambda s: s.replace("{", "{[", 1),
        lambda s: s[: len(s) // 2] if s else s,
        lambda s: "\xef\xbb\xbf" + s,
        lambda s: s + " ",
        lambda s: " " + s,
        lambda s: s.replace("true", "True"),
        lambda s: s.replace("null", "NULL"),
        lambda s: s.replace("0", "00", 1),
        lambda s: s.replace("e", "E", 1),
        lambda s: s.replace("-", "--", 1),
        lambda s: s + "\n",
    ]
)

_mutated = st.tuples(_valid_core, _mutator).map(lambda t: t[1](t[0]))


# ---------- improved: token-soup fuzzer ----------

_token = st.sampled_from(
    [
        "[", "]", "{", "}", ",", ":", " ", "\t", "\n", "\r",
        "true", "false", "null", "NaN", "Infinity",
        "0", "1", "-1", "1.5", "1e10", "0x10", "+1", ".5",
        '"a"', '""', '"\\u0041"', '"\\ud800"', '"abc',
        "\\", "\x00", "\xef\xbb\xbf", "garbage",
    ]
)

_token_soup = st.lists(_token, min_size=1, max_size=25).map("".join)


# ---------- improved: structured-valid JSON with random whitespace ----------

def _build_valid_ws():
    return st.recursive(
        st.one_of(
            _quoted_string,
            _valid_number,
            _literal,
        ),
        lambda children: st.one_of(
            st.tuples(
                _ws_seq,
                st.lists(children, max_size=5),
                _ws_seq,
            ).map(
                lambda t: "["
                + t[0]
                + (t[0] + "," + t[0]).join(t[1])
                + t[2]
                + "]"
            ),
            st.tuples(
                _ws_seq,
                st.lists(
                    st.tuples(_quoted_string, children).map(
                        lambda t: t[0] + _ws_seq.example() + ":" + _ws_seq.example() + t[1]
                    ),
                    max_size=5,
                ),
                _ws_seq,
            ).map(lambda t: "{" + t[0] + ",".join(t[1]) + t[2] + "}"),
        ),
        max_leaves=12,
    )


_valid_ws_structured = _build_valid_ws()


strategy = st.one_of(
    _prefixed,
    _deep_array,
    _deep_object,
    _deep_mixed,
    _recursive_value,
    _ws_structured,
    _mutated,
    _token_soup,
    _valid_ws_structured,
)
```