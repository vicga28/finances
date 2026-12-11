# FIN-B06-T18 — Auditoria i disseny predictiu de Lloguer

**Data** 2026-12-11 · **Branca** `feature/forecasting` · **Checkpoint auditat** `3ef3a9dfa4c7873a5ba984ac6e1a05454e860e80`.

T18 obre la fase de Lloguer amb una auditoria estàtica i una proposta de disseny. El primer lliurable funcional proposat és un calendari de càrrecs coneguts, per obligació i mes, amb totals parcials explícits. La primera versió de Serveis queda tancada d'acord amb DEC-054 i amb la primera emissió operativa T11.4 comunicada pel propietari. [Estat del Bloc 6](BLOCK_06_STATUS.md#fin-b06-t114--primera-emissió-operativa-de-serveis)

Les seccions de T18 descriuen l'auditoria i la proposta originals. La primera versió operativa queda tancada a T22. [Configuració i API de T19](#fin-b06-t19--contracte-operatiu) · [Selecció, validació i integració vigents](#fin-b06-t212-i-t22--selecció-i-tancament-operatiu)

## Inventari i diagnòstic

| Estat | Evidència al repositori | Reutilització i límits |
|---|---|---|
| Operatiu per a consulta històrica | `create_lloguer()` agrupa `Fixe/Lloguer` per any, mes i concepte, torna a sumar per mes i calcula la mitjana de l'any i dels darrers dotze totals mensuals observats. `process_dataframe()` agrega per tipus/categoria per formar `bf` i `af` amb una graella de zeros fins al tancament de l'any corrent. | Conservar la classificació i usar els resums per contrastar agregacions històriques. Construir l'històric predictiu des dels moviments individuals, ja que `bf` i `af` perden concepte i detall de dates i poden contenir zeros de farciment. [Aplicació original](../visavis_v8.py) · [Agregació de categoria](../dataframe.py) |
| Implementat per a la paritat històrica del Bloc 7 | `fixed_concept_breakdown()`, `period_concept_series()`, `monthly_concepts()` i els adaptadors de validació cobreixen desglossaments de Fixe i Lloguer. Les proves revisades cobreixen sumes amb signe, absències, agregació per categoria i ordre mensual de Lloguer amb mesos absents. Hi ha graelles de presentació i regles específiques de paritat. | Reutilitzar els casos de prova i contrastar els observats. La paritat visual i les graelles completades tenen una semàntica de presentació. [Domini](../app_next/domain/finance.py) · [Paritat](../app_next/domain/parity.py) · [Proves de resum](../test_app_next.py) · [Proves de validació](../test_app_next_validation.py) · [ANN-CHT-03, ANN-MET-06 i HIS-CHT-03 / RES-07-06](APP_MIGRATION_PLAN.md) |
| Prototip exploratori | `forecast.py` llegeix moviments i crida l'actualització de `bf`/`af`, que pot escriure als fulls auxiliars. El pivot per categoria aplica `fill_value=0`; `asfreq('MS')` també pot introduir mesos sense fila i la sèrie de Lloguer descarta nuls. `forecast_last_value(..., horizon=12)` només hi figura com a crida comentada, sense definició o import localitzat al codi versionat. | L'exploració documenta la intenció i els riscos de la graella. El càlcul futur ha de partir d'una entrada injectada i d'un estat de cobertura explícit. [Prototip](../forecast.py) · [Actualització de fulls](../dataframe.py) |
| Codi heretat de modelatge | `models.py` conté XGBoost amb retards anuals, `TimeSeriesSplit` i dependències de Streamlit. La crida per categoria de `visavis_v8.py` està comentada. | Queda fora de la via predictiva de Lloguer. L'exercici per categoria manca de vigència contractual i de disponibilitat de cada dada a l'origen. [Models heretats](../models.py) · [Aplicació original](../visavis_v8.py) |
| Operatiu per a Serveis | `normalitzacio_moviments.py` conserva originals i deriva dates, imports, estats i referències. `historic_pagaments.py`, `prediccio_pagaments.py`, `backtesting_pagaments.py` i `previsio_serveis.py` operen sobre els quatre serveis canònics amb històric mensual, ocurrència, import condicional i suport temporal. | Reutilitzar parseig d'imports i dates, controls de disponibilitat, patró d'entrades injectades i convenció de totals complets/parcials. La classificació de Serveis i el signe derivat de Fixe a la normalització, que usa l'import absolut, requereixen un adaptador específic abans de tractar devolucions o ajustos de Lloguer. Les finestres i regles de cada servei són específiques. [Normalització](../normalitzacio_moviments.py) · [Històric](../historic_pagaments.py) · [Baselines](../prediccio_pagaments.py) · [Servei operatiu](../previsio_serveis.py) |
| Infraestructura d'avaluació i traça | `backtesting_pagaments.py` genera orígens i calcula mètriques individuals i aparellades. `avaluacio_reserva_serveis.py` separa emissió i puntuació. `incertesa_predictiva.py` conté càlcul de residuals i intervals amb suport temporal. `calibratge_operatiu_serveis.py` limita el calibratge operatiu a la mostra T09 i les sèries de Serveis. `backtesting_execution.py` ofereix seguiment, empremtes i checkpoints. | Adaptar claus, mètriques i esquemes a Lloguer. Compartir les primitives generals quan hi hagi un segon cas d'ús. El calibratge EXP-36 de T09 pertany a Serveis. Reutilitzar la persistència quan el volum de backtest la justifiqui. [Backtesting](../backtesting_pagaments.py) · [Puntuació](../avaluacio_reserva_serveis.py) · [Incertesa](../incertesa_predictiva.py) · [Calibratge operatiu](../calibratge_operatiu_serveis.py) · [Execució](../backtesting_execution.py) |
| Prototips explicatius de Serveis | `prediccio_economia.py` treballa principalment amb imports documentals per període de consum i amb components d'Agbar/Endesa. `calendari_explicatiu.py` projecta factures. `integracio_models_explicatius.py` selecciona evidència de règim i contracte as-of, i `candidats_economics_operatius.py` compara candidats de Serveis. | Reprendre la idea de separar moment d'efecte, disponibilitat, data prevista i registre observat. Els models físics, components de tarifa i heurístiques de facturació tenen un altre objectiu. Els pedaços econòmics MAS-09 interromputs continuen pendents. [Economia](../prediccio_economia.py) · [Calendari](../calendari_explicatiu.py) · [Integració](../integracio_models_explicatius.py) · [Candidats](../candidats_economics_operatius.py) · [Recuperació](RECOVERY_LOG.md) |

### Configuració que ja existeix

- El registre usa `Tipus`, `Categoria`, `Concepte`, `Any`, `Mes`, `Dia` i `Import`. Les categories de Fixe es deriven dels moviments. `plot.py` i els gràfics d'`app_next` fixen l'ordre de cinc etiquetes de Lloguer. Aquest ordre és evidència dels noms que el codi reconeix per presentar-los. L'alta, la baixa, la periodicitat i les quotes futures necessiten una font amb aquesta semàntica. [Agregació](../dataframe.py) · [Ordre original](../plot.py) · [Ordre de paritat](../app_next/parity_charts.py)
- `auth.load_data()` llegeix un full donat pel nom i retorna un DataFrame amb capçaleres. La configuració de `visavis_v8.py` llegeix i escriu `limits` amb `Categoria` i `Limit`, com a límits de despesa d'Oci. `bf`, `af` i `last_row` són productes derivats. L'adaptador de fonts d'`app_next` i el CSV local mostren com injectar dades estructurades. El JSON privat del CLI de Serveis ja representa cobertura, snapshot i correccions datades, i aporta una convenció de metadades temporal. [Lector](../auth.py) · [Configuració original](../visavis_v8.py) · [Fonts injectades](../app_next/services/data_sources.py) · [Format local de Serveis](SERVEIS_OPERATIUS.md#prediccions-futures-amb-fonts-actualitzades)
- Als lectors, esquemes i documents versionats revisats manca un contracte de Lloguer amb obligacions, versions d'import, calendaris i excepcions. L'esquema efectiu de Finances i l'existència d'una font privada amb aquests camps queden per confirmar. També falten una correspondència estable entre moviments i obligacions, una agregació predictiva amb cobertura acreditada i proves contractuals amb canvis i pagaments parcials.

## Estratègia per component

