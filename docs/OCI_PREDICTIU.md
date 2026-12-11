# Avaluació i primera previsió operativa d'Oci

## FIN-B06-T27.1 — Tancament operatiu

El propietari comunica 132/132 prediccions individuals disponibles, 12/12 totals mensuals i 3/3 acumulats complets, zero categories sense predictor, empremta de DATA coincident amb T26.3 i contrast retrospectiu coincident amb les mètriques comunicades. Es tanca la primera versió operativa amb la tria de T27.

Persisteix el biaix positiu en desenvolupament. Les mostres acumulades inclouen finestres solapades i el suport anual aparellat és escàs. Maig–octubre de 2026 és una validació temporal inspeccionada amb resultats mixtos. La puntuació prospectiva i l'evidència per a un interval conjunt continuen obertes.

## FIN-B06-T27 — Selecció operativa provisional

La revisió externa comunicada pel propietari confirma que T26.3 conserva les fonts i els paràmetres de T26.1, amb claus úniques i cap registre d'Oci sense mes. La correcció recupera els 32 mesos de desenvolupament amb real conjunt complet i les 30, 27 i 21 finestres de 3, 6 i 12 mesos. La validació de maig–octubre de 2026 disposa de sis reals mensuals complets. Els moviments originals vàlids es conserven, llevat de duplicats acreditats.

| Categoria | Predictor | Alternativa |
|---|---|---|
| Altres | `mitjana_12` | |
| Beguda | `mediana_12` | |
| Compres | `mediana_12` | |
| Entrades | `mitjana_12` | |
| Restaurant | `mediana_12` | |
| Subscripcions | `mateix_mes_any_anterior` | `mitjana_12` si falta el punt estacional |
| Supermercat | `mitjana_3` | |
| Tabac | `mitjana_12` | |
| Transferencies | `zero_inactiu` | `mediana_12` si manca inactivitat acreditada |
| Transport | `mediana_12` | |
| Viatges | `mitjana_12` | |

La reconstrucció externa de la tria amb OCI-P04 compara els mateixos casos amb la `mitjana_12` conjunta. En desenvolupament, el MAE baixa un 17,4% a H1 (18 casos), un 33,2% a H3 (16), un 40,6% a H6 (13) i un 45,0% a H12 (7). Persisteix el biaix positiu del conjunt. Les finestres acumulades d'orígens consecutius comparteixen mesos i els casos aparellats de l'horitzó anual són escassos. La validació inspeccionada mostra una millora mensual marginal (6 casos), un lleu empitjorament trimestral (4) i una millora semestral (1). La tria queda fixada provisionalment sense reajustar-la amb aquesta validació.

Per a Viatges es prefereix la finestra recent de 12 mesos naturals amb un valor admissible a cada mes segons OCI-P04. La mitjana històrica obté bons errors acumulats amb suport variable i barreja observacions amb mesos complets. Si la finestra recent inclou subtotals observats amb completesa desconeguda, l'emissió n'indica el nombre de mesos. Un buit sense cobertura segueix bloquejant el predictor.

### Emissió i contrast en un ZIP privat

`previsio_oci.predir_oci()` rep una font preparada amb `preparar_font_oci()` i una data d'origen explícita. R1 fixa el tall nominal dos mesos abans del mes d'origen, i H1 és el mes següent a l'origen. Els punts són en EUR amb sortides positives netes. L'export amb `diagnostic_oci.py --origen-operatiu` usa el mateix CSV i la mateixa evidència per a la previsió i el contrast. El contrast reconstrueix els predictors per categoria a cada origen, conserva les cohorts i l'abast comparable d'OCI-P04, i calcula errors aparellats amb la referència `mitjana_12`.

