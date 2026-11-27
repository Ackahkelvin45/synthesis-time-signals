```python
import json
from hypothesis import strategies as st


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------

# Safe code points for strings (no raw NUL, no unescaped control chars).
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # avoid lone surrogates in Python str
    blacklist_characters="\x00\"\\\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
    "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
)

_escape_sequences = st.sampled_from(
    [
        '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
        "\\u0000", "\\u0001", "\\u001f", "\\u0020", "\\u007f",
        "\\u00e9", "\\u20ac", "\\uffff", "\\uFFFF",
        "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",  # surrogate escapes
        "\\uD834\\uDD1E",  # valid surrogate pair
        "\\u12ab", "\\uABCD", "\\u000a", "\\u000d",
    ]
)

_safe_run = st.text(_safe_chars, min_size=0, max_size=8)


def _string_body():
    return st.one_of(
        _safe_run,
        st.lists(
            st.one_of(_safe_run, _escape_sequences), max_size=6
        ).map("".join),
    )


_string = _string_body().map(lambda s: '"' + s + '"')


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_int_digits = st.text("0123456789", min_size=1, max_size=20)
_nonzero_lead = st.tuples(
    st.sampled_from("123456789"), st.text("0123456789", max_size=19)
).map("".join)

_int_part = st.one_of(
    st.just("0"),
    _nonzero_lead,
    _int_digits,  # may include leading zeros -> exercise reject path
    st.just(""),
)

_frac_part = st.one_of(
    st.just(""),
    st.tuples(st.just("."), st.text("0123456789", min_size=1, max_size=20)).map("".join),
    st.just("."),  # trailing dot, malformed-ish
)

_exp_part = st.one_of(
    st.just(""),
    st.tuples(
        st.sampled_from("eE"),
        st.sampled_from(["", "+", "-"]),
        st.text("0123456789", min_size=1, max_size=6),
    ).map("".join),
)

_sign = st.one_of(st.just(""), st.just("-"), st.just("+"))

_number = st.tuples(_sign, _int_part, _frac_part, _exp_part).map("".join)

# Extreme magnitudes / overflow values.
_extreme_numbers = st.sampled_from(
    [
        "1e309", "-1e309", "1e308", "1e-309", "1E400", "-1E400",
        "1.7976931348623157e308", "1.8e308", "5e-324", "1e-400",
        "0e0", "0.0", "-0", "-0.0", "1e01", "1E+01", "1e-01",
        "123456789012345678901234567890",
        "9" * 30, "0." + "0" * 20 + "1",
        ".5", "1.", "-.", "+1", "+0.5", "01", "00", "-01",
        "1e", "1e+", "1e-", ".", "-",
    ]
)

any_number = st.one_of(_number, _extreme_numbers)


# ---------------------------------------------------------------------------
# Malformed fragments
# ---------------------------------------------------------------------------

_malformed_atoms = st.sampled_from(
    [
        ",", ",,", ":", "::", "{", "}", "[", "]", "{}", "[]",
        '{"a"', '{"a":', '{"a":1', '{"a":1,', '{"a":1,}',
        '["a"', '["a",', '["a",]', "[,", "[,]", "{,}", "{:}",
        '"', '""', '"abc', '"abc\\', '\\', '\\u', '\\u12', '\\uZZZZ',
        "true", "false", "null", "tru", "fals", "nul", "True", "NULL",
        " ", "\t", "\n", "\r", "\x0b", "\x0c",
        "1abc", "[]xyz", "1 garbage", "-.5", "0x10", "1_000",
        "NaN", "Infinity", "-Infinity",
    ]
)


# ---------------------------------------------------------------------------
# Recursive JSON structure
# ---------------------------------------------------------------------------

def _make_leaf():
    return st.one_of(
        _string,
        any_number,
        st.sampled_from(["true", "false", "null"]),
    )


def _make_pair(value_strategy, key_strategy):
    return st.tuples(key_strategy, st.just(":"), value_strategy).map("".join)


def _make_obj(value_strategy, key_strategy):
    pair = _make_pair(value_strategy, key_strategy)
    nonempty = st.lists(pair, min_size=1, max_size=5).map(lambda ps: "{" + ",".join(ps) + "}")
    return st.one_of(st.just("{}"), nonempty)


def _make_arr(value_strategy):
    nonempty = st.lists(value_strategy, min_size=1, max_size=5).map(
        lambda vs: "[" + ",".join(vs) + "]"
    )
    return st.one_of(st.just("[]"), nonempty)


_value = st.recursive(
    _make_leaf(),
    lambda children: st.one_of(
        _make_obj(children, _string),
        _make_arr(children),
    ),
    max_leaves=12,
)


# ---------------------------------------------------------------------------
# Deep nesting near the 2048 cap
# ---------------------------------------------------------------------------

def _deep_nesting():
    depth = st.integers(min_value=1, max_value=2100)
    opener = st.sampled_from(["[", "{"])
    closer = st.sampled_from(["]", "}"])

    def build(d, o, c):
        if d > 2048:
            return o * d + "0" + c * d
        # concentrate near the limit but keep some variety
        return o * d + "0" + c * d

    return st.tuples(depth, opener, closer).map(
        lambda t: build(t[0], t[1], t[2])
    )


_deep = _deep_nesting()


# ---------------------------------------------------------------------------
# Malformed whole documents
# ---------------------------------------------------------------------------

def _malformed_doc():
    parts = st.lists(_malformed_atoms, min_size=1, max_size=6).map("".join)
    return parts


_malformed = _malformed_doc()


# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

# Structured mutation: take a valid document and inject a malformed atom or
# truncate it, to hit error-handling branches that pure well-formed inputs miss.
def _mutate(valid):
    def apply(t):
        doc, atom, mode = t
        if mode == 0:
            # truncate at a random-ish position
            n = len(doc)
            cut = (len(atom) * 7) % (n + 1)
            return doc[:cut]
        if mode == 1:
            # insert malformed atom at a position derived from atom length
            pos = (len(atom) * 3) % (len(doc) + 1)
            return doc[:pos] + atom + doc[pos:]
        if mode == 2:
            # append a malformed atom
            return doc + atom
        return doc + atom + "]"  # trailing closer

    return st.tuples(valid, _malformed_atoms, st.integers(0, 3)).map(apply)


_mutated = _mutate(_value)

# Byte-level corruption of valid documents: flip/delete/duplicate characters
# and inject raw control bytes and lone high bytes to stress lexer edge cases.
_raw_bytes = st.sampled_from(
    ["\x00", "\x01", "\x1f", "\x7f", "\x80", "\xff", "\x0b", "\x0c", "\\", '"', "\x1b"]
)


def _byte_corrupt(valid):
    def apply(t):
        doc, junk, mode, pos_mod = t
        n = len(doc)
        if n == 0:
            return junk
        pos = pos_mod % n
        if mode == 0:
            return doc[:pos] + junk + doc[pos:]
        if mode == 1:
            return doc[:pos] + doc[pos + 1:]
        if mode == 2:
            return doc[:pos] + doc[pos] + doc[pos:]
        return doc[:pos] + junk + doc[pos + 1:]

    return st.tuples(
        valid, _raw_bytes, st.integers(0, 3), st.integers(0, 1000)
    ).map(apply)


_byte_corrupted = _byte_corrupt(_value)

# Whitespace-padded documents: exercise whitespace skipping in the lexer.
_ws = st.sampled_from([" ", "\t", "\n", "\r", "\x0b", "\x0c"])
_padded = st.tuples(
    st.lists(_ws, max_size=4).map("".join),
    _value,
    st.lists(_ws, max_size=4).map("".join),
).map(lambda t: t[0] + t[1] + t[2])

# Concatenations of multiple valid documents: exercise trailing-data handling.
_concat = st.lists(_value, min_size=2, max_size=3).map("".join)


strategy = st.one_of(
    _value,
    _mutated,
    _byte_corrupted,
    _padded,
    _concat,
    _deep,
    _malformed,
    _extreme_numbers,
    st.sampled_from(
        [
            "",
            " ",
            "\t\n\r ",
            "-",
            "+",
            ".",
            "1e309",
            "{}",
            "[]",
            '{"a":1,"a":2}',  # duplicate keys
            '{"k":0,"k":1}',
            '{"a":1,}',
            '{"a" 1}',
            '["a",,]',
            '["a" "b"]',
            '"unterminated',
            '"\\uD800"',
            '"\\uD800\\uDC00"',
            '"\\u0000"',
            '"\x01\x02"',
            "1abc",
            "[]xyz",
            "1 garbage",
            "-.",
            ".5",
            "1.",
            "01",
            "+1",
            "nul",
            "tru",
            "fals",
            "NaN",
            "Infinity",
            "-Infinity",
            "1_000",
            "0x10",
            '{"a":1}{"b":2}',
            "[1][2]",
            "truefalse",
            "nullnull",
        ]
    ),
)
```