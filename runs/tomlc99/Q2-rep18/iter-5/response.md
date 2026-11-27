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

def _complete_document():
    return st.one_of(_document(), _malformed())

# ---------- mutations of valid documents ----------

_MUT_BYTES = "[]{}=,.\"'#\n\t \\:@0123456789abcXYZ_+-"

def _mutate(s):
    # Apply a small random-ish edit to a document string.
    if not s:
        return st.just(s)
    n = len(s)
    ops = st.one_of(
        # delete a char
        st.integers(min_value=0, max_value=n - 1).map(lambda i: s[:i] + s[i + 1:]),
        # insert a char
        st.tuples(
            st.integers(min_value=0, max_value=n),
            st.sampled_from(list(_MUT_BYTES)),
        ).map(lambda t: s[:t[0]] + t[1] + s[t[0]:]),
        # replace a char
        st.tuples(
            st.integers(min_value=0, max_value=n - 1),
            st.sampled_from(list(_MUT_BYTES)),
        ).map(lambda t: s[:t[0]] + t[1] + s[t[0] + 1:]),
        # duplicate a slice
        st.tuples(
            st.integers(min_value=0, max_value=n - 1),
            st.integers(min_value=0, max_value=n),
        ).map(lambda t: s[:t[1]] + s[t[0]:t[1]] + s[t[1]:]),
    )
    return ops

def _mutated_document():
    return _document().flatmap(_mutate)

def _structured_document():
    # A document that starts with a table header then some key-values,
    # exercising the table/array-table code paths more directly.
    def mk():
        header = st.one_of(_table_header(), _array_table_header())
        body = st.lists(_maybe_comment_line(st.one_of(_key_value(), _comment())), max_size=4)
        return st.tuples(header, body).map(lambda t: "\n".join([t[0]] + t[1]))
    return mk()

def _complete_document_v2():
    return st.one_of(
        _document(),
        _malformed(),
        _mutated_document(),
        _structured_document(),
    )

# ---------- improved strategy ----------
# Feedback: branch coverage 62.24%, region coverage 65.37%.
# The dominant gap in TOML parsers tends to be in:
#   * multi-line basic strings with line-ending backslash and quote runs
#   * array-of-tables and nested table headers with dotted/quoted keys
#   * deeply nested inline tables / arrays
#   * number edge cases (leading zeros, underscores, hex/oct/bin prefixes)
#   * date-time offsets and fractional seconds
# We bias the generator toward these areas by adding targeted composite
# documents that exercise them, and by weighting the existing categories.

def _deep_array_value():
    # Arrays nested several levels with mixed leaf types.
    def leaf():
        return st.one_of(
            _integer(), _float(), _string(), st.just("true"), st.just("false"),
            _date_time(),
        )
    def nested(d):
        if d <= 0:
            return leaf()
        inner = st.one_of(
            leaf(),
            st.lists(nested(d - 1), max_size=3).map(lambda xs: "[" + ", ".join(xs) + "]"),
        )
        return inner
    return st.integers(min_value=1, max_value=4).flatmap(nested)

def _deep_inline_table():
    def leaf():
        return st.one_of(_integer(), _float(), _string(), st.just("true"), st.just("false"))
    def nested(d):
        if d <= 0:
            return leaf()
        def kv(v):
            return st.tuples(_key(), v).map(lambda t: t[0] + " = " + t[1])
        pairs = st.lists(kv(nested(d - 1)), max_size=3)
        return st.one_of(
            leaf(),
            pairs.map(lambda ps: "{" + ", ".join(ps) + "}"),
        )
    return st.integers(min_value=1, max_value=4).flatmap(nested)

def _edge_string():
    # Strings that stress the lexer: quote runs, trailing backslashes,
    # unicode escapes, control chars.
    return st.one_of(
        st.just('a = """line1\\\n  line2"""'),
        st.just('a = """\\\n"""'),
        st.just('a = """ends with backslash \\\\"""'),
        st.just('a = """quote " inside"""'),
        st.just('a = """quote "" inside"""'),
        st.just('a = """\\u00e9\\U0001F600"""'),
        st.just("a = '''literal \\n stays'''"),
        st.just("a = '''has ' single'''"),
        st.just("a = '''has '' double'''"),
        st.just('a = "\\u0000\\uFFFF"'),
        st.just('a = "tab\\there"'),
        st.just('a = "\\b\\f\\n\\r\\t\\/\\\\"'),
    )

