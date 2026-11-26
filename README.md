# Do vídeo ao Short

O Shorts Studio transforma **de um a quatro vídeos** em **um único Short** vertical (9:16) de até 59 segundos. O programa seleciona um trecho de cada arquivo e reúne os cortes em um MP4 de 1080 × 1920, a 30 quadros por segundo. O processamento acontece no seu computador.

## Instalação no Windows

1. Instale o **Python 3.10 ou superior** e confirme que o comando `python` está disponível no PowerShell. O projeto usa a biblioteca padrão do Python. [Baixar Python para Windows](https://www.python.org/downloads/windows/)
2. Instale o **FFmpeg**, que inclui o FFprobe. No PowerShell, você pode usar o comando abaixo. [Downloads do FFmpeg](https://ffmpeg.org/download.html)

   ```powershell
   winget install --id Gyan.FFmpeg --exact
   ```

3. Reabra o PowerShell e confira as dependências.

   ```powershell
   python --version
   ffmpeg -version
   ffprobe -version
   ```

4. Para usar IA, instale e abra o Ollama. Em seguida, baixe o modelo visual uma vez. Se preferir usar o programa sem Ollama, marque **Usar análise sem IA** na página. [Baixar Ollama para Windows](https://ollama.com/download/windows) · [Modelo Gemma 3](https://ollama.com/library/gemma3)

   ```powershell
   ollama pull gemma3:4b
   ```

5. Clone o repositório ou baixe os arquivos pelo menu **Code → Download ZIP** no GitHub e extraia o ZIP.

   ```powershell
   git clone https://github.com/gustavoacf-dtp/do-video-ao-short.git
   cd do-video-ao-short
   ```

## Usar no navegador

1. Na pasta do projeto, abra `abrir-studio.cmd`. A página abre no navegador em [http://127.0.0.1:8765](http://127.0.0.1:8765). Mantenha a janela do terminal aberta durante o uso.
2. Selecione ou arraste de um a quatro vídeos, com até 4 GB por arquivo.
3. Escolha a duração total desejada, entre 1 e 59 segundos. O padrão é 45 segundos. Em **Enquadramento**, escolha **Preservar a imagem inteira** para manter todo o quadro ou **Preencher com recorte central** para ocupar a tela vertical.
4. Clique em **Gerar Short**. Confira a prévia e clique em **Baixar MP4**.

Cada montagem também fica salva na pasta `shorts-web`, dentro do projeto. O tempo disponível é dividido entre os vídeos selecionados. Se um vídeo for curto, o programa redistribui o tempo entre os demais. O resultado contém apenas o vídeo, sem texto de publicação.

O programa avalia movimento e regularidade das batidas. Com IA ativada, o Gemma compara quadros dos trechos candidatos. No modo sem IA, o corte é escolhido com base nas métricas de áudio e movimento.

## Usar pelo PowerShell

Para gerar a montagem diretamente na pasta `shorts`:

```powershell
python .\gerar_shorts.py "C:\Videos\ensaio.mp4" "C:\Videos\ao-vivo.mp4" --segundos 59 --saida ".\shorts"
```

Use `--sem-ia` para dispensar o Ollama ou `--enquadramento preencher` para aplicar o recorte central.

## Problemas comuns

- **FFmpeg indisponível.** Reabra o PowerShell depois da instalação e confirme que `ffmpeg -version` e `ffprobe -version` funcionam.
- **IA indisponível.** Abra o Ollama, confirme que `ollama list` mostra `gemma3:4b` e recarregue a página.
- **Porta 8765 em uso.** Se o Shorts Studio já estiver rodando, abra a página no navegador. Para iniciar em outra porta, use `python .\shorts_web.py --porta 8766 --abrir`.
