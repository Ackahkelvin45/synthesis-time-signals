```python
from hypothesis import strategies as st
import json

# ---------- primitives ----------

_hex = st.sampled_from("0123456789abcdefABCDEF")
_hex4 = st.tuples(_hex, _hex, _hex, _hex).map(lambda t: "".join(t))

# escape sequences valid in JSON strings
_esc_simple = st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])
_esc_unicode = _hex4.map(lambda h: "\\u" + h)
_esc_unicode_interesting = st.sampled_from([
    "\\u0000", "\\u0001", "\\u001f", "\\u007f",
    "\\ud800", "\\udfff", "\\ud800\\udc00", "\\udbff\\udfff",
    "\\uD834\\uDD1E", "\\uFFFF", "\\uFFFE", "\\u00e9",
    "\\ud800\\ud800", "\\udc00\\ud800", "\\udc00", "\\udbff",
    "\\u0000\\u0000", "\\uD83D\\uDE00",
])
_esc = st.one_of(_esc_simple, _esc_unicode, _esc_unicode_interesting)

# safe code points: anything except " \ and control chars 0x00-0x1F
_safecp = st.characters(
    blacklist_categories=("Cs",),
    blacklist_characters='"\\\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f'
                        '\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f',
)

_string_piece = st.one_of(_esc, _safecp)
_string_body = st.lists(_string_piece, max_size=8).map("".join)

def _q(s):
    return '"' + s + '"'

_string = _string_body.map(_q)

# ---------- numbers ----------

_digit = st.integers(min_value=0, max_value=9).map(str)
_nonzero = st.integers(min_value=1, max_value=9).map(str)

def _int_str():
    return st.one_of(
        st.just("0"),
        st.tuples(_nonzero, st.lists(_digit, max_size=8).map("".join)).map(lambda t: t[0] + t[1]),
    )

def _frac_str():
    return st.tuples(st.just("."), st.lists(_digit, min_size=1, max_size=8).map("".join)).map(
        lambda t: t[0] + t[1]
    )

def _exp_str():
    return st.tuples(
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.lists(_digit, min_size=1, max_size=4).map("".join),
    ).map(lambda t: t[0] + t[1] + t[2])

_number_normal = st.tuples(
    st.sampled_from(["", "-"]),
    _int_str(),
    st.one_of(st.none(), _frac_str()),
    st.one_of(st.none(), _exp_str()),
).map(lambda t: t[0] + t[1] + (t[2] or "") + (t[3] or ""))

# extreme magnitudes / exponents (overflow -> rejected, but interesting)
_number_extreme = st.sampled_from([
    "1e309", "-1e309", "1e308", "1e-309", "1e-400", "1E+999", "1e0000000000000000001",
    "9" * 400, "-" + "9" * 400, "0." + "0" * 400 + "1",
    "1.7976931348623157e308", "1.7976931348623159e308",
    "2.2250738585072014e-308", "5e-324", "1e-324",
    "1234567890123456789012345678901234567890",
    "-0", "-0.0", "0e0", "0E-0", "1e01", "1E+01",
])

# near-valid / lenient numbers (leading +, .5, 1., lone -, etc.)
_number_malformed = st.sampled_from([
    "-", "+", "+1", ".5", "-.5", "1.", "01", "00", "-01", "+.5",
    "-", "-.", "1e", "1e+", "1e-", "1..2", "1.2.3", "--1", "1e1e1",
    ".", "+.", "1e309abc", "0x10", "NaN", "Infinity", "-Infinity",
])

_number = st.one_of(
    _number_normal, _number_extreme, _number_malformed,
    st.one_of(_number_normal, _number_extreme),
)

# ---------- whitespace ----------

_ws = st.sampled_from(["", "", "", " ", "\t", "\n", "\r", " \n\t ", "\r\n"])

# ---------- recursive value ----------

_leaf = st.one_of(
    _string,
    _number,
    st.just("true"),
    st.just("false"),
    st.just("null"),
)

def _obj_from_pairs(pairs):
    return "{" + ",".join(pairs) + "}"

def _arr_from_vals(vals):
    return "[" + ",".join(vals) + "]"

def _pair(value_str):
    # pair: STRING ':' value
    key = _string
    return st.tuples(key, _ws, st.just(":"), _ws, st.just(value_str)).map(
        lambda t: t[0] + t[1] + t[2] + t[3] + t[4]
    )

# Build the recursive strategy using st.recursive over strings.
# We use a composite to keep recursion structured.

@st.composite
def _value(draw, depth):
    # depth here is "budget"; leaf or recurse
    if depth <= 0:
        return draw(_leaf)
    choice = draw(st.integers(min_value=0, max_value=3))
    if choice == 0:
        return draw(_leaf)
    elif choice == 1:
        # array
        n = draw(st.integers(min_value=0, max_value=4))
        vals = [draw(_value(depth - 1)) for _ in range(n)]
        return _arr_from_vals(vals)
    elif choice == 2:
        # object
        n = draw(st.integers(min_value=0, max_value=4))
        pairs = []
        for _ in range(n):
            k = draw(_string)
            v = draw(_value(depth - 1))
            pairs.append(k + draw(_ws) + ":" + draw(_ws) + v)
        return _obj_from_pairs(pairs)
    else:
        # duplicate-key object (expect rejection) or empty
        if draw(st.booleans()):
            return "{}"
        k = draw(_string)
        v1 = draw(_value(depth - 1))
        v2 = draw(_value(depth - 1))
        return "{" + k + ":" + v1 + "," + k + ":" + v2 + "}"

_value_strategy = _value(3)

# ---------- deep nesting near the 2048 cap ----------

def _deep(depth, opener, closer, inner):
    # build nested arrays/objects to a given depth
    return opener * depth + inner + closer * depth

_deep_depth = st.one_of(
    st.integers(min_value=1, max_value=16),
    st.integers(min_value=2000, max_value=2050),
    st.integers(min_value=2048, max_value=2048),
    st.integers(min_value=2049, max_value=2100),
    st.sampled_from([2047, 2048, 2049, 2050, 4096]),
)

_deep_input = st.tuples(
    _deep_depth,
    st.sampled_from([
        ("[", "]", "0"),
        ("[", "]", '""'),
        ("{", "}", '"k":0'),
        ("[", "]", "[]"),
        ("{", "}", "{}"),
    ]),
).map(lambda t: _deep(t[0], t[1][0], t[1][1], t[1][2]))

# ---------- near-valid malformed ----------

_malformed = st.sampled_from([
    # double commas / trailing commas
    "[,]", "[1,,2]", "[1,]", "[,1]", "[1,2,]", '{"a":1,}', '{"a":1,,}',
    '{,}', '{"a":1,"b":2,}',
    # missing colons
    '{"a" 1}', '{"a"}', '{"a":}', '{"a"::1}', '{:1}', '{"a":1 "b":2}',
    # unterminated strings
    '"abc', '{"a": "b', '["x', '"', '{"a":"b}',
    # leading + / .5 / 01
    "+1", ".5", "01", "-.5", "1.", "+.5", "-", "-.",
    # brackets mismatched
    "[}", "{]", "[[[]]", "{{}}", "[1,2", '{"a":1', "]",
    # trailing content (accepted by parser)
    "1abc", "1 garbage", "[]xyz", "trueXYZ", "null!", '{}extra',
    # stray colons/commas
    ":", ",", "::", ",,", "[] ,", "{} :",
    # nested malformed
    '[{"a":}]', '{"a":[1,]}', '[{},{]',
    # whitespace weirdness
    "  [ 1 , 2 ]  ", "\n{\n}\n", "\t[]\t",
    # empty / whitespace-only
    "", " ", "\n\t\r", "   ",
])

# ---------- top-level assembly ----------

_top = st.one_of(
    _value_strategy,
    _deep_input,
    _malformed,
    # empty containers
    st.just("{}"),
    st.just("[]"),
    st.just(" {} "),
    st.just(" [] "),
    # trailing content after a complete value (accepted)
    st.tuples(_value_strategy, st.sampled_from(["x", " garbage", "}]", "\nnull"])).map(
        lambda t: t[0] + t[1]
    ),
    # leading whitespace
    st.tuples(_ws, _value_strategy, _ws).map(lambda t: t[0] + t[1] + t[2]),
)

# ---------- boundary / edge-case inputs (grammar-aware fuzz seeds) ----------

_boundary = st.sampled_from([
    # exact depth boundaries for recursion cap
    "[" * 2047 + "0" + "]" * 2047,
    "[" * 2048 + "0" + "]" * 2048,
    "[" * 2049 + "0" + "]" * 2049,
    "{" + '"k":' * 2047 + "0" + "}" * 2047,
    "{" + '"k":' * 2048 + "0" + "}" * 2048,
    # long strings near buffer boundaries
    '"' + "a" * 4095 + '"',
    '"' + "a" * 4096 + '"',
    '"' + "a" * 4097 + '"',
    '"' + "a" * 65535 + '"',
    '"' + "a" * 65536 + '"',
    # many array elements
    "[" + ",".join(["0"] * 1000) + "]",
    "[" + ",".join(["0"] * 10000) + "]",
    # many object members
    "{" + ",".join('"k%d":0' % i for i in range(1000)) + "}",
    # long keys
    '{"' + "k" * 4096 + '":0}',
    # unicode escape edge cases
    '"\\u0000"', '"\\ud800"', '"\\udfff"', '"\\ud800\\udc00"',
    '"\\ud800\\ud800"', '"\\udc00\\ud800"', '"\\udbff\\udfff"',
    # number boundary cases
    "1e308", "1e309", "-1e309", "1.7976931348623157e308",
    "5e-324", "1e-324", "0.0", "-0.0", "0e0",
    # empty / whitespace
    "", " ", "\n", "\r\n", "\t",
    # BOM prefix (often mishandled)
    "\ufeff{}", "\ufeff[]", "\ufeff1",
    # NUL bytes
    "{\x00}", "[\x00]", "\x00",
    # top-level scalars
    "true", "false", "null", "0", '""', "[]", "{}",
    # trailing garbage after valid value
    "{}garbage", "[]garbage", "1garbage", "nullgarbage",
])

# ---------- structural grammar-aware generation (improve_strategy) ----------

# Build arbitrary nested JSON via st.recursive, mixing valid structure with
# occasional malformations at each level (missing comma, extra comma, etc.).
# This exercises the parser's state machine on partially-valid input far more
# than the flat _malformed sampler can.

_ws_opt = st.one_of(st.just(""), _ws)

@st.composite
def _json_node(draw, depth):
    if depth <= 0:
        return draw(_leaf)
    kind = draw(st.integers(min_value=0, max_value=6))
    if kind <= 1:
        return draw(_leaf)
    elif kind == 2:
        # array with possible comma anomalies
        n = draw(st.integers(min_value=0, max_value=5))
        parts = [draw(_json_node(depth - 1)) for _ in range(n)]
        sep = draw(st.sampled_from([",", ",", ",", ", ", " ,", ",,", " ,,", " , "]))
        body = sep.join(parts)
        if draw(st.booleans()):
            body = body + draw(st.sampled_from([",", " ,", ",,", " ,,"]))
        return "[" + draw(_ws_opt) + body + draw(_ws_opt) + "]"
    elif kind == 3:
        # object with possible colon/comma anomalies
        n = draw(st.integers(min_value=0, max_value=5))
        pairs = []
        for _ in range(n):
            k = draw(_string)
            colon = draw(st.sampled_from([":", ":", ":", " :", ": ", " : ", "::", ""]))
            v = draw(_json_node(depth - 1))
            pairs.append(k + draw(_ws_opt) + colon + draw(_ws_opt) + v)
        sep = draw(st.sampled_from([",", ",", ", ", " ,", ",,", " ,,", ""]))
        body = sep.join(pairs)
        if draw(st.booleans()):
            body = body + draw(st.sampled_from([",", " ,", ",,"]))
        return "{" + draw(_ws_opt) + body + draw(_ws_opt) + "}"
    elif kind == 4:
        # array with wrong closer or truncation
        n = draw(st.integers(min_value=0, max_value=4))
        parts = [draw(_json_node(depth - 1)) for _ in range(n)]
        body = ",".join(parts)
        closer = draw(st.sampled_from(["]", "]", "]", "}", ""]))
        return "[" + body + closer
    elif kind == 5:
        # object with wrong closer or truncation
        n = draw(st.integers(min_value=0, max_value=4))
        pairs = []
        for _ in range(n):
            k = draw(_string)
            v = draw(_json_node(depth - 1))
            pairs.append(k + ":" + v)
        body = ",".join(pairs)
        closer = draw(st.sampled_from(["}", "}", "}", "]", ""]))
        return "{" + body + closer
    else:
        # duplicate-key object (parser may or may not reject)
        k = draw(_string)
        v1 = draw(_json_node(depth - 1))
        v2 = draw(_json_node(depth - 1))
        return "{" + k + ":" + v1 + "," + k + ":" + v2 + "}"

_json_node_strategy = _json_node(4)

# Wrap with leading/trailing garbage sometimes to hit the trailing-content path.
_json_wrapped = st.tuples(
    _ws_opt,
    _json_node_strategy,
    st.one_of(st.just(""), st.just("x"), st.just(" garbage"), st.just("}"), st.just("]"), _ws_opt),
).map(lambda t: t[0] + t[1] + t[2])

# ---------- mutation-based fuzzing (improve_strategy) ----------

# Take a valid generated value and apply a small, targeted mutation. This
# produces inputs that are "almost valid" — the most productive class of
# input for a state-machine parser — by perturbing a single syntactic token
# (comma, colon, bracket, quote, digit) at one position.

_MUT_CHARS = list(',:[]{}"\\0123456789.-+eEtrufalsn \t\n\r')

@st.composite
def _mutate(draw):
    base = draw(_value_strategy)
    if not base:
        return base
    n_mut = draw(st.integers(min_value=1, max_value=3))
    s = base
    for _ in range(n_mut):
        if not s:
            break
        op = draw(st.integers(min_value=0, max_value=3))
        i = draw(st.integers(min_value=0, max_value=len(s)))
        if op == 0:
            # insert a token char
            c = draw(st.sampled_from(_MUT_CHARS))
            s = s[:i] + c + s[i:]
        elif op == 1 and i < len(s):
            # delete a char
            s = s[:i] + s[i + 1:]
        elif op == 2 and i < len(s):
            # replace a char
            c = draw(st.sampled_from(_MUT_CHARS))
            s = s[:i] + c + s[i + 1:]
        else:
            # duplicate a small slice
            j = min(len(s), i + draw(st.integers(min_value=1, max_value=4)))
            s = s[:i] + s[i:j] + s[i:]
    return s

# Generate a valid value, then splice it into a container context with a
# broken separator — hits comma/colon state transitions.
@st.composite
def _splice(draw):
    v = draw(_value_strategy)
    k = draw(_string)
    ctx = draw(st.integers(min_value=0, max_value=3))
    if ctx == 0:
        return "[" + v + draw(st.sampled_from([",", ",,", " ,", "", "}]"])) + "]"
    elif ctx == 1:
        return "{" + k + draw(st.sampled_from([":", "::", " :", ""])) + v + "}"
    elif ctx == 2:
        return "{" + k + ":" + v + draw(st.sampled_from([",", ",,", " ,", ""])) + k + ":" + v + "}"
    else:
        return "[" + v + draw(st.sampled_from(["]", "}", ""])) 

_mutation = st.one_of(_mutate(), _splice())

# ---------- token-soup generation (improve_strategy) ----------

# Random sequences of JSON-significant tokens, concatenated. This directly
# stresses the lexer/state machine with dense, adversarial token streams
# (e.g. `[,:{}"1e]`, `::,,[]`) that structured generation rarely produces,
# and is very cheap to shrink.

_json_tokens = st.sampled_from([
    "[", "]", "{", "}", ",", ":", " ", "\t", "\n", "\r",
    '"', '\\', '""', "true", "false", "null", "0", "1", "-1",
    "1.5", "1e5", "-", "+", ".", "e", "E", "\\u", "\\n", "\\\"",
    "a", "k", "x", "\x00", "\ufeff",
])

_token_soup = st.lists(_json_tokens, min_size=1, max_size=12).map("".join)

# Token soup wrapped around a valid value: prefix/suffix token noise.
_soup_wrapped = st.tuples(
    st.lists(_json_tokens, min_size=0, max_size=4).map("".join),
    _value_strategy,
    st.lists(_json_tokens, min_size=0, max_size=4).map("".join),
).map(lambda t: t[0] + t[1] + t[2])

strategy = st.one_of(_top, _boundary, _json_wrapped, _mutation, _token_soup, _soup_wrapped)
```