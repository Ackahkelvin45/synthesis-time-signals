Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- basic leaves ----------

_hex = "0123456789abcdefABCDEF"

def _num_strategy():
    # valid-ish numbers, plus deviations the parser accepts
    int_part = st.one_of(
        st.just("0"),
        st.from_regex(r"[1-9][0-9]{0,5}", fullmatch=True),
        st.from_regex(r"0[0-9]{1,5}", fullmatch=True),  # leading zeros (accepted)
    )
    frac = st.one_of(
        st.nothing(),
        st.from_regex(r"\.[0-9]{1,6}", fullmatch=True),
        st.just("."),  # trailing dot (accepted)
    )
    exp = st.one_of(
        st.nothing(),
        st.from_regex(r"[Ee][+-]?[0-9]{1,4}", fullmatch=True),
        st.sampled_from(["e309", "e-309", "E308", "e999", "e+308", "e-999"]),
    )
    sign = st.one_of(st.nothing(), st.just("-"))
    core = st.tuples(sign, int_part, frac, exp).map(lambda t: "".join(t))
    extras = st.sampled_from([
        "1e309", "-1e309", "1e999999", "0x10", "0xDEADBEEF", "1.", "-0",
        "123456789012345678901234567890", "-1.7976931348623157e308",
        "1e-400", "0.0", "-0.0",
    ])
    return st.one_of(core, extras)

def _unicode_escape():
    # \uXXXX including surrogate halves and lone surrogates (parser rejects lone,
    # but we want coverage of the decoder)
    four = st.tuples(*[st.sampled_from(_hex)] * 4).map(lambda t: "".join(t))
    surrogate = st.sampled_from([
        "d800", "dbff", "dc00", "dfff", "D800", "DC00", "d83d", "de00",
    ])
    pair = st.tuples(surrogate, st.sampled_from(["d800", "dc00", "dbff", "dfff"])) \
             .map(lambda t: "\\u" + t[0] + "\\u" + t[1])
    return st.one_of(four.map(lambda h: "\\u" + h), pair)

