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
# Blocs 6 i 7 — decisions addicionals (2026-12-05)

- La capa `models_explicatius.py` és additiva i pura: copia entrades, no fa I/O i conserva camps d'origen. Aptitud física, econòmica i temporal són dimensions independents.
- No s'imputen components, tarifes, dates, potències ni condicions contractuals. Un document econòmicament útil no es converteix per això en dada de consum apte.
- Només `data_disponibilitat` acredita disponibilitat. `data_emissio` pot emprar-se com a aproximació únicament mitjançant una opció explícita i queda etiquetada com a tal.
- Una reconstrucció parcial enumera els components presents/absents i manté el total documental i la diferència separats. Els camps `import_fix` i `import_variable` no es consideren exhaustius de la factura elèctrica; no hi ha components de gas en l'esquema actual.
- El candidat de cost unitari és una ràtio empírica d'import total respecte del consum, no una tarifa contractual. Exclou regularitzacions, imports negatius i duplicats exclosos; requereix consum futur explícit i disponibilitat històrica prou acreditada. No es considera seleccionat.
- La projecció de pagament conserva el mes de consum i assigna, quan existeix, el mes de `data_carrec_prevista`; no reparteix imports bimestrals i sempre deixa `pagament_confirmat=False`.
- Comparacions de models només són aparellades quan coincideixen les claus de servei, origen i mes objectiu, i cada entrada és única per clau.
- La base WiFi és només un esquema per registrar import, inici/fi, canvis coneguts i procedència; no s'inventa cap venciment ni promoció.
- `visavis_v8.py` es manté intacte. El prototip `app_next` usa funcions pures i dades sintètiques; no importa adaptadors Google, auth ni secrets.

## DEC-017 — Polítiques temporals separades per a models explicatius

- **Data i estat:** 2026-12-05; implementació i proves sintètiques, pendent d'avaluació real.
- **Decisió:** `acreditada` requereix `data_disponibilitat`; `emissio_aproximada` usa `data_emissio` només si s'ha seleccionat explícitament. No hi ha fallback per fila. La política acompanya les mostres, calendari, prediccions i mètriques.
- **Tall temporal:** el període de consum ha d'haver acabat a l'origen, les factures no poden haver-se emès/disponibilitzat després de l'origen i els camps declarats requerits han de ser presents i vàlids. Les regularitzacions i duplicats exclosos no formen part del candidat recurrent.
- **Conseqüències i límits:** la disponibilitat històrica retrospectiva no es pot verificar sense snapshots. El backtest limita la normalització documental al subconjunt visible en cada origen; DATA es reconstrueix amb el retard declarat i es filtra a l'origen pel model baseline. Correccions manuals actuals del registre poden no reflectir el coneixement contemporani de l'origen.

## DEC-018 — Components econòmics i calendari explicatiu

- **Decisió:** estimar només components per als quals s'han declarat un camp d'origen, mode i dades suficients. Els modes disponibles són import per factura, prorrata per dies, import per consum i factor sobre base explícita. Cap mode crea una tarifa contractual per defecte.
- **Calendari:** cadència, durada, retard d'emissió i retard de registre s'infereixen de files elegibles visibles a l'origen. Pagaments inferits només s'estimen amb dates de registre i parelles aportades; dates de factura i registre continuen diferenciades. Es permeten diverses factures per període i mes.
- **Absències:** si no hi ha evidència temporal o monetària suficient, el camp queda absent amb estat explicatiu. Cap factura absent es converteix en import zero i cap data prevista es marca com a pagament confirmat.
- **Estat:** infraestructura en fase sintètica; els components disponibles dels parsers no demostren cobertura contractual ni representativitat.

## DEC-019 — Avaluació rolling-origin de candidats explicatius

- **Decisió:** cada candidat rep còpies de les factures aptes sota una política única i dels mesos complets de moviments visibles a l'origen; el període de transició és opt-in. La mostra reservada maig–octubre de 2026 no es processa per al diagnòstic ni es crida per candidats/baseline; moviments d'entrada posteriors a febrer de 2026 es tallen abans de construir l'històric del backtest.
- **Comparació:** baseline i candidat es reporten per servei, política i horitzó; mètriques individuals mantenen cobertura pròpia, i les mètriques aparellades utilitzen exclusivament casos amb real i ambdues prediccions. Una predicció sense mes de pagament concordant no entra a la mètrica mensual.
- **Límits:** és una infraestructura de proves sintètiques, no una execució real ni una selecció de model. Els moviments d'entrenament anteriors al límit encara incorporen correccions retrospectivament acceptades i no hi ha snapshots històrics de Sheets. No s'ha definit ni validat un candidat explicatiu de pagament que vinculi el cost estimat amb caixa sense assumir pagament integral immediat.

## DEC-020 — Prototip offline i importació local estructurada

- **Decisió:** `app_next` continua desacoblat del mòdul original. La capa de domini aplica un únic filtre de període als resums comparables; la pantalla de prediccions utilitza una font separada i explícitament sintètica.
- **Dades de diagnòstic:** factures i moviments només s'introdueixen com a CSV locals seleccionats explícitament; no hi ha crida automàtica a Google, Drive o secrets. Les coercions CSV de dates/imports malformats s'etiqueten i no es converteixen en zero.
- **Conseqüències:** `visavis_v8.py`, DATA i mecanismes d'accés no es modifiquen. No es decideixen encara navegació, autenticació ni desplegament.

## DEC-021 — Candidat explicatiu complet d'aigua i importació estructurada

- **Data i estat:** 2026-12-05; implementació i validació sintètiques. Validació amb exports reals pendent del propietari.
- **Normalització:** quan són presents els camps del contracte físic, la base explicativa delega a `normalitzacio.construir_consums_df()` i pren-ne l'aptitud consolidada. Les magnituds es mantenen per unitat; gas conserva m³ i kWh diferenciats. La importació CSV descodifica estructures imbricades només quan són JSON vàlid; no s'utilitza `eval`. S'afegeix export/import JSON estructurat per a l'intercanvi sense text íntegre de PDF.
- **Candidat d'aigua:** estima components documentals amb les regles explícites disponibles i consum amb el predictor existent. No suma alhora un subtotal i els seus components; no puntua total parcial; exclou imports documentals negatius de l'entrenament recurrent, sense convertir-los a valor absolut. El calendari econòmic s'estima amb correspondències seleccionades visibles a cada origen i manté el factor observat de registre/document; no pressuposa liquidació íntegra ni immediata.
- **Rolling-origin:** les factures crues es filtren abans de normalitzar a cada origen i les correspondències s'obtenen només amb les factures/moviments disponibles al tall. Les correccions manuals acceptades avui són retrospectivament conegudes i no reprodueixen snapshots històrics. El període de desenvolupament acaba el febrer de 2026; maig–octubre de 2026 queda reservat i fora del càlcul.
- **Importació i privadesa:** la pantalla de diagnòstic només llegeix fitxers locals triats explícitament. Les apps Streamlit independents no comparteixen `session_state`; JSON de factures i CSV local de moviments són el pont. No es mostren observacions lliures ni text íntegre del PDF; el CSV de moviments s'exporta només amb acció explícita des de la pantalla diagnòstica existent.
- **Límits:** correspondències document-moviment i dates registrades no acrediten pagaments bancaris. Només s'avaluen imports complets; absència de dada/predicció no és zero. El candidat continua sintètic fins a validació del propietari; no s'ha ajustat ni seleccionat cap model amb la reserva.

## DEC-022 — Snapshot injectable i font de fitxers locals de `app_next`

- **Data i estat:** 2026-12-05; implementat i provat amb fixtures sintètiques, sense validar exports reals.
- **Contracte:** `FinanceDataSnapshot` conté classe/noms de font, SHA-256 de contingut, versió d'esquema, hora UTC de càrrega, rang temporal observat, moviments originals, transaccions de presentació, factures i qualitat de validació. El rang observat no acredita completesa. Els frames es passen per còpia però continuen sent mutables.
- **Importació:** només després d'escollir el mode local i fitxers CSV. DATA exigeix columnes esperades; factures requereixen `import_total`. Dates/imports absents o invàlids es mantenen absents i es reporten. No s'interpreten observacions ni text PDF a la UI, no es desen dades al repositori i no es fan crides a Google.
- **Filtres/resultats:** el període visual opera sobre un DataFrame separat; el servei de model rep tots els moviments del snapshot. El resultat de sessió porta el fingerprint, i es descarta quan canvia la font. El demo sintètic és una opció explícita i no és fallback per un CSV local absent.
- **Límits:** sense caché persistent, accés extern, auth, configuració persistent ni promesa de completesa; els uploads romanen en memòria de la sessió Streamlit.

## DEC-023 — Paritat conservadora amb el dashboard existent

- **Data i estat:** 2026-12-05; referències pures i tests amb resultats independents.
- **Decisió:** les sumes conserven signes originals. Resums purs reprodueixen les fórmules centrals `Income`, `Oci`, `Fixe`, `Oci+Fixe`, balanç i esforç; cap mes absent s'omple amb zero per a una font local sense garantia de completesa. Percentatges amb denominador zero/absent són NA.
- **Evidència:** fixtures cobreixen import negatiu, ingrés zero/negatiu, categoria absent, regularització, anys/mesos incomplets, canvi d'any, filtres combinats, acumulats i importació de files malformades. És paritat de fórmula sintètica, no comparació contra `visavis_v8.py` executat ni contra DATA.
- **Diferències conegudes:** la graella `bf` original preomple zeros; la font local no. Es detecta a `visavis_v8.py` un esforç mensual que usa ingressos del mes anterior quan l'ingrés actual és zero i una referència a `fixe_serveis_globar` que sembla `NameError` durant l'execució del script i pot interrompre la construcció de les pestanyes. No s'ha alterat ni importat l'aplicació original. L'alternativa segura evita copiar aquestes incoherències.
- **Aprovació pendent:** equivalència final de denominadors, zero-filling amb evidència de completesa, mitjanes mensuals, límits i navegació abans de substituir cap funcionalitat.

## DEC-024 — Fase del calendari explicatiu i factures potencialment pendents

- **Data i estat:** 2026-12-05; correcció i regressions verificades amb dades sintètiques. Els resultats reals de referència són aportats pel propietari i no s'han recalculat.
- **Decisió:** inferir la cadència en mesos i conservar-ne la fase entre orígens. No desplaçar els períodes a l'endemà de cada origen. Si el període inferit ja ha començat però encara no ha acabat a l'origen, es manté com a període en curs; els períodes ja acabats s'ometen.
- **Imports de període:** quan la durada empírica és compatible amb la cadència mensual inferida, s'utilitzen límits de mes; si no, es manté la durada observada en dies. L'import estimat s'associa a les claus exactes d'inici/fi del període.
- **Factures conegudes:** una factura emesa sense moviment observat es representa com a `possible_pendent_no_confirmat`. Només se'n projecta la data de registre amb un retard empíric suficient; l'absència de correspondència no demostra impagament. Sense evidència de calendari, el resultat queda no disponible, no zero.
- **Aptitud temporal:** les polítiques `acreditada` i `emissio_aproximada` continuen separades. El retard 0/1 limita els mesos complets de moviments d'entrenament, no canvia dates documentals ni confirma càrrecs.
- **Límits:** els moviments només permeten mètriques d'ocurrència i import de sortides mensuals. Els imports documentals futurs es resumeixen com estimacions; no es puntuen contra un import real si no hi ha una correspondència factura-període futura unívoca i suficientment completa.

## DEC-025 — Identificadors de taules i informe de validació explicatiu

- **Decisió:** les taules del diagnòstic `diagnostic_models_explicatius.py` utilitzen títols immediatament visibles amb identificadors estables EXP-01–EXP-15, capçaleres explícites i unitats als noms de camps monetaris.
- **Correspondència:** EXP-01 cobertura; EXP-02 unitats/duplicats; EXP-03 classificació; EXP-04/05 aptitud temporal; EXP-06 dates; EXP-07/08 reconstrucció econòmica; EXP-09 detall documental; EXP-10 configuració; EXP-11 mètriques; EXP-12 prediccions; EXP-13 conciliació/calendari econòmic; EXP-14 auditoria temporal del calendari; EXP-15 acumulats. Les taules encara no calculades es mostren com a pendents, sense reutilitzar identificadors amb altres significats. `MOV-01` identifica el resum auxiliar de moviments locals.
- **Exportació:** l'informe Markdown es construeix a partir dels DataFrames ja calculats a la sessió, amb recompte total, capçaleres, estat buit/absent i truncament explícit. Exclou text lliure i identificadors documentals innecessaris; no repeteix lectures ni backtests.
- **Memòria de sessió:** els resultats de backtest es reutilitzen en canviar filtres de visualització i s'invaliden quan canvien fonts o paràmetres de càlcul.

