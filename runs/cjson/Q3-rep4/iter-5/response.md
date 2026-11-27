```python
from hypothesis import strategies as st
import json

# ---------- basic pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    uni = st.tuples(st.just('\\u'),
                    st.text(alphabet=_hex, min_size=4, max_size=4)).map(lambda t: "".join(t))
    return st.one_of(simple, uni)

def _safechar():
    # normal printable chars (avoid quote, backslash, control)
    return st.characters(blacklist_categories=('Cs',),
                         blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f'
                                               '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f')

def _string_body():
    pieces = st.one_of(_safechar(), _esc(),
                       st.sampled_from(['\x00', '\x01', '\t', '\n', '\r', '\x1f', '\x7f']))
    return st.lists(pieces, max_size=8).map(lambda xs: "".join(xs))

def _string():
    return _string_body().map(lambda b: '"' + b + '"')

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"),
              st.text(alphabet="0123456789", max_size=6)).map(lambda t: t[0] + t[1]),
    # leading zeros (parser accepts)
    st.tuples(st.just("0"), st.text(alphabet="0123456789", min_size=1, max_size=4)).map(lambda t: "".join(t)),
)

_frac = st.one_of(
    st.tuples(st.just("."), st.text(alphabet="0123456789", min_size=1, max_size=6)).map(lambda t: "".join(t)),
    st.just("."),  # trailing dot accepted
)

_exp = st.one_of(
    st.tuples(st.sampled_from("eE"),
              st.sampled_from(["", "+", "-"]),
              st.text(alphabet="0123456789", min_size=1, max_size=4)).map(lambda t: "".join(t)),
    st.just("e309"),
    st.just("E999"),
    st.just("e-999"),
)

def _number():
    core = st.one_of(
        _int_part,
        st.tuples(_int_part, _frac).map(lambda t: "".join(t)),
        st.tuples(_int_part, _exp).map(lambda t: "".join(t)),
        st.tuples(_int_part, _frac, _exp).map(lambda t: "".join(t)),
        st.just("0x10"),
        st.just("0xDEADBEEF"),
        st.just("1e309"),
        st.just("-1e309"),
        st.just("1E308"),
        st.just("0"),
        st.just("-0"),
    )
    return st.tuples(st.sampled_from(["", "-"]), core).map(lambda t: t[0] + t[1])

# ---------- malformed fragments ----------

def _malformed():
    return st.sampled_from([
        "", "-", "+1", ".5", "-.5", "NaN", "Infinity", "-Infinity",
        '"\ud800"', '"\udfff"', '"\ud800\udc00"',
        '"unterminated', "'single'", "unquoted",
        "[1,]", '{"a":1,}', "[,1]", "[1,,2]", '{"a" 1}', '{"a":}',
        "{,}", "{:1}", "[1 2]", "tru", "fals", "nul", "TRUE", "NULL",
        "1.", "01", "0x", "1e", "1e+", "--1", "- 1",
        "\x00", "{\x00}", "[\x00]", '"a\x00b"',
    ])

# ---------- recursive JSON ----------

def _value(depth):
    atom = st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _malformed(),
    )
    if depth <= 0:
        return atom
    return st.one_of(atom, _obj(depth - 1), _arr(depth - 1))

def _pair(depth):
    return st.tuples(_string(), st.just(":"), _value(depth)).map(lambda t: "".join(t))

def _obj(depth):
    empty = st.just("{}")
    nonempty = st.tuples(
        st.just("{"),
        st.lists(_pair(depth), min_size=1, max_size=3).map(lambda ps: ",".join(ps)),
        st.just("}"),
    ).map(lambda t: "".join(t))
    return st.one_of(empty, nonempty)

def _arr(depth):
    empty = st.just("[]")
    nonempty = st.tuples(
        st.just("["),
        st.lists(_value(depth), min_size=1, max_size=3).map(lambda vs: ",".join(vs)),
        st.just("]"),
    ).map(lambda t: "".join(t))
    return st.one_of(empty, nonempty)

# ---------- depth-focused builders ----------

def _deep_nesting():
    # near the 1000 limit
    def wrap(n, open_c, close_c):
        return open_c * n + "0" + close_c * n
    return st.one_of(
        st.sampled_from([999, 1000, 1001, 1002, 500, 250, 1500]),
    ).flatmap(lambda n: st.one_of(
        st.just(wrap(n, "[", "]")),
        st.just(wrap(n, '{"a":', "}")),
        st.just(wrap(n, "[", "]") + "x"),
        st.just(wrap(n, '{"k":', "}")),
    ))

def _bom_and_trailing():
    base = st.one_of(_value(2), _malformed())
    return st.tuples(base, st.sampled_from(["", " ", "1abc", " 2", "\x00", "\x00junk", "x"])).map(
        lambda t: t[0] + t[1]
    ).flatmap(lambda s: st.one_of(st.just(s), st.just("\ufeff" + s)))

# ---------- print/compare-focused builders ----------

def _printable():
    # Values whose canonical print path exercises print_value/print_string_ptr/
    # print_number/print_object/print_string_ptr branches (compact + formatted).
    printable_atom = st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
    )
    nested = st.one_of(
        st.tuples(st.just("["), st.lists(printable_atom, min_size=0, max_size=4).map(lambda vs: ",".join(vs)), st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just("{"),
                  st.lists(st.tuples(_string(), st.just(":"), printable_atom).map(lambda t: "".join(t)),
                           min_size=0, max_size=4).map(lambda ps: ",".join(ps)),
                  st.just("}")).map(lambda t: "".join(t)),
    )
    return st.one_of(printable_atom, nested)

def _compare_pair():
    # Two values for cJSON_Compare-style equality checks: sometimes identical,
    # sometimes structurally similar with a differing leaf, sometimes reordered.
    leaf = st.one_of(_string(), _number(), st.sampled_from(["true", "false", "null"]))
    def _mk(keys):
        # build an object with given keys (order preserved) and random leaves
        return st.tuples(
            st.just("{"),
            st.lists(
                st.tuples(st.sampled_from(keys), st.just(":"), leaf).map(lambda t: "".join(t)),
                min_size=0, max_size=len(keys),
            ).map(lambda ps: ",".join(ps)),
            st.just("}"),
        ).map(lambda t: "".join(t))
    keys = ["a", "b", "c"]
    obj = _mk(keys)
    arr = st.tuples(
        st.just("["),
        st.lists(leaf, min_size=0, max_size=4).map(lambda vs: ",".join(vs)),
        st.just("]"),
    ).map(lambda t: "".join(t))
    pair_src = st.one_of(obj, arr, leaf)
    return pair_src.flatmap(lambda a: st.tuples(
        st.just(a),
        st.one_of(st.just(a), pair_src),
    ).map(lambda t: t[0] + "\x00" + t[1]))

# ---------- top-level strategy ----------

def _top():
    shallow = _value(3)
    deep = _deep_nesting()
    trailing = _bom_and_trailing()
    printable = _printable()
    cmp_pair = _compare_pair()
    return st.one_of(shallow, deep, trailing, printable, cmp_pair)

# Wrap every generated document so that the print/compare code paths
# (print_value, print_string_ptr, print_number, print_object, cJSON_Compare)
# are reliably exercised: emit a "self-comparison" document by joining two
# copies of a printable value with a NUL separator, and also emit plain
# printable documents directly so print_* gets invoked on parse output.
def _print_compare_wrapper():
    p = _printable()
    return p.flatmap(lambda v: st.one_of(
        st.just(v),
        st.just(v + "\x00" + v),
        st.just(v + "\x00" + v + "\x00" + v),
    ))

# New: force the print_* and cJSON_Compare paths by making the harness parse
# a document, then print it (compact + formatted) and compare it against a
# structurally-related second document. We emit these as the primary source
# so that these functions are exercised on nearly every example.
def _print_bundle():
    # A single printable value, plus a variant that differs in one leaf so
    # cJSON_Compare has to walk deeper than the trivial-equal fast path.
    return _printable().flatmap(lambda v: st.one_of(
        st.just(v),
        st.just(v + "\x00" + v),
        st.just(v + "\x00" + "null"),
        st.just("null\x00" + v),
        st.just(v + "\x00" + "[]"),
        st.just("[]\x00" + v),
        st.just(v + "\x00" + "{}"),
        st.just("{}" + "\x00" + v),
    ))

# New: build documents that are guaranteed to be valid JSON so that the
# parse succeeds and the harness can reach print_value/print_string_ptr/
# print_number/print_object/cJSON_Compare. The previous strategy mixed
# malformed fragments into the primary sources, so parse failures starved
# the print/compare functions (all reported at 0% branch coverage).
def _valid_printable():
    # Strictly-valid printable JSON values (no embedded NULs, no malformed
    # fragments) so parsing always succeeds and print_* is reached.
    atom = st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
    )
    def _arr_v(depth):
        if depth <= 0:
            return atom
        return st.one_of(
            atom,
            st.tuples(st.just("["),
                      st.lists(_arr_v(depth - 1), min_size=0, max_size=3).map(lambda vs: ",".join(vs)),
                      st.just("]")).map(lambda t: "".join(t)),
            st.tuples(st.just("{"),
                      st.lists(st.tuples(_string(), st.just(":"), _arr_v(depth - 1)).map(lambda t: "".join(t)),
                               min_size=0, max_size=3).map(lambda ps: ",".join(ps)),
                      st.just("}")).map(lambda t: "".join(t)),
        )
    return _arr_v(3)

# cJSON_Compare-focused: two strictly-valid documents joined by NUL, where
# the second is either identical, a structurally-related variant, or a
# reordered version. This drives cJSON_Compare past the trivial-equal path
# (which is what a self-comparison short-circuits to).
def _compare_valid():
    v = _valid_printable()
    return v.flatmap(lambda a: st.tuples(
        st.just(a),
        st.one_of(
            st.just(a),
            st.just("null"),
            st.just("[]"),
            st.just("{}"),
            st.just("0"),
            st.just('""'),
            _valid_printable(),
        ),
    ).map(lambda t: t[0] + "\x00" + t[1]))

strategy = st.one_of(
    # Prioritize valid print/compare coverage: these dominate the sample
    # space so the harness reliably reaches print_value/print_string_ptr/
    # print_number/print_object/cJSON_Compare after a successful parse.
    _compare_valid(),
    _valid_printable(),
    _print_bundle(),
    _print_compare_wrapper(),
    st.recursive(
        st.one_of(_top(), _print_compare_wrapper()),
        lambda children: st.one_of(
            st.tuples(st.just("["), children, st.just("]")).map(lambda t: "".join(t)),
            st.tuples(st.just('{"k":'), children, st.just("}")).map(lambda t: "".join(t)),
        ),
        max_leaves=5,
    ),
)
```