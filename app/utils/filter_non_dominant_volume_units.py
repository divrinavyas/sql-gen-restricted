import pandas as pd
import numpy as np
import re
from enum import Enum


class SupportedUnits(Enum):
    """
    Enum for supported volume units with their conversion factors to grams.
    """
    OZ = ('oz', 28.3495, True)  # (unit_name, grams_per_unit, supports_multipliers)
    LBS = ('lbs', 453.592, False)
    KG = ('kg', 1000, False)
    GAL = ('gal', 3785.41, False)

    def __init__(self, unit_name, grams_per_unit, supports_multipliers):
        self.unit_name = unit_name
        self.grams_per_unit = grams_per_unit
        self.supports_multipliers = supports_multipliers

    @classmethod
    def get_all_unit_names(cls):
        """Returns list of all supported unit names"""
        return [unit.unit_name for unit in cls]

    @classmethod
    def get_unit_patterns(cls):
        """Returns regex pattern for all supported units"""
        patterns = []
        for unit in cls:
            if unit == cls.OZ:
                patterns.extend(['oz'])
            elif unit == cls.LBS:
                patterns.extend(['lb', 'pound'])
            elif unit == cls.KG:
                patterns.extend(['kg', 'kilogram'])
            elif unit == cls.GAL:
                patterns.extend(['gal', 'gallon'])
        return patterns

    @classmethod
    def find_unit_by_pattern(cls, unit_str):
        """Find SupportedUnit enum by string pattern"""
        unit_str = unit_str.lower()
        if 'oz' in unit_str:
            return cls.OZ
        elif 'lb' in unit_str or 'pound' in unit_str:
            return cls.LBS
        elif 'kg' in unit_str or 'kilogram' in unit_str:
            return cls.KG
        elif 'gal' in unit_str or 'gallon' in unit_str:
            return cls.GAL
        return None


def _contains_units(series):
    """
    Check if a pandas Series contains unit values by looking for supported unit patterns.
    Returns the percentage of rows that contain recognized units.
    """
    if series.dtype == 'object' or series.dtype == 'string':
        patterns = SupportedUnits.get_unit_patterns()
        pattern_str = '|'.join(patterns)
        unit_pattern = re.compile(rf'(\d*\.?\d*)?.*?({pattern_str})', re.IGNORECASE)
        unit_count = series.astype(str).str.contains(unit_pattern, na=False).sum()
        return unit_count / len(series)
    return 0.0


def _normalize_unit_name(unit_str):
    """
    Normalize unit string to standard format and extract multiplier if present.
    Supports: oz (with multipliers like 8oz), lbs, kg, gal
    Only oz supports multipliers in US usage.
    Returns (normalized_unit, multiplier)
    """
    if pd.isna(unit_str):
        return None, 1

    unit_str = str(unit_str).strip().lower()

    # Check for oz first (supports multipliers)
    if 'oz' in unit_str:
        # Extract number prefix for oz (like "8" from "8oz")
        match = re.match(r'(\d+\.?\d*)?.*oz', unit_str)
        if match and match.group(1):
            multiplier = float(match.group(1))
        else:
            multiplier = 1
        return 'oz', multiplier

    # Other units don't use multipliers in US
    elif 'lb' in unit_str or 'pound' in unit_str:
        return 'lbs', 1
    elif 'kg' in unit_str or 'kilogram' in unit_str:
        return 'kg', 1
    elif 'gal' in unit_str or 'gallon' in unit_str:
        return 'gal', 1
    else:
        # Unsupported unit
        return None, 1


def _convert_to_grams(volume, unit, multiplier=1, logger=None):
    """
    Convert volume to grams based on unit and multiplier.
    Supports: oz (with multipliers), lbs, kg, gal
    """
    # Conversion factors to grams
    conversions = {
        'oz': 28.3495,  # 1 oz = 28.3495 grams
        'lbs': 453.592,  # 1 lb = 453.592 grams
        'kg': 1000,  # 1 kg = 1000 grams
        'gal': 3785.41,  # 1 gallon = 3785.41 grams (US liquid gallon)
    }

    if unit in conversions:
        return volume * multiplier * conversions[unit]
    else:
        # Unsupported unit, skip this row
        if logger and unit is not None:
            logger.warning(f"Unsupported unit '{unit}', skipping row")
        return None


