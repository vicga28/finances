# Predicció operativa de Serveis

`previsio_serveis.predir_serveis()` rep fonts estructurades injectades i retorna un `PrevisioServeis` amb set DataFrames i la configuració efectiva. Reutilitza `construir_historic_pagaments()`, la selecció compartida de `predecir_pagaments()` i el calibrador de T09. Els imports en EUR representen sortides econòmiques del registre. H1 és el mes natural següent al mes de l'origen. H12 és el dotzè mes posterior. L'acumulat comença a H1.

| Servei | Ocurrència | Import en un mes de pagament |
|---|---|---|
| Aigua | Fase bimestral inferida | Mediana de les darreres sis sortides mensuals positives vàlides |
| Electricitat | Patró mensual inferit | Mediana de les darreres tres |
| Gas | Fase bimestral inferida | Mediana de les darreres tres |
| WiFi | Patró mensual inferit | Darrera sortida mensual positiva vàlida |

### Entrades i disponibilitat

- `moviments` conté el registre original amb `Any, Mes, Dia, Tipus, Categoria, Concepte, Import`. L'origen és una data local, l'horitzó és d'1 a 12 mesos i la política per defecte és R1. Les fonts autoritzades són les passades a la crida. Es poden declarar àlies de font sense rutes ni dades personals.
- R1 usa com a màxim fins al penúltim mes anterior al mes de l'origen. R0 arriba fins al mes immediatament anterior i exigeix `CompletesaMoviments` que cobreixi aquest mes, amb disponibilitat acreditada a l'origen, data posterior al tancament i evidència explícita. Si l'evidència falta, la predicció R0 queda bloquejada amb el motiu. En ambdues polítiques l'evidència disponible pot retallar el suport o declarar-hi mesos exclosos.
- Un `snapshot_disponible_des_de` acreditat limita l'històric als mesos ja tancats en aquella data. Si el snapshot encara no estava disponible a l'origen, el servei bloqueja la previsió. Sense snapshot ni dates per fila, la completesa mensual és un proxy de visibilitat del registre. Si el CSV porta la columna opcional `data_disponibilitat`, s'admeten només files amb una data vàlida, posterior o igual a la data registrada i ja disponible a l'origen i al snapshot, quan n'hi ha. Declareu en l'evidència els buits de cobertura coneguts. Els indicadors de completesa no proven la integritat de cada anotació ni un càrrec bancari.
- El registre original és la via per defecte. El motor de conciliació identifica correccions consolidables dins del suport visible. Una correcció només entra a la via operativa quan `EvidenciaCorreccio` n'identifica la disponibilitat a l'origen, l'àlies de la font i la justificació, i el motor localitza la signatura unívocament. Les correccions vinculades requereixen totes les peces. Una correcció que avança un moviment encara fora del tall d'entrenament no el pot introduir a l'històric. La traça diferencia consolidable, aplicada i disponibilitat sense acreditar.
- `mostra_t09` és EXP-36 de la via original i d'un experiment complet T09. `factures` és una font estructurada opcional per al context contractual elèctric. La seva emissió i la disponibilitat acreditada es tallen a l'origen. El context contractual només intervé al calibratge. Cal conservar el mateix significat de sortida registrada i la mateixa població de Serveis en els moviments i la mostra històrica.

### Sortides i contracte amb app_next

