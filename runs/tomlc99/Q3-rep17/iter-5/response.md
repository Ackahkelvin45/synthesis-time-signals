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


def _utf8_edges():
    # exercise toml_utf8_to_ucs / toml_ucs_to_utf8 / norm_lit_str / toml_rtos paths
    return st.sampled_from(
        [
            # multi-byte UTF-8 in basic strings (escaped & raw)
            'a = "caf\u00e9"\n',
            'a = "\u4e2d\u6587"\n',
            'a = "\U0001F600"\n',
            'a = "\u00e9\u00e8\u00ea"\n',
            'a = "\\u00e9"\n',
            'a = "\\U0001F600"\n',
            # multi-byte UTF-8 in literal strings (norm_lit_str)
            "a = 'caf\u00e9'\n",
            "a = '\u4e2d\u6587'\n",
            "a = '\U0001F600'\n",
            # multi-byte in multiline strings
            'a = """\u00e9\n\u4e2d"""\n',
            "a = '''\u00e9\n\u4e2d'''\n",
            # multi-byte UTF-8 in keys
            '"\u00e9" = 1\n',
            "'\u4e2d' = 1\n",
            '"\U0001F600" = 1\n',
            # multi-byte in comments
            "# \u00e9\u4e2d\U0001F600\n",
            # boundaries of UTF-8 encodings
            'a = "\u007f"\n',
            'a = "\u0080"\n',
            'a = "\u07ff"\n',
            'a = "\u0800"\n',
            'a = "\uffff"\n',
            'a = "\U00010000"\n',
            'a = "\U0010FFFF"\n',
            # invalid UTF-8 bytes via escapes
            'a = "\\uD800"\n',
            'a = "\\uDFFF"\n',
            'a = "\\U00110000"\n',
            # bare invalid UTF-8 bytes (parser should reject cleanly)
            b'a = "\xff"\n'.decode("latin-1"),
            b'a = "\xc3"\n'.decode("latin-1"),
            b'a = "\xe4\xb8"\n'.decode("latin-1"),
            # BOM variants
            "\ufeffa = 1\n",
            "\ufeff\ufeffa = 1\n",
            # raw bytes that look like UTF-8 continuation
            b'\x80'.decode("latin-1"),
            b'\xc0\x80'.decode("latin-1"),
        ]
    )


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


