```python
import json
from hypothesis import strategies as st


# ---------- primitive building blocks ----------

_hex = "0123456789abcdefABCDEF"

_escape_simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])

_hex4 = st.lists(st.sampled_from(_hex), min_size=4, max_size=4).map("".join)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)

# lone surrogates (rejected by parser, but interesting); plus valid pairs
_surrogate_escape = st.sampled_from(["\\ud800", "\\udfff", "\\udc00", "\\ud83d\\ude00", "\\uD800", "\\uDFFF"])

_escape = st.one_of(_escape_simple, _unicode_escape, _surrogate_escape)

# raw chars allowed inside a string: printable, plus deliberately control/NUL
_safe_char = st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(
    lambda c: c not in '"\\'
)
_raw_control = st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"])
_unicode_char = st.characters(min_codepoint=0xA0, max_codepoint=0x2FFF)

_string_piece = st.one_of(_escape, _safe_char, _raw_control, _unicode_char)

_string_body = st.lists(_string_piece, max_size=12).map("".join)

_json_string = _string_body.map(lambda s: '"' + s + '"')


# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**30).map(str),
    # leading zero deviation
    st.integers(min_value=0, max_value=10**6).map(lambda n: "0" + str(n)),
)

_frac_part = st.one_of(
    st.integers(min_value=0, max_value=10**12).map(lambda n: "." + str(n)),
    st.just("."),  # trailing dot deviation
)

_exp_part = st.one_of(
    st.builds(
        lambda e, s, d: "e" + s + d,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.integers(min_value=0, max_value=9999).map(str),
    ),
    st.just("e309"),
    st.just("E308"),
    st.just("e-400"),
    st.just("e+999"),
)

_number = st.builds(
    lambda sign, ip, fp, ep: sign + ip + fp + ep,
    st.sampled_from(["", "-"]),
    _int_part,
    st.one_of(st.just(""), _frac_part),
    st.one_of(st.just(""), _exp_part),
)

# malformed numeric fragments (rejected)
_bad_number = st.sampled_from([
    "-", "+1", ".5", "-.5", "01", "1.", "0x10", "NaN", "Infinity", "-Infinity",
    "1e", "1e+", "--1", "1..2", "e5",
])


# ---------- whitespace ----------

_ws = st.lists(st.sampled_from([" ", "\t", "\n", "\r"]), max_size=3).map("".join)


def _ws_around(s):
    return _ws.map(lambda w1: w1 + s)


# ---------- recursive JSON values ----------

_json_value = st.recursive(
    st.one_of(
        _json_string,
        _number,
        st.sampled_from(["true", "false", "null"]),
        _bad_number,
    ),
    lambda children: st.one_of(
        st.lists(
            st.tuples(_ws, children, _ws).map(lambda t: t[0] + t[1] + t[2]),
            max_size=4,
        ).map(lambda items: "[" + ",".join(items) + "]"),
        st.lists(
            st.tuples(
                _json_string,
                _ws,
                st.just(":"),
                _ws,
                children,
            ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
            max_size=4,
        ).map(lambda pairs: "{" + ",".join(pairs) + "}"),
    ),
    max_leaves=20,
)


# ---------- malformed structural variants ----------

def _malformed():
    return st.one_of(
        # double commas
        st.tuples(_json_value, _json_value).map(lambda t: "[" + t[0] + ",," + t[1] + "]"),
        st.tuples(_json_value, _json_value).map(
            lambda t: '{"a":' + t[0] + ",," + '"b":' + t[1] + "}"
        ),
        # missing colon
        st.tuples(_json_string, _json_value).map(lambda t: "{" + t[0] + " " + t[1] + "}"),
        # trailing comma
        st.tuples(_json_value, _json_value).map(lambda t: "[" + t[0] + "," + t[1] + ",]"),
        st.tuples(_json_string, _json_value).map(
            lambda t: "{" + t[0] + ":" + t[1] + ",}"
        ),
        # unterminated string
        _string_body.map(lambda s: '"' + s),
        # unterminated object/array
        _json_value.map(lambda v: "[" + v),
        st.tuples(_json_string, _json_value).map(lambda t: "{" + t[0] + ":" + t[1]),
        # empty input
        st.just(""),
        # single quotes
        _string_body.map(lambda s: "'" + s + "'"),
        # unquoted key
        st.tuples(
            st.text(alphabet="abcdefghij", min_size=1, max_size=5),
            _json_value,
        ).map(lambda t: "{" + t[0] + ":" + t[1] + "}"),
        # BOM prefix
        _json_value.map(lambda v: "\ufeff" + v),
        # trailing content after valid value
        st.tuples(_json_value, st.sampled_from(["abc", " 1 2", "\x00", "junk"])).map(
            lambda t: t[0] + t[1]
        ),
        # invalid escape
        _string_body.map(lambda s: '"\\q' + s + '"'),
    )


# ---------- deep nesting near the 1000 limit ----------

def _nesting_strategies():
    return st.one_of(
        # arrays at depth 999 / 1000 / 1001
        st.sampled_from([998, 999, 1000, 1001, 1002]).map(
            lambda d: "[" * d + "]" * d
        ),
        st.sampled_from([998, 999, 1000, 1001]).map(
            lambda d: '{"a":' * d + "null" + "}" * d
        ),
        # mixed nesting near limit
        st.sampled_from([499, 500, 501]).map(
            lambda d: ('[{"a":' * d) + "1" + ("}]" * d)
        ),
        # deep object nesting with duplicate keys
        st.sampled_from([999, 1000, 1001]).map(
            lambda d: '{"a":' * d + "0" + "}" * d
        ),
    )


# ---------- top-level strategy ----------

def _build():
    return st.one_of(
        _json_value,
        _malformed(),
        _nesting_strategies(),
        # empty containers explicitly
        st.sampled_from(["{}", "[]", "[ ]", "{ }"]),
        # duplicate keys
        st.tuples(_json_value, _json_value).map(
            lambda t: '{"k":' + t[0] + ',"k":' + t[1] + "}"
        ),
        # embedded NUL and control chars at top level
        st.sampled_from(["\x00", "\x00null", "true\x00", '"a\x00b"', '["\x00"]']),
        # extreme magnitudes
        st.sampled_from([
            "1e309", "-1e309", "1e-400", "1E10000", "0.0000e999",
            "1234567890123456789012345678901234567890",
            "-0", "-0.0", "0e0",
        ]),
        # surrogate escapes
        st.sampled_from([
            '"\\ud800"', '"\\udfff"', '"\\ud83d\\ude00"', '"\\uD800"',
            '"\\ud800\\ud800"', '"\\u0000"', '"\\uFFFF"',
        ]),
        # long string bodies to stress buffer growth / escapes at scale
        st.integers(min_value=64, max_value=4096).map(
            lambda n: '"' + ("a" * n) + '"'
        ),
        st.integers(min_value=64, max_value=4096).map(
            lambda n: '"' + ("\\n" * n) + '"'
        ),
        st.integers(min_value=64, max_value=4096).map(
            lambda n: '"' + ("\\u00e9" * n) + '"'
        ),
        # long numeric literals
        st.integers(min_value=64, max_value=4096).map(
            lambda n: "1" * n
        ),
        st.integers(min_value=64, max_value=4096).map(
            lambda n: "0." + "9" * n + "e-10"
        ),
        # wide arrays / objects to stress capacity growth
        st.integers(min_value=64, max_value=2048).map(
            lambda n: "[" + ",".join(["0"] * n) + "]"
        ),
        st.integers(min_value=64, max_value=2048).map(
            lambda n: "{" + ",".join('"k%d":%d' % (i, i) for i in range(n)) + "}"
        ),
        # boundary sizes around typical internal chunk/buffer thresholds
        st.sampled_from([1, 2, 3, 7, 8, 15, 16, 31, 32, 63, 64, 127, 128, 255, 256, 511, 512, 1023, 1024]).flatmap(
            lambda n: st.one_of(
                st.just("[" + ",".join(["0"] * n) + "]"),
                st.just("{" + ",".join('"k%d":%d' % (i, i) for i in range(n)) + "}"),
                st.just('"' + "a" * n + '"'),
                st.just('"' + "\\n" * n + '"'),
                st.just("1" * n),
                st.just("[" * n + "]" * n) if n <= 1024 else st.just("[" * 1024 + "]" * 1024),
                st.just('{"a":' * n + "0" + "}" * n) if n <= 1024 else st.just('{"a":' * 1024 + "0" + "}" * 1024),
            )
        ),
        # escapes split across buffer boundaries
        st.integers(min_value=1, max_value=64).flatmap(
            lambda pad: st.one_of(
                st.just('"' + "a" * pad + "\\u00e9" + "a" * pad + '"'),
                st.just('"' + "a" * pad + "\\" + '"'),
                st.just('"' + "a" * pad + "\\\\" + '"'),
                st.just('"' + "a" * pad + "\\n" + "a" * pad + '"'),
                st.just('"' + "a" * pad + "\\ud83d\\ude00" + "a" * pad + '"'),
            )
        ),
        # UTF-8 multibyte sequences split near boundaries
        st.integers(min_value=1, max_value=32).flatmap(
            lambda pad: st.one_of(
                st.just('"' + "a" * pad + "\u00e9" + "\u20ac" + "\U0001F600" + '"'),
                st.just('"' + "\u00e9" * pad + '"'),
                st.just('"' + "\u20ac" * pad + '"'),
            )
        ),
        # numbers straddling exponent/int digit boundaries
        st.integers(min_value=1, max_value=64).flatmap(
            lambda n: st.one_of(
                st.just("1" * n + "e" + "9" * n),
                st.just("0." + "0" * n + "1e" + str(n)),
                st.just("-" + "9" * n + "." + "9" * n + "e-" + str(n)),
            )
        ),
        # whitespace-only and structural-only inputs
        st.sampled_from([" ", "\t", "\n", "\r", " \t\n\r", "\x00", "\x00\x00"]),
        st.integers(min_value=1, max_value=256).map(lambda n: " " * n),
        st.integers(min_value=1, max_value=64).map(lambda n: "," * n),
        st.integers(min_value=1, max_value=64).map(lambda n: ":" * n),
        # mismatched brackets
        st.integers(min_value=1, max_value=64).map(lambda n: "[" * n + "}" * n),
        st.integers(min_value=1, max_value=64).map(lambda n: "{" * n + "]" * n),
        # truncated valid structures at every prefix length
        st.sampled_from([
            '{"a":1', '{"a":1,"b":2', '{"a":[1,2,3', '[1,2,3', '[{"a":1},{"b":2',
            '{"a":{"b":', '[{"a":[', '"abc', 'true', 'fals', 'nul',
        ]),
        # prefix-truncation of valid documents at arbitrary byte offsets
        st.tuples(
            _json_value,
            st.integers(min_value=0, max_value=32),
        ).map(lambda t: t[0][:t[1]] if t[1] <= len(t[0]) else t[0]),
        # structural mutation: drop/duplicate a random byte from a valid doc
        st.tuples(
            _json_value,
            st.integers(min_value=0, max_value=64),
            st.sampled_from(["drop", "dup", "flip"]),
        ).map(lambda t: _mutate(t[0], t[1], t[2])),
    )


def _mutate(s, pos, kind):
    if not s:
        return s
    i = pos % len(s)
    if kind == "drop":
        return s[:i] + s[i + 1:]
    if kind == "dup":
        return s[:i] + s[i] + s[i:]
    # flip a structural byte
    repl = {"[": "]", "]": "[", "{": "}", "}": "{", '"': "'", ",": ":", ":": ","}.get(s[i], s[i])
    return s[:i] + repl + s[i + 1:]


strategy = _build()
```