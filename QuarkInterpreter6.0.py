# QUARK 6.0 — Classes, Diagnostics, Testing + Include-Or-Skip Translation

import os
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import random
import time
import sys
import re
import ast
import operator
import math as _math_native
import copy
import builtins
import contextlib
import io
import json
import urllib.request
import urllib.error
from typing import Any

# Optional Gemini translation. Keep this empty in public distributions; set it
# locally or provide QUARK_GEMINI_API_KEY in the environment.
GEMINI_API_KEY = ""
GEMINI_MODEL = "gemini-3.8-flash"

# Audio is optional. Some systems have pygame installed but no usable audio
# device; that must not prevent the Quark shell from starting.
try:
    import pygame
    pygame.mixer.init()
    HAS_PYGAME = True
except Exception:
    HAS_PYGAME = False

QUARK_VERSION = "6.0"
variables = {}
GLOBAL_SCOPE = variables
GLOBAL_UNIFIED = False
ACTIVE_GLOBAL_NAMES = set()
IMPORTED_VARIABLES = set()
MODULE_VARIABLES = {}
IMPORTED_FUNCTION_ALIASES = {}
# Derived Quark types are metadata separate from Python/Quark value types.
DERIVED_TYPES = set()
VARIABLE_DERIVED_TYPES = {}
DECLARED_TYPES = {}
LAST_CALL_DERIVED_TYPE = None
functions = {}
CLASS_DEFINITIONS = {}
function_visibility = {}
function_parameters = {}
CURRENT_MODULE = None
LAST_CALL_RESULT = None
LAST_STATEMENT_RESULT = None
PYTHON_GLOBALS = {"__name__": "__quark_python__"}

class QuarkObject:
    """A Quark class instance with dynamic instance attributes."""
    def __init__(self, class_name, initial_fields=None):
        self.__dict__["_quark_class_name"] = class_name
        self.__dict__["_quark_fields"] = copy.deepcopy(initial_fields or {})
    def __getattr__(self, name):
        fields = self.__dict__.get("_quark_fields", {})
        if name in fields:
            return fields[name]
        raise AttributeError(f"object {self.__dict__.get('_quark_class_name', 'Unknown')} has no field '{name}'")
    def __setattr__(self, name, value):
        if name.startswith("_quark_"):
            self.__dict__[name] = value
        else:
            self.__dict__.setdefault("_quark_fields", {})[name] = value
    def __repr__(self):
        return f"<object {self.__dict__.get('_quark_class_name', 'Unknown')}>"


class _FunctionReturnSignal:
    """Return value plus optional Quark-derived type metadata."""
    def __init__(self, value, derived_type=None):
        self.value = value
        self.derived_type = derived_type


class _LoopControlSignal:
    """Internal signal used to transfer break/continue to the nearest loop."""
    def __init__(self, kind):
        self.kind = kind


class _FunctionBreakSignal:
    """Internal signal: break outside a loop terminates the active function."""
    pass


FUNCTION_BODY_DEPTH = 0
LOOP_CONTEXT_DEPTH = 0
ACTIVE_RETURN_STATE = None

# Diagnostic/bypass state is scoped to the statement currently being executed.
ACTIVE_BYPASS = set()
GLOBAL_BYPASS = set()
STATIC_VARIABLES = {"version"}
# Built-in, read-only version value: available to expressions and `print version`.
variables["version"] = QUARK_VERSION
# Session control variable: mutable during a run, reset whenever the shell boots.
variables["controlVariable"] = 0
SCRIPT_STORE = {}
SCRIPT_MODE_NAME = None
SCRIPT_MODE_BUFFER = []
CURRENT_SOURCE_LINE = None
CURRENT_SOURCE_NUMBER = None
CURRENT_SOURCE_FILE = "<stdin>"
_USER_DIAGNOSTIC_OVERRIDE = None
RANDOM_OVERRIDE = None
OVERRIDE_EXECUTION_DEPTH = 0
TEST_EXECUTION_BUDGET = None
UNDERSCORE_FN_BYPASS_ALL = False
UNDERSCORE_FN_BYPASS = set()
INPUT_HIGHLIGHT_DEFAULT = False
ACTIVE_READ_INPUT_MODE = "word"
ERROR_COUNT = 0
WARNING_COUNT = 0
MAX_EXPRESSION_LENGTH = 4096
MAX_AST_NODES = 512
MAX_INTEGER_BITS = 100_000

ERROR_CATEGORIES = {
    "syntax", "math", "name", "type", "vector", "static", "audio", "file",
    "input", "function", "import", "runtime", "performance", "general", "unverified",
    "module", "scope", "argument", "index", "loop", "return", "security", "resource", "encoding"
}
WARNING_CATEGORIES = {"datatype", "performance", "vector", "general", "unverified", "deprecated", "compatibility", "resource", "style", "module", "security"}


def _diagnostic_category(message):
    """Classify only the diagnostic's first line, never documentation text."""
    if _USER_DIAGNOSTIC_OVERRIDE:
        return _USER_DIAGNOSTIC_OVERRIDE
    first_line = str(message).splitlines()[0].lower().strip() if str(message).splitlines() else ""
    lower = first_line
    if lower.startswith("datatype warning:"):
        return "warning", "datatype"
    if lower.startswith("performance warning:"):
        return "warning", "performance"
    if lower.startswith("vector warning:"):
        return "warning", "vector"
    for warning_prefix, warning_category in (
        ("deprecated warning:", "deprecated"), ("compatibility warning:", "compatibility"),
        ("resource warning:", "resource"), ("style warning:", "style"),
        ("module warning:", "module"), ("security warning:", "security"),
    ):
        if lower.startswith(warning_prefix):
            return "warning", warning_category
    if lower.startswith("warning:") or lower.startswith("input warning:"):
        return "warning", "general"
    if lower.startswith(("class error:", "class syntax error:", "class assignment error:", "class access error:")):
        return "error", "class"
    for error_prefix, error_category in (
        ("module error:", "module"), ("scope error:", "scope"),
        ("argument error:", "argument"), ("index error:", "index"),
        ("loop error:", "loop"), ("return error:", "return"),
        ("security error:", "security"), ("resource error:", "resource"),
        ("encoding error:", "encoding"),
    ):
        if lower.startswith(error_prefix):
            return "error", error_category
    if lower.startswith("static error:"):
        return "error", "static"
    if lower.startswith("math error:"):
        return "error", "math"
    if lower.startswith("vector error:") or lower.startswith("vector index error:") or lower.startswith("valid vector"):
        return "error", "vector"
    if "variable '" in lower and ("not found" in lower or "not defined" in lower):
        return "error", "name"
    if "typeerror" in lower or lower.startswith("type error:") or "type mismatch" in lower:
        return "error", "type"
    if lower.startswith("audio error:"):
        return "error", "audio"
    if lower.startswith("file error:") or lower.startswith("read error:") or lower.startswith("write error:"):
        return "error", "file"
    if "function" in lower and "error:" in lower:
        return "error", "function"
    if lower.startswith("import error:") or ("module '" in lower and "not found" in lower):
        return "error", "import"
    if "does not exist" in lower:
        return "error", "file"
    if lower.startswith("input error:") or (lower.startswith("input ") and "must be" in lower):
        return "error", "input"
    if lower.startswith(("random error:", "condition error:", "syntax error:", "usage:", "invalid variable", "unknown command:")):
        return "error", "syntax"
    if lower.startswith("runtime error:"):
        return "error", "runtime"
    if lower.startswith("error:") or lower.startswith("error "):
        return "error", "general"
    return None, None


def _guess_error_column(message, source_line):
    """Return a best-effort 1-based source column for a diagnostic."""
    if not source_line:
        return 1
    lower = message.lower()

    # If the diagnostic names a variable/vector, point at that identifier.
    for quoted in re.findall(r"['\"]([A-Za-z_]\w*)['\"]", message):
        match = re.search(rf"\b{re.escape(quoted)}\b", source_line)
        if match:
            return match.start() + 1

    if "division by zero" in lower or "zero division" in lower:
        for operator_text in ("/", "%", "//"):
            pos = source_line.find(operator_text)
            if pos >= 0:
                return pos + 1

    if "random" in lower and "random " in source_line:
        return source_line.find("random ") + len("random ") + 1

    return max(1, len(source_line) - len(source_line.lstrip()) + 1)


def _diagnostic_hint(category, message):
    """Small, actionable hints for common Quark errors."""
    lower = message.lower()
    if category == "math":
        if "division by zero" in lower:
            return "The divisor is zero. Check the expression around '/' or '%'."
        return "Check the operands, operators, and variable values in this expression."
    if category == "name":
        return "Check spelling and make sure the variable or function is defined before use."
    if category == "vector":
        if "empty" in lower:
            return "This operation needs at least one element in the vector."
        return "Check that the vector exists and that its index or operation is valid."
    if category == "static":
        return "This variable is frozen; use bypass::static(name) only when you intend to unfreeze it."
    if category == "type":
        return "Check that the values have compatible data types for this operation."
    if category == "class":
        return "Check the class declaration, constructor, field name, and method visibility."
    if category == "file":
        return "Check the file path, current working directory, and file permissions."
    if category == "function":
        return "Check the function name, visibility, parameter count, and argument values."
    if category == "syntax":
        return "Check the command spelling and required argument format; use help for examples."
    if category == "input":
        return "Check the input destination and the syntax of the input command."
    if category == "audio":
        return "Check that audio support is available and the audio file can be opened."
    return "Review this statement and the diagnostic message above."


def qprint(*args, **kwargs):
    """Print output, filter diagnostics, and show Quark Diagnostic source context."""
    global ERROR_COUNT, WARNING_COUNT
    sep = kwargs.get("sep", " ")
    message = sep.join(str(a) for a in args)
    level, category = _diagnostic_category(message)
    stream = kwargs.get("file", sys.stdout)
    show_context = bool(
        level == "error" and category != "unverified"
        and CURRENT_SOURCE_NUMBER is not None and CURRENT_SOURCE_LINE
    )
    if level == "error" and category != "unverified":
        detail = re.sub(r"\s*//Found By Quark Diagnostic!?$", "", message, flags=re.I).strip()
        detail = re.sub(r"^[A-Za-z ]+Error:\s*", "", detail)
        column = _guess_error_column(message, CURRENT_SOURCE_LINE) if show_context else None
        location = f"Line: {CURRENT_SOURCE_NUMBER}  Col: {column}, " if show_context else ""
        message = f"{location}({category.replace('_', ' ').title()}Error) {detail}"
        hint = _diagnostic_hint(category, detail)
        if category == "vector" and "append" in detail.lower():
            hint = "Did you mean push(value)? Quark vectors use push(value) to append an element."
        message += f"\n  Hint: {hint}\n  Reference: QuarkDocs or help() for the relevant command."
        show_context = False

    if level == "error":
        ERROR_COUNT += 1
        if "error:*" in ACTIVE_BYPASS or f"error:{category}" in ACTIVE_BYPASS:
            return
    elif level == "warning":
        WARNING_COUNT += 1
        if "warning:*" in ACTIVE_BYPASS or f"warning:{category}" in ACTIVE_BYPASS:
            return
        if category != "unverified":
            hint_category = category if category in WARNING_CATEGORIES else "general"
            message += f" (Use bypass::warning({hint_category}) or bypass::warning to suppress.)"

    try:
        use_colour = bool(level and hasattr(stream, "isatty") and stream.isatty() and not os.environ.get("NO_COLOR"))
    except Exception:
        use_colour = False
    if use_colour:
        colour = "\033[91m" if level == "error" else "\033[38;5;226m"
        builtins.print(f"{colour}{message}\033[0m", end=kwargs.get("end", "\n"), file=stream, flush=kwargs.get("flush", False))
    elif level:
        builtins.print(message, end=kwargs.get("end", "\n"), file=stream, flush=kwargs.get("flush", False))
    else:
        builtins.print(*args, **kwargs)

    if show_context:
        source = CURRENT_SOURCE_LINE.rstrip("\n")
        column = min(_guess_error_column(message, source), max(1, len(source) + 1))
        token_match = re.search(r"['\"]([A-Za-z_]\w*)['\"]", message)
        token = token_match.group(1) if token_match else (source[column - 1:column].strip() or "<statement>")
        filename = CURRENT_SOURCE_FILE or "<stdin>"
        builtins.print(f"Quark Diagnostic: {category.replace('_', ' ').title()} Error", file=stream)
        builtins.print(f"Location: {filename}", file=stream)
        builtins.print(f"Line: {CURRENT_SOURCE_NUMBER}  Column: {column}  Token: {token}", file=stream)
        builtins.print(f"Details: {_diagnostic_hint(category, message)}", file=stream)


def value_type(value):
    if isinstance(value, bool): return "boolean"
    if isinstance(value, QuarkVector): return f"vector ({value.mode})"
    if isinstance(value, QuarkHashMap): return "hashmap"
    if isinstance(value, QuarkObject):
        fields = value.__dict__.get("_quark_fields", {})
        types = []
        for item in fields.values():
            t = value_type(item)
            t = {"integer": "int", "boolean": "bool"}.get(t, t)
            if t not in types: types.append(t)
        suffix = f" <{', '.join(types)}>" if types else ""
        return f"object {value.__dict__.get('_quark_class_name', 'Unknown').split('::')[-1]}{suffix}"
    if isinstance(value, int): return "integer"
    if isinstance(value, float): return "float"
    if isinstance(value, str): return "string"
    if value is None: return "none"
    return type(value).__name__


def quark_variable_type(name):
    """Return a variable's declared/derived type, falling back to its value type."""
    if name in VARIABLE_DERIVED_TYPES:
        return VARIABLE_DERIVED_TYPES[name]
    if name in DECLARED_TYPES:
        return DECLARED_TYPES[name]
    return value_type(variables[name])


def _safe_input(prompt, timeout=None, audio_file=None, highlight=False):
    """Read a line with an optional timeout; works in a normal terminal on Windows/POSIX."""
    start = time.monotonic()
    audio_started = False
    if audio_file:
        if not HAS_PYGAME:
            raise RuntimeError("pygame is required for bypass::input audio")
        if not os.path.isfile(audio_file):
            raise FileNotFoundError(f"Audio file '{audio_file}' was not found")
        pygame.mixer.music.load(audio_file)
        pygame.mixer.music.play()
        audio_started = True
    try:
        if highlight and timeout is None and HAS_PROMPT_TOOLKIT:
            try:
                highlighted_session = PromptSession(lexer=PygmentsLexer(QuarkLexer), style=session.style if session is not None else None)
                return highlighted_session.prompt(str(prompt) + ("" if str(prompt).endswith(" ") else " "))
            except (EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:
                qprint(f"Input Warning: live highlighting unavailable ({exc}); using plain input.")
        builtins.print(str(prompt) + ("" if str(prompt).endswith(" ") else " "), end="", flush=True)
        if os.name == "nt":
            import msvcrt
            chars = []
            while True:
                if timeout is not None and time.monotonic() - start >= timeout:
                    builtins.print()
                    return None
                if msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if ch in ("\r", "\n"):
                        builtins.print()
                        return "".join(chars)
                    if ch == "\003":
                        raise KeyboardInterrupt
                    if ch == "\b":
                        if chars:
                            chars.pop()
                            builtins.print("\b \b", end="", flush=True)
                    elif ch not in ("\x00", "\xe0"):
                        chars.append(ch)
                        builtins.print(ch, end="", flush=True)
                else:
                    time.sleep(0.02)
        else:
            import select
            while True:
                remaining = None if timeout is None else max(0.0, timeout - (time.monotonic() - start))
                ready, _, _ = select.select([sys.stdin], [], [], min(0.05, remaining) if remaining is not None else 0.05)
                if ready:
                    return sys.stdin.readline().rstrip("\r\n")
                if timeout is not None and remaining <= 0:
                    builtins.print()
                    return None
    finally:
        if audio_started:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass


def _parse_bypass(line):
    """Return (policy, statement, input_options) for a bypass-prefixed statement."""
    match = re.match(r"^bypass::(error|warning)(?:\(([^)]*)\))?\s+(.+)$", line, re.I)
    if match:
        mode, options_text, statement = match.groups()
        mode = mode.lower()
        options = [item.strip().lower() for item in split_print_items(options_text or "") if item.strip()]
        category = next((item for item in options if not item.startswith("message=")), None)
        for item in options:
            if item.startswith("message=") and item.split("=", 1)[1] not in ("none", "show"):
                qprint(f"Bypass Error: unsupported option '{item}'.")
                return set(), "", None
        if category and category not in (ERROR_CATEGORIES if mode == "error" else WARNING_CATEGORIES):
            qprint(f"Bypass Error: unknown {mode} category '{category}'. Use help for valid categories.")
            return set(), "", None
        policy = {f"{mode}:*" if category is None else f"{mode}:{category}"}
        return policy, statement.strip(), None
    match = re.match(r"^bypass::input\((.*?)\)\s+(.+)$", line, re.I)
    if match:
        options_text, statement = match.groups()
        timeout = None
        audio = None
        highlight = False
        options_text = safe_substitute(options_text.strip())
        option_items = [item.strip() for item in split_print_items(options_text) if item.strip()]
        highlight = any(item.lower() == "highlight" for item in option_items)
        options = " ".join(item for item in option_items if item.lower() != "highlight")
        audio_match = re.search(r"\bplay\s+(.+?)(?=\s+wait\s+|$)", options, re.I)
        wait_match = re.search(r"\bwait\s+(.+)$", options, re.I)
        if audio_match:
            audio = parse_literal(audio_match.group(1).strip())
        if wait_match:
            wait_value = wait_match.group(1).strip()
            if re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", wait_value):
                timeout = float(wait_value)
            else:
                wait_file = parse_literal(wait_value)
                if not os.path.isfile(str(wait_file)):
                    qprint(f"Input Error: wait audio file '{wait_file}' does not exist.")
                    return set(), "", None
                if not HAS_PYGAME:
                    qprint("Audio Error: pygame is not installed or available.")
                    return set(), "", None
                timeout = float(pygame.mixer.Sound(str(wait_file)).get_length())
        if timeout is not None and timeout < 0:
            qprint("Input Error: timeout cannot be negative.")
            return set(), "", None
        read_mode = next((item.lower() for item in option_items if item.lower() in {"line", "terminal", "string"}), "word")
        return set(), statement.strip(), {"timeout": timeout, "audio": audio, "highlight": highlight, "read_mode": read_mode}
    return None, line, None


try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.lexers import PygmentsLexer
    from prompt_toolkit.styles import Style
    from pygments.lexer import RegexLexer
    from pygments import token

    class QuarkLexer(RegexLexer):
        name = "Quark"
        aliases = ["quark"]
        tokens = {
            "root": [
                (r"\s+", token.Text),
                (r"#.*$", token.Comment),
                (r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', token.String),
                (
                    r"\b(?:help|syntax|print|version|del|math|let|static|freeze|script|repeat|if|then|game|loop|fn|"
                    r"call|public|private|class|case|global|go|input|type|vector_push|vector_pop|list|time|wait|bypass|break|continue|"
                          r"random|read|run|local|write|append|clear|import|stop|exit|kill|play|error|warning|traverse|return|test|translate)\b",
                    token.Keyword,
                ),
                (r"(?<=fn )_[A-Za-z_]\w*", token.Keyword),
                (r"\b(?:to_string|to_int)\b(?=\s*\()", token.Name.Builtin),
                (r"\b(?:true|false|none)\b", token.Name.Builtin),
                (r"\b\d+(?:\.\d+)?\b", token.Number),
                (r"[+\-*/%=<>!]+", token.Operator),
                (r"\b[A-Za-z_]\w*\b", token.Name.Variable),
                (r".", token.Text),
            ]
        }

    HAS_PROMPT_TOOLKIT = True
except ImportError:
    HAS_PROMPT_TOOLKIT = False
    PromptSession = None
    PygmentsLexer = None
    Style = None
    QuarkLexer = None

def make_session():
    if not HAS_PROMPT_TOOLKIT:
        return None
    try:
        style = Style.from_dict({
            "pygments.keyword": "#FFA500 bold",
            "pygments.name.variable": "#00BFFF bold",
            "pygments.string": "#FFFFFF",
            "pygments.number": "#FFFFFF bold",
            "pygments.name.builtin": "#00BFFF",
            "pygments.comment": "#808080 italic",
            "pygments.operator": "#FF4500",
        })
        return PromptSession(lexer=PygmentsLexer(QuarkLexer), style=style)
    except Exception as exc:
        qprint(f"Warning: syntax highlighting disabled ({exc}).")
        return None

qprint(f"Quark {QUARK_VERSION} | A Structured, Extensible Programming Environment")
qprint("Maximum Creativity")
time.sleep(0.2)
qprint("Initialising Shell...")
time.sleep(0.2)
qprint("Done!")

session = make_session()
running = True

class QuarkVector:
    def __init__(self, elements=(), mode="stack"):
        self.elements = list(elements)
        self.mode = mode.lower()

    def push(self, val):
        self.elements.append(val)

    def pop(self):
        if not self.elements:
            return None
        return self.elements.pop()

    def dequeue(self):
        if not self.elements:
            return None
        return self.elements.pop(0)

    def push_front(self, val):
        self.elements.insert(0, val)

    def pop_back(self):
        if not self.elements:
            return None
        return self.elements.pop()

    def front(self):
        return self.elements[0] if self.elements else None

    def back(self):
        return self.elements[-1] if self.elements else None

    def peek(self):
        if not self.elements:
            return None
        return self.elements[-1] if self.mode == "stack" else self.elements[0]

    def length(self):
        return len(self.elements)

    def __getitem__(self, index):
        return self.elements[index]

    def __setitem__(self, index, val):
        self.elements[index] = val

    def __repr__(self):
        inner = ", ".join(repr(e) if isinstance(e, str) else str(e) for e in self.elements)
        return f"[{inner}]" if self.mode == "stack" else f"{{{inner}}}"

class QuarkHashMap:
    """Insertion-ordered Quark map with positional and key-based access."""
    def __init__(self, entries=None):
        self.data = {}
        for key, value in (entries or []): self.data[key] = value
    def keys(self): return list(self.data.keys())
    def get_index(self, index):
        keys = self.keys()
        if isinstance(index, int):
            return self.data[keys[index]]
        return self.data[index]
    def set_index(self, index, value):
        keys = self.keys()
        key = keys[index] if isinstance(index, int) else index
        if key not in self.data: raise KeyError(key)
        self.data[key] = value
    def push(self, key, value): self.data[key] = value
    def insert(self, key, value, index):
        if key in self.data: del self.data[key]
        pairs = list(self.data.items()); index = max(0, min(int(index), len(pairs)))
        pairs.insert(index, (key, value)); self.data = dict(pairs)
    def remove(self, key): return self.data.pop(key)
    def sort(self): self.data = dict(sorted(self.data.items(), key=lambda pair: str(pair[0])))
    def find(self, key):
        try: return self.keys().index(key)
        except ValueError: return -1
    def count(self, value): return sum(item == value for item in self.data.values())
    def __repr__(self):
        return "<" + ", ".join(f"{k!r}:{v!r}" for k, v in self.data.items()) + ">"


def sanitize_line(text):
    line = str(text).replace("\xa0", " ").strip()
    if line.lower().startswith("go loop"):
        return "game loop" + line[7:]
    return line

def split_print_items(arg):
    items, current = [], []
    depth = 0
    quote = None
    escaped = False

    for char in arg:
        if quote is not None:
            current.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue

        if char in ("'", '"'):
            quote = char
            current.append(char)
        elif char in "([{":
            depth += 1
            current.append(char)
        elif char in ")]}":
            depth = max(0, depth - 1)
            current.append(char)
        elif char == "," and depth == 0:
            items.append("".join(current).strip())
            current = []
        else:
            current.append(char)

    if current or arg.endswith(","):
        items.append("".join(current).strip())
    return items

def parse_literal(val_str):
    val_str = val_str.strip()

    if len(val_str) >= 2 and val_str[0] == val_str[-1] and val_str[0] in ("'", '"'):
        try:
            value = ast.literal_eval(val_str)
            if isinstance(value, str):
                return value
        except (ValueError, SyntaxError):
            return val_str[1:-1]

    if val_str.startswith("[") and val_str.endswith("]"):
        inner = val_str[1:-1].strip()
        if not inner:
            return QuarkVector([], "stack")
        return QuarkVector([parse_literal(x.strip()) for x in split_print_items(inner)], "stack")

    if val_str.startswith("{") and val_str.endswith("}"):
        inner = val_str[1:-1].strip()
        if not inner:
            return QuarkVector([], "queue")
        return QuarkVector([parse_literal(x.strip()) for x in split_print_items(inner)], "queue")

    if val_str.startswith("<") and val_str.endswith(">"):
        inner = val_str[1:-1].strip()
        entries = []
        if inner:
            for item in split_print_items(inner):
                if ":" not in item: raise ValueError("hashmap entries must use key:value")
                key_text, value_text = item.split(":", 1)
                key = parse_literal(key_text.strip())
                if not isinstance(key, (str, int, float, bool)): raise ValueError("hashmap keys must be scalar")
                entries.append((key, parse_literal(value_text.strip())))
        return QuarkHashMap(entries)

    lowered = val_str.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered == "none":
        return None

    try:
        return int(val_str)
    except ValueError:
        pass
    try:
        return float(val_str)
    except ValueError:
        pass
    return val_str

def safe_substitute(text, local_variables=None):
    scope = variables if local_variables is None else local_variables
    strings = []

    def protect(match):
        strings.append(match.group(0))
        return f"__QUARK_STRING_{len(strings) - 1}__"

    protected = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', protect, text)

    def replace_index_chain(match):
        name, chain = match.group(1), match.group(2)
        value = scope.get(name)
        if not isinstance(value, (QuarkVector, QuarkHashMap, list, tuple, str)):
            return match.group(0)
        indexes = re.findall(r"\(([^()]*)\)", chain)
        try:
            for raw_index in indexes:
                index_text = raw_index.strip()
                for string_index, string_value in enumerate(strings):
                    index_text = index_text.replace(f"__QUARK_STRING_{string_index}__", repr(parse_literal(string_value)))
                # Index expressions are expressions too: a( n ) must resolve n,
                # rather than trying to convert the literal character 'n' to int.
                index_text = safe_substitute(index_text, scope)
                index = parse_literal(index_text)
                if isinstance(value, QuarkVector): value = value[int(index)]
                elif isinstance(value, QuarkHashMap): value = value.get_index(index)
                elif isinstance(value, (list, tuple, str)): value = value[int(index)]
                else: raise TypeError("value does not support indexing")
            return repr(value)
        except Exception as exc:
            raise IndexError(f"invalid nested index on '{name}': {exc}") from exc

    protected = re.sub(r"\b([A-Za-z_][A-Za-z0-9_]*)((?:\([^()]*\))+)", replace_index_chain, protected)

    def replace_object_field(match, obj):
        field_value = getattr(obj, match.group(1))
        index_text = match.group(2)
        if index_text is not None:
            index = parse_literal(index_text.strip())
            if isinstance(field_value, QuarkVector):
                field_value = field_value[int(index)]
            elif isinstance(field_value, QuarkHashMap):
                field_value = field_value.get_index(index)
            else:
                field_value = field_value[int(index)]
        return repr(field_value)

    self_obj = scope.get("_self")
    if isinstance(self_obj, QuarkObject):
        protected = re.sub(r"\b_self\.([A-Za-z_]\w*)(?:\[([^\]]+)\])?",
                           lambda m: replace_object_field(m, self_obj), protected)
    for object_name, object_value in scope.items():
        if isinstance(object_value, QuarkObject):
            protected = re.sub(rf"\b{re.escape(object_name)}\.([A-Za-z_]\w*)(?:\[([^\]]+)\])?",
                               lambda m, obj=object_value: replace_object_field(m, obj), protected)

    for name, value in sorted(scope.items(), key=lambda pair: len(pair[0]), reverse=True):
        if callable(value):
            continue
        pattern = rf"\b{re.escape(name)}\b"
        if isinstance(value, QuarkVector):
            replacement = repr(value)
        else:
            replacement = repr(value)
        protected = re.sub(pattern, lambda _m, r=replacement: r, protected)

    def restore(match):
        return strings[int(match.group(1))]

    return re.sub(r"__QUARK_STRING_(\d+)__", restore, protected)

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Not: operator.not_}
_CMP_OPS = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
}

