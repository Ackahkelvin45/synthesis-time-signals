Here is the current Hypothesis strategy:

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

strategy = _complete_document_v3()
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 63.22,
  "region_coverage_pct": 66.08
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.