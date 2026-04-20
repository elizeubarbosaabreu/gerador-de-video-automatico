# -*- coding: utf-8 -*-

import argparse
import asyncio
import os
import random
import shutil
import subprocess
import sys
from dotenv import load_dotenv

from pathlib import Path
from typing import List, Optional, Tuple

import requests
from gtts import gTTS

# ================= CONFIG =================
FPS = 24
MIN_AUDIO_DUR = 1.0
TMP_DIR = Path(".tmp")
MEDIA_DIR = Path("media")

load_dotenv()
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY")

VOICE_MASCULINA = "pt-BR-AntonioNeural"
VOICE_FEMININA = "pt-BR-FranciscaNeural"
VOICE_FEMININA2 = "pt-BR-TalitaNeural"
VOICE = VOICE_MASCULINA  # padrão

# Modo de voz especial para gravação manual
VOICE_GRAVAR = "gravar"

BLACKLIST = {
    "gift", "gifts", "present", "presents", "giving", "donation",
    "lgbt", "gay", "lesbian", "bisexual", "trans", "queer",
    "intersex", "asexual", "pansexual", "genderqueer",
    "non-binary", "pride", "rainbow", "homossexual"
}

# Configurações de gravação
SAMPLE_RATE = 44100
CHANNELS = 1
# =========================================


# ================= UTIL ===================

def run(cmd: list):
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode != 0:
        print(f"\n❌ Erro ao executar comando:")
        print(f"   {' '.join(str(c) for c in cmd)}")
        print(f"   stderr: {result.stderr.decode(errors='replace').strip()}")
        raise subprocess.CalledProcessError(result.returncode, cmd)

def audio_duration(audio: Path) -> float:
    dur = float(
        subprocess.check_output([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            audio.as_posix()
        ]).decode().strip()
    )
    return max(dur, MIN_AUDIO_DUR)

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

# =========================================


# ============== GRAVAÇÃO DE VOZ ===========

def gravar_audio_proprio(frase: str, saida: Path, i: int, total: int) -> Path:
    """
    Grava o áudio do microfone para uma frase.
    Exibe a frase, aguarda Enter para iniciar, Enter para parar.
    Permite regravar quantas vezes quiser.
    Retorna o Path do arquivo .wav convertido para .mp3.
    """
    try:
        import sounddevice as sd
        import soundfile as sf
        import numpy as np
    except ImportError:
        print("\n❌ Dependências de gravação não encontradas.")
        print("   Instale com:  pip install sounddevice soundfile numpy")
        sys.exit(1)

    wav_tmp = saida.with_suffix(".wav")

    while True:
        print(f"\n{'─'*50}")
        print(f"🎤 GRAVAÇÃO  —  Frase {i+1}/{total}")
        print(f"{'─'*50}")
        print(f"📝 Texto: \"{frase}\"")
        print(f"{'─'*50}")
        print("  [Enter] Iniciar gravação   |   [q + Enter] Cancelar script")
        resp = input(">> ").strip().lower()
        if resp == "q":
            print("Cancelado pelo usuário.")
            sys.exit(0)

        print("\n🔴 Gravando... pressione [Enter] para PARAR")

        frames = []
        gravando = True

        def callback(indata, frame_count, time_info, status):
            if gravando:
                frames.append(indata.copy())

        stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            callback=callback
        )

        with stream:
            input()  # espera Enter para parar
            gravando = False

        if not frames:
            print("⚠️  Nenhum áudio capturado. Tente novamente.")
            continue

        import numpy as np
        audio_data = np.concatenate(frames, axis=0)
        sf.write(str(wav_tmp), audio_data, SAMPLE_RATE, subtype="PCM_16")

        duracao = len(audio_data) / SAMPLE_RATE
        print(f"⏱️  Duração gravada: {duracao:.1f}s")

        if duracao < 0.5:
            print("⚠️  Gravação muito curta (menos de 0,5s). Tente novamente.")
            continue

        # Pré-visualização (opcional, toca o áudio gravado)
        print("\n  [p] Ouvir gravação   |   [Enter] Aceitar   |   [r] Regravar")
        while True:
            acao = input(">> ").strip().lower()
            if acao == "p":
                _tocar_audio(wav_tmp)
                print("\n  [Enter] Aceitar   |   [r] Regravar")
            elif acao == "r":
                break  # volta ao loop de gravação
            else:
                # Aceito: converte WAV → MP3 via ffmpeg
                run([
                    "ffmpeg", "-y",
                    "-i", str(wav_tmp),
                    "-ar", "44100",
                    "-ac", "2",
                    "-b:a", "192k",
                    str(saida)
                ])
                if wav_tmp.exists():
                    wav_tmp.unlink()
                print(f"✅ Áudio salvo: {saida.name}")
                return saida


