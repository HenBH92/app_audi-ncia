"""Acesso a agendas compartilhadas com uma conta de serviço."""

import json
import os
import sys
from pathlib import Path

import httplib2
from google.auth.exceptions import GoogleAuthError
from google_auth_httplib2 import AuthorizedHttp
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from app_info import ARQUIVO_CONTA_SERVICO, EMAIL_CONTA_SERVICO, pasta_dados


class ErroCredencial(ValueError):
    pass


def caminho_chave(preferencia):
    if getattr(sys, "frozen", False):
        pasta_app = Path(sys.executable).parent
        if pasta_app.name.casefold() == "current":
            pasta_app = pasta_app.parent
    else:
        pasta_app = Path(__file__).parent
    candidatos = (pasta_app / ARQUIVO_CONTA_SERVICO, preferencia,
                  pasta_dados() / ARQUIVO_CONTA_SERVICO, os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))
    return next((Path(item) for item in candidatos if isinstance(item, (Path, str))
                 and item and Path(item).is_file()), None)


def ler_chave(arquivo):
    try:
        with open(arquivo, encoding="utf-8-sig") as origem:
            dados = json.load(origem)
        if (not isinstance(dados, dict) or dados.get("type") != "service_account"
                or dados.get("client_email") != EMAIL_CONTA_SERVICO):
            raise ValueError
        dados["token_uri"] = "https://oauth2.googleapis.com/token"
        return Credentials.from_service_account_info(
            dados, scopes=["https://www.googleapis.com/auth/calendar.events"],
        )
    except (OSError, ValueError, TypeError, GoogleAuthError):
        raise ErroCredencial("A chave da conta de serviço está ausente ou inválida. Procure o suporte do VLF.") from None


def criar_servico(arquivo):
    credenciais = ler_chave(arquivo)
    transporte = AuthorizedHttp(credenciais, http=httplib2.Http(timeout=25))
    return build("calendar", "v3", http=transporte, static_discovery=True)
