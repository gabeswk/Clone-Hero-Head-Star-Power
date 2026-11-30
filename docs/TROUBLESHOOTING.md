# Solução de problemas

Logs: `%APPDATA%\CloneHeroHeadStarPower\logs\clone_hero_head_sp.log` (rotação de 1 MB × 3). Use `python main.py --debug` para mais detalhes.

## Webcam
**Não detectada.** Teste a câmera no app Câmera do Windows; permita acesso em *Privacidade → Câmera*; em *Configurações → Webcam*
clique "Detectar câmeras" e troque o índice (0, 1, 2…). Câmeras virtuais (OBS) ocupam índices.
**Ocupada por outro aplicativo.** Feche Teams/Zoom/OBS/navegador. O programa tenta reabrir a cada 2 s e mostra o erro em vermelho.
**"A webcam abriu, mas não entregou imagem".** Troque a resolução (640×480) ou o FPS; algumas câmeras não aceitam MJPG em 1080p.

## Detecção
**Rosto não detectado.** Melhore a luz frontal, evite contraluz, mostre o rosto inteiro, afaste-se 50–80 cm, tire máscara/óculos escuros.
Estado `NO_FACE` nunca dispara a tecla.
**Calibração não termina.** Fique parado; se aparecer "Movimento detectado", a coleta reinicia (desvio > `calibration_max_std`).
Aumente a tolerância em Detecção (ex.: 4–5°) se a câmera for ruidosa.
**Sensibilidade muito baixa.** Na tela, "Ignorado: ..." diz por que o gesto não valeu:
- *giro lateral / inclinação lateral* — gire/incline menos ou aumente `max_yaw/roll_deviation`;
- *movimento do corpo* — você se aproximou da câmera; aumente `max_scale_change`;
- *pitch não confirmado* — reduza `min_ratio_delta` (ex.: 0.005) ou 0;
- *início lento* — faça o aceno mais rápido ou aumente `max_gesture_onset_ms`;
- *contaminado* — volte ao neutro antes de tentar de novo.
**Sensibilidade muito alta / falsos positivos.** Reduza a sensibilidade, aumente `confirm_frames` (3) e `min_hold_ms` (100),
aumente `smoothing`, recalibre na posição atual. Se mudar de postura ou cadeira, `Ctrl+Alt+R`.
**O pitch "anda ao contrário" (Δ pitch negativo ao abaixar).** Marque *Inverter sinal do pitch* e me reporte: a convenção de
profundidade do MediaPipe pode variar entre versões do modelo.

## Tecla
**Não chega ao Clone Hero.** (1) Teste com *Testar tecla* focando um editor de texto: se aparecer `h`, o envio funciona. (2) Troque
*Método de envio* entre scancode e virtual-key. (3) Se o Clone Hero roda como administrador, execute este programa como administrador.
(4) Confirme que a tecla de Star Power no jogo é a mesma de `key_name`.
**Não funciona em fullscreen.** `SendInput` funciona em fullscreen/borderless/janela do Unity, em geral. Se falhar em fullscreen exclusivo,
use *borderless/janela* no Clone Hero. Alternativa mais invasiva (driver de teclado virtual) não é implementada por segurança.
**Nada acontece com "Somente com o Clone Hero em foco".** Veja o indicador *Foco*: "Outro aplicativo em foco" (clique no jogo) ou
"Indisponível" (consulta de janela falhou → envio bloqueado de propósito; use *Enviar sempre* se necessário). Ajuste
`game_process_names`/`game_window_title` se seu executável tiver outro nome.

## Desempenho
**CPU alta.** Desligue a prévia, `processing_width` 320–480, `max_processing_fps` 20–30, câmera 640×480.
**Interface congelando.** O processamento roda em outra thread; se a janela travar, envie o log. Uma causa comum é a câmera
demorando para abrir (driver); aguarde ou troque de índice.

## Instalação
**Modelo não encontrado.** Execute `python scripts\download_model.py` ou veja `models\README.md`.
**`pip` falha em mediapipe/numpy.** Confirme Python 3.10/3.11 64 bits (`python -c "import struct;print(struct.calcsize('P')*8)"` → 64).
**`ImportError: numpy.core.multiarray failed`.** NumPy 2.x instalado com MediaPipe 0.10.14: `pip install numpy==1.26.4`.
**`cv2` com comportamento estranho.** Não misture `opencv-python` e `opencv-contrib-python`: desinstale ambos e reinstale `requirements.txt`.
**`No module named tkinter`.** Reinstale o Python marcando *tcl/tk and IDLE*.

## PyInstaller
- Use `scripts\build.bat` (modo `onedir`, spec com `collect_data_files('mediapipe')`).
- *Modelo não encontrado no .exe*: confirme `models\face_landmarker.task` **antes** do build; deve aparecer em `dist\...\_internal\models`.
- *DLL/`ModuleNotFoundError` em runtime*: rode `dist\...\CloneHeroHeadStarPower.exe` a partir de um terminal e veja o log; adicione o módulo
  em `hiddenimports` no `.spec`.
- *Antivírus bloqueia*: comum com executáveis PyInstaller; prefira `onedir` e adicione exceção.
- Execute `python scripts\make_icons.py` se o ícone não aparecer.
