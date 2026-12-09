# Pla de migració progressiva

## Estat

FIN-B07-T01 compara les cinc pestanyes originals amb el codi de `visavis_v8.py`, `dataframe.py`, `plot.py` i `style.py` mitjançant inspecció estàtica i fixtures. Prediccions i Factures i consums continuen en pestanyes pròpies. La revisió visual del propietari i el contrast amb dades reals queden pendents.

FIN-B07-T02.1 incorpora un [comparador independent offline](APP_PARITY_VALIDATION.md). L'informe separa els agregats capturats (`bf`, `af`), la reconstrucció completa a partir de DATA i els resultats actuals d'`app_next`. Les proves sintètiques permeten quantificar les discrepàncies D-01 a D-09 de FIN-B07-T02. La comparació amb un export real de la mateixa captura continua pendent.

### Matriu granular de paritat

Llegenda: **S** = implementat/contrastat sintèticament; **P** = parcial o amb diferència documentada; **N** = pendent/no aplicable. La paritat funcional descriu presència i interacció; la numèrica descriu fórmula i tractament d'absències/signes; la visual descriu disposició i tipus de presentació, no equivalència píxel a píxel.

| ID estable | Pestanya original | Indicador, gràfic, taula, filtre, control o funció | Ubicació a `app_next` | Funcional | Numèrica | Visual |
|---|---|---|---|---|---|---|
| MON-CTL-01 | Distribució mensual | Selector d'any visible | Distribució mensual | S | P · any actual si consta a la font, altrament últim any disponible | P · selector directe |
| MON-CTL-02 | Distribució mensual | Selector de mes visible, amb mes actual predeterminat | Distribució mensual | S | S | P · selector directe |
| MON-MET-01 | Distribució mensual | Oci i diferència amb mes anterior | Distribució mensual | S | S · zero si falta el tipus; gener compara amb desembre | P |
| MON-MET-02 | Distribució mensual | Percentatge Oci sobre Oci + Fixe | Distribució mensual | S | S · s'omet quan la despesa és zero | P |
| MON-MET-03 | Distribució mensual | Fixe i diferència amb mes anterior | Distribució mensual | S | S · zero si falta el tipus; gener compara amb desembre | P |
| MON-MET-04 | Distribució mensual | Percentatge Fixe sobre Oci + Fixe | Distribució mensual | S | S · s'omet quan la despesa és zero | P |
| MON-MET-05 | Distribució mensual | Despesa mensual Oci + Fixe i canvi mensual | Distribució mensual | S | S · zero si falta el tipus | P |
| MON-MET-06 | Distribució mensual | Esforç amb ingressos del mes anterior quan l'ingrés seleccionat és zero | Distribució mensual | S | P · esforç no disponible si tots dos són zero | P |
| MON-MET-07 | Distribució mensual | Previsió per mes del calendari coincident amb l'actual | Distribució mensual | S | S · Oci prorratejat i Fixe íntegre | P |
| MON-MET-08 | Distribució mensual | Balanç mensual en períodes que no activen previsió | Distribució mensual | S | S · Income − Oci − Fixe | P · color del balanç pendent |
| MON-MET-09 | Distribució mensual | Despesa Oci diària | Distribució mensual | S | S · Oci / dia actual | P |
| MON-CHT-01 | Distribució mensual | Barres horitzontals d'Oci per categoria | Distribució mensual | S | S · categories de la font amb zero | P · paleta, ordre i hover contrastats al codi |
| MON-TBL-01 | Distribució mensual | Taula de categoria, import, percentatge, límit, diferència i tendència | Distribució mensual | S | P · totals zero; sis mesos observats fins ahir; sense percentatge amb total zero | P · índex de categoria, colors i sparkline |
| MON-FLT-01 | Distribució mensual | Filtre de tipus al detall | Expander Veure despeses | S | S | P |
| MON-FLT-02 | Distribució mensual | Filtre de categoria dependent del tipus | Expander Veure despeses | S | S | P |
| MON-TBL-02 | Distribució mensual | Moviments amb data, import, tipus, categoria i concepte | Distribució mensual | P · Obs exclòs; vista reduïda amb filtre de categoria | S · import amb signe | P · format DD/MM/YYYY i EUR |
| ANN-MET-01 | Vista anual | Oci, canvi respecte de l'any anterior i percentatge | Vista anual | S | P · suma zero si falta el tipus, percentatge no disponible amb denominador zero | P |
| ANN-MET-02 | Vista anual | Fixe, canvi respecte de l'any anterior i percentatge | Vista anual | S | P · suma zero si falta el tipus, percentatge no disponible amb denominador zero | P |
| ANN-MET-03 | Vista anual | Despesa anual, canvi i esforç econòmic | Vista anual | S | P · esforç no disponible si ingressos zero | P |
| ANN-MET-04 | Vista anual | Balanç i despesa mitjana dividida pel mes actual | Vista anual | S | S · divisor de l'original | P · color del balanç pendent |
| ANN-CHT-01 | Vista anual | Distribució mensual per tipus i benefici acumulat | Vista anual | S | P · fórmula i tall de línies reproduïts; Estalvi exclòs del resultat econòmic (D-01), verificat sintèticament | P · hover, colors, llegenda, mesos i pas de 1.000 € |
| ANN-TBL-01 | Vista anual | Resum de balanç amb mesos en columnes | Vista anual | S | P · zeros i rang mensual originals; esforç sense denominador es mostra buit de valor | P · taula transposada i balanç amb color |
| ANN-CHT-02 | Vista anual | Fixe per categoria i mes | Vista anual | S | S · categories amb zero segons graella | P · apilat relatiu, hover i pas de 200 € |
| ANN-MET-05 | Vista anual | Mitjana Fixe dels mesos de suma no zero | Vista anual | S | S · mesos de suma zero exclosos | P · text original |
| ANN-CHT-03 | Vista anual | Lloguer per concepte i mes | Vista anual | S | S · conceptes de l'any i graella completa si és l'actual | P · ordre, hover i pas de 200 € |
| ANN-MET-06 | Vista anual | Mitjana mensual observada de lloguer | Vista anual | S | S · suma mensual abans de la mitjana | P · text original |
| ANN-CHT-04 | Vista anual | Serveis per concepte i mes | Vista anual | S | S · conceptes de l'any i graella completa si és l'actual | P · ordre, hover i pas de 20 € |
| ANN-TBL-02 | Vista anual | Taula de mitjanes per servei retirada; mitjanes integrades al text original | Vista anual | S · text restaurat | S · mitjana mensual observada per servei i total | P |
| ANN-CHT-05 | Vista anual | Oci per categoria i mes | Vista anual | S | S · categories amb zero segons graella | P · apilat relatiu, hover i pas de 500 € |
| ANN-TBL-03 | Vista anual | Matriu d'Oci amb mesos en columnes i total i mitjana | Vista anual | S | P · suma per nom restaurada (D-03); la captura incremental pot canviar mesos i divisor (D-04) | P · gradient RdYlGn_r per columna |
| ANN-MET-07 | Vista anual | Mitjana Oci dels mesos de suma no zero | Vista anual | S | S · mesos de suma zero exclosos | P · text original |
| ANN-CHT-06 | Vista anual | Nòmina per concepte i mes | Vista anual | S | S · Income/Nomina agrupat mensualment i graella de conceptes per a l'any actual | P · apilat relatiu, hover i pas de 1.000 € |
| ANN-MET-08 | Vista anual | Mitjana de les últimes dotze nòmines mensuals agrupades | Vista anual | S | S · dotze mesos observats, des de la font completa | P · text original |
| HIS-MET-01 | Històric | Oci, Fixe, percentatges i despesa total | Històric | S | P · sumes amb zero i percentatges protegits | P |
| HIS-MET-02 | Històric | Esforç econòmic històric | Històric | S | P · amb ingressos zero es mostra no disponible | P |
| HIS-MET-03 | Històric | Balanç i despesa mitjana anual | Històric | S | P · inici derivat de DATA a C i de bf a A; durada zero protegida (D-06) | P |
| HIS-CHT-01 | Històric | Tipus per any i benefici acumulat | Històric | S | P · acumulació cronològica; Estalvi exclòs del resultat econòmic; contrast amb af capturat pendent de repetir (D-01, D-04) | P · hover i pas de 5.000 € |
| HIS-TBL-01 | Històric | Resum amb anys en columnes | Històric | S | P · esforç amb ingressos zero es mostra no disponible | P · taula transposada amb balanç acolorit |
| HIS-CHT-02 | Històric | Fixe per categoria i any | Històric | S | S · agregats anuals amb zeros | P · apilat relatiu, hover i pas de 2.000 € |
| HIS-CHT-03 | Històric | Lloguer per concepte i mes | Històric | S | S · eix mensual i imports verificats sintèticament | P · hover i pas de 200 € |
| HIS-CHT-04 | Històric | Serveis per concepte i mes | Històric | S | S · eix mensual i imports verificats sintèticament | P · hover i pas de 50 € |
| HIS-CHT-05 | Històric | Oci per categoria i any | Històric | S | S · agregats anuals amb zeros | P · apilat relatiu, hover i pas de 5.000 € |
| HIS-CTL-01 | Històric | Direcció del gradient per categoria/per any | Pestanya Històric | S | S | P |
| HIS-TBL-02 | Històric | Matriu Oci categoria × any | Històric | S | S · suma per nom de categoria, inclosos tipus compartits | P · euros i gradient OrRd |
| MOD-STATE-01 | Models | Inventari de la pestanya: títol i crida de model comentada | Pestanya Models | S | N: no hi ha càlcul executable | P |
| CFG-CTL-01 | Configuració | Inputs de límit per categoria Oci | Pestanya Configuració | S: sessió local | N: no persisteix al full `limits` | P |
| CFG-MET-01 | Configuració | Suma de límits introduïts | Pestanya Configuració | S | S | P |
| CFG-IO-01 | Configuració | Guardar límits al full `limits` | No implementat | N: pendent d'autorització | N | N |
| NEW-PRED-01 | Nova secció | Baseline pagaments, origen/horitzó i resultat cachejat per font | Pestanya Prediccions | S; funcionalitat nova separada | La seva suite anterior cobreix l'adaptador | P |
| NEW-INV-01 | Nova secció | Resum local de factures/consums | Pestanya Factures i consums | S; funcionalitat nova separada | Import documental no és pagament | P |

