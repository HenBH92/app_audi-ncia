# -*- mode: python ; coding: utf-8 -*-
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

sys.path.insert(0, SPECPATH)
from app_info import APP_NOME, APP_VERSAO

arquivos_velo, binarios_velo, imports_velo = collect_all("velopack")
dados = [("logo_VLF.png", "."), ("vlf_icon.ico", ".")]
dados += [("fontes/OpenSans-Bold.ttf", "fontes"), ("fontes/OFL-OpenSans.txt", "fontes")]
dados += arquivos_velo + collect_data_files("customtkinter") + copy_metadata("customtkinter", recursive=True)
dados += collect_data_files("googleapiclient", includes=["discovery_cache/documents/calendar.v3.json"])

versao = (*map(int, APP_VERSAO.split(".")), 0)
strings = {
    "CompanyName": "VLF Advogados",
    "FileDescription": APP_NOME,
    "FileVersion": APP_VERSAO,
    "ProductName": APP_NOME,
    "ProductVersion": APP_VERSAO,
    "OriginalFilename": "AgendaAudiencias.exe",
}
info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=versao, prodvers=versao, OS=0x40004, fileType=1),
    kids=[StringFileInfo([StringTable("040904B0", [StringStruct(k, v) for k, v in strings.items()])]),
          VarFileInfo([VarStruct("Translation", [0x0409, 1200])])],
)

a = Analysis(
    ["main.py"], pathex=[], binaries=binarios_velo, datas=dados, hiddenimports=imports_velo,
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name="AgendaAudiencias", debug=False,
    bootloader_ignore_signals=False, strip=False, upx=False, console=False, icon=["vlf_icon.ico"],
    version=info,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="AgendaAudiencias")