# Safe native functions available to Quark standard-library modules.
# Calls are permitted only through `native.<whitelisted_name>(...)`.
_NATIVE_FUNCTIONS = {
    "upper": lambda value: str(value).upper(),
    "lower": lambda value: str(value).lower(),
    "length": lambda value: len(value),
    "reverse": lambda value: value[::-1],
    "contains": lambda value, part: part in value,
    "starts_with": lambda value, part: value.startswith(part),
    "ends_with": lambda value, part: value.endswith(part),
    "replace": lambda value, old, new: value.replace(old, new),
    "trim": lambda value: value.strip(),
    "ltrim": lambda value: value.lstrip(),
    "rtrim": lambda value: value.rstrip(),
    "split": lambda value, separator=None: value.split(separator),
    "join": lambda separator, values: separator.join(str(item) for item in values),
    "find": lambda value, part: value.find(part),
    "substring": lambda value, start, end=None: value[start:end],
    "repeat": lambda value, count: value * count,
    # Math bridge used by the Quark math.qk module.
    "sqrt": _math_native.sqrt, "sin": _math_native.sin, "cos": _math_native.cos,
    "tan": _math_native.tan, "asin": _math_native.asin, "acos": _math_native.acos,
    "atan": _math_native.atan, "atan2": _math_native.atan2,
    "sinh": _math_native.sinh, "cosh": _math_native.cosh, "tanh": _math_native.tanh,
    "log": _math_native.log, "log10": _math_native.log10, "log2": _math_native.log2,
    "exp": _math_native.exp, "pow": _math_native.pow, "floor": _math_native.floor,
    "ceil": _math_native.ceil, "fabs": _math_native.fabs,
    "factorial": _math_native.factorial, "gcd": _math_native.gcd,
    "degrees": _math_native.degrees, "radians": _math_native.radians,
}

_NATIVE_CONSTANTS = {
    "pi": _math_native.pi, "e": _math_native.e, "tau": _math_native.tau,
    "inf": _math_native.inf, "nan": _math_native.nan,
    "sqrt2": _math_native.sqrt(2), "sqrt1_2": _math_native.sqrt(0.5),
    "ln2": _math_native.log(2), "ln10": _math_native.log(10),
    "log2e": _math_native.log2(_math_native.e), "log10e": _math_native.log10(_math_native.e),
    "phi": (1 + _math_native.sqrt(5)) / 2,
}
_NATIVE_FUNCTIONS.update({
    "isfinite": _math_native.isfinite, "isinf": _math_native.isinf, "isnan": _math_native.isnan,
    "trunc": _math_native.trunc, "fmod": _math_native.fmod, "remainder": _math_native.remainder,
    "hypot": _math_native.hypot, "copysign": _math_native.copysign, "comb": _math_native.comb,
    "perm": _math_native.perm, "lcm": _math_native.lcm, "prod": lambda values: _math_native.prod(values),
    "sum": lambda values: sum(values), "min": min, "max": max, "abs": abs,
    "round": round, "clamp": lambda x, low, high: max(low, min(high, x)),
    "sign": lambda x: (x > 0) - (x < 0), "lerp": lambda a, b, t: a + (b-a)*t,
    "is_integer": lambda x: isinstance(x, int) and not isinstance(x, bool),
    "is_float": lambda x: isinstance(x, float), "is_string": lambda x: isinstance(x, str),
    "is_vector": lambda x: isinstance(x, QuarkVector),
})


def safe_eval(expression):
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise ValueError(f"expression exceeds {MAX_EXPRESSION_LENGTH} characters")
    tree = ast.parse(expression, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > MAX_AST_NODES:
        raise ValueError(f"expression exceeds {MAX_AST_NODES} syntax nodes")

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str, bool, type(None))):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and isinstance(right, (int, float)) and abs(right) > 10000:
                raise ValueError("exponent magnitude exceeds the safety limit (10000)")
            result = _BIN_OPS[type(node.op)](left, right)
            if isinstance(result, int) and result.bit_length() > MAX_INTEGER_BITS:
                raise ValueError("integer result exceeds the safety limit")
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](visit(node.operand))
        if isinstance(node, ast.BoolOp):
            values = [visit(v) for v in node.values]
            if isinstance(node.op, ast.And):
                return all(values)
            if isinstance(node.op, ast.Or):
                return any(values)
        if isinstance(node, ast.Compare):
            left = visit(node.left)
            for op_node, comparator in zip(node.ops, node.comparators):
                right = visit(comparator)
                op_func = _CMP_OPS.get(type(op_node))
                if op_func is None or not op_func(left, right):
                    return False
                left = right
            return True
        if isinstance(node, (ast.List, ast.Tuple)):
            return [visit(item) for item in node.elts]
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "native" and node.attr in _NATIVE_CONSTANTS:
                return _NATIVE_CONSTANTS[node.attr]
            raise ValueError("Only whitelisted native constants may be accessed")
        if isinstance(node, ast.Call):
            if (isinstance(node.func, ast.Attribute) and
                    isinstance(node.func.value, ast.Name) and
                    node.func.value.id == "native" and
                    node.func.attr in _NATIVE_FUNCTIONS):
                if node.keywords:
                    raise ValueError("native calls do not accept keyword arguments")
                function = _NATIVE_FUNCTIONS[node.func.attr]
                return function(*(visit(argument) for argument in node.args))
            raise ValueError("Only whitelisted native functions may be called in expressions")
        raise ValueError("Unsupported expression syntax")

    return visit(tree)

def _expand_quark_function_calls(expression):
    """Evaluate explicit `call name(...)` forms embedded in a math expression.

    Quark functions remain unavailable as implicit Python calls. A call must
    carry Quark's explicit `call` keyword, and its result is inserted as a
    literal before the restricted arithmetic expression reaches safe_eval().
    """
    global LAST_CALL_RESULT
    text = str(expression)
    call_start = re.search(r"\bcall\s+([A-Za-z_]\w*(?:\.[A-Za-z0-9_]\w*)*(?:::[A-Za-z_]\w*)?)\s*\(", text)
    while call_start:
        open_paren = text.find("(", call_start.start())
        depth = 0
        quote = None
        escaped = False
        close_paren = None
        for pos in range(open_paren, len(text)):
            char = text[pos]
            if quote is not None:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char in ("'", '"'):
                quote = char
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    close_paren = pos
                    break
        if close_paren is None:
            raise SyntaxError("unclosed parenthesis in Quark function call")

        call_text = text[call_start.start():close_paren + 1]
        LAST_CALL_RESULT = None
        run_code([call_text])
        replacement = repr(LAST_CALL_RESULT)
        text = text[:call_start.start()] + replacement + text[close_paren + 1:]
        call_start = re.search(r"\bcall\s+([A-Za-z_]\w*(?:\.[A-Za-z0-9_]\w*)*(?:::[A-Za-z_]\w*)?)\s*\(", text)
    return text


def evaluate_expression(expression):
    expanded = _expand_quark_function_calls(expression)
    substituted = safe_substitute(expanded)
    return safe_eval(substituted)

def eval_condition(condition_expr):
    # Type comparisons must be handled before safe_substitute replaces variable
    # names with their values. `type x != integer` checks x itself; `type_of x`
    # checks the type of the variable whose name is stored in x.
    builtin_type_names = ["integer", "int", "float", "number", "string", "boolean", "bool", "none", "vector"]
    known_type_names = builtin_type_names + sorted(DERIVED_TYPES, key=len, reverse=True)
    type_pattern = "(?:" + "|".join(re.escape(name) for name in known_type_names) + ")"
    type_match = re.fullmatch(
        rf"\s*type\s+([A-Za-z_]\w*)\s*(==|!=)\s*({type_pattern})\s*",
        condition_expr, re.I
    )
    if type_match:
        variable_name, op, expected = type_match.groups()
        actual_type = quark_variable_type(variable_name) if variable_name in variables else "undefined"
        aliases = {"int": "integer", "number": "integer", "bool": "boolean"}
        expected = aliases.get(expected.lower(), expected.lower())
        if actual_type.startswith("vector"):
            actual_type = "vector"
        return (actual_type == expected) if op == "==" else (actual_type != expected)

    deref_type_match = re.fullmatch(
        rf"\s*type_of\s+([A-Za-z_]\w*)\s*(==|!=)\s*({type_pattern})\s*",
        condition_expr, re.I
    )
    if deref_type_match:
        pointer_name, op, expected = deref_type_match.groups()
        target_name = variables.get(pointer_name)
        if isinstance(target_name, str) and target_name in variables:
            actual_type = quark_variable_type(target_name)
        else:
            actual_type = "undefined"
        if actual_type.startswith("vector"):
            actual_type = "vector"
        aliases = {"int": "integer", "number": "integer", "bool": "boolean"}
        expected = aliases.get(expected.lower(), expected.lower())
        return (actual_type == expected) if op == "==" else (actual_type != expected)

    # Normalize Quark boolean/none literals before variable substitution.
    # Otherwise `exit == false` becomes `False == false`, which Python's AST
    # rejects because lowercase `false` is not a Python literal.
    strings = []
    def protect_condition_string(match):
        strings.append(match.group(0))
        return f"__QUARK_COND_STRING_{len(strings) - 1}__"
    normalized = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', protect_condition_string, condition_expr)
    normalized = re.sub(r"\btrue\b", "True", normalized, flags=re.I)
    normalized = re.sub(r"\bfalse\b", "False", normalized, flags=re.I)
    normalized = re.sub(r"\bnone\b", "None", normalized, flags=re.I)
    normalized = re.sub(r"__QUARK_COND_STRING_(\d+)__", lambda m: strings[int(m.group(1))], normalized)
    # Container size is a readable Quark condition operand (e.g. `items.size != 0`).
    def resolve_container_size(match):
        container_name = match.group(1)
        container_value = variables.get(container_name)
        if isinstance(container_value, QuarkVector):
            return str(container_value.length())
        if isinstance(container_value, (list, tuple, str)):
            return str(len(container_value))
        return match.group(0)
    normalized = re.sub(r"\b([A-Za-z_]\w*)\.size\b", resolve_container_size, normalized)
    condition = safe_substitute(normalized)
    try:
        return bool(safe_eval(condition))
    except Exception:
        match = re.match(r"^\s*(.*?)\s*(==|!=|>=|<=|>|<)\s*(.*?)\s*$", condition)
        if match:
            left, op, right = match.groups()
            def parse_side(side):
                side = side.strip()
                try:
                    return safe_eval(side)
                except Exception:
                    return side.strip("'\"")
            left_value, right_value = parse_side(left), parse_side(right)
            func = {
                "==": operator.eq, "!=": operator.ne, ">=": operator.ge,
                "<=": operator.le, ">": operator.gt, "<": operator.lt,
            }[op]
            try:
                return bool(func(left_value, right_value))
            except TypeError:
                return False
        qprint("Condition Error: unsupported condition syntax //Found By Quark Diagnostic!")
        return False

def is_function_declaration(line):
    line = sanitize_line(line)
    return (line.startswith("fn ") or line.startswith("public fn ") or
            line.startswith("private fn ")) and line != "fn end"


def parse_function_declaration(line):
    """Parse fn name or fn name(param1, param2), preserving private-by-default visibility."""
    line = sanitize_line(line)
    visibility = "private"
    if line.startswith("public fn "):
        visibility = "public"
        declaration = line[len("public fn "):].strip()
    elif line.startswith("private fn "):
        declaration = line[len("private fn "):].strip()
    elif line.startswith("fn ") and line != "fn end":
        declaration = line[3:].strip()
    else:
        raise ValueError("Invalid function declaration")

    match = re.fullmatch(r"([A-Za-z_]\w*)\s*(?:\((.*)\))?", declaration)
    if not match:
        raise ValueError("Use fn name or fn name(parameter1, parameter2)")
    name, params_text = match.groups()
    params = [] if params_text is None or not params_text.strip() else [p.strip() for p in split_print_items(params_text)]
    if any(not re.fullmatch(r"[A-Za-z_]\w*", param) for param in params):
        raise ValueError("Function parameters must be valid variable names")
    if len(set(params)) != len(params):
        raise ValueError("Function parameter names must be unique")
    return name, visibility, params


def _evaluate_call_argument(argument):
    """Evaluate a call argument as a literal, existing variable, or explicit math expression."""
    argument = argument.strip()
    if argument.startswith("math "):
        return evaluate_expression(argument[5:].strip())
    substituted = safe_substitute(argument)
    return parse_literal(substituted)


def _parse_function_call(text):
    """Return (name, argument strings); no parentheses means a legacy zero-argument call."""
    text = text.strip()
    match = re.fullmatch(r"([A-Za-z_]\w*(?:\.[A-Za-z0-9_]\w*)*(?:::[A-Za-z_]\w*)?)\s*(?:\((.*)\))?", text)
    if not match:
        raise ValueError("Use call name or call name(argument1, argument2)")
    name, args_text = match.groups()
    args = [] if args_text is None or not args_text.strip() else split_print_items(args_text)
    if any(not arg for arg in args):
        raise ValueError("Function arguments cannot be empty")
    return name, args


def resolve_function_name(name, module_name=None):
    if "::" in name:
        module, function = name.split("::", 1)
        return f"{module}::{function}", True
    if module_name:
        namespaced = f"{module_name}::{name}"
        if namespaced in functions:
            return namespaced, False
    return name, False


def find_matching_block_end(code_lines, start_idx, start_keyword, end_keyword):
    depth = 0
    for i in range(start_idx, len(code_lines)):
        line = sanitize_line(code_lines[i])
        if start_keyword == "fn" and is_function_declaration(line):
            depth += 1
        elif start_keyword == "game loop" and line.startswith(("game loop", "go loop")):
            depth += 1
        elif start_keyword == "class" and line.startswith("class ") and line != end_keyword:
            depth += 1
        elif start_keyword == "case" and line.startswith("case ") and line != end_keyword:
            depth += 1
        elif start_keyword == "traverse" and line.startswith("traverse ") and line != end_keyword:
            depth += 1
        elif line == end_keyword:
            depth -= 1
            if depth == 0:
                return i
    return -1

def parse_random_args(arg):
    values = safe_substitute(arg).split()
    if len(values) != 2:
        raise ValueError("expected two integers")
    low, high = map(int, values)
    return low, high


def _instantiate_quark_class(class_name, args):
    definition = CLASS_DEFINITIONS.get(class_name)

    if definition is None:
        raise NameError(f"class '{class_name}' is not defined")

    obj = QuarkObject(class_name, definition.get("case_fields", {}))
    init = definition.get("methods", {}).get("_init")

    if init is None:
        if args:
            raise ValueError(
                f"class '{class_name}' has no _init constructor "
                "and accepts no arguments"
            )
        return obj

    header_params = definition.get("arguments", [])
    init_params = init.get("parameters", [])

    # Class-header parameters are inherited by _init
    # when _init does not explicitly declare parameters.
    if init_params:
        params = init_params
        init_method = init
    else:
        params = header_params
        init_method = dict(init)
        init_method["parameters"] = params

    if len(params) != len(args):
        raise ValueError(
            f"constructor '{class_name}' expects "
            f"{len(params)} argument(s), got {len(args)}."
        )

    _invoke_quark_method(obj, init_method, args)
    return obj


def _invoke_quark_method(obj, method, args):
    global variables, ACTIVE_GLOBAL_NAMES, FUNCTION_BODY_DEPTH
    params = method["parameters"]
    if len(params) != len(args):
        raise ValueError(f"method expects {len(params)} argument(s), got {len(args)}")
    caller_variables = variables
    previous_globals = ACTIVE_GLOBAL_NAMES.copy()
    method_scope = dict(caller_variables)
    try:
        variables = method_scope
        ACTIVE_GLOBAL_NAMES = set()
        variables["_self"] = obj
        for name, value in zip(params, args):
            variables[name] = value
        FUNCTION_BODY_DEPTH += 1
        try:
            result = run_code(method["body"], module_name=method.get("module"))
        finally:
            FUNCTION_BODY_DEPTH = max(0, FUNCTION_BODY_DEPTH - 1)
        for global_name in ACTIVE_GLOBAL_NAMES:
            if global_name in variables:
                caller_variables[global_name] = variables[global_name]
                GLOBAL_SCOPE[global_name] = variables[global_name]
        return result
    finally:
        variables = caller_variables
        ACTIVE_GLOBAL_NAMES = previous_globals


def _evaluate_quark_value(expression):
    """Evaluate a value-producing Quark form without displaying it."""
    expression = sanitize_line(str(expression).strip())
    if not expression:
        return None
    if expression.lower() in {"true", "false", "none"}:
        return parse_literal(expression)
    if expression.startswith("math "):
        return evaluate_expression(expression[5:].strip())
    if re.fullmatch(r"[A-Za-z_]\w*\s*\[[^\]]+\]", expression):
        raise SyntaxError("Quark indexing uses parentheses, not square brackets; write name(index).")
    if expression.startswith("call "):
        run_code([expression])
        return LAST_CALL_RESULT
    if expression.startswith("python "):
        return _run_python_payload(expression[7:].strip())
    if expression.startswith("random "):
        if RANDOM_OVERRIDE is not None:
            return RANDOM_OVERRIDE
        target = expression[7:].strip()
        if target in variables and isinstance(variables[target], QuarkVector):
            vec = variables[target]
            if not vec.elements:
                return None
            return random.choice(vec.elements)
        low, high = parse_random_args(target)
        return random.randint(low, high)
    if expression == "time":
        return time.strftime("%H:%M:%S")
    if expression.startswith("read input "):
        filepath = parse_literal(safe_substitute(expression[11:].strip()))
        with open(os.path.expanduser(str(filepath)), "r", encoding="utf-8") as read_file:
            content = read_file.read()
        mode = ACTIVE_READ_INPUT_MODE
        if mode == "terminal":
            return QuarkVector([parse_literal(token) for token in content.split()], "stack")
        if mode == "string":
            return QuarkVector(content.split(), "stack")
        if mode == "line":
            return content.splitlines()[0] if content.splitlines() else ""
        return parse_literal(content.split()[0]) if content.split() else None
    if expression.startswith("read "):
        filepath = safe_substitute(expression[5:].strip())
        with open(filepath, "r", encoding="utf-8") as read_file:
            return read_file.read().strip()
    if expression.startswith("type "):
        target = expression[5:].strip()
        if target not in variables:
            raise NameError(f"variable '{target}' not found")
        return f"<class> {variables[target].__dict__.get('_quark_class_name', 'Unknown').split('::')[-1]}" if isinstance(variables[target], QuarkObject) else quark_variable_type(target)
    if expression.startswith("to_string(") and expression.endswith(")"):
        return str(_evaluate_quark_value(expression[10:-1].strip()))
    if expression.startswith("to_int(") and expression.endswith(")"):
        return int(_evaluate_quark_value(expression[7:-1].strip()))

    object_chain = re.fullmatch(r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*){2,})", expression)
    if object_chain:
        parts = object_chain.group(1).split(".")
        value = variables.get(parts[0])
        for field_name in parts[1:]:
            if not isinstance(value, QuarkObject):
                raise ValueError(f"'{'.'.join(parts[:-1])}' is not an object")
            value = getattr(value, field_name)
        return value

    object_field = re.fullmatch(r"(_self|[A-Za-z_]\w*)\.([A-Za-z_]\w*)(?:\[([^\]]+)\])?", expression)
    if object_field:
        object_name, field_name, index_text = object_field.groups()
        obj = variables.get(object_name)
        if object_name == "_self":
            obj = variables.get("_self")
        if isinstance(obj, QuarkObject):
            field_value = getattr(obj, field_name)
            if index_text is not None:
                index = _evaluate_call_argument(index_text)
                if isinstance(field_value, QuarkVector):
                    return field_value[int(index)]
                if isinstance(field_value, QuarkHashMap):
                    return field_value.get_index(index)
                return field_value[int(index)]
            return field_value

    map_call = re.fullmatch(r"([A-Za-z_]\w*)\.(insert|push|remove|sort|find|count)\((.*)\)", expression, re.I)
    if map_call:
        name, operation, args_text = map_call.groups(); operation = operation.lower(); mp = variables.get(name)
        if isinstance(mp, QuarkHashMap):
            if name in STATIC_VARIABLES and operation in {"push", "insert", "remove", "sort"}:
                raise ValueError(f"hashmap '{name}' is static")
            args = split_print_items(args_text)
            if operation in {"push", "insert"}:
                if not args or ":" not in args[0]: raise ValueError(f"{operation} expects key:value")
                key_text, value_text = args[0].split(":", 1); key = _evaluate_call_argument(key_text); val = _evaluate_call_argument(value_text)
                if operation == "push" and len(args) == 1: mp.push(key, val); return None
                if operation == "insert" and len(args) == 2: mp.insert(key, val, _evaluate_call_argument(args[1])); return None
                raise ValueError(f"invalid {operation} arguments")
            if operation == "remove" and len(args) == 1: return mp.remove(_evaluate_call_argument(args[0]))
            if operation == "sort" and not args: mp.sort(); return mp
            if operation == "find" and len(args) == 1: return mp.find(_evaluate_call_argument(args[0]))
            if operation == "count" and len(args) == 1: return mp.count(_evaluate_call_argument(args[0]))
            raise ValueError(f"invalid hashmap operation '{operation}'")

    vector_call = re.fullmatch(r"([A-Za-z_]\w*)\.(push|pop|peek|size|min|max|sort|push_front|pop_back|front|back)(?:\((.*)\))?", expression, re.I)
    if vector_call:
        name, op_name, args_text = vector_call.groups()
        op_name = op_name.lower()
        vec = variables.get(name)
        if not isinstance(vec, QuarkVector):
            raise ValueError(f"'{name}' is not a valid vector")
        if name in STATIC_VARIABLES and op_name in {"push", "pop", "sort"}:
            raise ValueError(f"vector '{name}' is static")
        if op_name == "pop" and args_text is None:
            return vec.pop() if vec.mode == "stack" else vec.dequeue()
        if op_name == "peek" and args_text is None:
            return vec.peek()
        if op_name == "size" and args_text is None:
            return vec.length()
        if op_name == "min" and args_text is None:
            return min(vec.elements) if vec.elements else None
        if op_name == "max" and args_text is None:
            return max(vec.elements) if vec.elements else None
        if op_name == "push" and args_text is not None:
            vec.push(_evaluate_call_argument(args_text.strip()))
            return None
        if op_name == "sort" and args_text is None:
            vec.elements.sort()
            return vec
        if op_name == "push_front" and args_text is not None:
            vec.push_front(_evaluate_call_argument(args_text.strip()))
            return None
        if op_name == "pop_back" and args_text is None:
            return vec.pop_back()
        if op_name == "front" and args_text is None:
            return vec.front()
        if op_name == "back" and args_text is None:
            return vec.back()
        raise ValueError(f"invalid vector operation '{op_name}'")

    object_method_value = re.fullmatch(r"([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\((.*)\)", expression)
    if object_method_value:
        object_name, method_name, args_text = object_method_value.groups()
        obj = variables.get(object_name)
        if isinstance(obj, QuarkObject):
            class_name = obj.__dict__.get("_quark_class_name")
            definition = CLASS_DEFINITIONS.get(class_name)
            method = definition.get("methods", {}).get(method_name) if definition else None
            if method is None: raise ValueError(f"method '{method_name}' is not defined on {class_name}")
            if method.get("visibility") != "public": raise ValueError(f"method '{method_name}' is private")
            args = [] if not args_text.strip() else [_evaluate_call_argument(a) for a in split_print_items(args_text)]
            result = _invoke_quark_method(obj, method, args)
            return result.value if isinstance(result, _FunctionReturnSignal) else None

    class_call = re.fullmatch(r"((?:[A-Za-z_]\w*::)?[A-Za-z_]\w*)\s*(?:\((.*)\))?", expression)
    if class_call:
        class_name, args_text = class_call.groups()
        if class_name in CLASS_DEFINITIONS:
            args = [] if not args_text else [_evaluate_call_argument(a) for a in split_print_items(args_text)]
            return _instantiate_quark_class(class_name, args)
    if expression.startswith("native."):
        return evaluate_expression(expression)
    if expression in variables:
        return variables[expression]
    if re.fullmatch(r"[A-Za-z_]\w*", expression):
        raise NameError(f"variable '{expression}' is not defined; quote text as \"{expression}\" or declare it with let")
    return parse_literal(safe_substitute(expression))