### Entrades retirades

Els IDs MON-EXP-01, ANN-EXP-01, HIS-EXP-01 i HIS-CHT-06 identifiquen, respectivament, els desglossaments afegits mensual, anual i històric, i l'acumulat addicional per tipus. Es retiren i es reserven els IDs. També es retira la taula auxiliar de percentatges mensuals. ANN-TBL-02 conserva la traçabilitat de les mitjanes de serveis, recuperades com a text de l'original.

### Referències de domini

| ID | Implementació usada a la pantalla | Comprovació |
|---|---|---|
| DOM-MON-01 | `monthly_grid()` i taula de límits de la pestanya mensual | Zero de categoria i canvi desembre-gener, més AppTest |
| DOM-ANN-01 | `monthly_grid()` i `expense_table()` | Zeros per mes/categoria i divisor de mesos |
| DOM-ANN-02 | `monthly_concepts()` i `complete_concepts()` | Conceptes disponibles, abans i després d'omplir l'any actual |
| DOM-HIS-01 | `expense_table()` | Matriu de categoria × any amb zeros |
| DOM-PLOT-01 | `profit_series()` i `period_chart()` | Exclou Estalvi del cost, ordena els períodes i delimita les línies de l'any actual |
| DOM-LEG-01 | `balance_table()` | Balanç, esforç, imports signats i absències |

