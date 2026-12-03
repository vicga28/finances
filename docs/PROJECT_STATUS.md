# Estat del projecte

**Actualitzat:** 2026-12-03
**Branca de referència:** `feature/forecasting`
**Darrer commit confirmat:** `cd43e7e22267d6c44fe51946188b7e598c30b3ea` — `Improve consumption backtesting metrics and seasonal validation`

## Objectiu

Aplicació personal de finances amb una interfície Streamlit per consultar ingressos i despeses, lectura i normalització de factures, integració amb Google Sheets i Google Drive i desenvolupament de prediccions mensuals de consums i imports.

El propietari ha identificat `visavis_v8.py` com la versió principal de la visualització. Les versions `visavis.py` i `visavis_v2.py`–`visavis_v7.py` són versions anteriors; no s'han de tractar automàticament com a fonts equivalents.

## Estat actual

La branca local i `origin/feature/forecasting` estaven sincronitzades després de publicar el commit indicat. L'últim resultat de proves comunicat pel propietari és **28 proves superades** en els conjunts de normalització i predicció de consums, amb un avís de pytest/AnyIO descrit com a aliè al codi. Aquest resultat no s'ha reproduït durant la creació d'aquest document.

| Bloc | Estat | Evidència i límits |
|---|---|---|
| Dashboard financer actual | Implementat; el propietari indica que funciona | `visavis_v8.py` mostra les finances actuals amb dades de Google Sheets. No és encara la futura interfície de prediccions i escenaris. No s'ha revalidat la interfície en aquesta tasca. |
| Lectura de factures | Hi ha suport de codi per Agbar/Aigües de Barcelona, Endesa i Naturgy | `invoice_reader.py` localitza PDFs compatibles, n'extreu text i metadades i marca possibles duplicats per hash. Alguns comentaris i missatges de `process_invoice_files()` encara esmenten només Gas/Naturgy i Electricitat/Endesa. Els PDFs sense text seleccionable queden per revisar; no s'aplica OCR automàticament. El codi no acredita una validació recent del flux complet contra Drive. |
| Normalització | Implementada i coberta per proves | `normalitzacio.py` normalitza factures, consums, lectures, històric mensual i dades econòmiques. Hi ha tractament de duplicats, exclusions i regularitzacions. |
| Històric de consums | Implementat, amb diagnòstics temporals | La cobertura i els solapaments es calculen per companyia, servei, unitat i mes. El consum atribuït conserva la suma de les factures; els solapaments invaliden el mes per a modelatge i resums estacionals. |
| Predicció de consums | Implementada com a base experimental, no validada com a producte operatiu | `prediccio_consum.py` ofereix referència recent i estacional, previsió segons disponibilitat temporal i backtesting. La validació de 28 proves no substitueix l'avaluació amb dades representatives i períodes futurs. |
| Predicció econòmica | En desenvolupament i validació metodològica | `prediccio_economia.py` conté bases i backtesting d'import total, components d'Agbar i consum elèctric P1/P2/P3 d'Endesa. No s'ha confirmat que aquests models siguin operatius ni integrats a la pantalla principal. |
| Pantalles d'auditoria i predicció | Eines tècniques separades | `test_invoice_reader.py` i `test_forecast_*.py` inicialitzen Streamlit i serveixen per a diagnòstic, validació i experimentació. No són el producte final de prediccions i escenaris ni funcionalitats integrades a `visavis_v8.py`; tampoc no són automàticament tests pytest. |
| Documentació de continuïtat | En creació | Aquest directori `docs/` és nou. `README.md` existeix, però descriu una versió anterior del lector i no és una guia completa de l'estat actual. |

## Arquitectura i flux de dades

```text
Flux actual orquestrat per pantalles Streamlit de diagnòstic
  Google Drive (PDFs)
    -> invoice_reader.process_invoice_files()
    -> DataFrame de factures retornat a la pantalla
    -> normalitzacio.construir_taules_normalitzades()
         -> factures_norm_df
         -> consums_df -> historic_consum_df
         -> lectures_df
         -> economia_df
    -> prediccio_consum.py / prediccio_economia.py
    -> taules i diagnòstics de les pantalles

No hi ha una dependència directa entre invoice_reader.py i normalitzacio.py:
les pantalles actuals passen les dades d'un mòdul a l'altre. Una arquitectura
integrada de producció és una evolució futura, encara no descrita com a flux
implementat.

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

Els punts següents separen la validació tècnica actual dels objectius de producte futurs; aquests darrers no es consideren funcionalitats implementades.

1. Validar les prediccions de consums amb històrics reals representatius i objectius temporals posteriors, documentant mida de mostra i intervals de disponibilitat.
2. Continuar el treball metodològic dels imports: cobertura real, regularitzacions, conciliació de components i comparacions de backtesting sobre els mateixos mesos.
3. Definir i desenvolupar una futura interfície de prediccions i escenaris, diferenciada del dashboard financer actual i de les pantalles tècniques `test_forecast_*.py`.
4. Modelar els escenaris finals que s'han de poder comparar: independitzar-se, canviar hàbits de consum i canviar de feina. Avaluar l'impacte de cada escenari sobre ingressos, despeses, estalvi i saldo, i generar recomanacions justificades per les dades i les prediccions. Aquestes capacitats són objectius futurs, no funcionalitats verificades al codi actual.
5. Decidir quins resultats, després de validar-los, s'integraran a la interfície principal o a la futura interfície d'escenaris. Mantenir les pantalles `test_*.py` com a eines de QA mentre no hi hagi una decisió explícita d'integració.
6. Revisar `README.md` en una tasca autoritzada separada: el document actual descriu limitacions i fluxos d'una versió anterior.
7. Mantenir aquest registre actualitzat després de canvis verificats i només dins l'abast autoritzat.

## Progrés orientatiu

**Estimació subjectiva: aproximadament 65% de l'abast tècnic actual**, ponderat aquí per blocs: visualització principal (25% del pes, considerada completada segons el propietari), ingestió/normalització (25%, majoritàriament implementada), predicció de consums (20%, implementada però pendent de validació de camp), predicció econòmica (20%, en desenvolupament) i producció/documentació (10%, encara incompleta). No és una mesura reproduïble ni el percentatge global de finalització del producte; tampoc incorpora adequadament la futura interfície d'escenaris i el suport a decisions. No mesura fiabilitat predictiva ni cobertura de dades.

## Proper pas recomanat

Validar un objectiu econòmic acotat —per exemple, una companyia i una família d'import— abans d'integrar prediccions. El disseny de la futura interfície d'escenaris i dels resultats de suport a decisions és una línia de producte separada.
