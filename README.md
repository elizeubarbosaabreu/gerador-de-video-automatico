# Gerador de Vídeo Automático

Uma ferramenta poderosa para criar vídeos automaticamente a partir de texto usando IA para busca de vídeos, geração de áudio e edição de vídeo.

## ✨ Funcionalidades

- Geração automática de vídeos a partir de texto
- Busca inteligente de vídeos no Pexels usando IA (Ollama)
- Suporte a múltiplas vozes (masculina, feminina, clonagem de voz, gravação)
- Clonagem de voz avançada com OmniVoice
- Suporte a diferentes orientações (retrato/paisagem)
- Modos de operação: Automático, Interativo, Manual e Local
- Divisão inteligente de texto em clipes (por pontuação ou parágrafo)
- Suporte a mídias locais (vídeos e imagens na pasta `media/`)

## 📋 Pré-requisitos

Antes de instalar, certifique-se de ter:

- Python 3.8+
- FFmpeg instalado e disponível no PATH
- Git (para clonar o repositório)
- Conexão com internet (para busca de vídeos e downloads)

### Dependências do Sistema

#### Linux (Ubuntu/Debian)
```bash
sudo apt update
sudo apt install -y python3-pip ffmpeg
```

#### Linux (Fedora/RHEL/CentOS)
```bash
sudo dnf install -y python3-pip ffmpeg
# ou
sudo yum install -y python3-pip ffmpeg
```

#### macOS (com Homebrew)
```bash
brew install python ffmpeg
```

