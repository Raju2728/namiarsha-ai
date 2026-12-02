"""Light desktop surfaces using Namiarsha's cyan, violet and navy palette."""

_COMMON = """
QDialog { background: #f6f8fd; color: #172640; font-family: 'Segoe UI'; font-size: 13px; }
QLabel, QCheckBox { color: #172640; }
QLabel#muted { color: #4d607b; }
QPushButton { background: #ffffff; color: #304361; border: 1px solid #a7b5cc;
              border-radius: 9px; min-height: 32px; padding: 0 13px; font-weight: 600; }
QPushButton:hover { background: #eeeafe; border-color: #896fc8; }
QPushButton:focus { border: 2px solid #5b3ab5; padding: 0 12px; }
QPushButton:disabled { background: #edf1f8; color: #53637b; border-color: #c6d1e2; }
QPushButton#sendButton, QPushButton#openAssistant { background: #5b3ab5; color: #ffffff;
                                                   border-color: #5b3ab5; }
QPushButton#sendButton:hover, QPushButton#openAssistant:hover { background: #492a9d; }
QPushButton#sendButton:focus, QPushButton#openAssistant:focus { border-color: #172640; }
QPushButton#sendButton:disabled, QPushButton#openAssistant:disabled {
    background: #eee9fa; color: #59467c; border: 1px solid #d3c7ed;
}
"""

CHAT_STYLE = _COMMON + """
QFrame#chatHeader { background: #ffffff; border-bottom: 1px solid #d7e0f0; }
QFrame#brandMark { background: #dff6fb; border: 1px solid #a9e5ef; border-radius: 12px; }
QLabel#chatTitle { font-size: 19px; font-weight: 700; }
QLabel#modeBadge { color: #3e2b79; background: #f1ebff; border: 1px solid #d6c9f5;
                    border-radius: 9px; padding: 3px 8px; font-size: 11px; }
QScrollArea#transcript, QWidget#conversation { background: #f6f8fd; border: none; }
QLabel#welcomeTitle { font-size: 28px; font-weight: 700; }
QLabel#messageRole { color: #405471; font-size: 11px; font-weight: 600; }
QTextEdit#messageText { color: #172640; font-size: 14px; background: transparent; padding: 0;
                       selection-background-color: #5b3ab5; selection-color: #ffffff; }
QFrame#assistantBubble { background: #f1ebff; border: 1px solid #d1c2f0; border-radius: 13px; }
QFrame#userBubble { background: #dff6fb; border: 1px solid #a1dce8; border-radius: 13px; }
QFrame#errorBubble { background: #fcecf2; border: 1px solid #edbacd; border-radius: 13px; }
QFrame#composerPanel { background: #ffffff; border: 1px solid #cbd7eb; border-radius: 15px; }
QLineEdit#chatInput { background: #f6f8fd; color: #172640; border: 1px solid #9cacc5;
                      border-radius: 10px; padding: 9px 12px; font-size: 14px;
                      placeholder-text-color: #53637b; selection-background-color: #5b3ab5;
                      selection-color: #ffffff; }
QLineEdit#chatInput:focus { border: 2px solid #087b91; padding: 8px 11px; }
QScrollBar:vertical { background: #f6f8fd; width: 9px; margin: 2px 1px; }
QScrollBar::handle:vertical { background: #8698b4; border-radius: 3px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""

CONTROL_CENTER_STYLE = _COMMON + """
QLabel#centerTitle { font-size: 21px; font-weight: 700; }
QTabWidget::pane { background: #ffffff; border: 1px solid #cbd7eb; border-radius: 12px; }
QTabBar::tab { color: #405471; background: #eaf0f9; border: 1px solid #cbd7eb;
               border-top-left-radius: 7px; border-top-right-radius: 7px;
               padding: 7px 13px; margin-right: 4px; }
QTabBar::tab:selected { color: #3e2b79; background: #f1ebff; border-color: #ad99d8; }
QTabBar::tab:focus { border-color: #5b3ab5; }
QComboBox { color: #172640; background: #ffffff; border: 1px solid #9cacc5;
            border-radius: 8px; padding: 5px 8px; min-width: 100px; }
QComboBox:focus { border: 2px solid #087b91; padding: 4px 7px; }
QComboBox QAbstractItemView { color: #172640; background: #ffffff;
                             selection-background-color: #e5dafe; selection-color: #172640; }
QPlainTextEdit#toolAudit { color: #172640; background: #f6f8fd; border: 1px solid #cbd7eb;
                           border-radius: 8px; font-size: 12px; padding: 5px; }
"""