## DEC-026 — Migració recognoscible de les pestanyes originals a `app_next`

- **Data i estat:** 2026-12-05; implementació i AppTest amb fixtures sintètics. Revisió visual del propietari i validació amb exports reals pendents.
- **Navegació:** les pestanyes originals es presenten primer, en l'ordre Distribució mensual, Vista anual, Històric, Models i Configuració. Les seccions noves Prediccions i Factures i consums es mantenen separades, sense substituir contingut original.
- **Arquitectura:** les agregacions, sèries de categories/conceptes, tendències i matrius són funcions pures a `app_next/domain/finance.py`; `ui.py` només compon controls, mètriques i gràfics. Els filtres de visualització no retallen la font que reben els serveis predictius.
- **Fórmules:** es conserven els signes DATA i les fórmules conegudes d'Oci/Fixe, balanç, esforç, prorrateig rudimentari i mitjanes. Els denominadors absents/zero es protegeixen. La font local no omple mesos absents amb zero, de manera que les mitjanes/sumes d'una graella incompleta poden diferir; l'equivalència numèrica es marca parcial, no demostrada per coherència interna.
- **Configuració i informació lliure:** límits Oci editables només durant la sessió actual; no es llegeix ni es modifica el full `limits`. Les observacions `Obs` continuen fora de la taula de detall. Totes dues diferències queden explícites a la matriu de migració.
- **Gràfics agregats:** `type_plot_overlays()` reconstrueix de forma pura les línies d'ingressos/despeses i el benefici acumulat de `plot.generate_plot`; períodes sense ingrés o despesa observada queden fora de l'acumulat, sense zeros inferits.
- **Validació:** `test_app_next.py` verifica les sèries/tendències i overlays amb imports negatius i mesos absents i renderitza l'aplicació amb AppTest offline. No s'ha importat/executat `visavis_v8.py`, ni accedit a serveis externs o dades personals. La paleta completa, l'espaiat i el comportament píxel a píxel no es declaren equivalents.

## DEC-027 — Mostra de calendari separada de la mostra física

- **Data:** 2026-12-05.
- **Decisió:** les dates de període, emissió i registre s'infereixen des d'una mostra documental as-of, sense exigir aptitud física per al model de consum. L'entrenament físic conserva els seus filtres originals. Si la fase del cicle cau dins l'últim dia inclusiu conegut, el període següent comença l'endemà: s'evita tant saltar una cadència completa com solapar períodes.
- **Estats:** període documentat, període projectat, possible factura pendent no confirmada i calendari insuficient continuen sent diferents. Un registre probable passat però encara no observat per retard de completesa no es trasllada a un mes futur ni permet declarar un zero estructural.
- **Límits:** la fase i el retard són inferències retrospectivament limitades; no confirmen pagaments. El baseline de pagaments continua fent servir les mateixes claus i la mateixa funció consolidada.

## DEC-028 — Camps econòmics dels parsers d'Endesa i Naturgy

- **Data:** 2026-12-05; inspecció estàtica.
- **Estat actual:** Endesa modern i antic extreuen un import total; l'antic també preserva lectures tarifàries P1/P2/P3, valors de lectura, ajustos i consums, però aquests camps no són imports monetaris de components. Naturgy conserva la procedència del total (Total a pagar, IMPORTE TOTAL o import no identificat) i blocs de lectures/consum m³-kWh; no s'observa una descomposició monetària dels components.
- **Proposta:** afegir un parser lateral pur per identificar línies de concepte, imports, unitats/base, període i procedència, sense alterar el resultat consolidat. Fixtures sintètiques primer; validació del propietari amb mostres representatives de companyia, plantilla i període abans d'usar els camps. No assumir que qualsevol línia fiscal és incorrecta ni reconstruir imports absents com a zero.

## DEC-029 — Consum d'un període que travessa l'origen

- **Decisió:** per estimar un període de factura iniciat abans del mes d'origen, generar també la predicció mensual dels mesos previs a l'origen que el període cobreix. El predictor rep només la mostra disponible a l'origen; no s'incorporen lectures posteriors ni es fabriquen observacions. Si l'històric no permet estimar el consum requerit, es conserva l'import absent.
- **Pendents:** les factures potencialment pendents amb registre probable conegut anterior a l'origen no es traslladen al futur ni bloquegen altres mesos; una data de registre impossible d'estimar manté el candidat no disponible. El candidat d'aigua continua experimental i el baseline no canvia.

## DEC-030 — Contracte lateral de components d'electricitat i gas

- **Decisió:** els components es representen en format llarg, amb document, servei, naturalesa/causa, pàgina, etiqueta d'origen, valor original i numèric, unitat, rol (total, component, preu unitari, quantitat o factor), nivell agregat/subcomponent, estat i motiu. Els agregats es descarten quan hi ha desglossament del mateix grup; totals, preus unitaris i quantitats no entren a la suma de components. Absències no són zero; valors ambigus queden revisables.
- **Implementació:** `components_economics.py` és un extractor pur sobre text proporcionat localment, independent dels parsers consolidats. `diagnostic_components_economics.py` accepta només PDFs triats expressament, els processa en memòria i exporta estructures sense el text complet. Les plantilles reals encara no estan verificades.
- **Modelatge:** el helper explicatiu només prepara files ordinàries, no duplicades, temporalment disponibles, amb component monetari explícit i identificador. Un total candidat només s'emet si tots els components requerits pel caller tenen el mínim d'observacions; si no, queda pendent. No s'infereixen tarifes contractuals ni es modifica la mostra reservada.

## DEC-031 — Traçabilitat d'EXP-14 i context segur CMP-03

- **Data i estat:** 2026-12-06; correccions i regressions verificades amb dades sintètiques. Resultats reals de backtesting i observacions de PDFs comunicats pel propietari; Codex no els ha carregat ni verificat.
- **EXP-14:** el diagnòstic no reconstrueix una traça a partir del calendari cru ni torna a calcular la predicció. El backtest conserva la traça retornada pel candidat i la fusiona amb el calendari amb clau de període explícita i cardinalitat un a un; duplicats en la traça són error, i els mesos estructurals es conserven. EXP-12/14 informen recompte global i visible i permeten exportació completa quan la taula visual és truncada.
- **CMP-03:** el context lateral exposa cues documentals seleccionades, tokens d'import/unitat i posicions relatives a la pàgina, mai text íntegre, identificadors personals ni contingut PDF cru. Les metadades inclouen data d'emissió explícita, firma opaca de plantilla i partició temporal. Una data desconeguda no s'interpreta com a mostra de desenvolupament.
- **Contracte de components:** rol i unitat es mantenen diferenciats (inclòs EUR/kWh davant kWh). Import, base/subtotal, percentatge, quantitat i factor no són intercanviables. Absència, ambigüitat, zero explícit i no-aplicabilitat documentada són estats diferents. No sumar repetidament el mateix component ni famílies agregades/subcomponents que se superposen.
- **Ajust empíric:** no afinar regles amb mostra reservada o amb data d'emissió desconeguda. Els exemples reals comunicats (Naturgy sense total/component identificable; Endesa amb un cas només IVA i un total sense desglossament) no acrediten cobertura general ni justifiquen guesses al parser.
- **Abast:** els parsers consolidats, paràmetres predictius i imports calculats no s'han canviat. La pantalla lateral continua essent una eina local opt-in sobre fitxers triats pel propietari.

## DEC-032 — Imports contextuals del prototip lateral i interpretació dels signes

- **Data i estat:** 2026-12-06; regressions sintètiques superades. Els tokens i resultats PDF d'aquest registre són comunicats pel responsable metodològic, no comprovats per Codex.
- **Imports sense EUR:** l'extractor lateral només assigna rols monetaris sense símbol quan hi ha una etiqueta monetària explícita i un únic token, o quan la fila tabular compleix un patró específic. IVA de quatre columnes requereix percentatge duplicat coincident, base, quota i concordança a cèntims; hidrocarburs requereix tres tokens, kWh i producte quantitat×preu coherent a 0,01 €. La resta continua absent/ambigu. Els signes originals es mantenen.
- **Fiscalitat:** `percentatge_iva` requereix context explícit IVA; etiquetes genèriques `impuesto/impost` no es converteixen en percentatge d'IVA. Base, percentatge i quota tenen rols diferenciats. La coincidència aritmètica només justifica l'assignació de rols d'aquella fila, no prova que la factura sencera estigui reconstruïda.
- **Duplicació i context:** totals idèntics repetits entre pàgines es compten i es dedupliquen per a la comparació; totals diferents queden ambigus. CMP-03 conserva components extrets i revisables, rols/valors/unitats, secció/família, cues, valors numèrics curts i posició relativa, sense text PDF cru.
- **Auditoria estàtica de signe:** `parse_european_decimal()` preserva el signe i `parse_naturgy()` no aplica valor absolut; `build_ae_economic_dataframe()` també conserva `import_total`, però etiqueta un negatiu com a `abonament` segons el signe, sense provar-ne la causa documental. La conciliació econòmica converteix la classificació `abonament` a `-abs(import_total)` al camp de signe econòmic; això és una convenció econòmica i no ha de substituir ni reescriure l'import documental original.
- **Discrepància +29,63/-29,63:** EXP-09 i CMP-03 reporten signes oposats, però no hi ha evidència que identifiquin el mateix PDF. No s'infereix canvi de signe ni correspondència. La verificació local exigeix comparar `fitxer_id`, `hash_pdf`, número de factura/emissió, import original del parser consolidat, classificació/causa, tokens i pàgina del context lateral; només després es pot atribuir una diferència a parser, normalització o documents diferents. No s'usa Sheets com a substitut del document.
- **Abast:** sense canvis a parsers consolidats, models, conciliació, imports consolidats o sistemes externs; no s'han obert els PDFs reals.

## DEC-033 — Signe monetari capturat abans de la conversió i CMP-04 local

- **Signe del parser:** quan `amount_after_label()` troba un valor després d'una etiqueta monetària, el signe ASCII o Unicode forma part del grup numèric capturat. Es normalitzen les variants Unicode de més/menys abans de `parse_european_decimal()`. Això evita perdre un signe negatiu per una captura parcial i manté decimals europeus i separadors de milers. L'import documental no es converteix en valor absolut ni s'alteren altres estratègies.
- **Propagació:** les regressions cobreixen els callers d'Endesa i Naturgy, el manteniment de l'import negatiu a normalització/AE i la seva interpretació econòmica posterior. La classificació per signe d'AE continua sent una regla existent; el signe no prova per si sol la causa documental.
- **CMP-04:** text PDF triat explícitament visible només a la sessió local, per pàgina i en ordre, incloent representacions del parser consolidat i extractor lateral. El text original no s'afegeix a exportacions CMP-01/02/03 ni a logs/fitxers. L'anonimització automàtica és incompleta per disseny; la descàrrega conté només l'edició revisada i confirmada explícitament, amb identificador documental anònim i data d'emissió.
- **Privacitat:** CMP-04 no certifica que el text sigui anònim. La persona que revisa ha de verificar manualment el contingut abans d'exportar. L'exportació conjunta només incorpora documents editats i confirmats en la sessió.
- **Estat d'evidència:** canvis i proves amb fixtures/text sintètic; no s'han obert PDFs reals ni executat Streamlit. Cal revisió local amb documents representatius abans d'avaluar cobertura o anonimització real.
- **Validació automatitzada:** les cinc proves focals passen; la suite analítica explícita de 14 mòduls dona 229 passades i dos warnings de dependències. Aquest resultat no és una prova de cobertura sobre PDFs reals.

## DEC-034 — Identitat CMP-04, representacions i fixtures econòmiques (2026-12-07)

