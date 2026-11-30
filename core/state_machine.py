"""Máquina de estados que decide *quando* a tecla pode ser enviada.

Estados e transições principais::

    DISABLED --start--> CALIBRATING --calibração ok--> ARMED
    ARMED --gesto confirmado--> TRIGGERED --(próximo frame)--> WAITING_FOR_NEUTRAL
    WAITING_FOR_NEUTRAL --retorno ao neutro + cooldown--> ARMED
    ARMED/WAITING --rosto perdido (> tolerância)--> NO_FACE --rosto volta--> WAITING_FOR_NEUTRAL
    qualquer --pausa--> PAUSED --retomar--> WAITING_FOR_NEUTRAL
    qualquer --desativar--> DISABLED

Garantias de segurança (cobertas por testes):

* nunca dispara fora de ``ARMED``;
* nunca dispara sem rosto, em calibração, pausado ou desativado;
* após disparar, só rearma depois de voltar ao neutro (histerese) e do cooldown;
* após perder o rosto ou retomar da pausa, exige retorno ao neutro antes de rearmar.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional

from config.settings import Settings
from core.gesture_detector import GestureResult
from utils.logger import get_logger

log = get_logger("state")


class State(Enum):
    """Estados do sistema."""

    DISABLED = "DISABLED"
    CALIBRATING = "CALIBRATING"
    ARMED = "ARMED"
    TRIGGERED = "TRIGGERED"
    WAITING_FOR_NEUTRAL = "WAITING_FOR_NEUTRAL"
    NO_FACE = "NO_FACE"
    PAUSED = "PAUSED"


class StepOutcome(Enum):
    """Resultado de um passo da máquina."""

    NONE = "none"
    FIRED = "fired"            # a tecla deve ser enviada agora
    SUPPRESSED = "suppressed"  # gesto válido, mas envio bloqueado (foco, etc.)


@dataclass(frozen=True)
class StateMachineConfig:
    """Parâmetros temporais da máquina de estados."""

    cooldown_s: float = 0.8
    rearm_frames: int = 3
    no_face_grace_s: float = 0.25

    @classmethod
    def from_settings(cls, s: Settings) -> "StateMachineConfig":
        """Constrói a partir das configurações."""
        return cls(cooldown_s=s.cooldown_ms / 1000.0, rearm_frames=s.rearm_frames,
                   no_face_grace_s=s.no_face_grace_ms / 1000.0)


class StateMachine:
    """Controla estados, cooldown e rearme."""

    def __init__(self, config: StateMachineConfig,
                 on_transition: Optional[Callable[[State, State, str], None]] = None) -> None:
        self.config = config
        self._on_transition = on_transition
        self.state = State.DISABLED
        self.transitions: deque[tuple[State, State, str]] = deque(maxlen=100)
        self._pause_reasons: set[str] = set()
        self._calibrated = False
        self._last_fire = float("-inf")
        self._neutral_count = 0
        self._face_lost_since: Optional[float] = None
        self.fire_count = 0
        self.suppressed_count = 0

    # -- propriedades ---------------------------------------------------
    @property
    def is_armed(self) -> bool:
        """``True`` quando um gesto confirmado dispararia a tecla."""
        return self.state is State.ARMED

    @property
    def is_active(self) -> bool:
        """``True`` quando o monitoramento está em andamento (não desativado/pausado)."""
        return self.state not in (State.DISABLED, State.PAUSED)

    def set_config(self, config: StateMachineConfig) -> None:
        """Atualiza tempos sem alterar o estado."""
        self.config = config

    # -- comandos -------------------------------------------------------
    def start(self) -> None:
        """Inicia o monitoramento (sempre passa por calibração)."""
        self._pause_reasons.clear()
        self._calibrated = False
        self._go(State.CALIBRATING, "início do monitoramento")

    def disable(self, reason: str = "desativado") -> None:
        """Desativa o sistema imediatamente."""
        self._pause_reasons.clear()
        self._calibrated = False
        self._go(State.DISABLED, reason)

    def recalibrate(self) -> bool:
        """Reinicia a calibração. Retorna ``False`` se o sistema estiver desativado."""
        if self.state is State.DISABLED:
            return False
        self._pause_reasons.clear()
        self._calibrated = False
        self._go(State.CALIBRATING, "recalibração")
        return True

    def calibration_complete(self) -> None:
        """Marca a calibração como concluída e arma o sistema."""
        if self.state is not State.CALIBRATING:
            return
        self._calibrated = True
        self._neutral_count = 0
        self._go(State.ARMED, "calibração concluída")

    def pause(self, reason: str = "user") -> None:
        """Pausa o monitoramento (``reason`` permite pausas independentes: usuário e foco)."""
        if self.state in (State.DISABLED, State.CALIBRATING):
            return
        self._pause_reasons.add(reason)
        self._go(State.PAUSED, f"pausa ({reason})")

    def resume(self, reason: str = "user") -> None:
        """Retoma após pausa; exige retorno ao neutro antes de rearmar."""
        self._pause_reasons.discard(reason)
        if self.state is State.PAUSED and not self._pause_reasons:
            self._neutral_count = 0
            self._face_lost_since = None
            self._go(State.WAITING_FOR_NEUTRAL if self._calibrated else State.CALIBRATING,
                     f"retomada ({reason})")

    def is_paused_by(self, reason: str) -> bool:
        """Indica se há uma pausa ativa pelo motivo informado."""
        return reason in self._pause_reasons

    # -- avanço por frame ----------------------------------------------
    def update(self, result: GestureResult, now: float, can_fire: bool = True) -> StepOutcome:
        """Avança a máquina com o resultado do frame.

        Args:
            result: análise do detector de gesto.
            now: tempo monotônico em segundos.
            can_fire: ``False`` quando uma política externa (foco da janela)
                proíbe o envio; o gesto confirmado é então descartado.
        """
        if self.state in (State.DISABLED, State.CALIBRATING, State.PAUSED):
            return StepOutcome.NONE

        if self.state is State.TRIGGERED:
            self._neutral_count = 0
            self._go(State.WAITING_FOR_NEUTRAL, "aguardando retorno ao neutro")

        # --- tratamento de rosto ---
        if not result.valid:
            if self._face_lost_since is None:
                self._face_lost_since = now
            if self.state is not State.NO_FACE and \
                    (now - self._face_lost_since) >= self.config.no_face_grace_s:
                self._go(State.NO_FACE, "rosto perdido")
            return StepOutcome.NONE
        self._face_lost_since = None
        if self.state is State.NO_FACE:
            self._neutral_count = 0
            self._go(State.WAITING_FOR_NEUTRAL, "rosto recuperado")

        # --- armado: decide disparo ---
        if self.state is State.ARMED:
            if result.confirmed and (now - self._last_fire) >= self.config.cooldown_s:
                if not can_fire:
                    self.suppressed_count += 1
                    self._neutral_count = 0
                    self._go(State.WAITING_FOR_NEUTRAL, "gesto descartado: envio bloqueado")
                    return StepOutcome.SUPPRESSED
                self._last_fire = now
                self.fire_count += 1
                self._go(State.TRIGGERED, "gesto confirmado")
                return StepOutcome.FIRED
            return StepOutcome.NONE

        # --- aguardando neutro: histerese + cooldown ---
        if self.state is State.WAITING_FOR_NEUTRAL:
            self._neutral_count = self._neutral_count + 1 if result.below_release else 0
            if (self._neutral_count >= self.config.rearm_frames
                    and (now - self._last_fire) >= self.config.cooldown_s):
                self._go(State.ARMED, "retorno ao neutro")
        return StepOutcome.NONE

    # -- interno --------------------------------------------------------
    def _go(self, new_state: State, reason: str) -> None:
        if new_state is self.state:
            return
        old = self.state
        self.state = new_state
        self.transitions.append((old, new_state, reason))
        log.info("Estado: %s -> %s (%s)", old.value, new_state.value, reason)
        if self._on_transition is not None:
            try:
                self._on_transition(old, new_state, reason)
            except Exception:  # noqa: BLE001 - callback não pode quebrar a máquina
                log.exception("Erro no callback de transição")
