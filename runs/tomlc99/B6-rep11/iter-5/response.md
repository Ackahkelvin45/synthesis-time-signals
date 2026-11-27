```python
import json
from hypothesis import strategies as st

# ---------- helpers ----------

def _join(t):
    return "".join(t)

def _join_with(sep):
    return lambda t: sep.join(t)

# ---------- scalar pieces ----------

_digits = st.characters(whitelist_categories=("Nd",), min_codepoint=0x30, max_codepoint=0x39)
_digit = st.sampled_from("0123456789")
_hexdigit = st.sampled_from("0123456789abcdefABCDEF")
_octdigit = st.sampled_from("01234567")
_bindigit = st.sampled_from("01")

_alpha = st.sampled_from("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
_unquoted_key_char = st.sampled_from(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)

# Non-ASCII / control bytes for inside strings (avoid raw NUL: \x00 forbidden).
_control_in_string = st.sampled_from(
    [chr(c) for c in list(range(1, 32)) + [127]]
)
_non_ascii = st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF).filter(
    lambda c: c != "\x00"
)

# ---------- strings ----------

_esc_simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_unicode_esc = st.integers(min_value=0, max_value=0xFFFF).map(
    lambda n: "\\u%04X" % n
)
_ex_unicode_esc = st.integers(min_value=0, max_value=0x10FFFF).map(
    lambda n: "\\U%08X" % n
)
_escape = st.one_of(_esc_simple, _unicode_esc, _ex_unicode_esc)

# inside basic string: printable ascii (no quote/backslash/newline), escapes,
# non-ascii, control chars, tabs.
_basic_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(
        lambda c: c not in '"\\'
    ),
    _escape,
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)

_basic_string_body = st.lists(_basic_char, max_size=12).map(_join)

basic_string = _basic_string_body.map(lambda b: '"' + b + '"')

# literal string: no single quote, no newline; raw controls allowed.
_literal_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "'"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_literal_string_body = st.lists(_literal_char, max_size=12).map(_join)
literal_string = _literal_string_body.map(lambda b: "'" + b + "'")

# multiline basic: allow newlines and escaped newlines, but not triple quote.
_ml_basic_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(
        lambda c: c not in '"\\'
    ),
    _escape,
    st.just("\\\n"),
    st.just("\\\r\n"),
    st.just("\n"),
    st.just("\r\n"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_ml_basic_body = st.lists(_ml_basic_char, max_size=12).map(_join)


def _ml_basic_ok(s):
    # avoid accidental early terminator """ inside body
    return '"""' not in s


ml_basic_string = _ml_basic_body.filter(_ml_basic_ok).map(
    lambda b: '"""' + b + '"""'
)

# multiline literal: anything except """ (single quote runs of 3 forbidden)
_ml_literal_char = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "'"),
    st.just("'"),
    st.just("\n"),
    st.just("\r\n"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_ml_literal_body = st.lists(_ml_literal_char, max_size=12).map(_join)


def _ml_literal_ok(s):
    return "'''" not in s


ml_literal_string = _ml_literal_body.filter(_ml_literal_ok).map(
    lambda b: "'''" + b + "'''"
)

any_string = st.one_of(
    basic_string, literal_string, ml_basic_string, ml_literal_string
)

# ---------- integers ----------

_sign = st.sampled_from(["", "+", "-"])

_dec_digits_plain = st.integers(min_value=0, max_value=10**30).map(str)
_dec_digits_big = st.integers(min_value=0, max_value=10**40).map(str)


def _with_underscores(digits):
    if len(digits) <= 1:
        return digits
    # insert underscores between some digits
    out = [digits[0]]
    for d in digits[1:]:
        out.append(d)
    return "".join(out)


_dec_int_simple = st.one_of(
    _digit,
    st.tuples(_digit, _digit).map(_join),
    _dec_digits_plain,
    _dec_digits_big,
    st.just("007"),
    st.just("0"),
)
_dec_int = st.tuples(_sign, _dec_int_simple).map(_join)

_hex_body = st.lists(_hexdigit, min_size=1, max_size=20).map(_join)
_hex_int = _hex_body.map(lambda b: "0x" + b)

_oct_body = st.lists(_octdigit, min_size=1, max_size=20).map(_join)
_oct_int = _oct_body.map(lambda b: "0o" + b)

_bin_body = st.lists(_bindigit, min_size=1, max_size=20).map(_join)
_bin_int = _bin_body.map(lambda b: "0b" + b)

any_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

# ---------- floats ----------

_exp_part = st.tuples(
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.integers(min_value=0, max_value=999).map(str),
).map(_join)

_frac_part = st.tuples(
    st.just("."),
    st.integers(min_value=0, max_value=10**12).map(str),
).map(_join)

_float_forms = st.one_of(
    # DEC_INT EXP
    st.tuples(_dec_int_simple, _exp_part).map(_join),
    # DEC_INT FRAC EXP?
    st.tuples(
        _dec_int_simple,
        _frac_part,
        st.one_of(st.just(""), _exp_part),
    ).map(_join),
    # deviations: 1. and .5
    st.tuples(_dec_int_simple, st.just(".")).map(_join),
    st.tuples(st.just("."), _dec_int_simple).map(_join),
    st.just("1e309"),
    st.just("-1e309"),
)

_float_signed = st.tuples(st.sampled_from(["", "+", "-"]), _float_forms).map(_join)

_inf_nan = st.one_of(
    st.just("inf"),
    st.just("+inf"),
    st.just("-inf"),
    st.just("nan"),
    st.just("+nan"),
    st.just("-nan"),
)

any_float = st.one_of(_float_signed, _inf_nan)

# ---------- booleans ----------

any_bool = st.sampled_from(["true", "false"])

# ---------- date-times ----------

_year = st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)
_month = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_day = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_hour = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_minute = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_second = st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)
_secfrac = st.tuples(
    st.just("."), st.lists(_digit, min_size=1, max_size=9).map(_join)
).map(_join)

_full_date = st.tuples(_year, st.just("-"), _month, st.just("-"), _day).map(_join)
_partial_time = st.tuples(
    _hour, st.just(":"), _minute, st.just(":"), _second,
    st.one_of(st.just(""), _secfrac),
).map(_join)
_delim = st.sampled_from(["T", "t", " "])
_offset = st.one_of(
    st.just("Z"),
    st.tuples(
        st.sampled_from(["+", "-"]), _hour, st.just(":"), _minute
    ).map(_join),
)
_full_time = st.tuples(_partial_time, _offset).map(_join)

_offset_datetime = st.tuples(_full_date, _delim, _full_time).map(_join)
_local_datetime = st.tuples(_full_date, _delim, _partial_time).map(_join)
_local_date = _full_date
_local_time = _partial_time

any_datetime = st.one_of(
    _offset_datetime, _local_datetime, _local_date, _local_time,
    st.just("1979-02-30"),  # calendar-invalid, accepted
    st.just("1979-05-27 07:32:00Z"),
)

# ---------- keys ----------

_unquoted_key = st.lists(_unquoted_key_char, min_size=1, max_size=10).map(_join)
_quoted_key = st.one_of(
    basic_string,
    literal_string,
    st.just('""'),
)
_simple_key = st.one_of(_quoted_key, _unquoted_key)
_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(
    lambda ks: ".".join(ks)
)
any_key = st.one_of(_simple_key, _dotted_key)

# ---------- recursive values (arrays, inline tables) ----------

# We build recursive structures with st.recursive.  Depth band ~1500-2048 is
# reachable via a separate deep-nesting generator; the recursive core keeps
# Hypothesis happy with moderate depth.

_comment_text = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E).filter(lambda c: c != "\n"),
    _non_ascii,
    _control_in_string,
    st.just("\t"),
)
_comment = st.lists(_comment_text, max_size=10).map(_join).map(lambda s: "#" + s)

# A leaf value (non-recursive)
_leaf_value = st.one_of(
    any_string, any_integer, any_float, any_bool, any_datetime
)


def _array_from(elem_st):
    # array with optional comments/newlines, optional trailing comma
    def build(elems):
        # elems: list of (value, sep)
        parts = ["["]
        for i, v in enumerate(elems):
            if i > 0:
                parts.append(",")
            parts.append(v)
        parts.append("]")
        return "".join(parts)

    return st.lists(elem_st, max_size=5).map(build)


# inline table
def _inline_table_from(key_st, val_st):
    def build(pairs):
        body = ", ".join("%s = %s" % (k, v) for (k, v) in pairs)
        return "{" + body + "}"

    return st.lists(st.tuples(key_st, val_st), max_size=4).map(build)


def _recursive_value():
    return st.recursive(
        _leaf_value,
        lambda children: st.one_of(
            # arrays
            st.lists(
                st.one_of(children, _comment),
                max_size=5,
            ).map(lambda items: "[" + ", ".join(items) + "]"),
            # inline tables
            st.lists(
                st.tuples(any_key, children), max_size=4
            ).map(lambda pairs: "{" + ", ".join(
                "%s = %s" % (k, v) for (k, v) in pairs) + "}"),
        ),
        max_leaves=20,
    )


any_value = _recursive_value()

# ---------- deep nesting (depth in 1500-2048 band) ----------

_deep_depth = st.integers(min_value=1500, max_value=2048)


def _deep_array(depth):
    return "[" * depth + "]" * depth


def _deep_inline(depth):
    # nested inline tables: {a={a={...}}}
    return "{a=" * depth + "1" + "}" * depth


deep_nesting = st.one_of(
    _deep_depth.map(_deep_array),
    _deep_depth.map(_deep_inline),
)

# ---------- documents ----------

_line_comment = _comment
_blank = st.just("")
_ws = st.sampled_from(["", " ", "\t", "  "])

_key_value = st.tuples(
    st.one_of(any_key, st.just('""')),
    _ws,
    st.just("="),
    _ws,
    any_value,
    st.one_of(st.just(""), st.tuples(_ws, _line_comment).map(_join)),
).map(_join)

_standard_table = st.tuples(
    st.just("["), any_key, st.just("]")
).map(_join)

_array_table = st.tuples(
    st.just("[["), any_key, st.just("]]")
).map(_join)

_expression = st.one_of(
    _key_value,
    _standard_table,
    _array_table,
    _line_comment,
    _blank,
)

_nl = st.sampled_from(["\n", "\r\n"])


def _document(exprs):
    if not exprs:
        return ""
    sep = "\n"
    return sep.join(exprs)


_document = st.lists(_expression, min_size=0, max_size=8).map(_document)

# malformed variants: one missing/doubled delimiter, unterminated string, stray token
_malformed = st.one_of(
    # unterminated basic string
    st.tuples(st.just("a = "), basic_string.map(lambda s: s[:-1])).map(_join),
    # unterminated literal string
    st.tuples(st.just("a = "), literal_string.map(lambda s: s[:-1])).map(_join),
    # missing closing bracket on table
    st.tuples(st.just("["), any_key).map(_join),
    # doubled bracket
    st.tuples(st.just("[["), any_key, st.just("]")).map(_join),
    # missing '=' in kv
    st.tuples(any_key, st.just(" "), any_value).map(_join),
    # stray token
    st.sampled_from(["@", "=", "]", "}", ",", "a = @", "a = ]", "a = }", "= 1"]),
    # value on next line
    st.tuples(any_key, st.just(" =\n"), any_value).map(_join),
    # newline in inline table
    st.tuples(
        st.just("{a = "), any_value, st.just("\nb = 1}")
    ).map(_join),
    # invalid escape
    st.just('a = "\\q"'),
    # non-ascii bare key
    st.tuples(
        st.characters(min_codepoint=0x80, max_codepoint=0x2FFF), st.just(" = 1")
    ).map(_join),
)

# ---------- top-level strategy ----------

def _assemble(parts):
    return "".join(parts)


# Fuzz-specific malformed constructs that exercise parser edge cases:
# duplicate keys, table redefinition, leading zeros, bad date shapes,
# CR-only line endings, control chars in keys, mixed line endings,
# trailing garbage after value, deeply dotted keys.
_fuzz_edge = st.one_of(
    # duplicate key definitions (must be rejected)
    st.just("a = 1\na = 2"),
    st.just("[t]\na = 1\n[t]\nb = 2"),
    st.just("[[a]]\n[[a]]\n[a]"),
    # leading-zero integers (invalid in TOML)
    st.just("a = 0123"),
    st.just("a = -0x0"),
    # bad date shapes
    st.just("a = 1979-13-45T99:99:99Z"),
    st.just("a = 0000-00-00"),
    # CR-only / mixed line endings
    st.just("a = 1\rb = 2"),
    st.just("a = 1\r\nb = 2\nc = 3"),
    # trailing garbage after value
    st.just("a = 1 garbage"),
    st.just("a = truex"),
    # control char inside bare key
    st.tuples(
        st.just("a"), _control_in_string, st.just("b = 1")
    ).map(_join),
    # dotted key with empty segment
    st.just("a..b = 1"),
    st.just(".a = 1"),
    # empty array table / table
    st.just("[]"),
    st.just("[[]]"),
    # unterminated multiline string
    st.just('a = """unterminated'),
    st.just("a = '''unterminated"),
    # bare value with no key
    st.just("1"),
    # equals at start
    st.just("= 1"),
    # very long bare key
    st.lists(_unquoted_key_char, min_size=100, max_size=200).map(
        lambda ks: _join(ks) + " = 1"
    ),
    # hex/oct/bin with no digits
    st.just("a = 0x"),
    st.just("a = 0o"),
    st.just("a = 0b"),
    # float edge
    st.just("a = 1.e5"),
    st.just("a = .e5"),
    st.just("a = +"),
    # whitespace-only document
    st.just("   \n\t\n  "),
    # comment with CR
    st.just("# comment\r\na = 1"),
    # key = value with comment before newline
    st.just("a = 1 # trailing\r\nb = 2"),
)


# ---------- improved fuzz constructs ----------
# These target parser state-machine edge cases: delimiter interactions,
# whitespace/comment placement, string boundary conditions, numeric
# boundary conditions, and table-header structural oddities.

_improved_edge = st.one_of(
    # comments in unusual positions
    st.just("a = 1#c"),
    st.just("a = 1 #c\n#c2"),
    st.just("#c\n#c\n#c"),
    st.just("[t]#c\nx = 1"),
    st.just("[[t]]#c"),
    st.just("a = [1,#c\n2]"),
    st.just("a = {b = 1#c\n}"),
    # whitespace / newline interactions
    st.just("a = 1\n\n\n"),
    st.just("\n\na = 1"),
    st.just("a = [\n1,\n2,\n]"),
    st.just("a = [1,2,]"),
    st.just("a = [ , ]"),
    st.just("a = { }"),
    st.just("a = {,}"),
    st.just("a = {b = 1,}"),
    st.just("a = {b = 1 ,}"),
    # table header structural oddities
    st.just("[ t ]"),
    st.just("[ t . u ]"),
    st.just("[t.]"),
    st.just("[.t]"),
    st.just("[t..u]"),
    st.just("[[ t ]]"),
    st.just("[ [t]]"),
    st.just("[[t] ]"),
    st.just("[[t]]x"),
    st.just("[t]x"),
    st.just("[t] "),
    st.just("[t]\n[t]"),
    st.just("[t]\n[[t]]"),
    st.just("[[t]]\n[t]"),
    # string boundary conditions
    st.just('a = ""'),
    st.just("a = ''"),
    st.just('a = """"""'),
    st.just("a = ''''''"),
    st.just('a = """""'),
    st.just("a = '''''"),
    st.just('a = "\\""'),
    st.just('a = "\\\\"'),
    st.just('a = "\\u0000"'),
    st.just('a = "\\uD800"'),
    st.just('a = "\\U00110000"'),
    st.just('a = "\\x41"'),
    st.just('a = "\\ "'),
    st.just('a = """\n"""'),
    st.just("a = '''\n'''"),
    st.just('a = """\\\n"""'),
    # numeric boundary conditions
    st.just("a = 0"),
    st.just("a = -0"),
    st.just("a = +0"),
    st.just("a = 00"),
    st.just("a = 0.0"),
    st.just("a = -0.0"),
    st.just("a = 1_000"),
    st.just("a = 1__0"),
    st.just("a = _1"),
    st.just("a = 1_"),
    st.just("a = 0x_1"),
    st.just("a = 0x1_"),
    st.just("a = 0xFFFFFFFFFFFFFFFFFFFFFFFF"),
    st.just("a = 0o77777777777777777777"),
    st.just("a = 0b11111111111111111111111111111111"),
    st.just("a = 9223372036854775807"),
    st.just("a = 9223372036854775808"),
    st.just("a = -9223372036854775808"),
    st.just("a = 1e0"),
    st.just("a = 1E0"),
    st.just("a = 1e+0"),
    st.just("a = 1e-0"),
    st.just("a = 1.0e0"),
    st.just("a = 01.0"),
    st.just("a = 1.0.0"),
    # datetime boundary conditions
    st.just("a = 1979-05-27T07:32:00.999999999Z"),
    st.just("a = 1979-05-27T07:32:00.9999999999Z"),
    st.just("a = 1979-05-27T07:32:00+99:99"),
    st.just("a = 1979-05-27T07:32:00-00:00"),
    st.just("a = 1979-05-27T07:32:00Z "),
    st.just("a = 1979-05-27"),
    st.just("a = 07:32:00"),
    st.just("a = 07:32:00.5"),
    st.just("a = 1979-05-27T07:32:00"),
    st.just("a = 1979-05-27 07:32:00"),
    st.just("a = 1979-05-27t07:32:00"),
    st.just("a = 1979-05-27T07:32"),
    st.just("a = 1979-05-27T07"),
    # key edge cases
    st.just('"" = 1'),
    st.just("'' = 1"),
    st.just('"a b" = 1'),
    st.just("'a b' = 1"),
    st.just('"a"."b" = 1'),
    st.just("a.'b' = 1"),
    st.just("a . b = 1"),
    st.just("a. b = 1"),
    st.just("a .b = 1"),
    st.just("a.b.c.d.e = 1"),
    st.just("a = 1\nb = 2\nc = 3"),
    # bare values / structural
    st.just("true"),
    st.just("false"),
    st.just("[]"),
    st.just("{}"),
    st.just("[1,2,3]"),
    st.just("{a=1}"),
    st.just("a = b"),
    st.just("a = b.c"),
    st.just("a = 1 2"),
    st.just("a = 1,2"),
    st.just("a = 1\n2"),
    st.just("a = \n1"),
    st.just("a\n= 1"),
    st.just("a =\t1"),
    st.just("a = 1\t"),
    st.just("a = 1\nb"),
    st.just("a = 1\n[t]"),
    st.just("[t]\na = 1\n[u]\nb = 2"),
    st.just("[t.u]\na = 1"),
    st.just("[[t]]\na = 1\n[[t]]\nb = 2"),
    # BOM / unicode edge
    st.just("\ufeffa = 1"),
    st.just("a = \"\u00e9\""),
    st.just("a = '\u00e9'"),
    st.just("a = \"\U0001F600\""),
    st.just("\u00e9 = 1"),
    # long values
    st.lists(_digit, min_size=50, max_size=200).map(lambda ds: "a = " + _join(ds)),
    st.lists(_basic_char, min_size=50, max_size=200).map(
        lambda cs: 'a = "' + _join(cs) + '"'
    ),
    # adjacent constructs without separators
    st.just("a = 1[t]"),
    st.just("a = 1[[t]]"),
    st.just("a = 1b = 2"),
    st.just("[t][u]"),
    st.just("[[t]][[u]]"),
    st.just("a = [1][2]"),
    st.just("a = {b=1}{c=2}"),
    # trailing / leading junk
    st.just(" a = 1"),
    st.just("\ta = 1"),
    st.just("a = 1 "),
    st.just("a = 1\n "),
    st.just("a = 1\n\t"),
    st.just("a = 1\n#c"),
    st.just("a = 1\n#c\n"),
    st.just("#c\na = 1"),
    st.just("\n#c\na = 1"),
    # empty-ish
    st.just(""),
    st.just("\n"),
    st.just("\r\n"),
    st.just(" "),
    st.just("\t"),
    st.just("#"),
    st.just("#\n"),
    st.just("a"),
    st.just("a="),
    st.just("a ="),
    st.just("="),
    st.just("["),
    st.just("]"),
    st.just("{"),
    st.just("}"),
    st.just("[["),
    st.just("]]"),
    st.just(","),
)


# ---------- grammar-aware structured fuzzing ----------
# Generate a real TOML document from the grammar, then apply exactly one
# targeted mutation to the resulting text. This exercises parser error
# recovery while keeping the bulk of the input syntactically valid, which
# is much more likely to reach deep parser states than purely random text.

_mutation = st.one_of(
    # delete a single character
    st.tuples(st.just("del"), st.integers(min_value=0, max_value=10**6)),
    # duplicate a single character
    st.tuples(st.just("dup"), st.integers(min_value=0, max_value=10**6)),
    # insert a random punctuation character
    st.tuples(
        st.just("ins"),
        st.integers(min_value=0, max_value=10**6),
        st.sampled_from(list('=[]{}",.#\n\t ')),
    ),
    # replace a character with a punctuation char
    st.tuples(
        st.just("rep"),
        st.integers(min_value=0, max_value=10**6),
        st.sampled_from(list('=[]{}",.#\n\t ')),
    ),
    # truncate at position
    st.tuples(st.just("trunc"), st.integers(min_value=0, max_value=10**6)),
)


def _apply_mutation(doc, mut):
    if not doc:
        return doc
    kind = mut[0]
    pos = mut[1] % len(doc)
    if kind == "del":
        return doc[:pos] + doc[pos + 1:]
    if kind == "dup":
        return doc[:pos] + doc[pos] + doc[pos:]
    if kind == "ins":
        return doc[:pos] + mut[2] + doc[pos:]
    if kind == "rep":
        return doc[:pos] + mut[2] + doc[pos + 1:]
    if kind == "trunc":
        return doc[:pos]
    return doc


def _mutated_document(pair):
    doc, mut = pair
    return _apply_mutation(doc, mut)


_structured_fuzz = st.tuples(_document, _mutation).map(_mutated_document)


# ---------- IMPROVED: multi-mutation structured fuzzing ----------
# Apply a small number (1-3) of mutations to a grammar-valid document.  This
# produces inputs that are still mostly valid but contain several independent
# errors, exercising parser recovery across statements rather than a single
# point of failure.

_mutation_list = st.lists(_mutation, min_size=1, max_size=3)


def _apply_mutations(pair):
    doc, muts = pair
    for mut in muts:
        doc = _apply_mutation(doc, mut)
        if not doc:
            break
    return doc


_multi_mutated_document = st.tuples(_document, _mutation_list).map(
    _apply_mutations
)


# ---------- IMPROVED: boundary-focused structured fuzz ----------
# Splice boundary-condition values (from _improved_edge) into otherwise valid
# key/value statements so that the parser reaches deep numeric/string/datetime
# parsing code paths with pathological values in a valid surrounding context.

_boundary_value = st.one_of(
    any_integer,
    any_float,
    any_string,
    any_datetime,
    st.sampled_from([
        "0x", "0o", "0b", "1_", "_1", "1__0", "00", "01.0", "1.e5", ".e5",
        "1.0.0", "1e", "1e+", "1e-", "+", "-", ".",
        "9223372036854775808", "-9223372036854775808",
        "0xFFFFFFFFFFFFFFFFFFFFFFFF", "0o77777777777777777777",
        "0b11111111111111111111111111111111",
        "1979-05-27T07:32:00.9999999999Z",
        "1979-05-27T07:32:00+99:99",
        "1979-05-27T07:32",
        "1979-05-27T07",
        '""""""', "''''''", '"""""', "'''''",
        '"\\u0000"', '"\\uD800"', '"\\U00110000"', '"\\x41"',
    ]),
)

_boundary_kv = st.tuples(
    _unquoted_key,
    st.just(" = "),
    _boundary_value,
).map(_join)

_boundary_doc = st.lists(_boundary_kv, min_size=1, max_size=6).map(
    lambda kvs: "\n".join(kvs)
)


strategy = st.one_of(
    _document,
    deep_nesting.map(lambda d: "a = " + d),
    _malformed,
    _fuzz_edge,
    _improved_edge,
    _structured_fuzz,
    _multi_mutated_document,
    _boundary_doc,
    st.just(""),
    st.just("# only a comment"),
    st.just("a = 1"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
)
```