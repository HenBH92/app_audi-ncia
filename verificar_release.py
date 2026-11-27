"""Valida os artefatos antes de copiar ou publicar o instalador."""

import argparse
import json
import re
from hashlib import file_digest
from pathlib import Path, PurePosixPath
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from app_info import APP_ID, APP_VERSAO


def _validar_conteudo(pacote):
    with ZipFile(pacote) as zipado:
        nomes = set(zipado.namelist())
        if "lib/app/AgendaAudiencias.exe" not in nomes:
            raise ValueError("Executável ausente.")
        for nome in nomes:
            caminho = PurePosixPath(nome)
            base = caminho.name.casefold()
            if (base in {"config.json", "preferencias.json", "google-session.bin"}
                    or base.startswith((".env", "client_secret", "calendario-automatico",
                                        "google-service-account", "oauth-desktop"))
                    or caminho.suffix.lower() in {".pfx", ".p12", ".key", ".xlsx", ".xls", ".csv", ".pdf"}):
                raise ValueError("O pacote contém um arquivo local ou sensível.")
            if base.endswith(".json"):
                dados = zipado.read(nome)
                if (re.search(rb'"type"\s*:\s*"service_account"', dados)
                        or re.search(rb'"(?:refresh_token|client_secret|private_key)"\s*:\s*"[^"]+', dados)):
                    raise ValueError("O pacote contém material de autenticação.")


def verificar(pasta):
    setup = pasta / f"{APP_ID}-win-Setup.exe"
    pacote = pasta / f"{APP_ID}-{APP_VERSAO}-full.nupkg"
    esperados = {setup.name, pacote.name, "RELEASES", "assets.win.json", "releases.win.json"}
    if {arquivo.name for arquivo in pasta.iterdir()} != esperados:
        raise ValueError("A release contém arquivos ausentes ou inesperados.")
    with pacote.open("rb") as arquivo:
        hash_pacote = file_digest(arquivo, "sha256").hexdigest()
        arquivo.seek(0)
        sha1_pacote = file_digest(arquivo, "sha1").hexdigest()
    with setup.open("rb") as executavel:
        if executavel.read(2) != b"MZ" or setup.stat().st_size <= pacote.stat().st_size:
            raise ValueError("Setup inválido.")
        executavel.seek(-pacote.stat().st_size, 2)
        if file_digest(executavel, "sha256").hexdigest() != hash_pacote:
            raise ValueError("O Setup incorpora um pacote diferente da release.")
    manifestos = json.loads((pasta / "releases.win.json").read_text(encoding="utf-8-sig"))["Assets"]
    if len(manifestos) != 1:
        raise ValueError("O manifesto deve anunciar um único pacote.")
    manifesto = manifestos[0]
    if (manifesto["PackageId"] != APP_ID or manifesto["Version"] != APP_VERSAO
            or manifesto["Type"] != "Full" or manifesto["FileName"] != pacote.name
            or manifesto["SHA256"].lower() != hash_pacote or manifesto["SHA1"].lower() != sha1_pacote
            or manifesto["Size"] != pacote.stat().st_size):
        raise ValueError("Manifesto incompatível com o pacote gerado.")
    assets = json.loads((pasta / "assets.win.json").read_text(encoding="utf-8-sig"))
    if {(asset["RelativeFileName"], asset["Type"]) for asset in assets} != {
        (setup.name, "Installer"), (pacote.name, "Full"),
    }:
        raise ValueError("O manifesto de publicação aponta para arquivos inesperados.")
    _validar_conteudo(pacote)
    return setup


def copiar_setup(origem, destino):
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = None
    try:
        with origem.open("rb") as setup, NamedTemporaryFile(
            dir=destino.parent, prefix=".setup-", delete=False,
        ) as copia:
            temporario = Path(copia.name)
            copyfileobj(setup, copia)
        temporario.replace(destino)
    finally:
        if temporario is not None:
            temporario.unlink(missing_ok=True)


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("release", type=Path)
    argumentos.add_argument("--copiar-setup", type=Path)
    args = argumentos.parse_args()
    setup = verificar(args.release)
    if args.copiar_setup:
        copiar_setup(setup, args.copiar_setup)
    print("Setup, pacote e manifestos verificados.")
