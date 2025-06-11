import pandas as pd
import numpy as np
from typing import List, Dict, Tuple

def get_common_non_float_columns(df1: pd.DataFrame, df2: pd.DataFrame) -> List[str]:
    """
    Identifies common non-float columns between two dataframes.

    Args:
        df1 (pd.DataFrame): First dataframe
        df2 (pd.DataFrame): Second dataframe

    Returns:
        List[str]: List of common non-float column names
    """
    df1_non_float_cols = [col for col in df1.columns if df1[col].dtype != 'float64' and df1[col].dtype != 'float32']
    df2_non_float_cols = [col for col in df2.columns if df2[col].dtype != 'float64' and df2[col].dtype != 'float32']

    common_non_float_cols = list(set(df1_non_float_cols).intersection(set(df2_non_float_cols)))

    if len(common_non_float_cols) == 0:
        common_non_float_cols = df1_non_float_cols

    return common_non_float_cols


def align_dataframes(df1: pd.DataFrame, df2: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, List[str]]:
    """
    Aligns two dataframes by ensuring they have the same rows.
    Non-float columns are considered index columns for matching.
    If a row exists in one dataframe but not the other, a dummy row with NaN values is added.
    
    Args:
        df1 (pd.DataFrame): First dataframe
        df2 (pd.DataFrame): Second dataframe
        
    Returns:
        Tuple[pd.DataFrame, pd.DataFrame, List[str]]: 
            - Aligned dataframes (df1_aligned, df2_aligned)
            - List of common non-float columns used for alignment
    """    # Identify non-float columns in each dataframe
    df1_non_float_cols = [col for col in df1.columns if df1[col].dtype != 'float64' and df1[col].dtype != 'float32']
    df2_non_float_cols = [col for col in df2.columns if df2[col].dtype != 'float64' and df2[col].dtype != 'float32']
    
    # Find common non-float columns to use as index for alignment
    common_non_float_cols = list(set(df1_non_float_cols).intersection(set(df2_non_float_cols)))
    
    # First check if the dataframes have the same number of rows already
    if df1.shape[0] == df2.shape[0] and df1.index.equals(df2.index):
        return df1, df2, common_non_float_cols

    if not df1_non_float_cols or not df2_non_float_cols:
        return df1, df2, []
    
    if not common_non_float_cols:
        common_non_float_cols = df1_non_float_cols
        return df1, df2, common_non_float_cols
    
    # Create copies to avoid modifying originals
    df1_aligned = df1.copy()
    df2_aligned = df2.copy()
    
    # Set index for both dataframes using common non-float columns
    df1_aligned.set_index(common_non_float_cols, inplace=True)
    df2_aligned.set_index(common_non_float_cols, inplace=True)
    
    # Get all unique indices from both dataframes
    all_indices = df1_aligned.index.union(df2_aligned.index)
    
    # Reindex both dataframes to include all rows
    df1_aligned = df1_aligned.reindex(all_indices)
    df2_aligned = df2_aligned.reindex(all_indices)
    
    # Reset indices to make the index columns regular columns again    
    df1_aligned = df1_aligned.reset_index()
    df2_aligned = df2_aligned.reset_index()
    
    return df1_aligned, df2_aligned, common_non_float_cols
