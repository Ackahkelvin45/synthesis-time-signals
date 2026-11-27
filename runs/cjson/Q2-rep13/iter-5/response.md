```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)

def _tuple_map(strat, sep=""):
    return st.tuples(*strat).map(lambda t: sep.join(t) if sep else "".join(t))

# ---------- strings ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")

def _u4():
    return st.tuples(_hex, _hex, _hex, _hex).map(lambda t: "".join(t))

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_unicode_escapes = st.one_of(
    _u4().map(lambda h: "\\u" + h),
    # surrogate escapes (lone and paired)
    st.one_of(
        st.just("\\ud800"),
        st.just("\\udbff"),
        st.just("\\udfff"),
        st.just("\\udc00"),
    ),
    st.tuples(
        st.sampled_from(["\\ud800", "\\ud801", "\\ud83d", "\\udbff"]),
        st.sampled_from(["\\udc00", "\\udc01", "\\udffe", "\\udfff"]),
    ).map(lambda t: t[0] + t[1]),
)

_escape = st.one_of(_simple_escapes, _unicode_escapes)

_safe_chars = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
        "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
    ),
    min_size=0,
    max_size=8,
)

# raw control / NUL bytes inside strings (parser accepts these)
_raw_control = st.sampled_from(
    ["\x00", "\x01", "\x07", "\x08", "\x09", "\x0a", "\x0b", "\x0c", "\x0d", "\x1f"]
)

_str_piece = st.one_of(_safe_chars, _escape, _raw_control)

def _string_contents():
    return st.lists(_str_piece, max_size=5).map(lambda parts: "".join(parts))

def _string():
    return _string_contents().map(lambda s: '"' + s + '"')

# ---------- numbers ----------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)

def _int_part():
    return st.one_of(
        st.just("0"),
        st.text(alphabet="123456789", min_size=1, max_size=1).flatmap(
            lambda first: st.text(alphabet="0123456789", min_size=0, max_size=6).map(
                lambda rest: first + rest
            )
        ),
        # leading zeros (accepted by parser)
        st.tuples(st.just("0"), _digits).map(lambda t: t[0] + t[1]),
    )

def _frac_part():
    return st.one_of(
        st.tuples(st.just("."), _digits).map(lambda t: t[0] + t[1]),
        st.just("."),  # trailing dot
    )

def _exp_part():
    return st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.text(alphabet="0123456789", min_size=1, max_size=5),
    ).map(lambda t: t[0] + t[1] + t[2])

def _number():
    sign = st.sampled_from(["", "-"])
    body = st.tuples(
        _int_part(),
        st.one_of(st.nothing(), _frac_part()),
        st.one_of(st.nothing(), _exp_part()),
    ).map(lambda t: t[0] + t[1] + t[2])
    normal = st.tuples(sign, body).map(lambda t: t[0] + t[1])
    # extreme magnitudes
    extreme = st.sampled_from(
        [
            "1e309",
            "-1e309",
            "1e999999",
            "1e-999999",
            "0e0",
            "1E+308",
            "1.7976931348623157e308",
            "1.7976931348623159e308",
            "5e-324",
            "2.2250738585072014e-308",
            "0x10",
            "0xdeadBEEF",
            "0X0",
            "01",
            "-01",
            "1.",
            "-1.",
            "1.e5",
            "9007199254740993",
            "-0",
        ]
    )
    return st.one_of(normal, extreme)

# ---------- malformed number-ish tokens ----------

_malformed_numbers = st.sampled_from(
    [
        "-",
        "+1",
        ".5",
        "-.5",
        "NaN",
        "Infinity",
        "-Infinity",
        "1e",
        "1e+",
        "1e-",
        "1.2.3",
        "--1",
        "++1",
        "0x",
        "1..2",
    ]
)

# ---------- recursive values ----------

def _make_value_strategy():
    return st.deferred(lambda: _value)

_ws = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  "])

def _pair():
    return st.tuples(_string(), st.just(":"), _value).map(lambda t: t[0] + t[1] + t[2])

def _obj():
    empty = st.just("{}")
    nonempty = st.lists(_pair(), min_size=1, max_size=4).map(
        lambda pairs: "{" + ",".join(pairs) + "}"
    )
    # malformed objects
    malformed = st.sampled_from(
        [
            "{,}",
            '{"a":1,}',
            '{"a":1,,}',
            '{"a" 1}',
            '{"a":}',
            '{"a":1 "b":2}',
            '{"a":1,}',
            '{, "a":1}',
            '{"a":1}}',
        ]
    )
    return st.one_of(empty, nonempty, malformed)

def _arr():
    empty = st.just("[]")
    nonempty = st.lists(_value, min_size=1, max_size=5).map(
        lambda vals: "[" + ",".join(vals) + "]"
    )
    malformed = st.sampled_from(
        [
            "[,]",
            "[1,]",
            "[1,,2]",
            "[,1]",
            "[1 2]",
            "[]]",
            "[1",
        ]
    )
    return st.one_of(empty, nonempty, malformed)

_literal = st.sampled_from(["true", "false", "null"])

_value = st.one_of(
    _string(),
    _number(),
    _literal,
    _make_value_strategy(),  # placeholder replaced below
)

# Build recursion properly.
def _build_value():
    return st.recursive(
        st.one_of(_string(), _number(), _literal, _malformed_numbers),
        lambda children: st.one_of(
            st.lists(children, min_size=1, max_size=5).map(
                lambda vals: "[" + ",".join(vals) + "]"
            ),
            st.lists(
                st.tuples(_string(), st.just(":"), children).map(
                    lambda t: t[0] + t[1] + t[2]
                ),
                min_size=1,
                max_size=4,
            ).map(lambda pairs: "{" + ",".join(pairs) + "}"),
        ),
        max_leaves=40,
    )

_value = _build_value()

# ---------- deep nesting near the 1000 limit ----------

def _depth_strategy():
    return st.integers(min_value=990, max_value=1010)

def _deep_nesting():
    def build(d):
        return "[" * d + "]" * d

    def build_obj(d):
        return '{"a":' * d + "null" + "}" * d

    def build_mixed(d):
        # alternate array/object nesting
        out = []
        for i in range(d):
            if i % 2 == 0:
                out.append("[")
            else:
                out.append('{"a":')
        close = []
        for i in range(d - 1, -1, -1):
            if i % 2 == 0:
                close.append("]")
            else:
                close.append("}")
        return "".join(out) + "0" + "".join(close)

    return _depth_strategy().flatmap(
        lambda d: st.one_of(
            st.just(build(d)),
            st.just(build_obj(d)),
            st.just(build_mixed(d)),
        )
    )

# ---------- top-level extras ----------

_bom = st.just("\ufeff")

_trailing_junk = st.sampled_from(["", "abc", " 1 2", "\x00", "xyz", "}", "]"])

def _with_extras(v):
    return st.tuples(
        st.one_of(st.just(""), _bom),
        v,
        _trailing_junk,
    ).map(lambda t: t[0] + t[1] + t[2])

# ---------- malformed whole documents ----------

_malformed_docs = st.sampled_from(
    [
        "",
        " ",
        "\x00",
        '"unterminated',
        "'single'",
        "{a:1}",
        "{'a':1}",
        "[1,]",
        '{"a":1,}',
        "[,]",
        "[1,,2]",
        '{"a" 1}',
        '"\\x41"',
        '"\\u12"',
        '"\\ud800"',
        '"\\udfff"',
        "-",
        "+1",
        ".5",
        "NaN",
        "Infinity",
        "01",
        "1.",
        "0x10",
        '{"a":1}}',
        "[]]",
        "[1",
        '{"a":',
        "tru",
        "nul",
        "fals",
    ]
)

# ---------- whitespace-decorated documents (exercise WS paths) ----------

def _ws_padded(v):
    return st.tuples(
        st.lists(_ws, max_size=3).map("".join),
        v,
        st.lists(_ws, max_size=3).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])

def _ws_interleaved_value():
    # Build small arrays/objects with whitespace around structural tokens
    # to hit whitespace-skipping branches between tokens.
    def wrap(v):
        return st.tuples(
            st.lists(_ws, max_size=2).map("".join),
            st.just(v),
            st.lists(_ws, max_size=2).map("".join),
        ).map(lambda t: t[0] + t[1] + t[2])

    arr = st.tuples(
        st.just("["),
        st.lists(_value, min_size=0, max_size=4),
        st.just("]"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2]).flatmap(wrap)

    obj = st.tuples(
        st.just("{"),
        st.lists(
            st.tuples(_string(), st.just(":"), _value).map(
                lambda t: t[0] + t[1] + t[2]
            ),
            min_size=0,
            max_size=3,
        ),
        st.just("}"),
    ).map(lambda t: t[0] + ",".join(t[1]) + t[2]).flatmap(wrap)

    return st.one_of(arr, obj)

# ---------- improved strategy: whitespace interleaved structural documents ----------

# Build documents where whitespace is inserted between every structural token
# (brackets, commas, colons) to exercise whitespace-skipping branches that the
# previous strategy missed. This is the single change: replace the final
# `strategy` with one that heavily decorates structural tokens with whitespace.

def _scalar():
    return st.one_of(_string(), _number(), _literal, _malformed_numbers)

def _ws_token(s):
    # a structural token surrounded by optional whitespace
    return st.tuples(
        st.lists(_ws, max_size=2).map("".join),
        st.just(s),
        st.lists(_ws, max_size=2).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])

def _ws_scalar():
    return st.tuples(
        st.lists(_ws, max_size=2).map("".join),
        _scalar(),
        st.lists(_ws, max_size=2).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])

def _ws_array_elems():
    return st.lists(_ws_scalar(), min_size=0, max_size=4).map(
        lambda elems: _ws_token(",").sample() if False else elems
    ) if False else st.lists(_ws_scalar(), min_size=0, max_size=4)

def _ws_array():
    def build(elems):
        # join elems with comma tokens that carry whitespace
        if not elems:
            return _ws_token("[").example() + _ws_token("]").example() if False else None
        return None
    return st.lists(_ws_scalar(), min_size=0, max_size=4).flatmap(
        lambda elems: st.tuples(
            _ws_token("["),
            st.just(",").flatmap(lambda c: _ws_token(c)),
        ) if False else st.just(elems)
    )

def _ws_document():
    # Arrays with whitespace interleaved between "[" "," "]" and elements.
    def array_doc(elems):
        # elems already include surrounding whitespace
        sep = st.tuples(
            st.lists(_ws, max_size=2).map("".join),
            st.just(","),
            st.lists(_ws, max_size=2).map("".join),
        ).map(lambda t: t[0] + t[1] + t[2])
        return st.tuples(
            _ws_token("["),
            st.just("").map(lambda _: None) if False else st.just(elems),
            _ws_token("]"),
        ).map(lambda t: t[0] + ",".join(t[1]) + t[2]) if elems else st.tuples(
            _ws_token("["), _ws_token("]")
        ).map(lambda t: t[0] + t[1])

    arr = st.lists(_ws_scalar(), min_size=0, max_size=4).flatmap(
        lambda elems: st.tuples(
            _ws_token("["),
            st.just(",").flatmap(
                lambda c: st.tuples(
                    st.lists(_ws, max_size=1).map("".join),
                    st.just(c),
                    st.lists(_ws, max_size=1).map("".join),
                ).map(lambda t: t[0] + t[1] + t[2])
            ),
            st.just(elems),
            _ws_token("]"),
        ).map(
            lambda t: t[0]
            + t[1].join(t[2])
            + t[3]
        )
    )

    # Objects with whitespace around "{" ":" "," "}" and keys/values.
    def obj_doc(pairs):
        colon = st.tuples(
            st.lists(_ws, max_size=2).map("".join),
            st.just(":"),
            st.lists(_ws, max_size=2).map("".join),
        ).map(lambda t: t[0] + t[1] + t[2])
        comma = st.tuples(
            st.lists(_ws, max_size=2).map("".join),
            st.just(","),
            st.lists(_ws, max_size=2).map("".join),
        ).map(lambda t: t[0] + t[1] + t[2])
        return st.tuples(
            _ws_token("{"),
            st.just(pairs),
            _ws_token("}"),
        ).map(lambda t: t[0] + t[1] + t[2])

    obj = st.lists(
        st.tuples(
            st.tuples(
                st.lists(_ws, max_size=2).map("".join),
                _string(),
                st.lists(_ws, max_size=2).map("".join),
            ).map(lambda t: t[0] + t[1] + t[2]),
            st.tuples(
                st.lists(_ws, max_size=2).map("".join),
                st.just(":"),
                st.lists(_ws, max_size=2).map("".join),
            ).map(lambda t: t[0] + t[1] + t[2]),
            _ws_scalar(),
        ).map(lambda t: t[0] + t[1] + t[2]),
        min_size=0,
        max_size=3,
    ).flatmap(
        lambda pairs: st.tuples(
            _ws_token("{"),
            st.just(",").flatmap(
                lambda c: st.tuples(
                    st.lists(_ws, max_size=1).map("".join),
                    st.just(c),
                    st.lists(_ws, max_size=1).map("".join),
                ).map(lambda t: t[0] + t[1] + t[2])
            ),
            st.just(pairs),
            _ws_token("}"),
        ).map(lambda t: t[0] + t[1].join(t[2]) + t[3])
    )

    return st.one_of(arr, obj)

# ---------- final strategy ----------

strategy = st.one_of(
    _with_extras(_value),
    _ws_padded(_value),
    _ws_interleaved_value(),
    _deep_nesting(),
    _malformed_docs,
    st.just("\ufeff{}"),
    st.just("\ufeff[]"),
    st.just("\ufeff1"),
    _ws_document(),  # NEW: whitespace-interleaved structural documents
)
```