def _run_python_payload(payload):
    """Run Python source, a Quark string variable, or a Python file.

    This executes real Python with the current user's permissions; it is not a sandbox.
    stdout from Python's print() is captured and shown, while expression values return.
    """
    payload = str(payload).strip()
    if payload in variables and isinstance(variables[payload], str):
        payload = variables[payload]
    elif len(payload) >= 2 and payload[0] == payload[-1] and payload[0] in ("'", '\"'):
        # Strip only the outer Quark delimiters. This deliberately permits embedded
        # Python quotes such as: python "print("Hello")".
        payload = payload[1:-1]
        payload = payload.replace(r"\n", "\n").replace(r"\t", "\t")
        # Quark multiline-code strings may use a long run of spaces as a line
        # separator in shell input. Normal Python indentation (1-7 spaces) stays intact.
        payload = re.sub(r" {8,}(?=\S)", "\n", payload)

    filepath = os.path.expanduser(payload)
    if os.path.isfile(filepath):
        with open(filepath, "r", encoding="utf-8") as source_file:
            code = source_file.read()
    else:
        code = payload
    if not code.strip():
        return None

    PYTHON_GLOBALS.setdefault("variables", variables)
    PYTHON_GLOBALS.setdefault("qvars", variables)
    PYTHON_GLOBALS.setdefault("__builtins__", builtins.__dict__)
    # Match normal Python script execution so standalone scripts can locate
    # sibling files and modules when invoked with Quark's `python` command.
    if os.path.isfile(filepath):
        PYTHON_GLOBALS["__file__"] = os.path.abspath(filepath)
    output = io.StringIO()
    result = None
    try:
        parsed = ast.parse(code, mode="exec")
        if len(parsed.body) == 1 and isinstance(parsed.body[0], ast.Expr):
            expression = ast.Expression(parsed.body[0].value)
            with contextlib.redirect_stdout(output):
                result = eval(compile(expression, filepath if os.path.isfile(filepath) else "<quark-python>", "eval"), PYTHON_GLOBALS, PYTHON_GLOBALS)
        else:
            with contextlib.redirect_stdout(output):
                exec(compile(parsed, filepath if os.path.isfile(filepath) else "<quark-python>", "exec"), PYTHON_GLOBALS, PYTHON_GLOBALS)
    except Exception as exc:
        qprint(f"Python Error: {type(exc).__name__}: {exc} //Found By Quark Diagnostic!")
        return None
    text_output = output.getvalue()
    if text_output:
        builtins.print(text_output, end="")
    return result


def _assign_quark_value(name, value, returned_derived_type=None):
    """Assign a value while keeping inferred and derived types distinct."""
    inferred = value_type(value)
    declared = DECLARED_TYPES.get(name)
    if declared and declared not in DERIVED_TYPES:
        aliases = {"integer": "int", "boolean": "bool", "number": inferred}
        expected = aliases.get(declared, declared)
        if declared == "vector":
            matches = inferred.startswith("vector")
        else:
            matches = expected == inferred
        if not matches:
            qprint(f"Type Error: '{name}' is declared as {declared}, but cannot accept {inferred}; value unchanged.")
            return False
    if name in variables and value_type(variables[name]) != inferred:
        qprint(f"Datatype Warning: '{name}' changes from {value_type(variables[name])} to {inferred}.")
    variables[name] = value
    if name in ACTIVE_GLOBAL_NAMES:
        GLOBAL_SCOPE[name] = value
    if declared in DERIVED_TYPES and not returned_derived_type:
        VARIABLE_DERIVED_TYPES[name] = declared
    if returned_derived_type:
        if returned_derived_type in DERIVED_TYPES:
            VARIABLE_DERIVED_TYPES[name] = returned_derived_type
        else:
            qprint(f"Datatype Warning: '{returned_derived_type}' is not a registered derived type; ignored.")
    elif name not in VARIABLE_DERIVED_TYPES:
        VARIABLE_DERIVED_TYPES.pop(name, None)
    return True



def _traverse_spec(line):
    body = line[len("traverse"):].strip()
    vector = re.fullmatch(r"([A-Za-z_]\w*)\s*:\s*([A-Za-z_]\w*)", body)

    if vector:
        var, source = vector.groups()
        if source not in variables or not isinstance(variables[source], QuarkVector):
            raise ValueError(f"'{source}' is not a vector")
        return ("vector", var, list(variables[source].elements))

    parts = [part.strip() for part in body.split(",")]

    if len(parts) != 3:
        raise ValueError(
            "Use traverse i=initial, condition, i+=step "
            "OR traverse item : vector"
        )

    initial_part, condition, update = parts

    initial_match = re.fullmatch(
        r"([A-Za-z_]\w*)\s*=\s*(.+)",
        initial_part
    )

    if not initial_match:
        raise ValueError("Invalid traverse initialisation")

    var, initial = initial_match.groups()

    condition_match = re.fullmatch(
        rf"{re.escape(var)}\s*(?:<=|>=|==|!=|<|>)\s*.+",
        condition
    )

    if not condition_match:
        raise ValueError("Invalid traverse condition")

    update_match = re.fullmatch(
        rf"{re.escape(var)}\s*(\+=|-=|\*=|/=)\s*(.+)",
        update
    )

    if not update_match:
        raise ValueError("Invalid traverse update")

    initial_value = parse_literal(safe_substitute(initial))

    if not isinstance(initial_value, (int, float)) or isinstance(initial_value, bool):
        raise ValueError("traverse initial value must be numeric")

    return ("numeric", var, initial_value, condition, update)



def _run_traverse(code_lines, start_idx, spec, return_state=None):
    """Run a traverse block and consume break/continue from its own body."""
    global LOOP_CONTEXT_DEPTH
    end_idx = find_matching_block_end(code_lines, start_idx, "traverse", "traverse end")
    if end_idx < 0:
        qprint("Syntax Error: missing 'traverse end'.")
        return start_idx + 1

    body = code_lines[start_idx + 1:end_idx]
    LOOP_CONTEXT_DEPTH += 1
    try:
        if spec[0] == "vector":
            _, var, values = spec
            for value in values:
                variables[var] = value
                body_result = run_code(body, module_name=CURRENT_MODULE, _return_state=return_state)
                if isinstance(body_result, _FunctionReturnSignal):
                    return body_result
                if isinstance(body_result, _LoopControlSignal):
                    if body_result.kind == "break":
                        break
                    # continue naturally advances to the next vector element.
        else:
            _, var, initial, condition, update = spec
            variables[var] = initial
            iterations = 0
            while eval_condition(condition):
                body_result = run_code(body, module_name=CURRENT_MODULE, _return_state=return_state)
                if isinstance(body_result, _FunctionReturnSignal):
                    return body_result
                if isinstance(body_result, _LoopControlSignal) and body_result.kind == "break":
                    break
                # A continue signal skips the remaining body and still reaches
                # the numeric loop's update expression, as expected.
                m = re.fullmatch(rf"{re.escape(var)}\s*(\+=|-=|\*=|/=)\s*(.+)", update)
                if not m:
                    raise ValueError("traverse update must modify its control variable")
                op, amount_expr = m.groups()
                amount = evaluate_expression(amount_expr)
                current = variables[var]
                if op == "+=": current += amount
                elif op == "-=": current -= amount
                elif op == "*=": current *= amount
                else:
                    if amount == 0: raise ZeroDivisionError("traverse step cannot be zero")
                    current /= amount
                variables[var] = current
                iterations += 1
                if iterations > 1_000_000:
                    raise RuntimeError("traverse exceeded 1,000,000 iterations")
    finally:
        LOOP_CONTEXT_DEPTH = max(0, LOOP_CONTEXT_DEPTH - 1)
    return end_idx + 1


def run_code(code_lines, module_name=None, source_file=None, _return_state=None):
    global variables, CURRENT_MODULE, LAST_CALL_RESULT, LAST_CALL_DERIVED_TYPE, LAST_STATEMENT_RESULT, CURRENT_SOURCE_LINE, CURRENT_SOURCE_NUMBER, CURRENT_SOURCE_FILE, LOOP_CONTEXT_DEPTH, ACTIVE_RETURN_STATE, FUNCTION_BODY_DEPTH, OVERRIDE_EXECUTION_DEPTH, ACTIVE_GLOBAL_NAMES, GLOBAL_UNIFIED, GLOBAL_SCOPE
    previous_module = CURRENT_MODULE
    previous_return_state = ACTIVE_RETURN_STATE
    owns_return_state = _return_state is None
    return_state = _return_state if _return_state is not None else {"value": None, "value_set": False, "type": None}
    ACTIVE_RETURN_STATE = return_state
    previous_source_line, previous_source_number, previous_source_file = CURRENT_SOURCE_LINE, CURRENT_SOURCE_NUMBER, CURRENT_SOURCE_FILE
    CURRENT_MODULE = module_name
    if source_file is not None:
        CURRENT_SOURCE_FILE = source_file
    line_idx = 0
    total_lines = len(code_lines)
    loop_stack = []

    def finish(result=None):
        """Restore this run_code frame and release any game loops it owns."""
        global CURRENT_MODULE, CURRENT_SOURCE_LINE, CURRENT_SOURCE_NUMBER, CURRENT_SOURCE_FILE, LOOP_CONTEXT_DEPTH, ACTIVE_RETURN_STATE
        if loop_stack:
            LOOP_CONTEXT_DEPTH = max(0, LOOP_CONTEXT_DEPTH - len(loop_stack))
            loop_stack.clear()
        CURRENT_MODULE = previous_module
        CURRENT_SOURCE_LINE, CURRENT_SOURCE_NUMBER, CURRENT_SOURCE_FILE = previous_source_line, previous_source_number, previous_source_file
        ACTIVE_RETURN_STATE = previous_return_state
        return result

    while line_idx < total_lines:
        global TEST_EXECUTION_BUDGET
        if TEST_EXECUTION_BUDGET is not None:
            TEST_EXECUTION_BUDGET -= 1
            if TEST_EXECUTION_BUDGET < 0:
                raise TimeoutError("test execution instruction budget exhausted")
        line = sanitize_line(code_lines[line_idx])
        CURRENT_SOURCE_LINE = line
        CURRENT_SOURCE_NUMBER = line_idx + 1
        if not line or line.startswith("#"):
            line_idx += 1
            continue

        global_decl = re.fullmatch(r"global\s+([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)", line)
        if global_decl:
            if FUNCTION_BODY_DEPTH <= 0:
                qprint("Scope Error: 'global' can only be declared inside a function.")
            else:
                ACTIVE_GLOBAL_NAMES.update(name.strip() for name in global_decl.group(1).split(","))
            line_idx += 1
            continue

        # Return statements collect the function result. This allows a value
        # and its type metadata to be declared on separate lines, in either
        # order. The function returns once its body has finished executing.
        if line.lower().startswith("return type "):
            return_state["type"] = line[12:].strip()
            if return_state["type"] not in DERIVED_TYPES and return_state["type"] not in {"int", "integer", "float", "number", "string", "bool", "boolean", "vector", "none"}:
                qprint(f"Type Warning: unknown return type '{return_state['type']}'.")
            line_idx += 1
            continue

        if line == "return" or line.startswith("return "):
            expression = line[6:].strip() if line.startswith("return ") else ""
            try:
                if not expression:
                    return_state["value"] = None
                elif expression.startswith("math "):
                    return_state["value"] = evaluate_expression(expression[5:].strip())
                elif "native." in expression:
                    return_state["value"] = evaluate_expression(expression)
                elif expression.startswith("call "):
                    run_code([expression])
                    return_state["value"] = LAST_CALL_RESULT
                else:
                    return_state["value"] = _evaluate_quark_value(expression)
                return_state["value_set"] = True
            except Exception as exc:
                qprint(f"Function Return Error: {exc} //Found By Quark Diagnostic!")
                return_state["value"] = None
                return_state["value_set"] = True
            line_idx += 1
            continue

        if line.startswith("case ") and line != "case end":
            case_match = re.fullmatch(r"case\s+([A-Za-z_]\w*)", line)
            if not case_match:
                qprint("Case Syntax Error: use case Name, followed by field declarations and case end.")
                line_idx += 1; continue
            case_name = case_match.group(1)
            end_idx = find_matching_block_end(code_lines, line_idx, "case", "case end")
            if end_idx < 0:
                qprint(f"Syntax Error: Missing 'case end' for case '{case_name}'.")
                return finish()
            fields = {}
            cursor = line_idx + 1
            while cursor < end_idx:
                field_line = sanitize_line(code_lines[cursor])
                if not field_line or field_line.startswith("#"):
                    cursor += 1
                    continue
                if field_line.startswith("case ") and field_line != "case end":
                    nested_end = find_matching_block_end(code_lines, cursor, "case", "case end")
                    if nested_end < 0 or nested_end >= end_idx:
                        qprint(f"Case Syntax Error: nested case inside '{case_name}' is not closed.")
                        break
                    run_code(code_lines[cursor:nested_end + 1], module_name=module_name, source_file=source_file)
                    cursor = nested_end + 1
                    continue
                field_match = re.fullmatch(r"let\s+([A-Za-z_]\w*)\s*=\s*(.+)", field_line)
                if not field_match:
                    qprint(f"Case Syntax Error: expected 'let field = value' inside case '{case_name}'.")
                    cursor += 1
                    continue
                field_name, field_expr = field_match.groups()
                try:
                    fields[field_name] = _evaluate_quark_value(field_expr)
                except Exception as exc:
                    qprint(f"Case Error: default value for '{field_name}' could not be evaluated: {exc}")
                cursor += 1
            CLASS_DEFINITIONS[case_name] = {"methods": {}, "module": module_name, "arguments": [], "case_fields": fields, "kind": "case"}
            DERIVED_TYPES.add(case_name)
            line_idx = end_idx + 1
            continue

        if line.startswith("class "):
            header = re.fullmatch(r"class\s+([A-Za-z_]\w*(?:\.[A-Za-z0-9_]\w*)*(?:::[A-Za-z_]\w*)?)(?:\((.*?)\))?", line)
            if not header:
                qprint("Class Syntax Error: use class Name(optional_arguments).")
                line_idx += 1; continue
            class_name, class_args = header.groups()
            end_idx = find_matching_block_end(code_lines, line_idx, "class", "class end")
            if end_idx < 0:
                qprint(f"Syntax Error: Missing 'class end' for class '{class_name}'.")
                return finish()
            methods = {}
            cursor = line_idx + 1
            while cursor < end_idx:
                method_line = sanitize_line(code_lines[cursor])
                if is_function_declaration(method_line):
                    try:
                        method_name, visibility, parameters = parse_function_declaration(method_line)
                        method_end = find_matching_block_end(code_lines, cursor, "fn", "fn end")
                        if method_end < 0 or method_end > end_idx:
                            raise ValueError(f"method '{method_name}' is missing fn end")
                        methods[method_name] = {"parameters": parameters, "body": code_lines[cursor+1:method_end], "visibility": visibility, "module": module_name}
                        cursor = method_end + 1
                        continue
                    except Exception as exc:
                        qprint(f"Class Error: {exc}")
                cursor += 1
            registered_class_name = (
                f"{module_name}::{class_name}" if module_name else class_name
            )

            class_parameters = (
                [arg.strip() for arg in class_args.split(",")]
                if class_args and class_args.strip()
                else []
            )

            if any(
                not re.fullmatch(r"[A-Za-z_]\w*", arg)
                for arg in class_parameters
            ):
                qprint("Class Error: constructor arguments must be valid identifiers.")
                line_idx = end_idx + 1
                continue

            if len(set(class_parameters)) != len(class_parameters):
                qprint("Class Error: constructor arguments must be unique.")
                line_idx = end_idx + 1
                continue

            CLASS_DEFINITIONS[registered_class_name] = {
                "methods": methods,
                "module": module_name,
                "arguments": class_parameters
            }

            line_idx = end_idx + 1
            continue

        if is_function_declaration(line):
            try:
                local_name, visibility, parameters = parse_function_declaration(line)
            except ValueError as exc:
                qprint(f"Function Syntax Error: {exc}")
                line_idx += 1
                continue
            end_idx = find_matching_block_end(code_lines, line_idx, "fn", "fn end")
            if end_idx < 0:
                qprint(f"Syntax Error: Missing 'fn end' for function '{local_name}' //Found By Quark Diagnostic!")
                return finish()
            full_name = f"{module_name}::{local_name}" if module_name else local_name
            functions[full_name] = code_lines[line_idx + 1:end_idx]
            function_visibility[full_name] = visibility
            function_parameters[full_name] = parameters
            line_idx = end_idx + 1
            continue

        if line.startswith("call "):
            try:
                requested_name, argument_texts = _parse_function_call(line[5:].strip())
            except ValueError as exc:
                qprint(f"Function Syntax Error: {exc}")
                line_idx += 1
                continue
            full_name, qualified = resolve_function_name(requested_name, module_name)
            if requested_name in IMPORTED_FUNCTION_ALIASES and "::" not in requested_name:
                full_name, qualified = IMPORTED_FUNCTION_ALIASES[requested_name], False
            if full_name not in functions:
                qprint(f"Function Error: '{requested_name}' is not defined //Found By Quark Diagnostic!")
                line_idx += 1
                continue
            if qualified and function_visibility.get(full_name) != "public":
                qprint(f"Function Access Error: '{requested_name}' is private and cannot be called through module scope.")
                line_idx += 1
                continue
            if module_name is None and "::" not in requested_name and "::" in full_name and requested_name not in IMPORTED_FUNCTION_ALIASES:
                qprint(f"Function Error: '{requested_name}' is not available in this scope.")
                line_idx += 1
                continue

            parameters = function_parameters.get(full_name, [])
            frozen_parameters = [param for param in parameters if param in STATIC_VARIABLES]
            if frozen_parameters:
                qprint(f"Static Error: function parameter(s) {', '.join(frozen_parameters)} are frozen.")
                line_idx += 1
                continue
            if len(argument_texts) != len(parameters):
                qprint(f"Function Argument Error: '{requested_name}' expects {len(parameters)} argument(s), got {len(argument_texts)}.")
                line_idx += 1
                continue
            try:
                argument_values = [_evaluate_call_argument(arg) for arg in argument_texts]
            except Exception as exc:
                qprint(f"Function Argument Error: could not evaluate arguments for '{requested_name}': {exc}")
                line_idx += 1
                continue

            # Bind parameters for this call and restore their prior values afterward.
            # This supports nested calls and avoids leaking parameter names into caller scope.
            caller_variables = variables
            caller_globals = ACTIVE_GLOBAL_NAMES.copy()
            module_key = full_name.split("::", 1)[0] if "::" in full_name else None
            is_keyword_override = full_name.rsplit("::", 1)[-1].startswith("_")
            if GLOBAL_UNIFIED:
                function_scope = caller_variables
            else:
                function_scope = dict(caller_variables)
                if module_key:
                    function_scope.update(MODULE_VARIABLES.get(module_key, {}))
            try:
                variables = function_scope
                ACTIVE_GLOBAL_NAMES = set()
                for param, value in zip(parameters, argument_values):
                    variables[param] = value
                FUNCTION_BODY_DEPTH += 1
                if is_keyword_override:
                    OVERRIDE_EXECUTION_DEPTH += 1
                try:
                    call_result = run_code(functions[full_name], module_name=module_key or module_name)
                finally:
                    if is_keyword_override:
                        OVERRIDE_EXECUTION_DEPTH -= 1
                    FUNCTION_BODY_DEPTH = max(0, FUNCTION_BODY_DEPTH - 1)
                LAST_CALL_RESULT = call_result.value if isinstance(call_result, _FunctionReturnSignal) else None
                LAST_CALL_DERIVED_TYPE = call_result.derived_type if isinstance(call_result, _FunctionReturnSignal) else None
                # Explicit global declarations write through to the shell scope.
                for global_name in ACTIVE_GLOBAL_NAMES:
                    if global_name in variables:
                        caller_variables[global_name] = variables[global_name]
                        GLOBAL_SCOPE[global_name] = variables[global_name]
            finally:
                variables = caller_variables
                ACTIVE_GLOBAL_NAMES = caller_globals
            line_idx += 1
            continue

        if line.startswith("traverse "):
            try:
                spec = _traverse_spec(line)
                traverse_result = _run_traverse(code_lines, line_idx, spec, return_state=return_state)
                if isinstance(traverse_result, (_FunctionReturnSignal, _LoopControlSignal)):
                    return finish(traverse_result)
                line_idx = traverse_result
            except Exception as exc:
                qprint(f"Traverse Error: {exc} //Found By Quark Diagnostic!")
                line_idx += 1
            continue

        if line.startswith("game loop"):
            condition_expr = line[len("game loop"):].strip()
            # An omitted condition means an infinite loop; a supplied condition is checked each iteration.
            if not condition_expr or eval_condition(condition_expr):
                if not loop_stack or loop_stack[-1] != line_idx:
                    loop_stack.append(line_idx)
                    LOOP_CONTEXT_DEPTH += 1
                line_idx += 1
                continue

            if loop_stack and loop_stack[-1] == line_idx:
                loop_stack.pop()
                LOOP_CONTEXT_DEPTH = max(0, LOOP_CONTEXT_DEPTH - 1)
            end_idx = find_matching_block_end(code_lines, line_idx, "game loop", "loop end")
            if end_idx < 0:
                qprint("Syntax Error: Missing 'loop end' //Found By Quark Diagnostic!")
                return finish()
            line_idx = end_idx + 1
            continue

        if line in {"break", "continue"}:
            control = line
            if loop_stack:
                if control == "break":
                    loop_start = loop_stack.pop()
                    LOOP_CONTEXT_DEPTH = max(0, LOOP_CONTEXT_DEPTH - 1)
                    end_idx = find_matching_block_end(code_lines, loop_start, "game loop", "loop end")
                    line_idx = end_idx + 1 if end_idx >= 0 else line_idx + 1
                else:
                    line_idx = loop_stack[-1]
                continue
            if LOOP_CONTEXT_DEPTH > 0:
                return finish(_LoopControlSignal(control))
            if control == "break" and FUNCTION_BODY_DEPTH > 0:
                return finish(_FunctionBreakSignal())
            qprint(f"Loop Error: '{control}' used outside a loop.")
            line_idx += 1
            continue

        if line == "loop end":
            if loop_stack:
                line_idx = loop_stack[-1]
            else:
                qprint("Syntax Error: 'loop end' without a matching 'game loop'.")
                line_idx += 1
            continue

        object_assignment = re.fullmatch(r"let\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)\s*=\s*(.+)", line)
        if object_assignment:
            path, rhs = object_assignment.groups()
            parts = path.split(".")
            if parts[0] in IMPORTED_VARIABLES and not GLOBAL_UNIFIED:
                qprint(f"Module Warning: '{parts[0]}' is an imported module value and is read-only; use a separate copy or enable bypass::global.")
                line_idx += 1
                continue
            target_object = variables.get(parts[0])
            try:
                for field_name in parts[1:-1]:
                    if not isinstance(target_object, QuarkObject):
                        raise ValueError(f"'{field_name}' parent is not an object")
                    target_object = getattr(target_object, field_name)
                if not isinstance(target_object, QuarkObject):
                    raise ValueError(f"'{'.'.join(parts[:-1])}' is not a Quark object")
                setattr(target_object, parts[-1], _evaluate_quark_value(rhs))
            except Exception as exc:
                qprint(f"Class Assignment Error: {exc}")
            line_idx += 1
            continue

        self_assignment = re.fullmatch(r"let\s+_self\.([A-Za-z_]\w*)\s*=\s*(.+)", line)
        if self_assignment:
            obj = variables.get("_self")
            if not isinstance(obj, QuarkObject):
                qprint("Class Error: _self is only available inside an object method.")
            else:
                field_name, rhs = self_assignment.groups()
                try: setattr(obj, field_name, _evaluate_quark_value(rhs))
                except Exception as exc: qprint(f"Class Assignment Error: {exc}")
            line_idx += 1
            continue

        execution_result = execute(line)
        LAST_STATEMENT_RESULT = execution_result
        if isinstance(execution_result, (_FunctionReturnSignal, _FunctionBreakSignal)):
            return finish(execution_result)
        if isinstance(execution_result, _LoopControlSignal):
            if loop_stack:
                if execution_result.kind == "break":
                    loop_start = loop_stack.pop()
                    LOOP_CONTEXT_DEPTH = max(0, LOOP_CONTEXT_DEPTH - 1)
                    end_idx = find_matching_block_end(code_lines, loop_start, "game loop", "loop end")
                    line_idx = end_idx + 1 if end_idx >= 0 else line_idx + 1
                else:
                    line_idx = loop_stack[-1]
                continue
            if LOOP_CONTEXT_DEPTH > 0:
                return finish(execution_result)
            qprint(f"Loop Error: '{execution_result.kind}' used outside a loop.")
        line_idx += 1

    # Finalize a collected return only after the complete function body runs.
    if owns_return_state and (return_state["value_set"] or return_state["type"] is not None):
        declared_return_type = return_state["type"]
        derived_type = declared_return_type if declared_return_type in DERIVED_TYPES else None
        if declared_return_type and declared_return_type not in DERIVED_TYPES:
            aliases = {"int": "integer", "integer": "integer", "bool": "boolean", "boolean": "boolean"}
            expected = aliases.get(declared_return_type, declared_return_type)
            actual = value_type(return_state["value"])
            if return_state["value_set"] and expected != actual and not (declared_return_type == "vector" and actual.startswith("vector")):
                qprint(f"Datatype Warning: function declares return type '{declared_return_type}' but returned value has datatype '{actual}'.")
        return finish(_FunctionReturnSignal(return_state["value"], derived_type))
    return finish()


