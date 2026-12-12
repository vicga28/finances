# Previsió, incertesa i pressupostos · FIN-B06-T30–T33

## T33 — Modelització pressupostària

### Contracte auditat

`visavis_v8.py` pren les etiquetes de les categories de les files `Oci` de DATA i llegeix la fulla `limits` amb `Categoria` i `Limit`. El mateix topall s'aplica al mes i any seleccionats. La diferència és límit menys import. El formulari accepta enters no negatius i la fallada de lectura de la fulla inicialitza zeros. Una fila individual absent provoca una clau absent a la taula. Una cel·la buida pot propagar un valor nul i donar error en convertir-la a enter al formulari. Les claus repetides es resolen amb l'última fila. El càlcul antic de `gast_cat` filtra per etiqueta i mes però també pot sumar files d'altres tipus si comparteixen etiqueta amb Oci.

A `app_next`, `parse_source` reconeix l'esquema i distingeix import buit, invàlid i zero. `load_local_limits` accepta una selecció de categories Oci, rebutja duplicats, desconegudes i imports buits, invàlids o negatius, i retorna imports en coma flotant. Els controls de sessió i la taula mostren zero per defecte. T33 reutilitza el lector de CSV fins als imports decimals, manté les etiquetes del registre i audita per separat el zero, la cel·la buida i la fila absent. Un límit d'Oci només compara files d'Oci. El Bloc 7 és responsable de la lectura de la fulla i de la integració visual.

### Motor i criteris de lectura

- `calcular_pressupost()` rep les finestres financeres FIN-P01/P02 indexades per `(finestra, horitzo)` i els punts OCI-OP01 per `(mes, categoria)`, amb les absències explícites. Accepta files `Categoria` i `Limit` injectades, imports observats i les seves aptituds, i opcionalment l'objectiu per a una única finestra mensual o acumulada.
- Els topalls vàlids corresponen a categories Oci i mantenen la precisió decimal. El marge és límit menys despesa neta de registre. Una devolució pot donar despesa negativa. Si la configuració conté etiquetes equivalents segons la clau d'Oci, la categoria queda en conflicte. Els límits invàlids, duplicats i fora d'abast es mostren a l'aptitud i queden fora de les sumes. Un topall explícit d'una categoria d'Oci s'aplica a tota la categoria segons el seu flux signat, inclosos els components recurrents, les transferències o els extraordinaris que hi constin.
- Els H3/H6/H12 parteixen d'H1. El marge acumulat requereix imports i límits de tots els mesos per a la categoria. El subtotal conjunt dels límits es presenta quan el perímetre és estable. Es publica la cobertura d'Oci, incloent-hi categories amb límit fora de l'emissió. Fixe queda fora del pressupost. La cobertura completa d'Oci no acredita un pressupost de totes les despeses.
- La projecció condicionada parteix de l'emissió financera arxivada. A cada categoria i mes amb un topall vàlid aplica el mínim entre el punt i el topall. La suma de les diferències s'aplica al punt base d'Oci i, quan estan disponibles, a les despeses totals i al balanç amb el signe corresponent. Els punts per sota del topall i els fluxos sense límit entren amb el valor previ. L'escenari requereix punts suficients per identificar els ajustos. Si canvia el perímetre al llarg d'una finestra, es pot sumar l'efecte de les hipòtesis mensuals i queda buit el subtotal de límits de perímetre comú.
- L'objectiu opcional és un import d'excedent econòmic no negatiu. Es resta del balanç base signat i, si existeix, del condicionat. L'ajust global necessari és la part positiva de l'objectiu menys el balanç base. Queda sense import quan el balanç base és indeterminat. El balanç i l'objectiu es refereixen al flux econòmic de la finestra, sense saldo bancari inicial, estalvi efectiu ni assignació automàtica de retallades.
- L'exportació ordinària de `limits` és el pressupost actual sense vigència acreditada. El contrast retrospectiu és descriptiu amb aquest pressupost. El motor també accepta `VersioPressupost` amb inici i final opcional de vigència mensual i dia de disponibilitat. Cada versió correspon a una còpia completa de la configuració. Es tria la versió aplicable coneguda a l'origen de l'emissió o el primer dia del mes observat. La fi de vigència és inclusiva i l'expiració de l'última versió visible no reactiva una versió anterior. Les dates són necessàries només per al mode de versions.
- El contrast local usa el DATA original i el tall de reals d'Oci de T27. Reutilitza el signe, la referència, la cobertura declarada i les exclusions. Els zeros per absència de moviments requereixen cobertura. L'observat amb cobertura desconeguda pot aparèixer com a subtotal, amb el real complet i el marge buits. Es conserva la multiplicitat de moviments, amb les exclusions de duplicats acreditades per l'evidència arxivada quan n'hi ha.
- FIN-P15 conserva l'origen, la finestra, el punt, el protocol i el nivell estudiat. PRE-P04 mostra el rang d'Oci al costat del subtotal de límits quan el perímetre cobreix tot l'Oci de l'emissió. També pot mostrar la incertesa del balanç base. Els rangs mantenen la qualificació i el suport de T32. Tenen abast agregat i només es vinculen al punt base. La projecció condicionada i l'objectiu queden sense probabilitats d'assoliment o incompliment.

