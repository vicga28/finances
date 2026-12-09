# Validació independent de paritat

FIN-B07-T02.1 compara quatre fonts en una sola execució.

| Font | Significat |
|---|---|
| A | Agregats `bf` i `af` capturats. Per als càlculs que depenen de files brutes, fa servir el mateix DATA d'entrada que B. |
| B | Regeneració completa segons el codi original, amb aritmètica decimal i unió equivalent a la graella diària. |
| C | Resultat del carregador i els càlculs de domini d'`app_next`. Les fórmules incrustades a la interfície es projecten a partir dels agregats C. |
| D | Referència econòmica independent. Exclou Estalvi abans d’agregar i calcula el benefici amb zero al costat sense renda o cost. |

## Preparar els exports

Desa els fitxers en una carpeta local fora del repositori. Si tens accés autoritzat als fulls, exporta cada pestanya sense editar-la i fes les captures en el mateix moment. Conserva l'ordre de DATA, les files duplicades, els zeros i els signes. Registra la data de la captura i la data efectiva amb què es vol reproduir el dashboard.

| Fitxer | Capçaleres i contingut |
|---|---|
| `DATA.csv` | `Any,Mes,Dia,Tipus,Categoria,Concepte,Import`. Data amb parts enteres. Conserva el valor original. S'admet el sufix € amb coma decimal europea. `Obs` és prescindible. |
| `bf.csv` | `Any,Mes,Tipus,Categoria,Import`. Conserva les claus mensuals a zero. |
| `af.csv` | `Any,Tipus,Categoria,Import`. Conserva les claus anuals a zero. |
| `limits.csv` | `Categoria,Limit`. Permet comparar els límits capturats i les diferències amb la sessió nova d'`app_next`, que parteix de zero. |
| `last_row.csv` | Opcional. Enter sol, capçalera numèrica 0 seguida de la marca o columna `last_row`. Ajuda a documentar la captura incremental. |

Codificació UTF‑8 amb BOM opcional. S'accepten coma, punt i coma i tabulador, amb cometes CSV per a camps que inclouen el separador. L'autodetecció comprova les capçaleres i resol la convenció decimal per fitxer només quan és inequívoca. Per exemple, si `1,234` podria significar `1.234` o `1234`, cal especificar la convenció. Els separadors de milers s'admeten quan l'agrupació és correcta. Per a una exportació estàndard, convé evitar-los.

Un CSV normal no distingeix un nul d'una cadena buida. Per defecte una categoria buida és una cadena buida a la reconstrucció independent. Si el format original permet recuperar els nuls amb certesa, marca'ls amb un text reservat, com ara `<NULL>`, sense substituir els buits literals. Passa `--null-category-token '<NULL>'` i conserva els exports originals. La cadena buida es conserva quan manca un marcador explícit. Els fitxers originals es llegeixen sense modificar-los.

## Executar a Windows amb Conda ferms

L'ordre actualitzada és a la secció FIN-B07-T02.4, al final d'aquesta guia.

Pots ometre els agregats capturats si només tens DATA. L'informe indica quins contrasts manquen. Per exemple, `--format 'DATA:;:,' --format 'bf:,:.'` fixa DATA amb punt i coma i coma decimal, i bf amb coma i punt decimal. `tab` i `auto` són també opcions de separador. Dona un nom nou a cada informe. Si omets `--output`, la sortida s'emet per consola.

## Llegir els resultats

| Secció | Contingut |
|---|---|
| A | Data efectiva a Europe/Madrid, versions, formats detectats, SHA‑256, recomptes i disponibilitat. |
| B | Conciliació per clau i recompte de duplicats. `B-af-vs-bf` compara `af` capturat (A) amb el reagrupament anual de `bf` capturat (B). Les altres files de B mantenen el significat general d'A, B i C. |
| C | Inventari de la matriu amb recomptes de comparacions i mètriques. |
| D | Discrepàncies D‑01 a D‑09 i separació del registre d'Estalvi i de la seva contribució econòmica, i contrast dels imports DATA posteriors al tall. |
| E | Punts d'ingrés, cost i benefici acumulat per mes i any amb A, B, C i D. C-D és el contrast econòmic. |
| F | Categories, taules de límits i conceptes. A les traces històriques es compara la clau X, el valor, l'ordre de la traça i el text de hover. |
| G | Abast i limitacions de la comparació. |

