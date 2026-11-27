Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st

# ---------- low level character pools ----------

_bare_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
_bare_key = st.text(alphabet=_bare_chars, min_size=1, max_size=12)

_quoted_key_basic = st.text(
    alphabet=st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)),
    max_size=8,
).map(lambda s: '"' + s + '"')

_quoted_key_literal = st.text(
    alphabet=st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)),
    max_size=8,
).map(lambda s: "'" + s + "'")

_simple_key = st.one_of(_bare_key, _quoted_key_basic, _quoted_key_literal)


def _join(parts):
    return "".join(parts)


_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(lambda xs: ".".join(xs))

_key = st.one_of(_simple_key, _dotted_key)


# ---------- strings ----------

_esc_simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
_hex8 = st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8)
_esc_uni = _hex4.map(lambda h: "\\u" + h)
_esc_exuni = _hex8.map(lambda h: "\\U" + h)
_esc = st.one_of(_esc_simple, _esc_uni, _esc_exuni)

_basic_char = st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",))
_basic_body = st.one_of(_basic_char, _esc)

_basic_string = st.lists(_basic_body, max_size=10).map(lambda xs: '"' + "".join(xs) + '"')

_literal_char = st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",))
_literal_string = st.lists(_literal_char, max_size=10).map(lambda xs: "'" + "".join(xs) + "'")

_ml_basic_char = st.characters(blacklist_characters='\\"', blacklist_categories=("Cs",))
_ml_basic_body = st.one_of(_ml_basic_char, _esc, st.just("\n"), st.just("\r\n"))
_ml_basic_string = st.lists(_ml_basic_body, max_size=10).map(
    lambda xs: '"""' + "".join(xs) + '"""'
)

_ml_literal_char = st.characters(blacklist_characters="'", blacklist_categories=("Cs",))
_ml_literal_string = st.lists(_ml_literal_char, max_size=10).map(
    lambda xs: "'''" + "".join(xs) + "'''"
)

_string = st.one_of(_basic_string, _literal_string, _ml_basic_string, _ml_literal_string)


# ---------- numbers ----------

_sign = st.sampled_from(["", "+", "-"])

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_underscored_digits = st.lists(
    st.text(alphabet="0123456789", min_size=1, max_size=3), min_size=1, max_size=4
).map(lambda xs: "_".join(xs))

_dec_int = st.builds(
    lambda s, d: s + d,
    _sign,
    st.one_of(_digits, _underscored_digits),
)

