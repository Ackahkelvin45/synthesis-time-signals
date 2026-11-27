Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- small helpers ----------

def _join(parts):
    return "".join(parts)

def _join_tuple(t):
    return "".join(t)

# ---------- lexical building blocks ----------

_bare_key_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"

def _bare_key():
    return st.text(alphabet=_bare_key_chars, min_size=1, max_size=12)

# escape sequences for basic strings
_basic_escapes = [
    "\\\"", "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
]

def _hexchar():
    return st.sampled_from("0123456789abcdefABCDEF")

def _unicode_escape():
    return st.builds(
        lambda h: "\\u" + h,
        st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4),
    )

def _ex_unicode_escape():
    return st.builds(
        lambda h: "\\U" + h,
        st.text(alphabet="0123456789abcdefABCDEF", min_size=8, max_size=8),
    )

def _escape():
    return st.one_of(
        st.sampled_from(_basic_escapes),
        _unicode_escape(),
        _ex_unicode_escape(),
        st.just("\\u0000"),
    )

# characters allowed raw inside a basic string (no NUL, no quote, no backslash, no newline)
_basic_raw_chars = st.characters(
    blacklist_characters='"\n\\',
    blacklist_categories=("Cs",),
    min_codepoint=0,
    max_codepoint=0x10FFFF,
)

def _basic_string_body():
    return st.one_of(
        st.text(alphabet=_basic_raw_chars, min_size=0, max_size=12),
        st.lists(
            st.one_of(_escape(), st.text(alphabet=_basic_raw_chars, min_size=0, max_size=4)),
            min_size=0,
            max_size=6,
        ).map(_join),
    )

def _basic_string():
    return st.builds(lambda b: '"' + b + '"', _basic_string_body())

def _literal_string():
    body = st.text(
        alphabet=st.characters(
            blacklist_characters="'\n",
            blacklist_categories=("Cs",),
        ),
        min_size=0,
        max_size=12,
    )
    return st.builds(lambda b: "'" + b + "'", body)

def _ml_basic_string():
    # content: no NUL concerns; allow quotes carefully (not triple), escapes, newlines
    piece = st.one_of(
        st.text(
            alphabet=st.characters(
                blacklist_characters='"\\',
                blacklist_categories=("Cs",),
            ),
            min_size=0,
            max_size=8,
        ),
        _escape(),
        st.just('"'),
        st.just('""'),
        st.just("\n"),
        st.just("\r\n"),
        st.just("\\\n"),
    )
    return st.lists(piece, min_size=0, max_size=6).map(
        lambda parts: '"""' + "".join(parts) + '"""'
    )

def _ml_literal_string():
    piece = st.one_of(
        st.text(
            alphabet=st.characters(
                blacklist_characters="'",
                blacklist_categories=("Cs",),
            ),
            min_size=0,
            max_size=8,
        ),
        st.just("'"),
        st.just("''"),
        st.just("\n"),
        st.just("\r\n"),
    )
    return st.lists(piece, min_size=0, max_size=6).map(
        lambda parts: "'''" + "".join(parts) + "'''"
    )

def _string():
    return st.one_of(
        _basic_string(),
        _literal_string(),
        _ml_basic_string(),
        _ml_literal_string(),
    )

# ---------- numbers ----------

_digit = st.sampled_from("0123456789")

def _dec_int():
    sign = st.one_of(st.just(""), st.just("+"), st.just("-"))
    # include leading zeros and underscores
    digits = st.one_of(
        st.text(alphabet="0123456789", min_size=1, max_size=20),
        st.lists(
            st.one_of(
                st.text(alphabet="0123456789", min_size=1, max_size=3),
                st.just("_"),
            ),
            min_size=1,
            max_size=8,
        ).map(_join),
        st.sampled_from(["0", "007", "00", "0000000000000000000000000000000000000001"]),
    )
    return st.builds(lambda s, d: s + d, sign, digits)

def _hex_int():
    body = st.lists(
        st.one_of(
            st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=4),
            st.just("_"),
        ),
        min_size=1,
        max_size=8,
    ).map(_join)
    return st.builds(lambda b: "0x" + b, body)

def _oct_int():
    body = st.lists(
        st.one_of(
            st.text(alphabet="01234567", min_size=1, max_size=4),
            st.just("_"),
        ),
        min_size=1,
        max_size=8,
    ).map(_join)
    return st.builds(lambda b: "0o" + b, body)

def _bin_int():
    body = st.lists(
        st.one_of(
            st.text(alphabet="01", min_size=1, max_size=4),
            st.just("_"),
        ),
        min_size=1,
        max_size=8,
    ).map(_join)
    return st.builds(lambda b: "0b" + b, body)