| Taula del ZIP | Atribut | Clau i ús |
|---|---|---|
| `OP-01_prediccions_servei` | `mensual` | Servei i mes objectiu. Punt, disponibilitat, model d'import i d'ocurrència, periodicitat i fase, període i finestres d'entrenament, nombre d'observacions i darrer mes usat, font de moviments i IDs de correccions aplicades que toquen el servei. |
| `OP-02_conjunt_mensual` | `conjunt` | Mes objectiu. Import complet amb els quatre serveis disponibles, import parcial quan només hi ha un subconjunt, i motiu i recompte de components. |
| `OP-03_acumulats` | `acumulats` | Servei o conjunt i durada 3, 6 o 12. Suport inclusiu `inici`–`fi`. El conjunt exigeix els quatre serveis a cada mes. Si l'horitzó sol·licitat és menor, el total és absent i es mostra el subtotal conegut quan n'hi ha. |
| `OP-04_incertesa` | `intervals` | Sèrie, origen, retard, tipus de finestra, horitzó, inici, fi i nivell. Límits, estat, mètode, cohort, recompte de residuals i unitats disjuntes, claus de suport, última data real admesa, evidència i fiabilitat. |
| `OP-05_cobertura` | `cobertura` | Sèrie, retard, tipus de finestra, durada si és acumulada, nivell i estat del rang històric. Casos avaluables, encerts, mesos finals diferents i darrera disponibilitat del real. |
| `OP-06_fonts` | `fonts` | Àlies i ús. Estat i criteri de disponibilitat, dates admissibles i bloquejos. |
| `OP-07_correccions` | `correccions` | ID de correcció. Estat consolidable dins del tall i estat operatiu, serveis abans i després quan s'aplica, àlies i data d'evidència. |

`prediccio_eur` nul indica absència del punt o del total complet. Un zero vàlid compta com a component disponible. `import_parcial_conegut_eur` només s'omple quan hi ha algun component disponible i el total és incomplet. La columna `darrera_observacio_admissible` és el darrer mes de les finestres del model, inclosos els mesos amb ocurrència negativa vàlida. Les finestres i recomptes d'import indiquen el suport del model condicional.

Una futura integració a `app_next/services/forecasts.py` pot invocar el servei a la capa de serveis amb les fonts i metadades proveïdes per la capa de dades, i lliurar els resultats al domini i a la presentació. Per enllaçar incertesa, l'adaptador correspon `servei` amb `serie`, `R0/R1` amb `retard` 0/1 i usa la clau temporal de la finestra i el nivell. La presentació ha de mostrar l'estat i el motiu quan falta un valor i associar la fiabilitat als límits. La selecció del model, les sumes i el calibratge pertanyen al servei. La lectura de fitxers i el ZIP són responsabilitat del diagnòstic. El contracte separa l'objectiu mensual i les fonts de les regles pròpies de Serveis, de manera que una futura ampliació podrà reutilitzar-lo amb les seves pròpies sèries i components.

### Incertesa i fiabilitat

El punt prové del baseline. El marge es torna a calcular amb residuals de prediccions anteriors i reals disponibles a l'origen. Per a cada finestra, el real original de T09 és elegible a partir del primer dia del mes següent al final més el retard R0/R1. L'ajust conserva les cohorts i els llindars de DEC-051. El 80% demana 20 unitats disjuntes per a l'estat empíric i 8 per a un rang orientatiu. El 95% demana 80 i 40 respectivament. S'exigeix suport propi complet per a un acumulat. Si falta suport, els límits queden buits. Quan s'apliquen correccions, dates estrictes per fila o un retall explícit del suport, el calibratge de T09 queda absent per incompatibilitat metodològica. Un rang orientatiu usa extrems observats i té la limitació descriptiva corresponent. El punt queda fix encara que els límits siguin asimètrics.

La cobertura es recalcula preqüencialment amb resultats ja disponibles a l'origen de consulta. S'agrupa per sèrie, retard, tipus de finestra, durada acumulada, nivell i estat històric. Agrupar horitzons mensuals permet llegir l'evidència del servei, amb denominadors explícits i possibles dependències. S'indica cobertura desfavorable quan la proporció observada és inferior al nivell demanat i hi ha almenys el mínim orientatiu de mesos finals diferents. Amb menys suport s'indica evidència limitada. Una advertència de la mateixa sèrie i nivell es conserva si un rang nou canvia d'estat. Aquestes etiquetes són descriptives. Els resultats del propietari a T09.1 mostren una limitació especial en el rang orientatiu R1 de WiFi, amb 19 casos dins de 48. La cobertura agregada comunicada queda documentada a `BLOCK_06_STATUS.md`. A les consultes retrospectives el motor només mostra l'evidència disponible a la data consultada.

### Simulació local de desenvolupament per a T11

