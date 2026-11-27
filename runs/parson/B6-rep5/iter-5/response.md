```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Basic lexical pieces
# ---------------------------------------------------------------------------

# Safe code points for inside strings (no raw NUL, no raw control chars,
# no quote, no backslash).  We allow a broad Unicode range.
_safe_chars = st.characters(
    blacklist_categories=("Cs",),  # avoid lone surrogates in Python str
    blacklist_characters='"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                         '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f'
                         '\\',
)

_hex = "0123456789abcdefABCDEF"

def _hex4():
    return st.text(alphabet=_hex, min_size=4, max_size=4)

_unicode_escape = _hex4().map(lambda h: "\\u" + h)

# Surrogate escapes (lone or paired)
_surrogate_escape = st.sampled_from([
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
    "\\uD800\\uDC00",  # valid pair
    "\\uDBFF\\uDFFF",  # valid pair
    "\\uD800\\uD800",  # invalid pair
])

_simple_escape = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

_escape = st.one_of(_simple_escape, _unicode_escape, _surrogate_escape)

_string_char = st.one_of(_safe_chars, _escape)

# A well-formed JSON string body (without surrounding quotes)
_string_body = st.lists(_string_char, max_size=12).map("".join)

# A complete well-formed string
_string = _string_body.map(lambda b: '"' + b + '"')

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_digit = st.integers(min_value=0, max_value=9).map(str)
_nonzero_digit = st.integers(min_value=1, max_value=9).map(str)

_int_part = st.one_of(
    st.just("0"),
    _nonzero_digit.flatmap(lambda d: st.lists(_digit, min_size=0, max_size=18).map(lambda ds: d + "".join(ds))),
)

_frac_part = st.lists(_digit, min_size=1, max_size=18).map(lambda ds: "." + "".join(ds))

_exp_part = st.builds(
    lambda e, sign, digits: e + sign + digits,
    e=st.sampled_from(["e", "E"]),
    sign=st.sampled_from(["", "+", "-"]),
    digits=st.lists(_digit, min_size=1, max_size=5).map("".join),
)

_number = st.builds(
    lambda sign, ip, fp, ep: sign + ip + fp + ep,
    sign=st.sampled_from(["", "-"]),
    ip=_int_part,
    fp=st.one_of(st.just(""), _frac_part),
    ep=st.one_of(st.just(""), _exp_part),
)

# Extreme magnitudes / overflow
_extreme_number = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-309", "1e999999", "-1e999999",
    "1" + "0" * 400, "-" + "9" * 400,
    "0.0000" + "0" * 300 + "1",
    "1e+0000000001", "1E-0000000001",
    "123456789012345678901234567890",
])

# Malformed / lenient numbers
_malformed_number = st.sampled_from([
    "+1", ".5", "-.5", "1.", "01", "-01", "00", "1e", "1e+", "1E-",
    "-", "-.", "+", "0x10", "1_000", "Infinity", "NaN", "-Infinity",
    "1.2.3", "1e1e1", "--1", "+-1",
])

# ---------------------------------------------------------------------------
# Malformed fragments (near-valid-but-broken)
# ---------------------------------------------------------------------------

_unterminated_string = _string_body.map(lambda b: '"' + b)  # missing closing quote

_malformed_value = st.one_of(
    _malformed_number,
    _unterminated_string,
    st.just("tru"), st.just("fals"), st.just("nul"),
    st.just("True"), st.just("NULL"),
    st.just("'single'"),
    st.just(""),
)

# ---------------------------------------------------------------------------
# Recursive JSON values
# ---------------------------------------------------------------------------

# Leaf values (non-recursive)
_leaf = st.one_of(
    _string,
    _number,
    _extreme_number,
    st.sampled_from(["true", "false", "null"]),
    _malformed_value,
)

# Key for object pairs
_key = st.one_of(_string, _unterminated_string)

def _join(parts):
    return "".join(parts)

@st.composite
def _json_value(draw, depth):
    """Draw a JSON value, with recursion bounded by *depth*."""
    if depth <= 0:
        return draw(_leaf)

    kind = draw(st.integers(min_value=0, max_value=4))
    if kind <= 1:
        return draw(_leaf)
    elif kind == 2:
        # object
        n = draw(st.integers(min_value=0, max_value=4))
        pairs = []
        for _ in range(n):
            k = draw(_key)
            v = draw(_json_value(depth - 1))
            pairs.append(k + ":" + v)
        # occasionally duplicate a key
        if pairs and draw(st.booleans()):
            pairs.append(draw(st.sampled_from(pairs)))
        return "{" + ",".join(pairs) + "}"
    else:
        # array
        n = draw(st.integers(min_value=0, max_value=5))
        items = [draw(_json_value(depth - 1)) for _ in range(n)]
        return "[" + ",".join(items) + "]"


# Bounded-depth recursive value
_value = st.integers(min_value=0, max_value=6).flatmap(lambda d: _json_value(d))

# ---------------------------------------------------------------------------
# Deep nesting near the parser's 2048 cap
# ---------------------------------------------------------------------------

def _deep_nesting(depth, opener, closer, inner):
    return opener * depth + inner + closer * depth

# Depths concentrated near the 2048 limit
_deep_depth = st.one_of(
    st.integers(min_value=1, max_value=10),
    st.integers(min_value=1000, max_value=2048),
    st.integers(min_value=2040, max_value=2060),
    st.integers(min_value=2049, max_value=2100),
)

_deep_array = st.builds(
    lambda d, inner: _deep_nesting(d, "[", "]", inner),
    d=_deep_depth,
    inner=st.one_of(st.just("0"), st.just('"x"'), st.just("null"), st.just(""), st.just("1e309")),
)

_deep_object = st.builds(
    lambda d, inner: _deep_nesting(d, '{"k":', "}", inner),
    d=_deep_depth,
    inner=st.one_of(st.just("0"), st.just('"x"'), st.just("null"), st.just("")),
)

# ---------------------------------------------------------------------------
# Edge-case literals
# ---------------------------------------------------------------------------

_edge_literals = st.sampled_from([
    "{}", "[]", "null", "true", "false", "0", "-0", '""',
    '{"":0}', '{"a":{}}', '[[]]', '[{}]', '[[[]]]',
    '{"a":1,"a":2}',            # duplicate keys (rejected)
    '{"a":1,"b":2,"a":3}',      # duplicate keys
    '{"k":0,"k":1}',
    '{"a":1,}',                 # trailing comma
    '[1,2,]',                   # trailing comma
    '[1,,2]',                   # double comma
    '[,]',                      # leading comma
    '{"a" 1}',                  # missing colon
    '{"a":}',                   # missing value
    '{:1}',                     # missing key
    '{"a":1',                   # unterminated object
    '[1,2',                     # unterminated array
    '"unterminated',            # unterminated string
    '"\\u0000"',                # escaped NUL (fine)
    '"\\uD800"',                # lone surrogate escape
    '"\\uD800\\uDC00"',         # valid surrogate pair
    '"\\uD800\\uD800"',         # invalid pair
    '"\\uZZZZ"',                # bad hex
    '"\\q"',                    # bad escape
    '"a\x01b"',                 # raw control char in string (malformed)
    '"a\tb"',                   # raw tab (malformed per grammar)
    '1abc',                     # trailing content (accepted)
    '1 garbage',                # trailing content (accepted)
    '[]xyz',                    # trailing content (accepted)
    'null null',                # trailing content
    '-',                        # lone sign (accepted as 0)
    '-.',                       # lone sign + dot
    '1e309',                    # overflow (rejected)
    '-1e309',
    '1e-309',                   # underflow
    '0.1e1',
    '1E+2',
    '1e01',                     # leading zero in exponent (allowed)
    '100000000000000000000000',
    '01',                       # leading zero (malformed)
    '-01',
    '+1',
    '.5',
    '1.',
    '"\\/"',
    '"\\\\"',
    '"\\b\\f\\n\\r\\t"',
])

# ---------------------------------------------------------------------------
# Top-level strategy
# ---------------------------------------------------------------------------

_core = st.one_of(
    _value,
    _deep_array,
    _deep_object,
    _edge_literals,
    _malformed_value,
)

# Occasionally add trailing content (accepted by parser) or surrounding WS.
_trailing = st.one_of(
    st.just(""),
    st.just(" "),
    st.just("\n"),
    st.just(" garbage"),
    st.just("abc"),
    st.just(" null"),
    st.just("\t\r "),
)

_leading_ws = st.one_of(st.just(""), st.just(" "), st.just("\n\t"), st.just("  "))

def _assemble(lead, core, trail):
    return lead + core + trail

# IMPROVED: frequently generate pure-whitespace-only and empty inputs, which
# are common parser edge cases that the previous strategy rarely produced
# (the core always had at least one non-whitespace token).  We also bias
# toward interesting whitespace characters (form feed, vertical tab, CR, NUL
# is excluded by the filter but other control WS are valid JSON WS).
_ws_only = st.lists(
    st.sampled_from([" ", "\t", "\n", "\r", "\x0b", "\x0c"]),
    min_size=0,
    max_size=8,
).map("".join)

# IMPROVED: generate raw NUL / control bytes (as \x00) which the filter below
# will strip, but also generate them via escapes that survive. We add a
# dedicated generator for inputs containing a literal NUL to exercise the
# parser's NUL-handling, without relying on the filter to drop them all.
_nul_containing = st.builds(
    lambda a, b: a + "\x00" + b,
    a=st.one_of(st.just(""), st.just(" "), st.just("["), st.just('"')),
    b=st.one_of(st.just(""), st.just(" "), st.just("]"), st.just('"'), st.just("0")),
)

# IMPROVED: generate inputs with long runs of a single structural character
# (e.g. many commas or colons) which stress the parser's tokenizer and error
# recovery paths beyond simple deep nesting.
_run_char = st.sampled_from([",", ":", "[", "]", "{", "}", '"', " ", "\n"])
_long_run = st.builds(
    lambda c, n, pre, post: pre + c * n + post,
    c=_run_char,
    n=st.integers(min_value=1, max_value=4096),
    pre=st.one_of(st.just(""), st.just("["), st.just("{"), st.just('"')),
    post=st.one_of(st.just(""), st.just("]"), st.just("}"), st.just('"'), st.just("0")),
)

# IMPROVED: tokenize-style fuzzing that interleaves valid JSON lexical tokens
# (strings, numbers, literals, brackets, commas, colons) in random orders.
# This exercises the parser's tokenizer and error-recovery paths far more
# thoroughly than only generating structurally-valid (or single-token-broken)
# documents, since it produces arbitrary token sequences with correct
# lexing but broken grammar.
_token = st.one_of(
    _string,
    _number,
    _extreme_number,
    st.sampled_from([
        "true", "false", "null",
        "{", "}", "[", "]",
        ",", ":", " ",
    ]),
)

_token_soup = st.lists(_token, min_size=1, max_size=24).map("".join)

# IMPROVED: byte-level mutation of a valid document: take a valid JSON value
# and randomly insert/delete/replace a few characters to produce near-miss
# inputs that exercise the parser's error handling at arbitrary offsets.
_mutate_chars = st.sampled_from(
    list('{}[],:"\\0123456789.eE+-tfnu \t\n\r') + ["\x00", "\x01", "\xff"]
)

@st.composite
def _mutated(draw):
    base = draw(_value)
    n_edits = draw(st.integers(min_value=1, max_value=4))
    s = list(base)
    for _ in range(n_edits):
        op = draw(st.integers(min_value=0, max_value=2))
        if op == 0 or not s:
            # insert
            pos = draw(st.integers(min_value=0, max_value=len(s)))
            s.insert(pos, draw(_mutate_chars))
        elif op == 1:
            # delete
            pos = draw(st.integers(min_value=0, max_value=len(s) - 1))
            del s[pos]
        else:
            # replace
            pos = draw(st.integers(min_value=0, max_value=len(s) - 1))
            s[pos] = draw(_mutate_chars)
    return "".join(s)

strategy = st.one_of(
    _ws_only,
    _nul_containing,
    _long_run,
    _token_soup,
    _mutated(),
    st.builds(
        _assemble,
        lead=_leading_ws,
        core=_core,
        trail=_trailing,
    ),
)
```