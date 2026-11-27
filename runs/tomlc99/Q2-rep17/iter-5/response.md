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


# ---------- grammar-aware structured documents ----------

def _table_header():
    return st.one_of(
        st.tuples(st.just("["), _key(), st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just("[["), _key(), st.just("]]")).map(lambda t: "".join(t)),
    )


def _kv_line(depth):
    return st.tuples(_key(), st.just(" = "), _value(depth)).map(lambda t: "".join(t))


def _table_block(depth):
    header = _table_header()
    nbody = st.integers(min_value=0, max_value=4)
    body = nbody.flatmap(
        lambda n: st.lists(_kv_line(depth), min_size=n, max_size=n)
    ).map(lambda l: "\n".join(l))
    return st.tuples(header, st.just("\n"), body, st.just("\n")).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )


def _structured_doc(depth):
    pieces = st.lists(
        st.one_of(
            _kv_line(depth).map(lambda s: s + "\n"),
            _table_block(depth),
            _comment().map(lambda s: s + "\n"),
            st.just("\n"),
        ),
        min_size=1,
        max_size=6,
    ).map(lambda l: "".join(l))
    return pieces


# ---------- coverage-focused targeted fragments ----------

def _targeted_fragments():
    return st.sampled_from(
        [
            # whitespace / newline variations around structural tokens
            "a=1\n",
            "a =\t1\n",
            "  a = 1  \n",
            "a = 1 # trailing comment\n",
            "a = 1#no space\n",
            "[ t ]\n",
            "[ [ a ] ]\n",
            "[[ a ]]\n",
            "[a . b]\n",
            "[a.b.c]\n",
            "['lit']\n",
            '["basic"]\n',
            # arrays with varied whitespace / comments / trailing commas
            "a = []\n",
            "a = [ ]\n",
            "a = [1]\n",
            "a = [ 1 ]\n",
            "a = [1,]\n",
            "a = [1 , 2 , 3]\n",
            "a = [\n1,\n2,\n]\n",
            "a = [ # c\n1,\n]\n",
            "a = [1, # c\n2]\n",
            "a = [[1],[2]]\n",
            "a = [{b=1},{c=2}]\n",
            # inline tables with varied whitespace
            "a = {}\n",
            "a = { }\n",
            "a = {b=1}\n",
            "a = { b = 1 }\n",
            "a = {b=1, c=2}\n",
            "a = {b=1,}\n",
            "a = { b = 1, c = 2 }\n",
            "a = {b={c=1}}\n",
            "a = {b=[1,2]}\n",
            # numeric edge cases
            "a = +0\n",
            "a = -0\n",
            "a = 0.0\n",
            "a = -0.0\n",
            "a = 1e0\n",
            "a = 1E0\n",
            "a = 1e+0\n",
            "a = 1e-0\n",
            "a = 0x0\n",
            "a = 0xDEADBEEF\n",
            "a = 0o0\n",
            "a = 0o777\n",
            "a = 0b0\n",
            "a = 0b1111\n",
            "a = 9223372036854775807\n",
            "a = -9223372036854775808\n",
            "a = 9223372036854775808\n",
            "a = 18446744073709551615\n",
            "a = 18446744073709551616\n",
            "a = inf\n",
            "a = -inf\n",
            "a = nan\n",
            "a = -nan\n",
            # boolean / datetime
            "a = true\nb = false\n",
            "a = 1979-05-27\n",
            "a = 07:32:00\n",
            "a = 07:32:00.999999\n",
            "a = 1979-05-27T07:32:00\n",
            "a = 1979-05-27T07:32:00Z\n",
            "a = 1979-05-27T07:32:00-07:00\n",
            "a = 1979-05-27 07:32:00.123456+01:30\n",
            # strings with escapes / multiline
            'a = "\\t\\n\\r\\\\\\""\n',
            'a = "\\u00e9"\n',
            'a = "\\U0001F600"\n',
            "a = '''\nline1\nline2'''\n",
            'a = """\nline1\nline2"""\n',
            'a = """esc \\" quote"""\n',
            # empty / whitespace-only docs
            "\n",
            "\n\n\n",
            "   \n",
            "\t\n",
            "#\n",
            "# comment\n# comment2\n",
            # dotted keys and quoted keys
            "a.b = 1\n",
            "a.b.c.d = 1\n",
            '"a.b" = 1\n',
            "'a.b' = 1\n",
            '"a" . "b" = 1\n',
            # table then kv then table
            "[t1]\na = 1\n[t2]\nb = 2\n",
            "[[arr]]\na = 1\n[[arr]]\na = 2\n",
            "[a.b]\nc = 1\n[a]\nd = 2\n",
        ]
    )


