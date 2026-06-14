#!/home/elizeu/.local/share/geradores_de_videos/bin/python3
# -*- coding: utf-8 -*-

import argparse
import asyncio
import os
import random
import re
import shutil
import subprocess
import sys
from dotenv import load_dotenv

# Cores ANSI para melhorar a aparência
class Cores:
    VERMELHO = '\033[91m'
    VERDE = '\033[92m'
    AMARELO = '\033[93m'
    AZUL = '\033[94m'
    MAGENTA = '\033[95m'
    CIANO = '\033[96m'
    BRANCO = '\033[97m'
    NEGRITO = '\033[1m'
    SUBLINHADO = '\033[4m'
    RESET = '\033[0m'

import gc
import json
import hashlib
import torch
import soundfile as sf
from pydub import AudioSegment
from omnivoice import OmniVoice

from pathlib import Path
from typing import List, Optional, Tuple

import requests
from gtts import gTTS

import warnings

os.environ["TRANSFORMERS_NO_ADVISORY_WARNINGS"] = "1"

warnings.filterwarnings("ignore")

from transformers.utils import logging
logging.set_verbosity_error()

# ================= CONFIG =================
FPS = 24
MIN_AUDIO_DUR = 1.0
TMP_DIR = Path(".tmp")
MEDIA_DIR = Path("media")
VOICE_PROFILES_DIR = Path("voice_profiles")  # pasta para perfis de voz salvos

load_dotenv()
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY")
HF_TOKEN = os.getenv("HF_TOKEN")

VOICE_MASCULINA = "pt-BR-AntonioNeural"
VOICE_FEMININA = "pt-BR-FranciscaNeural"
VOICE_FEMININA2 = "pt-BR-TalitaNeural"
VOICE = VOICE_MASCULINA  # padrão

# Modos de voz especiais
VOICE_CLONE = "clone"
VOICE_GRAVAR = "gravar"
_omnivoice_model = None  # singleton do modelo

# ── Cache de perfil de voz clonada ────────────────────────────────────────────
# Estrutura de um perfil salvo em VOICE_PROFILES_DIR/<nome>/profile.json:
#   {
#     "name": "nome do perfil",
#     "ref_audio": "caminho original do .wav",
#     "ref_audio_hash": "md5 do arquivo de referência",
#     "clone_quality": "balanced",
#     "created_at": "2024-01-01T00:00:00",
#     "ref_audio_copy": "ref.wav"   ← cópia local do áudio de referência
#   }
# O áudio de referência é copiado para dentro do perfil para garantir
# que ele continue disponível mesmo que o arquivo original seja movido.
# ─────────────────────────────────────────────────────────────────────────────

# Configurações de gravação de microfone
SAMPLE_RATE = 44100
CHANNELS    = 1

# ── Perfis de qualidade para clonagem de voz ──────────────────────────────────
QUALITY_CONFIG = {
    "fast":     {"num_steps": 4,  "guidance_scale": 3.0},
    "balanced": {"num_steps": 6,  "guidance_scale": 3.5},
    "quality":  {"num_steps": 12, "guidance_scale": 4.5},
}
# ─────────────────────────────────────────────────────────────────────────────

# =========================================

BLACKLIST = {
    "the","and","for","with","this","that",
    "concept","abstract","background","idea"
}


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

# ============== CLONAGEM DE VOZ (OmniVoice) ===========

def carregar_modelo_omnivoice():
    global _omnivoice_model
    if _omnivoice_model is None:
        usar_cuda = torch.cuda.is_available()
        dispositivo = "cuda:0" if usar_cuda else "cpu"
        dtype = torch.float16 if usar_cuda else torch.float32

        print(f"🔹 Carregando modelo OmniVoice em {dispositivo.upper()} ({dtype})...")
        print("   (primeira vez pode demorar)")

        if HF_TOKEN:
            print("   🔑 Autenticando no HuggingFace com HF_TOKEN...")
        else:
            print("   ⚠️  HF_TOKEN não encontrado — downloads podem ser mais lentos.")

        _omnivoice_model = OmniVoice.from_pretrained(
            "k2-fsa/OmniVoice",
            device_map=dispositivo,
            dtype=dtype,
            low_cpu_mem_usage=True,
            token=HF_TOKEN or None,
        )
        print("✅ Modelo OmniVoice carregado.")
    return _omnivoice_model


# ══════════════════════════════════════════════════════════════════════════════
# GERENCIAMENTO DE PERFIS DE VOZ CLONADA
# ══════════════════════════════════════════════════════════════════════════════

