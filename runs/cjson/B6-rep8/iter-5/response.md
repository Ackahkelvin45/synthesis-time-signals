```python
from hypothesis import strategies as st
import json

# ---------- basic lexical pieces ----------

_safe = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\',
).filter(lambda c: ord(c) >= 0x20)

_control = st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f", "\x7f"])

_hex = st.sampled_from("0123456789abcdefABCDEF")

_unicode_escape = st.builds(
    lambda h: "\\u" + h,
    st.lists(_hex, min_size=4, max_size=4).map("".join),
)

_surrogate_escape = st.builds(
    lambda h: "\\u" + h,
    st.lists(st.sampled_from("dD"), min_size=1, max_size=1)
    .flatmap(lambda p: st.lists(_hex, min_size=3, max_size=3).map(lambda r: p[0] + "".join(r)))
    .filter(lambda s: True),
)

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_string_piece = st.one_of(
    _safe.map(lambda c: c),
    _simple_escapes,
    _unicode_escape,
    _surrogate_escape,
    _control,
    st.just("\x00"),
)

def _make_string():
    return st.lists(_string_piece, min_size=0, max_size=8).map(lambda parts: '"' + "".join(parts) + '"')

_json_string = _make_string()

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=0, max_value=99).map(lambda n: "0" + str(n)),  # leading zeros
)

_frac_part = st.one_of(
    st.just("."),
    st.integers(min_value=0, max_value=10**12).map(lambda n: "." + str(n)),
)

_exp_part = st.one_of(
    st.just(""),
    st.integers(min_value=-400, max_value=400).map(lambda n: "e" + str(n)),
    st.integers(min_value=0, max_value=400).map(lambda n: "E+" + str(n)),
    st.just("e309"),
    st.just("E+309"),
    st.just("e-400"),
)

_sign = st.one_of(st.just(""), st.just("-"))

_number = st.builds(
    lambda s, i, f, e: s + i + f + e,
    _sign, _int_part, _frac_part, _exp_part,
)

# ---------- recursive values ----------

_key = _json_string

def _pair_str(key, val):
    return key + ":" + val

def _obj_from_pairs(pairs):
    return "{" + ",".join(pairs) + "}"

def _arr_from_vals(vals):
    return "[" + ",".join(vals) + "]"

_json_null = st.just("null")
_json_true = st.just("true")
_json_false = st.just("false")

_value = st.recursive(
    st.one_of(
        _json_string,
        _number,
        _json_null,
        _json_true,
        _json_false,
    ),
    lambda children: st.one_of(
        st.lists(
            st.tuples(_key, children).map(lambda kv: _pair_str(kv[0], kv[1])),
            min_size=0,
            max_size=4,
        ).map(_obj_from_pairs),
        st.lists(children, min_size=0, max_size=4).map(_arr_from_vals),
    ),
    max_leaves=12,
)

# ---------- deep nesting near the 1000 limit ----------

def _nest(depth, open_c, close_c):
    return open_c * depth + "0" + close_c * depth

_deep = st.one_of(
    st.integers(min_value=990, max_value=1010).map(lambda d: _nest(d, "[", "]")),
    st.integers(min_value=990, max_value=1010).map(lambda d: _nest(d, '{"a":', "}")),
    st.integers(min_value=1, max_value=50).map(lambda d: _nest(d, "[", "]")),
)

# ---------- malformed / near-valid inputs ----------

_malformed = st.one_of(
    st.just("[,]"),
    st.just("[1,,2]"),
    st.just('{"a":1,}'),
    st.just("[1,2,]"),
    st.just('{"a" 1}'),
    st.just('{"a":}'),
    st.just('{"a"}'),
    st.just('"unterminated'),
    st.just('"abc'),
    st.just("+1"),
    st.just(".5"),
    st.just("-"),
    st.just("NaN"),
    st.just("Infinity"),
    st.just("01"),
    st.just("1."),
    st.just("0x10"),
    st.just(""),
    st.just("   "),
    st.just('"\\ud800"'),
    st.just('"\\udfff"'),
    st.just('"\\uD800"'),
    st.just("'single'"),
    st.just("{a:1}"),
    st.just("[}"),
    st.just("]"),
    st.just("}"),
    st.just('{"a":1 "b":2}'),
    st.just("[1 2]"),
    st.just('{"a":1}{"b":2}'),
    st.just("1abc"),
    st.just("1 2"),
    st.just("\ufeff1"),
    st.just("\x001"),
    st.just('"\x00"'),
    st.just('"a\x00b"'),
    st.just('{"a":1}\x00'),
    st.just('"\t"'),
    st.just('"a\nb"'),
    st.just('"\\x41"'),
    st.just('"\\u12"'),
    st.just('"\\u123g"'),
)

# ---------- combine ----------

# Fuzz the parser with mutated / truncated / extended variants of valid JSON
# to exercise error-recovery paths more broadly than a fixed malformed list.
def _mutate(s):
    return st.one_of(
        st.just(s),
        st.just(s[:-1]) if s else st.just(s),
        st.just(s + " "),
        st.just(s + "x"),
        st.just(s + "\x00"),
        st.just(" " + s),
        st.just(s + s),
        st.just(s.replace(",", ",,")),
        st.just(s.replace(":", "::")),
        st.just(s.replace("[", "[[")),
        st.just(s.replace("{", "{{")),
        st.tuples(st.just(s), _string_piece).map(lambda t: t[0] + t[1]),
        st.tuples(st.just(s), _string_piece).map(lambda t: t[1] + t[0]),
    )

_fuzz = st.one_of(
    _value.flatmap(_mutate),
    _deep.flatmap(_mutate),
)

# ---------- randomized structural mutations (broadened fuzzing) ----------

_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "\x00", "\x0b", "\x0c"])

def _insert_at(s, ins):
    if not s:
        return ins
    idx = len(s) // 2
    return s[:idx] + ins + s[idx:]

_structural_mut = st.one_of(
    # random whitespace injection around structural tokens
    st.tuples(_value, _ws).map(lambda t: t[1] + t[0] + t[1]),
    # truncate at a random fraction
    st.tuples(_value, st.integers(min_value=0, max_value=100)).map(
        lambda t: t[0][: (len(t[0]) * t[1]) // 100]
    ),
    # insert a raw control/quote inside a value
    st.tuples(_value, _string_piece).map(lambda t: _insert_at(t[0], t[1])),
    # duplicate a structural char
    st.tuples(_value, st.sampled_from(["[", "]", "{", "}", ",", ":", '"'])).map(
        lambda t: _insert_at(t[0], t[1])
    ),
    # append trailing garbage of random length
    st.tuples(_value, st.text(min_size=1, max_size=4)).map(lambda t: t[0] + t[1]),
    # prepend stray bytes
    st.tuples(_value, st.text(min_size=1, max_size=4)).map(lambda t: t[1] + t[0]),
    # replace all commas with colons and vice versa
    _value.map(lambda s: s.replace(",", "\x00").replace(":", ",").replace("\x00", ":")),
)

# ---------- generic byte-level mutation (broadened fuzzing) ----------

# Broaden mutation to arbitrary bytes and structural tokens so the parser sees
# combinations the hand-written mutations above cannot reach (e.g. stray
# quotes inside strings, mixed structural chars, interleaved garbage).
_mut_bytes = st.one_of(
    st.sampled_from(list("[]{},:\"\\0123456789.eE+- \t\n\r\x00")),
    st.characters(blacklist_categories=("Cs",)),
)

def _byte_mutate(s):
    return st.one_of(
        # insert random bytes at random positions
        st.tuples(
            st.just(s),
            _mut_bytes,
            st.integers(min_value=0, max_value=max(len(s), 1)),
        ).map(lambda t: t[0][: t[2]] + t[1] + t[0][t[2]:]),
        # delete a random char
        st.tuples(
            st.just(s),
            st.integers(min_value=0, max_value=max(len(s) - 1, 0)),
        ).map(lambda t: t[0][: t[1]] + t[0][t[1] + 1:] if s else s),
        # replace a random char
        st.tuples(
            st.just(s),
            _mut_bytes,
            st.integers(min_value=0, max_value=max(len(s) - 1, 0)),
        ).map(lambda t: (t[0][: t[2]] + t[1] + t[0][t[2] + 1:]) if s else t[1]),
        # insert a structural token sequence
        st.tuples(
            st.just(s),
            st.sampled_from(["[", "]", "{", "}", ",", ":", '""', "null", "true", "false", "0"]),
            st.integers(min_value=0, max_value=max(len(s), 1)),
        ).map(lambda t: t[0][: t[2]] + t[1] + t[0][t[2]:]),
    )

_byte_fuzz = st.one_of(
    _value.flatmap(_byte_mutate),
    _deep.flatmap(_byte_mutate),
    _fuzz.flatmap(_byte_mutate),
)

strategy = st.one_of(
    _value,
    _deep,
    _malformed,
    _fuzz,
    _structural_mut,
    _byte_fuzz,
)
```