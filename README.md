# QUARK 6.0

### A Structured, Extensible Programming Environment

**Maximum Creativity.**

Quark is a small, interpreted programming language with a command-oriented shell, explicit function calls, vectors, hashmaps, object-oriented programming, diagnostics, source translation bridges, and an extendable Quark standard library.

This release builds on the original Quark 6.0 interpreter and adds local/global variable scopes, module isolation, selective imports, a unified-scope escape hatch, Gemini-assisted whole-program translation, struct-like `case` records, expanded OOP field access, brighter diagnostics, and additional standard-library utilities.

---

## 1. Quick start

### Files

Keep these files together:

```text
Quark6.0/
├── QuarkInterpreter6.0.py
├── quark6.0stl.qk
├── README.md
├── requirements.txt
└── examples/
```

Run Quark with Python 3.10 or newer:

```powershell
py QuarkInterpreter6.0.py
```

The interpreter can run without optional packages. `prompt_toolkit` and `Pygments` enable the interactive highlighted prompt. `pygame` enables audio features. Install optional dependencies with:

```powershell
py -m pip install -r requirements.txt
```

### Your first program

```quark
let name = "Quark"
let year = 6
print "Hello from", name
print "Major version:", year

fn square(number)
    return math number * number
fn end

let answer = call square(9)
print answer
```

Save a program as `hello.qk`, then run it from the shell:

```quark
run hello.qk
```

The shell also supports in-memory scripts:

```quark
script demo
let x = 12
print math x * x
script end
run local demo
```

---

## 2. Language basics

### Variables and values

```quark
let count = 10
let price = 12.5
let title = "Quark"
let active = true
let missing = none
let stack = [2, 4, 6]
let queue = {2, 4, 6}
```

Quark infers common value types. Its literals include:

| Literal | Meaning |
|---|---|
| `true`, `false` | Boolean values |
| `none` | No value |
| `12` | Integer |
| `12.5` | Float |
| `"text"` | String |
| `[1, 2]` | Stack-mode vector |
| `{1, 2}` | Queue-mode vector |
| `<"name":"Ada", "age":16>` | Hashmap |

Use `del name` to delete a variable. `version` is built in and read-only. `controlVariable` is a mutable session variable reset to `0` whenever the shell starts.

### Expressions and math

Quark uses the explicit `math` prefix for arithmetic expressions:

```quark
let a = 12
let b = 5
let total = math a + b
let quotient = math a / b
let remainder = math a % b
print total, quotient, remainder
```

Supported arithmetic operators include `+`, `-`, `*`, `/`, `//`, `%`, and `**`. Comparisons include `==`, `!=`, `<`, `<=`, `>`, and `>=`. Boolean expressions support `and`, `or`, and `not`.

For more involved expressions, use parentheses:

```quark
let result = math (a + b) * 3
```

Quark evaluates expressions through a restricted Python AST evaluator. Only explicitly supported operators and whitelisted `native` functions are callable from expressions.

### Printing

```quark
print "Score:", 100
print math 7 * 8
print "Vector:", stack
print stack.size
```

Items separated by commas are evaluated independently. `print shell commandText` executes command text instead of printing it.

### Conditions

Quark's compact conditional form is:

```quark
if score >= 50 then print "Passed"
if active == true then print "Running"
```

A condition can also execute an assignment or another command:

```quark
if count == 0 then let count = 1
```

### Loops

`game loop` repeats while its condition is true. `go loop` is an accepted alias.

```quark
let i = 0
game loop i < 5
    print i
    let i = math i + 1
loop end
```

`traverse` supports vector iteration and numeric iteration:

```quark
let values = [4, 8, 12]
traverse item : values
    print item
traverse end

traverse i=0, i<5, i+=1
    print i
traverse end
```

`break` exits the nearest loop. `continue` advances to the next iteration. Outside a loop, `break` terminates the active function.

### Input and files

