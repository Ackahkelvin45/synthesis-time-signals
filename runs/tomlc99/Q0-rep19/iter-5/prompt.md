Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- basic character/atom strategies ----------

_non_nul = st.characters(blacklist_characters="\x00", min_codepoint=0, max_codepoint=0x10FFFF)
_ascii_safe = st.characters(min_codepoint=0x20, max_codepoint=0x7E, blacklist_characters='"\\\x00')
_unicode_text = st.characters(
    blacklist_characters="\x00\"\\\n\r",
    min_codepoint=0x80,
    max_codepoint=0x10FFFF,
)
_control_text = st.sampled_from(["\x01", "\x02", "\x07", "\x08", "\x0b", "\x0c", "\x1f", "\t"])

_escapes = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
     "\\u0000", "\\u00e9", "\\uFFFF", "\\U0001F600", "\\U0010FFFF"]
)

_literal_chars = st.characters(
    blacklist_characters="'\x00\n", min_codepoint=0, max_codepoint=0x10FFFF
)

# ---------- strings (all four quoting forms) ----------

_basic_inner = st.one_of(
    st.text(_ascii_safe, max_size=20),
    st.text(_unicode_text, max_size=20),
    st.text(_control_text, max_size=6),
    st.lists(_escapes, max_size=5).map("".join),
    st.text(st.one_of(_ascii_safe, _unicode_text, _control_text), max_size=10),
)

basic_string = _basic_inner.map(lambda s: '"' + s + '"')

literal_string = st.text(_literal_chars, max_size=30).map(lambda s: "'" + s + "'")

# multiline basic: """ ... """ ; content may contain newlines, not a bare """
_ml_basic_inner = st.one_of(
    st.text(st.characters(blacklist_characters="\x00", min_codepoint=0, max_codepoint=0x10FFFF), max_size=30),
    st.lists(_escapes, max_size=4).map("".join),
).map(lambda s: s.replace('"""', '""\\"'))
ml_basic_string = _ml_basic_inner.map(lambda s: '"""' + s + '"""')

# multiline literal: ''' ... '''
_ml_literal_inner = st.text(
    st.characters(blacklist_characters="\x00", min_codepoint=0, max_codepoint=0x10FFFF),
    max_size=30,
).map(lambda s: s.replace("'''", "''"))
ml_literal_string = _ml_literal_inner.map(lambda s: "'''" + s + "'''")

string_value = st.one_of(basic_string, literal_string, ml_basic_string, ml_literal_string)

# ---------- numbers ----------

_digits = st.text("0123456789", min_size=1, max_size=12)
_digits_underscore = st.lists(
    st.text("0123456789", min_size=1, max_size=3), min_size=1, max_size=5
).map(lambda xs: "_".join(xs))

_sign = st.sampled_from(["", "+", "-"])

def _dec_int():
    return st.one_of(
        _digits,
        _digits_underscore,
        st.sampled_from(["0", "007", "0000", "9223372036854775807", "9223372036854775808",
                         "18446744073709551616", "999999999999999999999999999999"]),
    ).map(lambda d: _sign_draw(d))

def _sign_draw(d):
    return d  # sign handled by combining

dec_int = st.builds(lambda s, d: s + d, _sign, st.one_of(_digits, _digits_underscore,
    st.sampled_from(["0", "007", "0000", "9223372036854775807", "9223372036854775808",
                     "18446744073709551616", "999999999999999999999999999999"])))

_hex = st.text("0123456789abcdefABCDEF", min_size=1, max_size=16)
hex_int = _hex.map(lambda h: "0x" + h)

_oct = st.text("01234567", min_size=1, max_size=16)
oct_int = _oct.map(lambda o: "0o" + o)

_bin = st.text("01", min_size=1, max_size=16)
bin_int = _bin.map(lambda b: "0b" + b)

integer_value = st.one_of(dec_int, hex_int, oct_int, bin_int)

_exp = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.one_of(_digits, _digits_underscore),
)

_frac = st.one_of(_digits, _digits_underscore)

def _float_parts():
    return st.one_of(
        st.tuples(st.one_of(_digits, _digits_underscore), _frac).map(lambda t: t[0] + "." + t[1]),
        st.tuples(st.one_of(_digits, _digits_underscore), _frac, _exp).map(
            lambda t: t[0] + "." + t[1] + t[2]),
        st.tuples(st.one_of(_digits, _digits_underscore), _exp).map(lambda t: t[0] + t[1]),
        st.just("1."),
        st.just(".5"),
        st.just("1e309"),
        st.just("-1e309"),
        st.just("1.7976931348623157e308"),
        st.just("1e-999"),
    )