# ---------- NEW: unterminated / truncation fuzzers for string & structure paths ----------

def _unterminated_strings():
    # Basic strings missing closing quote, with escapes and control chars
    body = st.lists(
        st.one_of(
            _safe_ascii,
            _escaped,
            st.characters(min_codepoint=0x01, max_codepoint=0x1f),
            st.characters(min_codepoint=0x80, max_codepoint=0x2fff),
        ),
        max_size=12,
    ).map(lambda l: "".join(l))
    return body.map(lambda b: 'a = "' + b)


def _unterminated_literal():
    body = st.lists(
        st.one_of(
            _safe_ascii.filter(lambda c: c != "'"),
            st.characters(min_codepoint=0x01, max_codepoint=0x1f),
        ),
        max_size=12,
    ).map(lambda l: "".join(l))
    return body.map(lambda b: "a = '" + b)


def _unterminated_ml():
    body = st.lists(
        st.one_of(
            _safe_ascii.filter(lambda c: c not in '"\\'),
            _escaped,
            st.just("\n"),
        ),
        max_size=12,
    ).map(lambda l: "".join(l))
    return st.one_of(
        body.map(lambda b: 'a = """' + b),
        body.map(lambda b: "a = '''" + b),
        body.map(lambda b: 'a = """' + b + '""'),
    )


def _truncated_structures():
    return st.sampled_from(
        [
            "a = [",
            "a = [1,",
            "a = [1, 2",
            "a = [\n1,\n2",
            "a = {",
            "a = {b",
            "a = {b=",
            "a = {b=1",
            "a = {b=1,",
            "a = {b=[",
            "a = [[",
            "a = [[a",
            "a = [[a]",
            "[",
            "[a",
            "[a.",
            "[a.b",
            "[[a",
            "[[a]",
            "a.",
            "a.b.",
            "a = ",
            "a",
            "a = 0x",
            "a = 0o",
            "a = 0b",
            "a = 1e",
            "a = 1e+",
            "a = 1.",
            "a = -",
            "a = 1979-",
            "a = 1979-05-",
            "a = 1979-05-27T",
            "a = 1979-05-27T07:",
            "a = 1979-05-27T07:32:",
            "a = 1979-05-27T07:32:00+",
            "a = 1979-05-27T07:32:00+01:",
        ]
    )


def _escape_edge_cases():
    return st.sampled_from(
        [
            'a = "\\u"\n',
            'a = "\\u0"\n',
            'a = "\\u00"\n',
            'a = "\\u000"\n',
            'a = "\\U"\n',
            'a = "\\U0"\n',
            'a = "\\U0000000"\n',
            'a = "\\x41"\n',
            'a = "\\uD800"\n',
            'a = "\\uDFFF"\n',
            'a = "\\U00110000"\n',
            'a = "\\UFFFFFFFF"\n',
            'a = "\\\n"\n',
            'a = "\\\r\n"\n',
            'a = "\\ "\n',
            'a = "\\\t"\n',
            'a = "\\\x01"\n',
        ]
    )