```quark
input "Your name: " -> name
print "Welcome", name

let contents = read "notes.txt"
write "notes.txt" "First line"
append "notes.txt" "Another line"
```

Input modes can be adjusted with `bypass::input(line)`, `bypass::input(string)`, or `bypass::input(terminal)`. `bypass::input(highlight)` enables highlighted interactive input when the optional prompt packages are installed.

### Random values and time

```quark
let die = random 1 6
let current_time = time
```

`random low high` returns an inclusive random integer. `random vectorName` selects an element from a non-empty vector.

---

## 3. Variable scopes

Quark 6.0 now distinguishes function-local assignments from shell/global assignments.

### Local variables are the default inside functions

A function can read values from the shell, but assigning a variable creates or updates a local binding unless it is declared `global`.

```quark
let score = 10

fn update_score()
    let score = 99
    let temporary = 5
fn end

call update_score
print score       # 10; the function's assignment was local
```

Parameters are also local to the function call and do not leak into the shell.

### Explicit global access

Declare a variable with `global` before assigning it:

```quark
let score = 10

fn update_score()
    global score
    let score = 99
fn end

call update_score
print score       # 99
```

Multiple names can be declared together:

```quark
fn update_state()
    global score, level, lives
    let score = 100
    let level = 2
    let lives = 3
fn end
```

`global` is only valid inside a function or method. A global declaration does not make every variable global; it applies to the listed names.

### Unified scope: `bypass::global`

Use this when you deliberately want shell variables, function variables, and imported module variables to share one binding space:

```quark
bypass::global

# Functions now assign directly into the shared scope.
# Imported module variables are merged into the shell as well.

bypass::global off
```

The shell's existing value wins if a module exports a variable with the same name. `bypass::global off` or `bypass::global reset` returns to normal local-scope behavior.

**Use this deliberately:** unified scope removes the usual protection that function-local assignments provide.

---

## 4. Functions

Functions are declared with `fn` and closed with `fn end`:

```quark
fn add(a, b)
    let result = math a + b
    return result
fn end

let answer = call add(4, 7)
print answer
```

Module-exported functions use `public fn`. A function without `public` is private by default when loaded from a module.

```quark
public fn greet(name)
    print "Hello", name
fn end
```

Calls are explicit:

```quark
call greet("Ada")
let result = call add(10, 20)
```

`return value` sets or replaces the function's return value. In Quark's existing execution model, the function body continues until `fn end`; use conditions and loop control when later statements must not overwrite a result. `return type name` can attach registered derived-type metadata to a return value.

### Underscore keyword functions

Quark supports user-defined keyword overrides through functions whose names begin with `_`:

```quark
fn setup_print()
    fn _print(_text)
        # Custom print behavior goes here.
    fn end
fn end

call setup_print
```

The override is activated when the containing setup function executes. `bypass::underscorefn` restores original keyword behavior globally; `bypass::underscorefn(print)` restores only `print`. The function-name token in `fn _hello` receives keyword-style highlighting in the interactive prompt.

---

## 5. Object-oriented programming

Quark's class system supports constructors, instance fields, public/private methods, and object instances.

```quark
class Player(name, score)
    fn _init(name, score)
        let _self.name = name
        let _self.score = score
    fn end

    public fn add_points(points)
        let _self.score = math _self.score + points
    fn end

    public fn show()
        print _self.name, _self.score
    fn end
class end

let player = Player("Ada", 10)
player.add_points(5)
player.show()
```

`_init` is the constructor. If it declares parameters, those parameters are used. If it has no parameters, class-header parameters are inherited by the constructor. `_self` refers to the current object.

Methods declared `public fn` can be called from outside the class. Methods declared with ordinary `fn` are private. Each method call has its own local variable scope; object fields persist on the instance.

### Field access and nested objects

```quark
print player.name
let player.score = 50
```

Nested object paths are supported too:

