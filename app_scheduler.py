import pandas as pd
import sys
import os
from datetime import datetime, timedelta
from google.oauth2 import service_account
from googleapiclient.discovery import build

def adicionar_evento(service, calendar_id, titulo, descricao, data, hora, presencial):
    start_datetime = datetime.strptime(f"{data}T{hora}", '%Y-%m-%dT%H:%M:%S')
    end_datetime = start_datetime + timedelta(hours=1)

    reminders = {
        'useDefault': False,
        'overrides': [
            {'method': 'popup', 'minutes': 30},
        ]
    }

    if presencial:
        reminders['overrides'].append({'method': 'popup', 'minutes': 120})

    evento = {
        'summary': titulo,
        'description': descricao,
        'start': {
            'dateTime': start_datetime.isoformat(),
            'timeZone': 'America/Sao_Paulo',
        },
        'end': {
            'dateTime': end_datetime.isoformat(),
            'timeZone': 'America/Sao_Paulo',
        },
        'reminders': reminders
    }
    service.events().insert(calendarId=calendar_id, body=evento).execute()

def processar_planilha(advogado, planilha, calendar_id, presenciais, selecionados=None):
    try:
        df = pd.read_excel(planilha)
        df['Advogado'] = df['Advogado'].fillna('')
        filtered_df = df[df['Advogado'].str.startswith(advogado)].copy()
        if selecionados:
            filtered_df = filtered_df[filtered_df.index.isin(selecionados)]
        filtered_df.loc[:, 'Prazo'] = pd.to_datetime(filtered_df['Prazo']).dt.strftime('%Y-%m-%d')
        filtered_df.loc[:, 'Hora'] = filtered_df['Hora'].apply(lambda x: x.strftime('%H:%M:%S') if isinstance(x, datetime) else x)

        def montar_titulo(row, presencial):
            tipo_audiencia = str(row.get('Movimentação', '')).strip().upper()
            if presencial:
                tipo_audiencia += " PRESENCIAL"
            outra_parte = str(row.get('Outra Parte', '')).strip()
            cliente = str(row.get('Cliente', '')).strip()
            num_processo = str(row.get('Num.Prc1', '')).strip()
            return f"{tipo_audiencia} - {outra_parte} x {cliente} - {num_processo}"

        filtered_df.loc[:, 'Descrição'] = (
            filtered_df['Movimentação'].astype(str) + ' - ' +
            filtered_df['Cliente'].astype(str) + ' - ' +
            filtered_df['Outra Parte'].astype(str)
        )

        app_path = sys.executable if getattr(sys, 'frozen', False) else __file__
        default_credentials = os.path.join(os.path.dirname(os.path.abspath(app_path)), 'google-service-account.json')
        credentials_path = os.environ.get('GOOGLE_APPLICATION_CREDENTIALS') or default_credentials
        if not os.path.isfile(credentials_path):
            return ('Credencial do Google Calendar ausente. Configure GOOGLE_APPLICATION_CREDENTIALS '
                    'ou coloque google-service-account.json ao lado do aplicativo.')
        credentials = service_account.Credentials.from_service_account_file(
            credentials_path, scopes=['https://www.googleapis.com/auth/calendar']
        )
        service = build('calendar', 'v3', credentials=credentials)

        for _, row in filtered_df.iterrows():
            row_index = row.name
            presencial = row_index in presenciais
            titulo_evento = montar_titulo(row, presencial)
            adicionar_evento(
                service,
                calendar_id,
                titulo_evento,
                row['Descrição'],
                row['Prazo'],
                row['Hora'],
                presencial
            )

        return "Eventos adicionados ao calendário com sucesso!"

    except Exception as e:
        return f"Erro: {str(e)}"
