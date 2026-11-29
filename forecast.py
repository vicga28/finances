import pandas as pd
import streamlit as st
# from dataframe import update_cached_dataframe_with_gsheet
# from visavis_v8 import update_cached_dataframe_with_gsheet

from gspread_dataframe import set_with_dataframe, get_as_dataframe
from dataframe import update_cached_dataframe_with_gsheet


from auth import get_gspread_auth, authenticate_gspread, load_data


credentials = {
    "type": st.secrets['type'],
    "project_id": st.secrets['project_id'],
    "private_key_id": st.secrets['private_key_id'],
    "private_key": st.secrets['private_key'].replace('\\\\n', '\\n'),
    "client_email": st.secrets['client_email'],
    "client_id": st.secrets['client_id'],
    "auth_uri": st.secrets['auth_uri'],
    "token_uri": st.secrets['token_uri'],
    "auth_provider_x509_cert_url": st.secrets['auth_provider_x509_cert_url'],
    "client_x509_cert_url": st.secrets['client_x509_cert_url']
}
input_spreadsheet_id = st.secrets['INPUT_SPREADSHEET_ID']
output_spreadsheet_id = st.secrets['OUTPUT_SPREADSHEET_ID']

def load_forecast_data(credentials, input_spreadsheet_id):
    df = load_data(
        credentials,
        input_spreadsheet_id,
        sheet_name='DATA'
    )

    # Conservar les dades originals i preparar els camps necessaris
    df = df.copy()

    df['Import'] = pd.to_numeric(df['Import'], errors='coerce')
    df['Any'] = pd.to_numeric(df['Any'], errors='coerce')
    df['Mes'] = pd.to_numeric(df['Mes'], errors='coerce')
    df['Dia'] = pd.to_numeric(df['Dia'], errors='coerce')

    df['Data'] = pd.to_datetime(
        dict(
            year=df['Any'],
            month=df['Mes'],
            day=df['Dia']
        ),
        errors='coerce'
    )

    return df

df = load_forecast_data(credentials, input_spreadsheet_id)

fixe_df = df.query('Tipus == "Fixe"').copy()

# Combinacions de categoria i concepte
st.dataframe(
    fixe_df.groupby(
        ['Categoria', 'Concepte'],
        dropna=False
    ).agg(
        Registres=('Import', 'count'),
        Import_total=('Import', 'sum'),
        Import_mitja=('Import', 'mean')
    ).reset_index()
)


bf, af = update_cached_dataframe_with_gsheet(input_spreadsheet_id, output_spreadsheet_id, credentials, bf_sheet_name='bf', af_sheet_name='af')


fixe_df = bf.query('Tipus == "Fixe"')

st.dataframe(fixe_df)

# Conceptes i categories existents
st.dataframe(
    bf[['Tipus', 'Categoria']]
    .drop_duplicates()
    .sort_values(['Tipus', 'Categoria'])
)

# Nombre de registres per concepte
st.dataframe(
    bf.groupby(['Tipus', 'Categoria'])
      .size()
      .reset_index(name='Registres')
      .sort_values(['Tipus', 'Categoria'])
)



# Seleccionem les columnes que necessitem
fixe_df = fixe_df[['Any', 'Mes', 'Categoria', 'Import']].copy()

# Ens assegurem que Import és numèric
fixe_df['Import'] = pd.to_numeric(fixe_df['Import'], errors='coerce')

# Transformem el format llarg a format ample
forecast_df = fixe_df.pivot_table(
    index=['Any', 'Mes'],
    columns='Categoria',
    values='Import',
    aggfunc='sum',
    fill_value=0
)

# Construïm una data a partir de l'any i el mes
forecast_df = forecast_df.reset_index()

forecast_df['Data'] = pd.to_datetime({
    'year': forecast_df['Any'],
    'month': forecast_df['Mes'],
    'day': 1
})

# Establim la data com a índex temporal
forecast_df = (
    forecast_df
    .drop(columns=['Any', 'Mes'])
    .set_index('Data')
    .sort_index()
)

# Assegurem una freqüència mensual
forecast_df = forecast_df.asfreq('MS')

st.dataframe(forecast_df)

lloguer = forecast_df['Lloguer'].dropna()
serveis = forecast_df['Serveis'].dropna()

# # Previsió del lloguer a 12 mesos
# prediccio_lloguer = forecast_last_value(lloguer, horizon=12)

# # Previsió de serveis a 12 mesos
# prediccio_serveis = forecast_seasonal_naive(serveis, horizon=12)

st.write("Resum de les dades")
st.write(forecast_df.describe())

st.write("Mesos amb import zero")
st.write(forecast_df[
    (forecast_df == 0).any(axis=1)
])

st.write("Primer i últim mes")
st.write(forecast_df.index.min())
st.write(forecast_df.index.max())