```quark
case Address
    let city = "Chennai"
case end

case Person
    let address = Address
case end

let person = Person
print person.address.city
let person.address.city = "Coimbatore"
```

### `case`: struct-like records

`case` defines a record type with default fields. It is deliberately separate from `class`: a case is a data shape, not a method-bearing class declaration.

```quark
case Hello
    let name = "defaultname"
    let age = 12
case end

let a = Hello
print a.name
print a.age
let a.age = 50
print a.age
```

Every construction receives its own copy of the declared default fields. Nested `case` declarations are block-aware, and `case end` closes the current case block; it does not open another block or increase depth.

---

## 6. Vectors and hashmaps

### Vectors

```quark
let stack = [10, 20, 30]
let queue = {10, 20, 30}

stack.push(40)
print stack.peek
let last = stack.pop
print stack.size
stack.sort
```

Common vector operations:

| Operation | Behavior |
|---|---|
| `v.push(value)` | Append an item |
| `v.pop` | Remove stack top or queue front |
| `v.peek` | Read next item without removing it |
| `v.push_front(value)` | Insert at the front |
| `v.pop_back` | Remove the last item |
| `v.front`, `v.back` | Read first/last item |
| `v.size` | Number of elements |
| `v.min`, `v.max` | Minimum/maximum or `none` when empty |
| `v.sort` | Sort in place |
| `v(index)` | Read an indexed element |
| `let v(index) = value` | Replace an existing indexed element |

Vectors use parentheses for indexing. Square-bracket indexing is not Quark syntax.

### Hashmaps

```quark
let student = <"name":"Ada", "grade":11, "active":true>
print student("name")
student.push("school":"Quark Academy")
student.insert("rank":1, 1)
print student.find("grade")
```

Hashmaps preserve insertion order. They support key-based access and positional access using `map(index)`. `push`, `insert`, `remove`, `sort`, `find`, and `count` are available.

---

## 7. Modules and imports

A Quark module is a `.qk` or `.qm` file. Its functions are registered under the module namespace. Public functions are callable from outside the module; private functions are not.

### Import an entire module

```quark
import mathutils
call mathutils::sqrt(81)
```

Module variables are copied into the importing shell when their names do not already exist. These imported bindings are read-only by default. Copy a value into a new variable if you need to modify your own copy.

```quark
let local_copy = module_value
let local_copy = 100
```

### Import one function

```quark
import mathutils::sqrt
let root = call sqrt(81)
```

The imported function can be called without the module qualifier.

### Import all public functions

```quark
import mathutils::*
let root = call sqrt(81)
```

### Source-language translation imports

Use `T::` to clearly mark an import that starts with a different programming language:

```quark
import T::cpp module1       # reads module1.cpp
import T::python helpers    # reads helpers.py
import T::rust engine       # reads engine.rs
```

Supported bridges are C, C++, Java, Python, JavaScript, and Rust. The source file is translated and loaded under the requested module name.

---

## 8. Gemini-assisted translation

Quark can use Gemini to translate a complete source file or imported module as a coherent program. The translator prompt asks Gemini to understand program intent, control flow, data structures, functions, and dependencies before producing idiomatic Quark code.

### Configure an API key

Gemini mode is enabled only when the `GEMINI_API_KEY` variable near the very top of `QuarkInterpreter6.0.py` contains a non-empty key:

```python
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
```

If this variable is empty, Quark uses Include-Or-Skip translation. There is deliberately no environment-variable override: the configured code variable is the switch that selects Gemini mode. Keep your key private; use a local private copy of the interpreter and never commit a populated key to a public repository.

The default model identifier is `gemini-3.8-flash` and is configured by `GEMINI_MODEL` near the same setting. The interpreter sends the key in the `x-goog-api-key` request header.

### Translation modes

```quark
translate[code] program.cpp    # translate and display code only
translate[run] program.cpp     # translate, display, and execute
translate program.py           # translate, display, and execute
```