| Fitxer | Contingut |
|---|---|
| OCI-OP01 | Punts H1–H12 per categoria i conjunt. Mostra el model assignat, l'efectiu, l'alternativa provada i aplicada, l'estat i el suport mensual. |
| OCI-OP02 | Acumulats des d'H1 a H3, H6 i H12, amb punts esperats i disponibles. |
| OCI-OP03 | Cobertura històrica, aptitud i incidències a l'origen. Per a Transferencies inclou la separació acreditada dels imports observats admissibles dels darrers 12 mesos. |
| OCI-P03 | Contrast conjunt compacte de `composicio_operativa` i `mitjana_12` a H1 i als acumulats H3, H6 i H12, per cohort. Inclou denominadors, biaix i errors aparellats. |
| `manifest.json` | Paràmetres, cobertura, tall, font i codi amb SHA-256, procedència i inventari de les taules. |

El total mensual exigeix un predictor amb valor per a cada categoria visible sota R1. Una categoria sense assignació queda identificada i el total és absent, amb subtotal dels punts disponibles. Els acumulats segueixen la mateixa regla per a tots els punts de la finestra. El total complet de la projecció es refereix a l'abast visible a l'origen. La cobertura del suport es mostra independentment. A Transferencies, dotze mesos consecutius coberts i sense moviments, amb història anterior, permeten el zero per inactivitat. Un moviment al tram recent després d'un silenci acreditat pot assenyalar una reactivació. La mediana pot donar un zero estimat i el flux continua dins de DATA. A Altres, una finalització acreditada permet mostrar el candidat ajustat en una columna separada. Els objectius i les possibles reaparicions només són senyals datats i la tria operativa continua fixa. No cal una fulla nova.

### Ordre PowerShell per a T27

Reutilitzeu les dades i els paràmetres de T26.3 per reproduir el contrast. L'origen de l'emissió futura és independent de la referència de puntuació. Feu servir un directori privat existent fora del repositori que admeti enllaços durs. Els arguments opcionals d'exclusió, rang d'orígens, disponibilitat de còpia i anonimització de T26 continuen disponibles.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$csv = Read-Host 'Ruta del CSV original de DATA'
$privat = Read-Host 'Directori privat existent fora del repositori'
$captura = Read-Host 'Data de captura del CSV (AAAA-MM-DD)'
$referencia = Read-Host 'Data de puntuació usada a T26.3 (AAAA-MM-DD)'
$origen = Read-Host 'Origen de la previsió (AAAA-MM-DD)'
$signe = Read-Host 'Signe de les sortides al CSV (1 o -1)'
$realInici = Read-Host 'Primer mes complet per puntuar (AAAA-MM, o Retorn)'
$realFi = Read-Host 'Darrer mes complet per puntuar (AAAA-MM, o Retorn)'
$r1Inici = Read-Host 'Primer mes complet reconstruïble amb R1 (AAAA-MM, o Retorn)'
$r1Fi = Read-Host 'Darrer mes complet reconstruïble amb R1 (AAAA-MM, o Retorn)'
$evidencia = Read-Host 'Ruta del JSON privat opcional (o Retorn)'
if (($realInici -xor $realFi) -or ($r1Inici -xor $r1Fi)) { throw 'Calen els dos extrems de cada rang de cobertura.' }
$opcions = @()
if ($realInici) { $opcions += @('--cobertura-des-de', $realInici, '--cobertura-fins', $realFi) }
if ($r1Inici) { $opcions += @('--cobertura-r1-des-de', $r1Inici, '--cobertura-r1-fins', $r1Fi) }
if ($evidencia) { $opcions += @('--evidencia', $evidencia) }
& $py -B .\diagnostic_oci.py --moviments $csv --data-captura $captura --referencia $referencia `
  --origen-operatiu $origen --signe-sortida $signe --sortida (Join-Path $privat 'T27-oci.zip') @opcions
```

### Avaluació de candidats T26–T26.3

## Abast i contracte

L'inventari T25 comunicat pel propietari identifica onze categories històriques: Altres, Beguda, Compres, Entrades, Restaurant, Subscripcions, Supermercat, Tabac, Transferencies, Transport i Viatges. Altres, Restaurant, Supermercat i Viatges tenen més pes recent. Hi ha recurrència, irregularitat, extraordinaris, estacionalitat i canvis d'hàbits. El predictor descobreix categories a cada origen i treballa a escala mensual de categoria.

