```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Primitive building blocks
# ---------------------------------------------------------------------------

# Characters that are "safe" inside a JSON string per the grammar.
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # avoid lone surrogates by default
    blacklist_characters='"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                         '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f\\',
)

# Raw control / NUL bytes the parser tolerates inside strings.
_control_chars = st.sampled_from(
    [chr(i) for i in range(0x00, 0x20)] + ["\x7f"]
)

# Simple escapes.
_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_hex_digits = st.sampled_from("0123456789abcdefABCDEF")


def _hex4():
    return st.tuples(*([_hex_digits] * 4)).map(lambda t: "".join(t))


_unicode_escape = st.tuples(st.just("\\u"), _hex4()).map(lambda t: t[0] + t[1])

# Surrogate escapes: lone (rejected by parser) and paired (valid).
_high_surrogate = st.integers(min_value=0xD800, max_value=0xDBFF)
_low_surrogate = st.integers(min_value=0xDC00, max_value=0xDFFF)


def _u_escape_from_cp(cp):
    return "\\u%04x" % cp


_lone_surrogate_escape = st.one_of(_high_surrogate, _low_surrogate).map(_u_escape_from_cp)
_paired_surrogate_escape = st.tuples(_high_surrogate, _low_surrogate).map(
    lambda t: _u_escape_from_cp(t[0]) + _u_escape_from_cp(t[1])
)

_string_atom = st.one_of(
    _safe_chars,
    _control_chars,
    _simple_escapes,
    _unicode_escape,
    _lone_surrogate_escape,
    _paired_surrogate_escape,
)

_string_body = st.lists(_string_atom, max_size=12).map(lambda xs: "".join(xs))

# A proper quoted string.
_string = st.tuples(st.just('"'), _string_body, st.just('"')).map(
    lambda t: t[0] + t[1] + t[2]
)

# Near-valid: unterminated string (no closing quote).
_unterminated_string = st.tuples(st.just('"'), _string_body).map(lambda t: t[0] + t[1])

# Single-quoted string (invalid for JSON).
_single_quoted_string = st.tuples(st.just("'"), _string_body, st.just("'")).map(
    lambda t: t[0] + t[1] + t[2]
)

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digits = st.text(alphabet="0123456789", min_size=1, max_size=6)
_nonzero_digits = st.text(alphabet="123456789", min_size=1, max_size=6)

_int_part = st.one_of(
    st.just("0"),
    st.tuples(st.sampled_from("123456789"), st.text(alphabet="0123456789", max_size=6)).map(
        lambda t: t[0] + t[1]
    ),
)

_frac_part = st.tuples(st.just("."), _digits).map(lambda t: t[0] + t[1])

_exp_part = st.tuples(
    st.sampled_from("eE"),
    st.one_of(st.just(""), st.sampled_from("+-")),
    _digits,
).map(lambda t: t[0] + t[1] + t[2])

_optional_sign = st.one_of(st.just(""), st.just("-"))

_valid_number = st.tuples(
    _optional_sign,
    _int_part,
    st.one_of(st.just(""), _frac_part),
    st.one_of(st.just(""), _exp_part),
).map(lambda t: t[0] + t[1] + t[2] + t[3])

# Extreme magnitudes / exponents.
_extreme_number = st.sampled_from(
    ["1e309", "-1e309", "1e-9999", "1E+9999", "0e0", "1e000000000000000000000",
     "9" * 40, "-" + "9" * 40, "1" + "0" * 100, "0." + "0" * 50 + "1"]
)

# Malformed numbers (parser rejects many but not all).
_malformed_number = st.sampled_from(
    ["+1", ".5", "-.5", "1.", "01", "-", "+", "--1", "1..2", "1e", "1e+", "1e-",
     "0x10", "0X1F", "NaN", "Infinity", "-Infinity", "1 2", "1abc", "0x", "1.e5"]
)

_number = st.one_of(_valid_number, _extreme_number, _malformed_number)

# ---------------------------------------------------------------------------
# Literals and malformed tokens
# ---------------------------------------------------------------------------

_literal = st.sampled_from(["true", "false", "null"])

_malformed_token = st.sampled_from(
    ["tru", "fals", "nul", "True", "FALSE", "NULL", "NaN", "Infinity", "-Infinity"]
)

# ---------------------------------------------------------------------------
# Recursive JSON values
# ---------------------------------------------------------------------------

# Depth budget: concentrate near the 1000-level limit but keep the typical
# case small so tests run fast.  We build depth via a recursive strategy.
_MAX_DEPTH = 1000

_key = st.one_of(_string, _single_quoted_string)

# A "pair" is a string, colon, value -- but at this stage we don't know the
# value strategy (recursive), so pairs are built inside the recursive call.
_leaf = st.one_of(
    _string,
    _unterminated_string,
    _single_quoted_string,
    _number,
    _literal,
    _malformed_token,
    _control_chars.map(lambda c: '"' + c + '"'),
)

# Malformed fragments to sprinkle at depth boundaries.
_malformed_frag = st.sampled_from(
    ["", ",", ",,", ":", "::", "{", "}", "[", "]", '{"a"', '["', '{"a":',
     '{"a":,}', "[,]", "[1,]", '{"a":1,}', '"unterminated', "1,2", "{}extra"]
)


def _build_value(depth):
    """Return a strategy that produces a value at most `depth` levels deep."""
    if depth <= 0:
        return _leaf

    inner = st.deferred(lambda: _build_value(depth - 1))

    # Object: '{' pair (',' pair)* '}'
    pair = st.tuples(_key, st.just(":"), inner).map(lambda t: t[0] + t[1] + t[2])
    pairs = st.lists(pair, min_size=1, max_size=3).map(lambda xs: ",".join(xs))
    obj_full = st.tuples(st.just("{"), pairs, st.just("}")).map(lambda t: t[0] + t[1] + t[2])
    obj_empty = st.just("{}")
    obj = st.one_of(obj_full, obj_empty)

    # Array: '[' value (',' value)* ']'
    arr_items = st.lists(inner, min_size=1, max_size=3).map(lambda xs: ",".join(xs))
    arr_full = st.tuples(st.just("["), arr_items, st.just("]")).map(lambda t: t[0] + t[1] + t[2])
    arr_empty = st.just("[]")
    arr = st.one_of(arr_full, arr_empty)

    return st.one_of(inner, obj, arr, _malformed_frag)


# Typical values: shallow depth.
_shallow_value = _build_value(4)

# Deep values: near the parser's nesting limit.
def _deep_nesting_strategy():
    """Build nested arrays/objects at a chosen depth near 1000."""
    def make(depth, opener, closer):
        return opener * depth + "0" + closer * depth

    return st.integers(min_value=900, max_value=1005).flatmap(
        lambda d: st.one_of(
            st.just(make(d, "[", "]")),
            st.just(make(d, '{"a":' , "}")),
        )
    )


_deep_value = _deep_nesting_strategy()

# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

# A BOM-prefixed value (parser accepts).
_bom_prefixed = _shallow_value.map(lambda v: "\ufeff" + v)

# Valid value followed by trailing junk (parser accepts; stops after value).
_trailing_junk = st.tuples(
    _shallow_value,
    st.sampled_from(["abc", " 1 2", "\x00", "xyz", "[]", "{}", "null"]),
).map(lambda t: t[0] + t[1])

# Raw NUL after a value.
_nul_after = _shallow_value.map(lambda v: v + "\x00")

# Complete valid JSON via json.dumps (ensures at least some strictly valid).
_valid_json = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(min_value=-10**6, max_value=10**6),
        st.floats(allow_nan=False, allow_infinity=False),
        st.text(max_size=10),
    ),
    lambda children: st.one_of(
        st.lists(children, max_size=3),
        st.dictionaries(st.text(max_size=5), children, max_size=3),
    ),
    max_leaves=20,
).map(json.dumps)

# Deeply nested malformed structures: balanced openers with missing closers,
# stray closers, and interleaved junk to stress depth tracking / recovery.
def _deep_malformed_strategy():
    def build(depth, opener, closer, junk):
        return opener * depth + junk + closer * max(0, depth - 1)

    return st.integers(min_value=900, max_value=1005).flatmap(
        lambda d: st.one_of(
            st.just(build(d, "[", "]", "0")),          # one closer short
            st.just(build(d, '{"a":', "}", "0")),      # one closer short
            st.just("[" * d),                          # all openers
            st.just("]" * d),                          # all closers
            st.just("[" * d + "]" * (d + 3)),          # extra closers
            st.just(("[" * d) + "0" + ("]" * d) + "x"),# trailing junk
            st.just(("[" * d) + "," + ("]" * d)),      # empty slot deep
            st.just(('{"a":' * d) + "0" + ("}" * d) + "{}"),
        )
    )


_deep_malformed = _deep_malformed_strategy()

# New: deeply nested structures with small depth (to hit intermediate depth
# boundaries and parser recovery) mixed with deep cases.
def _mid_nesting_strategy():
    return st.integers(min_value=1, max_value=64).flatmap(
        lambda d: st.one_of(
            st.just("[" * d + "0" + "]" * d),
            st.just('{"a":' * d + "0" + "}" * d),
            st.just("[" * d + "0" + "]" * (d - 1)),
            st.just("[" * (d - 1) + "0" + "]" * d),
            st.just(("[" * d) + "," + ("]" * d)),
        )
    )


_mid_nesting = _mid_nesting_strategy()

# New: strings with pathological escape content, long runs of escapes, and
# boundary escapes designed to break unicode handling.
_pathological_string = st.one_of(
    st.just('"' + "\\u" + "0" * 4 + '"'),
    st.just('"' + "\\uD800" + "\\uDC00" + '"'),
    st.just('"' + "\\uD800" + '"'),
    st.just('"' + "\\uDC00" + "\\uD800" + '"'),
    st.just('"' + "\\" * 50 + '"'),
    st.just('"' + "\\u" * 20 + '"'),
    st.just('"' + "a" * 5000 + '"'),
    st.just('"' + "\\n" * 1000 + '"'),
    st.just('"' + "\\u0000" + '"'),
    st.just('"' + "\x00" * 100 + '"'),
    st.just('"\\u' + "FF" * 4 + '"'),
)

# New: whitespace-heavy documents stressing tokenizer whitespace handling.
_whitespace_doc = st.tuples(
    st.text(alphabet=" \t\r\n", min_size=0, max_size=20),
    _shallow_value,
    st.text(alphabet=" \t\r\n", min_size=0, max_size=20),
).map(lambda t: t[0] + t[1] + t[2])

# New: structural fuzz combining multiple valid values with separators that
# should be rejected but must not crash the parser.
_structural_fuzz = st.tuples(
    _shallow_value,
    st.sampled_from(["", ",", ":", ";", " ", "\n", "\t", "\x00", "|"]),
    _shallow_value,
).map(lambda t: t[0] + t[1] + t[2])

# NEW: byte-level fuzz of the JSON grammar.  Builds a document by choosing a
# random permutation of structural tokens, plus random unicode text, so the
# parser sees unfamiliar but grammar-adjacent sequences.  This exercises the
# tokenizer and error-recovery paths that the structured strategies above may
# not reach.
_byte_fuzz_tokens = st.sampled_from(
    ["{", "}", "[", "]", ":", ",", '"', "'", "\\", " ", "\n", "\t", "\r",
     "true", "false", "null", "0", "1", "-", ".", "e", "+", "\\u", "\\n",
     "\\\"", "\\/", "\x00", "\x7f", "\ufeff", "a", "Z", "9"]
)

_random_document = st.lists(
    st.one_of(_byte_fuzz_tokens, st.text(alphabet="abcXYZ0129{}[]:,\"\\ \n\t", max_size=4)),
    min_size=1,
    max_size=25,
).map(lambda xs: "".join(xs))

# NEW: targeted near-miss documents that are one mutation away from valid.
def _near_miss_strategy():
    valid = _valid_json
    mutations = st.sampled_from(
        [
            lambda s: s[:-1] if s else s,                # drop final char
            lambda s: s[1:] if s else s,                 # drop first char
            lambda s: s.replace('"', "'", 1),            # swap a quote
            lambda s: s + ",",                           # trailing comma
            lambda s: s + "]",                           # stray closer
            lambda s: "[" + s,                           # stray opener
            lambda s: s.replace(":", "", 1),             # drop a colon
            lambda s: s.replace(",", "", 1),             # drop a comma
            lambda s: s + "\x00",                        # trailing NUL
            lambda s: s.replace("true", "tru", 1),       # truncated literal
            lambda s: s.replace("null", "nul", 1),
            lambda s: s.replace("false", "fals", 1),
        ]
    )
    return st.tuples(valid, mutations).map(lambda t: t[1](t[0]))


_near_miss = _near_miss_strategy()

# NEW: mutation fuzzing of arbitrary shallow values (not just strictly valid
# json.dumps output).  Applies a random single-character edit at a random
# position, which tends to land inside tokens and structural punctuation
# where the parser is most likely to misbehave.
def _mutate_strategy():
    def mutate(s):
        if not s:
            return "x"
        i = len(s) // 2
        ops = [
            lambda: s[:i] + s[i + 1:],
            lambda: s[:i] + "{" + s[i:],
            lambda: s[:i] + "}" + s[i:],
            lambda: s[:i] + "[" + s[i:],
            lambda: s[:i] + "]" + s[i:],
            lambda: s[:i] + ":" + s[i:],
            lambda: s[:i] + "," + s[i:],
            lambda: s[:i] + '"' + s[i:],
            lambda: s[:i] + "\\" + s[i:],
            lambda: s[:i] + "\x00" + s[i:],
            lambda: s[:i] + "\ufeff" + s[i:],
        ]
        return ops[0]() if len(ops) == 0 else s

    return st.tuples(
        _shallow_value,
        st.integers(min_value=0, max_value=10),
    ).map(lambda t: _apply_mutation(t[0], t[1]))


def _apply_mutation(s, which):
    if not s:
        return "x"
    i = len(s) // 2
    ops = [
        s[:i] + s[i + 1:],
        s[:i] + "{" + s[i:],
        s[:i] + "}" + s[i:],
        s[:i] + "[" + s[i:],
        s[:i] + "]" + s[i:],
        s[:i] + ":" + s[i:],
        s[:i] + "," + s[i:],
        s[:i] + '"' + s[i:],
        s[:i] + "\\" + s[i:],
        s[:i] + "\x00" + s[i:],
        s[:i] + "\ufeff" + s[i:],
    ]
    return ops[which % len(ops)]


_mutated = st.tuples(_shallow_value, st.integers(min_value=0, max_value=10)).map(
    lambda t: _apply_mutation(t[0], t[1])
)

strategy = st.one_of(
    _shallow_value,
    _deep_value,
    _deep_malformed,
    _mid_nesting,
    _bom_prefixed,
    _trailing_junk,
    _nul_after,
    _valid_json,
    _malformed_token,
    _malformed_number,
    _unterminated_string,
    _single_quoted_string,
    _string,
    _pathological_string,
    _whitespace_doc,
    _structural_fuzz,
    _random_document,
    _near_miss,
    _mutated,
)
```