Les correspondències següents són hipòtesis a partir dels cinc rètols de presentació i dels components de l'encàrrec. La classe es determina per cada obligació i tram de vigència segons l'evidència disponible a l'origen.

- **A.** Obligació amb import i calendari contractual coneguts.
- **B.** Despesa recurrent amb quota vigent coneguda i possibilitat de canvi.
- **C.** Despesa amb calendari o periodicitat coneguts i import futur desconegut.
- **D.** Despesa irregular o extraordinària, amb possibilitat de càrrecs puntuals ja aprovats.

| Component | Rètol que cal vincular | Classe i càlcul proposat |
|---|---|---|
| Hipoteca | `EVO Banc` | **A** per a les quotes amb import i dia acreditats. Les quotes actualment vigents amb revisió futura pendent són **B** quan es pressuposa continuïtat fins a la data de revisió coneguda. Amb calendari acreditat i quota futura desconeguda, **C**. Usar el calendari del prestador quan estigui disponible i representar expressament primera/última quota, revisió i cancel·lació. |
| Préstec de reformes | `Reformes` | **A** si hi ha un pla de càrrecs amb dates i imports. Usar la darrera quota explícita i distingir amortització extraordinària o liquidació final. Una obra o factura puntual assignada al mateix rètol seria **D**. |
| Comunitat | `Comunitat veïns` | **B** per la quota aprovada vigent i el seu calendari. Aplicar canvis aprovats a partir de la vigència corresponent. Una derrama acordada amb import i data entra com a extraordinari conegut. Una derrama futura sense decisió queda en blanc o en un escenari explícit. |
| IBI | `Ajuntament de Barcelona` | **A** amb rebut o fraccions conegudes. **C** amb calendari conegut i import pendent. Comparar l'últim cicle ordinari comparable, i una mediana de cicles comparables si hi ha suport. Estimar a nivell de fracció des del calendari acreditat o amb un repartiment explícit disponible a l'origen. Distingir altres càrrecs municipals que comparteixin el rètol. |
| Assegurança | `Seguro hogar` | **A** durant les quotes confirmades, **B** si es projecta la prima vigent mentre se n'espera la revisió, i **C** quan el calendari de renovació és conegut i cal estimar la prima. Respectar la cadència i les fraccions observades o confirmades. |
| Altres conceptes, regularitzacions i devolucions | Qualsevol etiqueta no vinculada o moviments que comparteixin etiqueta | Classificar després d'identificar l'obligació. **D** per als extraordinaris sense pauta. Incorporar-los al calendari si l'import i la data ja es coneixen. Si el compromís és conegut però manquen camps, declarar la mancança. Mantenir les devolucions i correccions amb la seva naturalesa i traça. |

## Contracte de configuració proposat

Una única font autoritativa per camp. Si la configuració existent de Finances ja té un catàleg o termes contractuals, l'adaptador futur reutilitzarà identificadors i camps existents i només afegirà els camps que faltin a la mateixa font. Si la font només documenta moviments i límits, proposar taules contractuals vinculades per identificador al catàleg existent, si n'hi ha. Sense catàleg, la taula d'obligacions manté el vincle amb les etiquetes del registre. El motor rebrà un snapshot normalitzat amb versió d'esquema. Un export privat generat per al CLI podria ser una còpia derivada per a execució i auditoria. Els imports i les referències privades es mantenen a la font privada.

| Entitat | Camps proposats | Semàntica i validació |
|---|---|---|
| Obligació | `id_obligacio`, `tipus`, `categoria`, `concepte`, `classe`, `data_inici`, `data_venciment`, `estat_venciment`, `disponible_des_de`, `ref_font` | Identificador estable en canvis d'etiqueta o quota. `Fixe` i `Lloguer` són la classificació inicial. Diferenciar venciment en data confirmada, obligació indefinida acreditada i venciment desconegut. Si diverses obligacions comparteixen concepte, cal una regla acreditada per assignar els moviments o marcar-los ambigus. Els àlies de registre poden tenir vigència i disponibilitat pròpies. |
| Versió de quota i calendari | `id_versio`, `id_obligacio`, `import_quota`, `moneda`, `periodicitat`, `ancora_calendari`, `primer_pagament`, `ultim_pagament`, `vigent_des_de`, `vigent_fins_exclos`, `disponible_des_de`, `ref_font` | Import decimal per càrrec i moneda explícita. L'àncora fixa dia i fase d'una cadència mensual, trimestral, anual o d'altres múltiples de mesos. Una llista de càrrecs datats permet calendaris pactats no uniformes o fraccionats. Els imports futurs desconeguts són nuls. Els canvis d'import o calendari creen una versió amb vigència pròpia, inclosos els ja anunciats amb efecte futur. |
| Càrrec explícit o excepció | `id_esdeveniment`, `id_obligacio`, `id_pagament_base` si escau, `accio`, `data_carrec_prevista`, `import`, `moneda`, `disponible_des_de`, `ref_font` | Substituir, cancel·lar o ajornar un càrrec base requereix el seu identificador. Un fraccionament el substitueix per diverses parts amb identificadors propis. Un extraordinari additiu té identificador propi i es compta una vegada. Es conserva la part o l'import restant quan s'acredita un pagament parcial ja registrat. |
| Metadades i revisions | `versio_esquema`, `id_snapshot`, `snapshot_disponible_des_de`, `ref_font`, claus de versió, `substitueix_id` si escau, cobertura temporal i d'obligacions | Preservar les versions conegudes en cada origen. Les revisions retroactives apareixen a partir de la seva disponibilitat efectiva. Conservar empremta de la font i motius del resultat, amb àlies opacs per a exportacions. Una cobertura explícita del catàleg permet determinar si un total o un mes sense càrrecs és complet. |

Les dates de vigència són intervals amb inici inclòs i final exclòs. Primer i últim pagament, quan consten, són càrrecs inclosos. Es conserva la història al tancar o rectificar una versió, i els conflictes entre versions o excepcions visibles requereixen resolució explícita. L'absència d'una data de disponibilitat impedeix atribuir aquell fet contractual a un origen històric. La data de vigència o el dia del càrrec no acrediten quan es va conèixer la informació.

## De les obligacions als imports mensuals

1. **Fixar l'origen i l'objectiu.** Mantenir H1 com el mes natural posterior i H12 com el dotzè. Conservar data de venciment, data prevista de càrrec i data de registre com a camps diferents. Puntuar inicialment contra el mes de registre admissible, que és l'objectiu disponible del sistema. Una font de càrrec bancari acreditat permetria un objectiu separat amb el seu protocol de comparació.
2. **Seleccionar l'evidència as-of.** Tallar moviments per política de completesa, dates explícites per fila i disponibilitat del snapshot. Adoptar R1 com a referència conservadora del registre i exigir evidència de completesa per a R0. Aplicar una regla independent als fets contractuals, amb `disponible_des_de ≤ origen`, i seleccionar la versió vigent a la data del càrrec. Un canvi futur ja conegut és aplicable al mes corresponent encara que el registre històric tingui retard.
3. **Projectar al nivell de càrrec.** Generar càrrecs datats de classe A i anul·lar o substituir els afectats per excepcions visibles. Un ajornament conserva la identitat i l'import de la quota original, llevat que l'excepció especifiqui un import nou. A B, prolongar la quota vigent mentre sigui aplicable. Identificar la continuïtat inferida i aturar-la o passar a C o a import absent quan arribi un canvi de règim conegut sense import nou. A C, mantenir el calendari conegut i provar últim import ordinari i mediana de càrrecs o cicles comparables, amb mínim de suport i règim fixats abans del backtest. Amb calendari desconegut, la inferència de cadència seria un candidat separat amb evidència pròpia. A D, sumar els extraordinaris aprovats i calendaritzats, i portar els potencials a escenaris o a un estat d'abast sense quantificar.
4. **Resoldre alta, venciment i parcials.** Al mes d'alta, incloure la primera quota si el calendari la situa en aquell mes. Amb data d'alta sola i calendari insuficient, mantenir el càrrec indeterminat. Al mes de venciment, incloure la darrera quota o liquidació prevista fins i tot si correspon a una fracció diferent de la quota ordinària. Després del venciment només entren càrrecs ajornats o liquidacions explícites. Usar l'ancoratge de dia i la regla documentada per a dies inexistents o ajustos de calendari. Prorratejar només si la font especifica la fracció i la base de càlcul, amb arrodoniment a cèntims. Si una part es paga un mes i la resta el següent, cada mes rep la seva part. Si només se sap que el càrrec és parcial però falta l'import, conservar el motiu d'absència. Una quota vençuda sense correspondència queda pendent de conciliació; traslladar-la de mes exigeix una data reprogramada o una regla inferida amb traça.
5. **Conciliar i agregar.** Vincular cada càrrec calendaritzat amb moviments mitjançant una referència fiable o coincidència unívoca segons condicions acordades. Un càrrec ja registrat a l'origen no torna a entrar en una emissió futura. Conservar els ajustos amb signe original i establir una convenció explícita per a sortides i devolucions abans d'agregar. Una suma neta de signe zero amb moviments és diferent d'un zero estructural. Un mes futur és zero estructural quan un calendari suficient acredita que l'obligació és fora de vigència o que no hi ha cap càrrec. Un real sense moviments només pot ser zero quan la cobertura del registre acredita la completesa del mes. Un buit del registre, una assignació ambigua o un calendari insuficient romanen absents.

