# Estat del projecte

**Actualitzat:** 2026-12-04
**Branca de referència:** `feature/forecasting`
**Commit funcional de referència:** `4ecc19865040c59c6c65be4576c0319a9a2e146d` — `Add invoice event reconciliation diagnostics`

## Objectiu

Aplicació personal de finances amb una interfície Streamlit per consultar ingressos i despeses, lectura i normalització de factures, integració amb Google Sheets i Google Drive i desenvolupament de prediccions. L'objectiu prioritari de la línia econòmica és predir els imports que sortiran efectivament del compte bancari cada mes. El model de costos atribuïts als períodes de consum es conserva com a perspectiva complementària.

El propietari ha identificat `visavis_v8.py` com la versió principal de la visualització. Les versions `visavis.py` i `visavis_v2.py`–`visavis_v7.py` són versions anteriors; no s'han de tractar automàticament com a fonts equivalents.

## Estat actual

Les fases **1 (base normalitzada d'esdeveniments de factura)** i **1.5 (diagnòstic funcional amb dades reals)** estan completades als commits `534fde5f4a3036d55a0122e260890f309c2a36f1` i `4ecc19865040c59c6c65be4576c0319a9a2e146d`. El propietari informa de 73 proves superades en quatre suites i d'una validació funcional sobre 112 documents. Aquests resultats no s'han repetit en aquesta actualització documental. La validació acredita la construcció i reconciliació interna dels esdeveniments; no acredita correspondència amb pagaments bancaris reals ni completesa del registre bancari.

| Bloc | Estat | Evidència i límits |
|---|---|---|
| Dashboard financer actual | Implementat; el propietari indica que funciona | `visavis_v8.py` mostra les finances actuals amb dades de Google Sheets. No és encara la futura interfície de prediccions i escenaris. No s'ha revalidat la interfície en aquesta tasca. |
| Lectura de factures | Hi ha suport de codi per Agbar/Aigües de Barcelona, Endesa i Naturgy | `invoice_reader.py` localitza PDFs compatibles, n'extreu text i metadades i marca possibles duplicats per hash. Alguns comentaris i missatges de `process_invoice_files()` encara esmenten només Gas/Naturgy i Electricitat/Endesa. Els PDFs sense text seleccionable queden per revisar; no s'aplica OCR automàticament. El codi no acredita una validació recent del flux complet contra Drive. |
| Base documental d'esdeveniments | Fase 1 completada | `construir_esdeveniments_factura_df()` produeix una fila per document i conserva l'import íntegre. Manté separats els camps d'identificació, classificació, dates i exclusió de duplicats; els duplicats exclosos continuen representats. Commit `534fde5f4a3036d55a0122e260890f309c2a36f1`. |
| Diagnòstic funcional d'esdeveniments | Fase 1.5 completada | `diagnosticar_esdeveniments_factura_df()` genera resums, cobertura, incidències i reconciliació individual sense correspondències ambigües. `test_invoice_reader.py` reutilitza les factures ja carregades per la pantalla. La validació reportada pel propietari no és una conciliació amb moviments bancaris. Commit `4ecc19865040c59c6c65be4576c0319a9a2e146d`. |
| Normalització | Implementada i coberta per proves | `normalitzacio.py` normalitza factures, consums, lectures, històric mensual, dades econòmiques i esdeveniments documentals. Hi ha tractament de duplicats, exclusions i regularitzacions. |
| Històric de consums | Implementat, amb diagnòstics temporals | La cobertura i els solapaments es calculen per companyia, servei, unitat i mes. El consum atribuït conserva la suma de les factures; els solapaments invaliden el mes per a modelatge i resums estacionals. |
| Predicció de consums | Implementada com a base experimental, no validada com a producte operatiu | `prediccio_consum.py` ofereix referència recent i estacional, previsió segons disponibilitat temporal i backtesting. Les proves automatitzades reportades no substitueixen l'avaluació predictiva amb dades representatives i períodes futurs. |
| Predicció econòmica | En desenvolupament; el cost per període de consum és complementari | `prediccio_economia.py` conté bases i backtesting d'import total, components d'Agbar i consum elèctric P1/P2/P3 d'Endesa. Encara no hi ha conciliació amb moviments econòmics ni històric validat de pagaments bancaris. No s'ha confirmat que aquests models siguin operatius ni integrats a la pantalla principal. |
| Pantalles d'auditoria i predicció | Eines tècniques separades | `test_invoice_reader.py` i `test_forecast_*.py` inicialitzen Streamlit i serveixen per a diagnòstic, validació i experimentació. No són el producte final de prediccions i escenaris ni funcionalitats integrades a `visavis_v8.py`; tampoc no són automàticament tests pytest. |
| Documentació de continuïtat | En manteniment | Els quatre documents de continuïtat s'actualitzen amb les fases tancades i les decisions vigents. `README.md` encara descriu una versió anterior del lector i no és una guia completa de l'estat actual. |

## Arquitectura i flux de dades

```text
Flux actual orquestrat per pantalles Streamlit de diagnòstic
  Google Drive (PDFs)
    -> invoice_reader.process_invoice_files()
    -> DataFrame de factures retornat a la pantalla
    -> construir_esdeveniments_factura_df() -> una fila per document
    -> diagnosticar_esdeveniments_factura_df() -> resums i control documental
    -> normalitzacio.construir_taules_normalitzades()
         -> factures_norm_df
         -> consums_df -> historic_consum_df
         -> lectures_df
         -> economia_df
    -> prediccio_consum.py / prediccio_economia.py
    -> taules i diagnòstics de les pantalles

No hi ha una dependència directa entre invoice_reader.py i normalitzacio.py:
les pantalles actuals passen les dades d'un mòdul a l'altre. El diagnòstic
documental reutilitza les factures ja carregades per la pantalla; no concilia
moviments bancaris. Una arquitectura integrada de producció és una evolució
futura, encara no descrita com a flux implementat.

Google Sheets (DATA)
  -> auth.py / dataframe.py
  -> visavis_v8.py -> taules i gràfics amb plot.py / style.py
```

`dataframe.py` conté funcions que poden escriure i netejar fulls de Google Sheets. `visavis_v8.py` invoca l'actualització de dades emmagatzemades a Sheets durant l'execució. Les pantalles de factures llegeixen Drive quan s'activa el botó d'actualització. No s'han d'executar com si fossin proves aïllades sense tenir en compte aquests efectes externs.

### Responsabilitats principals

- `visavis_v8.py`: dashboard financer actual segons el propietari. La seva pestanya «Models» no constitueix la futura interfície de prediccions i escenaris.
- `invoice_reader.py`: inventari de PDFs per a Agbar/Aigües de Barcelona, Endesa i Naturgy, descàrrega en memòria, extracció de text i parseig; també inclou funcions d'auditoria i preparació de dades. El flux complet no s'ha revalidat recentment contra Drive.
- `normalitzacio.py`: contracte de normalització i construcció de taules derivades. Les pantalles actuals li passen les factures llegides; no importa directament `invoice_reader.py`.
- `prediccio_consum.py`: sèrie mensual per companyia + servei + unitat, models de referència i backtesting.
- `prediccio_economia.py`: històric econòmic, conciliacions, components específics d'Agbar, períodes P1/P2/P3 d'Endesa i prediccions d'imports.
- `auth.py`, `dataframe.py`, `forecast.py`: autenticació i fluxos de Google Sheets. Alguns camins escriuen a fulls; cal revisar-los abans d'executar-los.
- `models.py`: conté rutines amb `TimeSeriesSplit` i XGBoost. No s'ha verificat que la pantalla principal actual les utilitzi; tractar-les com a codi exploratori/antic fins a confirmar-ne l'ús.

## Full de ruta prioritzat

Les fases 1 i 1.5 han consolidat la base documental i els seus diagnòstics. Les fases següents encara no estan implementades:

1. **Fase 2:** conciliació entre esdeveniments de factura i moviments econòmics.
2. **Fase 3:** construcció de l'històric mensual de pagaments.
3. **Fase 4:** predicció de l'ocurrència i l'import dels càrrecs.
4. **Fase 5:** backtesting, selecció de models i estimació de la incertesa.
5. **Fase 6:** integració de prediccions i escenaris a la interfície principal.

L'objectiu prioritari és anticipar els imports que sortiran efectivament del compte bancari cada mes. L'atribució de costos als períodes de consum i les prediccions de consums existents continuen com a perspectives complementàries; no s'han de confondre amb càrrecs o pagaments confirmats. La fase 2 no ha de donar per conciliats els moviments bancaris fins que les correspondències s'hagin validat amb dades i criteris explícits.

Les pantalles `test_*.py` continuen sent eines de QA, no la interfície final. La futura integració a `visavis_v8.py` correspon a la fase 6. La revisió general de `README.md` resta fora d'aquestes fases i requereix una tasca autoritzada.

## Proper pas recomanat

Definir i implementar la conciliació controlada entre esdeveniments documentals i moviments econòmics (fase 2), sense inferir que un document absent equival a import zero. Validar separadament les prediccions de consums com a perspectiva complementària.
