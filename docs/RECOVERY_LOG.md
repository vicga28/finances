# FIN-COORD-REC-02 — Recuperació del mòdul d’integració

**Data:** 2026-12-09
**Branca:** `feature/forecasting`
**Abast:** restauració controlada de `integracio_models_explicatius.py`, verificació sintètica i registre de còpies. No s’ha reprès el desenvolupament del candidat econòmic.

## Incidència i font

El mòdul del checkout havia quedat a 0 bytes durant una incidència d’espai al disc. C: tenia 44,9 GB lliures en iniciar aquesta recuperació, per sobre del mínim de 15 GB. No hi havia cap fitxer rastrejat eliminat.

S’ha recuperat l’objecte Git complet `53a5ef54b5ec9047370822bb5e2351b805d3a816` (`blob`, 67.980 bytes, 1.276 línies). L’extracció binària fora del checkout ha coincidit amb el hash Git del blob i ha passat AST. La còpia coincideix amb el prefix de 220 línies i un fragment del provider llegits al començament de la tasca interrompuda. El blob no porta una data de commit; per tant, la procedència exacta dels bytes és acreditada, mentre que la seva equivalència integral amb l’última còpia del checkout s’ha contrastat amb historial i proves, no amb un hash previ del fitxer perdut.

## Protecció i restauració

Abans de canviar el checkout s’han copiat 60 fitxers `.py` i `.md` modificats o no rastrejats, amb ruta relativa, estat Git, mida i SHA-256 al manifest. S’han conservat també el fitxer buit original, els quatre pedaços aplicats de la tasca interrompuda i el pedaç correctiu que no es va executar. No s’hi han copiat PDFs, conjunts de dades ni secrets.

Carpeta de recuperació: `C:\Users\gullonav\Documents\GitHub\finances-codex-recovery\FIN-COORD-REC-02-20261209`. El manifest és `manifest.json`; els pedaços interromputs són a `interrupted_task_patches.json`. La còpia del blob original és `integracio_models_explicatius.blob.py` i el fitxer buit original és `integracio_models_explicatius.before_restore.empty.py`. També s’hi ha conservat el pedaç històric de dtypes recuperat de la sessió Codex.

La còpia és al mateix disc físic C: i, per tant, no protegeix d’una fallada física d’aquest disc.

La restauració al checkout s’ha fet amb una còpia temporal al mateix directori i substitució atòmica. La còpia del blob abans dels pedaços té hash Git `53a5ef54b5ec9047370822bb5e2351b805d3a816` i SHA-256 `0307CCA89B7FD45A88D65C6ECA5514A824389A774536BA1A7BEDB2EF62B639CB`.

## Correcció anterior recuperada

La primera prova focal ha exposat que el blob no contenia una correcció anterior documentada: `enriquir_calendari_amb_imports_univocs()` assignava `NaT` a una columna `float64`, i pandas 3.0.3 ho rebutjava. S’ha recuperat selectivament el pedaç històric aplicat abans de la tasca interrompuda (`call_af302a645b4d43cb9f9077cead11f466`). Declara dtypes anul·lables per import, dates i camps textuals sobre la còpia del calendari i normalitza cada valor abans d’assignar-lo. La prova específica que reproduïa l’error ara passa.

No s’han reaplicat els quatre pedaços de contracte econòmic de la tasca interrompuda ni s’ha introduït la crida recursiva detectada. Aquests pedaços continuen preservats separadament per a una tasca posterior.

## Compatibilitat i límits

Les funcions importades per `test_integracio_models_explicatius.py` existeixen i s’importen correctament. El flux recuperat conserva els contextos as-of, la separació entre disponibilitat acreditada i emissió aproximada, l’enriquiment unívoc del calendari, la selecció temporal de règim/contracte, la reconstrucció econòmica/fiscal i l’agregació mensual del provider.

Els camps addicionals d’EXP-22 presents a `backtesting_components_explicatius.py` i `diagnostic_models_explicatius.py` són compatibles amb els recorreguts de proves. Alguns camps de recompte/causa afegits durant la tasca interrompuda poden quedar absents perquè el provider recuperat no els emplena; no s’han inventat valors. La còpia resta una base recuperada, no una confirmació de tots els resultats reals comunicats anteriorment.

## Validació executada per Codex

- Hash Git, mida, SHA-256 i AST de la còpia del blob: correctes.
- Import del mòdul i verificació de les set funcions requerides: correctes.
- Regressió de dtypes: **1 passed, 17 deselected**.
- Focals d’integració, predictors físics i backtesting: **44 passed, 1 warning**. Inclou l’AppTest sintètic i els casos positius Tempo Happy, PVPC i gas bimestral.
- Suite analítica explícita dels 18 mòduls: **324 passed, 2 warnings en 394,31 s**. Els warnings són AnyIO/pytest i l’API antiga de PyMuPDF (`fitz`). No inclou `app_next` ni cap backtesting real.
- Després de les dues execucions que incloïen AppTest, Python ha mostrat un `PermissionError` en netejar directoris temporals; pytest havia retornat codi 0. No s’han eliminat temporals ni caches.
- AST dels quatre fitxers rellevants i imports/exportacions: correctes. `git diff --check`: codi 0.

No s’han executat Streamlit real, backtesting amb dades reals, accés a PDFs/DATA/Drive/Sheets ni lectura de secrets. No s’ha fet stage, commit, push ni cap altra operació Git d’escriptura.
