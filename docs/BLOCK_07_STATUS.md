# Bloc 7 — arquitectura, migració i interfície

**Actualitzat:** 2026-12-09. **Branca de referència:** `feature/forecasting`.

## Objectiu

Auditar i modernitzar l'arquitectura de la interfície financera mitjançant una migració gradual i reversible, mantenint `visavis_v8.py` com a referència de comportament fins que la paritat i l'aprovació final siguin explícites. `app_next` és un prototip offline; no és encara el dashboard de producció.

## Estat actual acreditat

- La primera passada de `app_next` és funcional amb dades sintètiques o CSV local injectable i presenta les cinc pestanyes originals primer, seguides de Prediccions i Factures i consums.
- Segons la revisió funcional real del propietari, l'estructura general, els colors i la majoria dels gràfics són favorables.
- FIN-B07-T01 ha implementat la segona iteració a les pestanyes originals. La revisió visual del propietari i la validació amb un export real continuen pendents.
- No s'ha executat l'aplicació original ni accedit a dades reals en aquesta actualització.

## Arquitectura i fitxers rellevants

- `app_next/app.py`, `app_next/ui.py`: entrada i composició de la interfície Streamlit.
- `app_next/data/contracts.py`, `app_next/data/local_files.py`, `app_next/data/demo.py`: snapshot versionat, càrrega explícita de CSV local i dades sintètiques.
- `app_next/domain/finance.py`, `app_next/domain/parity.py`: càlculs purs, inclosos la graella mensual i els agregats per reproduir les fórmules originals.
- `app_next/parity_charts.py`: especificacions dels gràfics mensuals, anuals i històrics.
- `app_next/services/data_sources.py`, `app_next/services/forecasts.py`: accés a snapshots i adaptador de predicció; no introdueixen connectors externs nous.
- `test_app_next.py`: proves d'`app_next` i AppTest amb fixtures. La comprovació de `diagnostic_models_explicatius.py` que hi coexisteix pertany a l'altre bloc.
- `visavis_v8.py`, `plot.py`, `style.py`: referència de semàntica i presentació originals. `visavis_v8.py` té efectes de lectura/escriptura a nivell de mòdul; no importar ni executar com a prova.
- `docs/APP_AUDIT.md`, `docs/APP_ARCHITECTURE_PROPOSAL.md`, `docs/APP_MIGRATION_PLAN.md`: auditoria, arquitectura i matriu de paritat amb identificadors estables.

## Decisions vigents

- `app_next` usa demo o càrrega local explícita; no hi ha fallback silenciós al demo si falla la càrrega local. Les apps Streamlit independents no comparteixen `session_state`.
- El snapshot porta tipus/origen, fingerprint, esquema, hora de càrrega, rang observat i validació. Els serveis predictius reben la font completa, independentment dels filtres de visualització.
- No connectar Sheets/Drive ni persistir configuració sense acció explícita i autorització. No migrar les escriptures de `limits` per analogia.
- Mantenir separats els estats de paritat funcional, numèrica i visual. Els zeros de la graella s'apliquen a la presentació de paritat; les transaccions locals segueixen sent les de la font injectada.
- La referència de comparació és `visavis_v8.py`, no versions antigues ni una interpretació nova sense acord. No afegir textos, taules o gràfics que el propietari no hagi acordat.

## Tasques completades

- Auditoria estàtica de les cinc pestanyes, fórmules conegudes, taules, gràfics i efectes de l'aplicació original.
- Proposta d'arquitectura desacoblada, contracte de snapshot i flux local/sintètic sense serveis externs.
- Implementació de la primera passada migrada a `app_next`, amb càlculs de domini purs, proves sintètiques i AppTest offline.
- Primera comparació funcional documentada a `APP_MIGRATION_PLAN.md`. Aquesta feina no implica aprovació de paritat total ni substitució de l'aplicació principal.

## FIN-B07-T01 — segona iteració

