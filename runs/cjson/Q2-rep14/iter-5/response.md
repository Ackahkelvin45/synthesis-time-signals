```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", " \t\n\r "])

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='\\"',
)

def _string_atom():
    return st.one_of(
        st.text(_safe_chars, min_size=0, max_size=8),
        st.sampled_from([
            "", "a", "abc", "hello world", "ünïcødé", "日本語",
            "line\nbreak", "tab\there", "nul\x00byte", "\x01\x02\x1f",
            "quote\"inside", "back\\slash",
        ]),
    )

def _escape():
    return st.one_of(
        st.sampled_from([
            '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
            "\\u0000", "\\u0001", "\\u001f", "\\u0041", "\\u00e9",
            "\\uFFFF", "\\uD83D\\uDE00", "\\uD800", "\\uDC00",
            "\\uD83D", "\\uDE00", "\\uD800\\uD800",
            "\\uabcd", "\\uABCD", "\\u1234",
        ]),
    )

def _string_piece():
    return st.one_of(_string_atom(), _escape())

def _string():
    return st.lists(_string_piece(), max_size=5).map(lambda parts: '"' + "".join(parts) + '"')

# ---------- numbers ----------

def _number():
    ints = st.sampled_from([
        "0", "-0", "1", "-1", "42", "-42", "1234567890",
        "01", "-01", "007", "00",
        "9223372036854775807", "-9223372036854775808",
        "18446744073709551616", "99999999999999999999999999999",
    ])
    fracs = st.sampled_from([
        ".0", ".5", ".123", ".", "1.", ".000", "-.5", ".e5",
    ])
    exps = st.sampled_from([
        "e0", "E0", "e+1", "e-1", "e10", "E+308", "e-308",
        "e309", "e999", "e-999", "e01", "e+000",
    ])
    hexnum = st.sampled_from(["0x10", "0xDEAD", "0x", "-0x1f", "0X1F"])
    weird = st.sampled_from([
        "+1", "-", ".5", "NaN", "Infinity", "-Infinity", "1e", "1e+", "1.2.3",
        "--1", "1-2", "1 2",
    ])

    def build(t):
        base, frac, exp = t
        return base + frac + exp

    normal = st.tuples(ints, fracs, exps).map(build)
    return st.one_of(normal, ints, hexnum, weird)

# ---------- literals ----------

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

def _key():
    return _string()

def _pair():
    return st.tuples(_key(), _ws, st.sampled_from([":", "", "::"]), _ws, st.deferred(lambda: _value)).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

def _obj():
    def build(parts):
        if parts is None:
            return "{}"
        inner, trailing = parts
        body = ",".join(inner)
        if trailing:
            body = body + ","
        return "{" + body + "}"
    return st.one_of(
        st.just("{}"),
        st.tuples(
            st.lists(_pair(), min_size=1, max_size=4),
            st.booleans(),
        ).map(build),
    )

def _arr():
    def build(parts):
        if parts is None:
            return "[]"
        inner, trailing = parts
        body = ",".join(inner)
        if trailing:
            body = body + ","
        return "[" + body + "]"
    return st.one_of(
        st.just("[]"),
        st.tuples(
            st.lists(st.deferred(lambda: _value), min_size=1, max_size=5),
            st.booleans(),
        ).map(build),
    )

_value = st.recursive(
    st.one_of(_string(), _number(), _literal),
    lambda children: st.one_of(
        _arr(),
        _obj(),
    ),
    max_leaves=8,
)

# ---------- depth-focused generators ----------

def _deep_array(depth):
    return st.just("[" * depth + "]" * depth)

def _deep_object(depth):
    return st.just('{"a":' * depth + "null" + "}" * depth)

def _near_limit_depth():
    return st.sampled_from([
        1, 2, 10, 100, 500, 900, 998, 999, 1000, 1001, 1002, 1100, 2000,
    ])

_deep = _near_limit_depth().flatmap(
    lambda d: st.one_of(_deep_array(d), _deep_object(d))
)

# ---------- malformed / near-valid ----------

_malformed = st.sampled_from([
    "", "   ", ",", ",,", "[,]", "[1,,2]", "{,}", '{"a":1,}',
    '{"a"}', '{"a":}', '{"a" 1}', '{"a":1 "b":2}',
    "[1 2]", "[1,2", '{"a":1', '"unterminated', "'single'",
    "{a:1}", "[1,2,]", "\\", "\\u", '"\\u12"', '"\\uZZZZ"',
    "tru", "fals", "nul", "True", "NULL", "-", "+", "+1", ".5",
    "NaN", "Infinity", "-Infinity", "1e", "1e+", "1.2.3",
    "\x00", "1\x00", '{"a":\x00}', '"\x00"', "\x00{}",
    "1abc", "1 2", "\ufeff1", "\ufeff{}", "\ufeff",
    '"\\ud800"', '"\\udc00"', '"\\ud800\\ud800"',
    "01", "1.", "0x10", "1e309",
    "[", "]", "{", "}", ":", '"',
])

# ---------- top-level ----------

def _top():
    return st.one_of(
        _value,
        _deep,
        _malformed,
        st.tuples(_ws, _value, _ws).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(_value, st.sampled_from(["", " ", "\x00", "abc", " 1 2"])).map(
            lambda t: t[0] + t[1]
        ),
        st.tuples(st.just("\ufeff"), _value).map(lambda t: t[0] + t[1]),
    )

# ---------- single-fault mutations of valid values (improve_strategy) ----------

def _mutated_value():
    """Valid value with one targeted structural fault injected.

    Targets the low branch-coverage regions: separators, key/colon
    handling, and container termination, while keeping the surrounding
    text valid so the parser reaches deeper states before failing.
    """
    def inject(t):
        val, kind, pos, ins = t
        n = len(val)
        if n == 0:
            return ins
        p = pos % (n + 1)
        if kind == "insert":
            return val[:p] + ins + val[p:]
        if kind == "delete":
            if n == 0:
                return val
            return val[:p] + val[p + 1:]
        return val  # replace handled below

    def replace(t):
        val, pos, ch = t
        if not val:
            return ch
        p = pos % len(val)
        return val[:p] + ch + val[p + 1:]

    inserts = st.sampled_from([
        ",", ",,", ":", "", " ", "\n", "\x00", "[", "]", "{", "}",
        '"', "\\", "1", "null", "true",
    ])
    deletes_at = st.integers(min_value=0, max_value=40)
    repl_chars = st.sampled_from(
        [",", ":", "", " ", "\x00", "[", "]", "{", "}", '"', "\\", "x"]
    )

    return st.one_of(
        st.tuples(_value, st.just("insert"), st.integers(min_value=0, max_value=40), inserts).map(inject),
        st.tuples(_value, st.just("delete"), deletes_at, st.just("")).map(inject),
        st.tuples(_value, st.integers(min_value=0, max_value=40), repl_chars).map(replace),
    )

# ---------- structured near-valid generators (improve_strategy) ----------

def _structured_near_valid():
    """Build structurally valid skeletons, then inject exactly one fault
    at a grammar-meaningful boundary (after a key, around a colon, before
    a closing bracket, after a value, etc.). This reaches parser states
    that random char mutations rarely hit, lifting branch coverage on
    key/colon/value/terminator handling.
    """
    def fault_position(kind):
        return st.sampled_from({
            "key": ["after_key", "before_colon", "after_colon", "pre_key"],
            "value": ["before_value", "after_value", "inside_value"],
            "term": ["before_close", "after_close", "before_comma"],
        }[kind])

    fault_char = st.sampled_from([
        "", ",", ":", " ", "\x00", "}", "]", '"', "\\", "x", "1", "null", "tru",
    ])

    # object skeletons with a single injected fault
    def obj_fault(t):
        key, val, pos, ch = t
        k = '"' + key + '"'
        if pos == "after_key":
            return "{" + k + ch + ":" + val + "}"
        if pos == "before_colon":
            return "{" + k + ch + ":" + val + "}"
        if pos == "after_colon":
            return "{" + k + ":" + ch + val + "}"
        if pos == "pre_key":
            return "{" + ch + k + ":" + val + "}"
        if pos == "before_value":
            return "{" + k + ":" + ch + val + "}"
        if pos == "after_value":
            return "{" + k + ":" + val + ch + "}"
        if pos == "inside_value":
            return "{" + k + ":" + val + ch + "}"
        if pos == "before_close":
            return "{" + k + ":" + val + ch + "}"
        if pos == "after_close":
            return "{" + k + ":" + val + "}" + ch
        if pos == "before_comma":
            return "{" + k + ":" + val + ch + "}"
        return "{" + k + ":" + val + "}"

    obj_gen = st.tuples(
        st.text(_safe_chars, min_size=0, max_size=6),
        st.one_of(_string(), _number(), _literal),
        fault_position("key"),
        fault_char,
    ).map(obj_fault)

    # array skeletons with a single injected fault
    def arr_fault(t):
        val, pos, ch = t
        if pos == "before_value":
            return "[" + ch + val + "]"
        if pos == "after_value":
            return "[" + val + ch + "]"
        if pos == "inside_value":
            return "[" + val + ch + "]"
        if pos == "before_close":
            return "[" + val + ch + "]"
        if pos == "after_close":
            return "[" + val + "]" + ch
        if pos == "before_comma":
            return "[" + val + ch + "]"
        if pos == "after_key":
            return "[" + val + ch + "]"
        if pos == "before_colon":
            return "[" + val + ch + "]"
        if pos == "after_colon":
            return "[" + val + ch + "]"
        if pos == "pre_key":
            return "[" + ch + val + "]"
        return "[" + val + "]"

    arr_gen = st.tuples(
        st.one_of(_string(), _number(), _literal),
        fault_position("value"),
        fault_char,
    ).map(arr_fault)

    return st.one_of(obj_gen, arr_gen)

# ---------- multi-element separator / trailing-comma focus (improve_strategy) ----------

def _separator_focus():
    """Generate containers with 2-4 elements where exactly one separator
    is malformed (missing, doubled, wrong char) or a trailing comma is
    present/absent. This targets the comma/terminator branches that the
    single-value skeletons rarely exercise.
    """
    def build_arr(t):
        vals, sep, trailing = t
        body = vals[0]
        for v in vals[1:]:
            body = body + sep + v
        if trailing:
            body = body + ","
        return "[" + body + "]"

    def build_obj(t):
        keys, vals, sep, trailing = t
        parts = ['"' + k + '":' + v for k, v in zip(keys, vals)]
        body = parts[0]
        for p in parts[1:]:
            body = body + sep + p
        if trailing:
            body = body + ","
        return "{" + body + "}"

    bad_sep = st.sampled_from([",", ",,", " ", "", ":", ", ,", ",\n"])

    atom = st.one_of(_string(), _number(), _literal)
    arr_gen = st.tuples(
        st.lists(atom, min_size=2, max_size=4),
        bad_sep,
        st.booleans(),
    ).map(build_arr)

    key = st.text(_safe_chars, min_size=0, max_size=5)
    obj_gen = st.tuples(
        st.lists(key, min_size=2, max_size=4),
        st.lists(atom, min_size=2, max_size=4),
        bad_sep,
        st.booleans(),
    ).map(lambda t: build_obj((t[0], t[1][:len(t[0])] + t[1][len(t[0]):], t[2], t[3])))

    return st.one_of(arr_gen, obj_gen)

strategy = st.one_of(
    _top(),
    # near-valid structured mutations: valid value with a single injected fault
    st.tuples(
        _value,
        st.sampled_from([
            (0, ""), (0, "\x00"), (0, " "), (0, "x"), (0, "1"),
        ]),
    ).map(lambda t: t[1][1] + t[0] if t[1][0] == 0 else t[0] + t[1][1]),
    # values wrapped in containers with malformed separators / keys
    st.tuples(
        st.sampled_from(["[", "{", '{"a":', '[1,', '{"a":1,"b":']),
        st.sampled_from(["]", "}", "", ",", ",,", " ", "\x00"]),
    ).map(lambda t: t[0] + t[1]),
    # whitespace-padded malformed tokens (exercises lexer/parser boundary)
    st.tuples(_ws, _malformed, _ws).map(lambda t: t[0] + t[1] + t[2]),
    # single-fault mutations of valid values (targets uncovered branches)
    _mutated_value(),
    # structured near-valid generators targeting key/colon/terminator branches
    _structured_near_valid(),
    # multi-element containers with malformed separators / trailing commas
    _separator_focus(),
)
```