El CSV original UTF-8 de DATA pot estar separat amb comes o punt i coma. Els imports amb coma decimal dins un CSV separat amb comes s'han de citar. S'admeten decimals de qualsevol escala, amb aritmètica decimal per a imports i sumes. El flux és la suma signada orientada a sortides positives, amb abonaments o ajustos de signe contrari. El mes de registre de DATA és la unitat observada. Les dates, etiquetes i límits de captura segueixen DEC-058. H1 és el mes natural següent al mes d'origen. A l'1 d'abril, el tall R1 és febrer i H1 és maig.

- Les files amb disponibilitat individual posterior queden fora de l'entrenament d'aquell origen. L'absència d'una data individual fa servir el proxy R1. Una data de captura actual permet la reconstrucció aproximada. Si declareu explícitament disponibilitat de la còpia amb `--snapshot-disponible-des-de`, aquesta bloqueja els orígens anteriors.
- Un mes amb files vàlides i sense declaració pot donar un subtotal observat per estimar, traçat a OCI-P01. Un mes buit només dona zero quan està cobert i sense incidències. Un zero net observat sense cobertura pot informar una estimació, però el real continua absent. Les dates, disponibilitats i imports invàlids o una atribució mensual indeterminada bloquegen l'aptitud afectada. Les coincidències de concepte, data i import generen un advertiment i tots els moviments vàlids sumen. Una baixa per duplicació requereix evidència explícita i datada que identifica el registre conservat i el duplicat.
- La cobertura dels reals és un rang independent, amb la seva referència R1 i exclusions. La cobertura d'orígens pot procedir de declaracions datades o, per a una primera passada, d'un rang complet reconstruït que només s'aplica en arribar al tall R1 de cada origen. Feu servir aquest rang quan pugueu assumir que els mesos també eren complets al tall històric. Amb el rang buit, els buits d'entrenament continuen absents. Aquesta reconstrucció no acredita la disponibilitat històrica.

## Candidats

| Candidat | Suport i ús |
|---|---|
| Mitjanes 3, 6 i 12 mesos | La finestra natural acaba a R1 i tots els mesos necessiten valor. Mostren sensibilitat als canvis d'hàbits. |
| Mitjana històrica | Usa tots els mesos amb valor des de la primera observació visible, amb 12 mesos útils com a mínim. Compara trajectòria llarga i recent. |
| Mediana de 12 mesos | Redueix la influència dels pics amb el mateix suport mensual de la mitjana de 12. |
| Mateix mes de l'any anterior | Referència estacional quan el mes homòleg és visible i té valor. Amb R1, H11 i H12 queden fora del seu suport. |
| Freqüència i magnitud | Freqüència dels mesos positius per mediana positiva en un any complet, amb dos o més mesos positius i mesos zero. Amb devolucions netes negatives queda fora del suport. Amb la mitjana positiva es reproduiria la mitjana mensual i es perdria el contrast robust. |
| Calendari de Subscripcions | Per concepte, demana tres cobraments nets positius unívocs i dos intervals iguals d'1, 2, 3, 6 o 12 mesos. Prolonga la fase amb el darrer import. Si hi ha quotes pendents o un venciment esperat ja ha passat, falta el total de categoria i es conserva el subtotal inferit. |
| Zero d'inactivitat | Exigeix història prèvia i 12 mesos consecutius coberts i sense moviments. Una nova fila després d'un silenci acreditat desactiva el zero i genera un senyal de possible reactivació. Es compara amb la mitjana històrica sobre el mateix suport. |
| Mitjana de 12 amb finalització acreditada | Per a Altres, retira del predictor la contribució històrica dels moviments coberts per una finalització disponible a l'origen, i només s'emet quan l'ajust és aplicable al mes objectiu. La resta de candidats i els reals conserven la sèrie sencera. |

El propietari confirma que les quatre subscripcions recents continuen actives i comunica que T26.1 no va obtenir prediccions avaluables del calendari. El calendari es deriva del registre amb les mateixes regles d'inferència de T26. OCI-P01 mostra quotes inferides, conceptes pendents i motius, com suport insuficient, cadència irregular, mostra ambigua, moviments posteriors o venciment passat. Un sol pendent pot bloquejar el total. OCI-P04 conserva el subtotal de les quotes inferides per mes objectiu, inclòs zero si cap quota inferida hi venç. Aquest subtotal queda fora de la puntuació del calendari. La referència del mateix mes de l'any anterior es manté com a candidat de categoria.

