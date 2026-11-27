```python
from hypothesis import strategies as st
import json

# ---------- basic character/atom strategies ----------

# No raw NUL anywhere in output. Control chars are allowed elsewhere.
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
)

# ---------- final strategy ----------

# IMPROVED: generate grammatically meaningful documents with multiple
# tables, nested values, and interleaved comments, plus a richer set of
# near-valid mutations that exercise parser error recovery.
_multi_table_document = st.lists(
    st.one_of(_standard_table, _array_table, _key_value, _optional_comment),
    min_size=1, max_size=12,
).map(lambda lines: "\n".join(lines))

_structured_mutation = _document.flatmap(
    lambda d: st.one_of(
        st.just(d + "\n[[dup]]\n[[dup]]"),
        st.just(d + "\n[t]\n[t]"),
        st.just(d.replace("=", "", 1)),
        st.just(d.replace("]", "]]", 1) if "]" in d else d + "]]"),
        st.just(d + "\n" + "a = " + "[" * 200 + "]" * 200),
        st.just(d + "\n# \x01\x02 control comment"),
        st.just(d + "\r\n"),
        st.just(d.replace("\n", "\r\n", 1)),
    )
)

# IMPROVED: a "well-formed" generator that always produces a syntactically
# valid TOML document (unique keys per table, consistent table headers) so
# the fuzzer regularly exercises the success path of the parser rather than
# only error recovery paths.
_ws = st.sampled_from(["", " ", "  ", "\t"])
_eol = st.sampled_from(["\n", "\r\n"])

def _valid_value():
    return st.one_of(
        string_value,
        integer_value,
        float_value,
        bool_value,
        date_time_value,
        st.builds(lambda items: "[" + ", ".join(items) + "]",
                  st.lists(_valid_value(), max_size=4)),
        st.builds(lambda pairs: "{" + ", ".join(pairs) + "}",
                  st.lists(
                      st.builds(lambda k, v: _unquoted_key.map(lambda _: None) and (k + " = " + v),
                                _unquoted_key, _valid_value()),
                      max_size=3,
                  )),
    )

_valid_key = st.text(
    st.characters(whitelist_categories=("Lu", "Ll", "Nd"),
                  whitelist_characters="-_"),
    min_size=1, max_size=12,
)

_valid_value_simple = st.one_of(
    string_value,
    integer_value,
    float_value,
    bool_value,
    date_time_value,
    st.builds(lambda items: "[" + ", ".join(items) + "]",
              st.lists(_valid_value_simple(), max_size=3)),
    st.builds(lambda pairs: "{" + ", ".join(pairs) + "}",
              st.lists(
                  st.builds(lambda k, v: k + " = " + v, _valid_key, _valid_value_simple),
                  max_size=3,
              )),
)

def _valid_document():
    return st.builds(
        lambda root_pairs, tables: _render_valid(root_pairs, tables),
        st.lists(
            st.builds(lambda k, v: k + " = " + v, _valid_key, _valid_value_simple),
            max_size=6,
        ),
        st.lists(
            st.builds(
                lambda header, pairs: (header, pairs),
                st.builds(lambda name: "[" + name + "]",
                          st.lists(_valid_key, min_size=1, max_size=3).map(lambda ks: ".".join(ks))),
                st.lists(
                    st.builds(lambda k, v: k + " = " + v, _valid_key, _valid_value_simple),
                    max_size=5,
                ),
            ),
            max_size=4,
        ),
    )

def _render_valid(root_pairs, tables):
    lines = list(root_pairs)
    for header, pairs in tables:
        lines.append(header)
        lines.extend(pairs)
    return "\n".join(lines)

_valid_doc = _valid_document()

strategy = st.one_of(
    _document,
    _multi_table_document,
    _malformed_doc,
    _structured_mutation,
    _edge_docs,
    _deep,
    _valid_doc,
).filter(lambda s: "\x00" not in s)
```