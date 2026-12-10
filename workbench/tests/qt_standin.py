"""A permissive stand-in for PySide6 and pyqtgraph, for sandboxes without Qt.

It runs the *Python* side of the workbench (module loading, contract calls,
signals, state, layout wiring, event routing) so typos, wrong attribute names
and broken call chains surface.  It does not draw, lay out or validate Qt APIs:
any Qt method it does not know returns a null object.  Passing here is NOT GUI
acceptance; run the real application on Windows for that.

Strictness that matters: attribute names that do not look like Qt API (snake_case,
leading underscore) raise AttributeError, so mistakes in our own code are caught.
"""
from __future__ import annotations

import inspect
import sys
import types

PENDING = []          # QTimer.singleShot callbacks, run by process()


def process(rounds=5):
    for _ in range(rounds):
        if not PENDING:
            return
        batch = PENDING[:]
        del PENDING[:]
        for fn in batch:
            fn()


class _NullMeta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Null()


class Null(metaclass=_NullMeta):
    """Null object: every attribute, call and operator succeeds quietly."""
    def __init__(self, *args, **kwargs): pass
    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return Null()
    def __call__(self, *args, **kwargs): return Null()
    def __bool__(self): return False
    def __int__(self): return 0
    def __index__(self): return 0
    def __float__(self): return 0.0
    def __round__(self, n=None): return 0
    def __iter__(self): return iter(())
    def __len__(self): return 0
    def __str__(self): return ""
    def __repr__(self): return "<Null>"
    def __hash__(self): return id(self)
    def __eq__(self, other): return other is self
    def __lt__(self, other): return False
    __le__ = __gt__ = __ge__ = __lt__
    def __getitem__(self, key): return Null()
    def __contains__(self, key): return False
    def __enter__(self): return self
    def __exit__(self, *exc): return False
    def _same(self, *args): return self
    __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = __rtruediv__ = _same
    __floordiv__ = __mod__ = __pow__ = __or__ = __ror__ = __and__ = __rand__ = __xor__ = _same
    __neg__ = __pos__ = __abs__ = __invert__ = _same


def _arity(slot):
    try:
        params = inspect.signature(slot).parameters.values()
    except (TypeError, ValueError):
        return None
    if any(p.kind == p.VAR_POSITIONAL for p in params):
        return None
    return sum(1 for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))


class BoundSignal:
    def __init__(self):
        self.slots = []
    def connect(self, slot, *args):
        self.slots.append(slot)
        return True
    def disconnect(self, slot=None):
        if slot is None:
            self.slots.clear()
        elif slot in self.slots:
            self.slots.remove(slot)
    def emit(self, *args):
        for slot in list(self.slots):
            n = _arity(slot)
            slot(*(args if n is None else args[:n]))


class Signal:
    def __init__(self, *types_, **kwargs):
        self.key = f"_signal_{id(self)}"
    def __set_name__(self, owner, name):
        self.key = "_signal_" + name
    def __get__(self, obj, owner):
        if obj is None:
            return self
        bound = obj.__dict__.get(self.key)
        if bound is None:
            bound = obj.__dict__[self.key] = BoundSignal()
        return bound


SIGNALS = {"clicked", "toggled", "pressed", "released", "triggered", "timeout", "valueChanged",
           "currentIndexChanged", "currentTextChanged", "activated", "textChanged", "editingFinished",
           "returnPressed", "finished", "started", "aboutToShow", "currentChanged", "loadFinished",
           "titleChanged", "visibilityChanged", "cellClicked", "cellDoubleClicked", "itemChanged",
           "destroyed", "splitterMoved", "buttonClicked", "stateChanged", "changed", "linkActivated",
           "currentItemChanged", "itemClicked", "itemDoubleClicked", "textEdited", "sliderReleased"}
LOWER_API = {"show", "hide", "update", "repaint", "close", "raise_", "lower", "width", "height", "size",
             "rect", "pos", "x", "y", "geometry", "font", "palette", "style", "layout", "window", "value",
             "clear", "count", "icon", "start", "stop", "exec", "exec_", "accept", "reject", "move", "resize",
             "polish", "unpolish", "page", "screen", "scroll", "event", "data", "flags", "item", "widget",
             "selection", "header", "view", "scene", "menu", "load", "url", "title", "deleteLater", "grab",
             "metaObject", "objectName", "plot", "addItem", "removeItem", "getAxis", "setLabel", "viewport", "children", "opacity", "modifiers", "button", "key", "type", "position", "accepted", "ignore", "spontaneous", "exists", "name", "family", "metrics", "fill", "save", "restore", "translate", "scale", "rotate", "end", "begin", "center", "contains", "united", "intersected", "adjusted", "left", "right", "top", "bottom", "normalized", "toolTip", "tabs", "pixmap", "image", "selected", "row", "column", "model", "index", "source", "target", "duration", "setup", "values", "pause", "resume", "reset", "result", "length", "actions", "sender", "focusWidget", "setFocus", "sizeHint", "elapsed", "restart", "invalidate", "activate", "state", "direction"}