def _integer():
    return st.one_of(_dec_int(), _hex_int(), _oct_int(), _bin_int())

def _float():
    sign = st.one_of(st.just(""), st.just("+"), st.just("-"))
    intpart = st.one_of(
        st.text(alphabet="0123456789", min_size=0, max_size=6),
        st.sampled_from(["", "0", "007", "1", "123456789012345678901234567890"]),
    )
    frac = st.one_of(
        st.just(""),
        st.text(alphabet="0123456789", min_size=0, max_size=6).map(lambda d: "." + d),
    )
    exp = st.one_of(
        st.just(""),
        st.builds(
            lambda e, s, d: e + s + d,
            st.sampled_from(["e", "E"]),
            st.one_of(st.just(""), st.just("+"), st.just("-")),
            st.text(alphabet="0123456789", min_size=1, max_size=6),
        ),
    )
    special = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan", "1e309", "1e-400"])
    normal = st.builds(lambda s, i, f, e: s + i + f + e, sign, intpart, frac, exp)
    # ensure at least a dot or exponent for "normal" floats sometimes
    return st.one_of(special, normal)

# ---------- dates ----------

def _two():
    return st.text(alphabet="0123456789", min_size=2, max_size=2)

def _four():
    return st.text(alphabet="0123456789", min_size=4, max_size=4)

def _partial_time():
    return st.builds(
        lambda h, m, s, frac: h + ":" + m + ":" + s + frac,
        _two(), _two(), _two(),
        st.one_of(
            st.just(""),
            st.builds(lambda d: "." + d, st.text(alphabet="0123456789", min_size=1, max_size=6)),
        ),
    )

def _full_date():
    return st.builds(
        lambda y, m, d: y + "-" + m + "-" + d,
        _four(), _two(), _two(),
    )

def _offset():
    return st.one_of(
        st.just("Z"),
        st.just("z"),
        st.builds(
            lambda s, h, m: s + h + ":" + m,
            st.sampled_from(["+", "-"]), _two(), _two(),
        ),
    )

def _date_time():
    delim = st.sampled_from(["T", "t", " "])
    offset_dt = st.builds(
        lambda d, dl, t, o: d + dl + t + o,
        _full_date(), delim, _partial_time(), _offset(),
    )
    local_dt = st.builds(
        lambda d, dl, t: d + dl + t,
        _full_date(), delim, _partial_time(),
    )
    local_date = _full_date()
    local_time = _partial_time()
    invalid_date = st.sampled_from([
        "1979-02-30", "0000-00-00", "9999-99-99", "2021-13-01", "2021-00-10",
    ])
    return st.one_of(offset_dt, local_dt, local_date, local_time, invalid_date)

def _bool():
    return st.sampled_from(["true", "false"])

# ---------- keys ----------

def _simple_key():
    return st.one_of(
        _bare_key(),
        _basic_string(),
        _literal_string(),
        st.just('""'),
    )

def _key():
    return st.one_of(
        _simple_key(),
        st.lists(_simple_key(), min_size=2, max_size=4).map(lambda ks: ".".join(ks)),
    )

# ---------- recursive values ----------

def _scalar_value():
    return st.one_of(
        _string(),
        _integer(),
        _float(),
        _bool(),
        _date_time(),
    )

def _array_ws():
    return st.one_of(
        st.just(" "),
        st.just("\t"),
        st.just("\n"),
        st.just("\r\n"),
        st.just(" # comment\n"),
        st.just("\n# c\n"),
        st.just(""),
    )

def _build_strategy():
    def value(draw):
        return draw(_scalar_value())

    # recursive value: arrays and inline tables
    return st.recursive(
        _scalar_value(),
        lambda children: st.one_of(
            # array
            st.lists(
                st.tuples(children, _array_ws()),
                min_size=0,
                max_size=5,
            ).map(lambda items: "[" + "".join(v + w for (v, w) in items) + "]"),
            # array with trailing comma
            st.lists(
                st.tuples(children, _array_ws()),
                min_size=0,
                max_size=5,
            ).map(lambda items: "[" + ",".join(v + w for (v, w) in items) + ",]"),
            # inline table
            st.lists(
                st.tuples(_key(), children),
                min_size=0,
                max_size=4,
            ).map(
                lambda kvs: "{"
                + ", ".join(k + " = " + v for (k, v) in kvs)
                + "}"
            ),
            # inline table with trailing comma
            st.lists(
                st.tuples(_key(), children),
                min_size=0,
                max_size=4,
            ).map(
                lambda kvs: "{"
                + ", ".join(k + " = " + v for (k, v) in kvs)
                + ",}"
            ),
        ),
        max_leaves=40,
    )

_value = _build_strategy()

# ---------- statements / document ----------