## Diferències i pendents explícits

- `Obs` queda fora del detall i els límits són de sessió. Les escriptures i lectures externes continuen pendents d'autorització.
- La graella es reconstrueix de la font injectada des del primer mes observat fins a desembre de l'any actual. Els moviments posteriors al tall queden al snapshot per als serveis predictius. Els tipus fora d'Income, Oci i Fixe es consoliden sota categoria buida perquè comptin al cost del gràfic. No es pot reconstruir l'estat dels agregats originals desats a Sheets.
- Les mètriques i taules amb denominador nul mostren un guió. Si el primer mes de la font és posterior al mes seleccionat, el detall queda buit i els totals mensuals són zero.
- Les mides i el CSS de mètriques no s'han reproduït íntegrament. Fora dels gràfics històrics de conceptes, l'eix Y estén les marques sota zero quan hi ha imports negatius i usa marques automàtiques si el pas original en generaria més de 500.
- En la inspecció estàtica, `create_serveis()` llegeix `fixe_serveis_globar`, nom no definit en aquesta funció. La sèrie històrica implementa la intenció observable d'ordenar `fixe_serveis_global` i conserva els punts mensuals per any.
- AppTest comprova la composició offline. La revisió visual del propietari i el contrast amb un export real continuen pendents.

## Criteris de pas