### Diagnòstic privat

El ZIP té cinc taules i un manifest. Es verifiquen les vuit empremtes de T31.2 dins de T32, l'empremta del T27 referenciat, el DATA original i la concordança d'abast i punts mensuals d'Oci. FIN-P01/P02 ja incorporen les partides de Fixe i Ingressos. Els ZIP originals conserven els seus bytes i el diagnòstic registra les empremtes sense duplicar les emissions dins de T33.

| Identificador | Contingut |
|---|---|
| PRE-P01 | Aptitud de la configuració, abast, límits i incidències |
| PRE-P02 | Comparació mensual H1–H12 per categoria |
| PRE-P03 | Acumulats H3, H6 i H12 per categoria |
| PRE-P04 | Cobertura conjunta, projecció condicionada, objectiu opcional i incertesa del punt base |
| PRE-P05 | Observat mensual, real complet quan és disponible i contrast amb els límits |
| Manifest | Empremtes, convencions, referència dels reals i limitacions |

### Ordre PowerShell de T33

Executeu aquest bloc des de l'arrel del repositori. Adapteu la carpeta i els noms privats. El directori ha d'existir, estar fora del repositori, admetre enllaços durs i tenir almenys 15 GiB lliures. El ZIP de sortida requereix un nom lliure. Si el manifest de T27 acredita evidència d'Oci, assigneu la ruta del fitxer original a `$evidencia`. Per a imports amb convenció decimal ambigua es pot afegir `--decimal-limits ','` o `--decimal-limits '.'`. L'objectiu és opcional i es declara amb `--objectiu-eur`, `--objectiu-finestra` i `--objectiu-horitzo`. L'import usa punt decimal.

```powershell
$privat = 'D:\Privat\Previsio'
$evidencia = $null
$opcions = @()
if ($evidencia) { $opcions += @('--evidencia', $evidencia) }
& 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -B .\diagnostic_pressupostos.py `
    --t32 (Join-Path $privat 'T32-incertesa-financera.zip') --t27 (Join-Path $privat 'T27-oci.zip') `
    --moviments (Join-Path $privat 'DATA-original.csv') --limits (Join-Path $privat 'limits.csv') `
    --sortida (Join-Path $privat 'T33-pressupostos.zip') @opcions