When a key is configured, Quark requests a whole-program Gemini translation and validates the returned block structure before accepting it. If Gemini is unavailable, returns an error, or produces structurally invalid Quark, Quark falls back to Include-Or-Skip translation.

When no key is configured, Quark uses the existing Include-Or-Skip translator and prints a short informational message. This fallback is a conservative partial translator: supported constructs are converted and unsupported constructs are left visible as comments or skipped with explanation. Always review translated code before relying on it, especially when the source uses advanced language features, libraries, templates, concurrency, or complex memory behavior.

Gemini output is not a formal proof of semantic equivalence. Treat translation as a developer aid, not a substitute for testing.

---

## 9. Quark Standard Template Library (`quark6.0stl.qk`)

Import the standard library file:

```quark
import quark6.0stl
call quark6.0stl::help
```

The library is a single `.qk` module with topic-based function groups. Its functions are therefore called through the `quark6.0stl::` namespace, or selectively imported with `import quark6.0stl::function` / `import quark6.0stl::*`.

### Vector group

| Function | Description |
|---|---|
| `find(vec, target)` | First matching index, or `-1` |
| `stack_reverse(vec)` | Return a reversed vector without changing the input |
| `queue_reverse(vec)` | Return a reversed vector without changing the input |
| `contains(vec, target)` | Test whether an item exists |
| `copy(vec)` | Create a new vector containing the same elements |
| `lower_bound(vec, target)` | First index whose item is at least the target |
| `upper_bound(vec, target)` | First index whose item is greater than the target |
| `remove(vec, target)` | Return a vector with matching items removed |
| `insert(vec, value, index)` | Return a vector with a value inserted at an index |
| `vectorhelp()` | Display vector-group help |

`lower_bound` and `upper_bound` expect an ascending sorted vector.

### String group

| Function | Description |
|---|---|
| `upper(text)` / `lower(text)` | Change letter casing |
| `length(text)` | Character count |
| `reverse(text)` | Reverse a string |
| `contains(text, part)` | Substring membership |
| `starts_with(text, part)` / `ends_with(text, part)` | Prefix/suffix checks |
| `replace(text, old, new)` | Replace occurrences |
| `trim(text)` / `ltrim(text)` / `rtrim(text)` | Remove surrounding/leading/trailing whitespace |
| `split(text, separator)` | Split text into a list-like result |
| `join(separator, values)` | Join values into a string |
| `find(text, part)` | First matching index, or `-1` |
| `substring(text, start, end)` | Slice with an exclusive end index |
| `repeat(text, count)` | Repeat a string |
| `stringhelp()` | Display string-group help |

### Math group

| Function or value | Description |
|---|---|
| `sqrt(x)` | Square root |
| `sin(x)`, `cos(x)`, `tan(x)` | Trigonometric functions; radians |
| `asin(x)`, `acos(x)`, `atan(x)`, `atan2(y,x)` | Inverse trigonometric functions |
| `sinh(x)`, `cosh(x)`, `tanh(x)` | Hyperbolic functions |
| `log(x)`, `log10(x)`, `log2(x)` | Logarithms |
| `exp(x)`, `pow(x,y)` | Exponential and power |
| `floor(x)`, `ceil(x)`, `fabs(x)` | Rounding down/up and absolute float value |
| `factorial(x)`, `gcd(x,y)` | Integer math |
| `degrees(x)`, `radians(x)` | Angle conversion |
| `pi`, `tau`, `inf`, `e` | Mathematical constants returned by zero-argument functions |
| `mathhelp()` | Display math-group help |

### Character group

| Function | Description |
|---|---|
| `assign(char1)` | Validate a single English alphabetic character and register the derived `char` type |
| `ischar(char1)` | Check whether the value is a supported alphabetic character |
| `to_char(value)` | Convert a supported value to a character |
| `charhelp()` | Display character-group help |

### Random group