def _rtos_edges():
    # Drive toml_rtos / toml_rtob / toml_rtoi / toml_rtod / toml_rtots conversion paths
    return st.one_of(
        # integers -> toml_rtoi
        st.sampled_from(
            [
                "a = 0\n",
                "a = -0\n",
                "a = +0\n",
                "a = 9223372036854775807\n",
                "a = -9223372036854775808\n",
                "a = 9223372036854775808\n",
                "a = -9223372036854775809\n",
                "a = 0x7FFFFFFFFFFFFFFF\n",
                "a = 0xFFFFFFFFFFFFFFFF\n",
                "a = 0o777777777777777777777\n",
                "a = 0b111111111111111111111111111111111111111111111111111111111111111\n",
                "a = 1_000_000\n",
                "a = 0x_1\n",
                "a = 0b_1\n",
                "a = 0o_1\n",
                "a = 00\n",
                "a = 01\n",
                "a = -01\n",
            ]
        ),
        # floats -> toml_rtod
        st.sampled_from(
            [
                "a = 0.0\n",
                "a = -0.0\n",
                "a = +0.0\n",
                "a = 1.7976931348623157e308\n",
                "a = 1.7976931348623159e308\n",
                "a = 5e-324\n",
                "a = 1e-400\n",
                "a = 1e400\n",
                "a = inf\n",
                "a = -inf\n",
                "a = nan\n",
                "a = 1_0.0_1e1_0\n",
                "a = 0.0e0\n",
            ]
        ),
        # bools -> toml_rtob
        st.sampled_from(["a = true\n", "a = false\n"]),
        # datetime -> toml_rtots
        st.sampled_from(
            [
                "a = 1979-05-27T07:32:00Z\n",
                "a = 1979-05-27T00:32:00-07:00\n",
                "a = 1979-05-27T00:32:00.999999-07:00\n",
                "a = 1979-05-27T07:32:00\n",
                "a = 1979-05-27\n",
                "a = 07:32:00\n",
                "a = 00:32:00.999999\n",
                "a = 1979-05-27T07:32:00.999999Z\n",
                "a = 0000-01-01\n",
                "a = 9999-12-31T23:59:59Z\n",
                "a = 1979-05-27 07:32:00\n",
                "a = 1979-05-27t07:32:00z\n",
                "a = 1979-05-27T24:00:00Z\n",
                "a = 1979-05-27T07:60:00Z\n",
                "a = 1979-05-27T07:32:60Z\n",
                "a = 1979-02-29\n",
                "a = 1979-04-31\n",
                "a = 1979-00-01\n",
                "a = 1979-13-01\n",
            ]
        ),
        # strings -> toml_rtos (incl. escapes and multiline)
        st.sampled_from(
            [
                'a = "\\b\\t\\n\\f\\r\\"\\\\"\n',
                'a = "\\u0000\\u001F\\u007F\\u0080\\uFFFF"\n',
                'a = "\\U00000000\\U0000FFFF\\U0010FFFF"\n',
                'a = "\\uD800"\n',
                'a = "\\uDFFF"\n',
                'a = "\\U00110000"\n',
                'a = "\\UFFFFFFFF"\n',
                'a = "\\x41"\n',
                'a = "\\q"\n',
                'a = ""\n',
                "a = ''\n",
                'a = """\n"""\n',
                "a = '''\n'''\n",
                'a = """\\\n   foo"""\n',
                'a = """a\\\n   b"""\n',
                "a = '''a\\\n   b'''\n",
                'a = """\\"""\n',
            ]
        ),
        # literal strings -> norm_lit_str
        st.sampled_from(
            [
                "a = 'x'\n",
                "a = 'x y z'\n",
                "a = 'tab\there'\n",
                "a = 'multi\nline'\n",
                "a = '''\nline1\nline2\n'''\n",
                "a = ''''''\n",
                "a = ''''''''\n",
                "a = '''''''''\n",
                "a = 'caf\u00e9'\n",
                "a = '\\n'\n",
                "a = '\\\\'\n",
            ]
        ),
    )


def _utf8_roundtrip():
    # Directly exercise toml_utf8_to_ucs / toml_ucs_to_utf8 with strings of
    # varying lengths and codepoint boundaries.
    cps = st.sampled_from(
        [0x00, 0x01, 0x1F, 0x20, 0x7E, 0x7F, 0x80, 0x7FF, 0x800, 0xFFFD,
         0xFFFF, 0x10000, 0x10FFFF]
    )
    runs = st.lists(cps, min_size=1, max_size=8).map(
        lambda l: "".join(chr(c) for c in l)
    )
    return runs.map(lambda s: 'a = "' + s + '"\n')


# ---------- targeted coverage boosters ----------

def _utf8_to_ucs_edges():
    # Drive toml_utf8_to_ucs directly via literal strings (norm_lit_str) and
    # basic strings (toml_rtos) with every UTF-8 length prefix boundary.
    boundary_cps = [0x00, 0x01, 0x7F, 0x80, 0x7FF, 0x800, 0xFFFF, 0x10000, 0x10FFFF]
    raw = st.lists(st.sampled_from(boundary_cps), min_size=1, max_size=6).map(
        lambda l: "".join(chr(c) for c in l)
    )
    # Truncated / overlong UTF-8 byte sequences (via latin-1 round-trip).
    bad_bytes = st.sampled_from(
        [
            b"\x80",
            b"\xbf",
            b"\xc0\x80",
            b"\xc1\xbf",
            b"\xc2",
            b"\xe0\x80\x80",
            b"\xe0\xa0",
            b"\xed\xa0\x80",
            b"\xed\xbf\xbf",
            b"\xf0\x80\x80\x80",
            b"\xf0\x90\x80",
            b"\xf4\x90\x80\x80",
            b"\xf5\x80\x80\x80",
            b"\xff",
            b"\xfe",
        ]
    )
    return st.one_of(
        raw.map(lambda s: 'a = "' + s + '"\n'),
        raw.map(lambda s: "a = '" + s + "'\n"),
        raw.map(lambda s: 'a = """' + s + '"""\n'),
        raw.map(lambda s: "a = '''" + s + "'''\n"),
        raw.map(lambda s: '"' + s + '" = 1\n'),
        raw.map(lambda s: "# " + s + "\n"),
        bad_bytes.map(lambda b: b'a = "' + b + b'"\n').map(
            lambda b: b.decode("latin-1")
        ),
        bad_bytes.map(lambda b: b"a = '" + b + b"'\n").map(
            lambda b: b.decode("latin-1")
        ),
    )


