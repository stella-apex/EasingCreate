from __future__ import annotations

from typing import List, Tuple

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


class CppSyntaxHighlighter(QSyntaxHighlighter):
    """Lightweight VS Code Dark+ inspired C++17 syntax highlighter."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self._rules: List[Tuple[QRegularExpression, QTextCharFormat]] = []

        def _fmt(color: str, bold: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            return f

        # Preprocessor directives (#pragma, #include)
        fmt_pre = _fmt("#c586c0")
        self._rules.append((QRegularExpression(r"^\s*#\w+.*"), fmt_pre))

        # Keywords (C++ & Lua)
        kw_list = [
            "namespace", "struct", "enum", "class", "inline", "constexpr",
            "const", "return", "if", "else", "elseif", "then", "end", "do",
            "for", "while", "switch", "case", "default", "break", "noexcept",
            "true", "false", "nil", "local", "function", "and", "or", "not",
            "static_cast",
        ]
        fmt_kw = _fmt("#569cd6", bold=True)
        for kw in kw_list:
            self._rules.append((QRegularExpression(rf"\b{kw}\b"), fmt_kw))

        # Types
        type_list = ["float", "double", "int", "bool", "std", "size_t", "array", "Keyframe", "CurveId"]
        fmt_type = _fmt("#4ec9b0")
        for tp in type_list:
            self._rules.append((QRegularExpression(rf"\b{tp}\b"), fmt_type))

        # Numeric literals
        fmt_num = _fmt("#b5cea8")
        self._rules.append((QRegularExpression(r"\b-?\d+(\.\d+)?([eE][+-]?\d+)?f?\b"), fmt_num))

        # Single-line comments (C++ // and Lua --)
        fmt_cmt = _fmt("#6a9955")
        self._rules.append((QRegularExpression(r"//[^\n]*"), fmt_cmt))
        self._rules.append((QRegularExpression(r"--[^\n]*"), fmt_cmt))

        # Block comments
        self._block_fmt = _fmt("#6a9955")
        self._block_start = QRegularExpression(r"/\*")
        self._block_end = QRegularExpression(r"\*/")

    def highlightBlock(self, text: str) -> None:
        for pattern, fmt in self._rules:
            it = pattern.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), fmt)

        # Multi-line block comments (such as embedded JSON metadata)
        self.setCurrentBlockState(0)
        start_idx = 0
        if self.previousBlockState() != 1:
            m = self._block_start.match(text)
            start_idx = m.capturedStart() if m.hasMatch() else -1

        while start_idx >= 0:
            end_m = self._block_end.match(text, start_idx)
            if end_m.hasMatch():
                length = end_m.capturedEnd() - start_idx
                self.setFormat(start_idx, length, self._block_fmt)
                next_m = self._block_start.match(text, start_idx + length)
                start_idx = next_m.capturedStart() if next_m.hasMatch() else -1
            else:
                self.setCurrentBlockState(1)
                self.setFormat(start_idx, len(text) - start_idx, self._block_fmt)
                break
