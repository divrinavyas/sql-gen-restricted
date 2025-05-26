import pandas as pd
from typing import Any

def convert_df_to_records(obj: Any) -> Any:
    """
    Recursively convert pandas DataFrames in a nested structure to list-of-dict (records) JSON.
    """
    if isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient="records")
    if isinstance(obj, list):
        return [convert_df_to_records(item) for item in obj]
    if isinstance(obj, dict):
        return {k: convert_df_to_records(v) for k, v in obj.items()}
    return obj

