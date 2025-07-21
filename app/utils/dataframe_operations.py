import pandas as pd
from typing import List, Tuple


def get_common_non_float_columns(df1: pd.DataFrame, df2: pd.DataFrame) -> List[str]:
    """
    Identifies common non-float columns between two dataframes.

    Args:
        df1 (pd.DataFrame): First dataframe
        df2 (pd.DataFrame): Second dataframe

    Returns:
        List[str]: List of common non-float column names
    """
    df1_non_float_cols = [
        col
        for col in df1.columns
        if df1[col].dtype != "float64" and df1[col].dtype != "float32"
    ]
    df2_non_float_cols = [
        col
        for col in df2.columns
        if df2[col].dtype != "float64" and df2[col].dtype != "float32"
    ]

    common_non_float_cols = list(
        set(df1_non_float_cols).intersection(set(df2_non_float_cols))
    )

    if len(common_non_float_cols) == 0:
        common_non_float_cols = df1_non_float_cols

    return common_non_float_cols


def align_dataframes(
    df1: pd.DataFrame, df2: pd.DataFrame
) -> Tuple[pd.DataFrame, pd.DataFrame, List[str]]:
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
    """  # Identify non-float columns in each dataframe
    df1_non_float_cols = [
        col
        for col in df1.columns
        if df1[col].dtype != "float64" and df1[col].dtype != "float32"
    ]
    df2_non_float_cols = [
        col
        for col in df2.columns
        if df2[col].dtype != "float64" and df2[col].dtype != "float32"
    ]

    # Find common non-float columns to use as index for alignment
    common_non_float_cols = list(
        set(df1_non_float_cols).intersection(set(df2_non_float_cols))
    )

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


def transform_column_names_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """
    Transform column names for better display in prompts.
    Specifically transforms PROD_CTGY_GRP_X to "Product Category Group X".

    Args:
        df (pd.DataFrame): DataFrame with potentially encoded column names

    Returns:
        pd.DataFrame: DataFrame with transformed column names
    """
    # Create a copy to avoid modifying the original DataFrame
    df_copy = df.copy()

    # Create a mapping dictionary for column transformations
    column_mapping = {}

    for col in df_copy.columns:
        # Transform PROD_CTGY_GRP_X to "Product Category Group X"
        if col.startswith("PROD_CTGY_GRP_"):
            # Extract the number/identifier after the underscore
            identifier = col.replace("PROD_CTGY_GRP_", "")
            new_name = f"Product Category Group {identifier}"
            column_mapping[col] = new_name
        # Add more transformations here if needed in the future
        # elif col.startswith('OTHER_PATTERN_'):
        #     ...

    # Apply the renaming
    if column_mapping:
        df_copy = df_copy.rename(columns=column_mapping)

    return df_copy
