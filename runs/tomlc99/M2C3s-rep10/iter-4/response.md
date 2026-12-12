```python
from hypothesis import strategies as st
import json

# Helper character sets (avoid raw NUL '\x00')
_ascii_letters = list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
_digits = list("0123456789")
_punct = list("!#$%&()*+,-./:;<=>?@[]^_`{|}~")  # exclude quotes/backslash to control escaping
_tab = ["\t"]
_controls = [chr(i) for i in range(1, 0x20) if i != 0]  # \x01 .. \x1f (exclude NUL which is 0)
_nonascii_samples = ["é", "λ", "漢", "ñ", "👍", "𐍈"]
_basic_content_chars = (
    _ascii_letters + _digits + _punct + _tab + _controls + _nonascii_samples
)
# For unquoted keys: only ALPHA, DIGIT, '-' and '_'
_unquoted_key_chars = _ascii_letters + _digits + ["-", "_"]

# Basic small utilities
def _json_quoted(s: str) -> str:
    # json.dumps produces a safe double-quoted representation; it escapes control chars.
    return json.dumps(s)

# Primitive value strategies

# Integers in various bases and edge cases
_int_decimal = st.one_of(
    # simple: possibly leading zeros (accepted by parser)
    st.integers(min_value=-10**20, max_value=10**20).map(lambda x: str(x)),
    # extremely large decimal (beyond 64-bit)
    st.integers(min_value=10**20, max_value=10**600).map(lambda x: str(x)),
).map(lambda s: s.replace("-", "-" ) )  # trivial mapping to keep as string

_int_with_underscores = st.integers(min_value=0, max_value=10**30).map(
    lambda n: "_".join(str(n)[i : i + 3] for i in range(0, len(str(n)), 3))
)

_hex_int = st.builds(
    lambda s: "0x" + s,
    st.text(alphabet=list("0123456789abcdefABCDEF"), min_size=1, max_size=24),
)

_oct_int = st.builds(
    lambda s: "0o" + s,
    st.text(alphabet=list("01234567"), min_size=1, max_size=60),
)

_bin_int = st.builds(
    lambda s: "0b" + s,
    st.text(alphabet=list("01"), min_size=1, max_size=200),
)

_integer = st.one_of(
    _int_decimal,
    _int_with_underscores,
    _hex_int,
    _oct_int,
    _bin_int,
    # leading zero examples explicitly
    st.sampled_from(["007", "+007", "-007"]),
)

# Floats including forms like 1., .5, exponents, inf/nan
_float_normal = st.one_of(
    # typical float with fraction and optional exponent
    st.floats(allow_infinity=False, allow_nan=False, min_value=-1e308, max_value=1e308).map(
        lambda f: (
            # Format to capture cases like '1.' or '.5' or with exponent
            ("%g" % f)
        )
    ),
    # explicit forms that strict TOML might reject but parser allows
    st.sampled_from(["1.", ".5", "0.", "-.5", "+.5"]),
    # large exponent
    st.integers(min_value=1, max_value=1000).map(lambda e: "1e" + str(e)),
    # float with underscores (rare)
    st.just("1_000.0"),
)

_float_special = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])

_float = st.one_of(_float_normal, _float_special)

# Booleans
_bool = st.sampled_from(["true", "false"])

# Date/time forms; include calendar-invalid dates by not validating months/days.
_offset_dt = st.builds(
    lambda y, m, d, sep, t, off: f"{y:04d}-{m:02d}-{d:02d}{sep}{t}{off}",
    st.integers(min_value=0, max_value=9999),  # year
    st.integers(min_value=0, max_value=99),  # month (allow invalid)
    st.integers(min_value=0, max_value=99),  # day (allow invalid)
    st.sampled_from(["T", "t", " "]),
    st.builds(
        lambda hh, mm, ss, frac: f"{hh:02d}:{mm:02d}:{ss:02d}{frac}",
        st.integers(min_value=0, max_value=99),
        st.integers(min_value=0, max_value=99),
        st.integers(min_value=0, max_value=99),
        st.one_of(st.just(""), st.builds(lambda s: "." + s, st.text(alphabet=_digits, min_size=1, max_size=6))),
    ),
    st.one_of(st.just("Z"), st.builds(lambda sign, hh, mm: f"{sign}{hh:02d}:{mm:02d}", st.sampled_from(["+", "-"]), st.integers(0, 23), st.integers(0, 59))),
)