def _edge_number():
    return st.sampled_from([
        "a = 0", "a = +0", "a = -0", "a = 00", "a = 007",
        "a = 1_000_000", "a = 1__0", "a = _1", "a = 1_",
        "a = 0x", "a = 0x_", "a = 0xDEAD_BEEF", "a = 0xdeadbeef",
        "a = 0o0", "a = 0o777", "a = 0o8",
        "a = 0b0", "a = 0b1010_1010", "a = 0b2",
        "a = 1.", "a = .5", "a = 1e10", "a = 1E+10", "a = 1e-10",
        "a = 1.0e10", "a = 1_0.0_1e1_0", "a = 6.626e-34",
        "a = inf", "a = +inf", "a = -inf",
        "a = nan", "a = +nan", "a = -nan",
        "a = 1e309", "a = -1e309", "a = 1e-400",
    ])

def _edge_datetime():
    return st.sampled_from([
        "a = 1979-05-27T07:32:00Z",
        "a = 1979-05-27T00:32:00-07:00",
        "a = 1979-05-27T00:32:00.999999-07:00",
        "a = 1979-05-27 07:32:00",
        "a = 1979-05-27t07:32:00z",
        "a = 1979-05-27",
        "a = 07:32:00",
        "a = 00:32:00.999999",
        "a = 1979-02-30",
        "a = 1979-13-01",
        "a = 0000-00-00",
        "a = 9999-99-99T99:99:99.999999+99:99",
    ])

def _targeted_document():
    # A document built from a random selection of edge-case lines,
    # optionally interleaved with headers, to hit lexer/parser branches.
    def line():
        return st.one_of(
            _edge_string(),
            _edge_number(),
            _edge_datetime(),
            _key_value(),
            _table_header(),
            _array_table_header(),
            _comment(),
        )
    return st.lists(line(), min_size=1, max_size=8).map(lambda ls: "\n".join(ls))

def _nested_table_document():
    # [[a.b.c]] / [a.b] / [a] with bodies, exercising table path logic.
    def mk():
        depth = st.integers(min_value=1, max_value=4)
        def build(d):
            keys = st.lists(_simple_key(), min_size=1, max_size=d).map(lambda xs: ".".join(xs))
            header = st.one_of(
                keys.map(lambda k: "[" + k + "]"),
                keys.map(lambda k: "[[" + k + "]]"),
            )
            body = st.lists(
                st.one_of(_key_value(), _comment()),
                max_size=3,
            )
            return st.tuples(header, body).map(lambda t: "\n".join([t[0]] + t[1]))
        return depth.flatmap(build)
    return st.lists(mk(), min_size=1, max_size=4).map(lambda xs: "\n".join(xs))

def _deep_value_document():
    return st.tuples(_key(), st.one_of(_deep_array_value(), _deep_inline_table())).map(
        lambda t: t[0] + " = " + t[1]
    )

def _complete_document_v3():
    return st.one_of(
        # keep existing weight but add targeted generators
        _document(),
        _malformed(),
        _mutated_document(),
        _structured_document(),
        _targeted_document(),
        _nested_table_document(),
        _deep_value_document(),
    )

# ---------- coverage-driven additions (v4) ----------
# Feedback: branch coverage 63.22%, region coverage 66.08%.
# Remaining gaps typically lie in:
#   * multi-line string whitespace trimming (first newline, trailing whitespace,
#     line-ending backslash eating whitespace, quote runs at edges)
#   * table redefinition / append semantics with dotted headers and array-of-tables
#   * bare-key vs dotted-key ambiguity, whitespace around '=' and headers
#   * numeric edge cases (signs, underscores adjacent to digits, prefixes)
#   * date-time with lowercase t/z, missing seconds, offsets without colon
# We add focused generators for these, plus a token-soup generator that
# recombines TOML tokens to reach error-recovery branches.

def _ml_whitespace_string():
    # Stress multi-line string trimming and line-ending backslash.
    return st.one_of(
        st.just('a = """\nline"""'),
        st.just('a = """\n\nline"""'),
        st.just('a = """   \n  line   """'),
        st.just('a = """line   \n   """'),
        st.just('a = """a\\\n   b"""'),
        st.just('a = """a\\\n\n   b"""'),
        st.just('a = """a\\   \n   b"""'),
        st.just('a = """\\\n\\\n\\\n"""'),
        st.just("a = '''\nline'''"),
        st.just("a = '''  \n  line  '''"),
        st.just('a = """\\\r\n"""'),
        st.just('a = """\\\t\n"""'),
        st.just('a = """ends"""'),
        st.just('a = """"""'),
        st.just("a = ''''''"),
        st.just('a = """"""""'),
        st.just("a = '''''''''"),
    )