```

## T32 — Incertesa financera conjunta

La revisió externa comunicada pel propietari tanca la primera versió de caracterització de la incertesa. La representativitat dels protocols reconstruïts, el solapament temporal, l'escassetat de finestres llargues i la validació inspeccionada continuen limitant l'evidència. L'avaluació prospectiva d'emissions arxivades és necessària per ampliar-la. [Recomptes i procedència](BLOCK_06_STATUS.md#fin-b06-t32--incertesa-financera-conjunta)

T32 llegeix FIN-P05, FIN-P06 i FIN-P08 del ZIP original de T31.2. Contrasta les claus R1, la referència de puntuació, la partició i els denominadors. Copia FIN-P01–08 byte a byte i verifica l'empremta del DATA original. El DATA serveix per preparar una sola vegada els moviments de Lloguer. El diagnòstic reutilitza els punts de Serveis, la referència estricta de Lloguer i les mesures marginals de T31.2.

La referència alternativa de Lloguer calcula una mitjana signada dels dotze mesos consecutius que acaben al tall R1 nominal de cada origen. Exigeix cobertura declarada per als dotze mesos i respecta les exclusions, la captura i la disponibilitat de cada fila a l'origen. Agrupa rebuts i ajustos concurrents, manté les files admissibles amb la seva multiplicitat i només admet zeros en mesos complets. Una incidència de qualitat o de possible duplicació deixa el mes indeterminat sota les regles de T31.2. La puntuació pren els reals admissibles de FIN-P08, amb el mateix abast i referència. L'avaluació i l'emissió contractual de Lloguer continuen amb DEC-057.

Els errors signats són predicció menys real. El balanç parcial és Ingressos menys Oci i Serveis sobre la intersecció de les tres partides. La traça diferencia aquesta intersecció de l'abast que permet sumar-les. El balanç amb Lloguer alternatiu exigeix les quatre partides i la partició compatible a cada mes. Els acumulats comencen a H1 i es mantenen dins d'una fase. La dependència es descriu amb covariància mostral i Pearson sobre panells completament aparellats i almenys vuit finestres disjuntes. La variància nul·la deixa Pearson absent. Els quantils descriptius s'interpolen linealment sobre tots els errors de cada mostra, amb els recomptes de solapament útils per interpretar-los.

La política de Serveis orienta l'estudi del 80% i el 95%. Per a cada horitzó exacte i qualificació, el rang d'extrems requereix respectivament 8 o 40 finestres disjuntes, sempre amb orígens únics. Les finestres de calibratge són de desenvolupament, d'origen anterior a la sol·licitud i tancades al seu tall nominal R1. Les dades arxivades donen suport a rangs orientatius, segons la mostra. La data d'admissibilitat efectiva dels reals queda sense acreditar. Els llindars empírics de 20 i 80 finestres de Serveis es documenten al manifest i l'emissió T32 deixa el nivell nominal buit. EXP-36 conserva el protocol propi de DEC-051/052.

FIN-P14 contrasta cada cas de validació inspeccionada amb el calibratge de desenvolupament disponible al seu origen sota R1 nominal. Publica el nombre d'errors disponibles, els rangs avaluables i els encerts, també sobre finestres disjuntes. A FIN-P15 l'extrem inferior és el punt menys l'error màxim i el superior és el punt menys l'error mínim del suport. Quan es traslladen errors del Lloguer agregat o del calendari salarial inferit als punts contractuals o retributius, els límits descriuen sensibilitat a aquesta aproximació. Fixe, despeses i balanç usen els errors conjunts calculats directament en els casos compatibles. Les absències es propaguen als intervals i rangs, i els punts es preserven amb la representació original. T32 no aplica cap correcció del biaix ni estima probabilitats de dèficit.

| Identificador | Contingut |
|---|---|
| FIN-P09 | Referència mensual alternativa de Lloguer, suport R1, punt i real arxivat |
| FIN-P10 | Errors conjunts parcials i alternatius, intersecció i partició |
| FIN-P11 | Distribucions signades, quantils, MAE, RMSE, biaix i suport temporal |
| FIN-P12 | Dependència per parella sobre la intersecció dels tres o quatre components |
| FIN-P13 | Calibratge de desenvolupament a l'origen d'emissió, amb les claus de suport i els ajustos |
| FIN-P14 | Cobertura observada al contrast temporal inspeccionat, amb denominadors |
| FIN-P15 | Punts literals i disponibilitat d'incertesa per partida, horitzó i nivell estudiat |

### Ordre PowerShell de T32

Executeu-la des de l'arrel del repositori. Adapteu la ruta privada i el nom de DATA al mateix CSV original que T31.2. El directori de sortida ha d'existir, estar fora del repositori i admetre enllaços durs. L'ordre publica un únic ZIP amb les empremtes, la configuració, les limitacions i els temps de les fases fins a la publicació. La consola informa també del temps de publicació.

```powershell
& 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -B .\diagnostic_incertesa_financera.py `
    --t312 'D:\Privat\Previsio\T31.2-avaluacio-financera.zip' `
    --moviments 'D:\Privat\Previsio\DATA-original.csv' `
    --sortida 'D:\Privat\Previsio\T32-incertesa-financera.zip'
```

