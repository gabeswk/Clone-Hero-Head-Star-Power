# Clone Hero Head Star Power

Sistema de acionamento do Star Power do Clone Hero por meio de movimentos da cabeça, utilizando visão computacional e reconhecimento de movimentos em tempo real. O projeto permite ativar o Star Power sem tirar os dedos das teclas de jogo, usando apenas uma webcam.

Desenvolvido em Python, o sistema utiliza OpenCV e MediaPipe para detectar o rosto e estimar a orientação da cabeça, enquanto uma máquina de estados transforma o gesto reconhecido em uma única pressão de tecla (`H` por padrão).

## Sobre o projeto

O objetivo deste projeto é resolver um problema real de jogabilidade: em músicas de alta dificuldade jogadas no teclado, apertar o botão de Star Power manualmente prejudica a precisão das notas. A solução explora visão computacional e interação humano-computador (IHC), usando um movimento natural da cabeça como gatilho.

A aplicação captura imagens da webcam, identifica os pontos de referência do rosto, calcula a inclinação da cabeça e interpreta o gesto de abaixar a cabeça para enviar a tecla ao sistema operacional.

O processamento da câmera é executado em threads separadas da interface gráfica, permitindo que a captura e o reconhecimento ocorram paralelamente à atualização da janela e sem impactar o jogo.
<div align="center">
  <img src="https://i.imgur.com/yfaJQcj.gif" width="600" alt="Demonstração do projeto">

  <br><br>

  <img src="https://i.imgur.com/lLNygIh.png" width="600" alt="Imagem do projeto">
</div>


## Funcionalidades

- **Acionamento por gesto:** abaixar a cabeça envia uma única pressão da tecla de Star Power.
- **Head pose estimation:** cálculo de Pitch, Yaw e Roll a partir dos 468 landmarks 3D do MediaPipe, sem depender apenas da posição do nariz na imagem.
- **Calibração da posição neutra:** a pose de referência é calculada no início e pode ser refeita a qualquer momento por botão, bandeja ou atalho global.
- **Máquina de estados:** `DISABLED`, `CALIBRATING`, `ARMED`, `TRIGGERED`, `WAITING_FOR_NEUTRAL`, `NO_FACE` e `PAUSED`.
- **Prevenção de acionamentos duplicados:** histerese entre os limiares de ativação e retorno, cooldown e rearme apenas após voltar à posição neutra.
- **Filtros contra falsos positivos:** suavização, rejeição de saltos de ruído, confirmação por frames, bloqueio de giro e inclinação laterais e de movimento do corpo.
- **Controle de foco:** envia a tecla somente com o Clone Hero em foco (padrão), sempre, ou pausa quando outro aplicativo estiver ativo.
- **Processamento paralelo:** captura, visão e interface em threads separadas, sempre processando o frame mais recente.
- **Feedback visual:** indicadores de sistema armado, gesto reconhecido e input enviado, medidor de pitch e prévia opcional da webcam com os pontos do rosto.
- **Segundo plano:** ícone na bandeja do Windows, atalhos globais e parada de emergência.
- **Configurações em JSON:** validadas, com recuperação automática de arquivo corrompido.

## Tecnologias utilizadas

| Tecnologia | Aplicação |
|---|---|
| Python | Linguagem principal |
| OpenCV | Captura e processamento de imagens |
| MediaPipe (Face Landmarker) | Detecção facial e landmarks 3D |
| NumPy | Cálculos geométricos |
| SendInput (`ctypes`) | Envio da tecla no Windows |
| pynput | Atalhos globais |
| Tkinter | Interface gráfica |
| Pillow (PIL) | Conversão e exibição de imagens e ícones |
| pystray | Ícone na bandeja do sistema |
| Threading | Execução paralela do processamento |
| PyInstaller | Geração do executável |
| Pytest | Testes automatizados |

## Como funciona

O funcionamento do sistema é dividido em algumas etapas:

1. **Captura de imagem:** a webcam captura os movimentos do usuário em uma thread própria, mantendo apenas o frame mais recente.
2. **Processamento:** o OpenCV reduz a resolução do quadro para economizar CPU.
3. **Reconhecimento:** o MediaPipe identifica o rosto e seus pontos de referência (landmarks).
4. **Head pose:** o sistema calcula o Pitch (abaixar a cabeça), o Yaw e o Roll (giro e inclinação laterais) e compara com a posição neutra calibrada.
5. **Interpretação do gesto:** os filtros e limiares decidem se houve um movimento intencional.
6. **Máquina de estados:** garante que cada gesto gere um único acionamento.
7. **Execução do comando:** uma pressão da tecla configurada é enviada ao sistema.

```
Webcam → Detecção facial → Head pose → Detecção de gesto → Máquina de estados → Input H
```

## Controles por gestos

| Gesto | Ação |
|---|---|
| Cabeça abaixada (aceno para baixo) | Envia a tecla de Star Power uma única vez |
| Cabeça abaixada e mantida | Não envia novamente |
| Cabeça de volta à posição neutra | Rearma o sistema |
| Giro ou inclinação lateral da cabeça | Ignorado |
| Rosto não detectado | Ignorado (nenhuma tecla é enviada) |

