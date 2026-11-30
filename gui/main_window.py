"""Janela principal: status, indicadores, métricas, botões e prévia da webcam."""

from __future__ import annotations

import queue
import time
import tkinter as tk
from dataclasses import dataclass
from tkinter import messagebox, ttk
from typing import Callable, Optional

from core.state_machine import State
from core.worker import StatusSnapshot, WorkerEvent
from gui.camera_view import CameraView
from gui.styles import COLORS
from utils.logger import get_logger

log = get_logger("gui")

POLL_MS = 50
FLASH_SECONDS = 0.8

STATE_TEXT = {
    State.DISABLED: "Desativado",
    State.CALIBRATING: "Calibrando…",
    State.ARMED: "Armado",
    State.TRIGGERED: "Disparado",
    State.WAITING_FOR_NEUTRAL: "Aguardando posição neutra",
    State.NO_FACE: "Rosto não detectado",
    State.PAUSED: "Pausado",
}
STATE_COLOR = {
    State.DISABLED: COLORS["gray"],
    State.CALIBRATING: COLORS["blue"],
    State.ARMED: COLORS["green"],
    State.TRIGGERED: COLORS["accent"],
    State.WAITING_FOR_NEUTRAL: COLORS["amber"],
    State.NO_FACE: COLORS["red"],
    State.PAUSED: COLORS["gray"],
}


class UiBridge:
    """Ponte thread-safe: outras threads enfileiram funções; a thread do Tk as executa."""

    def __init__(self) -> None:
        self._queue: "queue.Queue[Callable[[], None]]" = queue.Queue()

    def post(self, function: Callable[[], None]) -> None:
        """Agenda ``function`` para rodar na thread principal."""
        self._queue.put(function)

    def pump(self) -> None:
        """Executa as funções pendentes (chamado pelo laço de atualização)."""
        while True:
            try:
                function = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                function()
            except Exception:  # noqa: BLE001
                log.exception("Erro ao executar ação agendada na interface")


@dataclass
class MainWindowActions:
    """Ações disparadas pelos botões (implementadas pela aplicação)."""

    start: Callable[[], None]
    toggle_pause: Callable[[], None]
    stop: Callable[[], None]
    recalibrate: Callable[[], None]
    test_key: Callable[[], None]
    open_settings: Callable[[], None]
    quit_app: Callable[[], None]
    set_preview: Callable[[bool], None]


class StatusDot(tk.Canvas):
    """Pequeno indicador circular colorido."""

    def __init__(self, master: tk.Misc, color: str = COLORS["gray"]) -> None:
        super().__init__(master, width=14, height=14, bg=COLORS["panel"], highlightthickness=0)
        self._oval = self.create_oval(2, 2, 12, 12, fill=color, outline="")
        self._color = color

    def set(self, color: str) -> None:
        """Muda a cor (só redesenha se mudou)."""
        if color != self._color:
            self._color = color
            self.itemconfigure(self._oval, fill=color)


class PitchMeter(tk.Canvas):
    """Barra do ângulo de abaixamento com marcas de retorno (azul) e ativação (vermelho)."""

    def __init__(self, master: tk.Misc, width: int = 280, height: int = 22) -> None:
        super().__init__(master, width=width, height=height, bg=COLORS["panel_alt"],
                         highlightthickness=0)
        self._meter_width, self._meter_height = width, height
        self._bar = self.create_rectangle(0, 0, 0, height, fill=COLORS["gray"], outline="")
        self._release = self.create_line(0, 0, 0, height, fill=COLORS["blue"], width=2)
        self._activation = self.create_line(0, 0, 0, height, fill=COLORS["red"], width=2)

    def update_value(self, delta: Optional[float], activation: float, release: float,
                     color: str) -> None:
        """Atualiza a barra; ``delta=None`` esvazia."""
        span = max(activation * 1.5, 1.0)

        def x_of(value: float) -> float:
            return self._meter_width * min(max(value, 0.0), span) / span

        self.coords(self._bar, 0, 0, x_of(delta) if delta is not None else 0, self._meter_height)
        self.itemconfigure(self._bar, fill=color)
        self.coords(self._release, x_of(release), 0, x_of(release), self._meter_height)
        self.coords(self._activation, x_of(activation), 0, x_of(activation), self._meter_height)