def _qtish(name):
    return name in LOWER_API or (name[:1].islower() and any(c.isupper() for c in name))


class QObject(metaclass=_NullMeta):
    destroyed = Signal()

    def __init__(self, *args, **kwargs):
        parent = next((a for a in args if isinstance(a, QObject)), kwargs.get("parent"))
        self._parent = parent if isinstance(parent, QObject) else None
        self._props, self._visible, self._text, self._name = {}, False, "", ""
        self._enabled, self._checked, self._checkable = True, False, False
        self._tooltip = ""
        for a in args:
            if isinstance(a, str) and not self._text:
                self._text = a

    def __getattr__(self, name):
        if name in SIGNALS:
            bound = self.__dict__.setdefault("_signal_" + name, BoundSignal())
            return bound
        if name.startswith("_") or not _qtish(name):
            raise AttributeError(f"{type(self).__name__} has no attribute {name!r}")
        return lambda *a, **k: Null()

    # identity and tree
    def setObjectName(self, name): self._name = str(name)
    def objectName(self): return self._name
    def setParent(self, parent, *args): self._parent = parent if isinstance(parent, QObject) else None
    def parent(self): return self._parent
    def parentWidget(self): return self._parent
    def window(self):
        node = self
        while node._parent is not None:
            node = node._parent
        return node
    def isAncestorOf(self, other):
        node = getattr(other, "_parent", None)
        while node is not None:
            if node is self:
                return True
            node = node._parent
        return False
    def findChildren(self, *args, **kwargs): return []
    def findChild(self, *args, **kwargs): return None
    def setProperty(self, key, value): self._props[key] = value
    def property(self, key): return self._props.get(key)
    def blockSignals(self, value): return False
    def installEventFilter(self, obj): pass
    def removeEventFilter(self, obj): pass
    def deleteLater(self): pass
    # widget state
    def setVisible(self, value): self._visible = bool(value)
    def show(self): self._visible = True
    def hide(self): self._visible = False
    def isVisible(self): return self._visible
    def isHidden(self): return not self._visible
    def setText(self, text): self._text = str(text)
    def text(self): return self._text
    def setToolTip(self, text): self._tooltip = str(text)
    def toolTip(self): return self._tooltip
    def setEnabled(self, value): self._enabled = bool(value)
    def isEnabled(self): return self._enabled
    def setCheckable(self, value): self._checkable = bool(value)
    def isCheckable(self): return self._checkable
    def isChecked(self): return self._checked
    def setChecked(self, value):
        value = bool(value)
        if value != self._checked:
            self._checked = value
            self.toggled.emit(value)
    def click(self):
        if self._checkable:
            self.setChecked(not self._checked)
        self.clicked.emit(self._checked)
    def devicePixelRatioF(self): return 1.0
    def width(self): return 1200
    def height(self): return 800


class QWidget(QObject):
    pass


class QApplication(QWidget):
    _instance = None
    def __init__(self, *args, **kwargs):
        super().__init__()
        QApplication._instance = self
        self._sheet = ""
    @classmethod
    def instance(cls): return cls._instance
    def setStyleSheet(self, text): self._sheet = text
    def styleSheet(self): return self._sheet
    def devicePixelRatio(self): return 1.0
    @staticmethod
    def primaryScreen(): return None
    @staticmethod
    def clipboard(): return Null()
    def exec(self): return 0


class QTimer(QObject):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._active = False
    def start(self, *args): self._active = True
    def stop(self): self._active = False
    def isActive(self): return self._active
    @staticmethod
    def singleShot(_ms, *args):
        fn = args[-1]
        if callable(fn):
            PENDING.append(fn)


