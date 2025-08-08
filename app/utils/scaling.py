from enum import Enum

import pandas as pd

from app.utils.logger import get_logger

logger = get_logger()


class Scale(str, Enum):
    NONE = "None"
    THOUSANDS = "Thousands"
    MILLIONS = "Millions"
    BILLIONS = "Billions"
    ABSOLUTE = "Absolute"


def format_large_number(num, scale=Scale.NONE):
    """
    Formats a number into a human-readable string.

    - If scale == 'Thousands', divide by 1,000 and return with 'K'
    - If scale == 'Millions', divide by 1,000,000 and return with 'M'
    - If scale == 'Billions', divide by 1,000,000,000 and return with 'B'
    - If scale == 'Absolute', return rounded number without any suffix
    - If scale == 'None' or unspecified, auto-scale using M/K logic
    """
    try:
        # Convert scientific notation to float if string
        if isinstance(num, str):
            try:
                num = float(num)
            except ValueError:
                return num

        # Check if this looks like a percentage/ratio (0-100 range)
        # Don't scale percentages, just format them
        if 0 <= abs(num) <= 100:
            return f"{num:.2f}"

        # Handle explicit scaling
        if scale == Scale.THOUSANDS:
            return f"{round(num / 1_000, 3):,.2f}K"
        elif scale == Scale.MILLIONS:
            return f"{round(num / 1_000_000, 3):,.2f}M"
        elif scale == Scale.BILLIONS:
            return f"{round(num / 1_000_000_000, 3):,.2f}B"
        elif scale == Scale.ABSOLUTE:
            # return f"{round(num, 3):,.2f}"
            return f"{num:,.2f}"
        else:
            # Auto-scale - handle potential scientific notation values
            abs_num = abs(float(num))
            # if abs_num >= 1_000_000_000:
            #     return f"{num / 1_000_000_000:.2f}B"
            if abs_num >= 1_000_000:
                return f"{round(num / 1_000_000, 3):,.2f}M"
            elif abs_num >= 1_000:
                return f"{round(num / 1_000, 3):,.2f}K"
            else:
                return f"{num:.2f}"
                # return f"{round(num, 3):,.2f}"
    except Exception:
        # Return the original value as string if any error occurs
        return str(num)


def get_scale_from_glossary(glossary):
    # Check if any item in glossary has Scale business type and scale value
    for item in glossary:
        # Handle both businessType and business_type field names for compatibility
        business_types = item.get("businessType", []) or item.get("business_type", [])
        if "Scale" in business_types:
            # Check both 'value' and 'term' fields for scale specification
            scale_value = item.get("value", "").lower() or item.get("term", "").lower()
            if scale_value == "thousands":
                return Scale.THOUSANDS
            elif scale_value == "millions":
                return Scale.MILLIONS
            elif scale_value == "billions":
                return Scale.BILLIONS
            elif scale_value == "absolute":
                return Scale.ABSOLUTE
    return None


def apply_scaling(df, glossary):
    """
    Apply scaling to numeric columns in a DataFrame.

    Parameters:
    df (pd.DataFrame): The DataFrame containing the data.
    scale (Scale): The scale to apply (e.g., Scale.NONE, Scale.THOUSANDS, Scale.MILLIONS).

    Returns:
    pd.DataFrame: The DataFrame with scaled numeric columns.
    """
    # Add null check before accessing df.empty
    if df is None:
        # Log the issue and return None or empty DataFrame

        logger.warning("apply_scaling received None instead of DataFrame")
        return None  # or return pd.DataFrame() if you prefer empty DataFrame

    # Ensure the DataFrame is not empty
    if df.empty:
        logger.warning("apply_scaling received empty DataFrame")
        return df

    # Create a copy to avoid modifying the original DataFrame
    result_df = df.copy()

    scale = get_scale_from_glossary(glossary)

    try:
        # Process numeric columns - force conversion for large numbers
        for col in result_df.columns:
            # Check for month/date columns - these usually shouldn't be converted to numeric
            is_month_col = col.upper() in ["QUARTER", "QTR", "Q", "MNTH", "MONTH", "MO", "MTH", "MONTH_NAME"]

            try:
                if not is_month_col:
                    # Convert to numeric more aggressively for scaling
                    result_df[col] = pd.to_numeric(result_df[col].astype(str).str.replace(",", ""), errors="ignore")

                # Special handling for Quarter/Month columns that got converted to numeric
                if is_month_col and pd.api.types.is_numeric_dtype(result_df[col]):
                    # Format quarters/months as integers without decimals
                    result_df[col] = result_df[col].fillna("").astype(str)
                    # Only convert to int values that can be converted
                    mask = result_df[col].str.match(r"^\d+\.?\d*$")
                    result_df.loc[mask, col] = result_df.loc[mask, col].astype(float).astype(int).astype(str)
                # Apply scaling to numeric columns that aren't month/date columns
                elif pd.api.types.is_numeric_dtype(result_df[col]):
                    # For large numbers, default to millions if scale is not specified
                    actual_scale = Scale.MILLIONS if scale == Scale.NONE else scale
                    # Apply formatting to all numeric values, even if they're in rows with empty month names
                    result_df[col] = result_df[col].apply(lambda x: format_large_number(x, actual_scale) if pd.notna(x) else "")
            except Exception as e:
                # Log error and continue with next column
                print(f"Error processing column '{col}': {str(e)}")
                # Keep original column values
                result_df[col] = df[col]

        return result_df
    except Exception as e:
        print(f"Error applying scaling: {str(e)}")
        return df  # Return original DataFrame if something goes wrong
