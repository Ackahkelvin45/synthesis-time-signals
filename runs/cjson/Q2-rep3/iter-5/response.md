```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Primitive building blocks
# ---------------------------------------------------------------------------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                         '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f\\',
)

_control_chars = st.sampled_from(
    [chr(i) for i in range(0x00, 0x20)] + ["\x7f"]
)

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_hex_digits = st.sampled_from("0123456789abcdefABCDEF")


def _hex4():
    return st.tuples(*([_hex_digits] * 4)).map(lambda t: "".join(t))


_unicode_escape = st.tuples(st.just("\\u"), _hex4()).map(lambda t: t[0] + t[1])

_high_surrogate = st.integers(min_value=0xD800, max_value=0xDBFF)
_low_surrogate = st.integers(min_value=0xDC00, max_value=0xDFFF)


def _u_escape_from_cp(cp):
    return "\\u%04x" % cp


_lone_surrogate_escape = st.one_of(_high_surrogate, _low_surrogate).map(_u_escape_from_cp)
_paired_surrogate_escape = st.tuples(_high_surrogate, _low_surrogate).map(
    lambda t: _u_escape_from_cp(t[0]) + _u_escape_from_cp(t[1])
)

_string_atom = st.one_of(
    _safe_chars,
    _control_chars,
    _simple_escapes,
    _unicode_escape,
    _lone_surrogate_escape,
    _paired_surrogate_escape,
)

_string_body = st.lists(_string_atom, max_size=12).map(lambda xs: "".join(xs))

_string = st.tuples(st.just('"'), _string_body, st.just('"')).map(
    lambda t: t[0] + t[1] + t[2]
)

_unterminated_string = st.tuples(st.just('"'), _string_body).map(lambda t: t[0] + t[1])

_single_quoted_string = st.tuples(st.just("'"), _string_body, st.just("'")).map(
    lambda t: t[0] + t[1] + t[2]
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_nonzero_digits = st.text(alphabet="123456789", min_size=1, max_size=6)

_int_part = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"), st.text(alphabet="0123456789", max_size=6)).map(
        lambda t: t[0] + t[1]
    ),
)

_frac_part = st.tuples(st.just("."), _digits).map(lambda t: t[0] + t[1])

_exp_part = st.tuples(
    st.sampled_from("eE"),
    st.one_of(st.just(""), st.sampled_from("+-")),
    _digits,
).map(lambda t: t[0] + t[1] + t[2])

_optional_sign = st.one_of(st.just(""), st.just("-"))

_valid_number = st.tuples(
    _optional_sign,
    _int_part,
    st.one_of(st.just(""), _frac_part),
    st.one_of(st.just(""), _exp_part),
).map(lambda t: t[0] + t[1] + t[2] + t[3])

_extreme_number = st.sampled_from(
    ["1e309", "-1e309", "1e-9999", "1E+9999", "0e0", "1e000000000000000000000",
     "9" * 40, "-" + "9" * 40, "1" + "0" * 100, "0." + "0" * 50 + "1"]
)

_malformed_number = st.sampled_from(
    ["+1", ".5", "-.5", "1.", "01", "-", "+", "--1", "1..2", "1e", "1e+", "1e-",
     "0x10", "0X1F", "NaN", "Infinity", "-Infinity", "1 2", "1abc", "0x", "1.e5"]
)

_number = st.one_of(_valid_number, _extreme_number, _malformed_number)

# ---------------------------------------------------------------------------
# Literals and malformed tokens
# ---------------------------------------------------------------------------

_literal = st.sampled_from(["true", "false", "null"])

_malformed_token = st.sampled_from(
    ["tru", "fals", "nul", "True", "FALSE", "NULL", "NaN", "Infinity", "-Infinity"]
)

# ---------------------------------------------------------------------------
# Recursive JSON values
# ---------------------------------------------------------------------------

_MAX_DEPTH = 1000

_key = st.one_of(_string, _single_quoted_string)

_leaf = st.one_of(
    _string,
    _unterminated_string,
    _single_quoted_string,
    _number,
    _literal,
    _malformed_token,
    _control_chars.map(lambda c: '"' + c + '"'),
)

_malformed_frag = st.sampled_from(
    ["", ",", ",,", ":", "::", "{", "}", "[", "]", '{"a"', '["', '{"a":',
     '{"a":,}', "[,]", "[1,]", '{"a":1,}', '"unterminated', "1,2", "{}extra"]
)


def _build_value(depth):
    if depth <= 0:
        return _leaf

    inner = st.deferred(lambda: _build_value(depth - 1))

    pair = st.tuples(_key, st.just(":"), inner).map(lambda t: t[0] + t[1] + t[2])
    pairs = st.lists(pair, min_size=1, max_size=3).map(lambda xs: ",".join(xs))
    obj_full = st.tuples(st.just("{"), pairs, st.just("}")).map(lambda t: t[0] + t[1] + t[2])
    obj_empty = st.just("{}")
    obj = st.one_of(obj_full, obj_empty)

    arr_items = st.lists(inner, min_size=1, max_size=3).map(lambda xs: ",".join(xs))
    arr_full = st.tuples(st.just("["), arr_items, st.just("]")).map(lambda t: t[0] + t[1] + t[2])
    arr_empty = st.just("[]")
    arr = st.one_of(arr_full, arr_empty)

    return st.one_of(inner, obj, arr, _malformed_frag)


_shallow_value = _build_value(4)


def _deep_nesting_strategy():
    def make(depth, opener, closer):
        return opener * depth + "0" + closer * depth

    return st.integers(min_value=900, max_value=1005).flatmap(
        lambda d: st.one_of(
            st.just(make(d, "[", "]")),
            st.just(make(d, '{"a":' , "}")),
        )
    )


_deep_value = _deep_nesting_strategy()

# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

_bom_prefixed = _shallow_value.map(lambda v: "\ufeff" + v)

_trailing_junk = st.tuples(
    _shallow_value,
    st.sampled_from(["abc", " 1 2", "\x00", "xyz", "[]", "{}", "null"]),
).map(lambda t: t[0] + t[1])

_nul_after = _shallow_value.map(lambda v: v + "\x00")

_valid_json = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(min_value=-10**6, max_value=10**6),
        st.floats(allow_nan=False, allow_infinity=False),
        st.text(max_size=10),
    ),
    lambda children: st.one_of(
        st.lists(children, max_size=3),
        st.dictionaries(st.text(max_size=5), children, max_size=3),
    ),
    max_leaves=20,
).map(json.dumps)

_ws = st.sampled_from([" ", "\t", "\n", "\r", "  ", "\n\t ", "\r\n"])
_whitespace_padded = st.tuples(
    st.lists(_ws, max_size=3).map(lambda xs: "".join(xs)),
    _shallow_value,
    st.lists(_ws, max_size=3).map(lambda xs: "".join(xs)),
).map(lambda t: t[0] + t[1] + t[2])

# Whitespace interleaved between tokens to hit skip paths mid-structure.
def _ws_interleave():
    sep = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  "])
    lead = st.lists(_ws, max_size=2).map(lambda xs: "".join(xs))
    trail = st.lists(_ws, max_size=2).map(lambda xs: "".join(xs))
    item = st.one_of(_leaf, _number, _literal, _string)
    items = st.lists(
        st.tuples(item, sep).map(lambda t: t[0] + t[1]),
        min_size=1, max_size=4,
    ).map(lambda xs: "".join(xs))
    return st.tuples(lead, st.just("["), items, st.just("]"), trail).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )


_ws_interleaved = _ws_interleave()

# Object with whitespace around colons/commas.
def _ws_object():
    sep = st.sampled_from(["", " ", "\n", "\t", "  "])
    colon = st.tuples(sep, st.just(":"), sep).map(lambda t: "".join(t))
    comma = st.tuples(sep, st.just(","), sep).map(lambda t: "".join(t))
    key = st.one_of(_string, _single_quoted_string)
    val = st.one_of(_leaf, _number, _literal, _string)
    pair = st.tuples(key, colon, val).map(lambda t: t[0] + t[1] + t[2])
    pairs = st.lists(pair, min_size=1, max_size=3).map(
        lambda xs: None
    )
    def join_pairs(xs):
        if not xs:
            return ""
        out = [xs[0]]
        for p in xs[1:]:
            out.append(",")
            out.append(p)
        return "".join(out)
    body = st.lists(pair, min_size=1, max_size=3).map(join_pairs)
    return st.tuples(st.just("{"), body, st.just("}")).map(lambda t: t[0] + t[1] + t[2])


_ws_object_strategy = _ws_object()

# ---------------------------------------------------------------------------
# Structured token-level fuzzing: build JSON-ish trees from raw tokens with
# randomized separators, and inject mutations to hit deeper parser branches.
# ---------------------------------------------------------------------------

_sep_any = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  ", " \t "])

def _join(parts):
    return "".join(parts)

def _token_value():
    return st.one_of(
        _string,
        _number,
        _literal,
        _malformed_token,
        _single_quoted_string,
        _unterminated_string,
    )

def _token_obj(depth):
    if depth <= 0:
        return _token_value()
    inner = st.deferred(lambda: _token_obj(depth - 1))
    sep = _sep_any
    pair = st.tuples(
        st.one_of(_string, _single_quoted_string),
        sep, st.just(":"), sep, inner,
    ).map(_join)
    pairs = st.lists(pair, min_size=0, max_size=3)
    def join_pairs(xs):
        out = []
        for i, p in enumerate(xs):
            if i:
                out.append(",")
            out.append(p)
        return "".join(out)
    body = pairs.map(join_pairs)
    return st.tuples(sep, st.just("{"), body, st.just("}"), sep).map(_join)

def _token_arr(depth):
    if depth <= 0:
        return _token_value()
    inner = st.deferred(lambda: _token_arr(depth - 1))
    sep = _sep_any
    items = st.lists(inner, min_size=0, max_size=4)
    def join_items(xs):
        out = []
        for i, x in enumerate(xs):
            if i:
                out.append(",")
            out.append(x)
        return "".join(out)
    body = items.map(join_items)
    return st.tuples(sep, st.just("["), body, st.just("]"), sep).map(_join)

def _token_tree():
    return st.one_of(_token_value(), _token_obj(3), _token_arr(3))

_token_tree_strategy = _token_tree()

# Mutation: inject a stray character at a random position of a valid-ish value.
def _mutate(v):
    positions = st.integers(min_value=0, max_value=max(len(v), 0))
    chars = st.sampled_from([",", ":", "{", "}", "[", "]", '"', "\\", " ", "\x00", "e", ".", "-"])
    return st.tuples(positions, chars).map(
        lambda t: v[:t[0]] + t[1] + v[t[0]:]
    )

_mutated = st.one_of(_shallow_value, _valid_json).flatmap(_mutate)

# Truncated valid JSON to hit EOF paths mid-token.
def _truncate(v):
    if not v:
        return st.just("")
    return st.integers(min_value=0, max_value=len(v)).map(lambda i: v[:i])

_truncated = st.one_of(_valid_json, _shallow_value).flatmap(_truncate)

# Duplicate-key / trailing-comma / comment-ish edge shapes.
_edge_shapes = st.sampled_from([
    '{"a":1,"a":2}',
    '{"a":1,}',
    '[1,2,]',
    '{"":0}',
    '[[]]',
    '[{}]',
    '{"a":[]}',
    '{"a":{}}',
    '[[[[]]]]',
    '{"a":{"b":{"c":{}}}}',
    '/*c*/1',
    '1//c',
    '1/*',
    '{"a":1/*}',
    '//\n1',
    '"\x7f"',
    '"\\u0000"',
    '"\\ud800"',
    '"\\udc00"',
    '"\\ud800\\udc00"',
    '{"\\u0000":1}',
])

strategy = st.one_of(
    _shallow_value,
    _deep_value,
    _bom_prefixed,
    _trailing_junk,
    _nul_after,
    _valid_json,
    _malformed_token,
    _malformed_number,
    _unterminated_string,
    _single_quoted_string,
    _string,
    _whitespace_padded,
    _ws_interleaved,
    _ws_object_strategy,
    _token_tree_strategy,
    _mutated,
    _truncated,
    _edge_shapes,
)
```