**Sortida proposada.** Detall per `origen + id_pagament` i punts únics per `origen + id_obligacio + mes_objectiu`, amb horitzó, import en EUR, evidència d'ocurrència, estat (`disponible`, `zero_estructural` o `absent`), origen de l'import (`contractual`, `quota_vigent_projectada` o `estimat`), motiu, versió, font i darrera observació admissible quan s'infereix. Per categoria, retornar total complet quan totes les obligacions esperades són disponibles i la cobertura del catàleg està acreditada. Amb suport incomplet, retornar el subtotal disponible i el motiu de parcialitat. Els acumulats de 3, 6 i 12 mesos exigeixen tots els mesos de la finestra. El total ha d'identificar la cobertura d'extraordinaris, inclosos els compromisos amb informació pendent.

**Casos sintètics d'acceptació.** Una quota que comença a mig mes porta un primer càrrec explícit parcial; una darrera quota fora del patró entra en el mes documentat i els mesos posteriors acreditats queden a zero. Un ajornament entre mesos treu la quota del primer mes abans d'afegir-la al segon. Una revisió anunciada entre dos orígens només modifica l'emissió posterior. Un mes amb buit de registre queda sense real tot i que el punt contractual es pot emetre. Una devolució i una sortida pel mateix import han de conservar els dos moviments.

## Avaluació i incertesa

- **Avaluació temporal.** Rolling-origin sobre snapshots o versions que ja fossin visibles, amb H1 mensual i una emissió fixa H1–H12. Quan falti l'històric de versions, començar a guardar emissions i puntuar prospectivament. Una reconstrucció amb la configuració actual només pot servir com a diagnòstic retrospectiu identificat. Fixar períodes de desenvolupament i avaluació de Lloguer abans d'ajustar regles, amb reals separats de les fonts d'emissió.
- **Aparellament i acumulats.** Comparar cada via amb el mateix objectiu i claus d'origen, obligació i mes. Comptar casos potencials, elegibles, punts, reals vàlids i intersecció de suports. Publicar MAE, RMSE i biaix (`predicció − real`), errors d'ocurrència i de mes del càrrec, i errors signats acumulats a 3/6/12 mesos amb finestres completes. El residual per calibrar és `real − predicció`. Per a A, mesurar també coincidència de quotes i imports exactes a cèntims, desplaçaments, duplicats i incidències a alta, venciment i canvis de règim. Per a B i C, comparar amb referències simples sobre suports aparellats i desglossar per règim, horitzó i cobertura.
- **Traçabilitat.** Conservar origen, tall històric, identificador de snapshot i versió de l'esquema, empremta, regla, règim, versió d'obligació i causa d'absència. Guardar resultats privats fora del repositori. Conservar zeros i parcials a les taules amb els seus estats per poder recomputar els totals.
- **Incertesa estadística.** Una quota contractual coneguda porta estat de certesa segons l'evidència, amb dates i imports acreditats. Un possible desviament de calendari o de registre es pot estudiar per separat. Per a quotes projectades i imports estimats, adaptar els residuals i les finestres disjuntes d'`incertesa_predictiva.py` i calibrar amb casos de Lloguer comparables, amb origen anterior i real disponible. Publicar cobertura, amplada, casos sense límit i suport efectiu per horitzó. Amb mostres petites o dependents, deixar l'interval absent o usar un rang orientatiu degudament etiquetat si el protocol aprovat hi dona suport. Un acumulat o conjunt requereix residuals conjunts amb suport propi; els límits individuals no es sumen.
- **Canvis contractuals i extraordinaris.** Un canvi conegut entra pel calendari i la vigència. Un canvi futur sense evidència es representa com a escenari amb hipòtesis o com a compromís pendent, i es manté identificable al costat dels resultats estadístics. Les hipòtesis d'escenari no alimenten l'avaluació de la previsió base.

## Integració futura amb Serveis i Fixe

El nucli de Lloguer pot ser una funció pura de domini amb moviments, configuració versionada, origen, horitzó i política explícits. L'adaptador de fonts normalitza els camps i passa els objectes al nucli. El CLI local i una futura interfície poden consumir les mateixes taules. El patró de `predir_serveis()` aporta els contractes d'entrada, horitzó, motius d'absència, recomptes i subseccions de traça. Les llistes de serveis, els baselines i el calibratge continuen específics de Serveis. El seu servei operatiu i les seves sortides OP-01–07 es poden consumir mitjançant un adaptador. [Contracte de Serveis](SERVEIS_OPERATIUS.md)

El futur predictor de Fixe alinearà els dos resultats per origen, mes objectiu, moneda, convenció de signe i objectiu econòmic. La clau de categoria evita recomptar Lloguer o Serveis dins d'un total preagregat. Cada categoria declara quins components espera i si són complets. Fixe pot emetre un subtotal identificat fins que totes les categories en abast siguin disponibles. La incertesa global requerirà una mostra comuna de residuals que preservi les dependències entre categories. La presentació i l'accés a fonts externes pertanyen als adaptadors. La integració amb `app_next` requereix coordinació amb el Bloc 7.

## Informació que cal confirmar amb el propietari

1. **Font única.** Quina font de Finances manté la classificació i quins camps contractuals té ja disponibles? Hi ha identificadors estables i versions o snapshots amb dates de disponibilitat? N'hi ha prou amb l'esquema i una mostra sintètica per ajustar l'adaptador.
2. **Correspondències i abast.** Les cinc etiquetes de l'inventari corresponen als components proposats? Alguna etiqueta agrupa diverses obligacions, ha canviat de nom o deixa fora càrrecs de Lloguer? Quina referència estable permet vincular moviments, quotes i ajustos?
3. **Regles de càrrec.** Quins components disposen de calendari i quota confirmats, i amb quina antelació se solen conèixer renovacions o revisions? Quines regles s'apliquen a primers i últims pagaments, venciments, dies inhàbils, liquidacions, fraccionaments i derrames? Cal recollir imports i dates particulars només a la font privada establerta.
4. **Registre i avaluació.** Quina data representa el registre i hi ha una data de càrrec bancari o de disponibilitat acreditada? Com es representen les devolucions, regularitzacions i parts ja pagades? Quins mesos i obligacions tenen cobertura completa i quina història de canvis es pot reproduir a cada origen?

## Tasques següents proposades

| Ordre | Lliurable acotat | Criteri de sortida |
|---|---|---|
| 1 | Acordar la font autoritativa, els vincles amb els moviments i les semàntiques de calendari i signe. Preparar un esquema i fixtures sintètiques. | Validació d'identificadors, vigències, disponibilitat, imports anul·lables i excepcions amb conflictes explícits. El propietari manté cada camp en una sola font. |
| 2 | Implementar el calendari determinista A, extraordinaris explícits i adaptació d'entrades/sortides amb proves focals. | Alta i baixa, darrera quota, ajornament, pagaments parcials, deduplicació i totals parcials verificats amb fixtures. Via operativa de Serveis amb regressió abans de compartir codi. |
| 3 | Afegir B i els comparadors mínims de C, amb suport mínim i regles de compatibilitat de règim. | Comparació temporal aparellada reproduïble o absència documentada quan manca suport. D amb fets confirmats i escenaris explícits. |
| 4 | Preparar diagnòstic local i validació prospectiva o temporal amb fonts explícitament autoritzades. | Punts i proves d'integritat, reals admissibles separats i informe de cobertura. Calibratge propi només si el suport ho permet. |
| 5 | Dissenyar el compositor de Fixe i validar la seva integració de dades amb Serveis. | Objectiu i signes compatibles, suma sense duplicats, completesa verificable i traça per categoria. La integració visual segueix l'acord amb el Bloc 7. |