_local_dt = st.builds(
    lambda y, m, d, sep, t: f"{y:04d}-{m:02d}-{d:02d}{sep}{t}",
    st.integers(0, 9999),
    st.integers(0, 99),
    st.integers(0, 99),
    st.sampled_from(["T", "t", " "]),
    st.builds(
        lambda hh, mm, ss, frac: f"{hh:02d}:{mm:02d}:{ss:02d}{frac}",
        st.integers(0, 99),
        st.integers(0, 99),
        st.integers(0, 99),
        st.one_of(st.just(""), st.builds(lambda s: "." + s, st.text(alphabet=_digits, min_size=1, max_size=6))),
    ),
)

_local_date = st.builds(
    lambda y, m, d: f"{y:04d}-{m:02d}-{d:02d}",
    st.integers(0, 9999),
    st.integers(0, 99),
    st.integers(0, 99),
)

_local_time = st.builds(
    lambda hh, mm, ss, frac: f"{hh:02d}:{mm:02d}:{ss:02d}{frac}",
    st.integers(0, 99),
    st.integers(0, 99),
    st.integers(0, 99),
    st.one_of(st.just(""), st.builds(lambda s: "." + s, st.text(alphabet=_digits, min_size=1, max_size=6))),
)

_datetime = st.one_of(_offset_dt, _local_dt, _local_date, _local_time)

