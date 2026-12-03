"""Light desktop surfaces using Namiarsha's cyan, violet and navy palette."""

_COMMON = """
QDialog { background: #f5f7fc; color: #172640; font-family: 'Segoe UI'; font-size: 13px; }
QLabel, QCheckBox { color: #172640; }
QLabel#muted { color: #4d607b; }
QLabel#brandMark { background: #111d39; border: 1px solid #33496f; border-radius: 12px; }
QPushButton { background: #ffffff; color: #304361; border: 2px solid #dbe3f1;
              border-radius: 10px; min-height: 32px; padding: 0 12px; font-weight: 600; }
QPushButton:hover { background: #f1edff; border-color: #c9b9f4; }
QPushButton:focus { border-color: #5b3ab5; }
QPushButton:disabled { background: #edf1f8; color: #53637b; border-color: #c6d1e2; }
QPushButton#sendButton, QPushButton#openAssistant { background: #5b3ab5; color: #ffffff;
                                                   border-color: #5b3ab5; }
QPushButton#sendButton:hover, QPushButton#openAssistant:hover { background: #492a9d; }
QPushButton#sendButton:focus, QPushButton#openAssistant:focus { border-color: #172640; }
QPushButton#sendButton:disabled, QPushButton#openAssistant:disabled {
    background: #eee9fa; color: #59467c; border-color: #ded3f5;
}
"""

CHAT_STYLE = _COMMON + """
QFrame#chatHeader { background: #ffffff; border-bottom: 1px solid #e0e7f4; }
QLabel#chatTitle { font-size: 19px; font-weight: 700; }
QLabel#modeBadge { color: #23596c; background: #e1f7fa; border: 1px solid #b9e6ed;
                    border-radius: 10px; padding: 4px 8px; font-size: 11px; font-weight: 600; }
QPushButton#newChat { color: #4a278e; background: #f1ebff; border-color: #e6dcfb; }
QPushButton#newChat:hover { background: #eae0fd; }
QPushButton#newChat:focus { border-color: #5b3ab5; }
QScrollArea#transcript, QWidget#conversation { background: #f5f7fc; border: none; }
QFrame#welcomeCard { border: 1px solid #dce1f5; border-radius: 20px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #e7f8fc,
                                stop:0.60 #f6f2ff, stop:1 #f0eaff); }
QFrame#welcomeCard QLabel#brandMark { border-radius: 17px; }
QLabel#welcomeTitle { font-size: 32px; font-weight: 700; }
QPushButton[starter="true"] { color: #493085; min-height: 31px; border-radius: 17px; }
QLabel#messageRole { color: #405471; font-size: 11px; font-weight: 600; }
QTextEdit#messageText { color: #172640; font-size: 14px; background: transparent; padding: 0;
                       selection-background-color: #5b3ab5; selection-color: #ffffff; }
QFrame#assistantBubble { background: #ffffff; border: 1px solid #dce1ef; border-radius: 14px; }
QFrame#userBubble { background: #e5f6fb; border: 1px solid #b7dfea; border-radius: 14px; }
QFrame#errorBubble { background: #fcecf2; border: 1px solid #edbacd; border-radius: 13px; }
QFrame#composerPanel { background: #ffffff; border: 1px solid #dbe3f2; border-radius: 16px; }
QPushButton#sendButton { min-height: 38px; min-width: 54px; }
QLineEdit#chatInput { background: #f8faff; color: #172640; border: 1px solid #c7d4e9;
                      border-radius: 10px; padding: 9px 12px; font-size: 14px;
                      placeholder-text-color: #53637b; selection-background-color: #5b3ab5;
                      selection-color: #ffffff; }
QLineEdit#chatInput:focus { border: 2px solid #087b91; padding: 8px 11px; }
QScrollBar:vertical { background: #f5f7fc; width: 9px; margin: 2px 1px; }
QScrollBar::handle:vertical { background: #8698b4; border-radius: 3px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""

CONTROL_CENTER_STYLE = _COMMON + """
QFrame#centerBanner { border: 1px solid #dce1f5; border-radius: 16px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #e6f8fc, stop:1 #f0e9fd); }
QLabel#centerTitle { font-size: 23px; font-weight: 700; }
QFrame#statusCard { background: #f7f9fe; border: 1px solid #e0e7f3; border-radius: 12px; }
QLabel#cardLabel { color: #4d607b; font-size: 12px; font-weight: 600; }
QLabel#cardValue { font-size: 14px; font-weight: 600; }
QScrollArea#diagnosticEvidence, QWidget#diagnosticCards { background: #ffffff; }
QTabWidget::pane { background: #ffffff; border: 1px solid #dce3f2; border-radius: 13px; }
QTabBar::tab { color: #405471; background: #eef2fa; border: 1px solid #dce3f2;
               border-radius: 8px; padding: 8px 14px; margin: 0 5px 7px 0; }
QTabBar::tab:selected { color: #492986; background: #f0e9ff; border-color: #d8caf4; }
QTabBar::tab:focus { border-color: #5b3ab5; }
QComboBox { color: #172640; background: #ffffff; border: 1px solid #9cacc5;
            border-radius: 8px; padding: 5px 8px; min-width: 100px; }
QComboBox:focus { border: 2px solid #087b91; padding: 4px 7px; }
QComboBox QAbstractItemView { color: #172640; background: #ffffff;
                             selection-background-color: #e5dafe; selection-color: #172640; }
QPlainTextEdit#toolAudit { color: #172640; background: #f6f8fd; border: 1px solid #cbd7eb;
                           border-radius: 8px; font-size: 12px; padding: 5px; }
"""
