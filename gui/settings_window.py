"""Janela de configurações (abas Webcam, Detecção, Input e Interface).

Os campos são descritos por :class:`FieldSpec` e criados de forma genérica.
Ao salvar, cada valor passa por ``config.settings.sanitize_value`` (a mesma
validação usada ao carregar o JSON), de modo que a interface nunca grava
valores inválidos.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import messagebox, ttk
from typing import Any, Callable, Optional

from config.settings import Settings, sanitize_value
from gui.styles import COLORS
from utils.keymap import supported_key_names

RESOLUTIONS = ["320 x 240", "640 x 480", "800 x 600", "1280 x 720", "1920 x 1080"]
FOCUS_CHOICES = [("require_game", "Somente com o Clone Hero em foco (recomendado)"),
                 ("pause_other", "Pausar quando outro aplicativo estiver em foco"),
                 ("ignore", "Enviar sempre, independentemente da janela ativa")]
METHOD_CHOICES = [("scancode", "Scancode (recomendado para jogos)"),
                  ("virtual_key", "Virtual-key (alternativo)")]
LOG_CHOICES = [(level, level) for level in ("DEBUG", "INFO", "WARNING", "ERROR")]


@dataclass(frozen=True)
class FieldSpec:
    """Descrição de um campo de configuração."""

    name: str
    label: str
    kind: str  # int | float | scale | bool | choice | text | key | strlist
    minimum: float = 0.0
    maximum: float = 0.0
    step: float = 1.0
    choices: list[tuple[str, str]] = field(default_factory=list)
    hint: str = ""


TABS: dict[str, list[FieldSpec]] = {
    "Webcam": [
        FieldSpec("camera_index", "Câmera (índice)", "int", 0, 10, 1),
        FieldSpec("camera_fps", "FPS da câmera", "int", 5, 120, 5),
        FieldSpec("mirror_image", "Espelhar imagem", "bool"),
        FieldSpec("show_preview", "Mostrar prévia da webcam", "bool"),
        FieldSpec("exposure_auto", "Exposição automática", "bool"),
        FieldSpec("exposure_value", "Exposição manual (log2 s)", "float", -13, 0, 1,
                  hint="Só vale com exposição automática desligada; depende do driver."),
        FieldSpec("processing_width", "Largura de processamento (px)", "int", 160, 1280, 32,
                  hint="Menor = menos CPU."),
        FieldSpec("max_processing_fps", "FPS máximo de processamento", "int", 5, 120, 5),
    ],
    "Detecção": [
        FieldSpec("sensitivity", "Sensibilidade", "scale", 0.3, 3.0, 0.05,
                  hint="Maior = dispara com movimento menor."),
        FieldSpec("activation_angle", "Ângulo de ativação (°)", "float", 5, 40, 0.5),
        FieldSpec("return_angle", "Ângulo de retorno (°)", "float", 2, 30, 0.5,
                  hint="Deve ser menor que o de ativação."),
        FieldSpec("min_hold_ms", "Permanência mínima (ms)", "int", 0, 500, 10),
        FieldSpec("cooldown_ms", "Cooldown (ms)", "int", 100, 5000, 50),
        FieldSpec("smoothing", "Suavização", "scale", 0.0, 0.9, 0.05),
        FieldSpec("confirm_frames", "Frames de confirmação", "int", 1, 10, 1),
        FieldSpec("rearm_frames", "Frames no neutro para rearmar", "int", 1, 30, 1),
        FieldSpec("max_yaw_deviation", "Yaw máximo permitido (°)", "float", 5, 90, 1),
        FieldSpec("max_roll_deviation", "Roll máximo permitido (°)", "float", 5, 90, 1),
        FieldSpec("max_scale_change", "Variação máx. de distância", "float", 0.05, 1.0, 0.05),
        FieldSpec("min_ratio_delta", "Confirmação do nariz (mín.)", "float", 0.0, 0.2, 0.005),
        FieldSpec("max_jump_deg", "Salto máx. entre frames (°)", "float", 5, 90, 1),
        FieldSpec("max_gesture_onset_ms", "Duração máx. do início (ms)", "int", 200, 5000, 100),
        FieldSpec("no_face_grace_ms", "Tolerância sem rosto (ms)", "int", 0, 2000, 50),
        FieldSpec("calibration_seconds", "Duração da calibração (s)", "float", 0.5, 10, 0.5),
        FieldSpec("calibration_frames", "Frames de calibração", "int", 10, 300, 5),
        FieldSpec("calibration_max_std", "Estabilidade da calibração (°)", "float", 0.5, 15, 0.5),
        FieldSpec("invert_pitch", "Inverter sinal do pitch (diagnóstico)", "bool"),
    ],
    "Input": [
        FieldSpec("key_name", "Tecla de acionamento", "key"),
        FieldSpec("key_method", "Método de envio", "choice", choices=METHOD_CHOICES),
        FieldSpec("key_hold_ms", "Duração do toque (ms)", "int", 5, 200, 5),
        FieldSpec("test_delay_seconds", "Atraso do teste (s)", "float", 0, 15, 1,
                  hint="Tempo para você focar o Clone Hero antes do teste."),
        FieldSpec("focus_mode", "Controle de foco", "choice", choices=FOCUS_CHOICES),
        FieldSpec("game_process_names", "Processos do jogo (vírgula)", "strlist"),
        FieldSpec("game_window_title", "Título da janela do jogo", "text"),
        FieldSpec("enable_hotkeys", "Ativar atalhos globais", "bool"),
        FieldSpec("hotkey_recalibrate", "Atalho: recalibrar", "text",
                  hint="Formato: <ctrl>+<alt>+r"),
        FieldSpec("hotkey_toggle_pause", "Atalho: pausar/retomar", "text"),
        FieldSpec("hotkey_emergency_stop", "Atalho: parada de emergência", "text"),
    ],
    "Interface": [
        FieldSpec("minimize_to_tray", "Minimizar para a bandeja", "bool"),
        FieldSpec("start_with_windows", "Iniciar com o Windows (pede confirmação)", "bool"),
        FieldSpec("show_notifications", "Exibir notificações", "bool"),
        FieldSpec("auto_start_monitoring", "Iniciar monitoramento ao abrir", "bool"),
        FieldSpec("log_level", "Nível de log", "choice", choices=LOG_CHOICES),
    ],
}


class SettingsWindow(tk.Toplevel):
    """Janela modal de configurações."""

    def __init__(self, master: tk.Misc, settings: Settings, *,
                 on_save: Callable[[Settings], bool],
                 on_test_key: Callable[[str], None],
                 detect_cameras: Callable[[], list[int]]) -> None:
        super().__init__(master)
        self.title("Configurações")
        self.configure(bg=COLORS["bg"])
        self.transient(master)
        self.resizable(False, False)
        self._on_save = on_save
        self._on_test_key = on_test_key
        self._detect_cameras = detect_cameras
        self._vars: dict[str, tk.Variable] = {}
        self._specs: dict[str, FieldSpec] = {}
        self._resolution_var = tk.StringVar()
        self._camera_combo: Optional[ttk.Combobox] = None
        self._scale_labels: dict[str, ttk.Label] = {}
        self._detect_button: Optional[ttk.Button] = None
        self._camera_queue: "queue.Queue[list[int]]" = queue.Queue()
        self._base = settings

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        for title, specs in TABS.items():
            frame = ttk.Frame(notebook, style="Card.TFrame", padding=12)
            notebook.add(frame, text=title)
            self._build_tab(frame, title, specs)

        buttons = ttk.Frame(self, padding=10)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Restaurar padrão", command=self._restore_defaults).pack(side="left")
        ttk.Button(buttons, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Salvar", style="Accent.TButton", command=self._save).pack(
            side="right", padx=6)

        self._load(settings)
        self.grab_set()
        self.focus_set()

    # -- construção -----------------------------------------------------
    def _build_tab(self, frame: ttk.Frame, title: str, specs: list[FieldSpec]) -> None:
        columns = 2 if len(specs) > 10 else 1
        row_base = 0
        if title == "Webcam":
            self._build_camera_extras(frame)
            row_base = 2
        for index, spec in enumerate(specs):
            col_block, row = divmod(index, (len(specs) + columns - 1) // columns)
            self._specs[spec.name] = spec
            self._add_field(frame, spec, row + row_base, col_block * 3)
        if title == "Input":
            ttk.Button(frame, text="Testar tecla agora", command=self._test_key).grid(
                row=len(specs) + 1, column=0, columnspan=2, sticky="w", pady=(10, 0))
            ttk.Label(frame, text="O teste envia a tecla após o atraso configurado; foque o Clone Hero "
                                  "(ou um editor de texto) para vê-la.", style="Muted.TLabel",
                      wraplength=420).grid(row=len(specs) + 2, column=0, columnspan=4, sticky="w")

    def _build_camera_extras(self, frame: ttk.Frame) -> None:
        ttk.Label(frame, text="Resolução", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Combobox(frame, textvariable=self._resolution_var, values=RESOLUTIONS, width=14).grid(
            row=0, column=1, sticky="w", padx=8)
        self._detect_button = ttk.Button(frame, text="Detectar câmeras", command=self._start_detection)
        self._detect_button.grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 8))

    def _add_field(self, frame: ttk.Frame, spec: FieldSpec, row: int, col: int) -> None:
        ttk.Label(frame, text=spec.label, style="Card.TLabel").grid(row=row, column=col, sticky="w",
                                                                  pady=3, padx=(0, 6))
        widget: tk.Widget
        var: tk.Variable
        if spec.kind == "bool":
            var = tk.BooleanVar()
            widget = ttk.Checkbutton(frame, variable=var)
        elif spec.kind == "scale":
            var = tk.DoubleVar()
            holder = ttk.Frame(frame, style="Card.TFrame")
            value_label = ttk.Label(holder, text="", style="Value.TLabel", width=5)
            self._scale_labels[spec.name] = value_label
            ttk.Scale(holder, from_=spec.minimum, to=spec.maximum, variable=var, length=130,
                      command=lambda _v, v=var, lab=value_label: lab.configure(text=f"{v.get():.2f}")
                      ).pack(side="left")
            value_label.pack(side="left", padx=4)
            widget = holder
        elif spec.kind == "choice":
            var = tk.StringVar()
            width = max(len(label) for _value, label in spec.choices) + 2
            widget = ttk.Combobox(frame, textvariable=var, state="readonly", width=width,
                                  values=[label for _value, label in spec.choices])
        elif spec.kind == "key":
            var = tk.StringVar()
            widget = ttk.Combobox(frame, textvariable=var, values=supported_key_names(), width=10)
        elif spec.kind in ("int", "float"):
            var = tk.StringVar()
            if spec.name == "camera_index":
                widget = ttk.Combobox(frame, textvariable=var, values=["0", "1", "2", "3"], width=8)
                self._camera_combo = widget
            else:
                widget = ttk.Spinbox(frame, from_=spec.minimum, to=spec.maximum,
                                     increment=spec.step, textvariable=var, width=10)
        else:  # text / strlist
            var = tk.StringVar()
            widget = ttk.Entry(frame, textvariable=var, width=26)
        self._vars[spec.name] = var
        widget.grid(row=row, column=col + 1, sticky="w", pady=3)
        if spec.hint:
            self._attach_hint(widget, spec.hint)

    def _attach_hint(self, widget: tk.Widget, text: str) -> None:
        tip: dict[str, Optional[tk.Toplevel]] = {"w": None}

        def show(_event: Any) -> None:
            if tip["w"] is not None:
                return
            window = tk.Toplevel(widget)
            window.wm_overrideredirect(True)
            window.wm_geometry(f"+{widget.winfo_rootx() + 10}+{widget.winfo_rooty() + 26}")
            tk.Label(window, text=text, bg=COLORS["panel_alt"], fg=COLORS["text"], padx=6, pady=3,
                     wraplength=260, justify="left").pack()
            tip["w"] = window

        def hide(_event: Any) -> None:
            if tip["w"] is not None:
                tip["w"].destroy()
                tip["w"] = None

        widget.bind("<Enter>", show)
        widget.bind("<Leave>", hide)

    # -- carregar / coletar ---------------------------------------------
    def _load(self, settings: Settings) -> None:
        data = settings.to_dict()
        self._resolution_var.set(f"{settings.camera_width} x {settings.camera_height}")
        for name, spec in self._specs.items():
            value = data[name]
            var = self._vars[name]
            if spec.kind == "choice":
                label = next((lab for val, lab in spec.choices if val == value), str(value))
                var.set(label)
            elif spec.kind == "strlist":
                var.set(", ".join(value))
            elif spec.kind == "scale":
                var.set(float(value))
                self._scale_labels[name].configure(text=f"{float(value):.2f}")
            else:
                var.set(value)

    def _collect(self) -> tuple[Optional[Settings], list[str]]:
        errors: list[str] = []
        values: dict[str, Any] = {}
        for name, spec in self._specs.items():
            raw = self._vars[name].get()
            try:
                if spec.kind == "choice":
                    raw = next(val for val, lab in spec.choices if lab == raw)
                elif spec.kind == "strlist":
                    raw = [part.strip() for part in str(raw).split(",") if part.strip()]
                elif spec.kind == "scale":
                    raw = round(float(raw), 2)
                elif spec.kind == "int":
                    raw = int(float(str(raw).replace(",", ".")))
                elif spec.kind == "float":
                    raw = float(str(raw).replace(",", "."))
                values[name] = sanitize_value(name, raw)
            except (ValueError, StopIteration) as exc:
                errors.append(f"{spec.label}: {exc}")
        try:
            width_text, height_text = self._resolution_var.get().lower().replace("x", " ").split()
            values["camera_width"] = sanitize_value("camera_width", int(width_text))
            values["camera_height"] = sanitize_value("camera_height", int(height_text))
        except ValueError as exc:
            errors.append(f"Resolução: formato esperado '640 x 480' ({exc})")
        if errors:
            return None, errors
        merged = self._base.to_dict()
        merged.update(values)
        candidate = Settings(**merged)
        errors.extend(candidate.validate_cross())
        return (candidate if not errors else None), errors

    # -- ações ----------------------------------------------------------
    def _save(self) -> None:
        settings, errors = self._collect()
        if settings is None:
            messagebox.showerror("Configurações inválidas", "\n".join(errors), parent=self)
            return
        if self._on_save(settings):
            self.destroy()

    def _restore_defaults(self) -> None:
        if messagebox.askyesno("Restaurar padrão", "Restaurar todos os valores para o padrão?\n"
                               "(As alterações só são gravadas ao clicar em Salvar.)", parent=self):
            self._load(Settings())

    def _test_key(self) -> None:
        try:
            key = sanitize_value("key_name", self._vars["key_name"].get())
        except ValueError as exc:
            messagebox.showerror("Tecla inválida", str(exc), parent=self)
            return
        self._on_test_key(key)

    def _start_detection(self) -> None:
        if self._detect_button is None:
            return
        self._detect_button.state(["disabled"])
        self._detect_button.configure(text="Procurando…")
        threading.Thread(target=lambda: self._camera_queue.put(self._safe_detect()),
                         name="camera-probe", daemon=True).start()
        self.after(200, self._poll_detection)

    def _safe_detect(self) -> list[int]:
        try:
            return self._detect_cameras()
        except Exception:  # noqa: BLE001
            return []

    def _poll_detection(self) -> None:
        try:
            found = self._camera_queue.get_nowait()
        except queue.Empty:
            self.after(200, self._poll_detection)
            return
        if self._detect_button is not None:
            self._detect_button.state(["!disabled"])
            self._detect_button.configure(text="Detectar câmeras")
        if self._camera_combo is not None:
            self._camera_combo.configure(values=[str(i) for i in found] or ["0"])
        if found:
            messagebox.showinfo("Câmeras", "Índices encontrados: " + ", ".join(map(str, found)),
                                parent=self)
        else:
            messagebox.showwarning("Câmeras", "Nenhuma câmera encontrada.", parent=self)
