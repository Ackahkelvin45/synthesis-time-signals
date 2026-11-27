Here is the current Hypothesis strategy:

```python
import json
from hypothesis import strategies as st


def _join(parts):
    return "".join(parts)


# ---------- low-level character pools ----------

_bare_key_chars = st.sampled_from(
    list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
)

_unicode_chars = st.sampled_from(
    [
        "\u00e9", "\u00fc", "\u00e7", "\u4e2d", "\u6587", "\u65e5", "\u672c",
        "\u03b1", "\u03b2", "\u03b3", "\u0430", "\u0431", "\u05d0", "\u0627",
        "\U0001f600", "\U0001f4a9", "\U0001f680", "\u2603", "\u2764",
        "\u00a0", "\u2028", "\u2029", "\ufeff", "\ufffd",
    ]
)

_control_chars = st.sampled_from(
    [chr(c) for c in list(range(1, 9)) + [11, 12] + list(range(14, 32)) + [127]]
)

_escape_seq = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.integers(min_value=0, max_value=0xFFFF).map(lambda n: "%04X" % n)
_hex8 = st.integers(min_value=0, max_value=0xFFFFFFFF).map(lambda n: "%08X" % n)

_unicode_escape = st.one_of(
    _hex4.map(lambda h: "\\u" + h),
    _hex8.map(lambda h: "\\U" + h),
)


def _basic_string_body():
    return st.one_of(
        st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs",),
                blacklist_characters='\\"\n\r',
            ),
            max_size=12,
        ),
        _escape_seq,
        _unicode_escape,
        _control_chars,
        _unicode_chars,
    )


def _basic_string():
    return st.lists(_basic_string_body(), max_size=6).map(
        lambda parts: '"' + "".join(parts) + '"'
    )


def _literal_string():
    body = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="'\n\r",
        ),
        max_size=12,
    )
    return body.map(lambda b: "'" + b + "'")


def _ml_basic_string():
    def body():
        return st.one_of(
            st.text(
                alphabet=st.characters(
                    blacklist_categories=("Cs",),
                    blacklist_characters='\\"\r',
                ),
                max_size=20,
            ),
            _escape_seq,
            _unicode_escape,
            _control_chars,
            _unicode_chars,
            st.sampled_from(["\n", "\\\n", "\\\r\n", "\t"]),
        )

    return st.lists(body(), max_size=8).map(
        lambda parts: '"""' + "".join(parts) + '"""'
    )


def _ml_literal_string():
    body = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="'\r",
        ),
        max_size=24,
    )
    return body.map(lambda b: "'''" + b + "'''")


def _string_value():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )


# ---------- numbers ----------

_dec_digits = st.text(alphabet="0123456789", min_size=1, max_size=20)
_underscored_digits = st.lists(
    st.text(alphabet="0123456789", min_size=1, max_size=3), min_size=1, max_size=6
).map(lambda parts: "_".join(parts))


def _dec_int():
    sign = st.sampled_from(["", "+", "-"])
    body = st.one_of(
        _dec_digits,
        _underscored_digits,
        st.sampled_from(["0", "00", "007", "0000", "1", "9", "42"]),
        st.integers(min_value=0, max_value=10 ** 40).map(str),
    )
    return st.tuples(sign, body).map(lambda t: t[0] + t[1])


def _hex_int():
    body = st.lists(
        st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=4),
        min_size=1,
        max_size=6,
    ).map(lambda ps: "_".join(ps))
    return body.map(lambda b: "0x" + b)


def _oct_int():
    body = st.lists(
        st.text(alphabet="01234567", min_size=1, max_size=4),
        min_size=1,
        max_size=6,
    ).map(lambda ps: "_".join(ps))
    return body.map(lambda b: "0o" + b)


def _bin_int():
    body = st.lists(
        st.text(alphabet="01", min_size=1, max_size=4),
        min_size=1,
        max_size=6,
    ).map(lambda ps: "_".join(ps))
    return body.map(lambda b: "0b" + b)


def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())


def _float():
    sign = st.sampled_from(["", "+", "-"])

    def frac():
        return st.one_of(
            st.text(alphabet="0123456789", min_size=1, max_size=18),
            _underscored_digits,
            st.sampled_from(["", "0", "5"]),
        )

    def exp():
        return st.tuples(
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            st.text(alphabet="0123456789", min_size=1, max_size=6),
        ).map(lambda t: t[0] + t[1] + t[2])

    def body():
        return st.one_of(
            st.tuples(_dec_digits, frac(), st.one_of(st.none(), exp())).map(
                lambda t: t[0] + "." + t[1] + ("" if t[2] is None else t[2])
            ),
            st.tuples(_dec_digits, exp()).map(lambda t: t[0] + t[1]),
            st.tuples(st.sampled_from([".", ""]), frac()).map(
                lambda t: t[0] + t[1]
            ),
            st.sampled_from(["1.", ".5", "0.", "1.0", "1e309", "1e-400", "1_0.0_1"]),
        )

    special = st.sampled_from(["inf", "-inf", "+inf", "nan", "-nan", "+nan"])
    return st.one_of(
        st.tuples(sign, body()).map(lambda t: t[0] + t[1]),
        special,
    )


# ---------- booleans & dates ----------

def _boolean():
    return st.sampled_from(["true", "false"])


def _two_digits():
    return st.integers(min_value=0, max_value=99).map(lambda n: "%02d" % n)


def _year():
    return st.integers(min_value=0, max_value=9999).map(lambda n: "%04d" % n)


def _partial_time():
    return st.tuples(
        _two_digits(),
        _two_digits(),
        _two_digits(),
        st.one_of(st.none(), st.text(alphabet="0123456789", min_size=1, max_size=9)),
    ).map(lambda t: t[0] + ":" + t[1] + ":" + t[2] + ("" if t[3] is None else "." + t[3]))


def _full_date():
    return st.tuples(_year(), _two_digits(), _two_digits()).map(
        lambda t: t[0] + "-" + t[1] + "-" + t[2]
    )


def _offset():
    return st.one_of(
        st.just("Z"),
        st.tuples(st.sampled_from(["+", "-"]), _two_digits(), _two_digits()).map(
            lambda t: t[0] + t[1] + ":" + t[2]
        ),
    )


def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    offset_dt = st.tuples(_full_date(), delim, _partial_time(), _offset()).map(
        lambda t: t[0] + t[1] + t[2] + t[3]
    )
    local_dt = st.tuples(_full_date(), delim, _partial_time()).map(
        lambda t: t[0] + t[1] + t[2]
    )
    return st.one_of(offset_dt, local_dt, _full_date(), _partial_time())


# ---------- keys ----------

def _unquoted_simple_key():
    return st.text(alphabet=_bare_key_chars, min_size=1, max_size=10)


def _quoted_key():
    return st.one_of(_basic_string(), _literal_string())


def _simple_key():
    return st.one_of(_unquoted_simple_key(), _quoted_key())


def _dotted_key():
    return st.lists(_simple_key(), min_size=2, max_size=4).map(
        lambda ks: ".".join(ks)
    )


def _key():
    return st.one_of(_simple_key(), _dotted_key())


# ---------- recursive values ----------

def _scalar_value():
    return st.one_of(
        _string_value(),
        _integer(),
        _float(),
        _boolean(),
        _date_time(),
    )


def _value(draw_depth):
    return st.recursive(
        _scalar_value(),
        lambda children: st.one_of(
            _array(children),
            _inline_table(children),
        ),
        max_leaves=40,
    )


def _array(children):
    def element():
        return st.tuples(
            children,
            st.one_of(st.none(), st.sampled_from([",", ",\n", ", # c\n", ",\r\n"])),
        ).map(lambda t: t[0] + ("" if t[1] is None else t[1]))

    def body():
        return st.one_of(
            st.just(""),
            st.just("\n"),
            st.just(" # comment\n"),
            st.lists(element(), min_size=1, max_size=5).map(_join),
        )

    return body().map(lambda b: "[" + b + "]")


def _inline_table(children):
    def pair():
        return st.tuples(
            _key(),
            st.just("="),
            children,
        ).map(lambda t: t[0] + t[1] + t[2])

    def body():
        return st.one_of(
            st.just(""),
            st.lists(pair(), min_size=1, max_size=4).map(lambda ps: ", ".join(ps)),
            st.lists(pair(), min_size=1, max_size=4).map(
                lambda ps: ", ".join(ps) + ","
            ),
        )

    return body().map(lambda b: "{" + b + "}")


# ---------- document assembly ----------

def _comment():
    body = st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs",),
            blacklist_characters="\n\r",
        ),
        max_size=20,
    )
    return body.map(lambda b: "#" + b)


def _key_value_line():
    return st.tuples(
        _key(),
        st.just(" = "),
        _value(None),
        st.one_of(st.just(""), st.just(" "), st.just("\t")),
        st.one_of(st.none(), _comment()),
    ).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + ("" if t[4] is None else t[4])
    )


def _standard_table_line():
    return _key().map(lambda k: "[" + k + "]")


def _array_table_line():
    return _key().map(lambda k: "[[" + k + "]]")


def _line():
    return st.one_of(
        _key_value_line(),
        _standard_table_line(),
        _array_table_line(),
        _comment(),
        st.just(""),
    )


def _newline():
    return st.sampled_from(["\n", "\r\n", "\n\n", "\r\n\r\n"])


def _document():
    def assemble(lines):
        if not lines:
            return ""
        out = []
        for i, ln in enumerate(lines):
            out.append(ln)
            if i != len(lines) - 1:
                out.append("\n")
        return "".join(out)

    return st.lists(_line(), min_size=0, max_size=12).map(assemble)


# ---------- deliberately malformed near-valid inputs ----------

def _malformed():
    good_kv = st.tuples(_key(), st.just(" = "), _value(None)).map(
        lambda t: t[0] + t[1] + t[2]
    )

    missing_delim = st.one_of(
        _key().map(lambda k: k + " = ["),
        _key().map(lambda k: k + " = {"),
        _key().map(lambda k: k + " = {a = 1"),
        _key().map(lambda k: "[" + k),
        _key().map(lambda k: "[[" + k + "]"),
        _key().map(lambda k: "[" + k + "]]"),
    )

    doubled_delim = st.one_of(
        _key().map(lambda k: k + " = [[1, 2]]]"),
        _key().map(lambda k: k + " = {a = 1}}"),
        _key().map(lambda k: "[[[" + k + "]]]"),
        _key().map(lambda k: "[" + k + "]]"),
    )

    unterminated = st.one_of(
        _key().map(lambda k: k + ' = "abc'),
        _key().map(lambda k: k + " = 'abc"),
        _key().map(lambda k: k + ' = """abc'),
        _key().map(lambda k: k + " = '''abc"),
    )

    stray = st.one_of(
        st.just("="),
        st.just(","),
        st.just("]"),
        st.just("}"),
        st.just("."),
        st.just("="),
        st.just("a = "),
        st.just("a = = 1"),
        st.just("a = 1 2"),
        st.just("a = 1 b = 2"),
    )

    bad_escape = _key().map(lambda k: k + ' = "x\\qy"')

    unicode_bare_key = st.sampled_from(["\u00e9", "\u4e2d", "\u03b1"]).map(
        lambda c: c + " = 1"
    )

    newline_in_inline = _key().map(lambda k: k + " = {a = 1,\nb = 2}")

    bad = st.one_of(
        missing_delim,
        doubled_delim,
        unterminated,
        stray,
        bad_escape,
        unicode_bare_key,
        newline_in_inline,
    )

    def wrap(badline):
        return st.one_of(
            st.just(badline),
            st.tuples(good_kv, st.just("\n"), st.just(badline)).map(_join),
            st.tuples(st.just(badline), st.just("\n"), good_kv).map(_join),
        )

    return bad.flatmap(wrap)


def _dup_key_document():
    def build(k):
        return st.one_of(
            st.just(k + " = 1\n" + k + " = 2"),
            st.just(k + " = 1\n" + k + " = 1"),
            st.just("[" + k + "]\na = 1\n[" + k + "]\na = 2"),
        )

    return _key().flatmap(build)


def _deep_nesting():
    def build(depth):
        arr = "[" * depth + "]" * depth
        return st.one_of(
            st.just("a = " + arr),
            st.just("a = " + "[" * depth + "1" + "]" * depth),
            st.just("a = " + "{" * 0 + arr),
        )

    return st.integers(min_value=1500, max_value=2048).flatmap(build)


def _deep_inline_table():
    def build(depth):
        inner = "1"
        for _ in range(depth):
            inner = "{a = " + inner + "}"
        return "a = " + inner

    return st.integers(min_value=1, max_value=64).map(build)


# ---------- top-level strategy ----------

def _complete_document():
    return _document()


# Target the uncovered productions explicitly to raise acceptance rate and
# close the production gaps observed in the last run.
def _gap_targeted():
    def kv(v):
        return _key().map(lambda k: k + " = " + v)

    dotted = _dotted_key().map(lambda k: k + " = 1")
    bools = _boolean().map(lambda b: "a = " + b)
    lit_str = _literal_string().map(lambda s: "a = " + s)
    ml_basic = _ml_basic_string().map(lambda s: "a = " + s)
    ml_literal = _ml_literal_string().map(lambda s: "a = " + s)
    oct_int = _oct_int().map(lambda s: "a = " + s)
    bin_int = _bin_int().map(lambda s: "a = " + s)

    offset_dt = st.tuples(
        _full_date(),
        st.sampled_from(["T", "t", " "]),
        _partial_time(),
        _offset(),
    ).map(lambda t: "a = " + t[0] + t[1] + t[2] + t[3])

    local_dt = st.tuples(
        _full_date(),
        st.sampled_from(["T", "t", " "]),
        _partial_time(),
    ).map(lambda t: "a = " + t[0] + t[1] + t[2])

    local_time = _partial_time().map(lambda s: "a = " + s)

    return st.one_of(
        dotted,
        bools,
        lit_str,
        ml_basic,
        ml_literal,
        oct_int,
        bin_int,
        offset_dt,
        local_dt,
        local_time,
    )


# NEW: focused strategy targeting the remaining production gaps
# (quoted_key, dotted_key, LITERAL_STRING, LOCAL_DATE_TIME) with
# well-formed documents so they reach the parser as valid inputs.
def _gap_focused():
    quoted_key = _quoted_key().map(lambda k: k + " = 1")
    quoted_dotted = st.lists(
        st.one_of(_unquoted_simple_key(), _quoted_key()),
        min_size=2,
        max_size=4,
    ).map(lambda ks: ".".join(ks) + " = 1")

    lit_str_doc = _literal_string().map(lambda s: "a = " + s)
    lit_str_in_array = _literal_string().map(lambda s: "a = [" + s + "]")
    lit_str_in_table = _literal_string().map(lambda s: "a = {b = " + s + "}")

    local_dt_doc = st.tuples(
        _full_date(),
        st.sampled_from(["T", "t", " "]),
        _partial_time(),
    ).map(lambda t: "a = " + t[0] + t[1] + t[2])

    local_dt_in_array = st.tuples(
        _full_date(),
        st.sampled_from(["T", "t", " "]),
        _partial_time(),
    ).map(lambda t: "a = [" + t[0] + t[1] + t[2] + "]")

    return st.one_of(
        quoted_key,
        quoted_dotted,
        lit_str_doc,
        lit_str_in_array,
        lit_str_in_table,
        local_dt_doc,
        local_dt_in_array,
    )


# NEW: cover the four remaining gap productions (BOOLEAN, LOCAL_DATE,
# array_table) with well-formed documents, plus richer table coverage.
def _gap_remaining():
    bool_doc = _boolean().map(lambda b: "a = " + b)
    bool_in_array = _boolean().map(lambda b: "a = [" + b + ", " + b + "]")
    bool_in_table = _boolean().map(lambda b: "a = {b = " + b + "}")

    local_date_doc = _full_date().map(lambda d: "a = " + d)
    local_date_in_array = _full_date().map(lambda d: "a = [" + d + "]")

    array_table_doc = _key().map(lambda k: "[[" + k + "]]\na = 1")
    array_table_multi = _key().map(
        lambda k: "[[" + k + "]]\na = 1\n[[" + k + "]]\nb = 2"
    )
    array_table_nested = _key().map(
        lambda k: "[[" + k + "]]\n[[" + k + ".sub]]\nx = 1"
    )
    array_table_empty = _key().map(lambda k: "[[" + k + "]]")

    standard_table_doc = _key().map(lambda k: "[" + k + "]\na = 1")

    return st.one_of(
        bool_doc,
        bool_in_array,
        bool_in_table,
        local_date_doc,
        local_date_in_array,
        array_table_doc,
        array_table_multi,
        array_table_nested,
        array_table_empty,
        standard_table_doc,
    )


_strategy = st.one_of(
    _complete_document(),
    _gap_targeted(),
    _gap_focused(),
    _gap_remaining(),
    _malformed(),
    _dup_key_document(),
    _deep_nesting(),
    _deep_inline_table(),
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("# comment\n# another\n"),
    st.just("[t]\n"),
    st.just("[[a]]\n"),
    st.just('"" = 1'),
    st.just('a."b".c = 1'),
    st.just("a = {}"),
    st.just("a = []"),
    st.just("a = [[], {}, [[]]]"),
    st.just("a = 1979-05-27 07:32:00Z"),
    st.just("a = 1979-02-30"),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just('a = "x\\u0000y"'),
    st.just('a = "x\x01y"'),
    st.just("# ctrl \x01 comment"),
    st.just("a = {b = 1,}"),
    st.just("a = 1e309"),
    st.just("a = 0xFFFFFFFFFFFFFFFFFFFF"),
    st.just("a = +inf"),
    st.just("a = -nan"),
    st.just("\t[a]\n\tb = 1"),
    st.just("[a]\r\nb = 1\r\n"),
    st.just("a = 1"),
    st.just("a = true"),
    st.just("a = false"),
    st.just("a = 1979-05-27"),
    st.just("[[a]]\nb = 1"),
    st.just("[[a]]\n[[a]]\nc = 2"),
    st.just("[[a.b]]\nx = 1"),
)

strategy = _strategy.filter(lambda s: "\x00" not in s)
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 143,
    "reject": 207
  },
  "acceptance_rate": 0.409,
  "max_nesting_depth": 1525,
  "productions_accepted": [
    "BASIC_STRING",
    "BOOLEAN",
    "COMMENT",
    "DEC_INT",
    "FLOAT",
    "HEX_INT",
    "INF",
    "LITERAL_STRING",
    "LOCAL_DATE",
    "LOCAL_DATE_TIME",
    "LOCAL_TIME",
    "ML_LITERAL_STRING",
    "NAN",
    "NL",
    "OFFSET_DATE_TIME",
    "UNQUOTED_KEY",
    "array_",
    "array_table",
    "array_values",
    "bool_",
    "comment",
    "comment_or_nl",
    "date_time",
    "document",
    "dotted_key",
    "expression",
    "floating_point",
    "inline_table",
    "inline_table_keyvals",
    "inline_table_keyvals_non_empty",
    "integer",
    "key",
    "key_value",
    "nl_or_comment",
    "quoted_key",
    "simple_key",
    "standard_table",
    "string",
    "table",
    "unquoted_key",
    "value"
  ],
  "productions_gap": [
    "ML_BASIC_STRING",
    "OCT_INT",
    "BIN_INT"
  ],
  "cap_distance_mass": 0.007,
  "novelty": 47,
  "divergences": 50,
  "divergence_examples": [
    "b\"['\\xc2\\xab\\xc2\\x97\\x1e\\xf1\\x8a\\xae\\xa2w[\\xeb\\x97\\xa7W']\\na = 1\"",
    "b'[\"\\\\u338E\\\\n\\xc2\\xb3\\xc2\\x9d\\\\u0000\"]\\na = 1'",
    "b'a = 0542-74-72t63:52:62+44:03'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.