def _quark_source_check(lines, filename="<memory>"):
    """Non-executing structural validation for a Quark source unit."""
    errors, stack = [], []
    for number, raw in enumerate(lines, 1):
        line = sanitize_line(raw)
        if not line or line.startswith("#"):
            continue
        # Check terminators before block openers: "traverse end" also
        # starts with "traverse ", so the old ordering misclassified it
        # as a new traverse block instead of closing the current one.
        if line in {"fn end", "class end", "case end", "loop end", "traverse end"}:
            kind = {"fn end":"fn", "class end":"class", "case end":"case", "loop end":"loop", "traverse end":"traverse"}[line]
            if not stack or stack[-1][0] != kind:
                errors.append((number, f"unmatched '{line}'"))
            else:
                stack.pop()
        elif is_function_declaration(line):
            stack.append(("fn", number))
        elif line.startswith("class ") and line != "class end":
            stack.append(("class", number))
        elif line.startswith("case ") and line != "case end":
            stack.append(("case", number))
        elif line.startswith(("game loop", "go loop")):
            stack.append(("loop", number))
        elif line.startswith("traverse "):
            stack.append(("traverse", number))
    for kind, number in stack:
        errors.append((number, f"unclosed {kind} block"))
    return errors


def _cpp_to_quark(source, source_name="<cpp>"):
    """Translate a small C++ subset. Unsupported syntax remains visible for review."""
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.S)
    text = re.sub(r"^\s*#\s*include\b.*?$", "", text, flags=re.M)
    text = re.sub(r"\busing\s+namespace\s+std\s*;", "", text)
    text = text.replace("std::", "")
    text = re.sub(r"\bint\s+main\s*\(\s*(?:void)?\s*\)", "fn main", text)
    text = re.sub(r"\b(?:int|long long|long|double|float|bool|string|auto)\s+([A-Za-z_]\w*)\s*\(([^()]*)\)\s*\{", r"fn \1(\2) {", text)
    text = re.sub(r"\b(?:int|long long|long|double|float|bool|string|auto)\s+([A-Za-z_]\w*)\s*=", r"let \1 =", text)
    def _convert_cpp_parameters(match):
        name, raw_params = match.groups()
        params = []
        for raw_param in raw_params.split(","):
            raw_param = re.sub(r"\b(const|volatile|unsigned|signed|long|short|int|double|float|bool|string|char|auto|std)\b", "", raw_param)
            raw_param = raw_param.replace("&", "").replace("*", "").strip()
            if raw_param and raw_param != "void":
                identifier = re.findall(r"[A-Za-z_]\w*", raw_param)
                params.append(identifier[-1] if identifier else raw_param)
        return f"fn {name}({', '.join(params)})"
    text = re.sub(r"\bfn\s+([A-Za-z_]\w*)\(([^()]*)\)", _convert_cpp_parameters, text)
    text = re.sub(r"\s*<<\s*(?:std::)?endl\b", "", text)
    text = re.sub(r"\bcout\s*<<\s*(.*?)\s*;", r"print \1", text)
    text = re.sub(r"(?m)^print (.*)$", lambda m: "print " + m.group(1).replace("<<", ","), text)
    text = re.sub(r"\breturn\s+([^;]+);", r"return \1", text)
    text = re.sub(r"\breturn\s*;", "return", text)
    text = text.replace("&&", " and ").replace("||", " or ")
    text = re.sub(r"!(?!=)", "not ", text)
    text = re.sub(r"\{\s*", "{\\n", text)
    text = text.replace("}", "\n}\n")
    text = text.replace(";", "")
    out, depth = [], 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        while line.startswith("}"):
            depth -= 1
            out.append("fn end" if depth <= 0 else "# nested C++ block end: manual conversion required")
            line = line[1:].strip()
        if not line:
            continue
        opens = line.endswith("{")
        if opens:
            line = line[:-1].strip()
        if line:
            out.append(line)
        if opens:
            depth += 1
            if not line.startswith("fn "):
                out.append("# NOTE: C++ control-flow block requires manual Quark conversion")
    while depth > 0:
        out.append("fn end")
        depth -= 1
    return "\n".join(out) + ("\n" if out else "")


def _ios_comment(message):
    return f"# [Include-Or-Skip] {message}"


def _ios_negate_condition(condition):
    """Negate the simple comparison forms supported by Quark; never emit Python `not`."""
    condition = condition.strip()
    invert = {'==': '!=', '!=': '==', '>': '<=', '<': '>=', '>=': '<', '<=': '>'}
    match = re.fullmatch(r'\(?\s*(.+?)\s*(==|!=|>=|<=|>|<)\s*(.+?)\s*\)?', condition)
    if match:
        left, op, right = match.groups()
        return f'{left.strip()} {invert[op]} {right.strip()}'
    if re.fullmatch(r'[A-Za-z_]\w*', condition):
        return f'{condition} == false'
    return condition


def _ios_clean_expression(expr):
    expr = expr.strip().rstrip(';').strip()
    expr = re.sub(r'\btrue\b', 'true', expr, flags=re.I)
    expr = re.sub(r'\bfalse\b', 'false', expr, flags=re.I)
    expr = expr.replace('&&', ' and ').replace('||', ' or ')
    expr = re.sub(r'\bnot\s*\(([^()]+)\)', lambda m: _ios_negate_condition(m.group(1)), expr)
    expr = re.sub(r'\bnot\s+([A-Za-z_]\w*)', r'\\1 == false', expr)
    # Quark has no `not` expression. Convert common negated comparisons to
    # their equivalent inverse operator (and boolean names to == false).
    expr = re.sub(
        r'!\s*\(([^()]+)\)',
        lambda m: _ios_negate_condition(m.group(1)),
        expr
    )
    expr = re.sub(
        r'!\s*([A-Za-z_]\w*)\.empty\s*\(\)',
        lambda m: f'{m.group(1)}.size != 0',
        expr
    )
    expr = re.sub(r'\b([A-Za-z_]\w*)\.empty\s*\(\)', r'\1.size == 0', expr)
    expr = re.sub(r'\b([A-Za-z_]\w*)\.size\s*\(\)', r'\1.size', expr)
    expr = re.sub(r'!\s*([A-Za-z_]\w*)\b', r'\1 == false', expr)
    return expr


def _ios_container_default(kind, initializer=None):
    """Return a Quark literal for an STL container, preserving its broad semantics."""
    if initializer:
        value = initializer.strip()
        if value.startswith('{') and value.endswith('}'):
            inner = value[1:-1].strip()
            return '[' + inner + ']' if kind in {'vector', 'stack', 'priority_queue'} else '{' + inner + '}'
        if value.startswith('(') and value.endswith(')'):
            inner = value[1:-1].strip()
            return '[' + inner + ']' if kind in {'vector', 'stack', 'priority_queue'} else '{' + inner + '}'
    return '{}' if kind in {'queue', 'deque', 'min_priority_queue'} else '[]'


def _ios_value_expression(expression):
    """Turn a source value expression into a Quark value-producing expression."""
    expression = _ios_clean_expression(expression)
    call = re.fullmatch(r'([A-Za-z_]\w*)\s*\((.*)\)', expression)
    if call:
        name = call.group(1)
        if name in {'max', 'min', 'abs', 'round', 'sqrt', 'floor', 'ceil'}:
            return f'math native.{name}({call.group(2)})'
        return f'call {expression}'
    if re.search(r'[+*/%]|(?<![=!<>])-(?!>)|(?:==|!=|<=|>=|<|>)', expression):
        return f'math {expression}'
    return expression


def _ios_output_statement(items):
    """Build a Quark print statement, evaluating source-language function calls first."""
    prepared = []
    prelude = []
    for index, item in enumerate(items):
        item = item.strip()
        call = re.fullmatch(r'([A-Za-z_]\w*)\s*\((.*)\)', item)
        if call:
            temporary = f'_ios_output_value_{index}'
            prelude.append(f'let {temporary} = call {item}')
            prepared.append(temporary)
        else:
            prepared.append(_ios_clean_expression(item))
    prelude.append('print ' + ', '.join(prepared) if prepared else 'print ""')
    return '\n'.join(prelude)


def _ios_convert_statement(raw, language, container_kinds=None):
    """Convert one common statement; return None when it should be skipped."""
    line = raw.strip().rstrip(';').strip()
    # Canonicalise container accessors before declaration, output, or assignment parsing.
    for container_name, container_kind in (container_kinds or {}).items():
        if container_kind in {'priority_queue', 'min_priority_queue', 'stack'}:
            line = re.sub(rf'\b{re.escape(container_name)}\.(?:top|peek)\s*\(\)(?:\.unwrap\(\))?', f'{container_name}.peek', line)
            line = re.sub(rf'\b{re.escape(container_name)}\.pop\s*\(\)(?:\.unwrap\(\))?', f'{container_name}.pop', line)
        elif container_kind == 'queue':
            line = re.sub(rf'\b{re.escape(container_name)}\.front\s*\(\)', f'{container_name}.peek', line)
            line = re.sub(rf'\b{re.escape(container_name)}\.peek\s*\(\)', f'{container_name}.peek', line)
        else:
            line = re.sub(rf'\b{re.escape(container_name)}\.front\s*\(\)', f'{container_name}.front', line)
            line = re.sub(rf'\b{re.escape(container_name)}\.back\s*\(\)', f'{container_name}.back', line)
        line = re.sub(rf'\b{re.escape(container_name)}\.size\s*\(\)', f'{container_name}.size', line)
        line = re.sub(rf'\b{re.escape(container_name)}\.(?:empty|isEmpty)\s*\(\)', f'{container_name}.size == 0', line)
    if not line or line in {'{', '}'}:
        return ''
    # Output statements.
    if language in {'cpp', 'c'} and re.match(r'^(?:std::)?cout\s*<<', line):
        parts = re.split(r'\s*<<\s*', re.sub(r'^(?:std::)?cout\s*<<\s*', '', line))
        parts = [x.strip() for x in parts if x.strip() not in {'endl', 'std::endl'}]
        return _ios_output_statement(parts) if parts else 'print ""'
    if language == 'java' and re.match(r'^System\.out\.print(?:ln)?\s*\(', line):
        inside = line[line.find('(')+1:line.rfind(')')]
        return _ios_output_statement(split_print_items(inside))
    if language == 'javascript' and re.match(r'^console\.log\s*\(', line):
        inside = line[line.find('(')+1:line.rfind(')')]
        return _ios_output_statement(split_print_items(inside))
    if language == 'python' and re.match(r'^print\s*\(', line):
        inside = line[line.find('(')+1:line.rfind(')')].strip()
        return _ios_output_statement(split_print_items(inside))
    if language == 'rust' and re.match(r'^(?:println|print)!\s*\(', line):
        inside = line[line.find('(')+1:line.rfind(')')]
        # Expand the common Rust "{}" positional formatting form.
        if language == 'rust' and re.search(r'\{\}', inside):
            fmt = re.match(r'(["\'])(.*?)\1\s*(?:,\s*(.*))?$', inside)
            if fmt:
                pieces = fmt.group(2).split('{}')
                args = [x.strip() for x in (fmt.group(3) or '').split(',') if x.strip()]
                if len(pieces) == len(args) + 1:
                    output = []
                    for index, piece in enumerate(pieces):
                        if piece:
                            output.append(repr(piece))
                        if index < len(args):
                            output.append(args[index])
                    return 'print ' + ', '.join(output)
        if re.search(r'\{(?:\}|\d*\})', inside):
            return None
        return 'print ' + _ios_clean_expression(inside)
    if language == 'c' and re.match(r'^printf\s*\(', line):
        inside = line[line.find('(')+1:line.rfind(')')]
        fmt = re.match(r'(["\'])(.*?)\1\s*(?:,\s*(.*))?$', inside)
        if not fmt:
            return None
        pieces = [piece.replace(r'\n', '').replace(r'\t', '\t') for piece in re.split(r'%[diuoxXfFeEgGaAcsp]', fmt.group(2))]
        args = [x.strip() for x in (fmt.group(3) or '').split(',') if x.strip()]
        if len(pieces) != len(args) + 1:
            return None
        output = []
        for index, piece in enumerate(pieces):
            if piece:
                output.append(repr(piece))
            if index < len(args):
                output.append(args[index])
        return 'print ' + ', '.join(output) if output else 'print ""'
    if language == 'c' and re.match(r'^scanf\s*\(', line):
        inside = line[line.find('(')+1:line.rfind(')')]
        targets = re.findall(r'&\s*([A-Za-z_]\w*)', inside)
        return '\n'.join(f'input "" -> {target}' for target in targets) if targets else None
    # Input statements.
    if language in {'cpp', 'c'} and re.match(r'^(?:std::)?cin\s*>>', line):
        names = re.findall(r'>>\s*([A-Za-z_]\w*)', line)
        return '\n'.join(f'input "" -> {name}' for name in names) if names else None
    if language == 'python':
        m = re.fullmatch(r'([A-Za-z_]\w*)\s*=\s*input\((.*)\)', line)
        if m:
            prompt = m.group(2).strip() or '""'
            return f'input {prompt} -> {m.group(1)}'
    if language == 'javascript':
        m = re.fullmatch(r'(?:let|const|var)\s+([A-Za-z_]\w*)\s*=\s*prompt\((.*)\)', line)
        if m:
            return f'input {m.group(2).strip() or chr(34)+chr(34)} -> {m.group(1)}'
    if language == 'java':
        m = re.fullmatch(r'(?:String|int|double|float|long)\s+([A-Za-z_]\w*)\s*=\s*\w+\.(?:nextLine|next|nextInt|nextDouble)\(\)', line)
        if m:
            return f'input "" -> {m.group(1)}'
    if language == 'rust':
        m = re.fullmatch(r'let\s+mut\s+([A-Za-z_]\w*)\s*=\s*String::new\(\)', line)
        if m:
            return f'input "" -> {m.group(1)}'
    # Return statements.
    m = re.fullmatch(r'return(?:\s+(.*))?', line)
    if m:
        return 'return' + ((' ' + _ios_value_expression(m.group(1))) if m.group(1) else '')
    # C++ priority_queue with greater<T> is a min-heap.
    min_pq = re.fullmatch(
        r'(?:std::)?priority_queue\s*<(.+)>\s*([A-Za-z_]\w*)\s*(?:=\s*(\{.*\}|\(.*\)))?',
        line
    )
    if min_pq and language == 'cpp' and 'greater' in min_pq.group(1):
        return f'let {min_pq.group(2)} = {_ios_container_default("min_priority_queue", min_pq.group(3))}'
    # C++/Java collection declarations map onto Quark vectors.
    container = re.fullmatch(
        r'(?:(?:std::)?(vector|stack|queue|deque|priority_queue)\s*<[^>]+>|'
        r'(ArrayList|LinkedList|Stack|Queue|Deque|ArrayDeque|PriorityQueue)\s*<[^>]+>)\s+'
        r'([A-Za-z_]\w*)\s*(?:=\s*(\{.*\}|\(.*\)|new\s+[\w<>]+\s*\(\)))?',
        line
    )
    if container and language in {'cpp', 'java'}:
        cpp_kind, java_kind, name, initializer = container.groups()
        kind = cpp_kind or {
            'ArrayList': 'vector', 'LinkedList': 'deque', 'Stack': 'stack',
            'Queue': 'queue', 'Deque': 'deque', 'ArrayDeque': 'deque',
            'PriorityQueue': 'min_priority_queue'
        }.get(java_kind, 'vector')
        return f'let {name} = {_ios_container_default(kind, initializer)}'
    rust_container = re.fullmatch(
        r'let\s+mut\s+([A-Za-z_]\w*)(?:\s*:\s*(Vec|VecDeque|BinaryHeap)\s*<[^>]+>)?\s*=\s*(Vec|VecDeque|BinaryHeap)::new\(\)',
        line
    )
    if rust_container and language == 'rust':
        name, annotated_kind, constructor_kind = rust_container.groups()
        kind_name = annotated_kind or constructor_kind
        kind = {'Vec':'vector', 'VecDeque':'deque', 'BinaryHeap':'priority_queue'}[kind_name]
        return f'let {name} = {_ios_container_default(kind)}'

    # Typed declarations, including uninitialised variables and comma lists.
    if language in {'cpp', 'c', 'java'}:
        declaration = re.fullmatch(r'(?:const\s+)?(?:unsigned\s+|signed\s+)?(long\s+long|long|int|short|double|float|bool|boolean|char|String|string|auto)\s+(.+)', line)
        if declaration:
            dtype, declarators = declaration.groups()
            default = '\"\"' if dtype in {'String', 'string', 'char'} else ('false' if dtype in {'bool', 'boolean'} else '0')
            converted = []
            for item in declarators.split(','):
                part = re.fullmatch(r'([A-Za-z_]\w*)\s*(?:=\s*(.+))?', item.strip())
                if not part:
                    return None
                var_name, value = part.groups()
                converted.append(f'let {var_name} = {_ios_value_expression(value) if value is not None else default}')
            return '\n'.join(converted)
    elif language == 'javascript':
        m = re.fullmatch(r'(?:let|const|var)\s+([A-Za-z_]\w*)\s*=\s*(.+)', line)
        if m:
            return f'let {m.group(1)} = {_ios_value_expression(m.group(2))}'
    elif language == 'rust':
        m = re.fullmatch(r'let\s+(?:mut\s+)?([A-Za-z_]\w*)\s*:\s*(i8|i16|i32|i64|isize|u8|u16|u32|u64|usize|f32|f64|bool|String|char)(?:\s*=\s*(.*))?', line)
        if m:
            name, dtype, value = m.groups()
            default = 'false' if dtype == 'bool' else ('""' if dtype in {'String', 'char'} else '0')
            return f'let {name} = {_ios_value_expression(value) if value else default}'
        m = re.fullmatch(r'let\s+(?:mut\s+)?([A-Za-z_]\w*)\s*=\s*(.+)', line)
        if m:
            return f'let {m.group(1)} = {_ios_value_expression(m.group(2))}'
    # Already-normalised no-argument Quark vector operations (e.g. stack.pop()).
    if re.fullmatch(r'[A-Za-z_]\w*\.(?:push|pop|peek|size|min|max|sort|push_front|pop_back|front|back)', line):
        return line
    # Common STL container operations map to Quark vector operations.
    member = re.fullmatch(
        r'([A-Za-z_]\w*)\.(push|push_back|push_front|append|emplace|add|offer|poll|peek|remove|addFirst|addLast|removeFirst|removeLast|peekFirst|peekLast|pop|pop_back|pop_front|top|front|back|empty|size|isEmpty)\s*\((.*)\)',
        line
    )
    if member:
        obj, operation, args = member.groups()
        kind = (container_kinds or {}).get(obj)
        if operation == 'empty':
            return f'print {obj}.size == 0'
        if operation == 'size':
            return f'print {obj}.size'
        if kind in {'priority_queue', 'min_priority_queue'}:
            if operation in {'push', 'emplace', 'add', 'offer'} and args.strip():
                return f'{obj}.push({args})\n{obj}.sort'
            if operation in {'top', 'peek'}:
                return f'print {obj}.peek'
            if operation in {'pop', 'poll', 'remove'}:
                return f'{obj}.pop'
        if kind == 'deque':
            operation = {
                'addFirst':'push_front', 'addLast':'push', 'removeFirst':'pop',
                'removeLast':'pop_back', 'peekFirst':'front', 'peekLast':'back'
            }.get(operation, operation)
        if kind == 'queue':
            operation = {'add':'push', 'offer':'push', 'poll':'pop', 'remove':'pop', 'peek':'peek'}.get(operation, operation)
        if kind == 'vector':
            operation = {'add':'push'}.get(operation, operation)
        operation_map = {
            'push_back': 'push', 'append': 'push', 'emplace': 'push',
            'pop_front': 'pop', 'top': 'peek', 'front': 'front',
            'back': 'back', 'pop_back': 'pop_back'
        }
        operation = operation_map.get(operation, operation)
        return f'{obj}.{operation}({args})' if args.strip() else f'{obj}.{operation}'
    increment = re.fullmatch(r'([A-Za-z_]\w*)(\+\+|--)', line)
    if increment:
        name, op = increment.groups()
        return f'let {name} = math {name} {"+" if op == "++" else "-"} 1'
    # Basic function calls and assignments.
    m = re.fullmatch(r'([A-Za-z_]\w*)\s*\((.*)\)', line)
    if m:
        return f'call {m.group(1)}({m.group(2)})'
    # max(a, b) / min(a, b) become a conditional assignment because
    # these C++ helpers are not necessarily registered Quark natives.
    extremum = re.fullmatch(r'([A-Za-z_]\w*)\s*=\s*(max|min)\s*\(([^,]+),\s*([^()]+)\)', line)
    if extremum:
        target, operation, left, right = extremum.groups()
        comparator = '>' if operation == 'max' else '<'
        return f'if {right.strip()} {comparator} {left.strip()} then let {target} = {right.strip()}'
    py_len = re.fullmatch(r'([A-Za-z_]\w*)\s*=\s*len\(([A-Za-z_]\w*)\)', line)
    if py_len and language == 'python':
        return f'let {py_len.group(1)} = {py_len.group(2)}.size'
    assignment = re.fullmatch(r'([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*(\+=|-=|\*=|/=|=(?!=))\s*(.+)', line)
    if assignment:
        target, operator, value = assignment.groups()
        if operator == '=':
            expr = _ios_value_expression(value)
            needs_math = bool(re.search(r'[+*/%]|(?<![=!<>])-(?!>)', expr)) and not expr.startswith(('math ', 'call '))
            return f'let {target} = {"math " if needs_math else ""}{expr}'
        return f'let {target} = math {target} {operator[0]} ({_ios_clean_expression(value)})'
    # A simple expression-only line is not safely identifiable as a Quark statement.
    return None


