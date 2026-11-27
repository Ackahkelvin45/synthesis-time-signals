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
                     '3.14', '1_0.0_1', '1.5_0e1_0', '007.1', '0e0']),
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

# ---------- final strategy ----------

# A small set of token-level fragments to compose documents that mix
# well-formed and adversarial pieces (better structural fuzzing).
_frag = st.one_of(
    _kv_line,
    _standard_table,
    _array_table,
    _comment,
    st.just(''),
    _malformed(),
    _value_top,
)

def _mixed_doc():
    return st.lists(
        st.one_of(
            _frag,
            # comment attached to a line
            st.tuples(_kv_line, _comment).map(lambda t: t[0] + " " + t[1]),
            # trailing whitespace variants
            _kv_line.map(lambda s: s + "   "),
            _standard_table.map(lambda s: s + "  "),
        ),
        min_size=1, max_size=8,
    ).map(lambda ls: "\n".join(ls))

# boundary / edge-case number and datetime forms worth hitting explicitly
_edge_tokens = st.sampled_from([
    'a = 0x7FFFFFFFFFFFFFFF',
    'a = -0x1',
    'a = 0b0',
    'a = 0o0',
    'a = 1_2_3',
    'a = 1__2',
    'a = _1',
    'a = 1_',
    'a = .5',
    'a = +.5',
    'a = 5.',
    'a = 1e',
    'a = 1e+',
    'a = 1.e1',
    'a = 1979-05-27T07:32:00.',
    'a = 1979-05-27T07:32:00+',
    'a = 1979-05-27T07:32',
    'a = 24:00:00',
    'a = 1979-13-01',
    'a = 0000-00-00',
])

# ---------- structural table/array-table documents ----------
# Builds documents that exercise table semantics: nested standard tables,
# array-of-tables, mixed dotted keys, and interleaved kv lines. This targets
# the parser's table-stack / redefinition logic rather than just token shapes.
def _table_doc():
    name = st.lists(_unquoted_key, min_size=1, max_size=3).map(lambda ks: ".".join(ks))
    sub = st.tuples(name, name).map(lambda t: "[" + t[0] + "." + t[1] + "]")
    arr = st.tuples(name, name).map(lambda t: "[[" + t[0] + "." + t[1] + "]]")
    kv = st.tuples(_unquoted_key, _value_top).map(lambda t: t[0] + " = " + t[1])
    section = st.lists(
        st.one_of(kv, sub, arr, _comment, st.just('')),
        min_size=1, max_size=5,
    ).map(lambda ls: "\n".join(ls))
    return st.lists(section, min_size=1, max_size=4).map(lambda ss: "\n".join(ss))

# ---------- prefix-truncation fuzzing ----------
# Take a well-formed document and cut it at an arbitrary point to produce
# "almost valid" inputs that stress EOF handling in the lexer/parser.
def _truncated():
    doc = st.one_of(_document(), _mixed_doc(), _table_doc())
    return st.tuples(doc, st.floats(min_value=0.0, max_value=1.0)).map(
        lambda t: t[0][:int(len(t[0]) * t[1])])

# ---------- byte-level splice ----------
# Concatenate two fragments without separators to produce glued tokens
# (e.g. "a = 1b = 2") that exercise token-boundary logic.
def _splice():
    return st.tuples(_frag, _frag).map(lambda t: t[0] + t[1])

# ---------- improved combined fuzzing ----------
# Stronger fuzzer: combine truncation with splicing, mutate valid docs by
# injecting/duplicating/deleting a random character, and mix fragment
# shuffles. This exercises recovery, EOF handling, and token-boundary logic
# more aggressively than any single technique alone.

def _mutated_doc():
    base = st.one_of(_document(), _mixed_doc(), _table_doc())
    def _mutate(s):
        if not s:
            return s
        ops = []
        i = (len(s) * 7) % len(s)
        # inject a quote/bracket/backslash at an arbitrary position
        ops.append(s[:i] + '"' + s[i:])
        ops.append(s[:i] + ']' + s[i:])
        ops.append(s[:i] + '\\' + s[i:])
        # duplicate a slice
        j = (i + 1) % len(s)
        ops.append(s[:j] + s[i:j + 3] + s[j:])
        # delete a slice
        ops.append(s[:i] + s[i + 2:])
        return ops[hash(s) % len(ops)]
    return base.map(_mutate)

def _truncated_splice():
    a = st.one_of(_document(), _mixed_doc(), _table_doc())
    b = st.one_of(_frag, _value_top, _kv_line)
    return st.tuples(a, b, st.floats(min_value=0.0, max_value=1.0)).map(
        lambda t: t[0][:int(len(t[0]) * t[2])] + t[1])

def _shuffled_frags():
    return st.lists(_frag, min_size=2, max_size=6).map(
        lambda ls: "\n".join(reversed(ls)))

strategy = st.one_of(
    _document(),
    _extremes,
    _deep_nesting(),
    _kv_line,
    _value_top,
    _malformed(),
    _mixed_doc(),
    _edge_tokens,
    _table_doc(),
    _truncated(),
    _splice(),
    _mutated_doc(),
    _truncated_splice(),
    _shuffled_frags(),
).map(_no_nul)
```