- **Identitat i estat:** l'ID documental CMP és `DOC-` + prefix hexadecimal del fingerprint SHA-256 del PDF (24 caràcters), independent de l'ordre de càrrega. Les claus de widget de companyia, emissora, text revisat i confirmació empren el fingerprint complet. Si es torna a carregar el mateix PDF, es conserva l'edició d'aquell document; un PDF diferent rep ID/claus diferents. CMP-01/02/03/04 i els TXT fan servir el mateix ID.
- **Dimensions documentals:** `companyia` identifica la família/parser (Endesa o Naturgy), `companyia_grup` el grup, `servei` (Electricitat/Gas), `comercialitzadora_emissora` la comercialitzadora triada/identificada i `plantilla_id` la plantilla explícita elegible o una firma opaca. No inferir el contingut de components des de la firma.
- **Dates:** CMP-03 reconeix `Fecha emisión factura` i `Fecha de emisión`, a més de formats català/castellà existents; no completa dates absents. Els documents fora del tall o sense data no s'usen per calibrar components.
- **Diagnòstic de representació:** `normalize_text()` només normalitza caràcters/espais horitzontals i preserva línies; `compact_text()` col·lapsa blancs per als parsers consolidats. CMP-02 treballava amb text extret per línia. La causa de `etiqueta_present_sense_import_euro` amb símbol a la línia següent era el límit d'extracció línia-a-línia, no l'eliminació del símbol per normalització. L'associació adjacent és limitada a etiquetes explícites i a un únic token monetari.
- **Jerarquia de reconstrucció:** els resums i totals es conserven com a traça però no se sumen amb el detall. Base imposable/subtotals/percentatges són rols no sumables. Repeticions conegudes de trams `terme_variable_tram`, `energia_resto` i `lloguer_comptador` es sumen amb `tram_id`/línia; repeticions no traçables d'altres components continuen ambigües. Imports, signe, unitats, quantitats, preu unitari, dies i font de línia es conserven.
- **Consum:** `consum_acces_p1/p2/p3` és quantitat física no sumable i resta separat dels components comercials Happy/resto. `consum_fisic_m3/kwh` no es confon amb kWh de regularització econòmica. Absències no són zeros.
- **Privacitat/exportació:** CMP-04 desa text només a l'estat de la sessió actual. L'opció per defecte filtra línies econòmiques; el text complet requereix elecció i avís. QR/control s'eliminen del text diagnòstic, l'anonimització és incompleta per disseny i la descàrrega exigeix confirmació manual. El TXT només conté el text revisat i metadades anònimes estructurades.
- **Evidència limitada:** les reconstruccions Naturgy/Endesa són fixtures sintètiques basades només en DOC-001 i DOC-003 dins del tall. DOC-002/004/005 no s'usen per afinar regles de components. L'algoritme no confirma pagaments ni valida comptes bancaris.
- **FIN-B06-T13:** queda pendent comparar localment, amb identificador/hash, DOC-001 i EXP-09 (+29,63/-29,63). Cap dada històrica s'ha modificat ni s'infereix que el pagament també sigui erroni.

## DEC-035 — Contracte de completesa per plantilla i Naturgy ordinària (2026-12-07)

- **Abast del contracte:** no comptar com a absents requisits genèrics d'altres serveis o estructures tarifàries. Només s'avaluen components exigits/condicionals per perfils explícits: Naturgy gas ordinari, Naturgy rectificativa i Endesa Tempo Happy. Plantilles no reconegudes queden `no_identificada`, sense reclamar completesa.
- **Estats diferenciats:** requisits, condicionals, absències, ambigüitats, no-aplicabilitat acreditada i valors zero explícits s'informen separadament. La coincidència de la suma amb el total no és suficient per declarar `completa_per_contracte`; cal satisfer els requisits, resoldre els condicionals, tenir total inequívoc i no tenir repeticions/superposicions ambigües. Es conserva `parcial_no_concloent` quan hi ha evidència pendent.
- **Modelització:** la cobertura monetària no implica disponibilitat de variables explicatives. CMP-01 informa separadament la completesa de quantitats, tarifes i dies requerits pel perfil. CMP-02 exporta aquests valors com a camps estructurats amb unitats i procedència, no només com a text de context.
- **Naturalesa documental:** la naturalesa i causa a nivell de document es resolen amb el text complet; els valors originals per pàgina es conserven a `naturalesa_documental_local` i `causa_documental_local`. Una rectificativa no queda ordinària en algunes files perquè l'evidència aparegui en una altra pàgina.
- **Càrrecs diaris de gas:** terme fix i lloguer només s'extreuen quan etiqueta, quantitat de dies, tarifa EUR/dia i import monetari formen el bloc contextual esperat i el producte concorda a cèntims. No s'associa el subtotal o la fila següent per proximitat. Imports originals i text d'origen queden intactes.
- **Evidència real reportada:** el responsable metodològic comunicà 668 files d'exportació i reconstruccions exactes per a dues mostres reals, totes dues encara parcials: Naturgy rectificativa -29,63 € (5 components; 15 incidències genèriques) i Endesa Tempo Happy 47,64 € (10 components; 17 incidències genèriques). Codex no va accedir a PDFs ni a l'exportació real.
- **Mostra de desenvolupament:** la Naturgy ordinària de 15/02/2026 s'incorpora com a fixture sintètica derivada de la descripció del propietari (data dins del tall 28/02/2026). El càlcul esperat és 8,27 + 2,48 + 4,00 + 0,35 + 1,22 + 3,43 = 19,75 €. No es modifica el parser consolidat. Energia XXI/PVPC queda exclosa de calibratge fins que la data d'emissió s'acrediti; la relació aritmètica del document compost Endesa no es converteix en regla.
- **CMP-04:** la selecció inicial preserva etiquetes econòmiques de terme fix/variable. L'anonimització redacciona referències contractuals i de comptador amb etiqueta, però no es considera completa; l'usuari ha de revisar el text abans d'exportar.
- **DEC-036 — Energia XXI PVPC i separació d'evidència aritmètica (2026-12-07):** el perfil lateral conserva cada tram documental com a fila independent. P1/P3 només s'assignen amb etiqueta explícita; un tram sense etiqueta queda identificat com a tal. No s'infereix P2 per suma de quantitats ni una tarifa unitària per al cost d'energia quan el document no la dona. Per potència anual es conserven `EUR/(kW*any)`, kW, dies i divisor literal; per energia `EUR/kWh` i kWh; per càrrecs diaris, tarifa EUR/dia i factor literal. L'import extret preval com a evidència documental; el valor de fórmula és derivat, separat i amb estat propi. Per al tram de 6,64 €, la fórmula indicada dona 6,63387862 € i queda `diferencia_revisable` (~0,00612138 €); no es modifica cap tolerància ni s'introdueix un residual com a component. La coincidència total de fixture (32,17 €, residual 0) no resol aquesta discrepància ni els trams sense etiqueta. Validacions positives i etiquetes fiscals explícites no es guarden com a ambigüitat: la validació positiva va a `estat_validacio_aritmetica`, i l'origen explícit a `procedencia_extraccio`. Resums repetits no poden anul·lar paràmetres presents al detall. La data d'emissió 2026-01-27 és confirmació manual del propietari, no extracció ni valor codificat; el càrrec documental no implica pagament bancari. L'evidència de codi és sintètica; manca revisió local del PDF.

## DEC-037 — Estat explícit de components condicionals i aptitud (2026-12-07)

- Les observacions descriptives no són ambigüitats efectives. El contracte conserva camps separats per estat d'extracció, estat del valor, ambigüitat efectiva, observacions, procedència i validació aritmètica.
- Regularització, abonament, descompte, altres càrrecs i interessos només són requisits condicionals quan el document els activa o els deixa indeterminats; absència d'indici significa `no_activat`, no zero. La no-aplicabilitat requereix evidència explícita. Els trams PVPC sense etiqueta són condicionals i no s'exigeixen universalment.
- Total ambigu/no identificat impedeix declarar aptitud de modelització sense revisió. Completesa monetària, completesa de paràmetres i aptitud predictiva són dimensions diferents.
- Els imports 6,64 € i 0,74 € es mantenen com a imports documentals, amb diferències calculades independents i estat revisable. No s'ajusta tolerància ni s'afegeix el residual com a component.
- Les dates manuals de CMP-04 es vinculen al fingerprint SHA-256 complet; identificador, companyia i total es mostren al costat del control. No es fixen dates per document al codi.

## DEC-038 — Comparació retrospectiva del signe i processament massiu (2026-12-07)

- L'auditoria T13 executa dues estratègies sobre el mateix text, etiqueta i finestra: captura antiga sense signe i captura corregida. Això aïlla el possible efecte del signe. Imports històrics només es comparen separadament quan el hash documental identifica una correspondència única; aquesta comparació no prova un pagament bancari.
- T14 és un processador pur dels bytes lliurats explícitament a la sessió local, amb ID estable derivat de SHA-256, deduplicació que conserva les files de fitxer, errors aïllats per document i categories temporals separades. Les dades de reserva/post-tall/de data desconeguda no s'utilitzen per ajustar regles.
- Exportació compacta: MAS-01…MAS-07 i SIG-01…SIG-03, CSV independents més resum Markdown. S'exclou text PDF, CMP-03 tokens i identificadors personals innecessaris. Les taules informen denominadors, recomptes, percentatges i magnituds; totals no acreditats i imports absents no es converteixen en residual zero.
- Qualsevol lectura de carpeta o Drive és explícita i de només lectura; cap font es processa automàticament. El diagnòstic no modifica parsers consolidats, historial, conciliació ni models.

## DEC-039 — Completesa condicional, diagnòstic massiu i traçabilitat (2026-12-07)

- Els condicionals es classifiquen separadament com activats, no activats, indeterminats o no aplicables. Un títol genèric de secció sense import ni evidència d'aplicació no activa automàticament «altres càrrecs»; l'absència continua absent, mai zero. Els trams PVPC sense etiqueta només són exigibles si hi ha evidència d'activació, no quan consten P1/P2/P3.
- Completesa monetària, completesa de paràmetres, coincidència aritmètica, aptitud temporal i evidència física són dimensions separades. Un total ambigu o una condició indeterminada no permet presentar el document com a apte sense advertiment; ni completesa documental ni quantitat física aïllada acrediten representativitat o aptitud predictiva.
- Les dates d'emissió laterals s'accepten només amb etiqueta explícita. Les acreditacions manuals s'indexen pel SHA-256 complet i es poden transportar com a JSON portable; no es codifiquen dates per document ni s'infereix emissió a partir de càrrec/consum.
- Els diagnòstics massius utilitzen IDs estables, denominadors explícits i correspondències individuals sense multiplicar files. Residual documental únic i diferències de fórmules no additives es mostren separadament; la taula de discrepàncies conserva cada línia origen/tram. MAS-08 amplia la selecció a causes/impactes de la mostra de desenvolupament; SIG-04 separa imports històrics només amb hash unívoc.
- L'exportació ZIP inclou totes les taules MAS-01…MAS-08 i SIG-01…SIG-04, però no text PDF ni tokens CMP-03 indiscriminats. Per obrir un document del lot en CMP-01/02/03/04 es reutilitzen en memòria els bytes ja carregats; CMP-04 només permet exportar text editat després de revisió i confirmació explícita.
- Qualsevol valor històric emmagatzemat, normalitzat o signat és una columna diferent; la comparació no acredita un pagament bancari. Les dates manuals continuen vinculades al fingerprint i no alteren l'extracció del parser consolidat.

## DEC-040 — Disponibilitat predictiva per component i fiscalitat traçable (2026-12-07)

