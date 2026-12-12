```python
from hypothesis import strategies as st
import json

# Helper character sets (exclude NUL '\x00' everywhere)
_ascii_letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_digits = "0123456789"
_unquoted_chars = _ascii_letters + _digits + "-_"
_punct = "!@#$%^&*()-+=[]:;<>/?\\|`~.,"
# Control characters except NUL (0x00). Keep LF (0x0A) and CR (0x0D) out of BASIC_STRING raw content.
_control_chars_no_nul = "".join(chr(c) for c in range(1, 32) if c != 0)
_control_chars_no_nul_no_nl = "".join(chr(c) for c in range(1, 32) if c not in (0, 10, 13))
_nonascii = "".join(chr(c) for c in range(0x80, 0x100))  # some non-ASCII to exercise unicode

# Utilities to produce quoted TOML strings; avoid emitting raw NUL in outputs.
def _quote_basic(raw, terminate=True, allow_invalid_escape=False):
    # Escape backslash and double quote; allow other control characters raw (parser is lenient).
    raw = raw.replace("\\", "\\\\").replace('"', '\\"')
    if allow_invalid_escape:
        # Inject a possibly-invalid escape sequence sometimes
        raw = raw.replace("INVALIDESC", "\\q")
    if terminate:
        return '"' + raw + '"'
    else:
        # unterminated: missing closing quote
        return '"' + raw

def _quote_literal(raw, terminate=True):
    # Single-quoted literal: no escapes interpreted. Can't contain single quote unless doubled in TOML, but we will allow raw (may create malformed cases).
    # Represent by surrounding with single quotes. No NUL.
    if terminate:
        return "'" + raw + "'"
    else:
        return "'" + raw

def _quote_mlbasic(raw, terminate=True):
    # Triple-quoted basic string ("""..."""), can include newlines. Need to escape only triple quotes occurrences.
    body = raw.replace('"""', '\\"""')  # avoid terminating triple quotes in content
    if terminate:
        return '"""' + body + '"""'
    else:
        return '"""' + body

def _quote_mlliteral(raw, terminate=True):
    body = raw.replace("'''", "\\'''")
    if terminate:
        return "'''" + body + "'''"
    else:
        return "'''" + body

# Base simple components strategies
unquoted_key = st.one_of(
    # valid ASCII bare keys
    st.text(alphabet=_unquoted_chars, min_size=1, max_size=20),
    # sometimes generate very long keys (10k chars)
    st.text(alphabet=_unquoted_chars, min_size=10000, max_size=10000),
    # invalid bare keys with non-ASCII to provoke parser rejection cases
    st.text(alphabet=_nonascii + _unquoted_chars, min_size=1, max_size=20),
)

quoted_key_basic = st.one_of(
    # empty quoted key and small keys; use BASIC_STRING style
    st.just(_quote_basic("", terminate=True)),
    st.text(alphabet=_ascii_letters + _digits + _punct + _nonascii + _control_chars_no_nul_no_nl, min_size=1, max_size=20).map(lambda s: _quote_basic(s))
)
quoted_key_literal = st.one_of(
    st.just(_quote_literal("")),
    st.text(alphabet=_ascii_letters + _digits + _punct + _nonascii + _control_chars_no_nul_no_nl, min_size=1, max_size=20).map(lambda s: _quote_literal(s))
)

simple_key = st.one_of(unquoted_key, quoted_key_basic, quoted_key_literal)

# dotted keys: join simple keys with dots (1-4 parts)
dotted_key = st.lists(simple_key, min_size=1, max_size=4).map(lambda parts: ".".join(parts))

# Key overall strategy for table headers: sometimes use dotted keys, sometimes simple
key_for_kv = st.one_of(simple_key, dotted_key)

# Comments and newlines
comment = st.one_of(
    st.just(""),
    st.text(alphabet=_ascii_letters + _digits + _punct + " \t", min_size=1, max_size=60).map(lambda s: "# " + s),
    st.text(alphabet=_ascii_letters + _digits + _punct + " \t", min_size=0, max_size=0).map(lambda s: ""),  # empty comment
)

nl = st.one_of(st.just("\n"), st.just("\r\n"))
maybe_ws = st.text(alphabet=" \t", min_size=0, max_size=6)