## T31.2 — Cobertura retrospectiva de Fixe

La revisió externa de T31.1 comunicada pel propietari tanca la previsió puntual. T31.2 llegeix el ZIP T31 i el mateix CSV de DATA, verificat per empremta. Si T31 va usar un JSON de disponibilitat de Fixe, cal facilitar el mateix fitxer per conservar-ne l'evidència datada. Les taules operatives FIN-P01–04 i FIN-P07 es copien byte a byte. FIN-P05, FIN-P06 i FIN-P08 es recalculen sobre les claus originals.

`--cobertura-fixe-comuna` confirma per a Fixe els dos rangs coincidents declarats per a Ingressos i Oci, juntament amb la unió de les exclusions respectives. També es poden indicar `--cobertura-fixe-reals INICI FI` i `--cobertura-fixe-r1 INICI FI` en format AAAA-MM. `--excloure-fixe-real` i `--excloure-fixe-r1` permeten retirar mesos de cada rang. `--cobertura-fixada-el` registra la data efectiva de la declaració. La reconstrucció queda qualificada com a proxy R1. Els reals mantenen la data de puntuació original i el tall de captura. Cada entrenament manté el seu propi tall d'origen i els filtres de disponibilitat de les files. Les exclusions de l'arxiu de Fixe continuen aplicant-se.

FIN-P08 identifica els bloquejos de Lloguer per àlies de concepte, amb la causa, el nombre de rebuts candidats i el darrer mes observat quan es coneix. La inferència conserva els llindars de T31. El diagnòstic prepara el registre de Lloguer una vegada i aplica els filtres temporals per origen. Reutilitza els punts de Serveis de T31 quan el tram prioritari d'entrenament és el mateix i resol les absències que es poden demostrar sense tornar a executar el motor. Si l'entrenament canvia i encara pot produir punts, els reconstrueix per conservar també la cobertura predictiva fora de la mostra puntuable. La consola indica fases, orígens, temps i una estimació orientativa. El manifest recull els temps fins a l'exportació i la consola informa també del temps de publicació.

## T31 — Re-emissió i avaluació financera

T31 exigeix l'emissió original de T30, les mateixes fonts verificades i un calendari retributiu privat. FIN-P01, FIN-P02 i FIN-P07 publiquen la nova emissió. FIN-P04 comprova que es mantinguin el nivell ordinari, Fixe, Oci i la suma dels punts. També indica els mesos amb addicional confirmat o exclòs i distingeix discrepàncies antigues atribuïbles a la precisió Decimal de l'acumulació interna. Es conserva el ZIP de T30 com a emissió original.

