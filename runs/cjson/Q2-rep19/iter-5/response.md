```python
from hypothesis import strategies as st
import json

# ---------------------------------------------------------------------------
# Primitive pieces
# ---------------------------------------------------------------------------

_valid_int = st.one_of(
    st.just("0"),
    st.integers(min_value=1, max_value=10**18).map(str),
    st.integers(min_value=-(10**18), max_value=-1).map(str),
)

_valid_frac = st.tuples(
    st.just("."),
    st.integers(min_value=0, max_value=10**6).map(str),
).map(lambda t: t[0] + t[1])

_valid_exp = st.tuples(
    st.sampled_from(["e", "E"]),
    st.one_of(st.just(""), st.just("+"), st.just("-")),
    st.integers(min_value=0, max_value=10**6).map(str),
).map(lambda t: t[0] + t[1] + t[2])

_valid_number = st.one_of(
    _valid_int,
    st.tuples(_valid_int, _valid_frac).map(lambda t: t[0] + t[1]),
    st.tuples(_valid_int, _valid_exp).map(lambda t: t[0] + t[1]),
    st.tuples(_valid_int, _valid_frac, _valid_exp).map(
        lambda t: t[0] + t[1] + t[2]
    ),
)

_extreme_number = st.one_of(
    st.just("1e309"),
    st.just("-1e309"),
    st.just("1e999999999"),
    st.just("1E+400"),
    st.just("9" * 20),
    st.just("-" + "9" * 20),
    st.tuples(
        st.sampled_from(["1", "-1", "123456789012345678"]),
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.integers(min_value=300, max_value=9999).map(str),
    ).map(lambda t: t[0] + t[1] + t[2] + t[3]),
)

_malformed_number = st.one_of(
    st.just("01"),
    st.just("-01"),
    st.just("00"),
    st.just("1."),
    st.just("-1."),
    st.just("0x10"),
    st.just("0xDEADBEEF"),
    st.just("+1"),
    st.just("+0"),
    st.just(".5"),
    st.just("-.5"),
    st.just("-"),
    st.just("--1"),
    st.just("1e"),
    st.just("1e+"),
    st.just("1e-"),
    st.just("NaN"),
    st.just("Infinity"),
    st.just("-Infinity"),
)

_number = st.one_of(_valid_number, _extreme_number, _malformed_number)

# ---------------------------------------------------------------------------
# Strings
# ---------------------------------------------------------------------------

_safe_char = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00',
)

_raw_control = st.sampled_from(
    ["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"]
)

_simple_escape = st.sampled_from(
    ['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"]
)

_hex4 = st.text(
    alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4
)

_unicode_escape = _hex4.map(lambda h: "\\u" + h)

_lone_surrogate_escape = st.sampled_from(
    ["\\ud800", "\\udfff", "\\uD800", "\\uDC00", "\\ud83d"]
)

_surrogate_pair = st.tuples(
    st.sampled_from(["\\ud800", "\\ud83d", "\\udbff"]),
    st.sampled_from(["\\udc00", "\\udc01", "\\udfff"]),
).map(lambda t: t[0] + t[1])

_string_piece = st.one_of(
    _safe_char,
    _raw_control,
    _simple_escape,
    _unicode_escape,
    _lone_surrogate_escape,
    _surrogate_pair,
)

_valid_string = st.tuples(
    st.just('"'),
    st.lists(_string_piece, max_size=12).map("".join),
    st.just('"'),
).map(lambda t: t[0] + t[1] + t[2])

_malformed_string = st.one_of(
    st.tuples(
        st.just('"'),
        st.lists(_string_piece, min_size=0, max_size=6).map("".join),
    ).map(lambda t: t[0] + t[1]),
    st.just('"abc\\q"'),
    st.just('"abc\\u12"'),
    st.just('"abc\\uZZZZ"'),
    st.just("'single'"),
    st.just('"unterminated'),
)

_string = st.one_of(_valid_string, _malformed_string)

# ---------------------------------------------------------------------------
# Recursive values
# ---------------------------------------------------------------------------

_literal = st.sampled_from(["true", "false", "null"])

_ws = st.sampled_from(["", " ", "\t", "\n", "\r\n", "  "])

_malformed_fragment = st.one_of(
    st.just("[,]"),
    st.just("[1,]"),
    st.just("[,1]"),
    st.just("{\"a\":1,}"),
    st.just("{,}"),
    st.just("{\"a\" 1}"),
    st.just("{\"a\":}"),
    st.just("{:1}"),
    st.just("{a:1}"),
    st.just("[1 2]"),
    st.just("{'a':1}"),
    st.just("["),
    st.just("{"),
    st.just("]"),
    st.just("}"),
)

def _depth_strategy():
    return st.one_of(
        st.integers(min_value=0, max_value=5),
        st.integers(min_value=990, max_value=1000),
        st.integers(min_value=1001, max_value=1005),
    )


@st.composite
def _value(draw, depth=None):
    if depth is None:
        depth = draw(_depth_strategy())

    leaf = st.one_of(_string, _number, _literal)

    if depth <= 0:
        return draw(leaf)

    child = _value(depth - 1)

    pair = st.tuples(
        _ws,
        _valid_string,
        _ws,
        st.just(":"),
        _ws,
        child,
        _ws,
    ).map(lambda t: t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6])

    obj = st.tuples(
        st.just("{"),
        st.lists(pair, max_size=4).map(",".join),
        st.just("}"),
    ).map(lambda t: t[0] + t[1] + t[2])

    arr = st.tuples(
        st.just("["),
        st.lists(child, max_size=4).map(",".join),
        st.just("]"),
    ).map(lambda t: t[0] + t[1] + t[2])

    return draw(st.one_of(leaf, obj, arr))


@st.composite
def _deep_nesting(draw):
    depth = draw(_depth_strategy())
    opener, closer = draw(
        st.sampled_from([("[", "]"), ("{", "}")])
    )
    if opener == "{":
        body = draw(st.one_of(_string, _number, _literal))
        for _ in range(depth):
            body = "{" + _ws_str() + '"k"' + ":" + body + "}"
        return body
    else:
        body = draw(st.one_of(_string, _number, _literal))
        for _ in range(depth):
            body = "[" + body + "]"
        return body


def _ws_str():
    return ""


# ---------------------------------------------------------------------------
# Top-level assembly
# ---------------------------------------------------------------------------

def _with_optional_noise(value):
    prefix = st.one_of(
        st.just(""),
        st.just("\ufeff"),
        st.just("\x00"),
        st.just(" "),
    )
    suffix = st.one_of(
        st.just(""),
        st.just("\x00"),
        st.just("1abc"),
        st.just(" 2"),
        st.just("\n"),
        st.just("garbage"),
    )
    return st.tuples(prefix, value, suffix).map(
        lambda t: t[0] + t[1] + t[2]
    )


_value_or_malformed = st.one_of(
    _value(),
    _deep_nesting(),
    _malformed_fragment,
    _malformed_number,
    _malformed_string,
    st.just(""),
    st.just("   "),
    st.just("null"),
    st.just("true"),
)

@st.composite
def _mutated_value(draw):
    base = draw(_value())
    if not base:
        return base
    kind = draw(st.sampled_from([
        "drop_comma",
        "extra_comma",
        "drop_colon",
        "bad_quote",
        "truncate",
        "swap_bracket",
        "insert_garbage",
        "duplicate_key",
        "replace_literal",
    ]))
    n = len(base)
    pos = draw(st.integers(min_value=0, max_value=n))

    if kind == "drop_comma":
        idx = base.find(",")
        return base[:idx] + base[idx + 1:] if idx >= 0 else base
    if kind == "extra_comma":
        return base[:pos] + "," + base[pos:]
    if kind == "drop_colon":
        idx = base.find(":")
        return base[:idx] + base[idx + 1:] if idx >= 0 else base
    if kind == "bad_quote":
        idx = base.find('"')
        if idx >= 0 and idx + 1 < n:
            return base[:idx + 1] + "'" + base[idx + 2:]
        return base
    if kind == "truncate":
        return base[:pos]
    if kind == "swap_bracket":
        for a, b in (("[", "]"), ("{", "}")):
            idx = base.find(a)
            if idx >= 0:
                return base[:idx] + b + base[idx + 1:]
        return base
    if kind == "insert_garbage":
        junk = draw(st.sampled_from(["x", "\\", ":", ",", "]", "}", "\x00"]))
        return base[:pos] + junk + base[pos:]
    if kind == "duplicate_key":
        idx = base.find('"')
        if idx >= 0:
            end = base.find('"', idx + 1)
            if end >= 0:
                key = base[idx:end + 1]
                return base[:end + 1] + "," + key + ":0" + base[end + 1:]
        return base
    if kind == "replace_literal":
        for lit in ("true", "false", "null"):
            idx = base.find(lit)
            if idx >= 0:
                repl = draw(st.sampled_from(["tru", "TRUE", "nul", "0"]))
                return base[:idx] + repl + base[idx + len(lit):]
        return base
    return base


@st.composite
def _multi_mutated_value(draw):
    base = draw(_value())
    if not base:
        return base
    num = draw(st.integers(min_value=2, max_value=4))
    kinds = draw(
        st.lists(
            st.sampled_from([
                "drop_comma",
                "extra_comma",
                "drop_colon",
                "bad_quote",
                "swap_bracket",
                "insert_garbage",
                "replace_literal",
                "drop_brace",
                "dup_key",
                "bad_escape",
            ]),
            min_size=num,
            max_size=num,
        )
    )
    s = base
    for kind in kinds:
        if not s:
            break
        n = len(s)
        pos = draw(st.integers(min_value=0, max_value=n))
        if kind == "drop_comma":
            idx = s.find(",")
            if idx >= 0:
                s = s[:idx] + s[idx + 1:]
        elif kind == "extra_comma":
            s = s[:pos] + "," + s[pos:]
        elif kind == "drop_colon":
            idx = s.find(":")
            if idx >= 0:
                s = s[:idx] + s[idx + 1:]
        elif kind == "bad_quote":
            idx = s.find('"')
            if idx >= 0 and idx + 1 < n:
                s = s[:idx + 1] + "'" + s[idx + 2:]
        elif kind == "swap_bracket":
            for a, b in (("[", "]"), ("{", "}")):
                idx = s.find(a)
                if idx >= 0:
                    s = s[:idx] + b + s[idx + 1:]
                    break
        elif kind == "insert_garbage":
            junk = draw(
                st.sampled_from(["x", "\\", ":", ",", "]", "}", "\x00", "e"])
            )
            s = s[:pos] + junk + s[pos:]
        elif kind == "replace_literal":
            for lit in ("true", "false", "null"):
                idx = s.find(lit)
                if idx >= 0:
                    repl = draw(
                        st.sampled_from(["tru", "TRUE", "nul", "0", "fals"])
                    )
                    s = s[:idx] + repl + s[idx + len(lit):]
                    break
        elif kind == "drop_brace":
            idx = s.find("{")
            if idx >= 0:
                s = s[:idx] + s[idx + 1:]
            else:
                idx = s.find("[")
                if idx >= 0:
                    s = s[:idx] + s[idx + 1:]
        elif kind == "dup_key":
            idx = s.find('"')
            if idx >= 0:
                end = s.find('"', idx + 1)
                if end >= 0:
                    key = s[idx:end + 1]
                    s = s[:end + 1] + "," + key + ":0" + s[end + 1:]
        elif kind == "bad_escape":
            idx = s.find("\\")
            if idx >= 0 and idx + 1 < n:
                s = s[:idx + 1] + draw(
                    st.sampled_from(["q", "u", "x", "0"])
                ) + s[idx + 2:]
    return s


@st.composite
def _container_shapes(draw):
    kind = draw(st.sampled_from(["array", "object"]))
    count = draw(
        st.one_of(
            st.integers(min_value=0, max_value=3),
            st.integers(min_value=4, max_value=40),
        )
    )
    ws_choices = ["", " ", "\t", "\n", "\r\n", "  "]
    if kind == "array":
        elems = [draw(st.one_of(_string, _number, _literal))
                 for _ in range(count)]
        sep = draw(st.sampled_from([",", ", ", " ,", ",\n"]))
        lead = draw(st.sampled_from(ws_choices))
        trail = draw(st.sampled_from(ws_choices))
        return "[" + lead + sep.join(elems) + trail + "]"
    else:
        keys = draw(
            st.lists(
                st.one_of(
                    _valid_string,
                    st.sampled_from(['"a"', '"b"', '"k"', '"a"', '"a"']),
                ),
                min_size=count,
                max_size=count,
            )
        )
        vals = [draw(st.one_of(_string, _number, _literal))
                for _ in range(count)]
        ws = draw(st.sampled_from(ws_choices))
        sep = draw(st.sampled_from([",", ", ", " ,", ",\n"]))
        pairs = [
            ws + k + ws + ":" + ws + v + ws
            for k, v in zip(keys, vals)
        ]
        return "{" + sep.join(pairs) + "}"


# ---------------------------------------------------------------------------
# Targeted error-recovery probes.
#
# Branch coverage lags region coverage, meaning the parser's *decision* points
# (the "is this the right token here?" branches) are not being fully exercised.
# The existing mutations mostly perturb a single spot on an otherwise valid
# document. To reach the recovery/resynchronisation branches we need defects
# that occur *after* a container has already opened, so the parser has context
# to recover from. These generators place a defect inside a container body and
# keep valid trailing structure so recovery has something to resynchronise to.
# ---------------------------------------------------------------------------

@st.composite
def _recovery_probe(draw):
    ws = draw(st.sampled_from(["", " ", "\n", "\t"]))
    # A valid member that establishes container context.
    good_key = draw(st.sampled_from(['"a"', '"b"', '"k"', '"x"']))
    good_val = draw(st.one_of(_valid_number, _literal, _valid_string))
    good_pair = ws + good_key + ws + ":" + ws + good_val + ws
    good_elem = ws + good_val + ws

    defect = draw(st.sampled_from([
        "missing_comma",
        "double_comma",
        "missing_colon",
        "empty_value",
        "stray_close",
        "unterminated_string",
        "bad_number_tail",
        "trailing_comma",
        "key_no_value",
    ]))

    if defect == "missing_comma":
        # two members jammed together; parser must resync at next value
        second = draw(st.one_of(_valid_number, _literal, _valid_string))
        body = good_pair + ws + good_key + ws + ":" + ws + second
        return "{" + body + "}"
    if defect == "double_comma":
        body = good_pair + ws + "," + ws + "," + ws + good_key + ":" + good_val
        return "{" + body + "}"
    if defect == "missing_colon":
        body = good_key + ws + good_val + ws + "," + ws + good_pair
        return "{" + body + "}"
    if defect == "empty_value":
        body = good_key + ws + ":" + ws + "," + ws + good_pair
        return "{" + body + "}"
    if defect == "stray_close":
        # close early, then more content the parser must skip
        return "{" + good_pair + "}" + ws + good_elem + "}"
    if defect == "unterminated_string":
        return "{" + good_pair + ws + "," + ws + '"unterminated' + ws + "}"
    if defect == "bad_number_tail":
        return "[" + good_elem + ws + "," + ws + "1." + ws + "]"
    if defect == "trailing_comma":
        return "[" + good_elem + ws + "," + ws + "]"
    if defect == "key_no_value":
        return "{" + good_pair + ws + "," + ws + good_key + ws + "}"
    return "{" + good_pair + "}"


# ---------------------------------------------------------------------------
# NEW: decision-point probes.
#
# Branch coverage trails region coverage because the parser's token-dispatch
# branches (which alternative to take at a given parse state) are under-hit.
# These probes place a *token* that is valid in some context but wrong in the
# current one, so the parser must take the "unexpected token" branch and then
# recover. Each probe keeps surrounding valid structure so recovery is possible.
# ---------------------------------------------------------------------------

@st.composite
def _decision_probe(draw):
    ws = draw(st.sampled_from(["", " ", "\n", "\t"]))
    good_key = draw(st.sampled_from(['"a"', '"b"', '"k"']))
    good_val = draw(st.one_of(_valid_number, _literal, _valid_string))
    good_pair = ws + good_key + ws + ":" + ws + good_val + ws

    # Wrong-token-in-context: a token that belongs to a different branch.
    wrong_token = draw(st.sampled_from([
        ":", ",", "]", "}", "{", "[",
        '"key"', "true", "null", "1", "-1", "1.5",
    ]))

    shape = draw(st.sampled_from([
        "value_where_key",
        "key_where_value",
        "value_where_colon",
        "colon_where_comma",
        "close_where_continue",
        "open_where_value",
        "literal_where_key",
        "number_where_key",
        "string_where_colon",
        "top_trailing_token",
        "top_leading_token",
        "array_wrong_elem",
        "object_extra_bare",
    ]))

    if shape == "value_where_key":
        return "{" + ws + good_val + ws + ":" + ws + good_val + ws + "}"
    if shape == "key_where_value":
        return "{" + ws + good_key + ws + ":" + ws + good_key + ws + "}"
    if shape == "value_where_colon":
        return "{" + ws + good_key + ws + good_val + ws + good_val + ws + "}"
    if shape == "colon_where_comma":
        return "[" + ws + good_val + ws + ":" + ws + good_val + ws + "]"
    if shape == "close_where_continue":
        return "[" + ws + good_val + ws + "]" + ws + good_val + ws + "]"
    if shape == "open_where_value":
        return "[" + ws + "[" + ws + "]" + ws + "]"
    if shape == "literal_where_key":
        lit = draw(st.sampled_from(["true", "false", "null"]))
        return "{" + ws + lit + ws + ":" + ws + good_val + ws + "}"
    if shape == "number_where_key":
        return "{" + ws + "1" + ws + ":" + ws + good_val + ws + "}"
    if shape == "string_where_colon":
        return "{" + ws + good_key + ws + good_key + ws + good_val + ws + "}"
    if shape == "top_trailing_token":
        return good_val + ws + wrong_token
    if shape == "top_leading_token":
        return wrong_token + ws + good_val
    if shape == "array_wrong_elem":
        return "[" + ws + good_val + ws + good_key + ws + "]"
    if shape == "object_extra_bare":
        return "{" + good_pair + ws + wrong_token + ws + "}"
    return "{" + good_pair + "}"


strategy = st.one_of(
    _with_optional_noise(_value_or_malformed),
    _value_or_malformed,
    _mutated_value(),
    _multi_mutated_value(),
    _container_shapes(),
    _recovery_probe(),
    _decision_probe(),
).map(lambda s: s if isinstance(s, str) else "".join(s))
```