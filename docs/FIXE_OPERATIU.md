# Previsió operativa de Fixe

## Cobertura i contracte

El propietari comunica que l'inventari simplificat T23.1 del registre original de DATA identifica Lloguer i Serveis com el 100% de Fixe, tant a l'històric fins a octubre de 2026 com als darrers 12 mesos admissibles. Tots els moviments de Fixe pertanyen a aquestes dues categories. La composició reutilitza DEC-054, DEC-057 i DEC-058. T23 queda disponible per a treball descriptiu i es tanca l'ampliació de FX-01–10 per a Fixe. [Decisions tècniques](TECHNICAL_DECISIONS.md#dec-060--composició-operativa-de-fixe-fin-b06-t24)

Els motors emeten amb el mateix dia d'origen, horitzó i R1. H1 és el mes natural següent. Es publiquen punts en EUR amb sortides positives. El signe configurable de Lloguer interpreta l'import original del registre. Cada motor conserva el seu tall efectiu, font, política de disponibilitat i model. La descoberta d'abast només consumeix etiquetes de categoria i dates i pot detectar categories visibles a l'origen abans que els imports corresponents entrin al suport R1.

El total exigeix import disponible de les dues categories i abast verificat. Un zero estructural és disponible. Si falta algun punt, el subtotal suma els imports disponibles i els subtotals interns, una vegada per categoria i mes. Amb cap import conegut queda buit. H3, H6 i H12 sempre comencen a H1. Una finestra més llarga que la previsió sol·licitada conserva el subtotal disponible. Una categoria de Fixe observada a la còpia visible o a les obligacions visibles queda identificada i manté incomplets el total mensual i els acumulats. L'abast depèn de la còpia aportada i de la visibilitat a l'origen.

## Emissió local en PowerShell

Des de PowerShell, feu servir el CSV original de DATA en el format dels diagnòstics existents (UTF-8 separat per comes o per punt i coma) i el CSV privat d'obligacions separat per comes. Les rutes són locals. El directori privat de sortida ha d'existir, estar fora del repositori i admetre enllaços durs (per exemple, NTFS). Trieu un nom lliure. Es pot executar l'ordre amb el JSON habitual de Serveis i el ZIP complet T09.1 per reproduir la traça i els intervals individuals quan hi ha suport compatible.

Des de T24.2, els dos separadors de CSV conserven les cel·les originals per a Lloguer. L'adaptador de Serveis admet imports signats en euros amb coma o punt i un màxim de dos decimals, sense separadors de milers. En un CSV separat per comes, un import amb coma decimal ha d'anar entre cometes. Una cel·la buida segueix absent i un format ambigu es marca com a invàlid.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$data = Read-Host 'Ruta del CSV original de DATA'
$obligacions = Read-Host 'Ruta del CSV privat d’obligacions'
$captura = Read-Host 'Data de captura de les obligacions (AAAA-MM-DD)'
$origen = Read-Host 'Data d’emissió (AAAA-MM-DD)'
$privat = Read-Host 'Directori privat existent de resultats'
$opcions = @()
$disponibilitat = Read-Host 'Ruta del JSON de disponibilitat de Serveis, o Retorn'
if ($disponibilitat) { $opcions += @('--disponibilitat', $disponibilitat) }
$t09 = Read-Host 'Ruta del ZIP de calibratge T09.1 complet, o Retorn'
if ($t09) { $opcions += @('--calibratge-t09', $t09) }
$ll20 = Read-Host 'Ruta del ZIP original de Lloguer T20.1 per contrastar, o Retorn'
if ($ll20) { $opcions += @('--referencia-lloguer', $ll20) }
$op11 = Read-Host 'Ruta del ZIP original de Serveis T11.4 per contrastar, o Retorn'
if ($op11) { $opcions += @('--referencia-serveis', $op11) }
& $py -B .\diagnostic_previsio_fixe.py --moviments $data --obligacions $obligacions --data-snapshot $captura --origen $origen --horitzo 12 --sortida (Join-Path $privat "T24-fixe-$origen.zip") @opcions
```

Declareu la captura de DATA a `snapshot_data_captura` i la disponibilitat de la còpia a `snapshot_disponible_des_de` del JSON quan constin. `--data-snapshot` correspon a les obligacions. Sense metadades de la còpia s'aplica el suport R1 dels motors amb la traça que hi hagi disponible. Amb data individual, l'ordre trasllada el nom de columna al contracte de cada motor. Les regles d'elegibilitat pròpies es conserven, inclosa la disponibilitat obligatòria per fila de Serveis quan aquesta columna existeix. El JSON admet també `completesa` i `correccions` amb els camps habituals. Una disponibilitat de còpia posterior a l'origen impedeix verificar l'inventari amb aquesta font. [Format de disponibilitat de Serveis](SERVEIS_OPERATIUS.md#prediccions-futures-amb-fonts-actualitzades)

Per reproduir les condicions d'una emissió, afegiu a `$opcions` els paràmetres acreditats que s'hi van fer servir. `--cobertura-des-de AAAA-MM --cobertura-fins AAAA-MM` és la declaració de Lloguer. `--excloure-mes AAAA-MM` es pot repetir i s'aplica als dos motors. `--signe-registre-lloguer -1` indica sortides negatives al registre de Lloguer. `--factures` accepta una exportació estructurada opcional per al context del calibratge de Serveis.

## Lectura i validació

| Sortida | Ús |
|---|---|
| FXP-01 | Punts de Lloguer i Serveis, total mensual de Fixe, subtotals coneguts, estats i claus d'emissió. |
| FXP-02 | Punts, subtotals i estats per a H1–H3, H1–H6 i H1–H12. |
| FXP-03 | Categories de Fixe sense motor, amb l'etiqueta normalitzada. Es manté dins del ZIP privat. |
| FXP-04 | Contrast opcional de punts i subtotals mensuals, per concepte o servei i a escala de categoria. |
| LL i OP | Sortides i traça de cada motor, inclosos els intervals individuals de Serveis quan pertoquen. El total de Fixe s'emet sense interval conjunt. |
| Manifest | Procedència, paràmetres, empremtes i resultats del contrast. |

Els ZIPs originals es llegeixen com a referències i es preserven. Per contrastar T20.1 i T11.4 feu servir el seu origen exacte, la via R1 i els snapshots originals disponibles. Una referència d'un altre origen o política s'indica al manifest i queda sense comparació directa. El contrast assenyala claus no compartides, canvis de disponibilitat i diferències d'almenys un cèntim. Abans d'atribuir una diferència al motor, reviseu els paràmetres, les empremtes, la disponibilitat i el tall de cada font. Per a emissions antigues, la suficiència de les metadades i la disponibilitat històrica poden quedar obertes.

**T24.3 tanca la primera versió operativa de Fixe.** Segons la validació real comunicada pel propietari, hi ha 60/60 prediccions de Lloguer i 48/48 de Serveis, 12/12 totals mensuals i 3/3 acumulats complets, zero categories sense motor i 216/216 comparacions coincidents amb les emissions arxivades. Les 16 taules de Lloguer coincideixen byte a byte amb T20.1. L'acreditació de disponibilitat històrica i l'interval conjunt continuen oberts. Conserveu les emissions al directori privat i puntueu-les quan els reals siguin admissibles. [Estat del Bloc 6](BLOCK_06_STATUS.md)
