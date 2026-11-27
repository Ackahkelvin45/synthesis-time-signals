```python
from hypothesis import strategies as st
import json

# ---------- basic pieces ----------

_hex = "0123456789abcdefABCDEF"

def _esc():
    simple = st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t'])
    uni = st.tuples(st.just('\\u'),
                    st.text(alphabet=_hex, min_size=4, max_size=4)).map(lambda t: "".join(t))
    return st.one_of(simple, uni)

def _safechar():
    # normal printable chars (avoid quote, backslash, control)
    return st.characters(blacklist_categories=('Cs',),
                         blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f'
                                               '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f')

def _string_body():
    pieces = st.one_of(_safechar(), _esc(),
                       st.sampled_from(['\x00', '\x01', '\t', '\n', '\r', '\x1f', '\x7f']))
    return st.lists(pieces, max_size=8).map(lambda xs: "".join(xs))

def _string():
    return _string_body().map(lambda b: '"' + b + '"')

# ---------- numbers ----------

_int_part = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"),
              st.text(alphabet="0123456789", max_size=6)).map(lambda t: t[0] + t[1]),
    # leading zeros (parser accepts)
    st.tuples(st.just("0"), st.text(alphabet="0123456789", min_size=1, max_size=4)).map(lambda t: "".join(t)),
)

_frac = st.one_of(
    st.tuples(st.just("."), st.text(alphabet="0123456789", min_size=1, max_size=6)).map(lambda t: "".join(t)),
    st.just("."),  # trailing dot accepted
)

_exp = st.one_of(
    st.tuples(st.sampled_from("eE"),
              st.sampled_from(["", "+", "-"]),
              st.text(alphabet="0123456789", min_size=1, max_size=4)).map(lambda t: "".join(t)),
    st.just("e309"),
    st.just("E999"),
    st.just("e-999"),
)

def _number():
    core = st.one_of(
        _int_part,
        st.tuples(_int_part, _frac).map(lambda t: "".join(t)),
        st.tuples(_int_part, _exp).map(lambda t: "".join(t)),
        st.tuples(_int_part, _frac, _exp).map(lambda t: "".join(t)),
        st.just("0x10"),
        st.just("0xDEADBEEF"),
        st.just("1e309"),
        st.just("-1e309"),
        st.just("1E308"),
        st.just("0"),
        st.just("-0"),
    )
    return st.tuples(st.sampled_from(["", "-"]), core).map(lambda t: t[0] + t[1])

# ---------- malformed fragments ----------

def _malformed():
    return st.sampled_from([
        "", "-", "+1", ".5", "-.5", "NaN", "Infinity", "-Infinity",
        '"\ud800"', '"\udfff"', '"\ud800\udc00"',
        '"unterminated', "'single'", "unquoted",
        "[1,]", '{"a":1,}', "[,1]", "[1,,2]", '{"a" 1}', '{"a":}',
        "{,}", "{:1}", "[1 2]", "tru", "fals", "nul", "TRUE", "NULL",
        "1.", "01", "0x", "1e", "1e+", "--1", "- 1",
        "\x00", "{\x00}", "[\x00]", '"a\x00b"',
    ])

# ---------- recursive JSON ----------

def _value(depth):
    atom = st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        _malformed(),
    )
    if depth <= 0:
        return atom
    return st.one_of(atom, _obj(depth - 1), _arr(depth - 1))

def _pair(depth):
    return st.tuples(_string(), st.just(":"), _value(depth)).map(lambda t: "".join(t))

def _obj(depth):
    empty = st.just("{}")
    nonempty = st.tuples(
        st.just("{"),
        st.lists(_pair(depth), min_size=1, max_size=3).map(lambda ps: ",".join(ps)),
        st.just("}"),
    ).map(lambda t: "".join(t))
    return st.one_of(empty, nonempty)

def _arr(depth):
    empty = st.just("[]")
    nonempty = st.tuples(
        st.just("["),
        st.lists(_value(depth), min_size=1, max_size=3).map(lambda vs: ",".join(vs)),
        st.just("]"),
    ).map(lambda t: "".join(t))
    return st.one_of(empty, nonempty)

# ---------- depth-focused builders ----------

def _deep_nesting():
    # near the 1000 limit, plus a wide range to probe recursion/stack limits
    def wrap(n, open_c, close_c):
        return open_c * n + "0" + close_c * n
    return st.integers(min_value=1, max_value=2000).flatmap(lambda n: st.one_of(
        st.just(wrap(n, "[", "]")),
        st.just(wrap(n, '{"a":', "}")),
        st.just(wrap(n, "[", "]") + "x"),
        st.just(wrap(n, '{"k":', "}")),
        st.just(wrap(n, '{"a":', "}") + "x"),
        st.just(wrap(n, "[", "]")[:-1] + "]x"),
    ))

def _bom_and_trailing():
    base = st.one_of(_value(2), _malformed())
    return st.tuples(base, st.sampled_from(["", " ", "1abc", " 2", "\x00", "\x00junk", "x", "\t", "\n"])).map(
        lambda t: t[0] + t[1]
    ).flatmap(lambda s: st.one_of(st.just(s), st.just("\ufeff" + s)))

# ---------- top-level strategy ----------

def _top():
    shallow = _value(3)
    deep = _deep_nesting()
    trailing = _bom_and_trailing()
    return st.one_of(shallow, deep, trailing)

strategy = st.recursive(
    _top(),
    lambda children: st.one_of(
        st.tuples(st.just("["), children, st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just('{"k":'), children, st.just("}")).map(lambda t: "".join(t)),
        st.tuples(st.just("["), children, st.just(", "), children, st.just("]")).map(lambda t: "".join(t)),
    ),
    max_leaves=5,
)

# improve_strategy: broaden coverage with whitespace-wrapped variants,
# duplicate keys, mixed-type containers, and structural edge cases.
_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  \n\t "])

def _ws_wrap(s):
    return st.tuples(_ws, st.just(s), _ws).map(lambda t: "".join(t))

def _dup_keys():
    return st.tuples(
        st.just("{"),
        st.lists(st.tuples(st.just('"k"'), st.just(":"), _value(1)),
                 min_size=2, max_size=4).map(lambda ps: ",".join("".join(p) for p in ps)),
        st.just("}"),
    ).map(lambda t: "".join(t))

def _mixed_container():
    return st.one_of(
        st.tuples(st.just("["),
                  st.lists(st.one_of(_value(1), _malformed()), min_size=0, max_size=5)
                   .map(lambda vs: ",".join(vs)),
                  st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just("{"),
                  st.lists(st.tuples(_string(), st.just(":"), st.one_of(_value(1), _malformed())),
                           min_size=0, max_size=4)
                   .map(lambda ps: ",".join("".join(p) for p in ps)),
                  st.just("}")).map(lambda t: "".join(t)),
    )

def _structural_edges():
    return st.sampled_from([
        "[]", "{}", "[[]]", "[{}]", '{"a":[]}', '{"a":{}}',
        "[1,2,3]", '{"a":1,"b":2,"c":3}',
        "[[[[[]]]]]", '{"a":{"b":{"c":{}}}}',
        "[true,false,null]", '[true,1,"x",null]',
        '[1,2,3,]', '{"a":1,"b":2,}',
        '{"a":1,"a":2}', '{"":1}', '["",""]',
        '[1e309,-1e309]', '{"n":1e309}',
        '[0,-0,0.0,-0.0]',
        '{"x":"\\u0000"}', '["\\u0000"]',
    ])

def _improved_top():
    base = _top()
    wrapped = base.flatmap(lambda s: st.one_of(
        _ws_wrap(s),
        st.just("[" + s + "]"),
        st.just('{"v":' + s + "}"),
        st.just("[" + s + "," + s + "]"),
    ))
    return st.one_of(base, wrapped, _dup_keys(), _mixed_container(), _structural_edges())

_improved_top_strategy = _improved_top()

# ---------- targeted generators for hard-to-hit parser edge cases ----------

# Raw control characters and invalid escapes inside strings
def _raw_string_edges():
    return st.one_of(
        st.tuples(
            st.just('"'),
            st.lists(st.one_of(
                st.sampled_from(['\x00', '\x01', '\x1f', '\x7f', '\x08', '\x0b', '\x0c']),
                st.just("\\x41"), st.just("\\'"), st.just("\\ "),
                st.just("\\u"), st.just("\\u12"), st.just("\\u123"),
                st.just("\\uZZZZ"), st.just("\\"),
            ), min_size=1, max_size=6).map(lambda xs: "".join(xs)),
            st.just('"'),
        ).map(lambda t: "".join(t)),
        # unterminated variants of increasing length
        st.tuples(
            st.just('"'),
            st.text(alphabet="abc\\n\\t0123", min_size=0, max_size=12),
        ).map(lambda t: "".join(t)),
    )

# Number boundary / overflow / underflow precision cases
def _number_edges():
    digits = st.text(alphabet="0123456789", min_size=1, max_size=40)
    return st.one_of(
        st.tuples(st.sampled_from(["", "-"]), st.just("0."),
                  st.text(alphabet="0123456789", min_size=1, max_size=30),
                  st.sampled_from(["", "e308", "e309", "e-308", "e-324", "e-325", "E400"])).map(
            lambda t: "".join(t)),
        st.tuples(st.sampled_from(["", "-"]), digits, st.just("e"),
                  st.sampled_from(["308", "309", "999", "-308", "-324", "-999"])).map(
            lambda t: "".join(t)),
        st.tuples(st.sampled_from(["", "-"]), st.just("1."),
                  st.text(alphabet="0123456789", min_size=300, max_size=400)).map(
            lambda t: "".join(t)),
        st.tuples(st.sampled_from(["", "-"]), digits).map(lambda t: "".join(t)),
        # leading-zero and sign oddities
        st.sampled_from([
            "00", "007", "-00", "-01", "0e0", "0E0", "-0e-0",
            "1e+308", "1e-308", "1E+309", "1e--1", "1e+-1",
            "0.", "-0.", ".0", "-.0", "+0", "++1", "-+1",
        ]),
    )

# Deeply-nested-but-broken structures that stress the C parser's recursion
def _deep_broken():
    return st.integers(min_value=1, max_value=1500).flatmap(lambda n: st.one_of(
        # missing closers
        st.just("[" * n),
        st.just('{"a":' * n),
        st.just("[" * n + "1"),
        st.just('{"a":' * n + "1"),
        # mismatched closers
        st.just("[" * n + "}" * n),
        st.just('{"a":' * n + "]" * n),
        # missing one closer
        st.just("[" * n + "]" * (n - 1) if n > 0 else "["),
        st.just('{"a":' * n + "}" * (n - 1) if n > 0 else "{"),
        # trailing junk after deep nesting
        st.just("[" * n + "]" * n + "x"),
        st.just('{"a":' * n + "}" * n + "x"),
        # extra closers
        st.just("[" * n + "]" * (n + 1)),
    ))

# Whitespace at every position, including vertical tab / form feed / unicode spaces
_ws_chars = st.sampled_from([" ", "\t", "\n", "\r", "\x0b", "\x0c", "\u00a0", "\u2028", "\u2029"])

def _ws_heavy():
    def between():
        return _ws_chars
    return st.one_of(
        # whitespace inside containers
        st.tuples(st.just("["), between(), _value(1), between(), st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just("{"), between(), _string(), between(), st.just(":"),
                  between(), _value(1), between(), st.just("}")).map(lambda t: "".join(t)),
        # whitespace around structural tokens
        st.tuples(st.just("["), _value(1), between(), st.just(","), between(),
                  _value(1), st.just("]")).map(lambda t: "".join(t)),
        # whitespace-only and whitespace-prefixed input
        st.text(alphabet=" \t\n\r\x0b\x0c", min_size=0, max_size=8).flatmap(
            lambda w: st.one_of(st.just(w), st.just(w + "{}"), st.just(w + "[]"),
                                st.just(w + "0"), st.just(w + "null"))),
    )

# BOM / encoding prefix variations, including multiple BOMs and partial ones
def _bom_edges():
    bom = "\ufeff"
    return st.one_of(
        st.sampled_from([
            bom + "{}", bom + "[]", bom + "0", bom + "null",
            bom + bom + "{}", bom + " " + "{}", " " + bom + "{}",
            bom + "\x00{}", bom + "x", bom,
            # UTF-8 BOM bytes interpreted as latin-1
            "\xef\xbb\xbf{}", "\xef\xbb\xbf[]", "\xef\xbb\xbf0",
            "\xef\xbb\xbf\xef\xbb\xbf{}",
            # UTF-16 BOM bytes
            "\xff\xfe{\x00}\x00", "\xfe\xff\x00{\x00}",
        ]),
    )

def _improved_top2():
    return st.one_of(
        _improved_top_strategy,
        _raw_string_edges(),
        _number_edges(),
        _deep_broken(),
        _ws_heavy(),
        _bom_edges(),
        # byte-level and encoding edge cases
        st.sampled_from([
            "\ufeff{}", "\ufeff[]", "\ufeff0",
            "\xef\xbb\xbf{}", "\xef\xbb\xbf[]",
            "\x00", "\x00\x00", "\x00{}",
            "{} \x00", "[] \x00",
            "\r\n\t {}\r\n",
            '"\xc3\x28"', '"\xff\xfe"',
            '{"a":"\xed\xa0\x80"}',
            '["\\ud800"]', '["\\udfff"]', '["\\ud83d\\ude00"]',
            '{"\\ud800":1}',
            "1e1000", "-1e1000", "1e-1000",
            "1234567890123456789012345678901234567890",
            "-1234567890123456789012345678901234567890",
            "0.0000000000000000000000000000001",
            "1" * 300,
            "[" * 100 + "]" * 100,
            "[" * 500 + "]" * 500,
            '{"a":' * 200 + "1" + "}" * 200,
            "[" * 1000,
            '{"a":' * 1000,
            "[" * 100 + "]" * 99,
            "]" * 10,
            "}" * 10,
            "[]" + "x",
            "{}" + "x",
            "nullnull",
            "truefalse",
            "123abc",
            '"a"b',
            '"a""b"',
            "{} {}",
            "[] []",
            "1 2",
            "true 1",
            '{"a":1}{"b":2}',
            "[1][2]",
        ]),
        # surrogate and unicode escape edge cases at top level
        st.tuples(
            st.just('"'),
            st.one_of(
                st.just("\\ud800"),
                st.just("\\udfff"),
                st.just("\\ud800\\ud800"),
                st.just("\\udc00\\ud800"),
                st.just("\\u0000"),
                st.just("\\uffff"),
                st.just("\\uD83D\\uDE00"),
                st.text(alphabet=_hex, min_size=0, max_size=8),
            ),
            st.just('"'),
        ).map(lambda t: "".join(t)),
        # long numeric tails to stress number parsing
        st.tuples(
            st.one_of(st.just(""), st.just("-")),
            st.just("1"),
            st.text(alphabet="0123456789", min_size=1, max_size=400),
        ).map(lambda t: "".join(t)),
    )

_improved_top2_strategy = _improved_top2()

strategy = st.recursive(
    _improved_top2_strategy,
    lambda children: st.one_of(
        st.tuples(st.just("["), children, st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just('{"k":'), children, st.just("}")).map(lambda t: "".join(t)),
        st.tuples(st.just("["), children, st.just(", "), children, st.just("]")).map(lambda t: "".join(t)),
        st.tuples(_ws, st.just("["), children, st.just("]"), _ws).map(lambda t: "".join(t)),
        st.tuples(st.just("["), children, st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just('{"a":'), children, st.just("}")).map(lambda t: "".join(t)),
        st.tuples(st.just("["), children, st.just(",")).map(lambda t: "".join(t)),
        st.tuples(st.just("["), st.just(","), children, st.just("]")).map(lambda t: "".join(t)),
        st.tuples(st.just('{"a":'), children, st.just(","), st.just("}")).map(lambda t: "".join(t)),
        st.tuples(st.just('{"a"'), st.just(":"), children, st.just("}")).map(lambda t: "".join(t)),
        st.tuples(st.just("["), children, st.just("]"), st.sampled_from(["]", "}", "x", "1", " "])).map(lambda t: "".join(t)),
        st.tuples(st.sampled_from(["[", "{", ""]), children, st.sampled_from(["]", "}", ""])).map(lambda t: "".join(t)),
    ),
    max_leaves=8,
)
```