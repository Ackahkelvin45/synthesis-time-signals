```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(t):
    return "".join(t)

# ---------- keys ----------

_unquoted_key_chars = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)

_unquoted_key = st.text(_unquoted_key_chars, min_size=1, max_size=12)

_basic_key_esc = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_unicode_esc = st.integers(0, 0xFFFF).map(lambda n: "\\u%04X" % n)
_exunicode_esc = st.integers(0, 0x10FFFF).map(lambda n: "\\U%08X" % n)

_basic_key_body = st.one_of(
    st.text(st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)), max_size=8),
    _basic_key_esc,
    _unicode_esc,
    _exunicode_esc,
)

_basic_quoted_key = st.lists(_basic_key_body, max_size=4).map(lambda parts: '"' + "".join(parts) + '"')

_literal_quoted_key = st.text(
    st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)), max_size=8
).map(lambda s: "'" + s + "'")

_simple_key = st.one_of(_unquoted_key, _basic_quoted_key, _literal_quoted_key)

_dotted_key = st.lists(_simple_key, min_size=2, max_size=3).map(lambda ks: ".".join(ks))

_key = st.one_of(_simple_key, _dotted_key)

# ---------- strings ----------

_str_esc = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_basic_char = st.one_of(
    st.text(st.characters(blacklist_characters='\\"\n\r', blacklist_categories=("Cs",)), max_size=6),
    _str_esc,
    _unicode_esc,
    _exunicode_esc,
    st.just("\\u0000"),
)

_basic_string = st.lists(_basic_char, max_size=5).map(lambda p: '"' + "".join(p) + '"')

_literal_string = st.text(
    st.characters(blacklist_characters="'\n\r", blacklist_categories=("Cs",)), max_size=8
).map(lambda s: "'" + s + "'")

_ml_basic_char = st.one_of(
    st.text(st.characters(blacklist_characters='\\"', blacklist_categories=("Cs",)), max_size=6),
    _str_esc,
    _unicode_esc,
    st.just("\\\n"),
    st.just('"'),
    st.just('""'),
)

_ml_basic_string = st.lists(_ml_basic_char, max_size=4).map(lambda p: '"""' + "".join(p) + '"""')

_ml_literal_char = st.one_of(
    st.text(st.characters(blacklist_characters="'", blacklist_categories=("Cs",)), max_size=6),
    st.just("'"),
    st.just("''"),
    st.just("\n"),
)

_ml_literal_string = st.lists(_ml_literal_char, max_size=4).map(lambda p: "'''" + "".join(p) + "'''")

_string = st.one_of(_basic_string, _literal_string, _ml_basic_string, _ml_literal_string)

# ---------- integers ----------

_dec_int = st.one_of(
    st.integers(-(10**30), 10**30).map(str),
    st.just("007"),
    st.just("0"),
    st.just("+0"),
    st.just("-0"),
    st.integers(0, 10**40).map(str),
    st.just("1_000"),
    st.just("9" * 50),
)

_hex_int = st.one_of(
    st.integers(0, 2**64).map(lambda n: "0x%X" % n),
    st.just("0xdeadBEEF"),
    st.just("0x0"),
    st.just("0x1_2_3"),
)

_oct_int = st.one_of(
    st.integers(0, 2**64).map(lambda n: "0o%o" % n),
    st.just("0o0"),
    st.just("0o7_7"),
)

_bin_int = st.one_of(
    st.integers(0, 2**64).map(lambda n: "0b" + bin(n)[2:]),
    st.just("0b0"),
    st.just("0b1_0_1"),
)

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

# ---------- floats ----------

_float = st.one_of(
    st.integers(-(10**20), 10**20).map(str),
    st.sampled_from(["1.", ".5", "0.0", "-0.0", "+1.5", "1e309", "1e-309", "1E+10",
                     "6.626e-34", "1_000.5", "3.14e1_0", "1.5e-3"]),
    st.just("inf"), st.just("-inf"), st.just("+inf"),
    st.just("nan"), st.just("-nan"), st.just("+nan"),
    st.integers(-(10**10), 10**10).map(lambda n: "%d.%d" % (n, abs(n) % 1000)),
)

# ---------- booleans ----------

_bool = st.sampled_from(["true", "false"])

# ---------- date-times ----------

_date = st.one_of(
    st.just("1979-05-27"),
    st.just("1979-02-30"),
    st.just("0000-00-00"),
    st.tuples(st.integers(0, 9999), st.integers(0, 99), st.integers(0, 99)).map(
        lambda t: "%04d-%02d-%02d" % t
    ),
)

_time = st.one_of(
    st.just("07:32:00"),
    st.just("00:00:00.0"),
    st.just("23:59:59.999999"),
    st.tuples(st.integers(0, 99), st.integers(0, 99), st.integers(0, 99)).map(
        lambda t: "%02d:%02d:%02d" % t
    ),
)

_offset = st.sampled_from(["Z", "z", "+00:00", "-07:00", "+23:59"])

_offset_date_time = st.one_of(
    st.tuples(_date, st.sampled_from(["T", "t", " "]), _time, _offset).map(_join),
    st.just("1979-05-27T07:32:00Z"),
    st.just("1979-05-27 07:32:00Z"),
)

_local_date_time = st.tuples(_date, st.sampled_from(["T", "t", " "]), _time).map(_join)

_local_date = _date
_local_time = _time

_date_time = st.one_of(_offset_date_time, _local_date_time, _local_date, _local_time)

# ---------- recursive values (arrays, inline tables) ----------

def _value_strat(children):
    return st.one_of(
        _string,
        _integer,
        _float,
        _bool,
        _date_time,
        children,
    )

def _array_of(children):
    # multiline arrays with comments and trailing commas
    def build(vals):
        inner = ", ".join(vals)
        sep = st.sampled_from(["\n", "\n# c\n", " ", "\n\t"])
        return inner
    return st.lists(children, max_size=4).map(lambda vs: "[" + ", ".join(vs) + "]")

def _inline_table_of(children):
    def build(pairs):
        return "{" + ", ".join(pairs) + "}"
    return st.lists(
        st.tuples(_key, children).map(lambda t: t[0] + " = " + t[1]),
        max_size=3,
    ).map(build)

_container = st.recursive(
    st.nothing(),
    lambda children: st.one_of(_array_of(children), _inline_table_of(children)),
    max_leaves=4,
)

# Deep nesting band: 1500..2048 levels of arrays
_deep_array = st.integers(1500, 2048).map(lambda n: "[" * n + "]" * n)

_value = st.one_of(
    _string,
    _integer,
    _float,
    _bool,
    _date_time,
    _container,
    _deep_array,
)

# ---------- statements ----------

_comment_text = st.text(
    st.characters(blacklist_characters="\n", blacklist_categories=("Cs",)), max_size=10
)
_comment = st.one_of(
    st.just(""),
    _comment_text.map(lambda s: "#" + s),
    st.just("# \x01 control"),
)

_key_value = st.tuples(_key, _value, _comment).map(
    lambda t: t[0] + " = " + t[1] + ((" " + t[2]) if t[2] else "")
)

_standard_table = st.tuples(_key, _comment).map(
    lambda t: "[" + t[0] + "]" + ((" " + t[1]) if t[1] else "")
)

_array_table = st.tuples(_key, _comment).map(
    lambda t: "[[" + t[0] + "]]" + ((" " + t[1]) if t[1] else "")
)

_expression = st.one_of(_key_value, _standard_table, _array_table, _comment)

_nl = st.sampled_from(["\n", "\r\n", "\n\n"])

_document = st.lists(_expression, max_size=6).map(lambda lines: "\n".join(lines))

# ---------- malformed variants ----------

def _mutate(s):
    return st.sampled_from([
        s[:-1] if s else s,
        s + "]",
        s + "}",
        s.replace("=", "==", 1),
        s + " stray",
        s.replace('"', "", 1),
        "[" + s,
        s + "\n= 1",
    ])

_malformed = st.one_of(
    _key_value.map(lambda s: s + " stray"),
    _key_value.map(lambda s: s.replace("=", "==", 1)),
    _key_value.map(lambda s: s + "]"),
    _string.map(lambda s: s[:-1]),
    st.just('a = "unterminated'),
    st.just("a = [1, 2"),
    st.just("a = {b = 1"),
    st.just("[t"),
    st.just("[[t]"),
    st.just("a = 1\n\nb = = 2"),
    st.just("= 1"),
    st.just("a = \n1"),
    st.just("a = {b = 1\n}"),
    st.just('a = "\\q"'),
    st.just("ключ = 1"),
)

# ---------- top-level strategy ----------

# Structured documents with tables, key-values, and nested containers to
# exercise more parser branches (table headers, dotted keys, value types).
_structured_document = st.lists(
    st.one_of(
        _standard_table,
        _array_table,
        _key_value,
        _comment,
    ),
    min_size=1,
    max_size=10,
).map(lambda lines: "\n".join(lines))

# Multi-line arrays / inline tables with comments and trailing commas,
# including whitespace/newline variations, to hit more container branches.
_multiline_array = st.lists(
    st.one_of(
        _value,
        _comment.map(lambda c: c if c else "# c"),
    ),
    max_size=5,
).map(lambda vs: "[\n" + ",\n".join(vs) + ",\n]")

_multiline_inline = st.lists(
    st.tuples(_key, _value).map(lambda t: t[0] + " = " + t[1]),
    max_size=4,
).map(lambda ps: "{\n" + ",\n".join(ps) + ",\n}")

_nested_container = st.one_of(
    _multiline_array,
    _multiline_inline,
    st.tuples(_key, _multiline_array).map(lambda t: t[0] + " = " + t[1]),
    st.tuples(_key, _multiline_inline).map(lambda t: t[0] + " = " + t[1]),
)

# Table-header / array-of-tables sequences with nested content and dotted keys.
_table_sequence = st.lists(
    st.one_of(
        st.tuples(_standard_table, _key_value).map(lambda t: t[0] + "\n" + t[1]),
        st.tuples(_array_table, _key_value).map(lambda t: t[0] + "\n" + t[1]),
        st.tuples(_array_table, _array_table).map(lambda t: t[0] + "\n" + t[1]),
        st.tuples(_dotted_key, _value).map(lambda t: t[0] + " = " + t[1]),
    ),
    min_size=1,
    max_size=5,
).map(lambda lines: "\n".join(lines))

# NEW: whitespace / comment / newline-focused documents to exercise lexer
# branches (CRLF handling, trailing whitespace, blank lines, comments in
# odd positions, BOM-ish prefixes) that the current corpus under-covers.
_ws = st.sampled_from(["", " ", "\t", "  ", "\r", "\r\n", "\r\r\n", "\n", "\n\n", "\n\t\n"])
_ws_doc = st.lists(
    st.one_of(
        _ws,
        _comment.map(lambda c: c if c else "#"),
        st.tuples(_ws, _key_value, _ws).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(_ws, _standard_table, _ws).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(_ws, _array_table, _ws).map(lambda t: t[0] + t[1] + t[2]),
        st.tuples(_ws, _dotted_key, _ws, st.just("="), _ws, _value, _ws).map(
            lambda t: "".join(t)
        ),
    ),
    min_size=1,
    max_size=8,
).map(lambda parts: "".join(parts))

# NEW: explicit edge-case literals targeting branches likely missed:
# empty keys, bare keys with special chars, mixed table nesting, CRLF,
# control chars in comments, and unusual-but-valid forms.
_edge_cases = st.sampled_from([
    "\ufeffa = 1",
    "a.b.c = 1",
    "a . b . c = 1",
    '"a.b" = 1',
    "'a.b' = 1",
    "[ a . b ]",
    "[[ a . b ]]",
    "[a]\n[b]\n[a]",
    "[a.b]\n[a]\n[a.b.c]",
    "a = 1\r\nb = 2\r\n",
    "a = 1\rb = 2\r",
    "#\n#\n#\n",
    "a = 1 # trailing",
    "a = 1#no-space",
    "a = \"x\" # c\n",
    "a = [ ]",
    "a = [\n]",
    "a = [\n\n]",
    "a = [,]",
    "a = { }",
    "a = {\n}",
    "a = {,}",
    "a = true",
    "a = false",
    "a = 0x",
    "a = 0o",
    "a = 0b",
    "a = 0x_",
    "a = 1__2",
    "a = _1",
    "a = 1_",
    "a = .",
    "a = 1.",
    "a = .1",
    "a = 1.e1",
    "a = 1e",
    "a = 1e+",
    "a = +",
    "a = -",
    "a = 1979-05-27T",
    "a = 1979-05-27T07:32:00.",
    "a = 1979-05-27T07:32:00+",
    "a = 1979-05-27T07:32:00+00",
    "a = 1979-05-27T07:32:00+00:",
    "a = 1979-05-27T07:32:00+00:00:00",
    "a = 1979-05-27T07:32",
    "a = 07:32",
    "a = 07",
    "a = 1979-05-27Z",
    "\n\n\n",
    "\r\n\r\n",
    "\t\t",
    "  \n  ",
    "a = \"\"\"\"\"\"",
    "a = ''''''",
    "a = \"\"\"\\\n\"\"\"",
    "a = \"\"\"a\\\n   b\"\"\"",
    "a = '''\n'''",
    "a = \"\\uD800\"",
    "a = \"\\uDFFF\"",
    "a = \"\\U0010FFFF\"",
    "a = \"\\U00110000\"",
    "a = \"\\u12\"",
    "a = \"\\U1234567\"",
    "a = \"\\x41\"",
    "a = \"\\e\"",
    "a = \"\\ \"",
])

# NEW: exhaustive small-value matrices and structural combinations that
# exercise value dispatch, key parsing, and container handling across
# many value kinds within valid documents.
_value_kinds = st.sampled_from([
    "0", "-0", "+0", "1", "-1", "123456789012345678901234567890",
    "0x0", "0xFF", "0xdeadBEEF", "0o0", "0o17", "0b0", "0b1010",
    "1.0", "-1.5", "1e10", "1e-10", "inf", "-inf", "nan",
    "true", "false",
    "1979-05-27", "07:32:00", "1979-05-27T07:32:00Z",
    '""', "''", '"abc"', "'abc'", '"""x"""', "'''x'''",
    "[]", "{}", "[1, 2]", "{a = 1}",
])

_key_kinds = st.sampled_from([
    "a", "abc", "a-b", "a_b", "a.b", "a.b.c",
    '"a"', '"a b"', '"a\\tb"', "'a'", "'a b'",
    '"a.b"', "'a.b'",
])

_matrix_doc = st.lists(
    st.tuples(_key_kinds, st.just(" = "), _value_kinds).map(lambda t: "".join(t)),
    min_size=1,
    max_size=6,
).map(lambda lines: "\n".join(lines))

# NEW: table header + body matrix, exercising table state transitions
# and redefinition/extension paths.
_table_matrix = st.lists(
    st.one_of(
        st.tuples(st.sampled_from(["[", "[["]), _key_kinds,
                  st.sampled_from(["]", "]]"])).map(lambda t: "".join(t)),
        st.tuples(_key_kinds, st.just(" = "), _value_kinds).map(lambda t: "".join(t)),
    ),
    min_size=1,
    max_size=6,
).map(lambda lines: "\n".join(lines))

# NEW: multi-line string content variety to exercise ML string scanning
# (backslash-newline, embedded quotes, embedded newlines).
_ml_string_matrix = st.sampled_from([
    'a = """\n"""',
    'a = """\n\n"""',
    'a = """x\ny"""',
    'a = """x\\\ny"""',
    'a = """x\\\n   y"""',
    'a = """x\\"""',
    'a = """x""""',
    'a = """x"""""',
    'a = """x""""""',
    "a = '''\n'''",
    "a = '''x\ny'''",
    "a = '''x''''",
    "a = '''x'''''",
    "a = '''x''''''",
])

strategy = st.one_of(
    _document,
    _structured_document,
    _malformed,
    _nested_container,
    _table_sequence,
    _ws_doc,
    _edge_cases,
    _matrix_doc,
    _table_matrix,
    _ml_string_matrix,
    st.just(""),
    st.just("# only a comment"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
    st.just("a = []"),
    st.just("a = {}"),
    st.just("a = {b = 1,}"),
    st.just("a = [1, 2,]"),
    _deep_array,
)
```