"""Testes da detecção de foco do jogo (provedor simulado)."""

from core.game_detector import FocusStatus, ForegroundInfo, GameDetector


def detector(info, **kwargs):
    return GameDetector(["Clone Hero.exe"], "Clone Hero", provider=lambda: info,
                        cache_seconds=0.0, **kwargs)


def test_detects_by_process_name():
    d = detector(ForegroundInfo("clone hero.exe", "qualquer"))
    assert d.check().status is FocusStatus.GAME_FOCUSED


def test_detects_by_window_title_when_process_is_hidden():
    d = detector(ForegroundInfo("", "Clone Hero"))
    assert d.check().status is FocusStatus.GAME_FOCUSED


def test_other_application_in_focus():
    d = detector(ForegroundInfo("notepad.exe", "Sem título - Bloco de Notas"))
    info = d.check()
    assert info.status is FocusStatus.OTHER_FOCUSED
    assert "foco" in info.message


def test_unavailable_is_reported_honestly():
    d = detector(None)
    info = d.check()
    assert info.status is FocusStatus.UNAVAILABLE
    assert info.message


def test_cache_avoids_repeated_queries():
    calls = []
    now = [0.0]

    def provider():
        calls.append(1)
        return ForegroundInfo("notepad.exe", "x")

    d = GameDetector(["Clone Hero.exe"], "Clone Hero", provider=provider, cache_seconds=0.1,
                     clock=lambda: now[0])
    d.check()
    d.check()
    assert len(calls) == 1
    now[0] = 0.5
    d.check()
    assert len(calls) == 2


def test_reconfigure_changes_matching():
    d = detector(ForegroundInfo("outro.exe", "Jogo"))
    assert d.check().status is FocusStatus.OTHER_FOCUSED
    d.configure(["outro.exe"], "Zzz")
    assert d.check().status is FocusStatus.GAME_FOCUSED
