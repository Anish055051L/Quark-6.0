# Quark 6.0

Quark is a small, command-oriented programming language with variables, vectors, hashmaps, functions, classes, loops, modules, diagnostics, and an interactive shell. This README is a compact introduction to the interpreter and the bundled standard-library (STL) modules.

## 1. Run Quark

Run the interpreter with Python:

```bash
python QuarkInterpreter6.0.py
```

The interactive prompt is `>>>`. Enter `help` for the command reference and `syntax` for the language guide. A `.qk` source file can be run with `run filename.qk`.

## 2. Built-in session variables

- `version` — read-only string containing `6.0`.
- `controlVariable` — mutable variable initialized to `0` every time a new Quark shell session starts. Programs may use it as a general-purpose control/state flag.

Example:

```quark
print version
print controlVariable
let controlVariable = 1
print controlVariable
```

`controlVariable` is not a reserved keyword; it is an ordinary pre-created variable. Its value is reset on the next shell boot.

## 3. Basic syntax

### Variables and values

```quark
let name = "Quark"
let count = 10
let active = true
let items = [4, 2, 8]       # stack-mode vector
let queue = {}              # queue-mode vector
let person = <"name":"Ada", "age":16>
print name, count, active
```

Identifiers start with a letter or `_`, may contain digits and `_`, and are case-sensitive. Strings may use single or double quotes. `#` begins a comment line. Values include strings, numbers, booleans, `none`, vectors, hashmaps, and objects.

### Math and operators

```quark
let total = math 12 * 3 + 4
let remainder = math 17 % 5
if total >= 40 and remainder == 2 then print "yes"
```

Arithmetic: `+ - * / // % **`  
Comparisons: `== != < <= > >=`  
Boolean operators: `and or not`  
Use parentheses for grouping. `math` evaluates an expression; it does not print it automatically.

### Printing and input

```quark
print "Hello", name
input "Your age?" -> age
```

`input -> name` reads input without a prompt. `to_string(value)` and `to_int(value)` convert values.

### Vectors

`[]` creates a stack-mode vector; `{}` creates a queue-mode vector.

```quark
let values = [8, 3, 5]
values.push(2)
values.sort
print values.peek
print values.pop
```

Common operations include `push`, `pop`, `peek`, `insert`, `remove`, `find`, `count`, `sort`, `front`, `back`, and `size` (availability depends on the operation/mode). Stack `pop`/`peek` use the end; queue `pop`/`peek` use the front. Vector indexing uses `values(index)`.

### Hashmaps

Hashmaps use `<key:value>` syntax and preserve insertion order:

```quark
let user = <"name":"Ada", "score":42>
print user("name")
user.push("level":2)
user.remove("score")
```

Use `map("key")` for key access and `map(index)` for insertion-position access. Nested vectors/maps can be indexed in chains such as `data(0)(2)`.

### Conditions and loops

```quark
if count > 5 then print "large"

go loop count > 0
    print count
    let count = math count - 1
loop end

traverse i=0, i<5, i+=1
    print i
traverse end
```

A collection loop is also supported:

```quark
traverse item : items
    print item
traverse end
```

Use `break` to leave the nearest loop and `continue` to move to its next iteration. `game loop` is an alias for `go loop`.

### Functions

```quark
fn square(n)
    return math n * n
fn end

let answer = call square(6)
print answer
```

Use `public fn` for a function intended to be called through a module. Functions end with `fn end`; return values use `return`.

### Classes

```quark
class Point
    fn _init(x, y)
        let _self.x = x
        let _self.y = y
    fn end

    public fn show
        print _self.x, _self.y
    fn end
class end

let p = Point(3, 4)
call p.show()
```

`_init` is the constructor. Instance fields are accessed through `_self.field` inside methods.

### Modules and scope

`::` qualifies a function inside a module or scope:

```quark
import string
let shout = call string::upper("hello")
print shout
```

Module-qualified calls require the target function to be public. `import` loads a module; the module file must be available through Quark's module search rules.

