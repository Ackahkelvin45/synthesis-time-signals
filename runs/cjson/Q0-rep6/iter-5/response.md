```python
from hypothesis import strategies as st


# ---------------------------------------------------------------------------
# Leaf pieces
# ---------------------------------------------------------------------------

_SAFE_CHARS = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789"
    " _-.,;:!?@#$%^&*()[]{}<>/|~`+= "
)

# Raw control bytes and NUL are accepted inside strings by the parser.
_RAW_SPECIAL = "\x00\x01\x02\x07\x08\x09\x0a\x0b\x0c\x0d\x1f\x7f"

# Valid simple escapes.
_SIMPLE_ESC = ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]


def _hex4():
    return st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)


def _unicode_escape():
    return st.builds(lambda h: "\\u" + h, _hex4())


def _lone_surrogate_escape():
    # Lone surrogates: parser rejects these.
    return st.sampled_from(
        ["\\ud800", "\\udbff", "\\udc00", "\\udfff", "\\uD800", "\\uDC00"]
    )


def _surrogate_pair_escape():
    def mk(hi, lo):
        return "\\u" + hi + "\\u" + lo

    return st.builds(
        mk,
        st.sampled_from(["d800", "d801", "dbff", "D800", "DBFF"]),
        st.sampled_from(["dc00", "dc01", "dfff", "DC00", "DFFF"]),
    )


def _escape():
    return st.one_of(
        st.sampled_from(_SIMPLE_ESC),
        _unicode_escape(),
        _surrogate_pair_escape(),
        _lone_surrogate_escape(),
        # invalid escapes
        st.sampled_from(["\\x", "\\z", "\\u12", "\\u123", "\\uZZZZ", "\\U0041"]),
    )


def _string_body_piece():
    return st.one_of(
        st.text(alphabet=_SAFE_CHARS, min_size=0, max_size=12),
        st.sampled_from(list(_RAW_SPECIAL)),
        _escape(),
    )


def _string():
    return st.builds(
        lambda pieces: '"' + "".join(pieces) + '"',
        st.lists(_string_body_piece(), min_size=0, max_size=6),
    )


def _unterminated_string():
    return st.builds(
        lambda pieces: '"' + "".join(pieces),
        st.lists(_string_body_piece(), min_size=0, max_size=6),
    )


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

def _number():
    int_part = st.one_of(
        st.just("0"),
        st.from_regex(r"[1-9][0-9]{0,30}", fullmatch=True),
        # leading zeros (accepted by parser)
        st.from_regex(r"0[0-9]{1,10}", fullmatch=True),
    )

    sign = st.sampled_from(["", "-"])

    frac = st.one_of(
        st.just(""),
        st.builds(lambda d: "." + d, st.from_regex(r"[0-9]{1,20}", fullmatch=True)),
        # trailing dot (accepted by parser)
        st.just("."),
    )

    exp = st.one_of(
        st.just(""),
        st.builds(
            lambda e, s, d: e + s + d,
            st.sampled_from(["e", "E"]),
            st.sampled_from(["", "+", "-"]),
            st.from_regex(r"[0-9]{1,5}", fullmatch=True),
        ),
        # extreme exponents / overflow
        st.sampled_from(["e309", "e-309", "e999", "e308", "E+400", "e-400",
                         "e1000", "e-1000", "e2147483647", "e-2147483648"]),
    )

    normal = st.builds(lambda s, i, f, e: s + i + f + e, sign, int_part, frac, exp)

    special = st.sampled_from([
        "0x10", "0xFF", "0xdeadBEEF", "-0x1",
        "1.", "-1.", "0.", "01", "-01", "007",
        "1e309", "-1e309", "1e999", "1E400",
        "123456789012345678901234567890",
        "-0", "0.0", "-0.0",
    ])

    # malformed numbers the parser rejects
    bad = st.sampled_from([
        "-", "+1", ".5", "-.5", "+.5", "1e", "1e+", "1e-",
        "NaN", "Infinity", "-Infinity", "nan", "inf",
        "--1", "1..2", "1e1e1", "0x", "0xG",
    ])

    return st.one_of(normal, special, bad)


# ---------------------------------------------------------------------------
# Whitespace
# ---------------------------------------------------------------------------

_ws = st.text(alphabet=" \t\n\r", min_size=0, max_size=3)


# ---------------------------------------------------------------------------
# Recursive structure: obj/arr via st.recursive
# ---------------------------------------------------------------------------

def _leaf_value():
    return st.one_of(
        _string(),
        _number(),
        st.sampled_from(["true", "false", "null"]),
        # malformed literals
        st.sampled_from(["True", "FALSE", "Null", "tru", "fals", "nul"]),
        _unterminated_string(),
    )


def _pair(inner):
    key = st.one_of(_string(), _unterminated_string())
    sep = st.one_of(st.just(":"), st.just(""), st.just("::"), st.just(";"))
    return st.builds(
        lambda k, s, v: k + s + v,
        key,
        sep,
        inner,
    )


def _obj(inner):
    def build(pairs, trailing_comma, empty):
        if empty:
            return "{}"
        body = ",".join(pairs)
        if trailing_comma:
            body += ","
        return "{" + body + "}"

    return st.builds(
        build,
        st.lists(_pair(inner), min_size=0, max_size=4),
        st.booleans(),
        st.booleans(),
    )


