```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------
def _j(*parts):
    return "".join(parts)

# ---------- strings ----------
# Safe ASCII characters allowed unescaped in JSON strings (grammar SAFECODEPOINT)
_safe_ascii = st.characters(
    whitelist_categories=("Lu", "Ll", "Lt", "Lm", "Lo", "Nd", "Nl", "No",
                          "Pc", "Pd", "Ps", "Pe", "Pi", "Pf", "Po", "Sm", "Sc", "Sk", "So"),
    whitelist_characters="",
    min_codepoint=0x20,
    max_codepoint=0x7E,
)

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

_escape = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    _j("\\u", _hex4),  # may include lone surrogates -> parser rejects, good edge case
)

# Raw control / NUL bytes (parser accepts them inside strings)
_raw_control = st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"])

_string_char = st.one_of(_safe_ascii, _escape, _raw_control)

def _make_string_body():
    return st.text(_string_char, max_size=20)

# A well-formed (per parser) quoted string
_quoted_string = _make_string_body().map(lambda s: '"' + s + '"')

# Malformed strings: unterminated, bad escapes, single quotes
_unterminated_string = _make_string_body().map(lambda s: '"' + s)
_bad_escape_string = _make_string_body().map(lambda s: '"' + s + "\\q\"")
_single_quoted = _make_string_body().map(lambda s: "'" + s + "'")

# ---------- numbers ----------
_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda a, b: a + b,
              st.text(alphabet="123456789", min_size=1, max_size=1),
              st.text(alphabet="0123456789", max_size=6)),
)

_frac = st.builds(lambda d: "." + d, _digits)
_exp = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    _digits,
)

_normal_number = st.builds(
    lambda sign, ip, fr, ex: sign + ip + fr + ex,
    st.sampled_from(["", "-"]),
    _int_part,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp),
)

# Extreme magnitudes / overflow
_extreme_number = st.sampled_from([
    "1e309", "-1e309", "1e999999", "-1e999999",
    "1e-999999", "0e0", "0.0e0",
    "1e+308", "1e308", "-1e308",
    "123456789012345678901234567890",
    "-123456789012345678901234567890",
    "1.7976931348623157e308",
    "5e-324",
])

# Malformed numbers (parser accepts some, rejects others)
_malformed_number = st.sampled_from([
    "01", "007", "1.", "0x10", "0xDEADBEEF",
    "-", "+1", ".5", "-.5", "NaN", "Infinity", "-Infinity",
    "1e", "1e+", "1.e5", "--1", "1..2",
])

_number = st.one_of(_normal_number, _extreme_number, _malformed_number)

# ---------- literals ----------
_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive value ----------
def _value_strategy():
    return st.recursive(
        st.one_of(_quoted_string, _number, _literal,
                  _unterminated_string, _bad_escape_string, _single_quoted),
        lambda children: st.one_of(
            # arrays
            st.builds(lambda elems: "[" + ",".join(elems) + "]", st.lists(children, max_size=5)),
            st.just("[]"),
            # malformed arrays
            st.builds(lambda elems: "[" + ",".join(elems) + ",]", st.lists(children, min_size=1, max_size=3)),
            st.builds(lambda elems: "[" + "".join(elems) + "]", st.lists(children, min_size=2, max_size=3)),
            # objects
            st.builds(
                lambda pairs: "{" + ",".join(pairs) + "}",
                st.lists(
                    st.builds(lambda k, v: k + ":" + v, _quoted_string, children),
                    max_size=5,
                ),
            ),
            st.builds(
                lambda pairs: "{" + ",".join(pairs) + "}",
                st.lists(
                    st.builds(lambda k, v: k + ":" + v, _quoted_string, children),
                    min_size=1, max_size=3,
                ),
            ).map(lambda s: s),  # keep type
            st.just("{}"),
            # malformed objects: trailing comma, missing colon, unquoted key
            st.builds(
                lambda pairs: "{" + ",".join(pairs) + ",}",
                st.lists(
                    st.builds(lambda k, v: k + ":" + v, _quoted_string, children),
                    min_size=1, max_size=3,
                ),
            ),
            st.builds(
                lambda k, v: "{" + k + v + "}",
                _quoted_string, children,
            ),
            st.builds(
                lambda k, v: "{" + k + ":" + v + "}",
                _make_string_body(), children,
            ),
        ),
        max_leaves=20,
    )

_value = _value_strategy()

# ---------- deep nesting near the 1000 limit ----------
_deep_array = st.integers(min_value=0, max_value=1100).map(
    lambda n: "[" * n + "]" * n
)
_deep_object = st.integers(min_value=0, max_value=1100).map(
    lambda n: '{"a":' * n + "0" + "}" * n
)

# ---------- top-level wrappers / extras ----------
_bom = st.just("\ufeff")

_whitespace = st.text(alphabet=" \t\n\r", max_size=4)

def _wrap(v):
    return v

_top = st.one_of(
    _value,
    _deep_array,
    _deep_object,
    # BOM prefix
    st.builds(lambda b, v: b + v, _bom, _value),
    # trailing content after a complete value (accepted)
    st.builds(lambda v, t: v + t, _value, st.sampled_from(["abc", " 1 2", "\x00", " junk"])),
    # whitespace around
    st.builds(lambda a, v, b: a + v + b, _whitespace, _value, _whitespace),
    # empty input (rejected)
    st.just(""),
)

strategy = _top
```