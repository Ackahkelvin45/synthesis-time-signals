Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- leaf helpers ----------

def _no_nul(s):
    return s.replace("\x00", "")

# printable-ish unicode text (may include controls except NUL)
_text_chars = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7e),
    st.characters(min_codepoint=0x80, max_codepoint=0x10ffff),
    st.sampled_from(["\x01", "\x02", "\x07", "\x08", "\x0b", "\x0c", "\x1b", "\x7f", "\t"]),
)

def _text(max_size=12):
    return st.text(_text_chars, min_size=0, max_size=max_size).map(_no_nul)

_hex = st.sampled_from("0123456789abcdefABCDEF")

def _escape():
    simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
    u = st.tuples(*([_hex] * 4)).map(lambda t: "\\u" + "".join(t))
    U = st.tuples(*([_hex] * 8)).map(lambda t: "\\U" + "".join(t))
    # invalid escape (parser rejects) - keep low frequency via one_of weighting
    bad = st.sampled_from(["\\q", "\\x41", "\\ ", "\\\n"])
    return st.one_of(simple, u, U, bad)

def _basic_string_body(max_size=10):
    part = st.one_of(_text(max_size), _escape())
    return st.lists(part, max_size=max_size).map("".join).map(_no_nul)

def _basic_string():
    return _basic_string_body().map(lambda b: '"' + b + '"')

def _literal_string():
    body = st.text(
        st.one_of(
            st.characters(min_codepoint=0x20, max_codepoint=0x7e).filter(lambda c: c != "'"),
            st.characters(min_codepoint=0x80, max_codepoint=0x10ffff),
            st.sampled_from(["\x01", "\t", "\x7f"]),
        ),
        max_size=10,
    ).map(_no_nul)
    return body.map(lambda b: "'" + b + "'")

def _ml_basic_string():
    # content without the closing """ ; allow newlines and escapes
    inner = st.one_of(
        _text(10),
        st.just("\n"),
        st.just("\r\n"),
        _escape(),
        st.just('"'),
        st.just('""'),
    )
    body = st.lists(inner, max_size=8).map("".join).map(_no_nul)
    return body.map(lambda b: '"""' + b + '"""')

def _ml_literal_string():
    inner = st.one_of(
        _text(10),
        st.just("\n"),
        st.just("\r\n"),
        st.just("'"),
        st.just("''"),
    )
    body = st.lists(inner, max_size=8).map("".join).map(_no_nul)
    return body.map(lambda b: "'''" + b + "'''")

_string = st.one_of(_basic_string(), _literal_string(), _ml_basic_string(), _ml_literal_string())

# ---------- numbers ----------

_digits = st.sampled_from("0123456789")
_hexd = st.sampled_from("0123456789abcdefABCDEF")
_octd = st.sampled_from("01234567")
_bind = st.sampled_from("01")

def _digit_seq(d, min_len=1, max_len=8):
    return st.lists(d, min_size=min_len, max_size=max_len).map("".join)

def _underscored(d, min_len=1, max_len=8):
    # digits with optional underscores between digits
    base = st.lists(d, min_size=min_len, max_size=max_len)
    def build(ds):
        out = []
        for i, c in enumerate(ds):
            if i > 0 and i % 2 == 0:
                out.append("_")
            out.append(c)
        return "".join(out)
    return base.map(build)

_dec_int = st.one_of(
    _digit_seq(_digits, 1, 10),
    _underscored(_digits, 1, 10),
    st.just("007"),
    st.just("0"),
    st.just("0000"),
    st.just("9223372036854775808"),
    st.just("9999999999999999999999999999999999999999"),
)
_signed_dec = st.one_of(
    _dec_int,
    st.tuples(st.sampled_from(["+", "-"]), _dec_int).map(lambda t: t[0] + t[1]),
)

_hex_int = st.tuples(
    _digit_seq(_hexd, 1, 10).map(lambda s: "0x" + s),
    st.just("0x0"),
    st.just("0xDEAD_beef"),
).map(lambda t: t)  # already strings
_hex_int = st.one_of(
    _digit_seq(_hexd, 1, 10).map(lambda s: "0x" + s),
    st.just("0x0"),
    st.just("0xDEAD_beef"),
)
_oct_int = st.one_of(
    _digit_seq(_octd, 1, 10).map(lambda s: "0o" + s),
    st.just("0o0"),
    st.just("0o7_7_7"),
)
_bin_int = st.one_of(
    _digit_seq(_bind, 1, 10).map(lambda s: "0b" + s),
    st.just("0b0"),
    st.just("0b1_0_1"),
)