float_value = st.one_of(
    _float_parts(),
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
)

# ---------- booleans ----------
bool_value = st.sampled_from(["true", "false"])

# ---------- date-times ----------
_year = st.text("0123456789", min_size=4, max_size=4)
_month = st.text("0123456789", min_size=2, max_size=2)
_day = st.text("0123456789", min_size=2, max_size=2)
_hour = st.text("0123456789", min_size=2, max_size=2)
_minute = st.text("0123456789", min_size=2, max_size=2)
_second = st.text("0123456789", min_size=2, max_size=2)
_secfrac = st.text("0123456789", min_size=1, max_size=9).map(lambda s: "." + s)
_delim = st.sampled_from(["T", "t", " "])
_offset = st.one_of(
    st.just("Z"),
    st.builds(lambda s, h, m: s + h + ":" + m,
              st.sampled_from(["+", "-"]), _hour, _minute),
)
_partial_time = st.builds(
    lambda h, m, s, frac: h + ":" + m + ":" + s + frac,
    _hour, _minute, _second,
    st.one_of(st.just(""), _secfrac),
)
_full_date = st.builds(lambda y, mo, d: y + "-" + mo + "-" + d, _year, _month, _day)

offset_date_time = st.builds(
    lambda fd, dl, pt, off: fd + dl + pt + off, _full_date, _delim, _partial_time, _offset)
local_date_time = st.builds(lambda fd, dl, pt: fd + dl + pt, _full_date, _delim, _partial_time)
local_date = _full_date
local_time = _partial_time

date_time_value = st.one_of(offset_date_time, local_date_time, local_date, local_time)

# ---------- keys ----------
_unquoted_key = st.text(
    st.characters(whitelist_categories=("Lu", "Ll", "Nd"),
                  whitelist_characters="-_"),
    min_size=1, max_size=20,
)
_quoted_key = st.one_of(basic_string, literal_string)
_simple_key = st.one_of(_unquoted_key, _quoted_key)
_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda ks: ".".join(ks))
key = st.one_of(_simple_key, _dotted_key)

# ---------- comments ----------
_comment_chars = st.characters(blacklist_characters="\x00\n\r", min_codepoint=0, max_codepoint=0x10FFFF)
comment = st.text(_comment_chars, max_size=40).map(lambda s: "#" + s)
_optional_comment = st.one_of(st.just(""), comment)

# ---------- recursive values (arrays & inline tables) ----------
# Depth band: concentrate interesting depth in 1..2048.
_depth_strategy = st.one_of(
    st.integers(min_value=1, max_value=8),
    st.integers(min_value=100, max_value=2048),
)

def _array_of(vals):
    return st.builds(
        lambda items, trailing, ws: "[" + ws + (", ".join(items) + ("," if trailing and items else "")) + ws + "]",
        st.lists(vals, max_size=6),
        st.booleans(),
        st.sampled_from(["", " ", "\n", "\t", "  "]),
    )

def _inline_table_of(vals):
    return st.builds(
        lambda pairs, trailing: "{" + ", ".join(pairs) + ("," if trailing and pairs else "") + "}",
        st.lists(
            st.builds(lambda k, v: k + " = " + v, key, vals),
            max_size=5,
        ),
        st.booleans(),
    )

# We'll build a recursive strategy for "value" strings.
def _make_value_strategy():
    return st.recursive(
        st.one_of(
            string_value,
            integer_value,
            float_value,
            bool_value,
            date_time_value,
        ),
        lambda children: st.one_of(
            _array_of(children),
            _inline_table_of(children),
        ),
        max_leaves=40,
    )

_value = _make_value_strategy()

# ---------- top-level document pieces ----------

_key_value = st.builds(lambda k, v, c: k + " = " + v + ("  " + c if c else ""),
                       key, _value, _optional_comment)

_standard_table = st.builds(lambda k, c: "[" + k + "]" + ("  " + c if c else ""),
                            key, _optional_comment)
_array_table = st.builds(lambda k, c: "[[" + k + "]]" + ("  " + c if c else ""),
                         key, _optional_comment)

_line = st.one_of(_key_value, _standard_table, _array_table, _optional_comment)

_document = st.lists(_line, max_size=8).map(lambda lines: "\n".join(lines))

# ---------- malformed / edge-case mutations ----------

