# Primera previsió operativa d'Ingressos

## T31 — Calendari retributiu privat

L'emissió conjunta admet un JSON privat amb la clau `calendaris`. Cada entrada té `disponible_des_de` (AAAA-MM-DD), `vigent_des_de` (AAAA-MM), `vigent_fins` opcional (AAAA-MM inclòs) i `mesos_addicionals` (enters de l'1 al 12, sense duplicats). Es pot confirmar un calendari sense pagues addicionals amb una llista buida. Si diverses versions cobreixen un mes objectiu, compta la confirmació més recent que ja era disponible a l'origen. `--canvis-retributius` continua admetent els deltes ordinaris acreditats amb el format existent.

El calendari controla l'ocurrència dins la vigència. La quantia ve dels excessos admissibles de DATA del règim salarial vigent. Un mes confirmat pot aprofitar una sola observació recent del mateix mes i exclou les regularitzacions o els extraordinaris etiquetats. Si manca suport d'import per a un mes confirmat, el punt queda incomplet i la descomposició conserva el nivell ordinari. El calendari no reclassifica moviments històrics. El JSON també admet `puntuals`, una llista opcional amb `disponible_des_de`, `data_efectiva` i `import_net_eur` positiu en cadena decimal. Aquests pagaments s'apliquen al seu mes efectiu quan ja estan acreditats a l'origen.

La revisió T30.1 comunicada pel propietari tanca la primera versió operativa d'Ingressos. T31 conserva la tria de l'híbrid. La mostra retrospectiva d'Ingressos i les seves mesures marginals es recuperen de T30, amb la informació disponible a les emissions reconstruïdes originals. [Controls i previsió reemesa](PREVISIO_FINANCERA.md#t31--re-emissió-i-avaluació-financera)

## T30 — Selecció operativa

S'adopta `estructura_mediana_3_estacional`. En el règim salarial vigent i en desenvolupament, la revisió real de T29.3 comunicada pel propietari compara l'híbrid amb `estructura_mediana_3` sobre els mateixos casos.

| Horitzó | Casos aparellats | Reducció del MAE | Reducció de la magnitud del biaix negatiu |
|---|---:|---:|---:|
| H1 | 22 | 12,6% | 45,6% |
| H3 | 20 | 30,2% | 53,2% |
| H6 | 17 | 28,7% | 44,7% |
| H12 | 11 | 15,3% | 30,3% |

La `mitjana_12` té menys error aparellat a H6 i H12. A H12 hi ha dos casos comparables amb aquesta referència. Es tria l'híbrid perquè representa l'estructura retributiva, s'adapta al nivell recent, millora el predictor estructural original i emet als dotze horitzons quan el règim té suport. El tram temporal inspeccionat també millora respecte de l'original i conserva aquest grau d'evidència.

