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


# ---------- improved: richer structured fuzzing of the recursive grammar ----------

# Objects/arrays with whitespace, trailing commas, empty containers, and
# varied key forms exercise more of the parser's container/whitespace logic.
def _rich_pair(children):
    key = st.one_of(
        _string,
        st.just('""'),
        st.text(alphabet="abcXYZ019_ ", min_size=0, max_size=6)
        .map(lambda s: '"' + s + '"'),
    )
    return st.tuples(key, _spaced(":"), children).map(
        lambda t: t[0] + t[1] + t[2]
    )


def _rich_obj(children):
    pairs = st.lists(_rich_pair(children), max_size=6)
    trailing = st.sampled_from(["", ","])
    return st.tuples(pairs, trailing).map(
        lambda t: "{" + ",".join(t[0]) + t[1] + "}"
    )


def _rich_arr(children):
    elems = st.lists(_spaced(children) if False else children, max_size=8)
    trailing = st.sampled_from(["", ","])
    return st.tuples(elems, trailing).map(
        lambda t: "[" + ",".join(t[0]) + t[1] + "]"
    )


_rich_value = st.recursive(
    st.one_of(
        _string,
        _number,
        st.sampled_from(["true", "false", "null"]),
        st.just(""),
    ),
    lambda children: st.one_of(_rich_obj(children), _rich_arr(children)),
    max_leaves=50,
)

# Whitespace-padded top-level value (leading/trailing ws around a full value).
_padded_value = _spaced(_json_value) if False else st.tuples(
    _ws, _json_value, _ws
).map(lambda t: t[0] + t[1] + t[2])

# Deep-ish nesting with padding and an empty container at the bottom.
def _deep_padded():
    depth = st.integers(min_value=1, max_value=200)
    opener = st.sampled_from(["[", "{"])
    return st.tuples(depth, opener).map(
        lambda t: _build_deep_padded(t[0], t[1])
    )


def _build_deep_padded(depth, opener):
    if opener == "[":
        return "[" * depth + "]" * depth
    return '{"k":' * depth + "null" + "}" * depth


# ---------- improved: mutation of valid JSON to reach parser edge cases ----------

def _mutate(s):
    """Apply a single textual mutation to a valid JSON string."""
    n = len(s)
    if n == 0:
        return s
    pos = None
    # position chosen deterministically from content to stay pure
    pos = sum(ord(c) for c in s) % n
    kind = (sum(ord(c) for c in s) // max(n, 1)) % 6
    if kind == 0:  # delete a char
        return s[:pos] + s[pos + 1:]
    if kind == 1:  # duplicate a char
        return s[:pos] + s[pos] + s[pos:]
    if kind == 2:  # replace with a bracket
        return s[:pos] + "[]{}"[pos % 4] + s[pos + 1:]
    if kind == 3:  # inject a comma
        return s[:pos] + "," + s[pos:]
    if kind == 4:  # inject a colon
        return s[:pos] + ":" + s[pos:]
    return s[:pos] + '"' + s[pos:]  # inject a quote


_mutated = _json_value.map(_mutate)


_top = st.one_of(
    _top,
    _rich_value,
    _padded_value,
    _deep_padded(),
    _mutated,
)


strategy = _top

# improve_strategy: add a multi-mutation generator that applies several
# textual mutations to valid JSON, reaching deeper parser edge cases that
# single mutations miss (e.g. combined structural + lexical corruption).
def _multi_mutate(s):
    for _ in range(3):
        s = _mutate(s)
        if not s:
            break
    return s


_multi_mutated = _json_value.map(_multi_mutate)

strategy = st.one_of(strategy, _multi_mutated)
```