1. Capturar fixtures sintètiques semblants a DATA sense dades personals.
2. Fixar tests contra referències independents, sense importar l'aplicació original.
3. Executar AppTest en mode demo/local; cap test inicia serveis.
4. Fer revisió del propietari sobre visualització i diferències explícites abans d'un redisseny o integració.
5. Afegir qualsevol lectura externa només darrere d'una acció explícita i després d'autorització; no migrar escriptures per analogia.

`app_next` continua sent una alternativa offline, no substitueix `visavis_v8.py` i no està aprovat per desplegar.

### FIN-B07-T02.3 — Estat de les correccions

| ID | Implementació | Verificació sintètica | Validació real |
|---|---|---|---|
| D-09 | Lector comú amb moneda europea, política de guió explícita i aturada sense imports vàlids | Format real simulat, errors, dates fraccionàries i marca incremental | Pendent de reexecució |
| D-02 | Graella fins a desembre de l'any efectiu i snapshot complet | Tall, data injectable i entrada íntegra a predicció | Pendent de reexecució |
| ANN-TBL-03 / HIS-TBL-02 | Categories d'Oci i suma per nom compartit amb altres tipus, com MON-TBL-01 | Comparador amb totals independents i AppTest | Pendent de reexecució |
| HIS-CHT-03 / HIS-CHT-04 | Eix mensual, apilat relatiu i marques originals. Concepte buit i nul diferenciats | Punts, imports, ordre, hover i marques Plotly. AppTest de l'eix | Pendent de reexecució i revisió visual |
| CFG-CTL-01 / CFG-MET-01 | Importació explícita local i edició de sessió | AppTest d'importació, edició i càrrega fallida | Pendent de revisió |
| D-01 / D-04 / D-06 / D-07 / D-08 | Estalvi pendent de decisió. DATA continua sent la font d'agregats. Divisor i interpretació estàtica de Serveis preservats. Intersecció de filtres deliberada, pendent d'acceptació funcional | Fixtures independents i regressions | Captura T02.2 disponible. Nova execució pendent |

### FIN-B07-T02.4 — Semàntica i criteris de pas

| Àmbit | Criteri confirmat |
|---|---|
| ANN-CHT-01, HIS-CHT-01 i presentació econòmica | Estalvi és un traspàs propi. Es conserva al registre i al detall. La referència D ha de coincidir amb C en benefici econòmic amb qualsevol categoria o signe del traspàs. L'execució real posterior a la correcció continua pendent. |
| Automatització | La migració ha de reduir l'input recurrent i mantenir o reduir la càrrega manual davant de l'original. |
| Límits | La importació CSV és provisional i offline. En producció es vol lectura automàtica, edició a Configuració i persistència. Qualsevol integració externa o escriptura a Sheets requereix autorització explícita. |
| Agregats | DATA alimenta el prototip. La substitució definitiva de `bf` i `af` resta pendent d'aprovació. Cal comparar manteniment dels agregats, regeneració automàtica, càlcul sota demanda i memòria cau amb invalidació. El propietari validarà la decisió segons consistència, rendiment, mantenibilitat i experiència d'usuari. |