class QSettings(QObject):
    STORE = {}
    def __init__(self, *args, **kwargs):
        super().__init__()
        self._scope = tuple(a for a in args if isinstance(a, str))
    def value(self, key, default=None, type=None):
        value = QSettings.STORE.get((self._scope, key), default)
        if type is bool and isinstance(value, str):
            return value.lower() == "true"
        if type is not None and value is not None:
            try:
                return type(value)
            except (TypeError, ValueError):
                return default
        return value
    def setValue(self, key, value): QSettings.STORE[(self._scope, key)] = value
    def remove(self, key): QSettings.STORE.pop((self._scope, key), None)
    def contains(self, key): return (self._scope, key) in QSettings.STORE


class QLayout(QObject):
    def __init__(self, *args, **kwargs):
        owner = next((a for a in args if isinstance(a, QWidget)), None)
        super().__init__()
        self._items, self._owner = [], owner
    def _adopt(self, w):
        if isinstance(w, QObject) and self._owner is not None:
            w.setParent(self._owner)
    def addWidget(self, w, *args, **kwargs): self._items.append(w); self._adopt(w)
    def insertWidget(self, index, w, *args, **kwargs): self._items.insert(index, w); self._adopt(w)
    def addLayout(self, layout, *args):
        self._items.append(layout)
        if isinstance(layout, QLayout) and layout._owner is None:
            layout._owner = self._owner
            for item in layout._items:
                layout._adopt(item)
    def insertLayout(self, index, layout, *args): self.addLayout(layout)
    def addRow(self, *args):
        for a in args:
            if isinstance(a, QObject):
                self.addWidget(a)
    def removeWidget(self, w):
        if w in self._items:
            self._items.remove(w)
    def count(self): return len(self._items)


class QBoxLayout(QLayout): pass
class QHBoxLayout(QBoxLayout): pass
class QVBoxLayout(QBoxLayout): pass
class QGridLayout(QLayout): pass
class QFormLayout(QLayout): pass


class QFrame(QWidget): pass
class QLabel(QFrame): pass
class QAbstractButton(QWidget): pass
class QPushButton(QAbstractButton): pass
class QToolButton(QAbstractButton): pass
class QCheckBox(QAbstractButton): pass
class QRadioButton(QAbstractButton): pass
class QGroupBox(QWidget): pass
class QScrollArea(QFrame): pass
class QStatusBar(QWidget): pass
class QMenuBar(QWidget): pass
class QDockWidget(QWidget): pass
class QProgressBar(QWidget): pass
class QPlainTextEdit(QFrame): pass
class QTextEdit(QFrame): pass
class QTableWidget(QFrame): pass
class QSplitter(QFrame): pass


class QAction(QObject):
    pass