## FIN-B06-T19 — Contracte operatiu

### Fonts i responsabilitats

`Llibreta_estalvis/DATA` és el registre original de moviments. `Llibreta_estalvis/obligacions` és la fulla privada proposada per documentar compromisos futurs. A T18.1 el propietari va confirmar que encara no existeix una font contractual estructurada independent. També va confirmar que els cinc conceptes ordinaris cobreixen l'abast conegut de Lloguer, que els venciments de la hipoteca i de reformes inclouen l'última quota i que actualment no coneix cap derrama aprovada o pendent. Normalment coneix la nova prima de l'assegurança poc abans de renovar-la. L'antelació de l'IBI continua sense confirmar.

`finances_streamlit` és el document auxiliar existent amb `limits`, `af`, `bf` i `last_row`. La proposta aprofita els dos documents existents. El Bloc 7 decidirà com incorporar la lectura de les fonts, la memòria cau, les actualitzacions i la interfície de configuració; la decisió de font és compatible amb l'arquitectura actual fins a una integració coordinada. T19 deixa el motor i l'adaptador CSV al repositori. L'accés a Sheets, l'administració de la fulla i els canvis d'`app_next` pertanyen a la futura integració.

### Fulla única `obligacions`

La [plantilla buida](obligacions_plantilla.csv) té una fila per quota recurrent, canvi de vigència o esdeveniment puntual. Empreu text per a identificadors i mesos, imports en EUR a cèntims i el format ISO per a mesos i dates. Per al lector local, exporteu la fulla en CSV UTF-8 separat per comes. Si l'import té coma decimal, el CSV l'ha d'escriure entre cometes. Una cel·la d'import buida significa desconegut.

| Camp | Quan cal omplir-lo | Ús |
|---|---|---|
| `id_obligacio` | Sempre | Clau estable del compromís, repetida a les seves quotes, revisions i excepcions. |
| `id_fila` | Sempre | Clau única i immutable de la fila. Els dos identificadors comencen per lletres ASCII o números i després també admeten punt, guió i guió baix. |
| `accio` | Inferible o obligatori per a esdeveniments | Valors admesos `quota`, `extra`, `substituir`, `ajornar`, `anullar`. Buit equival a `quota`. |
| `tipus`, `categoria` | Opcionals, amb valors per defecte | Text lliure. Per defecte `Fixe` i `Lloguer`. Aquest motor selecciona `Fixe/Lloguer` amb normalització de majúscules i espais. |
| `concepte` | Obligatori en quota. Inferible en esdeveniments quan hi ha un vincle inequívoc | Etiqueta de DATA. Les excepcions hereten el concepte de la quota base. Els extres poden declarar la seva pròpia etiqueta. El motor actual requereix una quota visible per a l'obligació d'un extra, fins i tot si l'extra indica un concepte. |
| `disponible_des_de` | Opcional, amb valor per defecte | Data vàlida `YYYY-MM-DD` en què el fet ja era conegut. En blanc es pren la data de captura declarada del CSV. Indiqueu-la si cal distingir la disponibilitat de diverses revisions. |
| `vigent_des_de` | En canvis nous de quota amb data d'efecte | Primer mes de les condicions `YYYY-MM`. En una quota inicial buida es pren el mes de disponibilitat. Una correcció amb `revisa` pot heretar la vigència corregida. |
| `interval_mesos` | Opcional en quotes | Enter positiu, també amb decimals zeros com `3.0`. `1` mensual, `3` trimestral, `12` anual. Buit deixa el calendari indeterminat. |
| `mes_ancora` | Opcional en quotes. Fase inferible de `primer_mes` | Mes `YYYY-MM` que fixa la fase per intervals superiors a un mes. Sense àncora ni primer mes, la fase queda desconeguda. Una àncora explícita permet que el primer càrrec quedi fora de la fase ordinària. |
| `primer_mes`, `ultim_mes` | Opcionals en quotes, tret del venciment confirmat | Mesos `YYYY-MM` inclusius, encara que quedin fora de fase. Si hi són tots dos, el primer ha de precedir o coincidir amb l'últim. `ultim_mes` acredita un venciment confirmat. Un primer mes declarat implica que abans de l'alta no hi ha quota. |
| `estat_venciment` | Per declarar continuïtat indefinida, si escau | `confirmat`, `indefinit` o `desconegut`. Buit equival a `confirmat` amb `ultim_mes` i a `desconegut` quan falta. Una quota oberta amb import i fase coneguts es projecta com a hipòtesi i conserva l'estat del venciment. |
| `import_eur` | Opcional. Buit obligatori en `anullar` | Decimal exacte a cèntims en EUR amb punt o coma, signe opcional i sense separadors de milers. La quota admet zero o valors positius. En esdeveniments, positiu és sortida i negatiu és abonament. En `ajornar`, buit conserva l'import base. En quota, `substituir` o `extra`, buit vol dir import pendent. |
| `mes_base` | Obligatori en `substituir`, `ajornar` i `anullar` | Mes `YYYY-MM` del càrrec ordinari per a l'obligació. S'admet una sola excepció visible per clau. Buit obligatori en quota i `extra`. |
| `mes_carrec` | Obligatori en `ajornar`, opcional en `extra`, inferible en `substituir` | Mes `YYYY-MM`. En ajornar ha de ser posterior a `mes_base`. En substituir, buit conserva el mes base. Un extra conegut sense mes deixa el total parcial a tota la finestra fins que es pugui situar. Buit obligatori en quota i `anullar`. |
| `revisa` | Quan es corregeix una fila anterior | ID de la fila corregida, que es manté abans de la nova al CSV. A cada origen s'aplica l'última revisió visible. Un canvi ordinari de condicions crea una nova fila de quota amb vigència pròpia i deixa `revisa` buit. |

Els canvis de quota representen un nou tram complet. Dupliqueu la fila vigent amb un altre `id_fila`, manteniu `id_obligacio` i els termes encara aplicables, i indiqueu el mes d'efecte i la data acreditada de coneixement. Un canvi anunciat amb import pendent pot deixar `import_eur` buit. En canvi, una correcció es fa afegint una fila completa amb `revisa`. Manteniu les files anteriors i encadeneu les correccions; el carregador rebutja identificadors duplicats, branques de revisió i esquemes incoherents. El motor rebutja vigències simultànies i excepcions incompatibles visibles al mateix origen.

Per a la primera captura, podeu deixar buida la disponibilitat de les condicions actuals i passar al lector la data real de la captura. Conserveu aquella còpia amb la data i un identificador de snapshot. Quan feu una nova captura, podeu anotar en les files inicials la data de la primera captura com a evidència que ja eren conegudes. Doneu una data pròpia als fets posteriors quan pugueu acreditar-la. Les cel·les sense data es valoren segons la data de captura de l'export concret. L'efecte d'una quota, el mes previst de càrrec i la data del registre són camps independents de la disponibilitat.

### Exemples sintètics de configuració

Cada exemple és una fila de quota amb `accio` buit i els camps omesos buits. Per als dos darrers, deixeu també buits `mes_ancora` i `primer_mes`. L'interval queda declarat, però el motor retorna `calendari_desconegut` per als mesos sense càrrec explícit. El motor pot representar els quatre casos sense inferir una fase ni convertir l'import desconegut en zero.

| Cas | `id_obligacio` | `id_fila` | `concepte` | `vigent_des_de` | `interval_mesos` | `ultim_mes` | `estat_venciment` | `import_eur` |
|---|---|---|---|---|---|---|---|---|
| Préstec mensual, últim càrrec inclòs | `prestec-exemple` | `prestec-v1` | `Reformes` | `2031-02` | `1` | `2031-07` | `confirmat` | `125.00` |
| Quota mensual indefinida | `comunitat-exemple` | `comunitat-v1` | `Comunitat veïns` | `2031-02` | `1` | | `indefinit` | `32.50` |
| Trimestral, import i fase desconeguts | `trimestral-exemple` | `trimestral-v1` | `Ajuntament de Barcelona` | `2031-02` | `3` | | `desconegut` | |
| Anual, import i fase desconeguts | `anual-exemple` | `anual-v1` | `Seguro hogar` | `2031-02` | `12` | | `desconegut` | |

### Preparar les cinc obligacions inicials