def _mutate(s):
    """Apply one near-valid mutation to a document string."""
    mutations = [
        lambda x: x + "[" if x else "[",
        lambda x: x + "]" if x else "]",
        lambda x: x + "{" if x else "{",
        lambda x: x + "}" if x else "}",
        lambda x: x + '"',
        lambda x: x + "'",
        lambda x: x + " = ",
        lambda x: x + "\nstray",
        lambda x: x + "\n= 1",
        lambda x: x.replace("[", "[[", 1) if "[" in x else x + "[[",
        lambda x: x.replace("]", "]]", 1) if "]" in x else x + "]]",
        lambda x: x + "\x01",
        lambda x: x + "\t",
        # new targeted mutations: break escapes, unicode, comments, tables
        lambda x: x.replace("\\", "\\\\", 1) if "\\" in x else x + "\\",
        lambda x: x.replace('"', '\\"', 1) if '"' in x else x,
        lambda x: x.replace("=", "==", 1) if "=" in x else x + "==",
        lambda x: x.replace(".", "..", 1) if "." in x else x,
        lambda x: x + "\r",
        lambda x: x + "\r\n",
        lambda x: x.replace("#", "##", 1) if "#" in x else x + "#",
        lambda x: x.replace("T", "t", 1) if "T" in x else x,
        lambda x: x.replace("Z", "z", 1) if "Z" in x else x,
        lambda x: x + "\n[" + "x" * 3 + "]",
        lambda x: x + "\n[[" + "x" * 3 + "]]",
        lambda x: x.replace("0x", "0X", 1) if "0x" in x else x,
        lambda x: x.replace("0o", "0O", 1) if "0o" in x else x,
        lambda x: x.replace("0b", "0B", 1) if "0b" in x else x,
        lambda x: x.replace("e", "E", 1) if "e" in x else x,
        lambda x: x + "\n\x00" if False else x,  # keep NUL out
        lambda x: x + "\u2028",
        lambda x: x + "\ufeff",
        lambda x: x.replace(":", "：", 1) if ":" in x else x,
        lambda x: x.replace("-", "‐", 1) if "-" in x else x,
        lambda x: x + "\n" + "a" * 5000 + " = 1",
        lambda x: x.replace("true", "True", 1) if "true" in x else x,
        lambda x: x.replace("false", "False", 1) if "false" in x else x,
        lambda x: x.replace("inf", "Infinity", 1) if "inf" in x else x,
        lambda x: x.replace("nan", "NaN", 1) if "nan" in x else x,
    ]
    return st.sampled_from(mutations).map(lambda f: f(s))

_malformed_doc = _document.flatmap(lambda d: _mutate(d))

# ---------- edge-case explicit documents ----------

