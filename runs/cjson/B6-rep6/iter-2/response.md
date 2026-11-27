```python
import json
from hypothesis import strategies as st

# ---------- atomic pieces ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")
_hex4 = st.builds(lambda a, b, c, d: "".join((a, b, c, d)),
                  _hex, _hex, _hex, _hex)

# characters that are safe inside a JSON string but push boundaries
_safe_chars = (
    st.characters(blacklist_categories=("Cs",))
    .filter(lambda c: c not in '"\\' and not (0x00 <= ord(c) <= 0x1F))
)

_control_chars = st.sampled_from(
    ["\x00", "\x01", "\x07", "\x08", "\x09", "\x0a", "\x0b", "\x0c",
     "\x0d", "\x1f", "\x7f", "\x80", "\xff"]
)

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_unicode_escapes = st.one_of(
    _hex4.map(lambda h: "\\u" + h),
    # surrogate escapes (lone and paired) — lone ones are rejected by parser
    st.builds(lambda h: "\\u" + h, st.sampled_from(["d800", "dbff", "dc00", "dfff", "D800"])),
    st.tuples(_hex4, _hex4).map(lambda t: "\\u" + t[0] + "\\u" + t[1]),
)

_string_body_piece = st.one_of(
    _safe_chars,
    _control_chars,
    _escapes,
    _unicode_escapes,
)

_string_body = st.lists(_string_body_piece, min_size=0, max_size=8).map("".join)


def _make_string(body):
    return '"' + body + '"'


_string = _string_body.map(_make_string)

# lone surrogate escape (parser rejects)
_lone_surrogate_string = st.builds(
    lambda h: '"\\u' + h + '"',
    st.sampled_from(["d800", "dbff", "dc00", "dfff"]),
)

# unterminated string (near-valid malformed)
_unterminated_string = _string_body.map(lambda b: '"' + b)

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10 ** 18).map(str),
    st.integers(min_value=1, max_value=10 ** 6).map(lambda n: str(n) * 3),
)

_frac_part = st.one_of(
    st.just(""),
    st.integers(min_value=0, max_value=10 ** 9).map(lambda n: "." + str(n)),
    st.just("."),
)

_exp_part = st.one_of(
    st.just(""),
    st.builds(lambda e, s, d: "e" + s + d,
              st.sampled_from("eE"), st.sampled_from(["", "+", "-"]),
              st.integers(min_value=0, max_value=400).map(str)),
)

_number = st.builds(
    lambda sign, i, f, e: sign + i + f + e,
    st.sampled_from(["", "-"]), _int_part, _frac_part, _exp_part,
)

# extreme magnitudes / overflow
_extreme_number = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-309", "-1e-400", "1e9999",
    "0e0", "-0", "0.0", "1E+308", "123456789012345678901234567890",
    "1e0000000000000000001",
])

# malformed numbers (leading +, bare .5, leading zeros, lone -)
_malformed_number = st.sampled_from([
    "+1", ".5", "-.5", "-", "01", "007", "00", "-01", "1.", "0x10", "0X1F",
    "1e", "1e+", "1e-", "1.2.3", "--1", "1..2",
])

# ---------- literals ----------

_literal = st.sampled_from(["true", "false", "null", "NaN", "Infinity", "-Infinity"])

# ---------- recursive structure ----------

_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

_key = st.one_of(_string, _unterminated_string)

_value = st.deferred(lambda: _value_strategy)

# build a pair: key ':' value  (with possible missing colon as malformed)
_pair = st.builds(
    lambda k, colon, v: k + colon + v,
    _key,
    st.sampled_from([":", ":", ":", ""]),  # occasionally missing colon
    _value,
)

_obj = st.builds(
    lambda items: "{" + items + "}",
    st.one_of(
        st.just(""),
        st.lists(_pair, min_size=1, max_size=4).map(lambda ps: ",".join(ps)),
        # duplicate keys
        st.builds(lambda p: p + "," + p, _pair),
        # trailing comma (malformed)
        st.lists(_pair, min_size=1, max_size=3).map(lambda ps: ",".join(ps) + ","),
        st.just(","),
    ),
)

_arr = st.builds(
    lambda items: "[" + items + "]",
    st.one_of(
        st.just(""),
        st.lists(_value, min_size=1, max_size=4).map(lambda vs: ",".join(vs)),
        # double commas (malformed)
        st.lists(_value, min_size=1, max_size=3).map(lambda vs: ",".join(vs) + ","),
        st.just(","),
        st.just(",,"),
    ),
)

# depth-bounded recursive value
_value_strategy = st.recursive(
    st.one_of(_string, _number, _extreme_number, _malformed_number,
              _literal, _lone_surrogate_string, _unterminated_string),
    lambda children: st.one_of(_obj_with(children), _arr_with(children)),
    max_leaves=12,
)


def _obj_with(children):
    pair = st.builds(
        lambda k, colon, v: k + colon + v,
        _key,
        st.sampled_from([":", ":", ""]),
        children,
    )
    return st.builds(
        lambda items: "{" + items + "}",
        st.one_of(
            st.just(""),
            st.lists(pair, min_size=1, max_size=3).map(lambda ps: ",".join(ps)),
            st.builds(lambda p: p + "," + p, pair),
            st.lists(pair, min_size=1, max_size=2).map(lambda ps: ",".join(ps) + ","),
        ),
    )


def _arr_with(children):
    return st.builds(
        lambda items: "[" + items + "]",
        st.one_of(
            st.just(""),
            st.lists(children, min_size=1, max_size=3).map(lambda vs: ",".join(vs)),
            st.lists(children, min_size=1, max_size=2).map(lambda vs: ",".join(vs) + ","),
            st.just(","),
        ),
    )


# ---------- deep nesting near the 1000-level limit ----------

def _deep_array(depth):
    return "[" * depth + "]" * depth


def _deep_object(depth):
    return '{"a":' * depth + "0" + "}" * depth


_deep = st.one_of(
    st.integers(min_value=990, max_value=1010).map(_deep_array),
    st.integers(min_value=990, max_value=1010).map(_deep_object),
    st.integers(min_value=1, max_value=50).map(_deep_array),
)

# ---------- top-level assembly ----------

_bom = st.sampled_from(["", "\ufeff"])

_value_with_ws = st.builds(
    lambda lead, v, trail: lead + v + trail,
    _ws, _value_strategy, _ws,
)

# trailing content after a complete value (parser accepts)
_trailing = st.builds(
    lambda v, junk: v + junk,
    _value_strategy,
    st.sampled_from(["", "abc", " 1 2", "\x00", "}", "]", "garbage", "\nnull"]),
)

_malformed_top = st.sampled_from([
    "", " ", "\x00", "{", "[", "}", "]", ",", ":", "tru", "nul", "fals",
    '{"a"', '{"a":', '["a"', "[1,", '{"a":1,}', "[1 2]", '{"a" 1}',
    '"abc', "'abc'", "{a:1}", "[,]", "{,}", "1,", "-",
])

_top = st.one_of(
    _value_with_ws,
    _trailing,
    _deep,
    _malformed_top,
    st.builds(lambda b, v: b + v, _bom, _value_strategy),
    st.builds(lambda b, v: b + v, _bom, _deep),
)

strategy = _top
```