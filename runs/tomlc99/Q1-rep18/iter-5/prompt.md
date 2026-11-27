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
        st.just("0xDEADBEEF"),
        st.just("0xCAFE_BABE"),
        st.just("0xFF"),
        st.just("0x_1"),
        st.just("0x"),
    )

def _oct_int():
    return st.one_of(
        st.integers(min_value=0, max_value=2**64).map(lambda n: "0o" + format(n, "o")),
        st.just("0o755"),
        st.just("0o0"),
        st.just("0o_7"),
    )

def _bin_int():
    return st.one_of(
        st.integers(min_value=0, max_value=2**64).map(lambda n: "0b" + format(n, "b")),
        st.just("0b0"),
        st.just("0b1"),
        st.just("0b1010_1010"),
        st.just("0b_1"),
    )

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

def _local_time():
    return _partial_time()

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
        _local_time(),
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
    def base():
        return _leaf_value()

    def extend(children):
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

    if draw_depth <= 0:
        return base()
    return st.one_of(base(), extend(_value(draw_depth - 1)))

def _value_with_depth():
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
        st.just('a = "unterminated'),
        st.just("a = 'unterminated"),
        st.just('a = """unterminated'),
        st.just("a = [1, 2"),
        st.just("a = [1, 2]]"),
        st.just("a = {b = 1"),
        st.just("a = {b = 1}}"),
        st.just("[t"),
        st.just("[t]]"),
        st.just("[[t]"),
        st.just("[[t]]]"),
        st.just("a = 1 2"),
        st.just("a = @"),
        st.just("a = "),
        st.just("= 1"),
        st.just("a 1"),
        st.just("a =\n1"),
        st.just('a = "\\q"'),
        st.just("a = {b = 1,\nc = 2}"),
        st.just("a = 1\na = 2"),
        st.just("[t]\n[t]"),
        st.just("é = 1"),
    )

# ---------- coverage boost ----------

def _coverage_boost():
    return st.one_of(
        st.just("a = true"),
        st.just("a = false"),
        st.just("a = '''hello'''"),
        st.just("a = '''line1\nline2'''"),
        st.just("a = nan"),
        st.just("a = +nan"),
        st.just("a = -nan"),
        st.just("a = 0o755"),
        st.just("a = 0o0"),
        st.just("a = 1979-05-27T07:32:00"),
        st.just("a = 1979-05-27T07:32:00.999"),
        st.just("a = 1979-05-27"),
        st.just("a = 07:32:00"),
        st.just("a = 07:32:00.999"),
        st.just("a = 00:00:00"),
        st.just("a = 23:59:59.123456"),
        # Newly targeted: arrays, inline tables, hex/bin ints
        st.just("a = []"),
        st.just("a = [1]"),
        st.just("a = [1, 2, 3]"),
        st.just("a = [1, 2, 3,]"),
        st.just("a = [[1, 2], [3, 4]]"),
        st.just("a = [1, [2, [3]]]"),
        st.just('a = ["x", "y"]'),
        st.just("a = [{b = 1}, {c = 2}]"),
        st.just("a = {}"),
        st.just("a = {b = 1}"),
        st.just("a = {b = 1, c = 2}"),
        st.just("a = {b = 1, c = 2,}"),
        st.just("a = {b = {c = {d = 1}}}"),
        st.just("a = {b = [1, 2], c = 3}"),
        st.just("[t]\na = [1, 2]"),
        st.just("[[t]]\na = {b = 1}"),
        st.just("a = 0xdeadbeef"),
        st.just("a = 0xDEADBEEF"),
        st.just("a = 0x0"),
        st.just("a = 0xFF"),
        st.just("a = 0b1010"),
        st.just("a = 0b0"),
        st.just("a = 0b1"),
        st.just("a = 0b1010_1010"),
        st.just("a = 0xdead_beef"),
    )

def _complete_document_v2():
    return st.one_of(
        _coverage_boost(),
        _document(),
        _malformed(),
    )

strategy = _complete_document_v2()
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 240,
    "reject": 110
  },
  "acceptance_rate": 0.686,
  "max_nesting_depth": 4,
  "productions_accepted": [
    "BASIC_STRING",
    "BIN_INT",
    "BOOLEAN",
    "COMMENT",
    "DEC_INT",
    "FLOAT",
    "HEX_INT",
    "LITERAL_STRING",
    "LOCAL_DATE",
    "LOCAL_DATE_TIME",
    "LOCAL_TIME",
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "NAN",
    "NL",
    "OCT_INT",
    "UNQUOTED_KEY",
    "array_",
    "array_table",
    "array_values",
    "bool_",
    "comment",
    "comment_or_nl",
    "date_time",
    "document",
    "dotted_key",
    "expression",
    "floating_point",
    "inline_table",
    "inline_table_keyvals",
    "inline_table_keyvals_non_empty",
    "integer",
    "key",
    "key_value",
    "nl_or_comment",
    "quoted_key",
    "simple_key",
    "standard_table",
    "string",
    "table",
    "unquoted_key",
    "value"
  ],
  "productions_gap": [
    "INF",
    "OFFSET_DATE_TIME"
  ],
  "cap_distance_mass": 0.0,
  "novelty": 93,
  "divergences": 71,
  "divergence_examples": [
    "b'a = {b = 1, c = 2,}'",
    "b\"[[q24C]] #X,-9X,.\\x01-0\\n[else.'Y_c']\\n[h0DPxVhHq]\\n[f5UwwQebAf4t] #,0\\n['_X _c__a'] #b\"",
    "b\"[[q24C]] #X,-9X,.\\x01-0\\n[else.'Y_c']\\n[h0DPxVhHq] #\""
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.