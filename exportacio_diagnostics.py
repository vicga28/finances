"""Escriptura atòmica dels CSV i del manifest d'un diagnòstic."""

import json
import os
from pathlib import Path
import shutil
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def comprovar_destinacio_zip(destinacio, arrel_repositori, minim_bytes=15 * 1024**3):
    destinacio = Path(destinacio).resolve()
    if destinacio.is_relative_to(arrel_repositori) or destinacio.suffix.lower() != ".zip":
        raise ValueError("La sortida ha de ser un ZIP fora del repositori")
    if shutil.disk_usage(destinacio.parent).free < minim_bytes:
        raise OSError("Espai lliure inferior a 15 GiB")
    return destinacio


def _escriure_entrada(arxiu, nom, contingut, reproduible):
    if reproduible:
        # ZipInfo usa 1980-01-01 per defecte i evita que l'hora d'execució variï el ZIP.
        entrada = ZipInfo(nom)
        entrada.create_system = 0
        arxiu.writestr(entrada, contingut, compress_type=ZIP_DEFLATED)
    else:
        arxiu.writestr(nom, contingut)


def escriure_zip(destinacio, taules, metadades, *, reproduible=False, csv_arxivats=None):
    """Publica un ZIP complet en una destinació ja comprovada."""
    with tempfile.NamedTemporaryFile(dir=destinacio.parent, delete=False) as fitxer:
        temporal = Path(fitxer.name)
    try:
        with ZipFile(temporal, "w", ZIP_DEFLATED) as arxiu:
            inventari = {}
            for nom, (contingut, files) in (csv_arxivats or {}).items():
                if nom in taules:
                    raise ValueError("Taula arxivada i reconstruïda amb el mateix nom")
                csv = f"{nom}.csv"
                inventari[nom] = {"files": files, "csv": csv}
                _escriure_entrada(arxiu, csv, contingut, reproduible)
            for nom, taula in taules.items():
                csv = f"{nom}.csv" if len(taula.columns) else None
                inventari[nom] = {"files": len(taula), "csv": csv}
                if csv is not None:
                    opcions = {"lineterminator": "\n"} if reproduible else {}
                    contingut = taula.to_csv(index=False, **opcions).encode("utf-8-sig")
                    _escriure_entrada(arxiu, csv, contingut, reproduible)
            manifest = json.dumps({**metadades, "taules": inventari}, ensure_ascii=False, indent=2)
            _escriure_entrada(arxiu, "manifest.json", manifest, reproduible)
        os.replace(temporal, destinacio)
    finally:
        temporal.unlink(missing_ok=True)
