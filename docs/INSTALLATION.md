# Guia de instalação

## 1. Pré-requisitos

| Item | Detalhe |
|---|---|
| Windows | 10 ou 11, 64 bits |
| Python | **3.10 ou 3.11** (64 bits). 3.12+ não é suportado pelas versões fixadas do MediaPipe |
| Tkinter | Vem com o instalador oficial do Python (opção "tcl/tk and IDLE") |
| Webcam | Qualquer uma reconhecida pelo Windows |
| Internet | Só para instalar dependências e baixar o modelo (~4 MB) |

## 2. Instalar o Python

1. Baixe o Python 3.11 de <https://www.python.org/downloads/windows/>.
2. No instalador, marque **Add python.exe to PATH** e mantenha *tcl/tk and IDLE*.
3. Verifique em um novo terminal:
   ```bat
   python --version
   python -c "import tkinter; print('tk ok')"
   ```

## 3. Obter o projeto

```bat
git clone URL_DO_REPOSITORIO
cd clone-hero-head-sp
```
(ou extraia o `.zip` e abra o terminal na pasta.)

## 4. Instalação automática

```bat
scripts\setup.bat
```
Verifica o Python, cria `.venv`, instala `requirements.txt`, baixa o modelo e testa os imports.

## 5. Instalação manual

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python scripts\download_model.py
```
No PowerShell, se a ativação for bloqueada: `Set-ExecutionPolicy -Scope Process RemoteSigned`, ou use `cmd`.

## 6. Modelo do MediaPipe

`scripts\download_model.py` salva `models\face_landmarker.task`. Se o download falhar (proxy/firewall), baixe manualmente a
URL em [models/README.md](../models/README.md) e coloque o arquivo em `models\`.

## 7. Webcam

- Feche apps que usam a câmera (Teams, Zoom, OBS, navegador).
- Em *Configurações do Windows → Privacidade → Câmera*, permita acesso a aplicativos de desktop.
- Escolha o índice da câmera em *Configurações → Webcam*.

## 8. Executar

```bat
scripts\run.bat
```
ou, com o ambiente ativo: `python main.py`.

## 9. Verificar a instalação

```bat
python -c "import cv2, numpy, mediapipe, pynput, pystray, PIL, tkinter; print(mediapipe.__version__)"
pip install -r requirements-dev.txt
pytest
```

## 10. Versões fixadas

`numpy 1.26.4`, `opencv-contrib-python 4.10.0.84`, `mediapipe 0.10.14`, `pynput 1.7.7`, `pystray 0.19.5`, `Pillow 10.4.0`.
O MediaPipe 0.10.14 depende de `opencv-contrib-python` e de NumPy 1.x; **não** instale `opencv-python` junto (conflito no módulo `cv2`).
Versões mais novas do MediaPipe provavelmente funcionam (a API Tasks `FaceLandmarker` usada aqui é a mesma), mas não foram
validadas como conjunto.
