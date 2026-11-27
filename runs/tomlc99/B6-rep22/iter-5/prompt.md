Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st

# ---------- low-level character pools (no raw NUL anywhere) ----------
# safe printable ASCII for bare keys / structure
_bare_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
_bare = st.text(alphabet=_bare_chars, min_size=1, max_size=12)

# characters allowed inside basic strings (excludes " \ and newline; NUL excluded)
_basic_body_chars = st.characters(
    blacklist_characters='"\\\n\r\x00', blacklist_categories=("Cs",)
)
_literal_body_chars = st.characters(blacklist_characters="'\n\x00")

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
     "\\u0000", "\\u00e9", "\\uD7FF", "\\U0001F600", "\\uFFFF"]
)
_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)
_unicode_esc = st.one_of(
    _hex4.map(lambda h: "\\u" + h),
    _hex8.map(lambda h: "\\U" + h),
)

# ---------- strings ----------
_basic_char = st.one_of(
    _basic_body_chars.map(str),
    _escapes,
    _unicode_esc,
)
_basic_string = st.lists(_basic_char, max_size=8).map(lambda xs: '"' + "".join(xs) + '"')

_literal_string = (
    st.lists(_literal_body_chars.map(str), max_size=8)
    .map(lambda xs: "'" + "".join(xs) + "'")
)

_ml_basic_char = st.one_of(
    st.characters(blacklist_characters='"\\\x00', blacklist_categories=("Cs",)).map(str),
    _escapes,
    _unicode_esc,
    st.sampled_from(["\n", "\r\n", "\\\n"]),
)
_ml_basic_string = st.lists(_ml_basic_char, max_size=10).map(
    lambda xs: '"""' + "".join(xs) + '"""'
)

_ml_literal_string = (
    st.lists(
        st.characters(blacklist_characters="'\x00", blacklist_categories=("Cs",)).map(str),
        max_size=10,
    ).map(lambda xs: "'''" + "".join(xs) + "'''")
)

_string_value = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string
)

# ---------- numbers ----------
_dec_digits = st.text(alphabet="0123456789", min_size=1, max_size=20)
_dec_int = st.one_of(
    _dec_digits,
    st.builds(lambda s, d: s + d, st.sampled_from(["+", "-", ""]), _dec_digits),
    st.sampled_from(["0", "007", "1_000", "9" * 30, "-" + "9" * 40]),
)
_hex_int = st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=16).map(
    lambda h: "0x" + h
)
_oct_int = st.text(alphabet="01234567", min_size=1, max_size=16).map(lambda o: "0o" + o)
_bin_int = st.text(alphabet="01", min_size=1, max_size=16).map(lambda b: "0b" + b)
_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_float = st.one_of(
    st.builds(lambda i, e: i + e, _dec_int, st.sampled_from(
        ["e0", "e10", "E+5", "e-3", "e309", "e-309"])),
    st.builds(lambda i: i + ".", _dec_int),
    st.builds(lambda f: "." + f, _dec_digits),
    st.builds(lambda i, f, e: i + "." + f + e, _dec_int, _dec_digits,
              st.sampled_from(["", "e1", "E-2", "e+300"])),
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan",
                     "1.5", "-0.0", "3.14159", "1e309"]),
)

# ---------- booleans / dates ----------
_boolean = st.sampled_from(["true", "false"])

_year = st.text(alphabet="0123456789", min_size=4, max_size=4)
_month = st.sampled_from(["01", "02", "12", "13", "00"])
_day = st.sampled_from(["01", "28", "30", "31", "32", "00"])
_hour = st.sampled_from(["00", "07", "23", "24"])
_minute = st.sampled_from(["00", "32", "59", "60"])
_second = st.sampled_from(["00", "00", "59", "60"])
_secfrac = st.one_of(st.none(), _dec_digits.map(lambda d: "." + d))
_offset = st.sampled_from(["Z", "z", "+00:00", "-07:00", "+23:59"])
_delim = st.sampled_from(["T", "t", " "])

_full_date = st.builds(lambda y, m, d: y + "-" + m + "-" + d, _year, _month, _day)
_partial_time = st.builds(
    lambda h, mi, s, f: h + ":" + mi + ":" + s + (f or ""),
    _hour, _minute, _second, _secfrac,
)
_full_time = st.builds(lambda p, o: p + o, _partial_time, _offset)

_date_time = st.one_of(
    st.builds(lambda fd, dl, ft: fd + dl + ft, _full_date, _delim, _full_time),
    st.builds(lambda fd, dl, pt: fd + dl + pt, _full_date, _delim, _partial_time),
    _full_date,
    _partial_time,
)

