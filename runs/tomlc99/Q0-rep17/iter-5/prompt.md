Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

_ascii_print = st.characters(min_codepoint=0x20, max_codepoint=0x7e)
_safe_ascii = st.characters(min_codepoint=0x20, max_codepoint=0x7e).filter(
    lambda c: c not in '"\\\n\r'
)

_hex = st.characters(min_codepoint=0x30, max_codepoint=0x39).flatmap(
    lambda d: st.sampled_from([d] + [chr(c) for c in range(0x41, 0x47)])
)
_hex4 = st.tuples(*([_hex] * 4)).map(lambda t: "".join(t))
_hex8 = st.tuples(*([_hex] * 8)).map(lambda t: "".join(t))


def _esc():
    simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
    uni = _hex4.map(lambda h: "\\u" + h)
    exu = _hex8.map(lambda h: "\\U" + h)
    return st.one_of(simple, uni, exu)


_escaped = st.one_of(_esc(), st.just("\\"))


def _basic_char():
    return st.one_of(
        _safe_ascii,
        _escaped,
        st.characters(min_codepoint=0x01, max_codepoint=0x08),
        st.characters(min_codepoint=0x0b, max_codepoint=0x0c),
        st.characters(min_codepoint=0x0e, max_codepoint=0x1f),
        st.characters(min_codepoint=0x7f, max_codepoint=0x7f),
        st.characters(min_codepoint=0x80, max_codepoint=0x2fff),
    )


def _basic_string():
    return st.lists(_basic_char(), max_size=20).map(lambda l: '"' + "".join(l) + '"')


def _literal_char():
    return st.one_of(
        _safe_ascii.filter(lambda c: c != "'"),
        st.characters(min_codepoint=0x01, max_codepoint=0x08),
        st.characters(min_codepoint=0x0b, max_codepoint=0x0c),
        st.characters(min_codepoint=0x0e, max_codepoint=0x1f),
        st.characters(min_codepoint=0x80, max_codepoint=0x2fff),
    )


def _literal_string():
    return st.lists(_literal_char(), max_size=20).map(lambda l: "'" + "".join(l) + "'")


def _ml_basic_char():
    return st.one_of(
        _safe_ascii.filter(lambda c: c not in '"\\'),
        _escaped,
        st.just("\n"),
        st.just("\r\n"),
        st.characters(min_codepoint=0x01, max_codepoint=0x08),
        st.characters(min_codepoint=0x0b, max_codepoint=0x0c),
        st.characters(min_codepoint=0x0e, max_codepoint=0x1f),
        st.characters(min_codepoint=0x80, max_codepoint=0x2fff),
    )


def _ml_basic_string():
    return st.lists(_ml_basic_char(), max_size=15).map(
        lambda l: '"""' + "".join(l) + '"""'
    )


def _ml_literal_string():
    return st.lists(
        st.one_of(
            _safe_ascii.filter(lambda c: c != "'"),
            st.just("\n"),
            st.characters(min_codepoint=0x01, max_codepoint=0x08),
            st.characters(min_codepoint=0x80, max_codepoint=0x2fff),
        ),
        max_size=15,
    ).map(lambda l: "'''" + "".join(l) + "'''")


def _string():
    return st.one_of(
        _basic_string(), _literal_string(), _ml_basic_string(), _ml_literal_string()
    )


# ---------- numbers ----------

_digit = st.characters(min_codepoint=0x30, max_codepoint=0x39)
_digit19 = st.characters(min_codepoint=0x31, max_codepoint=0x39)
_hexd = st.characters(min_codepoint=0x30, max_codepoint=0x39).flatmap(
    lambda d: st.sampled_from([d] + [chr(c) for c in range(0x41, 0x47)] + [chr(c) for c in range(0x61, 0x67)])
)
_octd = st.characters(min_codepoint=0x30, max_codepoint=0x37)
_bind = st.sampled_from(["0", "1"])


def _digits_run(d, min_len=1, max_len=12):
    return st.lists(d, min_size=min_len, max_size=max_len).map(lambda l: "".join(l))


def _dec_int():
    sign = st.sampled_from(["", "", "+", "-"])
    body = st.one_of(
        _digits_run(_digit, 1, 20),
        st.tuples(_digit19, _digits_run(st.one_of(_digit, st.just("_")), 0, 20)).map(
            lambda t: t[0] + t[1]
        ),
        st.just("0"),
        st.just("007"),
        st.just("0000"),
        _digits_run(_digit, 18, 19).map(lambda s: s),  # near 64-bit boundaries
        _digits_run(_digit, 30, 40),  # beyond 64 bits
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])


