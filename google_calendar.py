"""Acesso a uma agenda compartilhada com uma conta de serviço."""

import json

import httplib2
from google.auth.exceptions import GoogleAuthError
from google_auth_httplib2 import AuthorizedHttp
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build


class ErroCredencial(ValueError):
    pass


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