_integer = st.one_of(_signed_dec, _hex_int, _oct_int, _bin_int)

_frac = st.one_of(
    _digits.map(lambda d: "." + d),
    _digit_seq(_digits, 1, 6).map(lambda s: "." + s),
    st.just("."),
)
_exp = st.one_of(
    st.tuples(st.sampled_from(["e", "E"]), st.sampled_from(["", "+", "-"]), _digit_seq(_digits, 1, 4)).map(
        lambda t: t[0] + t[1] + t[2]
    ),
    st.just("e309"),
    st.just("E+999"),
)

_float = st.one_of(
    st.tuples(_signed_dec, _frac, st.one_of(st.just(""), _exp)).map(lambda t: t[0] + t[1] + t[2]),
    st.tuples(_signed_dec, _exp).map(lambda t: t[0] + t[1]),
    st.just("1."),
    st.just(".5"),
    st.just("+1.e-3"),
    st.just("1e309"),
    st.one_of(st.just("inf"), st.just("+inf"), st.just("-inf"), st.just("nan"), st.just("+nan"), st.just("-nan")),
)

# ---------- dates ----------

def _two():
    return _digit_seq(_digits, 2, 2)

def _year():
    return _digit_seq(_digits, 4, 4)

_date = st.tuples(_year(), _two(), _two()).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])
_partial_time = st.tuples(_two(), _two(), _two(), st.one_of(st.just(""), _digit_seq(_digits, 1, 3).map(lambda s: "." + s))).map(
    lambda t: t[0] + ":" + t[1] + ":" + t[2] + t[3]
)
_offset = st.one_of(
    st.just("Z"),
    st.just("z"),
    st.tuples(st.sampled_from(["+", "-"]), _two(), _two()).map(lambda t: t[0] + t[1] + ":" + t[2]),
)
_delim = st.sampled_from(["T", "t", " "])

_datetime = st.one_of(
    st.tuples(_date, _delim, _partial_time, _offset).map(lambda t: t[0] + t[1] + t[2] + t[3]),
    st.tuples(_date, _delim, _partial_time).map(lambda t: t[0] + t[1] + t[2]),
    _date,
    _partial_time,
    st.just("1979-02-30"),
    st.just("1979-05-27 07:32:00Z"),
)

_bool = st.sampled_from(["true", "false"])

# ---------- keys ----------

