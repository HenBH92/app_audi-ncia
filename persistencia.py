"""Gravação atômica: uma falha não trunca o último estado salvo."""
import json
import os
from pathlib import Path
import tempfile


def gravar_bytes_atomico(destino: Path, conteudo: bytes) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=destino.parent,
                                         prefix=f".{destino.name}.", suffix=".tmp", delete=False) as arquivo:
            temporario = Path(arquivo.name)
            arquivo.write(conteudo)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, destino)
    finally:
        if temporario is not None:
            temporario.unlink(missing_ok=True)


def gravar_json_atomico(destino: Path, conteudo) -> None:
    gravar_bytes_atomico(destino, json.dumps(conteudo, ensure_ascii=False, indent=2).encode("utf-8"))


def ler_preferencias(arquivo: Path) -> dict:
    try:
        conteudo = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return conteudo if isinstance(conteudo, dict) else {}