class MainWindow:
    """Constrói e atualiza a janela principal."""

    def __init__(self, root: tk.Tk, actions: MainWindowActions, bridge: UiBridge,
                 get_snapshot: Callable[[], StatusSnapshot],
                 get_preview: Callable[[], Optional[tuple]],
                 get_events: Callable[[], list[WorkerEvent]],
                 show_preview: bool, key_label: Callable[[], str]) -> None:
        self.root = root
        self.actions = actions
        self.bridge = bridge
        self._get_snapshot = get_snapshot
        self._get_preview = get_preview
        self._get_events = get_events
        self._key_label = key_label
        self._preview_var = tk.BooleanVar(value=show_preview)
        self._last_key_time: Optional[float] = None
        self._last_gesture_time: Optional[float] = None
        self._shown_fatal: Optional[str] = None
        self._info_text = ""
        self._info_until = 0.0
        self._event_handler: Optional[Callable[[WorkerEvent], None]] = None

        root.title("Clone Hero Head Star Power")
        root.minsize(560, 540)
        self._build()
        self._apply_preview_visibility()
        root.after(POLL_MS, self._poll)

    # ------------------------------------------------------------------
    def set_event_handler(self, handler: Callable[[WorkerEvent], None]) -> None:
        """Registra quem recebe os eventos do worker (notificações da bandeja, etc.)."""
        self._event_handler = handler

    def show_info(self, text: str, seconds: float = 4.0) -> None:
        """Mostra uma mensagem temporária na área de avisos."""
        self._info_text = text
        self._info_until = time.monotonic() + seconds

    def set_preview_visible(self, visible: bool) -> None:
        """Sincroniza o checkbox/visibilidade da prévia."""
        self._preview_var.set(visible)
        self._apply_preview_visibility()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = self.root
        outer = ttk.Frame(root, padding=14)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="Clone Hero Head Star Power", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Abaixe a cabeça para ativar o Star Power", style="Subtitle.TLabel"
                  ).pack(anchor="w", pady=(0, 10))

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="y")
        self._right = ttk.Frame(body)

        # --- Cartão de status ---
        card = ttk.Frame(left, style="Card.TFrame", padding=12)
        card.pack(fill="x")
        ttk.Label(card, text="STATUS", style="Section.TLabel").grid(row=0, column=0, sticky="w",
                                                                  columnspan=3)
        self._dots: dict[str, StatusDot] = {}
        self._values: dict[str, ttk.Label] = {}
        rows = [("camera", "Webcam"), ("face", "Rosto"), ("calibration", "Calibração"),
                ("system", "Sistema"), ("armed", "Armado"), ("gesture", "Gesto"),
                ("input", "Input enviado"), ("focus", "Foco")]
        for i, (key, label) in enumerate(rows, start=1):
            ttk.Label(card, text=label, style="Card.TLabel").grid(row=i, column=0, sticky="w", pady=3)
            dot = StatusDot(card)
            dot.grid(row=i, column=1, padx=8)
            value = ttk.Label(card, text="—", style="Value.TLabel", width=30)
            value.grid(row=i, column=2, sticky="w")
            self._dots[key], self._values[key] = dot, value

        # --- Cartão de métricas ---
        metrics = ttk.Frame(left, style="Card.TFrame", padding=12)
        metrics.pack(fill="x", pady=(10, 0))
        ttk.Label(metrics, text="MOVIMENTO DA CABEÇA", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w")
        self._meter = PitchMeter(metrics)
        self._meter.grid(row=1, column=0, columnspan=2, pady=(6, 2), sticky="w")
        ttk.Label(metrics, text="azul = retorno ao neutro · vermelho = ativação",
                  style="Muted.TLabel").grid(row=2, column=0, columnspan=2, sticky="w")
        self._metric_labels: dict[str, ttk.Label] = {}
        for i, (key, label) in enumerate([("pitch", "Δ Pitch (abaixar)"), ("yawroll", "Δ Yaw / Roll"),
                                          ("sens", "Sensibilidade"), ("perf", "FPS / latência")], start=3):
            ttk.Label(metrics, text=label, style="Card.TLabel").grid(row=i, column=0, sticky="w", pady=2)
            value = ttk.Label(metrics, text="—", style="Value.TLabel")
            value.grid(row=i, column=1, sticky="e", padx=(20, 0))
            self._metric_labels[key] = value

        # --- Botões ---
        buttons = ttk.Frame(left)
        buttons.pack(fill="x", pady=(10, 0))
        self._btn_start = ttk.Button(buttons, text="Iniciar monitoramento", style="Accent.TButton",
                                     command=self.actions.start)
        self._btn_pause = ttk.Button(buttons, text="Pausar", command=self.actions.toggle_pause)
        self._btn_stop = ttk.Button(buttons, text="Parar", command=self.actions.stop)
        self._btn_recal = ttk.Button(buttons, text="Recalibrar", command=self.actions.recalibrate)
        self._btn_test = ttk.Button(buttons, text="Testar tecla", command=self.actions.test_key)
        self._btn_settings = ttk.Button(buttons, text="Configurações", command=self.actions.open_settings)
        self._btn_quit = ttk.Button(buttons, text="Encerrar", style="Danger.TButton",
                                    command=self.actions.quit_app)
        grid = [(self._btn_start, 0, 0, 2), (self._btn_pause, 1, 0, 1), (self._btn_stop, 1, 1, 1),
                (self._btn_recal, 2, 0, 1), (self._btn_test, 2, 1, 1),
                (self._btn_settings, 3, 0, 1), (self._btn_quit, 3, 1, 1)]
        for widget, r, c, span in grid:
            widget.grid(row=r, column=c, columnspan=span, sticky="ew", padx=2, pady=2)
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)

        ttk.Checkbutton(left, text="Mostrar webcam (desligue durante o jogo para economizar CPU)",
                        variable=self._preview_var, command=self._on_preview_toggle,
                        style="Plain.TCheckbutton").pack(anchor="w", pady=(8, 0))

        # --- Prévia ---
        self._camera_view = CameraView(self._right)
        self._camera_view.pack(fill="both", expand=True)

        # --- Avisos ---
        self._warning = ttk.Label(outer, text="", style="Warn.TLabel", wraplength=520, justify="left")
        self._warning.pack(anchor="w", pady=(10, 0), fill="x")

    def _on_preview_toggle(self) -> None:
        self.actions.set_preview(self._preview_var.get())
        self._apply_preview_visibility()

    def _apply_preview_visibility(self) -> None:
        if self._preview_var.get():
            self._right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        else:
            self._right.pack_forget()
            self._camera_view.clear()

    # ------------------------------------------------------------------
    def _poll(self) -> None:
        try:
            self.bridge.pump()
            snapshot = self._get_snapshot()
            self._render(snapshot)
            for event in self._get_events():
                if self._event_handler is not None:
                    self._event_handler(event)
            if self._preview_var.get():
                preview = self._get_preview()
                if preview is not None:
                    self._camera_view.show_frame(*preview)
        except Exception:  # noqa: BLE001 - a interface nunca deve parar de atualizar
            log.exception("Erro ao atualizar a interface")
        finally:
            self.root.after(POLL_MS, self._poll)

    @staticmethod
    def _set(label: ttk.Label, text: str) -> None:
        if label.cget("text") != text:
            label.configure(text=text)

    def _render(self, s: StatusSnapshot) -> None:
        now = time.monotonic()
        state_color = STATE_COLOR.get(s.state, COLORS["gray"])

        # Webcam / rosto
        self._dots["camera"].set(COLORS["green"] if s.camera_ok else
                                 (COLORS["gray"] if s.state is State.DISABLED else COLORS["red"]))
        self._set(self._values["camera"], s.camera_message)
        face_active = s.state is not State.DISABLED and s.camera_ok
        self._dots["face"].set(COLORS["green"] if s.face_detected else
                               (COLORS["red"] if face_active else COLORS["gray"]))
        self._set(self._values["face"], "Detectado" if s.face_detected else
                  ("Não detectado" if face_active else "—"))

        # Calibração
        if s.state is State.CALIBRATING:
            self._dots["calibration"].set(COLORS["blue"])
            self._set(self._values["calibration"], f"Calibrando… {int(s.calibration_progress * 100)}%")
        elif s.calibrated:
            self._dots["calibration"].set(COLORS["green"])
            self._set(self._values["calibration"], "Concluída")
        else:
            self._dots["calibration"].set(COLORS["gray"])
            self._set(self._values["calibration"], "Pendente")

        # Sistema / armado
        self._dots["system"].set(state_color)
        self._set(self._values["system"], STATE_TEXT.get(s.state, s.state.value))
        self._dots["armed"].set(COLORS["green"] if s.armed else COLORS["gray"])
        self._set(self._values["armed"], "ARMADO" if s.armed else "DESARMADO")

        # Gesto
        gesture_recent = s.last_gesture_time is not None and now - s.last_gesture_time < FLASH_SECONDS
        if gesture_recent:
            self._dots["gesture"].set(COLORS["accent"])
            self._set(self._values["gesture"], "Gesto reconhecido!")
        elif s.blocked_reason:
            self._dots["gesture"].set(COLORS["amber"])
            self._set(self._values["gesture"], f"Ignorado: {s.blocked_reason}")
        elif s.gesture_active:
            self._dots["gesture"].set(COLORS["amber"])
            self._set(self._values["gesture"], "Movimento em andamento")
        else:
            self._dots["gesture"].set(COLORS["gray"])
            self._set(self._values["gesture"], "Aguardando")

        # Input
        key_recent = s.last_key_time is not None and now - s.last_key_time < FLASH_SECONDS
        self._dots["input"].set(COLORS["accent"] if key_recent else COLORS["gray"])
        self._set(self._values["input"],
                  f"{self._key_label()} enviado!" if key_recent else f"Total: {s.key_count}")

        # Foco
        focus_colors = {"Clone Hero em foco": COLORS["green"],
                        "Ignorado (envia sempre)": COLORS["amber"]}
        focus_color = focus_colors.get(s.focus_label, COLORS["red"]) if s.focus_label else COLORS["gray"]
        self._dots["focus"].set(focus_color)
        self._set(self._values["focus"], s.focus_label or "—")

        # Métricas
        meter_color = COLORS["accent"] if s.gesture_active else state_color
        self._meter.update_value(s.pitch_delta, s.activation_threshold, s.release_threshold, meter_color)
        self._set(self._metric_labels["pitch"],
                  f"{s.pitch_delta:+.1f}° / {s.activation_threshold:.1f}°" if s.pitch_delta is not None
                  else f"— / {s.activation_threshold:.1f}°")
        self._set(self._metric_labels["yawroll"],
                  f"{s.yaw_delta:+.0f}° / {s.roll_delta:+.0f}°" if s.yaw_delta is not None else "—")
        self._set(self._metric_labels["sens"], f"{s.sensitivity:.2f}×")
        self._set(self._metric_labels["perf"],
                  f"{s.fps:.0f} fps / {s.latency_ms:.0f} ms" if s.latency_ms is not None
                  else f"{s.fps:.0f} fps / —")

        # Botões
        disabled = s.state is State.DISABLED
        self._btn_start.state(["!disabled"] if disabled else ["disabled"])
        self._btn_stop.state(["disabled"] if disabled else ["!disabled"])
        self._btn_pause.state(["disabled"] if disabled or s.state is State.CALIBRATING else ["!disabled"])
        self._btn_recal.state(["disabled"] if disabled else ["!disabled"])
        self._set(self._btn_pause, "Retomar" if s.state is State.PAUSED else "Pausar")  # type: ignore[arg-type]

        self._render_warning(s)

    def _render_warning(self, s: StatusSnapshot) -> None:
        text, style = "", "Warn.TLabel"
        if s.fatal_error:
            text, style = s.fatal_error, "Error.TLabel"
            if s.fatal_error != self._shown_fatal:
                self._shown_fatal = s.fatal_error
                messagebox.showerror("Erro", s.fatal_error, parent=self.root)
        elif self._info_text and time.monotonic() < self._info_until:
            text, style = self._info_text, "Warn.TLabel"
        elif s.state is not State.DISABLED and not s.camera_ok:
            text, style = s.camera_message, "Error.TLabel"
        elif s.state in (State.ARMED, State.WAITING_FOR_NEUTRAL, State.NO_FACE, State.PAUSED) \
                and s.focus_message:
            text = s.focus_message
        elif s.state is State.CALIBRATING and s.calibration_message:
            text = s.calibration_message
        self._set(self._warning, text)
        if str(self._warning.cget("style")) != style:
            self._warning.configure(style=style)
