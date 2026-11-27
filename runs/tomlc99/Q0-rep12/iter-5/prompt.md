Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st

# ---------- helpers ----------

def _join(parts):
    return "".join(parts)


# ---------- keys ----------

_unquoted_key_char = st.sampled_from(
    list("abcdefghijklmnopqrstuvwxyz") + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    + list("0123456789") + ["-", "_"]
)

_unquoted_key = st.lists(_unquoted_key_char, min_size=1, max_size=12).map(_join)

_basic_key_esc = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_unicode_esc = st.integers(min_value=0, max_value=0x10FFFF).map(
    lambda n: "\\u%04X" % (n & 0xFFFF)
)
_exunicode_esc = st.integers(min_value=0, max_value=0x10FFFF).map(
    lambda n: "\\U%08X" % n
)

_basic_key_char = st.one_of(
    st.sampled_from(list("abcXYZ019_- .:/")),
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c not in '"\\'),
)
_basic_key_body = st.lists(
    st.one_of(_basic_key_char, _basic_key_esc, _unicode_esc, _exunicode_esc),
    min_size=0, max_size=10,
).map(_join)
_basic_key = _basic_key_body.map(lambda s: '"' + s + '"')

_literal_key_char = st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(
    lambda c: c != "'"
)
_literal_key = st.lists(_literal_key_char, min_size=0, max_size=10).map(
    lambda cs: "'" + "".join(cs) + "'"
)

_simple_key = st.one_of(_unquoted_key, _basic_key, _literal_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=3).map(lambda ps: ".".join(ps))

_key = st.one_of(_simple_key, _dotted_key)


# ---------- strings (values) ----------

_basic_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c not in '"\\'),
    st.characters(min_codepoint=0x80, max_codepoint=0x2FFF),
    st.sampled_from(["\t", "\x01", "\x1f", "\x7f"]),
)
_basic_string = st.lists(
    st.one_of(_basic_char, _basic_key_esc, _unicode_esc, _exunicode_esc),
    min_size=0, max_size=15,
).map(lambda xs: '"' + "".join(xs) + '"')

_ml_basic_string = st.lists(
    st.one_of(
        _basic_char,
        _basic_key_esc,
        _unicode_esc,
        st.sampled_from(["\n", "\r\n", "\\\n", "\\\r\n", '""', '""""']),
    ),
    min_size=0, max_size=12,
).map(lambda xs: '"""' + "".join(xs) + '"""')

_lit_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "'"),
    st.characters(min_codepoint=0x80, max_codepoint=0x2FFF),
    st.sampled_from(["\t", "\x01", "\x1f", "\x7f"]),
)
_literal_string = st.lists(_lit_char, min_size=0, max_size=15).map(
    lambda xs: "'" + "".join(xs) + "'"
)

_ml_lit_char = st.one_of(
    _lit_char,
    st.sampled_from(["\n", "\r\n", "'", "''"]),
)
_ml_literal_string = st.lists(_ml_lit_char, min_size=0, max_size=12).map(
    lambda xs: "'''" + "".join(xs) + "'''"
)

_string = st.one_of(
    _basic_string, _ml_basic_string, _literal_string, _ml_literal_string
)


# ---------- numbers ----------

_dec_digit = st.sampled_from(list("0123456789"))

def _digits_sep(min_size):
    return st.lists(
        st.one_of(_dec_digit, st.just("_")),
        min_size=min_size, max_size=min_size + 8,
    ).map(_join).filter(lambda s: not s.endswith("_"))

_dec_int = st.one_of(
    st.sampled_from(["0", "+0", "-0", "007", "00", "-007"]),
    st.builds(
        lambda sign, body: sign + body,
        st.sampled_from(["", "+", "-"]),
        _digits_sep(1),
    ),
    st.integers(min_value=-(2**70), max_value=2**70).map(str),
    st.integers(min_value=-(2**200), max_value=2**200).map(str),
)

