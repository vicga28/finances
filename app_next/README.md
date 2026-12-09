# Prototip independent de Finances

Aquest prototip és només per revisar estructura i navegació. El mode inicial mostra **dades sintètiques**, clarament etiquetades; el mode fitxers locals mostra només fitxers que la persona selecciona explícitament. No llegeix Sheets, Drive ni secrets, no escriu dades externes i no substitueix `visavis_v8.py`.

## Arrencada

Des de l'arrel del repositori:

```powershell
& 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -B -m streamlit run app_next/app.py
```

## Mode de fitxers locals de l'aplicació

1. A la barra lateral, selecciona **Fitxers locals**.
2. Carrega el CSV de moviments exportat des de DATA (`Any;Mes;Dia;Tipus;Categoria;Concepte;Obs;Import`). Sense aquest fitxer no es mostra el mode financer local ni s'utilitza el demo com a fallback.
3. Si vols el resum documental, carrega també el CSV estructurat de factures de `test_invoice_reader.py`.
4. Revisa el fingerprint, esquema, hora de càrrega, rang temporal observat i recompte de dates/imports malformats o absents. Els fitxers són en memòria durant la sessió; no es desen al repositori.
5. El selector d'any/mes i els filtres de tipus/categoria limiten la visualització. A **Prediccions**, origen/horitzó són controls independents i l'entrenament usa els moviments complets de la font vigent amb la política del baseline consolidat. Canviar de fitxer invalida la predicció de sessió; no pot reusar el resultat d'una altra font.

Els moviments mantenen els signes del CSV i les observacions no apareixen al detall. Una absència de files no es completa amb zeros. El rang observat no acredita completesa. El baseline prediu moviments registrats, no pagaments bancaris confirmats. La pàgina Factures resumeix imports documentals, no els presenta com a pagats.

## Diagnòstic de factures reals (local, explícit)

Des de la pantalla existent `test_invoice_reader.py`, descarrega l'export `factures_extretes.json` (recomanat per conservar lectures i components imbricats). Després obtén l'export local de moviments des de `diagnostic_moviments.py`: primer cal prémer explícitament el control de lectura DATA ja existent i, quan el DataFrame sigui disponible, descarregar el CSV. Aquestes pantalles són apps independents i no comparteixen `session_state`.

Executa el diagnòstic local:

```powershell
& 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -B -m streamlit run diagnostic_models_explicatius.py
```

Carrega els dos fitxers locals als controls corresponents. No es puja ni es mostra text PDF íntegre. L'export de factures requereix l'extracció explícita existent, que pot consultar Drive quan es prem el seu control; l'export de moviments requereix la lectura explícita existent, que pot consultar Sheets. El diagnòstic nou no inicia aquestes lectures ni escriu en cap servei.

El CSV de moviments conserva les columnes DATA `Any;Mes;Dia;Tipus;Categoria;Concepte;Obs;Import`; l'interface agrega per servei, mes registrat i sentit, no mostra `Obs` i no anomena la data com a pagament confirmat. JSON és el format recomanat per a factures imbricades; CSV només descodifica aquestes estructures si el contingut és JSON vàlid. Dates/imports invàlids s'etiqueten i no passen a zero. Comanda PowerShell des de l'arrel del repositori:

```powershell
& 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -B -m streamlit run diagnostic_models_explicatius.py
```

## Estructura

- `app.py`: punt d'entrada offline.
- `data/demo.py`: fixture sintètic.
- `domain/finance.py`: agregacions pures i font injectable via `render(DataFrame)`.
- `ui.py`: navegació Streamlit.

## Funcionalitats

Les pestanyes originals es presenten primer i en el seu ordre conegut: **Distribució mensual**, **Vista anual**, **Històric**, **Models** i **Configuració**. Inclouen mètriques amb comparacions, barres per categoria i concepte, resum mensual, límits locals amb tendència de sis punts, desglossaments de lloguer/serveis/ingressos, matrius històriques i orientació del gradient. Els imports conserven els signes DATA i els formats monetaris catalans.

Les seccions noves **Prediccions** i **Factures i consums** són separades de les pestanyes originals. El baseline de pagaments no rep els filtres de visualització. Les agregacions de domini són pures; mesos/valors absents es mantenen absents en lloc de crear zeros. Els límits només es guarden a la sessió actual i no s'escriuen a cap servei. Les observacions lliures no es mostren. La paleta i el spacing exactes de l'aplicació original no s'han reproduït.

La pantalla de prediccions usa la sèrie sintètica separada i l'adaptador al baseline consolidat; no estima incertesa sense residus compatibles. El diagnòstic explicatiu és una eina local independent: el candidat d'aigua està connectat al backtest sintètic, però els seus resultats encara no són validació real ni operativa.

## Pendents

Validació local de les vistes migrades, candidats explicatius validats, accessibilitat i revisió visual del propietari. La paritat exacta queda pendent per zero-fill de períodes absents, paleta/espaiat, observacions lliures i persistència externa dels límits. No desplegar ni connectar serveis sense revisió separada.

## Taules i informe de validació explicatiu

`diagnostic_models_explicatius.py` identifica les taules amb EXP-01–EXP-15, deixa explícites les taules pendents i ofereix «Descarregar informe de validació» en Markdown. L'informe utilitza els resultats ja calculats a la sessió, mostra recomptes i truncament, i omet identificadors documentals innecessaris i camps lliures. El backtest de desenvolupament ofereix tots els 32 orígens mensuals des de juliol de 2023 fins a febrer de 2026 per defecte; es poden seleccionar finestres menors, retards de completesa 0/1 i horitzons d'1–12 mesos. Canviar filtres de visualització reutilitza el resultat de la mateixa font i configuració.