def _ios_translate_brace_language(source, language):
    """Greedy translator for C/C++/Java/JS/Rust. Unsupported statements are marked."""
    # Remove comments while retaining line boundaries.
    source = re.sub(r'/\*.*?\*/', '', source, flags=re.S)
    source = re.sub(r'//[^\n]*', '', source)
    source = re.sub(r'^\s*#\s*include\b.*$', '', source, flags=re.M)
    source = re.sub(r'^\s*using\s+namespace\s+std\s*;\s*$', '', source, flags=re.M)
    source = source.replace('std::', '')
    # Normalise compact brace layouts such as `int f() { return 1; }`
    # while leaving initializer-list braces (which do not follow `)`) intact.
    source = re.sub(r'(\)\s*\{)\s*(?=\S)', r'\1\n', source)
    source = re.sub(r';\s*}', ';\n}', source)
    source = re.sub(r'}\s*else\s*{', '}\nelse {', source)
    lines = source.splitlines()
    container_kinds = {}
    for declaration_line in lines:
        declaration_line = declaration_line.strip().rstrip(';')
        min_pq_scan = re.search(r'(?:std::)?priority_queue\s*<(.+)>\s*([A-Za-z_]\w*)', declaration_line)
        if min_pq_scan and 'greater' in min_pq_scan.group(1):
            container_kinds[min_pq_scan.group(2)] = 'min_priority_queue'
        cm = re.search(
            r'(?:(?:std::)?(vector|stack|queue|deque|priority_queue)\s*<[^>]+>|'
            r'(ArrayList|LinkedList|Stack|Queue|Deque|ArrayDeque|PriorityQueue)\s*<[^>]+>)\s*[&*]?\s*([A-Za-z_]\w*)',
            declaration_line
        )
        if cm:
            cpp_kind, java_kind, container_name = cm.groups()
            detected_kind = cpp_kind or {
                'ArrayList':'vector', 'LinkedList':'deque', 'Stack':'stack',
                'Queue':'queue', 'Deque':'deque', 'ArrayDeque':'deque',
                'PriorityQueue':'min_priority_queue'
            }.get(java_kind, 'vector')
            if container_name not in container_kinds or container_kinds[container_name] != 'min_priority_queue':
                container_kinds[container_name] = detected_kind
        rust_cm = re.search(r'let\s+mut\s+([A-Za-z_]\w*)(?:\s*:\s*(Vec|VecDeque|BinaryHeap)\s*<[^>]+>)?\s*=\s*(Vec|VecDeque|BinaryHeap)::new\(\)', declaration_line)
        if rust_cm:
            rust_name, annotated_kind, constructor_kind = rust_cm.groups()
            container_kinds[rust_name] = {'Vec':'vector', 'VecDeque':'deque', 'BinaryHeap':'priority_queue'}[annotated_kind or constructor_kind]
    functions, main_block, loose = [], None, []
    i = 0
    patterns = {
        'cpp': re.compile(r'^(?:(?:static|inline|constexpr)\s+)*(?:(?:void|int|long(?:\s+long)?|double|float|bool|string|auto)|(?:std::)?(?:vector|stack|queue|deque|priority_queue)\s*<[^>]+>)\s+([A-Za-z_]\w*)\s*\((.*?)\)\s*\{\s*$'),
        'c': re.compile(r'^(?:(?:static|inline)\s+)*(?:void|int|long(?:\s+long)?|double|float|char\s*\*?)\s+([A-Za-z_]\w*)\s*\((.*?)\)\s*\{\s*$'),
        'java': re.compile(r'^(?:(?:public|private|protected|static|final)\s+)*(?:void|int|long|double|float|boolean|String)\s+([A-Za-z_]\w*)\s*\((.*?)\)\s*\{\s*$'),
        'javascript': re.compile(r'^(?:async\s+)?function\s+([A-Za-z_]\w*)\s*\((.*?)\)\s*\{\s*$'),
        'rust': re.compile(r'^(?:pub\s+)?fn\s+([A-Za-z_]\w*)\s*\((.*?)\)(?:\s*->\s*[A-Za-z_0-9:<>]+)?\s*\{\s*$'),
    }
    pattern = patterns[language]
    while i < len(lines):
        raw = lines[i].strip()
        m = pattern.match(raw)
        # Also accept C++/C/Java/JS/Rust main signatures through their normal pattern.
        if m:
            name, params = m.groups()
            depth, body, i = 1, [], i + 1
            while i < len(lines) and depth:
                current = lines[i]
                depth += current.count('{') - current.count('}')
                if depth > 0:
                    body.append(current)
                i += 1
            converted, unsupported = [], []
            control_stack = []
            last_closed_if = None
            for body_line in body:
                statement = body_line.strip()
                if not statement:
                    continue
                # Closing braces end the most recently opened translated loop/condition.
                if statement.startswith('}'):
                    if control_stack:
                        kind, _condition = control_stack.pop()
                        if kind == 'traverse':
                            converted.append('traverse end')
                        elif kind == 'if':
                            last_closed_if = _condition
                    remainder = statement[1:].strip()
                    if remainder in {'else {', 'else{'}:
                        if last_closed_if:
                            control_stack.append(('if',  _ios_negate_condition(last_closed_if)))
                            last_closed_if = None
                        else:
                            unsupported.append('else block without a supported preceding if')
                            control_stack.append(('skip', None))
                    elif remainder:
                        result = _ios_convert_statement(remainder, language, container_kinds)
                        if result is None: unsupported.append(remainder)
                        elif result: converted.extend(result.splitlines())
                    continue
                # Range-based loops and ordinary counted loops.
                loop_match = re.fullmatch(r'for\s*\(\s*(?:auto|int|long|size_t)?\s*([A-Za-z_]\w*)\s*:\s*([A-Za-z_]\w*)\s*\)\s*\{?', statement)
                counted_match = re.fullmatch(r'for\s*\(\s*(?:int|long|size_t)?\s*([A-Za-z_]\w*)\s*=\s*(-?\d+)\s*;\s*([^;]+);\s*\1\s*(\+\+|--|\+=\s*\d+|-=\s*\d+)\s*\)\s*\{?', statement)
                if loop_match:
                    var, vec = loop_match.groups()
                    converted.append(f'traverse {var} : {vec}')
                    control_stack.append(('traverse', None))
                    continue
                if counted_match:
                    var, initial, condition, update = counted_match.groups()
                    update = f'{var}+=1' if update == '++' else (f'{var}-=1' if update == '--' else update.replace(' ', ''))
                    converted.append(f'traverse {var}={initial}, {condition.strip()}, {update}')
                    control_stack.append(('traverse', None))
                    continue
                if statement.startswith('if') and '{' in statement:
                    condition = re.sub(r'^if\s*\((.*)\)\s*\{?$', r'\1', statement).strip()
                    control_stack.append(('if', _ios_clean_expression(condition)))
                    continue
                if statement in {'else {', 'else{'}:
                    if last_closed_if:
                        control_stack.append(('if',  _ios_negate_condition(last_closed_if)))
                        last_closed_if = None
                    else:
                        unsupported.append('else block without a supported preceding if')
                        control_stack.append(('skip', None))
                    continue
                else_if = re.fullmatch(r'else\s+if\s*\((.*)\)\s*\{?', statement)
                if else_if:
                    condition = _ios_clean_expression(else_if.group(1))
                    if last_closed_if:
                        control_stack.append(('if', f'({_ios_negate_condition(last_closed_if)}) and ({condition})'))
                        last_closed_if = None
                    else:
                        control_stack.append(('if', condition))
                    continue
                if statement in {'{', '};'}:
                    continue
                # Ignore a standalone brace; translate ordinary statements.
                chunks = [x.strip() for x in statement.split(';') if x.strip()]
                for chunk in chunks:
                    if any(kind == 'skip' for kind, _ in control_stack):
                        continue
                    result = _ios_convert_statement(chunk, language, container_kinds)
                    if result is None:
                        unsupported.append(chunk)
                    elif result:
                        for output_line in result.splitlines():
                            conditions = [cond for kind, cond in control_stack if kind == 'if' and cond]
                            if conditions:
                                output_line = 'if ' + ' and '.join(f'({c})' for c in conditions) + ' then ' + output_line
                            converted.append(output_line)
            # Close any translated loops whose closing brace was omitted from source lines.
            while control_stack:
                kind, _condition = control_stack.pop()
                if kind == 'traverse':
                    converted.append('traverse end')
            if unsupported and language == 'javascript':
                block = [_ios_comment(f"skipped entire JavaScript function '{name}' because it contains unsupported code: " + ' | '.join(unsupported[:3]))]
            else:
                if unsupported:
                    converted.insert(0, _ios_comment(f"unsupported statement(s) in {language} function '{name}' were skipped: " + ' | '.join(unsupported[:3])))
                block = [f'fn {name}({", ".join(_ios_parameter_names(params, language))})'] + converted + ['fn end']
            if name == 'main':
                main_block = block
            else:
                functions.extend(block)
            continue
        # Ignore language scaffolding that is not executable Quark code.
        if not raw or raw in {'}', '};'} or raw.startswith(('package ', 'import ', '#include', 'using namespace')):
            i += 1; continue
        if language == 'java' and re.match(r'^(?:public\s+)?class\s+\w+', raw):
            i += 1; continue
        if language == 'javascript' and raw.startswith(('export ', '"use strict"', "'use strict'")):
            i += 1; continue
        result = _ios_convert_statement(raw, language, container_kinds)
        if result is None:
            loose.append(_ios_comment(f"skipped unsupported {language} line: {raw}"))
        elif result:
            loose.extend(result.splitlines())
        i += 1
    out = functions + loose
    if main_block:
        out.extend(main_block)
    if not out:
        out = [_ios_comment(f'No supported {language} statements were found.')]
    out.insert(0, _ios_comment(f'{language.upper()} bridge; partial conversion only. Review every skipped or partially supported construct.'))
    return '\n'.join(out) + '\n'


def _ios_parameter_names(params, language):
    names = []
    for item in params.split(','):
        item = item.strip()
        if not item or item == 'void':
            continue
        if language in {'cpp', 'c', 'java'}:
            item = re.sub(r'\b(?:std::)?(?:vector|stack|queue|deque|priority_queue)\s*<[^>]+>', '', item)
            item = re.sub(r'\b(const|volatile|unsigned|signed|long|short|int|double|float|bool|boolean|string|String|char|auto|std)\b', '', item)
            item = item.replace('&', '').replace('*', '').strip()
        elif language == 'rust':
            item = item.split(':', 1)[0].strip()
            item = item.removeprefix('mut ').strip()
        if re.fullmatch(r'[A-Za-z_]\w*', item):
            names.append(item)
    return names


def _ios_convert_python_block(body):
    """Convert a Python indented block to Quark's one-line-if and explicit-loop syntax."""
    converted, unsupported = [], []
    stack = []
    last_if = {}
    for indent, statement in body:
        if not statement or statement.startswith('#'):
            continue
        while stack and indent <= stack[-1][0]:
            old_indent, kind, condition = stack.pop()
            if kind == 'traverse':
                converted.append('traverse end')
            elif kind == 'loop':
                converted.append('loop end')
            elif kind == 'if':
                last_if[old_indent] = condition

        if_match = re.fullmatch(r'if\s+(.+):', statement)
        elif_match = re.fullmatch(r'elif\s+(.+):', statement)
        if if_match:
            condition = _ios_clean_expression(if_match.group(1))
            stack.append((indent, 'if', condition))
            continue
        if elif_match:
            previous = last_if.pop(indent, None)
            condition = _ios_clean_expression(elif_match.group(1))
            if previous:
                condition = f'({_ios_negate_condition(previous)}) and ({condition})'
            stack.append((indent, 'if', condition))
            continue
        if statement == 'else:':
            previous = last_if.pop(indent, None)
            if previous:
                stack.append((indent, 'if', _ios_negate_condition(previous)))
            else:
                unsupported.append(statement)
            continue

        for_match = re.fullmatch(r'for\s+([A-Za-z_]\w*)\s+in\s+([A-Za-z_]\w*):', statement)
        range_match = re.fullmatch(r'for\s+([A-Za-z_]\w*)\s+in\s+range\(([^()]*)\):', statement)
        while_match = re.fullmatch(r'while\s+(.+):', statement)
        if for_match:
            variable, collection = for_match.groups()
            converted.append(f'traverse {variable} : {collection}')
            stack.append((indent, 'traverse', None))
            continue
        if range_match:
            variable, args = range_match.groups()
            parts = [part.strip() for part in args.split(',')]
            if len(parts) == 1:
                initial, stop, step = '0', parts[0], '1'
            elif len(parts) == 2:
                initial, stop, step = parts[0], parts[1], '1'
            elif len(parts) == 3:
                initial, stop, step = parts
            else:
                unsupported.append(statement)
                continue
            if step.startswith('-'):
                converted.append(f'traverse {variable}={initial}, {variable} > {stop}, {variable}-= {step.lstrip("-")}')
            else:
                converted.append(f'traverse {variable}={initial}, {variable} < {stop}, {variable}+= {step}')
            stack.append((indent, 'traverse', None))
            continue
        if while_match:
            condition = _ios_clean_expression(while_match.group(1))
            converted.append(f'game loop {condition}')
            stack.append((indent, 'loop', None))
            continue

        result = _ios_convert_statement(statement, 'python')
        if result is None:
            unsupported.append(statement)
            continue
        if result:
            active_conditions = [cond for _level, kind, cond in stack if kind == 'if' and cond]
            for output_line in result.splitlines():
                if active_conditions:
                    output_line = 'if ' + ' and '.join(f'({cond})' for cond in active_conditions) + ' then ' + output_line
                converted.append(output_line)

    while stack:
        _indent, kind, _condition = stack.pop()
        if kind == 'traverse':
            converted.append('traverse end')
        elif kind == 'loop':
            converted.append('loop end')
    return converted, unsupported


def _ios_translate_python(source):
    """Translate a supported Python subset; skip an unsupported function as a complete block."""
    lines = source.splitlines()
    out, i, main_block = [], 0, None
    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()
        if not stripped or stripped.startswith('#') or stripped.startswith(('import ', 'from ')):
            i += 1
            continue
        m = re.match(r'^def\s+([A-Za-z_]\w*)\s*\((.*?)\)\s*:\s*$', stripped)
        if m:
            name, params = m.groups()
            indent = len(raw) - len(raw.lstrip())
            body, i = [], i + 1
            while i < len(lines):
                candidate = lines[i]
                candidate_indent = len(candidate) - len(candidate.lstrip())
                if candidate.strip() and candidate_indent <= indent:
                    break
                body.append((candidate_indent, candidate.strip()))
                i += 1
            converted, bad = _ios_convert_python_block(body)
            if bad:
                block = [_ios_comment(f"skipped entire Python function '{name}' because it contains unsupported code: " + ' | '.join(bad[:3]))]
            else:
                block = [f"fn {name}({', '.join(_ios_parameter_names(params, 'python'))})"] + converted + ['fn end']
            if name == 'main':
                main_block = block
            else:
                out.extend(block)
            continue
        if stripped in {"if __name__ == '__main__':", 'if __name__ == "__main__":'}:
            indent = len(raw) - len(raw.lstrip())
            body, i = [], i + 1
            while i < len(lines):
                candidate = lines[i]
                candidate_indent = len(candidate) - len(candidate.lstrip())
                if candidate.strip() and candidate_indent <= indent:
                    break
                body.append((candidate_indent, candidate.strip()))
                i += 1
            converted, bad = _ios_convert_python_block(body)
            main_block = ['fn main'] + converted
            if bad:
                main_block.insert(0, _ios_comment('unsupported Python entry-point statements were skipped: ' + ' | '.join(bad[:3])))
            main_block.append('fn end')
            continue
        result = _ios_convert_statement(stripped, 'python')
        if result is None:
            out.append(_ios_comment(f'skipped unsupported Python line: {stripped}'))
        elif result:
            out.extend(result.splitlines())
        i += 1
    if main_block:
        out.extend(main_block)
    out.insert(0, _ios_comment('PYTHON bridge; partial conversion only. Unsupported functions are skipped as complete blocks.'))
    return '\n'.join(out) + '\n'
def _gemini_translate(source, language, source_name="<source>"):
    """Translate a complete source unit with Gemini, preserving semantics where possible."""
    api_key = (GEMINI_API_KEY or "").strip()
    if not api_key:
        qprint("Translation info: Gemini key not set; using Include-Or-Skip translation.")
        return None
    prompt = f"""You are the semantic compiler backend for the Quark 6.0 programming language.
Translate the COMPLETE {language} source unit named {source_name!r} into valid Quark 6.0 source.
Understand the program's intent, control flow, data structures, function boundaries, types, and dependencies before translating. Do not translate line-by-line mechanically. Prefer idiomatic, efficient Quark implementations.
Quark syntax: variables use `let name = value`; math expressions use `math expression`; functions use `fn name(args)` ... `fn end`; exported module functions use `public fn`; function calls use `call name(args)`; return uses `return value`; loops use `traverse` or `game loop` with their matching end markers; objects use `class` ... `class end`; struct-like records use `case Name` with `let field = default` declarations and `case end`; booleans are true/false and none is none; vectors use [..] or {{..}}.
Rules: output ONLY Quark source code, no Markdown fences or explanations. Preserve behavior. If a source feature cannot be represented faithfully, add a concise Quark comment explaining the limitation rather than inventing behavior. Avoid Python syntax. Do not emit unsupported Quark features.
SOURCE START
{source}
SOURCE END"""
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.1, "maxOutputTokens": 12000}}
    request = urllib.request.Request(endpoint, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "x-goog-api-key": api_key}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
        text_parts = result.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        translated = "\n".join(part.get("text", "") for part in text_parts).strip()
        translated = re.sub(r"^```(?:quark|qk)?\s*|\s*```$", "", translated, flags=re.I)
        if not translated:
            raise ValueError("Gemini returned an empty translation")
        structural_errors = _quark_source_check(translated.splitlines(), source_name)
        if structural_errors:
            details = "; ".join(f"line {n}: {msg}" for n, msg in structural_errors[:5])
            raise ValueError("Gemini output failed Quark block validation: " + details)
        return translated + "\n"
    except Exception as exc:
        qprint(f"Translation Warning: Gemini translation failed ({type(exc).__name__}: {exc}); using Include-Or-Skip instead.")
        return None


def _ios_translate(source, language, source_name='<source>'):
    gemini_result = _gemini_translate(source, language, source_name)
    if gemini_result is not None:
        return gemini_result
    language = language.lower().lstrip('.')
    aliases = {'c++':'cpp', 'js':'javascript', 'py':'python', 'rs':'rust'}
    language = aliases.get(language, language)
    if language == 'cpp':
        return _ios_translate_brace_language(source, 'cpp')
    if language in {'c', 'java', 'javascript', 'rust'}:
        return _ios_translate_brace_language(source, language)
    if language == 'python':
        return _ios_translate_python(source)
    raise ValueError(f"unsupported source language '{language}'. Supported: C, C++, Java, Python, JavaScript, Rust.")


def _translate_command(spec):
    match = re.fullmatch(r"translate(?:\[(code|run)\])?\s+(.+)", spec.strip(), re.I)
    if not match:
        qprint("Translate Error: use translate[code|run] <source-file> (C, C++, Java, Python, JavaScript, Rust).")
        return
    mode, filename = match.groups()
    filename = filename.strip().strip('"')
    extension = os.path.splitext(filename)[1].lower()
    language_by_extension = {'.cpp':'cpp', '.cc':'cpp', '.cxx':'cpp', '.c':'c', '.java':'java', '.py':'python', '.js':'javascript', '.mjs':'javascript', '.rs':'rust'}
    language = language_by_extension.get(extension)
    if not language:
        qprint(f"Translate Error: unsupported extension '{extension}'. Supported: .c, .cpp, .java, .py, .js, .rs.")
        return
    if not os.path.isfile(filename):
        qprint(f"Translate Error: source file '{filename}' was not found.")
        return
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            converted = _ios_translate(f.read(), language, filename)
    except (OSError, UnicodeError, ValueError) as exc:
        qprint(f"Translate Error: {exc}")
        return
    if mode and mode.lower() == 'code':
        qprint('.qk Code (Gemini translation):' if GEMINI_API_KEY else '.qk Code (Include-Or-Skip):')
        qprint(converted.rstrip())
    else:
        qprint('.qk Code (Gemini translation):' if GEMINI_API_KEY else '.qk Code (Include-Or-Skip):')
        qprint(converted.rstrip())
        if mode and mode.lower() == 'run':
            qprint('Output:')
            run_code(converted.splitlines(), source_file=f'<translated {filename}>')
            if re.search(r'(?m)^fn main(?:\(|$)', converted):
                run_code(['call main'], source_file=f'<translated {filename}>')
        elif not mode:
            qprint('Output:')
            run_code(converted.splitlines(), source_file=f'<translated {filename}>')
            if re.search(r'(?m)^fn main(?:\(|$)', converted):
                run_code(['call main'], source_file=f'<translated {filename}>')


def _collect_top_level_declarations(lines):
    """Return only top-level function/class declarations, preserving their bodies."""
    declarations = []
    index = 0
    while index < len(lines):
        line = sanitize_line(lines[index])
        if line.startswith("class "):
            end = find_matching_block_end(lines, index, "class", "class end")
            if end < 0:
                index += 1
                continue
            declarations.extend(lines[index:end + 1])
            index = end + 1
            continue
        if is_function_declaration(line):
            end = find_matching_block_end(lines, index, "fn", "fn end")
            if end < 0:
                index += 1
                continue
            declarations.extend(lines[index:end + 1])
            index = end + 1
            continue
        index += 1
    return declarations


