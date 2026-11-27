```python
from hypothesis import strategies as st
import json

# ---------- basic atoms ----------

def _safe_char():
    # printable ASCII except quote and backslash; no raw NUL / control bytes
    return st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                         blacklist_characters='"\\')

def _escaped_string_body():
    # fragments that are legal inside a JSON string
    plain = st.text(_safe_char(), min_size=0, max_size=8)
    esc = st.sampled_from([
        '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
        '\\u0000', '\\u001f', '\\u007f', '\\u00e9', '\\u20ac',
        '\\uD800', '\\uDC00', '\\uDFFF', '\\uD834', '\\uDD1E',
        '\\uFFFF', '\\u0001',
    ])
    return st.one_of(plain, esc)

def _json_string():
    return st.lists(_escaped_string_body(), max_size=6).map(lambda parts: '"' + "".join(parts) + '"')

def _unterminated_string():
    # missing closing quote
    return st.lists(_escaped_string_body(), max_size=6).map(lambda parts: '"' + "".join(parts))

# ---------- numbers ----------

def _int_part():
    return st.one_of(
        st.just("0"),
        st.integers(min_value=1, max_value=9).map(str),
        st.integers(min_value=10, max_value=10**18).map(str),
        st.integers(min_value=1, max_value=9).map(str).flatmap(
            lambda first: st.integers(min_value=0, max_value=10**30).map(
                lambda rest: first + str(rest).zfill(len(str(rest))))),
    )

def _frac_part():
    return st.one_of(
        st.just(""),
        st.tuples(st.just("."), st.integers(min_value=0, max_value=10**12)).map(
            lambda t: t[0] + str(t[1])),
    )

def _exp_part():
    return st.one_of(
        st.just(""),
        st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            st.integers(min_value=0, max_value=9999),
        ).map(lambda t: t[0] + t[1] + str(t[2])),
        st.sampled_from(["e309", "E309", "e308", "e-309", "e999", "e+400",
                         "e0001", "E01", "e-01"]),
    )

def _json_number():
    return st.tuples(
        st.one_of(st.just(""), st.just("-")),
        _int_part(),
        _frac_part(),
        _exp_part(),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3])

def _malformed_number():
    return st.sampled_from([
        "01", "-01", "+1", ".5", "-.5", "1.", "-", "-.", "1e", "1e+",
        "00", "0x1", "1..2", "1.2.3", "--1", "Infinity", "NaN",
        "1e309", "-1e309", "1e-9999",
    ])

# ---------- malformed structural fragments ----------

def _malformed_snippets():
    return st.sampled_from([
        "[,]", "[1,,2]", "[1,]", "{,}", '{"a":1,}', '{"a":1,,}',
        '{"a" 1}', '{"a":}', '{:1}', '{"a":1 "b":2}', '{"a"}',
        '{"a":1', '[1,2', '"abc', '{"a":"b}', '[[[]]',
        '{"a":1,"a":2}', '{"k":0,"k":1}', '{"x":{"y":1},"x":2}',
        'tru', 'fals', 'nul', 'True', 'NULL', 'nulll', 'truee',
        '[1] garbage', '1abc', '1 garbage', '[]xyz', '{}extra',
        '{"a":1} trailing', 'null x', '-', '-.', '.', '+', 'e5',
    ])

# ---------- recursive structure ----------

_leaf = st.one_of(
    _json_string(),
    _json_number(),
    st.sampled_from(["true", "false", "null"]),
    _malformed_number(),
)

def _value_strategy(depth):
    if depth <= 0:
        return _leaf
    return st.one_of(
        _leaf,
        _obj_strategy(depth - 1),
        _arr_strategy(depth - 1),
    )

def _obj_strategy(depth):
    # key:value pairs; keys can repeat (parser rejects dup keys - expected)
    pair = st.tuples(
        _json_string(),
        st.just(":"),
        _value_strategy(depth),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(
        st.just("{}"),
        st.lists(pair, min_size=1, max_size=4).map(lambda ps: "{" + ",".join(ps) + "}"),
        st.tuples(st.just("{"), st.lists(pair, min_size=0, max_size=3)).map(
            lambda t: t[0] + ",".join(t[1])),  # unterminated obj
    )

def _arr_strategy(depth):
    return st.one_of(
        st.just("[]"),
        st.lists(_value_strategy(depth), min_size=1, max_size=5).map(
            lambda vs: "[" + ",".join(vs) + "]"),
        st.tuples(st.just("["), st.lists(_value_strategy(depth), min_size=0, max_size=4)).map(
            lambda t: t[0] + ",".join(t[1])),  # unterminated arr
    )

# ---------- deep nesting near the 2048 cap ----------

def _deep_nesting():
    # concentrate depth near 2048 (parser rejects deeper cleanly)
    depth = st.one_of(
        st.integers(min_value=0, max_value=8),
        st.integers(min_value=1000, max_value=2100),
        st.sampled_from([2046, 2047, 2048, 2049, 2050, 4096]),
    )
    # mix openers/closers so nesting is sometimes mismatched
    opener = st.sampled_from(["[", '{"k":'])
    closer = st.sampled_from(["]", "}"])
    return st.tuples(depth, opener, closer, st.one_of(_leaf, st.just(""))).map(
        lambda t: t[1] * t[0] + t[3] + t[2] * t[0]
    )

# ---------- top-level composition ----------

def _top_level():
    return st.one_of(
        _value_strategy(3),
        _malformed_snippets(),
        _unterminated_string(),
        _deep_nesting(),
        # trailing content after a valid value (parser accepts)
        st.tuples(_value_strategy(2), st.sampled_from(
            [" ", " garbage", "abc", "123", "[]", "{}", "\n", "\tzzz"]
        )).map(lambda t: t[0] + t[1]),
        # leading whitespace
        st.tuples(st.sampled_from([" ", "\t", "\n", "\r\n", "  "]),
                  _value_strategy(2)).map(lambda t: t[0] + t[1]),
    )

# ---------- improved: structural mutations of valid values ----------

# characters that are interesting to inject into otherwise-valid JSON
_inject_chars = st.sampled_from([
    '"', '\\', '{', '}', '[', ']', ':', ',', '0', '9', '-', '.',
    'e', 'E', '+', ' ', '\t', '\n', '\r', 't', 'f', 'n', 'u',
    '\x00', '\x01', '\x1f', '\x7f', '\u00e9', '\u2028', '\ufeff',
])

def _mutate(s):
    # apply a small, mostly-local edit to a valid JSON string to probe
    # parser error handling and recovery (single-byte flips, drops, dups).
    def build(ops):
        out = s
        for kind, pos, ch in ops:
            if kind == "ins":
                i = pos % (len(out) + 1)
                out = out[:i] + ch + out[i:]
            elif kind == "del" and out:
                i = pos % len(out)
                out = out[:i] + out[i + 1:]
            elif kind == "rep" and out:
                i = pos % len(out)
                out = out[:i] + ch + out[i + 1:]
            elif kind == "dup" and out:
                i = pos % len(out)
                out = out[:i] + out[i] + out[i:]
        return out

    op = st.tuples(
        st.sampled_from(["ins", "del", "rep", "dup"]),
        st.integers(min_value=0, max_value=10**6),
        _inject_chars,
    )
    return st.lists(op, min_size=1, max_size=4).map(build)

def _mutated_value():
    return _value_strategy(2).flatmap(_mutate)

def _truncated_value():
    # cut a valid value at an arbitrary offset - exercises partial-input paths
    def cut(t):
        s, n = t
        if not s:
            return s
        return s[: n % (len(s) + 1)]
    return st.tuples(_value_strategy(2),
                     st.integers(min_value=0, max_value=10**6)).map(cut)

def _spliced_value():
    # concatenate two valid values (no separator) - probes boundary handling
    return st.tuples(_value_strategy(1), _value_strategy(1)).map(
        lambda t: t[0] + t[1])

def _improved_top_level():
    return st.one_of(
        _top_level(),
        _mutated_value(),
        _truncated_value(),
        _spliced_value(),
        # valid value surrounded by junk on both sides
        st.tuples(
            st.sampled_from(["", " ", "x", "[", "{", '"', "\x00"]),
            _value_strategy(2),
            st.sampled_from(["", " ", "x", "]", "}", '"', "\x00"]),
        ).map(lambda t: t[0] + t[1] + t[2]),
    )

# ---------- improved: unicode escape & whitespace focus ----------

def _unicode_escape_fuzz():
    # target \uXXXX handling: lone surrogates, case, truncation, overflow
    hexdigits = st.text("0123456789abcdefABCDEF", min_size=0, max_size=6)
    prefix = st.sampled_from(['"\\u', '"\\uD', '"\\uD8', '"\\uD83', '"\\uDC',
                              '"\\u00', '"\\u0', '"\\', '"\\u{', '"\\uzzzz'])
    suffix = st.sampled_from(['"', '', 'x"', '" ', '\\"'])
    return st.tuples(prefix, hexdigits, suffix).map(
        lambda t: t[0] + t[1] + t[2])

def _whitespace_fuzz():
    # JSON whitespace is only space/tab/CR/LF; probe other Unicode spaces
    ws = st.sampled_from([" ", "\t", "\n", "\r", "\x0b", "\x0c", "\u00a0",
                          "\u2028", "\u2029", "\ufeff", "\u3000", "\u0000"])
    return st.tuples(
        st.lists(ws, max_size=3).map("".join),
        _value_strategy(1),
        st.lists(ws, max_size=3).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])

def _number_boundary_fuzz():
    # probe integer/float boundaries and exponent extremes
    mantissa = st.one_of(
        st.just("9007199254740993"),
        st.just("9223372036854775807"),
        st.just("9223372036854775808"),
        st.just("18446744073709551616"),
        st.just("1.7976931348623157e308"),
        st.just("2.2250738585072014e-308"),
        st.just("4.9406564584124654e-324"),
        st.just("0.0000000000000000000000000001"),
        _json_number(),
    )
    exp = st.sampled_from(["", "e308", "e309", "e-308", "e-324", "e-325",
                           "e999999", "E+308", "e+000308"])
    return st.tuples(mantissa, exp).map(lambda t: t[0] + t[1])

def _improved_top_level_v2():
    return st.one_of(
        _improved_top_level(),
        _unicode_escape_fuzz(),
        _whitespace_fuzz(),
        _number_boundary_fuzz(),
    )

# ---------- improved: key-focused object fuzzing + escape edge cases ----------

def _object_key_fuzz():
    # probe object key handling: duplicates, empty keys, control chars,
    # escape edge cases in keys, and missing colons/commas.
    key = st.one_of(
        st.just('""'),
        st.just('"a"'),
        st.just('"\\u0000"'),
        st.just('"\\uD800"'),
        st.just('"\\uDFFF"'),
        st.just('"\\n"'),
        st.just('"\\t"'),
        st.just('"a\\u0000b"'),
        _json_string(),
    )
    sep = st.sampled_from([":", " : ", "", "::", " ,"])
    val = st.one_of(
        _leaf,
        st.just("{}"),
        st.just("[]"),
    )
    pair = st.tuples(key, sep, val).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(
        st.lists(pair, min_size=1, max_size=4).map(
            lambda ps: "{" + ",".join(ps) + "}"),
        st.lists(pair, min_size=1, max_size=4).map(
            lambda ps: "{" + "".join(ps) + "}"),  # missing commas between pairs
        st.lists(key, min_size=1, max_size=3).map(
            lambda ks: "{" + ":1,".join(ks) + ":1}"),  # duplicate-ish keys
    )

def _escape_edge_fuzz():
    # target string escape handling: invalid escapes, backslash at end,
    # raw control bytes inside strings, and lone backslashes.
    frag = st.sampled_from([
        '\\', '\\\\', '\\"', '\\/', '\\x', '\\u', '\\u12', '\\u123',
        '\\u123g', '\\U0041', '\\a', '\\v', '\\0', '\\' + 'u0000',
        'a', 'Z', ' ', '\x00', '\x01', '\x1f', '\x7f',
    ])
    return st.lists(frag, min_size=0, max_size=6).map(
        lambda parts: '"' + "".join(parts) + '"')

def _improved_top_level_v3():
    return st.one_of(
        _improved_top_level_v2(),
        _object_key_fuzz(),
        _escape_edge_fuzz(),
    )

strategy = _improved_top_level_v3()
```