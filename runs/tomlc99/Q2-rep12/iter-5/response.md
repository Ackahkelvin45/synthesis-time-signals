```python
from hypothesis import strategies as st

def _safe_char():
    return st.characters(blacklist_characters="\x00")

def _basic_string():
    esc = st.sampled_from([
        '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
        '\\u0000', '\\u00e9', '\\uFFFF', '\\U0001F600', '\\U0010FFFF',
    ])
    raw = _safe_char().filter(lambda c: c not in '"\\\n')
    inner = st.one_of(esc, raw)
    return st.lists(inner, max_size=8).map(lambda xs: '"' + "".join(xs) + '"')

def _literal_string():
    raw = _safe_char().filter(lambda c: c not in "'\n")
    return st.lists(raw, max_size=8).map(lambda xs: "'" + "".join(xs) + "'")

def _ml_basic_string():
    esc = st.sampled_from([
        '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
        '\\u0000', '\\u00e9', '\\U0001F600', '\\\n', '\\\r\n',
    ])
    raw = _safe_char().filter(lambda c: c not in '"\\')
    inner = st.one_of(esc, raw)
    return st.lists(inner, max_size=8).map(lambda xs: '"""' + "".join(xs) + '"""')

def _ml_literal_string():
    raw = _safe_char().filter(lambda c: c != "'")
    return st.lists(raw, max_size=8).map(lambda xs: "'''" + "".join(xs) + "'''")

def _string():
    return st.one_of(_basic_string(), _literal_string(), _ml_basic_string(), _ml_literal_string())

def _dec_int():
    digits = st.text("0123456789", min_size=1, max_size=20)
    sign = st.sampled_from(["", "+", "-"])
    return st.tuples(sign, digits).map(lambda t: t[0] + t[1])

def _hex_int():
    digits = st.text("0123456789abcdefABCDEF", min_size=1, max_size=16)
    return digits.map(lambda d: "0x" + d)

def _oct_int():
    digits = st.text("01234567", min_size=1, max_size=16)
    return digits.map(lambda d: "0o" + d)

def _bin_int():
    digits = st.text("01", min_size=1, max_size=16)
    return digits.map(lambda d: "0b" + d)

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _float():
    sign = st.sampled_from(["", "+", "-"])
    intpart = st.text("0123456789", min_size=1, max_size=10)
    frac = st.text("0123456789", min_size=1, max_size=10)
    exp = st.integers(min_value=-400, max_value=400).map(str)
    form = st.sampled_from(["frac", "exp", "bothexp", "dotonly", "dotlead"])
    def build(t):
        s, i, f, e, fm = t
        if fm == "frac":
            return s + i + "." + f
        if fm == "exp":
            return s + i + "e" + e
        if fm == "bothexp":
            return s + i + "." + f + "e" + e
        if fm == "dotonly":
            return s + i + "."
        return s + "." + f
    return st.tuples(sign, intpart, frac, exp, form).map(build)

def _special_float():
    return st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

def _bool():
    return st.sampled_from(["true", "false"])

def _date_time():
    year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
    month = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    day = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    hour = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    minute = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    second = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
    frac = st.text("0123456789", min_size=1, max_size=9).map(lambda s: "." + s)
    delim = st.sampled_from(["T", "t", " "])
    offset = st.one_of(
        st.just("Z"),
        st.tuples(st.sampled_from(["+", "-"]), hour, minute).map(lambda t: t[0] + t[1] + ":" + t[2]),
    )
    full_date = st.tuples(year, month, day).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])
    partial_time = st.tuples(hour, minute, second).map(lambda t: t[0] + ":" + t[1] + ":" + t[2])
    local_time = st.tuples(partial_time, st.one_of(st.just(""), frac)).map(lambda t: t[0] + t[1])
    full_time = st.tuples(partial_time, st.one_of(st.just(""), frac), offset).map(
        lambda t: t[0] + t[1] + t[2]
    )
    offset_dt = st.tuples(full_date, delim, full_time).map(lambda t: t[0] + t[1] + t[2])
    local_dt = st.tuples(full_date, delim, local_time).map(lambda t: t[0] + t[1] + t[2])
    return st.one_of(offset_dt, local_dt, full_date, local_time)

def _unquoted_key():
    return st.text("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-",
                   min_size=1, max_size=12)

def _simple_key():
    return st.one_of(_unquoted_key(), _basic_string(), _literal_string())

def _key():
    simple = _simple_key()
    dotted = st.lists(simple, min_size=2, max_size=3).map(lambda xs: ".".join(xs))
    return st.one_of(simple, dotted)

def _comment():
    body = st.text(st.characters(blacklist_characters="\n"), max_size=20)
    return body.map(lambda s: "#" + s)

def _value(depth):
    if depth <= 0:
        return st.one_of(
            _string(), _integer(), _float(), _special_float(), _bool(), _date_time()
        )
    arr = _array(depth - 1)
    inline = _inline_table(depth - 1)
    return st.one_of(
        _string(), _integer(), _float(), _special_float(), _bool(), _date_time(),
        arr, inline,
    )

def _array(depth):
    elem = _value(depth)
    def build(t):
        items, trailing, ws = t
        if not items:
            return "[" + ws + "]"
        s = "[" + ws + (", ".join(items))
        if trailing:
            s += ","
        s += ws + "]"
        return s
    return st.tuples(
        st.lists(elem, max_size=4),
        st.booleans(),
        st.sampled_from(["", " ", "\n", "\n  "]),
    ).map(build)

def _inline_table(depth):
    kv = st.tuples(_key(), _value(depth)).map(lambda t: t[0] + " = " + t[1])
    def build(t):
        items, trailing = t
        if not items:
            return "{}"
        s = "{" + ", ".join(items)
        if trailing:
            s += ","
        s += "}"
        return s
    return st.tuples(st.lists(kv, max_size=4), st.booleans()).map(build)

def _top_value():
    return _value(3)

def _key_value():
    return st.tuples(_key(), _top_value(), st.one_of(st.just(""), _comment())).map(
        lambda t: t[0] + " = " + t[1] + t[2]
    )

def _table():
    return st.tuples(_key(), st.one_of(st.just(""), _comment())).map(
        lambda t: "[" + t[0] + "]" + t[1]
    )

def _array_table():
    return st.tuples(_key(), st.one_of(st.just(""), _comment())).map(
        lambda t: "[[" + t[0] + "]]" + t[1]
    )

def _line():
    return st.one_of(_key_value(), _table(), _array_table(), _comment(), st.just(""))

def _document():
    nl = st.sampled_from(["\n", "\r\n"])
    def build(t):
        lines, nls, trailing = t
        out = []
        for i, ln in enumerate(lines):
            out.append(ln)
            if i < len(lines) - 1:
                out.append(nls[i % len(nls)])
        s = "".join(out)
        if trailing:
            s += "\n"
        return s
    return st.tuples(
        st.lists(_line(), min_size=0, max_size=6),
        st.lists(nl, min_size=1, max_size=2),
        st.booleans(),
    ).map(build)

def _malformed():
    good = _key_value()
    variants = st.sampled_from([
        lambda s: s.replace("=", "", 1),
        lambda s: s.replace("=", "==", 1),
        lambda s: s + " =",
        lambda s: "[" + s,
        lambda s: s + "]",
        lambda s: s.replace("=", "= \"", 1),
        lambda s: s + " stray",
        lambda s: "{" + s,
        lambda s: s + "}",
        lambda s: s.replace("=", "=\n", 1),
    ])
    return st.tuples(good, variants).map(lambda t: t[1](t[0]))

def _deep_array():
    depth = st.integers(min_value=1500, max_value=2048)
    def build(n):
        return "[" * n + "1" + "]" * n
    return depth.map(build)

def _deep_inline():
    depth = st.integers(min_value=100, max_value=500)
    def build(n):
        return "a = " + "{b = " * n + "1" + "}" * n
    return depth.map(build)

def _structured_document():
    def build(parts):
        return "\n".join(parts)
    part = st.one_of(
        _comment(),
        st.just(""),
        _table(),
        _array_table(),
        _key_value(),
    )
    return st.lists(part, min_size=1, max_size=8).map(build)

def _table_with_body():
    def build(t):
        header, body = t
        if not body:
            return header
        return header + "\n" + "\n".join(body)
    body = st.lists(
        st.one_of(_key_value(), _comment(), st.just("")),
        min_size=0, max_size=5,
    )
    header = st.one_of(_table(), _array_table())
    return st.tuples(header, body).map(build)

def _realistic_document():
    def build(t):
        root_kv, tables = t
        parts = list(root_kv)
        for tb in tables:
            parts.append(tb)
        return "\n".join(parts)
    root_kv = st.lists(
        st.one_of(_key_value(), _comment(), st.just("")),
        min_size=0, max_size=4,
    )
    tables = st.lists(_table_with_body(), min_size=0, max_size=4)
    return st.tuples(root_kv, tables).map(build)

strategy = st.one_of(
    _document(),
    _structured_document(),
    _malformed(),
    _deep_array(),
    _deep_inline(),
    _top_value(),
    _table_with_body(),
    _realistic_document(),
)
```