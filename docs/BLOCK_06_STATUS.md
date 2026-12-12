# Bloc 6 — infraestructura analítica i predicció

**Actualitzat** el 2026-12-12 (FIN-B06-T33) a `feature/forecasting`.

## FIN-B06-T33 — Modelització pressupostària

El motor aplica el contracte mensual d'Oci de la fulla `limits`, amb imports decimals i incidències de configuració explícites. El subtotal pressupostat declara l'abast. La projecció condicionada preserva els punts arxivats i aplica l'efecte de la hipòtesi mensual al resultat financer. L'objectiu opcional compara l'excedent econòmic amb la fita del període. El contrast amb la configuració actual és descriptiu i el motor admet versions datades si en el futur n'hi ha. [DEC-068](TECHNICAL_DECISIONS.md#dec-068--pressupost-mensual-doci-fin-b06-t33)

La validació de Codex és sintètica. L'execució privada de PRE-P01–05 amb l'exportació de la fulla correspon al propietari. El Bloc 7 conserva la responsabilitat de lectura i presentació. [Auditoria, taules i ordre local](PREVISIO_FINANCERA.md#t33--modelització-pressupostària)

## FIN-B06-T32 — Incertesa financera conjunta

T32 conserva totes les taules de T31.2 i estima una única referència alternativa de Lloguer amb la mitjana dels dotze mesos complets R1. Compon errors de finestres comunes, amb la dependència observada i la partició compatible. La revisió externa comunicada aporta 17, 11, 4 i 0 casos de desenvolupament amb errors simultanis d'Ingressos, Oci i Serveis a H1 mensual i H3, H6 i H12 acumulats. El suport disjunt pot ser inferior. Les incidències dominants de la referència estricta de Lloguer són els rebuts o ajustos concurrents i les cadències anuals sense prou suport.

La revisió externa comunicada pel propietari verifica l'empremta de T31.2, els vuit CSV originals idèntics byte a byte, els 12/12 mesos i 3/3 acumulats operatius complets. L'alternativa de Lloguer aporta 222 prediccions, totes amb real admissible. En desenvolupament, el balanç alternatiu aporta 16, 10, 4 i 0 casos a H1, H3, H6 i H12, amb 16, 4, 2 i 0 finestres disjuntes.

FIN-P15 conté 210 registres, amb 130 qualificats d'informació insuficient, 57 de sensibilitat de protocol alternatiu i 23 de rang empíric orientatiu. Es van emetre zero intervals nominals. Els cinc casos H1 de balanç amb rang de la validació inspeccionada queden dins del rang. Les fases mesurades sumen 31,453 s. La revisió tanca la primera versió d'incertesa financera. Els criteris de suport de Serveis, la representativitat limitada del Lloguer contractual i del calendari salarial actuals, i el caràcter inspeccionat de la validació mantenen oberta l'acreditació nominal. Cal ampliar l'evidència amb puntuació prospectiva d'emissions arxivades. [Contracte, taules i execució local](PREVISIO_FINANCERA.md#t32--incertesa-financera-conjunta)

## FIN-B06-T31.2 — Cobertura retrospectiva de Fixe

La revisió externa de T31.1 comunicada pel propietari tanca la previsió puntual. Confirma 12/12 mesos i 3/3 acumulats complets, empremtes verificades de T30, el calendari privat i els tres ZIP de referència, coincidència exacta de Lloguer, Serveis i Oci, nivell ordinari de nòmina conservat i acumulats interns exactes. Es confirma la retirada del complement provisional i la conservació de les pagues confirmades. Els punts i les mesures marginals originals d'Ingressos i Oci es mantenen.

La revisió externa de T31.2 comunicada pel propietari confirma les cinc taules operatives idèntiques byte a byte a T31, l'empremta de T31 verificada, 12/12 mesos i 3/3 acumulats complets i zero claus retrospectives duplicades. Els punts i les mesures marginals d'Ingressos i Oci es preserven exactament. El 2026-12-12 es declara cobertura comuna de Fixe de juliol de 2023 a octubre de 2026 per als reals i per a R1, amb qualificació proxy R1.

FIN-P08 conté 1.050 claus per sèrie. Lloguer té 456 reals disponibles i zero prediccions. Serveis té 396 reals, 252 prediccions i 224 casos amb tots dos valors. El balanç complet té zero casos puntuables. Les fases mesurades sumen 38,298 s. La preparació de Fixe hi representa aproximadament el 83% i es reutilitzen els 1.050 punts arxivats de Serveis de T31. [Execució i criteris](PREVISIO_FINANCERA.md#t312--cobertura-retrospectiva-de-fixe)

## FIN-B06-T31 — Avaluació financera i reemissió

El propietari comunica que la revisió externa T30.1 acredita l'equivalència semàntica del CSV de Fixe amb DATA, zero moviments discrepants, identitat binària per a Oci i Ingressos i verificació de les tres empremtes de referència. Es confirmen 12/12 mesos i 3/3 acumulats complets, 60/60 comparacions exactes de Fixe, 30/30 d'Oci, l'híbrid actiu als dotze mesos i l'exclusió d'Estalvi del balanç. Vuit diferències amb l'emissió prèvia d'Ingressos corresponen al component provisional i als acumulats associats. El contrast temporal amb Fixe continua descriptiu perquè manca la captura de DATA a l'arxiu anterior. Es tanquen la primera versió operativa d'Ingressos i la integració financera puntual.

El propietari comunica 1.298 registres retrospectius amb claus úniques, 275 amb Ingressos i Oci simultàniament puntuables i cap balanç complet puntuable a T30. En desenvolupament hi ha 19, 17, 14 i 7 parelles a H1 mensual i H3, H6 i H12 acumulats. En la validació inspeccionada n'hi ha 6, 4, 1 i 0. T31 conserva els punts i les mesures marginals originals i compta els casos de balanç a partir de reals i punts compatibles de Fixe. T31.2 resol la declaració retrospectiva de Fixe i en documenta el nou recompte. [Contracte, limitacions i ordre T31](PREVISIO_FINANCERA.md#t31--re-emissió-i-avaluació-financera)

## FIN-B06-T30 — Previsió financera conjunta

Primera emissió conjunta R1 de Fixe, Oci i Ingressos. La tria operativa d'Ingressos és l'híbrid estacional, a partir de la revisió T29.3 comunicada pel propietari. La passada sintètica reemet la nòmina, contrasta exactament els imports individuals i verifica les sumes i l'absència de filtració temporal.

El ZIP únic de T30 publica la previsió i els acumulats, les fonts, l'abast i la base aparellada d'avaluació. T30.1 en verifica l'emissió privada. [Contracte i ordre original](PREVISIO_FINANCERA.md)

## Objectiu

Construir infraestructura analítica i models explicatius/predictius. La prioritat és predir els imports que sortiran efectivament del compte bancari cada mes. El cost atribuït als períodes de consum és una perspectiva complementària. No s'ha seleccionat cap model explicatiu com a guanyador operatiu.

## FIN-B06-T29.1 i T29.2 — Validació tècnica i ajust de nòmina

El propietari confirma 48/48 punts, 12/12 totals i 3/3 acumulats complets, claus úniques, empremta de DATA coincident amb T27 i identificació correcta del règim vigent. Tres mesos tenen pagues inferides amb dues observacions de suport cadascun. T29.2 comprova amb dades sintètiques l'efecte d'ometre les pagues amb una sola observació admissible i avalua un únic híbrid que incorpora aquest excés provisional. La tria operativa s'adopta a T30 amb la revisió T29.3 del propietari. [Validació i procediment](INGRESSOS_OPERATIUS.md)

## FIN-B06-T28, T28.1 i T29 — Primera versió operativa d'Ingressos

El propietari comunica que la nòmina representa el 99,80% dels ingressos recents, amb canvi de font a finals de 2023 i la recurrència pràctica equivalent a 15 pagues. T29 emet punts R1 H1–H12 i acumulats H3/H6/H12 amb estimació de components, canvis acreditats opcionals, referència zero dels residuals i avís per a categories pendents. La tria provisional és la mediana de tres observacions ordinàries amb components inferits. Els triennis queden pendents d'acreditació. La validació de maig–octubre de 2026 queda separada de la selecció inicial. [Contracte, limitacions i ordre local](INGRESSOS_OPERATIUS.md)

## FIN-B06-T26.3, T27 i T27.1 — Primera versió operativa d'Oci

La revisió externa comunicada pel propietari confirma la recuperació dels 32 mesos de desenvolupament amb real conjunt complet, de les 30, 27 i 21 finestres acumulades i dels sis reals mensuals complets de la validació. Va reconstruir la tria amb OCI-P04 i va observar una reducció del MAE aparellat en desenvolupament del 17,4% a H1 i del 33,2%, 40,6% i 45,0% als acumulats, amb 18, 16, 13 i 7 casos. Persisteix el biaix positiu del conjunt. La finestra inspeccionada ofereix resultats mixtos i s'ha mantingut al marge de l'ajust de la selecció.

T27 emet punts R1 per a dotze mesos amb aptitud, procedència, zeros estimats i inactivitat. T27.1 tanca la primera versió operativa a partir del resultat real comunicat pel propietari. Hi ha 132/132 punts, 12/12 totals, 3/3 acumulats, zero categories sense predictor, empremta de DATA coincident amb T26.3 i mètriques coincidents en el contrast retrospectiu. Les finestres solapades i el suport anual escàs limiten la inferència. Es mantenen obertes la puntuació prospectiva i la calibració d'un interval conjunt. [Tancament i procedència](OCI_PREDICTIU.md#fin-b06-t271--tancament-operatiu)

## FIN-B06-T26.2 — Coincidències, Subscripcions i composició d'Oci

El propietari comunica que T26.1 va generar OCI-P01–04, amb 23 combinacions categoria–mes afectades pel criteri de coincidències, especialment Beguda, i cap predicció avaluable del calendari de Subscripcions. T26.2 manté els moviments vàlids i només exclou duplicats acreditats, amb un resum de sensibilitat al criteri anterior. El calendari mostra motius i subtotals amb la mateixa regla d'inferència. Les variants conjuntes amb base fora de categoria queden identificades i es pot injectar una tria per categoria per comparar un conjunt. La repetició real i la selecció de models queden pendents. [Ordre T26.2](OCI_PREDICTIU.md#execució-local-amb-powershell)

## FIN-B06-T25 i T26 — Inventari i candidats d'Oci

L'inventari del propietari identifica onze categories, amb Altres, Restaurant, Supermercat i Viatges al capdavant del pes recent. El diagnòstic T26 descobreix categories dinàmicament, usa DATA amb R1 i compara candidats simples amb orígens mòbils, imports decimals i cobertura separada per entrenament i reals. OCI-P01–04 recull aptitud, mètriques aparellades, acumulats i detall per origen. La validació de maig–octubre de 2026 ja s'ha inspeccionat descriptivament. S'ha comprovat amb fonts sintètiques de Codex. L'execució privada i la selecció definitiva queden pendents. [Candidats, contracte i ordre local](OCI_PREDICTIU.md)

## FIN-B06-T24.3 — Primera versió operativa de Fixe

La validació real comunicada pel propietari supera els controls. Lloguer té 60/60 prediccions, Serveis 48/48, els 12 totals mensuals i els tres acumulats són complets, zero categories queden sense motor i les 216 comparacions coincideixen amb les emissions arxivades. Les 16 taules de Lloguer són idèntiques byte a byte a T20.1. Es tanca la primera versió operativa. Es mantenen obertes l'acreditació de la disponibilitat històrica, la puntuació prospectiva i la calibració d'un interval conjunt. [Procedència i contracte](FIXE_OPERATIU.md)

## FIN-B06-T24.2 — Adaptació dels imports del CSV

El propietari comunica que T24.1 verifica l'inventari amb zero categories sense motor i reprodueix les 16 taules de Lloguer byte a byte amb T20.1, amb 144/144 comparacions coincidents. Serveis emet 12 zeros estructurals i deixa 36 punts absents, amb zero observacions d'import als quatre serveis. El contrast de Serveis té 12 coincidències i 60 canvis de disponibilitat. Els 12 totals mensuals i els tres acumulats de Fixe queden parcials.

Una prova sintètica reprodueix l'absència d'observacions d'import. La branca del CSV separat per comes passava els imports amb coma decimal com a text al normalitzador de Serveis. T24.2 conserva les cel·les originals per a Lloguer i adapta la còpia per a Serveis, amb punt decimal intern, signes preservats i formats ambigus invàlids. Les quatre combinacions admeses de separador de CSV i decimal recuperen 36 punts positius i mantenen les 16 taules sintètiques de Lloguer byte a byte. La validació privada posterior consta a T24.3. [Format d'entrada](FIXE_OPERATIU.md#emissió-local-en-powershell)

## FIN-B06-T24 — Integració i tancament de la cobertura de Fixe

L'inventari simplificat T23.1 comunicat pel propietari confirma que Lloguer i Serveis representen el 100% de Fixe, a l'històric fins a octubre de 2026 i als darrers 12 mesos admissibles. T24 integra la cobertura amb els dos motors existents. Les sumes mensuals i els acumulats a 3, 6 i 12 mesos conserven la completesa i el subtotal conegut. Una categoria sense motor bloqueja el total complet i apareix a l'inventari del ZIP privat. [Contracte i ordre local](FIXE_OPERATIU.md)

**Estat a T24.** Compositor i diagnòstic verificats amb dades sintètiques de Codex. T24.3 recull el tancament operatiu posterior. [Proves de T24](WORK_LOG.md#2026-12-11--fin-b06-t24--integració-de-fixe)

## FIN-B06-T23 — Diagnòstic de la resta de Fixe

Implementat el diagnòstic independent sobre CSV original de DATA, amb categories i conceptes dinàmics, història i R1, refinaments en 12/24/36 mesos, cobertura i totals signats, incidències i possibles canvis de règim. FX-09 exposa els motius i l'evidència disponibles per a la classificació preliminar. L'exportació reproduïble inclou FX-01–10 i el manifest. DEC-059 fixa la semàntica i el següent pas. [Inventari, gra de taules i execució local](FIXE_DIAGNOSTIC.md)

**Evidència.** Validació sintètica amb `ferms`, 17 proves focals i 409 de la suite analítica del Bloc 6. L'inventari simplificat del propietari resol l'abast de Fixe i permet conservar T23 com a infraestructura descriptiva. [Tandes de proves](WORK_LOG.md#2026-12-11--fin-b06-t23--diagnòstic-de-la-resta-de-fixe)

## FIN-B06-T22.1 — Robustesa temporal del registre

Lloguer rebutja una declaració de cobertura posterior al tancament compatible amb la captura, així com files posteriors al límit temporal del snapshot quan la font és utilitzable. Serveis aplica el mateix control a la font operativa i admet metadades de captura a la puntuació de la reserva. Les convencions, els efectes sobre execucions prèvies i els codis de diagnòstic consten a [DEC-058](TECHNICAL_DECISIONS.md#dec-058--coherència-temporal-del-registre-fin-b06-t221). Codex ha verificat 78 proves sintètiques de Lloguer, Serveis i normalització amb `ferms`.

## FIN-B06-T21.2 i T22 — Primera versió operativa de Lloguer

T21.2 documenta la selecció i la incertesa. T22 tanca la primera versió operativa amb les regles de `042953b`. La DEC-057 consolida calendari contractual per a hipoteca i reformes, continuïtat de la quota vigent per a Comunitat i `ultim_rebut` comparable per a IBI i assegurança. `ultim_cicle` i `mediana` continuen com a comparadors, i `tendencia` queda experimental. [Decisió tècnica](TECHNICAL_DECISIONS.md#dec-057--primera-versió-operativa-de-lloguer-fin-b06-t212-i-t22)

El propietari comunica T20.1 amb 60/60 previsions disponibles per a 2027 i T21.1 amb 32 orígens retrospectius H1–H12 en R1. La revisió externa comprova la integritat de les emissions i de les taules. La completesa declarada i la disponibilitat històrica continuen sense acreditació independent. La mostra de rebuts positius sustenta una caracterització descriptiva de l'error. La puntuació prospectiva partirà del ZIP original de T20.1 i de reals admissibles segons R1. [Resultats, límits i protocol](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t212-i-t22--selecció-i-tancament-operatiu)

**Proves sintètiques de Codex amb `ferms`.** 50 proves focals de Lloguer i 407 de la suite analítica del Bloc 6, incloses les regressions de Serveis. [Composició i resultats](WORK_LOG.md#2026-12-11--fin-b06-t212-i-t22--tancament-operatiu-de-lloguer)

T24 incorpora Lloguer a l'emissió conjunta local. L'accés directe a fonts i la integració visual de Lloguer requereixen coordinació amb el Bloc 7. [Contracte de Fixe](LLOGUER_DISSENY_PREDICTIU.md#contracte-per-al-futur-compositor-de-fixe) · [Previsió conjunta de Fixe](FIXE_OPERATIU.md)

## FIN-B06-T20 — Estimacions d'IBI i assegurança

Fase amb suport de cicles consecutius, imports provisionals per fracció o renovació i prioritat dels fets contractuals coneguts. L'històric, el calendari, els candidats i la comparació rolling-origin comparteixen R1 i tracen els motius d'absència. LL-07–16 amplien el ZIP reproduïble. T20 va usar l'últim rebut comparable com a referència provisional, consolidada a T22. [Protocol, comandes i taules](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t20--estimacions-dibi-i-assegurança)

**Validació sintètica de Codex amb `ferms` a T20.** 50 proves focals de Lloguer i 21 regressions de Serveis i normalització, amb l'avís conegut d'AnyIO/pytest. [Proves i punt de partida](WORK_LOG.md#2026-12-11--fin-b06-t20--estimació-i-avaluació-de-lloguer)

**T19.2b, resum del propietari.** La fulla privada `obligacions` ja és operativa. La revisió externa del ZIP contractual va verificar 60 línies de calendari, 60 previsions per concepte i 215 files de conciliació. De les 60 previsions, 36 eren disponibles i 24 absents, amb 12 subtotals mensuals i 3 acumulats parcials. Es van verificar unicitat i tall R1. [Abast i límits de l'evidència](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t192b--primer-diagnòstic-contractual-amb-fonts-privades)

## FIN-B06-T19 — Calendari contractual de Lloguer

Primer motor mensual H1–H12 en EUR sobre moviments i configuració injectats. Aplica la disponibilitat contractual a l'origen, separada del tall R1 del registre. Cobreix quotes versionades, últim pagament inclòs, zeros posteriors, ajornaments, substitucions, càrrecs puntuals i conciliació signada. Retorna detalls, imports per concepte, total o subtotal conegut i acumulats 3/6/12. Els imports pendents d'IBI i assegurança continuen absents. Els extraordinaris es limiten als compromisos coneguts.

DEC-055 fixa `Llibreta_estalvis/DATA` com a registre, proposa `Llibreta_estalvis/obligacions` com a fulla privada i manté `finances_streamlit` com a auxiliar. La lectura i presentació futures corresponen al Bloc 7. El diagnòstic local i la plantilla són al contracte operatiu. [Preparació privada i API](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t19--contracte-operatiu)

**Proves sintètiques de Codex amb `ferms`.** Focals T19, 30 superades. Compatibilitat focal de normalització i Serveis, 15 superades i una prova del CLI ZIP de Serveis deseleccionada. Cada tanda mostra l'avís d'AnyIO/pytest. L'avaluació amb dades reals, les suites analítica completa, d'`app_next` i transversal i els models estadístics de Lloguer queden pendents.

**T19.1.** La prova sintètica del CLI ZIP de Serveis que s'havia deseleccionat ha passat individualment amb `ferms` i l'avís conegut d'AnyIO/pytest. La fixture temporal d'aquesta execució hereta els permisos de Windows. La prova i el codi predictiu es mantenen intactes.

**T19.2a.** Export opcional i reproduïble LL-01–06 amb `manifest.json`, àlies interns i conciliació minimitzada. El diagnòstic conserva els recomptes anteriors i reutilitza l'exportador atòmic de Serveis. Proves amb `ferms`: 34 de Lloguer i 16 de compatibilitat de normalització i Serveis superades. [ZIP, esquema i exemples sintètics](LLOGUER_DISSENY_PREDICTIU.md#diagnòstic-local)

## FIN-B06-T18 — Inici de la fase predictiva de Lloguer

Auditoria i disseny documentats sobre el checkpoint `3ef3a9dfa4c7873a5ba984ac6e1a05454e860e80`. El registre i les vistes històriques donen suport al desglossament per concepte. `forecast.py` és un prototip amb la crida predictiva comentada. La proposta comença pel calendari d'obligacions conegudes, versionat per vigència i disponibilitat, i adapta la infraestructura temporal i d'avaluació de Serveis. El primer pas pendent és confirmar la font de Finances i les regles contractuals agrupades a l'auditoria. [Disseny predictiu de Lloguer](LLOGUER_DISSENY_PREDICTIU.md)

## FIN-B06-T11.4 — Primera emissió operativa de Serveis

El propietari comunica que la primera previsió operativa per a 2027 es va generar correctament. Origen 11/12/2026, política R1, registre original, horitzó H1–H12 de gener a desembre de 2027, darrer mes admissible octubre de 2026 i calibratge T09 compatible. Cap correcció aplicada.

- 48 prediccions individuals disponibles, amb 36 imports positius i 12 zeros estructurals. 12 totals mensuals i 15 acumulats complets. Cap clau duplicada i totals recalculats correctament.
- El SHA-256 d'EXP-36 coincideix amb T09, T10.1 i T11.2 segons el resum aportat. La referència és a l'apartat de resultats de T11.2.
- 15 intervals mensuals empírics i 45 rangs mensuals orientatius del 80%, i un rang trimestral orientatiu de Gas. Cap interval del 95% ni anual.

L'evidència correspon a l'emissió i als controls d'integritat comunicats pel propietari. La puntuació contra els reals de 2027 serà prospectiva, quan siguin admissibles. La primera versió de Serveis queda tancada sota DEC-054. La integració visual requereix coordinació amb el Bloc 7.

## FIN-B06-T11.3 — Tancament de la primera versió operativa de Serveis

La primera versió operativa del motor de Serveis queda completada amb els baselines de T10. La integració visual queda pendent de coordinació amb el Bloc 7. El Bloc 6 global continua obert. DEC-054 recull les decisions i la guia operativa conserva el procediment d'emissió que el propietari va executar a T11.4. [Guia operativa](SERVEIS_OPERATIUS.md#prediccions-futures-amb-fonts-actualitzades)

### Resultats reals de T11.2 comunicats pel propietari

El propietari va executar la reserva de maig a octubre de 2026. Segons el resum aportat, ChatGPT va inspeccionar les deu taules CSV i el manifest i va recalcular les mètriques a partir del detall. T11.3 documenta aquesta evidència. La reserva aplica R1 al registre original, sense correccions ni context contractual documental, amb el calibratge congelat de T09.1. A emet H1–H6 a l'01/04/2026 i B emet sis H1 amb orígens mensuals d'abril a setembre.

- 48/48 prediccions individuals i 12/12 conjuntes disponibles, amb 30/30 comparacions aparellades, 36 prediccions individuals positives i 12 zeros estructurals. Sis mesos reals complets declarats, sense prediccions ni reals absents.
- Claus úniques a EF-01, EF-04 i EF-05, i totals conjunts coherents. Cap darrera observació d'entrenament posterior al tall admès ni cap data màxima de calibratge posterior a l'origen.
- SHA-256 d'EXP-36 verificat en la revisió reportada contra T09.1 i el manifest de T10.1: `0ad32af56ccf7a73a78424a6712ce877b33d343edf706400b390cf189d861fa8`.

Mètriques en EUR, amb sis mesos avaluats per sèrie i modalitat. El biaix mensual és predicció menys real.

| Sèrie | MAE A | MAE B | RMSE A | RMSE B | Biaix A | Biaix B |
|---|---:|---:|---:|---:|---:|---:|
| Aigua | 1,8175 | 1,625833 | 3,282653 | 3,048487 | 0,9525 | 0,760833 |
| Electricitat | 23,545 | 25,683333 | 38,031522 | 41,122475 | −18,381667 | −20,936667 |
| Gas | 3,625 | 4,305 | 7,355154 | 8,348909 | 3,345 | 4,025 |
| WiFi | 3 | 1 | 3 | 1,732051 | 3 | 1 |
| Conjunt | 18,3475 | 20,805833 | 28,772412 | 32,566742 | −11,084167 | −15,150833 |

| Sèrie | Real semestral (EUR) | Previsió A (EUR) | Previsió B (EUR) |
|---|---:|---:|---:|
| Aigua | 131,61 | 137,325 | 136,175 |
| Electricitat | 303,31 | 193,02 | 177,69 |
| Gas | 33,06 | 53,13 | 57,21 |
| WiFi | 42 | 60 | 48 |
| Conjunt | 509,98 | 443,475 | 419,075 |

Els errors acumulats conjunts són −66,505 EUR amb A i −90,905 EUR amb B. L'actualització mensual millora Aigua i WiFi i empitjora Electricitat, Gas i conjunt en aquesta mostra.

- **Aigua.** Periodicitat encertada en 6/6 mesos i error acumulat de +4,565 EUR amb B.
- **Electricitat.** L'error es concentra al setembre i l'octubre, quan els imports reals pugen mentre B manté el mateix punt. La causa documental del valor d'octubre queda sense acreditar.
- **Gas.** Hi ha cobrament real positiu al juny i l'agost. A l'octubre el real és zero i totes dues modalitats preveuen un cobrament. La causa de l'absència queda sense acreditar. L'octubre es manté a l'avaluació oficial.
- **WiFi.** El real manté el mateix nivell durant els sis mesos. A manté el nivell anterior i B incorpora el nou nivell al juliol, amb el retard R1.

### Incertesa observada a la reserva

A emet 15 intervals mensuals empírics del 80%, amb 15 encerts, i 15 rangs orientatius, amb 10 encerts. B emet 30 intervals mensuals empírics del 80%, amb 25 encerts. Cap modalitat emet intervals del 95%. A queda sense intervals semestrals i B queda sense interval semestral conjunt.

| Sèrie | Cobertura mensual A i B | Amplada mitjana A (EUR) | Amplada mitjana B (EUR) |
|---|---:|---:|---:|
| Aigua | 5/6 | 9,213333 | 7,555 |
| Electricitat | 4/6 | 35,381667 | 27,82 |
| Gas | 6/6 | 16,678333 | 18,705 |
| WiFi | 6/6 | 16,935 | 11,87 |
| Conjunt | 4/6 | 58,776667 | 39,125 |

Els intervals elèctrics queden per sota dels increments de setembre i octubre. La reserva té sis mesos parcialment inspeccionats abans de l'avaluació. A i B puntuen els mateixos objectius i els errors del conjunt depenen dels errors individuals. L'evidència es limita a una avaluació temporal descriptiva, sense validació externa independent ni acreditació de cobertura nominal o exactitud anual.

## FIN-B06-T11.1 — Congelació i preparació de l'avaluació final de Serveis

**T10.1 superada, segons l'auditoria de desenvolupament comunicada pel propietari.** Va comparar directament `T11-serveis-desenvolupament.zip` amb `T09-incertesa.zip` per al 01/02/2025, R1, registre original, H1–H12 de març de 2025 a febrer de 2026 i darrer mes admès desembre de 2024. Coincideixen amb EXP-36 les 48/48 prediccions individuals, 12/12 conjuntes i 15/15 acumulades dins la precisió numèrica. El SHA-256 d'EXP-36 coincideix amb el manifest. OP-04 coincideix amb EXP-38 en els 150/150 casos en estats, cohorts, recomptes, claus de calibratge, dates màximes i límits. No hi ha claus duplicades a OP-01–04 ni punts absents. Hi ha 36 imports positius, 12 zeros estructurals i tres correccions identificades, cap aplicada. Els totals i acumulats recalculats coincideixen. OP-05 és buida perquè a aquell origen no hi havia intervals R1 anteriors amb real avaluable disponible.

| Sèrie | Punt mensual de desenvolupament, EUR |
|---|---|
| Aigua | 40,635 els mesos senars i 0 els parells |
| Electricitat | 43,36 cada mes |
| Gas | 24,14 els mesos parells i 0 els senars |
| WiFi | 17,90 cada mes |

| Durada | Conjunt previst, EUR | Conjunt real, EUR |
|---|---:|---:|
| 3 mesos | 289,19 | 257,01 |
| 6 mesos | 561,885 | 498,33 |
| 12 mesos | 1.123,77 | 924,92 |

Els nou rangs mensuals orientatius del 80% són d'Electricitat, Gas i WiFi en H1–H3. Els nou reals queden dins. No hi havia intervals empírics, acumulats o del 95%. Aquesta mostra de desenvolupament no permet inferir cobertura general. L'auditoria comunicada no ha motivat cap ajust dels punts per la sobreestimació històrica.

**Protocol congelat.** DEC-053 i `SERVEIS_OPERATIUS.md` fixen els baselines de T10, R1, el registre original i EXP-36 de T09.1 amb el calibratge de DEC-051. La comanda `avaluar-reserva` prepara un ZIP amb punts, traça i puntuació per a la previsió fixa del 01/04/2026 H1–H6 i sis H1 actualitzats amb orígens d'abril a setembre. La reserva de maig–octubre de 2026 ha estat parcialment inspeccionada en fases anteriors. El procediment local de T11.2, l'esquema de cobertura i l'inventari privat són a `SERVEIS_OPERATIUS.md`. Els resultats i el seu abast consten a T11.3. El full de ruta predictiu global, incloses totes les categories d'Oci, consta a `PROJECT_STATUS.md`.

## FIN-B06-T10 — Predicció operativa de Serveis

El motor reutilitza els baselines de T09. R1 queda com a política conservadora de referència i R0 és disponible amb completesa acreditada. Els candidats estacionals, explicatius i de règim vigent continuen experimentals. `SERVEIS_OPERATIUS.md` descriu prediccions, conjunts, acumulats, incertesa, identificadors OP-01–07, contracte amb `app_next` i comandes de desenvolupament i de producció de T11. DEC-052 fixa la política operativa.

### T09.1, resultats de desenvolupament comunicats pel propietari

L'experiment `fin-b06-c96c45489d794247` va completar 64/64 unitats, 32 orígens i H1–H12 amb tall el 28/02/2026. Va consumir 453,30 s de rellotge i 243,91 s de CPU. EXP-28 coincideix íntegrament amb T17.1. EXP-35 té 2.448 files, EXP-36 té 3.810 casos i EXP-38 té 7.620 files. El propietari no va detectar claus duplicades ni dates de calibratge posteriors a l'origen als camps exportats.

L'auditoria assenyala tres correccions. La reassignació d'un moviment de gas dotze mesos enrere canvia materialment el predictor en 24 casos i quatre orígens per política, amb diferències de 7,58 a 13,23 EUR. Hi ha deu casos amb el real modificat en un únic mes objectiu.

| Sèrie | MAE global R1 via original, EUR | Rangs orientatius R1 del 80% dins/avaluats |
|---|---:|---:|
| Aigua | 1,9923 | 33/45 |
| Electricitat | 10,5789 | 47/48 |
| Gas | 7,8293 | 58/61 |
| WiFi | 5,6176 | 19/48 |
| Conjunt | 19,5379 | 37/39 |

El MAE conjunt acumulat R1 de la via original és 30,015 EUR a 3 mesos, 75,8364 EUR a 6 i 251,775 EUR a 12. En total hi ha 15 intervals empírics del 80%, amb 14 casos dins, i 548 rangs orientatius del 80%, amb 440 casos dins. El suport observat va deixar absents tots els intervals del 95% i tots els acumulats. La cobertura orientativa de WiFi és especialment desfavorable. Aquestes xifres corresponen a l'evidència interna de desenvolupament aportada pel propietari.

## FIN-B06-T09 — Incertesa predictiva de Serveis

La referència provisional és R1 fins que es pugui acreditar la completesa que pressuposa R0. Es mantenen les dues polítiques. Les regles provisionals són periodicitat consolidada i mediana dels sis darrers pagaments per a Aigua, mediana dels tres darrers per a Electricitat, periodicitat consolidada i mediana dels tres darrers per a Gas i darrer pagament vàlid per a WiFi. Els altres candidats continuen experimentals.

| Taula | Contingut |
|---|---|
| EXP-35 | Correccions aplicades que toquen Serveis, detall per origen/R0/R1 i mes amb comparació de les tres vies i resum de cobertura de predicció, residuals i errors aparellats. |
| EXP-36 | Registre dels casos individuals i conjunts, mensuals H1–H12 i acumulats 3/6/12, amb objectiu, predicció, residual i disponibilitat del real. |
| EXP-37 | Descripció per servei, política i horitzó, any i semestre de fi d'objectiu, ocurrència real i context conegut a l'origen. Mostra quantils, errors, dispersió, asimetria, casos, orígens i mesos diferents, parelles de finestres solapades i màxim de finestres per mes. |
| EXP-38 | Intervals o motiu d'absència per cas i nivell sol·licitat. Inclou mètode, cohort i claus dels residuals utilitzats. El resum distingeix estat, horitzó, cobertura observada, errors de cada cua, amplada i casos sense interval. |

EXP-28/29 continuen oferint les referències consolidades de T16/T17. EXP-35 distingeix l'efecte d'entrenar amb i sense correccions comparant sobre el mateix real corregit. La tercera via canvia també el real a registre original per poder auditar per separat l'efecte sobre l'objectiu. Un canvi d'absència o de com a mínim mig cèntim es marca com a material a la clau corresponent. L'impacte operatiu es valora amb cobertura i errors dins de cada via i en la intersecció de les tres.

EXP-36–38 utilitzen el registre original tant per entrenar com per obtenir el real admissible sota R0/R1. La data de disponibilitat és el primer dia del mes següent al final del suport, més el retard. L'ajust exigeix un origen de predicció anterior i tots els reals de la finestra tancats i disponibles. R0/R1 són proxies de completesa. Sense snapshots, la reconstrucció no acredita la visibilitat històrica de cada fila. Un real complet de zero és una observació i una predicció zero és un zero estructural. Una predicció absent no puntua com a zero. La disponibilitat documental elèctrica permet estratificar per vigència i canvi acreditats a l'origen quan n'hi ha evidència. No s'atribueix un règim a un moviment sense vinculació. Els canvis sense evidència es declaren desconeguts.

Els intervals descriuen imports futurs individuals o totals, amb cues empíriques potencialment asimètriques (DEC-051). Els punts continuen sent els dels estimadors consolidats aplicats a la via corresponent. L'avaluació revisa cobertura observada al desenvolupament i no acredita cobertura futura. Amb 32 orígens, la sol·licitud del 95% queda per sota del mínim de 40 unitats fins i tot per a un rang orientatiu. Nou finestres anuals conjuntes R0 i vuit R1, tal com ha comunicat el propietari de T16.3, tenen solapament fort i són insuficients per publicar un interval anual rigorós. Les limitacions i els denominadors també s'exporten quan no hi ha intervals.

### Execució local T09 amb les fonts habituals

Executeu des de l'arrel. Trieu només els exports de desenvolupament fins al 28/02/2026. Podeu ometre `--factures $facturesT163` si no voleu desglossar per contracte. `--referencia-economica` és opcional i comprova les claus i els valors reproduïts d'EXP-28 contra el ZIP complet T16/T17, sense incorporar-ne prediccions a la via operativa. El manifest conserva l'ID i el SHA-256 de la taula verificada. T09 usa només els dos escenaris econòmics. El ZIP MAS-09 i els càlculs físics queden fora d'aquesta passada. Per reprendre un lot parcial, afegiu `--repren 'ID_mostrat'` a la mateixa invocació.

```powershell
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$movimentsT163 = Read-Host 'Ruta del CSV original de moviments de desenvolupament'
$facturesT163 = Read-Host 'Ruta del JSON o CSV estructurat de factures de desenvolupament'
$refT17 = Read-Host 'Ruta del ZIP de referència complet T17.1'
$privat = Read-Host 'Ruta del directori privat existent de resultats'
& $py -B .\diagnostic_previsio_operativa.py avaluar --incertesa --moviments $movimentsT163 --factures $facturesT163 --referencia-economica $refT17 --origen-inici 2023-07-01 --origen-fi 2026-02-01 --horitzo 12 --mode complete --segons 1800 --checkpoints (Join-Path $privat 'checkpoints-t09') --sortida (Join-Path $privat 'T09-incertesa.zip')
```

El Bloc 6 global continua obert i inclou la revisió de Lloguer, Fixe, totes les categories d'Oci, ingressos i predicció financera conjunta segons `PROJECT_STATUS.md`.

## FIN-B06-T17 — Candidats per a sortides mensuals registrades

**T16.3, resultats de desenvolupament comunicats pel propietari.** El lot va completar 128/128 unitats, amb 32 orígens, H1–H12, quatre escenaris i tall el 28/02/2026. Va consumir 380,39 s de rellotge i 249,64 s de CPU. Segons l'auditoria comunicada, cap mes objectiu supera el tall i no hi ha claus duplicades. En la política d'emissió aproximada, electricitat té cobertura de 159/248, MAE de 23,88 kWh i biaix de +9,14 kWh. Gas té cobertura de 28/144, MAE de 29,44 kWh i biaix de −13,57 kWh. Cap estacional pur va obtenir predicció. El màxim d'observacions del mateix mes va ser de dues per a electricitat i una per a gas. Les 117 parelles elèctriques comunes amb històric físic compatible complet i restringit al règim obtenen les mateixes prediccions. Gas té set intervals físics aptes de 27. Les lectures absents o no aptes limiten la reconstrucció, i el model físic conserva els filtres, les unitats originals i l'històric compatible de Tempo Happy.

Els MAE econòmics globals R1 són 1,992 EUR en 192 casos d'aigua, 10,579 EUR en 198 d'electricitat, 7,281 EUR en 222 de gas i 5,618 EUR en 198 de WiFi. L'error absolut anual conjunt comunicat és de 213,38 EUR en nou orígens comuns per a R0 i de 246,09 EUR en vuit per a R1. Totes aquestes finestres mostren sobreestimació. Els orígens de R0 i R1 es mantenen com a mostres de cada política.

**T17.1, resultats de desenvolupament comunicats pel propietari.** L'experiment `fin-b06-ac51af5d2702425e` va completar 128/128 unitats, 32 orígens i H1–H12 fins al 28/02/2026, en 498,81 s de rellotge i 283,88 s de CPU. Les 16 taules comunes amb T16.3 coincideixen íntegrament. EXP-31 té 1.836 files sense claus duplicades. Electricitat té zero prediccions pures i 210 fallbacks R0 i 198 R1, principalment per `vigencia_contractual_no_acreditada`.

| Gas amb fallback | MAE aparellat R0 (EUR) | MAE aparellat R1 (EUR) | MAE anual conjunt R0 (EUR) | MAE anual conjunt R1 (EUR) |
|---|---:|---:|---:|---:|
| Baseline | 7,0738 | 7,2806 | 213,38 | 246,09 |
| Semestral | 8,1236 | 8,4156 | 225,85 | 252,82 |
| Trimestral | 8,6279 | 8,7698 | 231,82 | 261,985 |

En mesos R1 amb pagament positiu i predicció pura, el gas semestral obté 16,9972 EUR de MAE contra 14,5269 de baseline en 102 parelles. El trimestral obté 18,8204 contra 14,6880 en 80 parelles. Els candidats estacionals no milloren consistentment la referència global i el candidat elèctric pur queda sense mostra avaluable. L'evidència correspon a desenvolupament del propietari.

### Regles fixades per a l'experiment

| Servei | Candidat i mostra disponible a l'origen |
|---|---|
| Electricitat | Manté la regla d'ocurrència mensual consolidada. Reutilitza la mediana dels tres últims mesos amb sortida vàlida si tots els moviments de sortida de cada mes estan vinculats unívocament per `hash_pdf` a factures ordinàries del règim vigent. El període facturat ha de quedar dins la vigència i haver acabat a l'origen. La vigència exigeix `vigencia_contracte_des_de` explícita i `data_disponibilitat` acreditada, amb emissió coneguda a l'origen. `vigencia_contracte_fins_a`, quan hi és, és exclusiva. Una nova vigència documentada talla la projecció de l'anterior. Un conflicte o una vinculació insuficient deixa el candidat pur absent i activa el fallback quan el baseline és disponible. |
| Gas | Dues medianes d'imports positius mensuals registrats en la fase de cobrament inferida amb la regla consolidada, amb els darrers 24 mesos complets de la sèrie prioritària com a màxim. Una agrupa octubre–març i abril–setembre per contrastar la temporada freda i temperada sobre els mesos de registre. L'altra usa trimestres naturals per detectar un patró més local amb una agrupació més ampla que el mes exacte. Cada grup exigeix dos mesos amb sortida positiva vàlida. Els mesos fora de fase valen zero estructural quan la fase està inferida. Una fase desconeguda o un grup insuficient en un mes de cobrament deixa el candidat pur absent. |
| Aigua | Es manté la referència de registre i es conserva congelat el candidat explicatiu. |
| WiFi | La referència continua sent l'últim pagament vàlid sota el patró mensual consolidat. En una prova futura, es podria aplicar una quota explícita només als mesos coberts per la vigència contractual acreditada i coneguda a l'origen, documentant data efectiva, import, condicions i si el primer càrrec té prorrateig. Quan aquests camps manquin, el darrer pagament vàlid continua sent la referència. |

L'emissió serveix per limitar l'evidència disponible i per a l'escenari físic amb proxy de T16. La data d'inici contractual prové exclusivament del camp explícit. Una etiqueta de règim, una data de factura o una coincidència d'import/data no acrediten la vinculació de moviments. S'ha descartat el tall elèctric heurístic a partir de l'emissió o del primer mes del nou règim. Els exports habituals poden mancar dels camps contractuals acreditats i del hash al CSV de moviments. En aquest cas l'experiment mostra la causa d'absència i el fallback. MAS-09 conserva l'ús físic de T16. Els grups de gas són mesos **de registre** i poden sumar més d'una sortida vàlida al mateix mes, d'acord amb l'objectiu mensual existent.

Els candidats purs apliquen les regles d'ocurrència i d'import al registre original visible a R0/R1. Les correccions manuals no tenen data de coneixement acreditada i una reassignació retrospectiva podria fer entrar un moviment posterior en un mes d'entrenament. El baseline de comparació, el fallback i els observats conserven la reconstrucció consolidada amb correccions. La fase o la presència d'una predicció pura poden diferir si una correcció afecta els mesos d'entrenament. El registre original continua sent una aproximació as-of en absència de snapshots.

### Lectura de la comparació

| Taula | Ús |
|---|---|
| EXP-31 | Detall pur, fallback i baseline sobre els mateixos objectius. Mètriques individuals i aparellades, globals i H1–H12, amb desglossaments per any de l'origen i règim elèctric acreditat a l'origen. Un horitzó buit agrega tots els leads. El detall distingeix import positiu, zero estructural i absència. |
| EXP-32 | Acumulats individuals a 3, 6 i 12 mesos per variant i baseline, amb mètriques pròpies i aparellades. Calen tots els mesos i observacions de la finestra. |
| EXP-33 | Suma de les sortides dels quatre serveis abans de calcular l'error, substituint el baseline d'un sol servei pel candidat indicat i mantenint els altres tres. Els errors aparellats de cada comparació usen només les finestres completes compartides amb el baseline. |
| EXP-34 | Disponibilitat el 2023 per origen, servei i R0/R1, amb les observacions d'entrenament, l'estat d'ocurrència, la suficiència d'import i el recompte d'objectius amb sortides. |

L'absència de prediccions dels baselines el 2023 és prevista. L'històric prioritari arrenca el juliol i l'origen de desembre té, com a màxim, cinc mesos complets R0 i quatre R1. Electricitat i WiFi requereixen vuit mesos aptes per inferir periodicitat mensual i una freqüència del 80%. Aigua i gas necessiten tres mesos observats de cada paritat i superar els llindars de freqüència bimestral. Els moviments reals dels mesos objectiu són posteriors a l'origen i poden servir per avaluar, sense participar en l'entrenament.

Cada comparació manté la mateixa definició física i econòmica d'horitzó de T16 i separa R0 de R1. El biaix és predicció menys observat. Un MAE menor sobre cobertura pròpia reduïda no justifica la selecció. Cal llegir conjuntament la cobertura, les mètriques de la intersecció i el resultat amb fallback, i tenir present que les finestres solapades comparteixen observacions.

### Execució local amb les fonts de T16.3

Des de l'arrel del repositori, `$py` és el Python de `ferms`, `$privat` és el directori privat i `$fontsT163` conté els mateixos arguments de font de T16.3 (`--factures`, `--moviments` i `--mas09` si es va usar). Usa un directori de checkpoints T17 separat, de manera que els checkpoints T16.3 conservin el seu codi i configuració. Per reprendre, afegeix `--repren 'ID_mostrat'` a la mateixa invocació.

```powershell
& $py -B diagnostic_previsio_operativa.py avaluar @fontsT163 --candidats-economics --origen-inici 2023-07-01 --origen-fi 2026-02-01 --horitzo 12 --mode complete --segons 1800 --checkpoints (Join-Path $privat 'checkpoints-t17') --sortida (Join-Path $privat 'T17-complet.zip')
```

## FIN-B06-T16 — Avaluació de la via predictiva operativa

El propietari comunica l'auditoria dels ZIP de T14.8 amb els orígens de novembre i desembre de 2025 i gener de 2026, H3 i el candidat ordinari activat. Els quatre escenaris van completar-se. Cada configuració d'emissió aproximada va projectar sis períodes elèctrics i quatre de gas, tots amb predicció física. La política acreditada va obtenir zero períodes projectats. Els imports explicatius estrictes i ordinaris van quedar absents i els fallbacks van coincidir amb els baselines. L'auditoria no va detectar dates futures als camps temporals exportats. MAS-09 tenia 71 documents únics, 3.247 files i cap document posterior al tall. Codex ha rebut aquests resultats agregats del propietari.

La via de desenvolupament prioritza el consum físic i els baselines de registre econòmic consolidats. Els candidats estricte, ordinari i d'aigua continuen experimentals. L'auditoria documental residual queda limitada a les cinc factures ordinàries de gas que tenen `linies_economiques_no_assignades` com a motiu únic, amb 14 línies cadascuna.

| Taula | Ús |
|---|---|
| EXP-24 | Consum mensual equivalent amb cobertura mínima del 90%, mètriques aparellades amb el nivell recent, resultats per mes de l'any i per règim |
| EXP-25 | Consum previst per període projectat, real reconstruït sobre els mateixos dies i mètriques per unitat |
| EXP-26 | Períodes documentals i projectats, parelles, absències i desplaçament dels extrems en dies |
| EXP-27 | Cobertura física i temporal per origen, dates màximes de predictors i consum facturat per interval real |
| EXP-28 | Baselines mensuals per servei i retard, amb MAE, RMSE, biaix, cobertura i aparellament R0/R1 |
| EXP-29 | Errors acumulats amb finestres completes a 3, 6 i 12 mesos |
| EXP-30 | Coordenades de les línies comptades pel bloqueig de gas i estat de cada document seleccionat |

El model recent, l'estacional i l'estacional amb fallback recent reutilitzen el predictor mensual. L'avaluació elèctrica també contrasta el recent amb entrenament restringit a l'últim règim apte identificat a l'origen. Aquesta comparació és observacional i informa la disponibilitat de mostres de cada cohort. El ZIP MAS-09 és opcional i només pot aportar etiquetes de plantilla mitjançant el hash documental. Les factures sense identificació i els mesos amb règim mixt conserven la seva etiqueta. Els imports del registre s'avaluen per servei. Una etiqueta de factura no permet atribuir per si sola un moviment d'un mes a un règim.

El resum de calendari considera els intervals que acaben dins l'horitzó avaluat. A les vores de l'horitzó o del tall poden quedar intervals sense parella. L'estacional pur requereix tres observacions aptes del mateix mes i pot tenir poca cobertura en aquesta finestra de desenvolupament.

### Execució local amb les fonts habituals

Fes servir els exports privats de desenvolupament del diagnòstic de factures i moviments fins al 28/02/2026. Per a gas, el JSON de **Descarregar factures estructurades (JSON)** conserva les lectures niades. El CSV de moviments és l'export local original amb les columnes `Any;Mes;Dia;Tipus;Categoria;Concepte;Import`. Si vols etiquetar els règims, afegeix el ZIP MAS-09 de desenvolupament de T14.8. Ajusta la carpeta i els noms dels tres fitxers abans d'executar la comanda.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$py = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
$privat = 'C:\Privat\finances'
$fonts = @(
  '--factures', (Join-Path $privat 'factures_desenvolupament.json'),
  '--moviments', (Join-Path $privat 'moviments_desenvolupament.csv'),
  '--checkpoints', (Join-Path $privat 'checkpoints-t161')
)
# Opcional per etiquetar règims elèctrics
# $fonts += @('--mas09', (Join-Path $privat 'mas09_desenvolupament_t148.zip'))
```

#### A. Experiment inicial reduït

```powershell
& $py -B diagnostic_previsio_operativa.py avaluar @fonts --origen-inici 2025-11-01 --origen-fi 2026-01-01 --horitzo 3 --mode intermediate --segons 300 --sortida (Join-Path $privat 'T161-reduit.zip')
```

Al ZIP, comprova el recompte i l'estat dels quatre escenaris al manifest. Revisa prediccions, reals i cobertura a EXP-24 i EXP-27, suport comparable i aparellament de calendari a EXP-25 i EXP-26, i baselines R0/R1 a EXP-28. Al detall, comprova que els mesos objectiu siguin com a màxim febrer de 2026. La manca d'acreditació pot reduir la cobertura física d'aquesta política.

#### B. Experiment complet de desenvolupament

```powershell
& $py -B diagnostic_previsio_operativa.py avaluar @fonts --origen-inici 2023-07-01 --origen-fi 2026-02-01 --horitzo 12 --mode complete --segons 1800 --sortida (Join-Path $privat 'T161-complet.zip')
```

La passada completa configura els 32 orígens i avalua H1–H12 quan l'objectiu cau dins del tall. El ZIP inclou les comparacions físiques, l'aparellament R0/R1 i els acumulats de 3, 6 i 12 mesos en finestres completes. Totes dues passades fan servir el mateix JSON de factures i CSV de moviments. MAS-09 de T14.8 és prescindible i aporta etiquetes de règim per al contrast elèctric.

El CLI mostra l'identificador i el progrés per escenari i origen. El pressupost es comprova entre orígens. Si s'atura, el ZIP normal inclou `estat: partial` i el procés retorna 2. Repeteix la comanda amb les mateixes fonts, orígens efectius i horitzó, afegint `--repren 'ID_mostrat'`. Pots augmentar el pressupost amb `--segons`. Desa el ZIP i els checkpoints en privat fora del repositori. L'opció `--checkpoints` activa explícitament la persistència. El manifest enumera els CSV i els recomptes, incloses les taules sense files.

El camp `execution` del manifest T15 i T16 incorpora identificador, empremta SHA-256 del codi, rols de les fonts, configuració efectiva, estats i recomptes. `current_session` dona hores UTC i segons de rellotge i CPU del procés, també per escenari executat. `prior_sessions` conserva les sessions finalitzades que es van desar al checkpoint. Una interrupció abrupta pot deixar treball checkpointat sense mesura completa de sessió. Les mesures no disponibles queden a `null` i un escenari saltat en reprendre no rep cap durada nova. Els checkpoints de versions anteriors poden ser incompatibles perquè es comprova l'empremta del codi. La pantalla T15 conserva el resum i el manifest visibles després de la descàrrega.

### Diagnòstic focal de les línies de gas

Un patró de 14 línies pot correspondre a rètols o cel·les repetits de la plantilla. La regla vigent també compta qualsevol línia no buida i sense assignar dins el detall verificat, encara que no tingui marca monetària. Localitza les cinc factures identificades per data d'emissió a T14.8 amb l'inventari privat existent o a l'arxiu local. Selecciona els cinc PDFs directament. Pots copiar-los amb els noms de l'exemple i conservar l'ordre cronològic per relacionar l'ordinal amb la factura.

```powershell
$pdfs = @('gas-1.pdf', 'gas-2.pdf', 'gas-3.pdf', 'gas-4.pdf', 'gas-5.pdf')
$seleccio = foreach ($nom in $pdfs) { '--pdf'; Join-Path $privat $nom }
& $py -B diagnostic_previsio_operativa.py diagnosticar-gas @seleccio --sortida (Join-Path $privat 'T161-EXP30.zip')
```

Si es va acreditar manualment l'emissió d'algun document, afegeix `--emissions-manuals` amb la ruta d'un JSON privat que mapi el hash SHA-256 al dia ISO `AAAA-MM-DD` emprat a T14.8. Comprova l'estat i el recompte a EXP-30. Compara la posició relativa a l'obertura, la marca de moneda, el patró de càrrec i les línies veïnes assignades. La pàgina i la línia comencen a 1 i corresponen al text extret i netejat. Per revisar localment una coordenada, substitueix el nom, la pàgina i la línia de l'exemple següent amb els valors de la fila corresponent.

```powershell
& $py -B -c "from pathlib import Path; from sys import argv; from diagnostic_components_batch import _extract_pages; print(dict(_extract_pages(Path(argv[1]).read_bytes())[0])[int(argv[2])].splitlines()[int(argv[3])-1])" (Join-Path $privat 'gas-1.pdf') 2 17
```

Una posició repetida és un indici. La revisió ha d'acreditar el rol de cada línia i confirmar si forma part d'una fórmula, una cel·la ja conciliada, un rètol o un càrrec independent. El ZIP conserva codis i coordenades. El veto documental continua vigent.

## FIN-B06-T14.7 — Adaptació documental i experiment ordinari

L'auditoria T14.6 aportada pel propietari va trobar 72 PDFs, 71 hashes únics, un duplicat, zero errors i 3.247 files MAS-09 fins al 28/02/2026. Va informar de 40 documents amb paràmetres complets, 38 coincidències monetàries, 30 diferències i 3 no comparables. Els 71 documents tenien abast insuficient, sense absències observades ni imports ordinaris acreditats. Aquest resultat precedeix l'adaptació i la nova cobertura real queda pendent de regenerar.

- **Naturgy.** La signatura de plantilla i el parser esperaven «Término fijo». El format TUR amb la columna «Importe» i dos comptatges de dies iguals ocultava el terme fix i deixava la suma anterior a l'IVA incompleta. La regressió manté les dues cel·les de dies, els dos trams variables, l'impost d'hidrocarburs, el comptador, la base i l'IVA en files separades. Acredita 16,32 € de base i subtotal de gas, 3,43 € d'IVA i 19,75 € de cost ordinari documental. Dies contradictoris, bases fiscals discrepants, un càrrec desconegut fins i tot a zero i tancaments duplicats bloquegen l'acreditació.
- **PVPC.** El detall pot començar a «Facturación por potencia contratada» si la secció d'energia i el tancament monetari són inequívocs a la mateixa pàgina. El resum previ i les pàgines informatives queden fora de les coordenades del detall. La regressió concilia 11,81 € de potència i 12,23 € d'energia amb els desglossaments de les seccions respectives. El total documental és 32,17 €. Els trams sense etiqueta i els drivers insuficients continuen bloquejant l'aptitud ordinària. Detalls repartits entre pàgines o layouts alternatius sense límits verificables continuen pendents.
- **T15.** L'activació de l'ordinari és optativa. El ZIP incorpora `EXP22_cost_ordinari.csv` i `EXP22_cobertura_cost_ordinari.csv` per escenari amb traces disponibles. EXP-22-ORD i la cobertura del ZIP mostren mesos objectiu, períodes projectats, imports disponibles i bloquejos per servei, règim i origen. La traça conserva els motius documentals, del calendari i del consum. EXP-23 continua presentant el candidat estricte, el fallback explícit i el baseline. El cost ordinari és una estimació per període. Els camps d'imports futurs total i extraordinari queden buits.

### Regeneració local de MAS-09

Segueix els cinc primers passos de «Regeneració de MAS-09 pel propietari» a continuació. Utilitza el mateix lot i les mateixes acreditacions de T14.6. A **Mostra de desenvolupament**, prem **Descarregar informe de desenvolupament (ZIP)** i desa'l fora del repositori amb un nom nou, per exemple `mas09_desenvolupament_fins_2026-02-28_t147.zip`. Verifica els 71 hashes de referència, el tall del 28/02/2026 i els canvis en `motius_abast_detall_economic`, `subtotals_detall_conciliats` i `import_ordinari_documentat_eur` als perfils PVPC i Naturgy. Compta l'import documentat una sola vegada per document.

### Primer experiment real reduït, a càrrec del propietari

1. Obre PowerShell al repositori i inicia la pantalla local.

   ```powershell
   Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
   & 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -B -m streamlit run diagnostic_models_explicatius.py --server.address 127.0.0.1
   ```

2. Carrega el JSON de **Descarregar factures estructurades (JSON)**, el CSV local original de moviments amb `Any;Mes;Dia;Tipus;Categoria;Concepte;Import` i el ZIP de desenvolupament MAS-09 regenerat. Selecciona els exports privats de desenvolupament, fins al 28/02/2026. Comprova l'enllaç documental a SRC-01 i EXP-17.
3. A **Comparació conjunta de les quatre configuracions**, marca **Activa el candidat ordinari experimental (PVPC i gas)**. A **Interval d'orígens T15**, selecciona del **2025-11-01** al **2026-01-01**. Posa **Horitzó màxim T15 (mesos)** a **3**, **Mode d'execució** a **Intermedi**, **Màxim d'orígens** a **3** i **Pressupost temporal (segons)** a **300**.
4. Marca l'autorització per desar el checkpoint local i prem **Executa quatre escenaris amb control T15**. El pressupost de 300 segons es comparteix entre els quatre escenaris i es comprova entre orígens. L'origen en curs pot acabar després del límit. Copia l'`experiment_id` de **T15-PROGRESS** i descarrega el ZIP que correspongui a l'estat de l'execució.
5. Si es talla, marca **Reprendre l'experiment identificat a continuació**, enganxa l'ID a **ID d'experiment (necessari per reprendre)** i prem el mateix botó amb les mateixes fonts, mode, orígens, horitzó i activació. El checkpoint valida fonts, codi i configuració. Els checkpoints de versions anteriors queden fora de la identitat d'aquesta versió. Revisa primer EXP-22-ORD i els dos CSV ordinaris. Mantén els ZIP i els checkpoints fora del repositori.

## FIN-B06-T14.5 — Absència documental i cost ordinari

El candidat experimental de `models_cost_ordinari.py` prioritza PVPC d'Energía XXI i gas bimestral de Naturgy. `preparar_context_cost_ordinari()` acredita el perfil a l'origen i recull els ajustos històrics. `estimar_cost_ordinari_asof()` rep el consum físic i els dies de facturació. El provider compartit l'ofereix amb `incloure_candidat_ordinari=True` i retorna `traçabilitat_cost_ordinari` per període. El camí estricte conserva la seva predicció, fallback i traça. El baseline de pagaments continua sent la referència operativa i el candidat d'aigua roman congelat.

- **PVPC.** El detall pot acreditar els trams amb etiqueta P1/P2/P3 al text de la fórmula o al rètol immediat dins la secció corresponent. Una etiqueta contradictòria o perduda entre seccions es manté ambigua. «Costes de la energía» delimita els trams i conserva el seu propi rol. El candidat exigeix quantitats compatibles amb el total físic, subtotals de potència i energia conciliats, potència contractada, preus, bo social, lloguer i bases fiscals justificades. Els trams sense etiqueta o els càrrecs regulats sense assignació inequívoca queden bloquejats encara que l'aritmètica quadri.
- **Gas.** Enllaç documental unívoc amb el consum normalitzat apte i el calendari bimestral. El terme variable i l'impost d'hidrocarburs poden aplicar-se cadascun al total de kWh acreditat. Terme fix, comptador i condicionals recurrents necessiten els seus propis drivers i bases d'IVA verificades. La conversió m³/kWh continua depenent de la normalització acreditada. El predictor físic i el tractament existent de l'estacionalitat es conserven.
- **Tempo Happy.** L'extracció, normalització i reconstrucció històriques continuen disponibles. El predictor físic pot reutilitzar kWh totals i intervals compatibles abans del canvi, amb la mateixa política as-of i criteris d'aptitud. Hores Happy i resta d'hores són agrupacions comercials pròpies. El repartiment P1/P2/P3 i els paràmetres econòmics de PVPC es calculen amb el seu règim. Es deixa fora del desenvolupament operatiu una capa nova de descomptes i liquidacions específica del contracte extingit. Les limitacions històriques de detall i conciliació es mantenen documentades. Una futura comparació del consum amb i sense la sèrie prèvia haurà de comprovar discontinuïtat, períodes, unitats, cobertura i canvis de comportament induïts per la tarifa.
- **Sortides.** La traça diferencia cost ordinari complet, paràmetres i components pendents, i ajustos històrics documentats amb signe, data de disponibilitat segons política i evidència. Els imports futurs extraordinari i total queden buits. L'import ordinari és una estimació de facturació vinculada a un període. El registre econòmic probable prové del calendari. La confirmació bancària requereix evidència del pagament.

Validació sintètica de Codex amb `ferms`. Tanda focal de 116 proves superades i una passada de la suite analítica de 355 proves superades en 19 mòduls. La regressió de gas obté cost ordinari complet amb un ajust extraordinari indeterminat, i la de PVPC el calcula amb P1/P2/P3 identificats i càrrec sobre el consum total distingit. Les variacions amb components necessaris absents o trams ambigus queden bloquejades. Consulteu l'ordre de prova a `WORK_LOG.md`.

### Regeneració de MAS-09 pel propietari

1. Obre PowerShell i arrenca la pantalla **Diagnòstic econòmic massiu de factures**.

   ```powershell
   Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
   & 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -m streamlit run diagnostic_components_economics_batch.py --server.address 127.0.0.1
   ```

2. A **Font de documents**, tria **Google Drive (lectura explícita)**. Introdueix l'ID a **ID de la carpeta arrel de factures**, marca **Confirmo que vull llegir els PDFs d'aquesta carpeta de Drive** i prem **Llegir PDFs de Drive**. Pots carregar el lot complet que reconeix el diagnòstic. Revisa la família de parser per document. Confirma la data d'emissió només quan tinguis evidència, o importa les acreditacions JSON corresponents. L'històric CSV és opcional per a l'auditoria del signe. Prem **Processar lot localment**.
3. A **Abast de l'informe**, revisa **Inventari del lot complet**. MAS-01 compta fitxers, duplicats i documents per mostra. MAS-02 i MAS-07 mostren emissions, classificació i incidències. Comprova l'emissió fins al 28/02/2026 inclòs a `desenvolupament_fins_2026_02`. Març i abril de 2026 i els altres mesos posteriors fora de reserva han de constar fora del tall. Maig–octubre de 2026 són reserva. Els documents amb emissió desconeguda i els errors sense emissió acreditada es revisen a l'inventari complet.
4. Torna a **Mostra de desenvolupament**. MAS-03 a MAS-06 resumeixen cobertura i incidències del subconjunt. MAS-08 mostra les incidències prioritàries. A MAS-09 revisa `estat_documental_component`, `estat_condicional`, `evidencia_condicional`, `classe_economica`, `evidencia_classe_economica`, `estat_abast_detall_economic`, `motius_abast_detall_economic`, `abast_detall_economic` i `subtotals_detall_conciliats`. Comprova `import_ordinari_documentat_eur`, dates, plantilla, trams, origen de l'extracció i duplicats. MAS-10 conserva denominadors per ús i comptatges d'absència per document. MAS-11 vincula les bases, percentatges i quotes dels impostos per tram. SIG-01 dona el denominador auditat i SIG-02/03/04 permeten revisar signe, manca de comparabilitat i casos focalitzats dins el desenvolupament.
5. Prem **Descarregar informe de desenvolupament (ZIP)**. Desa una còpia nova fora del repositori, per exemple `mas09_desenvolupament_fins_2026-02-28_t145_2026-12-10.zip`. Revisa a MAS-09 que totes les files del ZIP pertanyin a la mostra de desenvolupament. El botó global produeix un inventari per a revisió documental del lot complet. Fes servir el ZIP de desenvolupament per a la futura càrrega de MAS-09. Aquesta regeneració acaba amb l'exportació.
6. Per a la validació posterior, conserva el ZIP sencer i les fonts normalitzades privades necessàries per enllaçar cada document físic i econòmic. Cal comptar separadament contractes ordinaris acreditats, previsions ordinàries completes, bloqueigs documentals, físics, tarifaris i fiscals, i ajustos no estimables. Desglossa els recomptes per servei, règim, origen, horitzó, política i R0/R1. Reserva els errors i les comparacions per a una tasca d'avaluació autoritzada.

## FIN-B06-T14.4 — CMP-04 i indicis condicionals documentals

- CMP-04 al lot importa la selecció de text econòmic i manté la preanonimització i el consentiment sobre la versió editada. La regressió AppTest obre el document des de MAS-08, verifica la redacció d'un identificador sintètic i comprova el contingut del text descarregable.
- En Tempo Happy el subtotal «Varios» conserva el rol de resum. Un desglossament explícitament informatiu d'altres càrrecs inclosos en «Varios» i una capçalera informativa sobre la regularització queden fora de l'extracció de càrrecs. El detall del bo social i el comptador es conserva. Un concepte de regularització present sense import continua sent un indici.
- En gas, la capçalera nua «Otros conceptos gas» ja s'ignorava; la variant «Otros conceptos de gas» queda reconeguda amb el mateix criteri. En PVPC, la capçalera de peatges es reconeix com a context dins del detall tarifari. Els trams sense etiqueta suficient mantenen la seva ambigüitat, també quan la suma monetària quadra.
- L'absència queda sense valor numèric. En la fixture de gas el document supera la completesa monetària de CMP-01, però a MAS-09 el condicional continua indeterminat amb evidència `sense_indici_condicional`. Amb una etiqueta substantiva sense import, el motiu és `indici_textual_sense_import_inequivoc`. Un zero explícit conserva el 0 i l'activació. La no-aplicació acreditada requereix una declaració documental i no porta import. Diversos imports sense assignació inequívoca mantenen l'ambigüitat.

### Decisions metodològiques pendents

- Acordar quan es pot acreditar **absència observada en aquella factura**. Cal definir evidència de cobertura del detall, requisits del perfil, traçabilitat i absència de solapaments o ambigüitats. El residual zero només acredita la coincidència de sumes.
- Acordar com es podria utilitzar aquesta absència documental as-of i com tractar la possible recurrència de càrrecs extraordinaris. Les regles predictives vigents continuen exigint evidència admissible per tancar el condicional.
- Acordar quina identificació documental és suficient per assignar els trams PVPC. Cal poder vincular cada tram a un període o rol tarifari inequívoc.

Les reproduccions són sintètiques. Les tres reconstruccions reals són observacions aportades pel propietari i la seva correspondència literal amb les variants assajades queda pendent de validació local.

## FIN-B06-T14.1 — contracte d'exportació MAS-09

- MAS-09 conserva `estat_valor`, `estat_condicional`, `evidencia_condicional` i la procedència estructurada de l'extracció. Les exclusions explícites porten evidència i un import buit. El silenci documental i l'ambigüitat mantenen el condicional indeterminat. El zero explícit conserva el valor 0.
- El provider fa la selecció contractual amb l'auditoria as-of, que conserva l'evidència sense import. La selecció aplica els mateixos filtres temporals, documentals i de duplicats que la mostra econòmica. Els ZIP legacy continuen subjectes al perfil i als estats que es poden acreditar.
- Les files informatives sense tram que s'afegeixen al contracte mantenen els criteris d'elegibilitat de MAS-10. MAS-11 continua vinculant base, taxa i quota per document, tram i impost.
- Tres regressions amb PDFs sintètics en memòria recorren el lot, l'exportació ZIP, la importació i el provider. Tempo Happy i gas bimestral donen imports explicatius. El PVPC sintètic amb trams sense etiqueta suficient continua bloquejat. Les proves cobreixen zeros explícits, absències, ambigüitats, duplicats, legacy i la separació entre emissió aproximada i disponibilitat acreditada.

### Regeneració local pel propietari

Procediment històric de T14.1. La secció de T14.5 descriu el flux actual per al lot complet.

1. Prepara una selecció privada de PDFs amb **data d'emissió fins al 28/02/2026 inclòs**. Fes la selecció per data d'emissió acreditada, encara que el període facturat sigui anterior. Exclou documents amb emissió desconeguda, posteriors al tall i tota la reserva maig–octubre de 2026.
2. Des del repositori, obre el diagnòstic massiu amb PowerShell.

   ```powershell
   Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
   & 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -m streamlit run diagnostic_components_economics_batch.py --server.address 127.0.0.1
   ```

3. A **Selecciona PDFs de companyies energètiques**, carrega només la selecció privada. Revisa la família de parser per document. Confirma manualment una data d'emissió només si disposes d'evidència del document. Prem **Processar lot localment**.
4. Comprova a MAS-02 i MAS-07 les emissions, les mostres temporals i els errors. La mostra dels documents processats ha de ser `desenvolupament_fins_2026_02`. Si hi ha un document fora de mostra, corregeix la selecció i processa el lot de nou abans de descarregar.
5. Prem **Descarregar informe global (ZIP)** i desa `diagnostic_massiu_factures.zip` fora del repositori. Comprova a l'entrada `MAS-09_*.csv` els camps nous i conserva el ZIP sencer per a la càrrega MAS-09 a EXP-21. Aquesta regeneració acaba amb l'exportació.

## Estat acreditat

- El baseline de pagaments consolidat continua sent la referència operativa.
- El candidat explicatiu d'aigua és experimental i congelat provisionalment. El responsable metodològic ha validat els CSV reals nous d'EXP-12/14 amb retards 0 i 1: traça funcional sense diferències monetàries; cap selecció de model ni ajust de paràmetres.
- La infraestructura de components i els extractors laterals d'Endesa/Naturgy continuen exploratoris. EXP-22/23 s'executen només després d'una acció local explícita. El propietari comunica 0 prediccions explicatives pures avaluades en els quatre escenaris reals i que totes les prediccions del candidat avaluades són fallback del baseline; no se'n pot concloure el rendiment.
- Codex ha validat sintèticament el recorregut integrat per Tempo Happy, PVPC i gas bimestral: calendari, consum físic, components, bases fiscals, import mensual, outcome posterior i comparació aparellada amb baseline. No és una validació real ni una selecció de model.
- El diagnòstic d'aptitud física comunicat pel propietari indica 38/54 documents elèctrics vinculats unívocament i aptes, i 7/30 documents de gas aptes, 22 sense aptitud i 1 ambigu. EXP-04 continua amb disponibilitat acreditada 0/112; emissió aproximada 99/112.
- `amount_after_label()` conserva el signe ASCII/Unicode del valor etiquetat i CMP-04 permet revisar localment el text extret per pàgina. Aquestes correccions tenen regressions sintètiques; no equivalen a validar plantilles reals.
- Codex no ha consultat PDFs, DATA, CSV reals, Sheets, Drive ni secrets i no ha executat Streamlit ni backtesting real.

## Arquitectura i fitxers rellevants

- `normalitzacio_moviments.py`, `conciliacio_economica.py`, `historic_pagaments.py`: normalització, correccions manuals traçables i sèries de pagaments.
- `prediccio_pagaments.py`, `backtesting_pagaments.py`, `incertesa_pagaments.py`: baseline, avaluació temporal i marges empírics.
- `normalitzacio.py`, `invoice_reader.py`: contractes documentals, consums i parsers consolidats. No canviar els parsers consolidats per validar els prototips laterals.
- `models_explicatius.py`: aptitud física/econòmica/temporal i reconstrucció conservadora de components.
- `calendari_explicatiu.py`: calendari estimat de períodes de facturació i càrrec probable.
- `backtesting_explicatiu.py`: rolling-origin del candidat i diagnòstics per origen.
- `integracio_models_explicatius.py`: validador de fonts, política as-of, provider experimental de calendari/consum/import i enllaç documental unívoc que conserva també `data_carrec` i la seva procedència.
- `models_components_energia_gas.py`, `backtesting_components_explicatius.py`: candidats purs experimentals d'electricitat/gas i adaptador de T08 sobre el motor existent.
- `diagnostic_components_batch.py`, `diagnostic_models_explicatius.py`: MAS-09/MAS-10/MAS-11 i EXP-01–EXP-23; els darrers diagnòstics només utilitzen CSV estructurats carregats localment.
- `components_economics.py`, `diagnostic_components_economics.py`: extracció lateral estructurada i diagnòstic local de components.
- `diagnostic_models_explicatius.py`: informes EXP-01–EXP-23, dades injectades localment, retard i rang d'orígens configurables.
- Proves específiques: `test_models_explicatius.py`, `test_calendari_explicatiu.py`, `test_backtesting_explicatiu.py`, `test_components_economics.py`, `test_models_components_energia_gas.py`, `test_backtesting_components_explicatius.py`, `test_integracio_models_explicatius.py`; proves de baseline i de fases anteriors són suites separades.

## Decisions metodològiques vigents

- Separar completesa del registre, representativitat i aptitud predictiva. No canviar els criteris d'ocupació dels models de consum existents.
- Tallar totes les fonts a cada origen; cap informació posterior pot entrar en estimacions d'aquell origen. La mostra reservada maig–octubre de 2026 no s'utilitza per ajustar candidats.
- Conservar absències com a absències, i no convertir un document absent en import zero sense una política de completesa acreditada.
- Una factura emesa sense moviment és només un possible pendent; no és un impagament confirmat. Un pendent sense data de registre estimable no rep una data inventada ni bloqueja altres períodes.
- No emprar valors absoluts per fer entrar imports negatius vàlids en entrenament recurrent. No confondre estimació documental, cost de consum i pagament bancari.
- Els components només formen un total quan tots els components requerits són disponibles i passen els mínims. No inferir tarifes contractuals a partir d'un cost efectiu.
- Les taules de diagnòstic tenen IDs estables, exportacions compactes i reutilitzen resultats ja calculats; els filtres visuals no han de repetir el backtest.

## Tasques completades i defectes resolts

- Construcció inicial del contracte explicatiu, diagnòstics d'aptitud i primer candidat d'aigua; candidat encara experimental.
- Correcció de la inferència de fase del calendari mensual i dels inicis que cauen a la frontera del període; s'evita saltar el primer període bimestral quan encara és en curs.
- Correcció del primer lead econòmic: es projecten també, amb predictors as-of, els mesos previs a l'origen necessaris per completar un període que ja havia començat. Els pendents passats no es desplacen al futur.
- EXP-12 prioritza el primer lead no disponible i permet exportació completa; EXP-14 prioritza períodes recents; EXP-15 separa potencials/elegibles/disponibles/aparellats; EXP-16 resumeix motius, zeros estructurals i cobertura perquè un MAE zero sense càrrecs no sembli bon rendiment.
- Afegits extractors laterals per components d'Endesa/Naturgy i càrrega manual de PDF en memòria; no es desa ni es mostra el text complet. No són parsers consolidats ni s'ha acreditat cobertura de plantilles reals.
- FIN-B06-T05: corregit `amount_after_label()` perquè el signe formi part del token numèric capturat i es normalitzin signes menys/més Unicode abans de la conversió europea; els quatre callers d'Endesa/Naturgy tenen regressions sintètiques. L'import original no s'absolutitza.
- FIN-B06-T12: CMP-04 mostra text extret per pàgina, entrada normalitzada/compactada del parser consolidat i representació lateral. L'anonimització és conservadora i editable; només es pot descarregar text revisat amb confirmació explícita. No es desa text en fitxers persistents ni logs.
- Corregida la traçabilitat d'EXP-14: la pantalla combinava el calendari cru (abans del càlcul de consum/components/import candidat) amb resultats d'EXP-11. El backtest ara transporta la traça retornada pel candidat i l'uneix al calendari unívocament per servei/origen/període/mes de registre; no recalcula ni modifica prediccions. EXP-12/14 mostren recompte global i presentat, i ofereixen descàrrega íntegra no truncada.
- CMP-03 afegeix context econòmic mínim amb cues, tokens numèrics/unitats i coordenades relatives PyMuPDF, més firma opaca de plantilla i data d'emissió explícita. Una sola exportació CSV conté CMP-01/02/03 de totes les mostres. Les unitats de preu diferencien EUR/kWh de kWh; es separen import, subtotal/base imposable, percentatge, quantitat i factor. Zero explícit, absència, ambigüitat i no-aplicabilitat acreditada són estats diferents. Repeticions d'un mateix component i famílies Happy/resta vs P1/P2/P3 superposades no s'agreguen silenciosament.
- L'auditoria temporal estàtica confirma filtre documental as-of per la política, tall dels moviments segons retard i mes complet, final de desenvolupament a febrer de 2026 i exclusió de la reserva maig–octubre de 2026 de candidats/outcomes. No s'ha reexecutat l'avaluació real des de Codex.

## Resultats sintètics i reals

**Sintètics / proves Codex d'aquesta tasca:** proves focals finals en quatre fitxers: **53 passed, 1 warning** (AnyIO). Suite analítica pura explícita de 14 fitxers, excloent pantalles Streamlit i `app_next`: **218 passed, 2 warnings** (AnyIO i API antiga de PyMuPDF/`fitz`). No comparar aquests totals amb suites històriques de composició diferent. Una primera llista incorrecta va incloure quatre scripts de pantalla Streamlit i va fallar en la col·lecció per claus `session_state` absents; no va començar cap cas de prova. La suite final correcta sí que va completar tots els tests.

**Reals / comunicats pel responsable metodològic (configuració 32 orígens, 12 horitzons, `emissio_aproximada`, final 2026-02-28):** EXP-10/11/15/16 són textualment idèntics als informes anteriors per retard. EXP-12 conté 1.536 files, 384 d'aigua, en ambdós retards; EXP-14, 224 files amb retard 0 i 228 amb retard 1. Dels 306 casos d'aigua avaluables, R0 té 174 prediccions disponibles (84 imports projectats, 90 zeros estructurals) i R1 162 (78 imports projectats, 84 zeros estructurals). Totes les prediccions disponibles coincideixen exactament amb l'import de registre EXP-14: diferència màxima 0 €, sense prediccions disponibles no aparellades ni claus origen-horitzó duplicades entre files amb horitzó informat. L'origen 2025-10-01, període 2025-09-05–2025-11-04, registre 2025-11: consum 5,053967 m³; import estimat 40,943671 €, real 43,31 €. R0 té 132 absències per mínim de factures aptes; R1 les mateixes 132 i 12 per calendari sense evidència suficient. MAE mensual global aparellat (horitzons agrupats): baseline/candidat R0 2,251063/2,042556 € i R1 2,361296/1,920710 €. Aquests casos no són observacions independents; les mètriques no seleccionen el candidat.

**Evidència real d'extractors comunicada pel propietari:** quatre PDFs (DOC-001/002 Naturgy, DOC-003/004 Endesa). CMP-01: Naturgy DOC-001/002 sense total/component monetari; Endesa DOC-003 reconstrucció parcial 8,27 €, DOC-004 total 76,70 € sense reconstrucció completa. Només DOC-001 (emissió 2023-02-10) és acreditat dins del tall de desenvolupament; DOC-002 és posterior al tall i DOC-003/004 no tenen data d'emissió identificada. Cap document queda reconstruït completament. El context de DOC-001 reportat inclou total -29,63 €, base -28,04 €, IVA 5% sobre -28,04 € amb quota -1,40 €, i fila d'hidrocarburs -434 kWh × 0,002340 EUR/kWh = -1,01 €. CMP-02 no n'havia extret aquests valors i l'havia classificat ordinari. Codex no ha vist els PDFs; aquests valors només motiven regressions sintètiques i no una adaptació de plantilla no acreditada.

## Limitacions pendents

- La verificació real d'EXP-12/14 tanca la correcció funcional i de traçabilitat, no la validesa predictiva: 90/84 zeros estructurals i mètriques aparellades per horitzons no independents impedeixen tractar-la com a validació general de rendiment.
- La manca de prediccions positives o d'import disponible limita les mètriques; zero estructural no equival a bon rendiment.
- Els components elèctrics i de gas no tenen prou cobertura estructurada per a un candidat complet. Només DOC-001 és temporalment apte per a ajustos; cal validar CMP-03 amb un conjunt representatiu datat dins del desenvolupament. Codex no ha vist PDFs ni verificat els resultats reals comunicats.
- EXP-09 reporta una regularització Naturgy de +29,63 € i CMP-03 reporta -29,63 € per DOC-001. No s'ha verificat que siguin el mateix document; parser, hash/identificadors i signe documental s'han de contrastar localment abans d'interpretar-ho com a canvi de signe.
- Les dates de registre i les correspondències documentals no acrediten per si soles pagaments bancaris; els marges d'incertesa anteriors tampoc no són garantia de cobertura futura.

## Continuïtat de l'experimentació documental de Serveis

1. El propietari pot regenerar el ZIP de desenvolupament amb el lot complet i comprovar els camps de T14.5.
2. En una tasca posterior, quantificar la cobertura real amb una execució reduïda que conservi la política temporal i R0/R1. Mantenir l'avaluació ordinària separada de les comparacions de totals i registre. El baseline de pagaments continua sent la referència operativa.

## Criteris d'acceptació

- Informes de retard 0 i 1 comparteixen tall, rang d'orígens i horitzons; la diferència de retard és explícita i no hi ha filtració temporal.
- La cobertura es mostra junt amb cada mètrica; no es presenta un model de zeros estructurals com a candidat complet.
- Es documenten els motius de no disponibilitat del primer lead i dels casos pendents, sense ajustar mínims per millorar mètriques.
- Els PDFs triats cobreixen plantilles representatives i el resum estructurat permet validar etiquetes, unitats, components i totals sense modificar imports extrets ni parsers consolidats.
- Totes les proves analítiques afectades passen; suites d'`app_next` i transversals s'informen per separat.

## Restriccions i fitxers protegits

No executar `visavis_v8.py`, Streamlit o ingesta sense autorització explícita. No consultar DATA, Sheets, Drive ni secrets des de Codex. No usar la reserva maig–octubre de 2026 per ajustar models. No modificar models de consum ni parsers consolidats (`prediccio_consum.py`, `invoice_reader.py`) per validar extractors laterals, excepte autorització focal explícita com FIN-B06-T05. No tocar fitxers del bloc 7 sense tasca `FIN-B07-Txx` i coordinació explícita. Preservar sempre els canvis locals acumulats.

## 2026-12-08 — FIN-B06-T06/T07/T08/T14: candidats experimentals d'electricitat/gas

- **Canvis analítics additius:** `models_components_energia_gas.py` incorpora enllaç físic per identificador/hash unívoc, projecció de rols fiscals per document+tram+impost, filtratge as-of, estimació de consum per període amb la normalització/predictors existents i candidats purs per electricitat/gas. `backtesting_components_explicatius.py` reutilitza el motor rolling-origin vigent i produeix mètriques individuals, comparacions aparellades (model pur i amb fallback) i errors acumulats 3/6/12. No s'han alterat el candidat d'aigua, els baselines ni els predictors consolidats.
- **Contracte de candidats:** règim (Tempo Happy/PVPC) i companyia es mantenen separats; les tarifes només es comparen amb unitats coincidents. Potència diària/anual requereix dies, kW i divisor anual documental; tarifa variable requereix unitat de quantitat futura explícita. No es barregen trams amb taxes diferents si no hi ha distribució futura. Base, percentatge i quota fiscals s'associen per tram i impost; impostos amb taxes diferents entre trams d'un document no es projecten sense distribució. Els totals només es publiquen quan tots els components requerits són estimables. Els parcials no es presenten com a totals i el fallback és separat i identificat. Pagament confirmat sempre fals.
- **Temps:** `acreditada` només accepta `data_disponibilitat`; `emissio_aproximada` usa explícitament emissió com a proxy. El retard 0/1 continua sent la política del motor per als mesos de moviments complets; no és una tercera política d'emissió. Es conserva el tall 2026-02-28 i maig–octubre de 2026 queda reservat. No s'usen valors de documents posteriors, impostos futurs observats ni imports futurs.
- **Consum físic:** l'enllaç no emparella per import ni proximitat temporal. Requereix clau documental unívoca, servei/companyia compatibles, període vàlid, unitat i quantitat normalitzada vàlides, i l'estat d'aptitud específic del model existent. Duplicats exclosos no són aptes. No es converteixen m³/kWh. La projecció per període conserva els mesos iniciats abans de l'origen i demana cobertura dels mesos necessaris.
- **Resultats reals comunicats pel propietari, no verificats per Codex:** ZIP amb 85 PDFs, 84 documents únics, un duplicat i cap error; 84 dates d'emissió, totes amb etiqueta PDF; 24/24 dates PVPC; 81 totals identificats, 40 coincidències monetàries, 41 diferències i 3 no comparables; 42 documents amb conjunts de paràmetres complets segons l'informe metodològic —no necessàriament amb components econòmics complets— i 84 reconstruccions parcials/no concloents; residual absolut 471,55 €. MAS-09 té 3.870 files i MAS-10 542. Distribució: 71 documents de desenvolupament, 9 de reserva maig–octubre 2026 i 4 post-tall/fora de reserva; cap sense data d'emissió. Ordinaris de desenvolupament: 28 Tempo Happy, 14 PVPC i 22 Gas. Cobertura comunicada: PVPC 14/14 en potència, P1/P2/P3, energia, comptador/auxiliars i fiscalitat; Tempo (28) 26/28 en potència, 28/28 Happy, 26/28 resta, 28/28 comptador i fiscalitat; Gas (22) 16/22 terme fix, 13/22 variable, 20/22 hidrocarburs, 20/22 comptador i 22/22 fiscalitat. Són recomptes documentals, no aptitud predictiva.
- **Validació de Codex:** proves focals `test_models_components_energia_gas.py test_backtesting_components_explicatius.py test_diagnostic_components_batch.py test_backtesting_explicatiu.py`: **55 passed, 2 warnings**. La suite analítica explícita (15 mòduls previs + els dos mòduls nous, 17 en total): **296 passed, 2 warnings en 134,56 s**. Warnings coneguts: AnyIO i importació antiga de PyMuPDF. No inclou `app_next` ni scripts Streamlit. AST correcte en 8 fitxers Python; `git diff --check` i l'escàner de whitespace dels fitxers afectats no troben errors.
- **Limitacions pendents:** MAS-09 no acredita dates històriques de disponibilitat ni vigències tarifàries per a tots els components. Els informes reals comunicats pel propietari encara no contenen cap predicció explicativa pura avaluada; les sortides observades del candidat són fallback baseline. Les proves sintètiques acrediten la possibilitat del recorregut complet quan hi ha evidència suficient, no la disponibilitat de drivers reals. No s'ha seleccionat cap model guanyador ni utilitzat la reserva. El candidat d'aigua continua experimental/congelat i el baseline operatiu.
- **Tasca següent:** el propietari pot reutilitzar les fonts locals ja carregades a `diagnostic_models_explicatius.py` i executar una vegada el botó conjunt `acreditada/emissio aproximada × R0/R1`; revisar EXP-22/23 per servei i període i descarregar el ZIP identificat per escenari. No cal afegir PDFs ni repetir ingesta si les fonts continuen vigents. Això és validació local, no prova de pagaments ni selecció de model.
- **Criteris d'acceptació:** cada estimació futura ha de conservar component/unitat/tram/procedència, dates d'origen i política; total complet només si tots els components necessaris són disponibles; fallback separat; parelles sobre idèntics servei/origen/mes/lead/real/política; cobertura i errors mostrats al costat de les mètriques; cap mostra reservada en ajust; cap data de pagament presentada com confirmada.

## 2026-12-08 — FIN-B06-T06/T07/T08/T14: integració temporal i EXP-22/23

- **Arquitectura implementada:** `integracio_models_explicatius.py` valida els esquemes de factures, moviments i MAS-09; deriva el consum físic des de factures estructurades en memòria; aplica filtres documentals as-of i separa aquests escenaris dels retards R0/R1 dels moviments. `diagnostic_models_explicatius.py` reutilitza les càrregues locals existents i només executa EXP-22/23 després d'una acció explícita. Els resultats es conserven en memòria per empremta de les fonts i configuració. No hi ha ingesta externa automàtica.
- **Traçabilitat i no-fuita:** EXP-22 registra dates màximes conegudes separadament per factures, components MAS-09, consum i moviments, amb procedència; reporta també comptatges de registres exclosos as-of. Les factures de calendari només s'enriqueixen amb imports per clau estable vàlida, única als dos costats; no hi ha merge many-to-many ni multiplicació de files. La informació posterior a l'origen queda fora dels predictors; orígens i objectius són de desenvolupament fins a 2026-02-28, i la reserva maig–octubre de 2026 no s'utilitza.
- **EXP-22/23 i límit actual:** el provider deriva calendari i consum per període a cada origen, però manté absent l'import explicatiu quan bases fiscals, quantitats futures o assignació de components no són unívoques. El fallback disponible s'etiqueta com a baseline; el model explicatiu pur i el baseline es reporten per separat. EXP-23 afegeix causes de no disponibilitat i fallback, mètriques individuals/aparellades i acumulats 3/6/12. No és selecció de guanyadors ni confirmació de pagaments.
- **Proves de Codex:** focal de cinc mòduls `test_models_components_energia_gas.py`, `test_backtesting_components_explicatius.py`, `test_diagnostic_components_batch.py`, `test_backtesting_explicatiu.py` i `test_integracio_models_explicatius.py`: **62 passed, 2 warnings**. Suite analítica explícita dels 17 mòduls previs més la prova nova (**18 mòduls**): **303 passed, 2 warnings in 159.45s**; les focals hi són incloses, sense `app_next` ni scripts Streamlit. Warnings coneguts d'AnyIO/pytest i PyMuPDF/`fitz`. Codex no ha executat Streamlit, backtesting amb dades reals, ni consultat PDFs, DATA, Drive, Sheets o secrets.
- **Correcció de context de l'auditoria:** la xifra de **42 documents** comunicada a l'informe metodològic correspon a conjunts de paràmetres complets; no s'ha d'interpretar com 42 documents amb tots els components econòmics complets.
- **Validació local exacta:** des de `test_invoice_reader.py`, descarregar «Descarregar factures estructurades (JSON)»; seleccionar també un CSV local dels moviments originals amb `Any;Mes;Dia;Tipus;Categoria;Concepte;Import` i el ZIP `diagnostic_massiu_factures(2).zip` amb un únic `MAS-09_*.csv`. Després executar `& 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -B -m streamlit run diagnostic_models_explicatius.py`; els `session_state` d'una aplicació Streamlit independent no es comparteixen, així que cal carregar els fitxers a aquesta pantalla. Revisar SRC-01/EXP-17–21, escenari i retard, prémer «Executa una passada T06/T07 de desenvolupament» i descarregar l'informe. La càrrega és local: no inicia Drive/Sheets ni modifica les fonts.

## Actualització FIN-B06-T05 / FIN-B06-T12 (2026-12-06)

- **Signe documental:** `amount_after_label()` captura el signe dins del token numèric i normalitza variants Unicode abans de convertir decimals europeus. Cinc proves focals cobreixen valors positius/negatius, separadors de milers, espais, els dos callers d'Endesa i els callers principal/de reserva de Naturgy, propagació a normalització/AE i conciliació.
- **CMP-04:** la pantalla ofereix consulta per pàgina del text extret, text normalitzat i compactat del parser consolidat i representació lateral. L'anonimització automàtica és revisable i no garantida; l'exportació exigeix confirmació de revisió i conté només el text editat. No s'ha executat la pantalla ni s'han llegit PDFs reals.
- **Proves de Codex d'aquesta tasca:** focal de 3 fitxers: **5 passed, 2 warnings**; suite analítica explícita dels 14 mòduls indicats a WORK_LOG: **229 passed, 2 warnings** en 109,01 s. Els warnings són AnyIO i l'API antiga de PyMuPDF. El total inclou les regressions focals; no inclou pantalles Streamlit ni `app_next`.
- **Límit i següent pas:** Codex només ha utilitzat fixtures sintètiques. El propietari ha de revisar CMP-04 amb PDFs representatius i verificar manualment els textos anonimitzats abans d'exportar. La correcció del signe no determina si un negatiu és abonament ni acredita una causa documental.

## Actualització FIN-B06-T04/T05 / FIN-B06-T12 (2026-12-07)

- **CMP-04:** l'identificador anònim deriva del fingerprint del PDF, no de la posició a la llista; les claus de família, emissora, edició i confirmació també depenen del fingerprint. L'ID s'usa de manera coherent a CMP-01/02/03/04 i a les exportacions. Es distingeixen grup/parser, servei, comercialitzadora emissora i plantilla. La data accepta `Fecha emisión factura` i `Fecha de emisión` amb separadors `/`, `.` o `-`.
- **Representació i incidència CMP-02:** comprovació estàtica i fixture confirmen que `normalize_text()` preserva salts i €; `compact_text()` col·lapsa espais/salts. CMP-02 rebia el text amb línies, però l'extractor només cercava import a la mateixa línia. Ara associa etiqueta i import només en línies consecutives/adjacents quan l'import monetari és únic, i registra aquesta procedència.
- **Extracció comptable:** fixtures sintètiques reproduïbles cobreixen Naturgy rectificativa i Endesa Tempo Happy. Se separen resum i detall, es conserven trams de consum amb quantitat/preu/import i procedència, les ocurrències addicionals de lloguer/resto s'afegeixen, i les dues representacions comercials/tarifàries d'electricitat no es barregen. Lectures físiques zero, peatges informatius, base, percentatges i subtotals no es sumen com a components facturats. L'absència de terme fix continua nul·la.
- **Temps i evidència:** només DOC-001 i DOC-003 alimenten fixtures detallades d'extracció, amb dates dins el tall. DOC-002/004 no s'han usat per ajustar regles monetàries; el document PVPC rep identificació genèrica de plantilla per firma, no una regla component-specific. DOC-005 sense data roman no apte per a ajust temporal.
- **Validació de Codex:** `test_components_economics.py`: **22 passed, 2 warnings**; suite analítica explícita de 14 mòduls: **233 passed, 2 warnings** (AnyIO i PyMuPDF) en 127,99 s; inclou les proves focals. Sintaxi AST correcta i `git diff --check` sense errors.
- **Pendent:** FIN-B06-T13 queda registrada com a auditoria històrica del signe, encara no executada. Cal confirmar fitxer/hash d'EXP-09 i DOC-001 abans d'atribuir la coincidència observada a una pèrdua de signe. No s'ha modificat l'històric, conciliació, baseline ni cap dada real.

## Actualització FIN-B06-T04/T05 / FIN-B06-T12 — contracte de components (2026-12-07)

- **Validació real comunicada pel responsable metodològic:** export de 668 files (CMP-01: 7, CMP-02: 333, CMP-03: 328). La Naturgy rectificativa del 10/02/2023 reconstrueix -29,63 € amb 5 components; Endesa Tempo Happy del 12/03/2024 reconstrueix 47,64 € amb 10 components. Les dues van quedar `parcial_no_concloent`, amb 15 i 17 absències/ambigüitats genèriques respectivament i cap repetició ambigua. Aquest recompte era global a les definicions, no un contracte de plantilla.
- **Naturgy ordinària:** mostra real comunicada, emissió 15/02/2026, període 04/12/2025–05/02/2026, 64 dies, total 19,75 €. Fixture sintètica derivada només dels imports/etiquetes aportats: terme fix 8,27 €, trams 2,48 € + 4,00 €, hidrocarburs 0,35 €, lloguer 1,22 € i IVA 3,43 €. Total reconstruït 19,75 €, diferència 0 €. La regla contextual exigeix dies, tarifa diària i un import adjacents, amb comprovació aritmètica a cèntims.
- **Completesa:** CMP-01 informa requisits i condicionals per a Naturgy gas ordinari, Naturgy rectificativa i Endesa Tempo Happy només. Separa components absents, ambigus, no aplicables acreditats i zeros explícits. La suma coincident no declara complet el document si resten condicionals o ambigüitats sense resoldre. Els perfils desconeguts romanen sense contracte identificat. Completesa monetària i disponibilitat de quantitats/tarifes/dies per a modelització es mostren separadament.
- **Classificació i diagnòstic:** la naturalesa i causa documentals es fan coherents a nivell de document, preservant columnes amb l'evidència local per pàgina. CMP-02 exposa valors estructurats de quantitat, unitat, tarifa, unitat de tarifa, dies i procedència. CMP-04 conserva etiquetes econòmiques i amplia redacció de referències contractuals/comptador; continua requerint revisió manual.
- **Codex:** 27 proves de `test_components_economics.py` i 238 proves de la suite analítica explícita de 14 mòduls, amb 2 warnings coneguts (AnyIO i PyMuPDF). Inclou la fixture Naturgy ordinària. Cap PDF real ni la pantalla Streamlit s'han executat o consultat per Codex.
- **Següent pas:** el propietari valida la mostra Naturgy ordinària a CMP-01/02/03 amb PDF local i revisa labels/quantitats/tarifes i anonimització CMP-04. Els valors i classificacions reals de les dues mostres i el nou recompte per plantilla encara s'han de confirmar després d'actualitzar l'extracció. La data d'emissió Energia XXI continua pendent; no s'han usat els seus patrons. FIN-B06-T13 continua fora d'aquesta tasca i pendent.

## FIN-B06-T04 / FIN-B06-T12 — Energia XXI PVPC (2026-12-07)

- **Abast:** s'afegeix un perfil lateral `plantilla-energia-xxi-pvpc` a `components_economics.py`, sense tocar parser consolidat, conciliació, imports d'origen, baseline ni models. El perfil separa P1/P3 i trams sense etiqueta, conserva tarifes/unitats, divisor anual literal, dies, factors, quantitats i procedència; no infereix P2 només per suma de kWh.
- **Data i mostra:** el propietari ha confirmat manualment la data d'emissió 2026-01-27 del document `DOC-AB1F9454AFB30D628F609BCA`; el parser no l'extreu ni la codifica. El helper només aplica una data ISO entrada explícitament i la marca `confirmada_manual`. El càrrec documental 2026-02-03 no acredita pagament bancari. Codex no ha accedit al PDF ni a dades reals; les proves usen un fixture sintètic basat en el resum i detall facilitats pel propietari.
- **Resultat sintètic:** els components es reconstrueixen a 32,17 € amb residual total 0,00 €. El fixture preserva les files anuals de potència i les files d'energia separades, 76,95 kWh, cost d'energia sense tarifa unitària inventada, bo social, comptador i components fiscals. Els dos trams sense etiqueta continuen condicionals/ambigus, per tant la coincidència monetària no declara completa la reconstrucció per contracte ni apta la plantilla per modelització sense revisió.
- **Discrepància aritmètica oberta:** `4,600 × 27,704413 × 19 / 365` dona aproximadament 6,63387862 €, mentre l'import literal proporcionat és 6,64 €. Es preserva 6,64 €, es registra una diferència calculada d'aproximadament 0,00612138 € i `diferencia_revisable`; no s'ajusta la tolerància ni s'introdueix el residual com a component. El total documental encara quadra perquè la reconstrucció usa els imports literals.
- **Correcció de contracte:** validacions aritmètiques positives dels càrrecs diaris ja no es marquen com a ambigüitat. Les files de resum no fan perdre paràmetres que sí consten al detall. Les etiquetes fiscals explícites no són ambigüitats. L'estat d'ambigüitat queda per a trams sense etiqueta; la discrepància de fórmula es conserva al camp aritmètic separat.
- **Diagnòstic:** CMP-02 exposa dimensions, tarifes, dies/divisor, factors i validació aritmètica; CMP-04 preserva les etiquetes econòmiques i la data manual amb procedència explícita. No s'ha executat Streamlit ni s'han exportat textos.
- **Proves de Codex:** `test_components_economics.py`: **29 passed, 2 warnings**. La suite analítica explícita de 14 mòduls: **240 passed, 2 warnings** en 283,41 s; els dos tests PVPC són inclosos. Warnings coneguts: AnyIO i API antiga de PyMuPDF. No inclou proves d'app_next ni scripts Streamlit.
- **Pendent:** validació local del propietari amb el PDF Energia XXI, revisant trams sense etiqueta i discrepància aritmètica 6,64 €. Els resultats sintètics no acrediten la correcció del PDF ni el comportament amb altres períodes/divisors. FIN-B06-T13 no s'ha iniciat.

## 2026-12-07 — FIN-B06-T04/T05 / FIN-B06-T12/T13/T14: robustesa final dels diagnòstics

- **Correccions:** s'amplia l'extracció lateral de dates d'emissió explícites a català/castellà i formes abreujades, sense deduir dates de càrrec. Els encapçalaments genèrics «Otros conceptos gas» no són evidència d'altres càrrecs activats; els condicionals indeterminats continuen identificats i no es converteixen en zero. `_build_tables()` tolera esquemes antics incomplets sense modificar el DataFrame rebut. El diagnòstic individual reutilitza els bytes PDF ja carregats, i SIG-04 separa import històric, import normalitzat i import econòmic signat per correspondència unívoca de hash.
- **Diagnòstics:** MAS-03 estratifica servei, plantilla, naturalesa i període; MAS-04 separa residual documental únic de magnituds de fórmules no additives; MAS-05 presenta denominadors i cobertura per component/paràmetre; MAS-06 conserva cada discrepància i reconciliació de recompte/magnitud; MAS-08 identifica causes/impactes de la mostra de desenvolupament i proposa una selecció petita representativa. SIG-04 tracta els quatre documents històrics focalitzats. CMP-04 continua local, revisable i separat de l'exportació massiva.
- **Regressions de Codex:** dates explícites, condicionals PVPC/Naturgy, dades manuals per fingerprint, esquemes antics, discrepàncies no deduplicades, imports històrics separats, processament parcial, exportació privada i selecció representativa. Focal: **54 passed, 2 warnings**. Suite analítica explícita (14 mòduls + diagnòstic massiu): **265 passed, 2 warnings**, inclou la focal; no inclou `app_next` ni proves transversals addicionals. Warnings coneguts d'AnyIO i PyMuPDF.
- **Evidència real comunicada pel propietari, no verificada per Codex:** 85 fitxers PDF, 84 documents únics, un duplicat i cap error de processament; 54 elèctrics i 30 de gas. 81 totals identificats, 3 ambigus, 39 coincidències monetàries i 42 diferències; 43 documents amb components exigibles complets, 27 conjunts de paràmetres complets i 23 amb ambdues condicions; 84/84 continuen parcials i no concloents. Hi ha 24 dates PVPC absents i 29/30 dates Tempo i 30/30 Naturgy identificades. Aquestes dades no són validació independent de Codex.
- **Signe retrospectiu reportat:** 84 documents auditats, 54 comparables, 30 no comparables (Tempo Happy) i 4 canvis de signe; agregat comunicat +183,25 € abans i −183,25 € després (diferència −366,50 €). El vincle amb registres històrics o pagaments no queda provat sense identitat documental unívoca.
- **Limitacions i ordre local:** Codex no ha llegit PDFs/CSV reals, DATA, Drive, Sheets ni secrets, i no ha executat Streamlit ni el processament massiu. No s'han ajustat regles amb dades fora del tall, reserva o dates no acreditades; cap candidat elèctric/de gas ni d'aigua s'ha seleccionat. Ordre local: `& 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe' -B -m streamlit run diagnostic_components_economics_batch.py`; seleccionar font expressament i iniciar el processament manualment.

## 2026-12-07 — FIN-B06-T04/T05 / FIN-B06-T13/T14: correcció focal i preparació T06/T07

- **Segona auditoria real comunicada pel propietari:** els 84 documents únics dels dos ZIP coincideixen per `hash_pdf`; dates acreditades 59→60; dates PVPC 0/24→0/24; coincidències monetàries 39→39; components exigibles complets 43→43; paràmetres complets 27→27; coincidència+paràmetres 23→23; reconstruccions completes 0→0; residual absolut 477,38→477,38 €. MAS-04/MAS-06 corregits, MAS-05 fiscal incorporat, MAS-08/SIG-04 incorporats i evidència rectificativa SIG corregida. Són millores de diagnòstic, no de reconstrucció monetària dels extractors.
- **Data PVPC:** el parser consolidat `parse_endesa()` captura `emitida el <DATE_PATTERN>` a partir del text compactat. El lot massiu no crida aquest parser ni reutilitza `data_emissio`: llegeix pàgines amb PyMuPDF i la seva pròpia `metadades_cmp03()`. Aquesta lateral reconeixia `Factura emitida el`, però no l'etiqueta nua `emitida el`; per això la data es perdia abans del document/MAS-02, no en la normalització ni l'exportació. Afegida aquesta forma explícita i una regressió d'extrem a extrem. El 0/24 real encara requereix una prova focal amb el PDF PVPC concret.
- **Acreditació manual:** els JSON es serialitzen/validen per fingerprint SHA-256 complet; el diagnòstic massiu els importa i els passa a `processar_lot_documents()`. Una regressió verifica transferència i persistència del valor fins a MAS-02 i les files de components, sense codificar cap data del document al parser.
- **Fiscalitat PVPC:** l'extractor ja separava base, tipus i quota del fixture acreditat (impost: 24,54 €, 5,1126963%, 1,25 €; IVA: 26,59 €, 21%, 5,58 €). La causa de la inconsistència fiscal de MAS-05 era el còmput genèric: bases/percentatges d'impost i IVA s'oferien com a paràmetres de tots els components. Ara les relacions són específiques d'`impost_electric` i `iva`, vinculades per `tram_id`, conservat durant el pas cap al DataFrame. Regressió comprova valors, grups i cobertura a MAS-05.
- **Condicionals:** la fixture Naturgy ordinària pot quedar completa perquè el perfil de plantilla té els components requerits presents i l'encapçalament genèric d'altres conceptes no activa un càrrec. Els recomptes reals 26/26, 4/4, 24/24 i 29/30 no inclouen les línies d'evidència (`evidencia_condicional`, `observacions`, `linia_origen`, `tram_id`); no permeten distingir capçalera genèrica, càrrec real absent o ambigüitat. Es preserven com a pendents, sense relaxar requisits. Mostra local mínima: un Naturgy ordinari pendent, un Naturgy rectificatiu pendent, el PVPC acreditat `DOC-AB1F9454AFB30D628F609BCA` amb els seus trams sense etiqueta i un Tempo Happy pendent, tots dins del tall de desenvolupament.
- **T13:** es considera completada la detecció dins l'abast reportat: 4 canvis Naturgy amb evidència rectificativa; els 30 no comparables són Tempo Happy via `parse_endesa_legacy`, fora de la ruta regex revisada. SIG-04 no conté imports històrics/normalitzats/conciliats per als quatre casos; cal una exportació local de només quatre files, vinculada per `hash_pdf`, amb `import_total`, `import_total_normalitzat` i `import_economic_signat_conciliat`. El contrast no valida pagaments bancaris.
- **Preparació FIN-B06-T06/T07 (disseny, no implementat):** MAS-09 hauria de donar una fila per document/component/tram, estat d'aptitud i motiu, camps físics/econòmics, unitats, règim tarifari, vigència, data/procedència, disponibilitat real a l'origen, naturalesa, duplicat/solapament i confiança/procedència. Separar aptitud de potència elèctrica, energia elèctrica, terme fix de gas, terme variable de gas, comptador/altres costos fixos, fiscalitat i reconstrucció de factura completa. Un component fiable pot usar-se tot i que la factura global sigui parcial; sense timestamp de disponibilitat històrica acreditat, una factura antiga carregada avui no és automàticament disponible en un origen de backtest. Quantitats de documents rectificatius no es tracten com consum físic. No s'ha ajustat ni seleccionat cap candidat elèctric/de gas.
- **Proves de Codex:** focal `test_components_economics.py test_diagnostic_components_batch.py`: **57 passed, 2 warnings**. Suite analítica explícita de 15 mòduls: **268 passed, 2 warnings in 128.75s**, inclou la focal. Avisos coneguts d'AnyIO i PyMuPDF. No s'han llegit PDFs/CSV reals, DATA/Drive/Sheets/secrets ni s'ha executat Streamlit; sense operacions Git d'escriptura.

## 2026-12-08 — FIN-B06-T04/T05 / FIN-B06-T14: regressió Naturgy, fiscalitat PVPC i errors parcials

- **Regressió Naturgy:** les fixtures sintètiques de desenvolupament `NATURGY_RECTIFICATIVE_SYNTHETIC` i `NATURGY_ORDINARY_SYNTHETIC`, inclosa la variant d'abril de 2026, s'han passat pel punt d'entrada complet `processar_lot_documents()`. Resultats: −29,63 €, 19,75 € i 19,99 €, sense errors. Per tant, les fixtures disponibles no reprodueixen els tres `ValueError` del lot real comunicats pel propietari; no s'han canviat patrons Naturgy ni s'atribueix una causa especulativa. El signe rectificatiu sintètic es manté.
- **Traçabilitat MAS-07:** els errors parcials ara conserven fase, tipus d'excepció, mòdul, funció, línia, codi de causa segur i una seqüència de frames limitada a noms de mòdul/funció/línia. No s'emmagatzemen missatges d'excepció ni rutes; el detall tècnic queda consultable localment a MAS-07 i l'estat continua sent `error`. SIG-04 separa `no_carregat`, `carregat_amb_error` i `processat`. MAS-04 usa el denominador de documents carregats per errors i el de processats per incidències estructurals; el total heterogeni no mostra percentatge.
- **PVPC fiscal:** regressió sintètica amb les etiquetes i valors en línies separades demostra la causa del zero a MAS-05: el reconeixement previ exigia la base, tipus i quota d'impost elèctric en una mateixa línia i no associava les continuacions fiscals multilínia. L'extractor lateral ara uneix únicament les continuacions explícites `Impuesto electricidad` / `IVA normal` quan hi ha evidència numèrica suficient. Base, percentatge i quota conserven `tram_id` comú i arriben al DataFrame de lot i MAS-05. El fixture verifica 24,54 €/5,1126963%/1,25 € i 26,59 €/21%/5,58 €. No s'ha consultat el PDF real ni la reserva.
- **Proves de Codex:** focal `test_components_economics.py test_diagnostic_components_batch.py`: **61 passed, 2 warnings**. Suite analítica explícita de 15 mòduls: **272 passed, 2 warnings in 331.11s**; inclou les proves focals i no inclou `app_next`. Warnings d'AnyIO i API antiga de PyMuPDF.
- **Validació local pendent:** el propietari pot tornar a processar explícitament el mateix lot de desenvolupament i revisar MAS-07 per als tres IDs Naturgy; la nova traça ha de donar fase, mòdul, funció i línia. Revisar també MAS-02 i MAS-05 per als quatre valors fiscals del PVPC. Codex no ha executat Streamlit ni ha accedit a cap PDF real, DATA, Drive, Sheets o secret.

## 2026-12-08 — FIN-B06-T05/T14: correcció d'encaminament de la càrrega manual

- **Causa demostrada:** el lot de càrrega manual es construïa només amb `pdf_bytes` i `source_kind`. La previsualització per a una família automàticament desconeguda triava Endesa com a índex per defecte; la selecció posterior es guardava a `selected_company_by_hash` però no s'aplicava als elements que rebia `processar_lot_documents()`. Per això els tres PDFs amb «Gas & Power» arribaven sense companyia, quedaven com a família desconeguda i fallaven a la validació de família abans del parser. Les fixtures anteriors passaven perquè cridaven el processador directament amb `companyia="Naturgy"`, evitant tot el flux de càrrega/manual-selector.
- **Correcció:** el selector per document comença ara en «Detecció automàtica» i no assigna Endesa quan la detecció no és concloent. Un adaptador pur aplica la selecció corresponent al fingerprint a una còpia del document, amb procedència `seleccio_manual`; les dades Drive conserven `metadades_drive`, i l'absència de selecció manual permet mantenir la detecció automàtica. La selecció UI té una clau nova per evitar valors Endesa/Naturgy antics de la sessió.
- **Semàntica:** `companyia_grup`/família parser, servei i comercialitzadora emissora es mostren separadament, amb origen i evidència categòrics segurs. «Gas & Power» es conserva com a emissora però, sense selecció o evidència de família, no força Naturgy ni servei Gas; la família indeterminada roman revisable i el motiu arriba a MAS-07. No es modifica cap parser consolidat ni es pressuposa que tot el gas sigui Naturgy.
- **Regressions:** lot mixt Endesa/Naturgy amb detecció Endesa automàtica i seleccions manuals separades, Naturgy ordinària/rectificativa, emissora Gas & Power, família desconeguda, absència de mutació de l'entrada i diferència de procedència manual/Drive. AppTest amb càrrega PDF sintètica confirma que el widget presenta l'opció automàtica per defecte i accepta Naturgy per document.
- **Proves de Codex:** focal `test_components_economics.py test_diagnostic_components_batch.py`: **64 passed, 2 warnings**. Suite analítica explícita de 15 mòduls: **275 passed, 2 warnings in 110.08s**, inclou les focals i no `app_next`. Warnings coneguts d'AnyIO i PyMuPDF. Cap font real/externa consultada; sense servidor Streamlit.
- **Limitació:** les tres factures reals només es poden revalidar localment pel propietari. Cal tornar a seleccionar el ZIP, mantenir l'opció automàtica o triar Naturgy independentment per a cada document i comprovar que desapareixen els tres errors i que servei/emissora es mostren coherents.

## 2026-12-07 — FIN-B06-T04/T05 / FIN-B06-T12/T13/T14: robustesa, auditoria del signe i diagnòstic massiu

- **Robustesa residual dels components:** `components_economics.py` separa l'ambigüitat efectiva de les observacions informatives, exposa `estat_condicional` i `evidencia_condicional`, i manté diferenciats extracció, valor, procedència i validació aritmètica. Les condicions de regularització, abonament, descompte, altres càrrecs i interessos poden quedar activades, no activades, indeterminades o no aplicables amb evidència. Trams PVPC sense etiqueta són condicionals i ambigus quan s'extreuen, no requisits universals quan no apareixen. Imports absents no es transformen en zero; total documental ambigu/no identificat exigeix revisió de la reconstrucció i no queda apte per modelització sense advertiment.
- **CMP-04:** la data d'emissió i les metadades del document es mostren juntes al control manual. Les claus d'estat es vinculen al SHA-256 complet del PDF i són úniques per document, sense codificar dates concretes.
- **FIN-B06-T13:** `diagnostic_components_batch.py` compara en memòria la captura antiga sense signe amb l'estratègia corregida, per etiqueta i document. L'import històric es compara separadament i només si el hash coincideix de manera unívoca. No altera històrics ni prova pagaments bancaris.
- **FIN-B06-T14:** diagnòstic local independent en `diagnostic_components_economics_batch.py`; admet selecció manual, carpeta local i font Drive explícita de només lectura, sense haver executat cap font. Conserva IDs estables, hash, companyia/servei/emissora, plantilla, naturalesa, causa, data i classificació temporal; manté duplicats i errors parcials per fitxer. MAS-01…MAS-07 i SIG-01…SIG-03 són exportables com a CSV separats més resum Markdown en ZIP. Les taules inclouen denominadors, cobertures, freqüències i magnituds; els totals sense evidència no es presenten com a residu zero. No s'exporten text PDF ni tokens CMP-03 indiscriminadament.
- **Incidències PVPC preservades:** els imports 6,64 € i 0,74 € continuen literalment conservats i les diferències de fórmula queden revisables; no s'han alterat toleràncies. La fila `Costes de la energía` amb import a la línia següent s'associa per context limitat, sense usar el residual com a extracció. Les bases i percentatges fiscals s'exposen separats de les quotes.
- **Dades comunicades pel propietari, no verificades per Codex:** exportació de 690 files (CMP-01: 7; CMP-02: 347; CMP-03: 336). Quatre de sis documents amb total identificat coincidiren monetàriament; tres de quatre mostres de desenvolupament coincidien. La mostra Naturgy del 28/04/2026 és evidència inicial de generalització, no validació cega. Resultats reportats: Naturgy rectificativa -29,63/-29,63 €, Naturgy ordinària 19,75/19,75 €, Endesa Tempo Happy 47,64/47,64 €, PVPC 22,47/32,17 €, Naturgy abril 19,99/19,99 €, Energia XXI post-tall 37,40/76,70 €; document compost Endesa 69,04 € reconstruïts amb total ambigu. No s'usen dades fora del tall per ajustar regles.
- **Data manual:** el CSV reportava 27/01/2026 al document `DOC-CF592102078CBBB0E4C3DA6A` (total ambigu), mentre el propietari indica que correspon al PVPC `DOC-AB1F9454AFB30D628F609BCA` (32,17 €). La interfície mostra ID, companyia i total al costat del control, i vincula l'edició al fingerprint. No s'ha conclòs que fos un defecte del codi ni s'ha carregat el CSV per Codex.
- **Proves de Codex:** focals `test_components_economics.py test_diagnostic_components_batch.py`: 40 passades, 2 warnings. Suite analítica explícita: 251 passades, 2 warnings en 229,16 s; inclou 14 mòduls analítics i `test_diagnostic_components_batch.py`, però no `app_next`. Warnings: API pytest d'AnyIO i importació antiga de PyMuPDF. AST de sis fitxers Python correcte. No s'ha executat Streamlit ni el processament massiu real; no s'han obert PDFs, DATA, Drive, Sheets o secrets.
- **Següent pas:** el propietari pot executar localment el diagnòstic massiu amb PDFs representatius, primer comprovant IDs, dates, totals i privacitat, i després revisar els casos marcats. L'evidència sintètica i els CSV descrits pel propietari no acrediten l'extracció de PDFs ni conciliació bancària.

## 2026-12-08 — FIN-B06-T06/T07 i FIN-B06-T14: MAS-09/MAS-10 i preparació predictiva

- **Validació focal comunicada pel responsable metodològic (no consultada per Codex):** el lot `diagnostic_7_3_factures.zip` contenia 7 PDFs/7 documents processats, 0 errors, 7 dates d'emissió acreditades, 6 totals identificats i 5 coincidències monetàries. Resultats: Naturgy rectificativa -29,63/-29,63 €, Naturgy ordinària febrer 19,75/19,75 €, Naturgy ordinària abril 19,99/19,99 €, Tempo Happy 47,64/47,64 €, PVPC gener 32,17/32,17 €, PVPC octubre 37,40/76,70 € i document compost amb 69,04 € reconstruïts i total ambigu. Naturgy requerí selecció manual; els quatre documents d'electricitat, detecció automàtica. Sis documents amb components i paràmetres complets, cinc amb coincidència i paràmetres complets; tots continuen `parcial_no_concloent`. És evidència del propietari, no una verificació de Codex.
- **Canvis de Codex:** MAS-09 afegeix detall per document/component/tram, import amb signe, quantitat/unitat, tarifa, dies/divisor, camps fiscals, procedència, validesa, ambigüitat, aritmètica, duplicació, naturalesa/causa i estat temporal. Classifica potència elèctrica, energia, terme fix/variable de gas, auxiliars, fiscalitat i total de factura; cada ús té un estat/motiu propi. MAS-10 resumeix servei, règim, component, ús i mostra amb denominadors explícits per documents i trams, extracció, paràmetres, aptitud documental/temporal/física, revisió i duplicats exclosos. Les taules s'integren a la pantalla de lot i al ZIP existent; cap text lliure del PDF s'exporta.
- **Semàntica d'aptitud:** `apte_documentalment` no afirma aptitud temporal. La disponibilitat històrica només es dona per acreditada si existeix data i procedència; fins i tot llavors MAS-09 deixa pendent la comparació amb un origen de backtest concret. Sense origen, no hi ha aptitud predictiva temporal confirmada. Emissió no és disponibilitat; no s'aplica proxy aproximat. Rectificatives/abonaments no entren automàticament a la mostra ordinària i se'n conserven els imports negatius. Els totals ambigus impedeixen validar l'import final complet, però no invaliden indiscriminadament els components.
- **Integració física pendent:** el procés de lot no rep l'històric normalitzat de consums. Una quantitat kWh de tarifa no acredita consum físic. MAS-09 deixa pendent l'enllaç amb la font vigent, que conserva unitat, companyia/servei, períodes semioberts, cobertura, solapaments, duplicats, lectures reals/estimades i ocupació; no crea cap normalització paral·lela. Sense interval i enllaç acreditats, no es marca aptitud física.
- **Proposta T06/T07:** electricitat: potència/fixos, energia per període tarifari, cost variable, modalitat PVPC/Tempo, fiscalitat i auxiliars. Gas: terme fix, consum físic estacional, terme variable, hidrocarburs, comptador i fiscalitat. Només mantenir constants tarifes/vigències acreditades i disponibles a l'origen; estimar components amb historial suficient dins del desenvolupament; representar canvis futurs/desconeguts com escenaris. Mostres petites: fallback transparent al baseline o a l'últim/mediana vàlids segons el component. No es seleccionen guanyadors ni s'ajusten hiperparàmetres; la reserva queda fora de selecció.
- **Proves de Codex:** focal `test_components_economics.py test_diagnostic_components_batch.py`: **67 passed, 2 warnings**. Suite analítica explícita de 15 mòduls: **278 passed, 2 warnings in 110.58s**, inclou la focal; no inclou `app_next` ni suites transversals addicionals. Warnings coneguts d'AnyIO i PyMuPDF. No s'han consultat PDFs/CSV reals, DATA, Drive, Sheets o secrets, ni s'ha executat Streamlit.

## 2026-12-09 — FIN-B06-T06/T07/T08: activació sintètica i validació del flux predictiu

- **Correccions del recorregut as-of:** la mostra explicativa preserva `duplicat_exclos` i `consum_valid`, necessaris quan el predictor reutilitza el constructor físic consolidat. L'enriquiment unívoc del calendari transporta ara també `data_carrec` i `origen_data_carrec_prevista`; abans, es perdien abans de generar esdeveniments i el selector conservador de Gas no podia establir correspondències temporals. No es canvien el constructor físic, les regles de conciliació ni l'algoritme dels baselines.
- **Separació del calendari i aptitud física:** la regressió confirma que factures ordinàries vàlides poden aportar cadència encara que `aptitud_fisica` sigui falsa. El calendari no afirma que el consum sigui estimable ni que hi hagi un pagament confirmat.
- **Proves sintètiques positives de Codex:** Tempo Happy, PVPC i Gas bimestral passen per la mateixa integració provider→rolling-origin. Cadascun genera consum físic finit, règim/contracte disponible, components i bases fiscals, import documental i mes de registre; s'incorpora un moviment real sintètic posterior, es compara sobre una parella comuna i el candidat pur és diferent del baseline, sense fallback. No s'ha ajustat amb cap dada real ni amb la reserva.
- **Regressions afegides:** camps de càrrec i procedència només es copien amb clau documental unívoca; dos períodes al mateix mes s'agreguen només si tots dos són complets; el consum físic zero vàlid es conserva; candidats només de zeros estructurals queden identificats; els quatre escenaris `acreditada/emissio_aproximada × R0/R1` s'executen i s'exporten amb identificadors estables sense mutar les fonts.
- **Resultats reals comunicats pel propietari (no verificats per Codex):** SRC-01: 112 factures, 5.566 moviments, 3.870 files MAS-09 i 112 registres de consum derivat, amb fonts compatibles. EXP-17: Electricitat 54 documents, 38 unívocs i físicament aptes; Gas 30 documents únics, 7 aptes, 22 no aptes i 1 ambigu. EXP-04: disponibilitat acreditada 0/112, emissió aproximada 99/112. CFG-01: 32 orígens mensuals de 2023-07 a 2026-02, horitzons 1–12, tall de desenvolupament 2026-02-28; reserva 2026-05–10 exclosa.
- **Resultats reals EXP-23 comunicats pel propietari:** 306 casos potencials per servei. Electricitat: 210 baseline avaluats R0 i 198 R1. Gas: 234 baseline avaluats R0 i 222 R1. En els quatre escenaris hi ha 0 prediccions explicatives pures avaluades; totes les prediccions del candidat efectivament avaluades corresponen al fallback baseline. No es pot concloure si els candidats milloren o empitjoren el baseline.
- **Proves de Codex:** focals noves: proves integrades, agregació mensual, càrrec/procedència, consum zero, quatre escenaris/export i zero estructural, totes superades. Suite analítica explícita dels 18 mòduls: **316 passed, 2 warnings en 869,69 s**. Warnings d'AnyIO/pytest i API antiga de PyMuPDF (`fitz`). La suite inclou les regressions focals; no inclou `app_next`, Streamlit ni cap validació amb fonts reals. No s'han consultat PDFs, DATA, Drive, Sheets o secrets.
- **Estat i limitacions:** no hi ha model explicatiu seleccionat. Les dades reals no han produït cap predicció explicativa pura; les causes concretes per factura s'han de revisar a EXP-22/23 localment. La disponibilitat 0/112 sota política acreditada i l'aptitud de només 7 documents de gas limiten les inferències. Les fixtures sintètiques acrediten que el flux pot arribar a un resultat quan té evidència suficient, no que les dades carregades la tinguin. El baseline continua operatiu i el candidat d'aigua congelat.

## 2026-12-09 — FIN-B06-T08: robustesa de l'execució conjunta i Arrow

- **ArrowError reproduït sintèticament:** la taula de presentació rebia columnes objecte amb `Timestamp`, text i nuls, en particular `data_origen`. Ara `arrow_compatible_presentation_copy()` adapta únicament aquestes columnes en una còpia per a Streamlit; les dates parsejables passen a datetime homogeni, les altres columnes mixtes es converteixen a string, i els DataFrames analítics originals conserven tipus, nuls i precisió numèrica.
- **TypeError de l'execució real:** el propietari només havia rebut el nom del tipus. El `except` de la pantalla descartava el missatge i la traça, de manera que no hi ha evidència suficient per atribuir-li una causa interna concreta. L'orquestrador ara captura cada escenari separadament i registra fase, tipus, mòdul base, funció, línia i codi de causa segur; no desa el missatge privat ni la ruta.
- Si un escenari falla, els altres tres continuen, la taula resum usa només els resultats disponibles i el ZIP es pot descarregar igualment. El manifest identifica escenaris completats/fallits i inclou diagnòstic categòric segur. No cal repetir l'experiment per exportar els resultats parcials.
- **Proves de Codex:** `test_backtesting_components_explicatius.py`: **6 passed**; inclou Arrow, dades buides/no buides, una fallada aïllada i exportació parcial, així com conservació dels tests previs. AppTest sintètic de renderització local de la pantalla: **1 passed**. No s'ha reproduït el TypeError original perquè no es tenen dades reals ni traça; una futura execució local identificarà l'origen exacte si persisteix.
- AppTest acaba amb un `PermissionError` de neteja d'un directori temporal del runner, després del resum exitós. No afecta el codi ni el resultat del test. No s'ha executat el botó de quatre escenaris amb dades reals.

## 2026-12-09 — FIN-B06-T08: investigació del TypeError d'emissió aproximada

- **Pandas local:** l'entorn `ferms` té pandas **3.0.3**. `Block.coerce_to_target_dtype` és el frame de dependència que comunica un upcast invàlid quan el dtype del bloc no admet el valor assignat. El missatge del propietari no incloïa el valor rebutjat ni el frame de crida del projecte; per tant, no acredita per si sol la columna ni la instrucció causant.
- **Reproducció sintètica del recorregut:** s'han carregat factures JSON, moviments CSV i un ZIP MAS-09 sintètics amb els loaders locals, absència de disponibilitat i una regularització; després s'han executat preparació i les quatre configuracions amb el provider diagnòstic. Les quatre completen. No es reprodueix el TypeError del ZIP real ni s'han aplicat canvis especulatius de dtype o de càlcul.
- **Traçabilitat segura:** el registre d'error de cada escenari ara conserva els frames del projecte (mòdul base, funció i línia), l'últim mòdul intern de dependència, escenari, fase inferida, servei/origen si són valors categòrics i dates segures, política, retard i codi de causa. No desa missatges d'excepció, valors de cel·la, identificadors ni rutes locals. La mateixa traça forma part del manifest del ZIP parcial existent.
- **Regressions de Codex:** 7 proves de `test_backtesting_components_explicatius.py` superades, incloent importació sintètica JSON/CSV/MAS-09, execució dels quatre escenaris, comparació dels baselines per política, i TypeError reproduïble d'upcast pandas per verificar que el manifest identifica `blocks.py` sense exposar el valor. Les 3 regressions integrals positives Tempo Happy, PVPC i Gas bimestral: superades. AppTest sintètic de renderització: 1 passada; el procés va reportar `PermissionError` només durant la neteja automàtica del directori temporal després del codi d'èxit 0.
- **Abast i límit:** només s'ha ajustat la traça/orquestració i les proves; no s'han tocat fórmules, estimadors, baselines, calendari, aptitud temporal o dades externes. El defecte real queda pendent d'identificar fins que una execució local amb les mateixes fonts aporti els frames de projecte; la suite analítica completa no s'ha repetit.

## 2026-12-09 — FIN-B06-T08: dtype del calendari i esquema EXP-22 estable

- **TypeError de l'enriquiment:** la línia comunicada (732) assignava valors documentals amb `.at` a columnes del calendari ja existents. Amb pandas 3.0.3, una columna objectiu `float64` buida que rep `NaT` —cas possible quan el calendari conté només nuls i la data documental també manca— reprodueix `TypeError: Invalid value 'NaT' for dtype 'float64'`. També es reprodueixen incompatibilitats per Timestamp o text en columnes d'un dtype incompatible. El codi normalitza ara, sobre la còpia del calendari, imports a `Float64`, dates a datetime, i procedència/naturalesa a `string`; l'assignació converteix cada valor a aquest contracte. Imports negatius, dates absents, ordre i nombre de files es conserven.
- **Límit de l'evidència real:** la traça del ZIP identifica la funció i la línia, però no inclou el valor ni el dtype de la columna concreta. Per tant, el mecanisme d'assignació incompatible queda reproduït i corregit de manera estructural, però no s'afirma que `data_disponibilitat` —usada com a exemple sintètic— fos la columna exacta que va fallar en aquella execució real. La funció no té una branca especial per règim tarifari; regressions sintètiques preserven tant Tempo Happy com PVPC en la transició.
- **KeyError EXP-22:** `traçabilitat_candidat` pot incloure registres diagnòstics sense camps de predicció futura. La pantalla n'agregava directament `consum_previst` i `import_factura_estimat_eur`, que podien faltar. S'ha establert `assegurar_esquema_exp22_trace()` amb dtypes anul·lables i absències reals (sense zeros imputats), aplicada a resultats nous, cachés antics, concatenació i exportació. `resumir_aptitud_exp22()` compta períodes, consums i imports disponibles; no suma ni interpreta els absents com a zero. ZIPs parcials mantenen els EXP-22 disponibles i no creen un CSV de traça buit per escenaris fallits sense dades.
- **Regressions de Codex:** `test_integracio_models_explicatius.py`: **18 passed, 1 warning**; `test_backtesting_components_explicatius.py`: **10 passed, 1 warning**; AppTest focal a `test_app_next.py`: **1 passed, 32 deselected, 1 warning**. Les proves inclouen l'error pandas reproduït, la transició Tempo/PVPC, esquema buit/diagnòstic/complet, absència de valors, exportació parcial i renderització Streamlit des de dades sintètiques en session state. El runner d'AppTest va retornar exit code 0 i després va mostrar `PermissionError` en netejar un directori temporal.
- **Abast:** no s'han consultat dades reals/PDFs/DATA/Drive/Sheets/secrets, no s'ha executat el botó de backtest real ni un servidor Streamlit, i no s'ha repetit la suite analítica completa de 18 mòduls. La identificació de la columna precisa del ZIP real continua requerint una nova execució local amb la traça millorada.

## 2026-12-09 — FIN-COORD-REC-02: recuperació del mòdul d'integració

- `integracio_models_explicatius.py` s'ha restaurat des del blob complet `53a5ef54b5ec9047370822bb5e2351b805d3a816` (67.980 bytes) i s'hi ha recuperat el pedaç històric de dtypes de `enriquir_calendari_amb_imports_univocs()`. La versió restaurada passa AST/importació i les regressions focalitzades.
- S'han preservat fora del checkout els 60 fitxers locals modificats/no rastrejats, el mòdul buit original i els pedaços de la tasca interrompuda. No s'han reaplicat aquests pedaços ni la correcció recursiva proposada. Els camps EXP-22 nous de les modificacions parcials dels diagnòstics no són tots generats pel provider recuperat.
- **Validació de Codex:** prova de dtype **1 passed**; focals d'integració/backtesting **44 passed**; suite analítica explícita de 18 mòduls **324 passed, 2 warnings**. Els warnings són dependències AnyIO/pytest i PyMuPDF. AppTest era sintètic; el runner va informar després d'un `PermissionError` en netejar directoris temporals, sense canviar el codi d'èxit de pytest.
- **Límit i següent pas:** no s'ha executat backtesting real, Streamlit server ni accedit a PDFs, DATA, Drive, Sheets o secrets. La còpia de seguretat és al mateix disc C:. Revisar els pedaços interromputs en una tasca separada abans d'incorporar-ne qualsevol camp nou al provider.
- L'informe de fonts, hashes, manifest i incerteses és a `docs/RECOVERY_LOG.md`.

## 2026-12-09 — FIN-B06-T06/T07/T08: integració MAS-09 i regressions generades

- **Incompatibilitats reproduïdes:** `_name_set()` no separava la serialització amb `|` usada per camps contractuals; les unitats de preu de MAS-09 podien arribar separades com moneda (`EUR`) i denominador (`kWh`, dies, etc.), mentre el predictor espera una unitat composta; i el productor identifica Tempo/PVPC pel `plantilla_id`, camp absent a la fixture anterior, de manera que el règim arribava com a no identificat. Això causava `contracte_absent` o `regim_tarifari_no_identificat_a_l_origen` sense provar que les dades reals manquessin.
- **Canvis:** `_name_set()` accepta `|`; `adaptar_unitats_mas09_per_model()` normalitza només parelles explícites i conserva la font; s'aplica al selector i a l'estimador. EXP-22 ara informa comptatges as-of de components disponibles/enllaçats/seleccionats/descartats i una causa de bloqueig derivada d'estat, unitats, drivers o paràmetres.
- **Prova representativa:** Tempo Happy, PVPC i Gas bimestral generen MAS-09 amb `_build_mas09_mas10()` del productor, l'exporten a CSV dins ZIP, el carreguen amb `carregar_components_mas09_zip()` i el passen al provider/backtest. Els tres casos obtenen predicció econòmica pura finita, diferent del baseline, i comparació aparellada; els canvis de `plantilla_id` i contracte són explícits als fixtures. No es llegeixen PDFs reals ni dades personals.
- **Proves de Codex:** focals `test_integracio_models_explicatius.py` i `test_backtesting_components_explicatius.py`: **29 passed, 2 warnings**. Suite analítica explícita dels 18 mòduls: **325 passed, 2 warnings en 166,75 s**. Warnings AnyIO/pytest i PyMuPDF. Després del codi d'èxit, el runtime va informar `PermissionError` en netejar un directori temporal; no s'han esborrat caches ni temporals.
- **Limitacions:** no s'ha executat backtesting real ni la pantalla Streamlit. Els resultats sintètics proven el contracte del codi, no la suficiència de MAS-09 real. No s'han seleccionat models; no es relaxen aptitud física, disponibilitat, tall 2026-02-28 ni exclusió de la reserva. Els contractes de gas continuen essent econòmics per servei/companyia i no representen la identificació d'una tarifa comercial.

## 2026-12-10 — FIN-B06-T06/T07/T08: compatibilitat MAS-09 legacy i execució completa interrompuda

- **Causa demostrada:** el ZIP MAS-09 local, després del tall `data_emissio <= 2026-02-28`, conté 3.243 files i no exporta `components_obligatoris_contracte`, `components_condicionals_contracte` ni `estat_valor`. Les fixtures positives prèvies generaven aquestes columnes amb el productor actual i, per tant, no exercitaven l'esquema legacy. El resum `reconstruir_total_des_de_components()` també depèn de `estat_valor`.
- **Correcció local:** quan falta el contracte, el selector reutilitza `reconstruir_total_des_de_components()` només sobre la cohort màxima as-of i obté perfils a partir de plantilla/companyia/naturalesa existents. Només marca zero explícit amb estat d'extracció `extret` i valor numèric exactament zero. No deriva requisits de l'import total ni del consum.
- **Condicionals:** l'export legacy no porta `estat_condicional`; l'absència no prova que descompte, regularització, abonament o altres components no s'apliquessin. Els condicionals indeterminats bloquegen totals complets, romanen visibles a la traça i no es converteixen en zero.
- **Proves de Codex:** les proves focals post-correcció van obtenir **11 passed, 2 warnings en 51,73 s**. La suite analítica explícita dels 18 mòduls va obtenir **328 passed, 2 warnings en 204,99 s**, incloent les regressions legacy i positives Tempo Happy, PVPC i Gas bimestral. Els avisos són coneguts (AnyIO/pytest i PyMuPDF). Després del codi d'èxit, pytest no va poder netejar un directori temporal per `PermissionError`; no s'ha eliminat cap cache o temporal.
- **Reproducció real reduïda (3 orígens):** les quatre combinacions no van tenir excepcions tècniques. `acreditada`: 4 traces sense període projectable per insuficiència de documents elegibles. `emissio_aproximada`: 31 traces, 29 bloquejades per condicionals contractuals indeterminats i 2 sense període registrable al mes objectiu. Cap predicció explicativa pura ni import finit. Aquesta evidència només cobreix els orígens representatius executats.
- **Prova real completa:** l'orquestració dels 32 orígens × quatre escenaris va continuar més de 16 hores sense progrés observable, stdout ni persistència per configuració/origen. PID 22504 (intèrpret Conda `ferms`, inici 2026-12-10 00:28:33) es va aturar expressament el 2026-12-10 a les 16:42:01, després de 16:13:27 de rellotge, 03:38:28 de CPU i amb 91,6 MB de memòria. No es va observar cap resultat o ZIP nou. La validació completa queda **interrompuda per cost computacional**, no superada ni fallida funcionalment; no se'n poden inferir cobertura ni resultats finals.
- **Condicionals:** l'export legacy no porta `estat_condicional`; l'absència no prova que descompte, regularització, abonament o altres components no s'apliquessin. El bloqueig conservador de totals complets és una limitació d'evidència, no un defecte que s'hagi de corregir amb zeros o paràmetres inventats.
- Cap identificador, text PDF, observació personal o fila individual no s'ha incorporat a aquest estat. No s'han triat models, usat reserva, modificat fonts, executat Streamlit ni accedit a serveis externs. El ZIP conjunt no s'ha creat.
- **Següent pas:** validació real local controlada amb fonts que el propietari seleccioni explícitament; començar amb una passada limitada, revisar durada/checkpoint i provar la represa abans de considerar una execució llarga.

## FIN-B06-T15 — optimització i control d'execució del backtesting (2026-12-10)

### T15.1 — benchmark reproduïble

- Afegit `benchmarks/benchmark_fin_b06_t15.py`, que fabrica fixtures només sintètiques de 94 factures, 5.137 moviments i 3.243 files MAS-09. Permet l'esquema actual i el legacy, modes ràpid/intermedi/complet, horitzó/orígens explícits, sortida de progrés sense buffer i perfilat opcional. No llegeix dades locals ni escriu perfils.
- Referència del checkpoint `8685f30028e9a6efda2464fce61514a03c275073`, esquema actual, `emissio_aproximada_R1`, un origen i horitzó 1: **19,861 s wall, 11,375 s CPU, 224,5 MB RSS pic**. El perfilat va durar 60,134 s i va introduir aproximadament 3,03× de sobrecost. Els principals acumulats eren `preparar_moviments_economics` (24,57 s), `construir_historic_pagaments` (14,87 s), `aplicar_correccions_manuals_moviments` (10,70 s) i `generar_candidats_conciliacio` (9,25 s); són acumulats del perfil, no temps exclusius.
- Després de l'optimització, el mateix escenari corrent ha trigat **7,970 s wall i 2,328 s CPU**, amb 229,05 MB RSS pic: aproximadament **2,49× més ràpid** i un **59,9% menys de temps wall**. El perfil separat ha trigat 20,168 s (2,53× sobrecost); la suma ordinari+perfilat, 28,138 s. El perfil actual destaca 7,324 s a `preparar_moviments_economics` (6 crides), 7,204 s a `construir_historic_pagaments` (1) i 3,823 s a `generar_candidats_conciliacio` (3). Les mètriques del perfil no es comparen com a ratios directes quan varia el nombre de crides.
- Esquema actual: les passades d'un origen/horitzó van donar `acreditada_R0` 7,684 s, `acreditada_R1` 8,028 s, `emissio_aproximada_R0` 7,657 s i `emissio_aproximada_R1` 7,870 s. L'última repetició R1 va donar 7,970 s. Electricitat/Gas en aquesta darrera execució van ocupar 0,919/1,206 s de provider; RSS mesurat 229,05 MB. Esquema legacy, mateix volum i R1: 7,731 s, 2,359 s CPU i 223,51 MB. El benchmark actual no va crear processos fills. La RSS és màxima mostrejada amb `psutil`, no un límit de memòria.
- El fixture actual conté 47 perfils de contracte, 6 documents amb components requerits absents i 10 amb condicionals indeterminats; el legacy no porta cap perfil contractual. Cap dels dos benchmarks va generar una predicció econòmica pura. Això és configuració sintètica i no evidencia d'aptitud real.

### T15.2 — optimització seqüencial

- `executar_backtesting_rolling_origin_explicatiu()` talla primer els moviments a desenvolupament; després aplica una sola vegada les correccions manuals i prepara les dates/moviments una sola vegada per passada, en comptes de repetir-ho a cada origen. La conversió del mes de l'històric també es prepara fora del bucle. Les regles d'as-of, retard R0/R1, període prioritari/transició i tall temporal no s'han canviat.
- `construir_driver_provider_diagnostic()` prepara moviments corregits una vegada per provider i limita la caché a 64 entrades. La clau inclou servei, origen, política, horitzó i fingerprint de contingut/esquema del calendari d'entrenament; les altres fonts són còpies tancades de la instància del provider.
- Una comparació sintètica de la funció optimitzada amb l'original llegida del checkpoint 8685f30, sobre dues dates d'origen, ha donat coincidència exacta de les nou taules DataFrame compartides (8 files de detall i 8 de mètriques; aparellades/calendari buides en aquesta fixture). La prova de reprocessament també compara execució completa amb cancel·lació i represa.

### T15.3 — seguiment, límit temporal i checkpoints

- `backtesting_execution.py` implementa modes ràpid (120 s), intermedi (900 s) i complet (1.800 s per defecte, configurable), progrés per escenari/origen, durades i ETA només després de tres observacions, cancel·lació mitjançant `threading.Event` o `KeyboardInterrupt`, i persistència JSON tipada.
- El directori de checkpoint s'ha de passar explícitament i és rebutjat si queda dins del repositori. La pantalla demana consentiment local abans d'escriure. El manifest conté fingerprints SHA-256 de fonts, codi i configuració, versions d'esquema/Python/pandas/NumPy, índexs d'origen complets, durades i integritat de cada fitxer. Cada origen complet s'escriu amb fitxer temporal/fsync/substitució atòmica abans d'emetre el progrés. La represa valida identificador, esquema, fonts, codi, paràmetres, orígens i hash dels resultats.
- El límit de pressupost i l'event de cancel·lació s'avaluen **entre orígens**. Un origen ja iniciat no s'interromp a mitja operació: el temps real pot superar el pressupost fins a acabar l'origen en curs. La UI Streamlit mostra progrés i estats, però no disposa d'un botó interactiu de cancel·lació durant la crida síncrona; l'API permet cancel·lació programàtica i el pressupost continua operatiu. L'execució és seqüencial i no crea processos fills.
- Els ZIPs rebutgen parcials per defecte; l'opt-in de la UI els marca explícitament i diferencia `complete`, `partial`, `not_started` i errors. Els errors d'un escenari no es mostren com a complets ni n'esborren les sortides guardades dels altres; taules buides d'un escenari fallit no s'exporten.

### T15.4 — paral·lelització

- No s'ha implementat ni comparat execució amb 1/2/4 processos. El benchmark és seqüencial i la millora mesurada redueix l'escenari curt de 19,86 s a aproximadament 7,97 s; l'experiment anterior també va observar més del 85% d'ocupació global de RAM. No hi ha evidència que justifiqui multiplicar els DataFrames o afegir processos a Windows/Streamlit. La paral·lelització queda pendent de mesures controlades de recursos si l'execució seqüencial encara és massa llarga.

### T15.5 — regressions i validació

- **Focals Codex:** quatre mòduls `test_backtesting_execution.py`, `test_backtesting_explicatiu.py`, `test_backtesting_components_explicatius.py` i `test_integracio_models_explicatius.py`: **50 passed, 2 warnings en 76,01 s**. Després de l'últim ajust del guard de disc, `test_backtesting_execution.py`: **7 passed, 1 warning en 6,61 s**. Les dues regressions d'exportació/UI i la regressió d'invalidació de caché també han passat en execucions focals.
- **Suite analítica explícita Codex:** els 18 mòduls establerts, sense `app_next` ni scripts de pantalla: **330 passed, 2 warnings en 195,21 s**. Warnings de l'alias AnyIO/pytest i API antiga PyMuPDF/`fitz`. La suite no inclou `test_backtesting_execution.py`; les seves 7 proves van passar separadament a la tanda focal.
- AST correcte en 10 fitxers Python; scanner de whitespace dels tres fitxers nous i `git diff --check` correctes. Es van observar warnings de permisos de lectura en directoris temporals/caches preexistents durant Git; no s'han netejat ni modificat.
- No s'ha executat backtesting real, Streamlit server, ingesta, ni accedit a PDFs, DATA, Drive, Sheets, secrets o la reserva. La passada real completa anterior continua **interrompuda**, no superada ni fallida funcionalment, i no s'ha repetit.

### Estat i següent pas

- Codi i regressions protegits pel checkpoint local `e94cbbb` (`Optimize explainable backtest execution`), sense push. Les modificacions preexistents del bloc 7 romanen locals i fora del checkpoint.
- Proper pas: executar primer una passada local controlada i limitada amb fonts seleccionades explícitament pel propietari, observar el progrés/checkpoints i validar la represa. Considerar la passada completa només després de comprovar durada per origen i disponibilitat real dels components; no seleccionar models ni calibrar incertesa amb els modes reduïts.

## FIN-B06-T15/T15.6 — completades dins l'abast (2026-12-10)

Campanya sintètica supervisada (94 factures, 5.137 moviments, 3.243 components): current H1/H3/H6/H12 7.97/16.24/25.38/31.71 s; legacy 14.55/17.84/22.90/33.34 s. CPU/RSS: current 1.92/224.15, 9.06/224.20, 16.86/224.57, 20.41/224.59; legacy 9.80/223.43, 12.50/223.22, 14.50/223.94, 22.20/224.57. Tres orígens current H3: 39.69 s total, 11.23/11.08/11.42 s per origen. Perfil cProfile afegeix ~3.78× current i ~3.54× legacy. El cost creix amb H perquè períodes/calendaris/prediccions depenen de l'horitzó; es manté a la caché. Sense optimització residual substancial demostrada.

Validació local confirmada pel propietari: 17 passed, 1 warning AnyIO en 112.52 s, amb `test_backtesting_execution.py` (7) i `test_backtesting_components_explicatius.py` (10). Inclou integritat de checkpoints, incompatibilitat de fonts/configuració, cancel·lació cooperativa, represa i exportació després de reprendre. T15 es tanca dins aquest abast, no com a acreditació del backtesting real complet. Limitacions: cancel·lació només entre orígens, Streamlit síncron sense botó de cancel·lació interactiva, sense paral·lelisme, comparació entre ordinadors opcional pendent i rendiment real complet no acreditat.

Següent actuació: regenerar MAS-09 amb l'esquema actual de manera controlada; després fer experimentació real reduïda abans de considerar una execució llarga. Mantenir tall/reserva i no seleccionar models.