def _hex_int():
    return st.tuples(
        st.just("0x"),
        st.lists(_hexd, min_size=1, max_size=16).map(lambda l: "".join(l)),
    ).map(lambda t: t[0] + t[1])


def _oct_int():
    return st.tuples(
        st.just("0o"),
        st.lists(_octd, min_size=1, max_size=16).map(lambda l: "".join(l)),
    ).map(lambda t: t[0] + t[1])


def _bin_int():
    return st.tuples(
        st.just("0b"),
        st.lists(_bind, min_size=1, max_size=16).map(lambda l: "".join(l)),
    ).map(lambda t: t[0] + t[1])


def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())


def _float():
    sign = st.sampled_from(["", "", "+", "-"])
    intpart = st.one_of(
        st.just(""),
        st.just("0"),
        _digits_run(_digit, 1, 10),
        st.just("007"),
    )
    frac = st.one_of(
        st.just(""),
        st.tuples(st.just("."), _digits_run(_digit, 0, 10)).map(lambda t: t[0] + t[1]),
    )
    exp = st.one_of(
        st.just(""),
        st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            _digits_run(_digit, 1, 4),
        ).map(lambda t: t[0] + t[1] + t[2]),
        st.just("e309"),
        st.just("E-400"),
    )
    special = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])
    normal = st.tuples(intpart, frac, exp).map(lambda t: t[0] + t[1] + t[2]).filter(
        lambda s: s != ""
    )
    return st.one_of(
        st.tuples(sign, special).map(lambda t: t[0] + t[1]),
        st.tuples(sign, normal).map(lambda t: t[0] + t[1]),
        st.just("1."),
        st.just(".5"),
        st.just("+1.0e10"),
        st.just("1e309"),
    )


# ---------- dates ----------

def _two():
    return _digits_run(_digit, 2, 2)


def _four():
    return _digits_run(_digit, 4, 4)


def _partial_time():
    sec = st.one_of(
        st.tuples(_two(), st.just(":"), _two()).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(
            _two(), st.just(":"), _two(), st.just("."), _digits_run(_digit, 1, 6)
        ).map(lambda t: "".join(t)),
    )
    return st.tuples(_two(), st.just(":"), sec).map(lambda t: t[0] + t[1] + t[2])


def _full_date():
    return st.tuples(_four(), st.just("-"), _two(), st.just("-"), _two()).map(
        lambda t: "".join(t)
    )


def _offset():
    return st.one_of(
        st.just("Z"),
        st.just("z"),
        st.tuples(
            st.sampled_from(["+", "-"]), _two(), st.just(":"), _two()
        ).map(lambda t: "".join(t)),
    )


def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    offset_dt = st.tuples(
        _full_date(), delim, _partial_time(), _offset()
    ).map(lambda t: "".join(t))
    local_dt = st.tuples(_full_date(), delim, _partial_time()).map(
        lambda t: "".join(t)
    )
    local_date = _full_date()
    local_time = _partial_time()
    return st.one_of(
        offset_dt,
        local_dt,
        local_date,
        local_time,
        st.just("1979-02-30"),
        st.just("1979-05-27 07:32:00Z"),
        st.just("1979-13-45T99:99:99+99:99"),
    )


# ---------- keys ----------

_unquoted_char = st.sampled_from(
    [chr(c) for c in range(0x30, 0x3a)]
    + [chr(c) for c in range(0x41, 0x5b)]
    + [chr(c) for c in range(0x61, 0x7b)]
    + ["-", "_"]
)


def _unquoted_key():
    return st.one_of(
        st.lists(_unquoted_char, min_size=1, max_size=12).map(lambda l: "".join(l)),
        st.just("a" * 10000),
        st.just("key"),
        st.just("0"),
    )


def _simple_key():
    return st.one_of(
        _unquoted_key(),
        _basic_string(),
        _literal_string(),
        st.just('""'),
    )


def _key():
    dotted = st.lists(_simple_key(), min_size=2, max_size=3).map(lambda l: ".".join(l))
    return st.one_of(_simple_key(), dotted)


# ---------- values (recursive) ----------

def _bool():
    return st.sampled_from(["true", "false"])


def _scalar_value():
    return st.one_of(
        _string(),
        _integer(),
        _float(),
        _bool(),
        _date_time(),
    )


