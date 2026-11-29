# Lector de factures: Naturgy i Endesa

## Abast d'aquesta primera versió

- Inclou Gas (Naturgy) i Electricitat (Endesa / Energía XXI).
- Ignora Aigua (Agbar), IBI i WiFi.
- Cada PDF es tracta com un document independent.
- No elimina duplicats.
- Descarrega els PDFs a memòria i no modifica Google Drive.
- No desa el text complet de les factures.
- Els resultats contenen camps estructurats i el nom/ID del fitxer per poder-lo rastrejar.

## Instal·lació

A l'entorn Conda del projecte:

```bash
python -m pip install google-api-python-client pymupdf pandas streamlit
```

Afegeix a `requirements.txt`:

```text
google-api-python-client
pymupdf
pandas
```

Streamlit ja hauria de formar part de les dependències del projecte.

## Configuració

El codi reutilitza les credencials que ja tens a `.streamlit/secrets.toml` i necessita:

```toml
DRIVE_FOLDER_ID = "ID_DE_LA_CARPETA_PRINCIPAL"
```

El compte de servei necessita accés de lectura a la Unitat compartida.

## Primera prova: una factura per companyia

Crea temporalment `test_invoice_reader.py`:

```python
import streamlit as st
from invoice_reader import process_invoice_files, show_invoice_results

st.title("Prova del lector de factures")

df = process_invoice_files(limit_per_company=1)
show_invoice_results(df)
```

Executa:

```bash
streamlit run test_invoice_reader.py
```

## Segona prova: tres factures per companyia

Canvia:

```python
df = process_invoice_files(limit_per_company=3)
```

## Processar totes les factures compatibles

Canvia:

```python
df = process_invoice_files()
```

## Provar fitxers concrets

Després d'executar la funció d'inventari o consultar els IDs a Drive, es pot passar una llista:

```python
df = process_invoice_files(
    file_ids=["DRIVE_FILE_ID_1", "DRIVE_FILE_ID_2"]
)
```

## Descarregar el resultat CSV

Afegeix al test:

```python
from invoice_reader import export_invoice_results

csv_bytes = export_invoice_results(df)

st.download_button(
    "Descarregar CSV",
    data=csv_bytes,
    file_name="factures_extretes.csv",
    mime="text/csv",
)
```

## Interpretació dels estats

- `correcte`: s'han identificat número de factura, període i import total.
- `revisar`: falta algun camp essencial o hi ha una incoherència.
- `error`: error tècnic en descarregar o llegir el PDF.
- `no compatible`: no hi ha lector per a aquella companyia.

## Limitacions conegudes de la primera versió

1. Els camps `import_fix` i `import_variable` queden buits deliberadament. Primer cal validar l'extracció dels camps principals en una mostra més àmplia.
2. La data d'emissió i l'import total poden necessitar ajustos si altres factures tenen variacions de plantilla.
3. No s'elimina cap duplicat.
4. Si el PDF és una imatge sense capa de text, queda marcat per revisar; no s'aplica OCR automàticament.
5. El codi no escriu a Google Sheets ni modifica cap document de Drive.

## Recomanació de validació

Comença amb `limit_per_company=1`. Comprova visualment les dades extretes contra les factures originals al teu ordinador. No cal compartir les factures ni les dades personals amb ChatGPT: n'hi ha prou que indiquis quins camps s'han extret bé i quins fallen.

Després prova amb `limit_per_company=3` i, si els resultats són consistents, processa tota la sèrie.


## Aplicació de prova preparada

També s'inclou `test_invoice_reader.py`. Copia'l a l'arrel del projecte, al costat de `invoice_reader.py`, i executa:

```bash
streamlit run test_invoice_reader.py
```

La pantalla permet triar entre:
- Una factura per companyia.
- Tres factures per companyia.
- Totes les factures compatibles.

Després mostra els resultats i permet descarregar un CSV.
