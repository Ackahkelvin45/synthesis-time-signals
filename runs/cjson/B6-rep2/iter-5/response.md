```python
from hypothesis import strategies as st
import json

# ---------- helpers ----------

def _join(*parts):
    return "".join(parts)

# ---------- strings (JSON STRING) ----------

_safe_chars = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\',
).filter(lambda c: not ("\u0000" <= c <= "\u001f"))

_hex = st.sampled_from("0123456789abcdefABCDEF")

_unicode_escape = st.builds(
    lambda a, b, c, d: "\\u" + a + b + c + d,
    _hex, _hex, _hex, _hex,
)

# surrogate escapes: sometimes lone (parser rejects), sometimes valid pairs
_surrogate_escape = st.builds(
    lambda a, b, c, d: "\\u" + a + b + c + d,
    st.sampled_from("dD"), st.sampled_from("89abAB"), _hex, _hex,
)

# valid high+low surrogate pair
_surrogate_pair = st.builds(
    lambda a, b, c, d, e, f, g, h: "\\u" + a + b + c + d + "\\u" + e + f + g + h,
    st.sampled_from("dD"), st.sampled_from("89abAB"), _hex, _hex,
    st.sampled_from("dD"), st.sampled_from("cdefCDEF"), _hex, _hex,
)

_simple_escapes = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

# invalid simple escapes (parser rejects)
_bad_escapes = st.sampled_from(["\\x", "\\u", "\\U", "\\q", "\\'"])

# raw control / NUL byte inside a string (parser accepts)
_raw_control = st.sampled_from(["\x00", "\x01", "\t", "\n", "\r", "\x1f", "\x7f"])

_string_piece = st.one_of(
    _safe_chars,
    _simple_escapes,
    _unicode_escape,
    _surrogate_escape,
    _surrogate_pair,
    _bad_escapes,
    _raw_control,
)

_json_string = st.builds(
    lambda pieces: '"' + "".join(pieces) + '"',
    st.lists(_string_piece, max_size=8),
)

# malformed strings (unterminated)
_unterminated_string = st.builds(
    lambda pieces: '"' + "".join(pieces),
    st.lists(_string_piece, min_size=0, max_size=6),
)

# ---------- numbers ----------

_digits = st.sampled_from("0123456789")
_nonzero = st.sampled_from("123456789")

_int_part = st.one_of(
    st.just("0"),
    st.builds(lambda a, b: a + b, _nonzero, st.text(_digits, max_size=18)),
    # leading zeros (accepted by parser)
    st.builds(lambda a, b: a + b, _digits, st.text(_digits, min_size=1, max_size=10)),
)

_frac_part = st.one_of(
    st.builds(lambda a: "." + a, st.text(_digits, min_size=1, max_size=10)),
    st.just("."),  # trailing dot (accepted)
)

_exp_part = st.builds(
    lambda e, sign, d: e + sign + d,
    st.sampled_from("eE"),
    st.sampled_from(["", "+", "-"]),
    st.text(_digits, min_size=1, max_size=6),
)

# extreme exponents incl overflow
_extreme_exp = st.sampled_from(
    ["e309", "e400", "e-400", "E999", "e+308", "e-308", "e999999", "e-999999"]
)

_sign = st.sampled_from(["", "-"])

_number = st.one_of(
    st.builds(lambda s, i: s + i, _sign, _int_part),
    st.builds(lambda s, i, f: s + i + f, _sign, _int_part, _frac_part),
    st.builds(lambda s, i, e: s + i + e, _sign, _int_part, _exp_part),
    st.builds(lambda s, i, f, e: s + i + f + e, _sign, _int_part, _frac_part, _exp_part),
    st.builds(lambda s, i, e: s + i + e, _sign, _int_part, _extreme_exp),
    # hex number (accepted by parser)
    st.builds(lambda s, d: s + "0x" + d, _sign, st.text(_hex, min_size=1, max_size=8)),
    # malformed numbers
    st.just("-"),
    st.just("+1"),
    st.just(".5"),
    st.just("01"),
    st.just("1."),
    st.just("--1"),
    st.just("1e"),
    st.just("1e+"),
)

# ---------- recursive value / obj / arr ----------

_literals = st.sampled_from(["true", "false", "null"])
_bad_literals = st.sampled_from(["NaN", "Infinity", "-Infinity", "nul", "tru"])

_ws = st.sampled_from(["", " ", "\t", "\n", "\r", "  ", "\x00"])

def _ws_wrap(inner):
    return st.builds(lambda a, v, b: a + v + b, _ws, inner, _ws)

# malformed fragments usable at value position
_malformed_value = st.one_of(
    _bad_literals,
    _unterminated_string,
    st.just(""),
    st.just(","),
    st.just(":"),
    st.just("}"),
    st.just("]"),
)

# We build the recursive strategy.
# value := string | number | literal | obj | arr | malformed

def _make_value(children):
    return st.one_of(
        _json_string,
        _number,
        _literals,
        children,
    )

def _make_obj(value):
    pair = st.builds(
        lambda k, ws1, ws2, v: k + ws1 + ":" + ws2 + v,
        _json_string, _ws, _ws, value,
    )
    # malformed pair: missing colon
    bad_pair = st.builds(
        lambda k, ws1, v: k + ws1 + v,
        _json_string, _ws, value,
    )
    any_pair = st.one_of(pair, bad_pair)
    pairs = st.lists(any_pair, max_size=4)
    sep = st.sampled_from([",", ",,", ", ", " ,"])
    body = st.builds(
        lambda ps, sep: sep.join(ps),
        pairs, sep,
    )
    return st.builds(
        lambda a, b, c: "{" + a + b + c,
        _ws, body, _ws,
    ).map(lambda s: s + "}")

def _make_arr(value):
    elems = st.lists(value, max_size=4)
    sep = st.sampled_from([",", ",,", ", ", " ,"])
    body = st.builds(lambda es, sep: sep.join(es), elems, sep)
    return st.builds(
        lambda a, b, c: "[" + a + b + c,
        _ws, body, _ws,
    ).map(lambda s: s + "]")

# Deep nesting near the 1000 limit.
_deep_arr = st.integers(min_value=0, max_value=1005).map(
    lambda n: "[" * n + "]" * n
)
_deep_obj = st.integers(min_value=0, max_value=1005).map(
    lambda n: '{"a":' * n + "1" + "}" * n
)

_base_value = st.one_of(
    _json_string,
    _number,
    _literals,
    _malformed_value,
    _deep_arr,
    _deep_obj,
)

_recursive_value = st.recursive(
    _base_value,
    lambda children: st.one_of(
        _make_obj(children),
        _make_arr(children),
    ),
    max_leaves=20,
)

# ---------- top-level assembly ----------

_bom = st.sampled_from(["", "\ufeff"])

# trailing content after a complete value (parser accepts, stops early)
_trailing = st.one_of(
    st.just(""),
    st.text(max_size=8),
    st.just("abc"),
    st.just(" 1 2"),
    st.just("\x00"),
)

_top = st.builds(
    lambda bom, ws1, v, ws2, t: bom + ws1 + v + ws2 + t,
    _bom, _ws, _recursive_value, _ws, _trailing,
)

# empty / whitespace-only inputs (rejected)
_empty = st.one_of(
    st.just(""),
    st.text(" \t\n\r\x00", max_size=4),
)

# Truncated / mutated top-level inputs to exercise error paths.
_truncated = _top.map(lambda s: s[: max(0, len(s) - 1)] if s else s)

# Byte-level mutation: flip a single character in an otherwise-valid document
# to explore recovery / error reporting paths in the parser.
_byte_mutation = st.tuples(_top, st.integers(min_value=0, max_value=63),
                           st.sampled_from(list('{}[],:"\\0123456789eE.-+ \t\n\x00'))).map(
    lambda t: (lambda s, i, c: (s[:i] + c + s[i+1:]) if i < len(s) else s + c)(*t)
)

# Multi-byte mutation: apply several independent character substitutions to
# explore deeper combinations of corruption that single flips miss.
_multi_mutation = st.tuples(
    _top,
    st.lists(
        st.tuples(st.integers(min_value=0, max_value=63),
                  st.sampled_from(list('{}[],:"\\0123456789eE.-+ \t\n\x00'))),
        min_size=2, max_size=6,
    ),
).map(
    lambda t: (lambda s, edits: "".join(
        (lambda idx, ch: s[:idx] + ch + s[idx+1:] if idx < len(s) else s + ch)(i, c)
        for i, c in edits
    ) if False else _apply_edits(s, edits))(t[0], t[1])
)

def _apply_edits(s, edits):
    buf = list(s)
    for i, c in edits:
        if i < len(buf):
            buf[i] = c
        else:
            buf.append(c)
    return "".join(buf)

# Insertion of structural tokens at random positions to hit parser boundary
# conditions (unexpected delimiters, nested openers, etc.).
_insertion = st.tuples(
    _top,
    st.integers(min_value=0, max_value=63),
    st.sampled_from(['{', '}', '[', ']', ',', ':', '"', '\\', 'null', 'true',
                     '1e999', '\x00', '\ufeff', '0x', '-']),
).map(
    lambda t: (lambda s, i, tok: s[:i] + tok + s[i:] if i < len(s) else s + tok)(*t)
)

strategy = st.one_of(_top, _empty, _truncated, _byte_mutation,
                     _multi_mutation, _insertion)
```