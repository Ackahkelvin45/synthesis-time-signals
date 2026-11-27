```python
from hypothesis import strategies as st
import json

# ---------- small helpers ----------

def _join(parts):
    return "".join(parts)

_ws = st.sampled_from(["", " ", "\t", "  "])
_nl = st.sampled_from(["\n", "\r\n"])

def _comment():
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
    return st.builds(
        lambda body: "0x" + body,
        _digits_with_underscores(_hexd),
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
    def make(children):
        return st.one_of(_leaf_value(), children)
    return st.recursive(
        _leaf_value(),
        lambda children: st.one_of(
            _array(children),
            _inline_table(children),
        ),
        max_leaves=20,
    )

def _array(children):
    def assemble(items):
        if not items:
            return "[]"
        out = []
        for i, it in enumerate(items):
            out.append(it)
        joined = ", ".join(out)
        return "[" + joined + "]"
    return st.builds(assemble, st.lists(children, max_size=5))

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

# ---------- structurally valid document generator ----------

def _kv_pair():
    return st.tuples(_key(), _leaf_value()).map(lambda t: t[0] + " = " + t[1])

def _table_body():
    return st.lists(_kv_pair(), max_size=4)

def _table_block():
    def assemble(header, body, blank):
        lines = [header]
        if blank:
            lines.append("")
        lines.extend(body)
        return "\n".join(lines)
    return st.builds(
        assemble,
        _table_header(),
        _table_body(),
        st.booleans(),
    )

def _array_table_block():
    def assemble(header, body):
        lines = [header]
        lines.extend(body)
        return "\n".join(lines)
    return st.builds(assemble, _array_table_header(), _table_body())

def _structured_document():
    def assemble(root_pairs, blocks, trailing_blank):
        lines = []
        for kv in root_pairs:
            lines.append(kv)
        for b in blocks:
            if lines:
                lines.append("")
            lines.append(b)
        text = "\n".join(lines)
        if trailing_blank:
            text += "\n"
        return text
    block = st.one_of(_table_block(), _array_table_block())
    return st.builds(
        assemble,
        st.lists(_kv_pair(), max_size=4),
        st.lists(block, max_size=3),
        st.booleans(),
    )

# ---------- nested table/array-of-tables structures ----------

def _nested_table_document():
    def assemble(root_pairs, sections):
        lines = []
        for kv in root_pairs:
            lines.append(kv)
        for sec in sections:
            if lines:
                lines.append("")
            lines.extend(sec)
        return "\n".join(lines) + "\n"

    def section(header, body, subheader, subbody):
        lines = [header]
        lines.extend(body)
        if subheader is not None:
            lines.append(subheader)
            lines.extend(subbody)
        return lines

    def make_section():
        return st.builds(
            section,
            _table_header(),
            _table_body(),
            st.one_of(st.none(), _table_header(), _array_table_header()),
            _table_body(),
        )

    return st.builds(
        assemble,
        st.lists(_kv_pair(), max_size=3),
        st.lists(make_section(), max_size=3),
    )

def _array_table_multi_document():
    def assemble(name, bodies):
        lines = []
        for body in bodies:
            lines.append("[[" + name + "]]")
            lines.extend(body)
        return "\n".join(lines) + "\n"
    body = st.lists(_kv_pair(), max_size=3)
    return st.builds(
        assemble,
        _unquoted_key(),
        st.lists(body, min_size=1, max_size=4),
    )

def _dotted_table_document():
    def assemble(pairs, headers):
        lines = [kv for kv in pairs]
        for h in headers:
            lines.append("[" + h + "]")
            lines.append("x = 1")
        return "\n".join(lines) + "\n"
    dotted = st.lists(_simple_key(), min_size=2, max_size=4).map(lambda ks: ".".join(ks))
    return st.builds(
        assemble,
        st.lists(_kv_pair(), max_size=2),
        st.lists(dotted, max_size=3),
    )

# ---------- NEW: whitespace / comment interleaving around structure ----------
# The parser has many branches for optional whitespace, blank lines and
# comments between tokens, headers, and key/value pairs. The previous
# strategy mostly emitted tight, single-line constructs, leaving those
# branches uncovered. This generator sprinkles whitespace and comments
# into the structural documents to exercise those paths.

def _spacer():
    # zero or more blank/comment lines and inline trailing comments
    return st.one_of(
        st.just(""),
        st.just(" "),
        st.just("\t"),
        _comment(),
        st.builds(lambda c: c, _comment()),
    )

def _loose_kv_pair():
    def assemble(pre, key, eq_ws, val, post):
        return pre + key + eq_ws + val + post
    return st.builds(
        assemble,
        st.sampled_from(["", " ", "\t", "  "]),
        _key(),
        st.sampled_from([" = ", "=", " =", "= ", "  =  "]),
        _leaf_value(),
        st.one_of(
            st.just(""),
            st.builds(lambda c: " " + c, _comment()),
            st.just("   "),
        ),
    )

def _loose_table_header():
    return st.builds(
        lambda pre, k, post: pre + "[" + k + "]" + post,
        st.sampled_from(["", " ", "\t"]),
        _key(),
        st.one_of(st.just(""), st.builds(lambda c: " " + c, _comment())),
    )

def _loose_array_table_header():
    return st.builds(
        lambda pre, k, post: pre + "[[" + k + "]]" + post,
        st.sampled_from(["", " ", "\t"]),
        _key(),
        st.one_of(st.just(""), st.builds(lambda c: " " + c, _comment())),
    )

def _whitespace_document():
    def assemble(parts):
        # parts alternate between content and blank/comment separators
        return "".join(parts)
    sep = st.one_of(
        st.just("\n"),
        st.just("\n\n"),
        st.just("\r\n"),
        st.builds(lambda c: "\n" + c + "\n", _comment()),
        st.just("\n   \n"),
    )
    item = st.one_of(
        _loose_kv_pair(),
        _loose_table_header(),
        _loose_array_table_header(),
        _comment(),
    )
    return st.builds(
        lambda first, rest: first + "".join(rest) + "\n",
        item,
        st.lists(st.tuples(sep, item).map(lambda t: t[0] + t[1]), max_size=4),
    )

# ---------- NEW: multiline arrays and inline tables ----------
# Arrays/inline tables spanning newlines exercise the parser's
# whitespace-skipping inside composites, which the flat generators
# rarely hit.

def _multiline_array():
    def assemble(items, trailing_comma, inner_ws):
        if not items:
            return "[" + inner_ws + "]"
        body = ("," + inner_ws).join(items)
        if trailing_comma:
            body += ","
        return "[" + inner_ws + body + inner_ws + "]"
    elem = st.one_of(_leaf_value(), _multiline_array_inner())
    return st.builds(
        assemble,
        st.lists(elem, max_size=4),
        st.booleans(),
        st.sampled_from(["", " ", "\n", "\n  ", "\r\n"]),
    )

def _multiline_array_inner():
    return st.builds(
        lambda x: "[" + x + "]",
        _leaf_value(),
    )

def _multiline_inline_table():
    def assemble(pairs, inner_ws):
        if not pairs:
            return "{" + inner_ws + "}"
        body = ("," + inner_ws).join(k + " = " + v for k, v in pairs)
        return "{" + inner_ws + body + inner_ws + "}"
    pair = st.tuples(_key(), _leaf_value())
    return st.builds(
        assemble,
        st.lists(pair, max_size=4),
        st.sampled_from(["", " ", "\n", "\n  "]),
    )

def _composite_value_document():
    def assemble(k, v):
        return k + " = " + v + "\n"
    val = st.one_of(_multiline_array(), _multiline_inline_table())
    return st.builds(assemble, _unquoted_key(), val)

def _complete_or_edge():
    doc = _document()
    structured = _structured_document()
    nested = _nested_table_document()
    arr_multi = _array_table_multi_document()
    dotted = _dotted_table_document()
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
    whitespace = _whitespace_document()
    composite = _composite_value_document()
    return st.one_of(
        whitespace,
        composite,
        nested,
        arr_multi,
        dotted,
        structured,
        doc,
        mal,
        deep_arr,
        deep_inl,
        empty_doc,
        comment_only,
    )

strategy = _complete_or_edge()
```