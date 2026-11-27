```python
from hypothesis import strategies as st
import json

# ---------- scalar pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['"', '\\', '/', 'b', 'f', 'n', 'r', 't'])
    uni = st.builds(
        lambda a, b, c, d: "u" + a + b + c + d,
        st.sampled_from(_hex), st.sampled_from(_hex),
        st.sampled_from(_hex), st.sampled_from(_hex),
    )
    return st.one_of(simple, uni).map(lambda e: "\\" + e)

_safe = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                          '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"]
)

# lone surrogates (rejected) and valid surrogate pairs (accepted)
_surrogate_esc = st.one_of(
    st.sampled_from(["\\ud800", "\\udfff", "\\udc00", "\\ud83d", "\\ud800\\ud800"]),
    st.builds(
        lambda a, b: "\\u" + a + "\\u" + b,
        st.sampled_from(["d800", "d83d", "dbff"]),
        st.sampled_from(["dc00", "de00", "dfff"]),
    ),
)

def _string_body():
    return st.one_of(
        _safe,
        _esc(),
        _raw_control,
        _surrogate_esc,
    )

_string = st.lists(_string_body(), max_size=12).map(lambda xs: '"' + "".join(xs) + '"')

# unterminated / malformed strings
_bad_string = st.one_of(
    st.lists(_string_body(), min_size=0, max_size=6).map(lambda xs: '"' + "".join(xs)),
    st.sampled_from(['"', '"abc', '"\\', '"\\u12', '"\\u12g4"', '"\x00']),
)

# ---------- numbers ----------

_int = st.one_of(
    st.just("0"),
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.integers(min_value=-10**6, max_value=10**6).map(str),
)

_frac = st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n))

_exp = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.one_of(
        st.integers(min_value=0, max_value=400).map(str),
        st.sampled_from(["309", "308", "999", "1000", "9999", "01", "007"]),
    ),
)

_number = st.builds(
    lambda sign, ip, fr, ex: sign + ip + fr + ex,
    st.sampled_from(["", "-"]),
    _int,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp),
)

# rejected / deviant numeric forms
_bad_number = st.sampled_from([
    "01", "007", "-01", "1.", "-1.", "0x10", "0XFF", "-0x1",
    "+1", ".5", "-.5", "-", "+", "1e", "1e+", "1e-", "1.2.3",
    "NaN", "Infinity", "-Infinity", "1e309", "-1e309", "1e99999",
    "0e0", "00", "1_000", "1,2", "e5",
])

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

def _leaf():
    return st.one_of(_string, _number, _literal, _bad_string, _bad_number)

def _ws():
    return st.sampled_from(["", "", "", " ", "\t", "\n", "\r\n", "  "])

def _build(depth):
    if depth <= 0:
        return _leaf()
    inner = st.deferred(lambda: _build(depth - 1))

    arr = st.builds(
        lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(inner, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
        ),
        _ws(),
    )

    pair = st.builds(
        lambda k, c, v: k + c + v,
        st.one_of(_string, _bad_string),
        st.one_of(st.just(":"), st.just(" : "), st.just(" "), st.just("::")),
        inner,
    )

    obj = st.builds(
        lambda ws1, items, ws2: "{" + ws1 + items + ws2 + "}",
        _ws(),
        st.one_of(
            st.just(""),
            st.lists(pair, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
        ),
        _ws(),
    )

    return st.one_of(inner, arr, obj)

# valid-ish recursive values up to moderate depth
_recursive_value = st.recursive(
    _leaf(),
    lambda children: st.one_of(
        st.builds(
            lambda ws1, items, ws2: "[" + ws1 + items + ws2 + "]",
            _ws(),
            st.one_of(
                st.just(""),
                st.lists(children, min_size=1, max_size=4).map(lambda xs: ",".join(xs)),
            ),
            _ws(),
        ),
        st.builds(
            lambda ws1, items, ws2: "{" + ws1 + items + ws2 + "}",
            _ws(),
            st.one_of(
                st.just(""),
                st.lists(
                    st.builds(
                        lambda k, c, v: k + c + v,
                        st.one_of(_string, _bad_string),
                        st.one_of(st.just(":"), st.just(" : "), st.just(" ")),
                        children,
                    ),
                    min_size=1, max_size=4,
                ).map(lambda xs: ",".join(xs)),
            ),
            _ws(),
        ),
    ),
    max_leaves=20,
)

# ---------- deep nesting near the 1000 limit ----------

def _deep(depth, opener, closer):
    return opener * depth + closer * depth

_deep_array = st.integers(min_value=995, max_value=1005).map(
    lambda d: _deep(d, "[", "]")
)
_deep_object = st.integers(min_value=995, max_value=1005).map(
    lambda d: _deep(d, '{"a":', "}")
)
_deep_mixed = st.integers(min_value=500, max_value=1002).map(
    lambda d: ("[{" * d) + "0" + ("}]" * d)
)
_deep_with_value = st.builds(
    lambda d, v: "[" * d + v + "]" * d,
    st.integers(min_value=990, max_value=1002),
    st.one_of(_string, _number, _literal),
)

# ---------- malformed structural inputs ----------

_malformed = st.sampled_from([
    "[1,]", "[,1]", "[1,,2]", '{"a":1,}', '{,}', '{"a" 1}', '{"a":}',
    '{:1}', '{"a":1 "b":2}', '["a" "b"]', '[', ']', '{', '}', '[,]',
    '{,}', '[}', '{]', '["a",', '{"a":', '{"a":1', '[1,2', '"a',
    '', ' ', '\x00', '\x00{}', '{}\x00', '[1]\x00', '1\x00', '\x00"x"',
    '\ufeff{"a":1}', '\ufeff[1,2]', '\ufeff1',
    '1abc', '1 2', 'truefalse', 'nullnull', '{}[]', '"a""b"',
])

# ---------- compose ----------

# A deep-nesting generator with a trailing/leading garbage byte to probe
# depth-limit off-by-one interactions with trailing data.
_deep_with_garbage = st.builds(
    lambda d, g: "[" * d + "0" + "]" * d + g,
    st.integers(min_value=998, max_value=1003),
    st.sampled_from(["", "x", "\x00", "]", " ", "\n"]),
)

# A deep-nesting generator with surrounding whitespace, common in real docs.
_deep_with_ws = st.builds(
    lambda w1, d, w2: w1 + "[" * d + "0" + "]" * d + w2,
    _ws(),
    st.integers(min_value=990, max_value=1002),
    _ws(),
)

# Mutations of valid-ish values: truncate, inject, duplicate, splice.
def _mutate(s):
    return st.one_of(
        st.just(s),
        st.just(s[: len(s) // 2]),
        st.just(s[: len(s) // 2] + s[len(s) // 2 + 1:]),
        st.builds(lambda g: s + g, st.sampled_from(
            ["\x00", "x", "]", "}", ",", ":", " ", "\n", "\t", "\\", '"']
        )),
        st.builds(lambda g: g + s, st.sampled_from(
            ["\x00", "x", "[", "{", ",", ":", " "]
        )),
        st.builds(lambda i, g: s[:i] + g + s[i:],
                  st.integers(min_value=0, max_value=8),
                  st.sampled_from(["\x00", ",", "]", "}", ":", '"', "\\", " "])),
    )

_mutated = _recursive_value.flatmap(_mutate)

# ---------- structural edge cases (improvement) ----------

# Unbalanced brackets / braces at varying depths: probes stack under/overflow
# and mismatched-close handling without the cookie-cutter _malformed set.
_unbalanced = st.builds(
    lambda d, o, c: (o * d) + c,
    st.integers(min_value=1, max_value=50),
    st.sampled_from(["[", "{"]),
    st.sampled_from(["]", "}", "", "]]", "}}", "][", "}{"]),
)

# Deeply nested but with a mismatched closer at the bottom.
_deep_mismatch = st.builds(
    lambda d, inner: "[" * d + inner + "]" * d,
    st.integers(min_value=10, max_value=1000),
    st.sampled_from(["}", "{", "]", "[", "0}", "0]"]),
)

# Repeated separators / whitespace runs to stress tokenizer state.
_ws_runs = st.builds(
    lambda a, b, c: a + b + c,
    st.lists(st.sampled_from([" ", "\t", "\n", "\r", "\r\n", "\x0b", "\x0c"]),
             min_size=0, max_size=6).map("".join),
    st.one_of(_recursive_value, _number, _string, _literal),
    st.lists(st.sampled_from([" ", "\t", "\n", "\r", "\r\n", "\x0b", "\x0c"]),
             min_size=0, max_size=6).map("".join),
)

# Nested arrays/objects with trailing commas at every level.
_trailing_commas = st.builds(
    lambda d, leaf: ("[" + "," * d) * d + leaf + ("]" * d),
    st.integers(min_value=1, max_value=8),
    st.one_of(_number, _string, _literal),
)

# Top-level multiple values (parser must reject trailing content).
_multi_value = st.lists(
    st.one_of(_number, _string, _literal, _recursive_value),
    min_size=2, max_size=4,
).map(lambda xs: "".join(xs))

# Strings with embedded NULs / control bytes at random offsets.
_string_with_nul = st.builds(
    lambda pre, mid, post: '"' + pre + mid + post + '"',
    st.text(alphabet=_safe, max_size=4),
    st.sampled_from(["\x00", "\x01", "\x1f", "\x7f", "\r", "\n", "\t"]),
    st.text(alphabet=_safe, max_size=4),
)

# IMPROVEMENT: grammar-aware generator that emits structurally valid JSON
# with occasional targeted corruption, biasing toward deep/wide shapes and
# boundary numeric/string forms. This complements the hand-written edge cases
# above by exploring the accepted grammar space more broadly, while still
# producing near-miss invalids that exercise error paths.
_json_ws = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  "])

_json_string = st.builds(
    lambda body: '"' + body + '"',
    st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs", "Cc"),
            blacklist_characters='"\\',
        ),
        max_size=8,
    ).flatmap(lambda s: st.one_of(
        st.just(s),
        st.just(s + _esc_sample()) if False else st.just(s),
    )),
)

def _esc_sample():
    return "\\n"

# A more faithful valid-JSON value generator with tunable depth/width.
_json_scalar = st.one_of(
    _literal,
    _number,
    st.builds(
        lambda body: '"' + body + '"',
        st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs", "Cc"),
                blacklist_characters='"\\',
            ),
            max_size=10,
        ),
    ),
)

def _json_value(depth):
    if depth <= 0:
        return _json_scalar
    inner = st.deferred(lambda: _json_value(depth - 1))
    arr = st.builds(
        lambda w1, items, w2: "[" + w1 + items + w2 + "]",
        _json_ws,
        st.lists(inner, min_size=0, max_size=6).map(lambda xs: ",".join(xs)),
        _json_ws,
    )
    obj = st.builds(
        lambda w1, items, w2: "{" + w1 + items + w2 + "}",
        _json_ws,
        st.lists(
            st.builds(
                lambda k, w, v: k + w + ":" + w + v,
                st.builds(
                    lambda body: '"' + body + '"',
                    st.text(
                        alphabet=st.characters(
                            blacklist_categories=("Cs", "Cc"),
                            blacklist_characters='"\\',
                        ),
                        max_size=6,
                    ),
                ),
                _json_ws,
                inner,
            ),
            min_size=0, max_size=6,
        ).map(lambda xs: ",".join(xs)),
        _json_ws,
    )
    return st.one_of(_json_scalar, arr, obj)

_valid_json = st.recursive(
    _json_scalar,
    lambda children: st.one_of(
        st.builds(
            lambda w1, items, w2: "[" + w1 + items + w2 + "]",
            _json_ws,
            st.lists(children, min_size=0, max_size=6).map(lambda xs: ",".join(xs)),
            _json_ws,
        ),
        st.builds(
            lambda w1, items, w2: "{" + w1 + items + w2 + "}",
            _json_ws,
            st.lists(
                st.builds(
                    lambda k, w, v: k + w + ":" + w + v,
                    st.builds(
                        lambda body: '"' + body + '"',
                        st.text(
                            alphabet=st.characters(
                                blacklist_categories=("Cs", "Cc"),
                                blacklist_characters='"\\',
                            ),
                            max_size=6,
                        ),
                    ),
                    _json_ws,
                    children,
                ),
                min_size=0, max_size=6,
            ).map(lambda xs: ",".join(xs)),
            _json_ws,
        ),
    ),
    max_leaves=30,
)

# Targeted corruptions of otherwise-valid JSON.
_corrupt = st.sampled_from(
    ["", "x", "\x00", ",", ":", "]", "}", "[", "{", '"', "\\", " ", "\n"]
)

_valid_json_corrupted = _valid_json.flatmap(
    lambda s: st.one_of(
        st.just(s),
        st.builds(lambda g: s + g, _corrupt),
        st.builds(lambda g: g + s, _corrupt),
        st.builds(
            lambda i, g: s[:i] + g + s[i:],
            st.integers(min_value=0, max_value=max(0, len(s))),
            _corrupt,
        ),
        st.builds(
            lambda i: s[:i],
            st.integers(min_value=0, max_value=max(0, len(s))),
        ),
    )
)

strategy = st.one_of(
    _valid_json_corrupted,
    _recursive_value,
    _mutated,
    _deep_array,
    _deep_object,
    _deep_mixed,
    _deep_with_value,
    _deep_with_garbage,
    _deep_with_ws,
    _malformed,
    _bad_string,
    _bad_number,
    _number,
    _string,
    _literal,
    _unbalanced,
    _deep_mismatch,
    _ws_runs,
    _trailing_commas,
    _multi_value,
    _string_with_nul,
    st.builds(lambda a, c, b: a + c + b, _ws(), _recursive_value, _ws()),
    st.builds(lambda a, b: a + b, _recursive_value, st.sampled_from(
        ["", "\x00", "x", " ", "\n", "abc", "]"]
    )),
).map(lambda s: s if isinstance(s, str) else json.dumps(s))
```