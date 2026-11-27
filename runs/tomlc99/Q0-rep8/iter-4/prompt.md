Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)

# Characters allowed in a bare key
_BARE_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"

def _bare_key():
    return st.text(alphabet=_BARE_CHARS, min_size=1, max_size=12)

# Escape sequences for basic strings (never raw NUL; \u0000 escape is fine)
_ESC = st.sampled_from([
    '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
    '\\u0000', '\\u0041', '\\u00e9', '\\uFFFF',
    '\\U0001F600', '\\U00000041', '\\U0010FFFF',
])

# Characters usable in basic string bodies (no raw NUL, no quote/backslash/newline)
_BASIC_BODY_CHARS = (
    "abcXYZ019 _-.,:;!?@#$%^&*()[]{}<>+=|~`"
    "\u00e9\u00fc\u4e2d\u6587\u0416\u05d0"
    "\x01\x02\x07\x08\x0b\x0c\x0e\x1f\x7f\t"
)

def _basic_string():
    body = st.text(alphabet=_BASIC_BODY_CHARS, min_size=0, max_size=20)
    esc = st.lists(_ESC, min_size=0, max_size=4).map("".join)
    return st.builds(lambda a, b: '"' + a + b + '"', body, esc)

def _literal_string():
    # no single quote, no newline
    alphabet = _BASIC_BODY_CHARS.replace("'", "")
    return st.text(alphabet=alphabet, min_size=0, max_size=20).map(
        lambda s: "'" + s + "'"
    )

def _ml_basic_string():
    # multiline basic: allow newlines, escapes, but no raw NUL
    body = st.text(
        alphabet=_BASIC_BODY_CHARS + "\n\r",
        min_size=0,
        max_size=30,
    )
    esc = st.lists(_ESC, min_size=0, max_size=3).map("".join)
    return st.builds(lambda a, b: '"""' + a + b + '"""', body, esc)

def _ml_literal_string():
    alphabet = _BASIC_BODY_CHARS.replace("'", "") + "\n\r"
    return st.text(alphabet=alphabet, min_size=0, max_size=30).map(
        lambda s: "'''" + s + "'''"
    )

def _string_value():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )

# ---------- numbers ----------

def _dec_int():
    digits = st.text(alphabet="0123456789", min_size=1, max_size=20)
    sign = st.sampled_from(["", "", "", "+", "-"])
    # allow underscores between digits, and leading zeros (parser accepts)
    return st.builds(
        lambda sg, d: sg + d,
        sign, digits,
    )

def _hex_int():
    digits = st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=16)
    return digits.map(lambda d: "0x" + d)

def _oct_int():
    digits = st.text(alphabet="01234567", min_size=1, max_size=16)
    return digits.map(lambda d: "0o" + d)

def _bin_int():
    digits = st.text(alphabet="01", min_size=1, max_size=16)
    return digits.map(lambda d: "0b" + d)

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _float():
    sign = st.sampled_from(["", "", "+", "-"])
    intpart = st.text(alphabet="0123456789", min_size=0, max_size=10)
    fracpart = st.text(alphabet="0123456789", min_size=0, max_size=10)
    exp = st.one_of(
        st.just(""),
        st.builds(
            lambda s, d: s + "e" + d,
            st.sampled_from(["e", "E"]),
            st.text(alphabet="0123456789", min_size=1, max_size=3),
        ).map(lambda x: x[1:] if x.startswith(("e", "E")) else x),
    )
    # simpler: build explicitly
    def mk(sg, ip, fp, ex):
        return sg + ip + "." + fp + ex
    return st.builds(mk, sign, intpart, fracpart, exp)

def _special_float():
    return st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

def _floating_point():
    return st.one_of(_float(), _special_float())

# ---------- booleans, dates ----------

def _bool():
    return st.sampled_from(["true", "false"])

def _digits(n):
    return st.text(alphabet="0123456789", min_size=n, max_size=n)

def _date():
    return st.builds(
        lambda y, m, d: y + "-" + m + "-" + d,
        _digits(4), _digits(2), _digits(2),
    )

def _time_partial():
    return st.builds(
        lambda h, m, s: h + ":" + m + ":" + s,
        _digits(2), _digits(2), _digits(2),
    )

def _date_time():
    date = _date()
    partial = _time_partial()
    delim = st.sampled_from(["T", "t", " "])
    offset = st.one_of(
        st.just("Z"),
        st.builds(
            lambda s, h, m: s + h + ":" + m,
            st.sampled_from(["+", "-"]),
            _digits(2), _digits(2),
        ),
    )
    offset_dt = st.builds(
        lambda d, dl, t, o: d + dl + t + o,
        date, delim, partial, offset,
    )
    local_dt = st.builds(
        lambda d, dl, t: d + dl + t,
        date, delim, partial,
    )
    local_date = date
    local_time = partial
    return st.one_of(offset_dt, local_dt, local_date, local_time)

# ---------- keys ----------

def _simple_key():
    return st.one_of(
        _bare_key(),
        _basic_string(),
        _literal_string(),
        st.just('""'),  # empty quoted key
    )

def _key():
    simple = _simple_key()
    dotted = st.lists(simple, min_size=2, max_size=3).map(".".join)
    return st.one_of(simple, dotted)

