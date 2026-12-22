"""Regression tests. Run with: python -m unittest discover tests"""
import copy
import functools
import operator
import ctypes
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp())
os.environ["LOCALAPPDATA"] = str(TMP)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if not hasattr(ctypes, "windll"):
    ctypes.windll = mock.MagicMock()  # lets the tests run outside Windows
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

import config.app_config as app_config
import detections.linehandler as linehandler
import filehandler.fivem_live as fivem_live
import ui.i18n as i18n
import ui.qt_gui as gui

CONFIG = TMP / "app_config.json"
SESSION = TMP / "current-session.txt"
load_config, save_config = app_config.load_config, app_config.save_config
gui.load_config = lambda path=CONFIG: load_config(path)
gui.save_config = lambda config, path=CONFIG: save_config(config, path)
linehandler._play_sound = lambda *args, **kwargs: None
APP = QApplication.instance() or QApplication([])
APP.setQuitOnLastWindowClosed(False)


def make_config(**values):
    config = app_config.default_config()
    config.mention_name = "Bob"
    config.language = "en"  # the tests should not depend on the machine's display language
    config.fivem_session_path = str(SESSION)
    for detection in config.detections:
        detection.cooldown_seconds = 0
    for name, value in values.items():
        setattr(config, name, value)
    return config


def watch(config, action=lambda: None, **kwargs):
    """Run the watcher, perform action, stop it. Returns (log, still_running)."""
    log, stop = [], threading.Event()
    thread = threading.Thread(
        target=lambda: linehandler.main(config, logger=log.append, stop_event=stop, **kwargs), daemon=True
    )
    thread.start()
    time.sleep(1.2)
    action()
    time.sleep(1.5)
    stop.set()
    thread.join(5)
    return "\n".join(log), thread.is_alive()


class FakeReader:
    lines: list[str] = []

    def __init__(self, **_kwargs):
        pass

    def get_chat_lines(self):
        return list(self.lines)

    def close(self):
        pass


class WatcherTests(unittest.TestCase):
    def test_first_line_of_empty_session_alerts(self):
        SESSION.write_text("")
        log, running = watch(make_config(), lambda: SESSION.write_text("[12:00:01] Al: hey Bob\n"))
        self.assertIn("hey Bob", log)
        self.assertFalse(running)

    def test_half_written_line_does_not_replay_log(self):
        SESSION.write_text("[12:00:00] Al: old Bob\n[12:00:01] x: hi\n")

        def action():
            with SESSION.open("a") as handle:
                handle.write("[12:00:02] Al: hel")
                handle.flush()
                time.sleep(0.7)
                handle.write("lo Bob\n")

        log, _ = watch(make_config(), action)
        self.assertNotIn("old Bob", log)
        self.assertEqual(log.count("hello Bob"), 1)

    def test_live_alerts_and_stops(self):
        FakeReader.lines = []
        with mock.patch.object(fivem_live, "LiveNuiReader", FakeReader):
            log, running = watch(
                make_config(fivem_use_live_nui=True), lambda: FakeReader.lines.append("[12:00:01] Al: hey Bob")
            )
        self.assertIn("hey Bob", log)
        self.assertFalse(running)

    def test_live_replay(self):
        FakeReader.lines = ["[12:00:01] Al: hey Bob"]
        with mock.patch.object(fivem_live, "LiveNuiReader", FakeReader):
            log, _ = watch(make_config(fivem_use_live_nui=True), replay_last=1)
        self.assertIn("hey Bob", log)

    def test_long_cooldown_allows_first_alert_after_boot(self):
        config, log = make_config(), []
        for detection in config.detections:
            detection.cooldown_seconds = 3600
        with mock.patch.object(linehandler.time, "monotonic", return_value=100.0):
            linehandler.handle_line("[1:00:00] Al: Bob", config, logger=log.append, last_triggered={})
        self.assertTrue(log)