def _table_redefinition():
    return st.one_of(
        st.just("[a]\n[a]"),
        st.just("[a]\n[a.b]"),
        st.just("[a.b]\n[a]"),
        st.just("[a]\n[a.b]\n[a]"),
        st.just("[[a]]\n[a]"),
        st.just("[a]\n[[a]]"),
        st.just("[[a]]\n[[a]]"),
        st.just("[[a.b]]\n[[a.b]]"),
        st.just("[a.b.c]\nx = 1"),
        st.just("[[a.b.c]]\nx = 1"),
        st.just("[ a ]\nx = 1"),
        st.just("[ a . b ]\nx = 1"),
        st.just("[a]\n[b]\n[a.c]"),
        st.just("[a]\nx=1\n[a.b]\ny=2"),
        st.just('["quoted"]\nx=1'),
        st.just("['literal']\nx=1"),
        st.just('["a.b"]\nx=1'),
        st.just("[a.\"b.c\"]\nx=1"),
    )

def _whitespace_and_equals():
    return st.one_of(
        st.just("a=1"),
        st.just("a =1"),
        st.just("a= 1"),
        st.just("a\t=\t1"),
        st.just("  a = 1"),
        st.just("\ta = 1"),
        st.just("a = 1   "),
        st.just("a = 1\t"),
        st.just("a.b.c = 1"),
        st.just("a . b . c = 1"),
        st.just("a = 1 # comment"),
        st.just("# only comment"),
        st.just("#"),
        st.just(""),
        st.just("\n"),
        st.just("\n\n\n"),
        st.just("   \n   "),
    )

def _numeric_edge_v2():
    return st.one_of(
        st.just("a = -0x1"),
        st.just("a = +0x1"),
        st.just("a = -0o1"),
        st.just("a = -0b1"),
        st.just("a = 0x1_2_3"),
        st.just("a = 0x_1"),
        st.just("a = 0x1_"),
        st.just("a = 0o1_2"),
        st.just("a = 0b1_0"),
        st.just("a = 1_0.0_1"),
        st.just("a = 1_0e1_0"),
        st.just("a = 1.0_1"),
        st.just("a = 1._1"),
        st.just("a = 1_.1"),
        st.just("a = 1e_10"),
        st.just("a = 1e10_"),
        st.just("a = ._5"),
        st.just("a = 1..2"),
        st.just("a = 1e"),
        st.just("a = 1e+"),
        st.just("a = 1e-"),
        st.just("a = 0x"),
        st.just("a = 0o"),
        st.just("a = 0b"),
        st.just("a = +"),
        st.just("a = -"),
        st.just("a = 01"),
        st.just("a = -01"),
        st.just("a = 0_0"),
    )

def _datetime_edge_v2():
    return st.one_of(
        st.just("a = 1979-05-27T07:32:00z"),
        st.just("a = 1979-05-27t07:32:00Z"),
        st.just("a = 1979-05-27T07:32Z"),
        st.just("a = 1979-05-27T07:32:00+0700"),
        st.just("a = 1979-05-27T07:32:00+07"),
        st.just("a = 1979-05-27T07:32:00-00:00"),
        st.just("a = 1979-05-27T07:32:00.1Z"),
        st.just("a = 1979-05-27T07:32:00.123456789Z"),
        st.just("a = 07:32"),
        st.just("a = 07:32:00Z"),
        st.just("a = 1979-05-27T"),
        st.just("a = 1979-05-27 "),
        st.just("a = 1979-05-27T07:32:00."),
        st.just("a = 1979-05-27T07:32:00.Z"),
        st.just("a = -1979-05-27"),
        st.just("a = 1979-5-27"),
        st.just("a = 1979-05-7"),
        st.just("a = 1979-05-27T7:32:00"),
    )

def _token_soup():
    # Recombine TOML-ish tokens; stresses lexer and error recovery.
    tokens = st.sampled_from([
        "a", "b", "1", "0", "-", "+", ".", "_", "=", ",", "[", "]", "[[", "]]",
        "{", "}", '"', "'", '"""', "'''", "#", "\\", "T", "Z", ":", "-",
        " ", "\t", "\n", "true", "false", "inf", "nan", "0x", "0o", "0b",
        "1979-05-27", "07:32:00", "\\n", "\\u00e9",
    ])
    return st.lists(tokens, min_size=1, max_size=20).map(lambda xs: "".join(xs))

def _dotted_key_document():
    # Dotted keys with mixed bare/quoted segments, and values.
    def seg():
        return st.one_of(_bare_key(), _quoted_key())
    def dotted():
        return st.lists(seg(), min_size=2, max_size=4).map(lambda xs: ".".join(xs))
    return st.tuples(dotted(), _value_with_depth()).map(lambda t: t[0] + " = " + t[1])

def _complete_document_v4():
    return st.one_of(
        _complete_document_v3(),
        _ml_whitespace_string(),
        _table_redefinition(),
        _whitespace_and_equals(),
        _numeric_edge_v2(),
        _datetime_edge_v2(),
        _token_soup(),
        _dotted_key_document(),
    )

