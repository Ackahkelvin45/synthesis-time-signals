```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Low-level character / fragment strategies
# ---------------------------------------------------------------------------

_ascii_letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_digits = "0123456789"
_bare_key_chars = _ascii_letters + _digits + "-_"

# Characters that may appear raw inside a basic string (per grammar: not " \ newline).
# We deliberately include raw control bytes (except NUL, which the harness skips).
def _basic_string_body_char():
    # Avoid NUL (0x00) entirely; allow other control bytes, tabs, high unicode.
    return st.characters(
        blacklist_characters='"\n\\\x00',
        blacklist_categories=(),  # allow everything else incl. control
    )

def _literal_string_body_char():
    return st.characters(
        blacklist_characters="'\n\x00",
        blacklist_categories=(),
    )

def _ml_basic_string_body_char():
    # Multiline basic: raw newlines allowed, but not a lone backslash or quote triples.
    return st.characters(
        blacklist_characters='\\\x00',
        blacklist_categories=(),
    )

def _ml_literal_string_body_char():
    return st.characters(
        blacklist_characters="\x00",
        blacklist_categories=(),
    )

# Escape sequences valid in basic strings.
_escapes = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    st.integers(min_value=0, max_value=0x10FFFF).map(
        lambda n: "\\u%04x" % n if n <= 0xFFFF else "\\U%08x" % n
    ),
    # embedded NUL escape is explicitly fine
    st.just("\\u0000"),
)

def _basic_string_fragment():
    return st.one_of(
        _basic_string_body_char(),
        _escapes,
        st.just("\\\n"),  # line-ending backslash in ML basic string
    )

# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------

_unquoted_key = st.text(alphabet=_bare_key_chars, min_size=1, max_size=12)

def _quoted_key_basic():
    return st.lists(_basic_string_fragment(), max_size=8).map(lambda xs: '"' + "".join(xs) + '"')

def _quoted_key_literal():
    return st.lists(_literal_string_body_char(), max_size=8).map(
        lambda xs: "'" + "".join(xs) + "'"
    )

_simple_key = st.one_of(_unquoted_key, _quoted_key_basic(), _quoted_key_literal())

def _dotted_key():
    return st.lists(_simple_key, min_size=2, max_size=4).map(lambda xs: ".".join(xs))

_key = st.one_of(_simple_key, _dotted_key())

# ---------------------------------------------------------------------------
# Scalars
# ---------------------------------------------------------------------------

def _decimal_int():
    return st.one_of(
        st.integers(min_value=-(10**30), max_value=10**30).map(str),
        st.integers(min_value=-(2**63) - 1, max_value=2**64).map(str),
        # leading zeros (accepted deviation)
        st.integers(min_value=0, max_value=10**6).map(lambda n: "00" + str(n)),
        st.just("0"),
        st.just("+0"),
        st.just("-0"),
    )

def _underscored_int():
    digits = st.integers(min_value=0, max_value=9).map(str)
    return st.lists(digits, min_size=2, max_size=8).map(lambda ds: "_".join(ds))

_hex_int = st.lists(
    st.sampled_from("0123456789abcdefABCDEF"), min_size=1, max_size=16
).map(lambda ds: "0x" + "".join(ds))

_oct_int = st.lists(
    st.sampled_from("01234567"), min_size=1, max_size=16
).map(lambda ds: "0o" + "".join(ds))

_bin_int = st.lists(
    st.sampled_from("01"), min_size=1, max_size=32
).map(lambda ds: "0b" + "".join(ds))

_integer = st.one_of(
    _decimal_int(),
    _underscored_int(),
    _hex_int,
    _oct_int,
    _bin_int,
)

def _float():
    sign = st.sampled_from(["", "+", "-"])
    exp = st.one_of(
        st.just(""),
        st.integers(min_value=-400, max_value=400).map(lambda n: "e%d" % n if n >= 0 else "e-%d" % (-n)),
    )
    frac_digits = st.lists(st.sampled_from(_digits), min_size=1, max_size=8).map("".join)
    int_digits = st.lists(st.sampled_from(_digits), min_size=1, max_size=8).map("".join)

    well_formed = st.builds(
        lambda s, i, f, e: s + i + "." + f + e,
        sign, int_digits, frac_digits, exp,
    )
    # deviations: trailing dot, leading dot
    trailing_dot = st.builds(lambda s, i, e: s + i + "." + e, sign, int_digits, exp)
    leading_dot = st.builds(lambda s, f, e: s + "." + f + e, sign, frac_digits, exp)
    huge_exp = st.builds(lambda s, i, f: s + i + "." + f + "e309", sign, int_digits, frac_digits)

    return st.one_of(
        well_formed,
        trailing_dot,
        leading_dot,
        huge_exp,
        st.just("1e309"),
        st.just("-1e309"),
        st.just("0.0"),
        st.just("-0.0"),
    )

_inf_nan = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

_floating_point = st.one_of(_float(), _inf_nan)

_boolean = st.sampled_from(["true", "false"])

# ---------------------------------------------------------------------------
# Date-times
# ---------------------------------------------------------------------------

def _two_digits():
    return st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)

def _year():
    return st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)

_full_date = st.builds(
    lambda y, m, d: "%s-%s-%s" % (y, m, d),
    _year(), _two_digits(), _two_digits(),
)

_partial_time = st.builds(
    lambda h, m, s, f: "%s:%s:%s%s" % (h, m, s, f),
    _two_digits(), _two_digits(), _two_digits(),
    st.one_of(st.just(""), st.lists(st.sampled_from(_digits), min_size=1, max_size=6)
              .map(lambda ds: "." + "".join(ds))),
)

_offset = st.one_of(
    st.just("Z"),
    st.builds(lambda s, h, m: "%s%s:%s" % (s, h, m),
              st.sampled_from(["+", "-"]), _two_digits(), _two_digits()),
)

_delim = st.sampled_from(["T", "t", " "])

_offset_date_time = st.builds(
    lambda d, delim, t, off: "%s%s%s%s" % (d, delim, t, off),
    _full_date, _delim, _partial_time, _offset,
)

_local_date_time = st.builds(
    lambda d, delim, t: "%s%s%s" % (d, delim, t),
    _full_date, _delim, _partial_time,
)

_local_date = _full_date
_local_time = _partial_time

_date_time = st.one_of(
    _offset_date_time, _local_date_time, _local_date, _local_time,
)

# ---------------------------------------------------------------------------
# Strings
# ---------------------------------------------------------------------------

_basic_string = st.lists(_basic_string_fragment(), max_size=10).map(
    lambda xs: '"' + "".join(xs) + '"'
)

_literal_string = st.lists(_literal_string_body_char(), max_size=10).map(
    lambda xs: "'" + "".join(xs) + "'"
)

_ml_basic_string = st.lists(
    st.one_of(_ml_basic_string_body_char(), _escapes, st.just("\\\n")),
    max_size=12,
).map(lambda xs: '"""' + "".join(xs) + '"""')

_ml_literal_string = st.lists(_ml_literal_string_body_char(), max_size=12).map(
    lambda xs: "'''" + "".join(xs) + "'''"
)

_string = st.one_of(
    _basic_string, _literal_string, _ml_basic_string, _ml_literal_string,
    st.just('""'), st.just("''"),
)

# ---------------------------------------------------------------------------
# Recursive values: arrays and inline tables
# ---------------------------------------------------------------------------

def _scalar():
    return st.one_of(
        _string, _integer, _floating_point, _boolean, _date_time,
    )

def _value_strategy(draw_scalar, draw_array, draw_inline):
    return st.one_of(draw_scalar, draw_array, draw_inline)

def _array_elements(value):
    # values separated by comma, optional whitespace/newlines/comments
    sep = st.one_of(
        st.just(", "),
        st.just(","),
        st.just(",\n"),
        st.just(" ,\n  "),
        st.just(",\n# comment\n"),
    )
    return st.lists(
        st.tuples(sep, value).map(lambda t: t[0] + t[1]),
        max_size=4,
    )

def _make_array(value):
    def build(inner):
        elems = _array_elements(value)
        return st.one_of(
            st.just("[]"),
            st.just("[ ]"),
            st.just("[\n]"),
            elems.map(lambda xs: "[" + "".join(xs) + "]"),
            elems.map(lambda xs: "[" + "".join(xs) + ",]"),
            elems.map(lambda xs: "[\n" + "".join(xs) + "\n]"),
            st.tuples(st.just("["), inner, st.just("]")).map(lambda t: t[0] + t[1] + t[2]),
        )
    return build

def _make_inline_table(value, key):
    def build(inner):
        def entry(k):
            return st.tuples(k, value).map(lambda t: t[0] + " = " + t[1])
        pairs = st.lists(
            st.tuples(entry(key), st.just(", ")).map(lambda t: t[0] + t[1]),
            max_size=3,
        )
        return st.one_of(
            st.just("{}"),
            st.just("{ }"),
            pairs.map(lambda xs: "{" + "".join(xs) + "}"),
            pairs.map(lambda xs: "{" + "".join(xs) + ",}"),
            st.tuples(st.just("{"), inner, st.just("}")).map(lambda t: t[0] + t[1] + t[2]),
        )
    return build

# Build the recursive value strategy.
_value = st.recursive(
    _scalar(),
    lambda children: st.one_of(
        _make_array(children)(children),
        _make_inline_table(children, _key)(children),
    ),
    max_leaves=20,
)

# A separate deep-nesting focus: arrays nested up to ~2000 levels.
def _deep_array_value():
    depth = st.integers(min_value=1500, max_value=2048)
    inner = st.one_of(_scalar(), st.just("[]"))
    return st.builds(
        lambda d, v: "[" * d + v + "]" * d,
        depth, inner,
    )

def _deep_inline_value():
    depth = st.integers(min_value=100, max_value=1500)
    return st.builds(
        lambda d: "{" + ("a = " * 0) + "a = " + "{" * 0 + "" + "}" * 0 + "}",
        depth,
    )

# ---------------------------------------------------------------------------
# Document structure: key/value lines, tables, arrays of tables
# ---------------------------------------------------------------------------

def _comment():
    return st.one_of(
        st.just(""),
        st.lists(
            st.characters(blacklist_characters="\n\x00", blacklist_categories=()),
            max_size=12,
        ).map(lambda xs: "#" + "".join(xs)),
    )

def _line_ending():
    return st.sampled_from(["\n", "\r\n", "\n", "\n"])

def _key_value_line():
    return st.tuples(_key, _value, _comment(), _line_ending()).map(
        lambda t: t[0] + " = " + t[1] + t[2] + t[3]
    )

def _table_header():
    return st.tuples(
        st.just("["), _key, st.just("]"), _comment(), _line_ending()
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])

def _array_table_header():
    return st.tuples(
        st.just("[["), _key, st.just("]]"), _comment(), _line_ending()
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4])

def _empty_table():
    return st.tuples(st.just("["), _key, st.just("]"), _line_ending()).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )

def _expression():
    return st.one_of(
        _key_value_line(),
        _table_header(),
        _array_table_header(),
        _comment().map(lambda c: c + "\n"),
        st.just("\n"),
    )

def _document():
    return st.lists(_expression(), max_size=8).map(lambda xs: "".join(xs))

# ---------------------------------------------------------------------------
# Malformed / near-valid inputs
# ---------------------------------------------------------------------------

def _malformed():
    return st.one_of(
        # unterminated basic string
        st.just('a = "unterminated'),
        st.just('a = "x\\'),
        # unterminated literal string
        st.just("a = 'unterminated"),
        # unterminated multiline
        st.just('a = """abc'),
        st.just("a = '''abc"),
        # missing equals
        st.just("a 1"),
        st.just("a = "),
        st.just("= 1"),
        # doubled delimiters
        st.just("a = [[1]]"),
        st.just("a = {b = 1}}"),
        st.just("[t]]"),
        st.just("[[t]"),
        st.just("[t"),
        st.just("a = [1, 2"),
        st.just("a = {b = 1"),
        # stray tokens
        st.just("a = @"),
        st.just("a = 1 2"),
        st.just("a = true false"),
        st.just("@ = 1"),
        st.just("a = 1\n@"),
        # newline inside inline table (rejected)
        st.just("a = {b = 1,\nc = 2}"),
        st.just("a = {\nb = 1}"),
        # invalid escape
        st.just('a = "\\q"'),
        # value on next line
        st.just("a =\n1"),
        # duplicate keys
        st.just("a = 1\na = 2"),
        st.just("[t]\na = 1\n[t]\nb = 2"),
        st.just("[[t]]\n[[t]]\n[t]"),
        # non-ASCII bare key
        st.just("caf\u00e9 = 1"),
        # bare key with invalid char
        st.just("a.b c = 1"),
        st.just("a$ = 1"),
        # empty key
        st.just(" = 1"),
        st.just("= 1"),
        # doubled comma
        st.just("a = [1,,2]"),
        st.just("a = {b = 1,, c = 2}"),
        # missing comma in array
        st.just("a = [1 2]"),
        # trailing junk after value
        st.just("a = 1 junk"),
        st.just("a = 1 # ok\njunk"),
    )

# ---------------------------------------------------------------------------
# Compose final strategy
# ---------------------------------------------------------------------------

def _edge_case_documents():
    return st.one_of(
        st.just(""),
        st.just("\n"),
        st.just("# only a comment\n"),
        st.just("# comment without newline"),
        st.just("[t]\n"),
        st.just("[[a]]\n"),
        st.just('"" = 1\n'),
        st.just("a = 007\n"),
        st.just("a = 1.\n"),
        st.just("a = .5\n"),
        st.just("a = 1979-02-30\n"),
        st.just("a = {b = 1,}\n"),
        st.just('a = "x\x01y"\n'),
        st.just("# control \x01 in comment\n"),
        st.just("a = 1_000\n"),
        st.just("a = 1e309\n"),
        st.just("a = inf\n"),
        st.just("a = -nan\n"),
        st.just("a = 0x1_F\n"),
        st.just("a = 0o7_7\n"),
        st.just("a = 0b1_0\n"),
        st.just("a = 1979-05-27 07:32:00Z\n"),
        st.just("a = 07:32:00.999\n"),
        st.just("a = 1979-05-27T07:32:00\n"),
        st.just("a = 1979-05-27\n"),
        st.just("a = [1, 'two', 3.0, true]\n"),
        st.just("a = []\n"),
        st.just("a = {}\n"),
        st.just("a = { }\n"),
        st.just("a = {b = {c = {d = 1}}}\n"),
        st.just("a = [[[[1]]]]\n"),
        st.just("a = [\n  1,\n  # comment\n  2,\n]\n"),
        st.just("a = '''\nmulti\nline'''\n"),
        st.just('a = """\nmulti\\\nline"""\n'),
        st.just('a = "\\u0000"\n'),
        st.just('a = "\\U0001F600"\n'),
        st.just("a.b.c = 1\n"),
        st.just("[a.b.c]\nd = 1\n"),
        st.just("[[a.b]]\n"),
        st.just("a = 1"),  # no trailing newline
        st.just("a = \t1\t\n"),
        st.just("a\t=\t1\n"),
        st.just("\ta = 1\n"),
        st.just("a = 1\r\n"),
        _deep_array_value(),
    )

# NEW: additional structured generators to broaden coverage of the grammar.
def _structured_documents():
    # A table followed by several key/value lines, optionally with comments.
    body = st.lists(_key_value_line(), min_size=1, max_size=6).map(lambda xs: "".join(xs))
    header = st.one_of(_table_header(), _array_table_header())
    return st.tuples(header, body).map(lambda t: t[0] + t[1])

def _nested_arrays_of_tables():
    # [[a]] followed by [[a.b]] and key/values.
    def build(k1, k2, kv):
        return "[[%s]]\n[[%s]]\n%s" % (k1, k2, kv)
    return st.builds(
        build,
        _simple_key,
        _dotted_key(),
        st.lists(_key_value_line(), min_size=0, max_size=4).map(lambda xs: "".join(xs)),
    )

def _multiline_string_documents():
    # Documents exercising multiline strings with newlines / escapes.
    return st.builds(
        lambda k, s: "%s = %s\n" % (k, s),
        _simple_key,
        st.one_of(_ml_basic_string, _ml_literal_string),
    )

def _comment_heavy_documents():
    # Interleave comments and blank lines with key/value lines.
    parts = st.one_of(
        _key_value_line(),
        _comment().map(lambda c: c + "\n"),
        st.just("\n"),
        st.just("\r\n"),
    )
    return st.lists(parts, min_size=1, max_size=10).map(lambda xs: "".join(xs))

def _unicode_heavy_documents():
    # Strings and keys with high unicode code points.
    high_char = st.integers(min_value=0x80, max_value=0x10FFFF).map(chr)
    body = st.lists(high_char, min_size=1, max_size=8).map("".join)
    return st.builds(
        lambda k, b: '%s = "%s"\n' % (k, b),
        _simple_key,
        body,
    )

def _dotted_key_documents():
    # Deep dotted keys and tables.
    return st.builds(
        lambda k, v: "%s = %s\n" % (k, v),
        st.lists(_simple_key, min_size=2, max_size=6).map(lambda xs: ".".join(xs)),
        _value,
    )

# IMPROVEMENT: mutation-based fuzzing. Take a valid document and apply a small
# number of random byte-level mutations (insert/delete/replace/duplicate) to
# produce near-valid inputs that exercise error-recovery paths in the parser.
_mutation_chars = (
    _ascii_letters + _digits + "[]{}=,.\"'#\n\r\t \\_-+:@$"
)

def _mutate(text):
    # Draw a small list of mutation operations and apply them left-to-right.
    ops = st.lists(
        st.tuples(
            st.sampled_from("idr"),
            st.integers(min_value=0, max_value=max(1, len(text))),
            st.sampled_from(_mutation_chars),
        ),
        min_size=1,
        max_size=6,
    )
    return ops.map(lambda seq: _apply_mutations(text, seq))

def _apply_mutations(text, seq):
    out = text
    for kind, pos, ch in seq:
        if kind == "i":
            p = min(pos, len(out))
            out = out[:p] + ch + out[p:]
        elif kind == "d":
            if out:
                p = min(pos, len(out) - 1)
                out = out[:p] + out[p + 1:]
        else:  # replace
            if out:
                p = min(pos, len(out) - 1)
                out = out[:p] + ch + out[p + 1:]
    return out

def _mutated_documents():
    base = st.one_of(
        _edge_case_documents(),
        _structured_documents(),
        _dotted_key_documents(),
        _document(),
    )
    return base.flatmap(_mutate)

# IMPROVEMENT: structured "table + key/values + array-of-tables" documents that
# exercise correct table/array-of-tables semantics (redefinition, ordering,
# interleaving) that the parser must track.
def _table_structure_documents():
    def build(parts):
        return "".join(parts)
    part = st.one_of(
        _table_header(),
        _array_table_header(),
        _key_value_line(),
        _comment().map(lambda c: c + "\n"),
        st.just("\n"),
    )
    return st.lists(part, min_size=1, max_size=10).map(build)

# IMPROVEMENT: generate documents with a shared key used across tables to
# stress duplicate-key and table-merge semantics.
def _shared_key_documents():
    def build(k, n):
        lines = ["[t%d]\n%s = %d\n" % (i, k, i) for i in range(n)]
        return "".join(lines)
    return st.builds(
        build,
        _simple_key,
        st.integers(min_value=1, max_value=5),
    )

# IMPROVEMENT (the one change): a structured document generator that builds
# realistic, mostly-valid TOML documents by composing a sequence of sections
# (table headers, array-of-tables headers, and key/value lines) while sharing
# key names and nested dotted keys across sections. This stresses the parser's
# table-state tracking, dotted-key resolution, and duplicate/redefinition
# detection far more than purely random fragments, while still producing a
# wide variety of inputs.
def _realistic_documents():
    def build(parts):
        return "".join(parts)

    def _section():
        # A section is a header (table or array-of-tables) with a shared
        # dotted key, followed by a handful of key/value lines that reuse
        # simple keys and dotted keys.
        header = st.one_of(_table_header(), _array_table_header())
        shared_kv = st.builds(
            lambda k, v: "%s = %s\n" % (k, v),
            _key,
            _value,
        )
        body = st.lists(
            st.one_of(shared_kv, _key_value_line(), _comment().map(lambda c: c + "\n")),
            min_size=0,
            max_size=5,
        ).map(lambda xs: "".join(xs))
        return st.tuples(header, body).map(lambda t: t[0] + t[1])

    leading = st.lists(
        st.one_of(_key_value_line(), _comment().map(lambda c: c + "\n"), st.just("\n")),
        min_size=0,
        max_size=4,
    ).map(lambda xs: "".join(xs))
    sections = st.lists(_section(), min_size=1, max_size=5).map(lambda xs: "".join(xs))
    return st.tuples(leading, sections).map(lambda t: t[0] + t[1])

strategy = st.one_of(
    _edge_case_documents(),
    _malformed(),
    _document(),
    _deep_array_value(),
    _structured_documents(),
    _nested_arrays_of_tables(),
    _multiline_string_documents(),
    _comment_heavy_documents(),
    _unicode_heavy_documents(),
    _dotted_key_documents(),
    _mutated_documents(),
    _table_structure_documents(),
    _shared_key_documents(),
    _realistic_documents(),
    st.tuples(
        _document(),
        st.one_of(_malformed(), _key_value_line(), st.just("")),
    ).map(lambda t: t[0] + t[1]),
)
```