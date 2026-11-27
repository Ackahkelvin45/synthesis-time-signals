Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json

# ---------- leaf pieces ----------

_hex = "0123456789abcdefABCDEF"

def _u_escape():
    # \uXXXX with arbitrary hex, including surrogate ranges
    return st.builds(
        lambda a, b, c, d: "\\u" + a + b + c + d,
        st.sampled_from(_hex), st.sampled_from(_hex),
        st.sampled_from(_hex), st.sampled_from(_hex),
    )

def _simple_escape():
    return st.sampled_from(['\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"])

def _safe_char():
    # SAFECODEPOINT: anything except " \ and 0x00-0x1F. We avoid raw NUL.
    # Build from printable + a few high codepoints; exclude NUL explicitly.
    return st.characters(
        blacklist_categories=("Cs",),  # avoid lone surrogates in python str
        blacklist_characters='"\x00',
    ).filter(lambda c: ord(c) > 0x1F or c in "")

def _string_body():
    return st.lists(
        st.one_of(_safe_char(), _simple_escape(), _u_escape()),
        max_size=8,
    ).map(lambda parts: "".join(parts))

def _string():
    return _string_body().map(lambda body: '"' + body + '"')

# ---------- numbers ----------

def _int_part():
    return st.one_of(
        st.just("0"),
        st.integers(min_value=1, max_value=10**18).map(str),
        st.integers(min_value=1, max_value=9).map(str),
    )

def _frac_part():
    return st.integers(min_value=0, max_value=10**9).map(lambda n: "." + str(n))

def _exp_part():
    return st.builds(
        lambda e, sign, digits: e + sign + digits,
        st.sampled_from(["e", "E"]),
        st.sampled_from(["", "+", "-"]),
        st.integers(min_value=0, max_value=10**6).map(str),
    )

def _number_wellformed():
    return st.builds(
        lambda sign, ip, frac, exp: sign + ip + frac + exp,
        st.sampled_from(["", "-"]),
        _int_part(),
        st.one_of(st.just(""), _frac_part()),
        st.one_of(st.just(""), _exp_part()),
    )

def _number_extreme():
    return st.one_of(
        st.just("1e309"),
        st.just("-1e309"),
        st.just("1e308"),
        st.just("1e-400"),
        st.just("1.7976931348623157e308"),
        st.just("1.7976931348623159e308"),
        st.builds(lambda d: "1e" + d, st.integers(min_value=300, max_value=400).map(str)),
        st.builds(lambda d: "-1e" + d, st.integers(min_value=300, max_value=400).map(str)),
        st.builds(lambda d: "1e-" + d, st.integers(min_value=300, max_value=400).map(str)),
    )

def _number_malformed():
    return st.one_of(
        st.just("-"),
        st.just("+"),
        st.just("+1"),
        st.just(".5"),
        st.just("-.5"),
        st.just("1."),
        st.just("01"),
        st.just("-01"),
        st.just("00"),
        st.just("1e"),
        st.just("1e+"),
        st.just("1.e5"),
        st.just("--1"),
        st.just("1..2"),
    )

def _number():
    return st.one_of(_number_wellformed(), _number_extreme())

# ---------- recursive structure ----------

def _key():
    return _string()

def _ws():
    return st.sampled_from(["", " ", "\t", "\n", "\r", "  ", "\n\t"])

def _value(draw_value):
    return st.one_of(
        _string(),
        _number(),
        st.just("true"),
        st.just("false"),
        st.just("null"),
        draw_value,
    )

def _make_containers(value_strategy):
    # object: pairs joined by commas, with optional whitespace
    pair = st.tuples(
        _key(),
        st.just(":"),
        value_strategy,
    ).map(lambda t: t[0] + t[1] + t[2])

    def obj_from_pairs(pairs):
        return "{" + ",".join(pairs) + "}"

    obj = st.lists(pair, max_size=4).map(obj_from_pairs)

    # arrays
    def arr_from_vals(vals):
        return "[" + ",".join(vals) + "]"

    arr = st.lists(value_strategy, max_size=4).map(arr_from_vals)

    return st.one_of(obj, arr)

def _deep_nesting():
    # Concentrate near the cap of 2048.
    def build(depth, opener, closer, inner):
        return opener * depth + inner + closer * depth

    depth = st.one_of(
        st.integers(min_value=2040, max_value=2048),
        st.integers(min_value=2049, max_value=2060),
        st.integers(min_value=1000, max_value=2047),
        st.integers(min_value=1, max_value=20),
    )
    return st.builds(
        lambda d, kind: build(d, kind[0], kind[1], kind[2]),
        depth,
        st.sampled_from([
            ("[", "]", "0"),
            ("[", "]", '"x"'),
            ("[", "]", "null"),
            ('{"a":', "}", "0"),
            ('{"a":', "}", "[]"),
        ]),
    )

# ---------- malformed wrappers ----------

def _malformed(value_strategy):
    return st.one_of(
        # double commas
        st.tuples(st.just("[1,,"), st.just("2]")).map(lambda t: t[0] + t[1]),
        st.tuples(st.just('{"a":1,,'), st.just('"b":2}')).map(lambda t: t[0] + t[1]),
        # missing colon
        st.tuples(st.just('{"a"'), value_strategy).map(lambda t: t[0] + t[1] + "}"),
        # trailing comma
        st.just("[1,2,]"),
        st.just('{"a":1,}'),
        st.just("[,]"),
        st.just("{,}"),
        # unterminated string
        st.just('"abc'),
        st.just('["abc'),
        st.just('{"k":"abc'),
        # unterminated containers
        st.just("["),
        st.just("{"),
        st.just("[1,2"),
        st.just('{"a":1'),
        # leading comma
        st.just("[,1]"),
        st.just('{,"a":1}'),
        # stray tokens
        st.just("tru"),
        st.just("nul"),
        st.just("fals"),
        st.just("True"),
        st.just("NULL"),
    )

def _duplicate_keys():
    return st.one_of(
        st.just('{"k":0,"k":1}'),
        st.just('{"a":1,"a":2,"a":3}'),
        st.just('{"x":{"y":1},"x":{"y":2}}'),
        st.builds(
            lambda v1, v2: '{"dup":' + v1 + ',"dup":' + v2 + '}',
            _value(st.just("0")),
            _value(st.just("1")),
        ),
    )

def _trailing_garbage():
    return st.builds(
        lambda v, g: v + g,
        st.one_of(_string(), _number_wellformed(), st.just("[]"), st.just("{}"),
                  st.just("true"), st.just("null")),
        st.sampled_from(["abc", " garbage", "xyz", " 1 2", "\n[]", "/*x*/", "//y"]),
    )

# ---------- assemble ----------

def _build():
    # recursive value: leaves + containers
    value = st.recursive(
        st.one_of(_string(), _number(), st.just("true"), st.just("false"), st.just("null")),
        _make_containers,
        max_leaves=8,
    )

    return st.one_of(
        # Boost acceptance mass on the under-covered `true` literal by
        # emitting bare `true` (and simple containers holding it) more often.
        st.just("true"),
        st.just("[true]"),
        st.just('{"t":true}'),
        st.just("[true,false,null]"),
        value,
        _deep_nesting(),
        _malformed(value),
        _duplicate_keys(),
        _trailing_garbage(),
        st.just("{}"),
        st.just("[]"),
        st.just(""),
        st.just(" "),
        st.just("\n"),
    )

strategy = _build()
```

Here is the summary of its last run against the parser (no coverage data is available):
{
  "outcomes": {
    "valid": 126,
    "reject": 224
  },
  "acceptance_rate": 0.36,
  "max_nesting_depth": 2060,
  "productions_accepted": [
    "NUMBER",
    "STRING",
    "arr",
    "false",
    "json",
    "null",
    "obj",
    "pair",
    "true",
    "value"
  ],
  "productions_gap": [],
  "cap_distance_mass": 0.04,
  "novelty": 37,
  "divergences": 82,
  "divergence_examples": [
    "b'{\"a\":1,\"a\":2,\"a\":3}'",
    "b'{\"dup\":\"\",\"dup\":\"\"}'",
    "b'{\"k\":0,\"k\":1}'"
  ],
  "unique_crash_signatures": [],
  "reject_reasons_sample": []
}

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.