def _comment():
    return st.builds(
        lambda c: "#" + c,
        st.text(
            alphabet=st.characters(
                blacklist_characters="\n",
                blacklist_categories=("Cs",),
            ),
            min_size=0,
            max_size=20,
        ),
    )

def _key_value():
    return st.builds(
        lambda k, v: k + " = " + v,
        _key(),
        _value,
    )

def _standard_table():
    return st.builds(lambda k: "[" + k + "]", _key())

def _array_table():
    return st.builds(lambda k: "[[" + k + "]]", _key())

def _statement():
    return st.one_of(
        _key_value(),
        _standard_table(),
        _array_table(),
        _comment(),
        st.just(""),
    )

def _document():
    return st.lists(_statement(), min_size=0, max_size=8).map(
        lambda lines: "\n".join(lines)
    )

# ---------- malformed / near-valid variants ----------

def _malformed():
    return st.one_of(
        # missing closing delimiter
        st.builds(lambda k, v: k + " = [" + v, _key(), _scalar_value()),
        st.builds(lambda k, v: k + " = {" + v, _key(), _scalar_value()),
        st.builds(lambda k: "[" + k, _key()),
        st.builds(lambda k: "[[" + k, _key()),
        # doubled delimiter
        st.builds(lambda k, v: k + " = [" + v + "]]", _key(), _scalar_value()),
        st.builds(lambda k, v: k + " = {" + v + "}}", _key(), _scalar_value()),
        st.builds(lambda k: "[" + k + "]]", _key()),
        st.builds(lambda k: "[[" + k + "]", _key()),
        # unterminated string
        st.builds(lambda k: k + ' = "abc', _key()),
        st.builds(lambda k: k + " = 'abc", _key()),
        st.builds(lambda k: k + ' = """abc', _key()),
        st.builds(lambda k: k + " = '''abc", _key()),
        # stray tokens
        st.builds(lambda k: k + " = ", _key()),
        st.builds(lambda k: "= " + k, _key()),
        st.builds(lambda k: k + " == 1", _key()),
        st.just("="),
        st.just("[]"),
        st.just("{}"),
        st.just("[t] extra"),
        st.just("a = 1 b = 2"),
        st.just("a = {b = 1\nc = 2}"),
        st.just("a = [1 2]"),
        st.just("a = 1\n\n\n= 2"),
        # invalid escape
        st.builds(lambda k: k + ' = "\\q"', _key()),
        # unicode bare key
        st.just("héllo = 1"),
    )

# ---------- depth stress ----------

def _deep_nesting():
    depth = st.integers(min_value=1, max_value=2048)
    kind = st.sampled_from(["array", "inline"])

    def build(d, k):
        if k == "array":
            return "[" * d + "]" * d
        return "{a = " * d + "1" + "}" * d

    return st.builds(
        lambda d, k: "a = " + build(d, k),
        depth,
        kind,
    )

# ---------- targeted valid-value generators (fill coverage gaps) ----------

def _bool_value():
    return st.tuples(_key(), _bool()).map(lambda kv: kv[0] + " = " + kv[1])

def _ml_basic_value():
    return st.tuples(_key(), _ml_basic_string()).map(lambda kv: kv[0] + " = " + kv[1])

def _ml_literal_value():
    return st.tuples(_key(), _ml_literal_string()).map(lambda kv: kv[0] + " = " + kv[1])

def _hex_value():
    return st.tuples(_key(), _hex_int()).map(lambda kv: kv[0] + " = " + kv[1])

def _oct_value():
    return st.tuples(_key(), _oct_int()).map(lambda kv: kv[0] + " = " + kv[1])

def _bin_value():
    return st.tuples(_key(), _bin_int()).map(lambda kv: kv[0] + " = " + kv[1])

def _local_dt_value():
    return st.tuples(
        _key(),
        st.builds(lambda d, dl, t: d + dl + t, _full_date(), st.sampled_from(["T", "t", " "]), _partial_time()),
    ).map(lambda kv: kv[0] + " = " + kv[1])

def _local_date_value():
    return st.tuples(_key(), _full_date()).map(lambda kv: kv[0] + " = " + kv[1])

def _local_time_value():
    return st.tuples(_key(), _partial_time()).map(lambda kv: kv[0] + " = " + kv[1])