_edge_docs = st.sampled_from([
    "",
    "\n",
    "# only a comment",
    "# comment with \x01 control\n",
    'a = ""',
    "'' = 1",
    '"" = 1',
    "a = []",
    "a = {}",
    "a = [1,]",
    "a = {b = 1,}",
    "a = 1979-02-30",
    "a = 007",
    "a = 1.",
    "a = .5",
    "a = 1e309",
    "a = 999999999999999999999999999999999999",
    "a = 0xFFFFFFFFFFFFFFFFFFFFFFFF",
    "a = inf",
    "a = -nan",
    "a = 1979-05-27 07:32:00Z",
    "a = 07:32:00",
    "a = 1979-05-27T07:32:00.999999-07:00",
    "[t]",
    "[[a]]",
    "a = 1\na = 2",
    "[t]\n[t]",
    "a = {b = 1\n}",
    'a = "unterminated',
    "a = '''unterminated",
    "a = 1\nb",
    "a.b.c = 1",
    "a = [1, [2, [3, [4]]]]",
    "a = {b = {c = {d = 1}}}",
    "a = \"\\u0000\"",
    "a = \"\\q\"",
    "a = \"x\x01y\"",
    "a = 1\r\nb = 2",
    "\ta = 1",
    "a = " + "x" * 10000,
    "a = 1",
    "a = 1\n",
    "a = 1\n\n",
    # additional edge cases targeting parser corners
    "a = \"\\U00110000\"",
    "a = \"\\uD800\"",
    "a = \"\\uDFFF\"",
    "a = \"\\U0000D800\"",
    "a = \"\\u\"",
    "a = \"\\u12\"",
    "a = \"\\u123\"",
    "a = \"\\U0001F60\"",
    "a = \"\\U\"",
    "a = \"\\x41\"",
    "a = +",
    "a = -",
    "a = +.5",
    "a = -.5",
    "a = 0x",
    "a = 0o",
    "a = 0b",
    "a = 0b2",
    "a = 0o8",
    "a = 0xG",
    "a = 1_",
    "a = _1",
    "a = 1__2",
    "a = 01",
    "a = 1e",
    "a = 1e+",
    "a = 1e-",
    "a = 1.e5",
    "a = 1.2.3",
    "a = 1979-13-01",
    "a = 1979-00-01",
    "a = 1979-01-00",
    "a = 1979-01-32",
    "a = 24:00:00",
    "a = 23:60:00",
    "a = 23:59:60",
    "a = 1979-05-27T07:32:00",
    "a = 1979-05-27T07:32:00+",
    "a = 1979-05-27T07:32:00+25:00",
    "a = 1979-05-27T07:32:00.123456789123",
    "a = 1979-05-27T07:32:00Zx",
    "a = 1979-05-27T07:32:00-07:00 ",
    "[a.b]",
    "[a.]",
    "[.a]",
    "[a..b]",
    "[ [a]]",
    "[[a]",
    "[a]]",
    "[]",
    "[[]]",
    "a.b = 1\n[a.b]",
    "a = [1 2]",
    "a = [1,,2]",
    "a = {,}",
    "a = {b}",
    "a = {b =}",
    "a = {= 1}",
    "a = {b = 1 c = 2}",
    "= 1",
    "a b = 1",
    "a = 1 # trailing\nb = 2",
    "#\n#\n#",
    "# comment \x00 nul",
    "a = \"\x00\"",
    "a = '\x00'",
    "\x00",
    "\x00a = 1",
    "a = 1\x00",
    "a = \"line1\nline2\"",
    "a = '''line1\nline2'''",
    "a = \"\"\"line1\nline2\"\"\"",
    "a = \"\"\"contains \"\" quote\"\"\"",
    "a = '''contains '' quote'''",
    "a = \"\"\"ends with \\\"\"\"\"",
    "a = 1 # \x01",
    "a = 1 # \x7f",
    "\ufeffa = 1",
    "a = 1\ufeff",
    "a = 1\n\ufeffb = 2",
    "a = 1\n\u2028b = 2",
    "a = 1\n\x0bb = 2",
    "a = 1\n\x0cb = 2",
    "a = 1\n\x1cb = 2",
    "a = 1\n\x85b = 2",
    "a = 1\n\u00a0b = 2",
    "a = 1\n\u3000b = 2",
    "a = \u00e9",
    "a = \u2028",
    "a = \u2029",
    "\u00e9 = 1",
    "a.\u00e9 = 1",
    "a = 1 # \u00e9",
    "a = 1 # \u2028",
    "a = 1 # \u2029",
    "a = 1 # \ufeff",
    "a = 1 # \x00",
    "a = 1\n# \x00\nb = 2",
])

# ---------- deep nesting generator ----------

def _deep_array(depth):
    return "[" * depth + "]" * depth

def _deep_inline(depth):
    return "a = " + "{b = " * depth + "1" + "}" * depth

_deep = st.one_of(
    _depth_strategy.map(_deep_array),
    _depth_strategy.map(lambda d: "a = " + _deep_array(d)),
    _depth_strategy.map(lambda d: _deep_inline(min(d, 500))),
    _depth_strategy.map(lambda d: "a = " + "[" * min(d, 500) + "1" + "]" * min(d, 500)),
    _depth_strategy.map(lambda d: "[" * min(d, 500) + "a" + "]" * min(d, 500) + " = 1"),
    _depth_strategy.map(lambda d: "a" + ".b" * min(d, 500) + " = 1"),
    _depth_strategy.map(lambda d: "a = " + '"' * min(d, 500)),
    _depth_strategy.map(lambda d: "a = " + "(" * min(d, 500)),
    _depth_strategy.map(lambda d: "a = " + "{" * min(d, 500)),
    _depth_strategy.map(lambda d: "a = " + "[" * min(d, 500)),
    _depth_strategy.map(lambda d: "[" * min(d, 500)),
)

# ---------- final strategy ----------

# Weight the strategy so that well-formed documents and near-miss mutations
# dominate over the fixed edge-case corpus and deep-nesting generators.
# This gives the fuzzer many more independent, structurally-varied inputs
# while still retaining the curated corner cases.
strategy = st.one_of(
    _document,
    _document,
    _document,
    _malformed_doc,
    _malformed_doc,
    _malformed_doc,
    _edge_docs,
    _deep,
).filter(lambda s: "\x00" not in s)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.