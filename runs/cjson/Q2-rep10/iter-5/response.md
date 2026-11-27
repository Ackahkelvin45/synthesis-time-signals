```python
from hypothesis import strategies as st
import json

# ---------- scalar building blocks ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")

def _hex4():
    return st.tuples(_hex, _hex, _hex, _hex).map("".join)

# escape sequences, including \uXXXX and surrogate escapes
_escapes = st.one_of(
    st.sampled_from(['\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t']),
    _hex4().map(lambda h: "\\u" + h),
    # surrogate escapes (lone and paired)
    _hex4().map(lambda h: "\\u" + h),  # allow lone surrogates too
    st.tuples(
        st.sampled_from(["d", "D"]),
        st.sampled_from("89abAB"),
        _hex, _hex,
    ).map(lambda t: "\\u" + "".join(t)),
    st.tuples(
        st.sampled_from(["d", "D"]),
        st.sampled_from("cdefCDEF"),
        _hex, _hex,
    ).map(lambda t: "\\u" + "".join(t)),
    # invalid / truncated escapes to exercise error branches
    st.sampled_from([
        "\\", "\\u", "\\u1", "\\u12", "\\u123", "\\x", "\\x0",
        "\\x00", "\\U0001F600", "\\U", "\\uZZZZ", "\\u0", "\\u00",
    ]),
)

# safe codepoints for string bodies
_safe_chars = st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                  blacklist_categories=("Cs",)),
    st.characters(min_codepoint=0x80, max_codepoint=0x10FFFF,
                  blacklist_categories=("Cs",)),
    # raw control / NUL bytes inside strings (parser accepts)
    st.sampled_from(["\x00", "\x01", "\x09", "\x0a", "\x0d", "\x1f"]),
    # raw quote / backslash (invalid inside string in strict mode)
    st.sampled_from(['"', "\\"]),
)

_string_body_piece = st.one_of(_safe_chars, _escapes)

_string_body = st.lists(_string_body_piece, min_size=0, max_size=8).map("".join)

def _quoted(body):
    return '"' + body + '"'

# valid strings
_string = _string_body.map(_quoted)

# unterminated strings (malformed)
_unterminated_string = st.one_of(
    _string_body.map(lambda b: '"' + b),
    st.just('"'),
)

# ---------- numbers ----------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_int_part = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"), _digits).map(lambda t: t[0] + t[1]),
    st.tuples(st.sampled_from("123456789"), _digits).map(lambda t: t[0] + t[1]),
)

_frac = st.tuples(st.just("."), _digits).map("".join)

_exp = st.tuples(
    st.sampled_from(["e", "E"]),
    st.one_of(st.just(""), st.sampled_from(["+", "-"])),
    _digits,
).map("".join)

def _num(sign, ip, fr, ex):
    return sign + ip + fr + ex

_number = st.one_of(
    # normal valid numbers
    st.tuples(
        st.one_of(st.just(""), st.just("-")),
        _int_part,
        st.one_of(st.just(""), _frac),
        st.one_of(st.just(""), _exp),
    ).map(lambda t: _num(*t)),
    # extreme exponents / overflow
    st.tuples(
        st.one_of(st.just(""), st.just("-")),
        _int_part,
        st.just("."),
        _digits,
        st.sampled_from(["e309", "E400", "e999", "e-999", "E+308"]),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4]),
    st.tuples(
        st.one_of(st.just(""), st.just("-")),
        st.just("1"),
        st.sampled_from(["e309", "e400", "e9999", "e-9999"]),
    ).map(lambda t: t[0] + t[1] + t[2]),
    # leading zeros (accepted by parser)
    st.tuples(
        st.one_of(st.just(""), st.just("-")),
        st.just("0"),
        _digits,
    ).map(lambda t: t[0] + t[1] + t[2]),
    # trailing dot (accepted)
    st.tuples(
        st.one_of(st.just(""), st.just("-")),
        _int_part,
        st.just("."),
    ).map(lambda t: t[0] + t[1] + t[2]),
    # hex numbers (accepted)
    st.tuples(
        st.one_of(st.just(""), st.just("-")),
        st.just("0x"),
        st.text(alphabet="0123456789abcdefABCDEF", min_size=1, max_size=6),
    ).map(lambda t: t[0] + t[1] + t[2]),
    # malformed numeric-ish
    st.sampled_from([
        "-", "+1", ".5", "1.", "01", "-01", "1e", "1e+", "--1",
        "1..2", "0x", "1.2.3", "Infinity", "NaN", "-Infinity", "-NaN",
        "1e+", "1E-", "0xG", "0X1", "1e1e1", "..", "1.2e", "+",
    ]),
)

# ---------- literals ----------

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

_leaves = st.one_of(_string, _number, _literal, _unterminated_string)

def _build(children):
    return st.one_of(
        # array
        st.one_of(
            st.just("[]"),
            st.lists(children, min_size=1, max_size=5)
              .map(lambda xs: "[" + ",".join(xs) + "]"),
            # malformed: double commas, trailing comma, missing comma
            st.lists(children, min_size=1, max_size=4)
              .map(lambda xs: "[" + ",,".join(xs) + "]"),
            st.lists(children, min_size=1, max_size=4)
              .map(lambda xs: "[" + ",".join(xs) + ",]"),
            st.lists(children, min_size=2, max_size=4)
              .map(lambda xs: "[" + "".join(xs) + "]"),
            # malformed: leading comma, unbalanced brackets
            st.lists(children, min_size=1, max_size=4)
              .map(lambda xs: "[," + ",".join(xs) + "]"),
            st.lists(children, min_size=1, max_size=4)
              .map(lambda xs: "[" + ",".join(xs) + "]"),
            st.lists(children, min_size=1, max_size=4)
              .map(lambda xs: "[" + ",".join(xs)),
            st.lists(children, min_size=1, max_size=4)
              .map(lambda xs: ",".join(xs) + "]"),
        ),
        # object
        st.one_of(
            st.just("{}"),
            st.lists(
                st.tuples(_string, children).map(lambda t: t[0] + ":" + t[1]),
                min_size=1, max_size=5,
            ).map(lambda xs: "{" + ",".join(xs) + "}"),
            # malformed: missing colon
            st.lists(
                st.tuples(_string, children).map(lambda t: t[0] + t[1]),
                min_size=1, max_size=4,
            ).map(lambda xs: "{" + ",".join(xs) + "}"),
            # malformed: trailing comma
            st.lists(
                st.tuples(_string, children).map(lambda t: t[0] + ":" + t[1]),
                min_size=1, max_size=4,
            ).map(lambda xs: "{" + ",".join(xs) + ",}"),
            # malformed: leading comma, double colon, non-string key
            st.lists(
                st.tuples(_string, children).map(lambda t: t[0] + ":" + t[1]),
                min_size=1, max_size=4,
            ).map(lambda xs: "{," + ",".join(xs) + "}"),
            st.lists(
                st.tuples(_string, children).map(lambda t: t[0] + "::" + t[1]),
                min_size=1, max_size=4,
            ).map(lambda xs: "{" + ",".join(xs) + "}"),
            st.lists(
                st.tuples(children, children).map(lambda t: t[0] + ":" + t[1]),
                min_size=1, max_size=4,
            ).map(lambda xs: "{" + ",".join(xs) + "}"),
            # duplicate keys
            st.tuples(_string, children).flatmap(
                lambda kv: st.lists(
                    st.just(kv[0] + ":" + kv[1]),
                    min_size=2, max_size=4,
                ).map(lambda xs: "{" + ",".join(xs) + "}")
            ),
        ),
    )

_value = st.recursive(_leaves, _build, max_leaves=20)

# ---------- deep nesting near the 1000 limit ----------

def _nest(depth, opener, closer, inner):
    return opener * depth + inner + closer * depth

_deep = st.one_of(
    st.integers(min_value=0, max_value=1001).flatmap(
        lambda d: st.tuples(st.just(d), _value).map(
            lambda t: _nest(t[0], "[", "]", t[1])
        )
    ),
    st.integers(min_value=0, max_value=1001).flatmap(
        lambda d: st.tuples(st.just(d), _value).map(
            lambda t: _nest(t[0], '{"k":', "}", t[1])
        )
    ),
    st.sampled_from([
        "[" * 1000 + "]" * 1000,
        "[" * 1001 + "]" * 1001,
        "[" * 999 + "0" + "]" * 999,
        "[" * 1000 + "0" + "]" * 1000,
        "[" * 1001 + "0" + "]" * 1001,
        "[" * 2000 + "]" * 2000,
        # unbalanced deep nesting
        "[" * 1001 + "]" * 1000,
        "[" * 1000 + "]" * 1001,
        "[" * 1001,
        "]" * 1001,
        # deep object nesting
        '{"a":' * 1000 + "0" + "}" * 1000,
        '{"a":' * 1001 + "0" + "}" * 1001,
    ]),
)

# ---------- top-level assembly ----------

_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", "\x00"])

def _with_ws(s):
    return st.tuples(_ws, st.just(s), _ws).map(lambda t: t[0] + t[1] + t[2])

_top = st.one_of(
    _value,
    _deep,
    # BOM prefix
    _value.map(lambda s: "\ufeff" + s),
    # trailing content (accepted)
    st.tuples(_value, st.sampled_from(["abc", " 1 2", "\x00junk", "null"])).map(
        lambda t: t[0] + t[1]
    ),
    # whitespace around
    _value.flatmap(_with_ws),
    # empty / malformed top-level
    st.sampled_from([
        "", " ", "\x00", ",", ":", "]", "}", "tru", "nul", "fals",
        "-", "+1", ".5", "NaN", "Infinity", "\ufeff",
        # extra malformed top-level tokens
        "truefalse", "nullnull", "{}[]", "[}", "{]", "[[]", "[]]",
        '{"a":1}{"b":2}', "[1][2]", "1 2", "\ufeff\ufeff1",
    ]),
    # improved: whitespace-separated token streams and interleaved
    # whitespace/control characters between tokens to hit lexer/parser
    # branch coverage that single-value tests miss.
    st.lists(
        st.one_of(
            _value,
            st.sampled_from([
                ",", ":", "[", "]", "{", "}", "tru", "fals", "nul",
                "1", "-", "+", ".", "e", "E", '"', "\\", "0x", "1e",
            ]),
        ),
        min_size=1, max_size=8,
    ).flatmap(
        lambda toks: st.lists(
            st.sampled_from(["", " ", "\t", "\n", "\r", "\x00", "  "]),
            min_size=len(toks) + 1, max_size=len(toks) + 1,
        ).map(lambda seps: "".join(
            seps[i] + toks[i] for i in range(len(toks))
        ) + seps[-1])
    ),
    # improved: object/array with interleaved whitespace and control chars
    # between structural tokens to exercise parser whitespace-skipping and
    # error-recovery branches (branch coverage gap).
    st.lists(
        st.one_of(
            st.just("{"),
            st.just("}"),
            st.just("["),
            st.just("]"),
            st.just(","),
            st.just(":"),
            _string,
            _number,
            _literal,
            st.sampled_from(["tru", "fals", "nul", "-", "+", ".", "e", "E", '"', "\\", "0x", "1e"]),
        ),
        min_size=1, max_size=10,
    ).flatmap(
        lambda toks: st.lists(
            st.sampled_from(["", " ", "\t", "\n", "\r", "\x00", "  ", "\x0b", "\x0c"]),
            min_size=len(toks) + 1, max_size=len(toks) + 1,
        ).map(lambda seps: "".join(
            seps[i] + toks[i] for i in range(len(toks))
        ) + seps[-1])
    ),
    # improved: mutations of valid values (deletions, insertions, duplications)
    # to reach parser error-recovery branches that pure generation misses.
    _value.flatmap(
        lambda s: st.one_of(
            # delete a random interior character
            st.integers(min_value=0, max_value=max(0, len(s) - 1)).map(
                lambda i: s[:i] + s[i + 1:] if s else s
            ),
            # duplicate a random interior character
            st.integers(min_value=0, max_value=max(0, len(s) - 1)).map(
                lambda i: s[:i] + s[i] + s[i:] if s else s
            ),
            # insert a structural/whitespace char at a random position
            st.tuples(
                st.integers(min_value=0, max_value=len(s)),
                st.sampled_from([",", ":", "[", "]", "{", "}", " ", "\x00", "\\", '"']),
            ).map(lambda t: s[:t[0]] + t[1] + s[t[0]:]),
            # truncate at a random position
            st.integers(min_value=0, max_value=len(s)).map(lambda i: s[:i]),
        )
    ),
)

strategy = _top
```