# ---------- coverage-driven additions (v5) ----------
# Feedback: branch coverage 66.54%, region coverage 68.55%.
# Remaining gaps typically lie in:
#   * CRLF handling (\r\n) in whitespace, comments, and multi-line strings
#   * multi-line strings with embedded quote runs and CRLF line endings
#   * comments containing control chars / unicode / CRLF
#   * array-of-tables with inline body and dotted headers with quoted segs
#   * inline table edge cases: empty, trailing comma, nested arrays
#   * integer/float boundary values and sign+underscore interactions
#   * date-time with fractional seconds of varying length and t/z casing
# We add focused generators for these, plus a grammar-aware line shuffler
# that interleaves headers, key-values and comments to reach state-machine
# transitions in the parser.

def _crlf_and_whitespace():
    return st.one_of(
        st.just("a = 1\r\nb = 2"),
        st.just("a = 1\r\n"),
        st.just("\r\n"),
        st.just("\r\n\r\n"),
        st.just("a = 1\r\n# c\r\nb = 2"),
        st.just("[t]\r\na = 1\r\n"),
        st.just("a = 1\r"),
        st.just("a = 1\n\r"),
        st.just("a = 1\r\n\r\n\r\nb = 2"),
        st.just("a\t=\t1\r\n"),
    )

def _ml_string_crlf():
    return st.one_of(
        st.just('a = """line1\r\nline2"""'),
        st.just('a = """line1\\\r\n  line2"""'),
        st.just('a = """\r\n"""'),
        st.just('a = """\r\n\r\n"""'),
        st.just('a = """x\\\r\n\r\ny"""'),
        st.just("a = '''line1\r\nline2'''"),
        st.just("a = '''\r\n'''"),
        st.just('a = """a""b"""'),
        st.just('a = """a"b"""'),
        st.just('a = """a"""""'),
        st.just('a = """""""'),
        st.just("a = '''a''b'''"),
        st.just("a = '''a'b'''"),
        st.just("a = '''''''"),
    )

def _comment_edge():
    return st.one_of(
        st.just("#"),
        st.just("# "),
        st.just("#\r\n"),
        st.just("# comment\r\n"),
        st.just("# \x00\x01\x7f"),
        st.just("# é ü ñ 漢字"),
        st.just("#\t\t\t"),
        st.just("a = 1 # trailing\r\n"),
        st.just("# no newline at end"),
        st.just("a = 1#no-space"),
    )

def _array_table_body():
    def kv():
        return st.tuples(_key(), _value_with_depth()).map(lambda t: t[0] + " = " + t[1])
    def mk():
        header = st.lists(_simple_key(), min_size=1, max_size=3).map(
            lambda xs: "[[" + ".".join(xs) + "]]"
        )
        body = st.lists(st.one_of(kv(), _comment()), max_size=3)
        return st.tuples(header, body).map(lambda t: "\n".join([t[0]] + t[1]))
    return st.lists(mk(), min_size=1, max_size=3).map(lambda xs: "\n".join(xs))

def _inline_table_edge():
    return st.one_of(
        st.just("a = {}"),
        st.just("a = { }"),
        st.just("a = {b = 1,}"),
        st.just("a = {b = 1 , c = 2}"),
        st.just("a = {b = [1, 2], c = {d = 3}}"),
        st.just("a = {b.c = 1}"),
        st.just('a = {"b" = 1}'),
        st.just("a = {b = 1, b = 2}"),
        st.just("a = {b = {c = {d = 1}}}"),
        st.just("a = [{b = 1}, {c = 2}]"),
        st.just("a = [[{b = 1}]]"),
    )

def _numeric_boundary():
    return st.one_of(
        st.just("a = 9223372036854775807"),
        st.just("a = -9223372036854775808"),
        st.just("a = 18446744073709551615"),
        st.just("a = 2147483647"),
        st.just("a = -2147483648"),
        st.just("a = 1.7976931348623157e308"),
        st.just("a = 2.2250738585072014e-308"),
        st.just("a = 4.9e-324"),
        st.just("a = 0xFFFFFFFFFFFFFFFF"),
        st.just("a = 0x8000000000000000"),
        st.just("a = -0.0"),
        st.just("a = +0.0"),
        st.just("a = 1_2_3_4_5"),
        st.just("a = 1.2_3e4_5"),
    )

def _datetime_frac():
    def frac():
        return st.integers(min_value=0, max_value=999999999).map(lambda n: ".%09d" % n)
    def mk():
        return st.tuples(
            _date(),
            st.sampled_from(["T", "t", " "]),
            _partial_time(),
            st.one_of(st.just(""), frac()),
            st.one