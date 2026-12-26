"""Clean up model output before it reaches the chat window.

The model sometimes writes math as LaTeX ($...$ or $$...$$). The chat renders
markdown only, so that shows up as raw backslash code. Convert it to plain text
with ×, ÷ and **bold**. Dollar amounts like "$10 fee" are left alone: only
$...$ spans that contain a backslash are treated as math.
"""

import re

_SYMBOLS = {
    "\\times": "×",
    "\\div": "÷",
    "\\approx": "≈",
    "\\cdot": "·",
    "\\pm": "±",
    "\\leq": "≤",
    "\\geq": "≥",
    "\\rightarrow": "→",
    "\\to": "→",
    "\\%": "%",
    "\\,": " ",
    "\\;": " ",
    "\\ ": " ",
}


def _clean_math(expr: str) -> str:
    previous = None
    while previous != expr:  # repeat to unwrap nested commands, innermost first
        previous = expr
        expr = re.sub(r"\\(?:text|textrm|mathrm|operatorname)\{([^{}]*)\}", r"\1", expr)
        expr = re.sub(r"\\(?:mathbf|textbf|boldsymbol)\{([^{}]*)\}", r"**\1**", expr)
        expr = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1) ÷ (\2)", expr)
    for latex, plain in _SYMBOLS.items():
        expr = expr.replace(latex, plain)
    expr = re.sub(r"\\left|\\right", "", expr)
    return re.sub(r"[ \t]+", " ", expr).strip()


def plain_math(text: str) -> str:
    text = re.sub(r"\$\$([\s\S]+?)\$\$", lambda m: _clean_math(m.group(1)), text)
    return re.sub(r"\$([^$\n]*\\[^$\n]*)\$", lambda m: _clean_math(m.group(1)), text)