def _test_target(target):
    """Validate source, load it, and run bounded smoke tests without retaining state."""
    global variables, functions, function_visibility, function_parameters
    global CLASS_DEFINITIONS, TEST_EXECUTION_BUDGET
    target = target.strip().strip('"')
    local = target.lower().startswith("local ")
    if local:
        target = target[6:].strip()
    name = target[:-3] if target.endswith(".qk") else target
    local_function = False
    if local:
        if name in SCRIPT_STORE:
            lines, filename = list(SCRIPT_STORE[name]), f"<local script {name}>"
        elif name in functions and function_visibility.get(name, "private") != "public":
            params = function_parameters.get(name, [])
            lines = [f"fn {name}({', '.join(params)})"] + list(functions[name]) + ["fn end"]
            filename = f"<local function {name}>"
            local_function = True
        else:
            qprint(f"Test Error: local script or private function '{name}' was not found.")
            return
    else:
        filename = target if target.endswith(".qk") else target + ".qk"
        if not os.path.isfile(filename):
            qprint(f"Test Error: file '{filename}' was not found.")
            return
        try:
            with open(filename, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except OSError as exc:
            qprint(f"Test Error: {exc}")
            return
    qprint(f"QUARK TEST — {filename}")
    qprint("[1/3] Source structure validation...")
    problems = _quark_source_check(lines, filename)
    if problems:
        qprint(f"STATUS: FAILED — {len(problems)} structural error(s).")
        for number, message in problems:
            qprint(f"  Line {number}: {message}")
        return
    qprint("STATUS: PASSED — block structure is valid.")
    qprint("[2/3] Loading declarations...")
    snapshot = (copy.deepcopy(variables), copy.deepcopy(functions),
                copy.deepcopy(function_visibility), copy.deepcopy(function_parameters),
                copy.deepcopy(CLASS_DEFINITIONS), set(DERIVED_TYPES),
                copy.deepcopy(STATIC_VARIABLES))
    previous_budget = TEST_EXECUTION_BUDGET
    total_start = time.perf_counter()
    tested, skipped, failures, slowest = 0, 0, 0, 0.0
    try:
        if local_function:
            functions.pop(name, None)
            function_visibility.pop(name, None)
            function_parameters.pop(name, None)
        old_functions, old_classes = set(functions), set(CLASS_DEFINITIONS)
        errors_before_load = ERROR_COUNT
        declarations = _collect_top_level_declarations(lines)
        TEST_EXECUTION_BUDGET = 10000
        run_code(declarations, source_file=filename)
        load_elapsed = time.perf_counter() - total_start
        if ERROR_COUNT > errors_before_load:
            qprint("STATUS: FAILED — declaration loading reported interpreter errors; smoke tests were not started.")
            return
        new_functions = [n for n in functions if n not in old_functions]
        new_classes = [n for n in CLASS_DEFINITIONS if n not in old_classes]
        qprint(f"STATUS: LOADED — {len(new_functions)} function(s), {len(new_classes)} class(es).")
        qprint("[3/3] Bounded smoke tests...")
        def run_probe(call_line):
            nonlocal tested, failures, slowest
            global TEST_EXECUTION_BUDGET
            base_state = (copy.deepcopy(variables), copy.deepcopy(functions),
                          copy.deepcopy(function_visibility), copy.deepcopy(function_parameters),
                          copy.deepcopy(CLASS_DEFINITIONS), set(DERIVED_TYPES),
                          copy.deepcopy(STATIC_VARIABLES))
            old_errors = ERROR_COUNT
            capture = io.StringIO()
            TEST_EXECUTION_BUDGET = 10000
            started = time.perf_counter()
            try:
                with contextlib.redirect_stdout(capture):
                    run_code([call_line], source_file=f"<test {call_line[:48]}>")
                elapsed = time.perf_counter() - started
                slowest = max(slowest, elapsed)
                if ERROR_COUNT > old_errors:
                    failures += 1
                else:
                    tested += 1
            except Exception as exc:
                failures += 1
                qprint(f"FAILED: {call_line} — {type(exc).__name__}: {exc}")
            finally:
                variables.clear(); variables.update(base_state[0])
                functions.clear(); functions.update(base_state[1])
                function_visibility.clear(); function_visibility.update(base_state[2])
                function_parameters.clear(); function_parameters.update(base_state[3])
                CLASS_DEFINITIONS.clear(); CLASS_DEFINITIONS.update(base_state[4])
                DERIVED_TYPES.clear(); DERIVED_TYPES.update(base_state[5])
                STATIC_VARIABLES.clear(); STATIC_VARIABLES.update(base_state[6])

        for fn_name in new_functions:
            params = function_parameters.get(fn_name, [])
            body = functions.get(fn_name, [])
            unsafe = any(re.match(r"^(input|read|write|append|play|python|import|run|wait)\b", sanitize_line(x), re.I) for x in body)
            if unsafe:
                skipped += 1
                continue
            if not params:
                run_probe(f"call {fn_name}")
                continue
            # Generate a small set of deterministic stress probes. Parameter names
            # provide only a weak hint; these are probes, not proof of coverage.
            values = []
            for param in params:
                lowered = param.lower()
                if any(tag in lowered for tag in ("str", "text", "word", "name")):
                    values.append(['', 'x', 'x' * 1024])
                elif any(tag in lowered for tag in ("vec", "arr", "list", "items")):
                    values.append([QuarkVector([], "stack"), QuarkVector(list(range(64)), "stack")])
                else:
                    values.append([0, 1, -1, 1_000_000])
            # Keep combinations bounded: one uniform stress case at a time.
            for case_index in range(max(len(v) for v in values)):
                selected = [v[min(case_index, len(v)-1)] for v in values]
                arg_names = []
                for index, value in enumerate(selected):
                    arg_name = f"_quark_test_arg_{index}"
                    variables[arg_name] = value
                    arg_names.append(arg_name)
                run_probe(f"call {fn_name}({', '.join(arg_names)})")
        for class_name in new_classes:
            definition = CLASS_DEFINITIONS[class_name]
            ctor = definition.get("methods", {}).get("_init")
            params = (ctor or {}).get("parameters") or definition.get("arguments", [])
            ctor_args = [0 for _ in params]
            arg_names = []
            for index, value in enumerate(ctor_args):
                arg_name = f"_quark_test_ctor_{index}"
                variables[arg_name] = value
                arg_names.append(arg_name)
            base_variables = copy.deepcopy(variables)
            try:
                TEST_EXECUTION_BUDGET = 10000
                t0 = time.perf_counter()
                obj = _instantiate_quark_class(class_name, ctor_args)
                slowest = max(slowest, time.perf_counter() - t0)
                tested += 1
                for method_name, method in definition.get("methods", {}).items():
                    if method_name == "_init" or method.get("visibility") != "public":
                        continue
                    if method.get("parameters"):
                        skipped += 1
                        continue
                    TEST_EXECUTION_BUDGET = 10000
                    t0 = time.perf_counter()
                    method_errors_before = ERROR_COUNT
                    try:
                        with contextlib.redirect_stdout(io.StringIO()):
                            _invoke_quark_method(obj, method, [])
                        slowest = max(slowest, time.perf_counter() - t0)
                        if ERROR_COUNT > method_errors_before:
                            failures += 1
                        else:
                            tested += 1
                    except Exception as exc:
                        failures += 1
                        qprint(f"FAILED: {class_name}.{method_name} — {type(exc).__name__}: {exc}")
            except Exception as exc:
                failures += 1
                qprint(f"FAILED: class {class_name} constructor — {type(exc).__name__}: {exc}")
            finally:
                variables.clear(); variables.update(base_variables)
        total_elapsed = time.perf_counter() - total_start
        qprint(f"STATUS: {'COMPLETED' if not failures else 'COMPLETED WITH FAILURES'} — {tested} test(s), {skipped} skipped, {failures} failed.")
        qprint(f"Slowest observed smoke-test runtime: {slowest:.6f} s")
        qprint(f"Declaration/load time: {load_elapsed:.6f} s")
        qprint(f"Total test time: {total_elapsed:.6f} s")
        qprint("LIMITATION: observed timings are not a proven worst-case runtime or complexity bound.")
    except Exception as exc:
        qprint(f"STATUS: FAILED — {type(exc).__name__}: {exc}")
    finally:
        variables.clear(); variables.update(snapshot[0])
        functions.clear(); functions.update(snapshot[1])
        function_visibility.clear(); function_visibility.update(snapshot[2])
        function_parameters.clear(); function_parameters.update(snapshot[3])
        CLASS_DEFINITIONS.clear(); CLASS_DEFINITIONS.update(snapshot[4])
        DERIVED_TYPES.clear(); DERIVED_TYPES.update(snapshot[5])
        STATIC_VARIABLES.clear(); STATIC_VARIABLES.update(snapshot[6])
        TEST_EXECUTION_BUDGET = previous_budget


_SHELL_EXECUTED = object()

def _run_shell_payload(payload):
    """Execute a Quark statement or statements supplied as text or a variable."""
    payload = sanitize_line(payload)
    if not payload:
        qprint("Shell Error: expected a command or a string variable.")
        return

    # A bare identifier names a variable containing the command text.
    if re.fullmatch(r"[A-Za-z_]\w*", payload) and payload in variables:
        value = variables[payload]
        if not isinstance(value, str):
            qprint(f"Shell Error: variable '{payload}' must contain command text (string).")
            return
        payload = value
    elif len(payload) >= 2 and payload[0] == payload[-1] and payload[0] in ("'", '\"'):
        value = parse_literal(payload)
        if not isinstance(value, str):
            qprint("Shell Error: quoted shell payload must be a string.")
            return
        payload = value

    statements = [sanitize_line(part) for part in str(payload).splitlines()]
    statements = [part for part in statements if part and not part.startswith("#")]
    if not statements:
        qprint("Shell Error: command text is empty.")
        return
    for statement in statements:
        # Shell payloads may contain full Quark statements, including
        # function calls. `execute()` handles ordinary commands, while
        # `run_code()` owns the language-level `call name(...)` syntax.
        if re.match(r"^call\s+", statement, re.I):
            run_code([statement])
        else:
            execute(statement)


def parse_print_item(item):
    item = sanitize_line(item)
    if not item:
        return ""

    if item.startswith("shell "):
        _run_shell_payload(item[6:].strip())
        return _SHELL_EXECUTED

    if item.startswith("math "):
        try:
            return str(evaluate_expression(item[5:]))
        except Exception as exc:
            return f"Math Error: {exc} //Found By Quark Diagnostic!"

    if item.startswith("call "):
        # A function call inside print is executed for its side effects, but
        # its return value is not implicitly printed. Any explicit `print`
        # statements inside the function still produce their own output.
        try:
            _evaluate_quark_value(item)
            return _SHELL_EXECUTED
        except Exception as exc:
            return f"Function Error: {exc} //Found By Quark Diagnostic!"

    if item.startswith("native.") or item.startswith("type ") or item.startswith("read ") or item.startswith("to_string(") or item.startswith("to_int(") or item == "time":
        try:
            value = _evaluate_quark_value(item)
            return "none" if value is None else str(value)
        except Exception as exc:
            return f"Value Error: {exc} //Found By Quark Diagnostic!"

    if item.startswith("random "):
        if RANDOM_OVERRIDE is not None:
            return str(RANDOM_OVERRIDE)
        random_target = item[7:].strip()
        if random_target in variables and isinstance(variables[random_target], QuarkVector):
            vector = variables[random_target]
            if not vector.elements:
                return f"Vector Error: cannot choose a random element from empty vector '{random_target}'."
            return str(random.choice(vector.elements))
        try:
            low, high = parse_random_args(random_target)
            return str(random.randint(low, high))
        except Exception:
            return "Random Error: expected 'random <min> <max>' or 'random <vector>'. //Found By Quark Diagnostic!"

    if re.fullmatch(r"[A-Za-z_]\w*\.(?:push|pop|peek|size|min|max|sort|push_front|pop_back|front|back)(?:\(.*\))?", item, re.I) or re.fullmatch(r"[A-Za-z_]\w*\.(?:insert|push|remove|sort|find|count)\(.*\)", item, re.I) or re.fullmatch(r"[A-Za-z_]\w*\.[A-Za-z_]\w*\(.*\)", item):
        try:
            value = _evaluate_quark_value(item)
            return "none" if value is None else str(value)
        except Exception as exc:
            return f"Value Error: {exc} //Found By Quark Diagnostic!"

    chained_field_access = re.fullmatch(r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*){2,})", item)
    if chained_field_access:
        try:
            value = _evaluate_quark_value(item)
            return str(value)
        except Exception as exc:
            return f"Class Access Error: {exc} //Found By Quark Diagnostic!"

    field_access = re.fullmatch(r"([A-Za-z_]\w*)\.([A-Za-z_]\w*)", item)
    if field_access:
        base, field = field_access.groups()
        obj = variables.get(base)
        if isinstance(obj, QuarkObject):
            return str(getattr(obj, field))
    if item in variables:
        return f"<class> {variables[item].__dict__.get('_quark_class_name', 'Unknown').split('::')[-1]}" if isinstance(variables[item], QuarkObject) else str(variables[item])

    if item.startswith("'") and item.endswith("'") and len(item) > 1:
        inner = item[1:-1]
        if inner == "time":
            return time.strftime("%H:%M:%S")
        if inner in variables:
            return str(variables[inner])
        return inner

    if item.startswith('"') and item.endswith('"'):
        try:
            return ast.literal_eval(item)
        except Exception:
            return item[1:-1]

    if re.fullmatch(r"[A-Za-z_]\w*(?:\([^()]*\))+", item):
        resolved = parse_literal(safe_substitute(item))
        return resolved if isinstance(resolved, str) else str(resolved)
    return item