- Un diagnòstic de component no hereta l'estat global de la factura. MAS-09 (proposta T06/T07, encara no implementada) ha de donar aptitud independent per: potència elèctrica; energia elèctrica; terme fix de gas; terme variable de gas; comptador/altres costos fixos; fiscalitat; i reconstrucció global de factura.
- Contracte de fila proposat: `document_id`, `hash_pdf`, `component_predictiu`, `tram_id`, servei/plantilla/naturalesa, règim i vigència tarifaris, període facturat, emissió i procedència, timestamp o estat de disponibilitat real a cada origen, valor/quantitat/preu/unitat, import literal i calculat, base/tipus/quota fiscals, procedència/confiança, estat d'extracció/validació, duplicat/solapament, aptitud i motiu d'exclusió.
- Camps mínims: potència exigeix kW o capacitat contractada, tarifa/unítat/interval i càrrec atribuïble; energia exigeix kWh físics i període, tarifa/regim i import no duplicat amb peatges; gas fix exigeix dies, tarifa diària i càrrec; gas variable exigeix quantitat física en kWh o m³ i factor de conversió si s'aplica, tarifa i import; comptador/altres costos exigeixen evidència de periodicitat i aplicabilitat; fiscalitat exigeix base, percentatge i quota correctament vinculats i règim temporal.
- Els components fiscals es vinculen explícitament per `tram_id`: `impost_electric` només pot associar base i percentatge d'impost elèctric; `iva` només la base i taxa d'IVA. No es replica una taxa fiscal sobre tots els components. Una factura parcial pot donar components fiables, però el total complet requereix tots els components exigits, absència d'ambigüitats/duplicacions i reconciliació monetària dins el llindar acordat.
- Un predictor només pot usar informació disponible a l'origen. `data_emissio` no és substitut de la data real de disponibilitat/càrrega històrica; si aquesta no existeix, l'aptitud as-of queda desconeguda i el valor no s'utilitza com si s'hagués conegut aleshores. Reserva i dades posteriors al tall queden excloses de selecció/calibratge.
- Quantitats de regularitzacions/abonaments no són consum físic sense camp de quantitat físic identificat i validat. Rectificatives i valors negatius poden informar la dimensió monetària amb etiqueta/causa, però no s'absoutitzen ni es confonen amb energia consumida. Règims, solapaments i duplicitats s'han de resoldre o marcar abans d'aptitud.
- Data d'emissió lateral: es manté l'extracció independent per transparència; s'ha afegit reconeixement exacte de `emitida el` perquè la lateral no reutilitza `parse_endesa()`. La data manual es transfereix entre eines només via JSON per fingerprint SHA-256 complet.

## FIN-B06-T14 — diagnòstic segur d'errors parcials i fiscalitat multilínia (2026-12-08)

- Els errors d'un document continuen aïllats, però mai es compten com a processats correctament. MAS-07 pot exposar localment la fase, classe d'excepció, mòdul, funció, línia i codi de causa; la traça estructurada conté només basenames de mòduls i funcions/línies, mai missatges arbitraris o rutes. Els percentatges d'error tenen denominador de documents carregats; els d'incidències de completesa, de documents processats. Un total que barreja aquestes classes no publica percentatge.
- SIG-04 diferencia document no carregat, carregat amb error i processat. L'absència d'una fila d'auditoria ja no transforma un document carregat amb error en “no present”.
- Les etiquetes fiscals PVPC explícites poden ocupar una línia separada de les xifres. Només s'uneixen `Impuesto electricidad` i `IVA normal` amb la continuació adjacent quan les bases, percentatges i quotes necessàries són presents; s'evita associar valors per proximitat no etiquetada. Base, percentatge i quota comparteixen `tram_id` fiscal fins a MAS-05.
- Les fixtures sintètiques de Naturgy ordinària i rectificativa passen pel flux per lots. Això no demostra la causa dels tres ValueError comunicats en PDFs reals, que no s'han consultat; no s'ajusten patrons a cap PDF de reserva.

## FIN-B06-T05/T14 — procedència i encaminament de família parser (2026-12-08)

- La família de parser es detecta per evidència del document quan és concloent; una família desconeguda no pren Endesa com a valor per defecte. El servei no s'infereix de la paraula “gas” ni la família Naturgy de l'emissora “Gas & Power”.
- La interfície etiqueta la família per document i transfereix cada tria manual de manera independent per fingerprint al lot processat. `origen_familia_parser` diferencia `deteccio_automatica_pdf`, `seleccio_manual` i `metadades_drive`; companyia/família, servei i comercialitzadora emissora són camps separats. L'evidència no concloent s'exposa només amb categories segures.
- Les fonts Drive poden aportar família ja normalitzada; la càrrega manual no la porta i necessita detecció documental o una selecció explícita. Les fixtures de parser que injecten companyia directament no substitueixen una regressió d'interfície→metadata→lot.

## FIN-B06-T06/T07/T14 — aptitud per component i límits d'ús temporal

- L'aptitud es registra per document/component/tram i per ús; una factura global parcial no invalida un component documentalment acreditat. El total ambigu sí que impedeix usar el total com a objectiu fiable de reconstrucció o validació final.
- Es diferencien potència elèctrica, energia elèctrica, terme fix i variable de gas, comptadors/auxiliars, fiscalitat i total de factura. Import/signe originals, quantitat/unitat, tarifa/unitat, dies/divisor, base/tipus fiscal, procedència, ambigüitat, validació aritmètica, solapament i duplicació es conserven per tram. Valors literals, derivats i no identificats no es barregen; valors estimats encara no s'afegeixen.
- Els resums especifiquen denominadors de documents i de trams per separat. Els trams múltiples no multipliquen el recompte documental. Duplicats exclosos es preserven i s'informen separadament.
- L'emissió no acredita disponibilitat històrica. Un component documentalment apte continua temporalment pendent quan falta la data/procedència o no s'ha comparat amb un origen concret. No s'aplica proxy aproximat ni es permet que una tarifa observada en una factura futura esdevingui predictor retrospectiu. La reserva 2026-05–2026-10 no participa en selecció/ajust.
- Quantitats kWh/m³ en línies tarifàries no són per si soles consum físic. Cal l'enllaç amb l'històric de consums vigent, amb unitat, servei/companyia, interval semiobert, cobertura, solapaments, duplicats, tipus de lectura i ocupació; no es construeix una segona normalització.
- Rectificatives i abonaments no s'incorporen automàticament a la mostra ordinària. Se'n conserva el signe; no s'interpreten com a consum negatiu.
- Estratègia T06/T07: separar tarifes contractuals acreditades, estimacions ajustades només amb desenvolupament i escenaris per vigències futures incertes. Fallback simple al baseline o últim/mediana vàlids amb mostres petites; la selecció de models i hiperparàmetres resta pendent de MAS-09/MAS-10 reals.

## Addenda FIN-B06-T06/T07/T08/T14 — contracte experimental implementat (2026-12-08)

- La capa d'electricitat/gas és additiva i pura; no canvia `models_explicatius.py`, el predictor físic consolidat, el calendari ni els baselines. L'enllaç de components a consum físic només accepta hash/ID documental unívoc i valida servei/companyia, exclusió de duplicats, període, unitat, quantitat i aptitud específica del model. No es fa matching per import/data, ni conversió entre m³ i kWh.
- `acreditada` requereix `data_disponibilitat`; `emissio_aproximada` és proxy explícit i no prova disponibilitat. R0/R1 són els retards de completesa de moviments (0/1 mes) del motor rolling-origin existent; no representen dos proxies addicionals d'emissió. El tall continua sent 2026-02-28 i la reserva maig–octubre 2026 queda exclosa.
- Les tarifes es comparen per component, règim i unitat. Els costos diaris necessiten dies; potència EUR/kW/dia o any necessita kW explícit i el divisor anual acreditat; tarifes variables exigeixen unitat de quantitat futura explicitada i compatible. Components de trams diferents no es redueixen a una tarifa mediana si la distribució futura no és coneguda. Impost elèctric i IVA comparteixen només la base/percentatge del mateix document, tram i impost; un document amb tipus diferents segons tram no es compta diverses vegades ni es projecta sense distribució futura.
- Només es publica `import_factura_estimat_eur` si tots els components requerits es calculen. Els components parcials es conserven en un camp separat; fallback de baseline té estat propi. Una data objectiu no es converteix en mes de càrrec previst automàticament i `pagament_confirmat` sempre és fals.
- L'API T08 reutilitza el rolling-origin per a horitzons mensuals i acumulats 3/6/12, comparteix outcomes amb baseline i separa model pur, fallback i baseline. Les mètriques aparellades es calculen a la mateixa intersecció; les finestres solapades no es tracten com observacions independents. EXP-22/23 consumeixen el provider as-of additiu: calendari/consum físic es poden diagnosticar, mentre un import explicatiu complet queda absent quan els drivers futurs no són assignables inequívocament.
- La interfície EXP-17–EXP-23 reutilitza les dades estructurades carregades localment: factures JSON/CSV, moviments CSV i MAS-09 del ZIP. El consum normalitzat es deriva en memòria; no cal una exportació física separada. No es llegeixen PDFs ni s'accedeix a serveis. L'experiment només s'executa amb acció explícita i l'informe compacte és local.
- La vinculació de factures al calendari conserva nombre de files i només afegeix camps documentals per una clau estable vàlida i unívoca als dos costats. No es fan joins ambigüs/many-to-many; les sentinelles d'ID es tracten com absents. Enllaços no unívocs no reben import.
- Les dates màximes de predictors s'exposen separades per factura/calendari, components MAS-09, consum i moviments complets R0/R1, junt amb font i política. `acreditada` exigeix disponibilitat i `emissio_aproximada` és proxy explícit; cap d'aquests escenaris equival al retard R0/R1. Origen/objectius fora del tall 2026-02-28 i reserva maig–octubre 2026 no entren als predictors/outcomes de desenvolupament.
- El fallback baseline es presenta com a resultat disponible amb etiqueta pròpia, mai com a import de factura estimat ni model explicatiu pur. Les causes s'agrupen per estat/fallback, servei, règim, política, retard i horitzó. Una suma de mètriques no selecciona model automàticament.
- **Evidència real comunicada pel propietari, no verificada per Codex:** 85 PDFs, 84 únics, un duplicat, zero errors; 84 dates etiquetades al PDF; 24/24 dates PVPC; 81 totals identificats (40 coincidències, 41 diferències, 3 no comparables); 42 documents amb conjunts de paràmetres complets segons l'informe metodològic —no necessàriament amb tots els components econòmics complets— i 84 reconstruccions parcials; residu absolut 471,55 €; 3.870 files MAS-09 i 542 MAS-10. No hi ha disponibilitat històrica ni aptitud física acreditades. Aquests recomptes no seleccionen models ni validen pagaments.

## FIN-B06-T06/T07/T08 — activació sintètica i validació del flux predictiu (2026-12-09)

- La mostra as-of ha de conservar els camps exigits pel contracte físic consolidat, inclosos `duplicat_exclos` i `consum_valid`, sense modificar la normalització ni relaxar l'aptitud. La cadència documental s'infereix separadament de l'aptitud física.
- L'enriquiment unívoc del calendari pot copiar `data_carrec` i `origen_data_carrec_prevista` només quan la clau documental és vàlida i única als dos costats. La pèrdua d'aquests camps bloquejava la selecció temporal conservadora de Gas. `data_carrec` continua essent una data documental prevista/observada; no confirma càrrec bancari ni pagament.
- La predicció mensual només agrega períodes previstos si tots tenen import complet i el mateix mes de registre projectat. Si un període necessari no té import, el total del mes queda absent i no es presenta una suma parcial. Els períodes individuals es mantenen a la traça.
- Una observació física zero vàlida es conserva com a zero; una absència no es converteix en zero. Les dades posteriors a l'origen no seleccionen tarifes, règims, consums ni fiscalitat.
- EXP-21 és un preflight de fonts/enllaços. L'execució real del provider es marca només després de l'acció explícita i els seus estats/motius es consulten a EXP-22/23. EXP-23 informa potencials, reals disponibles, prediccions, parelles, absències i fallback separadament; no ordena MAE entre cobertures diferents ni considera complet un model de només zeros estructurals.
- La pantalla pot executar els quatre escenaris `acreditada/emissio_aproximada × R0/R1` sobre les mateixes fonts locals ja carregades i exportar-los en un ZIP amb `escenari_id`. Les fonts d'entrada no es modifiquen i no es repeteix la ingesta.
- **Evidència sintètica de Codex:** Tempo Happy, PVPC i Gas bimestral han completat el mateix flux de backtesting amb consum, règim/contracte, components, bases fiscals, import mensual, outcome posterior i comparació aparellada; els imports purs són diferents del baseline. Regressions cobreixen fiscalitat futurament alterada, agregació de dos períodes al mes, mes parcial, zero de consum, camps de càrrec, exportació dels quatre escenaris i zero estructural. Aquesta evidència prova el contracte del codi, no l'aptitud de dades reals.
- **Resultats reals comunicats pel propietari, no verificats per Codex:** els quatre escenaris EXP-23 tenen zero prediccions explicatives pures avaluades; totes les prediccions del candidat avaluades són fallback baseline. No se'n deriva cap conclusió de rendiment ni selecció de model. El baseline continua operatiu; el candidat d'aigua continua experimental i congelat.

