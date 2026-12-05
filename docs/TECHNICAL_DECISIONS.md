# Decisions tècniques verificables

Aquest registre inclou només decisions visibles al codi, als tests, als commits o instruccions explícites del propietari. Quan el motiu o les alternatives no estan documentats, s'indica expressament.

## DEC-001 — `visavis_v8.py` és la visualització de referència

- **Data:** no registrada; confirmació explícita del propietari.
- **Àmbit:** aplicació Streamlit principal.
- **Decisió:** tractar `visavis_v8.py` com la versió bona de la visualització; les versions anteriors no són la font actual.
- **Justificació:** indicació explícita del propietari del projecte.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** no copiar funcionalitats d'una versió antiga sense comprovar que continuen vigents.

## DEC-002 — Granularitat mensual dels consums

- **Data:** 2026-12-02, commit `38dcd3333ea214895c62a51cc3477d08ce4aaae4`.
- **Àmbit:** històric i backtesting de consums.
- **Decisió:** conservar `companyia + servei + unitat + mes` com a granularitat lògica de les sèries de predicció.
- **Justificació:** el codi i els tests separen serveis i unitats; el propietari va confirmar explícitament aquesta granularitat.
- **Alternatives:** agrupar només per companyia/unitat es va descartar a la implementació perquè barrejava serveis.
- **Esquema de l'històric:** `construir_historic_mensual_df()` agrega per companyia, servei i mes; manté els consums i els diagnòstics de m³ i kWh en camps diferenciats. La base de predicció desplega aquests camps en sèries lògiques separades per unitat.
- **Conseqüències i límits:** les dades antigues sense servei mantenen una clau buida; les pantalles l'etiqueten com a servei no especificat sense convertir-la en un servei identificat.

## DEC-003 — Intervals semioberts i diagnòstics de cobertura

- **Data:** registrada als canvis de normalització del 2026-12-02; detall de deliberació no registrat.
- **Àmbit:** repartiment mensual de consum.
- **Decisió:** tractar períodes com `[data_inici, data_fi)`, distribuir el consum proporcionalment als dies del període i calcular cobertura amb dies únics per servei/unitat.
- **Justificació:** contracte documentat a `construir_historic_mensual_df()` i proves de regressió d'intervals consecutius, solapaments i mesos parcials.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** el solapament és un diagnòstic; no es resten consums originals. Els mesos solapats romanen a l'històric, però no són aptes per a predicció ni contribueixen als resums estacionals.

## DEC-004 — Llindars de cobertura segons ús

- **Data:** verificat al codi actual el 2026-12-03.
- **Àmbit:** aptitud mensual i resums estacionals.
- **Decisió:** els models de consum i import revisats utilitzen per defecte cobertura mínima del 90%. El baseline anual estacional de `normalitzacio.py` considera mesos amb cobertura mínima del 75% i exigeix almenys nou mesos vàlids per any. A `construir_solidesa_estacional_df()`, la qualitat és alta amb almenys tres anys i cobertura mitjana del 90%, i mitjana amb almenys dos anys i cobertura mitjana del 75%; el càlcul de l'estabilitat també filtra al 75%.
- **Justificació:** constants i filtres al codi.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** són criteris de passos diferents i no s'han d'unificar sense una decisió metodològica explícita. El solapament invalida la mostra encara que la cobertura superi el llindar. Aquests valors es limiten a les funcions esmentades; no s'han de generalitzar a altres models sense verificar-los.

## DEC-005 — Referències de predicció de consum

- **Data:** verificat al codi actual el 2026-12-03.
- **Àmbit:** `prediccio_consum.py`.
- **Decisió:** comparar `nivell_recent` (mediana dels tres últims mesos aptes) i `estacional_mateix_mes` (mediana del mateix mes, amb almenys tres observacions).
- **Justificació:** criteris explícits a les constants i funcions de predicció.
- **Alternatives:** no documentades al codi actual.
- **Conseqüències i límits:** són models de referència simples, no evidència que la previsió sigui fiable fora de mostra en totes les sèries.

## DEC-006 — Disponibilitat temporal i backtesting

