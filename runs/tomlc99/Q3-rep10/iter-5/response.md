```python
import json
from hypothesis import strategies as st


def _join(parts):
    return "".join(parts)


# ---------- low-level character pools ----------

_bare_key_chars = st.sampled_from(
    list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
)

_unicode_chars = st.sampled_from(
    [
        "\u00e9", "\u00fc", "\u00e7", "\u4e2d", "\u6587", "\u65e5", "\u672c",
        "\u03b1", "\u03b2", "\u03b3", "\u0430", "\u0431", "\u05d0", "\u0627",
        "\U0001f600", "\U0001f4a9", "\U0001f680", "\u2603", "\u2764",
        "\u00a0", "\u2028", "\u2029", "\ufeff", "\ufffd",
        "\u0080", "\u07ff", "\u0800", "\uffff", "\U00010000", "\U0010ffff",
    ]
)

# raw control bytes allowed inside strings/comments by the parser (no NUL)
_control_chars = st.sampled_from(
    [chr(c) for c in list(range(1, 9)) + [11, 12] + list(range(14, 32)) + [127]]
)

_escape_seq = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.integers(min_value=0, max_value=0xFFFF).map(lambda n: "%04X" % n)
_hex8 = st.integers(min_value=0, max_value=0xFFFFFFFF).map(lambda n: "%08X" % n)

_unicode_escape = st.one_of(
    _hex4.map(lambda h: "\\u" + h),
    _hex8.map(lambda h: "\\U" + h),
    # surrogate escapes exercise toml_utf8_to_ucs / rtots edge paths
    st.sampled_from(
        ["\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF", "\\uD83D\\uDE00"]
    ),
)


def _basic_string_body():
    return st.one_of(
        st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs",),
                blacklist_characters='\\"\n\r',
            ),
            max_size=12,
        ),
        _escape_seq,
        _unicode_escape,
        _control_chars,
        _unicode_chars,
    )


def _basic_string():
    return st.lists(_basic_string_body(), max_size=6).map(
        lambda parts: '"' + "".join(parts) + '"'
    )


def _literal_string():
    body = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="'\n\r",
        ),
        max_size=12,
    )
    return body.map(lambda b: "'" + b + "'")


def _ml_basic_string():
    def body():
        return st.one_of(
            st.text(
                alphabet=st.characters(
                    blacklist_categories=("Cs",),
                    blacklist_characters='\\"\r',
                ),
                max_size=20,
            ),
            _escape_seq,
            _unicode_escape,
            _control_chars,
            _unicode_chars,
            st.sampled_from(["\n", "\\\n", "\\\r\n", "\t"]),
            # line-ending backslash trimming edge cases
            st.sampled_from(["\\ \n", "\\\t\n", "\\\n\n", "\\"]),
        )

    return st.lists(body(), max_size=8).map(
        lambda parts: '"""' + "".join(parts) + '"""'
    )


def _ml_literal_string():
    body = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="'\r",
        ),
        max_size=24,
    )
    return body.map(lambda b: "'''" + b + "'''")


def _string_value():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )


# ---------- numbers ----------

_dec_digits = st.text(alphabet="0123456789", min_size=1, max_size=20)
_underscored_digits = st.lists(
    st.text(alphabet="0123456789", min_size=1, max_size=3), min_size=1, max_size=6
).map(lambda parts: "_".join(parts))


def _dec_int():
    sign = st.sampled_from(["", "+", "-"])
    body = st.one_of(
        _dec_digits,
        _underscored_digits,
        st.sampled_from(["0", "00", "007", "0000", "1", "9", "42"]),
        st.integers(min_value=0, max_value=10 ** 40).map(str),
        # overflow / boundary values exercise toml_rtod_ex / rtoi paths
        st.sampled_from(
            ["9223372036854775807", "9223372036854775808",
             "-9223372036854775808", "-9223372036854775809",
             "18446744073709551615", "18446744073709551616"]
        ),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])


def _hex_int():
    body = st.lists(
        st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=4),
        min_size=1,
        max_size=6,
    ).map(lambda ps: "_".join(ps))
    return body.map(lambda b: "0x" + b)


def _oct_int():
    body = st.lists(
        st.text(alphabet="01234567", min_size=1, max_size=4),
        min_size=1,
        max_size=6,
    ).map(lambda ps: "_".join(ps))
    return body.map(lambda b: "0o" + b)


def _bin_int():
    body = st.lists(
        st.text(alphabet="01", min_size=1, max_size=4),
        min_size=1,
        max_size=6,
    ).map(lambda ps: "_".join(ps))
    return body.map(lambda b: "0b" + b)


def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())


def _float():
    sign = st.sampled_from(["", "+", "-"])

    def frac():
        return st.one_of(
            st.text(alphabet="0123456789", min_size=1, max_size=18),
            _underscored_digits,
            st.sampled_from(["", "0", "5"]),
        )

    def exp():
        return st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            st.text(alphabet="0123456789", min_size=1, max_size=6),
        ).map(lambda t: t[0] + t[1] + t[2])

    def body():
        return st.one_of(
            st.tuples(_dec_digits, frac(), st.one_of(st.none(), exp())).map(
                lambda t: t[0] + "." + t[1] + ("" if t[2] is None else t[2])
            ),
            st.tuples(_dec_digits, exp()).map(lambda t: t[0] + t[1]),
            st.tuples(st.sampled_from([".", ""]), frac()).map(
                lambda t: t[0] + t[1]
            ),
            st.sampled_from(
                ["1.", ".5", "0.", "1.0", "1e309", "1e-400", "1_0.0_1",
                 "1.7976931348623157e308", "1.7976931348623159e308",
                 "2.2250738585072014e-308", "4.9e-324", "1e-324",
                 "0.0", "-0.0", "0e0", "1e+0"]
            ),
        )

    special = st.sampled_from(["inf", "-inf", "+inf", "nan", "-nan", "+nan"])
    return st.one_of(
        st.tuples(sign, body()).map(lambda t: t[0] + t[1]),
        special,
    )


# ---------- booleans & dates ----------

def _boolean():
    return st.sampled_from(["true", "false"])


def _two_digits():
    return st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)


def _year():
    return st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)


def _partial_time():
    return st.tuples(
        _two_digits(),
        _two_digits(),
        _two_digits(),
        st.one_of(st.none(), st.text(alphabet="0123456789", min_size=1, max_size=9)),
    ).map(lambda t: t[0] + ":" + t[1] + ":" + t[2] + ("" if t[3] is None else "." + t[3]))


def _full_date():
    return st.tuples(_year(), _two_digits(), _two_digits()).map(
        lambda t: t[0] + "-" + t[1] + "-" + t[2]
    )


def _offset():
    return st.one_of(
        st.just("Z"),
        st.just("z"),
        st.tuples(st.sampled_from(["+", "-"]), _two_digits(), _two_digits()).map(
            lambda t: t[0] + t[1] + ":" + t[2]
        ),
    )


def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    offset_dt = st.tuples(_full_date(), delim, _partial_time(), _offset()).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )
    local_dt = st.tuples(_full_date(), delim, _partial_time()).map(
        lambda t: t[0] + t[1] + t[2]
    )
    return st.one_of(offset_dt, local_dt, _full_date(), _partial_time())


# ---------- keys ----------

def _unquoted_simple_key():
    return st.text(alphabet=_bare_key_chars, min_size=1, max_size=10)


def _quoted_key():
    return st.one_of(_basic_string(), _literal_string())


def _simple_key():
    return st.one_of(_unquoted_simple_key(), _quoted_key())


def _dotted_key():
    return st.lists(_simple_key(), min_size=2, max_size=4).map(
        lambda ks: ".".join(ks)
    )


def _key():
    return st.one_of(_simple_key(), _dotted_key())


# ---------- recursive values ----------

def _scalar_value():
    return st.one_of(
        _string_value(),
        _integer(),
        _float(),
        _boolean(),
        _date_time(),
    )


def _value(draw_depth):
    # draw_depth: a strategy producing an int 0..N; 0 => scalar only
    return st.recursive(
        _scalar_value(),
        lambda children: st.one_of(
            _array(children),
            _inline_table(children),
        ),
        max_leaves=40,
    )


def _array(children):
    def element():
        return st.tuples(
            children,
            st.one_of(st.none(), st.sampled_from([",", ",\n", ", # c\n", ",\r\n"])),
        ).map(lambda t: t[0] + ("" if t[1] is None else t[1]))

    def body():
        return st.one_of(
            st.just(""),
            st.just("\n"),
            st.just(" # comment\n"),
            st.lists(element(), min_size=1, max_size=5).map(_join),
        )

    return body().map(lambda b: "[" + b + "]")


def _inline_table(children):
    def pair():
        return st.tuples(
            _key(),
            st.just("="),
            children,
        ).map(lambda t: t[0] + t[1] + t[2])

    def body():
        return st.one_of(
            st.just(""),
            st.lists(pair(), min_size=1, max_size=4).map(lambda ps: ", ".join(ps)),
            st.lists(pair(), min_size=1, max_size=4).map(
                lambda ps: ", ".join(ps) + ","
            ),
        )

    return body().map(lambda b: "{" + b + "}")


# ---------- document assembly ----------

def _comment():
    body = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="\n\r",
        ),
        max_size=20,
    )
    return body.map(lambda b: "#" + b)


def _key_value_line():
    return st.tuples(
        _key(),
        st.just(" = "),
        _value(None),
        st.one_of(st.just(""), st.just(" "), st.just("\t")),
        st.one_of(st.none(), _comment()),
    ).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + ("" if t[4] is None else t[4])
    )


def _standard_table_line():
    return _key().map(lambda k: "[" + k + "]")


def _array_table_line():
    return _key().map(lambda k: "[[" + k + "]]")


def _line():
    return st.one_of(
        _key_value_line(),
        _standard_table_line(),
        _array_table_line(),
        _comment(),
        st.just(""),
    )


def _newline():
    return st.sampled_from(["\n", "\r\n", "\n\n", "\r\n\r\n"])


def _document():
    def assemble(lines):
        if not lines:
            return ""
        out = []
        for i, ln in enumerate(lines):
            out.append(ln)
            if i != len(lines) - 1:
                out.append("\n")
        # occasionally omit trailing newline
        return "".join(out)

    return st.lists(_line(), min_size=0, max_size=12).map(assemble)


# ---------- deliberately malformed near-valid inputs ----------

def _malformed():
    good_kv = st.tuples(_key(), st.just(" = "), _value(None)).map(
        lambda t: t[0] + t[1] + t[2]
    )

    missing_delim = st.one_of(
        _key().map(lambda k: k + " = ["),
        _key().map(lambda k: k + " = {"),
        _key().map(lambda k: k + " = {a = 1"),
        _key().map(lambda k: "[" + k),
        _key().map(lambda k: "[[" + k + "]"),
        _key().map(lambda k: "[" + k + "]]"),
    )

    doubled_delim = st.one_of(
        _key().map(lambda k: k + " = [[1, 2]]]"),
        _key().map(lambda k: k + " = {a = 1}}"),
        _key().map(lambda k: "[[[" + k + "]]]"),
        _key().map(lambda k: "[" + k + "]]"),
    )

    unterminated = st.one_of(
        _key().map(lambda k: k + ' = "abc'),
        _key().map(lambda k: k + " = 'abc"),
        _key().map(lambda k: k + ' = """abc'),
        _key().map(lambda k: k + " = '''abc"),
    )

    stray = st.one_of(
        st.just("="),
        st.just(","),
        st.just("]"),
        st.just("}"),
        st.just("."),
        st.just("="),
        st.just("a = "),
        st.just("a = = 1"),
        st.just("a = 1 2"),
        st.just("a = 1 b = 2"),
    )

    bad_escape = _key().map(lambda k: k + ' = "x\\qy"')

    unicode_bare_key = st.sampled_from(["\u00e9", "\u4e2d", "\u03b1"]).map(
        lambda c: c + " = 1"
    )

    newline_in_inline = _key().map(lambda k: k + " = {a = 1,\nb = 2}")

    # bad UTF-8 / invalid escape sequences exercise toml_utf8_to_ucs
    bad_utf8 = st.one_of(
        st.just('a = "\\uD800"'),
        st.just('a = "\\uDC00"'),
        st.just('a = "\\uD83D"'),
        st.just('a = "\\U0000D800"'),
        st.just('a = "\\UFFFFFFFF"'),
        st.just('a = "\\u12"'),
        st.just('a = "\\uZZZZ"'),
        st.just('a = "\\U0011FFFF"'),
        st.just('a = "\\uD800\\uD800"'),
        st.just("\ufeffa = 1"),
        st.just('a = "\ud800"'),
    )

    bad = st.one_of(
        missing_delim,
        doubled_delim,
        unterminated,
        stray,
        bad_escape,
        unicode_bare_key,
        newline_in_inline,
        bad_utf8,
    )

    def wrap(badline):
        return st.one_of(
            st.just(badline),
            st.tuples(good_kv, st.just("\n"), st.just(badline)).map(_join),
            st.tuples(st.just(badline), st.just("\n"), good_kv).map(_join),
        )

    return bad.flatmap(wrap)


def _dup_key_document():
    def build(k):
        return st.one_of(
            st.just(k + " = 1\n" + k + " = 2"),
            st.just(k + " = 1\n" + k + " = 1"),
            st.just("[" + k + "]\na = 1\n[" + k + "]\na = 2"),
        )

    return _key().flatmap(build)


def _deep_nesting():
    def build(depth):
        arr = "[" * depth + "]" * depth
        return st.one_of(
            st.just("a = " + arr),
            st.just("a = " + "[" * depth + "1" + "]" * depth),
            st.just("a = " + "{" * 0 + arr),
        )

    return st.integers(min_value=1500, max_value=2048).flatmap(build)


def _deep_inline_table():
    def build(depth):
        inner = "1"
        for _ in range(depth):
            inner = "{a = " + inner + "}"
        return "a = " + inner

    return st.integers(min_value=1, max_value=64).map(build)


# ---------- targeted generators for under-covered functions ----------

def _unicode_escape_targeted():
    # exercise toml_utf8_to_ucs across code-point ranges and surrogate pairs
    def cp():
        return st.one_of(
            st.integers(min_value=0, max_value=0x7F),
            st.integers(min_value=0x80, max_value=0x7FF),
            st.integers(min_value=0x800, max_value=0xFFFF),
            st.integers(min_value=0x10000, max_value=0x10FFFF),
            st.sampled_from([0xD800, 0xDBFF, 0xDC00, 0xDFFF]),
        )

    def esc(n):
        if n <= 0xFFFF:
            return "\\u%04X" % n
        return "\\U%08X" % n

    def body():
        return st.one_of(
            cp().map(esc),
            st.tuples(cp(), cp()).map(lambda t: esc(t[0]) + esc(t[1])),
            st.tuples(cp(), cp(), cp()).map(
                lambda t: esc(t[0]) + esc(t[1]) + esc(t[2])
            ),
            st.just("\\uD83D\\uDE00"),
            st.just("\\uD800\\uDC00"),
            st.just("\\uDBFF\\uDFFF"),
        )

    return body().map(lambda b: 'a = "' + b + '"')


def _datetime_targeted():
    def time_str():
        return st.tuples(
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.one_of(
                st.none(),
                st.integers(min_value=0, max_value=999999999).map(str),
            ),
        ).map(
            lambda t: t[0] + ":" + t[1] + ":" + t[2]
            + ("" if t[3] is None else "." + t[3])
        )

    def date_str():
        return st.tuples(
            st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        ).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])

    def offset():
        return st.one_of(
            st.just("Z"),
            st.just("z"),
            st.tuples(
                st.sampled_from(["+", "-"]),
                st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
                st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            ).map(lambda t: t[0] + t[1] + ":" + t[2]),
        )

    def full_dt():
        return st.tuples(
            date_str(),
            st.sampled_from(["T", "t", " "]),
            time_str(),
            st.one_of(st.none(), offset()),
        ).map(
            lambda t: t[0] + t[1] + t[2] + ("" if t[3] is None else t[3])
        )

    return st.one_of(
        full_dt(),
        date_str(),
        time_str(),
    ).map(lambda v: "a = " + v)


def _float_targeted():
    # exercise toml_rtod_ex across exponent/underscore/edge cases
    def digits(n_max):
        return st.text(alphabet="0123456789", min_size=1, max_size=n_max)

    def body():
        return st.one_of(
            st.tuples(digits(20), digits(20)).map(lambda t: t[0] + "." + t[1]),
            st.tuples(
                digits(20),
                st.sampled_from(["e", "E"]),
                st.sampled_from(["", "+", "-"]),
                digits(4),
            ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
            st.tuples(
                digits(10),
                st.just("."),
                digits(10),
                st.sampled_from(["e", "E"]),
                st.sampled_from(["", "+", "-"]),
                digits(4),
            ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5]),
            st.sampled_from(
                ["1.7976931348623157e308", "1.7976931348623159e308",
                 "4.9e-324", "1e-324", "0.0", "-0.0", "1e+0", "1_000.000_1",
                 "1e309", "1e-400", "1.0e0", "0e0"]
            ),
        )

    return body().map(lambda b: "a = " + b)


def _literal_str_targeted():
    # exercise norm_lit_str across multi-line literal edge cases
    def body():
        return st.one_of(
            st.just("''"),
            st.just("''''"),
            st.just("'''''"),
            st.just("''''''"),
            st.just("'''\n'''"),
            st.just("'''\r\n'''"),
            st.just("'''a\nb\nc'''"),
            st.just("'''\na\n'''"),
            st.just("'''\r\nline1\r\nline2\r\n'''"),
            st.just("'''first\\\n   second'''"),
            st.just("'''\\\n   \\\n   trimmed'''"),
            st.just("'''ends with newline\n'''"),
            st.just("'''\\'''"),
            st.just("'''a''''"),
            st.just("'''a'''''"),
            st.text(
                alphabet=st.characters(
                    blacklist_categories=("Cs",),
                    blacklist_characters="'\r",
                ),
                max_size=20,
            ).map(lambda b: "'''" + b + "'''"),
            st.text(
                alphabet=st.characters(
                    blacklist_categories=("Cs",),
                    blacklist_characters="'",
                ),
                max_size=20,
            ).map(lambda b: "'''" + b + "'''"),
            st.just("'simple'"),
            st.just("'has \"quotes\"'"),
            st.just("'has \\ backslash'"),
        )

    return body().map(lambda b: "a = " + b)


def _file_targeted():
    # exercise toml_parse_file: BOM, CRLF, mixed line endings, comments
    def build(prefix, lines, suffix):
        return prefix + "\n".join(lines) + suffix

    def lines():
        return st.lists(
            st.one_of(
                st.just("a = 1"),
                st.just("[t]"),
                st.just("b = 2"),
                st.just("# comment"),
                st.just(""),
                st.just("[[arr]]"),
                st.just("c = \"x\""),
            ),
            min_size=0,
            max_size=8,
        )

    return st.tuples(
        st.sampled_from(["", "\ufeff", "\ufeff\ufeff"]),
        lines(),
        st.sampled_from(["", "\n", "\r\n", "\n\n"]),
    ).map(lambda t: build(t[0], t[1], t[2]))


# ---------- top-level strategy ----------

def _complete_document():
    return _document()


_strategy = st.one_of(
    _complete_document(),
    _malformed(),
    _dup_key_document(),
    _deep_nesting(),
    _deep_inline_table(),
    # targeted coverage for under-covered functions
    _unicode_escape_targeted(),
    _datetime_targeted(),
    _float_targeted(),
    _literal_str_targeted(),
    _file_targeted(),
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("# comment\n# another\n"),
    st.just("[t]\n"),
    st.just("[[a]]\n"),
    st.just('"" = 1'),
    st.just('a."b".c = 1'),
    st.just("a = {}"),
    st.just("a = []"),
    st.just("a = [[], {}, [[]]]"),
    st.just("a = 1979-05-27 07:32:00Z"),
    st.just("a = 1979-02-30"),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just('a = "x\\u0000y"'),
    st.just('a = "x\x01y"'),
    st.just("# ctrl \x01 comment"),
    st.just("a = {b = 1,}"),
    st.just("a = 1e309"),
    st.just("a = 0xFFFFFFFFFFFFFFFFFFFF"),
    st.just("a = +inf"),
    st.just("a = -nan"),
    st.just("\t[a]\n\tb = 1"),
    st.just("[a]\r\nb = 1\r\n"),
    st.just("a = 1"),
    # UTF-8 / BOM / unicode decode edge cases (toml_utf8_to_ucs, toml_parse_file)
    st.just('\ufeffa = 1'),
    st.just('a = "\u00e9\u4e2d\U0001f600"'),
    st.just('a = "\\u00e9"'),
    st.just('a = "\\U0001F600"'),
    st.just('a = "\\uD83D\\uDE00"'),
    st.just('a = "\\uD800"'),
    st.just('a = "\\uDFFF"'),
    # literal string normalization (norm_lit_str)
    st.just("a = 'simple'"),
    st.just("a = 'has \"quotes\"'"),
    st.just("a = 'has \\ backslash'"),
    st.just("a = '''multi\nline\nliteral'''"),
    st.just("a = '''first\\\nsecond'''"),
    st.just("a = '''\\\n   trimmed'''"),
    st.just('a = """first\\\n   second"""'),
    st.just('a = """\\\n   trimmed"""'),
    st.just('a = """\\  \n   trimmed"""'),
    # float parsing edge cases (toml_rtod_ex)
    st.just("a = 1.7976931348623157e308"),
    st.just("a = 1.7976931348623159e308"),
    st.just("a = 4.9e-324"),
    st.just("a = 1e-324"),
    st.just("a = 0.0"),
    st.just("a = -0.0"),
    st.just("a = 1e+0"),
    st.just("a = 1_000.000_1"),
    # integer parsing boundaries (toml_rtod_ex / rtoi)
    st.just("a = 9223372036854775807"),
    st.just("a = 9223372036854775808"),
    st.just("a = -9223372036854775808"),
    st.just("a = -9223372036854775809"),
    st.just("a = 18446744073709551615"),
    st.just("a = 18446744073709551616"),
    # targeted coverage for under-covered functions:
    # toml_utf8_to_ucs: escape sequences decoding to various code points
    st.just('a = "\\u0000\\u007F\\u0080\\u07FF\\u0800\\uFFFF"'),
    st.just('a = "\\U00010000\\U0010FFFF"'),
    st.just('a = "\\uD800\\uDC00"'),
    st.just('a = "\\uDBFF\\uDFFF"'),
    st.just('a = "\\uD83D\\uDE00\\uD83D\\uDE01"'),
    st.just('a = "\\uD800x"'),
    st.just('a = "x\\uDC00"'),
    st.just('a = "\\uD800\\u0041"'),
    # toml_rtots: date/time parsing
    st.just("a = 1979-05-27T07:32:00Z"),
    st.just("a = 1979-05-27T00:32:00-07:00"),
    st.just("a = 1979-05-27T00:32:00.999999-07:00"),
    st.just("a = 1979-05-27T07:32:00"),
    st.just("a = 1979-05-27T07:32:00.5"),
    st.just("a = 07:32:00"),
    st.just("a = 00:32:00.999999"),
    st.just("a = 1979-05-27"),
    st.just("a = 0000-00-00"),
    st.just("a = 9999-99-99"),
    st.just("a = 1979-05-27t07:32:00z"),
    st.just("a = 1979-05-27 07:32:00+00:00"),
    # toml_rtos: string-to-value (escape handling)
    st.just('a = "tab\\there"'),
    st.just('a = "nl\\nhere"'),
    st.just('a = "cr\\rhere"'),
    st.just('a = "bs\\\\here"'),
    st.just('a = "quote\\"here"'),
    st.just('a = "slash\\/here"'),
    st.just('a = "backspace\\bhere"'),
    st.just('a = "formfeed\\fhere"'),
    st.just('a = "\\u0041\\u0042\\u0043"'),
    st.just('a = "\\U0001F600"'),
    st.just('a = "mixed \\t \\n \\u00e9 \\U0001F600 end"'),
    # norm_lit_str: literal string normalization
    st.just("a = ''"),
    st.just("a = ''''"),
    st.just("a = '''''"),
    st.just("a = ''''''"),
    st.just("a = '''\n'''"),
    st.just("a = '''\r\n'''"),
    st.just("a = '''a\nb\nc'''"),
    st.just("a = '''\na\n'''"),
    st.just("a = '''\r\nline1\r\nline2\r\n'''"),
    st.just("a = '''first\\\n   second'''"),
    st.just("a = '''\\\n   \\\n   trimmed'''"),
    st.just("a = '''ends with newline\n'''"),
    st.just("a = '''\\'''"),
    st.just("a = '''a''''"),
    st.just("a = '''a'''''"),
    # toml_parse_file: full-file parsing paths (BOM, CRLF, mixed)
    st.just('\ufeffa = 1\n'),
    st.just('\ufeff[t]\na