# ---------- recursive values ----------

def _scalar_value():
    return st.one_of(
        _string_value(),
        _integer(),
        _floating_point(),
        _bool(),
        _date_time(),
    )

def _value(depth):
    if depth <= 0:
        return _scalar_value()
    return st.one_of(
        _scalar_value(),
        _array(depth - 1),
        _inline_table(depth - 1),
    )

def _array(depth):
    # elements separated by commas; allow trailing comma, newlines, comments
    elem = _value(depth)
    def build(elems, trailing, ws):
        inner = ("," + ws).join(elems)
        if trailing:
            inner += ","
        return "[" + ws + inner + ws + "]"
    return st.builds(
        build,
        st.lists(elem, min_size=0, max_size=4),
        st.booleans(),
        st.sampled_from(["", " ", "\n", " #c\n", "\t"]),
    )

def _inline_table(depth):
    key = _key()
    val = _value(depth)
    entry = st.builds(lambda k, v: k + " = " + v, key, val)
    def build(entries, trailing, ws):
        inner = ("," + ws).join(entries)
        if trailing and entries:
            inner += ","
        return "{" + ws + inner + ws + "}"
    return st.builds(
        build,
        st.lists(entry, min_size=0, max_size=3),
        st.booleans(),
        st.sampled_from(["", " ", "\t"]),
    )

# ---------- document structure ----------

def _key_value_line(depth):
    key = _key()
    val = _value(depth)
    return st.builds(lambda k, v: k + " = " + v, key, val)

def _comment():
    body = st.text(
        alphabet=_BASIC_BODY_CHARS.replace("\n", "").replace("\r", ""),
        min_size=0,
        max_size=20,
    )
    return body.map(lambda s: "#" + s)

def _table_header():
    key = _key()
    return st.one_of(
        st.builds(lambda k: "[" + k + "]", key),
        st.builds(lambda k: "[[" + k + "]]", key),
    )

def _line(depth):
    return st.one_of(
        _key_value_line(depth),
        _comment(),
        _table_header(),
        st.just(""),
    )

def _document():
    # depth band: concentrate recursion in 1..6 (arrays/inline tables)
    depth = st.integers(min_value=1, max_value=6)
    lines = st.lists(_line(0), min_size=0, max_size=0)  # placeholder, replaced
    return st.builds(lambda d: d, depth).flatmap(
        lambda d: st.lists(_line(d), min_size=0, max_size=8)
    ).map(lambda ls: "\n".join(ls))

# ---------- malformed / edge-case mutations ----------

def _stray_token():
    return st.sampled_from([
        "=", "[", "]", "[[", "]]", "{", "}", ",", ".", "a =", "= 1",
        "a = [", "a = {", "a = \"", "a = '", "a = \"\"\"", "a = '''",
        "[[t]", "[t", "t = ", "t = 1 2", "t = 1,", "t = {a = 1",
        "t = [1, 2", "t = [1 2]", "a.b. = 1", ".a = 1",
        "a = = 1", "a == 1", "a = 1 =", "a = \"\\q\"",
        "a = 1979-02-30", "a = 007", "a = 1.", "a = .5",
    ])

def _malformed_document():
    good = _document()
    stray = _stray_token()

    def mutate(doc, token, pos):
        if not doc:
            return token
        i = pos % (len(doc) + 1)
        return doc[:i] + token + doc[i:]

    return st.builds(
        mutate,
        good,
        stray,
        st.integers(min_value=0, max_value=200),
    )

def _edge_document():
    return st.sampled_from([
        "",
        "\n",
        "# only comment\n",
        "[t]\n",
        "[[a]]\n",
        '"" = 1\n',
        "a = 007\n",
        "a = 1.\n",
        "a = .5\n",
        "a = {b = 1,}\n",
        "a = 1979-02-30\n",
        "a = \"x\x01y\"\n",
        "a = 1_000\n",
        "a = 0xDEAD_BEEF\n",
        "a = 0o755\n",
        "a = 0b1010\n",
        "a = 1e309\n",
        "a = -inf\n",
        "a = nan\n",
        "a = \"\\u0000\"\n",
        "a = \"\\U0001F600\"\n",
        "a = \"\"\"\nmulti\nline\n\"\"\"\n",
        "a = '''\nraw\n'''\n",
        "a = [\n  1,\n  2, # c\n]\n",
        "a = []\n",
        "a = {}\n",
        "a = [1, \"two\", true, 1979-05-27T07:32:00Z]\n",
        "a = 1\r\nb = 2\r\n",
        "\ta = 1\n",
        "a.b.c = 1\n",
        "a = 1",
    ])

def _deep_nested():
    # concentrate depth in 1500..2048 band
    depth = st.integers(min_value=1500, max_value=2048)
    return depth.map(lambda d: "a = " + "[" * d + "]" * d)

def _deep_inline():
    depth = st.integers(min_value=200, max_value=600)
    return depth.map(lambda d: "a = " + "{b = " * d + "1" + "}" * d)

# ---------- top-level strategy ----------

strategy = st.one_of(
    _document(),
    _malformed_document(),
    _edge_document(),
    _deep_nested(),
    _deep_inline(),
    st.builds(
        lambda d, body: d + "\n" + body,
        _table_header(),
        _document(),
    ),
)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.