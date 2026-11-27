Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)

def _tuple_map(strat, sep=""):
    return st.tuples(*strat).map(lambda t: sep.join(t) if sep else "".join(t))

# ---------- strings ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")

def _u4():
    return st.tuples(_hex, _hex, _hex, _hex).map(lambda t: "".join(t))

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_unicode_escapes = st.one_of(
    _u4().map(lambda h: "\\u" + h),
    # surrogate escapes (lone and paired)
    st.one_of(
        st.just("\\ud800"),
        st.just("\\udbff"),
        st.just("\\udfff"),
        st.just("\\udc00"),
    ),
    st.tuples(
        st.sampled_from(["\\ud800", "\\ud801", "\\ud83d", "\\udbff"]),
        st.sampled_from(["\\udc00", "\\udc01", "\\udffe", "\\udfff"]),
    ).map(lambda t: t[0] + t[1]),
)

_escape = st.one_of(_simple_escapes, _unicode_escapes)

_safe_chars = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
        "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
    ),
    min_size=0,
    max_size=8,
)

# raw control / NUL bytes inside strings (parser accepts these)
_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x07", "\x08", "\x09", "\x0a", "\x0b", "\x0c", "\x0d", "\x1f"]
)

_str_piece = st.one_of(_safe_chars, _escape, _raw_control)

def _string_contents():
    return st.lists(_str_piece, max_size=5).map(lambda parts: "".join(parts))

def _string():
    return _string_contents().map(lambda s: '"' + s + '"')

# ---------- numbers ----------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)

def _int_part():
    return st.one_of(
        st.just("0"),
        st.text(alphabet="123456789", min_size=1, max_size=1).flatmap(
            lambda first: st.text(alphabet="0123456789", min_size=0, max_size=6).map(
                lambda rest: first + rest
            )
        ),
        # leading zeros (accepted by parser)
        st.tuples(st.just("0"), _digits).map(lambda t: t[0] + t[1]),
    )

def _frac_part():
    return st.one_of(
        st.tuples(st.just("."), _digits).map(lambda t: t[0] + t[1]),
        st.just("."),  # trailing dot
    )

def _exp_part():
    return st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.text(alphabet="0123456789", min_size=1, max_size=5),
    ).map(lambda t: t[0] + t[1] + t[2])

def _number():
    sign = st.sampled_from(["", "-"])
    body = st.tuples(
        _int_part(),
        st.one_of(st.nothing(), _frac_part()),
        st.one_of(st.nothing(), _exp_part()),
    ).map(lambda t: t[0] + t[1] + t[2])
    normal = st.tuples(sign, body).map(lambda t: t[0] + t[1])
    # extreme magnitudes
    extreme = st.sampled_from(
        [
            "1e309",
            "-1e309",
            "1e999999",
            "1e-999999",
            "0e0",
            "1E+308",
            "1.7976931348623157e308",
            "1.7976931348623159e308",
            "5e-324",
            "2.2250738585072014e-308",
            "0x10",
            "0xdeadBEEF",
            "0X0",
            "01",
            "-01",
            "1.",
            "-1.",
            "1.e5",
            "9007199254740993",
            "-0",
        ]
    )
    return st.one_of(normal, extreme)

# ---------- malformed number-ish tokens ----------

_malformed_numbers = st.sampled_from(
    [
        "-",
        "+1",
        ".5",
        "-.5",
        "NaN",
        "Infinity",
        "-Infinity",
        "1e",
        "1e+",
        "1e-",
        "1.2.3",
        "--1",
        "++1",
        "0x",
        "1..2",
    ]
)

# ---------- recursive values ----------

def _make_value_strategy():
    return st.deferred(lambda: _value)

_ws = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  "])

def _pair():
    return st.tuples(_string(), st.just(":"), _value).map(lambda t: t[0] + t[1] + t[2])

def _obj():
    empty = st.just("{}")
    nonempty = st.lists(_pair(), min_size=1, max_size=4).map(
        lambda pairs: "{" + ",".join(pairs) + "}"
    )
    # malformed objects
    malformed = st.sampled_from(
        [
            "{,}",
            '{"a":1,}',
            '{"a":1,,}',
            '{"a" 1}',
            '{"a":}',
            '{"a":1 "b":2}',
            '{"a":1,}',
            '{, "a":1}',
            '{"a":1}}',
        ]
    )
    return st.one_of(empty, nonempty, malformed)

def _arr():
    empty = st.just("[]")
    nonempty = st.lists(_value, min_size=1, max_size=5).map(
        lambda vals: "[" + ",".join(vals) + "]"
    )
    malformed = st.sampled_from(
        [
            "[,]",
            "[1,]",
            "[1,,2]",
            "[,1]",
            "[1 2]",
            "[]]",
            "[1",
        ]
    )
    return st.one_of(empty, nonempty, malformed)

_literal = st.sampled_from(["true", "false", "null"])

_value = st.one_of(
    _string(),
    _number(),
    _literal,
    _make_value_strategy(),  # placeholder replaced below
)

# Build recursion properly.
def _build_value():
    return st.recursive(
        st.one_of(_string(), _number(), _literal, _malformed_numbers),
        lambda children: st.one_of(
            st.lists(children, min_size=1, max_size=5).map(
                lambda vals: "[" + ",".join(vals) + "]"
            ),
            st.lists(
                st.tuples(_string(), st.just(":"), children).map(
                    lambda t: t[0] + t[1] + t[2]
                ),
                min_size=1,
                max_size=4,
            ).map(lambda pairs: "{" + ",".join(pairs) + "}"),
        ),
        max_leaves=40,
    )