FIN-P05 recupera els punts mensuals originals d'Ingressos i Oci de T30, a la mateixa referència de puntuació. FIN-P06 conserva les seves mesures marginals originals i aplica a totes les partides mesures sobre els casos comuns de balanç. Els errors són predicció menys real. Lloguer i Serveis sumen Fixe, Oci i Fixe sumen despeses, i el balanç resta les despeses dels ingressos. Cada mètrica de balanç surt dels errors signats dels casos amb la mateixa clau. Els mesos diferents compten la unió de mesos coberts. El recompte disjunt selecciona finestres pel seu final més primerenc i exigeix que una comenci després del final de l'anterior. Les etiquetes identifiquen la fase, el caràcter individual o aparellat i el grau d'acreditació. La validació temporal continua inspeccionada i la calibració conjunta queda pendent.

### Reconstrucció de Fixe

- **Serveis.** DEC-054 inclou sortides brutes en EUR segons el tipus de moviment. Els ingressos associats ja es compten a Ingressos. Si una sortida de Serveis també pertany a una altra partida, o falla la partició de Fixe, el cas queda fora de la composició. EXP-36 de T09.1 comparteix els baselines i aporta residuals amb data d'admissibilitat R1 teòrica. Aquesta data no acredita la visibilitat de la còpia ni la població de les files. EF-01 de T11.2 usa orígens i objectius compatibles en part, amb una previsió fixa i una d'actualitzada limitada a H1, declaracions de cobertura pròpies, una referència separada i residual amb signe real menys predicció. El manifest d'EF-01 no vincula el CSV dels reals amb una empremta de contingut. T31 torna a executar els punts amb el motor operatiu, l'origen, l'objectiu i el tall de cada clau de T30. Puntua sortides del mateix DATA només amb completesa de Serveis disponible a la referència, cobertura i qualitat suficients. Una declaració històrica absent es tradueix en reals absents. Els casos del registre reconstruït es marquen `proxy_R1` quan l'origen no n'acredita la disponibilitat.
- **Lloguer.** LL-12 i LL-15 de T21.1 documenten IBI i assegurança amb periodicitat actual retrospectiva. No es combinen amb la mostra T31. La referència proxy exclou la configuració contractual actual. Detecta cada concepte a partir de moviments admissibles R1 i infereix una cadència quan els tres darrers rebuts tenen el mateix espaiat, la cobertura declara el tram i el rebut següent encara no s'hauria d'haver registrat al tall. Estima la quota mensual amb els darrers imports i el canvi queda reflectit quan dos rebuts nous coincideixen. Per a cadències espaiades usa l'últim rebut. Tret d'inactivitat observable durant tretze mesos coberts, un concepte amb suport insuficient deixa el total absent. Els reals signats exigeixen cobertura de Lloguer i qualitat del registre.
- **Balanç.** FIN-P08 mostra la procedència, la cobertura, el tall de Serveis, l'aptitud i el suport de la reconstrucció. Un cas amb Lloguer reconstruït és proxy encara que altres components siguin acreditats. Les emissions operatives contractuals, els casos acreditats i els escenaris amb condicions actuals continuen en els protocols respectius. Els recomptes reals de T31 depenen de la intersecció de les fonts privades.

### Ordre PowerShell de T31