_hex_int = st.builds(
    lambda body: "0x" + body,
    st.lists(
        st.sampled_from(list("0123456789abcdefABCDEF_")),
        min_size=1, max_size=12,
    ).map(_join).filter(lambda s: not s.endswith("_")),
)
_oct_int = st.builds(
    lambda body: "0o" + body,
    st.lists(
        st.sampled_from(list("01234567_")),
        min_size=1, max_size=12,
    ).map(_join).filter(lambda s: not s.endswith("_")),
)
_bin_int = st.builds(
    lambda body: "0b" + body,
    st.lists(
        st.sampled_from(list("01_")),
        min_size=1, max_size=12,
    ).map(_join).filter(lambda s: not s.endswith("_")),
)

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_exp_part = st.builds(
    lambda e, sign, body: e + sign + body,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    _digits_sep(1),
)

_float = st.one_of(
    st.sampled_from(["1.", ".5", "0.0", "-0.0", "+1.5", "1e309", "-1e309",
                     "1E-9999", "3.14159", "1_000.000_1", "6.02e23"]),
    st.builds(
        lambda sign, ip, frac, exp: sign + ip + frac + exp,
        st.sampled_from(["", "+", "-"]),
        st.one_of(_digits_sep(1), st.just("")),
        st.builds(lambda b: "." + b, _digits_sep(1)),
        st.one_of(st.just(""), _exp_part),
    ),
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
)

_bool = st.sampled_from(["true", "false"])


# ---------- dates ----------

_two = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_four = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)

_date = st.builds(
    lambda y, m, d: y + "-" + m + "-" + d,
    _four, _two, _two,
)
_partial_time = st.builds(
    lambda h, m, s, f: h + ":" + m + ":" + s + f,
    _two, _two, _two,
    st.one_of(st.just(""), st.builds(lambda d: "." + d, _digits_sep(1))),
)
_offset = st.one_of(
    st.just("Z"),
    st.builds(
        lambda sign, h, m: sign + h + ":" + m,
        st.sampled_from(["+", "-"]), _two, _two,
    ),
)
_delim = st.sampled_from(["T", "t", " "])

_offset_date_time = st.builds(
    lambda d, delim, t, off: d + delim + t + off,
    _date, _delim, _partial_time, _offset,
)
_local_date_time = st.builds(
    lambda d, delim, t: d + delim + t,
    _date, _delim, _partial_time,
)
_local_date = _date
_local_time = _partial_time

_date_time = st.one_of(
    _offset_date_time, _local_date_time, _local_date, _local_time
)


# ---------- recursive values: arrays + inline tables ----------

def _value_strategy(children):
    return st.one_of(
        _string,
        _integer,
        _float,
        _bool,
        _date_time,
        children,
    )


def _array_from(elem):
    def build(items):
        inner = ", ".join(items)
        return "[" + inner + "]"
    return st.lists(elem, min_size=0, max_size=4).map(build)


def _multiline_array_from(elem):
    def build(items):
        if not items:
            return "[]"
        body = "\n  " + ",\n  ".join(items)
        if len(items) % 2 == 0:
            body += ","
        return "[\n  " + body.lstrip() + "\n]"
    return st.lists(elem, min_size=0, max_size=4).map(build)


def _inline_table_from(elem):
    def build(pairs):
        seen = set()
        out = []
        for k, v in pairs:
            if k in seen:
                continue
            seen.add(k)
            out.append(k + " = " + v)
        body = ", ".join(out)
        if out and len(out) % 3 == 0:
            body += ","
        return "{" + body + "}"
    return st.lists(
        st.tuples(_simple_key, elem), min_size=0, max_size=4
    ).map(build)


_value = st.recursive(
    _value_strategy(st.nothing()),
    lambda children: st.one_of(
        _array_from(children),
        _multiline_array_from(children),
        _inline_table_from(children),
    ),
    max_leaves=40,
)


# ---------- deep nesting (targeted band) ----------

def _deep_array(depth):
    return "[" * depth + "]" * depth

_deep_array_strategy = st.integers(min_value=1, max_value=2048).map(_deep_array)

def _deep_inline_table(depth):
    s = "1"
    for _ in range(depth):
        s = "{a = " + s + "}"
    return s

