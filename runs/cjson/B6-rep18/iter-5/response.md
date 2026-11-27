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


# ---------- mutation-based fuzzing of valid documents ----------

_MUT_BYTES = st.sampled_from(list('{}[],:"\\0123456789.eE+-truefalsn \t\n\r\x00'))


def _mutate(s):
    """Apply 1-3 random small mutations to a valid JSON document."""
    def _apply(draw):
        out = list(s)
        n = draw(st.integers(min_value=1, max_value=3))
        for _ in range(n):
            op = draw(st.integers(min_value=0, max_value=2))
            if not out:
                out.append(draw(_MUT_BYTES))
                continue
            pos = draw(st.integers(min_value=0, max_value=len(out)))
            if op == 0:  # insert
                out.insert(pos, draw(_MUT_BYTES))
            elif op == 1 and pos < len(out):  # delete
                del out[pos]
            elif pos < len(out):  # replace
                out[pos] = draw(_MUT_BYTES)
        return "".join(out)
    return st.composite(_apply)()


_mutated = _json_value.flatmap(_mutate)


# ---------- top-level strategy ----------

_top = st.one_of(
    _json_value,
    _mutated,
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


strategy = st.one_of(
    _top,
    # top-level scalars with surrounding whitespace (parser must trim)
    _ws.flatmap(lambda a: _json_value.flatmap(
        lambda v: _ws.map(lambda b: a + v + b))),
    # UTF-8 BOM prefix variants on otherwise valid documents
    _json_value.map(lambda v: "\ufeff" + v),
    # trailing NUL / control bytes after a valid document
    _json_value.flatmap(lambda v: st.sampled_from(
        ["\x00", "\x01", "\x1f", "\n\x00"]).map(lambda suf: v + suf)),
    # raw (unescaped) control chars inside string literals
    st.lists(
        st.one_of(_SAFE, _CTRL, _NUL), max_size=8
    ).map(lambda cs: '"' + "".join(cs) + '"'),
    # truncated valid documents (prefix cut at a random point)
    _json_value.flatmap(lambda v: st.integers(
        min_value=0, max_value=len(v)).map(lambda k: v[:k]) if v else st.just("")),
    # improve_strategy: targeted boundary fuzzing of the parser's hard limits
    # (nesting depth around 1000, long strings, huge numbers, many elements)
    st.one_of(
        # nesting depth swept tightly around the typical 1000 limit
        st.integers(min_value=995, max_value=1005).flatmap(
            lambda d: st.sampled_from([
                "[" * d + "0" + "]" * d,
                "[" * d + "]" * d,
                '{"a":' * d + "0" + "}" * d,
                '{"a":' * d + '""' + "}" * d,
            ])
        ),
        # very long string bodies (length boundary)
        st.integers(min_value=0, max_value=3).flatmap(
            lambda k: st.integers(min_value=0, max_value=2000).map(
                lambda n: '"' + ("x" * n) + '"')
        ),
        # long arrays/objects (element-count boundary)
        st.integers(min_value=0, max_value=2000).flatmap(
            lambda n: st.sampled_from([
                "[" + ",".join(["0"] * n) + "]",
                "[" + ",".join(['"k"'] * n) + "]",
            ])
        ),
        # numeric extremes: very long integer/fraction digit runs
        st.integers(min_value=1, max_value=400).flatmap(
            lambda n: st.sampled_from([
                "9" * n,
                "-" + "9" * n,
                "0." + "1" * n,
                "1e" + "9" * n,
                "1e-" + "9" * n,
            ])
        ),
        # whitespace-only and whitespace-padded edge cases
        st.text(alphabet=" \t\n\r", min_size=0, max_size=64),
        # empty containers with varied internal whitespace
        st.sampled_from([
            "{}", "[]", "{ }", "[ ]", "{\n}", "[\t]",
            '{"":""}', '{" ":" "}',
        ]),
    ),
)
```