_unquoted_key = st.one_of(
    st.text(st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"), min_size=1, max_size=8),
    st.just("a"),
    st.just("_"),
    st.just("-"),
    st.just("k" * 40),
)

_quoted_key = st.one_of(_basic_string(), _literal_string(), st.just('""'))

_simple_key = st.one_of(_unquoted_key, _quoted_key)

def _dotted_key():
    return st.lists(_simple_key, min_size=1, max_size=3).map(lambda ks: ".".join(ks))

_key = st.one_of(_simple_key, _dotted_key())

# ---------- recursive values ----------

def _value_strategy(depth):
    if depth <= 0:
        return st.one_of(_string, _integer, _float, _bool, _datetime)
    arr = _array(depth - 1)
    itbl = _inline_table(depth - 1)
    return st.one_of(_string, _integer, _float, _bool, _datetime, arr, itbl)

def _array(depth):
    inner = _value_strategy(depth)
    def build(items):
        if not items:
            return "[]"
        sep = st.sampled_from([", ", ",", ",\n", " , "])
        # We just join with commas deterministically; use newlines sometimes
        return "[" + ", ".join(items) + "]"
    return st.lists(inner, max_size=4).map(build)

def _inline_table(depth):
    inner_val = _value_strategy(depth)
    pair = st.tuples(_key, inner_val).map(lambda t: t[0] + " = " + t[1])
    def build(pairs):
        if not pairs:
            return "{}"
        return "{" + ", ".join(pairs) + "}"
    return st.lists(pair, max_size=3).map(build)

_value = _value_strategy(3)

# ---------- document lines ----------

def _keyval():
    return st.tuples(_key, _value).map(lambda t: t[0] + " = " + t[1])

def _comment():
    body = st.text(
        st.one_of(
            st.characters(min_codepoint=0x20, max_codepoint=0x7e),
            st.characters(min_codepoint=0x80, max_codepoint=0x10ffff),
            st.sampled_from(["\x01", "\t", "\x7f"]),
        ),
        max_size=12,
    ).map(_no_nul)
    return body.map(lambda b: "#" + b)

def _table_header():
    return st.tuples(_key).map(lambda t: "[" + t[0] + "]")

def _array_table_header():
    return st.tuples(_key).map(lambda t: "[[" + t[0] + "]]")

_line = st.one_of(_keyval(), _comment(), _table_header(), _array_table_header(), st.just(""))

def _document(lines):
    if not lines:
        return ""
    return "\n".join(lines)

_document_strategy = st.lists(_line, max_size=6).map(_document)

# ---------- malformed variants ----------

def _malformed():
    bases = [
        st.just('a = "unterminated'),
        st.just("a = 'unterminated"),
        st.just('a = """unterminated'),
        st.just("a = [[1, 2]"),
        st.just("a = [1, 2]]"),
        st.just("a = {b = 1"),
        st.just("a = {b = 1}}"),
        st.just("[t"),
        st.just("[[t]"),
        st.just("[t]]"),
        st.just("a = "),
        st.just("= 1"),
        st.just("a = 1 2"),
        st.just("a = 1\nb = 2\nc"),
        st.just("a = {b = 1\nc = 2}"),
        st.just("a = [1,\n"),
        st.just("a = 1\n\n\nb"),
        st.just("a = 1\r\nb = 2"),
        st.just("a = 0x"),
        st.just("a = 1e"),
        st.just("a = 1."),
        st.just("a = ."),
        st.just("a = \\u0041"),
        st.just("a = \"\\q\""),
        st.just("a = 1 # comment\nb = 2"),
        st.just("a = [1, 2, ]"),
        st.just("a = {b = 1, }"),
        st.just("a = \"x\x01y\""),
        st.just("a = \"\\u0000\""),
        st.just("a = 1979-02-30"),
        st.just("a = 1_000"),
        st.just("a = 007"),
        st.just("a = .5"),
        st.just("a = 1."),
        st.just("a = inf"),
        st.just("a = -nan"),
        st.just("a = 0b1010"),
        st.just("a = 0o777"),
        st.just("a = 0xDEAD"),
        st.just("a = true"),
        st.just("a = false"),
        st.just("a = 1979-05-27T07:32:00Z"),
        st.just("a = 07:32:00"),
        st.just("a = 1979-05-27"),
        st.just("a = 1979-05-27 07:32:00"),
        st.just("a = \"\\U0001F600\""),
        st.just("a = \"\\u00e9\""),
        st.just("a = \"\\uD800\""),
        st.just("a = \"\\u12\""),
        st.just('a = """line1\nline2"""'),
        st.just("a = '''line1\nline2'''"),
        st.just('a = """a\\\n b"""'),
        st.just("a = [\n1,\n2,\n]"),
        st.just("a = [ # c\n1, # d\n2\n]"),
        st.just("a.b.c = 1"),
        st.just('"a.b" = 1'),
        st.just("'' = 1"),
        st.just('"" = 1'),
        st.just("[a.b]\nc = 1"),
        st.just("[[a]]\nb = 1\n[[a]]\nb = 2"),
        st.just("[a]\n[a]"),
        st.just("a = 1\na = 2"),
        st.just("a = {b = 1, b = 2}"),
        st.just("a = [[1], [2]]"),
        st.just("a = [{b = 1}, {c = 2}]"),
        st.just("a = 1\n[t]\nb = 2\n[t.c]\nd = 3\n[t]\ne = 4"),
        st.just("\t a = 1"),
        st.just("a = 1\r\n"),
        st.just(""),
        st.just("# only comment"),
        st.just("\n\n\n"),
        st.just("a = " + "[" * 50 + "]" * 50),
        st.just("a = " + "[" * 1500 + "]" * 1500),
        st.just("a = " + "{" * 50 + "}" * 50),
        st.just("a = " + "[" * 2048 + "]" * 2048),
        st.just("a = " + "[" * 2049 + "]" * 2049),
        st.just("a = " + "[" * 100 + "1" + "]" * 100),
        st.just("a = " + "{" * 100 + "}" * 100),
        st.just("a = " + "[" * 10 + "{" * 10 + "}" * 10 + "]" * 10),
        st.just("a = " + "[" * 1500 + "1" + "]" * 1500),
        st.just("a = " + "[" * 1500 + "1" + "]" * 1500 + "\n"),
        st.just("a = " + "[" * 1500 + "1" + "]" * 1500 + "\x00"),
    ]
    return st.one_of(*bases)

# ---------- top-level strategy ----------

strategy = st.one_of(
    _document_strategy,
    _malformed(),
    _keyval(),
    _value,
    _array(2),
    _inline_table(2),
    _string,
    _integer,
    _float,
    _datetime,
    _bool,
    _comment(),
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.