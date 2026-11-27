Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# --- leaf strategies -------------------------------------------------------

def _safe_chars():
    # printable ASCII excluding quote and backslash, plus a few unicode
    return st.one_of(
        st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                      blacklist_characters='"\\'),
        st.characters(min_codepoint=0xA0, max_codepoint=0x2FFF,
                      blacklist_categories=("Cs",)),
    )

_escapes = st.sampled_from([
    '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
    '\\u0000', '\\u001f', '\\u007f',
    '\\uD800', '\\uDBFF', '\\uDC00', '\\uDFFF', '\\uFFFE',
    '\\u00e9', '\\u20ac', '\\u4e2d',
])

_str_body = st.recursive(
    st.one_of(_safe_chars(), _escapes),
    lambda children: st.lists(children, min_size=2, max_size=6).map("".join),
    max_leaves=12,
)

_string = st.builds(
    lambda body: '"' + body + '"',
    _str_body,
).map(str)

# --- numbers ---------------------------------------------------------------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=9).map(str),
    st.integers(min_value=10, max_value=10**18).map(str),
)

_frac_part = st.one_of(
    st.just(""),
    st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n)),
)

_exp_part = st.one_of(
    st.just(""),
    st.builds(
        lambda e, sign, digits: e + sign + digits,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.one_of(
            st.just("0"),
            st.integers(min_value=1, max_value=9).map(str),
            st.integers(min_value=10, max_value=400).map(str),
            st.just("309"),
            st.just("308"),
            st.just("9999"),
        ),
    ),
)

_number = st.builds(
    lambda neg, ip, fp, ep: neg + ip + fp + ep,
    st.sampled_from(["", "-"]),
    _int_part,
    _frac_part,
    _exp_part,
)

# malformed-ish numbers (leading +, leading 0, bare dot)
_bad_number = st.sampled_from([
    "+1", "+0", ".5", "-.5", "1.", "-.", "01", "00", "007",
    "-01", "1e", "1e+", "1e-", "-", "+", ".", "1..2", "1.2.3",
    "0x10", "Infinity", "-Infinity", "NaN",
])

# --- recursive structure ---------------------------------------------------

def _make_value(draw, children):
    return draw(st.one_of(
        _string,
        _number,
        st.just("true"),
        st.just("false"),
        st.just("null"),
        children,
    ))

_string_or_number = st.one_of(_string, _number)

def _obj(children):
    pair = st.tuples(_string, st.just(":"), children).map("".join)
    body = st.one_of(
        st.just(""),
        st.lists(pair, min_size=1, max_size=4).map(lambda ps: ",".join(ps)),
    )
    return st.tuples(st.just("{"), body, st.just("}")).map("".join)

def _arr(children):
    body = st.one_of(
        st.just(""),
        st.lists(children, min_size=1, max_size=5).map(lambda vs: ",".join(vs)),
    )
    return st.tuples(st.just("["), body, st.just("]")).map("".join)

_value = st.recursive(
    st.one_of(_string, _number, st.just("true"), st.just("false"), st.just("null")),
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=20,
)

# --- edge case builders ----------------------------------------------------

def _deep_nesting():
    # depth near the 2048 cap
    depth = st.one_of(
        st.integers(min_value=1, max_value=16),
        st.integers(min_value=2000, max_value=2050),
        st.integers(min_value=2040, max_value=2048),
    )
    bracket = st.sampled_from(["[", "{"])
    def build(d, b):
        if b == "[":
            return "[" * d + "]" * d
        return "{" * d + "}" * d
    return st.builds(build, depth, bracket)

def _deep_mixed():
    depth = st.integers(min_value=1000, max_value=2050)
    def build(d):
        open_b = "".join("[" if i % 2 == 0 else "{" for i in range(d))
        close_b = "".join("]" if i % 2 == 0 else "}" for i in range(d))
        return open_b + close_b
    return st.builds(build, depth)

_empty = st.sampled_from(["{}", "[]", " { } ", "[ ]", "\n{}\n", "\t[]\t"])

_duplicate_keys = st.builds(
    lambda k, v1, v2: '{"' + k + '":' + v1 + ',"' + k + '":' + v2 + '}',
    st.one_of(
        st.just("a"), st.just("k"), st.just("key"),
        st.text(alphabet="abcxyz", min_size=1, max_size=4),
    ),
    _string_or_number,
    _string_or_number,
)

_extreme_numbers = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-309", "1e-400",
    "1.7976931348623157e308", "2.2250738585072014e-308",
    "1e999999", "-1e999999", "0e0", "-0", "-0.0",
    "1" + "0" * 300, "0." + "0" * 300 + "1",
    "123456789012345678901234567890",
])