**Observação:** o movimento só é reconhecido se for relativamente rápido, ultrapassar o ângulo de ativação em relação à posição neutra e se manter por alguns frames. Depois de disparar, é necessário voltar ao neutro e respeitar o intervalo mínimo (cooldown) antes de um novo acionamento.

### Atalhos globais (padrão)

| Atalho | Ação |
|---|---|
| `Ctrl + Alt + R` | Recalibrar |
| `Ctrl + Alt + P` | Pausar / retomar |
| `Ctrl + Alt + S` | Parada de emergência |

## Instalação

### 1. Pré-requisitos

- Windows 10 ou 11.
- Python 3.10 ou 3.11 (as versões fixadas do MediaPipe não suportam 3.12 ou superior).
- Webcam funcional.
- Clone Hero instalado.

### 2. Clone o repositório

```bash
git clone https://github.com/gabeswk/clone-hero-head-sp.git
```

Entre na pasta do projeto:

```bash
cd clone-hero-head-sp
```

### 3. Instale as dependências

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts\download_model.py
```

O último comando baixa o modelo `face_landmarker.task` do MediaPipe para a pasta `models`. Alternativamente, execute `scripts\setup.bat`, que faz todos esses passos.

### 4. Execute a aplicação

```bash
python main.py
```

Ou use `scripts\run.bat`.

### Primeira utilização

1. Abra o programa e selecione a webcam em **Configurações**.
2. Posicione-se na postura normal de jogo.
3. Clique em **Iniciar monitoramento** e mantenha a cabeça parada durante a calibração.
4. Abaixe a cabeça e observe o medidor de pitch; ajuste a sensibilidade se necessário.
5. Confirme a tecla de Star Power (padrão `H`) e use **Testar tecla** com o jogo ou um editor de texto em foco.
6. Desligue a prévia da webcam durante o jogo para economizar recursos.

## Requisitos de execução

- Uma webcam conectada ao computador.
- Iluminação adequada para facilitar o reconhecimento do rosto.
- Rosto inteiro visível dentro do campo de visão da câmera.
- Câmera na altura dos olhos ou levemente acima, a 50–80 cm.

O desempenho depende da capacidade de processamento do computador, da qualidade da webcam e das condições de iluminação. A detecção roda na CPU, sem usar a GPU.

## Executar testes

```bash
pip install -r requirements-dev.txt
pytest
```

Os testes não exigem webcam: câmera, detector e teclado são simulados.

## Gerar executável

```bash
scripts\build.bat
```

O executável é gerado em `dist\CloneHeroHeadStarPower\` (modo `onedir`, mais confiável com o MediaPipe). Distribua a pasta inteira.

## Segurança e privacidade

- O sistema utiliza a webcam para capturar imagens durante sua execução.
- O processamento é totalmente local: nenhuma imagem é gravada em disco nem enviada pela rede, e os logs não armazenam frames.
- Não há reconhecimento de identidade; apenas a geometria dos pontos do rosto é utilizada.
- Nenhuma tecla é enviada quando o sistema está desativado, pausado, calibrando ou sem rosto detectado.
- A opção de iniciar com o Windows só altera o registro após confirmação explícita do usuário.
- Recomenda-se usar o atalho de parada de emergência (`Ctrl + Alt + S`) ou o botão **Parar** para interromper o monitoramento rapidamente.

## Limitações

- A movimentação pode apresentar falhas com iluminação ruim, contraluz ou rosto parcialmente coberto (máscara, mão, óculos escuros).
- A profundidade fornecida pelo MediaPipe é estimada, então o ângulo de pitch tem ruído; por isso a sensibilidade é ajustável.
- Cada pessoa e cada câmera têm geometria diferente, sendo necessário calibrar e ajustar.
- Se o Clone Hero for executado como administrador, o programa também precisa ser executado como administrador.
- Em fullscreen exclusivo o envio de teclas pode se comportar de forma diferente; se houver problema, use o modo janela ou borderless.

## Documentação adicional

- [Instalação](docs/INSTALLATION.md)
- [Configuração](docs/CONFIGURATION.md)
- [Solução de problemas](docs/TROUBLESHOOTING.md)
- [Desenvolvimento](docs/DEVELOPMENT.md)
- [Arquitetura](docs/ARCHITECTURE.md)

## Possíveis melhorias

- Gestos adicionais (por exemplo, inclinar a cabeça para outras ações).
- Calibração automática contínua da posição neutra.
- Interface para visualizar e ajustar os limiares com gráfico em tempo real.
- Suporte a mais de uma tecla ou perfil por música.
- Detecção mais robusta com modelos de pose dedicados.
- Instalador para facilitar a distribuição.

## Licença

Distribuído sob a licença MIT. Veja o arquivo [LICENSE](LICENSE).

## Autor

**Gabriel Holanda Cunha**

Estudante de Engenharia de Software, interessado em desenvolvimento de software, Python e aplicações de visão computacional.

- GitHub: [@gabeswk](https://github.com/gabeswk)
- LinkedIn: [Gabriel Holanda Cunha](https://www.linkedin.com/in/gabriel-holanda-cunha-18a1352ab/)

Desenvolvido como projeto de estudo e experimentação com Python, visão computacional e interação humano-computador.
