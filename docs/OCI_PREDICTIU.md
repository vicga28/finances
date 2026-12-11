# Avaluació predictiva d'Oci — FIN-B06-T26

## Abast i contracte

L'inventari T25 comunicat pel propietari identifica onze categories històriques: Altres, Beguda, Compres, Entrades, Restaurant, Subscripcions, Supermercat, Tabac, Transferencies, Transport i Viatges. Altres, Restaurant, Supermercat i Viatges tenen més pes recent. Hi ha recurrència, irregularitat, extraordinaris, estacionalitat i canvis d'hàbits. El predictor descobreix categories a cada origen i treballa a escala mensual de categoria.

El CSV original UTF-8 de DATA pot estar separat amb comes o punt i coma. Els imports amb coma decimal dins un CSV separat amb comes s'han de citar. S'admeten decimals de qualsevol escala, amb aritmètica decimal per a imports i sumes. El flux és la suma signada orientada a sortides positives, amb abonaments o ajustos de signe contrari. El mes de registre de DATA és la unitat observada. Les dates, etiquetes i límits de captura segueixen DEC-058. H1 és el mes natural següent al mes d'origen. A l'1 d'abril, el tall R1 és febrer i H1 és maig.

- Les files amb disponibilitat individual posterior queden fora de l'entrenament d'aquell origen. L'absència d'una data individual fa servir el proxy R1. Una data de captura actual permet la reconstrucció aproximada. Si declareu explícitament disponibilitat de la còpia amb `--snapshot-disponible-des-de`, aquesta bloqueja els orígens anteriors.
- Un mes amb files vàlides i sense declaració pot donar un subtotal observat per estimar, traçat a OCI-P01. Un mes buit només dona zero quan està cobert i sense incidències. Un zero net observat sense cobertura pot informar una estimació, però el real continua absent. Una fila amb data o import defectuós, un possible duplicat o una atribució mensual indeterminada bloquegen l'aptitud afectada i queden comptabilitzats. Els moviments originals es preserven.
- La cobertura dels reals és un rang independent, amb la seva referència R1 i exclusions. La cobertura d'orígens pot procedir de declaracions datades o, per a una primera passada, d'un rang complet reconstruït que només s'aplica en arribar al tall R1 de cada origen. Feu servir aquest rang quan pugueu assumir que els mesos també eren complets al tall històric. Amb el rang buit, els buits d'entrenament continuen absents. Aquesta reconstrucció no acredita la disponibilitat històrica.

## Candidats

| Candidat | Suport i ús |
|---|---|
| Mitjanes 3, 6 i 12 mesos | La finestra natural acaba a R1 i tots els mesos necessiten valor. Mostren sensibilitat als canvis d'hàbits. |
| Mitjana històrica | Usa tots els mesos amb valor des de la primera observació visible, amb 12 mesos útils com a mínim. Compara trajectòria llarga i recent. |
| Mediana de 12 mesos | Redueix la influència dels pics amb el mateix suport mensual de la mitjana de 12. |
| Mateix mes de l'any anterior | Referència estacional quan el mes homòleg és visible i té valor. Amb R1, H11 i H12 queden fora del seu suport. |
| Freqüència i magnitud | Freqüència dels mesos positius per mediana positiva en un any complet, amb dos o més mesos positius i mesos zero. Amb devolucions netes negatives queda fora del suport. Amb la mitjana positiva es reproduiria la mitjana mensual i es perdria el contrast robust. |
| Calendari de Subscripcions | Per concepte, demana tres cobraments nets positius unívocs i dos intervals iguals d'1, 2, 3, 6 o 12 mesos. Prolonga la fase amb el darrer import i suma a categoria. Si hi ha quotes recents sense resoldre o un venciment esperat ja ha passat, el candidat queda absent. Fora de Subscripcions fa servir la mitjana de 12 per mesurar l'efecte d'aquesta variant al conjunt. |
| Zero d'inactivitat | Exigeix història prèvia i 12 mesos consecutius coberts i sense moviments. Una nova fila després d'un silenci acreditat desactiva el zero i genera un senyal de possible reactivació. Es compara amb la mitjana històrica sobre el mateix suport. |
| Mitjana de 12 amb finalització acreditada | Per a Altres, retira del predictor la contribució històrica dels moviments coberts per una finalització disponible a l'origen, i només per als mesos objectiu posteriors a la fi. La resta de candidats i els reals conserven la sèrie sencera. La resta de categories aporta la mitjana de 12 al conjunt. |

