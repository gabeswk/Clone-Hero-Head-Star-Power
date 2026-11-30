# Guia de desenvolvimento

## Ambiente
```bat
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
python scripts\download_model.py
pytest
```
A lógica (`config`, `core/head_pose`, `gesture_detector`, `state_machine`, `keyboard_controller`, `game_detector`, `worker`, `utils`)
é importável e testável **sem** webcam, Tkinter ou Windows. `gui/` e `app.py` precisam de Tkinter.

## Testes
`pytest` roda ~136 casos: configurações (padrão, JSON válido/corrompido, validação), head pose com rosto sintético, detector de gesto
(limiares, histerese, bloqueios, ruído, calibração), máquina de estados (cooldown, rearme, rosto, pausa, supressão), simulações
de timeline, teclado (mock), foco (mock) e **worker com câmera/detector falsos em threads reais**.
`tests/helpers.py` gera landmarks sintéticos (`make_face_points`) e poses (`make_pose`). Para novos cenários, escreva a sequência de
deltas por frame (30 fps) e verifique quantas vezes a máquina dispara.

## Convenções
PEP 8, type hints, docstrings em classes/funções públicas, logs via `utils.logger.get_logger`, sem estado global, sem `except`
silencioso (sempre `log`). Toda configuração nova: campo em `Settings`, regra em `_RULES`, entrada em `config/defaults.json`
(o teste `test_defaults_json_matches_dataclass` garante a sincronia), campo em `gui/settings_window.py::TABS`, e documentação em `CONFIGURATION.md`.

## Como estender
- **Novo gesto**: crie outro detector com a mesma interface (`update(pose, now) -> GestureResult`) e use-o no worker.
- **Outro backend de teclado**: implemente `press/release` (protocolo `KeyBackend`) e passe a `KeyboardController`.
- **Troca do modelo de pose**: substitua `FaceDetector`; o resto só depende de `(N,3)` landmarks em pixels (veja `head_pose.py`).

## Contribuindo
Faça um fork, crie um branch, rode `pytest`, descreva no PR o que foi validado manualmente no Windows.

## Checklist de validação manual
Itens que **não** puderam ser testados automaticamente e devem ser verificados no Windows com webcam:

- [ ] `scripts\setup.bat` conclui; modelo baixado; imports OK.
- [ ] A janela abre com tema escuro; botões e indicadores respondem; nada trava ao iniciar/parar.
- [ ] Prévia mostra o rosto, pontos, eixo e barra; Δ pitch **positivo ao abaixar a cabeça** (senão use *Inverter pitch* e me reporte).
- [ ] Calibração termina em ~2 s; recalibrar por botão e por `Ctrl+Alt+R`.
- [ ] Aceno único → exatamente 1 `H` (teste em um editor de texto); cabeça mantida abaixada → sem repetição.
- [ ] Girar/inclinar a cabeça, mover a cadeira, cobrir o rosto → sem disparo.
- [ ] Clone Hero em janela, borderless e fullscreen: `H` ativa o Star Power (scancode e virtual-key).
- [ ] Foco: com outro app ativo e `require_game`, nada é enviado; `pause_other` pausa/retoma; consulta indisponível → aviso.
- [ ] Bandeja: minimizar, menu, notificações, encerrar libera a webcam (luz da câmera apaga).
- [ ] Iniciar com o Windows: pede confirmação; entrada criada/removida em `HKCU\...\Run`.
- [ ] `scripts\build.bat` gera o `.exe` e ele encontra modelo, ícones e `defaults.json`.
- [ ] CPU e FPS do jogo aceitáveis com a prévia desligada; latência (mostrada na janela) < ~150 ms.
