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

    # Additional targeted malformed-value cases to widen coverage
    malformed_value = st.one_of(
        _number_malformed(),
        st.just(""),
        st.just(" "),
        st.just("\t"),
        st.just("\n"),
        st.just("+1"),
        st.just(".5"),
        st.just("1."),
        st.just("01"),
        st.just("1e"),
        st.just("--1"),
        st.just("1..2"),
        st.just('"'),
        st.just('"\\'),
        st.just('"\\u'),
        st.just('"\\u12'),
        st.just('"\\u123"'),
        st.just('"\\uD800"'),
        st.just('"\\uDFFF"'),
        st.just('"\\uDC00"'),
        st.just('"\\u0000"'),
        st.just('"\\x41"'),
        st.just('"\\q"'),
        st.just("'single'"),
        st.just("tru"),
        st.just("fals"),
        st.just("nul"),
        st.just("True"),
        st.just("NULL"),
        st.just("NaN"),
        st.just("Infinity"),
        st.just("-Infinity"),
        st.just("undefined"),
    )

    # IMPROVEMENT: broaden the malformed-value space by generating random
    # mutations of valid values (truncation, byte swaps, injected delimiters),
    # which exercises parser error paths that fixed literals miss.
    def _mutate(s):
        if not s:
            return s
        op = hash(s) % 4
        if op == 0:
            return s[: max(1, len(s) // 2)]
        if op == 1:
            return s[:-1] if len(s) > 1 else s
        if op == 2:
            return s + st.sampled_from([",", "]", "}", ":", '"', "\\"]).example()
        return s.replace(",", ",,", 1)

    mutated_value = st.one_of(
        _string(), _number_wellformed(), st.just("[]"), st.just("{}"),
        st.just("true"), st.just("null"),
    ).map(lambda s: s.replace(",", ",,", 1) if "," in s else s[: max(1, len(s) // 2)])

    return st.one_of(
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
        # targeted malformed values integrated into containers
        st.builds(lambda v: "[" + v + "]", malformed_value),
        st.builds(lambda v: '{"k":' + v + "}", malformed_value),
        st.builds(lambda v: "[" + v + "," + v + "]", malformed_value),
        st.builds(lambda v: '{"a":' + v + ',"b":' + v + "}", malformed_value),
        # random mutations of valid values (new)
        st.builds(lambda v: "[" + v + "]", mutated_value),
        st.builds(lambda v: '{"k":' + v + "}", mutated_value),
        # whitespace-heavy valid structures
        st.builds(
            lambda a, b, c, d, e: a + b + c + d + e,
            st.just("["),
            _ws(),
            _number_wellformed(),
            _ws(),
            st.just("]"),
        ),
        st.builds(
            lambda a, b, c, d, e, f, g: a + b + c + d + e + f + g,
            st.just("{"),
            _ws(),
            _key(),
            _ws(),
            st.just(":"),
            _ws(),
            _number_wellformed(),
        ).map(lambda s: s + "}"),
    )

strategy = _build()
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **improve_strategy** — make it a better fuzzer for this grammar, using the run feedback above where it is given.
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.