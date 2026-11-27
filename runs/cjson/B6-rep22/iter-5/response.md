```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)


def _escaped_string_body():
    """Body of a string: mix of safe chars, escapes, control/NUL, unicode."""
    safe = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters='"\\',
            min_codepoint=0x20,
        ),
        min_size=0,
        max_size=6,
    )
    # raw control / NUL bytes inside strings (parser accepts them)
    raw_ctrl = st.sampled_from(
        ["\x00", "\x01", "\x07", "\x08", "\x09", "\x0a", "\x0b", "\x0c", "\x0d", "\x1f"]
    )
    simple_esc = st.sampled_from(
        ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
    )
    hexdig = st.sampled_from(list("0123456789abcdefABCDEF"))
    unicode_esc = st.tuples(*([hexdig] * 4)).map(lambda t: "\\u" + "".join(t))
    # surrogate escapes (parser rejects lone surrogates, accepts pairs)
    surrogate_pair = st.tuples(
        st.tuples(*([hexdig] * 2)).map(lambda t: "\\ud" + "".join(t)),
        st.tuples(*([hexdig] * 2)).map(lambda t: "\\ud" + "".join(t)),
    ).map(lambda t: t[0] + t[1])

    piece = st.one_of(safe, raw_ctrl, simple_esc, unicode_esc, surrogate_pair)
    return st.lists(piece, min_size=0, max_size=6).map(_join)


def _string():
    return _escaped_string_body().map(lambda b: '"' + b + '"')


def _number():
    # valid numbers
    int_part = st.one_of(
        st.just("0"),
        st.tuples(
            st.sampled_from("123456789"),
            st.text(alphabet="0123456789", min_size=0, max_size=6),
        ).map(_join),
    )
    frac = st.one_of(
        st.just(""),
        st.text(alphabet="0123456789", min_size=1, max_size=6).map(lambda s: "." + s),
    )
    exp = st.one_of(
        st.just(""),
        st.tuples(
            st.sampled_from("eE"),
            st.one_of(st.just(""), st.just("+"), st.just("-")),
            st.text(alphabet="0123456789", min_size=1, max_size=4),
        ).map(_join),
    )
    sign = st.one_of(st.just(""), st.just("-"))
    valid = st.tuples(sign, int_part, frac, exp).map(_join)

    # extreme magnitudes / overflow
    extreme = st.sampled_from(
        [
            "1e309", "-1e309", "1e308", "1e-309", "1E999", "-1E999",
            "9" * 30, "-" + "9" * 40, "1e" + "9" * 10,
            "0e0", "-0", "-0.0", "1.7976931348623157e308",
            "4.9e-324", "1e-400",
        ]
    )

    # malformed-ish numbers (some accepted, some rejected)
    malformed = st.sampled_from(
        [
            "01", "007", "-01", "1.", "-1.", "0x10", "0XFF", "-0x1A",
            "+1", ".5", "-.5", "-", "1e", "1e+", "1e-", "1..2", "1.2.3",
            "--1", "1e++2", "0b101", "1_000",
        ]
    )
    return st.one_of(valid, extreme, malformed)


def _literal():
    return st.sampled_from(["true", "false", "null", "NaN", "Infinity", "-Infinity"])


# ---------- recursive JSON ----------

def _scalar():
    return st.one_of(_string(), _number(), _literal())


def _ws():
    # whitespace sprinkled around
    return st.text(alphabet=" \t\n\r", min_size=0, max_size=2)


def _json_value(draw_scalar, draw_obj, draw_arr):
    return st.one_of(draw_scalar, draw_obj, draw_arr)


# Build recursive strategy for values.
def _build_recursive():
    scalars = _scalar()

    def make_value(children):
        return st.one_of(scalars, children)

    def make_obj(value_strat):
        def pair():
            return st.tuples(
                _string(), st.just(":"), _ws(), value_strat
            ).map(_join)

        def obj_builder():
            return st.tuples(
                st.just("{"),
                st.lists(pair(), min_size=0, max_size=4).map(
                    lambda ps: ",".join(ps)
                ),
                st.just("}"),
            ).map(_join)

        return obj_builder()

    def make_arr(value_strat):
        def arr_builder():
            return st.tuples(
                st.just("["),
                st.lists(value_strat, min_size=0, max_size=4).map(
                    lambda vs: ",".join(vs)
                ),
                st.just("]"),
            ).map(_join)

        return arr_builder()

    # Use recursive with containers.
    containers = st.deferred(
        lambda: st.one_of(
            st.recursive(
                st.nothing(),
                lambda children: st.one_of(
                    make_obj(children),
                    make_arr(children),
                ),
                max_leaves=8,
            ),
            # also allow containers of scalars directly
            make_obj(scalars),
            make_arr(scalars),
        )
    )

    value = st.one_of(scalars, containers)
    return value


_recursive_value = _build_recursive()


# ---------- edge-case builders ----------

def _deep_nesting():
    """Nesting near the ~1000 limit; both accepted (1000) and rejected (1001)."""
    depth = st.sampled_from([100, 500, 999, 1000, 1001, 1002, 1100])
    kind = st.sampled_from(["arr", "obj"])

    def build(d, k):
        if k == "arr":
            return "[" * d + "0" + "]" * d
        else:
            return '{"a":' * d + "0" + "}" * d

    return st.tuples(depth, kind).map(lambda t: build(t[0], t[1]))


def _malformed():
    return st.sampled_from(
        [
            "", " ", "\n", "\t",
            "{", "}", "[", "]", "{}", "[]",
            "{,}", "[,]", "[1,]", '{"a":1,}', '{"a":}', '{"a" 1}', '{"a":}',
            '{"a"}', "{a:1}", "{'a':1}", "'x'", "tru", "fals", "nul", "TRUE",
            '{"a":1 "b":2}', "[1 2]", "[1,,2]",
            '"', '"abc', '"abc\\', '"\\u12"', '"\\uZZZZ"', '"\\ud800"',
            '"\\ud800\\ud800"', '"\\x41"', '"\\q"',
            "{", "[", '{"', '["', '{"a', '{"a"', '{"a":', '{"a":1',
            "1 2", "1abc", "{}[]", "nullnull", "truefalse",
            "\x00", "1\x00", '"\x00"', '{"a\x00":1}',
            "\ufeff1", "\ufeff{}",
            "1e309", "-1e309", "01", "1.", "0x10", "-", "+1", ".5",
            "NaN", "Infinity", "-Infinity",
            '{"a":1,"a":2}', '{"a":1,"a":2,"a":3}',
        ]
    )


def _with_trailing_content():
    return st.tuples(
        st.one_of(_scalar(), st.just("{}"), st.just("[]")),
        st.text(
            alphabet=st.characters(blacklist_categories=("Cs",)),
            min_size=1,
            max_size=8,
        ),
    ).map(lambda t: t[0] + t[1])


def _bom_wrapped():
    return st.tuples(
        st.just("\ufeff"),
        st.one_of(_scalar(), st.just("{}"), st.just("[]"), _recursive_value),
    ).map(_join)


def _duplicate_keys():
    return st.tuples(
        _string(),
        st.one_of(_scalar(), st.just("{}"), st.just("[]")),
    ).map(lambda t: '{"' + "dup" + '":' + t[1] + ',"' + "dup" + '":' + t[1] + "}")


# ---------- mutation-based fuzzing ----------

# Base valid seeds to mutate from.
_valid_seeds = st.one_of(
    _recursive_value,
    _scalar(),
    st.just("{}"),
    st.just("[]"),
    st.just('{"a":1}'),
    st.just("[1,2,3]"),
    st.just('{"a":[1,{"b":null}],"c":true}'),
)


def _mutate(s):
    """Apply a random small mutation to a JSON string."""
    n = len(s)
    # pick a position (or edge)
    pos = st.integers(min_value=0, max_value=max(0, n))

    def apply(t):
        p, kind = t
        p = min(p, len(s))
        if kind == "delete" and len(s) > 0:
            p = min(p, len(s) - 1)
            return s[:p] + s[p + 1:]
        if kind == "dup" and len(s) > 0:
            p = min(p, len(s) - 1)
            return s[:p] + s[p] + s[p:]
        if kind == "insert":
            ch = t[2]
            return s[:p] + ch + s[p:]
        if kind == "replace" and len(s) > 0:
            p = min(p, len(s) - 1)
            return s[:p] + t[2] + s[p + 1:]
        if kind == "truncate":
            return s[:p]
        return s

    kind = st.sampled_from(["delete", "dup", "insert", "replace", "truncate"])
    ch = st.sampled_from(list('{}[]",:0123456789.eE+-truefalsn \t\n\x00\\'))
    return st.tuples(pos, kind, ch).map(apply)


def _mutated():
    return st.tuples(_valid_seeds, st.integers(min_value=1, max_value=4)).flatmap(
        lambda t: st.tuples(
            st.just(t[0]),
            st.lists(
                st.tuples(
                    st.integers(min_value=0, max_value=len(t[0])),
                    st.sampled_from(["delete", "dup", "insert", "replace", "truncate"]),
                    st.sampled_from(list('{}[]",:0123456789.eE+-truefalsn \t\n\x00\\')),
                ),
                min_size=t[1],
                max_size=t[1],
            ),
        ).map(lambda tt: _apply_mutations(tt[0], tt[1]))
    )


def _apply_mutations(s, muts):
    for (p, kind, ch) in muts:
        p = min(p, len(s))
        if kind == "delete" and len(s) > 0:
            p = min(p, len(s) - 1)
            s = s[:p] + s[p + 1:]
        elif kind == "dup" and len(s) > 0:
            p = min(p, len(s) - 1)
            s = s[:p] + s[p] + s[p:]
        elif kind == "insert":
            s = s[:p] + ch + s[p:]
        elif kind == "replace" and len(s) > 0:
            p = min(p, len(s) - 1)
            s = s[:p] + ch + s[p + 1:]
        elif kind == "truncate":
            s = s[:p]
    return s


# ---------- top-level strategy ----------

strategy = st.one_of(
    _recursive_value,
    _deep_nesting(),
    _malformed(),
    _with_trailing_content(),
    _bom_wrapped(),
    _duplicate_keys(),
    _scalar(),
    _mutated(),
)
```