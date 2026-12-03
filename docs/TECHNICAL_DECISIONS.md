# Decisions tècniques verificables

Aquest registre inclou només decisions visibles al codi, als tests, als commits o instruccions explícites del propietari. Quan el motiu o les alternatives no estan documentats, s'indica expressament.

## DEC-001 — `visavis_v8.py` és la visualització de referència

- **Data:** no registrada; confirmació explícita del propietari.
- **Àmbit:** aplicació Streamlit principal.
- **Decisió:** tractar `visavis_v8.py` com la versió bona de la visualització; les versions anteriors no són la font actual.
- **Justificació:** indicació explícita del propietari del projecte.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** no copiar funcionalitats d'una versió antiga sense comprovar que continuen vigents.

## DEC-002 — Granularitat mensual dels consums

- **Data:** 2026-12-02, commit `38dcd3333ea214895c62a51cc3477d08ce4aaae4`.
- **Àmbit:** històric i backtesting de consums.
- **Decisió:** conservar `companyia + servei + unitat + mes` com a granularitat lògica de les sèries de predicció.
- **Justificació:** el codi i els tests separen serveis i unitats; el propietari va confirmar explícitament aquesta granularitat.
- **Alternatives:** agrupar només per companyia/unitat es va descartar a la implementació perquè barrejava serveis.
- **Esquema de l'històric:** `construir_historic_mensual_df()` agrega per companyia, servei i mes; manté els consums i els diagnòstics de m³ i kWh en camps diferenciats. La base de predicció desplega aquests camps en sèries lògiques separades per unitat.
- **Conseqüències i límits:** les dades antigues sense servei mantenen una clau buida; les pantalles l'etiqueten com a servei no especificat sense convertir-la en un servei identificat.

## DEC-003 — Intervals semioberts i diagnòstics de cobertura

- **Data:** registrada als canvis de normalització del 2026-12-02; detall de deliberació no registrat.
- **Àmbit:** repartiment mensual de consum.
- **Decisió:** tractar períodes com `[data_inici, data_fi)`, distribuir el consum proporcionalment als dies del període i calcular cobertura amb dies únics per servei/unitat.
- **Justificació:** contracte documentat a `construir_historic_mensual_df()` i proves de regressió d'intervals consecutius, solapaments i mesos parcials.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** el solapament és un diagnòstic; no es resten consums originals. Els mesos solapats romanen a l'històric, però no són aptes per a predicció ni contribueixen als resums estacionals.

## DEC-004 — Llindars de cobertura segons ús

- **Data:** verificat al codi actual el 2026-12-03.
- **Àmbit:** aptitud mensual i resums estacionals.
- **Decisió:** els models de consum i import revisats utilitzen per defecte cobertura mínima del 90%. El baseline anual estacional de `normalitzacio.py` considera mesos amb cobertura mínima del 75% i exigeix almenys nou mesos vàlids per any. A `construir_solidesa_estacional_df()`, la qualitat és alta amb almenys tres anys i cobertura mitjana del 90%, i mitjana amb almenys dos anys i cobertura mitjana del 75%; el càlcul de l'estabilitat també filtra al 75%.
- **Justificació:** constants i filtres al codi.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** són criteris de passos diferents i no s'han d'unificar sense una decisió metodològica explícita. El solapament invalida la mostra encara que la cobertura superi el llindar. Aquests valors es limiten a les funcions esmentades; no s'han de generalitzar a altres models sense verificar-los.

## DEC-005 — Referències de predicció de consum

- **Data:** verificat al codi actual el 2026-12-03.
- **Àmbit:** `prediccio_consum.py`.
- **Decisió:** comparar `nivell_recent` (mediana dels tres últims mesos aptes) i `estacional_mateix_mes` (mediana del mateix mes, amb almenys tres observacions).
- **Justificació:** criteris explícits a les constants i funcions de predicció.
- **Alternatives:** no documentades al codi actual.
- **Conseqüències i límits:** són models de referència simples, no evidència que la previsió sigui fiable fora de mostra en totes les sèries.

## DEC-006 — Disponibilitat temporal i backtesting

- **Data:** verificat al codi i tests el 2026-12-03.
- **Àmbit:** previsió i rolling-origin.
- **Decisió:** entrenar només amb mesos anteriors al mes objectiu que ja fossin disponibles a la data d'origen. Avaluar les sèries amb reals aptes propis i mantenir mètriques aparellades sobre la intersecció de mesos vàlids.
- **Justificació:** filtres `mes < target`, `data_disponible <= origen`, i tests de disponibilitat/identitat de sèrie.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** les mètriques aparellades tenen menys observacions que les individuals quan un model no pot predir algun mes; els recomptes s'han de mostrar.

## DEC-007 — Definició de mètriques

- **Data:** implementació confirmada al commit `cd43e7e22267d6c44fe51946188b7e598c30b3ea` (2026-12-03).
- **Àmbit:** backtesting de consums.
- **Decisió:** error amb signe `predicció − real`; MAE, RMSE i biaix comparteixen errors finits; MAPE exclou reals zero. El detall distingeix predicció disponible i mes aparellat. El RMSE s'escala numèricament abans d'elevar errors al quadrat.
- **Justificació:** codi i proves de regressió.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** MAPE té denominador propi; no s'ha de comparar el seu recompte amb el de MAE/RMSE sense mirar les columnes de recompte.

## DEC-008 — Criteris P1/P2/P3 en normalització i base econòmica

- **Data:** 2026-11-30, canvi de conciliació al commit `23652df4a15280c3605b3d9e91e5ddfa8792f205`.
- **Àmbit:** conciliació del consum P1/P2/P3 a la normalització i construcció de la base econòmica tarifària.
- **Decisió a `normalitzacio.py`:** `normalitzar_factures()` considera coherent la suma P1+P2+P3 dins `max(0,5 kWh; 0,5% del consum total)` i marca si els tres components són presents (`normalitzacio.py`, constants i càlcul de `tolerancia_p123_kwh`).
- **Criteri separat a `prediccio_economia.py`:** `construir_base_consum_endesa()` exigeix els tres components i aplica una tolerància fixa de `0,02 kWh` per incorporar la factura a la base mensual P1/P2/P3.
- **Incoherència pendent:** el resum informatiu de `construir_base_consum_endesa()` anuncia `max(0,5 kWh; 0,5%)`, però el càlcul de la funció aplica `0,02 kWh` (`prediccio_economia.py`, càlcul de `tolerancia_p123_kwh` i camp `tolerancia_p123` del resum). Cal decidir i corregir aquesta discrepància en una tasca posterior; aquesta decisió documental no tria quin criteri s'ha de canviar.
- **Justificació i proves:** la fórmula de normalització es comprova al codi; els tests de la base econòmica proven casos conciliats i una diferència d'1 kWh, però no els valors límit de les dues toleràncies.
- **Conseqüències i límits:** la base P1/P2/P3 és més estricta que el filtre de normalització segons els valors actuals. Cap dels dos criteris implica que totes les factures incompletes quedin excloses de l'històric general de consum.

## DEC-009 — Integracions externes

- **Data:** verificat al codi actual el 2026-12-03.
- **Àmbit:** Google Drive i Google Sheets.
- **Decisió:** `invoice_reader` consulta i descarrega PDFs de Drive en memòria; les funcions de `dataframe.py` poden netejar/escriure fulls de Sheets.
- **Justificació:** implementació de les funcions d'API.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** executar Streamlit o helpers de Sheets pot tenir efectes externs. No s'han de llançar durant QA sense revisar el flux concret i l'autorització de la tasca.