def _boundary_numbers():
    return st.sampled_from(
        [
            "a = 0\n",
            "a = -0\n",
            "a = 00\n",
            "a = 01\n",
            "a = 0_1\n",
            "a = 1_000\n",
            "a = 1__0\n",
            "a = _1\n",
            "a = 1_\n",
            "a = 0x_1\n",
            "a = 0x1_\n",
            "a = 0o_7\n",
            "a = 0b_1\n",
            "a = 1e_1\n",
            "a = 1.0e\n",
            "a = .e1\n",
            "a = .\n",
            "a = +.5\n",
            "a = -.5\n",
            "a = +inf\n",
            "a = +nan\n",
            "a = infinity\n",
            "a = nanx\n",
            "a = 1.0.0\n",
            "a = 1e1e1\n",
            "a = 0xG\n",
            "a = 0o9\n",
            "a = 0b3\n",
        ]
    )


def _table_edge_cases():
    return st.sampled_from(
        [
            "[]\n",
            "[[]]\n",
            "[.]\n",
            "[a.]\n",
            "[.a]\n",
            "[a..b]\n",
            "[ a ]\n",
            "[\ta\t]\n",
            "[a] # c\n",
            "[a]#c\n",
            "[a]\n\n",
            "[a]\r\n",
            "[[a.b]]\n",
            "[['a']]\n",
            '[["a"]]\n',
            "[a b]\n",
            "[a\tb]\n",
            "[a=b]\n",
            "[a,b]\n",
            "[a]b=1\n",
            "[[a]]b=1\n",
            "[a]\n[a]\n",
            "[[a]]\n[a]\n",
            "[a]\n[[a]]\n",
        ]
    )


def _inline_table_edge_cases():
    return st.sampled_from(
        [
            "a = {,}\n",
            "a = {b=1,,}\n",
            "a = {b=1 c=2}\n",
            "a = {b=1;c=2}\n",
            "a = {b=1\n}\n",
            "a = {\nb=1}\n",
            "a = {b=1,}\n",
            "a = { b = 1 , }\n",
            "a = {b=}\n",
            "a = {=1}\n",
            "a = {b}\n",
            "a = {b=1, b=2}\n",
            "a = {b.c=1}\n",
            "a = {b.c=1, b.d=2}\n",
            "a = {b={}}\n",
            "a = {b=[]}\n",
            "a = {b=1,}\n",
        ]
    )


def _array_edge_cases():
    return st.sampled_from(
        [
            "a = [,]\n",
            "a = [1,,]\n",
            "a = [,1]\n",
            "a = [1 2]\n",
            "a = [1;2]\n",
            "a = [1\n2]\n",
            "a = [\n]\n",
            "a = [\n,\n]\n",
            "a = [ # c ]\n",
            "a = [1 # c\n,2]\n",
            "a = [1, # c\n]\n",
            "a = [1,\n# c\n2]\n",
            "a = [[[]]]\n",
            "a = [[],[],]\n",
            "a = [{},{}]\n",
            "a = [ { } ]\n",
        ]
    )


def _comment_edge_cases():
    return st.sampled_from(
        [
            "#\n",
            "#\r\n",
            "# \n",
            "# \x01 \n",
            "# \x7f \n",
            "# \u00e9 \n",
            "a = 1 #\n",
            "a = 1 # \n",
            "a = 1 #\r\n",
            "#\n#\n",
            "a = 1\n#\nb = 2\n",
            "a = 1#\n",
        ]
    )


# ---------- NEW: token-boundary / whitespace-mutation fuzzers ----------

_TOKEN_WS = st.sampled_from(["", " ", "\t", "  ", " \t ", "\n", "\r\n", "\r"])


def _ws_tolerant_kv():
    # key <ws> = <ws> value, with arbitrary whitespace incl newlines
    return st.builds(
        lambda k, w1, w2, w3, v: k + w1 + "=" + w2 + v + w3,
        _key(),
        _TOKEN_WS,
        _TOKEN_WS,
        st.one_of(_scalar_value(), _array(1), _inline_table(1)),
        st.sampled_from(["", "\n", "\r\n", " # c\n"]),
    ).map(lambda s: s + "\n")


def _ws_tolerant_header():
    return st.builds(
        lambda w1, b1, k, b2, w2: w1 + b1 + k + b2 + w2,
        _TOKEN_WS,
        st.sampled_from(["[", "[["]),
        _key(),
        st.sampled_from(["]", "]]"]),
        _TOKEN_WS