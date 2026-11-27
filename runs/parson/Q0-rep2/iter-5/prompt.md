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

# --- mutation-based fuzzing (improvement) ----------------------------------

# Token alphabet for character-level mutation of valid JSON values.
_mut_tokens = st.sampled_from([
    "{", "}", "[", "]", ",", ":", '"', "\\", "/", " ", "\n", "\t",
    "0", "1", "9", "-", "+", ".", "e", "E",
    "t", "f", "n", "u", "a", "x",
    "true", "false", "null",
    "\\u", "\\n", "\\t", "\\\"",
])

def _mutate(s):
    # apply a bounded number of small mutations to a valid JSON string
    return s

_mutation_delta = st.one_of(
    st.just(""),
    st.lists(_mut_tokens, min_size=1, max_size=4).map("".join),
)

def _apply_mutations(s, ins, pos_frac, mode):
    n = len(s)
    if n == 0:
        return ins
    pos = int(pos_frac * n)
    if pos < 0:
        pos = 0
    if pos > n:
        pos = n
    if mode == "insert":
        return s[:pos] + ins + s[pos:]
    if mode == "delete":
        end = min(n, pos + max(1, len(ins)))
        return s[:pos] + s[end:]
    if mode == "replace":
        end = min(n, pos + max(1, len(ins)))
        return s[:pos] + ins + s[end:]
    return s

_mutated = st.builds(
    _apply_mutations,
    _value,
    _mutation_delta,
    st.floats(min_value=0.0, max_value=1.0),
    st.sampled_from(["insert", "delete", "replace"]),
)

# --- whitespace / structural perturbations (improvement) -------------------

_ws = st.sampled_from(["", " ", "\n", "\t", "\r", "  ", "\n\t "])

def _interleave_ws(v, ws_list):
    # sprinkle whitespace tokens at structural boundaries
    out = []
    it = iter(ws_list)
    for ch in v:
        if ch in "{}[],:":
            out.append(next(it, ""))
            out.append(ch)
            out.append(next(it, ""))
        else:
            out.append(ch)
    return "".join(out)

_ws_list = st.lists(_ws, min_size=0, max_size=40)

_spaced = st.builds(_interleave_ws, _value, _ws_list)

# --- combine (improved) ----------------------------------------------------

# Improved: add multi-mutation chains and structurally-nested boundary cases
def _multi_mutate(s, deltas, fracs, modes):
    out = s
    for d, f, m in zip(deltas, fracs, modes):
        out = _apply_mutations(out, d, f, m)
    return out

_multi_mutated = st.builds(
    _multi_mutate,
    _value,
    st.lists(_mutation_delta, min_size=2, max_size=5),
    st.lists(st.floats(min_value=0.0, max_value=1.0), min_size=2, max_size=5),
    st.lists(st.sampled_from(["insert", "delete", "replace"]), min_size=2, max_size=5),
)

# boundary-depth nested values with a leaf inside, to exercise depth checks
def _nested_with_leaf(d, b, leaf):
    if b == "[":
        return "[" * d + leaf + "]" * d
    return '{"k":' * d + leaf + "}" * d

_nested_leaf = st.builds(
    _nested_with_leaf,
    st.one_of(
        st.integers(min_value=1, max_value=16),
        st.integers(min_value=2040, max_value=2060),
    ),
    st.sampled_from(["[", "{"]) if False else st.sampled_from(["[", "{"]),
    st.one_of(st.just("0"), st.just('"x"'), st.just("true"), st.just("null")),
)

strategy = st.one_of(
    _top,
    _with_trailing,
    _mutated,
    _multi_mutated,
    _spaced,
    _nested_leaf,
).map(str)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.