1. **Hipoteca i reformes.** Creeu una quota per a `EVO Banc` i una per a `Reformes`. Informeu la cadència, l'import i l'últim mes de quota si els coneixeu. Podeu ometre l'alta històrica. Useu `substituir` amb un import explícit si la primera o última quota difereix, i `ajornar` per a un canvi de mes confirmat. Si se sap que un càrrec es divideix, substituïu el càrrec original per la primera part i introduïu les altres parts com a extres explícits. Per a una liquidació, substituïu la quota si n'ocupa el lloc o useu `extra` si és additiva.
2. **Comunitat.** Per a `Comunitat veïns`, indiqueu quota i periodicitat vigents, i `indefinit` si escau. Consigneu revisions aprovades amb vigència explícita i derrames aprovades com a `extra`. La quota recurrent de Comunitat porta l'origen `quota_vigent_projectada`.
3. **IBI i assegurança.** Creeu les quotes per a `Ajuntament de Barcelona` i `Seguro hogar`. Incloeu cadència i fase quan estiguin acreditades. Deixeu buit l'import recurrent quan encara no es coneix. Afegiu el rebut confirmat amb `substituir`, identificant el seu mes base; també serveix quan la resta de la cadència encara és desconeguda. Cada fracció coneguda és un càrrec propi. Per a un càrrec additiu acreditat que no substitueix cap quota, feu servir `extra`.

Podeu partir de les condicions actuals i deixar buits els camps històrics desconeguts. La font contractual conserva els termes futurs que DATA no aporta. Els moviments originals queden a DATA. En mode contractual de T19, fase i import ordinaris surten de la configuració explícita. Les coincidències de DATA aporten indicis de conciliació per revisar la configuració.

### API per al Bloc 7

El motor rep un DataFrame de moviments i un `ConfiguracioObligacions` creat amb `configurar_obligacions(DataFrame, id_snapshot=..., data_snapshot=...)` o amb `carregar_obligacions_csv(...)`. Amb `predir_lloguer(moviments, configuracio, origen=..., horitzo=12)` obtindreu H1–H12 en EUR, a cèntims amb `Decimal`. H1 és el mes natural posterior a l'origen. A les taules, els mesos són `Period[M]` i els imports absents són nuls. Els identificadors de snapshot i esquema, l'origen i les versions donen la traça; la integració és responsable de mantenir la versió i origen al costat de cada resultat. El calendari és mensual i els venciments poden superar H12. El modelatge de la data real de cobrament queda obert.

| Sortida de `PrevisioLloguer` | Gra i contracte |
|---|---|
| `carrecs` | Línies per obligació i `id_carrec`. Inclou `mes_objectiu`, `mes_base`, naturalesa, import programat, pagaments acreditats aplicats, import pendent, estat, motiu, origen de l'import, vigència, disponibilitat, versió i excepció. Un càrrec fora del seu mes deixa la traça de retirada al mes base. Els extres sense mes mantenen una línia amb mes nul. |
| `obligacions`, `mensual` | Per obligació/concepte i mes, i per concepte i mes. Import complet, subtotal conegut, estat `disponible`, `zero_estructural`, `absent` o `parcial`, causes i procedència. Els orígens contractuals són `contractual`, `quota_vigent_projectada`, `absent` o `mixt` en agregacions. T20 afegeix `estimat`. |
| `conjunt`, `acumulats` | Total de Lloguer per mes i acumulat des d'H1 fins a H3, H6 o H12 quan l'horitzó emès cobreix la finestra. El total complet exigeix els cinc conceptes ordinaris i tots els compromisos puntuals identificats. El subtotal suma només imports assignables coneguts. `extres_pendents` identifica els compromisos incomplets i `abast_extraordinaris` declara que l'abast es limita als coneguts. |
| `conciliacio`, `configuracio` | Una fila diagnòstica per moviment revisable, amb referència de lectura, signe original, data registrada, candidatures i motius. Les metadades inclouen esquema, snapshot, versions visibles, objectiu, moneda, horitzó i tall de moviments. |

El registre injectat requereix `Any,Mes,Dia,Tipus,Categoria,Concepte,Import`. R1 admet fins a dos mesos abans del mes de l'origen, subjecte a exclusions explícites i a les dates acreditades del snapshot o de cada fila quan es proporcionen. R1 és un proxy del registre. Els fets contractuals, incloses les revisions amb efecte futur, es trien independentment amb disponibilitat a l'origen. L'import original de DATA conserva el signe. `signe_sortida=1` interpreta sortides positives i `-1` interpreta sortides negatives. En tots dos casos només l'import del calendari i el pagament aplicat es presenten amb la convenció de sortida positiva.

Per a conciliació acreditada, l'adaptador pot aportar `id_moviment`, `id_obligacio`, `id_carrec`, `naturalesa` i `disponible_des_de`. Les referències del calendari tenen forma `id_obligacio:YYYY-MM` per quotes, i `id_obligacio:extra:id_fila_original` per extres. Les naturaleses declarables són `ordinari`, `extraordinari`, `parcial`, `devolucio` i `ajust`. Una sortida amb coincidència unívoca de mes i import és una candidata diagnòstica. Una coincidència al mes adjacent marca un possible desplaçament. Una referència acreditada a una quota permet mostrar la diferència de mesos i deduir un pagament registrat admissible. Diverses obligacions candidates, duplicats i sobrepagaments es marquen per revisar. Un ajust o abonament conserva el signe i queda documentat a la conciliació. Un càrrec cobert amb un pagament acreditat té import pendent zero amb estat `disponible`; `zero_estructural` identifica absència de càrrec.

### Diagnòstic local

Prepareu les dues exportacions en una carpeta privada fora del repositori. Amb `ferms` i des de l'arrel del repositori, indiqueu les rutes dels CSV, la data d'emissió i la data real de captura de les obligacions.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$python = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
& $python -B .\diagnostic_lloguer.py --obligacions $csvObligacions --moviments $csvMoviments `
    --id-snapshot $idSnapshot --data-snapshot $dataCaptura --origen $dataEmissio --horitzo 12 `
    --sortida $zipLloguer