def _comment():
    body = st.lists(
        st.one_of(
            st.characters(min_codepoint=0x20, max_codepoint=0x7e).filter(lambda c: c != "\n"),
            st.characters(min_codepoint=0x01, max_codepoint=0x08),
            st.characters(min_codepoint=0x80, max_codepoint=0x2fff),
        ),
        max_size=15,
    ).map(lambda l: "".join(l))
    return body.map(lambda b: "#" + b)


def _ws():
    return st.lists(st.sampled_from([" ", "\t"]), max_size=3).map(lambda l: "".join(l))


def _nl():
    return st.sampled_from(["\n", "\r\n"])


def _comment_or_nl():
    return st.lists(
        st.tuples(st.one_of(_comment(), st.just("")), _nl()).map(lambda t: t[0] + t[1]),
        max_size=2,
    ).map(lambda l: "".join(l))


def _value(depth):
    if depth <= 0:
        return _scalar_value()
    return st.one_of(
        _scalar_value(),
        _array(depth - 1),
        _inline_table(depth - 1),
    )


def _array_values(depth):
    elem = st.tuples(
        _comment_or_nl(),
        _value(depth),
        st.one_of(_comment(), st.just("")),
        st.just(","),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3])
    return st.one_of(
        st.lists(elem, min_size=1, max_size=4).map(lambda l: "".join(l)),
        st.tuples(_comment_or_nl(), _value(depth), st.one_of(_comment(), st.just("")))
        .map(lambda t: t[0] + t[1] + t[2]),
    )


def _array(depth):
    inner = st.one_of(
        st.just(""),
        st.tuples(_comment_or_nl(), _array_values(depth), _comment_or_nl()).map(
            lambda t: t[0] + t[1] + t[2]
        ),
    )
    return st.tuples(
        st.just("["), inner, st.just("]")
    ).map(lambda t: t[0] + t[1] + t[2])


def _inline_table_kv(depth):
    return st.tuples(
        _ws(), _key(), _ws(), st.just("="), _ws(), _value(depth)
    ).map(lambda t: "".join(t))


def _inline_table(depth):
    body = st.one_of(
        st.just(""),
        st.lists(_inline_table_kv(depth), min_size=1, max_size=3).map(
            lambda l: ", ".join(l)
        ),
        st.lists(_inline_table_kv(depth), min_size=1, max_size=2).map(
            lambda l: ", ".join(l) + ","
        ),
    )
    return st.tuples(st.just("{"), body, st.just("}")).map(
        lambda t: t[0] + t[1] + t[2]
    )


# ---------- deep nesting band ----------

def _deep_array():
    depth = st.integers(min_value=1500, max_value=2048)
    return depth.map(lambda d: "[" * d + "]" * d)


def _deep_inline_table():
    depth = st.integers(min_value=200, max_value=400)
    return depth.map(lambda d: "{a=" * d + "1" + "}" * d)


# ---------- document pieces ----------

def _key_value(depth):
    return st.tuples(
        _ws(), _key(), _ws(), st.just("="), _ws(), _value(depth), st.one_of(_comment(), st.just(""))
    ).map(lambda t: "".join(t))


def _standard_table():
    return st.tuples(_ws(), st.just("["), _key(), st.just("]")).map(
        lambda t: "".join(t)
    )


def _array_table():
    return st.tuples(_ws(), st.just("[["), _key(), st.just("]]")).map(
        lambda t: "".join(t)
    )


def _expression(depth):
    return st.one_of(
        _key_value(depth),
        _standard_table(),
        _array_table(),
        _comment(),
        st.just(""),
    )


def _malformed():
    return st.sampled_from(
        [
            'a = "unterminated',
            "a = [1, 2",
            "a = {b = 1",
            "a = {b = 1\n}",
            "[table",
            "[[arr]",
            "a =",
            "= 1",
            "a = 1 2",
            "a = [1,,2]",
            "a = {,}",
            "a = \\q",
            "a = 'x",
            "a = '''x",
            'a = """x',
            "a = 1.\n.b",
            "\x00",
            "a = 1\x00",
            "key with space = 1",
            "a = 1\nb = 2\na = 3",
            "[t]\n[t]",
            "a = {b = 1, b = 2}",
            "a = [1 2]",
            "a = tru",
            "a = 0x",
            "a = 0o8",
            "a = 0b2",
            "a = 1e",
            "[a.]",
            "a..b = 1",
            "a = \"\\u12\"",
            "a = \"\\U0011FFFF\"",
            "\ufeffa = 1",
            "a = 1\rb = 2",
        ]
    )