def _rtots_edges():
    # Focus toml_rtots: every datetime shape and edge.
    return st.sampled_from(
        [
            "a = 1979-05-27T07:32:00Z\n",
            "a = 1979-05-27t07:32:00z\n",
            "a = 1979-05-27 07:32:00Z\n",
            "a = 1979-05-27T07:32:00+00:00\n",
            "a = 1979-05-27T07:32:00-00:00\n",
            "a = 1979-05-27T07:32:00+23:59\n",
            "a = 1979-05-27T07:32:00-23:59\n",
            "a = 1979-05-27T07:32:00.1Z\n",
            "a = 1979-05-27T07:32:00.123456Z\n",
            "a = 1979-05-27T07:32:00.1234567Z\n",
            "a = 1979-05-27T07:32:00\n",
            "a = 1979-05-27\n",
            "a = 07:32:00\n",
            "a = 07:32:00.5\n",
            "a = 07:32:00.123456\n",
            "a = 00:00:00\n",
            "a = 23:59:59\n",
            "a = 23:59:60\n",
            "a = 24:00:00\n",
            "a = 0000-01-01\n",
            "a = 9999-12-31\n",
            "a = 9999-12-31T23:59:59.999999Z\n",
            "a = 0000-00-00\n",
            "a = 1979-01-00\n",
            "a = 1979-00-01\n",
            "a = 1979-01-32\n",
            "a = 1979-13-01\n",
            "a = 1979-02-29\n",
            "a = 2000-02-29\n",
            "a = 1900-02-29\n",
            "a = 1979-04-31\n",
            "a = 1979-05-27T25:00:00Z\n",
            "a = 1979-05-27T07:61:00Z\n",
            "a = 1979-05-27T07:32:61Z\n",
            "a = 1979-05-27T07:32:00+24:00\n",
            "a = 1979-05-27T07:32:00+07:60\n",
            "a = 1979-05-27T07:32:00.999999999Z\n",
        ]
    )


def _rtod_ex_edges():
    # Focus toml_rtod_ex: underscore stripping, exponent handling, specials.
    return st.sampled_from(
        [
            "a = 0.0\n",
            "a = -0.0\n",
            "a = +0.0\n",
            "a = 1.0\n",
            "a = 1.5\n",
            "a = .5\n",
            "a = 5.\n",
            "a = 1e0\n",
            "a = 1E0\n",
            "a = 1e+0\n",
            "a = 1e-0\n",
            "a = 1.5e10\n",
            "a = 1.5E-10\n",
            "a = 1_000.000_1\n",
            "a = 1_0.0_1e1_0\n",
            "a = 1_0e1_0\n",
            "a = 1.7976931348623157e308\n",
            "a = 1.7976931348623158e308\n",
            "a = 1.7976931348623159e308\n",
            "a = -1.7976931348623159e308\n",
            "a = 5e-324\n",
            "a = 4e-324\n",
            "a = 1e-400\n",
            "a = 1e400\n",
            "a = 1e-10000\n",
            "a = 1e10000\n",
            "a = inf\n",
            "a = +inf\n",
            "a = -inf\n",
            "a = nan\n",
            "