## DEC-041 — Compatibilitat contractual MAS-09 legacy i condicionals (2026-12-10)

- Si un export MAS-09 antic no inclou camps contractuals, es pot recuperar el perfil reutilitzant el contracte existent per companyia, `plantilla_id` i naturalesa documental sobre la cohort elegible as-of. No es dedueixen requisits d'import o consum ni s'accepten plantilles desconegudes.
- Si falta `estat_valor`, només es representa zero explícit quan `estat_extraccio == "extret"` i `valor_numeric == 0`; la resta continua nul·la/indeterminada.
- Un component condicional absent sense estat negatiu acreditat no equival a `no_activat` ni a zero. Si el perfil legacy identifica condicionals sense evidència d'activació/no-aplicació, l'import complet queda bloquejat amb motiu explícit; no s'afegeix cap substitutori.
- Es preserven aptitud i disponibilitat as-of, el tall de desenvolupament `2026-02-28` i l'exclusió de la reserva. Cap escenari temporal confirma un pagament bancari.

## DEC-042 — Estat de l'avaluació real MAS-09 legacy (2026-12-10)

- La mostra MAS-09 legacy filtrada al tall `2026-02-28` no conté `components_obligatoris_contracte`, `components_condicionals_contracte` ni `estat_valor`. La recuperació conservadora de perfils contractuals no implica que els components condicionals estiguin absents: sense estat d'activació/no-aplicació, un total complet continua no disponible.
- La reproducció reduïda de tres orígens va completar les quatre combinacions sense errors tècnics, però no va produir cap import explicatiu complet. La passada completa dels 32 orígens × quatre escenaris va ser interrompuda explícitament per cost computacional; no es considera ni superada ni fallida funcionalment, i no se li atribueixen resultats o mètriques.
- No s'executarà una nova passada completa fins que FIN-B06-T15 hagi millorat la durada, l'observabilitat del progrés i la recuperabilitat per origen/configuració sense alterar el filtre as-of, el tall temporal, els contractes d'aptitud ni l'exclusió de la reserva.
- Les proves sintètiques són verdes (328 proves analítiques en la suite explícita), però no substitueixen una validació real completa ni acrediten disponibilitat històrica o pagaments bancaris.

## DEC-043 — Rendiment seqüencial i checkpoints del backtesting T15 (2026-12-10)

- La primera optimització és seqüencial: aplicar correccions manuals i preparar moviments després del tall de desenvolupament una sola vegada per passada; reutilitzar el mes normalitzat de l'històric entre orígens; i preparar moviments corregits una sola vegada per instància del provider. Això no altera el tall, els retards, les polítiques temporals ni les regles d'aptitud.
- La caché del provider està limitada a 64 entrades. La clau inclou servei, origen, política, horitzó i fingerprint del calendari d'entrenament; les fonts de moviments, factures i components queden congelades a les còpies de la instància. Els fingerprints de checkpoint inclouen contingut, índex, columnes, dtypes i versions de Python/pandas/NumPy.
- Només s'escriuen checkpoints quan el caller dona una ubicació explícita fora del repositori; la UI exigeix consentiment local. El format JSON tipat evita pickle. El manifest valida el codi/esquema, fonts, paràmetres, escenaris/orígens, mida i SHA-256. Els resultats per origen s'escriuen atòmicament i la represa rebutja incompatibilitats o corrupció.
- La unitat d'aturada/represa és un origen complet. Pressupost i cancel·lació s'avaluen entre orígens; un origen llarg pot excedir el límit temporal. ETA només es mostra amb tres durades observades. La UI síncrona no permet un botó interactiu de cancel·lació en curs; l'API admet `threading.Event`/`KeyboardInterrupt`.
- Un ZIP incomplet requereix opt-in explícit, i el manifest marca cada escenari com a complet, parcial, no iniciat o fallit. Una fallada no transforma l'escenari en complet. Es conserven resultats bons d'altres escenaris i els resultats checkpointats disponibles.
- No es paral·lelitza encara: l'acceleració seqüencial sintètica és d'aproximadament 2,49× per a l'escenari de referència, mentre que l'experiment real anterior va mostrar pressió global de RAM. Cal evidència nova de rendiment i memòria abans de comparar 1/2/4 processos.
- L'equivalència observada respecte de `8685f30` és exacta per a les nou taules de sortida de dues dates sintètiques. Aquest test no valida dades reals, la suficiència documental ni el comportament de la passada completa. Els checkpoints locals poden contenir resultats estructurats i s'han de tractar com a privats; no són còpia de seguretat independent.

## DEC-045 — Tancament de rendiment i checkpoints FIN-B06-T15 (2026-12-10)

- T15/T15.6 es tanquen per benchmark sintètic i control de checkpoints, no per validació predictiva real. Current/legacy H1/3/6/12 van trigar 7.97/16.24/25.38/31.71 s i 14.55/17.84/22.90/33.34 s; current H3 tres orígens 39.69 s.
- Es conserva horitzó a la clau de caché: calendari, períodes i prediccions en depenen. No s'ha incorporat optimització residual ni paral·lelisme sense benefici segur.
- El propietari confirma 17 proves locals passades (7 execució/checkpoint i 10 components) i un warning AnyIO. Les proves cobreixen integritat/checksums, rebuig incompatible, cancel·lació cooperativa entre orígens, represa i exportació final.
- Limitacions vigents: cap cancel·lació interactiva durant Streamlit síncron; pressupost només comprovat entre orígens; rendiment real complet no acreditat; comparació entre ordinadors opcional pendent. Següent pas controlat: regenerar MAS-09 amb esquema actual i després executar experimentació real reduïda.

## DEC-046 — Evidència dels condicionals a MAS-09 (FIN-B06-T14.1)

- El lot exporta per component o tram els estats de valor i de condicional, l'evidència estructurada i la localització de l'extracció. Les absències conserven el valor buit i el condicional indeterminat quan falta evidència explícita de no-aplicació. Els trams PVPC presents que tenen etiqueta inequívoca es marquen activats. L'ambigüitat del tram manté la indeterminació.
- La selecció contractual usa les files de l'auditoria as-of elegibles documentalment i temporalment encara que el valor numèric sigui buit. Quan hi ha diversos documents a la data màxima, cal coincidència d'estat per a cada condicional entre tots els documents. L'import es calcula amb la mostra econòmica del provider.
- Els denominadors de MAS-10 continuen basats en l'aplicabilitat per ús. MAS-11 conserva el vincle fiscal per document, tram i impost. La compatibilitat legacy continua regida per DEC-041.

## DEC-047 — Absència observada i candidat ordinari (FIN-B06-T14.5)

MAS-09 conserva `estat_valor` i `estat_condicional` del contracte estricte. El nou camp `estat_documental_component` descriu què acredita cada fila.

| Estat | Evidència mínima |
|---|---|
| `valor_documentat` | Valor identificat i assignat documentalment a un component o tram inequívoc. |
| `zero_explictit` | El document indica explícitament zero en la unitat corresponent. |
| `no_aplicable_acreditat` | Declaració explícita de no-aplicació en aquell document. L'import queda buit. |
| `absencia_observada` | Component condicional sense indici substantiu dins del detall ordinari acreditat. L'import queda buit i l'estat contractual estricte continua indeterminat. |
| `absencia_indeterminada` | Abast incomplet, etiqueta sense import inequívoc o evidència insuficient. L'import queda buit. |
| `ambigu_documental` | Hi ha interpretacions o assignacions en conflicte. Els imports eventualment extrets són auditoria i queden exclosos com a evidència inequívoca. |

### Abast i classificació

- La primera regla d'absència cobreix detalls de gas ordinari Naturgy i PVPC amb obertura explícita i tancament identificat a la mateixa pàgina. Tots els components obligatoris han de constar al detall amb valors assignats. A gas es concilien el subtotal fiscal abans de l'IVA i l'etiqueta «Total gas» quan està documentada. A PVPC es concilien els subtotals de potència i energia amb els trams i els altres conceptes que els componen. Es revisen línies no assignades, components repetits, solapaments, ambigüitats i discrepàncies aritmètiques. La conciliació del total és un control complementari. MAS-09 conserva pàgina i límits, subtotals verificats i motius del bloqueig, amb codis estructurats. Detalls multipàgina o variants que la regla no cobreix queden indeterminats.
- Són **estructurals** els termes i trams necessaris per al règim, el comptador, el bo social quan forma part del perfil i la fiscalitat. Els **condicionals recurrents acreditats** exigeixen evidència de la condició contractual, com l'etiqueta explícita d'un descompte recurrent. **Extraordinari** requereix un rol acreditat de l'ajust, com la referència a un període anterior, un abono rectificatiu o els interessos de demora. Un descompte o càrrec genèric queda de **naturalesa no determinada**. La naturalesa de la factura serveix per decidir si entra a la mostra d'entrenament. La classe de cada línia es decideix separadament.
- Una absència observada serveix per descriure el perímetre ordinari observat a l'origen. La possible aplicació futura continua oberta. Un concepte desconegut present o sense evidència d'absència o de no-aplicació bloqueja l'estimació ordinària. L'import ordinari real només s'emplena quan el detall acreditat i el total pertanyen completament a estructurals o recurrents. `import_ordinari_documentat_eur` és un valor de document i es compta una vegada per document.

### Contracte predictiu i disponibilitat

- El candidat ordinari combina els estructurals i recurrents necessaris. Requereix consum físic apte, dies del període, quantitats i preus compatibles i fiscalitat validada a l'origen. Un estructural o recurrent necessari sense resolució impedeix l'import complet. Un extraordinari inequívoc pot quedar fora del cost ordinari encara que l'import extraordinari sigui indeterminat. La traça de l'ajust històric conserva import signat quan existeix, component, procedència, naturalesa documental i data segons política. L'estimació extraordinària futura i la total queden buides. FIN-B06-T09 haurà de tractar la seva incertesa abans de definir una estimació total.
- El contracte s'obté de la cohort ordinària amb data de disponibilitat màxima i requereix un perfil unívoc. La capa econòmica usa el mateix règim i companyia. L'ajust documentat es conserva encara que la factura no sigui ordinària. Totes les files no duplicades que aporten evidència d'un document han de superar el tall d'emissió i disponibilitat corresponent. `acreditada` exigeix data de disponibilitat i `emissio_aproximada` usa la data d'emissió com a proxy explícit. L'emissió de desenvolupament acaba el 28/02/2026. La reserva de maig–octubre queda exclosa. El provider reutilitza el calendari i el control de moviments R0/R1. En un ZIP legacy sense els camps d'evidència, el candidat ordinari queda indisponible i el camí estricte manté la compatibilitat vigent.
- El consum físic comparteix la normalització, aptitud i cobertura existents. PVPC estima el repartiment tarifari amb kWh de P1/P2/P3 documentats, enllaç unívoc i conciliació de la partició amb el consum normalitzat. Els càrrecs sobre tot el volum es validen i apliquen separadament. La primera versió admet les unitats de preu i composicions fiscals que es poden validar amb el motor existent. El gas usa kWh i conserva la conversió acreditada de la capa física. Els canvis de tarifa poden conservar els totals físics aptes. Les etiquetes i els preus de Tempo Happy són històrics i queden fora de l'economia PVPC.

### Avaluació prevista

| Candidat | Objectiu econòmic principal | Comparació complementària |
|---|---|---|
| Baseline total | Moviment econòmic registrat | Acumulats sobre el mateix registre |
| Explicatiu estricte | Import documental total quan l'estimació és completa | Import registrat segons el calendari estimat, amb fallback identificat |
| Explicatiu ordinari | Cost ordinari documental identificable | Diferència explícita respecte del total documental i del registre, inclosos els mesos amb ajustos |
| Futur explicatiu total | Import documental total i moviment econòmic registrat | Contribució ordinària i extraordinària amb incertesa |

- En rolling-origin, fixa política, R0/R1, servei, origen i horitzó abans d'avaluar. Dona cobertura sobre tots els casos elegibles i mètriques individuals sobre els disponibles. Compara parells en la mateixa clau i amb el mateix objectiu. Publica el denominador potencial, elegible, disponible i aparellat, el biaix, l'error absolut i els acumulats a 3, 6 i 12 mesos per finestres comparables. Conserva prediccions absents, zeros estructurals i fallbacks identificats. La comparació global sobre el registre manté els mesos amb ajustos i qualsevol diferència de naturalesa entre estimació i objectiu.
- Queden pendents la cobertura real de detalls i etiquetes, les fórmules fiscals o tarifes amb trams múltiples que no disposen de drivers acreditats, les discontinuïtats físiques al canvi de tarifa, la recurrència quan el contracte és ambigu i la incertesa dels ajustos. Cap resultat sintètic decideix un model operatiu.