Transferencies correspon principalment a retirades d'efectiu segons el propietari, que actualment en fa poc ús. El real principal conserva el flux de DATA. OCI-P04 identifica separadament moviment de diners, consum acreditat i indeterminat quan la font conté declaracions suficients. La resta de casos preserva la classificació original. No s'incorpora la declaració actual als orígens passats.

Per a Altres, OCI-P01 compta extraordinaris declarats i possibles atípics alts segons mediana i MAD. Els atípics estadístics continuen dins les sèries. Els fets de finalització, objectiu pressupostari i possible reaparició tenen vigència i disponibilitat pròpies. OCI-P04 assenyala els dos darrers quan són vigents al mes objectiu. L'objectiu opcional queda a l'evidència privada i cap d'aquests dos senyals modifica la predicció.

## Avaluació i ZIP

S'emet a l'inici de cada mes. El desenvolupament acaba amb els objectius de febrer de 2026 i la validació comprèn maig–octubre de 2026, ja observats descriptivament. El diagnòstic produeix la projecció d'abril H1–H6 i sis H1 mòbils, així com la resta de leads disponibles. Els candidats i els llindars estan fixats per a aquesta passada. En orígens successius es poden incorporar moviments que ja passen el tall R1. Els acumulats H3, H6 i H12 comencen a H1, demanen tots els mesos i queden íntegrament dins la mateixa cohort. La validació de sis mesos permet H3 i H6. H12 s'avalua al desenvolupament si hi ha suport.

El conjunt exigeix tots els punts de les categories conegudes a l'origen. Si el real conté una categoria nova, es conserva el contrast dels dos imports i es marca l'abast com a no comparable. Una etiqueta de categoria absent impedeix acreditar el conjunt. Les mètriques mostren casos, disponibilitat, cobertura, MAE, RMSE i biaix (predicció menys real). La comparació amb la mitjana de 12 mesos, o amb l'històric per al zero, usa exactament els mateixos casos. Compareu els denominadors i el resultat en més d'un origen abans d'atribuir una millora a un candidat en categories amb pics aïllats.

Els candidats específics només apareixen com a predictors a la categoria pròpia. Al conjunt, `rol_model=variant_amb_base_fora_categoria` identifica que la resta de categories usa la mitjana de 12. Per avaluar posteriorment una tria explícita, `--models-categories <ruta-local>` accepta un JSON amb un mapa d'etiqueta de categoria a nom del candidat. Per exemple, `{"Categoria sintètica":"mitjana_3"}`. El diagnòstic afegeix `composicio_categories` a OCI-P03 i OCI-P04. Cada total exigeix una tria i un punt disponible per a totes les categories visibles a l'origen. La tria s'injecta des de fora del diagnòstic.

El manifest resumeix la sensibilitat de la mitjana de 12 a l'antic criteri de coincidències. Es repeteix l'avaluació i es recullen només els grups amb canvis a H1 i als acumulats de 3, 6 i 12 mesos, amb denominadors i errors de cada suport. Les diferències entre errors poden reflectir canvis de suport.

| Fitxer | Contingut |
|---|---|
| OCI-P01 | Cobertura, estat de la categoria, aptitud per candidat, coincidències i motius pendents del calendari per origen. |
| OCI-P02 | Mètriques mensuals i aparellades per categoria, fase i horitzó. |
| OCI-P03 | Mètriques mensuals del conjunt i acumulades per categoria i conjunt. |
| OCI-P04 | Punts i reals per origen i horitzó, estats, coincidències als reals, subtotals de calendari i agregats acreditats de Transferencies. |
| `manifest.json` | Fonts i codi amb SHA-256, paràmetres, dates, entorn i inventari. |