def _document(depth):
    lines = st.lists(_expression(depth), min_size=0, max_size=6)
    body = lines.map(lambda l: "\n".join(l))
    trailing = st.sampled_from(["", "\n", "\r\n"])
    return st.tuples(body, trailing).map(lambda t: t[0] + t[1])


def _complete_doc():
    return st.one_of(
        _document(2),
        _document(0),
        _deep_array().map(lambda s: "a = " + s),
        _deep_inline_table().map(lambda s: "a = " + s),
        st.just(""),
        st.just("# only a comment"),
        st.just("[t]\n"),
        st.just("[[a]]\n[[a]]\n"),
        st.just('"" = 1\n'),
        st.just("a.b.c = 1\n"),
        st.just('"quoted key" = 1\n'),
        st.just("a = 007\n"),
        st.just("a = 1.\n"),
        st.just("a = .5\n"),
        st.just("a = {b = 1,}\n"),
        st.just("a = 1979-02-30\n"),
        st.just("a = [\n  1, # c\n  2,\n]\n"),
        st.just("a = \"x\x01y\"\n"),
        st.just("# ctrl \x01 comment\n"),
        st.just("a = \"\\u0000\"\n"),
    )


# ---------- new targeted generators ----------

def _long_string():
    return st.lists(_basic_char(), min_size=1000, max_size=5000).map(
        lambda l: "a = " + '"' + "".join(l) + '"'
    )


def _many_pairs():
    return st.lists(
        st.tuples(_unquoted_key(), st.just(" = "), _scalar_value()).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        min_size=50,
        max_size=200,
    ).map(lambda l: "\n".join(l) + "\n")


def _many_tables():
    return st.lists(
        st.tuples(st.just("[t"), _digits_run(_digit, 1, 3), st.just("]")).map(
            lambda t: "".join(t)
        ),
        min_size=20,
        max_size=100,
    ).map(lambda l: "\n".join(l) + "\n")


def _many_array_tables():
    return st.lists(
        st.tuples(st.just("[[a"), _digits_run(_digit, 1, 3), st.just("]]")).map(
            lambda t: "".join(t)
        ),
        min_size=20,
        max_size=100,
    ).map(lambda l: "\n".join(l) + "\n")


def _wide_inline_table():
    return st.lists(
        st.tuples(_unquoted_key(), st.just(" = "), _integer()).map(
            lambda t: t[0] + t[1] + t[2]
        ),
        min_size=20,
        max_size=100,
    ).map(lambda l: "a = {" + ", ".join(l) + "}\n")


def _long_key():
    return st.lists(_unquoted_char, min_size=1000, max_size=5000).map(
        lambda l: "".join(l) + " = 1\n"
    )


def _mixed_ws():
    return st.lists(
        st.sampled_from([" ", "\t", "\n", "\r\n"]), min_size=1, max_size=50
    ).map(lambda l: "a" + "".join(l) + "= 1\n")


# ---------- new: mutation-based fuzzing for deeper coverage ----------

_BASE_SNIPPETS = [
    "a = 1\n",
    "a = 1.5\n",
    "a = 0x1F\n",
    "a = 0o17\n",
    "a = 0b1010\n",
    "a = true\n",
    "a = false\n",
    "a = inf\n",
    "a = nan\n",
    "a = 1979-05-27T07:32:00Z\n",
    "a = 1979-05-27 07:32:00\n",
    "a = 1979-05-27\n",
    "a = 07:32:00\n",
    'a = "hello"\n',
    "a = 'world'\n",
    'a = """multi\nline"""\n',
    "a = '''multi\nline'''\n",
    "a = [1, 2, 3]\n",
    "a = []\n",
    "a = {}\n",
    "a = {b = 1, c = 2}\n",
    "a.b.c = 1\n",
    '"a b" = 1\n',
    "'a b' = 1\n",
    "[table]\n",
    "[[array]]\n",
    "[a.b.c]\n",
    "[[a.b.c]]\n",
    "# comment\n",
    "a = 1 # trailing\n",
]

_MUT_INSERTS = [
    " ", "\t", "\n", "\r\n", ",", "=", "[", "]", "{", "}", '"', "'", "#",
    "\\", ".", ":", "-", "+", "e", "E", "\x00", "\x01", "\x7f",
    "true", "false", "inf", "nan", "0x", "0o", "0b", "T", "Z",
]

_MUT_DELETE = st.integers(min_value=1, max_value=8)