| Function | Description |
|---|---|
| `randint(a, b)` | Inclusive random integer |
| `fun()` | Random integer in the documented `-1000` to `1000` range |
| `seed()` | Generate a pseudo-random seed-like numeric value |
| `randomhelp()` | Display random-group help |

### QuarkSaviour group

| Function | Description |
|---|---|
| `input_timed(t, text, val)` | Timed input helper |
| `disobey()` | Suppress general warnings and errors |
| `datatype_disobey()` | Suppress datatype warnings |
| `performance_disobey()` | Suppress performance warnings |
| `vector_disobey()` | Suppress vector warnings |
| `resetDisobey()`, `resetdisobey()`, `reset_disobey()` | Restore warning/error reporting |
| `int_input(text, val)` | Re-prompt until an integer is supplied |
| `string_input(text, val)` | Re-prompt until a string is supplied |
| `bool_input(text, val)` | Re-prompt until a boolean is supplied |
| `general_disobey()` | Suppress general warnings |
| `quarksaviourhelp()` | Display QuarkSaviour help |

### Algorithms group (new)

| Function | Description |
|---|---|
| `linear_search(values, target)` | First matching index, or `-1` |
| `binary_search(values, target)` | Binary search on an ascending sorted vector |
| `count_value(values, target)` | Count matching elements |
| `vector_sum(values)` | Sum numeric elements |
| `vector_min(values)` / `vector_max(values)` | Minimum/maximum, or `none` for an empty vector |
| `is_sorted(values)` | Check ascending order |
| `algorithmshelp()` | Display algorithms-group help |

### Statistics group (new)

| Function | Description |
|---|---|
| `mean(values)` | Arithmetic mean |
| `median(values)` | Median; makes a sorted working copy and leaves input order unchanged |
| `variance(values)` | Population variance (divides by N) |
| `standard_deviation(values)` | Population standard deviation |
| `statisticshelp()` | Display statistics-group help |

### Numeric group (new)

| Function | Description |
|---|---|
| `clamp(value, low, high)` | Restrict a value to an inclusive interval |
| `lerp(start, finish, amount)` | Linear interpolation |
| `sign(value)` | Return `-1`, `0`, or `1` |
| `isfinite(value)`, `isinf(value)`, `isnan(value)` | Floating-point classification |
| `gcd(a,b)`, `lcm(a,b)` | Greatest common divisor and least common multiple |
| `comb(n,r)`, `perm(n,r)` | Combinations and permutations |
| `numerichelp()` | Display numeric-group help |

Example:

```quark
import quark6.0stl
let marks = [91, 72, 88, 95, 84]
let average = call quark6.0stl::mean(marks)
let middle = call quark6.0stl::median(marks)
let spread = call quark6.0stl::standard_deviation(marks)
let position = call quark6.0stl::binary_search([1, 2, 3, 4, 5], 4)
print average, middle, spread, position
```

---

## 10. Native functions and constants

The restricted expression engine exposes whitelisted native helpers through the `native.` prefix.

**Constants:** `native.pi`, `native.e`, `native.tau`, `native.inf`, `native.nan`, `native.sqrt2`, `native.sqrt1_2`, `native.ln2`, `native.ln10`, `native.log2e`, `native.log10e`, `native.phi`.

