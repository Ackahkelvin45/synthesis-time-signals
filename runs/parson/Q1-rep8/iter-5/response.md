```python
from hypothesis import strategies as st
import json

# ---------- building blocks ----------

# Safe single characters for JSON strings (no raw NUL, no unescaped control chars).
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # no lone surrogates as raw code points
    blacklist_characters="\x00",
).filter(lambda c: c != "\\" and c != '"' and ord(c) >= 0x20)

# Escape sequences.
_hex = st.sampled_from("0123456789abcdefABCDEF")
_u_escape = st.tuples(st.just("u"), _hex, _hex, _hex, _hex).map("".join)
_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_esc = st.one_of(_simple_escapes, _u_escape.map(lambda s: "\\" + s))

# Interesting unicode escapes: NUL, control, surrogates, high planes, max.
_interesting_u = st.sampled_from([
    "\\u0000", "\\u0001", "\\u001f", "\\u0020", "\\u007f",
    "\\u0080", "\\u00ff", "\\u07ff", "\\u0800", "\\uffff",
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD834\\uDD1E",  # surrogate pair
    "\\uFFFF", "\\uFFFE",
])

_string_body = st.one_of(
    _safe_chars.map(str),
    _esc,
    _interesting_u,
)

# A proper JSON string literal.
_string = st.one_of(
    st.just('""'),
    st.lists(_string_body, min_size=0, max_size=8).map(lambda parts: '"' + "".join(parts) + '"'),
    st.lists(_string_body, min_size=1, max_size=3).map(lambda p: '"' + "".join(p) + '"'),
)

# Object keys: strings, sometimes duplicated deliberately.
_key = st.one_of(
    st.just('"k"'),
    st.just('"a"'),
    st.just('""'),
    _string,
)

# ---------- numbers ----------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_nonzero = st.text(alphabet="123456789", min_size=1, max_size=1)

_int_part = st.one_of(
    st.just("0"),
    st.tuples(_nonzero, st.text(alphabet="0123456789", min_size=0, max_size=8)).map("".join),
)

_frac = st.tuples(st.just("."), _digits).map("".join)

_exp = st.tuples(
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=4),
).map("".join)

_sign = st.sampled_from(["", "-"])

_number = st.one_of(
    # normal numbers
    st.tuples(_sign, _int_part, st.one_of(st.just(""), _frac), st.one_of(st.just(""), _exp)).map("".join),
    # extreme magnitudes / overflow
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1.7976931348623157e308",
        "1e-400", "-1e-400", "0e0", "0.0", "-0", "-0.0",
        "1E999", "123456789012345678901234567890",
        "1e+308", "1E-308", "2.2250738585072014e-308",
        "9" * 30, "-" + "9" * 30,
        "1.0e999999",
    ]),
    # lenient-but-weird (parser may accept)
    st.sampled_from(["-", "-.", "+1", ".5", "1.", "01", "-01", "+.5", "-.5"]),
)

# ---------- recursive JSON values ----------

# Leaf values.
_leaf = st.one_of(
    _string,
    _number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

# Malformed fragments used to build near-valid-but-broken inputs.
_malformed_leaf = st.one_of(
    st.just('"unterminated'),
    st.just('"bad\\q"'),
    st.just('"bad\\u12"'),
    st.just("tru"),
    st.just("fals"),
    st.just("nul"),
    st.just(""),
)

def _make_obj(pairs):
    return "{" + ",".join(pairs) + "}"

def _make_arr(items):
    return "[" + ",".join(items) + "]"

# Recursive strategy: leaves + objects/arrays.
_value = st.recursive(
    _leaf,
    lambda children: st.one_of(
        # object: list of "key:value" strings
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=0,
            max_size=3,
        ).map(_make_obj),
        # array
        st.lists(children, min_size=0, max_size=3).map(_make_arr),
        # malformed object variants
        st.lists(
            st.tuples(_key, children).map(lambda t: t[0] + t[1]),  # missing colon
            min_size=1,
            max_size=3,
        ).map(_make_obj),
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=2,
            max_size=3,
        ).map(lambda ps: "{" + ",".join(ps) + ",}"),  # trailing comma
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=1,
            max_size=2,
        ).map(lambda ps: "{" + ",,".join(ps) + "}"),  # double comma
    ),
    max_leaves=6,
)

# ---------- deep nesting near the 2048 cap ----------

def _deep_nesting():
    # Build nested arrays/objects at depths near 2048.
    depth = st.integers(min_value=1, max_value=2050)
    kind = st.sampled_from(["arr", "obj", "mixed"])
    inner = st.one_of(_leaf, st.just("0"), st.just('""'))

    def build(d, k, core):
        if k == "arr":
            return "[" * d + core + "]" * d
        elif k == "obj":
            return '{"a":' * d + core + "}" * d
        else:
            # alternate
            prefix = ""
            suffix = ""
            for i in range(d):
                if i % 2 == 0:
                    prefix += "["
                    suffix = "]" + suffix
                else:
                    prefix += '{"a":'
                    suffix = "}" + suffix
            return prefix + core + suffix

    return st.tuples(depth, kind, inner).map(lambda t: build(t[0], t[1], t[2]))

_deep = _deep_nesting()

# ---------- top-level combination ----------

# Trailing content after a complete value (accepted by parser).
_trailing = st.one_of(
    st.just(""),
    st.just("abc"),
    st.just(" garbage"),
    st.just("xyz"),
    st.just("\n\n"),
    st.just("{}"),
    st.just("[]"),
    st.just("/*c*/"),
    st.just("//c"),
)

# Whitespace wrapper.
_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

# Near-cap nesting bias: concentrate depth mass near the 2048 cap so that
# the parser's recursion/depth handling is exercised (cap_distance_mass was low).
def _near_cap_depth():
    return st.one_of(
        st.integers(min_value=2040, max_value=2050),
        st.integers(min_value=2030, max_value=2050),
        st.integers(min_value=1024, max_value=2050),
        st.integers(min_value=1, max_value=2050),
    )

def _deep_nesting_biased():
    depth = _near_cap_depth()
    kind = st.sampled_from(["arr", "obj", "mixed"])
    inner = st.one_of(_leaf, st.just("0"), st.just('""'))

    def build(d, k, core):
        if k == "arr":
            return "[" * d + core + "]" * d
        elif k == "obj":
            return '{"a":' * d + core + "}" * d
        else:
            prefix = ""
            suffix = ""
            for i in range(d):
                if i % 2 == 0:
                    prefix += "["
                    suffix = "]" + suffix
                else:
                    prefix += '{"a":'
                    suffix = "}" + suffix
            return prefix + core + suffix

    return st.tuples(depth, kind, inner).map(lambda t: build(t[0], t[1], t[2]))

_deep_biased = _deep_nesting_biased()

# Divergence-focused values: the parser disagreed on these, so weight them
# more heavily to increase novelty/divergence discovery.
_divergent = st.sampled_from([
    '"\\uD800"',
    '"\\uDC00"',
    '"\\uDFFF"',
    '"\\uDBFF"',
    '{"k":0,"k":1}',
    '{"a":1,"a":2}',
    '{"":1,"":2}',
    "-",
    "-.",
    "01",
    "-01",
    "+1",
    ".5",
    "1.",
])

# IMPROVEMENT: trailing-content-after-container divergence focus.
# The run showed divergences around `[]{}` — i.e. a complete container value
# followed immediately by another token. Bias toward these adjacency cases.
_adjacent_containers = st.sampled_from([
    "[]{}", "{}{}", "[][]", "{}[]", "[][{}]", "{}[{}]",
    "[] {}", "{} []", "[[]][]", "{[{}]}",
    '[]"x"', '{}"x"', '[]0', '{}0', '[]null', '{}true',
    '[]{}', '[][]', '{}{}', '[]{}[]',
])

# IMPROVEMENT: duplicate-key objects are the dominant divergence source
# (all three divergence examples were duplicate-key objects). Build them
# generatively with varied key spellings and value types, including nested
# and mixed duplicate keys, rather than a small fixed set.
_dup_key = st.one_of(
    st.just('"k"'),
    st.just('"a"'),
    st.just('""'),
    st.just('"K"'),
    _string,
)

_dup_value = st.one_of(
    _leaf,
    st.just("{}"),
    st.just("[]"),
    st.just('{"a":1}'),
    st.just("[1,2]"),
)

def _make_dup_obj(t):
    k1, v1, k2, v2 = t
    return "{" + k1 + ":" + v1 + "," + k2 + ":" + v2 + "}"

_dup_objects = st.one_of(
    # same key repeated with distinct value types
    st.tuples(_dup_key, _dup_value, _dup_key, _dup_value).map(_make_dup_obj),
    # same key guaranteed identical (k,k) with varied values
    st.tuples(
        st.just('"k"'), _dup_value, st.just('"k"'), _dup_value
    ).map(_make_dup_obj),
    # triple duplicate key
    st.tuples(_dup_key, _dup_value, _dup_value).map(
        lambda t: "{" + t[0] + ":" + t[1] + "," + t[0] + ":" + t[2] + ","
        + t[0] + ":" + t[1] + "}"
    ),
)

_top = st.one_of(
    # well-formed-ish values
    st.tuples(_ws, _value, _ws, _trailing).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    # deep nesting
    st.tuples(_ws, _deep, _ws).map(lambda t: t[0] + t[1] + t[2]),
    # deep nesting biased near the cap
    st.tuples(_ws, _deep_biased, _ws).map(lambda t: t[0] + t[1] + t[2]),
    # empty containers explicitly
    st.sampled_from(["{}", "[]", " {}", "[] ", "{}[]", "[]{}", "{ }", "[ ]"]),
    # malformed-only leaves
    st.tuples(_ws, _malformed_leaf, _ws).map(lambda t: t[0] + t[1] + t[2]),
    # duplicate keys (generative, upweighted — dominant divergence source)
    _dup_objects,
    st.sampled_from([
        '{"k":0,"k":1}',
        '{"a":1,"a":2,"b":3}',
        '{"":1,"":2}',
        '{"k":{},"k":[]}',
    ]),
    # extreme numbers
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1e-400", "0", "-0",
        "1E999", "-1.", "+1", ".5", "01", "-",
    ]),
    # surrogate escapes
    st.sampled_from([
        '"\\uD800"', '"\\uDC00"', '"\\uD834\\uDD1E"',
        '"\\u0000"', '"\\u001f"', '"a\\u0000b"',
    ]),
    # divergence-focused values (upweighted)
    _divergent,
    # IMPROVEMENT: container-adjacency divergences (e.g. `[]{}`) upweighted
    _adjacent_containers,
    # IMPROVEMENT: whitespace-wrapped adjacent containers (e.g. `\t{}\r\nxyz`)
    # — the run showed divergences with leading/trailing whitespace + trailing
    # text around adjacent containers. Combine adjacency with ws and trailing.
    st.tuples(_ws, _adjacent_containers, _ws, _trailing).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    ),
)

strategy = _top
```