```python
from hypothesis import strategies as st
import json

# ---------- building blocks ----------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\x00",
).filter(lambda c: c != "\\" and c != '"' and ord(c) >= 0x20)

_hex = st.sampled_from("0123456789abcdefABCDEF")
_u_escape = st.tuples(st.just("u"), _hex, _hex, _hex, _hex).map("".join)
_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_esc = st.one_of(_simple_escapes, _u_escape.map(lambda s: "\\" + s))

_interesting_u = st.sampled_from([
    "\\u0000", "\\u0001", "\\u001f", "\\u0020", "\\u007f",
    "\\u0080", "\\u00ff", "\\u07ff", "\\u0800", "\\uffff",
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD834\\uDD1E",
    "\\uFFFF", "\\uFFFE",
])

_string_body = st.one_of(
    _safe_chars.map(str),
    _esc,
    _interesting_u,
)

_string = st.one_of(
    st.just('""'),
    st.lists(_string_body, min_size=0, max_size=8).map(lambda parts: '"' + "".join(parts) + '"'),
    st.lists(_string_body, min_size=1, max_size=3).map(lambda p: '"' + "".join(p) + '"'),
)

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
    st.tuples(_sign, _int_part, st.one_of(st.just(""), _frac), st.one_of(st.just(""), _exp)).map("".join),
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1.7976931348623157e308",
        "1e-400", "-1e-400", "0e0", "0.0", "-0", "-0.0",
        "1E999", "123456789012345678901234567890",
        "1e+308", "1E-308", "2.2250738585072014e-308",
        "9" * 30, "-" + "9" * 30,
        "1.0e999999",
    ]),
    st.sampled_from(["-", "-.", "+1", ".5", "1.", "01", "-01", "+.5", "-.5"]),
)

# ---------- recursive JSON values ----------

_leaf = st.one_of(
    _string,
    _number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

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

_value = st.recursive(
    _leaf,
    lambda children: st.one_of(
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=0,
            max_size=3,
        ).map(_make_obj),
        st.lists(children, min_size=0, max_size=3).map(_make_arr),
        st.lists(
            st.tuples(_key, children).map(lambda t: t[0] + t[1]),
            min_size=1,
            max_size=3,
        ).map(_make_obj),
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=2,
            max_size=3,
        ).map(lambda ps: "{" + ",".join(ps) + ",}"),
        st.lists(
            st.tuples(_key, st.just(":"), children).map(lambda t: t[0] + t[1] + t[2]),
            min_size=1,
            max_size=2,
        ).map(lambda ps: "{" + ",,".join(ps) + "}"),
    ),
    max_leaves=6,
)

# ---------- deep nesting near the 2048 cap ----------

def _deep_nesting():
    depth = st.integers(min_value=1, max_value=2050)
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

_deep = _deep_nesting()

# ---------- top-level combination ----------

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

_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

_top = st.one_of(
    st.tuples(_ws, _value, _ws, _trailing).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(_ws, _deep, _ws).map(lambda t: t[0] + t[1] + t[2]),
    st.sampled_from(["{}", "[]", " {}", "[] ", "{}[]", "[]{}", "{ }", "[ ]"]),
    st.tuples(_ws, _malformed_leaf, _ws).map(lambda t: t[0] + t[1] + t[2]),
    st.sampled_from([
        '{"k":0,"k":1}',
        '{"a":1,"a":2,"b":3}',
        '{"":1,"":2}',
        '{"k":{},"k":[]}',
    ]),
    st.sampled_from([
        "1e309", "-1e309", "1e308", "1e-400", "0", "-0",
        "1E999", "-1.", "+1", ".5", "01", "-",
    ]),
    st.sampled_from([
        '"\\uD800"', '"\\uDC00"', '"\\uD834\\uDD1E"',
        '"\\u0000"', '"\\u001f"', '"a\\u0000b"',
    ]),
)

# ---------- richer documents ----------

_rich_scalar = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(2**63), max_value=2**63),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=12),
)

_rich_value = st.recursive(
    _rich_scalar,
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=4),
        st.dictionaries(
            st.text(max_size=8),
            children,
            min_size=0,
            max_size=4,
        ),
    ),
    max_leaves=8,
)

_rich_doc = _rich_value.map(json.dumps)

_rich_doc2 = st.one_of(
    _rich_doc,
    _rich_value.map(lambda v: json.dumps(v, indent=2)),
    st.tuples(_rich_value, _rich_value).map(lambda t: json.dumps(t[0]) + "\n" + json.dumps(t[1])),
)

# ---------- documents targeting serialize/deep_copy/equals/validate ----------

_serialize_string = st.one_of(
    st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="\x00",
        ),
        min_size=0,
        max_size=20,
    ),
    st.sampled_from([
        "\x00\x01\x1f\x7f",
        'quote"back\\slash',
        "\u0080\u07ff\u0800\uffff",
        "tab\tnl\ncr\r",
        "\u0000",
        "a\\b\"c",
    ]),
)

_ser_value = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(min_value=-(2**63), max_value=2**63),
        st.floats(allow_nan=False, allow_infinity=False),
        _serialize_string,
    ),
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=5),
        st.dictionaries(_serialize_string, children, min_size=0, max_size=5),
    ),
    max_leaves=10,
)

_ser_doc = _ser_value.map(json.dumps)

_equals_pair = st.tuples(_ser_value, _ser_value).map(
    lambda t: json.dumps(t[0]) + "\n" + json.dumps(t[1])
)

_equals_same = _ser_value.map(lambda v: json.dumps(v) + "\n" + json.dumps(v))

_validate_doc = st.one_of(
    _ser_doc,
    _ser_value.map(lambda v: json.dumps(v, indent=2, sort_keys=True)),
    st.tuples(_ser_value, _ser_value).map(
        lambda t: json.dumps({"a": t[0], "b": t[1], "a2": t[0]})
    ),
)

# ---------- direct API-driving documents ----------
# The least-covered functions (serialize_string, serialize_to_buffer_r,
# deep_copy, equals, validate) are exercised by feeding a *parsed* value into
# the API. That requires a single well-formed document. Emit compact, valid
# JSON with heavy string-escaping and structural variety so those code paths
# actually run. Also include a trailing-newline variant that some harnesses
# split into (parse, then serialize) pairs.

_api_scalar = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(2**63), max_value=2**63),
    st.floats(allow_nan=False, allow_infinity=False),
    _serialize_string,
)

_api_value = st.recursive(
    _api_scalar,
    lambda children: st.one_of(
        st.lists(children, min_size=0, max_size=6),
        st.dictionaries(_serialize_string, children, min_size=0, max_size=6),
    ),
    max_leaves=12,
)

# Single compact valid document (drives parse -> serialize/deep_copy/equals/validate).
_api_doc = _api_value.map(json.dumps)

# Same value twice: guarantees json_value_equals hits the "equal" branch,
# and deep_copy sees two structurally-identical trees.
_api_pair_same = _api_value.map(lambda v: json.dumps(v) + "\n" + json.dumps(v))

# Two near-equal docs: identical shape, one leaf perturbed, to hit the
# "different" branch of json_value_equals.
def _perturb(v):
    # Return a shallowly-different copy of a JSON-able value.
    if isinstance(v, dict):
        d = dict(v)
        d["__x__"] = 1
        return d
    if isinstance(v, list):
        return v + [0]
    return [v, v]

_api_pair_diff = _api_value.map(
    lambda v: json.dumps(v) + "\n" + json.dumps(_perturb(v))
)

# Indented variants exercise whitespace handling in parse + serialize.
_api_doc_indent = _api_value.map(lambda v: json.dumps(v, indent=2))

# Documents with keys that force string-escape emission during serialize.
_escape_key_doc = st.dictionaries(
    _serialize_string,
    _api_value,
    min_size=1,
    max_size=4,
).map(json.dumps)

# ---------- NEW: string-heavy documents that force serialize_string ----------
# json_serialize_string is at 0% branch coverage. It is reached only when a
# parsed string contains characters that must be escaped on output. Build
# documents whose strings are dense with control chars, quotes, backslashes,
# and non-ASCII, so every escape-emitting branch in serialize_string fires.
# We embed these directly as raw JSON literals (with proper escaping) so the
# parser produces the intended in-memory string, then serialization re-escapes.

_tricky_raw = st.sampled_from([
    "a\"b",
    "a\\b",
    "a/b",
    "\x00",
    "\x01\x02\x03",
    "\x1f",
    "\x7f",
    "\u0080",
    "\u00ff",
    "\u07ff",
    "\u0800",
    "\uffff",
    "\b\f\n\r\t",
    "line1\nline2",
    "tab\there",
    "quote\"quote",
    "back\\slash",
    "mixed\"\\\n\x01\u00e9",
    "\u00e9\u00e8\u00ea",
    "\U0001F600",
    "",
    " ",
])

def _json_escape(s):
    # Minimal correct JSON string encoder for embedding in a valid document.
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\b":
            out.append("\\b")
        elif ch == "\f":
            out.append("\\f")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif o < 0x20:
            out.append("\\u%04x" % o)
        elif o > 0xFFFF:
            # surrogate pair
            o -= 0x10000
            hi = 0xD800 + (o >> 10)
            lo = 0xDC00 + (o & 0x3FF)
            out.append("\\u%04x\\u%04x" % (hi, lo))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)

# A document that is a single string literal containing tricky characters.
_string_heavy_doc = _tricky_raw.map(_json_escape)

# A document that is a list of tricky strings (drives serialize_string in a loop).
_string_list_doc = st.lists(_tricky_raw, min_size=1, max_size=8).map(
    lambda xs: "[" + ",".join(_json_escape(x) for x in xs) + "]"
)

# A document that is an object whose keys AND values are tricky strings.
_string_obj_doc = st.lists(
    st.tuples(_tricky_raw, _tricky_raw), min_size=1, max_size=6
).map(
    lambda ps: "{" + ",".join(_json_escape(k) + ":" + _json_escape(v) for k, v in ps) + "}"
)

# Nested combination: object of lists of tricky strings.
_string_nested_doc = st.lists(
    st.tuples(_tricky_raw, st.lists(_tricky_raw, min_size=1, max_size=4)),
    min_size=1,
    max_size=4,
).map(
    lambda ps: "{" + ",".join(
        _json_escape(k) + ":[" + ",".join(_json_escape(v) for v in vs) + "]"
        for k, vs in ps
    ) + "}"
)

# Same string twice for equals/deep_copy on strings.
_string_pair_same = _tricky_raw.map(lambda s: _json_escape(s) + "\n" + _json_escape(s))

# Round-trip doubles: parse then serialize the same doc twice (some harnesses
# read two documents from stdin to drive equals/deep_copy).
_string_doc_pair = st.tuples(_tricky_raw, _tricky_raw).map(
    lambda t: _json_escape(t[0]) + "\n" + _json_escape(t[1])
)

strategy = st.one_of(
    _top,
    _rich_doc,
    _rich_doc2,
    _ser_doc,
    _equals_pair,
    _equals_same,
    _validate_doc,
    # Weight the API-driving documents more heavily since the least-covered
    # functions all live behind a successful parse.
    _api_doc,
    _api_doc,
    _api_pair_same,
    _api_pair_diff,
    _api_doc_indent,
    _escape_key_doc,
    # Heavily weight string-escape documents: json_serialize_string and
    # json_serialize_to_buffer_r are at 0% branch coverage and only fire when
    # output strings need escaping.
    _string_heavy_doc,
    _string_heavy_doc,
    _string_list_doc,
    _string_list_doc,
    _string_obj_doc,
    _string_obj_doc,
    _string_nested_doc,
    _string_pair_same,
    _string_doc_pair,
)
```