## DEC-048 — Límits de detall i execució T15 del cost ordinari (FIN-B06-T14.7)

- Es pot acreditar un detall que ocupa una sola pàgina d'un document amb pàgines addicionals. Calen obertura, seccions i tancament monetari verificables. En PVPC les capçaleres ordenades de potència i energia poden constituir l'obertura i delimitació. Els subtotals es concilien amb els desglossaments de les seves seccions. L'import explícit d'un tram sense etiqueta val per a la suma aritmètica, mentre que el seu driver tarifari queda indeterminat.
- En Naturgy, la fila TUR amb preu diari i import coherent pot acreditar el terme fix. Si hi ha dos recomptes de dies, han de coincidir. La base imposable i el subtotal de gas, quan hi consta, es concilien amb els components additius abans d'IVA. El detall, les línies no assignades i el contracte documental són controls independents del residual.
- T15 activa el candidat ordinari explícitament i conserva la traça de període i els bloquejos com a dades addicionals del checkpoint. L'activació, el rang efectiu d'orígens i l'horitzó formen part de la configuració d'execució. El hash de codi inclou el candidat ordinari i la seva evidència quan s'activa. Els imports i la cobertura s'exporten a EXP-22, amb el candidat estricte, el fallback i el baseline a EXP-23. La cobertura real s'avaluarà en una passada local reduïda.

## DEC-049 — Comparabilitat de la via predictiva operativa (FIN-B06-T16)

- La prioritat operativa és l'avaluació dels baselines de registre i dels predictors físics. El motor econòmic T15 executa els baselines consolidats sense context documental ni candidats. Els retards R0 i R1 es calculen amb la finestra vigent i els mateixos objectius observats de desenvolupament. L'avaluació mensual declara els casos potencials i disponibles, MAE, RMSE i biaix. L'aparellament R0/R1 usa la clau servei, origen i mes objectiu. Les finestres acumulades de 3, 6 i 12 mesos exigeixen tots els mesos i són dependents quan se solapen. El mes de registre es manté com a objectiu econòmic, amb règim indeterminat si manca vinculació documental del moviment.
- El tall d'emissió i d'observació és el 28/02/2026. Abans de normalitzar cada mostra d'entrenament, cal filtrar els documents visibles a l'origen. La política acreditada exigeix disponibilitat explícita i l'emissió aproximada usa l'emissió com a proxy. Les factures emeses després de l'origen i els períodes encara en curs queden exclosos. Les dues polítiques comparteixen el mateix objectiu físic retrospectiu, fonamentat en documents emesos dins el tall. La reserva queda fora de l'avaluació.
- L'adaptador T16 fa servir intervals semioberts. Quan els dies de l'export coincideixen amb el recompte inclusiu, la data final exclusiva és l'endemà. Si coincideixen amb el recompte semiobert o manquen els dies declarats, es conserva la convenció semioberta de l'històric. Les durades incompatibles queden excloses. Per cridar el calendari consolidat, es transforma l'extrem exclusiu al darrer dia inclòs i es restitueix a la sortida. L'evidència del calendari i la física es calculen a partir de mostres ordinàries amb exclusions de duplicats i solapaments. L'aptitud física consolidada i les unitats explícites governen l'històric de consum.
- El kWh total elèctric compatible pot incorporar Tempo Happy i PVPC. El gas s'avalua separadament en m³ i kWh, amb les magnituds de les lectures normalitzades. El règim explícit o la plantilla unívoca per hash enllacen les cohorts. MAS-09 aporta únicament etiquetes documentals disponibles segons la política a l'origen. Per estudiar l'estabilitat es comparen el nivell recent amb tot l'històric físic compatible i el nivell recent limitat al règim conegut de la darrera factura física apta. Els resultats per mes de l'any mostren la suficiència estacional i la disponibilitat de parelles.
- El consum mensual equivalent extrapola linealment el ritme dels dies coberts quan la cobertura supera o iguala el 90 %. El període projectat reutilitza el repartiment diari dels pronòstics mensuals. El real per al mateix interval exigeix el 100 % dels dies i indica quan s'han repartit consums a ritme uniforme dins de factures reals. L'error dels extrems del calendari usa una parella quan el solapament és estrictament majoritari de tots dos intervals i la parella és recíproca i única. Els intervals sense parella queden auditats. El lead físic 1 és el mes de l'origen i el lead econòmic 1 és el mes següent.
- El diagnòstic focal de gas registra les coordenades i els indicis estructurats de les mateixes línies que provoquen el bloqueig vigent. La repetició del recompte entre factures només orienta la inspecció local. L'acreditació i la semàntica econòmica dels candidats segueixen les decisions prèvies.

## DEC-050 — Candidats econòmics per règim i estació de registre (FIN-B06-T17)

- L'electricitat condiciona la mediana recent existent a una vigència contractual explícita acreditada a l'origen. Exigeix moviments amb vinculació unívoca per hash a factures ordinàries del règim dins la vigència. La data d'emissió i les etiquetes de plantilla sense vigència són insuficients per establir un canvi contractual. Es conserva la referència de registre quan l'evidència no permet una estimació pura.
- El gas conserva la fase bimestral inferida amb la política R0 o R1 de l'origen. Les dues agrupacions fixades són octubre–març/abril–setembre i els trimestres naturals de registre. S'estimen medianes amb un mínim de dos mesos amb sortida vàlida de la fase dins dels darrers 24 mesos complets. Una fase estimada permet zeros estructurals fora de fase i la falta de mostra deixa l'import de cobrament absent.
- La comparació additiva usa el mateix origen, mes objectiu i observat de la referència consolidada. Cada variant es compara amb el baseline a la seva intersecció. L'acumulat conjunt substitueix un servei cada vegada i exigeix suport mensual complet dels quatre serveis. La cobertura, els errors amb fallback i el signe dels errors formen part de la lectura dels resultats. Les regles d'aigua i WiFi i els models físics continuen regits per les decisions anteriors.

## DEC-051 — Incertesa operativa i auditoria de correccions (FIN-B06-T09)

- **Objectiu i via temporal.** El residual és real menys predicció. T09 reutilitza la regla, les claus i l'horitzó econòmic de T16/T17 i l'enfocament empíric preqüencial de DEC-016. `construir_historic_pagaments()` aplica correccions manuals per defecte. El context econòmic de T17 usa `aplicar_correccions=False` per als candidats purs. `aplicar_correccions_manuals_moviments()` conserva traça i aplica signatures inequívoques, però no acredita una data de coneixement. EXP-35 manté el baseline i el real consolidats com a referència i quantifica per separat canvis d'entrenament i d'objectiu. Només el registre original alimenta el calibratge. La disponibilitat del real original aproxima la visibilitat sota R0/R1. En absència de snapshots, no es pot verificar l'antiguitat de totes les anotacions.
- **Contracte.** Per al nivell sol·licitat, els límits són predicció més els dos marges dels residuals i un terra de zero per a Serveis. El punt queda fix. El 80% i el 95% són nivells sol·licitats. L'interval predictiu descriu la possible variació d'un nou resultat, mentre que un interval de confiança quantificaria la incertesa d'una mitjana o paràmetre. Les cues empíriques poden ser diferents i el punt pot quedar fora del rang si el suport és esbiaixat. No s'ajusta el biaix al punt ni s'assumeix normalitat. Els quantils descriptius amb interpolació lineal no serveixen per completar les cues del calibratge quan falta mostra.
- **Suficiència i jerarquia.** Primer es busca la mateixa sèrie, R0/R1, tipus i horitzó, amb el context acreditat quan és conegut a l'origen. `empiric_calibrat` demana almenys 20 unitats per a les cues del 80% i 80 per a les del 95%, amb més d'un valor residual. Són mínims heurístics que donen almenys l'equivalent de dues observacions esperades per cua (10% o 2,5%) sobre el suport triat. Els límits prenen els ordres exteriors de `(n+1) × p` arrodonits cap enfora. Després, el mateix horitzó sense estratificació contractual o, per als mensuals, una franja H1–H3, H4–H6 o H7–H12, només pot donar un rang orientatiu. Una cohort que queda per sota del mínim empíric, o amb residuals constants, pot mostrar el mínim i màxim observats com a `orientatiu` amb almenys 8 unitats per a la sol·licitud del 80% o 40 per a la del 95%. Aquest rang descriu el suport observat i no porta promesa nominal. Per sota, `informacio_insuficient` deixa els límits buits. `prediccio_absent` manté el diagnòstic de suport amb els límits buits.
- **Dependències.** A cada ajust es trien finestres per fi més primerenca i sense compartir cap mes ni origen. En empat mensual entre horitzons de la mateixa franja es prefereix l'horitzó més proper i després l'origen més antic. Aquesta tria evita comptar repeticions com mostres noves. Pot persistir autocorrelació o canvi de règim. Els acumulats exigeixen tots els mesos i els totals conjunts tots els serveis en cada mes, amb suma dels imports abans de calcular l'error. No es combinen marges individuals, retards, serveis diferents o durades acumulades per inflar la mostra. EXP-37 conserva totes les finestres per a descripció i quantifica el seu solapament. La mostra anual conjunta de T16.3 és insuficient.
- **Validació i traça.** Cada interval usa prediccions anteriors i observats disponibles en la data de sol·licitud, exigint el final de la finestra completa. L'error avaluat no entra a l'ajust. EXP-38 exporta claus de suport, abast temporal i estat per cada nivell. Els resums mostren cobertura i amplada observades i compten casos sense interval separadament. Són avaluacions preqüencials de desenvolupament, sense reserva, proves d'independència ni garanties nominals. Un rang empíric descrit abans de veure el real avalua comportament temporal, però la mostra de desenvolupament no és validació externa.
- **Abast del Bloc 6.** Les regles provisionals R1 de Serveis es mantenen mentre no s'acrediti R0. El full de ruta continua amb la revisió de Lloguer, totes les categories de Fixe i Oci, ingressos, els resultats financers conjunts i la seva incertesa. La predicció estima resultats, el pressupost fixa el pla i l'escenari depèn d'hipòtesis. Les transferències internes històriques d'Estalvi conserven la seva semàntica.

## DEC-052 — Predicció operativa de Serveis (FIN-B06-T10)

- El servei selecciona els mateixos models puntuals que el backtesting econòmic. Usa la via original i R1 per defecte. R0 exigeix evidència del mes immediatament anterior ja disponible a l'origen. Les correccions inequívocament localitzades poden aplicar-se quan la seva disponibilitat és explícita i els moviments originals eren admissibles. Una parella de correccions requereix evidència completa de totes dues.
- EXP-36 alimenta de nou el calibrador de DEC-051, amb la mateixa política i la disponibilitat de cada real anterior a la data de consulta o coincident amb ella. La via corregida, la disponibilitat estricta per fila i els retalls explícits són incompatibles amb aquest calibratge de T09. Els totals i acumulats requereixen suport complet. Els subtotals coneguts s'exposen amb un camp propi.
- El rang i la fiabilitat tenen camps propis. La cobertura es torna a avaluar amb casos tancats a l'origen. S'assenyala el dèficit de cobertura observada respecte al nivell demanat quan el recompte de mesos finals diferents arriba al mínim orientatiu de DEC-051. La lectura és descriptiva perquè els casos poden compartir mesos i orígens. T09.1 aporta evidència de desenvolupament, amb cobertura especialment desfavorable per al rang orientatiu R1 de WiFi. L'alerta es conserva si la sèrie i nivell tenen cobertura desfavorable en un altre estat del rang.
- El punt d'entrada rep DataFrames i dates. El CLI `predir` obre les fonts indicades i exporta OP-01–07. La futura capa de serveis d'`app_next` consumirà el resultat segons `SERVEIS_OPERATIUS.md`. La reserva de maig–octubre de 2026 ha estat exposada parcialment i queda per a una avaluació temporal posterior.

## DEC-053 — Congelació de l'avaluació temporal de Serveis (FIN-B06-T11.1)

