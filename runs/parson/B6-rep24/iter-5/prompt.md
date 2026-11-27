Here is the current Hypothesis strategy:

```python
from hypothesis import strategies as st
import json


# ---------- primitives ----------

def _safe_char():
    # SAFECODEPOINT: any char except " \ and U+0000..U+001F.
    # We must NEVER emit a raw NUL, so exclude 0x00 explicitly.
    return st.one_of(
        st.characters(
            codec=None,
            min_codepoint=0x20,
            max_codepoint=0x10FFFF,
            blacklist_categories=("Cs",),  # surrogates can't be encoded
            blacklist_characters='"\\\x00',
        ),
        st.sampled_from(["\x01", "\x07", "\x0b", "\x1f", "\t", "\n", "\r"]),
    )


_escapes = [
    '\\"', "\\\\", "\\/", "\\b", "\\f", "\\n", "\\r", "\\t",
]


def _unicode_escape():
    # \uXXXX including surrogates and NUL escape
    specials = ["\\u0000", "\\uD800", "\\uDBFF", "\\uDC00", "\\uDFFF",
                "\\uFFFF", "\\u00e9", "\\u4e2d", "\\uZZZZ", "\\u12", "\\u"]
    hex4 = st.text(alphabet="0123456789abcdefABCDEF", min_size=4, max_size=4)
    return st.one_of(
        st.sampled_from(specials),
        st.builds(lambda h: "\\u" + h, hex4),
    )


def _string_body():
    return st.one_of(
        _safe_char(),
        st.sampled_from(_escapes),
        _unicode_escape(),
    )


def _valid_string():
    body = st.lists(_string_body(), max_size=8).map("".join)
    return st.builds(lambda b: '"' + b + '"', body)


# ---------- numbers ----------

def _digits(min_size=1, max_size=6):
    return st.text(alphabet="0123456789", min_size=min_size, max_size=max_size)


def _valid_number():
    int_part = st.one_of(
        st.just("0"),
        st.builds(lambda d: d[0] + d[1],
                  st.tuples(
                      st.sampled_from("123456789"),
                      st.text(alphabet="0123456789", max_size=5),
                  )),
    )
    frac = st.one_of(
        st.just(""),
        st.builds(lambda d: "." + d, _digits()),
    )
    exp = st.one_of(
        st.just(""),
        st.builds(
            lambda sign, d: "e" + sign + d,
            st.sampled_from(["", "+", "-"]),
            _digits(),
        ),
        st.sampled_from(["e309", "E309", "e308", "e-309", "e999999",
                         "e+999999", "e-999999", "e308", "e307",
                         "e-324", "e-325", "e0", "E0"]),
    )
    neg = st.sampled_from(["", "-"])
    return st.builds(
        lambda n, i, f, e: n + i + f + e,
        neg, int_part, frac, exp,
    )


# ---------- malformed fragments ----------

def _malformed_number():
    return st.sampled_from([
        "-", "-.", "+1", "+", ".5", "1.", "01", "00", "-01", "1e",
        "1e+", "1e-", "1..2", "1.2.3", "--1", "1e309", "-1e309",
        "1e999999999", "0x10", "Infinity", "NaN", "-Infinity",
    ])


def _malformed_string_frag():
    return st.sampled_from([
        '"', '""', '"abc', '"a\\"', '"\\', '"\\u12"', '"\\x41"',
        '"\\uD800"', '"\\uZZZZ"', '"unterminated', '"a\x01b"',
    ])


# ---------- recursive JSON ----------

def _value(depth_strat):
    return st.one_of(
        _valid_string(),
        _valid_number(),
        st.sampled_from(["true", "false", "null"]),
        depth_strat,
        _malformed_number(),
        _malformed_string_frag(),
    )


def _pair(value_strat):
    key = st.one_of(_valid_string(), _malformed_string_frag())
    return st.builds(
        lambda k, v: k + ":" + v,
        key, value_strat,
    )


def _obj(value_strat):
    pairs = st.lists(_pair(value_strat), max_size=4)
    body = pairs.map(lambda ps: ",".join(ps))
    malformed = st.builds(
        lambda a, b: a + b,
        st.one_of(
            st.just("{"),
            st.just('{"k":0,"k":1'),
            st.just('{"a":1,,"b":2'),
            st.just('{"a" 1}'),
            st.just('{"a":}'),
        ),
        st.just("}"),
    )
    return st.one_of(
        st.just("{}"),
        st.builds(lambda b: "{" + b + "}", body),
        malformed,
    )


def _arr(value_strat):
    items = st.lists(value_strat, max_size=4)
    body = items.map(lambda xs: ",".join(xs))
    malformed = st.builds(
        lambda a, b: a + b,
        st.one_of(
            st.just("["),
            st.just("[1,,2"),
            st.just("[,1]"),
            st.just("[1,]"),
            st.just("["),
        ),
        st.just("]"),
    )
    return st.one_of(
        st.just("[]"),
        st.builds(lambda b: "[" + b + "]", body),
        malformed,
    )


def _json_value():
    return st.recursive(
        _value(st.nothing()),
        lambda children: st.one_of(
            _obj(children),
            _arr(children),
        ),
        max_leaves=40,
    )


# ---------- deep nesting near the 2048 cap ----------

def _deep_nesting():
    depth = st.one_of(
        st.integers(min_value=0, max_value=8),
        st.integers(min_value=1000, max_value=2050),
        st.integers(min_value=2040, max_value=2060),
        st.integers(min_value=2048, max_value=2048),
        st.integers(min_value=2049, max_value=2052),
    )
    inner = st.one_of(
        st.just("0"),
        st.just('"x"'),
        st.just("null"),
        st.just("true"),
        st.just(""),
    )
    open_c = st.sampled_from(["[", "{"])
    close_c = st.sampled_from(["]", "}"])
    return st.builds(
        lambda d, i, o, c: (o * d) + i + (c * d),
        depth, inner, open_c, close_c,
    )


# ---------- trailing content (accepted by parser) ----------

def _with_trailing():
    value = _json_value()
    trailer = st.sampled_from([
        "", "abc", " garbage", "xyz", "123", "[]", "{}", "null",
        " /* c */", " // c\n", "\x01", " trailing",
    ])
    return st.builds(lambda v, t: v + t, value, trailer)


# ---------- top-level ----------

def _ws():
    return st.text(alphabet=" \t\n\r", max_size=3)


def _root():
    core = st.one_of(
        _json_value(),
        _deep_nesting(),
        _with_trailing(),
        _valid_string(),
        _valid_number(),
        _malformed_number(),
        _malformed_string_frag(),
        st.sampled_from(["true", "false", "null", "", "-", "{}", "[]"]),
    )
    return st.builds(
        lambda a, b, c: a + b + c,
        _ws(), core, _ws(),
    )


# ---------- improved fuzzer: structural mutation layer ----------

def _mutate(s):
    # Apply a random byte/char-level mutation to a valid-ish JSON document.
    # Mutations target typical parser bugs: truncation, bracket imbalance,
    # separator confusion, and injected control/escape sequences.
    ops = st.sampled_from([
        "truncate", "drop_bracket", "dup_comma", "swap_quote",
        "inject_ctrl", "inject_escape", "inject_unicode", "append_garbage",
        "dup_key", "strip_colon", "flip_case", "wrap_extra",
    ])

    def apply(op):
        if not s:
            return op[:1] if op else s
        n = len(s)
        if op == "truncate":
            k = max(1, n // 2)
            return s[:k]
        if op == "drop_bracket":
            # remove a random bracket/brace if present
            for i in range(n - 1, -1, -1):
                if s[i] in "[]{}":
                    return s[:i] + s[i + 1:]
            return s + "]"
        if op == "dup_comma":
            i = s.find(",")
            if i < 0:
                return s
            return s[: i + 1] + "," + s[i + 1:]
        if op == "swap_quote":
            i = s.find('"')
            if i < 0:
                return s + '"'
            return s[:i] + "'" + s[i + 1:]
        if op == "inject_ctrl":
            return s[: n // 2] + "\x01" + s[n // 2:]
        if op == "inject_escape":
            return s + "\\"
        if op == "inject_unicode":
            return s + "\\uD800"
        if op == "append_garbage":
            return s + " \x00garbage".replace("\x00", "")
        if op == "dup_key":
            return s.replace('"', '"k":0,"', 1) if '"' in s else s
        if op == "strip_colon":
            i = s.find(":")
            if i < 0:
                return s
            return s[:i] + s[i + 1:]
        if op == "flip_case":
            return "".join(
                c.upper() if c.islower() else c.lower() for c in s
            )
        if op == "wrap_extra":
            return "[" + s + "]"
        return s

    return st.builds(apply, ops)


def _mutated():
    base = st.one_of(
        _json_value(),
        _valid_string(),
        _valid_number(),
        _deep_nesting(),
    )
    return base.flatmap(lambda s: st.one_of(st.just(s), _mutate(s)))


def _root_final():
    return st.one_of(_root(), _mutated())


# ---------- improved_strategy: grammar-aware mutations ----------

def _grammar_mutation(s):
    # Mutate a JSON document at a structural position, targeting parser
    # boundary bugs: bracket/quote imbalance, separator errors, and
    # escape/control injection at valid token boundaries.
    ops = st.sampled_from([
        "truncate_mid_token", "drop_close", "dup_open", "mismatch_bracket",
        "insert_colon", "insert_comma", "inject_escape_at_string",
        "inject_unicode_surrogate", "inject_raw_ctrl_in_string",
        "append_trailing_junk", "duplicate_key", "strip_escape",
        "insert_number_suffix", "wrap_in_array", "wrap_in_object",
    ])

    def apply(op):
        if not s:
            return op[:1] if op else s
        n = len(s)
        if op == "truncate_mid_token":
            # cut near the middle, avoid ending exactly on a bracket
            k = max(1, n // 2)
            while k < n and s[k] in " \t\n\r":
                k += 1
            return s[:k]
        if op == "drop_close":
            for i in range(n - 1, -1, -1):
                if s[i] in "]}":
                    return s[:i] + s[i + 1:]
            return s + "]"
        if op == "dup_open":
            for i in range(n):
                if s[i] in "[{":
                    return s[:i] + s[i] + s[i:]
            return s + "["
        if op == "mismatch_bracket":
            # swap a closing bracket to the other type
            for i in range(n - 1, -1, -1):
                if s[i] == "]":
                    return s[:i] + "}" + s[i + 1:]
                if s[i] == "}":
                    return s[:i] + "]" + s[i + 1:]
            return s
        if op == "insert_colon":
            i = s.find(",")
            if i < 0:
                i = n // 2
            return s[:i] + ":" + s[i:]
        if op == "insert_comma":
            i = s.find(":")
            if i < 0:
                i = n // 2
            return s[:i] + "," + s[i:]
        if op == "inject_escape_at_string":
            i = s.find('"')
            if i < 0:
                return s + '\\"'
            return s[:i + 1] + '\\"' + s[i + 1:]
        if op == "inject_unicode_surrogate":
            i = s.find('"')
            if i < 0:
                return s + "\\uD800"
            return s[:i + 1] + "\\uD800" + s[i + 1:]
        if op == "inject_raw_ctrl_in_string":
            i = s.find('"')
            if i < 0:
                return s + "\x01"
            return s[:i + 1] + "\x01" + s[i + 1:]
        if op == "append_trailing_junk":
            return s + st.sampled_from(
                [" x", " 123", " null", " /*c*/", " //c\n"]
            ).example()
        if op == "duplicate_key":
            j = s.find('"')
            k = s.find('"', j + 1) if j >= 0 else -1
            if j >= 0 and k > j:
                key = s[j:k + 1]
                return s[:k + 1] + "," + key + ":0" + s[k + 1:]
            return s
        if op == "strip_escape":
            i = s.find("\\")
            if i < 0:
                return s
            return s[:i] + s[i + 1:]
        if op == "insert_number_suffix":
            for i in range(n - 1, -1, -1):
                if s[i].isdigit():
                    return s[:i + 1] + "e+" + s[i + 1:]
            return s + "1e+"
        if op == "wrap_in_array":
            return "[" + s + "]"
        if op == "wrap_in_object":
            return '{"k":' + s + "}"
        return s

    return st.builds(apply, ops)


def _grammar_mutated():
    base = st.one_of(
        _json_value(),
        _valid_string(),
        _valid_number(),
        _deep_nesting(),
        _with_trailing(),
    )
    return base.flatmap(
        lambda s: st.one_of(st.just(s), _grammar_mutation(s))
    )


def _root_improved():
    return st.one_of(_root(), _mutated(), _grammar_mutated())


strategy = _root_improved().filter(lambda s: "\x00" not in s)
```

No run feedback is provided.

Make EXACTLY ONE change to the strategy: **fix_generator_error** — HypothesisException: Using example() inside a strategy definition is a bad idea. Instead consider using hypothesis.strategies.builds() or @hypothesis.strategies.composite to define your strategy. See .
Change nothing else. Keep it a valid Hypothesis strategy producing `str`. Return the full revised module as one ```python code block.