class LiveNuiTests(unittest.TestCase):
    """Snapshots the HUD can show around the pause menu (ESC) must not replay old chat."""

    HISTORY = [f"[12:00:{i:02d}] ** Se han reportado disparos en las inmediaciones de Vespucci {i}" for i in range(10)]

    def run_snapshots(self, snapshots):
        found, stop = [], threading.Event()
        remaining = list(snapshots)

        class SequenceReader(FakeReader):
            def get_chat_lines(self):
                if len(remaining) == 1:
                    stop.set()
                return list(remaining.pop(0)) if remaining else []

        with mock.patch.object(fivem_live, "LiveNuiReader", SequenceReader):
            found.extend(fivem_live.watch_fivem_live(poll_interval=0, stop_event=stop, logger=lambda _m: None))
        return found

    def test_chat_emptied_by_pause_menu_does_not_replay(self):
        self.assertEqual(self.run_snapshots([self.HISTORY, [], [], self.HISTORY]), [])

    def test_partial_then_full_chat_does_not_replay(self):
        self.assertEqual(self.run_snapshots([self.HISTORY, self.HISTORY[-3:], self.HISTORY]), [])

    def test_new_line_after_rebuild_alerts_once(self):
        new = "[12:01:00] ** Se han reportado disparos en las inmediaciones de Davis"
        found = self.run_snapshots([self.HISTORY, [], self.HISTORY[-3:], self.HISTORY + [new], self.HISTORY + [new]])
        self.assertEqual(found, [new])

    def test_cleared_chat_still_alerts(self):
        new = "[12:01:00] Al: hey Bob"
        self.assertEqual(self.run_snapshots([self.HISTORY, [new]]), [new])


class MentionTests(unittest.TestCase):
    def mention_matches(self, line):
        rule = next(d for d in make_config().detections if d.rule_type == "mention")
        return linehandler.explain_detection_match(rule, line, "Russo")[0]

    def test_own_radio_message_is_ignored(self):
        self.assertFalse(self.mention_matches("** [S: 6 | CH: SEB] Erik Russo says: Nothing? OK, thanks Art."))

    def test_own_say_message_is_ignored(self):
        self.assertFalse(self.mention_matches("[12:00:00] Erik Russo says: Poggers."))

    def test_mention_by_someone_else_on_radio_alerts(self):
        self.assertTrue(self.mention_matches("[12:00:00] ** [S: 6 | CH: SEB] Art Vale says: Thanks Russo."))

    def test_mention_by_someone_else_alerts(self):
        self.assertTrue(self.mention_matches("Art Vale says: Russo, you there?"))


class ConfigTests(unittest.TestCase):
    def test_corrupt_config_recovers(self):
        CONFIG.write_text('{"mention')
        self.assertTrue(load_config(CONFIG).detections)

    def test_removed_rules_stay_removed(self):
        CONFIG.write_text('{"detections": []}')
        self.assertEqual(load_config(CONFIG).detections, [])

    def test_old_ragemp_settings_are_dropped(self):
        CONFIG.write_text('{"chat_source": "ragemp", "storage_path": "x", "mention_name": "Bob"}')
        self.assertEqual(load_config(CONFIG).mention_name, "Bob")
        self.assertNotIn("ragemp", CONFIG.read_text())


class GuiTests(unittest.TestCase):
    def setUp(self):
        for name in ("warning", "information", "question"):
            patcher = mock.patch.object(QMessageBox, name, return_value=QMessageBox.Discard)
            patcher.start()
            self.addCleanup(patcher.stop)
        SESSION.write_text("[12:00:00] x\n")
        save_config(make_config(close_to_tray_on_close=False), CONFIG)
        self.window = gui.PlayerAssistWindow()
        self.window.show()
        self.addCleanup(self.window.close)

    def test_selection_survives_refresh(self):
        self.window.detection_list.setCurrentRow(1)
        self.window._populate_detection_list()
        self.assertEqual(self.window.detection_list.currentRow(), 1)

    def test_tray_mute_is_immediate(self):
        self.window._toggle_global_mute_from_tray()
        self.assertTrue(self.window.config.global_mute)

    def test_editor_stays_open_on_invalid_input(self):
        detection = copy.copy(self.window.config.detections[0])
        editor = gui.DetectionEditorDialog(detection, self.window.config, print, self.window)
        editor.show()
        editor.pattern_edit.setText("")
        editor.accept()
        self.assertTrue(editor.isVisible())
        editor.reject()

    def test_bad_import_keeps_config(self):
        bad = TMP / "bad.json"
        bad.write_text("[1]")
        before = CONFIG.read_text()
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(str(bad), "")):
            self.window.import_config()
        self.assertEqual(CONFIG.read_text(), before)

    def test_portable_updater_script(self):
        with mock.patch.object(gui.subprocess, "Popen"), mock.patch.object(self.window, "exit_app"):
            self.window._launch_portable_updater(str(TMP / "update.zip"))
        self.assertIn("${attempt}", (TMP / "apply_portable_update.ps1").read_text(encoding="utf-8-sig"))

    def test_watcher_restarts_and_stops_on_close(self):
        self.window.start()
        self.window.stop()
        deadline = time.time() + 5
        while self.window.worker_thread is not None and time.time() < deadline:
            APP.processEvents()
        self.window.start()
        thread = self.window.worker_thread
        self.assertIsNotNone(thread)
        self.window.close()
        self.assertTrue(thread.isFinished())

    def test_exit_while_hidden_quits(self):
        self.window.hide()
        QTimer.singleShot(100, self.window.exit_app)
        timeout = QTimer(singleShot=True)
        timeout.timeout.connect(lambda: APP.exit(7))
        timeout.start(5000)
        self.assertEqual(APP.exec(), 0)



