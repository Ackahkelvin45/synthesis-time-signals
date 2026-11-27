Here is the current Hypothesis strategy:

```python
import json

from hypothesis import strategies as st


# ---------- leaf pieces ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")

_unicode_escape = st.builds(
    lambda a, b, c, d: "\\u" + a + b + c + d,
    _hex, _hex, _hex, _hex,
)

_simple_escape = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

# lone surrogates (rejected by parser) and paired surrogates (valid)
_lone_surrogate = st.sampled_from(
    ["\\ud800", "\\udbff", "\\udc00", "\\udfff", "\\uD83D", "\\uDE00"]
)

# safe code points: anything except " \\ and control chars
_safe_char = st.characters(
    min_codepoint=0x20,
    max_codepoint=0x10FFFF,
    blacklist_categories=("Cs",),
    blacklist_characters='"\\',
)

# raw control bytes / NUL (accepted by parser, forbidden by grammar)
_raw_control = st.characters(
    min_codepoint=0x00,
    max_codepoint=0x1F,
)

_string_body = st.one_of(
    st.text(_safe_char, max_size=8),
    st.text(st.one_of(_safe_char, _raw_control), max_size=8),
    _simple_escape,
    _unicode_escape,
    _lone_surrogate,
    st.lists(
        st.one_of(_simple_escape, _unicode_escape, st.text(_safe_char, max_size=3)),
        min_size=0,
        max_size=4,
    ).map("".join),
)

_json_string = st.builds(
    lambda body: '"' + body + '"',
    _string_body,
)


# ---------- numbers ----------

_digits = st.text(st.sampled_from("0123456789"), min_size=1, max_size=6)

_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda d, rest: d + rest, st.sampled_from("123456789"), _digits),
    # leading zeros (parser accepts, grammar forbids)
    st.builds(lambda z, rest: z + rest, st.just("0"), _digits),
)

_frac_part = st.one_of(
    st.builds(lambda d: "." + d, _digits),
    st.just("."),  # trailing dot accepted by parser
)

_exp_part = st.one_of(
    st.builds(
        lambda e, sign, d: e + sign + d,
        st.sampled_from("eE"),
        st.sampled_from(["", "+", "-"]),
        _digits,
    ),
    st.sampled_from(["e309", "E309", "e-309", "e9999", "E+400"]),
)

_number = st.builds(
    lambda sign, ip, frac, exp: sign + ip + frac + exp,
    st.one_of(st.just(""), st.just("-")),
    _int_part,
    st.one_of(st.just(""), _frac_part),
    st.one_of(st.just(""), _exp_part),
)

_hex_number = st.builds(
    lambda sign, digits: sign + "0x" + digits,
    st.one_of(st.just(""), st.just("-")),
    st.text(st.sampled_from("0123456789abcdefABCDEF"), min_size=1, max_size=6),
)


# ---------- malformed leaves ----------

_bad_number = st.sampled_from(
    ["-", "+1", ".5", "-.5", "1.", "01", "007", "0x", "0xG", "--1", "1e", "1e+"]
)

_bad_string = st.one_of(
    st.just('"unterminated'),
    st.just("'single'"),
    st.just('"bad\\escape"'),
    st.just('"\\x41"'),
)


# ---------- recursive values ----------

_leaf = st.one_of(
    _json_string,
    _number,
    _hex_number,
    st.sampled_from(["true", "false", "null"]),
    _bad_number,
    _bad_string,
    st.just("NaN"),
    st.just("Infinity"),
    st.just("-Infinity"),
)

_value = st.recursive(
    _leaf,
    lambda children: st.one_of(
        st.builds(
            lambda items: "[" + ",".join(items) + "]",
            st.lists(children, max_size=4),
        ),
        st.builds(
            lambda pairs: "{" + ",".join(pairs) + "}",
            st.lists(
                st.builds(
                    lambda k, v: k + ":" + v,
                    _json_string,
                    children,
                ),
                max_size=4,
            ),
        ),
    ),
    max_leaves=12,
)


# ---------- depth-targeted nesting near the 1000-level limit ----------

def _nest(depth, inner):
    # alternate array and object wrappers to exercise both productions
    parts = []
    for i in range(depth):
        if i % 2 == 0:
            parts.append("[")
        else:
            parts.append('{"k":')
    closers = []
    for i in reversed(range(depth)):
        if i % 2 == 0:
            closers.append("]")
        else:
            closers.append("}")
    return "".join(parts) + inner + "".join(closers)


_deep = st.builds(
    _nest,
    st.one_of(
        st.integers(min_value=990, max_value=1000),
        st.integers(min_value=1001, max_value=1010),
        st.integers(min_value=0, max_value=50),
    ),
    st.one_of(st.just("0"), st.just('"x"'), st.just("{}"), st.just("[]")),
)


# ---------- top-level assembly ----------

_ws = st.text(st.sampled_from(" \t\n\r"), max_size=3)

_trailing = st.one_of(
    st.just(""),
    st.just("abc"),
    st.just(" \x00"),
    st.just(" 1 2"),
    st.just("\x00"),
    st.text(max_size=5),
)

_bom = st.one_of(st.just(""), st.just("\ufeff"))

_json_document = st.builds(
    lambda bom, lead, value, trail: bom + lead + value + trail,
    _bom,
    _ws,
    _value,
    _trailing,
)

_malformed_document = st.sampled_from(
    [
        "",
        "{",
        "[",
        "[,]",
        "[1,]",
        '{"a":1,}',
        '{"a" 1}',
        '{"a":}',
        "{,}",
        "{:1}",
        "[1 2]",
        '{"a":1 "b":2}',
        '"',
        "]",
        "}",
        ",",
        ":",
    ]
)

# Plain top-level literals so the true/false/null productions get exercised.
_literal_document = st.builds(
    lambda lead, lit, trail: lead + lit + trail,
    _ws,
    st.sampled_from(["true", "false", "null"]),
    st.one_of(st.just(""), _trailing),
)

strategy = st.one_of(
    _json_document,
    _malformed_document,
    _deep,
    _literal_document,
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 173,
    "reject": 177
  },
  "acceptance_rate": 0.494,
  "max_nesting_depth": 1010,
  "productions_accepted": [
    "NUMBER",
    "STRING",
    "arr",
    "false",
    "json",
    "null",
    "obj",
    "pair",
    "true",
    "value"
  ],
  "productions_gap": [],
  "cap_distance_mass": 0.0,
  "novelty": 20,
  "divergences": 104,
  "divergence_examples": [
    "b'false\\x00'",
    "b'\\rnull\\x00'",
    "b'\\t \\rfalse\\x0f'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.