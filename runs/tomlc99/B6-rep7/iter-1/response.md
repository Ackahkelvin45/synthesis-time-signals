```python
from hypothesis import strategies as st
import json

# ---------- small helpers ----------

def _join(parts):
    return "".join(parts)

# ---------- keys ----------

_unquoted_chars = st.text(
    alphabet=st.characters(
        whitelist_categories=("Lu", "Ll", "Nd"),
        whitelist_characters="-_",
    ),
    min_size=1,
    max_size=12,
)

_unquoted_key = _unquoted_chars

_basic_key_str = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\\\n\r',
    ),
    max_size=8,
).map(lambda s: '"' + s + '"')

_literal_key_str = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="'\n\r",
    ),
    max_size=8,
).map(lambda s: "'" + s + "'")

_quoted_key = st.one_of(_basic_key_str, _literal_key_str)

_simple_key = st.one_of(_unquoted_key, _quoted_key)

# dotted key: 2..4 simple keys joined by '.'
_dotted_key = st.lists(_simple_key, min_size=2, max_size=4).map(".".join)

_key = st.one_of(_simple_key, _dotted_key)

# ---------- strings ----------

_escape = st.one_of(
    st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]),
    st.integers(min_value=0, max_value=0x10FFFF).map(
        lambda n: "\\u%04X" % (n & 0xFFFF)
    ),
    st.integers(min_value=0, max_value=0x10FFFF).map(
        lambda n: "\\U%08X" % n
    ),
)

_basic_char = st.one_of(
    st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='"\\\n\r',
    ),
    _escape,
    st.sampled_from(["\x00", "\x01", "\x07", "\x1f", "\x7f"]),
)

_basic_string = st.lists(_basic_char, max_size=10).map(
    lambda cs: '"' + "".join(cs) + '"'
)

_literal_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="'\n\r",
)
_literal_string = st.lists(
    st.one_of(_literal_char, st.sampled_from(["\x01", "\x7f"])), max_size=10
).map(lambda cs: "'" + "".join(cs) + "'")

_ml_basic_char = st.one_of(
    st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters='\\',
    ),
    _escape,
    st.sampled_from(["\x00", "\x01", "\x7f"]),
)
_ml_basic_string = st.lists(_ml_basic_char, max_size=12).map(
    lambda cs: '"""' + "".join(cs) + '"""'
)

_ml_literal_char = st.characters(blacklist_categories=("Cs",))
_ml_literal_string = st.lists(_ml_literal_char, max_size=12).map(
    lambda cs: "'''" + "".join(cs) + "'''"
)

_string = st.one_of(
    _basic_string,
    _literal_string,
    _ml_basic_string,
    _ml_literal_string,
)

# ---------- integers ----------

_dec_int = st.one_of(
    st.integers(min_value=-10**20, max_value=10**20).map(str),
    st.sampled_from(
        [
            "0",
            "-0",
            "+0",
            "007",
            "000123",
            "1_000",
            "9_223_372_036_854_775_808",
            "-9_223_372_036_854_775_808",
            "18446744073709551616",
            "999999999999999999999999999999",
        ]
    ),
)

_hex_int = st.one_of(
    st.integers(min_value=0, max_value=2**64).map(lambda n: "0x%X" % n),
    st.sampled_from(["0x0", "0xDEAD_BEEF", "0xdeadbeef", "0xFF_FF"]),
)

_oct_int = st.one_of(
    st.integers(min_value=0, max_value=2**64).map(lambda n: "0o%o" % n),
    st.sampled_from(["0o0", "0o7_7_7", "0o777"]),
)

_bin_int = st.one_of(
    st.integers(min_value=0, max_value=2**64).map(lambda n: "0b" + bin(n)[2:]),
    st.sampled_from(["0b0", "0b1_0_1", "0b1111"]),
)

_integer = st.one_of(_dec_int, _hex_int, _oct_int, _bin_int)

# ---------- floats ----------

_float_body = st.one_of(
    st.sampled_from(
        [
            "0.0",
            "-0.0",
            "+1.5",
            "1.",
            ".5",
            "3.14159",
            "1e10",
            "1E-10",
            "1e+309",
            "-1e309",
            "6.02e23",
            "1_000.000_1",
            "1.5e1_0",
            "1.0e-0",
            "007.5",
        ]
    ),
    st.integers(min_value=-10**6, max_value=10**6).map(lambda n: "%d.0" % n),
    st.tuples(
        st.integers(min_value=-1000, max_value=1000),
        st.integers(min_value=-300, max_value=300),
    ).map(lambda t: "%d.%de%d" % (t[0], abs(t[0]) % 100, t[1])),
)

_float = st.one_of(
    _float_body,
    st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"]),
)

# ---------- booleans ----------

_bool = st.sampled_from(["true", "false"])

# ---------- date-times ----------

_date = st.tuples(
    st.integers(min_value=0, max_value=9999),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
).map(lambda t: "%04d-%02d-%02d" % t)

_time_partial = st.tuples(
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
    st.integers(min_value=0, max_value=99),
).map(lambda t: "%02d:%02d:%02d" % t)

_secfrac = st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n))

_partial_time = st.tuples(_time_partial, st.one_of(st.none(), _secfrac)).map(
    lambda t: t[0] + (t[1] or "")
)

_delim = st.sampled_from(["T", "t", " "])

_offset = st.one_of(
    st.just("Z"),
    st.tuples(
        st.sampled_from(["+", "-"]),
        st.integers(min_value=0, max_value=99),
        st.integers(min_value=0, max_value=99),
    ).map(lambda t: "%s%02d:%02d" % t),
)

_offset_datetime = st.tuples(_date, _delim, _partial_time, _offset).map(
    lambda t: t[0] + t[1] + t[2] + t[3]
)

_local_datetime = st.tuples(_date, _delim, _partial_time).map(
    lambda t: t[0] + t[1] + t[2]
)

_local_date = _date
_local_time = _partial_time

_datetime = st.one_of(
    _offset_datetime,
    _local_datetime,
    _local_date,
    _local_time,
    st.sampled_from(
        [
            "1979-05-27T07:32:00Z",
            "1979-05-27 07:32:00Z",
            "1979-05-27T07:32:00",
            "1979-05-27",
            "07:32:00",
            "07:32:00.999999",
            "1979-02-30",
            "0000-00-00",
            "9999-99-99T99:99:99Z",
        ]
    ),
)

# ---------- scalar value ----------

_scalar = st.one_of(
    _string,
    _integer,
    _float,
    _bool,
    _datetime,
)

# ---------- comments / whitespace ----------

_comment_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters="\n\r",
)
_comment = st.lists(
    st.one_of(_comment_char, st.sampled_from(["\x01", "\x7f", "\t"])),
    max_size=20,
).map(lambda cs: "#" + "".join(cs))

_ws = st.sampled_from(["", " ", "  ", "\t", " \t "])
_nl = st.sampled_from(["\n", "\r\n"])

# ---------- recursive arrays and inline tables ----------

def _array_of(value_strategy):
    def build(children):
        if not children:
            return st.one_of(
                st.just("[]"),
                st.just("[\n]"),
                st.just("[ ]"),
            )
        return st.tuples(
            _ws,
            st.lists(
                st.tuples(children, _ws, st.one_of(st.just(","), st.just(", "))),
                min_size=0,
                max_size=5,
            ),
            st.one_of(
                st.just(""),
                st.tuples(children, _ws, st.one_of(st.just(","), st.just(""))),
            ),
            _ws,
        ).map(
            lambda t: "[\n"
            + "".join(
                _ws + v + ws + sep + "\n"
                for (v, ws, sep) in t[1]
            )
            + (t[2][0] + t[2][1] + t[2][2] + "\n" if t[2] else "")
            + "]"
        )
    return build

def _inline_table_of(value_strategy):
    def build(children):
        def kv():
            return st.tuples(_key, _ws, children).map(
                lambda t: t[0] + t[1] + "=" + t[1] + t[2]
            )

        return st.one_of(
            st.just("{}"),
            st.just("{ }"),
            st.tuples(
                st.lists(
                    st.tuples(kv(), st.one_of(st.just(", "), st.just(","))),
                    max_size=4,
                ),
                st.one_of(st.just(""), kv()),
                st.one_of(st.just(""), st.just(",")),
            ).map(
                lambda t: "{"
                + "".join(k + sep for (k, sep) in t[0])
                + t[1]
                + t[2]
                + "}"
            ),
        )
    return build

def _recursive_value():
    return st.recursive(
        _scalar,
        lambda children: st.one_of(
            _array_of(children),
            _inline_table_of(children),
        ),
        max_leaves=12,
    )

_value = _recursive_value()

# ---------- key/value lines ----------

def _kv_line():
    return st.tuples(_ws, _key, _ws, st.just("="), _ws, _value, _ws).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6]
    )

_kv_line = _kv_line()

# ---------- tables ----------

_std_table = st.tuples(_ws, st.just("["), _key, st.just("]"), _ws).map(
    lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
)

_array_table = st.tuples(_ws, st.just("[["), _key, st.just("]]"), _ws).map(
    lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
)

_table = st.one_of(_std_table, _array_table)

# ---------- expressions / documents ----------

_expression = st.one_of(
    _kv_line,
    _table,
    _comment,
    st.just(""),
)

def _document():
    return st.tuples(
        st.lists(_expression, min_size=0, max_size=8),
        st.one_of(st.just(""), st.just("\n")),
    ).map(lambda t: "\n".join(t[0]) + t[1])

_document = _document()

# ---------- malformed variants ----------

def _mutate(s):
    return st.sampled_from(
        [
            s,
            s + '"',
            s + "]",
            s + "}",
            s[:-1] if s else s,
            "[" + s if s else "[",
            "{" + s if s else "{",
            s + " ,",
            s + " =",
            "stray " + s,
            s + "\nstray",
            s.replace("=", "", 1) if "=" in s else s + " =",
            s + "\nkey = ",
            s + "\n[dup]\n[dup]",
        ]
    )

_malformed_document = st.one_of(
    _document.map(lambda s: '"' + s),
    _document.map(lambda s: s + "\nkey = 1\nkey = 2"),
    _document.map(lambda s: s + "\n[a]\n[a]"),
    _document.map(lambda s: s + "\n[a]\nb = {c = 1\nd = 2}"),
    _document.map(lambda s: s + "\n[a]\nb = [1, 2"),
    _document.map(lambda s: s + '\n[a]\nb = "unterminated'),
    _document.map(lambda s: s + "\n[a]\nb = 1\nb = 2"),
    _document.map(lambda s: s + "\n[a]\nb = \\q"),
    _document.map(lambda s: s + "\n[a]\nb =\n1"),
    _document.map(lambda s: s + "\n[a]\nключ = 1"),
    _document.map(lambda s: s + "\n[a]\nb = {c = 1,}"),
    _document.map(lambda s: s + "\n[a]\nb = 1."),
    _document.map(lambda s: s + "\n[a]\nb = .5"),
    _document.map(lambda s: s + "\n[a]\nb = 007"),
    _document.map(lambda s: s + "\n[a]\nb = 1979-02-30"),
    _document.map(lambda s: s + '\n[a]\nb = "x\x01y"'),
    _document.map(lambda s: s + "\n# comment \x01"),
    _document.map(lambda s: s + "\n\n\n"),
    _document.map(lambda s: "\ufeff" + s),
)

# ---------- deep nesting ----------

def _deep_array():
    return st.integers(min_value=1, max_value=2048).map(
        lambda n: "a = " + "[" * n + "]" * n
    )

def _deep_inline():
    return st.integers(min_value=1, max_value=2048).map(
        lambda n: "a = " + "{b = " * n + "1" + "}" * n
    )

_deep = st.one_of(_deep_array(), _deep_inline())

# ---------- top-level strategy ----------

strategy = st.one_of(
    _document,
    _malformed_document,
    _deep,
    _kv_line,
    _table,
    st.just(""),
    st.just("\n"),
    st.just("# only comment"),
    st.just("a = 1"),
    st.just("a = 1\n"),
    st.just('"" = 1'),
    st.just("a = []"),
    st.just("a = {}"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just("a = {b = 1,}"),
    st.just("a = [1, 2, 3,]"),
    st.just("a = [\n1,\n2,\n]"),
    st.just("a = 1e309"),
    st.just("a = 99999999999999999999999999999999999999999"),
    st.just("a = 0xFFFFFFFFFFFFFFFF"),
    st.just("a = -inf"),
    st.just("a = nan"),
    st.just("a = 1979-05-27 07:32:00Z"),
    st.just("a = 'literal'"),
    st.just('a = """multi\nline"""'),
    st.just("a = '''multi\nline'''"),
    st.just("a.b.c = 1"),
    st.just('a."b".c = 1'),
    st.just("a = \"\\u0000\""),
    st.just("a = \"\\U0001F600\""),
    st.just("a = \"tab\there\""),
    st.just("a = 1\r\nb = 2"),
    st.just("\t[a]\n\tb = 1"),
)
```