def _string_body_char():
    return st.one_of(
        st.sampled_from(list('abcXYZ 0123_-./~!@#$%^&*()[]{}<>?;:')),
        st.just('"').map(lambda c: '\\"'),
        st.just("\\\\"),
        st.sampled_from(["\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
        st.just("\x00"),          # raw NUL inside string (accepted)
        st.just("\t"),
        st.just("\n"),
        st.just("\x01"),
        st.just("\x1f"),
        st.just("\x7f"),
        st.sampled_from(["é", "ü", "€", "𝄞", "\u00a0", "\u2028"]),
        _unicode_escape(),
    )

def _string_strategy():
    body = st.lists(_string_body_char(), min_size=0, max_size=12).map("".join)
    return body.map(lambda b: '"' + b + '"')

# ---------- recursive values ----------

def _leaf():
    return st.one_of(
        _num_strategy(),
        _string_strategy(),
        st.sampled_from(["true", "false", "null"]),
    )

_bom = st.one_of(st.nothing(), st.just("\ufeff"))

def _pair(key_st, val_st):
    return st.tuples(key_st, st.just(":"), val_st).map(lambda t: t[0] + t[1] + t[2])

def _make_value(depth_budget):
    # depth_budget controls recursive depth; used to bias near the 1000 limit
    return st.recursive(
        _leaf(),
        lambda children: st.one_of(
            st.lists(children, min_size=0, max_size=4)
              .map(lambda xs: "[" + ",".join(xs) + "]"),
            st.lists(_pair(_string_strategy(), children), min_size=0, max_size=4)
              .map(lambda ps: "{" + ",".join(ps) + "}"),
        ),
        max_leaves=8,
    )

_base_value = _make_value(None)

# ---------- explicit deep nesting near the limit ----------

def _depth_strategy():
    # depths clustered near 1000
    return st.sampled_from([
        0, 1, 2, 5, 100, 500, 990, 998, 999, 1000, 1001, 1002, 1010, 1100,
    ])

def _deep(depth):
    # build a deeply nested array or object string
    return st.tuples(
        st.sampled_from(["[", "{"]),
        st.just(depth),
    ).map(lambda t: (t[0], t[1]))

def _deep_value():
    def build(kind, depth):
        if kind == "[":
            return "[" * depth + "]" * depth
        else:
            return '{"a":' * depth + "0" + "}" * depth

    return st.tuples(st.sampled_from(["[", "{"]), _depth_strategy()).map(
        lambda t: build(t[0], t[1])
    )

# ---------- malformed / near-valid inputs ----------

_malformed = st.sampled_from([
    "",                       # empty input (rejected)
    "   ",
    "[1,]",                   # trailing comma
    '{"a":1,}',               # trailing comma in object
    "[,]",                    # double comma
    "[1,,2]",
    '{"a" 1}',                # missing colon
    '{"a":}',                 # missing value
    "{a:1}",                  # unquoted key
    "'a'",                    # single quotes
    '"unterminated',          # unterminated string
    '"abc',                   
    "-",                      # lone minus (rejected)
    "+1",                     # leading plus (rejected)
    ".5",                     # bare dot (rejected)
    "NaN",                    # rejected
    "Infinity",               # rejected
    "-Infinity",
    '{"a":1',
    "[1,2",
    "tru",
    "fals",
    "nul",
    '[1 2]',
    '{"a":1 "b":2}',
    '"\\ud800"',              # lone surrogate (rejected)
    '"\\uZZZZ"',              # invalid hex escape
    '"\\x41"',                # invalid escape
    "01",                     # leading zero (accepted)
    "1.",                     # trailing dot (accepted)
    "0x10",                   # hex (accepted)
    "1abc",                   # trailing content (accepted)
    "1 2",                    # two top-level values (accepted)
    "\x00",                   # raw NUL
    '"\x00"',                 # NUL inside string (accepted)
    '{"a":1}\x00',
    "\ufeff1",                # BOM + value (accepted)
    "\ufeff[1,2,3]",
    "[" * 1001 + "]" * 1001,  # too deep (rejected)
])

# ---------- combining ----------

def _with_trailing(v):
    return st.tuples(v, st.sampled_from(["", "\x00", "abc", " 1 2", "\n"])).map(
        lambda t: t[0] + t[1]
    )

# ---------- structured noise / mutation for branch coverage ----------

def _mutate_value():
    # Take a valid value and inject structural anomalies to hit parser branches
    base = _base_value
    def mutate(s):
        # pick a random-ish position and inject a structural char
        if len(s) == 0:
            return s
        pos = min(len(s) - 1, max(0, (hash(s) & 0x7fffffff) % len(s)))
        inj = ["[", "]", "{", "}", ",", ":", '"', "\\", "-", ".", "e", "E", "\x00", "\n"]
        c = inj[(hash(s) >> 3) % len(inj)]
        return s[:pos] + c + s[pos:]
    return base.map(mutate)

def _structured_noise():
    # random sequences of JSON structural characters and tokens
    return st.lists(
        st.sampled_from([
            "[", "]", "{", "}", ",", ":", '"', "\\", " ", "\n", "\t",
            "0", "1", "-", ".", "e", "E", "+", "true", "false", "null",
            "\x00", "\ufeff", "\\u", "\\ud800", "\\n", "\\t",
        ]),
        min_size=0, max_size=10,
    ).map("".join)

def _nested_with_content():
    # deep nesting with a leaf value in the middle to exercise value parsing
    def build(kind, depth, leaf):
        if kind == "[":
            return "[" * depth + leaf + "]" * depth
        else:
            return '{"a":' * depth + leaf + "}" * depth
    return st.tuples(
        st.sampled_from(["[", "{"]),
        _depth_strategy(),
        _leaf(),
    ).map(lambda t: build(t[0], t[1], t[2]))

# ---------- NEW: multi-value / whitespace / trailing-garbage generators ----------

_ws = st.one_of(
    st.just(" "),
    st.just("\t"),
    st.just("\n"),
    st.just("\r"),
    st.just("\r\n"),
    st.just("\x0b"),
    st.just("\x0c"),
    st.just(" \t\n\r "),
)

def _ws_list(min_size=0, max_size=3):
    return st.lists(_ws, min_size=min_size, max_size=max_size).map("".join)

def _multi_value():
    # Multiple top-level values separated by whitespace, optionally with
    # trailing garbage. Exercises the top-level loop / trailing-content branch.
    sep = _ws_list(min_size=1, max_size=2)
    tail = st.one_of(
        st.nothing(),
        st.sampled_from(["abc", "\x00", " 1 2", "\n", "garbage", "true", "null"]),
    )
    return st.tuples(
        st.lists(_base_value, min_size=2, max_size=4).map(lambda xs: sep.example() if False else "\n".join(xs)),
        tail,
    ).map(lambda t: t[0] + t[1])

def _multi_value_v2():
    # Simpler, deterministic multi-value generator with varied separators.
    return st.tuples(
        _base_value,
        st.sampled_from([" ", "\n", "\t", "\r\n", "  ", "\x00"]),
        _base_value,
        st.one_of(st.nothing(), st.sampled_from(["abc", " 1", "\x00", "garbage"])),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3])

def _ws_padded():
    # valid value surrounded by varied whitespace (including VT/FF which
    # many parsers accept as whitespace, and some reject).
    return st.tuples(
        _ws_list(min_size=0, max_size=3),
        _base_value,
        _ws_list(min_size=0, max_size=3),
    ).map(lambda t: t[0] + t[1] + t[2])

def _bom_variants():
    # BOM in different positions and repeated.
    return st.tuples(
        st.sampled_from(["\ufeff", "\ufeff\ufeff", ""]),
        _base_value,
        st.sampled_from(["", "\ufeff"]),
    ).map(lambda t: t[0] + t[1] + t[2])

def _literal_prefixes():
    # Partial / near-miss literals to exercise the literal matcher branches.
    return st.sampled_from([
        "t", "tr", "tru", "true", "truex", "true1", "true_",
        "f", "fa", "fal", "fals", "false", "falsex", "false1",
        "n", "nu", "nul", "null", "nullx", "null1",
        "True", "False", "Null", "TRUE", "FALSE", "NULL",
        "[true]", "[false]", "[null]", "[tru]", "[fals]", "[nul]",
        '{"a":true}', '{"a":tru}', '{"a":false}', '{"a":null}',
    ])

def _number_edges():
    # More number edge cases: exponents, signs, leading zeros, huge values.
    return st.sampled_from([
        "0e0", "0E0", "0e+0", "0e-0", "-0e0",
        "00", "000", "0001", "-00", "-0001",
        "1e", "1e+", "1e-", "1E", "1E+", "1E-",
        "1.0e", "1.0e+", "1.0e-",
        "1234567890123456789012345678901234567890",
        "-1234567890123456789012345678901234567890",
        "1.7976931348623157e308",
        "1.7976931348623159e308",
        "2.2250738585072014e-308",
        "4.9e-324", "5e-324",
        "1e-999999", "1e999999",
        "0.0000000000000000000000000000000000000001",
        "-0.0", "0.0", "0.", "-0.", ".0", "-.0",
        "1.e5", "1.e-5", "1.E+5",
    ])

def _string_edges():
    # Strings that poke at escape/decoder edge cases.
    return st.sampled_from([
        '""', '"a"', '"\\""', '"\\\\"', '"\\/"',
        '"\\u0000"', '"\\uFFFF"', '"\\uD800"', '"\\uDC00"',
        '"\\uD800\\uDC00"', '"\\uDBFF\\uDFFF"',
        '"\\uD800x"', '"x\\uDC00"',
        '"\\u"', '"\\u0"', '"\\u00"', '"\\u000"',
        '"\\u000g"', '"\\u00zz"',
        '"\\a"', '"\\v"', '"\\0"', '"\\x"', '"\\x41"',
        '"\\U0041"', '"\\u0041\\u0042"',
        '"\x00"', '"\x01\x02\x03"', '"\x1f"', '"\x7f"',
        '"\u2028"', '"\u2029"', '"\u0080"', '"\u07ff"', '"\u0800"',
        '"' + "a" * 100 + '"',
        '"' + "\\n" * 50 + '"',
        '"' + "\\u0041" * 30 + '"',
    ])

def _container_edges():
    # Structural edge cases for arrays/objects.
    return st.sampled_from([
        "[]", "{}", "[[]]", "[{}]", "{[[]]}", "[{}]",
        "[[]]]", "[[[]]", "{{}}", "{[}]",
        "[1,2,3]", '{"a":1,"b":2}', '{"a":1,"a":2}',
        '{"":1}', '{"":""}', '{"\\u0000":1}',
        '[null]', '[true,false,null]',
        '[1,]', '[1,,]', '[,1]', '[,]',
        '{"a":1,,"b":2}', '{,"a":1}', '{"a":1,"b":}',
        '{"a"::1}', '{"a"  :  1}', '{ "a" : 1 }',
        '[ 1 , 2 , 3 ]', '[1,\n2,\n3]',
        '{"a":1,"b":{"c":[1,2,{"d":null}]}}',
        '[[[[[[[[[[1]]]]]]]]]]',
        '{"a":{"a":{"a":{"a":{"a":1}}}}}',
    ])

def _nul_and_control_sprinkle():
    # valid value with control chars spliced in at boundaries.
    return st.tuples(
        st.sampled_from(["", "\x00", "\x01", "\x1f", "\x7f", "\n", "\t"]),
        _base_value,
        st.sampled_from(["", "\x00", "\x01", "\x1f", "\x7f", "\n", "\t"]),
    ).map(lambda t: t[0] + t[1] + t[2])

_top = st.one_of(
    _bom.map(lambda b: b) .flatmap(lambda b: _base_value.map(lambda v: b + v)),
    _base_value,
    _deep_value(),
    _malformed,
    _with_trailing(_base_value),
    _with_trailing(_deep_value()),
    _mutate_value(),
    _structured_noise(),
    _nested_with_content(),
    _multi_value_v2(),
    _ws_padded(),
    _bom_variants(),
    _literal_prefixes(),
    _number_edges(),
    _string_edges(),
    _container_edges(),
    _nul_and_control_sprinkle(),
)

strategy = _top
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 76.99,
  "region_coverage_pct": 94.6
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.