def _execute_impl(line):
    global variables, GLOBAL_UNIFIED, GLOBAL_SCOPE
    line = sanitize_line(line)
    if not line or line.startswith("#"):
        return
    imported_root = re.match(r"^(?:let\s+)?([A-Za-z_]\w*)(?=\.|\()", line)
    if imported_root and imported_root.group(1) in IMPORTED_VARIABLES and not GLOBAL_UNIFIED:
        mutating_call = re.match(r"^[A-Za-z_]\w*\.(?:push|pop|sort|push_front|pop_back|insert|remove|clear)\b", line, re.I)
        indexed_write = line.startswith("let ") and "=" in line
        if mutating_call or indexed_write:
            qprint(f"Module Warning: '{imported_root.group(1)}' is an imported module value and is read-only; use a separate copy or enable bypass::global.")
            return
    unsupported_method = re.fullmatch(r"([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\(.*\)", line)
    if unsupported_method:
        object_name, method_name = unsupported_method.groups()
        if isinstance(variables.get(object_name), QuarkVector) and method_name.lower() not in {"push", "pop", "peek", "size", "min", "max", "sort", "push_front", "pop_back", "front", "back"}:
            qprint(f"Vector Error: Unsupported Operation '{method_name}()' On <class> 'Vectors'. Did You Mean 'push(value)'? Refer QuarkDocs or use help() for vector syntax.")
            return

    # A function named _<keyword> can override that keyword's command syntax.
    # Overrides only activate once the function has been declared (including
    # declarations nested inside a case/setup function that has been called).
    if OVERRIDE_EXECUTION_DEPTH == 0:
        command_match = re.match(r"^([A-Za-z_]\w*)\s*(.*)$", line)
        if command_match:
            command_name, raw_arguments = command_match.groups()
            override_name = "_" + command_name
            module_override = f"{CURRENT_MODULE}::{override_name}" if CURRENT_MODULE else None
            selected_override = module_override if module_override in functions else override_name
            override_short_name = selected_override.rsplit("::", 1)[-1]
            override_keyword = override_short_name[1:] if override_short_name.startswith("_") else override_short_name
            override_is_bypassed = (UNDERSCORE_FN_BYPASS_ALL or override_keyword.lower() in UNDERSCORE_FN_BYPASS)
            if selected_override in functions and selected_override != command_name and not override_is_bypassed:
                params = function_parameters.get(selected_override, [])
                # Preserve quoted tokens while allowing a text parameter to
                # absorb multiple words before the remaining positional args.
                tokens = re.findall(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[^\s,]+', raw_arguments)
                values = []
                pos = 0
                for param_index, param in enumerate(params):
                    if param == "_text":
                        trailing = len(params) - param_index - 1
                        take = max(0, len(tokens) - pos - trailing)
                        captured = " ".join(tokens[pos:pos + take])
                        if captured.startswith(("'", '"')) and captured.endswith(captured[:1]) and len(captured) >= 2:
                            text_value = parse_literal(captured)
                        else:
                            text_value = captured
                        values.append(repr(text_value))
                        pos += take
                    else:
                        if pos >= len(tokens):
                            values.append("none")
                        else:
                            values.append(tokens[pos])
                            pos += 1
                if pos < len(tokens) and not any(param == "_text" for param in params):
                    qprint(f"Function Argument Error: override '{selected_override}' received too many command arguments.")
                    return
                call_args = ", ".join(values)
                run_code([f"call {selected_override}({call_args})"])
                return

    shell_match = re.match(r"^shell(?:\s+(.+))?$", line, re.I)
    if shell_match:
        _run_shell_payload(shell_match.group(1) or "")
        return

    python_match = re.match(r"^python(?:\s+(.+))?$", line, re.S)
    if python_match:
        payload = python_match.group(1) or ""
        return _run_python_payload(payload)

    global_scope_bypass = re.fullmatch(r"bypass::global(?:\s+(on|off|reset))?", line, re.I)
    if global_scope_bypass:
        action = (global_scope_bypass.group(1) or "on").lower()
        if action in {"off", "reset"}:
            GLOBAL_UNIFIED = False
            qprint("Unified global scope disabled.")
        else:
            # Imported values are merged only when the shell has no value; the
            # shell's existing binding always wins on a name collision.
            for module_values in MODULE_VARIABLES.values():
                for key, value in module_values.items():
                    if key not in variables:
                        variables[key] = copy.deepcopy(value)
                        IMPORTED_VARIABLES.add(key)
            GLOBAL_SCOPE = variables
            GLOBAL_UNIFIED = True
            qprint("Unified global scope enabled; existing shell values take precedence.")
        return

    static_bypass = re.fullmatch(r"bypass::static\(\s*([A-Za-z_]\w*)\s*\)", line, re.I)
    if static_bypass:
        name = static_bypass.group(1)
        STATIC_VARIABLES.discard(name)
        qprint(f"Static bypass applied to '{name}'.")
        return

    user_diag = re.match(r"^(error|warning)\s+(.+)$", line, re.I)
    if user_diag:
        global _USER_DIAGNOSTIC_OVERRIDE
        kind, message = user_diag.groups()
        _USER_DIAGNOSTIC_OVERRIDE = ("error" if kind.lower() == "error" else "warning", "unverified")
        try:
            qprint(message)
        finally:
            _USER_DIAGNOSTIC_OVERRIDE = None
        return

    hashmap_call = re.fullmatch(r"([A-Za-z_]\w*)\.(insert|push|remove|sort|find|count)\((.*)\)", line, re.I)
    if hashmap_call and isinstance(variables.get(hashmap_call.group(1)), QuarkHashMap):
        try:
            return _evaluate_quark_value(line)
        except Exception as exc:
            qprint(f"Hashmap Error: {exc} //Found By Quark Diagnostic!")
            return

    object_method = re.fullmatch(r"([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\((.*)\)", line)
    if object_method:
        object_name, method_name, args_text = object_method.groups()
        obj = variables.get(object_name)
        if isinstance(obj, QuarkObject):
            class_name = obj.__dict__.get("_quark_class_name")
            definition = CLASS_DEFINITIONS.get(class_name) or CLASS_DEFINITIONS.get(f"{CURRENT_MODULE}::{class_name}")
            method = definition.get("methods", {}).get(method_name) if definition else None
            if method is None:
                qprint(f"Class Error: method '{method_name}' is not defined on {class_name}.")
                return
            if method.get("visibility") != "public":
                qprint(f"Class Access Error: method '{method_name}' is private.")
                return
            try:
                args = [] if not args_text.strip() else [_evaluate_call_argument(a) for a in split_print_items(args_text)]
                result = _invoke_quark_method(obj, method, args)
                return result.value if isinstance(result, _FunctionReturnSignal) else None
            except Exception as exc:
                qprint(f"Class Method Error: {exc} //Found By Quark Diagnostic!")
                return

    vector_call = re.fullmatch(r"([A-Za-z_]\w*)\.(push|pop|peek|size|min|max|sort|push_front|pop_back|front|back)(?:\((.*)\))?", line, re.I)
    if vector_call:
        name, operation_name, args_text = vector_call.groups()
        operation_name = operation_name.lower()
        vec = variables.get(name)
        if not isinstance(vec, QuarkVector):
            qprint(f"Vector Error: '{name}' is not a valid vector.")
            return
        if name in STATIC_VARIABLES and operation_name in {"push", "pop", "sort"}:
            qprint(f"Static Error: vector '{name}' is frozen; use bypass::static({name}) to unfreeze it.")
            return
        if operation_name == "size" and args_text is None:
            return vec.length()
        elif operation_name == "min" and args_text is None:
            if not vec.elements: return None
            try: return min(vec.elements)
            except TypeError: qprint("Type Error: min requires mutually comparable vector elements.")
        elif operation_name == "max" and args_text is None:
            if not vec.elements: return None
            try: return max(vec.elements)
            except TypeError: qprint("Type Error: max requires mutually comparable vector elements.")
        elif operation_name == "peek" and args_text is None:
            return vec.peek()
        elif operation_name == "push" and args_text is not None:
            vec.push(_evaluate_call_argument(args_text.strip()))
        elif operation_name == "pop" and args_text is None:
            return vec.pop() if vec.mode == "stack" else vec.dequeue()
        elif operation_name == "push_front" and args_text is not None:
            vec.push_front(_evaluate_call_argument(args_text.strip()))
        elif operation_name == "pop_back" and args_text is None:
            return vec.pop_back()
        elif operation_name == "front" and args_text is None:
            return vec.front()
        elif operation_name == "back" and args_text is None:
            return vec.back()
        elif operation_name == "sort" and args_text is None:
            try:
                vec.elements.sort()
                return vec
            except TypeError: qprint("Type Error: vector elements cannot be sorted together.")
        else:
            qprint(f"Usage Error: invalid vector operation '{operation_name}' on '{name}'.")
        return

    parts = line.split(" ", 1)
    cmd = parts[0].strip()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "version":
        return QUARK_VERSION

    elif cmd == "del":
        name = arg.strip()
        if not re.fullmatch(r"[A-Za-z_]\w*", name):
            qprint("Usage: del <variable>")
        elif name not in variables:
            qprint(f"Name Error: variable '{name}' is not defined.")
        elif name in STATIC_VARIABLES:
            qprint(f"Static Error: '{name}' is static and cannot be deleted; use bypass::static({name}) first.")
        else:
            variables.pop(name, None)
            VARIABLE_DERIVED_TYPES.pop(name, None)
            DECLARED_TYPES.pop(name, None)

    elif cmd in {"static", "freeze"}:
        name = arg.strip()
        if not re.fullmatch(r"[A-Za-z_]\w*", name):
            qprint("Usage: static <variable>")
        elif name not in variables:
            qprint(f"Name Error: variable '{name}' must exist before it can be made static.")
        else:
            STATIC_VARIABLES.add(name)
            qprint(f"'{name}' is now frozen (constant).")
    elif cmd == "math":
        try:
            return evaluate_expression(arg)
        except Exception as exc:
            qprint(f"Math Error: {exc} //Found By Quark Diagnostic!")

    elif cmd in ("stop", "exit", "kill"):
        qprint("Shell stopped. Thank you for using Quark!")
        raise SystemExit

    elif cmd == "let" and arg.lower().startswith("type "):
        declaration = arg[5:].strip()
        if "=" not in declaration:
            qprint("Usage: let type variable = datatype")
            return
        var_name, declared_type = map(str.strip, declaration.split("=", 1))
        if not re.fullmatch(r"[A-Za-z_]\w*", var_name):
            qprint("Type Error: invalid variable name.")
        elif declared_type not in DERIVED_TYPES and declared_type not in {"int", "integer", "float", "number", "string", "bool", "boolean", "vector", "none"}:
            qprint(f"Type Error: unknown datatype '{declared_type}'.")
        else:
            DECLARED_TYPES[var_name] = declared_type
            if declared_type in DERIVED_TYPES:
                VARIABLE_DERIVED_TYPES[var_name] = declared_type
            elif var_name in variables:
                aliases = {"int": "integer", "boolean": "boolean", "bool": "boolean", "integer": "integer"}
                expected = aliases.get(declared_type, declared_type)
                actual = value_type(variables[var_name])
                if (not actual.startswith("vector") if declared_type == "vector" else expected != actual):
                    qprint(f"Type Error: '{var_name}' currently contains {actual}, not {declared_type}.")
                    DECLARED_TYPES.pop(var_name, None)
                    VARIABLE_DERIVED_TYPES.pop(var_name, None)
                else:
                    VARIABLE_DERIVED_TYPES.pop(var_name, None)
    elif cmd == "let":
        if "=" not in arg:
            qprint("Usage: let variable = value")
            return
        name_part, value_part = map(str.strip, arg.split("=", 1))
        if re.fullmatch(r"[A-Za-z_]\w*\s*\[[^\]]+\]", value_part):
            qprint("Syntax Error: Quark indexing uses parentheses, not square brackets; write name(index).")
            return
        # Dynamic allocation: the evaluated name becomes the actual variable key.
        # Example: let variable(_name) = _val
        dynamic_name = re.fullmatch(r"variable\((.*?)\)", name_part)
        if dynamic_name:
            try:
                resolved_name = _evaluate_quark_value(dynamic_name.group(1).strip())
                resolved_name = str(resolved_name)
                if not re.fullmatch(r"[A-Za-z_]\w*", resolved_name):
                    raise ValueError("dynamic variable names must be valid identifiers")
                if resolved_name in STATIC_VARIABLES:
                    qprint(f"Static Error: '{resolved_name}' is frozen; dynamic allocation cannot overwrite it.")
                    return
                dynamic_value = _evaluate_quark_value(value_part)
                _assign_quark_value(resolved_name, dynamic_value)
            except Exception as exc:
                qprint(f"Allocation Error: {exc} //Found By Quark Diagnostic!")
            return

        object_field = re.fullmatch(r"([A-Za-z_]\w*)\.([A-Za-z_]\w*)", name_part)
        if object_field:
            obj_name, field_name = object_field.groups()
            obj = variables.get(obj_name)
            if isinstance(obj, QuarkObject):
                if obj_name in STATIC_VARIABLES:
                    qprint(f"Static Error: '{obj_name}' is frozen.")
                else:
                    try: setattr(obj, field_name, _evaluate_quark_value(value_part))
                    except Exception as exc: qprint(f"Class Assignment Error: {exc}")
                return

        nested_match = re.fullmatch(r"([A-Za-z_]\w*)((?:\([^()]*\))+)", name_part)
        if nested_match:
            root, chain = nested_match.groups()
            if root in STATIC_VARIABLES:
                qprint(f"Static Error: '{root}' is frozen; use bypass::static({root}) to unfreeze it.")
                return
            target = variables.get(root)
            indexes = re.findall(r"\(([^()]*)\)", chain)
            try:
                parsed_indexes = [_evaluate_call_argument(x) for x in indexes]
                for idx in parsed_indexes[:-1]:
                    target = target[int(idx)] if isinstance(target, QuarkVector) else target.get_index(idx) if isinstance(target, QuarkHashMap) else target[int(idx)]
                value = _evaluate_quark_value(value_part)
                final_idx = parsed_indexes[-1]
                if isinstance(target, QuarkVector): target[int(final_idx)] = value
                elif isinstance(target, QuarkHashMap): target.set_index(final_idx, value)
                else: target[int(final_idx)] = value
            except Exception as exc:
                qprint(f"Index Error: {exc} //Found By Quark Diagnostic!")
            return

        vec_match = re.fullmatch(r"([A-Za-z_]\w*)\s*\(\s*(.*?)\s*\)", name_part)

        if vec_match:
            v_name, idx_expr = vec_match.groups()
            if v_name in STATIC_VARIABLES:
                qprint(f"Static Error: '{v_name}' is frozen; use bypass::static({v_name}) to unfreeze it.")
                return
            if v_name not in variables or not isinstance(variables[v_name], (QuarkVector, QuarkHashMap)):
                qprint(f"Error: '{v_name}' is not an indexable vector or hashmap //Found By Quark Diagnostic!")
                return
            try:
                idx = _evaluate_call_argument(idx_expr)
                value = _evaluate_quark_value(value_part)
                if isinstance(variables[v_name], QuarkVector): variables[v_name][int(idx)] = value
                else: variables[v_name].set_index(idx, value)
            except Exception as exc:
                qprint(f"Index Error: {exc} //Found By Quark Diagnostic!")
            return

        if not re.fullmatch(r"[A-Za-z_]\w*", name_part):
            qprint(f"Invalid variable name: {name_part}")
            return
        if name_part in STATIC_VARIABLES:
            qprint(f"Static Error: '{name_part}' is frozen; use bypass::static({name_part}) to unfreeze it.")
            return
        if name_part in IMPORTED_VARIABLES and not GLOBAL_UNIFIED:
            qprint(f"Module Warning: '{name_part}' is an imported module value and is read-only; copy it to another variable before changing it.")
            return

        if (value_part.startswith(("call ", "math ", "random ", "python ", "native."))
                or re.fullmatch(r"[A-Za-z_]\w*\.(?:push|pop|peek|size|min|max|sort|push_front|pop_back|front|back)(?:\(.*\))?", value_part, re.I)
                or re.fullmatch(r"[A-Za-z_]\w*\.(?:insert|push|remove|sort|find|count)\(.*\)", value_part, re.I)
                or re.fullmatch(r"[A-Za-z_]\w*\.[A-Za-z_]\w*\(.*\)", value_part)
                or value_part in variables or value_part in {"time"} or value_part.startswith(("type ", "read ", "to_string(", "to_int("))
                or re.fullmatch(r"(?:[A-Za-z_]\w*::)?[A-Za-z_]\w*(?:\(.*\))?", value_part) and (value_part.split("(",1)[0] in CLASS_DEFINITIONS or value_part.split("::")[-1].split("(",1)[0] in CLASS_DEFINITIONS)):
            try:
                evaluated = _evaluate_quark_value(value_part)
                returned_type = LAST_CALL_DERIVED_TYPE if value_part.startswith("call ") else None
                _assign_quark_value(name_part, evaluated, returned_type)
            except Exception as exc:
                qprint(f"Value Error: {exc} //Found By Quark Diagnostic!")
        elif value_part.startswith("math "):
            try:
                _assign_quark_value(name_part, evaluate_expression(value_part[5:]))
            except Exception as exc:
                qprint(f"Math Error: {exc} //Found By Quark Diagnostic!")
        elif value_part.startswith("random "):
            try:
                if RANDOM_OVERRIDE is not None:
                    _assign_quark_value(name_part, RANDOM_OVERRIDE)
                else:
                    random_target = value_part[7:].strip()
                    if random_target in variables and isinstance(variables[random_target], QuarkVector):
                        vector = variables[random_target]
                        if not vector.elements:
                            raise ValueError(f"cannot choose a random element from empty vector '{random_target}'")
                        _assign_quark_value(name_part, random.choice(vector.elements))
                    else:
                        low, high = parse_random_args(random_target)
                        _assign_quark_value(name_part, random.randint(low, high))
            except Exception as exc:
                qprint(f"Random Error: {exc}. Expected 'random <min> <max>' or 'random <vector>'. //Found By Quark Diagnostic!")
        else:
            if re.fullmatch(r"[A-Za-z_]\w*", value_part) and value_part not in variables and value_part.lower() not in {"true", "false", "none"}:
                qprint(f"Name Error: variable '{value_part}' is not defined. Quote literal text, for example \"{value_part}\".")
                return
            _assign_quark_value(name_part, parse_literal(safe_substitute(value_part)))

    elif cmd == "print":
        if not arg:
            qprint()
        else:
            values = [parse_print_item(item) for item in split_print_items(arg)]
            values = [value for value in values if value is not _SHELL_EXECUTED]
            if values:
                qprint(*values)

    elif cmd == "type":
        target = arg.strip()
        if target not in variables:
            qprint(f"Error: Variable '{target}' not found //Found By Quark Diagnostic!")
        else:
            resolved_type = (f"<class> {variables[target].__dict__.get('_quark_class_name', 'Unknown').split('::')[-1]}" if isinstance(variables[target], QuarkObject) else quark_variable_type(target))
            qprint(resolved_type)
            return resolved_type

    elif cmd == "vector_push":
        v_parts = arg.split(" ", 1)
        if len(v_parts) != 2:
            qprint("Usage: vector_push <vector> <value>")
            return
        v_name, v_val = v_parts[0].strip(), v_parts[1].strip()
        if v_name in STATIC_VARIABLES:
            qprint(f"Static Error: vector '{v_name}' is frozen; use bypass::static({v_name}) to unfreeze it.")
        elif v_name in variables and isinstance(variables[v_name], QuarkVector):
            variables[v_name].push(parse_literal(safe_substitute(v_val)))
        else:
            qprint(f"Error: '{v_name}' is not a valid vector //Found By Quark Diagnostic!")

    elif cmd == "vector_pop":
        if " -> " not in arg:
            qprint("Usage: vector_pop <vector> -> <variable>")
            return
        v_name, dest_var = map(str.strip, arg.split(" -> ", 1))
        if v_name in STATIC_VARIABLES:
            qprint(f"Static Error: vector '{v_name}' is frozen; use bypass::static({v_name}) to unfreeze it.")
        elif v_name in variables and isinstance(variables[v_name], QuarkVector):
            vec = variables[v_name]
            if dest_var in STATIC_VARIABLES:
                qprint(f"Static Error: '{dest_var}' is frozen; use bypass::static({dest_var}) to unfreeze it.")
            else:
                variables[dest_var] = vec.pop() if vec.mode == "stack" else vec.dequeue()
        else:
            qprint(f"Error: '{v_name}' is not a valid vector //Found By Quark Diagnostic!")

    elif cmd == "repeat":
        if not arg:
            qprint("Usage: repeat <count> <command>")
            return
        first_token, _, remaining_cmd = arg.partition(" ")
        try:
            count = int(safe_substitute(first_token))
            command_to_run = remaining_cmd
        except ValueError:
            count = 1
            command_to_run = arg
        if count < 0:
            qprint("Error: repeat count cannot be negative.")
            return
        if command_to_run:
            global LOOP_CONTEXT_DEPTH
            LOOP_CONTEXT_DEPTH += 1
            try:
                for _ in range(count):
                    repeat_result = run_code([command_to_run], _return_state=ACTIVE_RETURN_STATE)
                    if isinstance(repeat_result, _FunctionReturnSignal):
                        return repeat_result
                    if isinstance(repeat_result, _LoopControlSignal) and repeat_result.kind == "break":
                        break
                    # continue simply advances to the next repeat iteration.
            finally:
                LOOP_CONTEXT_DEPTH = max(0, LOOP_CONTEXT_DEPTH - 1)

    elif cmd == "random":
        if RANDOM_OVERRIDE is not None:
            return RANDOM_OVERRIDE
        elif arg in variables and isinstance(variables[arg], QuarkVector):
            vec = variables[arg]
            if not vec.elements:
                return None
            return random.choice(vec.elements)
        else:
            try:
                low, high = parse_random_args(arg)
                return random.randint(low, high)
            except Exception:
                qprint("Usage: random <min> <max> or random <vector> //Found By Quark Diagnostic!")

    elif cmd == "help":
        help_command()

    elif cmd == "syntax":
        syntax_command()

    elif cmd == "clear":
        result = os.system("cls" if os.name == "nt" else "clear")
        if result != 0:
            qprint("\n" * 100)

    elif cmd == "time":
        return time.strftime("%H:%M:%S")

    elif cmd == "wait":
        target = safe_substitute(arg.strip())
        filepath = parse_literal(target)

        # Numeric waits do not depend on audio support.
        try:
            seconds = float(target)
            if seconds < 0:
                raise ValueError
            time.sleep(seconds)
            return
        except ValueError:
            pass

        if not os.path.isfile(str(filepath)):
            qprint("Usage: wait <non-negative seconds> or wait <audio_file>")
            return
        if not HAS_PYGAME:
            qprint("Audio Error: pygame is required to wait for an audio file's duration.")
            return
        try:
            sound_obj = pygame.mixer.Sound(str(filepath))
            time.sleep(sound_obj.get_length())
        except Exception as exc:
            qprint(f"Audio Error: {exc} //Found By Quark Diagnostic!")

    elif cmd == "play":
        if not HAS_PYGAME:
            qprint("Audio Error: pygame is not installed or available //Found By Quark Diagnostic!")
            return
        target = safe_substitute(arg.strip())
        filepath = parse_literal(target)
        if not os.path.isfile(filepath):
            qprint(f"Audio Error: File '{filepath}' not found //Found By Quark Diagnostic!")
            return
        try:
            pygame.mixer.music.load(filepath)
            pygame.mixer.music.play()
        except Exception as exc:
            qprint(f"Audio Error: {exc} //Found By Quark Diagnostic!")

    elif cmd in ("run", "game"):
        target = safe_substitute(arg.strip())
        local_only = False
        if target.lower().startswith("local "):
            local_only = True
            target = target[6:].strip()
        script_name = target[:-3] if target.endswith(".qk") else target
        if not re.fullmatch(r"[A-Za-z_]\w*", script_name):
            qprint("Usage: run <script_name>, run local <script_name>, or run <file.qk>")
            return
        if script_name in SCRIPT_STORE:
            lines = SCRIPT_STORE[script_name]
            if not local_only:
                filename = script_name + ".qk"
                try:
                    with open(filename, "w", encoding="utf-8") as file:
                        file.write("\n".join(lines) + ("\n" if lines else ""))
                except OSError as exc:
                    qprint(f"File Error: could not save '{filename}': {exc}")
                    return
            run_code(lines, source_file=f"<script {script_name}>")
            return
        if local_only:
            qprint(f"Name Error: in-memory script '{script_name}' was not found. Define it with 'script {script_name}' first.")
            return
        filename = target
        if cmd == "game" and not target.endswith(".qk"):
            filename = target + ".qk"
        elif not os.path.splitext(filename)[1]:
            filename += ".qk"
        try:
            with open(filename, "r", encoding="utf-8") as file:
                lines = file.readlines()
            if not lines:
                qprint(f"Warning: '{filename}' is empty!")
            else:
                run_code(lines, source_file=filename)
        except FileNotFoundError:
            qprint(f"File Error: '{filename}' does not exist //Found By Quark Diagnostic!")
        except OSError as exc:
            qprint(f"File Error: {exc}")

    elif cmd == "read":
        target = safe_substitute(arg.strip())
        try:
            with open(target, "r", encoding="utf-8") as file:
                return file.read().strip()
        except FileNotFoundError:
            qprint(f"Error: '{target}' does not exist //Found By Quark Diagnostic!")
        except OSError as exc:
            qprint(f"Read Error: {exc}")

    elif cmd in ("write", "append"):
        mode = "w" if cmd == "write" else "a"
        filename, _, content = arg.partition(" ")
        filename = safe_substitute(filename.strip())
        content = content.strip()

        if content == "time":
            text_to_save = time.strftime("%H:%M:%S")
        elif content.startswith("math "):
            try:
                text_to_save = str(evaluate_expression(content[5:]))
            except Exception:
                text_to_save = "Error"
        else:
            text_to_save = content
            if text_to_save.startswith('"') and text_to_save.endswith('"'):
                text_to_save = parse_print_item(text_to_save)
            else:
                text_to_save = safe_substitute(text_to_save)

        try:
            with open(filename, mode, encoding="utf-8") as file:
                file.write(text_to_save + "\n")
        except OSError as exc:
            qprint(f"{cmd.capitalize()} Error: {exc} //Found By Quark Diagnostic!")

    elif cmd == "list":
        qprint("--- VARIABLES ---")
        for key, value in variables.items():
            qprint(f"{key} = {value}")
        qprint("--- FUNCTIONS ---")
        for name in functions:
            qprint(f"fn {name}")

    elif cmd == "input":
        return _execute_input_with_options(line, {"timeout": None, "audio": None, "highlight": INPUT_HIGHLIGHT_DEFAULT})

    elif cmd == "if":
        condition, separator, command = arg.partition(" then ")
        if not separator:
            qprint("Usage: if <condition> then <command>")
            return
        if eval_condition(condition):
            # Preserve the current module namespace for one-line commands.
            # Without this, a recursive call inside an imported module's
            # single-line if loses its module context and appears undefined.
            nested_result = run_code([command], module_name=CURRENT_MODULE, _return_state=ACTIVE_RETURN_STATE)
            if isinstance(nested_result, (_FunctionReturnSignal, _LoopControlSignal)):
                return nested_result

    elif cmd == "import":
        # Command arguments may be passed through keyword-override parameters
        # (for example, `fn _import(module)` followed by `import module`).
        # Resolve a bare variable name before searching for the module file.
        raw_module_name = arg.strip()
        try:
            resolved_module_name = parse_literal(safe_substitute(raw_module_name))
            mod_name = str(resolved_module_name)
        except Exception:
            mod_name = raw_module_name
        # `import T::cpp module` is the explicit source-language bridge form.
        translated_import = re.fullmatch(r"T::(cpp|c|java|python|js|javascript|rust)\s+([A-Za-z_]\w*)", mod_name, re.I)
        if translated_import:
            bridge_language, bridge_name = translated_import.groups()
            bridge_import = f"{bridge_language}::{bridge_name}"
            # Continue through the same bridge loader below.
            mod_name = bridge_import
        selective = re.fullmatch(r"([A-Za-z_]\w*(?:\.[A-Za-z0-9_]\w*)*)::([A-Za-z_]\w*|\*)", mod_name)
        if selective and selective.group(1).lower() not in {"cpp", "c", "java", "python", "js", "javascript", "rust"} and selective.group(2) != "*":
            module_name_for_import, function_name_for_import = selective.groups()
            if module_name_for_import not in MODULE_VARIABLES and not any(k.startswith(module_name_for_import + "::") for k in functions):
                _execute_impl("import " + module_name_for_import)
            target = f"{module_name_for_import}::{function_name_for_import}"
            if target not in functions:
                qprint(f"Import Error: function '{function_name_for_import}' was not found in module '{module_name_for_import}'.")
            elif function_visibility.get(target) != "public":
                qprint(f"Import Error: function '{function_name_for_import}' is private in module '{module_name_for_import}'.")
            else:
                IMPORTED_FUNCTION_ALIASES[function_name_for_import] = target
            return
        if selective and selective.group(1).lower() not in {"cpp", "c", "java", "python", "js", "javascript", "rust"} and selective.group(2) == "*":
            module_name_for_import = selective.group(1)
            if module_name_for_import not in MODULE_VARIABLES and not any(k.startswith(module_name_for_import + "::") for k in functions):
                _execute_impl("import " + module_name_for_import)
            for full_name, visibility in list(function_visibility.items()):
                if full_name.startswith(module_name_for_import + "::") and visibility == "public":
                    IMPORTED_FUNCTION_ALIASES[full_name.split("::", 1)[1]] = full_name
            return
        bridge_match = re.fullmatch(r"(cpp|c|java|python|js|javascript|rust)::([A-Za-z_]\w*)", mod_name, re.I)
        if "::" in mod_name and not bridge_match:
            language = mod_name.split("::", 1)[0]
            qprint(f"Import Error: no translator is registered for language suffix '{language}'. Available bridges: c, cpp, java, python, js, rust.")
            return
        if bridge_match:
            bridge_language, bridge_name = bridge_match.groups()
            extension = {'cpp':'.cpp', 'c':'.c', 'java':'.java', 'python':'.py', 'js':'.js', 'javascript':'.js', 'rust':'.rs'}[bridge_language.lower()]
            bridge_file = bridge_name + extension
            if not os.path.isfile(bridge_file):
                qprint(f"Import Error: {bridge_language.upper()} source '{bridge_file}' was not found.")
                return
            try:
                with open(bridge_file, "r", encoding="utf-8") as source_file_obj:
                    translated = _ios_translate(source_file_obj.read(), bridge_language, bridge_file)
                translated = re.sub(r"(?m)^fn (?!end\b)", "public fn ", translated)
                caller_vars = variables
                module_scope = {}
                try:
                    variables = module_scope
                    run_code(translated.splitlines(), module_name=bridge_name, source_file=bridge_file)
                    MODULE_VARIABLES[bridge_name] = dict(variables)
                    for imported_name, imported_value in MODULE_VARIABLES[bridge_name].items():
                        if imported_name not in caller_vars:
                            caller_vars[imported_name] = copy.deepcopy(imported_value)
                            IMPORTED_VARIABLES.add(imported_name)
                finally:
                    variables = caller_vars
            except Exception as exc:
                qprint(f"Import Error: {bridge_language.upper()} translation failed: {type(exc).__name__}: {exc}")
            return
        loaded = False
        module_names = (mod_name, mod_name + ".qm", mod_name + ".qk")
        search_dirs = [os.getcwd(), os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "stdlib")]
        candidates = []
        for module_name_candidate in module_names:
            if os.path.isabs(module_name_candidate):
                candidates.append(module_name_candidate)
            else:
                candidates.extend(os.path.join(folder, module_name_candidate) for folder in search_dirs)
        for filename in dict.fromkeys(candidates):
            if os.path.isfile(filename):
                try:
                    with open(filename, "r", encoding="utf-8") as file:
                        caller_vars = variables
                        module_key = os.path.splitext(os.path.basename(filename))[0]
                        module_scope = {}
                        try:
                            variables = module_scope
                            run_code(file.readlines(), module_name=module_key, source_file=filename)
                            MODULE_VARIABLES[module_key] = dict(variables)
                            for imported_name, imported_value in MODULE_VARIABLES[module_key].items():
                                if imported_name not in caller_vars:
                                    caller_vars[imported_name] = copy.deepcopy(imported_value)
                                    IMPORTED_VARIABLES.add(imported_name)
                        finally:
                            variables = caller_vars
                    loaded = True
                    break
                except OSError as exc:
                    qprint(f"Import Error: {exc} //Found By Quark Diagnostic!")
                    loaded = True
                    break
        if not loaded:
            qprint(f"Module '{mod_name}' not found. //Found By Quark Diagnostic!")

    else:
        qprint(f"Unknown command: {cmd} //Found By Quark Diagnostic!")


def _warn_before_statement(line):
    """Emit conservative runtime warnings without blocking valid statements."""
    line = sanitize_line(line)
    # Datatype changes are reported by _assign_quark_value() after evaluation.
    # Predicting them here caused every assignment warning to appear twice.
    repeat_match = re.match(r"^repeat\s+(\d+)\s+", line)
    if repeat_match and int(repeat_match.group(1)) >= 10000:
        qprint("Performance Warning: large repeat count may take time.")
    push_match = re.match(r"^vector_push\s+(\w+)\s+(.+)$", line)
    if push_match:
        name, value_expr = push_match.groups()
        if name in variables and isinstance(variables[name], QuarkVector) and variables[name].elements:
            try:
                new_value = parse_literal(safe_substitute(value_expr))
                old_types = {value_type(v) for v in variables[name].elements}
                if value_type(new_value) not in old_types:
                    qprint(f"Vector Warning: '{name}' will contain mixed data types.")
            except Exception:
                pass
    if re.match(r"^vector_pop\s+\w+\s*->", line):
        name = line.split()[1] if len(line.split()) > 1 else ""
        if name in variables and isinstance(variables[name], QuarkVector) and variables[name].mode == "queue":
            qprint("Performance Warning: queue removal may be slow for large vectors.")


def _handle_global_bypass(line):
    """Handle persistent diagnostic filters and optional quiet announcements."""
    global GLOBAL_BYPASS
    match = re.fullmatch(
        r"bypass::(error|warning)(?:\(([^)]*)\))?(?:\s+(on|off|reset))?",
        line.strip(), re.I
    )
    if not match:
        return False
    mode, options_text, action = match.groups()
    mode = mode.lower()
    options = [item.strip().lower() for item in split_print_items(options_text or "") if item.strip()]
    category = next((item for item in options if not item.startswith("message=")), None)
    message_setting = next((item.split("=", 1)[1] for item in options if item.startswith("message=") and "=" in item), "show")
    if message_setting not in ("none", "show"):
        qprint("Bypass Error: message must be 'none' or 'show'.")
        return True
    action = (action or "on").lower()
    valid_categories = ERROR_CATEGORIES if mode == "error" else WARNING_CATEGORIES
    if category and category not in valid_categories:
        qprint(f"Bypass Error: unknown {mode} category '{category}'. Use help for valid categories.")
        return True
    key = f"{mode}:*" if category is None else f"{mode}:{category}"
    if action in ("off", "reset"):
        if category is None:
            GLOBAL_BYPASS = {item for item in GLOBAL_BYPASS if not item.startswith(mode + ":")}
        else:
            GLOBAL_BYPASS.discard(key)
    else:
        GLOBAL_BYPASS.add(key)
    if message_setting != "none":
        if action in ("off", "reset"):
            qprint(f"Global {mode} bypass disabled" + (f" for '{category}'" if category else "") + ".")
        else:
            qprint(f"Global {mode} bypass enabled" + (f" for '{category}'" if category else "") + ".")
    return True


def _handle_underscorefn_bypass(line):
    """Temporarily restore original keywords by bypassing underscore overrides.

    Supports `bypass::underscorefn`, `bypass::underscorefn(print)`, and
    optional `message=none|show` announcement control for quiet module setup.
    """
    global UNDERSCORE_FN_BYPASS_ALL
    match = re.fullmatch(
        r"bypass::underscorefn(?:\((.*?)\))?(?:\s+(on|off|reset))?",
        line.strip(), re.I
    )
    if not match:
        return False
    options_text, action = match.groups()
    action = (action or "on").lower()
    keyword = None
    message_setting = "show"
    if options_text is not None:
        options = [item.strip().lower() for item in options_text.split(",") if item.strip()]
        for option in options:
            if option.startswith("message="):
                message_setting = option.split("=", 1)[1].strip()
            elif keyword is None and re.fullmatch(r"[a-z_]\w*", option):
                keyword = option
            else:
                qprint(f"Bypass Error: invalid underscorefn option '{option}'.")
                return True
    if message_setting not in ("none", "show"):
        qprint("Bypass Error: message must be 'none' or 'show'.")
        return True

    def announce(message):
        if message_setting == "show":
            qprint(message)

    if keyword is None:
        if action in ("off", "reset"):
            UNDERSCORE_FN_BYPASS_ALL = False
            UNDERSCORE_FN_BYPASS.clear()
            announce("Underscore function bypass disabled; keyword overrides restored.")
        else:
            UNDERSCORE_FN_BYPASS_ALL = True
            announce("All underscore keyword functions bypassed; original keywords restored.")
        return True

    if action in ("off", "reset"):
        UNDERSCORE_FN_BYPASS.discard(keyword)
        announce(f"Underscore function bypass disabled for '{keyword}'; override restored.")
    else:
        UNDERSCORE_FN_BYPASS.add(keyword)
        announce(f"Underscore function bypass enabled for '{keyword}'; original keyword restored.")
    return True


# Keyword bypasses are persistent until explicitly disabled. The registry is
# intentionally derived from Quark's command vocabulary and can be extended as
# new commands are added in later releases.
KEYWORD_BYPASS = set()
QUARK_KEYWORDS = {
    "help", "syntax", "print", "math", "let", "static", "script", "repeat",
    "if", "then", "game", "go", "loop", "fn", "class", "call", "public", "private", "input",
    "type", "vector_push", "vector_pop", "list", "time", "wait", "bypass", "break", "continue",
    "random", "read", "run", "local", "write", "append", "clear", "import",
    "stop", "exit", "kill", "play", "error", "warning", "shell", "return",
    "vector", "python", "true", "false", "none", "native", "test", "translate"
}


def _handle_keyword_bypass(line):
    """Handle `bypass::keyword` globally or for one following statement.

    Options: action=on|off, message=show|none, scope=global|line.
    A bare `bypass::input` enables the keyword globally; `... off` disables it.
    `bypass::input(scope=line) input ...` bypasses only that statement.
    """
    global KEYWORD_BYPASS
    match = re.match(r"^bypass::([A-Za-z_]\w*)(?:\((.*?)\))?(?:\s+(on|off|reset))?(?:\s+(.+))?$", line, re.I)
    if not match:
        return None
    keyword, options_text, action_word, statement = match.groups()
    keyword = keyword.lower()
    if keyword not in QUARK_KEYWORDS or keyword in {"error", "warning", "underscorefn", "random", "local", "static"}:
        return None
    # Preserve the established timed/audio input bypass form, e.g.
    # bypass::input(wait 3) input prompt -> name
    if keyword == "input" and options_text and "=" not in options_text and re.search(r"\b(?:wait|play)\b", options_text, re.I):
        return None
    opts = {}
    for item in split_print_items(options_text or ""):
        if "=" in item:
            k, v = item.split("=", 1); opts[k.strip().lower()] = v.strip().lower()
        elif item.strip():
            # Positional functionality change: on/off
            opts.setdefault("action", item.strip().lower())
    action = (action_word or opts.get("action", "on")).lower()
    message = opts.get("message", "show")
    scope = opts.get("scope", "line" if statement else "global")
    if action not in ("on", "off", "reset") or message not in ("show", "none") or scope not in ("global", "line"):
        qprint("Bypass Error: use action=on|off, message=show|none, scope=global|line.")
        return ""
    if scope == "line":
        if not statement:
            qprint("Bypass Error: scope=line requires one Quark statement after the bypass.")
            return ""
        if action == "off":
            execute(statement.strip())
            return ""
        KEYWORD_BYPASS.add(keyword)
        try:
            execute(statement.strip())
        finally:
            KEYWORD_BYPASS.discard(keyword)
        return ""
    if action in ("off", "reset"):
        KEYWORD_BYPASS.discard(keyword)
    else:
        KEYWORD_BYPASS.add(keyword)
    if message == "show":
        qprint(f"Keyword bypass {'disabled' if action in ('off', 'reset') else 'enabled'} for '{keyword}'.")
    return ""


