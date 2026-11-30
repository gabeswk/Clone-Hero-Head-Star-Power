# Configuração

As configurações ficam em `%APPDATA%\CloneHeroHeadStarPower\settings.json` e são editadas em **Configurações**.
Valores inválidos nunca quebram o programa: o campo problemático volta ao padrão e um aviso é registrado no log.
JSON corrompido é movido para `settings.json.corrupt-<timestamp>` e o padrão é recriado.
Valores padrão de referência: `config/defaults.json`. Variável `CHHSP_DATA_DIR` muda a pasta de dados (uso portátil).

## Webcam e desempenho

| Chave | Faixa | Padrão | Efeito |
|---|---|---|---|
| `camera_index` | 0–10 | 0 | Qual câmera usar |
| `camera_width`, `camera_height` | 160–3840, 120–2160 | 640, 480 | Resolução solicitada (o driver pode escolher outra) |
| `camera_fps` | 5–120 | 30 | FPS solicitado |
| `mirror_image` | bool | true | Espelha a imagem (só afeta a prévia/estética) |
| `exposure_auto` / `exposure_value` | bool / −13…0 | true / −6 | Exposição; manual depende do driver (melhor esforço) |
| `show_preview` | bool | true | Gera/mostra a prévia (desligue para jogar) |
| `processing_width` | 160–1280 | 480 | Largura usada na detecção: menor = menos CPU |
| `max_processing_fps` | 5–120 | 30 | Limita o laço de processamento |

## Detecção

| Chave | Faixa | Padrão | Efeito |
|---|---|---|---|
| `sensitivity` | 0.3–3.0 | 1.0 | Divide `activation_angle` e `return_angle` |
| `activation_angle` | 5–40° | 12 | Δ pitch que ativa o gesto |
| `return_angle` | 2–30° | 6 | Δ pitch para considerar "neutro" (deve ser < ativação) |
| `min_hold_ms` | 0–500 | 60 | Tempo mínimo acima do limiar |
| `confirm_frames` | 1–10 | 2 | Frames consecutivos acima do limiar |
| `cooldown_ms` | 100–5000 | 800 | Intervalo mínimo entre disparos |
| `rearm_frames` | 1–30 | 3 | Frames no neutro para rearmar |
| `smoothing` | 0–0.9 | 0.5 | EMA: `novo = (1−s)·medido + s·anterior` |
| `max_yaw_deviation` / `max_roll_deviation` | 5–90° | 20 / 20 | Acima disso o gesto é bloqueado |
| `max_scale_change` | 0.05–1 | 0.30 | Variação de distância do rosto que indica "mover o corpo" |
| `min_ratio_delta` | 0–0.2 | 0.01 | Quanto o nariz precisa "descer" para confirmar o pitch 3D |
| `max_jump_deg` | 5–90° | 25 | Salto entre frames tratado como ruído |
| `max_gesture_onset_ms` | 200–5000 | 1200 | Tempo máximo de sair do neutro até o limiar (acima = deriva de postura) |
| `no_face_grace_ms` | 0–2000 | 250 | Tolerância antes de entrar em `NO_FACE` |
| `invert_pitch` | bool | false | Diagnóstico: inverte o sinal do pitch 3D |

## Calibração

| Chave | Faixa | Padrão | Efeito |
|---|---|---|---|
| `calibration_seconds` | 0.5–10 | 2.0 | Duração mínima |
| `calibration_frames` | 10–300 | 30 | Frames mínimos (valem **ambos** os mínimos) |
| `calibration_max_std` | 0.5–15° | 3.0 | Desvio máximo do pitch; acima disso a coleta reinicia |

## Input e foco

| Chave | Padrão | Efeito |
|---|---|---|
| `key_name` | `h` | Letras, dígitos, `f1`–`f12`, `space`, `enter`, setas, pontuação... |
| `key_method` | `scancode` | `scancode` (melhor para jogos) ou `virtual_key` |
| `key_hold_ms` | 40 | Tempo com a tecla pressionada (jogos Unity leem 1×/frame; < 16 ms pode ser perdido) |
| `test_delay_seconds` | 3 | Atraso do botão "Testar tecla" |
| `focus_mode` | `require_game` | `ignore`: envia sempre · `require_game`: só com o jogo em foco (gesto descartado caso contrário) · `pause_other`: entra em `PAUSED` automaticamente quando outro app está em foco |
| `game_process_names` | `["Clone Hero.exe"]` | Nomes de processo aceitos |
| `game_window_title` | `Clone Hero` | Fallback por título (útil se o processo for elevado e não puder ser lido) |

Se a janela em foco não puder ser consultada, o status é "Indisponível", o envio é **bloqueado** e um aviso aparece.

## Atalhos globais

`enable_hotkeys`, `hotkey_recalibrate` (`<ctrl>+<alt>+r`), `hotkey_toggle_pause` (`<ctrl>+<alt>+p`),
`hotkey_emergency_stop` (`<ctrl>+<alt>+s`). Formato `pynput`: ao menos um modificador (`<ctrl>`, `<alt>`, `<shift>`) + uma tecla.

## Interface

`minimize_to_tray`, `show_notifications`, `auto_start_monitoring`, `start_with_windows` (confirmação obrigatória), `log_level`.

## Ajuste rápido

| Sintoma | Ajuste |
|---|---|
| Não dispara | ↑ sensibilidade (1.3–1.8), ↓ `activation_angle`, conferir motivo "Ignorado: ..." na tela |
| Dispara sem querer | ↓ sensibilidade, ↑ `confirm_frames`/`min_hold_ms`, ↑ `smoothing`, recalibrar |
| Dispara em dobro | ↑ `cooldown_ms` e `rearm_frames` |
| Latência alta | ↓ `smoothing`, `confirm_frames`=1–2, ↑ `max_processing_fps` |