El ZIP T29.2 encara assigna `estructura_mediana_3` a l'emissió i INC-P04 hi detecta un punt futur amb suport estacional provisional de l'híbrid. FIN-P07 exporta l'assignació efectiva i la referència provisional si és aplicable. El zero residual es manté com a hipòtesi predictiva i els triennis queden pendents d'acreditació. [Execució i ZIP original](PREVISIO_FINANCERA.md#ordre-powershell-local)

## T29.1 i T29.2

El propietari comunica que la validació real T29.1 ha superat els controls tècnics. Hi ha 48/48 punts, 12/12 totals mensuals i 3/3 acumulats complets, claus úniques, empremta de DATA coincident amb T27 i identificació correcta del règim vigent. S'hi detecten tres mesos amb pagues inferides i dues observacions de suport per mes. En desenvolupament, la mediana estructural de tres observacions té un MAE mensual pràcticament equivalent a la mitjana de dotze, pitjors acumulats H3, H6 i H12 i biaix aparellat negatiu.

L'original omet l'excés fins que hi ha dues observacions anuals comparables. Amb sou ordinari sintètic constant, un sol any previ admissible i les mateixes pagues a l'any objectiu, aquesta omissió explica el 100% de la infraestimació del cas aparellat. Els biaixos sintètics originals a H3, H6 i H12 són −80, −170 i −245 EUR. Amb l'híbrid passen a zero. La proporció atribuïble a aquesta regla en les dades reals queda pendent de l'avaluació local.

`estructura_mediana_3_estacional` aplica primer els deltes ordinaris acreditats i dóna prioritat als components amb recurrència inferida. Si el mes objectiu queda sense cap component inferit, pot usar la ràtio d'excés admissible del mateix mes de l'any anterior del règim vigent. La ràtio s'aplica al nivell ordinari observat. Es mantenen els llindars de plausibilitat existents i el filtre d'imports puntuals etiquetats. Cada mes pren un únic excés provisional. L'evidència insuficient queda explícita, i una observació sense etiqueta pot correspondre a un pagament excepcional. Per a H11 i H12 la referència de l'any anterior encara és fora del tall R1. Els quatre candidats originals continuen disponibles amb les seves regles, i la selecció definitiva queda oberta.

INC-P01 inclou el contrast aparellat de l'híbrid amb `estructura_mediana_3` i `mitjana_12` en la mostra conjunta i per grup d'orígens amb alguna recurrència inferida i sense cap. `n_aparellats_amb_estacional_provisional` identifica els casos o finestres on l'híbrid ha aplicat l'excés provisional. El `delta_biaix_eur` respecte de la mediana estructural quantifica l'efecte d'aquesta correcció sobre la mateixa mostra. INC-P02 inclou el suport de cada component, el mes de referència provisional i l'import atribuït. INC-P04 mostra el grup de suport de cada origen i quants punts de l'híbrid recorren a la referència provisional. Maig–octubre de 2026 continua separat del desenvolupament.

## Evidència de partida

T28 i T28.1 provenen del resum del propietari. DATA conté Nomina, Altres, Transferencia i Ticketswap. Nomina representa el 99,80% dels ingressos dels darrers dotze mesos. El canvi de font salarial se situa a finals de 2023. El propietari confirma 14 pagues, amb l'equivalent pràctic de 15, i condicions contractuals estables amb variacions sobretot per increments retributius. Les dades suggereixen pagues al juny i al desembre i un possible complement a l'abril. Els mesos, la recurrència i les magnituds es tornen a inferir a cada origen. La prova real ha de verificar si el registre dóna suport a aquesta lectura.

Els triennis s'esperen a partir de 2027, amb data i import encara pendents d'acreditació. Tampoc hi ha altres modificacions retributives futures confirmades. L'emissió base funciona sobre el CSV d'origen sense configuració salarial.

## Contracte i selecció provisional

`previsio_ingressos.predir_ingressos()` rep una font preparada per `preparar_font_ingressos()` i l'origen explícit. Retorna les taules mensual i acumulada. Els imports EUR signats s'orienten a ingressos positius i mantenen el mes de registre de DATA. H1 és el mes natural següent al de l'origen. El tall R1 és el mes de l'origen menys dos. S'aplica [DEC-058](TECHNICAL_DECISIONS.md#dec-058--coherència-temporal-del-registre-fin-b06-t221) a la captura, la disponibilitat de còpia i fila, i la cobertura declarada per puntuar. Sense dates de disponibilitat acreditades, una captura posterior només permet una reconstrucció aproximada amb R1. Es poden declarar rangs diferents per a l'entrenament reconstruït i els reals de puntuació.

- **Font i nivell.** `Concepte` és el senyal per inferir la font salarial. Una columna opcional `font_salarial` permet identificar-la explícitament quan DATA ja en disposa. La substitució en dos mesos consecutius obre un règim independent. Durant una substitució pendent manca el punt. Les liquidacions identificables de la font anterior queden fora de l'ajust. Un concepte que canvia sovint o una font ambigua pot deixar el model sense suport. Tres mesos consecutius amb valors entre si dins d'un 5% i un canvi d'almenys un 8% sobre el nivell de referència permeten detectar un esglaó. Els canvis més petits poden passar a la mediana a mesura que entren observacions. La tria provisional és `estructura_mediana_3` perquè segueix el nivell recent amb menys historial que la variant de sis. Exigeix tres observacions ordinàries i suport ordinari durant els darrers quatre mesos admissibles.
- **Components.** Els excessos mensuals del 5% al 150% del nivell ordinari són candidats a recurrència. Un excés d'almenys el 60% es tracta com a paga potencial i un d'inferior com a complement potencial. Calen dues observacions del mateix mes en anys diferents, dins de tres anys i amb ràtios que es diferenciïn com a màxim per un factor 1,5. El suport més recent de la parella ha de ser dels últims 19 mesos admissibles. La ràtio mediana s'aplica al nivell ordinari observat. Les regularitzacions etiquetades, els pics i els excessos sense suport queden fora del punt estructural. Un import excepcional combinat amb l'ordinari en una sola línia pot ser difícil de separar. Les inferències de paga i complement es mostren amb la mida de la mostra i la seva naturalesa estimada.
- **Comparadors.** `mitjana_12` exigeix dotze mesos de la font vigent amb nòmina observada. `mateix_mes_any_anterior` requereix el mateix mes de la font vigent sota R1. El calendari R1 impedeix que aquest candidat tingui suport a H11 i H12. `estructura_mediana_6` demana sis observacions. La tria es pot revisar amb `--model-nomina` després de l'avaluació real. Els comparadors basats en totals observats inclouen els imports puntuals d'aquests mesos i publiquen el punt amb la seva procedència.
- **Canvis acreditats.** Un JSON privat opcional pot aportar una llista de deltes nets ordinaris mensuals, amb els camps `disponible_des_de`, `data_efectiva` (AAAA-MM-DD) i `increment_mensual_net_eur` (cadena decimal signada). Acumuleu en un delta els canvis amb la mateixa data efectiva. Cada model estructural aplica els deltes visibles des del primer mes íntegrament efectiu i alinea només les observacions prèvies al canvi. La descomposició mostra l'ajust separat. El mes en què el canvi té efecte parcial queda fora de la inferència del nivell. Les pagues i els complements s'escalen amb el nivell observat amb suport històric.
- **Residuals i abast.** Les categories residuals visibles tenen `zero_hipotesi` mentre siguin residuals sense recurrència detectada i sense incidències recents. Un mateix concepte amb ingressos en tres dels darrers sis mesos, inclosos dos dels darrers tres, activa una possible font recurrent i deixa la previsió pendent. Les categories noves sense tractament també queden pendents. DATA es conserva tal com arriba i la columna opcional `naturalesa` permet resumir evidència etiquetada d'ingrés genuí, devolució, compensació, moviment de diners, regularització o extraordinari puntual. La resta queda indeterminada a la traça de naturalesa. La mitjana residual de 12 mesos requereix cobertura i es publica com a comparador del zero.

El total mensual i els acumulats d'H1 a H3, H6 i H12 exigeixen punts per a tota la composició visible, amb Nomina com a categoria obligatòria. Si falta un punt es publica el subtotal conegut, el recompte de punts absents i l'estat parcial o absent. Un zero residual projectat és una hipòtesi. Un real igual a zero requereix un mes cobert i admissible.

## Avaluació temporal i fitxers del ZIP

Els orígens mòbils són l'1 de cada mes. El desenvolupament acaba amb els objectius de febrer de 2026. Març i abril queden fora i maig–octubre de 2026 es publica com a validació temporal inspeccionada, separada de la tria inicial. Per a cada candidat es donen MAE, RMSE, biaix (predicció menys real), cobertura i errors aparellats amb `mitjana_12`. Al conjunt els comparadors comparteixen el mateix zero residual. El règim a l'origen identifica les cohorts de Nomina i Income. Per puntuar-les s'exigeix font salarial comparable i, per a Income, abast comparable de categories. Els acumulats exigeixen tots els mesos dins la mateixa fase i mostres completes. El tram de validació només admet finestres fins a sis mesos. Les finestres veïnes comparteixen mesos i les mostres de pagues i complements són petites. L'emissió sintètica valida el contracte del motor. El rendiment real de l'híbrid i l'estabilitat de les inferències queden pendents del ZIP privat i de les emissions prospectives.

| Fitxer | Contingut |
|---|---|
| INC-P01 | Avaluació mensual i acumulada, amb denominadors, errors i comparació aparellada. |
| INC-P02 | Emissió H1–H12 per categoria i conjunt, amb procedència, model, descomposició estructural i aptitud. |
| INC-P03 | Acumulats H3, H6 i H12 amb recompte de mesos complets i punts absents. |
| INC-P04 | Cobertura i aptitud per origen, suport de règim i recurrència, i agregats de naturalesa amb evidència. |
| `manifest.json` | Paràmetres, inventari i empremtes de les fonts i el codi. |

El ZIP és privat. Inclou imports agregats i àlies per a categories addicionals. Els conceptes, les etiquetes salarials i les rutes de fitxers queden fora de l'exportació. El directori de destinació ha d'existir, estar fora del repositori i admetre enllaços durs per publicar el ZIP de manera exclusiva.

## Ordre PowerShell de T29.2

Reutilitzeu les dades, la cobertura, l'origen i la referència de T29.1. L'ordre emet els punts de l'híbrid per inspeccionar-los i avalua els cinc candidats amb el protocol anterior. El ZIP de T29.1 es pot conservar al mateix directori.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$csv = Read-Host 'Ruta del CSV original de DATA'
$privat = Read-Host 'Directori privat existent fora del repositori'
$captura = Read-Host 'Data de captura del CSV (AAAA-MM-DD)'
$referencia = Read-Host 'Data de referència per puntuar els reals (AAAA-MM-DD)'
$origen = Read-Host 'Origen de la previsió (AAAA-MM-DD)'
$signe = Read-Host 'Signe dels ingressos al CSV (1 o -1)'
$realInici = Read-Host 'Primer mes complet per puntuar (AAAA-MM)'
$realFi = Read-Host 'Darrer mes complet per puntuar (AAAA-MM)'
$r1Inici = Read-Host 'Primer mes complet reconstruïble amb R1 (AAAA-MM, o Retorn)'
$r1Fi = Read-Host 'Darrer mes complet reconstruïble amb R1 (AAAA-MM, o Retorn)'
$canvis = Read-Host 'Ruta del JSON privat de canvis acreditats (o Retorn)'
if (($r1Inici -xor $r1Fi) -or !$realInici -or !$realFi) { throw 'Calen els dos extrems de cada rang que es declari.' }
$opcions = @()
if ($r1Inici) { $opcions += @('--cobertura-r1-des-de', $r1Inici, '--cobertura-r1-fins', $r1Fi) }
if ($canvis) { $opcions += @('--canvis-retributius', $canvis) }
& $py -B .\diagnostic_ingressos.py --moviments $csv --data-captura $captura --referencia $referencia `
  --origen $origen --signe-ingres $signe --cobertura-des-de $realInici --cobertura-fins $realFi `
  --model-nomina estructura_mediana_3_estacional --sortida (Join-Path $privat 'T29.2-ingressos.zip') @opcions
```
