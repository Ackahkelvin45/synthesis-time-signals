```python
from hypothesis import strategies as st
import json

# ---------- building blocks ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    uni = st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet=_hex, min_size=4, max_size=4),
    )
    return st.one_of(simple, uni)

def _safe_char():
    # printable ASCII excluding quote and backslash
    return st.characters(
        blacklist_categories=("Cs", "Cc"),
        blacklist_characters='"\\',
    )

# string body: mix of safe chars, escapes, control bytes, NUL
_string_body = st.recursive(
    st.one_of(
        _safe_char(),
        _esc(),
        st.sampled_from(["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"]),
    ),
    lambda children: st.one_of(
        st.lists(children, min_size=1, max_size=8).map("".join),
    ),
    max_leaves=20,
)

def _string():
    return st.builds(lambda body: '"' + body + '"', _string_body)

# numbers: valid and edge cases
_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda s: "-" + s, st.just("0")),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=-(10**18), max_value=-1).map(str),
    # leading zeros (accepted by parser)
    st.builds(lambda d, r: "0" + d + r,
              st.sampled_from("0123456789"),
              st.text(alphabet="0123456789", max_size=5)),
    # hex (accepted)
    st.builds(lambda s: "0x" + s,
              st.text(alphabet=_hex, min_size=1, max_size=8)),
)

_frac = st.one_of(
    st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6)),
    st.just("."),  # trailing dot accepted
)

_exp = st.builds(
    lambda e, s, d: e + s + d,
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=4),
)

def _number():
    base = _int_part
    with_frac = st.tuples(base, _frac).map(lambda t: t[0] + t[1])
    with_exp = st.tuples(base, _exp).map(lambda t: t[0] + t[1])
    both = st.tuples(base, _frac, _exp).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(base, with_frac, with_exp, both)

# extreme magnitudes
_extreme_numbers = st.sampled_from([
    "1e309", "-1e309", "1e999999", "-1e999999",
    "1.7976931348623157e309",
    "1e-999999", "-1e-999999",
    "0e0", "0.0e0",
    "123456789012345678901234567890",
])

# malformed number-ish
_bad_numbers = st.sampled_from([
    "-", "+1", ".5", "-.5", "01", "00", "1e", "1e+", "1e-",
    "--1", "+-1", "1.2.3", "0x", "0xG", "1..2",
])

# ---------- recursive value ----------

def _value_strategy(depth_children):
    return st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
        depth_children,
    )

def _ws():
    return st.text(alphabet=" \t\n\r", max_size=3)

def _pair(value_strat):
    return st.tuples(_string(), _ws(), st.just(":"), _ws(), value_strat).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

def _obj(value_strat):
    empty = st.just("{}")
    nonempty = st.tuples(
        st.just("{"),
        st.lists(_pair(value_strat), min_size=1, max_size=6).map(lambda ps: ",".join(ps)),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(empty, nonempty)

def _arr(value_strat):
    empty = st.just("[]")
    nonempty = st.tuples(
        st.just("["),
        st.lists(value_strat, min_size=1, max_size=6).map(lambda xs: ",".join(xs)),
        st.just("]"),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(empty, nonempty)

# recursive with modest default depth
_value = st.recursive(
    st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
    ),
    lambda children: st.one_of(_obj(children), _arr(children)),
    max_leaves=40,
)

# ---------- depth-targeted generator near 1000 ----------

def _deep(depth, opener, closer):
    return st.just(opener * depth + "0" + closer * depth)

_deep_arrays = st.integers(min_value=990, max_value=1005).map(
    lambda d: "[" * d + "0" + "]" * d
)
_deep_objects = st.integers(min_value=990, max_value=1005).map(
    lambda d: '{"a":' * d + "0" + "}" * d
)

# ---------- malformed "near valid" ----------

_malformed = st.sampled_from([
    '{"a":1,}',           # trailing comma in obj
    '[1,2,]',             # trailing comma in arr
    '{"a" 1}',            # missing colon
    '{"a":}',             # missing value
    '[,]',                # double comma
    '[1,,2]',             # double comma
    '{"a":1,, }',
    '"unterminated',      # unterminated string
    "'single'",           # single quotes
    '{a:1}',              # unquoted key
    '{"a":1',             # unterminated obj
    '[1,2',               # unterminated arr
    '{"a":"\\ud800"}',    # lone surrogate
    '{"a":"\\uZZZZ"}',    # invalid escape
    '{"a":"\\q"}',        # invalid escape
    'NaN',
    'Infinity',
    '-Infinity',
    'tru',
    'nul',
    '',
    '   ',
    '\x00',
    '\ufeff{"a":1}',      # BOM prefix (accepted)
    '1abc',               # trailing content (accepted)
    '1 2',                # two values (accepted)
    '\x00{"a":1}',        # NUL prefix
    '{"a":1}\x00',        # NUL suffix
])

# ---------- top-level combination ----------

_ws_top = st.text(alphabet=" \t\n\r", max_size=4)

def _with_ws(s):
    return st.tuples(_ws_top, st.just(s), _ws_top).map(lambda t: t[0] + t[1] + t[2])

# improved fuzzer: adds grammar-aware structured mutations and boundary-depth
# generators to exercise more parser paths (empty containers, mixed nesting,
# boundary depths around a typical limit, and structural truncations).

def _boundary_deep():
    # deep nesting at and around a presumed depth limit, with mixed brackets
    kinds = st.sampled_from(['[', '{"a":'])
    closers = st.sampled_from([']', '}'])
    d = st.integers(min_value=1, max_value=1100)
    return st.builds(
        lambda d, o, c, tail: (o * d) + "0" + (c * d) + tail,
        d,
        kinds,
        closers,
        st.sampled_from(['', ',', ']', '}', 'x', '{"a":', '[1,']),
    )

def _structured_mutation():
    # take a valid value and apply a structural mutation
    def mutate(v, kind):
        if kind == 0 and len(v) > 0:
            return v[: len(v) // 2]
        if kind == 1 and len(v) > 0:
            i = len(v) // 2
            return v[:i] + v[i + 1:]
        if kind == 2 and len(v) > 0:
            return v + v[:1]
        if kind == 3:
            return v + ",\x00"
        if kind == 4 and len(v) > 1:
            return v[:-1]
        return v
    return st.tuples(_value, st.integers(min_value=0, max_value=4)).map(
        lambda t: mutate(t[0], t[1])
    )

def _empty_containers():
    return st.sampled_from([
        '{}', '[]', '[[[[[]]]]]', '{"a":{}}', '{"a":[]}',
        '[{}]', '[[]]', '{"":""}', '{"":[]}', '[[],{}]',
    ])

# grammar-aware generator that produces well-formed JSON with randomized
# whitespace, escapes, key variety, and mixed nesting — exercises the full
# valid-input code path rather than just the shallow _value recursion.
def _json_value(depth):
    if depth <= 0:
        return st.one_of(
            _string(),
            _number(),
            _extreme_numbers,
            st.sampled_from(["true", "false", "null"]),
        )
    leaf = st.one_of(
        _string(),
        _number(),
        _extreme_numbers,
        st.sampled_from(["true", "false", "null"]),
    )
    obj = st.tuples(
        st.just("{"),
        st.lists(
            st.tuples(
                _string(), _ws(), st.just(":"), _ws(), _json_value(depth - 1)
            ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
            min_size=0, max_size=4,
        ).map(lambda ps: ",".join(ps)),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2])
    arr = st.tuples(
        st.just("["),
        st.lists(_json_value(depth - 1), min_size=0, max_size=4).map(
            lambda xs: ",".join(xs)
        ),
        st.just("]"),
    ).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(leaf, obj, arr)

_json_doc = _json_value(4)

# NEW: targeted deep-but-valid JSON documents with mixed nesting that stay
# balanced, to exercise depth accounting on well-formed input at large depths.
def _deep_balanced():
    d = st.integers(min_value=500, max_value=1005)
    style = st.integers(min_value=0, max_value=3)
    def build(d, style):
        if style == 0:
            return "[" * d + "0" + "]" * d
        if style == 1:
            return '{"a":' * d + "0" + "}" * d
        if style == 2:
            # alternating array/object nesting
            opens = []
            closes = []
            for i in range(d):
                if i % 2 == 0:
                    opens.append("[")
                    closes.append("]")
                else:
                    opens.append('{"a":')
                    closes.append("}")
            return "".join(opens) + "0" + "".join(reversed(closes))
        # object wrapping array wrapping object...
        opens = []
        closes = []
        for i in range(d):
            if i % 2 == 0:
                opens.append('{"a":')
                closes.append("}")
            else:
                opens.append("[")
                closes.append("]")
        return "".join(opens) + "0" + "".join(reversed(closes))
    return st.tuples(d, style).map(lambda t: build(t[0], t[1]))

strategy = st.one_of(
    _value,
    _json_doc,
    _deep_arrays,
    _deep_objects,
    _deep_balanced(),
    _boundary_deep(),
    _structured_mutation(),
    _empty_containers(),
    _malformed,
    _bad_numbers,
    # valid value with surrounding whitespace
    st.tuples(_ws_top, _value, _ws_top).map(lambda t: t[0] + t[1] + t[2]),
    # valid value followed by junk (accepted: parser stops)
    st.tuples(_value, st.sampled_from(['abc', '\x00', ' 2', 'xyz', '\n'])).map(
        lambda t: t[0] + t[1]
    ),
    # valid value with NUL after
    st.tuples(_value, st.just("\x00")).map(lambda t: t[0] + t[1]),
    # nested value combined with malformed junk to exercise error paths
    st.tuples(_value, st.sampled_from([
        ',', '}', ']', ':', '"', '\\', '}', ',,', '{"a":', '[1,',
    ])).map(lambda t: t[0] + t[1]),
    # deep nesting with trailing junk to exercise depth-limit + error paths
    st.tuples(
        st.integers(min_value=1, max_value=1005),
        st.sampled_from(['[', '{"a":']),
        st.sampled_from(['', ',', '}', ']', 'x', '{"a":', '[1,']),
    ).map(lambda t: (t[1] * t[0]) + '0' + t[2]),
)
```