def _tocar_audio(path: Path):
    """Toca um arquivo de áudio no terminal (melhor esforço)."""
    players = ["aplay", "paplay", "ffplay"]
    for player in players:
        if shutil.which(player):
            args = [player]
            if player == "ffplay":
                args += ["-nodisp", "-autoexit", "-loglevel", "quiet"]
            args.append(str(path))
            subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    print("   (reprodução não disponível — instale aplay ou ffplay)")

# =========================================


# ============== MENUS =====================

def menu_voz() -> str:
    while True:
        print("\nEscolha a voz:")
        print("1 - Masculina (Antonio) [padrão]")
        print("2 - Feminina  (Francisca)")
        print("3 - Feminina (Talita)")
        print("4 - 🎤 Gravar minha própria voz")
        escolha = input("Opção [Enter = Masculina]: ").strip()

        if escolha in ("", "1"):
            return VOICE_MASCULINA
        elif escolha == "2":
            return VOICE_FEMININA
        elif escolha == "3":
            return VOICE_FEMININA2
        elif escolha == "4":
            return VOICE_GRAVAR
        else:
            print("Opção inválida. Tente novamente.")


def menu_orientacao() -> Tuple[int, int, str]:
    while True:
        print("\nEscolha a orientação do vídeo:")
        print("1 - Retrato (vertical)")
        print("2 - Paisagem (horizontal)")
        escolha = input("Opção: ").strip()

        if escolha == "1":
            return 1080, 1920, "portrait"
        elif escolha == "2":
            return 1920, 1080, "landscape"
        else:
            print("Opção inválida. Tente novamente.")


def menu_modo() -> str:
    while True:
        print("\nEscolha o modo:")
        print("1 - Automático")
        print("2 - Interativo")
        print("3 - Manual (você digita o termo antes da IA)")
        print("4 - Local (usa vídeos da pasta media/)")
        escolha = input("Opção: ").strip()

        if escolha == "1":
            return "auto"
        elif escolha == "2":
            return "interactive"
        elif escolha == "3":
            return "manual"
        elif escolha == "4":
            return "local"
        else:
            print("Opção inválida. Tente novamente.")


def menu_quebra() -> str:
    """Pergunta ao usuário como o texto deve ser dividido em segmentos (clips)."""
    while True:
        print("\nEscolha como dividir o texto em clipes:")
        print("1 - Por pontuação  (. ; ?)  [padrão]")
        print("2 - Por parágrafo  (linha em branco)")
        escolha = input("Opção [Enter = Pontuação]: ").strip()

        if escolha in ("", "1"):
            return "pontuacao"
        elif escolha == "2":
            return "paragrafo"
        else:
            print("Opção inválida. Tente novamente.")

# =========================================


# ============== TEXTO =====================

def dividir_frases(texto: str) -> List[str]:
    """Divide o texto em segmentos quebrando nas pontuações . ; ?"""
    import re
    texto = texto.replace("\n", " ").strip()
    partes = re.split(r'(?<=[.;?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])', texto)
    frases = [p.strip() for p in partes if p.strip()]
    return frases


def dividir_paragrafos(texto: str) -> List[str]:
    """
    Divide o texto em segmentos por parágrafo.
    Parágrafos são separados por uma ou mais linhas em branco.
    Linhas únicas sem linha em branco entre elas são agrupadas no mesmo parágrafo.
    """
    import re
    # Separa onde há uma ou mais linhas em branco consecutivas
    blocos = re.split(r'\n{2,}', texto.strip())
    paragrafos = []
    for bloco in blocos:
        # Dentro do parágrafo, une as linhas em uma única linha
        linha = " ".join(bloco.splitlines()).strip()
        if linha:
            paragrafos.append(linha)
    return paragrafos


def segmentar_texto(texto: str, modo_quebra: str) -> List[str]:
    """
    Retorna a lista de segmentos de acordo com o modo de quebra escolhido.
    modo_quebra: 'pontuacao' | 'paragrafo'
    """
    if modo_quebra == "paragrafo":
        return dividir_paragrafos(texto)
    return dividir_frases(texto)

# ─────────────────────────────────────────

KEYWORD_CACHE = {}