_hex_int = st.builds(
    lambda s, d: s + "0x" + d,
    _sign,
    st.lists(st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_oct_int = st.builds(
    lambda s, d: s + "0o" + d,
    _sign,
    st.lists(st.text(alphabet="01234567", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_bin_int = st.builds(
    lambda s, d: s + "0b" + d,
    _sign,
    st.lists(st.text(alphabet="01", min_size=1, max_size=3),
             min_size=1, max_size=4).map(lambda xs: "_".join(xs)),
)
_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

_exp = st.builds(
    lambda e, s, d: e + s + d,
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.one_of(_digits, _underscored_digits),
)
_frac = st.builds(lambda d: "." + d, st.one_of(_digits, _underscored_digits))

_float = st.builds(
    lambda s, base, tail: s + base + tail,
    _sign,
    st.one_of(_digits, _underscored_digits),
    st.one_of(
        _exp,
        st.builds(lambda f, e: f + e, _frac, _exp),
        _frac,
        st.just("."),   # 1. accepted by parser
    ),
)
_float_leading_dot = st.builds(
    lambda s, f: s + f,
    _sign,
    st.builds(lambda f, e: f + e, _frac, st.one_of(_exp, st.just(""))),
)
_inf_nan = st.builds(
    lambda s, w: s + w, _sign, st.sampled_from(["inf", "nan"])
)
_floating = st.one_of(_float, _float_leading_dot, _inf_nan)


# ---------- booleans ----------

_boolean = st.sampled_from(["true", "false"])


# ---------- dates ----------

_two = st.text(alphabet="0123456789", min_size=2, max_size=2)
_four = st.text(alphabet="0123456789", min_size=4, max_size=4)
_year = _four
_month = _two
_day = _two
_hour = _two
_minute = _two
_second = _two
_secfrac = st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6))
_partial_time = st.builds(
    lambda h, m, s, f: h + ":" + m + ":" + s + f,
    _hour, _minute, _second, st.one_of(_secfrac, st.just("")),
)
_numoffset = st.builds(
    lambda s, h, m: s + h + ":" + m,
    st.sampled_from(["+", "-"]), _hour, _minute,
)
_offset = st.one_of(st.just("Z"), _numoffset)
_full_date = st.builds(lambda y, m, d: y + "-" + m + "-" + d, _year, _month, _day)
_delim = st.sampled_from(["T", "t", " "])
_full_time = st.builds(lambda pt, off: pt + off, _partial_time, _offset)

_offset_date_time = st.builds(
    lambda d, dl, t: d + dl + t, _full_date, _delim, _full_time
)
_local_date_time = st.builds(
    lambda d, dl, t: d + dl + t, _full_date, _delim, _partial_time
)
_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(_offset_date_time, _local_date_time, _local_date, _local_time)


# ---------- recursive values: arrays and inline tables ----------

_leaf_value = st.one_of(_string, _integer, _floating, _boolean, _date_time)

_ws = st.sampled_from(["", " ", "\t"])
_nl = st.sampled_from(["\n", "\r\n"])
_comment = st.builds(
    lambda c: "#" + c,
    st.text(
        alphabet=st.characters(blacklist_characters="\n\r", blacklist_categories=("Cs",)),
        max_size=12,
    ),
)


def _array_of(inner):
    elem = st.builds(
        lambda pre, v, post: pre + v + post,
        st.one_of(_ws, _nl, st.builds(lambda c: c + "\n", _comment)),
        inner,
        st.one_of(_ws, st.builds(lambda c: " " + c, _comment)),
    )
    body = st.lists(elem, max_size=4).map(lambda xs: (",".join(xs)))
    with_trailing = st.one_of(body, body.map(lambda b: b + ","))
    return st.builds(
        lambda lb, b, rb: "[" + lb + b + rb + "]",
        st.one_of(_ws, _nl),
        with_trailing,
        st.one_of(_ws, _nl),
    )


def _inline_table_of(inner):
    pair = st.builds(
        lambda k, v: k + " = " + v, _simple_key, inner
    )
    body = st.lists(pair, max_size=3).map(lambda xs: ", ".join(xs))
    with_trailing = st.one_of(body, body.map(lambda b: b + ","))
    return st.builds(
        lambda b: "{" + b + "}",
        with_trailing,
    )


_value = st.recursive(
    _leaf_value,
    lambda children: st.one_of(_array_of(children), _inline_table_of(children)),
    max_leaves=8,
)


# ---------- deep nesting band (1500-2048) ----------

_deep_depth = st.integers(min_value=1500, max_value=2048)


def _deep_array(depth):
    return "[" * depth + "]" * depth


_deep_array_strategy = _deep_depth.map(_deep_array)

_deep_inline_depth = st.integers(min_value=300, max_value=800)


def _deep_inline(depth):
    # nested inline tables: {a = {a = {... 1 ...}}}
    return "{a = " * depth + "1" + "}" * depth


_deep_inline_strategy = _deep_inline_depth.map(_deep_inline)


# ---------- key/value lines, tables ----------

_key_value = st.builds(
    lambda k, v: k + " = " + v, _key, _value
)

_comment_line = st.one_of(_comment, st.just(""))

_standard_table = st.builds(
    lambda k: "[" + k + "]", _key
)
_array_table = st.builds(
    lambda k: "[[" + k + "]]", _key
)


def _line_with_comment(expr):
    return st.builds(
        lambda e, c: e + c,
        expr,
        st.one_of(st.just(""), st.builds(lambda c: " " + c, _comment)),
    )


_expression = st.one_of(
    _line_with_comment(_key_value),
    _line_with_comment(_standard_table),
    _line_with_comment(_array_table),
    _comment,
)


def _document(exprs):
    return exprs.map(lambda xs: "\n".join(xs))


_document_strategy = st.lists(_expression, max_size=6).map(lambda xs: "\n".join(xs))


# ---------- malformed / near-valid inputs ----------

_malformed = st.one_of(
    # unterminated strings
    st.builds(lambda s: 'a = "' + s, st.text(alphabet="abc ", max_size=5)),
    st.builds(lambda s: "a = '" + s, st.text(alphabet="abc ", max_size=5)),
    st.builds(lambda s: 'a = """' + s, st.text(alphabet="abc\n", max_size=5)),
    # one missing / doubled delimiter
    st.just("a = [1, 2"),
    st.just("a = [1, 2]]"),
    st.just("a = {b = 1"),
    st.just("a = {b = 1}}"),
    st.just("[t"),
    st.just("[[t]"),
    st.just("[t]]"),
    st.just("a = 1 = 2"),
    # stray tokens
    st.just("a = @"),
    st.just("a = 1 2"),
    st.just("= 1"),
    st.just("a ="),
    st.just("a 1"),
    # newline inside inline table (rejected)
    st.just("a = {b = 1,\nc = 2}"),
    # invalid escape
    st.just('a = "\\q"'),
    st.just('a = "\\u12"'),
    # bare unicode key
    st.just("café = 1"),
    # value on next line
    st.just("a =\n1"),
    # duplicate keys / tables (rejected)
    st.just("a = 1\na = 2"),
    st.just("[t]\n[t]"),
    st.just("[[a]]\n[a]"),
    st.just("a.b = 1\na.b = 2"),
    st.just("a = {b = 1}\na = {b = 2}"),
)


# ---------- edge-case documents ----------

_edge = st.one_of(
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("# comment\n"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just('a = "x\x01y"'),
    st.just("# control \x01 char"),
    st.just("a = {b = 1,}"),
    st.just("a = 1979-02-30"),
    st.just("a = 1979-05-27 07:32:00Z"),
    st.just("a = 1e309"),
    st.just("a = 9223372036854775808"),
    st.just("a = -inf"),
    st.just("a = +nan"),
    st.just("a = 0xdead_beef"),
    st.just("a = 0o755"),
    st.just("a = 0b1010"),
    st.just("a = 1_000"),
    st.just("a = []"),
    st.just("a = {}"),
    st.just("a = [1, 2, 3,]"),
    st.just("a = [\n1,\n2,\n]"),
    st.just("a = [\n# c\n1,\n]"),
    st.just('a = "\\u0000"'),
    st.just('a = "\\U0001F600"'),
    st.just("a = 'raw\\text'"),
    st.just('a = """multi\nline"""'),
    st.just("a = '''multi\nline'''"),
    st.just("\t a = 1"),
    st.just("a = 1\r\nb = 2"),
    st.just("a = 1"),  # no trailing newline
    st.just("a = 1\n"),
    st.just("a = " + "k" * 10000),
    st.just("[super]\n[super.sub]"),
    st.just("[super.sub]\n[super]"),
    st.just('a = "tab\there"'),
    st.just('a = "quote\\"inside"'),
    _deep_array_strategy,
    _deep_inline_strategy,
)


# ---------- structured multi-line documents (improve_strategy) ----------

# Build documents that exercise table headers, array-of-tables, nested
# sub-tables, dotted keys, and comments interleaved with key/values, in
# orderings that drive the parser's table-state machine through more
# branches (e.g. sub-table creation, array-table appends, redefinition
# checks).


def _table_header():
    return st.builds(lambda k: "[" + k + "]", _key)


def _aot_header():
    return st.builds(lambda k: "[[" + k + "]]", _key)


def _kv_line():
    return st.builds(lambda k, v: k + " = " + v, _key, _value)


_structured_line = st.one_of(
    _table_header(),
    _aot_header(),
    _kv_line(),
    _comment,
    st.just(""),
)

_structured_doc = st.lists(_structured_line, min_size=1, max_size=10).map(
    lambda xs: "\n".join(xs)
)


def _nested_table_doc():
    # [a] / [a.b] / [a.b.c] then key/values, in either order
    parts = st.lists(
        st.builds(
            lambda k, v: "[" + k + "]\n" + v + " = 1",
            st.lists(_simple_key, min_size=1, max_size=3).map(lambda xs: ".".join(xs)),
            _bare_key,
        ),
        min_size=1,
        max_size=4,
    )
    return parts.map(lambda xs: "\n".join(xs))


def _aot_then_subtable_doc():
    # [[a]] entries followed by [a.sub] sub-tables
    return st.builds(
        lambda aot, sub: aot + "\n" + sub,
        st.builds(
            lambda k, n: "\n".join("[[%s]]\nx = %d" % (k, i) for i in range(n)),
            _bare_key,
            st.integers(min_value=1, max_value=3),
        ),
        st.builds(
            lambda k, sub: "[" + k + "." + sub + "]\ny = 1",
            _bare_key,
            _bare_key,
        ),
    )


# NEW: programs that exercise table-state-machine transitions in deeper
# combinations. These interleave table headers, sub-table headers, dotted
# keys, array-of-tables, and key/values under a shared root so the parser
# walks many more branches (sub-table creation under existing tables,
# appends to existing AoT, implicit table creation via dotted keys, etc.).
def _table_state_machine_doc():
    root = _bare_key
    sub = _bare_key
    leaf = _bare_key

    header_root = st.builds(lambda r: "[%s]" % r, root)
    header_sub = st.builds(lambda r, s: "[%s.%s]" % (r, s), root, sub)
    header_deep = st.builds(lambda r, s, l: "[%s.%s.%s]" % (r, s, l), root, sub, leaf)
    aot_root = st.builds(lambda r: "[[%s]]" % r, root)
    aot_sub = st.builds(lambda r, s: "[[%s.%s]]" % (r, s), root, sub)
    kv_root = st.builds(lambda r, v: "%s = %s" % (r, v), root, _value)
    kv_sub = st.builds(lambda r, s, v: "%s.%s = %s" % (r, s, v), root, sub, _value)
    kv_deep = st.builds(
        lambda r, s, l, v: "%s.%s.%s = %s" % (r, s, l, v), root, sub, leaf, _value
    )

    line = st.one_of(
        header_root,
        header_sub,
        header_deep,
        aot_root,
        aot_sub,
        kv_root,
        kv_sub,
        kv_deep,
        _comment,
    )
    return st.lists(line, min_size=2, max_size=12).map(lambda xs: "\n".join(xs))


# NEW: a table header followed by a body of key/values, then a sub-table,
# then more key/values — the classic "fill a table then extend it" pattern
# that drives the parser's table-lookup / duplicate-detection branches.
def _table_with_body_doc():
    root = _bare_key
    sub = _bare_key

    body = st.lists(
        st.builds(lambda k, v: "%s = %s" % (k, v), _bare_key, _value),
        min_size=0,
        max_size=4,
    ).map(lambda xs: "\n".join(xs))

    return st.builds(
        lambda r, b1, s, b2: "[%s]\n%s\n[%s.%s]\n%s" % (r, b1, r, s, b2),
        root,
        body,
        sub,
        body,
    )


# NEW: mixed valid + malformed lines so the parser hits error-handling
# branches mid-document rather than only at the start.
_valid_line = st.one_of(_kv_line(), _table_header(), _aot_header(), _comment)
_bad_line = st.sampled_from([
    "a = [1, 2",
    "a = {b = 1",
    "[t",
    "a = @",
    "a = \"\\q\"",
    "= 1",
    "a =",
    "a = 1 = 2",
    "a = {b = 1,\nc = 2}",
    "café = 1",
])


def _mixed_valid_invalid_doc():
    return st.lists(
        st.one_of(_valid_line, _bad_line),
        min_size=2,
        max_size=8,
    ).map(lambda xs: "\n".join(xs))


# NEW (improve_strategy): documents that interleave table headers,
# sub-tables, dotted-key definitions, and array-of-tables under shared
# roots, with key/values filling each section. These target the parser's
# table-state machine more aggressively: implicit table creation via
# dotted keys followed by explicit [t] headers, AoT appends followed by
# sub-table headers under the same AoT element, and redefinition attempts
# that must be rejected. This raises branch coverage on the table
# resolution / duplicate-detection code paths.
def _table_interleave_doc():
    root = _bare_key
    sub = _bare_key
    leaf = _bare_key

    # dotted-key definition that implicitly creates nested tables
    dotted_def = st.builds(
        lambda r, s, v: "%s.%s = %s" % (r, s, v), root, sub, _value
    )
    # explicit header for the same path (may or may not be a redefinition)
    explicit_header = st.builds(lambda r, s: "[%s.%s]" % (r, s), root, sub)
    # array of tables at root and nested
    aot_root = st.builds(lambda r: "[[%s]]" % r, root)
    aot_nested = st.builds(lambda r, s: "[[%s.%s]]" % (r, s), root, sub)
    # sub-table under an AoT element
    aot_sub_header = st.builds(lambda r, s, l: "[%s.%s.%s]" % (r, s, l), root, sub, leaf)
    # plain key/value inside current table
    kv = st.builds(lambda k, v: "%s = %s" % (k, v), leaf, _value)
    # dotted key/value inside current table
    kv_dotted = st.builds(
        lambda k, s, v: "%s.%s = %s" % (k, s, v), leaf, sub, _value
    )

    line = st.one_of(
        dotted_def,
        explicit_header,
        aot_root,
        aot_nested,
        aot_sub_header,
        kv,
        kv_dotted,
        _comment,
    )
    return st.lists(line, min_size=3, max_size=14).map(lambda xs: "\n".join(xs))


# NEW (improve_strategy): documents that place a table body between
# nested headers, exercising "current table" tracking and lookups when
# the parser is deep inside a sub-table. Also mixes AoT with sub-tables
# to drive the AoT-element resolution branches.
def _nested_body_doc():
    root = _bare_key
    sub = _bare_key
    leaf = _bare_key

    def _body():
        return st.lists(
            st.builds(lambda k, v: "%s = %s" % (k, v), _bare_key, _value),
            min_size=0,
            max_size=3,
        ).map(lambda xs: "\n".join(xs))

    return st.builds(
        lambda r, b1, s, b2, l, b3: "[%s]\n%s\n[%s.%s]\n%s\n[%s.%s.%s]\n%s"
        % (r, b1, r, s, b2, r, s, l, b3),
        root,
        _body(),
        sub,
        _body(),
        leaf,
        _body(),
    )


# NEW (improve_strategy): documents that attempt redefinitions and
# conflicts (duplicate table headers, table-vs-AoT conflicts, dotted-key
# vs header conflicts) so the parser's error-detection branches are hit.
def _conflict_doc():
    root = _bare_key
    sub = _bare_key

    conflict = st.one_of(
        # duplicate standard table
        st.builds(lambda r: "[%s]\n[%s]" % (r, r), root),
        # duplicate AoT is fine, but [a] after [[a]] is not
        st.builds(lambda r: "[[%s]]\n[%s]" % (r, r), root),
        # dotted key then header for same path
        st.builds(lambda r, s: "%s.%s = 1\n[%s.%s]" % (r, s, r, s), root, sub),
        # header then dotted key for same path
        st.builds(lambda r, s: "[%s.%s]\nx = 1\n%s.%s.y = 2" % (r, s, r, s), root, sub),
        # inline table then table header
        st.builds(lambda r: "%s = {x = 1}\n[%s]" % (r, r), root),
        # AoT element then standard sub-table
        st.builds(lambda r, s: "[[%s]]\nx = 1\n[%s.%s]\ny = 2" % (r, r, s), root, sub),
        # standard sub-table then AoT of same
        st.builds(lambda r, s: "[%s.%s]\nx = 1\n[[%s.%s]]\ny = 2" % (r, s, r, s), root, sub),
    )
    return conflict


_structured = st.one_of(
    _structured_doc,
    _nested_table_doc(),
    _aot_then_subtable_doc(),
    _table_state_machine_doc(),
    _table_with_body_doc(),
    _mixed_valid_invalid_doc(),
    _table_interleave_doc(),
    _nested_body_doc(),
    _conflict_doc(),
)


strategy = st.one_of(
    _document_strategy,
    _structured,
    _edge,
    _malformed,
    st.builds(lambda v: "a = " + v, _value),
    st.builds(lambda v: "a = " + v + "\n", _value),
)
```

Here is the code coverage its last run achieved on the parser (measured with instrumentation):
{
  "branch_coverage_pct": 67.04,
  "region_coverage_pct": 68.2
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.