Els decimals es representen com a cadenes al JSON per conservar precisió. Els deltes són la segona font menys la primera, amb tolerància absoluta predeterminada de `1e-8`. Els estats `absent`, `zero`, `no_disponible` i `font_no_disponible` són diferents. El format d'alguns imports es compara en camps separats de les xifres brutes. El procés assigna identificadors locals a les categories, tipus no estàndard i conceptes. No exporta les files individuals. Els agregats i els seus informes continuen sent dades financeres i s'han de mantenir fora del repositori.

Per D‑09, els valors invàlids es compten a la font, i C rep aquests camps com a absents. Aquesta normalització permet comparar la part interpretable de l'export i no certifica que el dashboard accepti l'entrada malformada. La referència de Serveis és una interpretació estàtica perquè l'original conté l'errada `fixe_serveis_globar`.

El comparador permet avaluar la regeneració completa només amb DATA. Per validar l'estat que veia el dashboard calen `bf` i `af` sincronitzats. La comparació detecta diferències de clau i import, però la captura i la marca `last_row` no n'identifiquen per si soles la causa.

## Actualització FIN-B07-T02.3

El carregador comú admet el sufix € amb coma decimal europea, punt o espais de milers i el signe davant de l'import. Un guió comptable sol o amb € significa zero únicament amb `--accounting-dash-zero` o amb l'opció equivalent de la UI, que està desactivada inicialment. Amb zero imports interpretables, el procés s'atura. Els components fraccionaris de data es registren com a invàlids. El comparador conserva l'aritmètica decimal de referència i C utilitza el tipus numèric de l'aplicació.

S'admet `last_row.csv` amb la capçalera numèrica `0` seguida de la marca. `--null-category-token` també reconeix el marcador explícit al camp `Concepte`. La cadena buida i el nul explícit són diferents i tenen etiquetes separades als gràfics. Sense marcador, un CSV comú no permet recuperar els nuls originals.

La graella mensual i anual talla al 31 de desembre de la data efectiva. El snapshot conserva les files posteriors per a predicció. Les sèries de conceptes i el divisor històric continuen derivant-se de DATA segons les seves regles. A la UI es pot carregar un `limits.csv` i aplicar-lo explícitament. Només s'actualitzen les categories vàlides incloses al fitxer. Si la càrrega falla, es conserva la configuració existent. Es pot continuar editant els límits durant la sessió. El comparador manté C com a sessió inicial sense importar límits.

## Revalidació FIN-B07-T02.4

Per repetir la captura T02.2, quan s'autoritzi, conserva els mateixos exports, la data efectiva i la política explícita del guió comptable. Utilitza un nom d'informe nou.

La secció B conserva els imports d'Estalvi de C. D queda reservada al resultat econòmic. Una discrepància monetària en Estalvi és compatible amb un delta C-D econòmic de zero. Les referències A i B conserven la semàntica original. Els tipus desconeguts es fan constar amb identificadors anonimitzats i conserven el tractament preexistent.

```powershell
$exports = Join-Path $env:USERPROFILE 'Documents\finances-paritat'
& "$env:LOCALAPPDATA\miniconda3\Scripts\conda.exe" run --no-capture-output -n ferms python -B -m app_next.validation.compare_exports --data "$exports\DATA.csv" --bf "$exports\bf.csv" --af "$exports\af.csv" --limits "$exports\limits.csv" --last-row "$exports\last_row.csv" --accounting-dash-zero --date 2026-12-09 --output "$exports\informe-paritat-T02.4.json"
```

Omet `--last-row` si falta la marca i `--accounting-dash-zero` quan l'export no usa el guió per al zero. La captura FIN-B07-T02.2 i els seus informes es conserven.
