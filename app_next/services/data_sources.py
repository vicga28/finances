"""Orquestració mínima de les fonts injectades al prototip."""
import pandas as pd

from app_next.data.contracts import FinanceDataSnapshot


def movements_for_model_training(snapshot: FinanceDataSnapshot) -> pd.DataFrame:
    """Retorna còpia de la font íntegra; els filtres de visualització no hi entren."""
    if not isinstance(snapshot, FinanceDataSnapshot):
        raise TypeError("cal una FinanceDataSnapshot")
    return snapshot.movements_raw_df.copy(deep=True)