El propietari confirma que les quatre subscripcions recents continuen actives. El calendari exportat es deriva del registre i la confirmació actual no entra als orígens retrospectius. Un concepte amb diversos càrrecs al mes, fase irregular o suport insuficient pot quedar pendent. La periodicitat ordinària i la referència de darrera quota segueixen les primitives de Lloguer.

Transferencies correspon principalment a retirades d'efectiu segons el propietari, que actualment en fa poc ús. El real principal conserva el flux de DATA. OCI-P04 identifica separadament moviment de diners, consum acreditat i indeterminat quan la font conté declaracions suficients. La resta de casos preserva la classificació original. No s'incorpora la declaració actual als orígens passats.

Per a Altres, OCI-P01 compta extraordinaris declarats i possibles atípics alts segons mediana i MAD. Els atípics estadístics continuen dins les sèries. Els fets de finalització, objectiu pressupostari i possible reaparició tenen vigència i disponibilitat pròpies. OCI-P04 assenyala els dos darrers quan són vigents al mes objectiu. L'objectiu opcional queda a l'evidència privada i cap d'aquests dos senyals modifica la predicció.

## Avaluació i ZIP

S'emet a l'inici de cada mes. El desenvolupament acaba amb els objectius de febrer de 2026 i la validació comprèn maig–octubre de 2026, ja observats descriptivament. El diagnòstic produeix la projecció d'abril H1–H6 i sis H1 mòbils, així com la resta de leads disponibles. Els candidats i els llindars estan fixats per a aquesta passada. En orígens successius es poden incorporar moviments que ja passen el tall R1. Els acumulats H3, H6 i H12 comencen a H1, demanen tots els mesos i queden íntegrament dins la mateixa cohort. La validació de sis mesos permet H3 i H6. H12 s'avalua al desenvolupament si hi ha suport.

El conjunt exigeix tots els punts de les categories conegudes a l'origen. Si el real conté una categoria nova, es conserva el contrast dels dos imports i es marca l'abast com a no comparable. Una etiqueta de categoria absent impedeix acreditar el conjunt. Les mètriques mostren casos, disponibilitat, cobertura, MAE, RMSE i biaix (predicció menys real). La comparació amb la mitjana de 12 mesos, o amb l'històric per al zero, usa exactament els mateixos casos. Compareu els denominadors i el resultat en més d'un origen abans d'atribuir una millora a un candidat en categories amb pics aïllats.

| Fitxer | Contingut |
|---|---|
| OCI-P01 | Cobertura, estat de la categoria, aptitud per candidat, incidències i suport per origen. |
| OCI-P02 | Mètriques mensuals i aparellades per categoria, fase i horitzó. |
| OCI-P03 | Mètriques mensuals del conjunt i acumulades per categoria i conjunt. |
| OCI-P04 | Punts i reals per origen i horitzó, estats, comparabilitat i agregats acreditats de Transferencies. |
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
& $py -B .\diagnostic_oci.py --moviments $csvOci --data-captura $captura --referencia $referencia --signe-sortida $signe --sortida (Join-Path $privat 'T26-oci.zip') @opcionsOci
```

`--excloure-mes AAAA-MM` retira un real i `--excloure-mes-r1 AAAA-MM` retira un mes de l'entrenament reconstruït. Es poden repetir. `--origen-des-de` i `--origen-fins` permeten acotar els orígens. Si hi ha un ZIP amb el mateix nom, trieu un nom lliure. La selecció definitiva de candidats es farà després de revisar l'execució real.

### Evidència privada opcional

Si existeix documentació acreditada, `--evidencia <ruta-local>` llegeix un JSON amb les claus opcionals `cobertura_origens` i `fets`. El fitxer i les etiquetes de concepte queden en local. Les cobertures amb data substitueixen el rang R1 reconstruït i requereixen `des_de`, `fins` i `disponible_des_de`. Cada fet requereix `tipus`, `categoria`, `concepte`, `des_de`, `fins` i `disponible_des_de`. Els mesos són AAAA-MM i les dates AAAA-MM-DD. Tipus admesos:

- `extraordinari` i `finalitzat` sobre el concepte i el tram històric.
- `objectiu_pressupostari` i `possible_reaparicio` amb període de vigència i concepte opcional (cel·la buida). Un objectiu pot incloure `objectiu_eur` com a cadena decimal local.
- `moviment_diners` i `consum` sobre el concepte i les dates acreditades. Aquests dos valors es poden llegir de `naturalesa` amb disponibilitat individual o captura admissible a la puntuació. L'`extraordinari` de `naturalesa` requereix disponibilitat individual a l'origen.