def _arr(inner):
    def build(items, trailing_comma, empty, double_comma):
        if empty:
            return "[]"
        body = ",".join(items)
        if double_comma and items:
            body = body + ",,"
        if trailing_comma:
            body += ","
        return "[" + body + "]"

    return st.builds(
        build,
        st.lists(inner, min_size=0, max_size=4),
        st.booleans(),
        st.booleans(),
        st.booleans(),
    )


def _value():
    return st.recursive(
        _leaf_value(),
        lambda children: st.one_of(_obj(children), _arr(children)),
        max_leaves=20,
    )


# ---------------------------------------------------------------------------
# Deep nesting near the 1000-level limit
# ---------------------------------------------------------------------------

def _deep_nesting():
    # Depth near the ~1000 limit: bracket pairs around a simple value.
    depth = st.one_of(
        st.integers(min_value=0, max_value=10),
        st.integers(min_value=990, max_value=1005),
        st.sampled_from([999, 1000, 1001, 1002]),
    )
    kind = st.sampled_from(["arr", "obj", "mixed"])

    def build(d, k):
        inner = "0"
        if k == "arr":
            for _ in range(d):
                inner = "[" + inner + "]"
        elif k == "obj":
            for _ in range(d):
                inner = '{"k":' + inner + "}"
        else:
            for i in range(d):
                if i % 2 == 0:
                    inner = "[" + inner + "]"
                else:
                    inner = '{"k":' + inner + "}"
        return inner

    return st.builds(build, depth, kind)


# ---------------------------------------------------------------------------
# Whole-document assembly
# ---------------------------------------------------------------------------

def _json_document():
    def assemble(lead_ws, value, trail_ws, trailing_junk, bom):
        parts = []
        if bom:
            parts.append("\ufeff")
        parts.append(lead_ws)
        parts.append(value)
        parts.append(trail_ws)
        parts.append(trailing_junk)
        return "".join(parts)

    trailing_junk = st.one_of(
        st.just(""),
        st.just("\x00"),
        st.just("abc"),
        st.just(" 1 2"),
        st.just("\n\x00garbage"),
        st.just("{}"),
        st.just("]"),
        st.just('"x"'),
    )

    return st.builds(
        assemble,
        _ws,
        st.one_of(_value(), _deep_nesting()),
        _ws,
        trailing_junk,
        st.booleans(),
    )


def _malformed_top_level():
    return st.sampled_from([
        "",
        " ",
        "\x00",
        "{",
        "}",
        "[",
        "]",
        "{,}",
        "[,]",
        "[1,]",
        '{"a":1,}',
        '{"a"}',
        '{"a":}',
        '{:1}',
        "[1 2]",
        '{"a" 1}',
        "'single'",
        "{unquoted:1}",
        "tru",
        "nul",
        "fals",
        "1abc",
        "1 2",
        "\x00\x00",
        "[\x00]",
        '{"a":\x00}',
        "1,",
        ",",
        "::",
        "{\"a\":1}}",
        "[[[[",
        "]]]]",
    ])


# ---------------------------------------------------------------------------
# Mutation of valid documents (byte-level fuzzing of the parser)
# ---------------------------------------------------------------------------

_MUTATION_ALPHABET = (
    '{}[]",:0123456789.eE+-\\ \t\n\r\x00'
    "truefalsn"
)


def _mutate(text, ops):
    chars = list(text)
    for op in ops:
        kind = op[0]
        if kind == "del" and chars:
            idx = op[1] % len(chars)
            del chars[idx]
        elif kind == "ins":
            idx = op[1] % (len(chars) + 1)
            chars.insert(idx, op[2])
        elif kind == "rep" and chars:
            idx = op[1] % len(chars)
            chars[idx] = op[2]
        elif kind == "trunc" and chars:
            del chars[op[1] % len(chars):]
    return "".join(chars)


def _mutation_op():
    return st.one_of(
        st.builds(lambda i: ("del", i), st.integers(min_value=0, max_value=10**6)),
        st.builds(
            lambda i, c: ("ins", i, c),
            st.integers(min_value=0, max_value=10**6),
            st.sampled_from(list(_MUTATION_ALPHABET)),
        ),
        st.builds(
            lambda i, c: ("rep", i, c),
            st.integers(min_value=0, max_value=10**6),
            st.sampled_from(list(_MUTATION_ALPHABET)),
        ),
        st.builds(lambda i: ("trunc", i), st.integers(min_value=0, max_value=10**6)),
    )


def _mutated_document():
    return st.builds(
        _mutate,
        _value(),
        st.lists(_mutation_op(), min_size=1, max_size=6),
    )


# ---------------------------------------------------------------------------
# Structured-string edge cases: unterminated strings, escapes, and
# control bytes at the top level (targets string-tokenizer paths).
# ---------------------------------------------------------------------------

def _string_edge_document():
    return st.builds(
        lambda lead, s, trail: lead + s + trail,
        _ws,
        st.one_of(
            _string(),
            _unterminated_string(),
            st.builds(
                lambda body: '"' + body,
                st.text(alphabet=_SAFE_CHARS + _RAW_SPECIAL, min_size=0, max_size=40),
            ),
            st.builds(
                lambda esc, tail: '"' + esc + tail + '"',
                _escape(),
                st.text(alphabet=_SAFE_CHARS, min_size=0, max_size=10),
            ),
        ),
        _ws,
    )


strategy = st.one_of(
    _json_document(),
    _malformed_top_level(),
    _deep_nesting(),
    _mutated_document(),
    _string_edge_document(),
)
```