def palavra_chave_visual(frase: str, orientation_str: str) -> str:
    cache_key = f"{frase}|{orientation_str}"
    if cache_key in KEYWORD_CACHE:
        return KEYWORD_CACHE[cache_key]

    orientacao_desc = "vertical (retrato)" if orientation_str == "portrait" else "horizontal (paisagem)"

    prompt = f"""You are a visual search specialist for stock footage.

Your task: Generate the most effective Pexels search keywords for a video that illustrates the following text in {orientacao_desc} format:
"{frase}"

Rules:
- Output ONLY the keywords, separated by spaces — no explanations, no punctuation
- Write in English
- Maximum 5 words
- Prefer concrete, visual, filmable subjects over abstract concepts
- Use nouns + adjectives or action verbs (e.g. "man walking city street" not "urban lifestyle")
- Think like a cinematographer: what would the camera actually show?
- Avoid generic terms like "concept", "idea", "background", "abstract"
"""
    try:
        result = subprocess.run(
            ["ollama", "run", "qwen2.5:3b", prompt],
            capture_output=True,
            text=True,
            timeout=60
        )
        keyword = result.stdout.strip().lower() if result.returncode == 0 else ""
        if not keyword:
            palavras = frase.lower().split()
            keyword = " ".join(palavras[:2])
    except:
        palavras = frase.lower().split()
        keyword = " ".join(palavras[:2])

    palavras_validas = [p for p in keyword.split() if p not in BLACKLIST and len(p) > 2]
    keyword_final = " ".join(palavras_validas[:5]) if palavras_validas else "nature"

    KEYWORD_CACHE[cache_key] = keyword_final
    return keyword_final

def normalizar_keyword(keyword: str) -> str:
    palavras = [p for p in keyword.split() if p not in BLACKLIST and len(p) > 2]
    return " ".join(palavras[:5]) if palavras else "nature"


def escolher_keyword_interativo(frase: str, keyword_sugerida: str) -> str:
    print(f"\n📝 Frase: \"{frase}\"")
    print(f"🤖 Keyword sugerida pela IA: \"{keyword_sugerida}\"")
    print("  [Enter] Manter  |  [Digite sua keyword] Substituir")
    resposta = input("Keyword: ").strip()
    if resposta:
        keyword = normalizar_keyword(resposta)
        print(f"✏️  Usando sua keyword: \"{keyword}\"")
        return keyword
    print(f"✅ Mantendo keyword da IA: \"{keyword_sugerida}\"")
    return keyword_sugerida


def confirmar_video_interativo(media_path: Path, video_url: str) -> bool:
    tamanho_mb = media_path.stat().st_size / (1024 * 1024)
    print(f"\n🎬 Vídeo baixado: {media_path.name}  ({tamanho_mb:.1f} MB)")
    print(f"   URL: {video_url}")
    print("  [Enter / s] Aceitar  |  [n] Tentar outro vídeo")
    resposta = input("Gostou? ").strip().lower()
    return resposta not in ("n", "nao", "não", "no")

# =========================================


# ============== MÍDIAS LOCAIS =============

EXTENSOES_VIDEO = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}


def eh_imagem(path: Path) -> bool:
    return path.suffix.lower() in EXTENSOES_IMAGEM


def eh_video(path: Path) -> bool:
    return path.suffix.lower() in EXTENSOES_VIDEO


def listar_midias_locais() -> List[Path]:
    """Retorna todos os vídeos e imagens encontrados na pasta media/, ordenados pelo nome."""
    if not MEDIA_DIR.exists():
        return []
    extensoes_aceitas = EXTENSOES_VIDEO | EXTENSOES_IMAGEM
    midias = sorted([
        p for p in MEDIA_DIR.iterdir()
        if p.suffix.lower() in extensoes_aceitas
    ])
    return midias


