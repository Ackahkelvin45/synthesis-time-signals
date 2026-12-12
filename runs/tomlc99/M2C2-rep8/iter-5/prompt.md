Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# Helper escape/quote using json for BASIC_STRING (safe, always closed)
def _basic_quote(s: str) -> str:
    # json.dumps returns a quoted string with escapes; keep as TOML BASIC_STRING
    return json.dumps(s)

# Helper for literal string (single quotes) - ensure no single-quote in content
def _literal_quote(s: str) -> str:
    # LITERAL_STRING cannot contain single quotes; we ensure caller avoids them
    return "'" + s + "'"

# Multiline basic and literal quoting (triple quotes); ensure terminator not present in body
def _ml_basic_quote(s: str) -> str:
    return '"""' + s + '"""'

def _ml_literal_quote(s: str) -> str:
    return "'''" + s + "'''"

# Build integer strings in various bases, optionally with underscores and leading zeros
def _format_dec_int(n: int, use_sign=False, allow_leading_zero=False, with_underscores=False) -> str:
    sign = ''
    if use_sign:
        sign = '+' if n >= 0 and (n % 2 == 0) else '-'  # pseudo-random deterministic-ish
    s = str(abs(n))
    if not allow_leading_zero and s != "0":
        # strip leading zeros unless allowed
        s = s.lstrip('0') or '0'
    if with_underscores and len(s) > 1:
        # insert underscores somewhat arbitrarily
        parts = []
        i = 0
        while i < len(s):
            step = 1 + (i % 3)
            parts.append(s[i:i+step])
            i += step
        s = '_'.join(parts)
    return sign + s

def _insert_underscores_numeric(s: str) -> str:
    # simple underscore inserter for already formatted numeric strings (no sign)
    if len(s) < 2:
        return s
    parts = []
    i = 0
    while i < len(s):
        step = 1 + (i % 3)
        parts.append(s[i:i+step])
        i += step
    return '_'.join(parts)

# Build float forms including weird allowed variants
def _format_float(mantissa: str, frac: str = None, exp: str = None, sign: str = '') -> str:
    # mantissa may be '' for .5 cases
    s = sign + (mantissa if mantissa != '' else '')
    if frac is not None:
        s += "." + frac
    elif mantissa != '' and frac is None and s.endswith('.'):
        pass
    if exp is not None:
        s += 'e' + exp
    return s

# Character sets avoiding NUL (chr(0)) to comply with harness.
_NON_NUL = st.characters(blacklist_characters=['\x00'])
# For single-line basic strings, disallow newline and CR and NUL and control triple sequences that might break ML
_SINGLE_LINE_SAFE = st.characters(
    blacklist_characters=['\x00', '\n', '\r', '"', '\\']
)
# For literal single-quoted, disallow single-quote and NUL and newline
_SINGLE_LINE_LITERAL_SAFE = st.characters(
    blacklist_characters=['\x00', '\n', '\r', "'"]
)
# For multiline bodies we disallow the terminating triple sequence to avoid unterminated strings
_ML_SAFE = st.characters(blacklist_characters=['\x00'])