Executeu des de l'arrel amb el CSV original de desenvolupament i el ZIP complet T09.1 ja generat. El directori de sortida ha d'existir, ser privat i quedar fora del repositori. L'origen escollit genera març de 2025 a febrer de 2026 amb H1–H12. La comanda consumeix EXP-36 i genera un únic ZIP amb les set taules i el manifest. Es poden reutilitzar les factures estructurades de desenvolupament afegint `--factures $facturesDev` quan es disposi de les dates contractuals acreditades.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$movimentsDev = Read-Host 'Ruta del CSV original de moviments de desenvolupament'
$t09 = Read-Host 'Ruta del ZIP de desenvolupament T09.1 complet'
$privat = Read-Host 'Ruta del directori privat existent de resultats'
& $py -B .\diagnostic_previsio_operativa.py predir --desenvolupament --moviments $movimentsDev --calibratge-t09 $t09 --origen 2025-02-01 --horitzo 12 --politica R1 --sortida (Join-Path $privat 'T11-serveis-desenvolupament.zip')
```

Obriu el manifest i compareu els mesos, estats i absències d'OP-01–03 amb els límits d'OP-04, la cobertura d'OP-05 i la traça d'OP-06–07. L'opció `--desenvolupament` rebutja orígens o objectius fora del període de desenvolupament.

### Prediccions futures amb fonts actualitzades

Mantingueu el CSV original actualitzat i el mateix significat d'import. Trieu un origen real de previsió i indiqueu, si existeix, el JSON privat amb l'evidència coneguda en aquella data. El ZIP de desenvolupament T09.1 es pot conservar com a font de residuals per a la via compatible. La comanda següent és el procediment operatiu pendent d'execució.

```powershell
$movimentsActuals = Read-Host 'Ruta del CSV original actualitzat'
$origenFutur = Read-Host 'Data local de previsió en format AAAA-MM-DD'
$argumentsDisponibilitat = @()
$disponibilitat = Read-Host 'Ruta del JSON privat de disponibilitat, o Retorn'
if ($disponibilitat) { $argumentsDisponibilitat = @('--disponibilitat', $disponibilitat) }
& $py -B .\diagnostic_previsio_operativa.py predir --moviments $movimentsActuals --calibratge-t09 $t09 --origen $origenFutur --horitzo 12 --politica R1 @argumentsDisponibilitat --sortida (Join-Path $privat "T11-serveis-$origenFutur.zip")
```

El JSON admet les claus opcionals `snapshot_disponible_des_de`, `completesa` i `correccions`. `completesa` és un objecte amb `fins_mes` (`AAAA-MM`), `disponible_des_de` (`AAAA-MM-DD`), `evidencia` i, opcionalment, `mesos_exclosos` (llista). Cada element de `correccions` conté `id_correccio`, `disponible_des_de`, `font` i `justificacio`. Feu servir l'evidència existent i els IDs del motor. El CSV i aquest JSON es mantenen separats. L'export omet conceptes originals, justificacions lliures, rutes de font i files de l'històric. Amb completesa acreditada es pot demanar `--politica R0` amb el mateix procediment.

### Congelació per a l'avaluació final

1. Deseu en privat el SHA de `git rev-parse HEAD`, la versió de Python de `ferms`, la comanda i el manifest del diagnòstic de desenvolupament. El manifest inclou l'origen, l'horitzó, la política, la via, els models, el protocol, l'ID T09 i l'empremta EXP-36 quan correspon.
2. Conserveu en un inventari privat les empremtes `Get-FileHash -Algorithm SHA256` dels CSV, ZIP i fitxers opcionals autoritzats, amb les dates de disponibilitat. Fixeu els orígens, la definició del real, el tractament de l'absència, les mètriques i els desglossaments abans de llegir resultats de la reserva. Registreu qualsevol desviació.
3. En una actuació posterior autoritzada, mantingueu separats entrenament, calibratge i puntuació. La reserva de maig a octubre de 2026 és una avaluació temporal limitada i parcialment inspeccionada en fases anteriors. L'etiqueta de l'avaluació ha de reflectir aquesta exposició prèvia i el seu abast de sis mesos.
