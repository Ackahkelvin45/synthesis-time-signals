```python
from hypothesis import strategies as st
import json

# ---------- leaf tokens ----------

# Safe code points: printable ASCII excluding " and \ and control chars.
_safe_ascii = st.characters(
    min_codepoint=0x20, max_codepoint=0x7E,
    blacklist_characters='"\\',
)

# A few interesting unicode escapes (incl. surrogates and NUL escape text).
_unicode_escapes = st.sampled_from([
    "\\u0000", "\\u001f", "\\u0020", "\\u007f", "\\u0080", "\\u00e9",
    "\\u07ff", "\\u0800", "\\uffff", "\\ufffe",
    "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF", "\\uD834", "\\uDD1E",
    "\\u000a", "\\u000d", "\\u0009",
    "\\u0000\\u0000", "\\uD800\\uDC00", "\\uDBFF\\uDFFF",
    "\\u0041", "\\u005c", "\\u0022",
    "\\u00", "\\u0", "\\u", "\\uD8", "\\uDC0",
    "\\U0041", "\\u{41}", "\\u0041\\u0042",
])

_simple_escapes = st.sampled_from([
    '\\"', '\\\\', '\\/', '\\b', '\\f', '\\n', '\\r', '\\t',
    '\\x41', '\\0', '\\a', '\\v', '\\q', '\\u',
])

# A raw control char that is not NUL (NUL forbidden by harness).
_raw_control = st.characters(
    min_codepoint=0x01, max_codepoint=0x1F,
)

# A raw DEL / high byte (allowed by grammar SAFECODEPOINT since >0x1F and not quote/backslash).
_raw_high = st.characters(min_codepoint=0x7F, max_codepoint=0x10FFFF).filter(
    lambda c: c not in '"\\' and c != '\x00' and not (0x00 <= ord(c) <= 0x1F)
)

_string_body_piece = st.one_of(
    _safe_ascii,
    _raw_control,
    _raw_high,
    _unicode_escapes,
    _simple_escapes,
)

_string_body = st.lists(_string_body_piece, max_size=12).map("".join)

# Well-formed string literal (with quotes).
string_literal = _string_body.map(lambda s: '"' + s + '"')

# Malformed strings: unterminated, stray escapes, embedded quote.
malformed_string = st.one_of(
    _string_body.map(lambda s: '"' + s),                 # unterminated
    _string_body.map(lambda s: '"' + s + '\\'),          # trailing backslash
    _string_body.map(lambda s: '"' + s + '\\u12"'),      # short unicode escape
    _string_body.map(lambda s: '"' + s + '\\q"'),        # bad escape
    _string_body.map(lambda s: '"' + s + '"\x00'),       # (will be filtered later)
    _string_body.map(lambda s: '"' + s + '\\u"'),        # empty unicode escape
    _string_body.map(lambda s: '"' + s + '\\x41"'),      # hex escape (unsupported)
    _string_body.map(lambda s: '"' + s + '\\uD800"'),    # lone high surrogate
    _string_body.map(lambda s: '"' + s + '\\uDC00"'),    # lone low surrogate
)

# ---------- numbers ----------

_int_digits = st.text(alphabet="0123456789", min_size=1, max_size=20)
_exp = st.tuples(
    st.sampled_from(["e", "E"]),
    st.sampled_from(["", "+", "-"]),
    st.text(alphabet="0123456789", min_size=1, max_size=4),
).map(lambda t: t[0] + t[1] + t[2])

_frac = st.tuples(
    st.just("."),
    st.text(alphabet="0123456789", min_size=1, max_size=18),
).map(lambda t: t[0] + t[1])

_sign = st.sampled_from(["", "-"])

_wellformed_number = st.builds(
    lambda sign, ip, fr, ex: sign + ip + fr + ex,
    _sign,
    _int_digits,
    st.one_of(st.just(""), _frac),
    st.one_of(st.just(""), _exp),
)

# Extreme magnitudes / overflow.
_extreme_number = st.sampled_from([
    "0", "-0", "1", "-1", "1e309", "-1e309", "1e-309", "1e999999", "1e-999999",
    "1.7976931348623157e308", "1.8e308", "5e-324", "2.2250738585072014e-308",
    "123456789012345678901234567890", "-123456789012345678901234567890",
    "0.0000000000000000000000000001", "1e000000000000000000000001",
    "9" * 40, "-" + "9" * 40,
    "1e308", "-1e308", "1e-323", "4.9e-324",
    "1.7976931348623159e308", "1.7976931348623155e308",
    "0.1", "0.2", "0.3", "0.1e1", "1e-1",
    "18446744073709551616", "-18446744073709551616",
    "9223372036854775808", "-9223372036854775808",
    "1" + "0" * 308, "1" + "0" * 309,
])

# Malformed / lenient numbers.
_malformed_number = st.sampled_from([
    "-", "-.", "+1", "+0", ".5", "-.5", "01", "00", "-01", "1.", "1.e5",
    "0x1f", "1e", "1e+", "1e-", "--1", "1..2", "1.2.3", "Infinity", "NaN",
    "-Infinity", "1_000", "1,2",
    "0b101", "0o17", "1e+-5", "1e--5", ".", "+.", "1.2e", "1.2e+",
    "0x", "0X1F", "-0x1f", "1e1e1", "1.2.3.4", "1e 5", "1 e5",
])

number = st.one_of(_wellformed_number, _extreme_number, _malformed_number)

# ---------- literals ----------

_literal = st.sampled_from(["true", "false", "null"])

# ---------- recursive structure ----------

# Key strategies: include duplicates deliberately by drawing from a small pool.
_key_pool = st.sampled_from(['"k"', '"a"', '"b"', '"key"', '""', '"\\u0000"', '"\\uD800"', '"\\uD834\\uDD1E"', '"\\n"', '"\\t"'])

def _pair(key, value):
    return key + ":" + value

# Malformed pair variants.
def _bad_pair(key, value):
    variants = [
        key + value,             # missing colon
        key + ":" + value + ",", # trailing comma after value (handled at obj level)
        key + "::" + value,      # double colon
        key + " : " + value,     # ok with spaces
    ]
    return variants

json_value = None  # placeholder

def _build_value(children):
    """children: list of already-built value strings."""
    return st.one_of(
        string_literal,
        malformed_string,
        number,
        _literal,
        # obj
        st.lists(
            st.tuples(_key_pool, children).map(lambda t: _pair(t[0], t[1])),
            max_size=6,
        ).map(lambda pairs: "{" + ",".join(pairs) + "}"),
        # obj with duplicates / trailing comma / missing colon
        st.lists(
            st.tuples(_key_pool, children).map(lambda t: _pair(t[0], t[1])),
            min_size=1, max_size=5,
        ).map(lambda pairs: "{" + ",".join(pairs) + ",}"),
        st.tuples(_key_pool, children).map(
            lambda t: "{" + t[0] + t[1] + "}"
        ),
        # arr
        st.lists(children, max_size=6).map(lambda xs: "[" + ",".join(xs) + "]"),
        # arr with trailing comma
        st.lists(children, min_size=1, max_size=5).map(
            lambda xs: "[" + ",".join(xs) + ",]"
        ),
        # arr with double comma
        st.lists(children, min_size=1, max_size=4).map(
            lambda xs: "[" + ",,".join(xs) + "]"
        ),
        # empty containers
        st.sampled_from(["{}", "[]", "[[]]", "[{}]", '{"a":[]}']),
    )

# Use st.recursive. The base case is leaves; the recursive step builds
# containers from already-built child values.
_leaves = st.one_of(
    string_literal,
    malformed_string,
    number,
    _literal,
    _extreme_number,
    _malformed_number,
    st.sampled_from(["{}", "[]"]),
)

def _extend(children):
    return _build_value(children)

json_value = st.recursive(_leaves, _extend, max_leaves=30)

# ---------- deep nesting near the cap ----------

def _deep(depth, open_ch, close_ch, inner):
    return open_ch * depth + inner + close_ch * depth

# Depth concentrated near 2048: pick within a band, plus a few exact boundaries.
_deep_depth = st.one_of(
    st.integers(min_value=1, max_value=32),
    st.integers(min_value=2000, max_value=2052),
    st.sampled_from([2046, 2047, 2048, 2049, 2050, 4096, 1000, 1023, 1024, 1025, 4095, 4097, 8192]),
)

deep_array = st.tuples(
    _deep_depth,
    st.one_of(st.just(""), number, string_literal, _literal),
).map(lambda t: _deep(t[0], "[", "]", t[1]))

deep_object = st.tuples(
    _deep_depth,
    st.one_of(st.just('"k":0'), number, string_literal),
).map(lambda t: _deep(t[0], '{"k":', "}", t[1]))

# ---------- top-level composition ----------

# Trailing content after a complete value (parser ignores it).
_trailing = st.one_of(
    st.just(""),
    st.just(" "),
    st.just("\n"),
    st.just("abc"),
    st.just(" garbage"),
    st.just("xyz"),
    st.just("[]"),
    st.just("{}"),
    st.just("123"),
    st.just("null"),
    st.just("\t\r\n"),
    st.just("/* comment */"),
    st.just("// line"),
    st.just("\x01\x02"),  # control trailing (not NUL)
    st.just("\x00"),      # NUL trailing (filtered later)
    st.just("/* unterminated"),
    st.just("//"),
    st.just("\\u0000"),
)

# Leading whitespace.
_leading_ws = st.one_of(
    st.just(""),
    st.just(" "),
    st.just("\n"),
    st.just("\t"),
    st.just(" \t\r\n "),
    st.just("\x00"),  # NUL leading (filtered later)
    st.just("\ufeff"),  # BOM
)

# Duplicate-key objects (expect rejection).
_dup_key_obj = st.lists(
    st.tuples(_key_pool, json_value).map(lambda t: _pair(t[0], t[1])),
    min_size=2, max_size=5,
).map(lambda pairs: "{" + ",".join(pairs) + "}")

# Malformed top-level fragments.
_malformed_toplevel = st.sampled_from([
    "", " ", ",", ":", "{", "}", "[", "]", "{,}", "[,]", "{:}", "[:]",
    '{"a"}', '{"a":}', '{"a":,}', '{"a":1', '{"a":1,}', '[1,2', '[1,2,]',
    '[,1]', '[1,,2]', 'tru', 'fals', 'nul', 'True', 'NULL',
    '"unterminated', "'single'", '{"a":1}{"b":2}', '[]extra',
    "-\x01", "+", ".", "e5", "1e309", "-",
    '{"a":1 "b":2}', '[1 2]', '{"a"::1}', '{:"a"}', '[::]', '[[[]]',
    '{"a":1,,"b":2}', '[1,,]', 'truefalse', 'nullnull', 'true false',
    '{"a":1}garbage', '[] \x00', '\x00[]', '{"a":\x00}',
    '"\\uD800"', '"\\uDC00"', '"\\u0000"',
    '{"a":1,"a":2}', '{"a":1,"a":2,"a":3}',
])

# A full candidate: leading ws + value + trailing.
_core = st.one_of(
    json_value,
    deep_array,
    deep_object,
    _dup_key_obj,
    _malformed_toplevel,
)

def _compose(lead, core, trail):
    return lead + core + trail

# Improved fuzzing: mix in byte-level mutations of valid documents to
# exercise the parser's error paths around truncation, splicing and
# boundary characters, while keeping all generated strings NUL-free.
_mutate_chars = st.sampled_from(list('{}[],:"\\0123456789.eE-+ \t\n\rtruefalsn'))

@st.composite
def _mutated(draw):
    base = draw(_core)
    # 1-3 small edits at random offsets.
    n_edits = draw(st.integers(min_value=1, max_value=3))
    out = base
    for _ in range(n_edits):
        if not out:
            out = draw(_mutate_chars)
            continue
        op = draw(st.integers(min_value=0, max_value=2))
        pos = draw(st.integers(min_value=0, max_value=len(out)))
        if op == 0:  # insert
            out = out[:pos] + draw(_mutate_chars) + out[pos:]
        elif op == 1:  # delete
            if pos < len(out):
                out = out[:pos] + out[pos + 1:]
        else:  # replace
            if pos < len(out):
                out = out[:pos] + draw(_mutate_chars) + out[pos + 1:]
    return out

# Improved: also splice/truncate around structural boundaries to hit
# off-by-one and depth-limit edges more reliably.
@st.composite
def _boundary_edit(draw):
    base = draw(_core)
    if not base:
        return draw(_mutate_chars)
    # pick a structural boundary position if any exists
    idxs = [i for i, c in enumerate(base) if c in '{}[],:"']
    if idxs and draw(st.booleans()):
        pos = draw(st.sampled_from(idxs))
    else:
        pos = draw(st.integers(min_value=0, max_value=len(base)))
    op = draw(st.integers(min_value=0, max_value=3))
    if op == 0:  # truncate
        return base[:pos]
    if op == 1:  # duplicate a slice (splicing)
        end = draw(st.integers(min_value=pos, max_value=len(base)))
        return base[:end] + base[pos:end] + base[end:]
    if op == 2:  # splice with mutated chars
        return base[:pos] + draw(_mutate_chars) + base[pos:]
    # remove a single structural char
    return base[:pos] + base[pos + 1:]

strategy = st.one_of(
    st.builds(_compose, _leading_ws, _core, _trailing),
    _mutated(),
    _boundary_edit(),
).filter(lambda s: "\x00" not in s)
```