### Files, scripts, and shell commands

```quark
write "notes.txt" "Hello\n"
let contents = read "notes.txt"
print contents
```

The shell also supports `script name` ... `script end`, `run local name`, `run name`, `test file.qk`, `list`, `clear`, `time`, `version`, `stop`, and `exit`. `shell <command text>` executes Quark command text; it is not an operating-system command prompt.

## 4. Diagnostics, types, and translation

- `help` — command reference.
- `syntax` — expanded syntax guide.
- `error message` / `warning message` — emit user-authored diagnostics.
- `bypass::warning(category)` and related bypass controls suppress selected diagnostic output; they do not turn off validation.
- `static name` makes a variable static; `bypass::static(name)` removes that restriction.
- `let type item = int` declares an explicit type; `bypass::type(name)` registers a session-only derived type.
- `translate[code] file` translates supported C, C++, Java, Python, JavaScript, or Rust constructs. Translation uses the **Include-Or-Skip Technique**: it converts supported constructs and skips unsafe or unsupported sections. Review the generated comments and output; it is not a complete compiler or a guarantee of equivalent behavior.

## 5. Bundled STL modules (`quark6.0stl.qk`)

The uploaded STL bundle contains four modules. The module headers below identify them by simple module number; the old `M-... / S-... / W-...` release tags have been removed.

### Module 1 — Vector

Utilities for vector-like collections:

| Function | Purpose |
|---|---|
| `find(vec, target)` | Index of the first matching item, or `-1`. |
| `stack_reverse(vec)` | Returns a reversed vector using stack operations. |
| `queue_reverse(vec)` | Reverses a queue-mode vector through a temporary stack. |
| `contains(vec, target)` | Returns whether the target exists. |
| `copy(vec)` | Returns the supplied vector value. |
| `lower_bound(vec, target)` | First index whose item is at least the target, or `-1`. |
| `upper_bound(vec, target)` | First index whose item is greater than the target, or `-1`. |
| `remove(vec, target)` | Returns a new vector with matching target items omitted. |
| `insert(vec, value, index)` | Returns a new vector with `value` inserted at `index`. |
| `help()` | Prints the vector-module function list. |

The bound-search functions scan from left to right; use a sorted vector if you want the conventional lower/upper-bound meaning.

### Module 2 — String

Wrappers around Quark's native string functions:

`upper`, `lower`, `length`, `reverse`, `contains`, `starts_with`, `ends_with`, `replace`, `trim`, `ltrim`, `rtrim`, `split`, `join`, `find`, `substring`, `repeat`, and `help`.

Example:

```quark
import string
print call string::upper("quark")
print call string::replace("red blue", "blue", "green")
```

### Module 3 — Math

Wrappers around native mathematical functions:

`sqrt`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`, `sinh`, `cosh`, `tanh`, `log`, `log10`, `log2`, `exp`, `pow`, `floor`, `ceil`, `fabs`, `factorial`, `gcd`, `degrees`, and `radians`.

Constants: `pi`, `tau`, `inf`, and `e`. `help()` prints the module reference.

Example:

```quark
import math
print call math::sqrt(81)
print call math::gcd(24, 36)
```

### Module 4 — Char

A small derived-character utility module:

- `assign(char1)` checks the supplied value against the module's listed ASCII alphabetic characters. If accepted, it returns the `char` type marker and the character value; otherwise it raises an error.
- `ischar(char1)` returns `true` for a listed uppercase or lowercase English letter and `false` otherwise.

The current character set is A–Z and a–z; digits, spaces, and punctuation are not included.

## 6. Important notes

- The STL file is a bundle of Quark source modules; it is not a Python package and is not automatically installed by this README.
- The Math and String modules depend on native functions provided by the interpreter.
- Keep the STL file in a location where Quark's module loader can find it, or split/copy the module sections into the module files expected by your project setup.
- The interpreter's translator supports only a subset of each source language. Always inspect translated code before relying on it.