- Graella de mes, tipus i categoria amb zeros, des del primer mes observat. Benefici acumulat cronològic a l'anual i l'històric, incloent Estalvi al cost, amb tall de les línies anuals al mes actual. El balanç tabular resta Oci i Fixe.
- Restablerts el hover de les barres, els grups i apilats, els conceptes històrics amb punts mensuals per any, i les taules amb períodes en columnes. Apareixen les categories a zero als agregats corresponents.
- Recuperats els textos originals de mitjanes i retirats els percentatges duplicats, els desglossaments afegits, la taula auxiliar de serveis i l'acumulat addicional per tipus. Es mantenen les pestanyes separades Prediccions i Factures i consums.
- La matriu d'`APP_MIGRATION_PLAN.md` registra funcionalitat, xifres i presentació per ID. La correcció del nom de variable erroni de serveis a la referència s'ha aplicat en la interpretació offline, sense editar la referència.

## FIN-B07-T02.1 — comparador independent

- `app_next/validation/compare_exports.py` accepta rutes locals explícites. L'informe compara la captura original, una regeneració independent de DATA i els càlculs actuals d'`app_next`. Amb només DATA es registra l'absència dels contrasts de captura.
- Es poden quantificar les diferències d'Estalvi, tall temporal, categories, claus capturades, punts històrics, divisor, filtres i qualitat de dades abans de decidir canvis de producció.
- Les instruccions d'exportació i execució a Windows són a [APP_PARITY_VALIDATION.md](APP_PARITY_VALIDATION.md). D-07 es manté com a limitació estàtica de Serveis.

## Resultats sintètics i reals

**FIN-B07-T02.1 / Conda `ferms`:** 30 proves superades (8 de `test_app_next_validation.py` i 22 de `test_app_next.py`), 1 deseleccionada del bloc 6 i 1 avís de deprecació d'AnyIO/pytest. S'han utilitzat únicament fixtures sintètics. El contrast amb `DATA`, `bf`, `af` i `limits` reals de la mateixa captura continua pendent.

**AppNext / Codex:** `test_app_next.py` ha donat 22 proves superades, incloses 4 d'AppTest, amb 13 avisos de deprecació Matplotlib/Pyparsing. S'ha exclòs la prova del diagnòstic explicatiu que comparteix fitxer. Execució en un entorn temporal amb Streamlit 1.53.0, Plotly 6.0.1, pandas 2.1.4 i PyArrow 18.1.0.

```powershell
python -m pytest -q -p no:cacheprovider test_app_next.py -k 'not test_explanatory_diagnostic_screen_renders_from_local_session_data_only'
```

**Revisió real / propietari:** la primera passada va rebre una valoració favorable de l'estructura, els colors i la majoria dels gràfics. La segona passada encara requereix revisió visual del propietari i contrast amb un export real.

## Diferències i pendents

- Els denominadors zero es mostren com a valor no disponible. Es protegeix també una durada històrica zero.
- Les mides i el CSS de mètriques no es reprodueixen íntegrament. Les marques dels eixos admeten imports negatius.
- Els límits són de sessió i `Obs` queda fora del detall. La migració definitiva continua pendent d'aprovació.
- Validar l'aspecte amb el propietari i contrastar els agregats amb un export autoritzat abans de substituir l'original.

## Criteris d'acceptació

- Cada element original comparat té ID estable a `APP_MIGRATION_PLAN.md` i resultat funcional, numèric i visual registrat per separat.
- Fixtures de referència independents verifiquen càlculs anuals/històrics, categories absents, acumulats i canvis d'any.
- La configuració de hover, colors, etiquetes i estructura de taules s'alinea amb les funcions originals observables al codi i amb la revisió del propietari.
- No queden textos ni visualitzacions noves no acordats presentats com a part de la paritat.
- `test_app_next.py` i les proves pertinents passen; es reporten per separat de suites analítiques/transversals. Revisió visual del propietari necessària abans de declarar paritat completa.
- Cap migració definitiva, desplegament o substitució de l'original es declara aprovada abans de tancar les discrepàncies i obtenir validació explícita.

