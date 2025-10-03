from typing import List, Tuple

import pandas as pd


def get_common_non_float_columns(df1: pd.DataFrame, df2: pd.DataFrame) -> List[str]:
    """
    Identifies common non-float columns between two dataframes.

    Args:
        df1 (pd.DataFrame): First dataframe
        df2 (pd.DataFrame): Second dataframe

    Returns:
        List[str]: List of common non-float column names
    """
    df1_non_float_cols = [col for col in df1.columns if df1[col].dtype != "float64" and df1[col].dtype != "float32"]
    df2_non_float_cols = [col for col in df2.columns if df2[col].dtype != "float64" and df2[col].dtype != "float32"]

    common_non_float_cols = list(set(df1_non_float_cols).intersection(set(df2_non_float_cols)))

    if len(common_non_float_cols) == 0:
        common_non_float_cols = df1_non_float_cols

    return common_non_float_cols


def align_dataframes(df1: pd.DataFrame, df2: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, List[str]]:
    """
    Aligns two dataframes by ensuring they have the same rows in the same order.
    Non-float columns are considered index columns for matching.
    If a row exists in one dataframe but not the other, a dummy row with NaN values is added.

    Args:
        df1 (pd.DataFrame): First dataframe
        df2 (pd.DataFrame): Second dataframe

    Returns:
        Tuple[pd.DataFrame, pd.DataFrame, List[str]]:
            - Aligned dataframes (df1_aligned, df2_aligned)
            - List of common non-float columns used for alignment
    """
    # Identify non-float columns in each dataframe
    df1_non_float_cols = [col for col in df1.columns if df1[col].dtype != "float64" and df1[col].dtype != "float32"]
    df2_non_float_cols = [col for col in df2.columns if df2[col].dtype != "float64" and df2[col].dtype != "float32"]

    # Find common non-float columns to use as index for alignment
    common_non_float_cols = list(set(df1_non_float_cols).intersection(set(df2_non_float_cols)))

    if not df1_non_float_cols or not df2_non_float_cols:
        return df1, df2, []

    if not common_non_float_cols:
        common_non_float_cols = df1_non_float_cols
        return df1, df2, common_non_float_cols

    # Create copies to avoid modifying originals
    df1_aligned = df1.copy()
    df2_aligned = df2.copy()

    # Create a composite key for matching rows
    def create_composite_key(df, cols):
        """Create a composite key by concatenating non-float column values"""
        if len(cols) == 1:
            return df[cols[0]].astype(str)
        else:
            return df[cols].apply(lambda x: '|'.join(x.astype(str)), axis=1)

    # Create composite keys for both dataframes
    df1_keys = create_composite_key(df1_aligned, common_non_float_cols)
    df2_keys = create_composite_key(df2_aligned, common_non_float_cols)

    # Create mapping from composite key to non-float column values
    def create_key_to_values_mapping(df, keys, cols):
        """Create a dictionary mapping composite keys to their original column values"""
        mapping = {}
        for i, key in enumerate(keys):
            mapping[key] = df[cols].iloc[i].to_dict()
        return mapping

    df1_key_mapping = create_key_to_values_mapping(df1_aligned, df1_keys, common_non_float_cols)
    df2_key_mapping = create_key_to_values_mapping(df2_aligned, df2_keys, common_non_float_cols)

    # Combine both mappings to get all possible key-value combinations
    all_key_mappings = {**df1_key_mapping, **df2_key_mapping}

    # Set the composite key as index
    df1_aligned.index = df1_keys
    df2_aligned.index = df2_keys

    # Get all unique indices from both dataframes
    all_indices = df1_aligned.index.union(df2_aligned.index)

    # Reindex both dataframes to include all rows and ensure same order
    df1_aligned = df1_aligned.reindex(all_indices)
    df2_aligned = df2_aligned.reindex(all_indices)

    # Fill numeric columns with 0 instead of NaN
    numeric_cols_df1 = df1_aligned.select_dtypes(include=['float64', 'float32', 'int64', 'int32']).columns
    numeric_cols_df2 = df2_aligned.select_dtypes(include=['float64', 'float32', 'int64', 'int32']).columns

    df1_aligned[numeric_cols_df1] = df1_aligned[numeric_cols_df1].fillna(0)
    df2_aligned[numeric_cols_df2] = df2_aligned[numeric_cols_df2].fillna(0)

    # Fill in the non-float columns using the mapping
    for col in common_non_float_cols:
        df1_aligned[col] = df1_aligned.index.map(lambda x: all_key_mappings[x][col])
        df2_aligned[col] = df2_aligned.index.map(lambda x: all_key_mappings[x][col])

    # Reset indices to make them regular integer indices
    df1_aligned = df1_aligned.reset_index(drop=True)
    df2_aligned = df2_aligned.reset_index(drop=True)

    # Verify alignment worked by checking if non-float columns match row by row
    for col in common_non_float_cols:
        if col in df1_aligned.columns and col in df2_aligned.columns:
            # Fill NaN values with a placeholder for comparison
            df1_col_filled = df1_aligned[col].fillna('__MISSING__')
            df2_col_filled = df2_aligned[col].fillna('__MISSING__')

            if not df1_col_filled.equals(df2_col_filled):
                # If still not aligned, sort both dataframes by common non-float columns
                df1_aligned = df1_aligned.sort_values(by=common_non_float_cols, na_position='last')
                df2_aligned = df2_aligned.sort_values(by=common_non_float_cols, na_position='last')
                df1_aligned = df1_aligned.reset_index(drop=True)
                df2_aligned = df2_aligned.reset_index(drop=True)
                break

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
    # Add null check before accessing df.copy()
    if df is None:
        return None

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
