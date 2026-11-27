"""Acesso a agendas compartilhadas com uma conta de serviço."""

import json
import sys
from pathlib import Path

import httplib2
from google.auth.exceptions import GoogleAuthError
from google_auth_httplib2 import AuthorizedHttp
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from app_info import pasta_dados


class ErroCredencial(ValueError):
    pass


def caminho_chave(preferencia):
    if isinstance(preferencia, str) and preferencia.strip():
        return preferencia
    nome = "google-service-account.json"
    local = pasta_dados() / nome
    if local.is_file():
        return str(local)
    if not getattr(sys, "frozen", False):
        local = Path(__file__).with_name(nome)
        if local.is_file():
            return str(local)
    return ""


def criar_servico(arquivo):
    try:
        with open(arquivo, encoding="utf-8-sig") as origem:
            dados = json.load(origem)
        if not isinstance(dados, dict) or dados.get("type") != "service_account":
            raise ValueError
        dados["token_uri"] = "https://oauth2.googleapis.com/token"
        credenciais = Credentials.from_service_account_info(
            dados, scopes=["https://www.googleapis.com/auth/calendar.events"],
        )
    except (OSError, ValueError, TypeError, GoogleAuthError):
        raise ErroCredencial("Selecione um arquivo JSON válido de uma conta de serviço do Google.") from None
    transporte = AuthorizedHttp(credenciais, http=httplib2.Http(timeout=25))
    return build("calendar", "v3", http=transporte, static_discovery=True)