def _md5_arquivo(path: str) -> str:
    """Calcula o MD5 de um arquivo para detectar mudanças."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def listar_perfis_voz() -> List[dict]:
    """Retorna lista de perfis de voz salvos, ordenados por nome."""
    VOICE_PROFILES_DIR.mkdir(exist_ok=True)
    perfis = []
    for pasta in sorted(VOICE_PROFILES_DIR.iterdir()):
        json_path = pasta / "profile.json"
        if pasta.is_dir() and json_path.exists():
            try:
                dados = json.loads(json_path.read_text(encoding="utf-8"))
                dados["_path"] = pasta
                perfis.append(dados)
            except Exception:
                pass
    return perfis


def salvar_perfil_voz(nome: str, voice_ref: str, clone_quality: str) -> Path:
    """
    Salva um perfil de voz clonada com o arquivo de referência.
    Retorna o caminho da pasta do perfil.
    """
    from datetime import datetime

    VOICE_PROFILES_DIR.mkdir(exist_ok=True)

    # Sanitiza o nome para usar como nome de pasta
    nome_pasta = re.sub(r"[^\w\-]", "_", nome.strip().lower())
    if not nome_pasta:
        nome_pasta = "perfil_sem_nome"

    pasta = VOICE_PROFILES_DIR / nome_pasta
    pasta.mkdir(exist_ok=True)

    # Copia o arquivo de referência para dentro do perfil
    ref_destino = pasta / "ref.wav"
    shutil.copy2(voice_ref, ref_destino)

    perfil = {
        "name": nome.strip(),
        "ref_audio": str(Path(voice_ref).resolve()),
        "ref_audio_hash": _md5_arquivo(voice_ref),
        "clone_quality": clone_quality,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "ref_audio_copy": "ref.wav",
    }

    (pasta / "profile.json").write_text(
        json.dumps(perfil, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"✅ Perfil \"{nome}\" salvo em: {pasta}")
    return pasta


def excluir_perfil_voz(pasta: Path):
    """Remove um perfil de voz do disco."""
    shutil.rmtree(pasta, ignore_errors=True)
    print(f"🗑️  Perfil removido: {pasta.name}")


def menu_perfis_voz(clone_quality: str) -> Optional[Tuple[str, str]]:
    """
    Exibe menu de perfis de voz salvos.
    Retorna (voice_ref_path, clone_quality) do perfil escolhido,
    ou None se o usuário optar por usar um arquivo novo.
    """
    perfis = listar_perfis_voz()

    print("\n" + "═" * 50)
    print("💾  PERFIS DE VOZ SALVOS")
    print("═" * 50)

    if not perfis:
        print("   (nenhum perfil salvo ainda)")
    else:
        for idx, p in enumerate(perfis, 1):
            data = p.get("created_at", "?")[:10]
            qualidade = p.get("clone_quality", "?")
            print(f"   {idx}. 🎙️  {p['name']}")
            print(f"        Qualidade: {qualidade}  |  Criado: {data}")

    print()
    print("   [número] Usar perfil salvo")
    print("   [n]      Usar arquivo de voz novo")
    if perfis:
        print("   [d]      Excluir um perfil")
    print("═" * 50)

    while True:
        escolha = input("Opção: ").strip().lower()

        if escolha == "n":
            return None

        if escolha == "d" and perfis:
            _menu_excluir_perfil(perfis)
            return menu_perfis_voz(clone_quality)  # reexibe após exclusão

        if escolha.isdigit():
            idx = int(escolha) - 1
            if 0 <= idx < len(perfis):
                perfil = perfis[idx]
                ref_copy = perfil["_path"] / perfil.get("ref_audio_copy", "ref.wav")

                if not ref_copy.exists():
                    print(f"⚠️  Arquivo de referência não encontrado no perfil: {ref_copy}")
                    print("   Selecione outro perfil ou use um arquivo novo.")
                    continue

                qualidade_perfil = perfil.get("clone_quality", clone_quality)
                print(f"✅ Perfil \"{perfil['name']}\" carregado.")
                print(f"   Referência : {ref_copy}")
                print(f"   Qualidade  : {qualidade_perfil}")
                return str(ref_copy), qualidade_perfil
            else:
                print("❌ Número inválido.")
        else:
            print("❌ Opção inválida.")


def _menu_excluir_perfil(perfis: List[dict]):
    """Submenu para excluir um perfil."""
    print("\nQual perfil deseja excluir?")
    for idx, p in enumerate(perfis, 1):
        print(f"   {idx}. {p['name']}")
    print("   [c] Cancelar")

    escolha = input("Opção: ").strip().lower()
    if escolha == "c":
        return
    if escolha.isdigit():
        idx = int(escolha) - 1
        if 0 <= idx < len(perfis):
            excluir_perfil_voz(perfis[idx]["_path"])
        else:
            print("Número inválido.")


def perguntar_salvar_perfil(voice_ref: str, clone_quality: str):
    """
    Pergunta ao usuário se deseja salvar o perfil de voz após o uso.
    Só pergunta se ainda não existe um perfil com o mesmo MD5.
    """
    hash_ref = _md5_arquivo(voice_ref)
    perfis_existentes = listar_perfis_voz()

    for p in perfis_existentes:
        if p.get("ref_audio_hash") == hash_ref:
            print(f"ℹ️  Esta voz já está salva como perfil \"{p['name']}\". Nada a fazer.")
            return

    print("\n💾  Deseja salvar este perfil de voz para reutilizar depois?")
    print("   [Enter/s] Sim   |   [n] Não")
    resp = input(">> ").strip().lower()

    if resp in ("", "s", "sim", "y", "yes"):
        print("📝  Dê um nome para este perfil (ex: 'narrador_masculino'):")
        nome = input("Nome: ").strip()
        if not nome:
            nome = Path(voice_ref).stem
        salvar_perfil_voz(nome, voice_ref, clone_quality)

# ─────────────────────────────────────────────────────────────────────────────


def gerar_audio_clonado_batch(frases: List[str], saidas: List[Path], voice_ref: str, clone_quality: str = "balanced"):
    model = carregar_modelo_omnivoice()
    cfg = QUALITY_CONFIG.get(clone_quality, QUALITY_CONFIG["balanced"])

    print(f"\n🎙️  Gerando {len(frases)} áudio(s) clonado(s) em lote...")
    print(f"   Qualidade: {clone_quality}  |  steps={cfg['num_steps']}  |  guidance={cfg['guidance_scale']}")

    try:
        audios = model.generate(
            text=frases,
            ref_audio=voice_ref,
            num_steps=cfg["num_steps"],
            guidance_scale=cfg["guidance_scale"],
        )
        for audio, saida in zip(audios, saidas):
            _salvar_audio_clonado(audio, saida)
        print("✅ Batch concluído.")

    except (TypeError, Exception) as e:
        print(f"⚠️  Batch não suportado ({e}). Processando frase a frase...")
        for i, (frase, saida) in enumerate(zip(frases, saidas)):
            print(f"   [{i+1}/{len(frases)}] \"{frase[:60]}{'...' if len(frase) > 60 else ''}\"")
            try:
                audio = model.generate(
                    text=frase,
                    ref_audio=voice_ref,
                    num_steps=cfg["num_steps"],
                    guidance_scale=cfg["guidance_scale"],
                )
            except TypeError:
                audio = model.generate(text=frase, ref_audio=voice_ref)
            _salvar_audio_clonado(audio[0] if isinstance(audio, (list, tuple)) else audio, saida)


def _salvar_audio_clonado(audio, saida: Path):
    wav_tmp = saida.with_suffix(".wav")
    sf.write(str(wav_tmp), audio, 24000)
    AudioSegment.from_wav(str(wav_tmp)).export(str(saida), format="mp3")
    wav_tmp.unlink(missing_ok=True)


def gerar_audio_clonado(texto: str, saida: Path, voice_ref: str, clone_quality: str = "balanced"):
    model = carregar_modelo_omnivoice()
    cfg = QUALITY_CONFIG.get(clone_quality, QUALITY_CONFIG["balanced"])

    print(f"   🎙️  Clonando voz: \"{texto[:60]}{'...' if len(texto) > 60 else ''}\"")
    print(f"        steps={cfg['num_steps']}  guidance={cfg['guidance_scale']}")

    try:
        audio = model.generate(
            text=texto,
            ref_audio=voice_ref,
            num_steps=cfg["num_steps"],
            guidance_scale=cfg["guidance_scale"],
        )
    except TypeError:
        audio = model.generate(text=texto, ref_audio=voice_ref)

    resultado = audio[0] if isinstance(audio, (list, tuple)) else audio
    _salvar_audio_clonado(resultado, saida)


# ============== GRAVAÇÃO DE VOZ ===========

def gravar_audio_proprio(frase: str, saida: Path, i: int, total: int) -> Path:
    try:
        import sounddevice as sd
        import numpy as np
    except ImportError:
        print("\n❌ Dependências de gravação não encontradas.")
        print("   Instale com:  pip install sounddevice numpy")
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
            input()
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

        print("\n  [p] Ouvir gravação   |   [Enter] Aceitar   |   [r] Regravar")
        while True:
            acao = input(">> ").strip().lower()
            if acao == "p":
                _tocar_audio(wav_tmp)
                print("\n  [Enter] Aceitar   |   [r] Regravar")
            elif acao == "r":
                break
            else:
                audio_seg = AudioSegment.from_wav(str(wav_tmp))
                audio_seg.export(str(saida), format="mp3")
                wav_tmp.unlink(missing_ok=True)
                print(f"✅ Áudio salvo: {saida.name}")
                return saida


def _tocar_audio(path: Path):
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
        print(f"\n{Cores.CIANO}{Cores.NEGRITO}Escolha a voz:{Cores.RESET}")
        print(f"  {Cores.VERDE}1{Cores.RESET} - Masculina (Antonio) {Cores.AMARELO}[padrão]{Cores.RESET}")
        print(f"  {Cores.VERDE}2{Cores.RESET} - Feminina  (Francisca)")
        print(f"  {Cores.VERDE}3{Cores.RESET} - Feminina (Talita)")
        print(f"  {Cores.VERDE}4{Cores.RESET} - 🎙️  Clonar voz (OmniVoice)")
        print(f"  {Cores.VERDE}5{Cores.RESET} - 🎤  Gravar minha própria voz")
        escolha = input(f"\n{Cores.AZUL}Opção [Enter = Masculina]: {Cores.RESET}").strip()

        if escolha in ("", "1"):
            return VOICE_MASCULINA
        elif escolha == "2":
            return VOICE_FEMININA
        elif escolha == "3":
            return VOICE_FEMININA2
        elif escolha == "4":
            return VOICE_CLONE
        elif escolha == "5":
            return VOICE_GRAVAR
        else:
            print(f"{Cores.VERMELHO}Opção inválida. Tente novamente.{Cores.RESET}")


def menu_orientacao() -> Tuple[int, int, str]:
    while True:
        print(f"\n{Cores.CIANO}{Cores.NEGRITO}Escolha a orientação do vídeo:{Cores.RESET}")
        print(f"  {Cores.VERDE}1{Cores.RESET} - Retrato (vertical)")
        print(f"  {Cores.VERDE}2{Cores.RESET} - Paisagem (horizontal)")
        escolha = input(f"\n{Cores.AZUL}Opção: {Cores.RESET}").strip()

        if escolha == "1":
            return 1080, 1920, "portrait"
        elif escolha == "2":
            return 1920, 1080, "landscape"
        else:
            print(f"{Cores.VERMELHO}Opção inválida. Tente novamente.{Cores.RESET}")


def menu_modo() -> str:
    while True:
        print(f"\n{Cores.CIANO}{Cores.NEGRITO}Escolha o modo:{Cores.RESET}")
        print(f"  {Cores.VERDE}1{Cores.RESET} - Automático (baixa os vídeos automaticamente do pexels)")
        print(f"  {Cores.VERDE}2{Cores.RESET} - Interativo (termos de busca gerados pela IA podem ser editados)")
        print(f"  {Cores.VERDE}3{Cores.RESET} - Manual (você digita o termo antes da IA)")
        print(f"  {Cores.VERDE}4{Cores.RESET} - Local (usa vídeos da pasta media/)")
        escolha = input(f"\n{Cores.AZUL}Opção: {Cores.RESET}").strip()

        if escolha == "1":
            return "auto"
        elif escolha == "2":
            return "interactive"
        elif escolha == "3":
            return "manual"
        elif escolha == "4":
            return "local"
        else:
            print(f"{Cores.VERMELHO}Opção inválida. Tente novamente.{Cores.RESET}")


def menu_quebra() -> str:
    while True:
        print(f"\n{Cores.CIANO}{Cores.NEGRITO}Escolha como dividir o texto em clipes:{Cores.RESET}")
        print(f"  {Cores.VERDE}1{Cores.RESET} - Por pontuação  (. ; ? !)  {Cores.AMARELO}[padrão]{Cores.RESET}")
        print(f"  {Cores.VERDE}2{Cores.RESET} - Por parágrafo  (linha em branco)")
        escolha = input(f"\n{Cores.AZUL}Opção [Enter = Pontuação]: {Cores.RESET}").strip()

        if escolha in ("", "1"):
            return "pontuacao"
        elif escolha == "2":
            return "paragrafo"
        else:
            print(f"{Cores.VERMELHO}Opção inválida. Tente novamente.{Cores.RESET}")


def menu_clone_quality() -> str:
    while True:
        print("\nEscolha a qualidade da clonagem de voz:")
        print("1 - Rápido (fast)")
        print("    steps=4 | guidance=3.0")
        print("    Muito veloz para automação e rascunhos")

        print("\n2 - Balanceado (balanced) [padrão]")
        print("    steps=6 | guidance=3.5")
        print("    Melhor equilíbrio entre qualidade e velocidade")

        print("\n3 - Alta qualidade (quality)")
        print("    steps=12 | guidance=4.5")
        print("    Mais natural, porém mais lento")

        escolha = input("\nOpção [Enter = Balanceado]: ").strip()

        if escolha in ("", "2"):
            return "balanced"
        elif escolha == "1":
            return "fast"
        elif escolha == "3":
            return "quality"
        else:
            print("Opção inválida. Tente novamente.")

# =========================================


# ============== TEXTO =====================

def dividir_frases(texto: str) -> List[str]:
    texto = texto.replace("\n", " ").strip()
    partes = re.split(r'(?<=[.;?!])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])', texto)
    frases = [p.strip() for p in partes if p.strip()]
    return frases


def dividir_paragrafos(texto: str) -> List[str]:
    blocos = re.split(r'\n{2,}', texto.strip())
    paragrafos = []
    for bloco in blocos:
        linha = " ".join(bloco.splitlines()).strip()
        if linha:
            paragrafos.append(linha)
    return paragrafos


def segmentar_texto(texto: str, modo_quebra: str) -> List[str]:
    if modo_quebra == "paragrafo":
        return dividir_paragrafos(texto)
    return dividir_frases(texto)

# ─────────────────────────────────────────

# ══════════════════════════════════════════════════════════════════════════════
# CACHE DE KEYWORDS
# KEYWORD_CACHE    → frase → keyword gerada pela IA
# PEXELS_ZERO_RESULTS → queries que já retornaram 0 resultados nesta sessão
# ══════════════════════════════════════════════════════════════════════════════
KEYWORD_CACHE: dict = {}
PEXELS_ZERO_RESULTS: set = set()


# ──────────────────────────────────────────────────────────────────────────────
# STOPWORDS e termos genéricos que prejudicam a busca visual no Pexels
# Adaptado para PT-BR
# ──────────────────────────────────────────────────────────────────────────────

_STOPWORDS_PEXELS = {
    # Artigos
    "a", "o", "as", "os",
    "um", "uma", "uns", "umas",

    # Preposições
    "de", "da", "do", "das", "dos",
    "em", "no", "na", "nos", "nas",
    "por", "para", "pra", "pro",
    "com", "sem", "sob", "sobre",
    "entre", "até", "desde",
    "durante", "após", "antes",
    "contra",

    # Conectivos
    "e", "ou", "mas", "porém",
    "porque", "pois", "como",
    "que", "quando", "onde",
    "enquanto", "então",

    # Pronomes
    "eu", "tu", "ele", "ela",
    "nós", "eles", "elas",
    "me", "te", "se",
    "meu", "minha",
    "seu", "sua",
    "este", "esta",
    "esse", "essa",
    "isso", "isto", "aquilo",

    # Verbos auxiliares comuns
    "ser", "estar", "ter",
    "haver", "foi", "era",
    "são", "vai", "vou",
    "ir", "pode", "podem",

    # Ruído em prompts
    "já", "também",
    "sobre", "tipo",
    "forma", "modo"
}


_GENERICAS_PEXELS = {

    # Conceitos abstratos
    "conceito",
    "abstração",
    "ideia",
    "processo",
    "sistema",
    "elemento",
    "aspecto",
    "fator",
    "situação",
    "contexto",
    "cenário",

    # Palavras vagas
    "coisa",
    "coisas",
    "algo",
    "alguém",
    "tudo",
    "nada",

    # Metapalavras
    "tipo",
    "forma",
    "modo",
    "caso",
    "nível",
    "parte",
    "ponto",
    "lado",

    # Muito genéricas
    "pessoa",
    "pessoas",
    "grupo",
    "vida",
    "mundo",
    "tempo",

    # Verbos ruins para busca visual
    "fazer",
    "ser",
    "estar",
    "ter",
    "ir",
    "vir",
    "acontecer",
    "mudar",
    "criar",
    "mostrar",
    "parecer",
    "continuar",
    "começar",
    "seguir",

    # Termos que poluem resultados stock
    "background",
    "fundo",
    "abstract",
    "abstrato"
}


# ──────────────────────────────────────────────────────────────────────────────
# NICHO — obrigatório, sempre digitado pelo usuário
# ──────────────────────────────────────────────────────────────────────────────

def detectar_nicho(texto: str) -> str:
    print("\n🏷️  Defina o nicho do vídeo (obrigatório).")
    print("   Exemplos: python programming, christian motivation, fitness workout")

    while True:
        nicho = input("Nicho: ").strip().lower()
        if nicho:
            print(f'🏷  Nicho usado: "{nicho}"')
            return nicho
        print("⚠️  O nicho não pode estar vazio. Tente novamente.")


# ──────────────────────────────────────────────────────────────────────────────
# GERAÇÃO DE QUERY VISUAL (Ollama)
# ──────────────────────────────────────────────────────────────────────────────

def palavra_chave_visual(frase: str, orientation_str: str, nicho: str = "") -> str:
    cache_key = f"{frase}|{orientation_str}|{nicho}"

    if cache_key in KEYWORD_CACHE:
        return KEYWORD_CACHE[cache_key]

    orientacao_desc = "vertical portrait" if orientation_str == "portrait" else "horizontal landscape"
    contexto_nicho = f'Video niche: {nicho}\n' if nicho else ""

    prompt = f"""You generate short natural search phrases for stock footage.
