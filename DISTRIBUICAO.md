# Distribuição da Agenda de Audiências VLF

O `AgendaAudiencias_VLF_Setup.exe` é o único instalador distribuído à equipe pelo canal interno do VLF. Ele instala por usuário no Windows x64. A Agenda consulta o canal estável no GitHub ao abrir e a cada quatro horas. A partir da versão 1.0.5, o download e a instalação são automáticos. O reinício aguarda o fim da operação em andamento.

## Configurar o Google Calendar

1. Abra **Como configurar o Google Agenda** no aplicativo e copie o e-mail da conta de serviço.
2. No Google Agenda, abra **Configurações e compartilhamento** da sua agenda. Em **Compartilhado com**, adicione a conta, selecione **Fazer alterações e ver detalhes do evento** e clique em **Enviar**. [Compartilhar a agenda](https://support.google.com/calendar/answer/37082?hl=pt-BR)
3. Em **Integrar agenda**, copie o **ID da agenda** e cole em **E-mail ou ID da agenda**. O último ID digitado fica salvo neste perfil do Windows.

O instalador grava o JSON na raiz da instalação, acima de `current`, para que o Velopack o preserve ao atualizar. Se o app indicar chave ausente, instale pelo Setup interno ou procure o suporte do VLF.

## Build e publicação

1. Use Python Windows x64 da série 3.13, .NET 8 e vpk 1.2.0 no cache NuGet. Crie o ambiente com `py -3.13 -m venv build\venv-atual` e instale com `build\venv-atual\Scripts\python.exe -m pip install -r requirements-build.txt`. Use `-PythonExe` para outro caminho.
2. Atualize `APP_VERSAO` e `notas-versao.md` e execute `./build_instalador.ps1`. Por padrão, o script lê o JSON local ignorado pelo Git. `-ChaveGoogle` aceita o caminho do arquivo em armazenamento privado. O Setup final fica em `dist/instalador/AgendaAudiencias_VLF_Setup.exe`. `-Teste` deixa a saída no diretório de build. Para repetir a versão, passe outro `-OutputRoot`.
3. Rode `build\venv-atual\Scripts\python.exe -m unittest discover -v`. Teste instalação, atualização e exportação com uma agenda de teste e eventos fictícios.
4. Compartilhe o Setup somente pelo canal interno. A chave pode ser extraída de qualquer cópia do Setup. Para a release estável do GitHub, use exclusivamente os dois arquivos de `build/instalador/<versão>/Atualizacao`, o pacote `.nupkg` verificado e o manifesto `releases.win.json`.
