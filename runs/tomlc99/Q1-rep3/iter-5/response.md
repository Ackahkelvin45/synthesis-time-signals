```python
from hypothesis import strategies as st
import json

# ---------- small helpers ----------

def _join(parts):
    return "".join(parts)

_ws = st.sampled_from(["", " ", "\t", "  "])
_nl = st.sampled_from(["\n", "\r\n"])

def _comment():
    # parser accepts raw control chars in comments; avoid NUL
    body = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="\x00\n\r",
        ),
        max_size=20,
    )
    return st.builds(lambda b: "#" + b, body)

# ---------- strings ----------

def _esc():
    simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
    uni = st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4),
    )
    exuni = st.builds(
        lambda h: "\\U" + h,
        st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8),
    )
    return st.one_of(simple, uni, exuni)

_basic_char = st.one_of(
    st.characters(blacklist_categories=("Cs",), blacklist_characters='"\x00\n\r\\'),
    _esc(),
    st.just("\x00".replace("\x00", "\\u0000")),
    st.just("\x01"),
    st.just("\x7f"),
)

def _basic_string():
    inner = st.lists(_basic_char, max_size=8).map(_join)
    return st.builds(lambda s: '"' + s + '"', inner)

def _literal_string():
    inner = st.text(
        alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="'\x00\n\r"),
        max_size=8,
    )
    return st.builds(lambda s: "'" + s + "'", inner)

def _ml_basic_string():
    # allows quotes, newlines, escapes; avoid raw NUL and trailing quote runs issues
    piece = st.one_of(
        st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
        _esc(),
        st.just("\n"),
        st.just("\r\n"),
        st.just("\\\n"),
    )
    inner = st.lists(piece, max_size=10).map(_join)
    return st.builds(lambda s: '"""' + s + '"""', inner)

def _ml_literal_string():
    inner = st.text(
        alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
        max_size=10,
    )
    return st.builds(lambda s: "'''" + s + "'''", inner)

def _string():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )

# ---------- numbers ----------

_digit = st.sampled_from("0123456789")
_hexd = st.sampled_from("0123456789abcdefABCDEF")
_octd = st.sampled_from("01234567")
_bind = st.sampled_from("01")

def _digits_with_underscores(alphabet, min_len=1, max_len=6):
    def gen(parts):
        return "".join(parts)
    # build a list of single chars or "_x" chunks
    chunk = st.one_of(
        alphabet.map(lambda c: c),
        st.tuples(st.just("_"), alphabet).map(lambda t: t[0] + t[1]),
    )
    return st.builds(
        lambda first, rest: first + "".join(rest),
        alphabet,
        st.lists(chunk, min_size=min_len - 1, max_size=max_len - 1),
    )

def _dec_int():
    sign = st.sampled_from(["", "+", "-"])
    body = st.one_of(
        st.just("0"),
        st.builds(
            lambda first, rest: first + "".join(rest),
            st.sampled_from("123456789"),
            st.lists(
                st.one_of(
                    _digit,
                    st.tuples(st.just("_"), _digit).map(lambda t: t[0] + t[1]),
                ),
                max_size=5,
            ),
        ),
        st.just("007"),
        st.just("000123"),
        st.just("9" * 25),
        st.just("1" + "_0" * 10),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])

def _hex_int():
    sign = st.sampled_from(["", "+", "-"])
    return st.tuples(sign, _digits_with_underscores(_hexd)).map(
        lambda t: t[0] + "0x" + t[1]
    )

def _oct_int():
    return st.builds(
        lambda body: "0o" + body,
        _digits_with_underscores(_octd),
    )

def _bin_int():
    return st.builds(
        lambda body: "0b" + body,
        _digits_with_underscores(_bind),
    )

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _exp():
    sign = st.sampled_from(["", "+", "-"])
    body = _digits_with_underscores(_digit, 1, 4)
    return st.tuples(st.sampled_from(["e", "E"]), sign, body).map(lambda t: t[0] + t[1] + t[2])

def _float():
    sign = st.sampled_from(["", "+", "-"])
    intpart = st.one_of(
        st.just("0"),
        st.sampled_from(["1", "12", "123", "1_000", "9" * 20]),
        st.just("007"),
    )
    frac = st.builds(
        lambda body: "." + body,
        st.one_of(
            _digits_with_underscores(_digit, 1, 4),
            st.just(""),
        ),
    )
    exp = st.one_of(st.just(""), _exp())
    core = st.tuples(intpart, frac, exp).map(lambda t: t[0] + t[1] + t[2])
    special = st.sampled_from(["inf", "nan", "1e309", "1.E5", ".5", "1."])
    return st.tuples(sign, st.one_of(core, special)).map(lambda t: t[0] + t[1])

def _bool():
    return st.sampled_from(["true", "false"])

# ---------- date-times ----------

_two = st.text(alphabet="0123456789", min_size=2, max_size=2)
_four = st.text(alphabet="0123456789", min_size=4, max_size=4)

def _date():
    return st.tuples(_four, _two, _two).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])

def _partial_time():
    secfrac = st.one_of(st.just(""), st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=3)))
    return st.tuples(_two, _two, _two, secfrac).map(
        lambda t: t[0] + ":" + t[1] + ":" + t[2] + t[3]
    )

def _offset():
    return st.one_of(
        st.just("Z"),
        st.tuples(st.sampled_from(["+", "-"]), _two, _two).map(
            lambda t: t[0] + t[1] + ":" + t[2]
        ),
    )

def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    offset_dt = st.tuples(_date(), delim, _partial_time(), _offset()).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )
    local_dt = st.tuples(_date(), delim, _partial_time()).map(
        lambda t: t[0] + t[1] + t[2]
    )
    local_date = _date()
    local_time = _partial_time()
    weird = st.sampled_from(["1979-02-30", "1979-05-27 07:32:00Z", "0000-00-00"])
    return st.one_of(offset_dt, local_dt, local_date, local_time, weird)

# ---------- keys ----------

_unquoted_char = st.sampled_from(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
)

def _unquoted_key():
    return st.builds(
        lambda first, rest: first + "".join(rest),
        _unquoted_char,
        st.lists(_unquoted_char, max_size=8),
    )

def _quoted_key():
    return st.one_of(_basic_string(), _literal_string())

def _simple_key():
    return st.one_of(_unquoted_key(), _quoted_key())

def _dotted_key():
    return st.lists(_simple_key(), min_size=2, max_size=3).map(lambda ks: ".".join(ks))

def _key():
    return st.one_of(_simple_key(), _dotted_key())

# ---------- recursive values ----------

def _leaf_value():
    return st.one_of(
        _string(),
        _integer(),
        _float(),
        _bool(),
        _date_time(),
    )

def _value(draw_depth):
    return st.recursive(
        _leaf_value(),
        lambda children: st.one_of(
            _array(children),
            _inline_table(children),
        ),
        max_leaves=20,
    )

def _array(children):
    elem = children
    def assemble(items):
        if not items:
            return "[]"
        out = []
        for i, it in enumerate(items):
            out.append(it)
        joined = ", ".join(out)
        return "[" + joined + "]"
    return st.builds(assemble, st.lists(elem, max_size=5))

def _inline_table(children):
    def assemble(pairs):
        if not pairs:
            return "{}"
        body = ", ".join(k + " = " + v for k, v in pairs)
        return "{" + body + "}"
    pair = st.tuples(_key(), children)
    return st.builds(assemble, st.lists(pair, max_size=4))

_value_s = _value(0)

# ---------- document structure ----------

def _key_value_line():
    return st.tuples(_key(), _value_s).map(lambda t: t[0] + " = " + t[1])

def _table_header():
    return st.builds(lambda k: "[" + k + "]", _key())

def _array_table_header():
    return st.builds(lambda k: "[[" + k + "]]", _key())

def _expression():
    kv = _key_value_line()
    tbl = _table_header()
    atbl = _array_table_header()
    cmt = _comment()
    return st.one_of(kv, tbl, atbl, cmt)

def _document():
    exprs = st.lists(_expression(), max_size=6)
    trailing = st.one_of(st.just(""), _nl)
    def assemble(lines):
        if not lines:
            return trailing.example() if False else ""
        return "\n".join(lines) + "\n"
    return st.builds(assemble, exprs)

# ---------- malformed / edge cases ----------

def _malformed():
    return st.sampled_from([
        'a = "unterminated',
        "a = 'unterminated",
        'a = """unterminated',
        "a = '''unterminated",
        "a = [1, 2",
        "a = [1, 2,]",
        "a = {b = 1,}",
        "a = {b = 1",
        "a = {b = 1\n}",
        "a = 1\na = 1",
        "[t]\n[t]",
        "a = \\q",
        "a =\n1",
        "a = 1 2",
        "= 1",
        "a =",
        "[t",
        "[[t]",
        "a = 1_",
        "a = 0x",
        "a = 1e",
        "a = .",
        "a = 1979-05-27T",
        '"" = 1',
        "a = true false",
        "a = [1,,2]",
        "a = {,}",
        "a = {b}",
        "a = {b = }",
        "a = [}",
        "a = {]",
        "a = 1 # comment\nb = 2",
        "a = 1\r\nb = 2",
        "a.b.c = 1",
        "[a.b]\nc = 1",
        "a = 1 # ctrl\x01\n",
        'a = "x\x01y"',
        "a = 007",
        "a = 1.",
        "a = .5",
        "a = 1979-02-30",
        "a = 1e309",
        "a = -inf",
        "a = nan",
        "a = 0xFFFFFFFFFFFFFFFFFFFF",
        "a = 1_000_000",
        "a = []",
        "a = {}",
        "[t]\n[[a]]",
        "a = [1, [2, [3, [4]]]]",
        "a = {b = {c = {d = 1}}}",
    ])

def _deep_array(depth):
    # depth up to ~2048 band
    def gen(d):
        return "[" * d + "]" * d
    return st.integers(min_value=1, max_value=2048).map(gen)

def _deep_inline(depth):
    def gen(d):
        s = "1"
        for i in range(d):
            s = "{a = " + s + "}"
        return s
    return st.integers(min_value=1, max_value=200).map(gen)

# ---------- final strategy ----------

def _complete_or_edge():
    doc = _document()
    mal = _malformed()
    deep_arr = st.builds(
        lambda d: "a = " + d,
        _deep_array(0),
    )
    deep_inl = st.builds(
        lambda d: "a = " + d,
        _deep_inline(0),
    )
    empty_doc = st.just("")
    comment_only = _comment().map(lambda c: c + "\n")
    return st.one_of(doc, mal, deep_arr, deep_inl, empty_doc, comment_only)

# ---------- targeted productions that were not exercised ----------

def _ml_basic_only():
    return st.builds(lambda s: "a = " + s, _ml_basic_string())

def _ml_literal_only():
    return st.builds(lambda s: "a = " + s, _ml_literal_string())

def _nan_only():
    return st.sampled_from([
        "a = nan",
        "a = +nan",
        "a = -nan",
        "a = NaN",
        "a = NAN",
    ])

def _offset_date_time_only():
    delim = st.sampled_from(["T", "t", " "])
    return st.tuples(_date(), delim, _partial_time(), _offset()).map(
        lambda t: "a = " + t[0] + t[1] + t[2] + t[3]
    )

def _local_date_time_only():
    delim = st.sampled_from(["T", "t", " "])
    return st.tuples(_date(), delim, _partial_time()).map(
        lambda t: "a = " + t[0] + t[1] + t[2]
    )

def _local_time_only():
    return st.builds(lambda t: "a = " + t, _partial_time())

# ---------- targeted productions for FLOAT and HEX_INT gaps ----------

def _float_only():
    # force FLOAT production: must have a fraction or exponent (not pure int)
    sign = st.sampled_from(["", "+", "-"])
    intpart = st.one_of(
        st.just("0"),
        st.sampled_from(["1", "12", "123", "1_000", "9" * 20, "007"]),
    )
    frac = st.builds(
        lambda body: "." + body,
        _digits_with_underscores(_digit, 1, 4),
    )
    exp = _exp()
    # either int.frac, int.frac exp, or int exp (still a float)
    with_frac = st.tuples(intpart, frac, st.one_of(st.just(""), exp)).map(
        lambda t: t[0] + t[1] + t[2]
    )
    with_exp = st.tuples(intpart, exp).map(lambda t: t[0] + t[1])
    core = st.one_of(with_frac, with_exp)
    special = st.sampled_from([
        "inf", "+inf", "-inf",
        "nan", "+nan", "-nan",
        "1e309", "1.E5", ".5", "1.",
        "0.0", "-0.0", "+0.0",
        "1.5e-10", "1_0.0_1",
    ])
    return st.tuples(sign, st.one_of(core, special)).map(
        lambda t: "a = " + t[0] + t[1]
    )

def _hex_int_only():
    sign = st.sampled_from(["", "+", "-"])
    return st.tuples(sign, _digits_with_underscores(_hexd, 1, 10)).map(
        lambda t: "a = " + t[0] + "0x" + t[1]
    )

def _targeted_production():
    return st.one_of(
        _ml_basic_only(),
        _ml_literal_only(),
        _nan_only(),
        _offset_date_time_only(),
        _local_date_time_only(),
        _local_time_only(),
        _float_only(),
        _hex_int_only(),
    )

# ---------- NEW: targeted productions for remaining gaps ----------

def _bool_only():
    return st.builds(lambda b: "a = " + b, _bool())

def _inf_only():
    return st.sampled_from([
        "a = inf",
        "a = +inf",
        "a = -inf",
        "a = Inf",
        "a = INF",
    ])

def _oct_int_only():
    sign = st.sampled_from(["", "+", "-"])
    return st.tuples(sign, _digits_with_underscores(_octd, 1, 10)).map(
        lambda t: "a = " + t[0] + "0o" + t[1]
    )

def _bin_int_only():
    sign = st.sampled_from(["", "+", "-"])
    return st.tuples(sign, _digits_with_underscores(_bind, 1, 10)).map(
        lambda t: "a = " + t[0] + "0b" + t[1]
    )

def _local_date_only():
    return st.builds(lambda d: "a = " + d, _date())

def _standard_table_only():
    # ensure standard table headers with bodies are exercised
    def assemble(k, lines):
        body = "".join(l + "\n" for l in lines)
        return "[" + k + "]\n" + body
    return st.builds(
        assemble,
        _key(),
        st.lists(_key_value_line(), max_size=4),
    )

def _targeted_production_v2():
    return st.one_of(
        _bool_only(),
        _inf_only(),
        _oct_int_only(),
        _bin_int_only(),
        _local_date_only(),
        _standard_table_only(),
    )

# ---------- NEW: address divergence / acceptance-rate issues ----------

def _signed_non_dec_int_only():
    # parser diverges on signed non-decimal integers (e.g. "+0b0", "+0b11").
    # Probe this systematically with all sign / base combinations.
    sign = st.sampled_from(["", "+", "-"])
    base = st.sampled_from(["0x", "0o", "0b"])
    body = st.one_of(
        st.just("0"),
        st.just("1"),
        st.just("11"),
        st.just("FF"),
        st.just("7"),
        st.just("10"),
    )
    return st.tuples(sign, base, body).map(
        lambda t: "a = " + t[0] + t[1] + t[2]
    )

def _signed_non_dec_int_underscore():
    # same but with underscores in the body
    sign = st.sampled_from(["", "+", "-"])
    base = st.sampled_from(["0x", "0o", "0b"])
    body = st.sampled_from(["1_0", "1_1", "F_F", "1_0_1", "0_1"])
    return st.tuples(sign, base, body).map(
        lambda t: "a = " + t[0] + t[1] + t[2]
    )

def _non_ascii_strings():
    # parser diverges on strings containing non-BMP / high-plane codepoints.
    # Generate basic/literal/ml strings with codepoints across planes.
    def cp():
        return st.one_of(
            # BMP
            st.integers(min_value=0x20, max_value=0x7e).map(chr),
            st.integers(min_value=0xa0, max_value=0xd7ff).map(chr),
            # supplementary plane 1 (e.g. U+1F600 range)
            st.integers(min_value=0x10000, max_value=0x10FFFF).map(chr),
            # specific: U+3CC01, U+2D8A3, U+00F5 (from divergence examples)
            st.sampled_from(["\U0003CC01", "\U0002D8A3", "\u00f5"]),
        )

    def body():
        return st.lists(cp(), min_size=1, max_size=4).map(_join)

    basic = st.builds(lambda b: 'a = "' + b + '"', body())
    literal = st.builds(lambda b: "a = '" + b + "'", body())
    ml_basic = st.builds(lambda b: 'a = """' + b + '"""', body())
    ml_literal = st.builds(lambda b: "a = '''" + b + "'''", body())
    return st.one_of(basic, literal, ml_basic, ml_literal)

def _divergence_probe():
    return st.one_of(
        _signed_non_dec_int_only(),
        _signed_non_dec_int_underscore(),
        _non_ascii_strings(),
    )

def _complete_or_edge_v2():
    return st.one_of(
        _complete_or_edge(),
        _targeted_production(),
        _targeted_production_v2(),
        _divergence_probe(),
    )

strategy = _complete_or_edge_v2()
```