- **Data:** verificat al codi i tests el 2026-12-03.
- **Àmbit:** previsió i rolling-origin.
- **Decisió:** entrenar només amb mesos anteriors al mes objectiu que ja fossin disponibles a la data d'origen. Avaluar les sèries amb reals aptes propis i mantenir mètriques aparellades sobre la intersecció de mesos vàlids.
- **Justificació:** filtres `mes < target`, `data_disponible <= origen`, i tests de disponibilitat/identitat de sèrie.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** les mètriques aparellades tenen menys observacions que les individuals quan un model no pot predir algun mes; els recomptes s'han de mostrar.

## DEC-007 — Definició de mètriques

- **Data:** implementació confirmada al commit `cd43e7e22267d6c44fe51946188b7e598c30b3ea` (2026-12-03).
- **Àmbit:** backtesting de consums.
- **Decisió:** error amb signe `predicció − real`; MAE, RMSE i biaix comparteixen errors finits; MAPE exclou reals zero. El detall distingeix predicció disponible i mes aparellat. El RMSE s'escala numèricament abans d'elevar errors al quadrat.
- **Justificació:** codi i proves de regressió.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** MAPE té denominador propi; no s'ha de comparar el seu recompte amb el de MAE/RMSE sense mirar les columnes de recompte.

## DEC-008 — Criteris P1/P2/P3 en normalització i base econòmica

- **Data:** 2026-11-30, canvi de conciliació al commit `23652df4a15280c3605b3d9e91e5ddfa8792f205`.
- **Àmbit:** conciliació del consum P1/P2/P3 a la normalització i construcció de la base econòmica tarifària.
- **Decisió a `normalitzacio.py`:** `normalitzar_factures()` considera coherent la suma P1+P2+P3 dins `max(0,5 kWh; 0,5% del consum total)` i marca si els tres components són presents (`normalitzacio.py`, constants i càlcul de `tolerancia_p123_kwh`).
- **Criteri separat a `prediccio_economia.py`:** `construir_base_consum_endesa()` exigeix els tres components i aplica una tolerància fixa de `0,02 kWh` per incorporar la factura a la base mensual P1/P2/P3.
- **Incoherència pendent:** el resum informatiu de `construir_base_consum_endesa()` anuncia `max(0,5 kWh; 0,5%)`, però el càlcul de la funció aplica `0,02 kWh` (`prediccio_economia.py`, càlcul de `tolerancia_p123_kwh` i camp `tolerancia_p123` del resum). Cal decidir i corregir aquesta discrepància en una tasca posterior; aquesta decisió documental no tria quin criteri s'ha de canviar.
- **Justificació i proves:** la fórmula de normalització es comprova al codi; els tests de la base econòmica proven casos conciliats i una diferència d'1 kWh, però no els valors límit de les dues toleràncies.
- **Conseqüències i límits:** la base P1/P2/P3 és més estricta que el filtre de normalització segons els valors actuals. Cap dels dos criteris implica que totes les factures incompletes quedin excloses de l'històric general de consum.

## DEC-009 — Integracions externes

- **Data:** verificat al codi actual el 2026-12-03.
- **Àmbit:** Google Drive i Google Sheets.
- **Decisió:** `invoice_reader` consulta i descarrega PDFs de Drive en memòria; les funcions de `dataframe.py` poden netejar/escriure fulls de Sheets.
- **Justificació:** implementació de les funcions d'API.
- **Alternatives:** no documentades.
- **Conseqüències i límits:** executar Streamlit o helpers de Sheets pot tenir efectes externs. No s'han de llançar durant QA sense revisar el flux concret i l'autorització de la tasca.

## DEC-010 — Contracte de la base documental d'esdeveniments de factura