def _targeted_gaps():
    return st.one_of(
        _bool_value(),
        _ml_basic_value(),
        _ml_literal_value(),
        _hex_value(),
        _oct_value(),
        _bin_value(),
        _local_dt_value(),
        _local_date_value(),
        _local_time_value(),
        # arrays containing the gap values
        st.tuples(
            _key(),
            st.lists(
                st.one_of(_bool(), _hex_int(), _oct_int(), _bin_int(), _full_date(), _partial_time(), _ml_literal_string()),
                min_size=1,
                max_size=4,
            ),
        ).map(lambda kv: kv[0] + " = [" + ", ".join(kv[1]) + "]"),
        # inline tables containing the gap values
        st.tuples(
            _key(),
            st.lists(
                st.tuples(_key(), st.one_of(_bool(), _hex_int(), _oct_int(), _bin_int(), _ml_literal_string())),
                min_size=1,
                max_size=3,
            ),
        ).map(lambda kv: kv[0] + " = {" + ", ".join(k + " = " + v for (k, v) in kv[1]) + "}"),
    )

# ---------- divergence-focused generators ----------
# The run showed 87 divergences clustered around hex/oct/bin ints with
# interleaved and leading/trailing underscores, e.g. 0x__D6Fb7d9__.
# Add targeted generators for those shapes so the fuzzer keeps exploring
# this known-fragile area of the parser.

def _underscore_heavy_int():
    # shapes like 0x__abc__ , 0b_1_0_ , 0o_7_7_ with leading/trailing/adjacent underscores
    prefixes = st.sampled_from(["0x", "0o", "0b", "0X", "0O", "0B"])
    digit_sets = st.sampled_from([
        "0123456789abcdefABCDEF",
        "01234567",
        "01",
    ])

    def shape(digits, prefix):
        pieces = st.lists(
            st.one_of(
                st.text(alphabet=digits, min_size=0, max_size=4),
                st.just("_"),
            ),
            min_size=1,
            max_size=10,
        )
        return pieces.map(lambda parts: prefix + "".join(parts))

    return st.builds(
        lambda p, d: p + d,
        prefixes,
        st.lists(
            st.one_of(
                st.text(alphabet="0123456789abcdefABCDEF", min_size=0, max_size=4),
                st.just("_"),
            ),
            min_size=1,
            max_size=10,
        ).map(_join),
    )

def _underscore_int_value():
    return st.tuples(_key(), _underscore_heavy_int()).map(
        lambda kv: kv[0] + " = " + kv[1]
    )

def _underscore_int_array():
    return st.tuples(
        _key(),
        st.lists(_underscore_heavy_int(), min_size=1, max_size=4),
    ).map(lambda kv: kv[0] + " = [" + ", ".join(kv[1]) + "]")

def _divergence_focus():
    return st.one_of(
        _underscore_int_value(),
        _underscore_int_array(),
        # explicit near-miss shapes matching observed divergences
        st.just('"Æ" = 0x__D6Fb7d9__'),
        st.just('"æ" = 0x02F7______'),
        st.just('"æ" = 0x002F7_____'),
        st.just("k = 0x_"),
        st.just("k = 0x__"),
        st.just("k = 0x___"),
        st.just("k = 0b_"),
        st.just("k = 0o_"),
        st.just("k = 0x_1"),
        st.just("k = 0x1_"),
        st.just("k = 0x1__2"),
        st.just("k = 0x__1__2__"),
        st.just("k = 0b__1__0__"),
        st.just("k = 0o__7__7__"),
    )

# ---------- top-level strategy ----------

_document_strategy = st.one_of(
    _document(),
    _malformed(),
    _deep_nesting(),
    _targeted_gaps(),
    _divergence_focus(),
    st.just(""),
    st.just("\n"),
    st.just("# only a comment"),
    st.just("[t]"),
    st.just("[[a]]"),
    st.just('"" = 1'),
    st.just("a = []"),
    st.just("a = {}"),
    st.just("a = [1,]"),
    st.just("a = {b = 1,}"),
    st.just("a = 1979-05-27 07:32:00Z"),
    st.just("a = 1e309"),
    st.just("a = -inf"),
    st.just("a = nan"),
    st.just("a = 007"),
    st.just("a = 1."),
    st.just("a = .5"),
    st.just('a = "x\x01y"'),
    st.just("# control \x02 char comment"),
    st.just("a = 1\r\nb = 2"),
    st.just("\ta = 1"),
    st.just("a = 1"),
    st.just("a = 1\n"),
)

strategy = _document_strategy
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 204,
    "reject": 144,
    "skip": 2
  },
  "acceptance_rate": 0.586,
  "max_nesting_depth": 1834,
  "productions_accepted": [
    "BASIC_STRING",
    "BIN_INT",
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
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "NAN",
    "NL",
    "OCT_INT",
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
  "productions_gap": [],
  "cap_distance_mass": 0.005,
  "novelty": 54,
  "divergences": 125,
  "divergence_examples": [
    "b'a = 007'",
    "b'\"\\xc3\\x86\" = 0x__D6Fb7d9__'",
    "b'a = \"x\\x01y\"'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.