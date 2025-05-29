import pandas as pd

def df_to_markdown(df: pd.DataFrame, index: bool = False) -> str:
    """
    Convert a pandas DataFrame to a markdown table string without using tabulate or DataFrame.to_markdown.
    Args:
        df (pd.DataFrame): The DataFrame to convert.
        index (bool): Whether to include the index in the output table.
    Returns:
        str: Markdown table as a string.
    """
    if df.empty:
        return ''

    # Prepare headers
    headers = list(df.columns)
    if index:
        headers = [df.index.name or 'index'] + headers

    # Prepare rows
    rows = []
    for i, row in df.iterrows():
        values = list(row.values)
        if index:
            values = [i] + values
        # Convert all values to string, handle NaN
        values = ["" if pd.isna(v) else str(int(v)) if isinstance(v, float) and v.is_integer() else str(v) for v in values]
        rows.append(values)

    # Build markdown
    header_line = '| ' + ' | '.join(headers) + ' |'
    separator_line = '| ' + ' | '.join(['---'] * len(headers)) + ' |'
    row_lines = ['| ' + ' | '.join(row) + ' |' for row in rows]
    markdown = '\n'.join([header_line, separator_line] + row_lines)
    return markdown