# String strategies (cover 4 quoting forms, escapes, raw controls, non-ASCII, unterminated)
@st.composite
def basic_string_strategy(draw):
    # Choose path: JSON-safe, raw-with-controls, escaped-sequences, malformed
    kind = draw(st.sampled_from(["json", "raw", "escaped", "unterminated", "dbl_delim"]))
    if kind == "json":
        # build a Python text then json.dumps it to get a safely escaped TOML basic string
        txt = draw(st.text(alphabet=_basic_content_chars, min_size=0, max_size=80))
        return _json_quoted(txt)
    elif kind == "raw":
        # build raw content avoiding " and newline (basic strings can't have raw newline)
        chars = draw(st.lists(st.sampled_from([c for c in _basic_content_chars if c not in ['"', "\\", "\n", "\r"]]), min_size=0, max_size=80))
        return '"' + "".join(chars) + '"'
    elif kind == "escaped":
        # create content with backslash escape sequences; sometimes include invalid escapes
        parts = []
        for _ in range(draw(st.integers(0, 20))):
            part_kind = draw(st.sampled_from(["plain", "escape_valid", "escape_invalid", "unicode"]))
            if part_kind == "plain":
                parts.append(draw(st.sampled_from([c for c in _basic_content_chars if c not in ['"', "\n", "\r']])))
            elif part_kind == "escape_valid":
                parts.append(draw(st.sampled_from(['\\n', '\\t', '\\r', '\\b', '\\f', '\\\\', '\\"', '\\/'])))
            elif part_kind == "escape_invalid":
                # an invalid escape like \q to test near-valid-but-malformed
                parts.append("\\" + draw(st.sampled_from(list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"))))
            else:
                # unicode escape \uXXXX or \UXXXXXXXX
                if draw(st.booleans()):
                    parts.append("\\u" + "".join(draw(st.lists(st.sampled_from(list("0123456789abcdefABCDEF")), min_size=4, max_size=4))))
                else:
                    parts.append("\\U" + "".join(draw(st.lists(st.sampled_from(list("0123456789abcdefABCDEF")), min_size=8, max_size=8))))
        return '"' + "".join(parts) + '"'
    elif kind == "unterminated":
        # open quote but no closing quote
        chars = draw(st.lists(st.sampled_from([c for c in _basic_content_chars if c not in ['"', "\n", "\r"]]), min_size=0, max_size=40))
        return '"' + "".join(chars)  # missing closing quote
    else:
        # double delimiter error: extra quote somewhere
        chars = draw(st.lists(st.sampled_from([c for c in _basic_content_chars if c not in ['"', "\n", "\r']]), min_size=0, max_size=40))
        s = '"' + "".join(chars) + '""'
        return s

@st.composite
def literal_string_strategy(draw):
    # single-quoted literal string: cannot contain newline in non-multiline form
    kind = draw(st.sampled_from(["normal", "unterminated", "empty", "nonascii"]))
    if kind == "normal":
        chars = draw(st.lists(st.sampled_from([c for c in _basic_content_chars if c not in ["'", "\n", "\r"]]), min_size=0, max_size=80))
        return "'" + "".join(chars) + "'"
    elif kind == "nonascii":
        chars = draw(st.lists(st.sampled_from(["é", "λ", "漢", "ñ", "👍", "𐍈"]), min_size=0, max_size=40))
        return "'" + "".join(chars) + "'"
    elif kind == "unterminated":
        chars = draw(st.lists(st.sampled_from([c for c in _basic_content_chars if c not in ["'", "\n", "\r"]]), min_size=0, max_size=40))
        return "'" + "".join(chars)  # missing closing quote
    else:
        return "''"

@st.composite
def ml_basic_string_strategy(draw):
    # triple-quoted; allow embedded newlines and control sequences and unterminated variant
    kind = draw(st.sampled_from(["normal", "unterminated", "with_escapes"]))
    if kind == "normal":
        parts = []
        for _ in range(draw(st.integers(0, 10))):
            # include newlines sometimes
            part = draw(st.text(alphabet=[c for c in _basic_content_chars if c not in ['"', "\\"]]+["\n"], min_size=0, max_size=40))
            parts.append(part)
        return '"""' + "".join(parts) + '"""'
    elif kind == "with_escapes":
        # include explicit escape sequences and unicode escapes
        body = ""
        for _ in range(draw(st.integers(0, 20))):
            part_kind = draw(st.sampled_from(["plain", "escape", "unicode", "newline"]))
            if part_kind == "plain":
                body += draw(st.sampled_from([c for c in _basic_content_chars if c not in ['"', "\\']]))
            elif part_kind == "escape":
                body += draw(st.sampled_from(['\\n', '\\t', '\\r', '\\b', '\\f', '\\\\', '\\"']))
            elif part_kind == "unicode":
                body += "\\u" + "".join(draw(st.lists(st.sampled_from(list("0123456789abcdefABCDEF")), min_size=4, max_size=4)))
            else:
                body += "\n"
        return '"""' + body + '"""'
    else:
        # unterminated multiline
        body = draw(st.text(alphabet=[c for c in _basic_content_chars if c not in ['"', "\\']]+["\n"], min_size=0, max_size=200))
        return '"""' + body  # missing closing triple quotes

@st.composite
def ml_literal_string_strategy(draw):
    # triple single quotes; can include any char including newlines but avoid closing sequence
    body = draw(st.text(alphabet=_basic_content_chars + ["\n"], min_size=0, max_size=200))
    # occasionally produce unterminated
    if draw(st.booleans()):
        return "'''" + body + "'''"
    else:
        return "'''" + body  # unterminated

_string_value = st.one_of(
    basic_string_strategy(),
    literal_string_strategy(),
    ml_basic_string_strategy(),
    ml_literal_string_strategy(),
)

# Value strategy base (non-recursive)
_base_value = st.one_of(
    _string_value,
    _integer,
    _float,
    _bool,
    _datetime,
)

# We'll use st.recursive to build arrays and inline tables that can nest.
# But also include a special deep-array generator to reach very large nesting depths occasionally.

@st.composite
def inline_table_strategy(draw, value_strategy):
    # Inline tables must not contain newlines. They are like: { key = value, key2 = value2, }
    # Allow empty inline table as well.
    num = draw(st.integers(min_value=0, max_value=6))
    if num == 0:
        # empty inline table
        # occasionally include trailing comma allowed by parser
        if draw(st.booleans()):
            return "{}"
        else:
            return "{ }"
    kvs = []
    for i in range(num):
        # key: either basic_string or literal_string or unquoted
        key_kind = draw(st.sampled_from(["unquoted", "basic", "literal", "empty_quoted"]))
        if key_kind == "unquoted":
            k = draw(st.text(alphabet=_unquoted_key_chars, min_size=1, max_size=20))
        elif key_kind == "basic":
            # use a short basic string (must wrap)
            k = draw(basic_string_strategy())
        elif key_kind == "literal":
            k = draw(literal_string_strategy())
        else:
            k = '""'
        v = draw(value_strategy)
        kvs.append(f"{k} = {v}")
    s = "{ " + ", ".join(kvs)
    # possibly trailing comma
    if draw(st.booleans()):
        s += ","
    s += " }"
    # Note: the parser accepts trailing comma in inline table; newline inside is rejected
    return s

@st.composite
def array_strategy(draw, value_strategy):
    # Arrays can be multiline and include comments; allow empty arrays
    # Build elements as list of values separated by commas, optionally with trailing comma.
    size = draw(st.integers(min_value=0, max_value=8))
    if size == 0:
        return "[]"
    elems = []
    for i in range(size):
        # occasionally insert comments or NL between elements
        elem = draw(value_strategy)
        # wrap arrays inline (no surrounding whitespace necessary)
        elems.append(elem)
    # build with possible comments and newlines inserted
    parts = []
    for i, e in enumerate(elems):
        if draw(st.integers(0, 5)) == 0:
            # insert a comment before element
            c = draw(st.text(alphabet=_basic_content_chars + [" "], min_size=0, max_size=20))
            # comments start with '#'
            parts.append("#" + c + "\n")
        parts.append(e)
        if i != len(elems) - 1 or draw(st.booleans()):
            parts.append(",")
        # occasionally insert newline
        if draw(st.integers(0, 6)) == 0:
            parts.append("\n")
    return "[" + " ".join(parts) + "]"

@st.composite
def deep_array_strategy(draw):
    # Special generator to create very deeply nested arrays, biased to produce either small or very large depths.
    depth_choice = draw(st.one_of(st.integers(1, 6), st.integers(1500, 2048)))
    # inner element is small integer or empty array
    inner = draw(st.one_of(st.just("1"), st.just("[]"), st.just('"deep"'), _integer))
    s = inner
    for _ in range(depth_choice):
        s = "[" + s + "]"
    return s

# Use st.recursive to compose value strategy with arrays and inline tables as the recursive constructs.
def _recursive_value_strategy():
    # base strategy yields strings for non-recursive values
    base = _base_value

    def extend(inner):
        # inner is a strategy producing string values for nested elements
        return st.one_of(
            st.deferred(lambda: array_strategy(inner)),
            st.deferred(lambda: inline_table_strategy(inner)),
            # also allow arrays built from inner by mapping inner lists to bracketed sequences
            st.builds(lambda elems: "[" + ", ".join(elems) + "]", st.lists(inner, min_size=0, max_size=6)),
        )

    # st.recursive with reasonable max_leaves to allow nesting; recursion depth in st.recursive may be limited,
    # so also eventually combine with deep_array_strategy to reach extreme depths.
    rec = st.recursive(base, extend, max_leaves=50)
    # Combine with occasional deep arrays
    return st.one_of(rec, deep_array_strategy())

_value = _recursive_value_strategy()

# Key generation: unquoted, quoted basic, quoted literal, dotted keys
@st.composite
def simple_key_strategy(draw):
    kind = draw(st.sampled_from(["unquoted", "basic", "literal", "empty_quoted"]))
    if kind == "unquoted":
        key = draw(st.text(alphabet=_unquoted_key_chars, min_size=1, max_size=200))
        # also sometimes produce very long key to exercise limits
        if draw(st.booleans()):
            # extend to a very long key occasionally
            ext = draw(st.integers(0, 1))
            if ext:
                add = draw(st.text(alphabet=_unquoted_key_chars, min_size=0, max_size=10000))
                key = key + add
        return key
    elif kind == "basic":
        return draw(basic_string_strategy())
    elif kind == "literal":
        return draw(literal_string_strategy())
    else:
        return '""'

@st.composite
def dotted_key_strategy(draw):
    # produce 1..4 segments
    n = draw(st.integers(1, 4))
    parts = [draw(simple_key_strategy()) for _ in range(n)]
    return ".".join(parts)

# Key (simple or dotted)
_key = st.one_of(simple_key_strategy(), dotted_key_strategy())

# Key-value pair lines
@st.composite
def key_value_line(draw):
    k = draw(_key)
    # sometimes produce extra spaces, tabs, or missing space
    spaces = draw(st.sampled_from([" ", "  ", "\t", ""]))
    v = draw(_value)
    # occasionally produce malformed: stray token or missing '=' or doubled '='
    fault = draw(st.sampled_from(["ok", "missing_eq", "double_eq", "stray_token", "newline_after_eq"]))
    if fault == "ok":
        return f"{k}{spaces} = {v}"
    elif fault == "missing_eq":
        return f"{k} {v}"  # missing '='
    elif fault == "double_eq":
        return f"{k} == {v}"
    elif fault == "stray_token":
        return f"{k} = {v} ???"
    else:
        # newline after equals: value on next line (grammar rejects)
        return f"{k} =\n{v}"

# Table lines
@st.composite
def table_line(draw):
    # standard table or array-of-tables or nested with dotted key
    t = draw(st.sampled_from(["standard", "array", "subtle"]))
    if t == "standard":
        k = draw(dotted_key_strategy())
        return f"[{k}]"
    elif t == "array":
        k = draw(dotted_key_strategy())
        return f"[[{k}]]"
    else:
        # empty table name or large key
        k = draw(simple_key_strategy())
        return f"[{k}]"

# Comments
_comment = st.one_of(
    st.just(""),
    st.builds(lambda s: "#" + s, st.text(alphabet=_basic_content_chars + [" "], min_size=0, max_size=80)),
)

# Expression: key_value, table, or comment-only
_expression = st.one_of(
    st.deferred(lambda: key_value_line()),
    st.deferred(lambda: table_line()),
    _comment,
)

# Document builder: sequence of expressions separated by newlines; allow no trailing newline
@st.composite
def document_strategy(draw):
    # Choose number of lines, allow empty documents and comment-only docs
    num_lines = draw(st.integers(0, 12))
    lines = []
    for i in range(num_lines):
        # sometimes produce CRLF or LF
        expr = draw(_expression)
        lines.append(expr)
    # Possibly append a final comment or blank line
    if draw(st.integers(0, 10)) == 0:
        # produce a very deep trailing table or key to stress parser
        if draw(st.booleans()):
            lines.append(draw(table_line()))
        else:
            lines.append(draw(key_value_line()))
    # join with a mixture of \n and \r\n to exercise CRLF
    out_parts = []
    for i, l in enumerate(lines):
        out_parts.append(l)
        if i != len(lines) - 1:
            nl = draw(st.sampled_from(["\n", "\r\n"]))
            out_parts.append(nl)
    doc = "".join(out_parts)
    # occasionally produce no trailing newline (allowed)
    # Also occasionally produce a document that's purely a comment or empty
    if doc == "":
        # maybe return a comment-only document
        if draw(st.booleans()):
            return draw(_comment)
        return doc
    return doc

# The top-level strategy
strategy = document_strategy()
```