- T10.1 supera la comparació de desenvolupament comunicada pel propietari. Es congelen els models, finestres, regles de periodicitat i calibratge de DEC-051 i DEC-052. L'avaluació principal usa R1 i el registre original sense correccions ni font documental contractual. R0 queda condicionada a evidència admissible en una anàlisi secundària. El calibratge es limita a EXP-36 de l'experiment complet T09.1 `fin-b06-c96c45489d794247`, verificat amb el SHA-256 del manifest validat de T10.1.
- Es fixen dos exercicis sobre maig–octubre de 2026. A és una previsió H1–H6 a l'01/04/2026. B és una seqüència H1 amb un origen cada mes d'abril a setembre. B pot incorporar moviments que passin el tall R1 en orígens posteriors, amb models i calibratge congelats. La puntuació arriba després de generar les dues modalitats.
- La comparació mensual usa els mateixos objectius i reals originals en la intersecció de suports. El real exigeix completesa declarada, elegibilitat R1 i absència d'incidències que impedeixin acreditar l'import total mensual. Els acumulats exigeixen suport complet. El residual conserva real menys predicció. El biaix i els errors signats s'expressen com a predicció menys real. La reserva es descriu com a temporal i parcialment inspeccionada, amb sis mesos i sense projecció d'exactitud anual. Les claus, els denominadors, les taules i l'ordre local són a `SERVEIS_OPERATIUS.md`.

## DEC-054 — Tancament metodològic de Serveis (FIN-B06-T11.3)

- Es consoliden els quatre baselines de T10 amb les seves regles d'ocurrència i periodicitat. Aigua pren la mediana dels darrers sis pagaments. Electricitat i Gas prenen la mediana dels darrers tres. WiFi pren el darrer pagament vàlid. R1 és la referència conservadora i R0 exigeix completesa acreditada a l'origen.
- Es proposa l'actualització mensual perquè incorpora informació nova d'acord amb el tall de disponibilitat. La previsió fixa va tenir menys MAE conjunt en aquesta reserva. Els resultats descriuen sis mesos parcialment inspeccionats, amb objectius compartits entre modalitats i errors conjunts dependents dels errors individuals. La mostra deixa obertes l'exactitud anual i la cobertura nominal.
- Es manté DEC-051/052 per a la incertesa amb EXP-36 de T09.1 en la via compatible. Els candidats físics i explicatius continuen experimentals. Els models es mantenen congelats respecte a la reserva i es conserva el càlcul dels punts sense correcció automàtica del biaix.
- La primera versió del motor queda operativa. La integració visual requereix coordinació amb el Bloc 7. La continuïtat metodològica preveu conservar les prediccions a la data d'emissió i avaluar-les prospectivament quan els reals siguin admissibles. Els canvis contractuals coneguts s'estudiaran amb data de vigència, disponibilitat i font acreditades a l'origen.

## DEC-055 — Fonts i calendari contractual de Lloguer (FIN-B06-T19)

- `Llibreta_estalvis/DATA` és el registre original. Una única futura fulla privada `obligacions` al mateix document mantindrà les condicions contractuals. `finances_streamlit` continua com a auxiliar de l'aplicació amb `limits`, `af`, `bf` i `last_row`. Aquesta decisió utilitza els dos documents existents.
- El motor rep moviments i configuració versionada. Cada obligació té una clau estable i pot tenir trams i esdeveniments explícits. Un venciment confirmat inclou l'última quota i les sortides posteriors són zero estructural, amb les excepcions explícites aplicades al mes previst. El Bloc 7 és responsable de l'accés a dades, la memòria cau, les actualitzacions i la presentació quan s'acordi la integració.
- H1 és el mes natural posterior a l'origen. R1 talla el registre; els fets contractuals entren per la seva disponibilitat acreditada i vigència mensual. La data de captura pot acreditar les condicions inicials per als orígens posteriors. La conciliació conserva el signe del registre i exigeix referència acreditada per deduir un càrrec ja pagat.
- Els totals requereixen cobertura dels cinc conceptes ordinaris i dels compromisos extraordinaris coneguts. Imports i calendaris pendents es mantenen absents. La continuïtat amb quota vigent és una hipòtesi explícita. L'estimació d'IBI i assegurança i el calibratge propi es remeten a fases posteriors. [Esquema i API](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t19--contracte-operatiu)

## DEC-056 — Candidats i avaluació de Lloguer (FIN-B06-T20)

- El motor contractual té prioritat. La fase inferida necessita periodicitat coneguda i suport del règim recent en registre original R1. Cal un cicle trimestral observat complet o dos anuals consecutius. La hipòtesi de fase i la hipòtesi d'import es documenten per separat.
- L'últim rebut de la mateixa fracció o renovació és la referència provisional. Els candidats afegeixen últim cicle complet d'IBI, mediana de tres i tendència experimental amb quatre anys consecutius. Les cohorts es delimiten per cicles ordinaris, compatibilitat de règim i absència d'ambigüitats. L'aptitud d'un cicle observat i la cobertura acreditada del registre tenen procedència pròpia.
- El rolling-origin separa disponibilitat contractual as-of i diagnòstic amb periodicitat actual retrospectiva. Les mètriques aparellades exigeixen objectius amb suport compartit i l'acumulat exigeix una finestra completa. L'error d'ocurrència, el desplaçament i l'import condicional es calculen amb denominadors explícits. DEC-057 recull la selecció a T22. [Regles operatives i ordres](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t20--estimacions-dibi-i-assegurança)

## DEC-057 — Primera versió operativa de Lloguer (FIN-B06-T21.2 i T22)

- Es tanca la primera versió operativa amb calendari contractual per a hipoteca i reformes, continuïtat de quota vigent per a Comunitat i `ultim_rebut` del règim comparable per a IBI i assegurança. Les regles corresponen al motor de `042953b`. La informació confirmada disponible a l'origen i vigent al mes objectiu preval. `ultim_cicle` i `mediana` continuen com a comparadors, i `tendencia` queda experimental.
- T20.1 acredita l'emissió segons els controls comunicats i revisats externament. T21.1 aporta evidència de desenvolupament amb periodicitat actual retrospectiva. Els rebuts i cicles diferents delimiten el suport temporal. La validació contractual històrica acreditada i una reserva independent queden obertes.
- La incertesa es caracteritza documentalment. La mostra de rebuts positius és insuficient per acreditar intervals nominals robustos. Es mantenen els punts emesos sense rangs del 80% o del 95%, marges a partir d'extrems, correcció automàtica del biaix ni calibratge de Serveis.
- T20.1 és la referència operativa per a 2027. Conserveu emissions amb ZIP reproduïble, immutable, fonts i empremtes, i puntueu-les amb reals admissibles segons R1 i amb cobertura coherent amb el snapshot. Reviseu els models amb nous cicles comparables suficients o canvis de règim acreditats.
- El futur compositor de Fixe consumirà els punts, el suport i la traça dels motors independents. L'accés a les fonts i la integració visual requereixen coordinació del Bloc 7. Cal abordar la validació automàtica de coherència temporal entre snapshot, files i cobertura a Lloguer abans d'automatitzar la integració. [Selecció, protocol i contracte](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t212-i-t22--selecció-i-tancament-operatiu)

## DEC-058 — Coherència temporal del registre (FIN-B06-T22.1)

| Camp | Significat |
|---|---|
| Registre | Dia de la fila a DATA. És el mes d'atribució, amb independència del cobrament bancari efectiu. |
| Captura | Dia de l'extracció efectiva de la còpia. Registre i disponibilitat individual han de ser compatibles amb aquesta cota. Una captura actual permet reconstruccions aproximades amb R1. |
| Disponibilitat acreditada | Primer dia acreditat per a la fila, el snapshot o la declaració de completesa, cadascun amb el seu camp. Una disponibilitat de la còpia posterior a l'origen (o a la referència de puntuació) bloqueja l'ús de la còpia en aquell punt. Sense captura, la disponibilitat de la còpia és una cota superior conservadora de quan es va poder capturar. |
| Referència d'avaluació | Data que talla l'evidència dels reals i fixa el seu R1, separada de les dates dels orígens. |
| Origen | Dia amb què es determina la visibilitat per emetre una previsió. |
| Tall nominal R1 | Mes d'origen o referència menys dos. Filtra l'admissibilitat, amb possibles exclusions i amb completesa independent. |
| Cobertura declarada | Mesos afirmats complets a la còpia. El mes de la captura o de la seva cota superior queda fora dels mesos tancats possibles. Només s'avaluen reals quan la cobertura, la qualitat i R1 ho permeten. |

- A Lloguer, `normalitzar_lloguer()` podia incorporar registres incoherents en conciliació, fase i estimació. `predir_lloguer()` i `avaluar_lloguer()` podien acceptar cobertura posterior al snapshot i la puntuació podia produir zeros sense suport. La normalització rebutja una còpia utilitzable amb files de Lloguer incompatibles i la validació rebutja la cobertura impossible. Una data de disponibilitat individual anterior al registre exclou la fila amb motiu. Una fila sense aquesta data conserva el proxy R1 de Lloguer. El real d'una còpia encara no disponible queda absent amb motiu propi.
- Serveis ja excloïa les files posteriors a la data de snapshot i les dates individuals anteriors al registre o posteriors a l'origen. Ara una contradicció de captura o de cobertura explícita és un error, amb traça de les exclusions per disponibilitat anterior al registre a OP-06. Es conserva el contracte de la columna opcional `data_disponibilitat`: si existeix s'exigeix disponibilitat per fila, si manca s'aplica el proxy establert. La reserva valida la completesa i, si consta, la captura del CSV de puntuació. L'històric compartit treballa amb una referència i un retard i no rep evidència de captura. Els adaptadors han de validar-la abans de cridar-lo. DEC-012 continua acotada a Serveis.
- La validació endureix el contracte d'entrada. Una còpia inconsistent pot quedar rebutjada o perdre files abans admeses. Això pot afectar punts, mètriques i cobertura de resultats previs si hi havia contradiccions. No hi ha evidència disponible que ho atribueixi a T20.1, T21.1 o les execucions de Serveis. Conserveu les emissions arxivades i la seva procedència. L'avaluació retrospectiva de Lloguer manté la cobertura de puntuació separada de la dels orígens d'entrenament. L'elecció de models i el calibratge de DEC-054 i DEC-057 continuen vigents.

## DEC-059 — Diagnòstic descriptiu de la resta de Fixe (FIN-B06-T23)

- La font és el registre original de DATA injectat via CSV. El filtre deixa fora Lloguer i Serveis i descobreix les altres categories i conceptes de Fixe sense catàleg fix. El recompte de font conserva Estalvi com a tipus històric diferenciat.
- Història conserva les observacions admissibles fins al dia de consulta. La vista R1 usa el tall nominal de dos mesos. La cobertura de la resta de Fixe exigeix declaració per acreditar un total mensual, segons la semàntica de DEC-058. Un zero estructural exigeix evidència explícita de concepte i mes. Imports observats, subtotals, totals acreditats i absències tenen camps i estats propis.
- Els perfils i els indicis de règim, incidències i recurrència són descriptius. Una quota contractual requereix una quota visible i aplicable a l'export opcional de `obligacions` amb coincidència de categoria i concepte. Reutilitzeu DATA i les obligacions ja documentades abans d'afegir camps manuals. Els pesos, la cobertura i els senyals informaran la selecció posterior i el disseny de l'avaluació temporal.
- FX-01–10 i el manifest s'exporten a un ZIP reproduïble. S'exporten agregats, categories minimitzades i àlies amb resolució local. Les primitives descriptives són reutilitzables a Oci i ingressos. [Contracte, classificació i execució](FIXE_DIAGNOSTIC.md)

## DEC-060 — Composició operativa de Fixe (FIN-B06-T24)

- T23.1 atribueix el 100% de Fixe a Lloguer i Serveis segons l'inventari del propietari, tant a l'històric fins a octubre de 2026 com als darrers 12 mesos admissibles. El compositor consumeix els dos motors amb DEC-054 i DEC-057 i conserva T23 com a infraestructura descriptiva.
- El total mensual requereix el mateix origen, R1, mes objectiu, horitzó, EUR amb sortides positives, abast verificat i punts disponibles per a les dues categories. Una categoria addicional visible es declara explícitament i deixa el total incomplet. Els subtotals se sumen una vegada per categoria i mes. Un zero vàlid és un valor conegut. Els acumulats H3, H6 i H12 comencen a H1 i requereixen tots els mesos per emetre el total complet.
- Una única emissió local conserva els punts i la traça de Lloguer i Serveis, aplica DEC-058 i permet contrastar les emissions arxivades. Els intervals de Serveis mantenen el suport i les limitacions originals. La calibració d'un interval de Fixe requeriria evidència conjunta.
- T24.3 supera la validació conjunta amb fonts privades i arxius de referència segons el propietari. Es tanca la primera versió operativa. L'acreditació històrica de disponibilitat i l'interval conjunt continuen oberts. [Ordre local i resultat de T24.3](FIXE_OPERATIU.md)