# ---------- keys ----------
_unquoted_key = _bare
_quoted_key = st.one_of(_basic_string, _literal_string)
_simple_key = st.one_of(_unquoted_key, _quoted_key)
_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda ks: ".".join(ks))
_key = st.one_of(_simple_key, _dotted_key)

# ---------- recursive values: arrays and inline tables ----------
# depth band concentrated in 1500-2048 is impractical for every draw, so we
# allow a modest recursive depth plus occasional deep nesting via explicit
# builders. The recursive strategy covers structural variety.
_scalar = st.one_of(_string_value, _integer, _float, _boolean, _date_time)

_array_leaf = st.lists(_scalar, max_size=4).map(
    lambda xs: "[" + ", ".join(xs) + ("," if xs and len(xs) % 2 == 0 else "") + "]"
)

_inline_leaf = st.lists(
    st.builds(lambda k, v: k + " = " + v, _simple_key, _scalar),
    max_size=3,
).map(lambda kv: "{" + ", ".join(kv) + ("}" if not kv else "}"))


def _extend_array(children):
    inner = st.one_of(children, _scalar)
    return st.one_of(
        st.lists(inner, max_size=4).map(lambda xs: "[" + ", ".join(xs) + "]"),
        st.lists(inner, max_size=3).map(
            lambda xs: "[\n" + ",\n".join(xs) + ("," if xs else "") + "\n]"
        ),
        st.just("[]"),
    )


def _extend_inline(children):
    inner = st.one_of(children, _scalar)
    return st.one_of(
        st.lists(
            st.builds(lambda k, v: k + " = " + v, _simple_key, inner), max_size=3
        ).map(lambda kv: "{" + ", ".join(kv) + "}"),
        st.just("{}"),
    )


# single combined recursion for arrays + inline tables
_value = st.recursive(
    _scalar,
    lambda children: st.one_of(
        st.lists(st.one_of(children, _scalar), max_size=4).map(
            lambda xs: "[" + ", ".join(xs) + "]"
        ),
        st.lists(
            st.builds(lambda k, v: k + " = " + v, _simple_key,
                      st.one_of(children, _scalar)),
            max_size=3,
        ).map(lambda kv: "{" + ", ".join(kv) + "}"),
        st.just("[]"),
        st.just("{}"),
    ),
    max_leaves=20,
)

# ---------- deep nesting (concentrated in the 1500-2048 band) ----------
_deep_depth = st.integers(min_value=1500, max_value=2048)
_deep_array = st.builds(
    lambda n: "[" * n + "]" * n, _deep_depth
)
_deep_inline = st.builds(
    lambda n: "a = " + "{" * 0 + "{" + "b = {" * (n - 1) + "c = 1" + "}" * n,
    st.integers(min_value=1, max_value=64),
)

# ---------- structural pieces ----------
_comment = st.one_of(
    st.just(""),
    st.text(
        alphabet=st.characters(blacklist_characters="\n\x00"),
        max_size=20,
    ).map(lambda t: "#" + t),
)

_nl = st.sampled_from(["\n", "\r\n"])


def _kv_line(k, v, c):
    return k + " = " + v + c


_key_value = st.builds(_kv_line, _key, _value, _comment)

_standard_table = st.builds(
    lambda k, c: "[" + k + "]" + c, _key, _comment
)
_array_table = st.builds(
    lambda k, c: "[[" + k + "]]" + c, _key, _comment
)
_table = st.one_of(_standard_table, _array_table)

_expression = st.one_of(_key_value, _table, _comment)

_document = st.lists(_expression, max_size=8).map(lambda es: "\n".join(es))

# ---------- malformed / near-valid mutants ----------
def _mutate(s):
    # introduce a single structural defect
    choices = [
        lambda x: x.replace("=", "", 1) if "=" in x else x + "=",
        lambda x: x.replace("]", "", 1) if "]" in x else x + "]",
        lambda x: x.replace("[", "", 1) if "[" in x else "[" + x,
        lambda x: x.replace("}", "", 1) if "}" in x else x + "}",
        lambda x: x.replace("{", "", 1) if "{" in x else "{" + x,
        lambda x: x.replace('"', "", 1) if '"' in x else x + '"',
        lambda x: x.replace(",", ",,", 1) if "," in x else x + ",",
        lambda x: x + " stray",
        lambda x: x + "\n" + x,  # duplicate key/table
    ]
    return st.sampled_from(choices).map(lambda f: f(s))