_surrogates = st.sampled_from([
    '"\\uD800"', '"\\uDC00"', '"\\uD800\\uDC00"',
    '"\\uDBFF\\uDFFF"', '"\\uD83D\\uDE00"',
    '"\\uD800x"', '"\\uDC00\\uD800"',
    '"\\u0000"', '"\\u0001\\u001f"',
    '"a\\u0000b"',
])

_malformed = st.sampled_from([
    '{"a":1,}', '[1,2,]', '{"a" 1}', '{"a":}', '{:"v"}',
    '{"a":1 "b":2}', '[1 2]', '[,]', '{,}', '[,1]',
    '{"a":1,,}', '[1,,2]', '{,,"a":1}',
    'tru', 'fals', 'nul', 'True', 'NULL', 'FALSE',
    '{"a":1', '[1,2', '"unterminated',
    '"bad\\', '"\\q"', '"\\u12"', '"\\uZZZZ"',
    '{}extra', '[]xyz', '1abc', '1 garbage',
    '{"a":1}{"b":2}', '[][][]',
    '-', '-.', '+', '.',
    '  ', '\n\n', '\t',
    '{"a":1,"a":2}',
])

# --- combine ---------------------------------------------------------------

_top = st.one_of(
    _value,
    _empty,
    _deep_nesting(),
    _deep_mixed(),
    _duplicate_keys,
    _extreme_numbers,
    _surrogates,
    _malformed,
    _bad_number,
)

# occasionally wrap a value with trailing content (accepted by parser)
_with_trailing = st.builds(
    lambda v, t: v + t,
    _top,
    st.sampled_from(["", " ", "\n", "x", "garbage", "[]", "{}", "1", '"s"']),
)

# wrap a value with leading whitespace (common real-world input)
_with_leading_ws = st.builds(
    lambda w, v: w + v,
    st.sampled_from(["", " ", "\n", "\t", "  \n\t ", "\r\n"]),
    _top,
)

# --- improved fuzzing: structured mutation of valid values -----------------
# Take a valid JSON value and inject targeted corruptions (delete/insert/swap
# bytes, splice tokens) to exercise parser error paths more thoroughly than
# the fixed malformed samples alone.

_ws_chars = st.sampled_from(["", " ", "\n", "\t", "\r", "\r\n", "  ", " \n "])

def _mutate(v):
    return st.one_of(
        st.just(v),
        # drop a random prefix/suffix byte
        st.builds(lambda s: s[1:] if s else s, st.just(v)),
        st.builds(lambda s: s[:-1] if s else s, st.just(v)),
        # inject a whitespace run at a boundary
        st.builds(lambda w, s: w + s, _ws_chars, st.just(v)),
        st.builds(lambda s, w: s + w, st.just(v), _ws_chars),
        # duplicate the first character (bracket doubling, leading digit)
        st.builds(lambda s: (s[0] + s) if s else s, st.just(v)),
        # replace a quote with a backslash to break string termination
        st.builds(lambda s: s.replace('"', '\\', 1), st.just(v)),
        # inject a stray comma or colon
        st.builds(lambda s: s.replace(",", ",,", 1), st.just(v)),
        st.builds(lambda s: s.replace(":", "::", 1), st.just(v)),
        # truncate at a random fraction of length
        st.builds(lambda s, n: s[:n], st.just(v),
                  st.integers(min_value=0, max_value=max(len(v) - 1, 0))),
        # delete a single byte at a random interior position
        st.builds(lambda s, n: s[:n] + s[n + 1:],
                  st.just(v),
                  st.integers(min_value=0, max_value=max(len(v) - 1, 0))),
        # insert a single structural/quote byte at a random interior position
        st.builds(lambda s, n, c: s[:n] + c + s[n:],
                  st.just(v),
                  st.integers(min_value=0, max_value=len(v)),
                  st.sampled_from(['"', '\\', '[', ']', '{', '}', ',', ':',
                                   ' ', '\n', '0', '-', 'e', '.'])),
        # swap two adjacent bytes (transposition)
        st.builds(lambda s, n: s[:n] + s[n + 1:n + 2] + s[n:n + 1] + s[n + 2:],
                  st.just(v),
                  st.integers(min_value=0, max_value=max(len(v) - 2, 0))),
        # splice: insert a small fragment at an interior position
        st.builds(lambda s, n, f: s[:n] + f + s[n:],
                  st.just(v),
                  st.integers(min_value=0, max_value=len(v)),
                  st.sampled_from(['[]', '{}', '""', 'null', 'true', '0',
                                   ',', ':', '1e', '\\u'])),
    )

_mutated_value = _value.flatmap(_mutate)

_top = st.one_of(
    _top,
    _mutated_value,
)

strategy = st.one_of(_top, _with_trailing, _with_leading_ws).map(str)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.