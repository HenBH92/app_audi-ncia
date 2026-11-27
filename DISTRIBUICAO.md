# Distribuição da Agenda de Audiências VLF

O Setup instala por usuário no Windows x64. Quem usava o executável avulso instala o Setup uma vez. A Agenda consulta o canal estável ao abrir e a cada quatro horas, com opção manual no rodapé. A instalação da atualização pede confirmação e aguarda a conclusão das operações em andamento.

## Configurar o Google Calendar

1. No projeto do **Google Cloud**, ative a **Google Calendar API**. Em **IAM e administrador → Contas de serviço**, crie uma conta de serviço e copie o e-mail dela. [Ativar a API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com) · [Criar a conta de serviço](https://docs.cloud.google.com/iam/docs/service-accounts-create)
2. Abra a conta de serviço e acesse **Chaves → Adicionar chave → Criar nova chave → JSON**. Guarde o arquivo em uma pasta privada do computador. Mantenha a chave fora do repositório, do instalador e de pastas compartilhadas. Se você já tem uma conta de serviço, use uma chave válida mantida em local privado. [Gerenciar chaves](https://docs.cloud.google.com/iam/docs/keys-create-delete)
3. No **Google Agenda** pelo computador, abra **Configurações e compartilhamento** na agenda de destino. Em **Compartilhado com**, adicione o e-mail da conta de serviço (campo `client_email` do JSON) e conceda **Fazer alterações e ver detalhes do evento**. Se a opção estiver indisponível na conta corporativa, confirme com o administrador do Google Workspace se o compartilhamento externo permite edição. [Compartilhar a agenda](https://support.google.com/calendar/answer/37082?hl=pt-BR)
4. Na mesma página, abra **Integrar agenda** e copie o **ID da agenda**. Cole no campo **ID da agenda** do aplicativo e clique em **Selecionar chave JSON** para indicar o arquivo. O guia **Como configurar** também fica disponível no aplicativo.

Para chaves identificadas na auditoria anterior, substitua as credenciais em uso, desative as chaves antigas e retire as cópias de locais compartilhados.

## Build e publicação

1. Use Python Windows x64 com as atualizações de segurança da série 3.13 (o build foi verificado em 3.13.18) e .NET 8. Crie o ambiente com `py -3.13 -m venv build\venv` e instale com `build\venv\Scripts\python.exe -m pip install -r requirements-build.txt`. Restaure a ferramenta vpk 1.2.0 no cache NuGet. Para um ambiente em outro caminho, informe `-PythonExe` ao build.
2. Atualize `APP_VERSAO` em `app_info.py` e as notas em `notas-versao.md`. Execute `./build_instalador.ps1`. O script valida conteúdo e manifestos, gera os arquivos em `build/instalador/<versão>/Releases` e copia o Setup para `dist/instalador/AgendaAudiencias_VLF_Setup.exe`. `-Teste` gera artefatos locais separados para validação. Para repetir a mesma versão, use outro `-OutputRoot`.
3. Valide a instalação e a atualização em um perfil Windows de teste. Rode `build\venv\Scripts\python.exe -m unittest discover -v`, confira dependências com `pip-audit` em ambiente separado e teste a exportação em uma agenda de teste compartilhada com a conta de serviço, usando eventos fictícios.
4. Publique somente os cinco arquivos verificados em uma release estável do repositório público `HenBH92/agenda-audiencias-releases`. Use números de versão crescentes e publique o rascunho após conferir os arquivos. A distribuição acordada usa o instalador sem assinatura. O Windows pode mostrar aviso de editor desconhecido.

Após a primeira publicação, compartilhe o [link do instalador estável](https://github.com/HenBH92/agenda-audiencias-releases/releases/latest/download/VLFAdvogados.AgendaAudiencias-win-Setup.exe). O mesmo link acompanha a última release estável. Mantenha o nome do asset em todas as versões.
