# Quark 6.0

### Maximum Creativity.

**A language that doesn't just let you write programs. It lets you shape the way you write them.**

Most programming languages ask you to learn their vocabulary, accept their habits, and fit your ideas into the rules they have already chosen. Quark starts with a different invitation: learn the language, understand its machinery, and then make parts of that machinery your own.

Quark is an interpreted, command-oriented programming language with an interactive shell, compact data structures, functions, classes, modules, diagnostics, testing tools, and source translation. Its personality comes from more than its syntax. Quark gives you ways to redefine command behaviour for a session, build your own command experiences, keep code organised into modules, inspect programs, and experiment without needing to leave the language.

It is deliberately approachable, but it is not trying to be ordinary. **Quark is a playground for people who want to create—not merely comply.**

> Quark 6.0 is an evolving language project. Its interpreter is written in Python; it is not a native-code compiler. The `python` command executes Python with the current user's permissions. Only run code you trust.

---

## The first few seconds

Run the interpreter:

```powershell
py QuarkInterpreter6.0.py
```

The interactive prompt is `>>>`. Type `help` for the command reference, `syntax` for the language guide, and `exit` or `stop` to leave the shell. To execute a saved Quark file from the shell, use `run filename.qk`.

Every new shell session begins with two useful names already available:

```quark
print version
print controlVariable
let controlVariable = 7
print controlVariable
```

`version` is the read-only version string. `controlVariable` is a mutable session variable reset to `0` whenever the shell starts again.

## A language that reads like an instruction

Quark favours visible intent. You assign with `let`, display with `print`, calculate with `math`, ask with `input`, and call a function with `call`.

```quark
let name = "Ada"
let first = 12
let second = 8
let answer = math first * second

print "Hello", name
print "The answer is", answer
input "What should we build next?" -> idea
print "Excellent idea:", idea
```

The syntax is intentionally direct: the command tells you what kind of action is happening. Strings use single or double quotes. `#` begins a comment. Values include integers, floating-point numbers, strings, booleans, `none`, vectors, hashmaps, and class instances.

## The unusual part: Quark can bend its own vocabulary

This is one of Quark's defining ideas.

In most languages, `print` means `print` because the language designers say so. You can wrap it, replace it with a helper, or build another function—but the original command remains part of the language's fixed vocabulary.

Quark lets you override command-form keywords with specially named functions: **underscore functions**. Define a function named `_<keyword>` and Quark can route that command's ordinary command-form use through your function. The underscore is the signal: this function is not merely named after a command; it is designed to customise that command.

### A command of your own

```quark
fn print_case
    fn _print(_text)
        print "[QUARK]", _text
    fn end
fn end

# Defining the setup function does not activate the override.
call print_case

# The nested underscore function is now registered.
print Hello from my own command language!
```

The final `print` uses the custom command behaviour. The original command can be restored with `bypass::underscorefn(print)`. Use `bypass::underscorefn` to restore all original keyword meanings, or `bypass::underscorefn off` to allow underscore overrides again.

### Why the `_text` parameter matters

Underscore functions can receive command-style arguments. Ordinary parameters consume one command token. The special parameter `_text` captures the remaining command text, while leaving enough trailing tokens for parameters that follow it. That means you can create commands that feel natural to type rather than forcing every interaction into a long function-call expression.

```quark
fn command_case
    fn _announce(_text)
        print "ANNOUNCEMENT:", _text
    fn end
fn end

call command_case
announce The experiment is ready!
```

Parameter order is meaningful: `_text` gathers the remaining text except for tokens reserved for later parameters.

### The case/setup function

The parent function is the *case* or *setup* function. It contains the nested underscore function. Declaring the parent only defines the setup; calling it executes the nested declaration and activates the override. This gives you control over when a custom command becomes part of the current session.

An underscore override changes the matching command's command-form behaviour. It does not rename the keyword, rewrite ordinary function calls, or change identifier casing. Command keywords are conventionally written in lowercase; identifiers and function names are case-sensitive (`value` and `Value` are different names).

### Make the original command available again

```quark
bypass::underscorefn(print)   # Restore original print
bypass::underscorefn          # Restore all original keyword meanings
bypass::underscorefn off      # Re-enable underscore overrides
```

This is more than syntactic decoration. It makes Quark a language you can experiment with at the command level: build a personal command vocabulary, create domain-specific mini-languages, or make a shell behave the way your project needs it to behave.

## Expressions, conditions, and decisions

Use `math` for arithmetic:

```quark
let total = math 12 * 3 + 4
let remainder = math 17 % 5
let power = math 2 ** 8
print total, remainder, power
```