- **Data:** 2026-12-04; fases 1 i 1.5, commits `534fde5f4a3036d55a0122e260890f309c2a36f1` i `4ecc19865040c59c6c65be4576c0319a9a2e146d`.
- **Àmbit:** normalització d'esdeveniments de factura.
- **Decisió:** una fila representa un document i conserva l'import íntegre a `import_total`; `concepte="total_factura"` n'indica el significat i `categoria` no s'inventa. La classificació documental queda separada de les classificacions econòmiques i de `tipus_factura` preexistents. Una classificació no identificada és revisable, però no converteix per si sola el document en invàlid.
- **Identitat i duplicats:** no es fabriquen identificadors ni procedències. Els documents duplicats es conserven a la base i l'exclusió s'expressa explícitament; no equival a eliminar-los.
- **Dates:** emissió, càrrec previst, disponibilitat i pagament real són camps diferenciats. La data de càrrec i la seva procedència s'informen només quan hi ha evidència d'extracció; càrrec previst no acredita pagament. Disponibilitat i pagament real no s'infereixen.
- **Conseqüències i límits:** absència d'un document no equival a import zero. L'estat d'aquesta base no acredita una conciliació amb pagaments bancaris ni la completesa del registre bancari.

## DEC-011 — Diagnòstics i reconciliació documental

- **Data:** 2026-12-04; fase 1.5, commit `4ecc19865040c59c6c65be4576c0319a9a2e146d`.
- **Àmbit:** validació funcional de la base d'esdeveniments.
- **Decisió:** els diagnòstics són funcions pures i independents de Streamlit. La reconciliació compara recomptes, imports agregats i documents individuals; no fa merges que multipliquin files ni declara correspondències ambigües com a vàlides.
- **Criteris monetaris:** tolerància absoluta de 0,005 euros, sense tolerància relativa. Els imports negatius vàlids es conserven. Imports absents, invàlids o no finits no es converteixen en zero; una suma sense imports vàlids queda absent i les sumes amb valors absents o invàlids s'identifiquen com a parcials.
- **Conseqüències i límits:** els totals descriuen imports documentals, incloent-hi separadament duplicats exclosos i no exclosos; no són imports pagats. Les absències de documents i les classificacions no identificades no provoquen exclusió automàtica.

## DEC-012 — Completesa mensual declarada del registre econòmic

- **Data:** 2026-12-04; decisió explícita del propietari, inclosa l'esmena metodològica final de fase 3.
- **Àmbit:** històric mensual de moviments econòmics per Aigua, Electricitat, Gas i WiFi.
- **Decisió:** el registre es considera sistemàticament complet des de gener de 2022. Des de 2022-01 fins al segon mes anterior a la data de referència, ambdós inclosos, els mesos són complets per defecte; el mes immediatament anterior és provisional i el mes actual parcial. Amb referència 2026-12-04, hi ha 58 mesos complets: 18 de transició (2022-01–2023-06) i 40 prioritaris (2023-07–2026-10); novembre de 2026 és provisional i desembre parcial.
- **Absències:** en un mes complet sense moviments d'un servei, els imports registrats i el recompte d'ocurrències són zero. En mesos provisionals/parcials, una absència de files no és un total mensual zero. Les sumes sense import vàlid continuen nul·les.
- **Separació metodològica:** completesa del registre, representativitat de les observacions i aptitud per predir són camps/criteris diferents. La declaració de completesa és del propietari i no ha estat contrastada independentment amb extractes. Aquesta decisió no canvia els criteris d'ocupació dels models de consum existents. Juliol de 2023 continua sent l'inici predeterminat prioritari; la transició pot alimentar models alternatius.
- **Configuració:** la data de referència és paràmetre explícit i el retard de tancament mensual configurable, amb un mes de retard per defecte. Mesos/serveis es poden excloure explícitament sense crear un sistema complex de cobertura.
- **Conseqüències i límits:** la completesa no acredita la data d'introducció històrica ni que cada moviment sigui un càrrec bancari confirmat. No s'ha de presentar un backtest retrospectiu com a reconstrucció exacta de la informació que existia aleshores.

## DEC-013 — Base mensual dels moviments registrats