def _mutated_doc():
    base = st.sampled_from(_BASE_SNIPPETS)

    def _mutate(s):
        # apply a small number of random mutations
        operations = st.lists(
            st.one_of(
                st.tuples(
                    st.integers(min_value=0, max_value=max(0, len(s))),
                    st.sampled_from(_MUT_INSERTS),
                ).map(lambda t: ("insert", t[0], t[1])),
                st.tuples(
                    st.integers(min_value=0, max_value=max(0, len(s) - 1)),
                    _MUT_DELETE,
                ).map(lambda t: ("delete", t[0], t[1])),
                st.tuples(
                    st.integers(min_value=0, max_value=max(0, len(s) - 1)),
                    st.sampled_from(_MUT_INSERTS),
                ).map(lambda t: ("replace", t[0], t[1])),
            ),
            min_size=1,
            max_size=4,
        )
        return operations.map(lambda ops: _apply_muts(s, ops))

    return base.flatmap(_mutate)


def _apply_muts(s, ops):
    # deterministic application of mutation operations to a string
    out = s
    for op in ops:
        kind, pos, arg = op
        pos = min(pos, len(out))
        if kind == "insert":
            out = out[:pos] + arg + out[pos:]
        elif kind == "delete":
            end = min(pos + arg, len(out))
            out = out[:pos] + out[end:]
        elif kind == "replace":
            if out:
                out = out[:pos] + arg + out[pos + 1:]
    return out


# ---------- improved: structured-grammar mutation & edge-case generators ----------

def _key_path_with_dots():
    # keys with repeated dots, trailing dots, empty segments
    return st.lists(
        st.one_of(_unquoted_key(), st.just("")), min_size=2, max_size=6
    ).map(lambda l: ".".join(l) + " = 1\n")


def _nested_tables_deep():
    # deeply nested table headers
    return st.integers(min_value=20, max_value=200).map(
        lambda d: "[" + ".".join("k%d" % i for i in range(d)) + "]\n"
    )


def _array_of_tables_mixed():
    # interleave [[a]] and [a.b] to stress the array-of-tables state machine
    return st.lists(
        st.one_of(
            st.just("[[a]]\n"),
            st.just("[a.b]\n"),
            st.just("[a]\n"),
            st.just("a = 1\n"),
            st.just("[[a.b]]\n"),
        ),
        min_size=2,
        max_size=15,
    ).map(lambda l: "".join(l))


def _string_edge_cases():
    return st.sampled_from(
        [
            'a = ""\n',
            "a = ''\n",
            'a = """"""\n',
            "a = ''''''\n",
            'a = """\\"""\n',
            "a = '''\\''''\n",
            'a = "\\uD800"\n',
            'a = "\\U00110000"\n',
            'a = "\\uFFFF"\n',
            'a = "tab\there"\n',
            "a = 'ctrl\x01'\n",
            'a = """x\\\n   y"""\n',
            "a = '''x\\\n   y'''\n",
            'a = "\\\\"\n',
            'a = "\\""\n',
            'a = """a""b"""\n',
            "a = '''a''b'''\n",
            'a = """a""""\n',
            "a = '''a''''\n",
        ]
    )


def _number_edge_cases():
    return st.sampled_from(
        [
            "a = 0\n",
            "a = -0\n",
            "a = +0\n",
            "a = 00\n",
            "a = 0_0\n",
            "a = 1_000\n",
            "a = 1__0\n",
            "a = _1\n",
            "a = 1_\n",
            "a = 0x_0\n",
            "a = 0xDEADBEEF\n",
            "a = 0xFFFFFFFFFFFFFFFF\n",
            "a = 0xFFFFFFFFFFFFFFFFF\n",
            "a = 9223372036854775807\n",
            "a = -9223372036854775808\n",
            "a = 9223372036854775808\n",
            "a = 18446744073709551615\n",
            "a = 18446744073709551616\n",
            "a = 1e400\n",
            "a = -1e400\n",
            "a = 1.7976931348623157e308\n",
            "a = 4.9406564584124654e-324\n",
            "a = 1e-400\n",
            "a = 0.0\n",
            "a = -0.0\n",
            "a = 00.00\n",
            "a = 1.e10\n",
            "a = .e10\n",
            "a = 1e+\n",
            "a = 1e-\n",
        ]
    )