def execute(line):
    """Execute one statement with optional global/per-line bypass and rollback."""
    global ACTIVE_BYPASS, ERROR_COUNT, WARNING_COUNT, LAST_STATEMENT_RESULT, ACTIVE_READ_INPUT_MODE
    line = sanitize_line(line)
    if line.lower().startswith("test ") and "test" not in KEYWORD_BYPASS:
        # Like `import`, `test` accepts a module/file name through a variable,
        # which is useful inside keyword overrides such as `fn _import(module)`.
        raw_target = line[5:].strip()
        try:
            resolved_target = parse_literal(safe_substitute(raw_target))
            target = str(resolved_target)
        except Exception:
            target = raw_target
        _test_target(target)
        return
    if line.lower().startswith("translate") and "translate" not in KEYWORD_BYPASS:
        _translate_command(line)
        return
    type_bypass = re.fullmatch(r"bypass::type\((.*)\)", line, re.I)
    if type_bypass:
        items = split_print_items(type_bypass.group(1))
        if not items or len(items) > 2:
            qprint('Type Error: use bypass::type(newdatatype, message=none)')
            return
        datatype = items[0].strip()
        message = None
        if not re.fullmatch(r"[A-Za-z_]\w*", datatype):
            qprint("Type Error: datatype must be one valid identifier.")
            return
        if len(items) == 2:
            option = items[1].strip()
            option_match = re.fullmatch(r"message\s*=\s*(none|(['\"]).*\2)", option, re.I)
            if not option_match:
                qprint('Type Error: optional second argument must be message=none or message="text".')
                return
            raw_message = option_match.group(1)
            if raw_message.lower() != "none":
                message = parse_literal(raw_message)
                if not isinstance(message, str):
                    qprint("Type Error: message must be none or a string.")
                    return
        if datatype in DERIVED_TYPES:
            qprint(f"Type Error: derived datatype '{datatype}' is already registered.")
            return
        DERIVED_TYPES.add(datatype)
        if message is not None:
            qprint(message)
        return
    input_highlight_match = re.fullmatch(r"bypass::input\((.*?)\)(?:\s+(on|off|reset))?", line, re.I)
    if input_highlight_match:
        global INPUT_HIGHLIGHT_DEFAULT
        option_text, action = input_highlight_match.groups()
        options = [item.strip().lower() for item in split_print_items(option_text) if item.strip()]
        if options != ["highlight"]:
            qprint("Bypass Error: use bypass::input(highlight) [on|off].")
            return
        INPUT_HIGHLIGHT_DEFAULT = (action or "on").lower() == "on"
        return

    # `bypass::input(options) <input statement>` is handled by _parse_bypass;
    # keep it away from the generic keyword-bypass parser, where `highlight`
    # would otherwise be mistaken for an on/off action.
    is_input_options_statement = bool(re.match(r"^bypass::input\(.*?\)\s+.+$", line, re.I))
    keyword_bypass_result = None if is_input_options_statement else _handle_keyword_bypass(line)
    if keyword_bypass_result is not None:
        if keyword_bypass_result:
            execute(keyword_bypass_result)
        return
    if line.startswith("__QUARK_KEYWORD_LINE_BYPASS__:"):
        # Internal marker is consumed by the caller's split-line handler.
        return
    if _handle_underscorefn_bypass(line):
        return
    random_bypass = re.match(r"^bypass::random\((.*?)\)\s+(.+)$", line, re.I)
    if random_bypass:
        global RANDOM_OVERRIDE
        forced_value, statement = random_bypass.groups()
        try:
            forced_value = _evaluate_call_argument(forced_value.strip())
            if not isinstance(forced_value, (int, float)) or isinstance(forced_value, bool):
                raise ValueError("bypass::random requires a numeric value")
        except Exception as exc:
            qprint(f"Bypass Error: {exc}")
            return
        previous_random_override = RANDOM_OVERRIDE
        RANDOM_OVERRIDE = forced_value
        try:
            execute(statement.strip())
        finally:
            RANDOM_OVERRIDE = previous_random_override
        return
    if re.match(r"^bypass::local\s+run\s+local\s+", line, re.I):
        forced = re.sub(r"^bypass::local\s+", "", line, count=1, flags=re.I)
        target = forced[len("run local "):].strip()
        script_name = target[:-3] if target.endswith(".qk") else target
        if script_name in SCRIPT_STORE:
            filename = script_name + ".qk"
            try:
                with open(filename, "w", encoding="utf-8") as file:
                    file.write("\n".join(SCRIPT_STORE[script_name]) + ("\n" if SCRIPT_STORE[script_name] else ""))
                run_code(SCRIPT_STORE[script_name], source_file=f"<script {script_name}>")
            except OSError as exc:
                qprint(f"File Error: could not save '{filename}': {exc}")
        else:
            qprint(f"Name Error: in-memory script '{script_name}' was not found.")
        return
    if _handle_global_bypass(line):
        return
    line_keyword_bypass = None
    if line.startswith("__QUARK_KEYWORD_LINE_BYPASS__:"):
        marker, _, remainder = line.partition("\n")
        line_keyword_bypass = marker.split(":", 1)[1].strip().lower()
        line = remainder.strip()
    policy, statement, input_options = _parse_bypass(line)
    if policy is None:
        policy, statement, input_options = set(), line, None
    if line_keyword_bypass:
        first = re.match(r"([A-Za-z_]\w*)", statement)
        if first and first.group(1).lower() == line_keyword_bypass:
            return
    if not statement:
        return
    old_policy = ACTIVE_BYPASS
    old_read_mode = ACTIVE_READ_INPUT_MODE
    if input_options is not None:
        ACTIVE_READ_INPUT_MODE = input_options.get("read_mode", "word")
    before_errors = ERROR_COUNT
    before_warnings = WARNING_COUNT
    snapshot = None
    capture = None
    result = None
    try:
        ACTIVE_BYPASS = set(GLOBAL_BYPASS) | set(policy)
        first_keyword = re.match(r"([A-Za-z_]\w*)", statement)
        if first_keyword and first_keyword.group(1).lower() in KEYWORD_BYPASS:
            return
        if any(p.startswith("error:") for p in policy):
            snapshot = (copy.deepcopy(variables), copy.deepcopy(functions), copy.deepcopy(function_visibility), copy.deepcopy(function_parameters), copy.deepcopy(STATIC_VARIABLES))
            capture = io.StringIO()
            with contextlib.redirect_stdout(capture):
                _warn_before_statement(statement)
                try:
                    if input_options is not None and statement.lower().startswith("input"):
                        result = _execute_input_with_options(statement, input_options)
                    else:
                        result = _execute_impl(statement)
                except Exception as exc:
                    if isinstance(exc, IndexError):
                        qprint(f"Vector Index Error: {exc} //Found By Quark Diagnostic!")
                    elif isinstance(exc, TypeError):
                        qprint(f"Type Error: {exc} //Found By Quark Diagnostic!")
                    else:
                        qprint(f"Runtime Error: {type(exc).__name__}: {exc} //Found By Quark Diagnostic!")
            if ERROR_COUNT > before_errors:
                variables.clear(); variables.update(snapshot[0])
                functions.clear(); functions.update(snapshot[1])
                function_visibility.clear(); function_visibility.update(snapshot[2])
                function_parameters.clear(); function_parameters.update(snapshot[3])
                STATIC_VARIABLES.clear(); STATIC_VARIABLES.update(snapshot[4])
                # The failed statement is intentionally skipped, including its partial output.
            else:
                builtins.print(capture.getvalue(), end="")
        else:
            _warn_before_statement(statement)
            if input_options is not None and statement.lower().startswith("input"):
                result = _execute_input_with_options(statement, input_options)
            else:
                result = _execute_impl(statement)
        LAST_STATEMENT_RESULT = result
    except Exception as exc:
        if isinstance(exc, IndexError):
            qprint(f"Vector Index Error: {exc} //Found By Quark Diagnostic!")
        elif isinstance(exc, TypeError):
            qprint(f"Type Error: {exc} //Found By Quark Diagnostic!")
        else:
            qprint(f"Runtime Error: {type(exc).__name__}: {exc} //Found By Quark Diagnostic!")
        if snapshot is not None:
            variables.clear(); variables.update(snapshot[0])
            functions.clear(); functions.update(snapshot[1])
            function_visibility.clear(); function_visibility.update(snapshot[2])
            function_parameters.clear(); function_parameters.update(snapshot[3])
            STATIC_VARIABLES.clear(); STATIC_VARIABLES.update(snapshot[4])
    finally:
        ACTIVE_BYPASS = old_policy
        ACTIVE_READ_INPUT_MODE = old_read_mode
    return result


def _execute_input_with_options(statement, options):
    """Read and assign an input value using the selected input features."""
    line = sanitize_line(statement)
    if not line.lower().startswith("input"):
        line = "input " + line
    payload = line[5:].strip()
    arrow = re.fullmatch(r"(.*?)\s*->\s*([A-Za-z_]\w*)", payload)
    if arrow:
        prompt_source, var_name = arrow.groups()
        prompt_text = parse_print_item(prompt_source.strip()) if prompt_source.strip() else ""
    else:
        var_name = payload.strip()
        prompt_text = f"Enter {var_name}: " if var_name else ""
    if var_name in variables and isinstance(variables[var_name], str):
        candidate = variables[var_name].strip()
        if re.fullmatch(r"[A-Za-z_]\w*", candidate):
            var_name = candidate
    if not re.fullmatch(r"[A-Za-z_]\w*", var_name):
        qprint("Input Error: input destination must be a valid variable name.")
        return
    if var_name in STATIC_VARIABLES:
        qprint(f"Static Error: '{var_name}' is frozen; use bypass::static({var_name}) to unfreeze it.")
        return
    raw_val = _safe_input(prompt_text, options.get("timeout"), options.get("audio"),
                          highlight=bool(options.get("highlight", INPUT_HIGHLIGHT_DEFAULT)))
    if raw_val is None:
        qprint("Input Warning: time expired; '{0}' was not changed.".format(var_name))
        return
    old_value = variables.get(var_name, None)
    read_mode = options.get("read_mode", "word")
    if read_mode == "terminal":
        new_value = QuarkVector([parse_literal(token) for token in raw_val.split()], "stack")
    elif read_mode == "string":
        new_value = QuarkVector(raw_val.split(), "stack")
    elif read_mode == "line":
        new_value = parse_literal(raw_val)
    else:
        first = raw_val.split()
        new_value = parse_literal(first[0]) if first else ""
    if var_name in variables and value_type(old_value) != value_type(new_value):
        qprint(f"Datatype Warning: input changes '{var_name}' from {value_type(old_value)} to {value_type(new_value)}.")
    variables[var_name] = new_value


def help_command():
    qprint("""QUARK — COMMAND REFERENCE

SHELL
help                         Command list.
syntax                       Language guide: operators, names, scopes, semantics.
shell <command text>         Execute a command supplied directly as text.
shell <string variable>      Execute the command text stored in a string variable.
script <name> ... script end Store a multi-line script in memory.
run <name>                   Save a stored script as <name>.qk and run it.
run local <name>             Run a stored script without saving it.
test <file.qk>               Validate and smoke-test a source file.
test local <name>            Test an in-memory script or loaded private function.
translate[code] <file>       Translate supported C/C++/Java/Python/JS/Rust into Quark.
translate[run] <file>        Translate and execute; bare translate does both.
                               Uses Include-Or-Skip: converts supported constructs and
                               supplies Quark-side container equivalents where practical.
                               Vectors, stacks, queues, deques and priority queues use Quark
                               vector operations; default max-heaps and min-heaps are preserved.
                               Negated comparisons are rewritten with inverse operators (e.g. !=),
                               never as unsupported `not` expressions. Unsupported functions
                               are skipped as complete blocks where partial conversion is unsafe.
                               Functions are emitted before main so calls can resolve.
run <file.qk>                Run a Quark source file.
list                         List variables and declared functions.
clear / time / version / stop / exit
                              Clear / show time / show Quark version / leave the shell.

VALUES AND COMMANDS
let <name> = <value>         Assign a value or string.
del <name>                   Delete an existing variable and its type metadata.
freeze <name>                Make an existing variable constant; later assignments/mutations are blocked.
static <name>                Alias for freeze. bypass::static(name) explicitly unfreezes it.
let variable(name_expr) = value  Dynamically allocate/update the variable named by name_expr.
print version                Print the current Quark version (read-only built-in).
print <items>                Print comma-separated items; `print shell x` executes x.
math <expression>             Evaluate and return a restricted expression (silent).
python <code|file|variable>    Execute Python code, a .py file, or a code string.
                              Python runs with your normal account permissions (not sandboxed).
random <min> <max>            Inclusive random integer; `random <vector>` picks an item.
input <prompt> -> <name>      Read and store a value; `input -> name` uses no prompt.
read input <file>             Read first token; bypass::input(line|string|terminal) changes mode.
to_string(value) / to_int(value) Convert values to string / integer.
repeat <count> <command>      Repeat a command.
traverse i=0, i<=10 i+=1 ... traverse end
traverse item : vector ... traverse end
bypass::type(newdatatype, message=none)  Register a session-only derived type; cleared on shell exit.
let type item = int          Declare an explicit predefined/derived type.
if <condition> then <command> Run a command when condition is true.
go loop <condition> ... loop end
                              Repeat while condition is true (game loop remains an alias).
break                         Exit the nearest loop; outside a loop, terminate the current function.
continue                      Skip to the next iteration of the nearest enclosing loop.
wait <seconds> / wait <file>  Pause / wait for audio duration.
play <audio_file>             Play audio (requires pygame audio).
read <file> / write ... / append ...  Read returns text; write/append modify files.

HASHMAPS
let m = <1:"hello", "Name":"What?", "num":1233>
m.push(key:value) / m.insert(key:value, index)
m.remove(key) / m.find(key) / m.count(value) / m.sort()
m(index) reads/writes by insertion position; m("key") uses a key.
Nested vectors and hashmaps can be indexed repeatedly: m(0)(2).

VECTORS
let stack = [1, 2, 3]         Stack-mode vector.
let queue = {1, 2, 3}          Queue-mode vector.
v.push(value)                 Append an element.
v.pop                         Remove and return stack top / queue front (silent).
v.peek                        Return stack top / queue front without removing (silent).
let last = v.pop               Store the removed value.
print v.pop                    Remove and display the removed value.
v.size / v.min / v.max        Get size / minimum / maximum.
v.sort                        Sort ascending in place.
let v(index) = value           Assign an existing element.

OBJECT-ORIENTED PROGRAMMING
class Name(optional_args) ... class end
case Name ... case end          Declare a struct-like record with default fields.
let item = Name                 Construct a record using its field defaults.
  fn _init(args) ... fn end       Constructor; writes fields through _self.field.
  public fn method(args) ... fn end
let obj = Name(args)              Construct an object.
obj.method(args)                   Invoke a public instance method.
print type obj                     Display `<class> ClassName` for objects.

FUNCTIONS AND MODULES
fn name(args) ... fn end       Declare a private function.
global name                    Make assignments to name inside a function update shell scope.
public fn name(args) ... fn end Export a module function.
call name(args)                Call a function.
return <value>                Set/replace the function result; execution continues to fn end.
                                Use break to terminate a function early.
return type <name>            Attach derived-type metadata to the returned value.
let result = call name(args)   Store a function result.
import <module>                Import a .qm/.qk module into its own namespace.
import module::fn              Import one public function as an unqualified function.
import module::*               Import all public functions unqualified.
import T::cpp module           Translate module.cpp and load it as a module.
bypass::global                 Merge module and shell bindings into one scope (shell wins).

PYTHON
python print("Hello")         Run a one-line Python statement.
python py1.py                 Run a Python file.
python code_var               Run Python source stored in a Quark string.
call module::name(args)        Call a public module function.

NATIVE CONSTANTS AND FUNCTIONS
native.pi, e, tau, inf, nan, sqrt2, sqrt1_2, ln2, ln10, log2e, log10e, phi
native.sqrt/sin/cos/tan, inverse and hyperbolic trig, log/log2/log10, exp, pow,
floor/ceil/trunc, fabs, gcd/lcm, factorial, comb/perm, hypot, fmod, remainder,
isfinite/isinf/isnan, abs/min/max/sum/prod/round, clamp, sign, lerp.

PREDEFINED CLASS FUNCTIONS
_init                          Constructor method called when an object is created.
_self                          Reserved instance reference inside every method.
Public methods                 Declared with `public fn`; private methods are class-internal.

FUNCTION CASING AND UNDERSCORE KEYWORD FUNCTIONS
A case/setup function contains a nested `fn _keyword(...)` declaration.
The nested override is not registered when the parent is merely declared.
Calling the parent executes the nested declaration and activates the override.
Example: fn print_case ... fn _print(_text) ... fn end ... fn end
Underscore functions can override primitive keywords or introduce derived commands.
Their parameters consume positional command tokens separated by spaces or commas.

DIAGNOSTICS AND BYPASS
error <message>                Emit a user-authored error (unverified).
warning <message>              Emit a user-authored warning (unverified).
bypass::error / bypass::warning Suppress all diagnostics of that level.
bypass::input(highlight)      Enable live Quark syntax highlighting for input; use `off` to disable.
bypass::input(line)           Read a complete input line instead of its first token.
bypass::input(terminal)       Read all whitespace-separated input tokens as a typed vector.
bypass::input(string)         Read all tokens as a vector of strings (no type inference).
bypass::error(category)        Suppress one error category.
bypass::warning(category)      Suppress one warning category.
bypass::error off / reset      Restore error reporting.
bypass::warning off / reset    Restore warning reporting.
bypass::error(category) <cmd>  Suppress matching errors for one command.
bypass::warning(category) <cmd> Suppress matching warnings for one command.
bypass::underscorefn           Restore all original keyword meanings.
bypass::underscorefn(print)    Restore only the original print keyword.
bypass::underscorefn off       Re-enable underscore keyword overrides.
message=none                   Hide a bypass-setting announcement.
Error categories: syntax, math, name, type, vector, static, audio, file,
input, function, import, runtime, performance, general, unverified.
Warning categories: datatype, performance, vector, general, unverified.
""")


def syntax_command():
    qprint("""QUARK LANGUAGE GUIDE

A. LEXICAL RULES
Identifiers: start with a letter or `_`; continue with letters, digits, `_`.
Identifiers and function names are case-sensitive: `value` != `Value`.
Command keywords are written lowercase. `#` starts a comment line.
Strings use single or double quotes. Values include strings, numbers, booleans,
`none`, vectors, hashmaps (`<key:value>`), objects, and explicit `math` / `random` / `call` forms.

B. OPERATORS
Arithmetic:       +  -  *  /  //  %  **
Comparison:       ==  !=  <  <=  >  >=
Boolean:          and  or  not
Grouping:         ( )
Vector/map indexing: v(index), map("key"), nested chains such as v(0)(2)

C. KEYWORDS AND COMMAND FORMS
let, print, math, random, input, read input, type, static, freeze, repeat, if, then, go loop,
loop end, break, continue, wait, play, time, clear, list, help, syntax, shell, script, run,
call, fn, fn end, class, class end, return, private, public, import, read, write, append,
to_string, to_int, test, translate,
error, warning, bypass, stop, exit, kill.
Use `help` for the exact argument form of each command.

D. SCOPE AND THE SCOPE ACCESS OPERATOR
`::` is the scope access operator. It qualifies a name inside a module or
keyword scope, for example `call graphics::draw("tree")` and
`bypass::warning(unverified)`. Module-qualified function calls require the
function to be public. Scope qualification selects a name; it does not change
visibility or make a private function public.

E. FUNCTION CASING METHOD AND KEYWORD OVERRIDES
A case/setup function is the parent function that contains an underscore
keyword function. The nested `_keyword` declaration is stored in the parent
body and does not activate when the parent is declared. Calling the parent
executes that nested declaration; only then is the command override active.
The override changes command-form use of its matching keyword. It does not
rewrite ordinary function calls or change identifier case.

Example:
fn print_case
    fn _print(_text)
        print "custom print:", _text
    fn end
fn end
# `print_case` is now declared; normal print remains unchanged.
call print_case
# The nested `_print` override is now registered.
print hello

F. UNDERSCORE PARAMETER BINDING
A function named `_<keyword>` overrides that keyword's shell command form.
Ordinary parameters consume one command token. `_text` captures the remaining
text, except tokens reserved for parameters that follow it. Parameter order
therefore controls how command arguments are divided.

G. VALUES, VECTORS, HASHMAPS, OBJECTS, AND MODIFIABILITY
`let` assigns variables; `let variable(name_expr) = value` dynamically allocates a variable.
`freeze name` makes a variable constant. `[]` creates stack mode; `{}` creates queue mode.
`<key:value>` creates an insertion-ordered hashmap. `push`, `insert`, `remove`,
`sort`, `find`, and `count` operate on maps. Both maps and vectors may contain
other maps, vectors, or objects, and may be indexed through nested chains.
`class Name ... class end` declares a class. `_init` is its constructor;
methods access instance fields through `_self.field`. Public methods use
`public fn`; instantiate with `let obj = Name(args)` and call `obj.method(args)`.
`push` appends. `pop` removes and returns stack top / queue front. `peek` reads
that element without removing it. `static name` freezes a variable; vectors
cannot be changed while static. `bypass::static(name)` unfreezes it.

H. SHELL EXECUTION
`shell <command text>` executes the command text directly. If the argument is
one existing string variable, its contents are executed. `print shell <var>`
executes the stored command as a print item and does not print the command text.
The shell executes Quark commands, not arbitrary operating-system commands.

Examples:
let n = warning Hello
shell n
shell warning Hello
print shell n
let cmd = "print math 6 * 7"
shell cmd

I. DIAGNOSTICS AND ERROR HANDLING
Interpreter errors have categories (syntax, math, name, type, vector, static,
input, function, file, import, runtime, performance, general, module, scope,
argument, index, loop, return, security, resource, encoding). User-authored
`error` and `warning` messages are category `unverified`. Bypass suppresses
matching output; it does not disable validation. Per-statement bypass may
rollback interpreter state where practical, but external effects may remain.
Quark Diagnostic supplies source context and a troubleshooting hint when available.

J. EXAMPLES
# Values and math
let total = math 4 * 5
print "Total:", total

# Vector methods (pop/peek have no parentheses)
let items = [8, 3, 5]
items.push(2)
items.sort
print items.peek
print items.pop

# Function and return
fn square(n)
    return math n * n
fn end
let answer = call square(6)
print answer

# Dynamic command text
let command = warning Hello from shell
shell command
""")

def get_input(prompt):
    if session is not None:
        return session.prompt(prompt)
    return input(prompt)

def interactive_shell():
    global running, SCRIPT_MODE_NAME, SCRIPT_MODE_BUFFER
    # Every fresh shell session starts with a clean control variable.
    variables["version"] = QUARK_VERSION
    variables["controlVariable"] = 0
    while running:
        try:
            prompt = "" if SCRIPT_MODE_NAME is not None else ">>> "
            user_input = sanitize_line(get_input(prompt))
            if SCRIPT_MODE_NAME is not None:
                if user_input.lower() == "script end":
                    SCRIPT_STORE[SCRIPT_MODE_NAME] = list(SCRIPT_MODE_BUFFER)
                    qprint(f"Script '{SCRIPT_MODE_NAME}' stored in memory ({len(SCRIPT_MODE_BUFFER)} lines).")
                    SCRIPT_MODE_NAME = None
                    SCRIPT_MODE_BUFFER = []
                else:
                    SCRIPT_MODE_BUFFER.append(user_input)
                continue

            if not user_input:
                continue

            script_start = re.fullmatch(r"script\s+([A-Za-z_]\w*)", user_input, re.I)
            if script_start:
                SCRIPT_MODE_NAME = script_start.group(1)
                SCRIPT_MODE_BUFFER = []
                continue
            if user_input.lower() == "script":
                qprint("Usage: script <name>, then enter source lines and finish with script end.")
                continue

            if user_input.startswith(("game loop", "traverse ", "class ", "case ")) or is_function_declaration(user_input):
                buffer = [user_input]
                is_traverse = user_input.startswith("traverse ")
                is_loop = user_input.startswith("game loop")
                is_class = user_input.startswith("class ")
                is_case = user_input.startswith("case ")
                start_keyword = "traverse" if is_traverse else ("case" if is_case else ("class" if is_class else ("game loop" if is_loop else "fn")))
                end_keyword = "traverse end" if is_traverse else ("case end" if is_case else ("class end" if is_class else ("loop end" if is_loop else "fn end")))
                depth = 1

                while depth > 0:
                    sub_line = sanitize_line(get_input("... "))
                    buffer.append(sub_line)
                    if start_keyword == "fn" and is_function_declaration(sub_line):
                        depth += 1
                    elif start_keyword == "game loop" and sub_line.startswith("game loop"):
                        depth += 1
                    elif (start_keyword == "class" and sub_line.startswith("class ") and sub_line != "class end" ):
                        depth += 1
                    elif (start_keyword == "case" and sub_line.startswith("case ") and sub_line != "case end"):
                        depth += 1
                    elif start_keyword == "traverse" and sub_line.startswith("traverse ") and sub_line != end_keyword:
                        depth += 1
                    elif sub_line == end_keyword:
                        depth -= 1
                run_code(buffer)
            else:
                run_code([user_input])

        except (KeyboardInterrupt, EOFError):
            DERIVED_TYPES.clear()
            qprint("\\nQuark shell stopped. Thank you for using Quark!")
            break
        except SystemExit:
            break
        except Exception as exc:
            qprint(f"Runtime Error: {type(exc).__name__}: {exc} //Found By Quark Diagnostic!")
    DERIVED_TYPES.clear()

if __name__ == "__main__":
    interactive_shell()