def preparar_videos_locais(num_frases: int) -> List[Path]:
    midias = listar_midias_locais()
    total_disponiveis = len(midias)

    total_videos  = sum(1 for m in midias if eh_video(m))
    total_imagens = sum(1 for m in midias if eh_imagem(m))

    print(f"\n📂 Modo Local — pasta: {MEDIA_DIR.resolve()}")
    print(f"   Frases detectadas  : {num_frases}")
    print(f"   Mídias necessárias : {num_frases}")
    print(f"   Mídias encontradas : {total_disponiveis}  "
          f"({total_videos} vídeo(s), {total_imagens} imagem(ns))")

    if total_disponiveis == 0:
        print("\n❌ Nenhuma mídia encontrada na pasta media/.")
        print("   Coloque arquivos de vídeo ou imagem na pasta media/ e tente novamente.")
        print(f"   Vídeos : {', '.join(sorted(EXTENSOES_VIDEO))}")
        print(f"   Imagens: {', '.join(sorted(EXTENSOES_IMAGEM))}")
        sys.exit(1)

    if total_disponiveis < num_frases:
        faltam = num_frases - total_disponiveis
        print(f"\n⚠️  Faltam {faltam} mídia(s). As disponíveis serão reutilizadas ciclicamente.")

    print("\nMídias disponíveis:")
    for idx, m in enumerate(midias, 1):
        tamanho_mb = m.stat().st_size / (1024 * 1024)
        tipo = "🎬" if eh_video(m) else "🖼️ "
        print(f"  {idx:>3}. {tipo} {m.name}  ({tamanho_mb:.1f} MB)")

    sequencia = [midias[i % total_disponiveis] for i in range(num_frases)]

    print(f"\nSequência de uso:")
    for idx, m in enumerate(sequencia, 1):
        tipo = "vídeo" if eh_video(m) else "imagem"
        print(f"  Frase {idx} → [{tipo}] {m.name}")

    print("\n[Enter] Continuar  |  [q] Cancelar")
    resp = input(">> ").strip().lower()
    if resp == "q":
        print("Cancelado pelo usuário.")
        sys.exit(0)

    return sequencia

# =========================================


# ============== ÁUDIO =====================

def gerar_audio(texto: str, saida: Path, voz: str, frase_idx: int = 0, total_frases: int = 1):
    """
    Gera (ou grava) o áudio para uma frase.

    Se voz == VOICE_GRAVAR, abre o fluxo interativo de gravação.
    Caso contrário, usa edge-tts (com fallback para gTTS).
    """
    if voz == VOICE_GRAVAR:
        gravar_audio_proprio(texto, saida, frase_idx, total_frases)
        return

    # TTS sintético (comportamento original)
    try:
        import edge_tts
        async def tts():
            t = edge_tts.Communicate(texto, voz)
            await t.save(str(saida))
        asyncio.run(tts())
    except:
        gTTS(text=texto, lang="pt-br").save(saida)

# =========================================


# ============== PEXELS ====================

def buscar_video_pexels(query: str, usados: set, orientation: str) -> Optional[str]:
    headers = {"Authorization": PEXELS_API_KEY}
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers=headers,
        params={"query": query, "per_page": 15, "orientation": orientation},
        timeout=30
    )

    if r.status_code != 200:
        print(f"⚠️ Erro na API Pexels: {r.status_code}")
        return None

    videos = r.json().get("videos", [])
    random.shuffle(videos)

    for v in videos:
        try:
            link = sorted(
                [f for f in v["video_files"] if f.get("width") and f.get("height")],
                key=lambda f: f["width"] * f["height"],
                reverse=True
            )[0]["link"]

            if link not in usados:
                usados.add(link)
                return link
        except:
            continue

    return None

def baixar(url: str, destino: Path):
    with requests.get(url, stream=True, timeout=30) as resp:
        resp.raise_for_status()
        with open(destino, "wb") as f:
            for chunk in resp.iter_content(1024 * 1024):
                f.write(chunk)

# =========================================


# ============== VÍDEO =====================

def video_para_clip(video: Path, audio: Path, saida: Path, out_w: int, out_h: int):
    dur = audio_duration(audio)
    print(f"   🎞️  Gerando clip: duração={dur:.1f}s  vídeo={video.name}  áudio={audio.name}")
    run([
        "ffmpeg", "-y",
        "-stream_loop", "-1",
        "-i", str(video),
        "-i", str(audio),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}",
        "-t", str(dur),
        "-r", str(FPS),
        "-pix_fmt", "yuv420p",
        "-c:v", "libx264",
        "-preset", "fast",
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-avoid_negative_ts", "make_zero",
        "-fflags", "+genpts",
        str(saida)
    ])


def imagem_para_clip(imagem: Path, audio: Path, saida: Path, out_w: int, out_h: int):
    """
    Converte uma imagem estática em um clip de vídeo com a duração do áudio fornecido.
    A imagem é redimensionada e cortada para preencher exatamente out_w x out_h,
    mantendo a proporção original (cover-fit), sem bordas pretas.
    """
    dur = audio_duration(audio)
    print(f"   🖼️  Gerando clip a partir de imagem: duração={dur:.1f}s  imagem={imagem.name}  áudio={audio.name}")
    run([
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", str(imagem),
        "-i", str(audio),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}",
        "-t", str(dur),
        "-r", str(FPS),
        "-pix_fmt", "yuv420p",
        "-c:v", "libx264",
        "-preset", "fast",
        "-tune", "stillimage",
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-avoid_negative_ts", "make_zero",
        "-fflags", "+genpts",
        "-shortest",
        str(saida)
    ])