```

Assigneu les rutes dels dos CSV i un identificador intern a `$idSnapshot`. `$dataCaptura` i `$dataEmissio` tenen format `YYYY-MM-DD`. `$zipLloguer` és una ruta amb extensió `.zip` en una carpeta privada existent fora del repositori. El ZIP es publica mitjançant substitució atòmica a la ruta escollida. Si ometeu `--sortida`, el CLI mostra els mateixos recomptes a la consola i no escriu el ZIP. Feu servir `--moviments-disponibles-des-de` quan conegueu la disponibilitat del snapshot, `--excloure-mes YYYY-MM` per declarar buits i `--signe-sortida -1` quan el registre acrediti sortides negatives.

| Fitxer al ZIP | Contingut |
|---|---|
| `LL-01_calendari_carrecs.csv` | Línies per càrrec i obligació, mesos base i objectiu, naturalesa, imports programats, aplicats i pendents, disponibilitat, vigència, estat i motiu. |
| `LL-02_previsio_concepte.csv` | Una fila per mes i concepte, amb import complet o subtotal conegut, estat, zero estructural, procedència i causes. |
| `LL-03_totals_mensuals.csv` | Total o subtotal de Lloguer, disponibilitat i extraordinaris pendents per mes. |
| `LL-04_acumulats.csv` | Total o subtotal des d'H1 fins a H3, H6 i H12, segons la finestra disponible. |
| `LL-05_conciliacio.csv` | Una fila per moviment diagnosticat amb àlies, mes de registre i previst, import signat per a moviments no exclosos, import aplicat, candidatures, desplaçament en mesos, estat i motiu. |
| `LL-06_incidencies_conciliacio.csv` | Recompte de moviments per parella d'estat i motiu. `sense_incidencia` representa un motiu buit. |
| `manifest.json` | Tasca, origen, horitzó, política R1 i tall, paràmetres efectius, versió de l'esquema i de l'export, SHA-256 dels CSV llegits i del codi, versions de l'entorn i inventari amb nombre de files per taula. L'ID opac del snapshot deriva de l'empremta del CSV d'obligacions i la data de captura. |

El ZIP és reproduïble byte a byte amb les mateixes dades, paràmetres, codi i versions de l'entorn. Els CSV són UTF-8 amb BOM, imports decimals en EUR i arrays JSON per a llistes de causes o candidatures. Una cel·la d'import buida és absència; un zero conserva el seu valor i l'estat que indica si és estructural. Els àlies d'obligació, càrrec, versió, moviment i conceptes no canònics tenen abast dins del ZIP. Es conserven les cinc etiquetes canòniques de Lloguer. El detall original de conciliació, inclosos el dia de registre i la referència a la fila font, és a `resultat.conciliacio` de l'API local. Manteniu els CSV d'entrada i el ZIP fora del repositori, ja que els imports exportats també són informació privada.

## FIN-B06-T19.2b — Primer diagnòstic contractual amb fonts privades

El propietari va crear la fulla privada `Llibreta_estalvis/obligacions` i va executar el diagnòstic local. Segons la revisió externa del ZIP comunicada pel propietari, les 60 línies de calendari i les 60 previsions per concepte tenen claus úniques. Hi ha 36 prediccions disponibles i 24 absents, totes d'IBI o assegurança. Es van verificar 12 subtotals mensuals, 3 acumulats parcials i el tall R1. Els totals incomplets es van identificar com a parcials.

La revisió va comptar 215 moviments de conciliació. La manca de coincidència té valor diagnòstic limitat amb un calendari emès per a objectius futurs i sense evidència històrica de disponibilitat contractual. Es van detectar possibles duplicats històrics pendents de revisar i evidència de canvis de règim i càrrecs temporals addicionals de Comunitat. S'aplica la quota actual confirmada a la configuració. Aquests resultats provenen del resum extern aportat pel propietari.

## FIN-B06-T20 — Estimacions d'IBI i assegurança

### Registre i inferència

- La mostra es forma amb DATA original injectat, categoria Fixe/Lloguer, signe configurat, tall R1 al mes de l'origen menys dos, exclusions i disponibilitat del snapshot o de la fila quan consti. En una lectura sense dates de disponibilitat individuals, R1 aproxima la visibilitat del registre. La fase es decideix independentment de la conciliació contractual.
- S'avaluen IBI trimestral i anual, i assegurança anual. Només s'emet una fase inferida si l'interval configurat i disponible a l'origen coincideix amb l'evidència. `mes_ancora` i `primer_mes` acreditats prevalen. `LL-10` informa la periodicitat i la fase observades encara que la configurada sigui desconeguda o incompatible. El codi deriva els mesos del registre.
- La unitat de cicle és l'any natural. Per observar-lo complet cal que gener–desembre quedin dins els límits observables al tall R1, sense mesos exclosos ni incidències que impedeixin identificar els rebuts ordinaris. El patró trimestral exigeix quatre rebuts unívocs en una mateixa fase. L'anual exigeix un rebut unívoc en un sol mes. Per inferir una fase calen un cicle trimestral complet o dos cicles anuals consecutius amb el mateix mes. Amb fase acreditada s'admet un cicle complet compatible com a suport d'import. La columna `cobertura_acreditada` diferencia el patró de cicle observat de la declaració de completesa del registre.
- La cohort d'import s'atura al primer canvi de periodicitat, fase o cicle anual tancat fragmentari o ambigu. Un any obert coherent pot aportar una fracció a l'últim rebut, a la mediana o a la tendència. Per a l'últim cicle s'exigeixen totes les fraccions. Una observació recent fora de fase o una fracció esperada sense evidència en un mes exclòs o acreditat deixa la inferència absent. Un canvi o un desplaçament sense evidència suficient pot deixar la fase pendent fins a observar el règim següent.
- Un dèbit positiu sense naturalesa declarada és elegible si encaixa en la cohort recurrent. El registre conserva duplicats potencials, abonaments, moviments parcials i extraordinaris. Els duplicats i els diversos candidats ordinaris del mateix mes generen ambigüitat. Els extraordinaris explícits es poden separar del rebut ordinari. Els ajustos o devolucions que coincideixen amb un candidat ordinari deixen pendent l'atribució. El saldo mensual signat i l'aptitud d'import ordinari tenen camps propis. Si hi ha diverses obligacions visibles per concepte, l'atribució automàtica queda pendent.

### Candidats i integració

| Model | Aplicació i suport mínim |
|---|---|
| `ultim_rebut` | IBI i assegurança. Últim rebut ordinari de la mateixa fracció o renovació del règim admès. Mínim un rebut dins la cohort. És el model d'emissió seleccionat a T22. |
| `ultim_cicle` | IBI. Import de la mateixa fracció de l'últim cicle ordinari observat complet. Mínim un cicle del règim admès. |
| `mediana` | IBI i assegurança. Tres darrers rebuts de la mateixa fracció o renovació del règim admès. |
| `tendencia` | Experimental. Quatre rebuts de la mateixa fracció o renovació en anys consecutius. Aplica la variació anual mitjana entre els extrems al darrer rebut, fins a dos anys endavant. Els imports projectats no positius queden absents. |

`predir_lloguer(..., estimar=True)` activa la via estimada per defecte a l'API. `estimar=False` reprodueix la via de T19.2b. La fase inferida pot situar una quota coneguda o deixar l'import pendent fins que hi hagi suport. L'origen del calendari per càrrec és `acreditat`, `inferit` o `absent`. Els resums conserven `origens_calendari`. `origen_import` distingeix `contractual`, `quota_vigent_projectada`, `estimat`, `absent` i `mixt`. Un zero fora de fase inferida és estructural i conserva la procedència inferida. Un rebut futur confirmat que ocupa el lloc d'una quota s'introdueix amb `substituir`, amb la seva vigència i disponibilitat. `extra` representa un compromís additiu. Les substitucions, revisions, anul·lacions, venciments i ajornaments acreditats prevalen. Un ajornament sense import conserva la quota del mes base, que pot ser estimada quan hi ha suport. Si consta un pagament referenciat però l'import programat segueix pendent d'acreditar, el saldo queda absent.

Un mes base acreditat que contradiu la fase inferida deixa la fase i les quotes ordinàries afectades pendents, amb traça dels càrrecs confirmats. Els totals i acumulats 3/6/12 complets exigeixen tots els imports del seu abast. Si en falta algun, el subtotal suma els imports assignables. L'abast dels extraordinaris continua limitat als compromisos coneguts.

### Diagnòstic local T20

Amb les variables privades del diagnòstic anterior, seleccioneu el mode explícit d'estimacions. El mode contractual és el valor per defecte del CLI i permet reproduir LL-01–06 amb `--mode contractual`.

```powershell
Set-Location 'C:\Users\gullonav\Documents\GitHub\finances-codex'
$python = 'C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe'
& $python -B .\diagnostic_lloguer.py --obligacions $csvObligacions --moviments $csvMoviments `
    --id-snapshot $idSnapshot --data-snapshot $dataCaptura --origen $dataEmissio `
    --horitzo 12 --mode estimacions --sortida $zipLloguer
```

La comparació dels candidats es pot executar amb els mateixos dos CSV. `$primerOrigen` i `$ultimOrigen` delimiten els mesos d'emissió de desenvolupament en format `YYYY-MM`. `$dataAvaluacio` és el dia de consulta dels reals en format `YYYY-MM-DD`. `$primerMesCobert` i `$ultimMesCobert` delimiten la finestra de mesos del registre amb completesa acreditada. Deixeu les dues opcions de cobertura fora si aquesta evidència manca. En aquest cas s'obtenen denominadors de predicció i absències de reals.

```powershell
& $python -B .\diagnostic_lloguer.py --obligacions $csvObligacions --moviments $csvMoviments `
    --id-snapshot $idSnapshot --data-snapshot $dataCaptura --origen $dataEmissio `
    --horitzo 12 --mode estimacions --avaluar-des-de $primerOrigen --avaluar-fins $ultimOrigen `
    --data-avaluacio $dataAvaluacio --cobertura-des-de $primerMesCobert --cobertura-fins $ultimMesCobert `
    --sortida $zipComparacio