_value = _build_value()

# ---------- deep nesting near the 1000 limit ----------

def _depth_strategy():
    return st.integers(min_value=990, max_value=1010)

def _deep_nesting():
    def build(d):
        return "[" * d + "]" * d

    def build_obj(d):
        return '{"a":' * d + "null" + "}" * d

    def build_mixed(d):
        # alternate array/object nesting
        out = []
        for i in range(d):
            if i % 2 == 0:
                out.append("[")
            else:
                out.append('{"a":')
        close = []
        for i in range(d - 1, -1, -1):
            if i % 2 == 0:
                close.append("]")
            else:
                close.append("}")
        return "".join(out) + "0" + "".join(close)

    return _depth_strategy().flatmap(
        lambda d: st.one_of(
            st.just(build(d)),
            st.just(build_obj(d)),
            st.just(build_mixed(d)),
        )
    )

# ---------- top-level extras ----------

_bom = st.just("\ufeff")

_trailing_junk = st.sampled_from(["", "abc", " 1 2", "\x00", "xyz", "}", "]"])

def _with_extras(v):
    return st.tuples(
        st.one_of(st.just(""), _bom),
        v,
        _trailing_junk,
    ).map(lambda t: t[0] + t[1] + t[2])

# ---------- malformed whole documents ----------

_malformed_docs = st.sampled_from(
    [
        "",
        " ",
        "\x00",
        '"unterminated',
        "'single'",
        "{a:1}",
        "{'a':1}",
        "[1,]",
        '{"a":1,}',
        "[,]",
        "[1,,2]",
        '{"a" 1}',
        '"\\x41"',
        '"\\u12"',
        '"\\ud800"',
        '"\\udfff"',
        "-",
        "+1",
        ".5",
        "NaN",
        "Infinity",
        "01",
        "1.",
        "0x10",
        '{"a":1}}',
        "[]]",
        "[1",
        '{"a":',
        "tru",
        "nul",
        "fals",
    ]
)

# ---------- final strategy ----------

# Booleans/literals were under-covered in the last run; give them extra weight
# and include them in the recursive leaf set so they appear at all depths.
_literal = st.sampled_from(["true", "false", "null"])

_boolean_heavy = st.one_of(
    st.just("true"),
    st.just("false"),
    st.just("null"),
    st.lists(
        st.sampled_from(["true", "false", "null"]),
        min_size=1,
        max_size=5,
    ).map(lambda vals: "[" + ",".join(vals) + "]"),
    st.lists(
        st.tuples(
            _string(),
            st.just(":"),
            st.sampled_from(["true", "false", "null"]),
        ).map(lambda t: t[0] + t[1] + t[2]),
        min_size=1,
        max_size=4,
    ).map(lambda pairs: "{" + ",".join(pairs) + "}"),
)

# The last run showed a huge divergence mass (162) concentrated on BOM-prefixed
# documents and on very deep but *truncated* / unbalanced nestings (deep nesting
# without matching closers). Add a strategy that emits BOM + deeply nested
# unbalanced/broken structures, since the parser clearly diverges there.
def _deep_broken():
    def build(d, kind):
        if kind == 0:
            # only openers, no closers (truncation)
            return "[" * d
        if kind == 1:
            # only closers, no openers
            return "]" * d
        if kind == 2:
            # slightly unbalanced (one missing closer)
            return "[" * d + "]" * (d - 1)
        if kind == 3:
            # object openers, truncated
            return '{"a":' * d
        if kind == 4:
            # mixed openers, truncated
            out = []
            for i in range(d):
                out.append("[" if i % 2 == 0 else '{"a":')
            return "".join(out)
        # deeply nested with a stray closer at the end
        return "[" * d + "]" * d + "]"

    return _depth_strategy().flatmap(
        lambda d: st.tuples(
            st.integers(min_value=0, max_value=5),
            st.one_of(st.just(""), _bom),
        ).map(lambda t: t[1] + build(d, t[0]))
    )

# ---------- BOM + trailing junk divergence focus ----------
# The divergence examples were all BOM-prefixed documents with trailing junk,
# e.g. b'\xef\xbb\xbftrue]'. Build a strategy that produces BOM + valid value
# + a variety of trailing junk (including stray closers, partial tokens, NULs).
_bom_trailing = st.tuples(
    _bom,
    st.one_of(
        st.sampled_from(["true", "false", "null", "{}", "[]", "1", '"s"']),
        _value,
    ),
    st.sampled_from(
        ["", "]", "}", "]", "]]", "}}", "abc", "\x00", " 1 2", "xyz",
         "]", "}", "tru", "nul", "fals", "1.", "0x", "-", "\n", "\t"]
    ),
).map(lambda t: t[0] + t[1] + t[2])

strategy = st.one_of(
    _with_extras(_value),
    _with_extras(_boolean_heavy),
    _with_extras(st.sampled_from(["true", "false", "null"])),
    _deep_nesting(),
    _deep_broken(),
    _bom_trailing,
    _malformed_docs,
    st.just("\ufeff{}"),
    st.just("\ufeff[]"),
    st.just("\ufeff1"),
    st.just("\ufefftrue"),
    st.just("\ufefffalse"),
    st.just("\ufeffnull"),
)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 141,
    "reject": 209
  },
  "acceptance_rate": 0.403,
  "max_nesting_depth": 1009,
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
  "novelty": 14,
  "divergences": 129,
  "divergence_examples": [
    "b'\\xef\\xbb\\xbftrue'",
    "b'\\xef\\xbb\\xbf[]'",
    "b'\\xef\\xbb\\xbffalse}'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.