def concatenar(clips: List[Path], saida: Path):
    clips_validos = []
    for c in clips:
        if not c.exists():
            print(f"⚠️  Clip não encontrado, ignorando: {c}")
            continue
        if c.stat().st_size < 1024:
            print(f"⚠️  Clip muito pequeno ({c.stat().st_size} bytes), ignorando: {c}")
            continue
        clips_validos.append(c)

    if not clips_validos:
        print("❌ Nenhum clip válido para concatenar.")
        sys.exit(1)

    print(f"\n🔗 Concatenando {len(clips_validos)} clip(s)...")

    lista = TMP_DIR / "lista.txt"
    lista.write_text("\n".join(f"file '{c.resolve()}'" for c in clips_validos), encoding="utf-8")
    run([
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(lista),
        "-c:v", "libx264",
        "-preset", "fast",
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-movflags", "+faststart",
        str(saida)
    ])

# =========================================


# ================= MAIN ===================

def main():
    parser = argparse.ArgumentParser(description="Gerador de vídeos com IA")
    parser.add_argument("--texto", required=True)
    parser.add_argument("--saida", required=True)
    parser.add_argument("--orientacao", choices=["retrato", "paisagem"])
    parser.add_argument("--modo", choices=["auto", "interativo", "manual", "local"])
    parser.add_argument("--voz", choices=["masculina", "feminina", "gravar"])
    parser.add_argument("--quebra", choices=["pontuacao", "paragrafo"],
                        help="Como dividir o texto em clipes: 'pontuacao' (padrão) ou 'paragrafo'")
    args = parser.parse_args()

    # ── Seleção de voz ──────────────────────────────────────────────────
    if args.voz == "feminina":
        VOICE = VOICE_FEMININA
        print("🎙️  Voz: Feminina (Francisca)")
    elif args.voz == "masculina":
        VOICE = VOICE_MASCULINA
        print("🎙️  Voz: Masculina (Antonio)")
    elif args.voz == "gravar":
        VOICE = VOICE_GRAVAR
        print("🎤  Modo: Gravação da sua própria voz")
    else:
        VOICE = menu_voz()
        if VOICE == VOICE_GRAVAR:
            print("🎤  Modo: Gravação da sua própria voz")
        else:
            nome = {
                VOICE_FEMININA: "Feminina (Francisca)",
                VOICE_FEMININA2: "Feminina (Talita)",
                VOICE_MASCULINA: "Masculina (Antonio)",
            }.get(VOICE, VOICE)
            print(f"🎙️  Voz selecionada: {nome}")

    # ── Orientação ──────────────────────────────────────────────────────
    if args.orientacao == "retrato":
        OUT_W, OUT_H, ORIENTATION_STR = 1080, 1920, "portrait"
    elif args.orientacao == "paisagem":
        OUT_W, OUT_H, ORIENTATION_STR = 1920, 1080, "landscape"
    else:
        OUT_W, OUT_H, ORIENTATION_STR = menu_orientacao()

    # ── Modo ────────────────────────────────────────────────────────────
    if args.modo == "auto":
        MODO = "auto"
    elif args.modo == "interativo":
        MODO = "interactive"
    elif args.modo == "manual":
        MODO = "manual"
    elif args.modo == "local":
        MODO = "local"
    else:
        MODO = menu_modo()

    # ── Modo de quebra ───────────────────────────────────────────────────
    if args.quebra in ("pontuacao", "paragrafo"):
        MODO_QUEBRA = args.quebra
        label_quebra = "Pontuação (. ; ?)" if MODO_QUEBRA == "pontuacao" else "Parágrafo"
        print(f"✂️   Quebra de clipes: {label_quebra}")
    else:
        MODO_QUEBRA = menu_quebra()
        label_quebra = "Pontuação (. ; ?)" if MODO_QUEBRA == "pontuacao" else "Parágrafo"
        print(f"✂️   Quebra de clipes: {label_quebra}")

    # ── Leitura e segmentação do texto ──────────────────────────────────
    texto = Path(args.texto).read_text(encoding="utf-8")
    frases = segmentar_texto(texto, MODO_QUEBRA)
    total = len(frases)

    if total == 0:
        print("❌ Nenhum segmento encontrado no texto. Verifique o arquivo de entrada.")
        sys.exit(1)

    print(f"📄 Segmentos detectados: {total}")

    TMP_DIR.mkdir(exist_ok=True)
    MEDIA_DIR.mkdir(exist_ok=True)

    # ── Aviso antecipado para modo de gravação ──────────────────────────
    if VOICE == VOICE_GRAVAR:
        print(f"\n🎤  Você gravará {total} frase(s) uma a uma.")
        print("   Certifique-se de que seu microfone está conectado e funcionando.")
        print("   Dependências necessárias: sounddevice  soundfile  numpy")
        print("   Instale com:  pip install sounddevice soundfile numpy\n")

    clips = []
    videos_usados = set()

    # ── Modo local: prepara sequência de mídias antes de começar ────────
    sequencia_local: List[Path] = []
    if MODO == "local":
        sequencia_local = preparar_videos_locais(total)

    # ── Loop principal ───────────────────────────────────────────────────
    for i, frase in enumerate(frases):
        print(f"\n{'='*50}")
        print(f"▶ Processando segmento {i+1}/{total}")

        audio = TMP_DIR / f"{i}.mp3"
        clip  = TMP_DIR / f"{i}.mp4"

        # Gerar / gravar áudio
        gerar_audio(frase, audio, VOICE, frase_idx=i, total_frases=total)
        print("🔊 Áudio pronto")

        # ── Modo local ────────────────────────────────────────────────
        if MODO == "local":
            media_path = sequencia_local[i]
            if eh_imagem(media_path):
                print(f"🖼️  Usando imagem local: {media_path.name}")
                imagem_para_clip(media_path, audio, clip, OUT_W, OUT_H)
            else:
                print(f"📂 Usando vídeo local: {media_path.name}")
                video_para_clip(media_path, audio, clip, OUT_W, OUT_H)

        else:
            # ── Keyword ───────────────────────────────────────────────
            if MODO == "manual":
                print(f"\n📝 Frase: \"{frase}\"")
                termo = input("🔑 Digite o termo de busca (ou Enter para usar a IA): ").strip()
                if termo:
                    keyword = normalizar_keyword(termo)
                    print(f"✏️  Usando seu termo: \"{keyword}\"")
                else:
                    print("🤖 Gerando keyword via IA...")
                    keyword = normalizar_keyword(palavra_chave_visual(frase, ORIENTATION_STR))
                    print(f"🔑 Keyword da IA: \"{keyword}\"")
            else:
                keyword_llm = normalizar_keyword(palavra_chave_visual(frase, ORIENTATION_STR))
                if MODO == "interactive":
                    keyword = escolher_keyword_interativo(frase, keyword_llm)
                else:
                    keyword = keyword_llm
                    print(f"🔑 Keyword: \"{keyword}\"")

            # ── Buscar, baixar e confirmar vídeo ──────────────────────
            while True:
                video_url = buscar_video_pexels(keyword, videos_usados, ORIENTATION_STR)

                if not video_url:
                    print("⚠️ Nenhum vídeo encontrado para essa keyword.")
                    if MODO in ("interactive", "manual"):
                        print("Digite uma nova keyword para tentar novamente:")
                        nova = input("Nova keyword: ").strip()
                        keyword = normalizar_keyword(nova) if nova else "nature"
                    else:
                        print("Gerando novo termo via IA...")
                        KEYWORD_CACHE.pop(f"{frase}|{ORIENTATION_STR}", None)
                        keyword = normalizar_keyword(palavra_chave_visual(frase, ORIENTATION_STR))
                    continue

                media_path = MEDIA_DIR / f"{i}.mp4"
                print("⬇️  Baixando vídeo...")
                baixar(video_url, media_path)

                if MODO in ("interactive", "manual"):
                    if not confirmar_video_interativo(media_path, video_url):
                        print("🔄 Buscando outro vídeo...")
                        continue

                print("🎬 Vídeo aceito")
                break

            video_para_clip(media_path, audio, clip, OUT_W, OUT_H)

        clips.append(clip)
        print("✅ Clip gerado")

    concatenar(clips, Path(f"{args.saida}.mp4"))
    shutil.rmtree(TMP_DIR, ignore_errors=True)

    print(f"\n✅ Vídeo final gerado: {args.saida}.mp4")

if __name__ == "__main__":
    main()