**Math:** `sqrt`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`, `sinh`, `cosh`, `tanh`, `log`, `log10`, `log2`, `exp`, `pow`, `floor`, `ceil`, `fabs`, `factorial`, `gcd`, `degrees`, `radians`, `isfinite`, `isinf`, `isnan`, `trunc`, `fmod`, `remainder`, `hypot`, `comb`, `perm`, `lcm`.

**General numeric helpers:** `sum`, `prod`, `min`, `max`, `abs`, `round`, `clamp`, `sign`, `lerp`, `is_integer`, `is_float`, `is_string`, and `is_vector`.

**String helpers:** `upper`, `lower`, `length`, `reverse`, `contains`, `starts_with`, `ends_with`, `replace`, `trim`, `ltrim`, `rtrim`, `split`, `join`, `find`, `substring`, and `repeat`.

Examples:

```quark
let radius = 4
let area = math native.pi * radius ** 2
let bounded = native.clamp(120, 0, 100)
let halfway = native.lerp(10, 20, 0.5)
```

---

## 11. Diagnostics, warnings, and bypass controls

Quark classifies diagnostics into categories such as syntax, math, name, type, vector, static, audio, file, input, function, import, runtime, module, scope, argument, index, loop, return, security, and resource.

Warnings and errors are visually distinct in a terminal. Warnings use a bright yellow ANSI color; errors use red. If the terminal does not support color, diagnostics remain readable as plain text.

Common bypass controls:

```quark
bypass::warning                  # suppress all warnings
bypass::error                    # suppress all errors
bypass::warning(datatype)        # suppress one warning category
bypass::error(math)              # suppress one error category
bypass::warning off              # restore warnings
bypass::error off                # restore errors
bypass::static(name)             # unfreeze a variable
bypass::underscorefn             # restore original keyword meanings
bypass::global                   # enable unified variable scope
```

A one-statement bypass can suppress a category for only the next statement:

```quark
bypass::warning(datatype) let score = "100"
```

Warnings are not necessarily failures. For example, a datatype warning can indicate that a variable changed from one inferred type to another.

---

## 12. Shell commands and developer tools

| Command | Purpose |
|---|---|
| `help` | Command reference |
| `syntax` | Language guide |
| `list` | Show variables and functions |
| `clear` | Clear the terminal |
| `time` | Display current time |
| `version` | Display interpreter version |
| `script name` ... `script end` | Store a script in memory |
| `run name` | Save and run a stored script |
| `run local name` | Run a stored script without saving it |
| `test file.qk` | Validate and smoke-test a source file |
| `translate[code] file` | Translate and display code |
| `translate[run] file` | Translate, display, and execute |
| `python code` | Run Python code through the interpreter's Python bridge |
| `shell command` | Execute Quark command text |
| `stop`, `exit` | Leave the shell |

The `python` command executes Python with the current user's normal permissions; it is not a security sandbox. Only run Python code you trust.

---

## 13. Known limitations and translation guidance

- Quark remains an evolving language. This release does not claim full compatibility with Python, C++, Java, JavaScript, C, or Rust.
- The Include-Or-Skip bridge handles a subset of each source language. Unsupported constructs are not guaranteed to be converted.
- Gemini translation depends on network access, a valid Google AI API key, available model access, and service limits.
- Gemini output is structurally checked for Quark block endings, but that check does not prove that the program is behaviorally equivalent.
- `case` is a data-record construct; methods belong to the existing `class` system. Class inheritance is not implemented in this release.
- Mutable objects and vectors are reference-like values. Copy a vector with `quark6.0stl::copy` before changing a separate working version.
- The interpreter's `python` bridge is intentionally powerful and executes with the user's permissions.

Please report bugs with a minimal Quark program, expected behavior, actual behavior, Python version, and the full diagnostic text.

---

## 14. Release highlights

- Local function scopes and explicit `global` declarations.
- `bypass::global` for a deliberate unified scope, including imported module values.
- Imported module variables are isolated/read-only by default; existing shell names take precedence.
- `import module::function` and `import module::*` for unqualified function calls.
- `import T::cpp module` and equivalent language bridge syntax.
- Gemini whole-program translation with Include-Or-Skip fallback.
- `case Name ... case end` struct-like record declarations.
- Nested object field reads and writes.
- Brighter yellow warnings and keyword-style highlighting for `global`, `case`, and underscore keyword functions.
- New Algorithms, Statistics, and Numeric standard-library groups.
- Improved vector copying/reversal helpers and corrected QuarkSaviour input retry targets.

**Quark 6.0 — Maximum Creativity.**
