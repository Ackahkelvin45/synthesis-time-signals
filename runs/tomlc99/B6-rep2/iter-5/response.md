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

# IMPROVED: added a mutation-based strategy that takes valid documents and
# applies small edits (deletions, insertions, duplications, truncations) to
# better explore parser edge cases near the grammar boundary.
_mutations = st.one_of(
    st.just("a = 1\n[t]\nb = 2\n[[u]]\nc = 3"),
    st.just("[a]\n[b]\n[a]"),
    st.just("a = 1\na = 2"),
    st.just("[[a]]\n[[a]]"),
    st.just("a.b = 1\na.b.c = 2"),
    st.just("a = [[[[1]]]]"),
    st.just("a = {b = {c = {d = 1}}}"),
    st.just("a = 1 # c\nb = 2 # c2"),
    st.just("\ufeffa = 1"),
    st.just("a = 1\r\nb = 2\r\n"),
)

def _mutate(s):
    # deterministic small mutation driven by the string itself so it's pure
    if not s:
        return s
    h = hash(s) & 0xFFFFFFFF
    op = h % 6
    if op == 0:
        return s[:-1]
    elif op == 1:
        return s[1:]
    elif op == 2:
        i = (h >> 8) % len(s)
        return s[:i] + s[i:]
    elif op == 3:
        i = (h >> 16) % len(s)
        return s[:i] + s[i:]
    elif op == 4:
        return s + s
    else:
        i = (h >> 24) % len(s)
        return s[:i] + ("=" if s[i] != "=" else "[") + s[i + 1:]

_mutated_document = _document.map(_mutate)

# IMPROVED: token-soup generator that concatenates grammar fragments with
# random separators, to stress the lexer/parser with plausible-but-wrong
# token sequences (e.g. table headers, key-values, brackets, comments
# interleaved without proper newlines or structure).
_tokens = st.one_of(
    _key,
    st.just("="),
    st.just("["),
    st.just("]"),
    st.just("[["),
    st.just("]]"),
    st.just("{"),
    st.just("}"),
    st.just(","),
    st.just("."),
    st.just("#"),
    _string,
    _integer,
    _float,
    _bool,
    _date_time,
)

_separators = st.sampled_from(["", " ", "\n", "\t", "\r\n", "  "])

_token_soup = st.lists(
    st.tuples(_tokens, _separators),
    min_size=1,
    max_size=8,
).map(lambda pairs: "".join(tok + sep for tok, sep in pairs))

# IMPROVED: whitespace/comment-prefixed and suffixed documents to exercise
# leading/trailing trivia handling, blank lines, and comment-only inputs.
_trivia = st.one_of(
    st.just(""),
    st.just(" "),
    st.just("\n"),
    st.just("\t"),
    st.just("# comment\n"),
    st.just("  # c\n\n"),
)

_decorated_document = st.tuples(_trivia, _document, _trivia).map(_join)

strategy = st.one_of(
    _document,
    _malformed,
    _mutated_document,
    _mutations,
    _token_soup,
    _decorated_document,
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