# Arquitetura

## Visão geral
```
 ┌──────────── Thread Tk (principal) ────────────┐
 │ gui.MainWindow ◄─ snapshot / preview / events │──► comandos (fila) ──┐
 └────────────────────────────────────────────────┘                      ▼
 ┌─ camera-capture ─┐  último frame   ┌──────────── vision-worker ───────────────────────────┐
 │ cv2.VideoCapture │ ──────────────► │ prepare_frame → FaceDetector → estimate_head_pose     │
 └──────────────────┘ (sem fila)      │   → GestureDetector → StateMachine → KeyboardController│
                                      └───────────────────────────────┬────────────────────────┘
                                                                      ▼ (thread curta) key-tap: SendInput
```

## Módulos
| Módulo | Responsabilidade |
|---|---|
| `main.py` | Argumentos, logging, instância única, DPI, tratamento de erro fatal |
| `app.py` | Cria e liga worker, teclado, atalhos, bandeja, janelas; salva configurações; encerra com segurança |
| `config/settings.py` | `Settings` (dataclass), regras de validação, `SettingsManager` (JSON atômico, recuperação) |
| `core/camera.py` | `CameraReader`: captura em thread, **só o frame mais recente**, reconexão pelo worker, `list_cameras` |
| `core/frame_utils.py` | Redimensiona (INTER_AREA) e espelha |
| `core/face_detector.py` | MediaPipe `FaceLandmarker` (VIDEO, CPU, modelo via `model_asset_buffer`); landmarks em pixels |
| `core/head_pose.py` | Geometria pura (NumPy): pitch, yaw, roll, razão do nariz, escala → `HeadPose` |
| `core/gesture_detector.py` | `Calibrator` (mediana + estabilidade) e `GestureDetector` (EMA, outliers, histerese, bloqueios, confirmação) |
| `core/state_machine.py` | Estados, cooldown, rearme, rosto perdido, pausas por motivo, supressão |
| `core/keyboard_controller.py` | `SendInput` por ctypes (scancode/VK), toque não sobreposto, soltura garantida |
| `core/game_detector.py` | Janela em foco → `FocusStatus` (`GAME_FOCUSED`/`OTHER_FOCUSED`/`UNAVAILABLE`) |
| `core/worker.py` | Thread de visão, comandos, política de foco, `StatusSnapshot`, eventos, prévia |
| `core/hotkeys.py` | Atalhos globais (`pynput.GlobalHotKeys`) |
| `core/autostart.py` | Chave `HKCU\...\Run`, só após confirmação na UI |
| `core/overlay.py` | Desenho da prévia (só quando ligada) |
| `gui/*` | Janela principal, configurações (campos descritos por `FieldSpec`), prévia, bandeja, tema |
| `utils/*` | Caminhos (dev e PyInstaller), logging com rotação, validadores, mapa de teclas, mutex |

## Fluxo de dados por frame
1. `CameraReader.read_latest` entrega o frame mais novo que o último processado (frames antigos são descartados).
2. Redimensiona para `processing_width`; `FaceDetector.detect` → `FaceLandmarks` (N×3 em pixels) ou `None`.
3. `estimate_head_pose` → `HeadPose(pitch, yaw, roll, nose_ratio, scale)`.
4. Em `CALIBRATING`, `Calibrator` acumula; ao concluir define a baseline e arma. Caso contrário:
5. `GestureDetector.update` → `GestureResult` (deltas, acima/abaixo dos limiares, `confirmed`, motivo de bloqueio).
6. Política de foco → `can_fire`. `StateMachine.update(result, now, can_fire)` → `FIRED` / `SUPPRESSED` / `NONE`.
7. `FIRED` → `KeyboardController.tap()` (thread `key-tap`). `_publish()` troca o `StatusSnapshot`.

## Threads
- **Tk**: só UI. Lê `worker.snapshot` (referência imutável trocada atomicamente) a cada 50 ms. Ações vindas de outras threads
  (bandeja, atalhos) passam por `UiBridge.post` e são executadas na thread Tk.
- **camera-capture**: `cap.read()` em laço; um único slot protegido por `Condition`.
- **vision-worker**: único dono da `StateMachine`/`GestureDetector`/MediaPipe → sem locks na lógica crítica. Comandos entram por `queue.Queue`.
- **key-tap**: pressiona, espera `key_hold_ms`, solta (`finally`). Um `Lock` impede toques sobrepostos.
- **pynput / pystray**: threads próprias; apenas enfileiram trabalho.

## Máquina de estados
```
DISABLED ──start──► CALIBRATING ──ok──► ARMED ──gesto confirmado──► TRIGGERED ──(próximo frame)──► WAITING_FOR_NEUTRAL
   ▲                                      ▲                                                            │
   │                                      └──── Δpitch ≤ retorno por N frames  E  cooldown ───────────┘
   │       ARMED/WAITING ──rosto ausente > tolerância──► NO_FACE ──rosto volta──► WAITING_FOR_NEUTRAL
   └── disable (qualquer)      qualquer ──pause(motivo)──► PAUSED ──resume──► WAITING_FOR_NEUTRAL
```
Invariantes: só `ARMED` dispara; `CALIBRATING/PAUSED/DISABLED/NO_FACE` nunca disparam; após `NO_FACE` ou pausa exige-se voltar ao
neutro; `can_fire=False` (foco) descarta o gesto e vai a `WAITING_FOR_NEUTRAL` (não dispara ao voltar para o jogo).

## Método de head pose (e por quê)
Landmarks 3D (x, y em pixels; z em escala de x, menor = mais perto). Pitch = `atan2(Δz, hypot(Δx, Δy))` do vetor testa→queixo.
Vantagens: nenhum modelo 3D genérico nem `solvePnP` (ambiguidades de sinal e instabilidade); invariante a translação, distância e roll.
Desvio: depende de z estimado → ruído, tratado por EMA, outliers, confirmação por frames e **razão do nariz** (2D). Yaw/roll via
vetor dos olhos, só como bloqueio. A matriz de transformação facial do MediaPipe não é usada (convenção de eixos/sinais menos documentada).

## Dificuldades conhecidas
- **MediaPipe/PyInstaller**: DLLs/dados dinâmicos → `onedir` + `collect_data_files`; modelo fora do wheel.
- **Caminhos Unicode**: modelo carregado como bytes.
- **Input**: scancode por padrão; UIPI exige mesmo nível de privilégio; fullscreen exclusivo pode se comportar diferente.
- **Foco**: processos elevados não revelam o nome → fallback por título; falha → `UNAVAILABLE` e bloqueio.