_malformed = st.one_of(
    _key_value.flatmap(_mutate),
    _table.flatmap(_mutate),
    st.sampled_from([
        'a = "unterminated',
        "a = [1, 2,",
        "a = {b = 1",
        "[t\n",
        "[[a]\n",
        "a = \n",
        "a = 1\n",
        'k = "x\\q"',
        "ключ = 1",
        "a = {b = 1,\n c = 2}",
        "a = 1\na = 2",
        "[t]\n[t]\n",
    ]),
)

# ---------- assemble ----------
_valid = st.one_of(
    _document,
    st.just(""),
    st.just("\n"),
    _comment,
    _deep_array.map(lambda a: "a = " + a),
    _deep_inline,
    st.builds(lambda v: "k = " + v, _value),
)

# improve_strategy: broaden the fuzzer with additional near-valid and
# edge-case inputs that exercise parser paths not covered above.
_improved_extras = st.one_of(
    # CRLF and mixed line endings
    _document.map(lambda d: d.replace("\n", "\r\n")),
    # UTF-8 BOM prefix (common real-world input)
    _document.map(lambda d: "\ufeff" + d),
    # trailing newline variations
    _document.map(lambda d: d + "\n"),
    _document.map(lambda d: d + "\r\n"),
    # leading/trailing whitespace and blank lines
    _document.map(lambda d: "\n\n" + d + "\n\n"),
    # tab-indented structure
    _document.map(lambda d: "\t" + d.replace("\n", "\n\t")),
    # empty and whitespace-only documents
    st.sampled_from(["", " ", "\t", "\n", "\r\n", "\n\n\n", "  \n  \n"]),
    # bare top-level scalars (invalid but parser-relevant)
    st.sampled_from([
        "true", "false", "0", "-1", "1.5", "inf", "nan",
        '"x"', "'y'", "[]", "{}", "[1,2,3]", "{a=1}",
    ]),
    # comments-only documents
    st.builds(lambda c: c, _comment),
    # keys with unusual but valid characters
    st.builds(
        lambda k, v: k + " = " + v,
        st.sampled_from(['""', "''", 'a.b.c', 'a . b', '"a.b"', "1", "-", "_"]),
        _scalar,
    ),
    # tables with dotted keys and array-of-tables
    st.builds(
        lambda k: "[" + k + "]",
        st.sampled_from(["a.b", "a.b.c", '"x.y"', "a . b", "a.b.c.d"]),
    ),
    st.builds(
        lambda k: "[[" + k + "]]",
        st.sampled_from(["a.b", "a.b.c", '"x.y"', "a . b"]),
    ),
    # values with surrounding whitespace
    st.builds(lambda v: "  " + v + "  ", _value),
    # multiple key-values on one line (invalid but parser-relevant)
    st.builds(lambda a, b: a + " " + b, _key_value, _key_value),
    # unterminated multiline strings
    st.sampled_from(['a = """', "a = '''", 'a = """x', "a = '''x"]),
    # control-ish / boundary unicode in strings
    st.sampled_from([
        'a = "\\u0000"', 'a = "\\uD800"', 'a = "\\uDC00"',
        'a = "\\U0010FFFF"', 'a = "\\UFFFFFFFF"',
        'a = "\x7f"', 'a = "\x01"',
    ]),
    # integer/float boundary values
    st.sampled_from([
        "a = 0", "a = -0", "a = +0", "a = 0x0", "a = 0o0", "a = 0b0",
        "a = 1e1000", "a = -1e-1000", "a = 0x" + "f" * 32,
        "a = 9223372036854775807", "a = -9223372036854775808",
        "a = 18446744073709551616",
    ]),
    # date-time edge cases
    st.sampled_from([
        "a = 0000-00-00T00:00:00Z",
        "a = 9999-99-99T99:99:99.999999Z",
        "a = 1979-05-27T07:32:00.999999-07:00",
        "a = 1979-05-27 07:32:00",
    ]),
    # duplicate keys / redefinition (semantic errors)
    st.builds(lambda k, v: k + " = " + v + "\n" + k + " = " + v, _simple_key, _scalar),
    # deeply nested arrays with mixed types
    st.builds(
        lambda n: "a = " + "[" * n + "1,2,3" + "]" * n,
        st.integers(min_value=1, max_value=200),
    ),
    # very long keys
    st.builds(
        lambda k: k + " = 1",
        st.text(alphabet=_bare_chars, min_size=100, max_size=1000),
    ),
    # very long strings
    st.builds(
        lambda s: 'a = "' + s + '"',
        st.text(alphabet="abc", min_size=100, max_size=1000),
    ),
)

strategy = st.one_of(_valid, _malformed, _improved_extras)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar (no run feedback is provided).
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.