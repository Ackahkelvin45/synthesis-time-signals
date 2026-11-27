```python
from hypothesis import strategies as st
import json

# ---------- basic building blocks ----------

def _safe_text(alphabet):
    return st.text(alphabet=alphabet, min_size=0, max_size=12)

_ascii_printable = [chr(c) for c in range(0x20, 0x7f)]

# Characters allowed raw inside single-line strings (no quote/backslash/newline).
_basic_inner = [c for c in _ascii_printable if c not in '"\\']
_literal_inner = [c for c in _ascii_printable if c != "'"]

# Non-ASCII text (valid unicode, no NUL).
_non_ascii = st.characters(min_codepoint=0x80, max_codepoint=0x2fff,
                           blacklist_categories=("Cs",))

# Control bytes allowed raw by the parser (excluding NUL).
_ctrl = [chr(c) for c in range(0x01, 0x20) if c != 0x00]

# ---------- escapes ----------

_esc_simple = st.sampled_from(['\\"', '\\\\', '\\b', '\\f', '\\n', '\\r', '\\t', '\\/'])

def _hex_escape():
    return st.integers(min_value=0, max_value=0xFFFF).map(
        lambda n: "\\u%04X" % n)

def _ex_hex_escape():
    return st.integers(min_value=0, max_value=0x10FFFF).map(
        lambda n: "\\U%08X" % n)

_esc_unicode = st.one_of(_hex_escape(), _ex_hex_escape())

_escape = st.one_of(_esc_simple, _esc_unicode)

# ---------- strings, four quoting forms ----------

def _basic_string():
    pieces = st.one_of(
        st.sampled_from(_basic_inner),
        _escape,
        _non_ascii,
        st.sampled_from(_ctrl),
    )
    body = st.lists(pieces, min_size=0, max_size=10).map("".join)
    return body.map(lambda s: '"' + s + '"')

def _literal_string():
    pieces = st.one_of(
        st.sampled_from(_literal_inner),
        _non_ascii,
        st.sampled_from(_ctrl),
    )
    body = st.lists(pieces, min_size=0, max_size=10).map("".join)
    return body.map(lambda s: "'" + s + "'")

def _ml_basic_string():
    # Inside multiline basic: no raw triple quote, escapes allowed, raw newlines ok.
    pieces = st.one_of(
        st.sampled_from([c for c in _basic_inner if c not in '"']),
        st.sampled_from(['"', '""']),
        _escape,
        _non_ascii,
        st.sampled_from(_ctrl),
        st.sampled_from(['\n', '\r\n', '\t']),
    )
    body = st.lists(pieces, min_size=0, max_size=8).map("".join)
    return body.map(lambda s: '"""' + s + '"""')

def _ml_literal_string():
    pieces = st.one_of(
        st.sampled_from([c for c in _literal_inner if c != "'"]),
        st.sampled_from(["'", "''"]),
        _non_ascii,
        st.sampled_from(_ctrl),
        st.sampled_from(['\n', '\r\n', '\t']),
    )
    body = st.lists(pieces, min_size=0, max_size=8).map("".join)
    return body.map(lambda s: "'''" + s + "'''")

_string = st.one_of(
    _basic_string(),
    _literal_string(),
    _ml_basic_string(),
    _ml_literal_string(),
)

# ---------- numbers ----------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=20)

def _dec_int():
    sign = st.sampled_from(["", "+", "-"])
    # include leading zeros (accepted by parser)
    body = st.one_of(
        _digits,
        st.lists(st.sampled_from("0123456789_"), min_size=1, max_size=20).map("".join),
        st.sampled_from(["007", "0", "00", "1_000", "1_2_3"]),
        st.integers(min_value=0, max_value=10**40).map(str),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])

def _hex_int():
    body = st.lists(st.sampled_from("0123456789abcdefABCDEF_"),
                    min_size=1, max_size=20).map("".join)
    return st.tuples(st.sampled_from(["0x", "0X"]), body).map(lambda t: t[0] + t[1])

def _oct_int():
    body = st.lists(st.sampled_from("01234567_"), min_size=1, max_size=20).map("".join)
    return st.tuples(st.sampled_from(["0o", "0O"]), body).map(lambda t: t[0] + t[1])

def _bin_int():
    body = st.lists(st.sampled_from("01_"), min_size=1, max_size=20).map("".join)
    return st.tuples(st.sampled_from(["0b", "0B"]), body).map(lambda t: t[0] + t[1])

_integer = st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _float():
    sign = st.sampled_from(["", "+", "-"])
    exp = st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.lists(st.sampled_from("0123456789_"), min_size=1, max_size=5).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])
    frac = st.tuples(
        st.sampled_from([".", ""]),
        st.lists(st.sampled_from("0123456789_"), min_size=0, max_size=10).map("".join),
    ).map(lambda t: t[0] + t[1])
    intpart = st.one_of(
        _digits,
        st.sampled_from(["", "0", "007", "1_000"]),
        st.integers(min_value=0, max_value=10**20).map(str),
    )
    body = st.tuples(intpart, frac, st.one_of(exp, st.just(""))).map(
        lambda t: t[0] + t[1] + t[2])
    # ensure at least a dot or exponent present
    body = body.filter(lambda s: "." in s or "e" in s or "E" in s)
    special = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan",
                               "1e309", "-1e309", "1.5e-300", "1.", ".5",
                               "0.0", "1_0.5_0e1_0"])
    return st.one_of(
        st.tuples(sign, body).map(lambda t: t[0] + t[1]),
        special,
    )

_floating = _float()

# ---------- booleans ----------

_bool = st.sampled_from(["true", "false"])

# ---------- date-times ----------

def _yyyy():
    return st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)

def _mm():
    return st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)

def _dd():
    return st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)

def _hh():
    return st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)

_date = st.tuples(_yyyy(), _mm(), _dd()).map(lambda t: t[0] + "-" + t[1] + "-" + t[2])
_partial_time = st.tuples(_hh(), _mm(), _hh()).map(
    lambda t: t[0] + ":" + t[1] + ":" + t[2])
_secfrac = st.tuples(st.just("."), st.lists(st.sampled_from("0123456789"),
                                            min_size=1, max_size=9).map("".join)).map(
    lambda t: t[0] + t[1])
_partial_time_frac = st.tuples(_partial_time, st.one_of(_secfrac, st.just(""))).map(
    lambda t: t[0] + t[1])
_offset = st.one_of(
    st.just("Z"),
    st.tuples(st.sampled_from(["+", "-"]), _hh(), st.just(":"), _mm()).map(
        lambda t: t[0] + t[1] + t[2] + t[3]),
)
_delim = st.sampled_from(["T", "t", " "])

_offset_dt = st.tuples(_date, _delim, _partial_time_frac, _offset).map(
    lambda t: t[0] + t[1] + t[2] + t[3])
_local_dt = st.tuples(_date, _delim, _partial_time_frac).map(
    lambda t: t[0] + t[1] + t[2])
_local_date = _date
_local_time = _partial_time_frac

_date_time = st.one_of(_offset_dt, _local_dt, _local_date, _local_time)

# ---------- keys ----------

_unquoted_char = st.sampled_from(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
_unquoted_key = st.lists(_unquoted_char, min_size=1, max_size=10).map("".join)

_quoted_key = st.one_of(_basic_string(), _literal_string())

_simple_key = st.one_of(_unquoted_key, _quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(".".join)

_key = st.one_of(_simple_key, _dotted_key)

# ---------- recursive values ----------

def _value_strategy():
    return st.deferred(lambda: _value)

_value = st.recursive(
    st.one_of(_string, _integer, _floating, _bool, _date_time),
    lambda children: st.one_of(
        _array_of(children),
        _inline_table_of(children),
    ),
    max_leaves=20,
)

def _array_of(children):
    # arrays may contain comments/newlines, trailing comma, mixed types
    sep = st.sampled_from([", ", ",", ",\n", ",\n# c\n", " , "])
    def build(vals):
        parts = []
        for i, v in enumerate(vals):
            if i:
                parts.append(sep.example() if False else ",\n")
            parts.append(v)
        return "[" + ",\n".join(vals) + "]"
    # simpler: join with comma, allow trailing comma sometimes
    def mk(vals):
        s = ", ".join(vals)
        trailing = ", " if vals and (len(vals) % 2 == 0) else ""
        return "[" + s + trailing + "]"
    return st.lists(children, min_size=0, max_size=5).map(mk)

def _inline_table_of(children):
    def mk(pairs):
        s = ", ".join(pairs)
        trailing = "," if pairs and (len(pairs) % 2 == 1) else ""
        return "{" + s + trailing + "}"
    kv = st.tuples(_key, st.just(" = "), children).map(
        lambda t: t[0] + t[1] + t[2])
    return st.lists(kv, min_size=0, max_size=4).map(mk)

# ---------- key/value and tables ----------

def _comment():
    body = st.one_of(
        st.sampled_from(_ascii_printable),
        st.sampled_from(_ctrl),
        _non_ascii,
    )
    return st.lists(body, min_size=0, max_size=10).map(lambda c: "#" + "".join(c))

_key_value = st.tuples(_key, st.just(" = "), _value).map(
    lambda t: t[0] + t[1] + t[2])

_standard_table = st.tuples(st.just("["), _key, st.just("]")).map(
    lambda t: t[0] + t[1] + t[2])

_array_table = st.tuples(st.just("[["), _key, st.just("]]")).map(
    lambda t: t[0] + t[1] + t[2])

_table = st.one_of(_standard_table, _array_table)

# ---------- malformed / near-valid inputs ----------

def _mutate(s):
    # one missing or doubled delimiter, stray token, unterminated string
    choices = st.sampled_from([
        "missing_close", "double_close", "stray", "unterminated",
        "bad_escape", "newline_value",
    ])
    def apply(kind):
        if kind == "missing_close":
            return s[:-1] if s else s
        if kind == "double_close":
            return s + (s[-1] if s else "]")
        if kind == "stray":
            return s + " @"
        if kind == "unterminated":
            return s + '"abc'
        if kind == "bad_escape":
            return s + ' "\\q"'
        if kind == "newline_value":
            return s + " =\n1"
        return s
    return choices.map(apply)

_malformed = st.one_of(
    _key_value.map(lambda s: s[:-1] if s else s),
    _key_value.map(lambda s: s + s[-1] if s else s),
    _key_value.map(lambda s: s + " @"),
    _key_value.map(lambda s: s + ' "unterminated'),
    _key_value.map(lambda s: s + ' "\\q"'),
    _standard_table.map(lambda s: s[:-1] if s else s),
    _standard_table.map(lambda s: s + "]"),
    _array_table.map(lambda s: s[:-2] if len(s) >= 2 else s),
    st.just("a = \n1"),
    st.just("a = 1\nb"),
    st.just("[t\nx = 1"),
    st.just("a = {b = 1\n}"),
    st.just("a = 1, b = 2"),
)

# ---------- line separator / whitespace ----------

_nl = st.sampled_from(["\n", "\r\n", "\n\n"])
_ws = st.sampled_from(["", " ", "\t", "  "])

def _line(item):
    return st.tuples(item, st.one_of(_comment(), st.just(""))).map(
        lambda t: t[0] + ((" " + t[1]) if t[1] else ""))

# ---------- document assembly ----------

def _document():
    line = st.one_of(
        _key_value,
        _table,
        _comment(),
        _malformed,
    )
    lines = st.lists(line, min_size=0, max_size=8)
    def join(ls):
        if not ls:
            return ""
        out = []
        for i, l in enumerate(ls):
            out.append(l)
        return "\n".join(out)
    trailing = st.sampled_from(["", "\n", "\r\n"])
    return st.tuples(lines, trailing).map(lambda t: join(t[0]) + t[1])

# ---------- deep nesting (arrays / inline tables) ----------

def _deep_nesting():
    depth = st.integers(min_value=1, max_value=2048)
    kind = st.sampled_from(["array", "inline", "mixed"])

    def build(t):
        d, k = t
        if k == "array":
            return "[" * d + "1" + "]" * d
        if k == "inline":
            return "{a=" * d + "1" + "}" * d
        # mixed
        left = d // 2
        right = d - left
        return "[" * left + "{a=" * right + "1" + "}" * right + "]" * left

    return st.tuples(depth, kind).map(build)

_deep_value = _deep_nesting().map(lambda s: "deep = " + s)

# ---------- top-level strategy ----------

strategy = st.one_of(
    _document(),
    _deep_value,
    _key_value,
    _table,
    _malformed,
    _value,
)
```