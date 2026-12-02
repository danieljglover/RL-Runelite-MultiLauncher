"""Qt desktop UI. Secrets and blocking work stay in one worker thread."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QTextEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .capture import credential_paths
from .core import AppError
from .service import Service
import os


class Bridge(QObject):
    completed = Signal(object)


class SettingsDialog(QDialog):
    def __init__(self, settings, parent):
        super().__init__(parent)
        self.setWindowTitle('RuneLite Multi settings')
        self.resize(640, 440)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.executable = QLineEdit(settings['executable'])
        row = QHBoxLayout()
        row.addWidget(self.executable)
        browse = QPushButton('Browse...')
        row.addWidget(browse)
        browse.clicked.connect(self.browse_executable)
        form.addRow('RuneLite executable', row)
        self.capture = QCheckBox('Capture characters launched by Jagex Launcher or Bolt')
        self.capture.setChecked(settings['captureEnabled'])
        form.addRow(self.capture)
        layout.addLayout(form)
        text = QLabel('Capture reads your RuneLite process environment and credential files. '
                      'Sessions are saved in your desktop wallet. No launcher passwords are requested.')
        text.setWordWrap(True)
        layout.addWidget(text)
        defaults = QLabel('Automatically checked:\n' + '\n'.join(str(p) for p in credential_paths(Path.home(), os.environ, [])))
        defaults.setWordWrap(True)
        defaults.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(defaults)
        layout.addWidget(QLabel('Additional credentials.properties files (one absolute path per line)'))
        self.files = QTextEdit('\n'.join(settings['credentialFiles']))
        self.files.setAcceptRichText(False)
        layout.addWidget(self.files)
        add = QPushButton('Add credential file...')
        add.clicked.connect(self.add_file)
        layout.addWidget(add)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def browse_executable(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose RuneLite executable', str(Path.home()))
        if path:
            self.executable.setText(path)

    def add_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose credential file', str(Path.home()))
        if path:
            self.files.append(path)

    def values(self):
        return {'executable': self.executable.text().strip(), 'captureEnabled': self.capture.isChecked(),
                'credentialFiles': [p.strip() for p in self.files.toPlainText().splitlines() if p.strip()]}


class MainWindow(QMainWindow):
    def __init__(self, store, scanner=None):
        super().__init__()
        self.service = Service(store, scanner)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='session-store')
        self.bridge = Bridge(self)
        self.bridge.completed.connect(self.finished, Qt.ConnectionType.QueuedConnection)
        self.busy = False
        self.ready = False
        self.settings = {}
        self.rows = []
        self.queue = []
        self.closed = False
        self.setWindowTitle('RuneLite Multi')
        self.resize(980, 520)
        self.setMinimumSize(760, 400)
        self.setWindowIcon(QIcon(str(Path(__file__).with_name('icon.svg'))))
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 16, 20, 16)
        title = QLabel('Your characters, one launcher')
        font = title.font()
        font.setPointSize(font.pointSize() + 5)
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)
        hint = QLabel('Press Play in Jagex Launcher or Bolt to save a character. Repeat for your other accounts, '
                      'then launch them here while their sessions remain valid.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        top = QHBoxLayout()
        self.capture_toggle = QCheckBox('Capture enabled')
        self.capture_toggle.setToolTip('Reads your running RuneLite clients and configured credential files.')
        self.capture_toggle.toggled.connect(self.toggle_capture)
        top.addWidget(self.capture_toggle)
        self.summary = QLabel('Loading saved characters...')
        top.addWidget(self.summary)
        top.addStretch()
        self.reload_button = QPushButton('Reload wallet')
        self.reload_button.clicked.connect(lambda: self.submit(self.service.load, 'Loading saved sessions...'))
        top.addWidget(self.reload_button)
        self.settings_button = QPushButton('Settings')
        self.settings_button.clicked.connect(self.open_settings)
        top.addWidget(self.settings_button)
        layout.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['Character', 'Jagex account', 'Captured', 'Last launched', 'Session'])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        for index, width in enumerate((185, 100, 120, 120, 260)):
            self.tree.setColumnWidth(index, width)
        self.tree.itemDoubleClicked.connect(lambda item, col: self.launch_ids([item.data(0, Qt.ItemDataRole.UserRole)]))
        layout.addWidget(self.tree)
        buttons = QHBoxLayout()
        self.launch_button = QPushButton('Launch selected')
        self.launch_button.clicked.connect(lambda: self.launch_ids(self.targets()))
        self.all_button = QPushButton('Launch all')
        self.all_button.clicked.connect(lambda: self.launch_ids([r['characterId'] for r in self.rows]))
        self.cancel_button = QPushButton('Cancel queued')
        self.cancel_button.clicked.connect(lambda: self.submit(self.service.cancel_queue))
        self.check_button = QPushButton('Check sessions')
        self.check_button.clicked.connect(lambda: self.submit(self.service.check, 'Checking saved sessions with Jagex...'))
        self.remove_button = QPushButton('Remove')
        self.remove_button.clicked.connect(self.remove_selected)
        for button in (self.launch_button, self.all_button, self.cancel_button, self.check_button, self.remove_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.controls = [self.tree, self.settings_button, self.capture_toggle, self.launch_button,
                         self.all_button, self.cancel_button, self.check_button, self.remove_button]
        self.statusBar().setSizeGripEnabled(False)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.submit(self.service.load, 'Loading saved sessions...')

    def set_controls(self):
        for widget in self.controls:
            widget.setEnabled(self.ready and not self.busy)
        self.reload_button.setEnabled(not self.busy)
        self.cancel_button.setEnabled(self.ready and not self.busy and bool(self.queue))

    def submit(self, operation, message=''):
        if self.busy or self.closed:
            return
        self.busy = True
        self.set_controls()
        if message:
            self.statusBar().showMessage(message)
        def work():
            try:
                result = operation() or ''
            except AppError as error:
                result = str(error)
            except OSError:
                result = 'Cannot access application data. Check disk space and file permissions, then retry.'
            except Exception:
                result = 'The operation failed. Reload the wallet and try again; no credential details are logged.'
            return self.service.snapshot(), result
        future = self.executor.submit(work)
        future.add_done_callback(lambda f: self.bridge.completed.emit(f.result()))

    def finished(self, result):
        snapshot, message = result
        self.busy = False
        self.ready = snapshot['ready']
        self.settings = snapshot['settings']
        self.queue = snapshot['queue']
        if self.rows != snapshot['accounts']:
            self.rows = snapshot['accounts']
            self.populate()
        self.capture_toggle.blockSignals(True)
        self.capture_toggle.setChecked(self.settings['captureEnabled'])
        self.capture_toggle.blockSignals(False)
        self.summary.setText(f'{len(self.rows)} saved | {len(self.queue)} queued')
        if message:
            self.statusBar().showMessage(message)
        elif not self.settings.get('executable') and not self.rows:
            self.statusBar().showMessage('Choose your RuneLite executable in Settings to enable launching.')
        self.set_controls()

    @staticmethod
    def format_time(value):
        try:
            return datetime.fromisoformat(value).astimezone().strftime('%d %b %H:%M')
        except ValueError:
            return '-'

    def populate(self):
        checked = {self.tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                   for i in range(self.tree.topLevelItemCount())
                   if self.tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked}
        selected = {item.data(0, Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems()}
        self.tree.clear()
        for row in self.rows:
            item = QTreeWidgetItem([row['label'], row['group'], self.format_time(row['capturedAt']),
                                   self.format_time(row['lastLaunched']), row['status']])
            item.setData(0, Qt.ItemDataRole.UserRole, row['characterId'])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, Qt.CheckState.Checked if row['characterId'] in checked else Qt.CheckState.Unchecked)
            self.tree.addTopLevelItem(item)
            item.setSelected(row['characterId'] in selected)

    def targets(self):
        checked = [self.tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                   for i in range(self.tree.topLevelItemCount())
                   if self.tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked]
        return checked or [item.data(0, Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems()]

    def launch_ids(self, ids):
        if not ids:
            self.statusBar().showMessage('Select or tick a character first.')
            return
        if not self.settings.get('executable'):
            self.open_settings()
            return
        self.submit(lambda: self.service.enqueue(ids))

    def tick(self):
        if self.ready and not self.busy:
            self.submit(self.service.tick)

    def toggle_capture(self, enabled):
        if self.ready and not self.busy:
            self.save_settings({**self.settings, 'captureEnabled': enabled})

    def save_settings(self, settings):
        self.submit(lambda: self.service.settings(settings), 'Saving settings...')

    def open_settings(self):
        self.timer.stop()
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.save_settings(dialog.values())
        self.timer.start()

    def remove_selected(self):
        ids = self.targets()
        if not ids:
            self.statusBar().showMessage('Select or tick a character first.')
            return
        self.timer.stop()
        answer = QMessageBox.question(self, 'Remove saved characters',
            f'Remove {len(ids)} saved character(s) and their wallet entries? Running clients will stay open.')
        if answer == QMessageBox.StandardButton.Yes:
            self.submit(lambda: self.service.remove(ids), 'Removing selected characters...')
        self.timer.start()

    def closeEvent(self, event):
        if self.busy:
            self.statusBar().showMessage('Finishing the current operation. Close the window again when it completes.')
            event.ignore()
            return
        self.closed = True
        self.timer.stop()
        self.executor.shutdown(wait=True)
        event.accept()


def run(store):
    app = QApplication.instance() or QApplication([])
    app.setApplicationName('RuneLite Multi')
    app.setDesktopFileName('runelite-multi-community')
    window = MainWindow(store)
    window.show()
    return app.exec()
