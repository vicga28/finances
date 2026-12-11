"""Coherència de metadades d'una captura del registre original."""

import pandas as pd


class ContradiccioTemporal(ValueError):
    """Error de contracte amb un codi segur per a diagnòstics locals."""


def limit_captura(captura, disponible):
    """La disponibilitat de la còpia pot donar una cota superior de la captura."""
    if captura is not None and disponible is not None and disponible < captura:
        raise ContradiccioTemporal("snapshot_disponible_abans_de_captura")
    return captura if captura is not None else disponible


def validar_cobertura(final, limit):
    if final is not None and limit is not None and final >= pd.Period(limit, freq="M"):
        raise ContradiccioTemporal("cobertura_incompatible_amb_snapshot")


def validar_dates_captura(limit, *, registre_posterior, disponibilitat_posterior):
    """Rebutja una còpia incoherent sencera, sense imprimir dates de files."""
    if limit is not None:
        if registre_posterior:
            raise ContradiccioTemporal("registre_posterior_a_snapshot")
        if disponibilitat_posterior:
            raise ContradiccioTemporal("disponibilitat_posterior_a_snapshot")