def filter_by_dominant_unit(df, logger):
    """
    Filters a DataFrame to keep only rows with the dominant volume unit.
    Normalizes units to grams for comparison.

    Supported units:
    - oz (with multipliers like 8oz, 12oz, 16oz)
    - lbs (no multipliers)
    - kg (no multipliers)
    - gal (no multipliers)

    Parameters:
    df (pd.DataFrame): DataFrame with 2 columns - one with float volumes,
                       one with unit strings
    logger: Logger object for debug messages

    Returns:
    pd.DataFrame: Filtered DataFrame containing only rows with the dominant unit
    """

    # Make a copy to avoid modifying the original dataframe
    df_copy = df.copy()

    # Identify which column contains floats (volumes) and which contains units
    volume_col = None
    unit_col = None

    # First, try to identify columns by content
    for col in df_copy.columns:
        # Check if column contains primarily numeric data
        try:
            numeric_series = pd.to_numeric(df_copy[col], errors='coerce')
            non_null_numeric = numeric_series.notna().sum()
            total_rows = len(df_copy)
            numeric_ratio = non_null_numeric / total_rows

            # Check if column contains unit patterns
            unit_ratio = _contains_units(df_copy[col])

            # If most values are numeric and few are units, this is likely the volume column
            if numeric_ratio > 0.8 and unit_ratio < 0.2:
                if volume_col is None:  # Take the first qualifying volume column
                    volume_col = col
            # If most values contain unit patterns, this is likely the unit column
            elif unit_ratio > 0.5:
                if unit_col is None:  # Take the first qualifying unit column
                    unit_col = col
        except:
            # Check if this could be a unit column
            unit_ratio = _contains_units(df_copy[col])
            if unit_ratio > 0.5:
                if unit_col is None:
                    unit_col = col

    # Raise errors if we couldn't identify the required columns
    if volume_col is None:
        raise ValueError(
            "Could not identify volume column. Expected a column with mostly numeric values (>80% numeric, <20% units). "
            "Please ensure your DataFrame has a clear volume column with numeric values."
        )

    if unit_col is None:
        raise ValueError(
            "Could not identify unit column. Expected a column with unit patterns (>50% containing oz, lb, kg, gal). "
            "Supported units: oz (with multipliers like 8oz), lbs, kg, gal. "
            "Please ensure your DataFrame has a clear unit column."
        )

    logger.debug(f"Identified volume column: '{volume_col}', unit column: '{unit_col}'")

    # Normalize units and calculate normalized volumes
    df_copy['normalized_unit'] = df_copy[unit_col].apply(lambda x: _normalize_unit_name(x)[0])
    df_copy['unit_multiplier'] = df_copy[unit_col].apply(lambda x: _normalize_unit_name(x)[1])

    # Filter out rows with unsupported units
    supported_rows = df_copy['normalized_unit'].notna()
    unsupported_count = len(df_copy) - supported_rows.sum()

    if unsupported_count > 0:
        logger.info(f"Filtered out {unsupported_count} rows with unsupported units")

    if supported_rows.sum() == 0:
        logger.warning("No supported units found in data")
        return df_copy.head(0)  # Return empty dataframe

    df_copy = df_copy[supported_rows].copy()

    df_copy['volume_grams'] = df_copy.apply(
        lambda row: _convert_to_grams(
            pd.to_numeric(row[volume_col], errors='coerce'),
            row['normalized_unit'],
            row['unit_multiplier'],
            logger
        ), axis=1
    )

    # Find the unit with highest aggregate normalized volume (dominant unit)
    volume_by_unit = df_copy.groupby('normalized_unit')['volume_grams'].sum()
    dominant_unit = volume_by_unit.idxmax()  # Unit with highest total volume

    # Filter dataframe to keep only rows with the dominant normalized unit
    filtered_df = df_copy[df_copy['normalized_unit'] == dominant_unit].copy()

    # Remove the helper columns from the result
    columns_to_remove = ['normalized_unit', 'unit_multiplier', 'volume_grams']
    filtered_df = filtered_df.drop(columns=columns_to_remove)

    # Reset index to 0, 1, 2, ... after filtering
    filtered_df = filtered_df.reset_index(drop=True)

    # Get original unit counts for reporting
    original_unit_counts = df_copy[unit_col].value_counts()
    normalized_unit_counts = df_copy['normalized_unit'].value_counts()

    logger.debug(f"Original DataFrame shape: {df.shape}")
    logger.debug(f"Normalized volume by unit (in grams):")
    for unit, total_vol_grams in volume_by_unit.items():
        row_count = normalized_unit_counts[unit]
        logger.debug(f"  {unit}: {total_vol_grams:.2f} grams total ({row_count} rows)")
    logger.debug(
        f"Dominant unit by normalized volume: '{dominant_unit}' (total: {volume_by_unit[dominant_unit]:.2f} grams)")
    logger.debug(f"Filtered DataFrame shape: {filtered_df.shape}")

    return filtered_df