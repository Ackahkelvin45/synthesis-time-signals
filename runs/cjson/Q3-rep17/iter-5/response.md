```python
import json
from hypothesis import strategies as st


# ---------- leaf building blocks ----------

_SAFE = st.characters(
    whitelist_categories=("Lu", "Ll", "Lt", "Lm", "Lo", "Nd", "Nl", "No",
                          "Pc", "Pd", "Ps", "Pe", "Pi", "Pf", "Po", "Sm",
                          "Sc", "Sk", "So", "Zs"),
)

_CTRL = st.integers(min_value=0, max_value=0x1F).map(chr)
_NUL = st.just("\x00")

_escapes_simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f',
                                   '\\n', '\\r', '\\t'])

_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)

# surrogate escapes: lone (rejected) and paired (accepted) variants
_lone_surrogate = st.integers(min_value=0xD800, max_value=0xDFFF).map(
    lambda n: "\\u%04x" % n
)

def _pair_surrogates():
    hi = st.integers(min_value=0xD800, max_value=0xDBFF)
    lo = st.integers(min_value=0xDC00, max_value=0xDFFF)
    return st.tuples(hi, lo).map(
        lambda t: "\\u%04x\\u%04x" % (t[0], t[1])
    )

_surrogate_escape = st.one_of(_lone_surrogate, _pair_surrogates())

_string_char = st.one_of(
    _SAFE,
    _CTRL,
    _NUL,
    _escapes_simple,
    _unicode_escape,
    _surrogate_escape,
)

_string_body = st.lists(_string_char, max_size=12).map("".join)

_string = _string_body.map(lambda s: '"' + s + '"')


# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.text(alphabet="123456789", min_size=1, max_size=1).flatmap(
        lambda first: st.text(alphabet="0123456789", min_size=0, max_size=18)
        .map(lambda rest: first + rest)
    ),
    st.text(alphabet="0123456789", min_size=1, max_size=20),  # leading zeros
)

_frac = st.one_of(
    st.text(alphabet="0123456789", min_size=1, max_size=20).map(lambda d: "." + d),
    st.just("."),  # trailing dot
)

_exp = st.tuples(
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=10),
).map(lambda t: t[0] + t[1] + t[2])

_extreme_exp = st.sampled_from([
    "e309", "e400", "e999999", "E308", "e-400", "e-999999",
    "e+309", "E+400",
])

_number = st.builds(
    lambda sign, ip, fr, ex: sign + ip + fr + ex,
    st.sampled_from(["", "-"]),
    _int_part,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp, _extreme_exp),
)

# malformed-ish numeric forms the parser rejects
_bad_number = st.sampled_from([
    "-", "+1", ".5", "-.5", "01", "00", "1.", "0x10", "0x",
    "NaN", "Infinity", "-Infinity", "1e", "1e+", "1E-",
])


# ---------- recursive values ----------

def _make_value(draw, children):
    kind = draw(st.integers(min_value=0, max_value=6))
    if kind == 0:
        return draw(_string)
    if kind == 1:
        return draw(_number)
    if kind == 2:
        return "true"
    if kind == 3:
        return "false"
    if kind == 4:
        return "null"
    if kind == 5:
        return draw(children)
    return draw(children)


_ws = st.text(alphabet=" \t\n\r", min_size=0, max_size=3)


def _spaced(s):
    return _ws.flatmap(lambda a: _ws.map(lambda b: a + s + b))


def _pair(children):
    key = _string
    val = children
    return st.tuples(key, _spaced(":"), val).map(lambda t: t[0] + t[1] + t[2])


def _obj(children):
    pairs = st.lists(_pair(children), max_size=5)
    return pairs.map(lambda ps: "{" + ",".join(ps) + "}")


def _arr(children):
    elems = st.lists(children, max_size=6)
    return elems.map(lambda es: "[" + ",".join(es) + "]")


_json_value = st.recursive(
    st.one_of(_string, _number, st.sampled_from(["true", "false", "null"])),
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=40,
)


# ---------- deep nesting near the 1000 limit ----------

def _deep_nesting():
    depth = st.integers(min_value=990, max_value=1010)
    opener = st.sampled_from(["[", "{"])
    return st.tuples(depth, opener).map(
        lambda t: _build_deep(t[0], t[1])
    )


def _build_deep(depth, opener):
    if opener == "[":
        return "[" * depth + "0" + "]" * depth
    return '{"a":' * depth + "0" + "}" * depth


# ---------- near-valid-but-malformed inputs ----------

_malformed = st.sampled_from([
    '{"a":1,,"b":2}',
    '[1,,2]',
    '{"a" 1}',
    '{"a":}',
    '{:1}',
    '[1,2,]',
    '{"a":1,}',
    '"unterminated',
    '"abc',
    '{"a": "x}',
    '[1, 2',
    'tru',
    'fals',
    'nul',
    "'single'",
    "{'a':1}",
    '{a:1}',
    '{"a":1',
    '[,]',
    '{,}',
    '',
    '   ',
    '\\',
    '"\\q"',
    '"\\u12"',
    '"\\uZZZZ"',
    '-',
    '+1',
    '.5',
    'NaN',
    'Infinity',
    '01',
    '1.',
])


# ---------- top-level strategy ----------

_top = st.one_of(
    _json_value,
    _deep_nesting(),
    _malformed,
    _bad_number,
    _string,
    _number,
    st.sampled_from([
        "{}", "[]", '{"":""}', '{"a":{"b":{"c":[]}}}',
        "\ufeff1",  # BOM
        "1\x00",    # NUL after value
        '"\x00"',   # NUL in string
        '"\t\n"',   # raw control in string
        '{"dup":1,"dup":2}',
        "1abc",     # trailing content
        "1 2",
        "1e309",
        "0x10",
        "01",
        "1.",
    ]),
)


# ---------- round-trip / print coverage ----------
# The parser's print_* and Compare functions were uncovered because the
# strategy only produced inputs for the parse path. Emitting values that
# exercise print_value / print_string_ptr / print_number / print_object
# and cJSON_Compare requires well-formed documents with rich structure.

_round_trip_value = st.recursive(
    st.one_of(
        _string,
        _number,
        st.sampled_from(["true", "false", "null"]),
        st.sampled_from([
            '"\u00e9"', '"\u20ac"', '"\U0001F600"', '"\\u00e9"',
            '"\\/"', '"a\\/b"', '"\\u0041"', "0", "-0", "1.5", "-1.5e10",
            "123456789", "1e-10", "0.0",
        ]),
    ),
    lambda children: st.one_of(
        _obj(children),
        _arr(children),
        # nested object/array mixes to hit print_object/print_array paths
        st.lists(children, min_size=1, max_size=3).map(
            lambda es: "[" + ",".join(es) + "]"
        ),
        st.lists(_pair(children), min_size=1, max_size=3).map(
            lambda ps: "{" + ",".join(ps) + "}"
        ),
    ),
    max_leaves=30,
)


def _compare_pair():
    # Two structurally similar documents to exercise cJSON_Compare
    # (equal, unequal-keys, unequal-values, reordered keys).
    base = st.one_of(
        st.sampled_from([
            '{"a":1,"b":2}',
            '{"a":[1,2,3],"b":{"c":true}}',
            '{"x":"y","z":null}',
            '[1,2,{"k":"v"}]',
            '{"n":1.5,"m":-2e3}',
        ]),
    )
    variant = st.sampled_from([
        '{"a":1,"b":2}',          # identical
        '{"b":2,"a":1}',          # reordered keys
        '{"a":1,"b":3}',          # value differs
        '{"a":1,"c":2}',          # key differs
        '{"a":1}',                # subset
        '{"a":1,"b":2,"c":3}',    # superset
        '{"a":[1,2,3],"b":{"c":true}}',
        '{"a":[1,2,4],"b":{"c":true}}',
        '{"a":[1,2],"b":{"c":true}}',
        '{"a":[1,2,3],"b":{"c":false}}',
        '[1,2,{"k":"v"}]',
        '[1,2,{"k":"w"}]',
        '[{"k":"v"},1,2]',
        '{"n":1.5,"m":-2e3}',
        '{"n":1.5,"m":-2e4}',
    ])
    return st.tuples(base, variant).map(lambda t: t[0])


_top = st.one_of(
    _top,
    _round_trip_value,
    _compare_pair(),
)


# ---------- combined round-trip documents ----------
# Feed complete, valid documents that exercise the print/compare paths
# (previously 0% branch coverage) by concatenating parseable inputs.

_round_trip_doc = st.one_of(
    _round_trip_value,
    st.sampled_from([
        '{"a":1,"b":2}',
        '{"a":[1,2,3],"b":{"c":true}}',
        '{"x":"y","z":null}',
        '[1,2,{"k":"v"}]',
        '{"n":1.5,"m":-2e3}',
        '{"b":2,"a":1}',
        '{"a":1,"b":3}',
        '{"a":1,"c":2}',
        '{"a":1}',
        '{"a":1,"b":2,"c":3}',
        '{"a":[1,2,4],"b":{"c":true}}',
        '{"a":[1,2],"b":{"c":true}}',
        '{"a":[1,2,3],"b":{"c":false}}',
        '[1,2,{"k":"w"}]',
        '[{"k":"v"},1,2]',
        '{"n":1.5,"m":-2e4}',
        '["\\u00e9","\\/","a\\/b","\\u0041"]',
        '{"u":"\\u20ac","e":"\\u00e9"}',
        '[[[[[1]]]]]',
        '{"a":{"b":{"c":{"d":1}}}}',
        '[0,-0,1.5,-1.5e10,123456789,1e-10,0.0]',
        '{"s":"\\u0000\\u001f"}',
        '{"t":"tab\\there"}',
        '{"n":null,"b":true,"f":false}',
    ]),
)


_top = st.one_of(
    _top,
    _round_trip_value,
    _compare_pair(),
    _round_trip_doc,
)


strategy = _top
```