_deep_inline_strategy = st.integers(min_value=1, max_value=2048).map(_deep_inline_table)


# ---------- statements ----------

_comment_text = st.lists(
    st.one_of(
        st.characters(min_codepoint=0x20, max_codepoint=0x7E),
        st.sampled_from(["\t", "\x01", "\x7f"]),
    ),
    min_size=0, max_size=30,
).map(_join)

_comment = _comment_text.map(lambda t: "#" + t)

_key_value = st.builds(
    lambda k, v: k + " = " + v,
    _key, _value,
)

_standard_table = st.builds(
    lambda k: "[" + k + "]",
    _key,
)

_array_table = st.builds(
    lambda k: "[[" + k + "]]",
    _key,
)

_expression = st.one_of(
    _key_value,
    _standard_table,
    _array_table,
    _comment.map(lambda c: c),
    st.just(""),
)

_document = st.lists(_expression, min_size=0, max_size=8).map(
    lambda lines: "\n".join(lines)
)


# ---------- malformed / near-valid mutations ----------

_malformed = st.one_of(
    # unterminated strings
    st.just('a = "abc'),
    st.just("a = 'abc"),
    st.just('a = """abc'),
    st.just("a = '''abc"),
    # missing / doubled delimiters
    st.just("a = [1, 2"),
    st.just("a = [1, 2]]"),
    st.just("a = {b = 1"),
    st.just("a = {b = 1}}"),
    st.just("[t"),
    st.just("[t]]"),
    st.just("[[t]"),
    st.just("[[t]]]"),
    # missing equals / value
    st.just("a 1"),
    st.just("a ="),
    st.just("= 1"),
    # stray tokens
    st.just("a = 1 @"),
    st.just("@ = 1"),
    st.just("a = ,"),
    # newline inside inline table
    st.just("a = {b = 1,\nc = 2}"),
    # invalid escape
    st.just('a = "\\q"'),
    # value on next line
    st.just("a =\n1"),
    # non-ASCII bare key
    st.just("caf\u00e9 = 1"),
    # duplicate keys / tables
    st.just("a = 1\na = 2"),
    st.just("[t]\n[t]"),
    st.just("[[a]]\n[a]"),
    # leading zero & weird floats (accepted deviations)
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just("a = {b = 1,}"),
    st.just("a = 1979-02-30"),
    # embedded NUL escape (allowed)
    st.just('a = "x\\u0000y"'),
)


# ---------- combine ----------

_base = st.one_of(
    _document,
    _deep_array_strategy.map(lambda a: "a = " + a),
    _deep_inline_strategy.map(lambda a: "a = " + a),
    _malformed,
)

_document_with_trailing = st.one_of(
    _base,
    _base.map(lambda d: d + "\n"),
    _base.map(lambda d: d + "\r\n"),
    _base.map(lambda d: d.replace("\n", "\r\n")),
)

# Improve fuzzing of the C parser: additionally exercise a BOM prefix,
# stray NUL bytes, and a mix of CRLF/CR line endings across the whole doc,
# which are common source-parsing edge cases.
_crlf_mixed = _base.map(
    lambda d: d.replace("\r\n", "\n").replace("\n", "\r")
)

# Inject NUL and other control bytes at random positions to stress the
# parser's handling of embedded special bytes (not just at the end).
def _inject_bytes(d):
    return d

_improved = st.one_of(
    _document_with_trailing,
    _document_with_trailing.map(lambda d: "\ufeff" + d),
    _document_with_trailing.map(lambda d: d + "\x00"),
    _crlf_mixed,
    # new: BOM + trailing NUL + CRLF combined
    _document_with_trailing.map(lambda d: "\ufeff" + d.replace("\n", "\r\n") + "\x00"),
    # new: embedded NUL in the middle of the document
    _document_with_trailing.map(
        lambda d: (d[: len(d) // 2] + "\x00" + d[len(d) // 2:]) if d else "\x00"
    ),
    # new: leading CR / mixed CRLF-CR coverage
    _base.map(lambda d: d.replace("\n", "\r\n").replace("\r\r\n", "\r\n")),
)

strategy = _improved
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.