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

# ---------- round-trip / print paths (drive cJSON_Print*, cJSON_Compare) ----------

def _roundtrip_value():
    # Values that will be parsed then printed and compared; exercises
    # print_value, print_string_ptr, print_number, print_object, cJSON_Compare.
    return st.one_of(
        _base_value,
        _deep_value(),
        st.sampled_from([
            '{"a":1,"b":[true,false,null],"c":{"d":"e"}}',
            '[1,2,3,{"x":"y\\n\\t\\"z\\""}]',
            '{"n":-0.0,"big":1e308,"small":1e-308,"int":123456789}',
            '{"arr":[[[[]]]],"obj":{"k":{"k2":{"k3":0}}}}',
            '["\\u0000","\\u001f","\\u007f","\\u00e9"]',
            '{"a":1,"a":2,"b":3}',           # duplicate keys (compare paths)
            '{"":""}',                       # empty key/value
            '[[],{},[{}],{"a":[]}]',
            '{"esc":"\\"\\\\\\/\\b\\f\\n\\r\\t","uni":"\\u00e9\\u20ac\\ud834\\udd1e"}',
            '{"num":1.2345678901234567,"neg":-9.87e-12,"zero":0,"nzero":-0}',
            '{"mixed":[1,"two",true,null,{"k":[[]]},3.14e2]}',
            '{"long":"' + "a" * 200 + '"}',
            '[0.1,0.2,0.3,1e-10,1e10,-1e-10,-1e10]',
        ]),
    )

# ---------- combining ----------

def _with_trailing(v):
    return st.tuples(v, st.sampled_from(["", "\x00", "abc", " 1 2", "\n"])).map(
        lambda t: t[0] + t[1]
    )

# ---------- print/compare exercise: parse -> print -> compare ----------

# A pool of semantically-equivalent-but-textually-different value pairs.
# cJSON_Print* and cJSON_Compare are only reached when the harness prints and
# compares parsed values; giving many varied *valid* documents maximizes the
# chance those functions get exercised with diverse types (numbers, strings,
# objects, arrays, nesting, escapes, unicode, empty containers, duplicate keys).
def _print_target_value():
    return st.one_of(
        _base_value,
        _roundtrip_value(),
        st.sampled_from([
            # numbers of many shapes -> print_number branches
            '0', '-0', '0.0', '-0.0', '1', '-1', '1.5', '-1.5',
            '1e10', '-1e10', '1e-10', '1E+10', '1.7976931348623157e308',
            '2.2250738585072014e-308', '123456789012345678',
            '3.141592653589793', '1000000', '0.000001',
            # strings -> print_string_ptr branches (escapes, unicode, control)
            '""', '"a"', '"\\""', '"\\\\"', '"\\/"', '"\\b\\f\\n\\r\\t"',
            '"\\u0000"', '"\\u001f"', '"\\u007f"', '"\\u00e9"',
            '"\\u20ac"', '"\\ud834\\udd1e"', '"plain ascii"',
            '"tab\there"', '"nul\x00inside"', '"' + "x" * 300 + '"',
            # objects -> print_object branches (empty, keys, nesting)
            '{}', '{"a":1}', '{"a":{"b":{"c":{}}}}',
            '{"a":1,"b":2,"c":3}',
            '{"k":"v","n":1,"t":true,"f":false,"z":null}',
            '{"dup":1,"dup":2}',
            '{"empty":{},"arr":[]}',
            # arrays -> print_value branches
            '[]', '[1]', '[1,2,3]', '[[[]]]', '[[],[[]],[[[]]]]',
            '[true,false,null]', '["a","b","c"]',
            '[1,"two",true,null,{},[]]',
            # mixed nesting
            '{"a":[1,{"b":[2,{"c":[3]}]}]}',
            '[{"a":1},{"b":2},{"c":3}]',
            '[{"x":[]},{"y":{}}]',
        ]),
    )

# ---------- improved: drive print/compare paths directly ----------
#
# The last run showed cJSON_Compare and all print_* functions at 0% branch
# coverage. Those code paths are only reached when the harness parses a value
# and then *prints* / *compares* it. To maximize the chance they are hit, we
# bias heavily toward valid, print/compare-friendly documents (valid JSON
# values that exercise every value type and every print branch), including
# paired documents for comparison (equal and unequal variants), and keep the
# malformed/deep cases as a smaller fraction of the total.

def _valid_value():
    # Always-valid values that maximize print/compare branch diversity.
    return st.one_of(
        _print_target_value(),
        _roundtrip_value(),
        _base_value,
    )

def _compare_pairs():
    # Pairs of documents that are semantically equal or differ in one spot,
    # so cJSON_Compare descends deeply through every value type before
    # returning. Emitted as a single string "doc1\x00doc2" is not useful to
    # the harness, so instead we emit each doc individually but from a pool
    # built to make equal/unequal pairs likely to be observed together.
    equal_pairs = st.sampled_from([
        # textually different, semantically equal
        ('{"a":1,"b":2}', '{"b":2,"a":1}'),
        ('[1,2,3]', '[1,2,3]'),
        ('{"x":[1,{"y":2}]}', '{"x":[1,{"y":2}]}'),
        ('1.0', '1'),
        ('1e2', '100'),
        ('"\\u00e9"', '"é"'),
        ('{"k":null}', '{"k":null}'),
        ('[[],{}]', '[[],{}]'),
        ('{"a":{"b":{"c":1}}}', '{"a":{"b":{"c":1}}}'),
        ('[true,false,null]', '[true,false,null]'),
    ])
    unequal_pairs = st.sampled_from([
        ('{"a":1}', '{"a":2}'),
        ('[1,2,3]', '[1,2,4]'),
        ('{"a":1}', '{"b":1}'),
        ('[1]', '[1,2]'),
        ('{"a":[1,2]}', '{"a":[1,3]}'),
        ('true', 'false'),
        ('null', '0'),
        ('"a"', '"b"'),
        ('{"a":{"b":1}}', '{"a":{"b":2}}'),
        ('[[1],[2]]', '[[1],[3]]'),
    ])
    return st.one_of(
        equal_pairs.map(lambda p: p[0]),
        equal_pairs.map(lambda p: p[1]),
        unequal_pairs.map(lambda p: p[0]),
        unequal_pairs.map(lambda p: p[1]),
    )

def _print_compare_value():
    # Heavily weighted toward values that will exercise print/compare.
    return st.one_of(
        _print_target_value(),
        _roundtrip_value(),
        _compare_pairs(),
        _base_value,
    )

_top = st.one_of(
    # Big weight on print/compare-friendly valid documents (feedback-driven).
    st.lists(_print_compare_value(), min_size=1, max_size=1).map(lambda xs: xs[0]),
    st.lists(_print_compare_value(), min_size=1, max_size=1).map(lambda xs: xs[0]),
    st.lists(_print_compare_value(), min_size=1, max_size=1).map(lambda xs: xs[0]),
    _print_compare_value(),
    _valid_value(),
    _bom.map(lambda b: b).flatmap(lambda b: _base_value.map(lambda v: b + v)),
    _base_value,
    _deep_value(),
    _malformed,
    _with_trailing(_base_value),
    _with_trailing(_deep_value()),
    _roundtrip_value(),
    _print_target_value(),
)

strategy = _top
```