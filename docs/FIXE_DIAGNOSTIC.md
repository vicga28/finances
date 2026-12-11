# FIN-B06-T23 — Diagnòstic de la resta de Fixe

`diagnostic_fixe.py` llegeix un CSV local del registre original i genera un únic ZIP amb les sèries de Fixe que queden fora de Lloguer i Serveis. El diagnòstic descriu ocurrència, imports, incidències i suport per orientar la fase de selecció de models. Les categories, conceptes i incidències que apareixerien amb DATA real queden pendents de l'execució privada.

## Inventari de desenvolupament

| Desenvolupament existent | Reutilització i límits |
|---|---|
| [dataframe.py](../dataframe.py) i [forecast.py](../forecast.py) | Descobreixen categories de Fixe a partir de les files. `forecast.py` agrupa concepte i categoria amb recompte, suma i mitjana i pivota la sèrie mensual per categoria. `bf` i `af` són agregats mensuals i anuals de presentació amb mesos farcits. El diagnòstic parteix del CSV original i calcula la cobertura abans d'assignar zeros. |
| [visavis_v8.py](../visavis_v8.py) | El catàleg de categories és dinàmic. La configuració de `limits` conté límits d'Oci. És una font de pressupostos i queda fora de la caracterització de Fixe. |
| [normalitzacio_moviments.py](../normalitzacio_moviments.py), [configuracio_obligacions.py](../configuracio_obligacions.py) i [conciliacio_lloguer.py](../conciliacio_lloguer.py) | Parseig de data de registre, CSV, imports exactes a cèntims i claus normalitzades. T23 adopta la convenció signada de Lloguer, que conserva abonaments i ajustos. El senyal de duplicat del diagnòstic és una coincidència de concepte, data i import en el registre original. |
| [configuracio_obligacions.py](../configuracio_obligacions.py) i [previsio_lloguer.py](../previsio_lloguer.py) | La plantilla `obligacions` aporta disponibilitat, versions, vigència, calendari, venciments i excepcions contractuals. El motor de Lloguer coneix hipoteca, reformes, Comunitat, IBI i assegurança, amb detalls de càrrec, imports mensuals per obligació i concepte, total i acumulats H3/H6/H12, conciliació signada, absències, parcials i zeros estructurals. Les sortides operatives es documenten a [LL-01–16](LLOGUER_DISSENY_PREDICTIU.md). |
| [historic_pagaments.py](../historic_pagaments.py), [prediccio_pagaments.py](../prediccio_pagaments.py) i [previsio_serveis.py](../previsio_serveis.py) | Serveis reconeix Aigua, Electricitat, Gas i WiFi. Separen ocurrència, calendari i magnitud, amb freqüència empírica i baselines mensuals o bimestrals. El contracte OP-01–07 inclou punt, suport, conjunt, acumulats, intervals, cobertura, fonts i correccions. La cobertura per defecte de DEC-012 i els baselines congelats corresponen a Serveis. [Contracte de Serveis](SERVEIS_OPERATIUS.md#sortides-i-contracte-amb-app_next) |
| [backtesting_pagaments.py](../backtesting_pagaments.py), [avaluacio_lloguer.py](../avaluacio_lloguer.py), [incertesa_pagaments.py](../incertesa_pagaments.py) i [incertesa_predictiva.py](../incertesa_predictiva.py) | Orígens mòbils, horitzó, comparació aparellada, error d'ocurrència i d'import i incertesa empírica per cohorts. L'avaluació i el calibratge de la resta de Fixe necessitaran mostres i protocols propis. |
| [exportacio_diagnostics.py](../exportacio_diagnostics.py) i [diagnostic_descriptiu.py](../diagnostic_descriptiu.py) | Publicació atòmica del ZIP. Les primitives noves reben parells data/import i sèries mensuals amb cobertura. Es poden reaprofitar quan s'adaptin els signes i l'aptitud d'Oci i ingressos. |

El codi identifica les dues categories amb motor propi. L'inventari complet de la resta de Fixe es deriva dinàmicament del CSV. Les transferències d'Estalvi apareixen només com a tipus històric separat al recompte de la font.

## Contracte d'entrada i d'abast

- CSV UTF-8 amb o sense BOM, separat amb comes, capçalera única i columnes `Any,Mes,Dia,Tipus,Categoria,Concepte,Import`. Els imports admeten punt o coma decimal dins la cel·la i precisió de cèntims. El filtre i les claus emparellen etiquetes amb Unicode normalitzat, espais compactats i sense distinció de majúscules. Una etiqueta absent es conserva com a categoria o concepte desconegut.
- Data de referència explícita i captura del CSV opcional. **Història** usa totes les observacions admissibles fins al dia de referència, inclosos imports parcials del mes en curs. **R1** acaba el mes de referència menys dos. Una data de captura acota la font i la seva cobertura possible. `disponible_des_de` o `data_disponibilitat`, si consta per fila, filtra la visibilitat a la referència. Sense data individual s'apliquen el registre i el tall de la vista. Una data incompatible amb la captura atura el diagnòstic. Un registre amb dia invàlid es pot atribuir al mes a efectes d'incidències si `Any` i `Mes` són vàlids.
- `--signe-sortida 1` interpreta sortides positives, i `-1` interpreta sortides negatives. Els càrrecs i abonaments es mostren com a magnituds positives en columnes separades. El net és sortides menys abonaments. Un import de signe contrari és un possible abonament o ajust. Si hi ha columna `naturalesa`, també es compten les declaracions explícites `ajust`, `devolucio` i `extraordinari`.
- Es poden acreditar mesos complets amb la parella `--cobertura-des-de` i `--cobertura-fins`, i retirar mesos amb `--excloure-mes` repetit. La cobertura és desconeguda per defecte, incloses les finestres R1 sense declaració. Un mes tancat complet sense files té net zero. Un mes sense cobertura acreditada, obert, parcial a la captura o exclòs manté el total absent. Imports absents, dates invàlides, files tardanes i possibles duplicats queden traçats i poden deixar el total acreditat absent, amb el subtotal dels imports vàlids quan n'hi ha. Si falta el mes d'una fila, s'assenyala la incertesa d'atribució en el grup afectat.
- Els zeros estructurals s'accepten amb `--zeros-estructurals` en un JSON privat amb una llista d'objectes que continguin `categoria`, `concepte` i `mes`. Cada zero declara absència acreditada per a aquell concepte i mes tancat. Una fila al mateix concepte i mes és una contradicció. Una cel·la buida o un import zero observat tenen estats propis.
- Les finestres `12m`, `24m` i `36m` es mostren quan el calendari de la vista té la llargada necessària. El començament és el primer mes de la font, la declaració de cobertura o l'evidència estructural, el que sigui anterior. La finestra indica si tots els mesos tenen total acreditat. Els totals anuals exigeixen dotze mesos acreditats. Les files sense mes atribuïble es compten a banda. Els pesos fan servir les sortides brutes observades de la resta de Fixe a la mateixa vista i finestra.

## Taules del ZIP

La clau de sèrie combina vista, gra, identificador de categoria i identificador de concepte. Per al gra categoria, l'identificador de concepte queda buit. La clau de perfil afegeix la finestra i en registra els dos extrems i la completesa.

| ID i fitxer | Gra | Contingut |
|---|---|---|
| `FX-01_categories.csv` | Categoria × vista × finestra | Etiqueta de categoria, mesos d'observació, recomptes, imports observats i pes econòmic dins l'abast. |
| `FX-02_conceptes.csv` | Concepte i categoria × vista × finestra | Àlies, mesos d'observació, recomptes, imports i pesos dins la categoria i l'abast. |
| `FX-03_mensual.csv` | Sèrie × mes | Moviments observats, imports observats per signe, cobertura, absències, subtotal i total acreditat. |
| `FX-04_anual.csv` | Sèrie × any natural | Imports observats per signe, subtotal de mesos acreditats i total de dotze mesos quan està disponible. |
| `FX-05_frequencia_calendari.csv` | Perfil de categoria o concepte | Mesos actius, taxes amb denominadors explícits, intervals entre dates i mesos, cadència possible i concentració estacional de l'activitat. Els intervals en dies es publiquen resumits. |
| `FX-06_imports_estabilitat.csv` | Perfil de categoria o concepte | Mitjana, mediana, desviació poblacional, CV, MAD, mínim i màxim dels pagaments positius. Darrer import signat i darrer pagament, absents quan hi ha empat en la darrera data. Concentració econòmica i pendent descriptiu sobre tres o més totals mensuals acreditats. |
| `FX-07_canvis_regim.csv` | Perfil × senyal × mes del senyal | Possible alta, silenci, canvis de nivell, freqüència, cadència o fase. Valors de les cohorts, suport i unitat de comparació. |
| `FX-08_incidencies.csv` | Sèrie × mes opcional × causa | Recompte de files amb cada motiu, inclosos extraordinaris declarats i candidats per import, signes i duplicats potencials. Una fila pot tenir diversos motius. |
| `FX-09_classificacio.csv` | Perfil de concepte | Classe preliminar, motiu, font disponible o candidata, cobertura, periodicitat, dispersió i senyals de règim. |
| `FX-10_cobertura_aptitud.csv` | Perfil × unitat de recompte × causa | Mesos per estat, totals disponibles i absents, files no disponibles i files sense atribució de mes. Alguns recomptes descriuen eixos solapats. |
| manifest.json | Execució | Empremtes SHA-256 de fonts i codi, referència, captura, tall nominal, cobertura, finestres, paràmetres, recomptes, versions i inventari de les deu taules, incloses les buides. |

## Lectura de la classificació

La mostra de pagaments és el conjunt d'imports positius vàlids observats a la vista i finestra. Els duplicats i els extraordinaris es retenen a la comptabilitat observada amb marca. Les incidències poden limitar la lectura de la classe. L'existència de transaccions o una diferència d'import és un indici descriptiu. En particular, una disminució del recompte o una cua de mesos buits pot suggerir una baixa o un canvi de registre.

| Classe | Evidència i font |
|---|---|
| Quota contractual | Coincidència de categoria i concepte amb almenys una quota visible i aplicable de l'export local opcional d'`obligacions`. En són útils les vigències, els venciments i les excepcions acreditades. La coincidència per etiquetes és una vinculació preliminar al concepte. |
| Quota recurrent estable | Cadència repetida i CV de fins al 5% amb prou pagaments. Consulteu DATA i, quan hi hagi condicions contractuals ja documentades a la fulla, aprofiteu-les. |
| Despesa periòdica variable | Intervals de pagament repetits amb import variable. DATA permet estudiar el calendari i la magnitud separadament. |
| Despesa estacional | Mesos de l'any concentrats i repetits en dos anys o més dins d'una finestra d'almenys 24 mesos. |
| Despesa freqüent irregular | Almenys quatre mesos actius i presència en un quart o més del tram observat, sense cadència dominant. |
| Despesa puntual o extraordinària | Un o dos mesos amb pagament amb almenys dotze mesos amb total. FX-08 marca els atípics alts per comparació amb la mediana i la MAD. |
| Possible inactivitat o canvi de règim | Silenci consecutiu amb cobertura, canvi persistent de nivell, freqüència en finestres cobertes o canvi de fase/cadència recolzat per intervals observats. Cal valorar la traça abans d'atribuir una finalització. |
| Informació insuficient | Mostra limitada o ambigüitat que compromet la interpretació. El ZIP registra el suport efectiu. |

La cadència exigeix almenys dos intervals coincidents i una concentració modal mínima del 75%. Les regularitats poden ser aparents quan hi ha cobertura desconeguda. FX-05 compta quants intervals tenen tots els mesos intermedis amb total. Un canvi de nivell compara tres mesos amb pagament a cada banda i exigeix medianes separades almenys un 25% i rangs disjunts. Un canvi de freqüència compara finestres de sis mesos amb totals i exigeix una diferència de 0,4 de proporció activa. Es descarten canvis idèntics que es repeteixen a un any de distància quan hi ha estacionalitat. Els llindars són descriptius i queden al manifest. El pes econòmic, l'aptitud i els senyals s'han de llegir conjuntament. La classificació de T23 orienta les proves de candidats.

## Execució local amb PowerShell

Executeu des del repositori amb un CSV original ja disponible localment. La carpeta de destí ha d'existir i ser privada. Les dates són ISO. Introduïu els dos mesos de cobertura quan es puguin declarar complets.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$csvFixe = Read-Host 'Ruta del CSV original local de DATA'
$privat = Read-Host 'Directori privat existent fora del repositori'
$referencia = Read-Host 'Data de referència (YYYY-MM-DD)'
$captura = Read-Host 'Data de captura (YYYY-MM-DD, buit si no consta)'
$primer = Read-Host 'Primer mes complet (YYYY-MM, buit si no consta)'
$darrer = Read-Host 'Darrer mes complet (YYYY-MM, buit si no consta)'
$signe = Read-Host 'Signe de les sortides (1 o -1)'
$opcionsFixe = @()
if ($captura) { $opcionsFixe += @('--data-captura', $captura) }
if ($primer -or $darrer) { $opcionsFixe += @('--cobertura-des-de', $primer, '--cobertura-fins', $darrer) }
& $py -B .\diagnostic_fixe.py --moviments $csvFixe --referencia $referencia --signe-sortida $signe `
    --sortida (Join-Path $privat 'T23-diagnostic-fixe.zip') @opcionsFixe
```

Podeu reutilitzar la fulla contractual existent amb `--obligacions $csvObligacions --data-captura-obligacions $capturaObligacions` si ja hi consten termes rellevants. DATA és suficient per començar l'inventari i caracteritzar la recurrència. Conserveu informació addicional a `obligacions` quan una vigència, un venciment o una modificació contractual acreditada canviïn la previsió i encara no constin en una font autoritativa.

Els conceptes fan servir àlies HMAC. Per defecte són estables per als mateixos bytes del CSV. Amb `--clau-alies $clauPrivada`, un fitxer local amb almenys 32 bytes aleatoris, podeu conservar la correspondència entre captures. El manifest conserva el mode d'àlies i les empremtes de les fonts de dades. Manteniu la clau fora del ZIP. Les categories descriptives es mostren com a etiquetes, amb substitució per àlies si semblen contenir una ruta, contacte, identificador o fórmula. Useu `--anonimitzar-categories` si les etiquetes de categoria també són privades. Els totals mensuals i anuals es mantenen en privat.

Per resoldre un àlies en privat contra el CSV original, l'API retorna les etiquetes només al procés local. Si el ZIP es va fer amb una clau persistent, passeu-la també com a `clau_privada` a la funció.

```powershell
$alias = Read-Host 'Identificador CON- o CAT- del ZIP'
& $py -B -c 'from diagnostic_fixe import resoldre_alias_local; import sys; print(resoldre_alias_local(sys.argv[1], sys.argv[2]))' $csvFixe $alias
```

Amb una clau persistent useu aquesta variant.

```powershell
& $py -B -c 'from diagnostic_fixe import resoldre_alias_local; import sys; print(resoldre_alias_local(sys.argv[1], sys.argv[2], clau_privada=sys.argv[3]))' $csvFixe $alias $clauPrivada
```

## Pas següent

Reviseu l'aptitud i el pes per categoria i concepte a FX-01, FX-02 i FX-10, contrasteu els senyals de FX-07–09 amb el registre local i confirmeu quins conceptes ja tenen condicions contractuals disponibles. A partir d'aquesta revisió, fixeu suport i talls amb R1, proposeu candidats i referències per categoria, i compareu-los amb orígens mòbils sobre objectius i finestres comuns. La suma de Fixe i la seva incertesa seguiran el contracte del compositor amb Lloguer i Serveis. Després segueixen totes les categories d'Oci, ingressos, predicció financera conjunta, incertesa conjunta, pressupostos i escenaris.
