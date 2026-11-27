```python
from hypothesis import strategies as st
import json

# ---------- leaf fragments ----------

BARE_SAFE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"

def _bare_key():
    return st.text(alphabet=BARE_SAFE, min_size=1, max_size=12)

def _quoted_key():
    return st.one_of(
        st.text(alphabet="abcXYZ019 _-", min_size=0, max_size=8).map(lambda s: '"' + s + '"'),
        st.text(alphabet="abcXYZ019 _-", min_size=0, max_size=8).map(lambda s: "'" + s + "'"),
    )

def _simple_key():
    return st.one_of(_bare_key(), _quoted_key())

def _key():
    return st.one_of(
        _simple_key(),
        st.lists(_simple_key(), min_size=2, max_size=3).map(lambda xs: ".".join(xs)),
    )

# ---------- strings ----------

_ESC = st.sampled_from(['\\"', "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t", "\\/",
                        "\\u00e9", "\\u0000", "\\uFFFF", "\\U0001F600"])

def _basic_char():
    return st.one_of(
        st.text(alphabet="abcXYZ019 _-.,;:", min_size=0, max_size=6),
        _ESC,
        st.sampled_from(["\t", "\x01", "\x7f"]),
        st.text(alphabet="éüñ漢字", min_size=0, max_size=3),
    )

def _basic_string():
    return st.lists(_basic_char(), max_size=5).map(lambda xs: '"' + "".join(xs) + '"')

def _literal_string():
    return st.text(alphabet="abcXYZ019 _-.,;:\t\x01", max_size=8).map(lambda s: "'" + s + "'")

def _ml_basic_string():
    inner = st.lists(
        st.one_of(
            st.text(alphabet="abcXYZ019 _-\n\t", max_size=6),
            _ESC,
            st.just("\\\n"),
        ),
        max_size=4,
    ).map(lambda xs: "".join(xs))
    return inner.map(lambda s: '"""' + s + '"""')

def _ml_literal_string():
    return st.text(alphabet="abcXYZ019 _-\n\t'", max_size=10).map(lambda s: "'''" + s + "'''")

def _string():
    return st.one_of(_basic_string(), _literal_string(), _ml_basic_string(), _ml_literal_string())

# ---------- numbers ----------

def _dec_int():
    return st.one_of(
        st.integers(min_value=-(2**70), max_value=2**70).map(str),
        st.just("007"),
        st.just("+0"),
        st.just("-0"),
        st.integers(min_value=0, max_value=10**6).map(lambda n: format(n, "_d") if n else "0"),
        st.just("1_000"),
    )

def _hex_int():
    return st.one_of(
        st.integers(min_value=0, max_value=2**128).map(lambda n: "0x" + format(n, "x")),
        st.just("0xdead_beef"),
        st.just("0x0"),
    )

def _oct_int():
    return st.integers(min_value=0, max_value=2**64).map(lambda n: "0o" + format(n, "o"))

def _bin_int():
    return st.integers(min_value=0, max_value=2**64).map(lambda n: "0b" + format(n, "b"))

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _float():
    return st.one_of(
        st.floats(allow_nan=False, allow_infinity=False).map(repr),
        st.sampled_from(["1.", ".5", "1e309", "-1e309", "1e-400", "6.626e-34",
                         "3_1.4_1", "0.0", "-0.0", "1E10", "1e+10"]),
        st.integers(min_value=-10**6, max_value=10**6).map(lambda n: "%d.%d" % (n, abs(n) % 1000)),
    )

def _inf_nan():
    return st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

# ---------- dates ----------

def _date():
    y = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
    m = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    d = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    return st.tuples(y, m, d).map(lambda t: "%s-%s-%s" % t)

def _partial_time():
    hh = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    mm = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    ss = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    frac = st.one_of(st.none(), st.integers(min_value=0, max_value=10**6).map(lambda n: ".%d" % n))
    return st.tuples(hh, mm, ss, frac).map(
        lambda t: "%s:%s:%s%s" % (t[0], t[1], t[2], t[3] or "")
    )

def _offset():
    return st.one_of(
        st.just("Z"),
        st.tuples(
            st.sampled_from(["+", "-"]),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
            st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n),
        ).map(lambda t: t[0] + t[1] + ":" + t[2]),
    )

def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    return st.one_of(
        _date(),
        _partial_time(),
        st.tuples(_date(), delim, _partial_time()).map(lambda t: "".join(t)),
        st.tuples(_date(), delim, _partial_time(), _offset()).map(lambda t: "".join(t)),
        st.just("1979-02-30"),
        st.just("1979-05-27 07:32:00Z"),
    )

# ---------- recursive values ----------

def _leaf_value():
    return st.one_of(
        _string(),
        _integer(),
        _float(),
        _inf_nan(),
        st.sampled_from(["true", "false"]),
        _date_time(),
    )

def _value(draw_depth):
    # draw_depth: max nesting levels to allow
    def base():
        return _leaf_value()

    def extend(children):
        # children is a strategy of values at depth-1
        def mk_array():
            inner = st.one_of(
                st.none(),
                st.lists(children, max_size=4).map(lambda xs: ", ".join(xs)),
                st.lists(children, max_size=4).map(lambda xs: ", ".join(xs) + ","),
            )
            return inner.map(lambda s: "[" + (s or "") + "]")

        def mk_inline():
            def kv(v):
                return st.tuples(_key(), v).map(lambda t: t[0] + " = " + t[1])
            pairs = st.lists(kv(children), max_size=3)
            return st.one_of(
                pairs.map(lambda ps: "{" + ", ".join(ps) + "}"),
                pairs.map(lambda ps: "{" + ", ".join(ps) + ",}" if ps else "{}"),
            )

        return st.one_of(mk_array(), mk_inline())

    # Build recursive strategy bounded by draw_depth
    if draw_depth <= 0:
        return base()
    return st.one_of(base(), extend(_value(draw_depth - 1)))

def _value_with_depth():
    # Choose a depth in the interesting band, sometimes shallow.
    # Cap at a modest depth to avoid Python recursion limits during
    # strategy construction (deep nesting was the source of the
    # RecursionError).
    depth = st.one_of(
        st.integers(min_value=0, max_value=3),
        st.integers(min_value=4, max_value=12),
    )
    return depth.flatmap(lambda d: _value(d))

# ---------- documents ----------

def _comment():
    return st.text(alphabet="abcXYZ019 _-.,;:\t\x01", max_size=10).map(lambda s: "#" + s)

def _key_value():
    return st.tuples(_key(), _value_with_depth()).map(lambda t: t[0] + " = " + t[1])

def _table_header():
    return _key().map(lambda k: "[" + k + "]")

def _array_table_header():
    return _key().map(lambda k: "[[" + k + "]]")

def _line():
    return st.one_of(
        _key_value(),
        _table_header(),
        _array_table_header(),
        _comment(),
    )

def _maybe_comment_line(line):
    return st.tuples(line, st.one_of(st.none(), _comment())).map(
        lambda t: t[0] + ((" " + t[1]) if t[1] else "")
    )

def _document():
    lines = st.lists(_maybe_comment_line(_line()), max_size=6)
    return lines.map(lambda ls: "\n".join(ls))

# ---------- malformed near-valid inputs ----------

def _malformed():
    return st.one_of(
        # unterminated string
        st.just('a = "unterminated'),
        st.just("a = 'unterminated"),
        st.just('a = """unterminated'),
        # missing / doubled delimiters
        st.just("a = [1, 2"),
        st.just("a = [1, 2]]"),
        st.just("a = {b = 1"),
        st.just("a = {b = 1}}"),
        st.just("[t"),
        st.just("[t]]"),
        st.just("[[t]"),
        st.just("[[t]]]"),
        # stray token
        st.just("a = 1 2"),
        st.just("a = @"),
        st.just("a = "),
        st.just("= 1"),
        st.just("a 1"),
        # value on next line
        st.just("a =\n1"),
        # invalid escape
        st.just('a = "\\q"'),
        # newline in inline table
        st.just("a = {b = 1,\nc = 2}"),
        # duplicate keys
        st.just("a = 1\na = 2"),
        # duplicate table
        st.just("[t]\n[t]"),
        # non-ascii bare key
        st.just("é = 1"),
    )

# ---------- mutation layer ----------

_MUTATION_CHARS = list(
    "[]{}=,.\"'#\n\t\r \\0123456789abcXYZ_-+:@\x00\x01\x7fé漢"
)

def _mutate(s):
    # Apply a small random set of edits to a valid-ish document to
    # produce near-valid inputs that exercise the parser's error paths
    # (truncation, duplication, character substitution/insertion/deletion).
    ops = st.lists(
        st.tuples(
            st.sampled_from(["ins", "del", "dup", "sub", "trunc", "swap"]),
            st.integers(min_value=0, max_value=max(len(s), 1)),
            st.sampled_from(_MUTATION_CHARS),
        ),
        min_size=1,
        max_size=3,
    )

    def apply(edits):
        buf = s
        for op, pos, ch in edits:
            n = len(buf)
            if op == "ins":
                p = pos % (n + 1)
                buf = buf[:p] + ch + buf[p:]
            elif op == "del" and n:
                p = pos % n
                buf = buf[:p] + buf[p + 1:]
            elif op == "dup" and n:
                p = pos % n
                buf = buf[:p] + buf[p] + buf[p:]
            elif op == "sub" and n:
                p = pos % n
                buf = buf[:p] + ch + buf[p + 1:]
            elif op == "trunc" and n:
                p = pos % (n + 1)
                buf = buf[:p]
            elif op == "swap" and n > 1:
                p = pos % (n - 1)
                buf = buf[:p] + buf[p + 1] + buf[p] + buf[p + 2:]
        return buf

    return ops.map(apply)

def _mutated_document():
    return _document().flatmap(_mutate)

def _complete_document():
    return st.one_of(
        _document(),
        _malformed(),
        _mutated_document(),
    )

def _with_optional_terminator(doc):
    # TOML documents often end with a trailing newline; exercise both
    # forms and occasionally a CRLF terminator, which stresses the
    # lexer's newline handling.
    return st.tuples(
        doc,
        st.sampled_from(["", "\n", "\r\n", "\n\n"]),
    ).map(lambda t: t[0] + t[1])

def _seed_document():
    # A few hand-written valid documents that exercise multi-line
    # strings, nested tables, and arrays of tables together, which the
    # random generator rarely produces in combination.
    return st.sampled_from([
        'a = 1\nb = "x"\n[t]\nc = [1, 2, 3]\n[[u]]\nd = {e = 1}\n',
        'title = "TOML Example"\n\n[owner]\nname = "Tom"\ndob = 1979-05-27T07:32:00Z\n',
        'x = """\nmulti\nline\n"""\ny = \'\'\'lit\'\'\'\n',
        'arr = [\n  1,\n  2,\n  3,\n]\n',
        '[a.b.c]\nd = true\n',
        'k = 0xDEAD_BEEF\nf = 3.14e-2\n',
    ])

# ---------- structural fuzzing: dotted keys, nested tables, deep inline ----------

def _dotted_key_value():
    # Exercise dotted-key assignment forms like `a.b.c = 1`.
    return st.tuples(
        st.lists(_simple_key(), min_size=2, max_size=4).map(lambda xs: ".".join(xs)),
        _value_with_depth(),
    ).map(lambda t: t[0] + " = " + t[1])

def _nested_table_block():
    # Emit a table header followed by several key/value lines, exercising
    # the parser's current-table tracking.
    header = st.one_of(_table_header(), _array_table_header())
    body = st.lists(_key_value(), min_size=0, max_size=4).map(lambda ls: "\n".join(ls))
    return st.tuples(header, body).map(
        lambda t: t[0] + ("\n" + t[1] if t[1] else "")
    )

def _deep_inline_value():
    # Inline tables/arrays nested a few levels, with mixed separators.
    def arr(v):
        return st.lists(v, min_size=0, max_size=3).map(lambda xs: "[" + ", ".join(xs) + "]")
    def tbl(v):
        def kv(x):
            return st.tuples(_key(), x).map(lambda t: t[0] + " = " + t[1])
        return st.lists(kv(v), min_size=0, max_size=3).map(lambda ps: "{" + ", ".join(ps) + "}")
    leaf = _leaf_value()
    level1 = st.one_of(arr(leaf), tbl(leaf))
    level2 = st.one_of(arr(level1), tbl(level1))
    return level2

def _structural_document():
    parts = st.lists(
        st.one_of(
            _key_value(),
            _dotted_key_value(),
            _nested_table_block(),
            _comment(),
        ),
        min_size=1,
        max_size=6,
    )
    return parts.map(lambda ls: "\n".join(ls))

strategy = st.one_of(
    _with_optional_terminator(_complete_document()),
    _with_optional_terminator(_structural_document()),
    _seed_document(),
    _deep_inline_value().map(lambda v: "v = " + v + "\n"),
)
```