Create ONE concise Pexels search phrase.
Orientation: {orientacao_desc}
{contexto_nicho}
Sentence: "{frase}"
Rules: Return only one search phrase, 3 to 7 words, English only, concrete visual scene, use niche context, no lists, no punctuation.
Examples: man coding on laptop at night / woman praying in candle light"""

    try:
        result = subprocess.run(
            ["ollama", "run", "qwen2.5:3b"],  # ← removido --num-ctx
            input=prompt,
            capture_output=True,
            text=True,
            timeout=240,  # ← aumentado para casos mais complexos
        )

        # Log do erro real para debug
        if result.returncode != 0:
            print(f"   ⚠️  Ollama erro (returncode={result.returncode}): {result.stderr.strip()[:200]}")
            raise Exception(f"returncode={result.returncode}")

        keyword = result.stdout.strip().lower()
        
        if not keyword:
            raise Exception("resposta vazia")

        keyword = normalizar_keyword(keyword)

    except Exception as e:
        print(f"   ⚠️  Ollama falhou: {e} — usando fallback")
        keyword = fallback_semantico(frase, nicho)

    KEYWORD_CACHE[cache_key] = keyword
    return keyword


def fallback_semantico(frase: str, nicho: str = "") -> str:
    """
    Fallback para quando o Ollama falha na geração da keyword principal.

    - len(palavras) < 2  → retorna 1ª palavra do nicho ou "nature landscape"
    - len(palavras) >= 2 → chama o Ollama para gerar 5 palavras visuais
                           relacionadas ao nicho e monta a query a partir delas.
                           Se o Ollama falhar novamente, usa palavras da frase
                           + 1ª palavra do nicho como último recurso.
    """
    palavras = [p for p in frase.lower().split() if len(p) > 3]

    if len(palavras) < 2:
        return nicho.split()[0] if nicho else "nature landscape"

    # ── len(palavras) >= 2: pede ao Ollama 5 palavras visuais do nicho ──
    contexto_frase = " ".join(palavras[:6])
    contexto_nicho = nicho if nicho else "general"

    prompt = f"""You are a visual keyword assistant.