Arithmetic operators: `+ - * / // % **`  
Comparisons: `== != < <= > >=`  
Boolean operators: `and or not`

```quark
if total >= 40 then print "large total"
if remainder == 2 and power > 100 then print "both conditions hold"
```

Ordinary Quark arithmetic uses a restricted expression evaluator rather than unrestricted Python `eval`.

## Vectors: two ways to hold a sequence

Quark gives vectors two personalities:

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

Depending on the vector mode and operation, useful methods include `push`, `pop`, `peek`, `size`, `min`, `max`, `sort`, `front`, `back`, `push_front`, and `pop_back`. Stack `pop` and `peek` use the end; queue `pop` and `peek` use the front.

### Parentheses are the way in

Quark uses parentheses for indexing. The expression inside the parentheses is evaluated, so an index can be a number or a variable. Indexing starts at zero and can be chained.

```quark
let values = [10, 20, 30]
let n = 1
print values(n)       # 20

let words = ["Quark", "Python"]
print words(0)(2)     # 'a' — character 2 of the first string
```

Strings can be indexed too. Use `values(index)`, not `values[index]`; square brackets create vector literals.

You can update an existing vector element with parenthesized indexing:

```quark
let values = [5, 10, 15]
let position = 1
let values(position) = 99
print values
```

## Hashmaps: structured information without ceremony

Hashmaps use `<key:value>` syntax and preserve insertion order.

```quark
let profile = <"name":"Ada", "score":42>
print profile("name")
profile.push("level":2)
profile.remove("score")
print profile
```

Operations include `push`, `insert`, `remove`, `find`, `count`, and `sort`. `map("key")` retrieves a value by key; `map(index)` accesses an entry by insertion position. Vectors and maps can contain nested vectors, maps, and objects, and can be indexed in chains.

## Functions: give an idea a name

Functions keep repeated logic in one place. They are private by default; use `public fn` when a function should be callable through a module namespace.

```quark
public fn square(number)
    return math number * number
fn end

let answer = call square(9)
print answer
```

Call a function with `call name(arguments)`, or use `call name` for a function with no arguments. `return` sends a result back to the caller. `return type <type>` can attach derived-type metadata to a returned value.

```quark
fn describe(value)
    print "The value is", value
    return value
fn end

let saved = call describe(25)
```

## Classes: give your data behaviour

Quark supports classes, constructors, instance fields, and methods. `_init` is the constructor. `_self` refers to the current instance inside a method. Methods are private unless declared `public`.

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

Objects support field reads, field assignment, indexed fields, and method calls. The `type` command identifies the Quark class of an instance.

## Loops and traversal: let repetition do the work

```quark
let n = 1
go loop n <= 5
    print n
    let n = math n + 1
loop end
```

`game loop` is also accepted. `break` exits the nearest loop; `continue` skips to its next iteration.

Traverse a numeric range:

```quark
traverse i=0, i<5 i+=1
    print i
traverse end
```

Or visit the elements of a vector:

```quark
let names = ["Ada", "Grace", "Edsger"]
traverse name : names
    print name
traverse end
```

## Modules: keep your ideas organised

Modules let you place reusable functions in `.qk` or `.qm` files. Import a module and call its public functions through the module namespace:

```quark
import geometry
let area = call geometry::circle_area(3)
print area
```

A module can keep helper functions private and expose only its intended public interface. The `::` operator is Quark's scope-access operator: it makes the origin of a qualified function explicit.

Quark's language-bridge imports can translate supported source files before loading their functions:

```quark
import cpp::helpers
```

This looks for `helpers.cpp`, translates the supported subset, and loads the resulting functions under the `helpers` namespace.

### Selective imports

The concise forms `import module::function` and `import module::*` are the natural selective-import interface: the first requests one function, while the second requests the module's public functions for unqualified use. **These forms are not implemented in the interpreter build documented here yet.** Until that support is added, use `import module` followed by `call module::function(...)`. This distinction is intentional: documentation should describe the language honestly, not promise syntax the runtime cannot execute.

## The Quark workshop: tools that help you build

Quark's identity is not only its language syntax. It also includes tools that let you inspect, test, adapt, and connect your work.

### `test`: ask your program to prove a little more

```quark
test program.qk
test local calculate
```

The test command checks source structure, loads declarations, and runs bounded deterministic smoke probes where possible. It can report observed execution information, including the slowest tested runtime. That is useful feedback—not a proof of correctness and not a mathematically guaranteed worst-case complexity measurement. Test code may still have side effects if it calls code that performs them.

