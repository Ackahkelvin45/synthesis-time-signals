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

# ---------- structural document generator (valid multi-section TOML) ----------
# Generates documents with ordered table headers, nested dotted keys, and
# interleaved key/values to exercise section-tracking branches in the parser.

_unquoted_seg = st.text(
    st.characters(whitelist_categories=("Lu", "Ll", "Nd"),
                  whitelist_characters="-_"),
    min_size=1, max_size=8,
)

def _dotted_key(min_segs, max_segs):
    return st.lists(_unquoted_seg, min_size=min_segs, max_size=max_segs).map(
        lambda ks: ".".join(ks))

_structural_doc = st.builds(
    lambda headers, kvs: "\n".join(headers + kvs),
    st.lists(
        st.one_of(
            _dotted_key(1, 3).map(lambda k: "[" + k + "]"),
            _dotted_key(1, 3).map(lambda k: "[[" + k + "]]"),
        ),
        min_size=0, max_size=5,
    ),
    st.lists(
        st.builds(
            lambda k, v: k + " = " + v,
            _dotted_key(1, 4),
            st.one_of(string_value, integer_value, float_value, bool_value,
                      _array_of(_value), _inline_table_of(_value)),
        ),
        min_size=0, max_size=6,
    ),
)

# ---------- section-aware document generator ----------
# Generates documents where key/values are placed *under* table headers,
# exercising the parser's current-table vs root-table insertion branches.

def _build_sectioned_doc(sections):
    """sections: list of (header_or_None, list_of_kv_strings)."""
    out = []
    for header, kvs in sections:
        if header is not None:
            out.append(header)
        out.extend(kvs)
    return "\n".join(out)

_section_header = st.one_of(
    _dotted_key(1, 3).map(lambda k: "[" + k + "]"),
    _dotted_key(1, 3).map(lambda k: "[[" + k + "]]"),
)

_section_kv = st.builds(
    lambda k, v: k + " = " + v,
    _dotted_key(1, 3),
    st.one_of(string_value, integer_value, float_value, bool_value,
              _array_of(_value), _inline_table_of(_value)),
)

_sectioned_doc = st.builds(
    _build_sectioned_doc,
    st.lists(
        st.tuples(
            st.one_of(st.none(), _section_header),
            st.lists(_section_kv, min_size=0, max_size=5),
        ),
        min_size=1, max_size=6,
    ),
)

# ---------- new: comment/whitespace interleaving generator ----------
# Exercises comment-handling and whitespace-skipping branches throughout the
# parser (between tokens, inside arrays/inline tables, after headers, etc.).

_ws = st.sampled_from(["", " ", "\t", "  ", "\n", "\r\n", " \n "])

def _interleave_ws(tokens):
    """Join tokens with random whitespace/comment separators."""
    return tokens

_ws_or_comment = st.one_of(
    _ws,
    comment.map(lambda c: c + "\n"),
    st.just("\n# c\n"),
)

def _spaced_kv(k, v):
    return st.builds(
        lambda a, b, c, d, e: a + k + b + "=" + c + v + d + e,
        _ws_or_comment, _ws_or_comment, _ws_or_comment, _ws_or_comment,
        st.one_of(st.just(""), _optional_comment),
    )

_spaced_value = st.one_of(
    # array with whitespace/comments around elements and commas
    st.builds(
        lambda a, items, b: "[" + a + items + b + "]",
        _ws_or_comment,
        st.lists(
            st.builds(lambda v, w: v + w,
                      st.one_of(string_value, integer_value, float_value,
                                bool_value, date_time_value),
                      _ws_or_comment),
            max_size=4,
        ).map(lambda xs: ", ".join(xs)),
        _ws_or_comment,
    ),
    # inline table with whitespace/comments
    st.builds(
        lambda a, pairs, b: "{" + a + pairs + b + "}",
        _ws_or_comment,
        st.lists(
            st.builds(lambda k, v, w: k + " = " + v + w,
                      _unquoted_key,
                      st.one_of(string_value, integer_value, float_value, bool_value),
                      _ws_or_comment),
            max_size=3,
        ).map(lambda xs: ", ".join(xs)),
        _ws_or_comment,
    ),
    string_value,
    integer_value,
    float_value,
    bool_value,
    date_time_value,
)

_comment_heavy_kv = st.builds(
    lambda lead, k, ws1, eq, ws2, v, trail: (
        lead + k + ws1 + eq + ws2 + v + trail
    ),
    st.one_of(st.just(""), comment.map(lambda c: c + "\n")),
    _unquoted_key,
    _ws,
    st.just("="),
    _ws,
    _spaced_value,
    st.one_of(st.just(""), comment.map(lambda c: "  " + c)),
)

_comment_heavy_header = st.builds(
    lambda lead, h, trail: lead + h + trail,
    st.one_of(st.just(""), comment.map(lambda c: c + "\n")),
    st.one_of(
        _dotted_key(1, 3).map(lambda k: "[" + k + "]"),
        _dotted_key(1, 3).map(lambda k: "[[" + k + "]]"),
    ),
    st.one_of(st.just(""), comment.map(lambda c: "  " + c)),
)

_comment_heavy_doc = st.builds(
    lambda lines: "\n".join(lines),
    st.lists(
        st.one_of(_comment_heavy_kv, _comment_heavy_header, comment),
        min_size=1, max_size=8,
    ),
)

# ---------- new: nested dotted-key / redefinition stress ----------
# Stress the parser's table/key insertion logic with deeply dotted keys,
# repeated prefixes, and overlapping table declarations.

_redef_doc = st.builds(
    lambda headers, kvs: "\n".join(headers + kvs),
    st.lists(
        st.one_of(
            _dotted_key(1, 4).map(lambda k: "[" + k + "]"),
            _dotted_key(1, 4).map(lambda k: "[[" + k + "]]"),
        ),
        min_size=1, max_size=4,
    ),
    st.lists(
        st.builds(
            lambda k, v: k + " = " + v,
            _dotted_key(1, 5),
            st.one_of(string_value, integer_value, float_value, bool_value,
                      _array_of(_value), _inline_table_of(_value)),
        ),
        min_size=1, max_size=6,
    ),
)

# ---------- final strategy ----------

strategy = st.one_of(
    _document,
    _malformed_doc,
    _edge_docs,
    _deep,
    _structural_doc,
    _sectioned_doc,
    _comment_heavy_doc,
    _redef_doc,
).filter(lambda s: "\x00" not in s)
```