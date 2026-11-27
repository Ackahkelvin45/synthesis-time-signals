```python
from hypothesis import strategies as st
import json

# ---------- basic character/atom strategies ----------

def _no_nul(s):
    return s.replace("\x00", "")

# Characters allowed in a basic string (avoid raw NUL, unescaped quote/backslash/newline)
_basic_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E, blacklist_characters='"\\'),
    st.characters(min_codepoint=0x01, max_codepoint=0x1F),  # raw control bytes (parser accepts)
    st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF, blacklist_categories=("Cs",)),
)

# Escape sequences for basic strings
_hex4 = st.integers(min_value=0, max_value=0xFFFF).map(lambda n: "%04X" % n)
_hex8 = st.integers(min_value=0, max_value=0x10FFFF).map(lambda n: "%08X" % n)

_escape = st.one_of(
    st.sampled_from(['\\"', '\\\\', '\\b', '\\f', '\\n', '\\r', '\\t', '\\/']),
    _hex4.map(lambda h: "\\u" + h),
    _hex8.map(lambda h: "\\U" + h),
    st.just("\\u0000"),  # escaped NUL is fine
)

_basic_body_char = st.one_of(_basic_char, _escape)

def _basic_string():
    return st.lists(_basic_body_char, max_size=12).map(lambda cs: '"' + "".join(cs) + '"')

def _literal_string():
    body = st.lists(
        st.characters(min_codepoint=0x01, max_codepoint=0x10FFFF,
                      blacklist_characters="'\n",
                      blacklist_categories=("Cs",)),
        max_size=12,
    ).map(lambda cs: "'" + "".join(cs) + "'")
    return body

def _ml_basic_string():
    # content excludes triple quote and backslash handling; allow newlines
    body = st.lists(
        st.one_of(
            st.characters(min_codepoint=0x01, max_codepoint=0x10FFFF,
                          blacklist_characters='"\\', blacklist_categories=("Cs",)),
            st.sampled_from(['\n', '\r\n', '\t']),
            _escape,
        ),
        max_size=10,
    ).map(lambda cs: '"""' + "".join(cs) + '"""')
    return body

def _ml_literal_string():
    body = st.lists(
        st.one_of(
            st.characters(min_codepoint=0x01, max_codepoint=0x10FFFF,
                          blacklist_characters="'", blacklist_categories=("Cs",)),
            st.sampled_from(['\n', '\r\n', '\t']),
        ),
        max_size=10,
    ).map(lambda cs: "'''" + "".join(cs) + "'''")
    return body

def _any_string():
    return st.one_of(_basic_string(), _literal_string(),
                     _ml_basic_string(), _ml_literal_string())

# ---------- numbers ----------

_digits = st.text("0123456789", min_size=1, max_size=6)

def _underscored(digits, max_len=6):
    # produce e.g. 1_000 style
    return st.lists(digits, min_size=1, max_size=max_len).map(lambda ds: "_".join(ds))

_dec_int = st.one_of(
    st.sampled_from(['0', '+0', '-0', '007', '00', '0_0']),
    st.integers(min_value=-10**18, max_value=10**18).map(str),
    st.tuples(st.sampled_from(['', '+', '-']),
              st.lists(st.sampled_from('0123456789'), min_size=1, max_size=8)
              .map(lambda ds: "_".join(ds) if len(ds) > 1 else ds[0]))
    .map(lambda t: t[0] + t[1]),
    st.integers(min_value=0, max_value=2**128).map(str),
)

_hex_int = st.tuples(
    st.lists(st.sampled_from("0123456789abcdefABCDEF"), min_size=1, max_size=8)
    .map(lambda ds: "_".join(ds) if len(ds) > 1 else ds[0]),
).map(lambda t: "0x" + t[0])

_oct_int = st.lists(st.sampled_from("01234567"), min_size=1, max_size=8).map(
    lambda ds: "0o" + ("_".join(ds) if len(ds) > 1 else ds[0]))

_bin_int = st.lists(st.sampled_from("01"), min_size=1, max_size=8).map(
    lambda ds: "0b" + ("_".join(ds) if len(ds) > 1 else ds[0]))

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_float = st.one_of(
    st.sampled_from(['1.', '.5', '0.0', '1e309', '-1e309', '1E10', '+1.5e-10',
                     '3.14', '1_0.0_1', '1.5_0e1_0', '007.1', '0e0',
                     # explicit FLOAT / INF / NAN coverage
                     '1.0', '-1.0', '+1.0', '1e0', '1E0', '1e+0', '1e-0',
                     '0.1', '-0.1', '1.5', '-1.5', '+1.5',
                     '6.626e-34', '-6.626e-34', '1.0e10', '1.0E10',
                     '0.000001', '1000000.0', '3.141592653589793',
                     '1_000.0', '1_000.0_1', '1_0.0_1e1_0']),
    st.tuples(
        st.sampled_from(['', '+', '-']),
        st.integers(min_value=0, max_value=10**6).map(str),
        st.sampled_from(['.', '']),
        st.integers(min_value=0, max_value=10**6).map(str),
        st.one_of(st.just(''), st.tuples(
            st.sampled_from(['e', 'E']),
            st.sampled_from(['', '+', '-']),
            st.integers(min_value=0, max_value=400).map(str),
        ).map(lambda t: "".join(t))),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
    # Always-valid bare float forms (guarantee FLOAT production coverage)
    st.tuples(
        st.integers(min_value=0, max_value=999),
        st.integers(min_value=0, max_value=999),
    ).map(lambda t: str(t[0]) + "." + str(t[1])),
    st.tuples(
        st.integers(min_value=1, max_value=999),
        st.sampled_from(['e', 'E']),
        st.sampled_from(['', '+', '-']),
        st.integers(min_value=0, max_value=99),
    ).map(lambda t: str(t[0]) + ".0" + t[1] + t[2] + str(t[3])),
    st.sampled_from(['inf', '+inf', '-inf', 'nan', '+nan', '-nan']),
)

# ---------- date-time ----------

def _pad(n, w=2):
    return str(n).zfill(w)

_date = st.tuples(
    st.integers(min_value=0, max_value=9999),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
).map(lambda t: _pad(t[0], 4) + "-" + _pad(t[1]) + "-" + _pad(t[2]))

_time = st.tuples(
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
    st.one_of(st.just(''), st.integers(min_value=0, max_value=999999).map(lambda n: "." + str(n))),
).map(lambda t: _pad(t[0]) + ":" + _pad(t[1]) + ":" + _pad(t[2]) + t[3])

_offset = st.one_of(
    st.just('Z'),
    st.just('z'),
    st.tuples(st.sampled_from(['+', '-']),
              st.integers(min_value=0, max_value=99).map(_pad),
              st.integers(min_value=0, max_value=99).map(_pad))
    .map(lambda t: t[0] + t[1] + ":" + t[2]),
)

_delim = st.sampled_from(['T', 't', ' '])

_local_date = _date
_local_time = _time
_local_date_time = st.tuples(_date, _delim, _time).map(lambda t: t[0] + t[1] + t[2])
_offset_date_time = st.tuples(_date, _delim, _time, _offset).map(
    lambda t: t[0] + t[1] + t[2] + t[3])

_date_time = st.one_of(_local_date, _local_time, _local_date_time, _offset_date_time)

_bool = st.sampled_from(['true', 'false'])

# ---------- keys ----------

_unquoted_key = st.text("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_",
                        min_size=1, max_size=10)

_quoted_key = st.one_of(_basic_string(), _literal_string())

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda ks: ".".join(ks))

_key = st.one_of(_simple_key, _dotted_key)

# ---------- recursive values ----------

def _value(depth):
    if depth <= 0:
        return st.one_of(_any_string(), _integer, _float, _bool, _date_time)
    return st.one_of(
        _any_string(), _integer, _float, _bool, _date_time,
        _array(depth - 1),
        _inline_table(depth - 1),
    )

def _array(depth):
    inner = _value(depth)
    return st.one_of(
        st.just('[]'),
        st.lists(inner, min_size=1, max_size=4).map(lambda vs: "[" + ", ".join(vs) + "]"),
        st.lists(inner, min_size=1, max_size=4).map(lambda vs: "[" + ", ".join(vs) + ",]"),
        # multiline array with comments
        st.lists(inner, min_size=1, max_size=3).map(
            lambda vs: "[\n  " + ",\n  ".join(vs) + ",\n]"),
        st.lists(inner, min_size=1, max_size=3).map(
            lambda vs: "[\n  # c\n  " + ",\n  ".join(vs) + " # t\n]"),
    )

def _inline_table(depth):
    kv = st.tuples(_key, _value(depth)).map(lambda t: t[0] + " = " + t[1])
    return st.one_of(
        st.just('{}'),
        st.lists(kv, min_size=1, max_size=3).map(lambda xs: "{" + ", ".join(xs) + "}"),
        st.lists(kv, min_size=1, max_size=3).map(lambda xs: "{" + ", ".join(xs) + ",}"),
    )

_value_top = _value(3)

# ---------- malformed variants ----------

def _malformed():
    good = _value_top
    return st.one_of(
        # unterminated string
        st.lists(_basic_body_char, max_size=6).map(lambda cs: '"' + "".join(cs)),
        st.lists(_basic_body_char, max_size=6).map(lambda cs: '"' + "".join(cs) + "'"),
        # missing/doubled delimiters
        _array(1).map(lambda s: s[:-1]),
        _array(1).map(lambda s: s + "]"),
        _inline_table(1).map(lambda s: s[:-1]),
        _inline_table(1).map(lambda s: s + "}"),
        # bad escape
        st.just('"a\\q"'),
        st.just('"\\u12"'),
        # stray token / value on next line
        st.just('a =\n1'),
        st.just('a = '),
        st.just('= 1'),
        st.just('a 1'),
        st.just('a = [1 2]'),
        st.just('a = {b = 1 c = 2}'),
        st.just('a = 1 b = 2'),
        st.just('a = [1, 2'),
        st.just('[t'),
        st.just('[[t]'),
        # non-ASCII bare key
        st.just('\u00e9 = 1'),
        st.just('k\u00e9y = 1'),
        # newline inside inline table
        st.just('a = {b = 1,\nc = 2}'),
        # duplicate key
        st.just('a = 1\na = 2'),
        st.just('[t]\na = 1\n[t]\nb = 2'),
        # invalid escape in multiline
        st.just('a = """x\\qy"""'),
    )

# ---------- comments ----------

_comment = st.lists(
    st.characters(min_codepoint=0x01, max_codepoint=0x10FFFF,
                  blacklist_characters='\n', blacklist_categories=("Cs",)),
    max_size=10,
).map(lambda cs: "#" + "".join(cs))

# ---------- key/value lines & tables ----------

_kv_line = st.tuples(_key, _value_top, st.one_of(st.just(''), _comment)).map(
    lambda t: t[0] + " = " + t[1] + ((" " + t[2]) if t[2] else ""))

_standard_table = st.tuples(st.just('['), _key, st.just(']')).map(
    lambda t: t[0] + t[1] + t[2])

_array_table = st.tuples(st.just('[['), _key, st.just(']]')).map(
    lambda t: t[0] + t[1] + t[2])

# ---------- document assembly ----------

def _line():
    return st.one_of(
        _kv_line,
        _standard_table,
        _array_table,
        _comment,
        st.just(''),
        _malformed(),
    )

def _document():
    return st.one_of(
        st.just(''),
        _comment,
        st.lists(_line(), min_size=1, max_size=6).map(lambda ls: "\n".join(ls)),
        st.lists(_line(), min_size=1, max_size=6).map(lambda ls: "\r\n".join(ls)),
        st.lists(_line(), min_size=1, max_size=6).map(lambda ls: "\n".join(ls) + "\n"),
        st.lists(_line(), min_size=1, max_size=6).map(lambda ls: "\n".join(ls) + "\r\n"),
        # tab-indented
        st.lists(_line(), min_size=1, max_size=4).map(lambda ls: "\n".join("\t" + l for l in ls)),
    )

# ---------- deep nesting band (1500-2048) ----------

def _deep_nesting():
    d = st.integers(min_value=1500, max_value=2048)
    return st.tuples(d, st.sampled_from(['array', 'inline'])).map(
        lambda t: (
            "a = " + "[" * t[0] + "]" * t[0] if t[1] == 'array'
            else "a = " + "{b = " * t[0] + "1" + "}" * t[0]
        )
    )

# ---------- empty containers / extremes ----------

_extremes = st.one_of(
    st.just('a = []'),
    st.just('a = {}'),
    st.just('[t]'),
    st.just('[[a]]'),
    st.just('"" = 1'),
    st.just("'' = 1"),
    st.just('a = 1979-02-30'),
    st.just('a = 1979-05-27 07:32:00Z'),
    st.just('a = 1979-05-27T07:32:00.999999+23:59'),
    st.just('a = 07:32:00'),
    st.just('a = 1e309'),
    st.just('a = 0xFFFFFFFFFFFFFFFFFFFF'),
    st.just('a = 999999999999999999999999999999999999999'),
    st.just('a = ' + 'k' * 10000 + ' = 1'),
    st.just('a = "x\x01y"'),
    st.just('# \x02 control in comment'),
    st.just('a = {b = 1,}'),
    st.just('[t]\n[t.sub]\n[t]'),
    st.just('[t.sub]\n[t]'),
    st.just('a = [1, "two", 3.0, true, 1979-05-27, [1], {x = 1}]'),
)

# ---------- targeted valid productions (close gaps) ----------

_targeted_valid = st.one_of(
    # ML_BASIC_STRING / ML_LITERAL_STRING as values
    _ml_basic_string().map(lambda s: 'a = ' + s),
    _ml_literal_string().map(lambda s: 'a = ' + s),
    # INF / NAN
    st.sampled_from([
        'a = inf', 'a = +inf', 'a = -inf',
        'a = nan', 'a = +nan', 'a = -nan',
    ]),
    # BOOLEAN (gap: not accepted yet) -- targeted
    st.sampled_from([
        'a = true', 'a = false',
        'a = true\nb = false',
        'a = true # c',
        'a = false\nb = true',
        'a = [true, false]',
        'a = {b = true}',
        'a = {b = false, c = true}',
        'a = true\n[t]\nb = false',
        '[t]\na = true',
        '[t]\na = false',
        'a = true\n\nb = false',
        'a = true\r\nb = false',
    ]),
    _bool.map(lambda b: 'a = ' + b),
    _bool.map(lambda b: 'a = ' + b + '\nb = ' + b),
    # FLOAT targeted
    st.sampled_from([
        'a = 1.0', 'a = -1.0', 'a = +1.0', 'a = 0.0', 'a = -0.0', 'a = +0.0',
        'a = 1e0', 'a = 1E0', 'a = 1e+0', 'a = 1e-0', 'a = 1.0e0',
        'a = 3.14', 'a = -3.14', 'a = +3.14', 'a = 0.5', 'a = .5', 'a = 1.',
        'a = 6.626e-34', 'a = 1.0e10', 'a = 1.0E10', 'a = 1.0e+10', 'a = 1.0e-10',
        'a = 1_000.0', 'a = 1_000.0_1', 'a = 1_0.0_1e1_0',
        'a = 1000000.0', 'a = 0.000001',
        'a = [1.0, 2.0, 3.0]',
        'a = {b = 1.0}',
        'a = 1.0 # c',
        '[t]\na = 1.0',
        'a = 1.0\nb = 2.0',
    ]),
    st.tuples(
        st.integers(min_value=0, max_value=999),
        st.integers(min_value=0, max_value=999),
    ).map(lambda t: 'a = ' + str(t[0]) + "." + str(t[1])),
    st.tuples(
        st.integers(min_value=1, max_value=999),
        st.sampled_from(['e', 'E']),
        st.sampled_from(['', '+', '-']),
        st.integers(min_value=0, max_value=99),
    ).map(lambda t: 'a = ' + str(t[0]) + ".0" + t[1] + t[2] + str(t[3])),
    # OCT_INT / BIN_INT
    _oct_int.map(lambda s: 'a = ' + s),
    _bin_int.map(lambda s: 'a = ' + s),
    # LOCAL_TIME
    _local_time.map(lambda s: 'a = ' + s),
    # LOCAL_DATE_TIME (gap: not accepted yet) -- many variants
    _local_date_time.map(lambda s: 'a = ' + s),
    _local_date_time.map(lambda s: 'a = ' + s + 'Z'),
    st.just('a = 1979-05-27T07:32:00'),
    st.just('a = 1979-05-27 07:32:00'),
    st.just('a = 1979-05-27t07:32:00'),
    st.just('a = 1979-05-27T00:00:00.0'),
    st.just('a = 0000-01-01T00:00:00'),
    st.just('a = 1979-05-27T07:32:00.999999'),
    # valid inline table with trailing comma
    st.just('a = {b = 1,}'),
    st.just('a = {b = 1, c = 2,}'),
    # valid trailing-comma array
    st.just('a = [1,]'),
    st.just('a = [1, 2,]'),
    # ml strings with escapes
    st.just('a = """x\\ny"""'),
    st.just("a = '''x\ny'''"),
    # dotted keys (gap) -- targeted
    _dotted_key.map(lambda k: k + ' = 1'),
    _dotted_key.map(lambda k: k + ' = "v"'),
    _dotted_key.map(lambda k: k + '.x = 1'),
    _dotted_key.map(lambda k: k + '.x.y = [1, 2]'),
    st.just('a.b = 1'),
    st.just('a.b.c = 1'),
    st.just('a.b.c.d = "x"'),
    st.just('a . b = 1'),
    st.just('a.b . c = 1'),
    st.just('"a".b = 1'),
    st.just("'a'.b = 1"),
    st.just('a."b" = 1'),
    st.just('a.b = {c = 1}'),
    st.just('a.b = [1, 2]'),
    # array tables (gap) -- targeted
    st.just('[[a]]'),
    st.just('[[a]]\nb = 1'),
    st.just('[[a]]\n[[a]]'),
    st.just('[[a]]\n[[a]]\n[[a]]'),
    st.just('[[a.b]]'),
    st.just('[[a.b.c]]'),
    st.just('[[a]]\n[a.sub]'),
    st.just('[[a]]\n[[a.b]]'),
    st.just('[[a]]\n[[a.b]]\n[[a.b]]'),
    st.just('[[a]]\n[a]\nb = 1'),
    st.just('[[ a ]]'),
    st.just('[[ "a" ]]'),
    st.just("[[ 'a' ]]"),
    st.just('[[a . b]]'),
    _array_table.map(lambda s: s + '\nx = 1'),
    _array_table.map(lambda s: s + '\n' + s),
    st.tuples(_array_table, _array_table).map(lambda t: t[0] + "\n" + t[1]),
    st.tuples(_array_table, _standard_table).map(lambda t: t[0] + "\n" + t[1]),
)

# ---------- final strategy ----------

strategy = st.one_of(
    _document(),
    _extremes,
    _targeted_valid,
    _deep_nesting(),
    _kv_line,
    _value_top,
    _malformed(),
).map(_no_nul)
```