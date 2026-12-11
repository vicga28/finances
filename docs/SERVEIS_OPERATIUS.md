# Predicció operativa de Serveis

La primera versió del motor queda operativa amb els quatre baselines de T10 i la política d'incertesa de T09/T10 (DEC-054). Es proposa emetre una previsió cada mes per incorporar informació nova quan sigui admissible sota R1. A la reserva, l'actualització va reduir el MAE d'Aigua i WiFi i va augmentar el d'Electricitat, Gas i conjunt. Els [resultats i límits de T11.2](BLOCK_06_STATUS.md#fin-b06-t113--tancament-de-la-primera-versió-operativa-de-serveis) es documentaren a T11.3.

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
- `snapshot_data_captura` dóna la data efectiva del CSV i `snapshot_disponible_des_de` acredita quan es podia usar la còpia. Si aquesta disponibilitat supera l'origen, la previsió queda bloquejada. Les dates de files i la cobertura declarada incompatibles amb la captura (o amb la cota superior del snapshot) produeixen un error explícit. Sense evidència de disponibilitat s'aplica el proxy de completesa mensual. Si el CSV porta la columna opcional `data_disponibilitat`, cada fila necessita una data vàlida entre el registre i l'origen. Declareu en l'evidència els buits de cobertura coneguts. [Regles temporals](TECHNICAL_DECISIONS.md#dec-058--coherència-temporal-del-registre-fin-b06-t221)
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

El propietari va completar la primera emissió local a T11.4 amb origen 11/12/2026, R1 i registre original. H1 és el mes natural posterior al mes de l'origen i H12 és el dotzè mes posterior. Aquella emissió cobreix de gener a desembre de 2027 i el darrer mes admissible és octubre de 2026. [Controls i resultats agregats de T11.4](BLOCK_06_STATUS.md#fin-b06-t114--primera-emissió-operativa-de-serveis)

Per a cada emissió, feu servir el CSV original actualitzat i el ZIP complet T09.1 de l'experiment congelat, amb la data local efectiva d'emissió. En el JSON de la via original podeu declarar `snapshot_data_captura`, `snapshot_disponible_des_de` i `completesa` segons l'evidència disponible. La reserva també accepta `snapshot_data_captura` a `puntuacio` per al CSV separat dels reals.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$movimentsActuals = Read-Host 'Ruta del CSV original actualitzat'
$t09 = Read-Host 'Ruta del ZIP de desenvolupament T09.1 complet i verificat'
$privat = Read-Host 'Ruta del directori privat existent de resultats'
$origenFutur = Read-Host 'Data local de previsió en format AAAA-MM-DD'
$argumentsDisponibilitat = @()
$disponibilitat = Read-Host 'Ruta del JSON privat de disponibilitat, o Retorn'
if ($disponibilitat) { $argumentsDisponibilitat = @('--disponibilitat', $disponibilitat) }
& $py -B .\diagnostic_previsio_operativa.py predir --moviments $movimentsActuals --calibratge-t09 $t09 --origen $origenFutur --horitzo 12 --politica R1 @argumentsDisponibilitat --sortida (Join-Path $privat "T11-serveis-$origenFutur.zip")
```

`completesa` admet `fins_mes` (`AAAA-MM`), `disponible_des_de` (`AAAA-MM-DD`), `evidencia` i la llista opcional `mesos_exclosos`. El CSV, el JSON de disponibilitat i el ZIP de sortida es mantenen en fitxers separats. Feu servir un directori de sortida privat fora del repositori. En altres usos, el JSON també admet `correccions` amb `id_correccio`, `disponible_des_de`, `font` i `justificacio`. R0 requereix completesa acreditada del mes immediatament anterior a l'origen.

El `predir` comprova que el ZIP de calibratge sigui de desenvolupament T09 complet i de la via original. Per confirmar la mostra congelada, reviseu al manifest de sortida `configuracio.experiment_t09` (`fin-b06-c96c45489d794247`) i `sha256_exp36` contra l'empremta independent de T10.1 documentada a [l'estat de T11.3](BLOCK_06_STATUS.md#resultats-reals-de-t112-comunicats-pel-propietari). La verificació automàtica contra el SHA-256 independent és pròpia de `avaluar-reserva`. Si el suport és incompatible, `configuracio.t09_utilitzable` serà fals i l'empremta de sortida quedarà buida. Preserveu la disponibilitat acreditada i consulteu el motiu i l'estat a OP-04. Reviseu els mesos, els punts absents o parcials i els rangs empírics, orientatius o absents a OP-01–04, amb l'evidència i la traça a OP-05–07. L'export omet conceptes originals, justificacions lliures, rutes de font i files de l'històric.

### Congelació per a l'avaluació final

FIN-B06-T11.1 congela el contracte del checkpoint `b5d0b9b69168c052e1b10aedc8599ec81c841ef4`. S'usen la via registre original, els quatre models de la primera taula, l'històric prioritari des de juliol de 2023 i la finestra d'ocurrència de 12 mesos de T10. R1 és la política principal. R0 requeriria una anàlisi secundària separada i evidència admissible del mes immediatament anterior per origen. Les correccions es mantenen fora de la via congelada. Aquesta execució usa l'opció de T10 sense font documental de context contractual elèctric.

El calibratge usa només `EXP-36_residuals.csv` del ZIP complet de T09.1 amb ID `fin-b06-c96c45489d794247` i tall 28/02/2026. La comanda comprova el protocol del manifest, l'ID i el SHA-256 dels bytes d'EXP-36 contra el valor independent del manifest de desenvolupament validat a T10.1. El motor conserva les regles de DEC-051 i DEC-052 sobre elegibilitat as-of, cohorts, llindars, finestres disjuntes i nivells 80% i 95%. Un buit o retall que afecti el suport admès, o l'ús de dates de disponibilitat per fila, pot fer incompatible el calibratge de T09. En aquest cas es veurà el motiu amb els límits buits a OP-04. Els punts segueixen el seu contracte as-of. Els residuals de la reserva queden a la puntuació.

| Modalitat | Origen | Horitzó | Objectiu | Darrer mes nominal R1 |
|---|---|---|---|---|
| A, fixa | 01/04/2026 | H1–H6 | maig–octubre 2026 | febrer 2026 |
| B, actualitzada | 01/04/2026 | H1 | maig 2026 | febrer 2026 |
| B, actualitzada | 01/05/2026 | H1 | juny 2026 | març 2026 |
| B, actualitzada | 01/06/2026 | H1 | juliol 2026 | abril 2026 |
| B, actualitzada | 01/07/2026 | H1 | agost 2026 | maig 2026 |
| B, actualitzada | 01/08/2026 | H1 | setembre 2026 | juny 2026 |
| B, actualitzada | 01/09/2026 | H1 | octubre 2026 | juliol 2026 |

El tall nominal aplica al mes de registre i la disponibilitat de cada fila o snapshot, quan es coneix, pot restringir-lo. Declareu la cobertura històrica real i tots els buits coneguts. Les exclusions de cobertura són conservadores i poden reflectir buits que s'han pogut identificar retrospectivament. Només s'atribueix completesa o disponibilitat històrica explícita a un origen quan l'evidència estava disponible aleshores. Sense evidència per fila o snapshot, R1 aproxima la visibilitat del registre. Març i abril de 2026 poden alimentar B quan passen el tall. Maig, juny i juliol també poden alimentar B un cop admissibles. Aquests moviments no intervenen en el calibratge, la tria de models ni l'ajust de paràmetres.

#### Puntuació predefinida

- La clau mensual de previsió és modalitat, origen, horitzó, servei o conjunt i mes objectiu. La clau del real i de l'aparellament A–B és servei o conjunt i mes objectiu. L'acumulat usa modalitat, sèrie i finestra inclusiva maig–octubre. Els rangs usen modalitat, sèrie, retard, tipus de finestra, horitzó, origen, inici, fi i nivell.
- El real original és la suma en EUR de les sortides vàlides del servei canònic pel mes de registre, sense compensar entrades i amb la normalització de l'històric de T09. Només entra un mes complet declarat pel propietari que ja sigui complet a la data de la font de puntuació segons R1. Octubre esdevé admissible l'01/12/2026. Confirmeu la completesa abans d'incloure un mes, també quan no hi ha moviments. Una fila de Serveis amb import, sentit, data o disponibilitat inconsistent deixa absent el real afectat. Si no es pot ubicar el mes de la fila, el servei queda sense real a la finestra. El procés exclou files datades fora dels objectius puntuats.
- Un zero estructural és un punt disponible. Un mes complet sense sortides vàlides i sense incidències és un real de zero. Les absències queden buides. El conjunt mensual requereix quatre serveis disponibles per costat. Els acumulats exigeixen sis mesos complets per costat, amb els quatre serveis a cada mes per al conjunt. B suma sis punts H1 emesos separadament. Els camps de recompte mostren el suport quan un total queda buit. OP-02 pot mostrar un import parcial identificat en un camp separat.
- Per modalitat i sèrie es compten sis objectius, els punts i reals disponibles i l'encreuament avaluable. El resum dona MAE, RMSE i biaix en EUR sobre el suport propi i sobre la intersecció comuna A–B. El residual és real menys predicció. El biaix i els errors mensuals aparellats i semestrals són predicció menys real. La diferència aparellada d'error absolut és B menys A, positiva quan B té més error. L'acumulat reporta un error amb signe per sèrie i modalitat si els dos totals són complets.
- Els límits es generen abans de carregar el CSV de reals. Es puntuen rangs mensuals d'A i B i, quan existeixen, rangs semestrals emesos a l'origen d'A. B no té un rang semestral emès conjuntament. S'inclouen els extrems en el recompte de dins. Es compten les cues per separat. La cobertura observada divideix els encerts pels casos amb rang i real. El resum dona amplada mitjana i mediana dels rangs disponibles i conserva els casos sense rang. Agrupa per modalitat, sèrie, tipus de finestra, nivell i estat del rang. El valor `horitzo=0` indica l'agrupació dels sis leads mensuals d'A o dels sis H1 de B. El detall conserva els horitzons originals. No se sumen marges mensuals per construir rangs semestrals.
- Els sis objectius són els mateixos per a les dues modalitats. La reserva va ser parcialment inspeccionada en fases prèvies. Els resultats descriuran aquests mesos i tenen dependència temporal possible. La mostra no acredita cobertura nominal, validació externa independent ni exactitud anual.

#### ZIP de T11.2

| CSV | Contingut |
|---|---|
| `OP-01_prediccions_servei` | Punts, estats, models, finestres, suport i tall admissible per modalitat. |
| `OP-02_conjunt_mensual` | Punts, suport i imports parcials identificats del conjunt. |
| `OP-04_incertesa` | Límits o motiu d'absència i traça de calibratge. |
| `OP-06_fonts` | Àlies fixos, estat de disponibilitat i dates de tall per origen. |
| `EF-01_puntuacio_mensual` | Punt, real, motiu d'absència, components reals i residual per modalitat i objectiu. |
| `EF-02_metriques_mensuals` | Cobertura, MAE, RMSE i biaix mensuals en suport propi i aparellat. |
| `EF-03_acumulat_semestral` | Totals individuals i conjunts, recomptes i error si el suport és complet. |
| `EF-04_comparacio_aparellada` | Punts i real sobre la mateixa clau, elegibilitat i diferència d'error absolut. |
| `EF-05_puntuacio_intervals` | Real, amplada, avaluabilitat, encert i cua per rang demanat. |
| `EF-06_resum_intervals` | Denominadors, cobertura, amplades i cues per modalitat, sèrie, tipus, nivell i estat. |

`manifest.json` identifica les taules i els recomptes, el calendari, el protocol, l'ID i el SHA-256 d'EXP-36, el checkpoint de referència, les versions i les empremtes del codi. El ZIP conté imports agregats per mes i sèrie. Conté àlies fixos i omet rutes privades, conceptes, notes, justificacions lliures, files originals i el fitxer EXP-36.

#### Preparació local de les fonts i execució de T11.2

El propietari va executar T11.2 localment. Aquest procediment conserva la traçabilitat de l'execució. Requereix dos exports CSV originals de registre, amb separador `;` i camps `Any, Mes, Dia, Tipus, Categoria, Concepte, Import`. L'històric ha d'incloure la cobertura disponible des de juliol de 2023 fins al darrer mes admès. La font separada de puntuació representa el registre disponible a la seva `data_referencia`. Pot incloure altres mesos, que queden fora de la puntuació. Preserveu la columna opcional `data_disponibilitat` si és acreditada. Conserveu localment el ZIP complet T09.1 i el SHA-256 `sha256_exp36` del manifest T10.1 validat. L'empremta de referència prové del manifest independent.

Deseu un JSON privat de cobertura amb l'esquema següent. Substituïu les dates d'exemple per dates confirmades, indiqueu tots els buits dins de l'històric i afegiu a `mesos_complets` exclusivament els reals de la reserva que pugueu acreditar. La llista buida deixa tots els reals absents.

```json
{
  "entrenament": {
    "inici_mes": "2023-07",
    "fi_mes": "2026-07",
    "mesos_exclosos": []
  },
  "puntuacio": {
    "data_referencia": "2026-12-01",
    "mesos_complets": []
  }
}
```

`entrenament.per_origen` és opcional. Cada clau és un dels sis orígens (`AAAA-MM-DD`). El seu objecte admet `snapshot_disponible_des_de` i `completesa` amb els camps descrits per a `predir`. Declareu-los només amb evidència efectiva. Les exclusions generals s'apliquen dins de cada tall encara que no hi hagi un document de completesa per a l'origen.

Executeu aquest bloc per seleccionar les fonts i desar l'inventari amb les seves rutes i empremtes. Mantingueu l'inventari i el ZIP al directori privat, fora del repositori.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$fonts = [ordered]@{
    entrenament = (Resolve-Path -LiteralPath (Read-Host 'CSV original per entrenar')).ProviderPath
    puntuacio = (Resolve-Path -LiteralPath (Read-Host 'CSV original separat per puntuar')).ProviderPath
    calibratge = (Resolve-Path -LiteralPath (Read-Host 'ZIP complet de T09.1')).ProviderPath
    cobertura = (Resolve-Path -LiteralPath (Read-Host 'JSON privat de cobertura')).ProviderPath
}
$shaExp36 = (Read-Host 'Valor sha256_exp36 del manifest validat de T10.1').Trim().ToLowerInvariant()
if ($shaExp36 -notmatch '^[0-9a-f]{64}$') { throw 'Cal el SHA-256 complet de la taula EXP-36' }
$privat = (Resolve-Path -LiteralPath (Read-Host 'Directori privat existent fora del repositori')).ProviderPath
$repo = (Get-Location).ProviderPath.TrimEnd('\')
if ($privat.TrimEnd('\') -eq $repo -or $privat.StartsWith($repo + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Seleccioneu un directori privat fora del repositori'
}
$zip = Join-Path $privat 'T11.2-serveis.zip'
$inventari = [ordered]@{
    tasca = 'FIN-B06-T11.2'
    git_head = (git rev-parse HEAD)
    python = (& $py --version)
    experiment_t09 = 'fin-b06-c96c45489d794247'
    sha256_exp36_validat_t10_1 = $shaExp36
    politica = 'R1'
    via = 'registre_original'
    cobertura = (Get-Content -Raw -Encoding UTF8 -LiteralPath $fonts.cobertura | ConvertFrom-Json)
    fonts = @($fonts.GetEnumerator() | ForEach-Object {
        [ordered]@{ funcio = $_.Key; ruta = $_.Value; sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $_.Value).Hash }
    })
    sortida = $zip
}
$inventari | ConvertTo-Json -Depth 12 | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $privat 'T11.2-inventari-privat.json')
```

Des de la mateixa sessió, amb les fonts inventariades intactes, una ordre genera i puntua les dues modalitats:

```powershell
& $py -B .\diagnostic_previsio_operativa.py avaluar-reserva --moviments $fonts.entrenament --reals $fonts.puntuacio --calibratge-t09 $fonts.calibratge --sha256-exp36 $shaExp36 --cobertura $fonts.cobertura --sortida $zip
```