### `translate`: bring ideas across languages

```quark
translate[code] solution.cpp
translate[run] solution.cpp
translate solution.cpp
```

Quark's Include-Or-Skip translation approach converts constructs it recognises and skips unsupported constructs when partial conversion would be misleading. Supported source families include C, C++, Java, Python, JavaScript, and Rust, but each translator handles only a subset of its language. It is not a complete compiler. Inspect the result with `translate[code]` before relying on it; complex templates, pointers, arbitrary class systems, and advanced control flow may not translate.

- `translate[code]` displays translated Quark source.
- `translate[run]` translates and executes it.
- Bare `translate` displays the translation and then runs it.

### `bypass`: experiment with the runtime deliberately

`bypass` lets you change selected interpreter behaviour for the current session or for one statement. It is a control panel, not a bug eraser.

```quark
bypass::error
bypass::error off
bypass::warning(vector)
bypass::input(line)
bypass::input(highlight)
bypass::underscorefn(print)
```

Diagnostic bypasses can suppress all errors or warnings of a level, or a selected category. Input bypasses can choose line, terminal-token, or string input modes and enable input highlighting. `bypass::underscorefn` controls whether custom underscore keyword functions are active. A bypass can also apply to one statement:

```quark
bypass::error(math) math 10 / 0
```

Use `off` or `reset` to restore normal reporting. Suppressing a diagnostic does not fix the underlying problem.

### `error` and `warning`: let your programs speak clearly

Your own programs can report problems and unusual conditions using Quark's diagnostic style:

```quark
if score < 0 then warning "A negative score was supplied"
if config_missing then error "Configuration file is missing"
```

User-authored diagnostics are labelled as unverified. They are messages emitted by your program, not automatic proof that a runtime fault occurred.

## A few more tools in the box

### Input and files

```quark
input "What is your name?" -> name
print "Hello", name

let contents = read "notes.txt"
write "notes.txt" "Quark notes"
append "notes.txt" "More notes"
```

`input -> name` reads without a custom prompt. `read input <file>` reads the first token from a file. `bypass::input(line|string|terminal)` selects alternate input modes.

### Native mathematics

Quark exposes mathematical constants and functions through `native`:

```quark
print native.pi
print native.sqrt(81)
print native.gcd(84, 30)
print native.factorial(5)
print native.clamp(15, 0, 10)
```

The collection includes trigonometric and inverse trigonometric functions, logarithms, exponentials, rounding, GCD/LCM, factorial, combinations/permutations, `hypot`, finite/NaN checks, and helpers such as `abs`, `min`, `max`, `sum`, `prod`, `clamp`, `sign`, and `lerp`.

### Python interoperability

When you need Python, Quark can hand it the task:

```quark
python print("Hello from Python")
python helper.py
```

This is interoperability, not a sandbox. Python code runs with the permissions of the current user.

## Small programs, big possibilities

### 1. A number explorer

```quark
input "Enter an integer:" -> number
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

### 3. A function-powered calculator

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

### 4. A tiny class-based account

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

### 5. Your own command vocabulary

```quark
fn greeting_case
    fn _hello(_text)
        print "Hello,", _text
    fn end
fn end

call greeting_case
hello Quark creator
```

The last example is the heart of Quark's custom-command idea: your program can introduce a command that feels native to the language session.

## When something goes wrong

Quark diagnostics aim to provide a source location, category, explanation, hint, and documentation reference. Categories include syntax, math, name, type, vector, static, audio, file, input, function, import, runtime, performance, and general errors.

- **Undefined name:** check that the variable or function exists and that its spelling and case match.
- **Index error:** indices start at zero; use `vector(index)` or `string(index)`.
- **Vector operation error:** check that the operation is supported by the vector's mode and that the target exists.
- **Private module function:** expose a function with `public fn` before calling it through `module::function`.
- **Translation mismatch:** inspect the result with `translate[code]`; unsupported constructs may be skipped.
- **Missing diagnostics:** check whether a previous `bypass::error` or `bypass::warning` setting is still active.

Use `help` and `syntax` inside the shell for the built-in command and syntax references.

---

## Why Quark?

Because a programming language can be more than a set of rules you memorise.

It can be a place to try an idea, reshape a command, build a tool, translate a fragment from another language, test a function, design a data structure, or make a tiny world that behaves exactly the way you imagined. It can be strict when you need structure and playful when you want to experiment. It can feel like a language you use—and, increasingly, a language you make your own.

Quark does not ask you to stop being creative to become a programmer. It gives that creativity somewhere to go.

**Quark 6.0 — Maximum Creativity.**