def _tr_keys() -> set[str]:
    """Every literal text passed to tr() in the UI code."""
    import ast

    keys = set()
    for path in (Path(gui.__file__), Path(i18n.__file__)):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tr"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                keys.add(node.args[0].value)
    return keys


class I18nTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_every_text_is_translated_in_every_language(self):
        import re

        keys = _tr_keys() | set(i18n.QT_STANDARD_TEXTS)
        placeholders = lambda text: sorted(re.findall(r"\{[a-z_]*\}", text))
        for language, catalog in i18n.CATALOGS.items():
            if language == "en":
                continue
            with self.subTest(language=language):
                self.assertEqual(sorted(keys - catalog.keys()), [], "missing translations")
                self.assertEqual(sorted(catalog.keys() - keys), [], "translations no longer used")
                for key, text in catalog.items():
                    self.assertEqual(placeholders(key), placeholders(text), key)

    def test_system_locale_maps_to_supported_language(self):
        self.assertEqual(i18n.language_for_locale("es-MX"), "es")
        self.assertEqual(i18n.language_for_locale("pt_PT"), "pt-BR")
        self.assertEqual(i18n.language_for_locale("ro-RO"), "ro")
        self.assertEqual(i18n.language_for_locale("tr"), "tr")
        self.assertIsNone(i18n.language_for_locale("de-DE"))
        self.assertEqual(i18n.resolve_language("fr"), "fr")
        with mock.patch.object(i18n.QLocale, "system", return_value=i18n.QLocale("de_DE")):
            self.assertEqual(i18n.resolve_language("auto"), "en")
        with mock.patch.object(i18n.QLocale, "system", return_value=i18n.QLocale("tr_TR")):
            self.assertEqual(i18n.resolve_language("auto"), "tr")

    def test_standard_buttons_have_text_in_every_language(self):
        buttons = {
            QMessageBox.Yes: "&Yes", QMessageBox.No: "&No", QMessageBox.Save: "Save",
            QMessageBox.Discard: "Discard", QMessageBox.Cancel: "Cancel", QMessageBox.Ok: "OK",
        }
        for language in i18n.LANGUAGE_NAMES:
            with self.subTest(language=language):
                i18n.install(APP, language)
                box = QMessageBox()
                box.setStandardButtons(functools.reduce(operator.or_, buttons))
                for button, english in buttons.items():
                    expected = i18n.CATALOGS[language].get(english, english)
                    self.assertEqual(box.button(button).text().replace("&", ""), expected.replace("&", ""))

    def test_window_builds_in_every_language(self):
        SESSION.write_text("[12:00:00] x\n")
        for language in i18n.LANGUAGE_NAMES:
            with self.subTest(language=language):
                save_config(make_config(language=language, close_to_tray_on_close=False), CONFIG)
                window = gui.PlayerAssistWindow()
                try:
                    self.assertEqual(i18n.current_language(), language)
                    expected = i18n.CATALOGS[language].get("Start", "Start")
                    self.assertEqual(window.start_button.text(), expected)
                    window._populate_detection_list()
                    window.open_test_line_dialog = lambda: None
                    gui.TestLineDialog(window.config, window)._run_test()
                finally:
                    window._closing_for_exit = True
                    window.close()

    def test_qt_buttons_follow_the_language(self):
        from PySide6.QtWidgets import QDialogButtonBox

        i18n.install(APP, "es")
        box = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.assertEqual(box.button(QDialogButtonBox.Cancel).text(), "Cancelar")

    def test_settings_saves_language_and_offers_restart(self):
        save_config(make_config(close_to_tray_on_close=False), CONFIG)
        window = gui.PlayerAssistWindow()
        self.addCleanup(window.close)
        window._closing_for_exit = True

        def choose_french(dialog):
            dialog.language_combo.setCurrentIndex(dialog.language_combo.findData("fr"))
            return gui.QDialog.Accepted

        with mock.patch.object(gui.SettingsDialog, "exec", choose_french), mock.patch.object(
            QMessageBox, "question", return_value=QMessageBox.No
        ) as question:
            window.open_settings_dialog()
        self.assertEqual(load_config(CONFIG).language, "fr")
        question.assert_called_once()


if __name__ == "__main__":
    unittest.main()