- **Data:** 2026-12-04; primera implementació de fase 3 a `historic_pagaments.py`.
- **Àmbit:** agregació per servei i mes a partir dels moviments individuals de DATA.
- **Decisió:** conservar una fila individual amb valors originals, data corregida/efectiva quan correspongui i referència ordinal de lectura. Reutilitzar `preparar_moviments_economics()` i `aplicar_correccions_manuals_moviments()`; no crear identificadors persistents ni reescriure DATA.
- **Agregació:** separar sortides, entrades, saldo net registrat, recompte de moviments i ocurrència. Un mes complet buit rep zeros; imports observats en mesos provisionals/parcials es conserven i s'etiqueten com a parcials, no com a totals definitius. Imports originals negatius no s'alteren; els imports econòmics derivats segueixen la convenció de la normalització existent.
- **Classificació i ús:** conservar ingressos sense classificar-los automàticament com a devolucions confirmades. La data de registre no s'anomena ni s'interpreta com una data de pagament bancari verificada. La base mensual no depèn de tenir factura conciliada; aquesta conciliació és complementària i no és un requisit general dels models de pagaments.
- **Conseqüències i límits:** les referències són ordinals d'una lectura, no claus persistents. El propietari ha validat la funció amb DATA i n'ha reportat els resums reals; això no verifica els moviments amb extractes independents ni avalua la representativitat o l'aptitud predictiva de cada sèrie.

## DEC-014 — Backtesting rolling-origin i semàntica de les prediccions mensuals

- **Data:** 2026-12-04; fases 4.1 i 5.1.
- **Àmbit:** models de sortides econòmiques mensuals registrades.
- **Decisió:** cada origen històric reconstrueix l'entrenament amb la política de retard vigent i torna a ajustar els estimadors existents. Només s'avaluen mesos objectiu que avui consten complets; els horitzons es compten des del mes d'origen i la distància des de l'últim mes complet es mostra separadament. S'inclouen període prioritari i opció amb transició, i finestres recents configurables compatibles amb els models.
- **Mètriques:** ocurrència usa encerts, falsos positius/negatius, exactitud i Brier només per a la freqüència empírica recent. Periodicitat mensual/bimestral són regles deterministes, no probabilitats calibrades. Import condicional s'avalua sobre mesos amb sortida real positiva, independentment de l'encert d'ocurrència. Combinació mensual inclou zeros i compara import ponderat i calendari modal per separat; mètriques d'import són MAE, RMSE, biaix i WAPE, sense MAPE.
- **Semàntica:** `P(ocurrència) × mediana condicional` és un import ponderat per probabilitat, no necessàriament l'esperança matemàtica ni la moda de la distribució monetària. Una predicció absent no és zero; un zero estructural és possible quan el model vàlid prediu probabilitat zero. Els totals poden combinar models independents per servei i només s'agrupen si tots els serveis tenen valor disponible.
- **Conseqüències i límits:** els resultats de backtesting amb orígens mòbils se superposen i no són observacions independents. La política temporal aproxima la disponibilitat, l'històric incorpora correccions acceptades posteriorment i no hi ha snapshots històrics de DATA. La fase 5.2 afegeix una mostra reservada de sis mesos, però no una validació anual independent ni una selecció automàtica definitiva. No s'implementen intervals d'incertesa.

## DEC-015 — Baseline i protocol de validació temporal reservada

