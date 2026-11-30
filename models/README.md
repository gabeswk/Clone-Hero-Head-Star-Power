# Modelos

O programa precisa do arquivo **`face_landmarker.task`** (MediaPipe Face Landmarker, float16, ~3,7 MB).
Ele **não** vem no pacote `mediapipe` do PyPI.

## Como obter

Automático (recomendado): execute `scripts\setup.bat` ou `python scripts\download_model.py`.

Manual: baixe de

```
https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
```

e salve como `models\face_landmarker.task`.

## Onde o programa procura (em ordem)

1. `models\` ao lado do programa / dentro do executável (empacotado pelo PyInstaller);
2. `models\` na pasta de trabalho atual;
3. `%APPDATA%\CloneHeroHeadStarPower\models\`.

O arquivo é licenciado pelo Google sob Apache 2.0 e não é versionado neste repositório (`.gitignore`).