# Value primitives
# Integers: DEC (allow leading zeros), HEX, OCT, BIN, with underscores and signs and extremes
def _dec_int_str(num):
    # produce decimal with optional underscores
    s = str(num)
    # randomly insert underscores
    if len(s) > 3:
        import random
        # insert underscores at some positions
        positions = sorted(set(random.sample(range(1, len(s)), k=min(3, max(0, len(s)//3)))))
        for i, pos in enumerate(positions):
            s = s[:pos + i] + "_" + s[pos + i:]
    return s

small_decimal = st.integers(min_value=-10**20, max_value=10**20).map(lambda n: _dec_int_str(n))
# Also include leading-zero style like 007, and extreme big ints
leading_zero_dec = st.integers(min_value=0, max_value=9999).map(lambda n: str(n).rjust(3, "0"))
extreme_int = st.sampled_from([
    "0", "007", "+007", "-0", "1_000_000_000_000_000_000_000_000", "18446744073709551616",  # >64-bit
]).map(lambda s: s)

hex_int = st.text(alphabet="0123456789abcdefABCDEF_", min_size=2, max_size=16).map(lambda s: "0x" + s)
oct_int = st.text(alphabet="01234567_", min_size=2, max_size=12).map(lambda s: "0o" + s)
bin_int = st.text(alphabet="01_", min_size=2, max_size=24).map(lambda s: "0b" + s)

int_value = st.one_of(small_decimal, leading_zero_dec, extreme_int, hex_int, oct_int, bin_int)

# Floats: 1., .5, normal frac, exponent large, inf/nan
float_normal = st.one_of(
    st.floats(allow_nan=False, allow_infinity=False, min_value=-1e300, max_value=1e300).map(lambda f: format(f, ".6g")),
    # force forms like 1., .5
    st.one_of(
        st.integers(min_value=-1000, max_value=1000).map(lambda n: f"{n}."),
        st.floats(allow_nan=False, allow_infinity=False, min_value=1e-300, max_value=1e300).map(lambda f: ("." + format(abs(f), ".6g")) if abs(f) < 1 else format(f, ".6g"))
    )
)
float_inf_nan = st.sampled_from(["inf", "+inf", "-inf", "nan", "+nan", "-nan"])
float_value = st.one_of(float_normal, float_inf_nan)

# Booleans
bool_value = st.sampled_from(["true", "false"])

# Date/time components (calendar-invalid dates allowed)
def _year(): return st.integers(min_value=0, max_value=9999).map(lambda n: f"{n:04d}")
def _month(): return st.integers(min_value=1, max_value=12).map(lambda n: f"{n:02d}")
def _day(): return st.integers(min_value=1, max_value=31).map(lambda n: f"{n:02d}")
def _hour(): return st.integers(min_value=0, max_value=23).map(lambda n: f"{n:02d}")
def _minute(): return st.integers(min_value=0, max_value=59).map(lambda n: f"{n:02d}")
def _second(): return st.integers(min_value=0, max_value=59).map(lambda n: f"{n:02d}")

date_value = st.tuples(_year(), _month(), _day()).map(lambda t: f"{t[0]}-{t[1]}-{t[2]}")
time_value = st.tuples(_hour(), _minute(), _second()).map(lambda t: f"{t[0]}:{t[1]}:{t[2]}")
offset = st.one_of(st.just("Z"), st.tuples(st.sampled_from(["+", "-"]), _hour(), st.just(":"), _minute()).map(lambda t: t[0] + t[1] + t[2] + t[3]))
offset_dt = st.tuples(date_value, st.sampled_from(["T", "t", " "]), time_value, offset).map(lambda t: f"{t[0]}{t[1]}{t[2]}{t[3]}")
local_dt = st.tuples(date_value, st.sampled_from(["T", "t", " "]), time_value).map(lambda t: f"{t[0]}{t[1]}{t[2]}")
local_date = date_value
local_time = time_value

date_time_value = st.one_of(offset_dt, local_dt, local_date, local_time)

# String strategies
# Basic string content: avoid NUL; for BASIC_STRING raw newline forbidden; include control bytes occasionally; include escape sequences
basic_inner = st.one_of(
    st.text(alphabet=_ascii_letters + _digits + _punct + _nonascii, min_size=0, max_size=40),
    st.text(alphabet=_control_chars_no_nul_no_nl, min_size=0, max_size=6),
    # include explicit escape token to be sometimes converted to invalid escape
    st.just("INVALIDESC")
)
basic_string = st.one_of(
    basic_inner.map(lambda s: _quote_basic(s, terminate=True, allow_invalid_escape=False)),
    # unterminated basic string
    basic_inner.map(lambda s: _quote_basic(s, terminate=False, allow_invalid_escape=False)),
    # with explicit invalid escape
    basic_inner.map(lambda s: _quote_basic(s, terminate=True, allow_invalid_escape=True))
)

# Multiline basic: allow newlines and control chars
ml_basic_inner = st.text(alphabet=_ascii_letters + _digits + _punct + _nonascii + _control_chars_no_nul, min_size=0, max_size=200)
ml_basic_string = st.one_of(
    ml_basic_inner.map(lambda s: _quote_mlbasic(s, terminate=True)),
    ml_basic_inner.map(lambda s: _quote_mlbasic(s, terminate=False)),  # unterminated
)

# Literal strings (single-quoted), and multiline literal
literal_inner = st.text(alphabet=_ascii_letters + _digits + _punct + _nonascii + _control_chars_no_nul_no_nl, min_size=0, max_size=80)
literal_string = st.one_of(
    literal_inner.map(lambda s: _quote_literal(s, terminate=True)),
    literal_inner.map(lambda s: _quote_literal(s, terminate=False)),
)
ml_literal_inner = st.text(alphabet=_ascii_letters + _digits + _punct + _nonascii + _control_chars_no_nul, min_size=0, max_size=300)
ml_literal_string = st.one_of(
    ml_literal_inner.map(lambda s: _quote_mlliteral(s, terminate=True)),
    ml_literal_inner.map(lambda s: _quote_mlliteral(s, terminate=False))
)

string_value = st.one_of(basic_string, ml_basic_string, literal_string, ml_literal_string)

# Inline table empty
inline_table_empty = st.just("{}")

# Value base set (non-recursive)
value_base = st.one_of(
    string_value,
    int_value,
    float_value,
    bool_value,
    date_time_value,
    inline_table_empty
)

# Now recursive composition for arrays and inline tables (they can contain arrays/inline tables)
def _array_builder(child):
    # child: strategy producing value strings
    # build arrays with comments/newlines and optional trailing comma
    elem = st.tuples(child, st.one_of(st.just(""), comment), st.one_of(st.just(""), nl)).map(lambda t: t[0])
    # produce between 0 and 6 elements, but to allow deep nests we let child be arrays too via recursion
    return st.lists(child, min_size=0, max_size=6).map(lambda elems: "[" + ", ".join(elems) + ("," if (len(elems) and st.booleans().example()) else "") + "]")

def _inline_table_builder(child):
    # inline table with key = value pairs, optional trailing comma; usually NO newline inside but sometimes insert to create malformed
    def mk_table(pairs):
        # pairs is list of (k, v)
        inner = ", ".join(f"{k} = {v}" for k, v in pairs)
        # optionally add trailing comma
        if pairs and st.booleans().example():
            inner = inner + ","
        # sometimes insert a newline to intentionally create invalid inline table
        if st.booleans().example():
            inner = inner.replace(", ", ",\n", 1)
        return "{" + inner + "}"
    # produce list of pairs with small keys
    pair = st.tuples(st.one_of(simple_key, quoted_key_basic, quoted_key_literal), child)
    return st.lists(pair, min_size=0, max_size=6).map(lambda pairs: mk_table(pairs))

# Use st.recursive to create nested arrays/inline tables as values (strings)
# st.recursive(base, extend) where extend(child) returns strategies that produce same type
def _extend_with_collections(child):
    return st.one_of(
        # arrays
        st.lists(child, min_size=0, max_size=6).map(lambda elems: "[" + ", ".join(elems) + ("," if (len(elems) and st.booleans().example()) else "") + "]"),
        # nested arrays (explicit nested start)
        st.lists(child, min_size=1, max_size=4).map(lambda elems: "[" + ", ".join(elems) + "]"),
        # inline tables
        st.lists(st.tuples(st.one_of(simple_key, quoted_key_basic), child), min_size=0, max_size=6).map(
            lambda pairs: "{" + (", ".join(f"{k} = {v}" for k, v in pairs)) + ("," if (pairs and st.booleans().example()) else "") + "}"
        )
    )

# Build the recursive value strategy
# We cap max_leaves to a moderate number but allow deep nesting by intentionally constructing deep arrays sometimes via a special deep-nest generator.
value_recursive = st.recursive(value_base, _extend_with_collections, max_leaves=50)

# Special deep nesting strategy: produce very deep arrays up to about 2048 levels (but keep overall size reasonable by varying)
@st.composite
def deep_nested_array(draw):
    # choose depth with bias: occasionally produce very deep
    depth_choice = draw(st.one_of(st.integers(min_value=1, max_value=6), st.integers(min_value=50, max_value=300), st.integers(min_value=1500, max_value=2048)))
    # inner base value
    inner = draw(st.one_of(string_value, int_value, float_value, bool_value, date_time_value))
    s = inner
    for i in range(depth_choice):
        # nest into an array with the current s as single element
        s = "[" + s + "]"
        # occasionally add a trailing comma
        if draw(st.booleans()):
            s = s[:-1] + "," + "]"
    return s

# Compose overall value strategy including deep nests sometimes and malformed near-valid forms
value_final = st.one_of(
    value_recursive,
    deep_nested_array(),
    # stray token or malformed additions
    st.builds(lambda a, b: a + " " + b, value_recursive, st.sampled_from(["STRAY", "]", "}", "==", "???"])),
    # a value with a stray newline after '=' (which is invalid if used as value on next line)
    st.tuples(st.just("\n"), value_recursive).map(lambda t: t[0] + t[1])
)

# Key/value lines
@st.composite
def key_value_line(draw):
    # sometimes produce malformed lines: missing equals, doubled equals, stray tokens
    k = draw(key_for_kv)
    v = draw(value_final)
    choice = draw(st.integers(min_value=0, max_value=9))
    if choice == 0:
        # missing equals (malformed)
        line = f"{k} {v}"
    elif choice == 1:
        # doubled equals
        line = f"{k} == {v}"
    elif choice == 2:
        # spaces and tabs and comment after
        c = draw(comment)
        line = f"{k}\t=\t{v} {c}"
    elif choice == 3:
        # put value on next line (invalid: value on following line)
        nl_w = draw(nl)
        line = f"{k} ={nl_w}{v}"
    else:
        # normal
        line = f"{k} = {v}"
    return line

# Table headers: standard_table [key], array_table [[key]]
@st.composite
def table_line(draw):
    use_array = draw(st.booleans())
    k = draw(dotted_key)
    if use_array:
        return "[[" + k + "]]"
    else:
        return "[" + k + "]"

# Expression: key_value, table, or comment-only
expression = st.one_of(key_value_line(), table_line(), comment.map(lambda c: c if c else ""))

# Document: sequence of expressions separated by newlines; include empty document possibility and comment-only
@st.composite
def document(draw):
    # number of expressions
    n = draw(st.integers(min_value=0, max_value=12))
    parts = []
    for i in range(n):
        expr = draw(expression)
        # optionally prepend indentation (tabs/spaces)
        if draw(st.booleans()):
            indent = draw(maybe_ws)
            expr = indent + expr
        parts.append(expr)
        # optionally append a comment to kv/table lines
        if draw(st.booleans()):
            c = draw(comment)
            if c:
                parts[-1] = parts[-1] + " " + c
        # append newline except sometimes omit at end
        if i != n - 1 or draw(st.booleans()):
            parts.append(draw(nl))
    # maybe add a stray token or blank line at end
    if draw(st.booleans()):
        if draw(st.booleans()):
            parts.append(draw(comment))
        else:
            parts.append(draw(nl))
    doc = "".join(parts)
    # occasionally create duplicate keys/tables by repeating a previous key line to exercise rejection
    if draw(st.booleans()) and n >= 1:
        # pick a random simple key_value to duplicate
        kv = draw(key_value_line())
        doc += draw(nl) + kv
    return doc

# Top-level strategy
strategy = document()
```