# Simple unquoted key (ASCII only) — non-ASCII bare keys are rejected by parser, but we still include quoted keys elsewhere.
_unquoted_key = st.text(alphabet=list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"), min_size=1, max_size=20)

# Quoted key strategies
_basic_key_string = st.text(alphabet=_SINGLE_LINE_SAFE, min_size=0, max_size=50).map(_basic_quote)
_literal_key_string = st.text(alphabet=_SINGLE_LINE_LITERAL_SAFE, min_size=0, max_size=50).map(_literal_quote)

simple_key = st.one_of(_unquoted_key, _basic_key_string, _literal_key_string)

# Dotted key: 1..4 simple_key parts joined by dots; quoted parts will already include quotes
dotted_key = st.lists(simple_key, min_size=1, max_size=4).map(lambda parts: '.'.join(parts))

# BASIC_STRING (single-line) using json dumps to safely escape control characters (json.dumps uses ensure_ascii=True by default)
basic_string = st.text(alphabet=_SINGLE_LINE_SAFE, min_size=0, max_size=80).map(_basic_quote)

# Literal single-line
literal_string = st.text(alphabet=_SINGLE_LINE_LITERAL_SAFE, min_size=0, max_size=80).map(_literal_quote)

# Multiline basic and literal strings (allow newlines), but ensure they don't contain the respective terminators
ml_basic_string = st.text(alphabet=_ML_SAFE, min_size=0, max_size=300).filter(lambda s: '"""' not in s).map(_ml_basic_quote)
ml_literal_string = st.text(alphabet=_ML_SAFE, min_size=0, max_size=300).filter(lambda s: "'''" not in s).map(_ml_literal_quote)

# Integer strategies: decimal (with leading zeros allowed), hex, oct, bin, large magnitudes and underscores
dec_int = st.one_of(
    st.integers(min_value=-10**20, max_value=10**20).map(lambda n: _format_dec_int(n, use_sign=True, allow_leading_zero=True, with_underscores=True)),
    st.integers(min_value=0, max_value=9999999).map(lambda n: _format_dec_int(n, use_sign=False, allow_leading_zero=True, with_underscores=True)),
    # Very large magnitude
    st.integers(min_value=10**18, max_value=10**50).map(lambda n: str(n)),
)

hex_int = st.integers(min_value=0, max_value=2**64).map(lambda n: "0x" + _insert_underscores_numeric(hex(n)[2:]))
oct_int = st.integers(min_value=0, max_value=2**64).map(lambda n: "0o" + _insert_underscores_numeric(oct(n)[2:]))
bin_int = st.integers(min_value=0, max_value=2**64).map(lambda n: "0b" + _insert_underscores_numeric(bin(n)[2:]))

integer = st.one_of(dec_int, hex_int, oct_int, bin_int)

# Float strategies including '.5', '1.', scientific, inf/nan
float_basic = st.one_of(
    # .5 style
    st.tuples(st.just(''), st.integers(min_value=1, max_value=999999999).map(str)).map(lambda t: '.' + t[1]),
    # 1. style (no digits after dot)
    st.integers(min_value=-10**6, max_value=10**6).map(lambda n: str(n) + '.'),
    # standard with optional exponent
    st.floats(allow_nan=False, allow_infinity=False).map(lambda f: repr(f)),
    # extreme exponent
    st.tuples(st.integers(min_value=1, max_value=9).map(str), st.integers(min_value=100, max_value=1000).map(str)).map(lambda t: t[0] + 'e' + t[1]),
)

float_special = st.one_of(
    st.sampled_from(['inf', '+inf', '-inf', 'nan', '+nan', '-nan']),
)

floating_point = st.one_of(float_basic, float_special)

# Booleans
boolean = st.sampled_from(['true', 'false'])

# Date/time forms — allowing calendar-invalid dates as per parser acceptance
def _mk_date_item(y, m, d):
    return f"{y:04d}-{m:02d}-{d:02d}"

def _mk_time_item(h, mi, s, frac=None, offset=None):
    base = f"{h:02d}:{mi:02d}:{s:02d}"
    if frac is not None:
        base += '.' + frac
    if offset is not None:
        base += offset
    return base

# Strategies for date/time pieces
_date_year = st.integers(min_value=0, max_value=9999)
_date_month = st.integers(min_value=0, max_value=99)  # include invalid months
_date_day = st.integers(min_value=0, max_value=99)

_time_hour = st.integers(min_value=0, max_value=99)
_time_min = st.integers(min_value=0, max_value=59)
_time_sec = st.integers(min_value=0, max_value=99)
_frac = st.text(alphabet=list("0123456789"), min_size=1, max_size=6)
_offset = st.one_of(
    st.just('Z'),
    st.tuples(st.sampled_from(['+', '-']), st.integers(min_value=0, max_value=23), st.integers(min_value=0, max_value=59)).map(lambda t: f"{t[0]}{t[1]:02d}:{t[2]:02d}")
)

offset_date_time = st.tuples(_date_year, _date_month, _date_day, _time_hour, _time_min, _time_sec, _frac, _offset).map(
    lambda t: f"{t[0]:04d}-{t[1]:02d}-{t[2]:02d} {t[3]:02d}:{t[4]:02d}:{t[5]:02d}.{t[6]}{t[7]}"
)

local_date_time = st.tuples(_date_year, _date_month, _date_day, _time_hour, _time_min, _time_sec, _frac).map(
    lambda t: f"{t[0]:04d}-{t[1]:02d}-{t[2]:02d} {t[3]:02d}:{t[4]:02d}:{t[5]:02d}.{t[6]}"
)

local_date = st.tuples(_date_year, _date_month, _date_day).map(lambda t: f"{t[0]:04d}-{t[1]:02d}-{t[2]:02d}")
local_time = st.tuples(_time_hour, _time_min, _time_sec, _frac).map(lambda t: f"{t[0]:02d}:{t[1]:02d}:{t[2]:02d}.{t[3]}")

date_time = st.one_of(offset_date_time, local_date_time, local_date, local_time)

# Base atomic value strategy (strings, ints, floats, bools, datetimes)
base_value = st.one_of(
    basic_string,
    literal_string,
    ml_basic_string,
    ml_literal_string,
    integer,
    floating_point,
    boolean,
    date_time,
)

# We'll now create recursive strategy to build nested arrays and inline tables.
# We need inline table values to be single-line (no newline); therefore when creating inline tables,
# we will filter children to ensure they contain no newline.
def _array_builder(children):
    # children is a strategy producing full value strings; arrays may contain comments/newlines.
    # Build arrays with optional whitespace and comments between elements.
    @st.composite
    def _build(draw):
        elements = draw(st.lists(children, min_size=0, max_size=6))
        # Introduce random newlines/comments between elements
        parts = []
        for i, e in enumerate(elements):
            parts.append(e)
            # maybe add stray comma duplication or missing delimiter with small probability for near-malformed
            if draw(st.booleans()):  # chance to add comma
                parts.append(',')
                # maybe duplicate comma
                if draw(st.booleans()):
                    if draw(st.integers(min_value=0, max_value=9)) == 0:
                        parts.append(',')  # doubled delimiter rare
            if draw(st.integers(min_value=0, max_value=9)) < 2:
                # occasionally insert a comment
                parts.append(' #comment')
            if draw(st.integers(min_value=0, max_value=20)) == 0:
                parts.append('\n')  # multiline arrays allowed
        inner = ' '.join(p for p in parts if p != '')
        # allow trailing comma sometimes
        if draw(st.booleans()):
            if inner.strip() != '':
                inner = inner.rstrip() + ','
        return '[' + inner + ']'
    return _build()

def _inline_table_builder(children):
    # inline tables must be single-line (no NL inside). We'll filter values to not contain '\n'
    @st.composite
    def _build(draw):
        # create up to 6 key=val pairs
        n = draw(st.integers(min_value=0, max_value=6))
        pairs = []
        for i in range(n):
            # pick key: prefer unquoted but include quoted keys as well
            key = draw(st.one_of(_unquoted_key, _basic_key_string, _literal_key_string))
            # ensure chosen value has no newlines (filter)
            val = draw(children.filter(lambda s: '\n' not in s))
            pairs.append(f"{key} = {val}")
        inner = ', '.join(pairs)
        # possible trailing comma (parser accepts trailing comma in inline tables)
        if draw(st.booleans()) and inner != '':
            inner = inner + ','
        return '{' + inner + '}'
    return _build()

# Now build the recursive value strategy
# Use a relatively large max_leaves to allow substantial nesting per requirements
value = st.recursive(
    base_value,
    lambda children: st.one_of(_array_builder(children), _inline_table_builder(children)),
    max_leaves=1024,
)

# Key-value line builder
@st.composite
def key_value_line(draw, value_strat=value):
    # choose a key form: unquoted, quoted, dotted (mix)
    key_choice = draw(st.integers(min_value=0, max_value=9))
    if key_choice < 6:
        key = draw(_unquoted_key)
    elif key_choice < 8:
        key = draw(_basic_key_string)
    else:
        # dotted key
        key = draw(dotted_key)
    val = draw(value_strat)
    # Random spacing and comment behavior
    left_space = ' ' * draw(st.integers(min_value=0, max_value=2))
    right_space = ' ' * draw(st.integers(min_value=0, max_value=2))
    line = f"{key}{left_space}={right_space}{val}"
    # maybe append a comment
    if draw(st.integers(min_value=0, max_value=9)) < 3:
        line += " # " + draw(st.text(alphabet=_NON_NUL, min_size=1, max_size=20))
    return line

# Table header (standard and array tables), with occasional near-malformed bracket errors
@st.composite
def table_header(draw):
    inner = draw(dotted_key)
    t = draw(st.sampled_from(['standard', 'array', 'malformed']))
    if t == 'standard':
        return f"[{inner}]"
    elif t == 'array':
        return f"[[{inner}]]"
    else:
        # near-malformed: missing a bracket or extra bracket
        malformed_choice = draw(st.sampled_from(['missing', 'extra', 'mismatch']))
        if malformed_choice == 'missing':
            return f"[{inner}"  # missing closing bracket
        if malformed_choice == 'extra':
            return f"[[[{inner}]]"  # extra opening bracket
        return f"[{inner}]]"  # mismatched

# Comment-only line
comment_line = st.just("# toy comment")

# Expression can be key_value_line, table_header, or comment-only
expression = st.one_of(key_value_line(), table_header(), comment_line)

# Document builder: sequence of expressions separated by newlines, include empty document case
@st.composite
def document(draw):
    # choose number of expressions; bias to small but allow larger including duplicates
    n = draw(st.integers(min_value=0, max_value=12))
    lines = []
    for i in range(n):
        # bias towards key_value lines
        choice = draw(st.integers(min_value=0, max_value=9))
        if choice < 6:
            lines.append(draw(key_value_line()))
        elif choice < 8:
            lines.append(draw(table_header()))
        else:
            lines.append(draw(comment_line))
        # occasionally insert blank lines, CRLF, or indentation tabs
        if draw(st.integers(min_value=0, max_value=19)) == 0:
            lines.append('')  # blank line
        if draw(st.integers(min_value=0, max_value=50)) == 0:
            lines[-1] = '\t' + lines[-1]  # tab indent
    doc = '\n'.join(lines)
    # maybe no trailing newline, or trailing newline; both are valid per realities
    if draw(st.booleans()):
        # append an extra stray token rarely for near-malformed
        if draw(st.integers(min_value=0, max_value=49)) == 0:
            doc = doc + '\n' + draw(st.text(alphabet=_NON_NUL, min_size=1, max_size=10))
        else:
            doc = doc + '\n'
    return doc

# The top-level strategy to export
strategy = document()
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 48,
    "reject": 302
  },
  "acceptance_rate": 0.137,
  "max_nesting_depth": 7,
  "productions_accepted": [
    "BASIC_STRING",
    "COMMENT",
    "LITERAL_STRING",
    "ML_BASIC_STRING",
    "ML_LITERAL_STRING",
    "NL",
    "UNQUOTED_KEY",
    "array_",
    "array_table",
    "array_values",
    "comment",
    "comment_or_nl",
    "document",
    "dotted_key",
    "expression",
    "inline_table",
    "inline_table_keyvals",
    "key",
    "key_value",
    "nl_or_comment",
    "quoted_key",
    "simple_key",
    "standard_table",
    "string",
    "table",
    "unquoted_key",
    "value"
  ],
  "productions_gap": [
    "integer",
    "floating_point",
    "bool_",
    "date_time",
    "inline_table_keyvals_non_empty",
    "BOOLEAN",
    "FLOAT",
    "INF",
    "NAN",
    "DEC_INT",
    "HEX_INT",
    "OCT_INT",
    "BIN_INT",
    "OFFSET_DATE_TIME",
    "LOCAL_DATE_TIME",
    "LOCAL_DATE",
    "LOCAL_TIME"
  ],
  "cap_distance_mass": 0.0,
  "novelty": 20,
  "divergences": 14,
  "divergence_examples": [
    "b\"[Gmzw-wzDFubrB4.nB.'\\x12\\xe4\\x97\\xa5\\x164']\\n[Qpx]\\n\\n\"",
    "b\"[Gmzw-wzDFubrB4.0.'\\x12\\xe4\\x97\\xa5\\x164']\\n[Qpx]\\n\\n\"",
    "b\"[Gmzw-wzDFubrB4.0.'\\x12\\xe4\\x97\\xa5\\x164']\\n[Gmzw-wzDFubrB4.0.'\\x12\\xe4\\x97\\xa5\\x164'.Gmzw-wzDFubrB4]\\n\\t\""
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **revert_last_edit** — score 125.0 < best 155.0.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.