#### Windows
1. Instale o [Python 3.8+](https://www.python.org/downloads/windows/) (marque "Add to PATH")
2. Instale o [FFmpeg](https://ffmpeg.org/download.html) e adicione ao PATH
3. (Opcional) Instale o [Git for Windows](https://git-scm.com/download/win)

### Dependências Python
O script requer várias bibliotecas Python que serão instaladas via `requirements.txt`.

## 🚀 Instalação

### Opção 1: Clonando o Repositório (Recomendado)
```bash
git clone https://github.com/elizeubarbosaabreu/gerador-de-video-automatico.git
cd gerador-de-video-automatico
```

### Opção 2: Download Direto
1. Acesse https://github.com/elizeubarbosaabreu/gerador-de-video-automatico
2. Clique em "Code" → "Download ZIP"
3. Extraia o arquivo ZIP
4. Abra o terminal na pasta extraída

### Instalando Dependências
```bash
pip install -r requirements.txt
```

**Nota:** Em alguns sistemas, você pode precisar usar `pip3` em vez de `pip`.

## 🔧 Configuração

### Variáveis de Ambiente
Crie um arquivo `.env` na raiz do projeto com as seguintes variáveis:

```env
PEXELS_API_KEY=sua_chave_api_do_pexels_aqui
HF_TOKEN=seu_token_do_huggingface_aqui  # Opcional, para downloads mais rápidos
```

Obtenha sua chave gratuita do Pexels em: https://www.pexels.com/api/

### Estrutura de Pastas
- `media/` - Coloque aqui seus vídeos e imagens para uso no modo "Local"
- `voice_profiles/` - Perfis de voz clonada serão salvos aqui automaticamente
- `.tmp/` - Pasta temporária criada durante a execução

## 📖 Como Usar

### Modo Interativo (Recomendado para iniciantes)
```bash
python3 criador_de_video.py
```
O script irá guiá-lo através de menus interativos para configurar todas as opções.

### Modo de Linha de Comando
```bash
python3 criador_de_video.py \
  --texto "Seu texto aqui" \
  --saida "video_final.mp4" \
  --orientacao retrato \
  --modo auto \
  --voz masculina \
  --quebra pontuacao \
  --nicho "programação"
```

### Parâmetros Disponíveis

| Parâmetro | Descrição | Valores |
|-----------|-----------|---------|
| `--texto` | Texto para converter em vídeo (obrigatório) | String |
| `--saida` | Nome do arquivo de vídeo de saída (obrigatório) | String |
| `--orientacao` | Orientação do vídeo | `retrato` ou `paisagem` |
| `--modo` | Modo de operação | `auto`, `interativo`, `manual`, `local` |
| `--voz` | Tipo de voz | `masculina`, `feminina`, `clonar`, `gravar` |
| `--quebra` | Como dividir o texto | `pontuacao` ou `paragrafo` |
| `--clone-quality` | Qualidade da clonagem de voz (apenas para voz clonar) | `fast`, `balanced`, `quality` |
| `--voice-ref` | Arquivo de referência para clonagem de voz (.wav) | Caminho do arquivo |
| `--nicho` | Nicho do vídeo (obrigatório para modos auto/interativo/manual) | String |

### Exemplos de Uso

#### Vídeo Motivacional (Modo Automático)
```bash
python3 criador_de_video.py \
  --texto "A programação é uma arte que transforma ideias em realidade. Cada linha de código é um passo rumo à inovação." \
  --saida "motivacional.mp4" \
  --orientacao retrato \
  --modo auto \
  --voz feminina \
  --quebra pontuacao \
  --nicho "programação motivation"
```

#### Vídeo Educacional com Voz Clonada
```bash
python3 criador_de_video.py \
  --texto "A fotossíntese é o processo pelo qual as plantas convertem luz solar em energia química." \
  --saida "fotossintese.mp4" \
  --orientacao paisagem \
  --modo manual \
  --voz clonar \
  --voice-ref "minha_voz.wav" \
  --clone-quality quality \
  --quebra paragrafo \
  --nicho "biologia educação"
```

#### Usando Mídias Locais
```bash
python3 criador_de_video.py \
  --texto "Nossa empresa oferece soluções inovadoras para o mercado." \
  --saida "institucional.mp4" \
  --orientacao paisagem \
  --modo local \
  --voz masculina
```
*(Coloque seus vídeos na pasta `media/` antes de executar)*

## 🎙️ Sobre a Clonagem de Voz

A clonagem de voz usa o modelo OmniVoice da K2-FSA. Para melhores resultados:

1. Use um arquivo de referência de 5-15 segundos de duração
2. Fale claramente, sem ruído de fundo
3. Preferencialmente, use um microfone de boa qualidade
4. Salve o arquivo como WAV (16-bit, 24kHz ou 48kHz)

### Qualidades de Clonagem
- **Fast** (Rápido): 4 steps, guidance 3.0 - Veloz para testes
- **Balanced** (Balanceado): 6 steps, guidance 3.5 - Padrão recomendado
- **Quality** (Qualidade): 12 steps, guidance 4.5 - Máxima qualidade, mais lento

## 🛠️ Solução de Problemas

### Erros Comuns

1. **"FFmpeg not found"**
   - Certifique-se de que o FFmpeg está instalado e no PATH
   - Teste executando `ffmpeg -version` no terminal

2. **"Erro ao buscar vídeos no Pexels"**
   - Verifique sua PEXELS_API_KEY no arquivo .env
   - Certifique-se de ter conexão com internet
   - Tente um nicho mais específico

3. **"Módulo Python não encontrado"**
   - Execute `pip install -r requirements.txt` novamente
   - Certifique-se de estar usando o mesmo Python que instalou os pacotes

4. **"Erro na clonagem de voz"**
   - Verifique se o arquivo de referência existe e é um WAV válido
   - Certifique-se de ter uma boa conexão (o modelo é baixado na primeira uso)
   - Para uso offline, defina HF_TOKEN no .env

### Logs e Debugging
O script exibe mensagens detalhadas durante a execução. Para problemas complexos, observe:
- Mensagens de início que mostram o dispositivo (CUDA/CPU)
- Logs de busca de keywords
- Progresso de geração de áudio
- Status de download de vídeos

## 📱 Compatibilidade

- **Linux**: Ubuntu 20.04+, Debian 10+, Fedora 35+, Arch Linux
- **Windows**: 10 e 11 (64-bit)
- **macOS**: 10.15+ (Catalina, Big Sur, Monterey, Ventura)

## ⚠️ Limitações

- O primeiro uso pode ser lento devido ao download dos modelos de IA (OmniVoice, Ollama)
- A busca de vídeos depende da disponibilidade no Pexels
- A clonagem de voz requer conexão com internet para o primeiro download do modelo
- Processamento de vídeos longos pode consumir significativa memória RAM

## 📄 Licença

Este projeto está licenciado sob a Licença MIT - veja o arquivo [LICENSE](LICENSE) para detalhes.

## 🙏 Agradecimentos

- [Pexels API](https://www.pexels.com/api/) por fornecer vídeos gratuitos
- [Ollama](https://ollama.ai/) por tornar a IA local acessível
- [OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) pela tecnologia de clonagem de voz
- [Edge TTS](https://github.com/edy564/edge-tts) e [gTTS](https://gtts.readthedocs.io/) por síntese de voz
- [FFmpeg](https://ffmpeg.org/) por processamento de vídeo profissional

## 💡 Dicas para Melhores Resultados

1. **Textos claros e bem estruturados** produzem vídeos mais coerentes
2. **Nichos específicos** melhoram a relevância dos vídeos buscados
3. **Áudios curtos** (frases de 5-15 palavras) funcionam melhor para legendas
4. **Teste com modo interativo** antes de usar em produção
5. **Mantenha seus drivers de vídeo atualizados** para melhor uso de CUDA (se disponível)

---

*Última atualização: Junho de 2026*
*Desenvolvido com ❤️ pela comunidade de código aberto*