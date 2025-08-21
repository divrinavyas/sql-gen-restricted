import json
import re
import time
import numexpr as ne
import numpy as np

import pandas as pd

from app.services.query_llama import PepXLlama
from app.utils.dataframe_operations import align_dataframes, get_common_non_float_columns
from typing import Any, Dict, List, Tuple


class UniversalDataAnalyzer:
    def __init__(self, logger):
        self.logger = logger
        """
        Initialize the Universal Data Analyzer
        """

    @staticmethod
    def clean_json_response(response):
        """Clean and parse JSON response from LLM.

        It handles both raw JSON and JSON wrapped in markdown code blocks.
        """
        try:
            # First try direct JSON parsing
            return json.loads(response)
        except json.JSONDecodeError:
            # If direct parsing fails, try cleaning markdown formatting
            cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", response)
            cleaned = cleaned.strip()
            return json.loads(cleaned)

    async def get_final_answer(self, calculation_results, calculation_steps, auth_token):
        lines = []
        for item in calculation_results:
            group_label = item.get("group_label", "N/A")
            calc_result = item.get("calculation_result", {})
            values = calc_result.get("numeric_values_1", [])

            # Use first value in numeric_values_1 as group value
            group_value = values[0] if values else "N/A"

            # Optional: Format with commas and 2 decimal places
            try:
                group_value_formatted = f"{float(group_value):,.2f}"
            except Exception:
                group_value_formatted = str(group_value)

            lines.append(f"Group {group_label}: {group_value_formatted}")

        data = "\n".join(lines)

        prompt = f"""
        You are a skilled data analyst.

        IMPORTANT: Read all instructions before generating your response. Your output must be a **single valid JSON object** without any markdown, commentary, or newlines.

        **Input Overview:**
        - You are given:
          1. `group_results`: contains the final numeric values from previous calculations (already aggregated per group).
          2. `calculation_steps`: a list of mathematical formulas referencing these group values using their group labels (e.g., Group 1, Group 2, etc.).

        ---

        **Task Objective:**
        Using the `group_results` and `calculation_steps`, perform the following:

        **Part 1: Normalize Input**
        - For each item in `group_results`, extract:
            - The `group_label` (e.g., "1", "2", etc.)
            - The numeric value to be used from the `calculation_result` → `numeric_values_1` (this is the **evaluated result of prior calculation**).
        - Assign these to variables like `group_1`, `group_2`, etc. based on their labels.

        **Part 2: Apply Expressions**
        - For each string in `calculation_steps`, which will look like:
            - `group_1 - group_2`
            - `((group_1 - group_2) / group_2) * 100`
            - or similar Python math syntax
        - Compute the result.
        - If a referenced group is **missing** from the result, use `0` for that variable.

        ---

        **Output Format:**
        Return a JSON object with:
        1. `"group_keys"`: list of all variable names used in the expressions (e.g., ["group_1", "group_2"])
        2. `"group_values"`: their corresponding numeric values (aligned by order)
        3. `"calculation_expressions"`: the expressions from `calculation_steps` (unaltered)
        4. `"results"`: the evaluated results of each expression (in same order)

        ONLY return the JSON object. No markdown or explanation.

        ---

        **Input Data:**
        group_results = {data}
        calculation_steps = {calculation_steps}
        """
        llama = PepXLlama(
            bearer_token=auth_token,
            model="llama-3.3-70b-optimized",
            max_token=1000,
            temperature=0,
            top_n=1,
            logger=self.logger,
        )
        # Call Llama to get both numeric values and suggested expression
        self.logger.debug("**************")
        self.logger.debug(f"LLM Math prompt: {prompt}")
        response = await llama.invoke(prompt)
        response_text = str(response.get("response", ""))
        response_dict = self.clean_json_response(response_text)
        return response_dict

    async def analyze_data(self, auth_token: str, input_data: str, dataframes: dict, group_level: bool = False, sort_on: bool = True) -> Dict[str, Any]:
        """
        Analyze the data by extracting numeric values and generating a mathematical expression based on the query.

        Args:
            auth_token (str): Authentication token
            input_data (str): Input data to analyze
            dataframes (dict): Dictionary containing the dataframes to analyze
            group_level (bool, optional): Whether to analyze at group level. Defaults to False.
            sort_on (bool, optional): If True, sort by numerical values. If False, sort by categories (periods/months/quarters). Defaults to True.

        Returns:
            Dict[str, Any]: Analysis results
        """
        # Prepare the prompt for extracting numeric values and generating the suggested expression
        if group_level:
            input_format = """
            **Input Format:**
            - The input consists of sections, each beginning with `### group: X`, where X is a group identifier (e.g., 1, 2, etc.).
            - Each group contains a `calculation_result`, which is a pandas DataFrame in markdown format with columns representing:
                - Business units or categories (row identifiers)
                - Numeric values (which can be positive, negative, or zero)

            **Task Overview:**
            1. Parse the DataFrame from markdown format for each group.
            2. Interpret the numeric results for each group.
            3. A suggested group-level calculation expression is provided after the groups.
            4. Use the suggested expression as a reference to generate a valid pandas-compatible expression for downstream calculations.
            """

        else:
            input_format = """
            **Input Format:**
            - `sql_outputs` consists of sections labeled with "### query_label: X" where X is a letter (e.g., A, B, etc.).
            - Each section contains:
                - `sub_query`: a natural language query.
                - `answer`: a pandas DataFrame in markdown format containing the numerical results.

            - `reference_calculation_expression` is a list of mathematical expressions using these labels (e.g., A, B) as variables.

            **Task Overview:**
            1. Parse the DataFrame from markdown format in each `answer`.
            2. Extract the relevant numeric values from each DataFrame.
            3. Map each `query_label` to its extracted numeric values.
            4. Convert each expression in `reference_calculation_expression` into a pandas-compatible format using these DataFrames.
            """

        prompt = f"""
        You are an advanced data analyst.

        IMPORTANT: First read all instructions completely before generating a response. Your output must be a single valid JSON object without any backticks, commentary, newlines, or tab characters.

        {input_format}
        ---

        **Part 1: Parse DataFrames**
        - Parse pandas DataFrames from markdown format in the input data
        - The DataFrames are available conceptually as `df1`, `df2`, etc. based on the section order
        - Identify the relevant columns containing numeric values for calculations
        - Focus on columns that can be used for mathematical operations

        ---

        **Part 2: Generate Pandas Expression**
        - Based on the `query` or calculation intent, generate a **pandas mathematical expression** using:
            - `df1['column_name']` for the first DataFrame
            - `df2['column_name']` for the second DataFrame
            - Appropriate DataFrame references based on the input structure
        - Use these specific rules for interpreting comparison queries:
            - For queries with "difference" or "vs." or "compared to" without any mention of percentages: Use ABSOLUTE difference `df1['column'] - df2['column']`
            - For queries with "growth", "variance", or "change rate": Use PERCENTAGE CHANGE formula `((df1['column'] - df2['column']) / df2['column']) * 100`
            - For queries with "percentage difference", "difference in percentage", "difference change": understand the context.
                - It could mean difference in percentage. Means the input data are 2 set of percentage and you have to calculate subtraction. `df1['column'] - df2['column']`
                - Or it could mean percentage difference. Means you have to calculate percentage growth. `((df1['column'] - df2['column']) / df2['column']) * 100`
                - Use **Suggested Calculation Expression:** from Input data as reference.
            - For queries asking for "ratio" or "proportion": Use simple division `df1['column'] / df2['column']`
            - For queries with "as a percentage of" or "percent of" or "percentage of": Use PERCENTAGE COMPOSITION formula `(df1['column'] / df2['column']) * 100`
            - For queries with "percentage" but none of the above specific patterns: Determine if the query is asking about:
                * How one value compares to another as a portion (use `(df1['column'] / df2['column']) * 100`)
                * How much one value has changed from another (use `((df1['column'] - df2['column']) / df2['column']) * 100`)
            - If subtraction or division is needed, the first DataFrame is always the **minuend/dividend**.

        **Valid Expression Examples:**
        - `df1['Revenue'] - df2['Revenue']`                     ↝ for direct/absolute difference
        - `((df1['Revenue'] - df2['Revenue']) / df2['Revenue']) * 100`  ↝ for growth/variance
        - `df1['Sales'] / df2['Sales']`                         ↝ for ratio
        - `(df1['Profit'] / df2['Total']) * 100`               ↝ for percentage composition

        - Always use proper pandas syntax with square brackets for column names
        - Always multiply by 100 explicitly for percentage values
        - Handle column names with spaces by using quotes: `df1['Column Name']`
        - For group-level calculations, use appropriate aggregation if needed (e.g., `.sum()`, `.mean()`)

        ---

        **Part 3: Generate Natural Language Description**
        - Create a concise, natural language description of what the expression calculates
        - Format as a question starting with "What is the..."
        - Include the type of calculation being performed:
            - "absolute difference" for subtraction operations
            - "percentage growth" or "percentage change" for percentage change formulas
            - "ratio" for division operations
            - "percentage of" for percentage composition formulas
        - Include the column name(s) being analyzed
        - If time periods or contexts are apparent from the data, include them naturally
        - Use all the sub_query information to create the description

        **Description Examples:**
        Example 1:
          sub_query_A: "Retrieve NOPBT from Actuals for 2024 for EMEA by BU"
          sub_query_B: "Retrieve NOPBT from Adjusted ledger for 2024 for EMEA by BU"
          reference calculation expression: ['(A - B) / B * 100']
          description should be: What is the percentage growth in NOPBT from Actuals to Adjusted ledger for 2024 for EMEA by BU?

        Example 2:
          sub_query_A: "Retrieve Net Revenue from Actuals for 2024 in EMEA by BU"
          sub_query_B: "Retrieve Net Revenue from Adjusted ledger for 2024 in EMEA by BU"
          reference calculation expression: ['(A - B) / B * 100']
          description should be: What is the percentage growth in Net Revenue from Actuals to Adjusted ledger for 2024 for EMEA by BU?

        Example 3:
          sub_query_A: "Retrieve Net Revenue from Actuals for EMEA in 2024, split by BU"
          sub_query_B: "Retrieve Net Revenue from Plan for EMEA in 2024, split by BU"
          reference calculation expression: ['A - B']
          description should be: What is the difference between Net Revenue vs Plan for 2024 for EMEA by BU?

        Example 4:
          sub_query_A: "Retrieve NOPBT from Actuals for EMEA in 2024, split by BU"
          sub_query_B: "Retrieve NOPBT from Plan for EMEA in 2024, split by BU"
          reference calculation expression: ['A - B']
          description should be: What is the difference between NOPBT vs Plan for 2024 for EMEA by BU?

        Example 5:
          sub_query_A: "Retrieve All OpEx from Actuals ledger for 2024 for EMEA, split by BU"
          sub_query_B: "Retrieve All OpEx from Adjusted ledger for 2024 for EMEA, split by BU"
          reference calculation expression: ['(A - B) / B * 100']
          description should be: What is the Opex growth for 2024 for EMEA by BU?


        Following operations could be available in the input data:
        - `df1['Revenue'] - df2['Revenue']` → "What is the absolute difference in Revenue?"
        - `((df1['NOPBT'] - df2['NOPBT']) / df2['NOPBT']) * 100` → "What is the percentage growth in NOPBT?"
        - `df1['Sales'] / df2['Sales']` → "What is the ratio of Sales?"
        - `(df1['Profit'] / df2['Total Revenue']) * 100` → "What is Profit as a percentage of Total Revenue?"

        ---

        **Required Output Format:**
        You must respond with a valid JSON object containing exactly two keys:
        1. "suggested_expression": string containing the pandas-compatible expression
        2. "description": string containing the natural language description of what the expression calculates

        Do NOT add any backticks, JSON formatting characters, or any commentary. The output should be a plain JSON object that can be loaded directly with json.loads() in Python.

        ---

        **Input Data:**
        {input_data}"""

        start_time = time.time()

        try:
            llama = PepXLlama(
                bearer_token=auth_token,
                model="llama-3.3-70b-optimized",
                max_token=1000,
                temperature=0,
                top_n=1,
                logger=self.logger,
            )
            query_llama_time = time.time() - start_time
            start_time = time.time()

            # Call Llama to get both numeric values and suggested expression
            self.logger.debug("**************")
            self.logger.debug(f"LLM Math prompt: {prompt}")
            response = await llama.invoke(prompt)
            llm_math_pepgenx_call_time = time.time() - start_time

            # Ensure the response is a string
            response_text = str(response.get("response", ""))            # Extract suggested expression from response (now only one field)
            response_dict = self.clean_json_response(response_text)
            suggested_expression = response_dict.get("suggested_expression", "")

            # Prepare local dictionary for pandas evaluation
            # Note: df1 and df2 should be passed as parameters to this function or available in scope
            df1 = dataframes["df_1"]
            df2 = dataframes["df_2"]

            self.logger.debug(f"dataframes before pre-processing:")
            self.logger.debug(f"df1: {df1.to_dict('records')}")
            self.logger.debug(f"df2: {df2.to_dict('records')}")


            # Sort columns alphabetically using sort_index
            df1 = df1.sort_index(axis=1)
            df2 = df2.sort_index(axis=1)

            #TODO: remove this hardcoding once the issue is fixed
            for col in ['Region', 'REGION']:
                df1.rename(columns={col: 'RGN'}, inplace=True)
                df2.rename(columns={col: 'RGN'}, inplace=True)

            for col in ['BUSINESS_UNIT']:
                df1.rename(columns={col: 'BU'}, inplace=True)
                df2.rename(columns={col: 'BU'}, inplace=True)

            for col in ['QTR']:
                df1.rename(columns={col: 'QUARTER'}, inplace=True)
                df2.rename(columns={col: 'QUARTER'}, inplace=True)


            # Check if rows in both dataframes need alignment
            needs_alignment = False

            # Check basic shape and index differences
            if df1.shape[0] != df2.shape[0] or not df1.index.equals(df2.index):
                needs_alignment = True

            # Check if common non-float columns exist and values are properly aligned
            if not needs_alignment:
                common_cols = get_common_non_float_columns(df1, df2)
                if common_cols:
                    # Check if the business entities match row by row
                    for col in common_cols:
                        if not df1[col].equals(df2[col]):
                            self.logger.debug(f"Column '{col}' values do not match between df1 and df2")
                            needs_alignment = True
                            break

            if needs_alignment:
                self.logger.debug(f"Row alignment needed: df1={df1.shape[0]}, df2={df2.shape[0]}")
                df1, df2, common_non_float_cols = align_dataframes(df1, df2)
                self.logger.debug(f"After alignment: df1={df1.shape[0]}, df2={df2.shape[0]}")
            else:
                self.logger.debug(f"DataFrames already properly aligned")
                common_non_float_cols = get_common_non_float_columns(df1, df2)

            self.logger.debug(f"dataframes after pre-processing:")
            self.logger.debug(f"df1: {df1.to_dict('records')}")
            self.logger.debug(f"df2: {df2.to_dict('records')}")

            local_dict = {
                "df1": df1,  # First DataFrame - possibly aligned
                "df2": df2,  # Second DataFrame - possibly aligned
                "pd": pd,  # pandas library
                "np": np  # numpy for additional operations
            }

            # Safely evaluate the suggested pandas expression
            calculations = {}
            try:
                if suggested_expression and suggested_expression.strip():
                    expr = suggested_expression.strip()
                    self.logger.debug(f"Evaluating pandas expression: {expr}")
                    self.logger.debug(f"Available variables: {list(local_dict.keys())}")

                    # Evaluate the pandas expression
                    result = eval(expr, {"__builtins__": {}}, local_dict)
                    self.logger.debug(f"Result for expression: {result}")

                    # Handle different types of results
                    if isinstance(result, pd.DataFrame):
                        # DataFrame result - convert to list of dictionaries
                        results = []
                        for idx, row in result.iterrows():
                            for col in result.columns:
                                value = row[col]
                                if pd.isna(value) or not np.isfinite(value):
                                    self.logger.warning(f"Non-finite result for {idx}-{col}: {value}")
                                    value = float("inf")
                                results.append({
                                    "key": f"{idx}_{col}",
                                    "result": float(value)
                                })

                    elif isinstance(result, pd.Series):
                        # Series result - convert to list of key-value pairs
                        results = []
                        for idx, value in result.items():
                            if pd.isna(value) or not np.isfinite(value):
                                self.logger.warning(f"Non-finite result for {idx}: {value}")
                                value = float("inf")
                            # Create key using common non-float columns from df1
                            key_components = []
                            for col in common_non_float_cols:
                                if col in df1.columns and idx in df1.index:
                                    key_components.append(str(df1.at[idx, col]))

                            # Join components with hyphen or use idx as fallback
                            key = "-".join(key_components) if key_components else str(idx)

                            results.append({
                                "key": key,
                                "result": float(value)
                            })

                    elif isinstance(result, (int, float, np.number)):
                        # Scalar result
                        if pd.isna(result) or not np.isfinite(result):
                            self.logger.warning(f"Non-finite scalar result: {result}")
                            result = float("inf")
                        results = [{
                            "key": "result",
                            "result": float(result)
                        }]

                    else:
                        # Other types - try to convert
                        try:
                            if hasattr(result, 'tolist'):
                                result_list = result.tolist()
                                if isinstance(result_list, list):
                                    results = []
                                    for i, val in enumerate(result_list):
                                        if pd.isna(val) or not np.isfinite(val):
                                            val = float("inf")
                                        results.append({
                                            "key": f"item_{i}",
                                            "result": float(val)
                                        })
                                else:
                                    results = [{"key": "result", "result": float(result_list)}]
                            else:
                                results = [{"key": "result", "result": str(result)}]
                        except Exception as convert_e:
                            self.logger.error(f"Error converting result type {type(result)}: {convert_e}")
                            results = [{
                                "key": "result",
                                "result": None,
                                "error": f"Conversion error: {str(convert_e)}"
                            }]

                    self.logger.debug(f"Calculation Results with the keys: {results}")

                    # Sort results based on sort_on parameter
                    self.logger.debug(f"Sorting results based on sort_on={sort_on}")
                    # Convert results list to DataFrame for more efficient sorting
                    results_df = pd.DataFrame(results)

                    if sort_on:
                        # Sort by numerical values in descending order (higher to lower)
                        self.logger.debug("Sorting by numerical values")
                        self.logger.debug(f"Results before sorting: {results}")

                        # Convert to numeric and sort
                        results_df['result'] = pd.to_numeric(results_df['result'], errors='coerce')
                        results_df = results_df.sort_values(by='result', ascending=False)


                    # Convert back to list of dictionaries
                    results = results_df.to_dict('records')
                    self.logger.debug(f"Sorted results: {results}")

                    calculations["custom_expression"] = results

                else:
                    self.logger.warning("No valid expression found to evaluate")
                    calculations["custom_expression_error"] = "No valid expression found"
                    calculations["custom_expression"] = []

            except Exception as e:
                self.logger.error(f"Error evaluating pandas expression '{suggested_expression}': {str(e)}")
                calculations["custom_expression_error"] = str(e)
                calculations["custom_expression"] = []

            self.logger.debug("^^^^^^^^^^^^")

            # Combine the response with the evaluated calculations
            return {
                "original_data": input_data,
                "dataframes_used": ["df1", "df2"],  # Updated to reflect DataFrame usage
                "mathematical_analysis": {
                    "suggested_expression": suggested_expression,
                    "calculations": calculations,
                },
                "interpretation": response_dict.get("description", "No detailed interpretation available."),
                "llama_initialization-time": query_llama_time,
                "pepgenx_math_time": llm_math_pepgenx_call_time,
            }
        except Exception as e:
            self.logger.debug(
                f"LLM Math service error - Pepgenx API error in analyze_data: {e}"
            )
            return {
            "original_data": input_data,
            "dataframes_used": list(dataframes.keys()) if dataframes else [],
            "mathematical_analysis": {
                "suggested_expression": "",
                "calculations": {
                    "custom_expression": [],
                    "custom_expression_error": str(e)
                },
            },
            "interpretation": f"Error occurred during analysis: {str(e)}",
            "llama_initialization-time": 0,
            "pepgenx_math_time": 0,
            "error": str(e)
        }


    def _extract_values(self, text: str, key: str, is_numeric: bool = True) -> list:
        """
        Helper function to extract values for a given key from the response text.
        """
        # Flexible regex to match the key and its values
        pattern = rf"\*\*{key}\*\*:\s*\(([^)]+)\)"
        match = re.search(pattern, text)
        if not match:
            # Fallback to try matching with triple backticks
            pattern = rf"```{key}\(([^)]+)\)```"
            match = re.search(pattern, text)

            # If still no match, try with single backticks
            if not match:
                pattern = rf"`{key}\(([^)]+)\)`"
                match = re.search(pattern, text)
                if not match:
                    # Try with a generic pattern to match variety and frequency of ` and *
                    pattern = (
                        rf"[`*]{0, 3}{key}[`*]{0, 3}\s*:?\s*\(([^)]+)\)[`*\n]{1, 3}"
                    )
                    match = re.search(pattern, text)

        if match:
            values_str = match.group(1).strip()
            if is_numeric:
                return [float(val.strip()) for val in values_str.split(",")]
            else:
                return [val.strip() for val in values_str.split(",")]
        return []