## Restriccions i fitxers que no s'han de modificar

No executar ni importar `visavis_v8.py`, `dataframe.py` o `forecast.py`: poden llegir/escriure Sheets o usar secrets. No accedir a dades externes ni secrets; usar fixtures sintètics/localitzats. Limitar cada tasca als fitxers expressament autoritzats. No tocar simultàniament fitxers compartits amb la sessió del bloc 6, especialment `diagnostic_models_explicatius.py`, `normalitzacio.py`, `PROJECT_STATUS.md` i `WORK_LOG.md`; coordinar qualsevol canvi documental compartit. Preservar canvis locals preexistents.

## FIN-B07-T02.3 — Correccions després de la captura real

- La càrrega offline comparteix el lector del comparador, amb imports europeus signats, guió comptable opcional, dates fraccionàries marcades com a invàlides i aturada quan cap import de DATA és interpretable.
- La graella de paritat talla a desembre de l'any efectiu. El snapshot manté els moviments per als serveis predictius.
- Les matrius recuperen provisionalment la suma per nom de categoria. Els gràfics històrics de Lloguer i Serveis recuperen l'eix mensual. Serveis conserva els conceptes buits, diferenciats dels nuls explícits.
- La sessió permet importar i editar límits locals. Es mantenen la política d'Estalvi, el divisor històric i la intersecció de tipus i categoria. La semàntica de les matrius i del filtre combinat queda pendent d'acceptació funcional.
- La [guia de validació](APP_PARITY_VALIDATION.md) conté l'ordre per repetir el contrast real quan s'autoritzi. Aquesta iteració s'ha comprovat amb fixtures sintètics.
- Conda `ferms`: 43 proves superades entre `test_app_next.py` i `test_app_next_validation.py`, 1 deseleccionada del bloc 6 i 1 avís de deprecació d'AnyIO/pytest. L'AppTest integral verifica la càrrega de DATA, les taules i traces, la importació i l'edició de límits, i el filtre combinat.

## FIN-B07-T02.4 — Decisió econòmica i criteris del propietari

- Estalvi eren traspassos entre comptes propis, previs a la compra de l'habitatge. El registre conserva els moviments, els imports amb signe i les categories originals. La presentació econòmica els exclou d'ingressos, despeses, balanç i benefici, siga quina siga la categoria. Es conserva el tipus per a usos futurs. Els altres tipus mantenen el tractament preexistent.
- L'informe de validació conserva la captura A i la reconstrucció original B. C separa registre i economia. D és una referència econòmica independent per verificar C. La captura real anterior va mostrar 25.000 € de diferència en el benefici històric. Cal repetir-la per comprovar el resultat de la política aprovada.
- Finances té com a objectiu central automatitzar processos i reduir l'input manual recurrent. La migració ha de mantenir o reduir la càrrega manual respecte de l'original.
- La importació local de `limits.csv` és provisional per al desenvolupament i la validació offline. En producció es vol conservar la lectura automàtica de límits, l'edició a Configuració i la persistència. La integració externa i les escriptures a Sheets requeriran autorització explícita en la fase corresponent.
- DATA és la font de reconstrucció del prototip. La substitució definitiva de `bf` i `af` resta pendent d'aprovació. La revisió arquitectònica compararà mantenir els agregats, regenerar-los automàticament, calcular-los sota demanda i usar memòria cau amb invalidació. El propietari validarà la decisió segons consistència, rendiment, mantenibilitat i experiència d'usuari.
- Conda `ferms`: 48 proves superades entre `test_app_next.py` i `test_app_next_validation.py`, 1 deseleccionada del bloc 6 i 1 avís de deprecació d'AnyIO/pytest. L'AppTest verifica els punts reals de les traces econòmiques i la presència d'Estalvi al detall. La revalidació amb els exports de T02.2 i la revisió funcional i visual resten pendents.
