"""Composição da aplicação: liga worker, teclado, atalhos, bandeja e interface."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox
from typing import Optional

from config.settings import Settings, SettingsManager
from core import autostart
from core.camera import list_cameras
from core.game_detector import GameDetector
from core.hotkeys import GlobalHotkeys
from core.keyboard_controller import KeyboardController
from core.worker import MonitorWorker, WorkerEvent
from gui.main_window import MainWindow, MainWindowActions, UiBridge
from gui.settings_window import SettingsWindow
from gui.styles import apply_style
from gui.tray import TrayController, create_icon_image, tray_available
from utils import logger, paths
from utils.logger import get_logger

log = get_logger("app")

NOTIFY_KINDS = {"calibrated", "camera_error", "fatal", "input_error"}


class Application:
    """Dono do ciclo de vida de todos os componentes."""

    def __init__(self, manager: SettingsManager, settings: Settings, *,
                 start_monitoring: bool = False, start_minimized: bool = False) -> None:
        self.manager = manager
        self.settings = settings
        self._start_monitoring = start_monitoring
        self._start_minimized = start_minimized
        self._closing = False
        self._settings_window: Optional[SettingsWindow] = None

        self.root = tk.Tk()
        apply_style(self.root)
        self._icon_photo = None
        self._set_window_icon()
        self.bridge = UiBridge()

        self.game = GameDetector(settings.game_process_names, settings.game_window_title)
        self.keyboard = KeyboardController(None, settings.key_name, settings.key_hold_ms,
                                          settings.key_method)
        self.worker = MonitorWorker(settings.copy(), self.keyboard, self.game)
        self.hotkeys = GlobalHotkeys()
        self.tray: Optional[TrayController] = None

        actions = MainWindowActions(
            start=self.worker.start_monitoring,
            toggle_pause=self.worker.toggle_pause,
            stop=self.worker.disable,
            recalibrate=self.worker.recalibrate,
            test_key=lambda: self.test_key(None),
            open_settings=self.open_settings,
            quit_app=self.quit,
            set_preview=self._set_preview,
        )
        self.window = MainWindow(
            self.root, actions, self.bridge, lambda: self.worker.snapshot, self.worker.get_preview,
            self._drain_events, settings.show_preview, lambda: self.keyboard.key_name.upper())
        self.window.set_event_handler(self._on_event)

        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.bind("<Unmap>", self._on_unmap)

    # ------------------------------------------------------------------
    def run(self) -> int:
        """Inicia tudo e entra no laço do Tkinter."""
        log.info("Iniciando interface")
        self.worker.start()
        self._setup_hotkeys()
        self._setup_tray()
        if paths.find_model() is None:
            self.window.show_info("Modelo face_landmarker.task não encontrado. Veja models/README.md "
                                  "ou execute scripts\\setup.bat.", seconds=15)
        for warning in self.manager.warnings:
            log.warning("Aviso de configuração: %s", warning)
        if self.manager.warnings:
            self.root.after(400, lambda: messagebox.showwarning(
                "Configurações", "\n".join(self.manager.warnings[:6]), parent=self.root))
        if self._start_monitoring or self.settings.auto_start_monitoring:
            self.worker.start_monitoring()
        if self._start_minimized:
            self._hide_to_tray_or_iconify()
        try:
            self.root.mainloop()
        finally:
            self._shutdown()
        return 0

    # -- ações ----------------------------------------------------------
    def quit(self) -> None:
        """Encerra o programa com segurança (idempotente)."""
        if self._closing:
            return
        self._closing = True
        log.info("Encerrando a aplicação")
        self._shutdown()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _shutdown(self) -> None:
        self.hotkeys.stop()
        if self.tray is not None:
            self.tray.stop()
        self.worker.shutdown()
        self.keyboard.wait_idle(1.0)
        self.keyboard.release_all()

    def _emergency_stop(self) -> None:
        log.warning("Parada de emergência acionada")
        self.worker.disable()
        self.keyboard.release_all()
        self.bridge.post(lambda: self.window.show_info("Parada de emergência: monitoramento desativado."))

    def _set_preview(self, enabled: bool) -> None:
        previous = self.settings
        self.settings = previous.copy()
        self.settings.show_preview = enabled
        self.worker.set_preview(enabled)
        try:
            self.manager.save(self.settings, previous)
        except OSError:
            log.warning("Não foi possível salvar a opção de prévia", exc_info=True)

    def test_key(self, key_name: Optional[str]) -> None:
        """Envia a tecla após um atraso (para dar tempo de focar o jogo)."""
        s = self.settings
        key = key_name or s.key_name
        delay = s.test_delay_seconds
        controller = KeyboardController(None, key, s.key_hold_ms, s.key_method,
                                        on_result=lambda ok, msg: self.bridge.post(
                                            lambda: self.window.show_info(msg, 5)))
        self.window.show_info(f"Enviando '{key.upper()}' em {delay:.0f} s… foque o Clone Hero.", delay + 1)
        log.info("Teste de tecla '%s' agendado em %.1f s", key, delay)

        def run() -> None:
            time.sleep(delay)
            controller.tap(blocking=True)

        threading.Thread(target=run, name="key-test", daemon=True).start()

    def detect_cameras(self) -> list[int]:
        """Sonda câmeras (rodado em thread pela janela de configurações)."""
        skip = self.settings.camera_index if self.worker.snapshot.camera_ok else None
        return list_cameras(5, skip)

    def open_settings(self) -> None:
        """Abre a janela de configurações (uma por vez)."""
        if self._settings_window is not None and self._settings_window.winfo_exists():
            self._settings_window.lift()
            return
        self._settings_window = SettingsWindow(
            self.root, self.settings, on_save=self.apply_settings,
            on_test_key=self.test_key, detect_cameras=self.detect_cameras)

    def apply_settings(self, new: Settings) -> bool:
        """Valida efeitos colaterais, salva em disco e aplica em tempo de execução."""
        old = self.settings
        new = self._resolve_autostart(new)
        try:
            self.manager.save(new, old)
        except OSError as exc:
            messagebox.showerror("Erro", f"Não foi possível salvar as configurações:\n{exc}",
                                 parent=self.root)
            return False
        self.settings = new
        logger.set_level(new.log_level)
        self.worker.apply_settings(new)
        self.window.set_preview_visible(new.show_preview)
        self._setup_hotkeys()
        self._setup_tray()
        return True

    def _resolve_autostart(self, new: Settings) -> Settings:
        """Altera o registro **somente** após confirmação explícita do usuário."""
        if not autostart.is_supported():
            new.start_with_windows = False
            return new
        try:
            current = autostart.is_enabled()
        except autostart.AutostartError as exc:
            log.warning("Não foi possível ler o estado da inicialização: %s", exc)
            return new
        if new.start_with_windows == current:
            return new
        action = "adicionar" if new.start_with_windows else "remover"
        agree = messagebox.askyesno(
            "Inicialização com o Windows",
            f"Deseja {action} o programa da inicialização do Windows?\n\n"
            "Isso altera a chave do usuário atual:\n"
            "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\n"
            "(não exige administrador e pode ser desfeito aqui a qualquer momento).",
            parent=self.root)
        if agree:
            try:
                autostart.enable() if new.start_with_windows else autostart.disable()
                return new
            except autostart.AutostartError as exc:
                messagebox.showerror("Inicialização com o Windows", str(exc), parent=self.root)
        new.start_with_windows = current
        return new

    # -- atalhos / bandeja ---------------------------------------------
    def _setup_hotkeys(self) -> None:
        s = self.settings
        if not s.enable_hotkeys:
            self.hotkeys.stop()
            return
        mapping = {
            s.hotkey_recalibrate: self.worker.recalibrate,
            s.hotkey_toggle_pause: self.worker.toggle_pause,
            s.hotkey_emergency_stop: self._emergency_stop,
        }
        if not self.hotkeys.start(mapping):
            self.bridge.post(lambda: self.window.show_info(
                self.hotkeys.error or "Atalhos globais indisponíveis.", 8))

    def _setup_tray(self) -> None:
        want = self.settings.minimize_to_tray or self.settings.show_notifications
        if want and self.tray is None and tray_available():
            post = self.bridge.post
            self.tray = TrayController("Clone Hero Head Star Power", {
                "show": lambda: post(self._show_window),
                "start": lambda: post(self.worker.start_monitoring),
                "toggle_pause": lambda: post(self.worker.toggle_pause),
                "recalibrate": lambda: post(self.worker.recalibrate),
                "stop": lambda: post(self.worker.disable),
                "quit": lambda: post(self.quit),
            })
            if not self.tray.start():
                self.tray = None
        elif not want and self.tray is not None:
            self.tray.stop()
            self.tray = None

    def _show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _hide_to_tray_or_iconify(self) -> None:
        if self.tray is not None and self.tray.running and self.settings.minimize_to_tray:
            self.root.withdraw()
        else:
            self.root.iconify()

    def _on_unmap(self, event: tk.Event) -> None:
        if event.widget is self.root and self.root.state() == "iconic" \
                and self.settings.minimize_to_tray and self.tray is not None and self.tray.running:
            self.root.withdraw()

    # -- eventos do worker ----------------------------------------------
    def _drain_events(self) -> list[WorkerEvent]:
        events: list[WorkerEvent] = []
        while len(events) < 50:
            try:
                events.append(self.worker.events.get_nowait())
            except queue.Empty:
                break
        return events

    def _on_event(self, event: WorkerEvent) -> None:
        if self.settings.show_notifications and event.kind in NOTIFY_KINDS and self.tray is not None:
            self.tray.notify(event.message)

    # -- utilidades -----------------------------------------------------
    def _set_window_icon(self) -> None:
        try:
            from PIL import ImageTk

            self._icon_photo = ImageTk.PhotoImage(create_icon_image(64))
            self.root.iconphoto(True, self._icon_photo)
        except Exception:  # noqa: BLE001 - ícone é cosmético
            log.debug("Não foi possível definir o ícone da janela", exc_info=True)