El ZIP és reproduïble amb els mateixos bytes i paràmetres i es publica en creació exclusiva. Conté agregats de categoria i cap concepte ni fila original. Les etiquetes sospitoses s'anonimitzen amb el mecanisme de T23. Podeu afegir `--anonimitzar-categories` per anonimitzar totes les etiquetes. El ZIP conté imports agregats privats.

## Execució local amb PowerShell

Useu un directori privat existent fora del repositori que admeti enllaços durs, com NTFS. Indiqueu el signe real de les sortides a DATA. Per puntuar fins a octubre de 2026 la referència R1 ha de ser de desembre de 2026 o posterior i la captura ha de ser posterior a octubre. Deixeu les parelles de cobertura buides si no disposeu d'evidència suficient.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$csvOci = Read-Host 'Ruta del CSV original de DATA'
$privat = Read-Host 'Directori privat existent fora del repositori'
$captura = Read-Host 'Data de captura del CSV (AAAA-MM-DD)'
$referencia = Read-Host 'Data de puntuació (AAAA-MM-DD)'
$signe = Read-Host 'Signe de les sortides al CSV (1 o -1)'
$realInici = Read-Host 'Primer mes complet per puntuar (AAAA-MM, o Retorn)'
$realFi = Read-Host 'Darrer mes complet per puntuar (AAAA-MM, o Retorn)'
$r1Inici = Read-Host 'Primer mes complet reconstruïble als orígens R1 (AAAA-MM, o Retorn)'
$r1Fi = Read-Host 'Darrer mes complet reconstruïble als orígens R1 (AAAA-MM, o Retorn)'
$opcionsOci = @()
if ($realInici -or $realFi) { $opcionsOci += @('--cobertura-des-de', $realInici, '--cobertura-fins', $realFi) }
if ($r1Inici -or $r1Fi) { $opcionsOci += @('--cobertura-r1-des-de', $r1Inici, '--cobertura-r1-fins', $r1Fi) }
& $py -B .\diagnostic_oci.py --moviments $csvOci --data-captura $captura --referencia $referencia --signe-sortida $signe --sortida (Join-Path $privat 'T26.2-oci.zip') @opcionsOci
```

`--excloure-mes AAAA-MM` retira un real i `--excloure-mes-r1 AAAA-MM` retira un mes de l'entrenament reconstruït. Es poden repetir. `--origen-des-de` i `--origen-fins` permeten acotar els orígens. Si hi ha un ZIP amb el mateix nom, trieu un nom lliure.

### Evidència privada opcional

Si existeix documentació acreditada, `--evidencia <ruta-local>` llegeix un JSON amb les claus opcionals `cobertura_origens`, `duplicats` i `fets`. El fitxer i les etiquetes de concepte queden en local. Les cobertures amb data substitueixen el rang R1 reconstruït i requereixen `des_de`, `fins` i `disponible_des_de`.

L'objecte `duplicats` conté `sha256_moviments`, l'SHA-256 del CSV exacte en minúscules, i `files`, una llista d'objectes amb `fila`, `original` i `disponible_des_de`. Els números són ordinals de registres CSV a partir d'1, després de la capçalera, saltant registres buits i comptant tots els tipus de moviment. Les dues files han de ser d'Oci, vàlides i coincidents en categoria, concepte, data i import. La referència a l'original és obligatòria i l'original es conserva. La data indica quan es va acreditar la duplicitat. L'únic fitxer que es modifica és la sortida del diagnòstic.

Cada fet requereix `tipus`, `categoria`, `concepte`, `des_de`, `fins` i `disponible_des_de`. Els mesos són AAAA-MM i les dates AAAA-MM-DD. Tipus admesos:

- `extraordinari` i `finalitzat` sobre el concepte i el tram històric.
- `objectiu_pressupostari` i `possible_reaparicio` amb període de vigència i concepte opcional (cel·la buida). Un objectiu pot incloure `objectiu_eur` com a cadena decimal local.
- `moviment_diners` i `consum` sobre el concepte i les dates acreditades. Aquests dos valors es poden llegir de `naturalesa` amb disponibilitat individual o captura admissible a la puntuació. L'`extraordinari` de `naturalesa` requereix disponibilitat individual a l'origen.