## DEC-061 — Candidats i avaluació temporal d'Oci (FIN-B06-T26)

- La sèrie és el flux signat de DATA en el mes de registre, orientat a sortides positives. Les categories es descobreixen a l'origen. R1 i DEC-058 determinen la visibilitat. Només s'omplen buits amb zero sota cobertura suficient. La precisió original es conserva amb decimals.
- La cobertura dels reals és independent de l'entrenament. Amb una còpia posterior, la reconstrucció sota R1 s'identifica com a aproximada. L'evidència opcional de completesa i els fets privats tenen data de disponibilitat. El calendari de Subscripcions és inferit del registre. Transferencies conserva el flux i admet classificació acreditada. Les variants d'Altres mantenen els reals originals.
- El desenvolupament acaba amb els objectius de febrer de 2026. La validació temporal de maig–octubre de 2026 ja s'ha inspeccionat descriptivament. Les regles romanen fixes al llarg dels orígens mòbils. La puntuació requereix reals complets i les comparacions aparellades fan servir la intersecció de suports. Es manté pendent la selecció de models. [Contracte i execució local](OCI_PREDICTIU.md)
- T26.2 tracta les coincidències com a advertiment i exigeix evidència datada i vinculada al CSV per excloure un duplicat. L'antic criteri es manté com a sensibilitat. Els subtotals inferits de Subscripcions es publiquen amb cobertura parcial explícita. Una composició explícita requereix un candidat amb punt disponible per a cada categoria visible. Les variants conjuntes que empren la mitjana de 12 fora de la categoria pròpia tenen un rol identificat. [Detall de T26.2](OCI_PREDICTIU.md)

## DEC-062 — Primera tria operativa d'Oci (FIN-B06-T27)

- La tria provisional per a les onze categories es fixa a partir de la reconstrucció externa de T26.3 amb OCI-P04. Les alternatives són `mitjana_12` per a Subscripcions quan manca el punt estacional i `mediana_12` per a Transferencies quan la inactivitat queda sense acreditar. Els punts absents de la resta de categories es mantenen absents. A Viatges la finestra recent conserva el contracte de suport de `mitjana_12` i en declara la cobertura.
- La millora del MAE en desenvolupament es basa en mostres aparellades amb finestres solapades i persisteix el biaix positiu. La finestra inspeccionada de maig–octubre de 2026 es conserva com a contrast temporal sense reajustar la tria.
- L'emissió H1–H12 amb origen explícit reutilitza candidats, as-of i R1. Un conjunt complet requereix punts per a totes les categories visibles i un acumulat complet requereix tots els punts des d'H1. S'exposa el subtotal en cas de cobertura parcial. El flux de Transferencies roman a DATA i la traça distingeix moviment de diners, consum acreditat, indeterminats i possibles reactivacions. Les finalitzacions, els objectius i les possibles reaparicions acreditats tenen traça separada del punt operatiu. [Selecció, evidència i ZIP privat](OCI_PREDICTIU.md#fin-b06-t27--selecció-operativa-provisional)
- T27.1 tanca la primera versió operativa amb els controls comunicats pel propietari. La tria i les limitacions estadístiques es mantenen documentades. [Tancament](OCI_PREDICTIU.md#fin-b06-t271--tancament-operatiu)

## DEC-063 — Primera previsió d'Ingressos (FIN-B06-T29)

- Es preveu el flux signat d'Income de DATA amb R1 i DEC-058. La nòmina compara l'estacional, la mitjana de 12 i dues variants estructurals sobre la font salarial vigent. La tria inicial és la mediana de tres observacions ordinàries amb components recurrents inferits. Els canvis futurs acreditats són deltes ordinaris mensuals amb disponibilitat i efecte explícits.
- La referència zero dels residuals és predictiva. Les noves fonts possiblement recurrents i les categories sense tractament deixen punts absents. Els fluxos històrics es preserven i la cobertura dels reals és independent de l'entrenament.
- L'avaluació mòbil aparella els punts amb la mitjana de 12, separa els règims i conserva maig–octubre de 2026 com a contrast temporal inspeccionat. La selecció inicial es revisarà amb evidència privada. Els acumulats exigeixen tots els punts i cap subtotal parcial es publica com a total. [Contracte i execució local](INGRESSOS_OPERATIUS.md)
- T29.2 afegeix un únic candidat amb referència estacional provisional sobre l'excés admissible de la mateixa font. La recurrència inferida té prioritat. Es compara amb la mediana estructural de tres observacions i la mitjana de 12 sota el mateix calendari. El contrast real ha de precedir la selecció definitiva. [Criteris i traça](INGRESSOS_OPERATIUS.md#t291-i-t292)

## DEC-064 — Selecció de nòmina i previsió financera conjunta (FIN-B06-T30)

- `estructura_mediana_3_estacional` passa a l'emissió operativa. Es preserven el zero residual predictiu, els triennis pendents i les regles dels candidats. La mostra de validació de maig–octubre continua classificada com a inspeccionada. [Evidència i limitacions](INGRESSOS_OPERATIUS.md#t30--selecció-operativa)
- L'emissió conjunta usa un registre original compartit. Les emissions independents requereixen identitat binària o equivalència semàntica del multiconjunt, metadades temporals compatibles, EUR i les convencions de signe de cada motor. Es preserven totes les files font i els subtotals. Les capes d'aplicació i serveis externs corresponen al Bloc 7.
- Els totals requereixen cobertura i punts disponibles. El balanç i la capacitat d'estalvi descriuen flux net previst de DATA. Les transferències pròpies d'`Estalvi` queden excloses dels ingressos i les despeses. La traça de naturalesa d'altres fluxos roman separada i s'aplica segons l'evidència existent.
- El detall aparellat conserva la fase temporal, la referència dels reals i el grau d'acreditació. El balanç es puntua sobre la intersecció de tots els motors. Els protocols històrics de Fixe disponibles deixen aquesta intersecció sense casos acreditats. [Contracte, indicadors i avaluació](PREVISIO_FINANCERA.md)

## DEC-065 — Reemissió i suport retrospectiu conjunt (FIN-B06-T31)

- El calendari retributiu privat preval en el predictor híbrid per als mesos objectiu vigents des de la data de coneixement. Identifica l'ocurrència. L'import es deriva dels excessos admissibles del règim salarial observat. L'ordinari i els reals de DATA conserven les seves regles. Els fets puntuals acreditats tenen un import i data propis. FIN-P05/06 reutilitza el detall i les mesures marginals originals de T30 i els fets nous s'apliquen a l'emissió operativa.
- Els acumulats d'Ingressos sumen amb precisió suficient els totals i subtotals mensuals emesos. FIN-P04 distingeix discrepàncies antigues dins del límit de representació decimal quan la suma exacta dels punts quadra amb el compositor.
- Serveis reconstrueix els punts amb el motor operatiu R1 i el tractament de sortides brutes de DEC-054. La puntuació requereix cobertura original, mateixa referència i qualitat del registre. EXP-36 queda com a font del calibratge operatiu existent de Serveis. EF-01 conserva el seu propi protocol i la seva pròpia mostra. La composició verifica la partició entre partides.
- La referència de Lloguer usa únicament quotes observables, R1 i cobertura declarada. Etiqueta el resultat com a proxy. Les avaluacions amb disponibilitat contractual acreditada i els escenaris amb condicions actuals es mantenen en els seus protocols. El balanç calcula l'error amb signe sobre punts i reals de les mateixes claus i finestres. Les mesures d'intersecció, mesos diferents i finestres disjuntes descriuen el suport. La calibració conjunta queda pendent. [Procediment i criteris](PREVISIO_FINANCERA.md#t31--re-emissió-i-avaluació-financera)

## DEC-066 — Cobertura retrospectiva declarada de Fixe (FIN-B06-T31.2)

- El propietari declara per separat els rangs coberts per als reals i els reconstruïbles amb R1 sobre el DATA original de T31. La data de declaració es conserva i la cobertura s'aplica al diagnòstic proxy. El protocol conserva la referència de puntuació, el tall de captura i l'admissibilitat per origen.
- Es reutilitzen els CSV operatius de T31 i els punts retrospectius de Serveis quan els mesos admissibles d'entrenament coincideixen. Les absències demostrables es resolen sense executar el motor. Es conserven les claus d'avaluació i els motius de suport i absència. FIN-P08 identifica les cadències de Lloguer pendents sense publicar els conceptes originals. [Contracte T31.2](PREVISIO_FINANCERA.md#t312--cobertura-retrospectiva-de-fixe)

## DEC-067 — Incertesa financera conjunta (FIN-B06-T32)

- Es congela una única referència retrospectiva alternativa de Lloguer. La mitjana mensual signada de dotze mesos complets consecutius acaba al tall R1 de l'origen, respecta disponibilitat i exclusions, i reutilitza els reals admissibles de T31.2 per puntuar. Els errors de l'alternativa queden qualificats com a proxy R1 i el seu trasllat al punt operatiu indica sensibilitat. El protocol estricte i el motor contractual continuen regits per DEC-057 i DEC-065.
- La composició usa errors de la mateixa clau i conserva la partició dels fluxos. El balanç parcial requereix Ingressos, Oci i Serveis. El balanç complet requereix també Lloguer. Els estadístics conjunts es calculen a partir de cada sèrie signada resultant. La dependència es descriu sobre finestres disjuntes de l'aparellament complet, amb un mínim de vuit i sense inferir independència temporal.
- L'estudi dels nivells 80% i 95% reutilitza la política de Serveis i exigeix horitzó exacte, qualificació comuna, desenvolupament i suport disjunt amb un origen per finestra. T31.2 permet filtrar pel tall R1 nominal del real. Per acreditar cobertura nominal cal poder verificar la disponibilitat efectiva i la representativitat dels predictors. Els límits d'extrems són rangs orientatius o sensibilitats de protocol, segons la partida, amb denominadors separats a la validació inspeccionada. L'emissió conserva el punt i deixa buits els intervals nominals. [Contracte i ordre local](PREVISIO_FINANCERA.md#t32--incertesa-financera-conjunta)
- La revisió externa comunicada pel propietari tanca la primera versió de la caracterització. El calendari retributiu i el motor contractual vigents tenen representativitat limitada a la mostra reconstruïda. Les qualificacions es mantenen per a T33 i l'avaluació prospectiva continua oberta. [Evidència revisada](BLOCK_06_STATUS.md#fin-b06-t32--incertesa-financera-conjunta)

## DEC-068 — Pressupost mensual d'Oci (FIN-B06-T33)

- Es reutilitza `limits` amb `Categoria` i `Limit` i el lector decimal del CSV local. Els topalls no negatius són mensuals i l'abast és Oci. El zero explícit és un límit vàlid. Les absències, duplicats i incompatibilitats tenen aptitud pròpia. Es mantenen les categories i els fluxos signats originals.
- El subtotal pressupostat enumera el perímetre, separat de la projecció. Per a cada categoria i mes amb un límit aplicable, la hipòtesi limita el punt amb el mínim entre el punt i el topall. La suma de les diferències s'aplica al punt base d'Oci i, quan hi ha completesa, al resultat financer. L'objectiu d'excedent és una fita de flux econòmic signat de la finestra i permet quantificar l'ajust global.
- L'exportació actual permet un contrast descriptiu sobre reals anteriors. Per a versions injectades, el mes de vigència i el dia de disponibilitat s'apliquen a l'origen o a l'inici del mes observat. La càrrega ordinària de `limits` prescindeix de dates històriques.
- Els rangs de T32 es vinculen al punt base, amb el seu perímetre i protocol. PRE-P04 admet els d'Oci al costat del pressupost quan cobreix tot l'Oci de l'emissió. El diagnòstic manté els arxius d'origen i en verifica les empremtes. [Contracte i ordre local](PREVISIO_FINANCERA.md#t33--modelització-pressupostària)
