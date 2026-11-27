# VRL Error Pattern Database
*Comprehensive diagnostic reference for VRL parsing errors*

---

## 🔍 Quick Error Lookup

| Error Code | Category | Description | Quick Fix |
|------------|----------|-------------|-----------|
| [E101](#e101) | **Regex** | Lookahead/lookbehind not supported | Use `replace()` + `split()` |
| [E103](#e103) | **Type** | Unhandled fallible assignment | Use `!` (raw only) or `, err =` |
| [E106](#e106) | **Function** | Wrong number of arguments | Check function signature |
| [E110](#e110) | **Type** | Type mismatch/undefined | Save to local var first |
| [E203](#e203) | **Syntax** | Control flow placement | `} else {` same line |
| [E400](#e400) | **Function** | `exists()` with function call | `exists()` only takes field path |
| [E620](#e620) | **Type** | Abort on infallible function | Drop `!` or use `string(.x) ?? ""` |
| [E630](#e630) | **Type** | Fallible expression as function arg | Extract to variable first |
| [E651](#e651) | **Type** | `??` on infallible expression | Remove `?? default` |
| [E701](#e701) | **Scope** | Variable undefined outside if/else | Pre-declare at outer scope |
| [E900](#e900) | **Warning** | Unused variable | Remove or prefix `_` |

---

## 📚 Detailed Error Patterns

### E101 — Regex Lookahead/Lookbehind Not Supported

**Problem**: VRL regex engine doesn't support lookahead `(?=...)` or lookbehind `(?<=...)` assertions.

```vrl
❌ # E101 — lookahead not supported
_matches = parse_regex_all(_ext, r'(?P<key>\w+)=(?P<val>.*?)(?=\s+\w+=|$)')
```

**✅ Fix**: Use `replace()` + `split()` approach
```vrl
# Multi-pass approach for non-overlapping matches
_step1 = replace(_ext, r'(\w+)=([^=]+?)(\s+\w+=)', "${1}=${2}|SPLIT|${3}")
_segments = split(_step1, "|SPLIT|")
# Then iterate _segments, split each by "=" limit 2
```

**Cross-references**: Concern #56

---

### E103 — Unhandled Fallible Assignment

**Problem**: Function returns a Result type but error is not handled.

```vrl
❌ # E103 — infallible assignment, but get() is fallible
_label = get(_cf_labels, [_lbl_key])

❌ # E103 — .threatgraph_indicators is type `any`, length() can't verify it's array
.indicator_count = length(.threatgraph_indicators)
```

**✅ Fix Options**:
```vrl
# Option 1: Handle error explicitly
_label, _err = get(_cf_labels, [_lbl_key])

# Option 2: Use abort form (raw fields only)
_label = get!(_cf_labels, [_lbl_key])

# Option 3: For typed operations, extract first
_indicators = array!(.threatgraph_indicators)  # Extract as array
.indicator_count = length(_indicators)
```

**Cross-references**: General VRL pattern

---

### E106 — Wrong Number of Function Arguments

**Problem**: Function called with incorrect argument count.

```vrl
❌ # E106 — parse_timestamp() only takes 2 arguments
_ts, _err = parse_timestamp(string!(.rt), "%b %d %Y %H:%M:%S", "UTC")
```

**✅ Fix**: Encode timezone in format string
```vrl
# Timezone goes in format string, not separate parameter
_ts, _err = parse_timestamp(string!(.rt), "%b %d %Y %H:%M:%S %z")
```

**Cross-references**: Concern #49

---

### E110 — Type Mismatch

**Problem**: Function expects specific type but receives different type.

```vrl
❌ # E110 — from_unix_timestamp expects integer, got float
_rt_ms = to_int!(.rt)
_ts = from_unix_timestamp(_rt_ms / 1000)  # Division creates float

❌ # E110 — captures key doesn't exist
_name = parse_regex().captures[0]
```

**✅ Fix**:
```vrl
# Fix 1: Explicit type conversion after division
_rt_ms = to_int!(.rt)
_ts = from_unix_timestamp(to_int!(_rt_ms / 1000))

# Fix 2: Use named capture groups
_parsed = parse_regex(_data, r'name=(?P<name>\w+)')
_name = _parsed.name
```

**Cross-references**: Concern #53

---

### E203 — Syntax/Control Flow Issues

**Problem**: Multiple syntax issues with control flow placement.

#### Variant 1: `else` placement
```vrl
❌ # E203 — else on new line
if x == 1 { .foo = "a" }
else if x == 2 { .foo = "b" }    # else must be same line as }
```

**✅ Fix**: `} else {` on same line
```vrl
if x == 1 { .foo = "a"
} else if x == 2 { .foo = "b"
} else { .foo = "default" }
```

#### Variant 2: Blank line before `else`
```vrl
❌ # E203 — blank line causes syntax error
if _x == "a" {
    .type = "auth"
}

else if _x == "b" {    # Blank line = syntax error
    .type = "traffic"
}
```

#### Variant 3: Dynamic array index
```vrl
❌ # E203 — computed expression in array index
_parts = split(msg, ":")
_last = _parts[length(_parts) - 1]    # Expression not allowed in []
```

**✅ Fix**: Use `get()` for dynamic access
```vrl
_parts = split(msg, ":")
_last = get(_parts, [length(_parts) - 1]) ?? ""
```

#### Variant 4: Multi-line closure statements
```vrl
❌ # E203 — else if on new line inside closure
_helpers = map_values(_helpers) -> |value| {
    if is_string(value) { null }
    else { value }   # E203 inside closure
}
```

**✅ Fix**: Single line inside closures. Use closures only on parser-owned helpers;
never normalize merged vendor raw values/types.
```vrl
_helpers = map_values(_helpers) -> |value| {
    if is_string(value) { null } else { value }
}
```

**Cross-references**: Concern #31, #30, #122, #123

---

### E400 — exists() Function Usage

**Problem**: `exists()` called with function result instead of field path.

```vrl
❌ # E400 — exists() only takes field path
if exists(string(.field)) { ... }
```

**✅ Fix**: Check field existence separately
```vrl
if exists(.field) && .field != null {
    _val = string(.field)
    # Process _val
}
```

---

### E620 — Abort on Infallible Function

**Problem**: Using `!` (abort) on function that's already infallible in current context.

#### Common causes:
1. **Post-merge fields** (typed on Vector 0.36.0)
2. **Functions that always succeed** (`length()`, arithmetic)
3. **Type-narrowed fields**

```vrl
❌ # E620 — string!() on post-merge field (typed as string)
parsed, _err = parse_json(.message)
. = merge(., object(parsed) ?? {})
.clean_action = string!(.action)    # .action now typed → string!() infallible

❌ # E620 — length() always returns integer
.behavior_count = to_int!(length(_beh))

❌ # E620 — inside for_each, array element type known
for_each(split(str, " ")) -> |_i, _v| {
    .word = to_string!(_v)    # _v is string → to_string!() infallible
}

❌ # E620 — inside type guard on Vector 0.36.0
if is_object(.event) {
    _evt = object!(del(.event))    # del() returns object → object!() infallible
}
```

**✅ Fix Options**:
```vrl
# Fix 1: Use universal cross-version pattern (concern #129)
.clean_action = string(.action) ?? ""

# Fix 2: Drop unnecessary wrapper
.behavior_count = length(_beh)

# Fix 3: Use appropriate type function
for_each(split(str, " ")) -> |_i, _v| {
    .word = to_string(_v)    # No !, or just use _v directly (already string)
}

# Fix 4: Drop wrapper inside type guards
if is_object(.event) {
    _evt = del(.event)    # Trust the narrowed type
}
```

**Cross-references**: Concern #48, #109, #129

---

### E630 — Fallible Expression as Function Argument

**Problem**: Passing fallible function result directly as argument to another function.

```vrl
❌ # E630 — to_string() (no !) is fallible, can't be nested
.subtype = downcase(to_string(.event.action))

❌ # E630 — bare object(parsed) in JSON context
. = merge(., object(parsed), deep: true)
```

**✅ Fix**: Extract to variable first or use coalesce
```vrl
# Fix 1: Extract fallible call
_action_str = to_string(.event.action) ?? ""
.subtype = downcase(_action_str)

# Fix 2: Use infallible version (raw fields only)
.subtype = downcase(string!(.event.action))

# Fix 3: Coalesce inline for JSON
. = merge(., object(parsed) ?? {}, deep: true)
```

**Cross-references**: Concern #50, #129, #124

---

### E651 — Coalesce on Infallible Expression

**Problem**: Using `?? default` on expression that never fails.

```vrl
❌ # E651 — object() after parse_cef is infallible → ?? unnecessary
parsed, _err = parse_cef(msg)
. = merge(., object(parsed) ?? {}, deep: true)

❌ # E651 — field just assigned, to_string() now infallible
.module = string!(.raw_module)
_module_lower = to_string(.module) ?? ""    # .module is string → ?? unnecessary
```

**✅ Fix**: Remove unnecessary coalesce
```vrl
# Fix 1: parse_cef returns object → no ?? needed
. = merge(., object(parsed), deep: true)

# Fix 2: Use direct function on typed field
.module = string!(.raw_module)
_module_lower = to_string(.module)    # or downcase(.module) directly
```

**Cross-references**: Concern #148

---

### E701 — Variable Undefined Outside if/else

**Problem**: Variable assigned only inside conditional branches, undefined at outer scope.

```vrl
❌ # E701 — _msg undefined outside the if/else block
_data_m, _data_err = parse_regex(_event_data, r'...')
if _data_err == null {
    _msg = string!(_data_m.message)
} else {
    _msg = "parsing failed"
}
.message = _msg   # E701: call to undefined variable
```

**✅ Fix**: Pre-declare at outer scope
```vrl
# Declare with default value at outer scope
_msg = ""
_data_m, _data_err = parse_regex(_event_data, r'...')
if _data_err == null {
    _msg = string!(_data_m.message)
} else {
    _msg = "parsing failed"
}
.message = _msg    # ✅ Now defined
```

**Alternative**: Use field instead of variable
```vrl
# Use root field (persists across scopes)
.message = ""
if _data_err == null {
    .message = string!(_data_m.message)
} else {
    .message = "parsing failed"
}
```

**Cross-references**: Concern #158

---

### E900 — Unused Variable Warning

**Problem**: Variable assigned but never read.

```vrl
❌ # E900 — syslog_header assigned but never used
syslog_header = string!(parts[0]) + "]"  # Warning in production
```

**✅ Fix Options**:
```vrl
# Option 1: Remove if truly unused
# (delete the line)

# Option 2: Prefix with _ to indicate intentional
_syslog_header = string!(parts[0]) + "]"

# Option 3: Actually use the variable
syslog_header = string!(parts[0]) + "]"
log("Parsed header: " + syslog_header, level: "debug")
```

**Cross-references**: Concern #22

---

## 🔧 Diagnostic Flowchart

### When You See E620/E630/E651 (Type Issues)

```
ERROR: E620/E630/E651
    ↓
Is this post-merge/post-parse?
    ↓ YES → Use string(.field) ?? "" pattern (concern #129)
    ↓ NO
Are you inside for_each/map_values?
    ↓ YES → Check source array type (split=string, parse_csv=any)
    ↓ NO
Are you inside is_array()/is_object() guard?
    ↓ YES → Use del(.field) or drop !/?? wrapper
    ↓ NO
Is this length()/arithmetic result?
    ↓ YES → Remove to_int!() wrapper
    ↓ NO → Check function signature and types
```

### When You See E203 (Syntax Issues)

```
ERROR: E203
    ↓
Is this about else placement?
    ↓ YES → Put } else { on same line
    ↓ NO
Is this about array indexing?
    ↓ YES → Use get(array, [index]) instead of array[expression]
    ↓ NO
Is this inside a closure (map_values/for_each)?
    ↓ YES → Put entire if/else on single line
    ↓ NO → Check for blank lines before else
```

### When You See E103 (Fallible Handling)

```
ERROR: E103
    ↓
Is the field type 'any'?
    ↓ YES → Use array!(.field) or object!(.field) to extract/coerce
    ↓ NO
Is this a function result?
    ↓ YES → Use error handling: func(..) ?? default or _val, _err = func(..)
    ↓ NO → Check if field exists before using
```

---

## 🎯 Vector Version Considerations

| Issue | Vector 0.36.0 (Strict) | Vector 0.54.0 (Lenient) | Universal Fix |
|-------|-------------------------|-------------------------|---------------|
| **Post-merge string!()** | E620 | Works | `string(.field) ?? ""` |
| **Type narrowing** | Permanent narrowing | Stays 'any' | Pre-declare variables |
| **?? on infallible** | E651 | Works | Remove `?? default` |
| **Closure multi-line** | E203 | E203 | Single line in closures |

---

## 🔗 Cross-References by Concern

| Concern | VRL Errors Addressed | Topic |
|---------|---------------------|-------|
| **#22** | E900 | Unused variables |
| **#30** | E203 | Dynamic array index |
| **#31** | E203 | else placement |
| **#48** | E620 | Abort on infallible |
| **#49** | E106 | parse_timestamp args |
| **#50** | E630 | Fallible function args |
| **#53** | E110 | Type mismatches |
| **#56** | E101 | Regex lookahead |
| **#109** | E620, E103 | Type guards and extraction |
| **#122** | E203 | Dynamic array index |
| **#123** | E203 | Closure multi-line |
| **#124** | E630 | JSON merge patterns |
| **#129** | E620, E630 | Cross-version compatibility |
| **#148** | E651 | Coalesce on infallible |
| **#158** | E701 | Variable scoping |

---

## 📋 Quick Troubleshooting Commands

### Compile Check
```bash
# Test VRL syntax without running
echo 'your vrl code here' | vector vrl
```

### Common Error Patterns
```bash
# Find potential E620 issues
grep -n "string!\|to_string!\|array!\|object!" your-parser.vrl

# Find potential E203 issues
grep -A2 -B2 "else" your-parser.vrl

# Find potential E701 issues (vars in if blocks)
grep -n "_\w\+ =" your-parser.vrl
```

### Testing Patterns
```bash
# Test cross-version compatibility
vector --version  # Check your Vector version
# Test with both strict and lenient settings
```

---

**Related References**:
- **Full syntax guide**: [`.ai/reference/vrl-syntax-rules.md`](vrl-syntax-rules.md)
- **Decision trees**: [`.ai/reference/vrl-decision-trees.md`](vrl-decision-trees.md)
- **ECS compliance**: [`.ai/reference/ecs-quick-reference.md`](ecs-quick-reference.md)
- **Parser templates**: [`.ai/reference/vrl-templates.md`](vrl-templates.md)