```

Amb `--avaluacio-retrospectiva`, l'exercici `periodicitat_actual_retrospectiva` pren només l'interval de les obligacions visibles i vigents a `--origen`. La fase i els imports es reconstrueixen a cada origen històric des del registre admès. Les dates, imports, fases i excepcions contractuals de la fotografia actual queden fora de l'exercici. Deseu aquesta variant en un ZIP propi. `configuracio_asof` aplica només fets amb disponibilitat acreditada a cada origen i és l'escenari per defecte. `--moviments-disponibles-des-de`, `--excloure-mes` i `--signe-sortida` mantenen el mateix contracte.

| Fitxer addicional | Gra i contingut |
|---|---|
| `LL-07_historic_mensual.csv` | Concepte i mes. Saldo signat observat, net amb cobertura acreditada i aptitud per a la cohort detectada. |
| `LL-08_moviments_predictius.csv` | Moviment reduït a concepte, mes, signe i estat d'aptitud. Inclou duplicats i exclusions. |
| `LL-09_cicles_regims.csv` | Concepte i any natural. Estat del cicle, fraccions observades i cobertura. El total ordinari s'emet per cicles observats complets. La clau de règim combina interval i primer mes de fase. |
| `LL-10_periodicitat_fase.csv` | Versió de quota amb àlies. Interval configurat, patró recent, procedència, suport i motiu. |
| `LL-11_candidats_import.csv` | Càrrec i candidat. Mes de base i de cobrament, import candidat, suport, mínim i aptitud d'aplicació. |
| `LL-12_avaluacio_mensual.csv` | Escenari, origen, concepte, model, H i mes objectiu. Tall R1 d'entrenament i del real, errors, residual, ocurrència i desplaçament. |
| `LL-13_metriques_models.csv` | Mètriques individuals mensuals i acumulades per concepte, H i règim observat. Inclou el grup `tots`. |
| `LL-14_comparacions_aparellades.csv` | Comparacions a les mateixes claus i sobre el suport compartit de cada parell i mesura. |
| `LL-15_acumulats_avaluacio.csv` | Per emissió, concepte, model i finestra 3, 6 o 12. Imports complets, error, residual i mesos disponibles en predicció i real. |
| `LL-16_causes_cobertura.csv` | Recompte d'estats i causes d'absència en històric, fase, emissió i avaluació. |

El ZIP d'estimacions manté LL-01–06 i afegeix procedència de calendari a LL-01–04. El manifest registra els paràmetres efectius, els mínims i les empremtes de fonts i codi. S'exporten mesos i àlies a les noves taules, sense dies ni identificadors originals del registre, textos lliures o rutes. Els imports diagnòstics continuen sent privats. Deseu els CSV i ZIPs fora del repositori.

### Protocol de comparació retrospectiva de T20 i T21.1

1. Comenceu amb el diagnòstic d'emissió i reviseu LL-07–11. Identifiqueu el nombre de cicles complets per règim, les fraccions amb cobertura, els canvis aparentment anuals o fraccionats i els casos que requereixen confirmar la naturalesa o la completesa. Mantingueu els casos ambigus visibles.
2. Trieu els orígens de desenvolupament després d'inventariar la cobertura. Cada origen és el dia 1, reutilitza R1 i emet H1–H12. La data d'avaluació fixa un tall R1 independent per als reals. La completesa declarada s'aplica al real, i la mostra d'entrenament es reconstrueix únicament amb el registre admès a cada origen. En l'escenari as-of escàs, l'exercici retrospectiu informa sobre l'aptitud del patró sota la periodicitat actual. Les emissions conservades prospectivament aportaran evidència contractual i de registre al seu origen.
3. Separeu l'ocurrència del flux bancari i de l'import ordinari. LL-12 conserva el flux net total disponible i l'import ordinari quan l'atribució és unívoca. L'ocurrència compara la presència de càrrec ordinari mensual. El desplaçament és mes real menys mes previst, amb coincidències exactes i parells unívocs de fals positiu i fals negatiu a un mes dins la mateixa emissió. L'import condicional requereix càrrec a tots dos costats. El residual és real menys predicció. El biaix és predicció menys real.
4. Compareu MAE, RMSE i biaix sobre les mateixes claus, amb recompte potencial, previst, real i aparellat. LL-14 torna a calcular les mètriques dins de la intersecció de cada parell. Els acumulats exigeixen tots els mesos per costat. Reviseu el denominador per règim i nombre de cicles diferents. Els orígens solapats poden compartir rebuts i reals.
5. Si el suport és escàs, preserveu les emissions de l'últim rebut fins a disposar de més cicles. Compareu la mediana i l'últim cicle quan hi hagi suport en més d'un cicle objectiu. Considereu la tendència com a experiment i demaneu evidència repetida fora de l'entrenament abans de seleccionar-la.

## FIN-B06-T21.2 i T22 — Selecció i tancament operatiu

### Evidència de T20.1 i T21.1

El propietari comunica els resultats de les dues execucions privades, revisades externament. Codex ha auditat el contracte del codi i ha executat proves sintètiques.

- **T20.1, emissió per a 2027.** 60/60 previsions individuals disponibles, amb 41 imports positius i 19 zeros estructurals. Els 12 totals mensuals i els tres acumulats són complets. La revisió confirma claus úniques, preservació exacta de les 36 previsions contractuals de T19.2b i inferència satisfactòria de la fase d'IBI i assegurança.
- **T21.1, comparació retrospectiva.** Escenari `periodicitat_actual_retrospectiva`, 32 orígens mensuals, H1–H12, R1 i 40 mesos de cobertura declarada per concepte. LL-12, LL-13, LL-14 i LL-15 tenen 3.456, 432, 1.920 i 864 files, respectivament. La revisió confirma claus úniques a LL-12 i LL-15, els talls nominals R1, la coincidència de les empremtes de fonts i codi amb T20.1 i LL-01–06 idèntiques byte a byte amb T20.1. També es van recalcular correctament els imports operatius i els acumulats.

La revisió no acredita independentment la completesa del registre ni la disponibilitat històrica de les files. La periodicitat actual és una dada de l'exercici retrospectiu. L'evidència descriu el desenvolupament amb aquesta periodicitat. La validació contractual històrica acreditada i una reserva independent queden obertes.

### Models congelats

| Component | Regla d'emissió |
|---|---|
| Hipoteca | Calendari contractual, amb venciment inclusiu. |
| Reformes | Calendari contractual, amb venciment inclusiu. |
| Comunitat | Continuïtat de la quota vigent segons el calendari i les revisions aprovades visibles. |
| IBI | `ultim_rebut` de la mateixa fracció del règim comparable quan l'import és desconegut. |
| Assegurança | `ultim_rebut` de la renovació comparable quan l'import és desconegut. |

**IBI.** En els 174 casos mensuals aparellats entre `ultim_rebut` i `ultim_cicle`, les 58 comparacions condicionals amb cobrament provenen de 7 rebuts diferents. `ultim_rebut` redueix aproximadament un 20,2% el MAE condicional i millora els errors acumulats en les finestres comparables de 3, 6 i 12 mesos. Els casos puntuables de `mediana` i `tendencia` són mesos sense cobrament. La precisió dels seus imports positius queda per avaluar.

**Assegurança.** `ultim_rebut` millora `mediana` en suport aparellat. `tendencia` redueix considerablement l'error de l'última prima, amb 10 comparacions condicionals que provenen d'una sola renovació real. Les 26 comparacions condicionals de l'última prima cobreixen tres renovacions diferents. Aquest suport temporal manté l'última prima com a regla operativa.

Els models seleccionats registren 0 errors d'ocurrència en 174 casos aparellats d'IBI i en 318 d'assegurança. Diversos orígens i horitzons poden apuntar al mateix rebut o al mateix cicle. Els denominadors de comparació compten emissions aparellades i el suport temporal es llegeix amb els rebuts i cicles diferents. Es mantenen `ultim_cicle` per a IBI i `mediana` com a comparadors, i `tendencia` com a candidat experimental.

Les regles coincideixen amb `predir_lloguer(..., estimar=True, model_import="ultim_rebut")` i amb l'emissió del CLI `--mode estimacions`. El CLI conserva `contractual` com a mode per defecte. El calendari de les quotes i els càrrecs confirmats disponibles a l'origen tenen prioritat sobre les estimacions. [Motor](../previsio_lloguer.py) · [Diagnòstic](../diagnostic_lloguer.py)

### Incertesa de la primera versió

| Font | Lectura operativa |
|---|---|
| Error estadístic d'import | Mesureu l'error condicional quan el rebut ordinari es preveu i s'observa amb atribució unívoca. En aquesta mostra, els dos models seleccionats tendeixen a subestimar els imports. L'observació queda limitada a la mostra i es manté el punt emès sense correcció automàtica del biaix. |
| Error de calendari | Mesureu falsos positius, falsos negatius i desplaçament en mesos si hi ha una correspondència unívoca. Conserveu la procedència acreditada o inferida també als zeros estructurals. |
| Continuïtat de quotes | La quota vigent de Comunitat es projecta mentre manté vigència. Variacions de quota conegudes s'incorporen des de l'origen en què són admissibles. |
| Canvis contractuals futurs | Revisions, liquidacions, ajornaments o fraccionaments encara desconeguts poden canviar el calendari o l'import. Un fet confirmat actualitza les emissions posteriors des de la seva disponibilitat i segons la vigència. |
| Extraordinaris desconeguts | L'abast de la previsió comprèn els compromisos coneguts. Els que tenen mes o import pendent es reflecteixen en la completesa. Els que encara es desconeixen queden fora de l'abast. |

La mostra de càrrecs positius és insuficient per acreditar intervals predictius nominals robustos. La versió emet punts, estats i procedència, sense intervals del 80% o del 95%, marges a partir dels errors extrems ni calibratge de Serveis.

### Protocol prospectiu

1. **Arxiveu l'emissió original.** Preserveu el ZIP original de T20.1 per a 2027 com a primera referència. Per a cada emissió posterior, useu el diagnòstic existent amb `--mode estimacions` i una destinació nova en un directori privat fora del repositori. Doneu-li un nom únic per origen i identificador d'emissió. Comproveu que el nom sigui lliure abans de cridar el CLI, perquè l'exportador substitueix atòmicament un ZIP existent. Conserveu el ZIP com a còpia de només lectura i el seu SHA-256 en un índex privat. Una revisió conserva l'emissió anterior i rep un identificador nou.
2. **Conserveu la traça disponible en aquell moment.** El manifest documenta origen, horitzó, R1, tall, identificador i data del snapshot d'obligacions, disponibilitat declarada del snapshot de moviments quan consta, empremtes de les fonts i del codi, versions d'entorn i model d'emissió. Preserveu amb accés privat els snapshots originals i la declaració de cobertura i disponibilitat usada. LL-01 conserva el calendari, el model quan s'ha estimat, els imports programats i pendents i la traça contractual. LL-02–04 contenen la predicció emesa per concepte, per mes i per acumulat. LL-11 conté comparadors i candidats experimentals, que queden fora del punt operatiu. Si se'n volen puntuar prospectivament els imports, cal conservar-ne els candidats emesos aleshores i documentar-ne l'aptitud i l'abast.
3. **Tanqueu els reals en un artefacte separat.** Fixeu la data de consulta i el seu tall R1, mes de consulta menys dos mesos. Useu només mesos complets declarats fins al tall amb el snapshot i les files disponibles a la consulta. Un mes complet sense moviments ni incidències té un real de zero. Si falta evidència de completesa o hi ha incidències que impedeixen atribuir el real, deixeu-lo absent amb la causa. Preserveu el snapshot de puntuació, les seves empremtes i la clau d'enllaç entre emissió, horitzó, mes objectiu i concepte. A l'emissió i a la puntuació, verifiqueu que la cobertura es limiti a mesos ja tancats a la captura i que les dates de registre i disponibilitat de les files siguin compatibles amb el snapshot.
4. **Puntueu contra el ZIP immutable.** Reporteu ocurrència ordinària i desplaçament, error d'import amb signe `previst − real`, MAE i error condicional a càrrecs ordinaris a tots dos costats. Per al flux mensual, useu el real net signat en convenció de sortida positiva i distingiu regularitzacions i extraordinaris. Puntueu l'acumulat H1–H3, H1–H6 o H1–H12 quan les dues finestres siguin completes. Registreu els recomptes de previstos, reals disponibles, parells, rebuts diferents i cicles diferents per règim. Conserveu les revisions de puntuació per separat i mantingueu separades les sèries operatives i les experimentals. Useu LL-12–15 com a referència de mètriques. El rolling-origin recalcula prediccions i per tant no serveix de font per recuperar una emissió immutable.
5. **Reviseu amb evidència nova.** Reobriu la selecció quan hi hagi prou nous cicles diferents comparables per analitzar si els errors es repeteixen, o un canvi de règim acreditat. Les desviacions petites individuals queden registrades per a la revisió conjunta. Un fet contractual confirmat entra a l'emissió següent segons vigència i disponibilitat amb independència d'aquesta revisió.

### Contracte per al futur compositor de Fixe

Els motors es consumeixen per separat, amb fonts injectades. `Llibreta_estalvis/DATA` és el registre autoritatiu i `Llibreta_estalvis/obligacions` és la configuració contractual privada. `finances_streamlit` manté les funcions auxiliars existents (`limits`, `af`, `bf`, `last_row`). L'accés directe a fonts i la integració visual requereixen coordinació amb el Bloc 7. Els motors de càlcul són independents de Google Sheets i Streamlit.

| Aspecte | Contracte de consum |
|---|---|
| Clau comuna | Origen d'emissió, `Tipus=Fixe`, categoria, concepte o servei, mes objectiu i horitzó. Per als totals de categoria useu una fila per categoria i mes. H1 és el mes natural posterior a l'origen. Alineeu l'origen, la política R1 i els mesos, i preserveu els talls efectius i la traça de cada font. |
| Punts i convenció | Lloguer `mensual` i `conjunt` aporten `import_eur` i `subtotal_conegut_eur`. Serveis `mensual` i `conjunt` aporten `prediccio_eur` i, per a totals parcials, `import_parcial_conegut_eur`. Normalitzeu el tipus numèric a una representació monetària en EUR i la clau mensual a un únic format (Lloguer `Period[M]`, Serveis inici de mes). Tots dos presenten les sortides positives. La conciliació conserva el signe del registre. |
| Disponibilitat i zeros | Conserveu estat, motius i procedència. Un zero estructural és un punt disponible, acreditat quan deriva del calendari confirmat i inferit quan deriva de la fase inferida. Un càrrec ja pagat amb saldo zero és disponible. Una absència queda nul·la. En sumar, useu el total complet o el subtotal del mateix component una sola vegada. Un total de Fixe complet requereix totes les categories en abast completes i un inventari d'abast verificat. |
| Finestres i traça | Construïu H3, H6 i H12 des d'H1 sobre els mateixos mesos. Publiqueu un total només amb cobertura completa i, quan pertoqui, el subtotal conegut separat. Lloguer emet acumulats només per a finestres cobertes per l'horitzó sol·licitat. Serveis pot retornar una finestra de total absent amb subtotal. Mantingueu les claus de model, snapshot, política, calendari, imports i abast d'extraordinaris coneguts. |
| Incertesa i privacitat | Preserveu la incertesa de Serveis amb la seva cohort i fiabilitat. Lloguer aporta estats i procedència. Un interval conjunt exigeix suport i dependències estimats conjuntament. Mantingueu els snapshots i ZIPs privats. Els ZIPs minimitzen identificadors i textos però contenen imports i metadades temporals. |

[API de Lloguer](#api-per-al-bloc-7) · [API i taules de Serveis](SERVEIS_OPERATIUS.md#sortides-i-contracte-amb-app_next)

### Verificació del contracte i límit temporal detectat

La revisió del motor i les proves focals cobreixen H1, signe de sortida, totals i subtotals, zeros acreditats i inferits, darrera quota inclusiva, R1, disponibilitat de versions i càrrecs confirmats, i exportació reproduïble amb àlies i sortida fora del repositori. Lloguer diferencia el tall R1 dels moviments de la disponibilitat a l'origen i la vigència de la configuració contractual. En compartir un origen amb Serveis, cada motor manté les seves regles d'elegibilitat i publica la seva traça.

Una comprovació sintètica addicional confirma que, si un snapshot de moviments és disponible a l'origen, Lloguer pot admetre una fila amb registre i disponibilitat posteriors a la data declarada del snapshot si compleix el tall R1. També pot puntuar com a zero un mes declarat complet posterior al snapshot. Serveis té restriccions addicionals de snapshot i de disponibilitat per fila. La primera versió de Lloguer pressuposa metadades coherents i el protocol prospectiu exigeix comprovar aquesta coherència a l'entrada. La validació automàtica de la coherència entre snapshot, files i cobertura queda pendent de disseny i regressió abans d'automatitzar la integració. Aquesta troballa no permet atribuir una incidència a T20.1 o T21.1 amb el resum disponible. [Normalització de Lloguer](../conciliacio_lloguer.py) · [Puntuació retrospectiva](../avaluacio_lloguer.py) · [Disponibilitat a Serveis](SERVEIS_OPERATIUS.md#entrades-i-disponibilitat)