class QMenu(QWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.actions_ = []
    def addAction(self, text="", *args):
        action = QAction(self, text)
        self.actions_.append(action)
        return action
    def addMenu(self, *args): return QMenu(self)
    def clear(self): self.actions_ = []


class QMainWindow(QWidget):
    def setCentralWidget(self, w):
        self._central = w
        w.setParent(self)
    def centralWidget(self): return getattr(self, "_central_w", None) or self.__dict__.get("_central")
    def statusBar(self):
        bar = self.__dict__.get("_statusbar")
        if bar is None:
            bar = self.__dict__["_statusbar"] = QStatusBar(self)
        return bar
    def menuBar(self):
        bar = self.__dict__.get("_menubar")
        if bar is None:
            bar = self.__dict__["_menubar"] = QMenuBar(self)
        bar.addMenu = lambda *a: QMenu(bar)
        return bar
    def restoreGeometry(self, *args): return False
    def saveGeometry(self): return b""
    def closeEvent(self, event): pass
    def showEvent(self, event): pass


class _ValueBox(QWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._value = 0
    def setValue(self, value):
        if value != self._value:
            self._value = value
            self.valueChanged.emit(value)
    def value(self): return self._value


class QSpinBox(_ValueBox): pass
class QDoubleSpinBox(_ValueBox): pass
class QSlider(_ValueBox): pass
class QLineEdit(QWidget): pass


class QComboBox(QWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._items, self._index = [], -1
    def addItem(self, text, userData=None, *args):
        self._items.append((text, userData))
        if self._index < 0:
            self._index = 0
    def addItems(self, texts):
        for t in texts:
            self.addItem(t)
    def count(self): return len(self._items)
    def clear(self): self._items, self._index = [], -1
    def currentIndex(self): return self._index
    def setCurrentIndex(self, index):
        if index != self._index and 0 <= index < len(self._items):
            self._index = index
            self.currentIndexChanged.emit(index)
    def currentData(self): return self._items[self._index][1] if 0 <= self._index < len(self._items) else None
    def currentText(self): return self._items[self._index][0] if 0 <= self._index < len(self._items) else ""
    def itemData(self, i): return self._items[i][1]
    def findData(self, data): return next((i for i, item in enumerate(self._items) if item[1] == data), -1)
    def findText(self, text): return next((i for i, item in enumerate(self._items) if item[0] == text), -1)


class QStackedWidget(QFrame):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pages, self._index = [], -1
    def addWidget(self, w):
        self._pages.append(w)
        w.setParent(self)
        if self._index < 0:
            self._index = 0
        return len(self._pages) - 1
    def insertWidget(self, i, w): self._pages.insert(i, w); w.setParent(self)
    def widget(self, i): return self._pages[i] if 0 <= i < len(self._pages) else None
    def count(self): return len(self._pages)
    def indexOf(self, w): return self._pages.index(w) if w in self._pages else -1
    def setCurrentIndex(self, i): self._index = i
    def currentIndex(self): return self._index
    def setCurrentWidget(self, w):
        if w in self._pages:
            self._index = self._pages.index(w)
    def currentWidget(self): return self.widget(self._index)


class QTabWidget(QStackedWidget):
    def addTab(self, w, *args): return self.addWidget(w)
    def insertTab(self, i, w, *args): self.insertWidget(i, w)
    def removeTab(self, i):
        if 0 <= i < len(self._pages):
            self._pages.pop(i)
    def tabBar(self): return Null()


class QThread(QObject):
    def start(self): pass
    def isRunning(self): return False
    def wait(self, *args): return True


def _module(name, explicit, base, value_names=()):
    module = types.ModuleType(name)
    module.__dict__.update(explicit)
    cache = {}

    def __getattr__(attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        if attr not in cache:
            parent = Null if (attr in value_names or base is Null) else base
            cache[attr] = type(attr, (parent,), {})
        return cache[attr]
    module.__getattr__ = __getattr__
    return module


def install():
    """Register the stand-in modules (call before importing any Qt code)."""
    widgets = {k: v for k, v in globals().items() if isinstance(v, type) and issubclass(v, QObject)
               and k.startswith("Q") and k not in ("QObject", "QTimer", "QSettings", "QThread", "QAction")}
    core = _module("PySide6.QtCore", {"QObject": QObject, "QTimer": QTimer, "QSettings": QSettings,
                                      "QThread": QThread, "Signal": Signal, "Slot": lambda *a, **k: (lambda f: f),
                                      "Qt": Null(), "QCoreApplication": Null}, QObject,
                   value_names={"QRect", "QRectF", "QPoint", "QPointF", "QSize", "QSizeF", "QByteArray", "QUrl",
                                "QUrlQuery", "QMargins", "QLineF", "QEvent", "QEasingCurve", "QElapsedTimer",
                                "QDateTime", "QModelIndex", "QRegularExpression"})
    gui = _module("PySide6.QtGui", {"QAction": QAction}, Null)
    gui.QShortcut = type("QShortcut", (QObject,), {})
    qtwidgets = _module("PySide6.QtWidgets", widgets, QWidget, value_names={"QSizePolicy", "QStyle"})
    svg = _module("PySide6.QtSvg", {}, Null)
    web = _module("PySide6.QtWebEngineWidgets", {}, QWidget)
    test = _module("PySide6.QtTest", {}, Null)
    package = types.ModuleType("PySide6")
    package.__path__ = []
    package.__version__ = "stand-in"
    for short, module in (("QtCore", core), ("QtGui", gui), ("QtWidgets", qtwidgets), ("QtSvg", svg),
                          ("QtWebEngineWidgets", web), ("QtTest", test)):
        setattr(package, short, module)
        sys.modules["PySide6." + short] = module
    sys.modules["PySide6"] = package
    shiboken = types.ModuleType("shiboken6")
    shiboken.isValid = lambda obj: obj is not None
    sys.modules["shiboken6"] = shiboken
    pg = _module("pyqtgraph", {"setConfigOption": lambda *a: None, "setConfigOptions": lambda **k: None,
                               "mkPen": lambda *a, **k: Null()}, Null)
    pg.__path__ = []
    gl = _module("pyqtgraph.opengl", {}, Null)
    pg.opengl = gl
    sys.modules["pyqtgraph"] = pg
    sys.modules["pyqtgraph.opengl"] = gl
    return package