- **Data:** 2026-12-04; fase 5.2, validació funcional reportada pel propietari.
- **Àmbit:** comparació futura dels models de sortides mensuals registrades.
- **Baseline fixat:** Aigua — periodicitat bimestral inferida + mediana dels sis últims pagaments; Electricitat — periodicitat mensual + mediana dels tres últims; Gas — periodicitat bimestral inferida + mediana dels tres últims; WiFi — periodicitat mensual + últim pagament vàlid. Entrenament prioritari des de juliol de 2023 i finestra d'ocurrència de 12 mesos. Imports i fase bimestral s'infereixen de l'entrenament de cada origen; no es codifiquen valors observats com a constants. Aquest baseline és comparatiu, no una afirmació d'optimalitat ni un guanyador de producció.
- **Mostra i mètodes:** objectius reservats exclusivament de maig a octubre de 2026. La validació mensual reentrena als orígens d'abril a setembre amb horitzó d'un mes; la planificació fixa genera els sis mesos des d'un únic origen d'abril, sense actualitzar el model durant el període. Els retards 0 i 1 s'avaluen separadament i les comparacions aparellades només utilitzen els mateixos serveis, objectius i tipus de predicció disponibles.
- **Agregació:** els totals conjunts es calculen directament sumant les quatre prediccions independents i els quatre reals. No es calcula un total si falta un valor de qualsevol servei. La suma de les prediccions mensuals successives es manté diferenciada de la predicció acumulada des d'un sol origen.
- **No ajustament:** els resultats reservats no s'utilitzen per modificar models, mínims, finestres o altres hiperparàmetres. No es valida un horitzó anual perquè la mostra només cobreix sis mesos i no s'hi ajusten intervals d'incertesa.
- **Conseqüències i límits:** la reserva és petita i no completament cega perquè l'històric general ja s'havia inspeccionat. Els retards són simulacions de disponibilitat, no snapshots històrics de DATA. Les dates registrades no acrediten càrrecs bancaris verificats. Els increments d'import, inclosos els de l'electricitat, no s'atribueixen causalment a tarifes o consum sense evidència.

## DEC-016 — Caracterització empírica de la incertesa dels pagaments

- **Data:** 2026-12-05; fase 5.3, implementació i validació automatitzada per Codex; validació funcional de les taules mensuals, conjuntes i acumulades reportada pel propietari.
- **Àmbit:** marges descriptius per a les sortides mensuals dels quatre models baseline.
- **Residus i agrupació:** residu = real menys predicció. Només s'usen parelles rolling-origin fora de mostra amb valors finits, objectius de desenvolupament fins a febrer de 2026, entrenament prioritari des de juliol de 2023 i finestra d'ocurrència de 12 mesos. Servei, lead mensual 1–12, retard 0/1 i representació (import ponderat o calendari probable) es mantenen separats; es presenten mostres globals i recents.
- **Estadística i disponibilitat:** percentils empírics amb interpolació lineal de pandas. P25–P75 només és marge operatiu heurístic amb almenys 12 residus; P10–P90 exigeix 20. La disponibilitat matemàtica d'un quantil per si sola no acredita suficiència. Les mostres rolling se superposen i els llindars no garanteixen cobertura.
- **Conjunts i acumulats:** el residu conjunt és suma dels quatre reals menys suma de les quatre prediccions en la intersecció de claus temporals vàlides; no se sumen percentils, variàncies ni MAE individuals. Els acumulats 3/6/12 s'obtenen sumant real i predicció dels leads consecutius des del mateix origen. Horitzons incomplets o amb predicció absent no es converteixen en zero i s'informen separadament.
- **Aplicació:** la predicció central del baseline no canvia. Els marges es desplacen amb els quantils de residu, els extrems inferiors es limiten a zero i els extrems s'ordenen. Els marges completament per sota de la central es conserven i s'identifiquen com a biaix històric; no s'interpreten com a pressupost prudent. La referència P90, si té mostra suficient, no baixa de la central; si no n'hi ha, queda absent. Import ponderat i calendari probable no es barregen.
- **Validació temporal:** els marges reservats es congelen amb desenvolupament fins a febrer de 2026 i s'apliquen a maig–octubre de 2026 separant reentrenament mensual i origen fix, retard 0/1, servei i total conjunt. La disponibilitat dels marges és denominador separat de la cobertura observada. La comprovació preqüencial només usa residus amb objectiu complet a l'origen segons el retard.
- **Conseqüències i límits:** la fase queda completada funcionalment com a caracterització empírica. La reserva ja s'havia inspeccionat a la fase 5.2 i no és validació independent de totes les decisions d'incertesa. Sis mesos i una única finestra acumulada no demostren cobertura futura. Els resultats observats no acrediten cobertura futura fiable; els marges no són garanties ni pressupostos prudents validats. Canvis recents de nivell poden fer poc representatius els residus històrics. No s'ajusten percentils, llindars ni models amb la reserva; no hi ha recalibratge adaptatiu, correcció automàtica del biaix ni escenaris d'estrès.
