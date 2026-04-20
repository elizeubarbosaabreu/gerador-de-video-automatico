# Criador de vídeo automático

## Como Configurar
Após descompactar ou baixar os arquivos, utilize os comandos:
```python
python3.11 -m venv geradores_de_videos
source geradores_de_videos/bin/activate
pip install -r requirements.txt
```
Também crie um arquivo _.env_ com o conteúdo:
```css
PEXELS_API_KEY=minha_api_aqui
```
Você gera a API neste site: [https://www.pexels.com/api/](https://www.pexels.com/api/) que será utilizado para baixar os vídeos e imagens gratuitamente e automaticamente.

## Utilização:
Você cria um arquivo de texto que será o texto narrado no vídeo.

**Linux / Mac:**
```shell
python3 criador_de_video --texto seu_texto.txt --saida seu_video
```
**Windows (PowerShell):**
```shell
python criador_de_video --texto seu_texto.txt --saida seu_video
```
## Você pode usar o pyinstaller para transformar esse código python em executável