Amb els paràmetres de T30, afegiu `--t30` amb el ZIP original i `--calendari-retributiu` amb un JSON privat. Canvieu `--sortida` a `T31-avaluacio-financera.zip` en un directori privat existent fora del repositori. Faciliteu els mateixos auxiliars usats a T30 i les còpies de DATA necessàries per acreditar el contrast de fonts. [Paràmetres de T30](#ordre-powershell-local) · [Esquema de la configuració privada](INGRESSOS_OPERATIUS.md#t31--calendari-retributiu-privat)

## Contracte de l'emissió

`previsio_financera.predir_finances()` rep una còpia del registre original de DATA, les obligacions i les fonts opcionals ja admeses per cada motor. Reutilitza Fixe, Oci i Ingressos amb origen explícit, R1, EUR i H1–H12. H1 és el mes natural següent al de l'origen. Cada motor conserva el seu tall efectiu, aptitud i regles. La nòmina usa `estructura_mediana_3_estacional`. [Evidència i limitacions](INGRESSOS_OPERATIUS.md#t30--selecció-operativa)

`compondre_finances()` també accepta tres emissions independents amb la còpia del registre que les acredita. Verifica origen, moneda, convenció de signes, captura, disponibilitat, calendari i R1. Les cobertures declarades es validen en els contractes dels motors i poden respondre a regles diferents. El compositor conserva els totals i subtotals de cada motor. Les etiquetes visibles sense motor invaliden el total afectat. Un tipus desconegut deixa el balanç sense completar.

El contrast de fonts distingeix identitat SHA-256, equivalència semàntica i font diferent o sense verificar. Una equivalència exigeix els mateixos moviments amb les mateixes dates, imports decimals, etiquetes, conceptes, metadades individuals i multiplicitat. Admet dialectes de CSV i ordre de files diferents. La presència de disponibilitat per fila i la gramàtica d'import de Serveis també compten. Les altres columnes es comparen com a text. Els recomptes del contrast indiquen quantes files només són presents en una còpia i quins camps tenen distribucions diferents. Un canvi en la combinació de camps també pot produir files discrepants amb les mateixes distribucions marginals. L'evidència d'Oci que cita números de fila continua vinculada als bytes acreditats.

L'emissió nova es calcula sobre una única còpia original. Si falta la còpia divergent de T24.3, el ZIP indica que el seu contrast de font queda sense verificar. Quan es facilita la còpia, se'n verifica primer l'empremta arxivada. Una discrepància de font o una captura antiga sense acreditar deixa el contrast d'arxius en estat descriptiu. El rang, les correccions i la completesa del registre de T24.3 requereixen verificar la font abans d'aplicar-los a la còpia compartida. Les dades font continuen intactes.

## Lectura dels indicadors

Ingressos positius i sortides positives mantenen els ajustos de signe contrari. El total de Fixe suma Lloguer i Serveis. Les despeses sumen Fixe i Oci una vegada. El balanç és ingressos menys despeses. Cada finestra acumulada comença a H1. Una absència deixa el total i els indicadors derivats buits, amb el subtotal conegut disponible. La suma i les diferències dels punts emesos usen decimals. Es conserva la precisió entregada pels motors i la divisió de la taxa usa el context decimal de la composició.

La capacitat d'estalvi estimada és el màxim entre zero i el balanç complet del període. La taxa és aquesta capacitat dividida pels ingressos quan són positius. És una proporció de 0 a 1 en els casos ordinaris i pot superar 1 amb despeses netes negatives. El balanç acumulat expressa la variació neta prevista des d'H1. Queden fora dels indicadors el saldo bancari inicial i l'estalvi efectivament constituït.

`Estalvi` representa transferències pròpies i només apareix a l'inventari amb aquesta semàntica. Es preserven devolucions, compensacions, consum acreditat, moviment de diners i transferències indeterminades a la traça quan hi ha evidència. Els imports projectats de cada motor representen flux net de registre, inclòs el flux de Transferencies d'Oci. La classificació històrica disponible es manté separada de les projeccions agregades. Els indicadors històrics de compatibilitat de les aplicacions tenen el seu propi contracte.

## Avaluació temporal

El diagnòstic recupera el detall d'Ingressos i Oci amb els mateixos càlculs i filtres R1 de les avaluacions originals. T27 exportava mesures agregades i T29.2 exportava mesures i aptitud per origen. Cap d'aquests agregats permet recuperar directament les parelles mensuals operatives. El detall reconstruït s'uneix per dia d'origen i mes objectiu, amb data comuna de referència del real. Cada component conserva disponibilitat, abast comparable i error. Una captura posterior o una declaració retrospectiva de completesa marca el cas com a `proxy_R1`. Els recomptes i les mesures de les reconstruccions i dels casos acreditats es mostren separats.

T21.1 explora condicions i escenaris de Lloguer amb suport històric insuficient per acreditar les obligacions disponibles a cada origen. La reserva T11.3 de Serveis usa un calendari, una finestra i un protocol de reals propis. T24.3 és un contrast prospectiu de composició. Resultat de compatibilitat retrospectiva de Fixe i balanç en aquesta via: **zero casos conjunts acreditats**. El ZIP informa dels casos reals disponibles per a Ingressos i Oci quan s'executa amb les fonts locals. El mòdul d'avaluació pot incorporar punts futurs de Fixe amb orígens i reals verificats. Un error de balanç exigeix els tres errors del mateix cas i la mateixa finestra, amb signe predicció menys real. Els MAE i RMSE es calculen sobre aquesta sèrie.

El desenvolupament acaba amb objectius de febrer de 2026. La validació temporal inspeccionada abasta maig–octubre de 2026. Les finestres que travessen fases queden fora. Les finestres consecutives se solapen. L'acreditació d'intervals conjunts nominals queda oberta. [Caracterització T32](#t32--incertesa-financera-conjunta)

## Fitxers del ZIP privat

| Identificador | Contingut |
|---|---|
| FIN-P01 | Punts i subtotals H1–H12, balanç acumulat i capacitat d'estalvi estimada |
| FIN-P02 | Acumulats H3, H6 i H12 |
| FIN-P03 | Fonts, aptitud, cobertura, inventari i traça agregada de naturalesa |
| FIN-P04 | Contrast exacte amb els totals i subtotals arxivats i discrepàncies entre la suma dels punts mensuals i l'acumulació interna de cada motor |
| FIN-P05 | Detall retrospectiu mensual i acumulat, amb absències i comparabilitat |
| FIN-P06 | Cobertura i mesures per sèrie, fase, horitzó i grau d'acreditació |
| FIN-P07 | Nova emissió d'Ingressos per categoria i components de nòmina. Els totals són a FIN-P01 i FIN-P02 |
| Manifest | Empremtes de fonts, ZIPs i codi, metadades i limitacions d'avaluació |

## Ordre PowerShell local

Executeu aquest bloc des de l'arrel del repositori. Adapteu els noms i la carpeta privada als vostres fitxers. El directori de sortida ha d'existir, estar fora del repositori i admetre enllaços durs. La comanda recupera dels manifests l'origen, les captures, els signes, els rangs, les exclusions i la referència de puntuació. El CSV compartit és l'original acreditat per T29.2. Si el CSV original de T24.3 és disponible, faciliteu-lo per acreditar o descartar l'equivalència. Afegiu només els auxiliars utilitzats en els arxius de referència. Escriviu en un nom de sortida lliure.

```powershell
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$privat = 'D:\Privat\Previsio'
$opcions = @()
$auxiliars = [ordered]@{
    'moviments-t24' = 'DATA-T24.3.csv'
    'disponibilitat' = 'disponibilitat.json'
    'calibratge-t09' = 'T09.1.zip'
    'factures' = 'factures.csv'
    'evidencia' = 'evidencia-oci.json'
    'canvis-retributius' = 'canvis-retributius.json'
}
foreach ($nom in $auxiliars.Keys) {
    $font = Join-Path $privat $auxiliars[$nom]
    if (Test-Path -LiteralPath $font -PathType Leaf) { $opcions += @("--$nom", $font) }
}
& $py -B .\diagnostic_previsio_financera.py `
    --t24 (Join-Path $privat 'T24.3-fixe.zip') --t27 (Join-Path $privat 'T27-oci.zip') `
    --t29 (Join-Path $privat 'T29.2-ingressos.zip') --moviments (Join-Path $privat 'DATA-T27-T29.2.csv') `
    --obligacions (Join-Path $privat 'obligacions.csv') --sortida (Join-Path $privat 'T30-finances.zip') @opcions
```