def _date_edge_cases():
    return st.sampled_from(
        [
            "a = 0000-00-00\n",
            "a = 9999-99-99\n",
            "a = 1979-05-27T00:00:00.999999Z\n",
            "a = 1979-05-27T00:00:00.1234567Z\n",
            "a = 1979-05-27T00:00:00-00:00\n",
            "a = 1979-05-27T00:00:00+23:59\n",
            "a = 1979-05-27T24:00:00Z\n",
            "a = 1979-05-27T23:60:00Z\n",
            "a = 1979-05-27T23:59:60Z\n",
            "a = 1979-05-27T23:59:61Z\n",
            "a = 1979-05-27 00:00:00\n",
            "a = 1979-05-27t00:00:00z\n",
            "a = 00:00:00\n",
            "a = 23:59:59.999999\n",
        ]
    )


def _comment_edge_cases():
    return st.sampled_from(
        [
            "#\n",
            "# \n",
            "#\x01\n",
            "# \x7f\n",
            "# no newline at EOF",
            "#\r\n",
            "a = 1#no space\n",
            "a = 1 #\n",
            "a = 1 # \x01\n",
        ]
    )


def _crlf_docs():
    return st.lists(
        st.one_of(
            st.just("a = 1\r\n"),
            st.just("[t]\r\n"),
            st.just("# c\r\n"),
            st.just("\r\n"),
            st.just("[[a]]\r\n"),
        ),
        min_size=1,
        max_size=10,
    ).map(lambda l: "".join(l))


def _bom_and_prefix():
    return st.sampled_from(
        [
            "\ufeffa = 1\n",
            "\ufeff\n",
            "\ufeff[t]\n",
            " \n\t\na = 1\n",
            "\r\n\r\na = 1\n",
        ]
    )


def _inline_table_edge():
    return st.sampled_from(
        [
            "a = {}\n",
            "a = { }\n",
            "a = {b=1}\n",
            "a = {b=1,c=2}\n",
            "a = {b=1, c=2,}\n",
            "a = {b={c={d=1}}}\n",
            "a = {b=[1,2,3]}\n",
            "a = {b=1,}\n",
            "a = {,b=1}\n",
            "a = {\n b = 1\n}\n",
            "a = {b.c = 1}\n",
            'a = {"b" = 1}\n',
            "a = {b = 1, b = 2}\n",
        ]
    )


def _array_edge():
    return st.sampled_from(
        [
            "a = []\n",
            "a = [ ]\n",
            "a = [1]\n",
            "a = [1,]\n",
            "a = [,1]\n",
            "a = [1,,2]\n",
            "a = [\n1,\n2,\n]\n",
            "a = [1 # c\n]\n",
            "a = [[1],[2]]\n",
            "a = [{b=1},{b=2}]\n",
            "a = [1, 2 # trailing\n]\n",
            "a = [ # leading\n1]\n",
        ]
    )


def _table_redefinition():
    return st.sampled_from(
        [
            "[a]\n[a]\n",
            "[a]\nb = 1\n[a]\n",
            "[[a]]\n[a]\n",
            "[a]\n[[a]]\n",
            "a = 1\n[a]\n",
            "[a.b]\n[a]\n",
            "[a]\n[a.b]\n",
            "[[a]]\n[[a]]\n[a.b]\n[[a]]\n",
            "a.b = 1\n[a]\n",
            "[a]\nb.c = 1\n[a.b]\n",
        ]
    )


def _empty_and_comment_only():
    return st.sampled_from(
        [
            "",
            "\n",
            "\r\n",
            " ",
            "\t",
            "#\n",
            "# c\n# d\n",
            "\n\n\n",
            " # indented comment\n",
        ]
    )


def _string_grammar_roundtrip():
    # build a value and wrap it as a key-value to exercise the full grammar
    return _value(3).map(lambda v: "a = " + v + "\n")


strategy = st.one_of(
    _complete_doc(),
    _malformed(),
    _document(3),
    _key_value(2).map(lambda s: s + "\n"),
    _value(3).map(lambda s: "a = " + s + "\n"),
    _long_string(),
    _many_pairs(),
    _many_tables(),
    _many_array_tables(),
    _wide_inline_table(),
    _long_key(),
    _mixed_ws(),
    _mutated_doc(),
    _key_path_with_dots(),
    _nested_tables_deep(),
    _array_of_tables_mixed(),
    _string_edge_cases(),
    _number_edge_cases(),
    _date_edge_cases(),
    _comment_edge_cases(),
    _crlf_docs(),
    _bom_and_prefix(),
    _inline_table_edge(),
    _array_edge(),
    _table_redefinition(),
    _empty_and_comment_only(),
    _string_grammar_roundtrip(),
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.