Given a sentence fragment and a niche, output EXACTLY 5 short English words
that describe a concrete visual stock footage scene related to the niche.

Niche: {contexto_nicho}
Sentence fragment: "{contexto_frase}"

Rules:
- Output exactly 5 words, one per line
- Each word must be a concrete visual noun or adjective
- No verbs, no articles, no punctuation
- English only
- Words must relate to the niche when possible

Output (5 words, one per line):""".strip()

    try:
        result = subprocess.run(
            ["ollama", "run", "qwen2.5:3b", "--num-ctx", "2048"],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=240, # <-- aumentado para fallback mais complexo
        )

        if result.returncode == 0 and result.stdout.strip():
            linhas = [
                re.sub(r"[^a-zA-Z]", "", ln).lower().strip()
                for ln in result.stdout.strip().splitlines()
            ]
            # Filtra linhas válidas: apenas palavras puras com tamanho razoável
            palavras_nicho = [w for w in linhas if 2 < len(w) <= 20][:5]

            if len(palavras_nicho) >= 2:
                query = " ".join(palavras_nicho)
                print(f"   🔀 Fallback Ollama-nicho: \"{query}\"")
                return query

    except Exception as exc:
        print(f"   ⚠️  Fallback Ollama falhou: {exc}")

    # Último recurso: primeiras palavras da frase + 1ª palavra do nicho
    base = " ".join(palavras[:3])
    sufixo = nicho.split()[0] if nicho else ""
    return f"{base} {sufixo}".strip()


def normalizar_keyword(keyword: str) -> str:
    palavras = []
    for p in keyword.split():
        p = p.lower().strip()
        if p not in BLACKLIST:
            palavras.append(p)

    frase = " ".join(palavras[:7])
    return frase if frase else "nature landscape"


# ──────────────────────────────────────────────────────────────────────────────
# SIMPLIFICAÇÃO PROGRESSIVA DE KEYWORDS PARA PEXELS
# ──────────────────────────────────────────────────────────────────────────────

def simplificar_keyword(keyword: str, max_words: int = 3) -> str:
    """
    Reduz uma keyword de 5-7 palavras ao núcleo semântico visual,
    removendo stopwords e termos genéricos.
    """
    palavras = keyword.lower().split()
    filtradas = [
        p for p in palavras
        if p not in _STOPWORDS_PEXELS
        and p not in _GENERICAS_PEXELS
        and len(p) > 2
    ]
    resultado = " ".join(filtradas[:max_words])
    return resultado if resultado else keyword.split()[0]


def extrair_termo_nicho(nicho: str, max_words: int = 2) -> str:
    """Extrai o núcleo do nicho como termo de busca de último recurso."""
    if not nicho:
        return ""
    palavras = [p for p in nicho.split() if p not in _STOPWORDS_PEXELS and len(p) > 2]
    return " ".join(palavras[:max_words])


# ──────────────────────────────────────────────────────────────────────────────
# BUSCA INTERATIVA
# ──────────────────────────────────────────────────────────────────────────────

def escolher_keyword_interativo(frase: str, keyword_sugerida: str) -> str:
    print(f'\n📝 Frase: "{frase}"')
    print(f'🤖 Busca sugerida: "{keyword_sugerida}"')
    print(" [Enter] manter | digite outra busca")

    resposta = input("Busca: ").strip()

    if resposta:
        keyword = normalizar_keyword(resposta)
        print(f'✏️ Usando: "{keyword}"')
        return keyword

    print(f'✅ Mantendo: "{keyword_sugerida}"')
    return keyword_sugerida


def confirmar_video_interativo(media_path: Path, video_url: str) -> bool:
    tamanho_mb = media_path.stat().st_size / (1024 * 1024)
    print(f'\n🎬 {media_path.name} ({tamanho_mb:.1f} MB)')
    print(f'URL: {video_url}')
    print("[Enter/s] Aceitar | n tentar outro")

    resposta = input("Gostou? ").strip().lower()
    return resposta not in ("n", "nao", "não", "no")


# ──────────────────────────────────────────────────────────────────────────────
# PRÉ-AQUECIMENTO DE CACHE EM MODO AUTO
# ──────────────────────────────────────────────────────────────────────────────

def gerar_keywords_batch(
    frases: List[str],
    orientation_str: str,
    nicho: str,
    modo: str,
    indices_faltantes: Optional[set] = None,
) -> None:
    """
    Pré-gera e cacheia keywords para as frases ANTES do loop principal.
    Só executa em modo 'auto'.
    Quando indices_faltantes é fornecido, gera keywords apenas para esses índices
    (útil ao reutilizar clips existentes).
    """
    if modo != "auto":
        return

    total = len(frases)
    indices_gerar = indices_faltantes if indices_faltantes is not None else set(range(total))
    n_gerar = len(indices_gerar)

    if n_gerar == 0:
        print("\n🔑 Todos os clips serão reutilizados — nenhuma keyword a gerar.")
        return

    print(f"\n🔑 Pré-gerando {n_gerar} keyword(s) via IA (modo auto)...")

    contador = 0
    for i, frase in enumerate(frases):
        if i not in indices_gerar:
            continue
        contador += 1
        cache_key = f"{frase}|{orientation_str}|{nicho}"
        if cache_key in KEYWORD_CACHE:
            print(f"   [{contador}/{n_gerar}] ✅ Cache: \"{KEYWORD_CACHE[cache_key]}\"")
            continue
        try:
            kw = palavra_chave_visual(frase, orientation_str, nicho)
            print(f"   [{contador}/{n_gerar}] 🔑 \"{kw}\"")
        except Exception as exc:
            print(f"   [{contador}/{n_gerar}] ⚠️  Falha: {exc}")

    print("✅ Cache de keywords pronto.\n")


# ============== MÍDIAS LOCAIS =============

EXTENSOES_VIDEO = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}


def eh_imagem(path: Path) -> bool:
    return path.suffix.lower() in EXTENSOES_IMAGEM


def eh_video(path: Path) -> bool:
    return path.suffix.lower() in EXTENSOES_VIDEO


def listar_midias_locais() -> List[Path]:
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

def gerar_audio(texto: str, saida: Path, voz: str, frase_idx: int = 0, total_frases: int = 1,
                voice_ref: str = None, clone_quality: str = "balanced"):
    if voz == VOICE_CLONE:
        if not voice_ref:
            print("❌ Arquivo de voz de referência não fornecido (--voice-ref).")
            sys.exit(1)
        gerar_audio_clonado(texto, saida, voice_ref, clone_quality=clone_quality)
        return

    if voz == VOICE_GRAVAR:
        gravar_audio_proprio(texto, saida, frase_idx, total_frases)
        return

    try:
        import edge_tts
        async def tts():
            t = edge_tts.Communicate(texto, voz)
            await t.save(str(saida))
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(tts())
        finally:
            loop.close()
    except Exception:
        gTTS(text=texto, lang="pt-br").save(saida)

# =========================================


# ══════════════════════════════════════════════════════════════════════════════
# BUSCA NO PEXELS — CASCATA COM 7 NÍVEIS DE FALLBACK
# ══════════════════════════════════════════════════════════════════════════════

def _pexels_request(
    query: str,
    usados: set,
    orientation: str,
    per_page: int = 15,
) -> Optional[str]:
    """
    Faz uma única requisição ao Pexels e devolve a melhor URL ainda não usada.
    """
    headers = {"Authorization": PEXELS_API_KEY}
    try:
        r = requests.get(
            "https://api.pexels.com/videos/search",
            headers=headers,
            params={"query": query, "per_page": per_page, "orientation": orientation},
            timeout=60,
        )
    except requests.RequestException as exc:
        print(f"   ⚠️  Erro de rede Pexels: {exc}")
        return None

    if r.status_code == 429:
        import time
        print("   ⚠️  Rate limit Pexels — aguardando 5s...")
        time.sleep(5)
        return None

    if r.status_code != 200:
        print(f"   ⚠️  Erro na API Pexels: {r.status_code}")
        return None

    videos = r.json().get("videos", [])
    if not videos:
        return None

    random.shuffle(videos)
    for v in videos:
        try:
            arquivos = [f for f in v["video_files"] if f.get("width") and f.get("height")]
            if not arquivos:
                continue
            link = sorted(arquivos, key=lambda f: f["width"] * f["height"], reverse=True)[0]["link"]
            if link not in usados:
                usados.add(link)
                return link
        except (KeyError, IndexError):
            continue

    return None


def buscar_video_pexels(
    query: str,
    usados: set,
    orientation: str,
    nicho: str = "",
) -> Optional[str]:
    """
    Busca em cascata no Pexels com 7 níveis de fallback progressivo.
    """

    def tentar(termo: str, per_page: int = 15, label: str = "") -> Optional[str]:
        termo = termo.strip()
        if not termo:
            return None
        cache_key = f"{termo}|{orientation}"
        if cache_key in PEXELS_ZERO_RESULTS:
            print(f"   ⏭️  Pulando '{termo}' (sem resultados anteriores)")
            return None
        print(f"   🔍 Buscando{label}: \"{termo}\"  (per_page={per_page})")
        url = _pexels_request(termo, usados, orientation, per_page)
        if url:
            return url
        PEXELS_ZERO_RESULTS.add(cache_key)
        return None

    # ── Nível 0: query completa, poucos resultados
    url = tentar(query, per_page=15, label=" (completa)")
    if url:
        return url

    # ── Nível 1: query completa, mais resultados
    url = tentar(query, per_page=80, label=" (completa +resultados)")
    if url:
        return url

    # ── Nível 2: simplificada a 3 palavras
    q2 = simplificar_keyword(query, max_words=3)
    if q2 != query:
        url = tentar(q2, per_page=30, label=" (simplificada 3p)")
        if url:
            return url

    # ── Nível 3: simplificada a 2 palavras
    q3 = simplificar_keyword(query, max_words=2)
    if q3 not in (query, q2):
        url = tentar(q3, per_page=30, label=" (simplificada 2p)")
        if url:
            return url

    # ── Nível 4: apenas o nicho
    q4 = extrair_termo_nicho(nicho, max_words=2)
    if q4 and q4 not in (query, q2, q3):
        url = tentar(q4, per_page=15, label=" (nicho)")
        if url:
            return url

    # ── Nível 5: primeira palavra da query original
    primeira = query.split()[0] if query.split() else ""
    if primeira and primeira not in (query, q2, q3, q4):
        url = tentar(primeira, per_page=15, label=" (1ª palavra)")
        if url:
            return url

    # ── Nível 6: termos genéricos seguros por orientação
    genericos = (
        ["person talking", "business meeting", "city street",
         "nature landscape", "technology screen", "office work",
         "team collaboration", "urban life"]
        if orientation == "landscape"
        else ["person walking", "smartphone screen", "urban lifestyle",
              "fitness workout", "nature close up", "coffee shop",
              "woman thinking", "man working"]
    )
    random.shuffle(genericos)
    for g in genericos:
        url = tentar(g, per_page=15, label=" (genérico)")
        if url:
            return url

    print("   ❌ Nenhum vídeo encontrado em nenhum nível de fallback.")
    return None


# ============== DOWNLOAD ==================

def baixar(url: str, destino: Path):
    with requests.get(url, stream=True, timeout=60) as resp:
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
    dur = audio_duration(audio)
    print(f"🎞️ Gerando clip estilo película: {imagem.name} + {audio.name} ({dur:.1f}s)")

    filtro = (
        f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
        f"crop={out_w}:{out_h}"
    )

    run([
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", str(imagem),
        "-i", str(audio),
        "-vf", filtro,
        "-r", "24",
        "-pix_fmt", "yuv420p",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "22",
        "-tune", "film",
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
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
    parser.add_argument("--voz", choices=["masculina", "feminina", "clonar", "gravar"])
    parser.add_argument("--voice-ref", dest="voice_ref",
                        help="Arquivo de voz de referência (.wav) para clonagem com OmniVoice")
    parser.add_argument("--quebra", choices=["pontuacao", "paragrafo"],
                        help="Como dividir o texto em clipes: 'pontuacao' (padrão) ou 'paragrafo'")
    parser.add_argument(
        "--clone-quality",
        dest="clone_quality",
        choices=["fast", "balanced", "quality"],
        default=None,
    )
    parser.add_argument("--nicho", help="Nicho do vídeo (obrigatório para modo auto/interativo/manual)")
    args = parser.parse_args()

    # ── Seleção de voz ──────────────────────────────────────────────────
    if args.voz == "feminina":
        VOICE = VOICE_FEMININA
        print("🎙️  Voz: Feminina (Francisca)")
    elif args.voz == "masculina":
        VOICE = VOICE_MASCULINA
        print("🎙️  Voz: Masculina (Antonio)")
    elif args.voz == "clonar":
        VOICE = VOICE_CLONE
        print("🎤  Modo: Clonagem de voz com OmniVoice")
    elif args.voz == "gravar":
        VOICE = VOICE_GRAVAR
        print("🎤  Modo: Gravação da sua própria voz")
    else:
        VOICE = menu_voz()
        if VOICE == VOICE_CLONE:
            print("🎤  Modo: Clonagem de voz com OmniVoice")
        elif VOICE == VOICE_GRAVAR:
            print("🎤  Modo: Gravação da sua própria voz")
        else:
            nome = {
                VOICE_FEMININA: "Feminina (Francisca)",
                VOICE_FEMININA2: "Feminina (Talita)",
                VOICE_MASCULINA: "Masculina (Antonio)",
            }.get(VOICE, VOICE)
            print(f"🎙️  Voz selecionada: {nome}")

    # ── Qualidade de clonagem ───────────────────────────────────────────
    CLONE_QUALITY = "balanced"
    if VOICE == VOICE_CLONE:
        if args.clone_quality:
            CLONE_QUALITY = args.clone_quality
        else:
            CLONE_QUALITY = menu_clone_quality()
        labels = {"fast": "Rápido", "balanced": "Balanceado", "quality": "Qualidade"}
        print(f"⚡  Qualidade de clonagem: {labels[CLONE_QUALITY]}")

    # ── Validação do arquivo de referência ─────────────────────────────
    VOICE_REF = None
    _salvar_perfil_ao_final = False
    if VOICE == VOICE_CLONE:
        if args.voice_ref:
            # Arquivo passado via argumento de linha de comando
            VOICE_REF = args.voice_ref
            if not os.path.exists(VOICE_REF):
                print(f"❌ Arquivo de voz de referência não encontrado: {VOICE_REF}")
                sys.exit(1)
            print(f"✅ Voz de referência: {VOICE_REF}")
            # Oferece salvar o perfil ao final (fluxo via CLI)
            _salvar_perfil_ao_final = True
        else:
            # Fluxo interativo: exibe menu de perfis salvos
            _salvar_perfil_ao_final = False
            resultado_perfil = menu_perfis_voz(CLONE_QUALITY)

            if resultado_perfil is not None:
                # Usuário escolheu um perfil salvo
                VOICE_REF, CLONE_QUALITY = resultado_perfil
                labels = {"fast": "Rápido", "balanced": "Balanceado", "quality": "Qualidade"}
                print(f"⚡  Qualidade atualizada pelo perfil: {labels.get(CLONE_QUALITY, CLONE_QUALITY)}")
            else:
                # Usuário quer usar arquivo novo
                print("\n🎤  Informe o caminho do arquivo de voz de referência (.wav):")
                print("   💡 Use um clipe de 5 a 15 segundos para melhor desempenho.")
                VOICE_REF = input("Caminho: ").strip()

                if not os.path.exists(VOICE_REF):
                    print(f"❌ Arquivo de voz de referência não encontrado: {VOICE_REF}")
                    sys.exit(1)
                print(f"✅ Voz de referência: {VOICE_REF}")
                _salvar_perfil_ao_final = True  # perguntará ao final se quer salvar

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

    # ── Modo de quebra ──────────────────────────────────────────────────
    if args.quebra in ("pontuacao", "paragrafo"):
        MODO_QUEBRA = args.quebra
    else:
        MODO_QUEBRA = menu_quebra()
    label_quebra = "Pontuação (. ; ? !)" if MODO_QUEBRA == "pontuacao" else "Parágrafo"
    print(f"✂️   Quebra de clipes: {label_quebra}")

    # ── Leitura e segmentação do texto ──────────────────────────────────
    texto = Path(args.texto).read_text(encoding="utf-8")
    frases = segmentar_texto(texto, MODO_QUEBRA)
    total = len(frases)

    if total == 0:
        print("❌ Nenhum segmento encontrado no texto.")
        sys.exit(1)

    print(f"📄 Segmentos detectados: {total}")

    # ── Reutilização de clips existentes em .tmp ─────────────────────────
    REUTILIZAR_CLIPS = False
    clips_existentes: set = set()

    if TMP_DIR.exists():
        clips_encontrados = sorted(TMP_DIR.glob("*.mp4"))
        clips_validos_tmp = [
            c for c in clips_encontrados
            if c.stat().st_size > 1024
        ]
        if clips_validos_tmp:
            indices_encontrados = []
            for c in clips_validos_tmp:
                if c.stem.isdigit():
                    indices_encontrados.append(int(c.stem))

            print(f"\n♻️  Encontrados {len(clips_validos_tmp)} clip(s) na pasta .tmp:")
            for idx in sorted(indices_encontrados):
                c = TMP_DIR / f"{idx}.mp4"
                tamanho_mb = c.stat().st_size / (1024 * 1024)
                frase_preview = frases[idx][:60] + ("..." if len(frases[idx]) > 60 else "") if idx < total else "?"
                print(f"   [{idx+1:>2}/{total}] {c.name}  ({tamanho_mb:.1f} MB)  \"{frase_preview}\"")

            faltando = [i for i in range(total) if i not in indices_encontrados]
            if faltando:
                print(f"\n   Clips faltando: {len(faltando)}  → segmentos {[i+1 for i in faltando]}")
            else:
                print(f"\n   ✅ Todos os {total} clips estão presentes.")

            print("\n   [Enter/s] Reutilizar clips existentes (gera só os faltantes)")
            print("   [n]       Ignorar e gerar tudo do zero")
            resp_tmp = input(">> ").strip().lower()

            if resp_tmp not in ("n", "nao", "não", "no"):
                REUTILIZAR_CLIPS = True
                clips_existentes = set(indices_encontrados)
                print(f"♻️  Reutilizando {len(clips_existentes)} clip(s). Gerando {len(faltando)} novo(s).")
            else:
                print("🔄 Ignorando clips existentes — gerando tudo do zero.")

    TMP_DIR.mkdir(exist_ok=True)
    MEDIA_DIR.mkdir(exist_ok=True)

    # ── Aviso antecipado para modos especiais de áudio ──────────────────
    if VOICE == VOICE_CLONE:
        print(f"\n🎤  Modo OmniVoice: {total} frase(s) serão geradas clonando a voz de referência.")
        print(f"   Referência : {VOICE_REF}")
        print(f"   Qualidade  : {CLONE_QUALITY}  (steps={QUALITY_CONFIG[CLONE_QUALITY]['num_steps']})")
        dispositivo = "GPU (CUDA)" if torch.cuda.is_available() else "CPU"
        dtype_str = "float16 (GPU)" if torch.cuda.is_available() else "float32 (CPU)"
        print(f"   Dispositivo: {dispositivo}  |  dtype={dtype_str}")
        token_status = "✅ autenticado" if HF_TOKEN else "⚠️  sem token"
        print(f"   HuggingFace: {token_status}")
    elif VOICE == VOICE_GRAVAR:
        print(f"\n🎤  Você gravará {total} frase(s) uma a uma pelo microfone.")

    # ── Nicho obrigatório (sempre solicitado, exceto modo local) ────────
    NICHO = ""
    if args.nicho:
        NICHO = args.nicho
        print(f'🏷  Nicho: "{NICHO}"')
    elif MODO != "local":
        NICHO = detectar_nicho(texto)

    # ── Pré-aquecimento do cache de keywords (só modo auto) ─────────────
    if MODO != "local":
        indices_faltantes_kw = (
            set(range(total)) - clips_existentes
            if REUTILIZAR_CLIPS
            else None
        )
        gerar_keywords_batch(frases, ORIENTATION_STR, NICHO, MODO, indices_faltantes_kw)

    clips = []
    videos_usados = set()

    # ── Modo local: prepara sequência antes de começar ──────────────────
    sequencia_local: List[Path] = []
    if MODO == "local":
        sequencia_local = preparar_videos_locais(total)

    # ── Loop principal ───────────────────────────────────────────────────
    for i, frase in enumerate(frases):
        print(f"\n{'='*50}")
        print(f"▶ Processando segmento {i+1}/{total}")

        audio = TMP_DIR / f"{i}.mp3"
        clip  = TMP_DIR / f"{i}.mp4"

        # ── Reutiliza clip existente se disponível ────────────────────
        if REUTILIZAR_CLIPS and i in clips_existentes:
            print(f"♻️  Clip {i+1} reutilizado: {clip.name}  ({clip.stat().st_size / (1024*1024):.1f} MB)")
            clips.append(clip)
            continue

        gerar_audio(frase, audio, VOICE, frase_idx=i, total_frases=total,
                    voice_ref=VOICE_REF, clone_quality=CLONE_QUALITY)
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
                    keyword = normalizar_keyword(palavra_chave_visual(frase, ORIENTATION_STR, NICHO))
                    print(f"🔑 Keyword da IA: \"{keyword}\"")
            else:
                keyword_llm = normalizar_keyword(palavra_chave_visual(frase, ORIENTATION_STR, NICHO))
                if MODO == "interactive":
                    keyword = escolher_keyword_interativo(frase, keyword_llm)
                else:
                    keyword = keyword_llm
                    print(f"🔑 Keyword: \"{keyword}\"")

            # ── Buscar, baixar e confirmar vídeo ──────────────────────
            while True:
                video_url = buscar_video_pexels(
                    keyword,
                    videos_usados,
                    ORIENTATION_STR,
                    nicho=NICHO,
                )

                if not video_url:
                    print("⚠️ Nenhum vídeo encontrado em todos os níveis de fallback.")
                    if MODO in ("interactive", "manual"):
                        print("Digite uma nova keyword para tentar novamente:")
                        nova = input("Nova keyword: ").strip()
                        keyword = normalizar_keyword(nova) if nova else "nature"
                        PEXELS_ZERO_RESULTS.discard(f"{keyword}|{ORIENTATION_STR}")
                    else:
                        print("❌ Pulando segmento — sem vídeo disponível.")
                        break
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

            if not (MEDIA_DIR / f"{i}.mp4").exists():
                print(f"⚠️  Segmento {i+1} sem vídeo — pulando.")
                continue

            video_para_clip(MEDIA_DIR / f"{i}.mp4", audio, clip, OUT_W, OUT_H)

        clips.append(clip)
        print("✅ Clip gerado")

    concatenar(clips, Path(f"{args.saida}.mp4"))
    shutil.rmtree(TMP_DIR, ignore_errors=True)

    # ── Oferta de salvar perfil de voz (apenas quando usou arquivo novo) ─
    if VOICE == VOICE_CLONE and VOICE_REF and _salvar_perfil_ao_final:
        perguntar_salvar_perfil(VOICE_REF, CLONE_QUALITY)

    print(f"\n✅ Vídeo final gerado: {args.saida}.mp4")

if __name__ == "__main__":
    main()