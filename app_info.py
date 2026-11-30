"""Identidade compartilhada pela aplicação e pelo instalador."""

import os
import sys
from pathlib import Path


APP_NOME = "Agenda de Audiências VLF"
APP_VERSAO = "1.0.4"
APP_ID = "VLFAdvogados.AgendaAudiencias"
REPO_URL = "https://github.com/HenBH92/agenda-audiencias-releases"
ARQUIVO_CONTA_SERVICO = "google-service-account.json"
EMAIL_CONTA_SERVICO = "calendario-automatico@calendario-automatico-451012.iam.gserviceaccount.com"


def recurso(nome):
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / nome


def pasta_dados():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "VLF" / "AgendaAudiencias"
