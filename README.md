# Quark 6.0
### A Structured, Extensible Programming Environment

Quark is a command-oriented interpreted language built around readable commands, compact data structures, an interactive shell, and diagnostics that try to explain what went wrong. It combines familiar programming constructs with language-specific tools for testing, translation, runtime overrides, and module-based code.

> Quark is an evolving language project. Its interpreter is written in Python; it is not a native-code compiler. The `python` command executes real Python with the current user's permissions, so only run code you trust.

---

## Contents

- [Getting started](#getting-started)
- [A first program](#a-first-program)
- [Values, variables, and text](#values-variables-and-text)
- [Expressions and conditions](#expressions-and-conditions)
- [Vectors and parenthesized indexing](#vectors-and-parenthesized-indexing)
- [Hashmaps](#hashmaps)
- [Functions and return values](#functions-and-return-values)
- [Classes and objects](#classes-and-objects)
- [Loops and traversal](#loops-and-traversal)
- [Modules and imports](#modules-and-imports)
- [The distinctive Quark toolset](#the-distinctive-quark-toolset)
- [Input, files, and Python interoperability](#input-files-and-python-interoperability)
- [Native mathematics](#native-mathematics)
- [Example programs](#example-programs)
- [Diagnostics and troubleshooting](#diagnostics-and-troubleshooting)

## Getting started

Run the standalone interpreter from a terminal:

```powershell
py QuarkInterpreter6.0.py
```

Run a saved Quark source file from the shell with:

```quark
run hello.qk
```

The interactive prompt is `>>>`. Type `help` for the command reference and `syntax` for the language guide. Type `exit` or `stop` to leave the shell.

At shell startup, Quark provides:

- `version` — the read-only version string (`6.0`).
- `controlVariable` — a mutable session variable initialized to `0` on every shell boot.

```quark
print version
print controlVariable
let controlVariable = 7
print controlVariable
```

## A first program

```quark
let name = "Ada"
let age = 16
let next_age = math age + 1

print "Hello", name
print "Next year you will be", next_age
```

Quark statements are command-oriented: `let` assigns, `print` displays, `math` evaluates an expression, and `input` reads user input.

## Values, variables, and text

Quark supports integers, floating-point numbers, strings, booleans, `none`, vectors, hashmaps, and class instances.

```quark
let count = 12
let ratio = 2.5
let language = "Quark"
let enabled = true
let result = none
let values = [4, 8, 12]
let person = <"name":"Ada", "age":16>
```

Strings can use either single or double quotes. Use quotes when you mean literal text. `#` starts a comment.

```quark
let greeting = "Hello, Quark"
let punctuation = '!'
print greeting, punctuation
```

## Expressions and conditions

Use `math` for arithmetic expressions:

```quark
let total = math 12 * 3 + 4
let remainder = math 17 % 5
let power = math 2 ** 8
print total, remainder, power
```

Supported arithmetic operators include `+`, `-`, `*`, `/`, `//`, `%`, and `**`. Comparisons include `==`, `!=`, `<`, `<=`, `>`, and `>=`. Boolean operators include `and`, `or`, and `not`.

```quark
if total >= 40 then print "large total"
if remainder == 2 and enabled then print "condition met"
```

The expression evaluator uses a restricted syntax rather than unrestricted Python `eval` for ordinary Quark arithmetic.

## Vectors and parenthesized indexing

Quark has two vector modes:

- `[ ... ]` creates a stack-mode vector.
- `{ ... }` creates a queue-mode vector.

```quark
let stack = [10, 20, 30]
let queue = {"first", "second", "third"}

stack.push(40)
print stack.peek
print stack.pop
print queue.front
print queue.pop
```

Common operations include `push`, `pop`, `peek`, `size`, `min`, `max`, `sort`, `front`, `back`, `push_front`, and `pop_back` where applicable. Stack `pop`/`peek` operate on the end; queue `pop`/`peek` operate on the front.

**Indexing uses parentheses.** A variable may be used as the index, and indexing can be chained:

```quark
let values = [10, 20, 30]
let index = 1
print values(index)       # 20

let words = ["Quark", "Python"]
print words(0)(2)         # character at index 2 of the first string
```

Strings support integer indexing too. Indexing is zero-based. Square brackets are for vector literals, not indexing: use `values(index)`, not `values[index]`.

Existing vector elements can be updated using parenthesized indexing:

```quark
let values = [5, 10, 15]
let position = 1
let values(position) = 99
print values
```

## Hashmaps

Hashmaps use `<key:value>` syntax and preserve insertion order.

```quark
let profile = <"name":"Ada", "score":42>
print profile("name")
profile.push("level":2)
profile.remove("score")
print profile
```

Useful operations include `push`, `insert`, `remove`, `find`, `count`, and `sort`. `map("key")` accesses a value by key; `map(index)` accesses an entry by insertion position. Nested vectors and hashmaps can be indexed in chains such as `data(0)(2)`.

## Functions and return values

Functions are private by default. Use `public fn` when a function should be callable through a module namespace.

```quark
public fn square(number)
    return math number * number
fn end

let answer = call square(9)
print answer
```

`return` records a function's result. `return type <type>` can attach derived-type metadata to a returned value.

```quark
fn describe(value)
    print "The value is", value
    return value
fn end

let saved = call describe(25)
```

Call functions using `call name(arguments)`. A function can also be called with no arguments using `call name`.

## Classes and objects

Quark supports class declarations, constructors, instance fields, and methods. `_init` is the constructor; `_self` refers to the current instance inside a method. Methods are private unless declared `public`.

```quark
class Counter(start)
    fn _init(start)
        let _self.value = start
    fn end

    public fn increase(amount)
        let _self.value = math _self.value + amount
        return _self.value
    fn end

    public fn current()
        return _self.value
    fn end
class end

let counter = Counter(10)
call counter.increase(5)
print call counter.current()
print type counter
```

Objects support field reads, field assignment, indexed fields, and method calls. Object type display identifies the Quark class.

## Loops and traversal

`go loop` repeats while its condition is true. `game loop` remains an alias.

```quark
let n = 1
go loop n <= 5
    print n
    let n = math n + 1
loop end
```

Use `break` to leave the nearest loop and `continue` to skip to its next iteration.

Numeric traversal:

```quark
traverse i=0, i<5 i+=1
    print i
traverse end
```

Vector traversal:

```quark
let names = ["Ada", "Grace", "Edsger"]
traverse name : names
    print name
traverse end
```

## Modules and imports

Quark can load `.qk` and `.qm` modules. Module functions are called through their namespace, and only public functions are available through qualified calls.

```quark
import geometry
let area = call geometry::circle_area(3)
print area
```

A module can keep helper functions private and expose only its intended public interface. The interpreter also supports language-bridge imports such as `import cpp::helpers`, which translates a supported source file before loading its functions.

## The distinctive Quark toolset

This is where Quark deliberately goes beyond a minimal scripting syntax.

### `test` — structural checks and smoke testing

```quark
test program.qk
test local calculate
```

`test` checks source structure, loads declarations, and runs bounded deterministic smoke probes where possible. It reports observed execution information, including the slowest tested runtime. This is useful feedback, not a proof of correctness or a mathematically guaranteed worst-case complexity measurement. Test code can still have side effects if it calls code that performs them.

### `translate` — Include-Or-Skip source translation

```quark
translate[code] solution.cpp
translate[run] solution.cpp
translate solution.cpp
```

- `translate[code]` displays translated Quark source.
- `translate[run]` translates and executes it.
- Bare `translate` displays the translation and then runs it.

The translator uses an **Include-Or-Skip** approach: it converts constructs it recognizes and skips unsupported constructs when partial conversion would be misleading or unsafe. It supports a subset of C, C++, Java, Python, JavaScript, and Rust syntax. It is not a complete compiler for those languages. Complex templates, pointers, arbitrary class systems, and advanced control flow may not translate.

### `bypass` — deliberate runtime overrides

`bypass` changes selected interpreter behaviours for the current session or a single statement. It is intended for controlled experimentation and compatibility, not for concealing bugs.

Examples:

```quark
bypass::error
bypass::error off
bypass::warning(vector)
bypass::input(line)
bypass::input(highlight)
bypass::underscorefn(print)
bypass::underscorefn off
```

Diagnostic bypasses can suppress all errors or warnings of a level, or only a chosen category. Input bypasses can select line, terminal-token, or string input modes and enable input highlighting. Underscore-function bypasses restore original keyword behaviour after a custom keyword override has been activated.

A bypass can also be applied to one statement:

```quark
bypass::error(math) math 10 / 0
```

Use `off` or `reset` to restore normal reporting. Suppressing diagnostics does not repair the underlying problem.

### `error` and `warning` — diagnostics from your own programs

Programs can emit their own diagnostic messages:

```quark
error "Configuration file is missing"
warning "Using default settings"
```

These are useful for reporting application-level problems in a consistent style. User-authored diagnostics are labelled as unverified; they are not automatically proof that a runtime fault occurred.

### `test`, `translate`, and diagnostics together

A practical development loop is:

1. Write a `.qk` module or program.
2. Run it with `run`.
3. Use `test` to check structure and perform smoke probes.
4. Use `translate[code]` to inspect converted source before running it.
5. Fix errors using the diagnostic category and hint, rather than suppressing the message with `bypass`.

## Input, files, and Python interoperability

Input can be read with a prompt and stored in a variable:

```quark
input "What is your name?" -> name
print "Hello", name
```

`input -> name` reads without a custom prompt. `read input <file>` reads the first token from a file. `bypass::input(line|string|terminal)` selects alternate input modes.

File commands include `read`, `write`, and `append`:

```quark
let contents = read "notes.txt"
write "notes.txt" "Quark notes"
append "notes.txt" "More notes"
```

Quark can also run Python source:

```quark
python print("Hello from Python")
python helper.py
```

Python execution is interoperability, not a sandbox. Python code runs with the permissions of the current user.

## Native mathematics

Quark exposes native mathematical constants and functions through the `native` namespace.

Examples include:

```quark
print native.pi
print native.sqrt(81)
print native.gcd(84, 30)
print native.factorial(5)
print native.clamp(15, 0, 10)
```

The available collection includes trigonometric and inverse trigonometric functions, logarithms, exponentials, rounding, GCD/LCM, factorial, combinations/permutations, `hypot`, finite/NaN checks, and helpers such as `abs`, `min`, `max`, `sum`, `prod`, `clamp`, `sign`, and `lerp`.

## Example programs

### 1. Number classifier

```quark
input "Enter an integer: " -> number
if number % 2 == 0 then print "Even"
if number % 2 != 0 then print "Odd"
if number > 0 then print "Positive"
if number < 0 then print "Negative"
if number == 0 then print "Zero"
```

### 2. Vector statistics

```quark
let marks = [78, 91, 84, 67, 95]
let total = 0
traverse mark : marks
    let total = math total + mark
traverse end
let average = math total / marks.size
marks.sort
print "Sorted marks:", marks
print "Average:", average
print "Lowest:", marks(0)
print "Highest:", marks(4)
```

### 3. Function-based calculator

```quark
fn add(a, b)
    return math a + b
fn end

fn multiply(a, b)
    return math a * b
fn end

let x = 12
let y = 8
print "Sum:", call add(x, y)
print "Product:", call multiply(x, y)
```

### 4. Simple class-based account

```quark
class Account(owner, opening_balance)
    fn _init(owner, opening_balance)
        let _self.owner = owner
        let _self.balance = opening_balance
    fn end

    public fn deposit(amount)
        let _self.balance = math _self.balance + amount
        return _self.balance
    fn end

    public fn show()
        print _self.owner, _self.balance
    fn end
class end

let account = Account("Ada", 500)
call account.deposit(125)
call account.show()
```

## Diagnostics and troubleshooting

Quark diagnostics aim to show a source location, error category, explanation, hint, and documentation reference. Categories include syntax, math, name, type, vector, static, audio, file, input, function, import, runtime, performance, and general errors.

Common checks:

- **Undefined name:** verify that the variable or function has been declared and that its spelling and case match.
- **Index error:** indices are zero-based; use `vector(index)` or `string(index)`.
- **Vector operation error:** check that the operation is supported by the vector's mode and that the index exists.
- **Private module function:** expose a function with `public fn` before calling it through `module::function`.
- **Translation mismatch:** inspect the output with `translate[code]`; unsupported source constructs may be skipped.
- **Unexpectedly missing diagnostics:** check whether a previous `bypass::error` or `bypass::warning` setting is still active.

Use `help` and `syntax` inside the shell for the interpreter's built-in command and syntax references.

---

**Quark 6.0** — A Structured, Extensible Programming Environment.
