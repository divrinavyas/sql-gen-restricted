import json
import re
import time
import traceback
from typing import Any, Dict

import numpy as np
import pandas as pd

from app.services.query_llama import PepXLlama
from app.utils.dataframe_operations import align_dataframes, get_common_non_float_columns
from app.utils.prompt_periodic_update import PromptManager
from app.utils.security_validator import validate_and_eval_expression, validate_response_data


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
        # SECURITY: Validate response data extraction to prevent potential SSRF/injection
        # Using validate_response_data ensures untrusted LLM output is safely extracted
        response_text = str(validate_response_data(response, "response", ""))
        response_dict = self.clean_json_response(response_text)
        return response_dict

    async def analyze_data(self, auth_token: str, input_data: str, schema_name: str, dataframes: dict, group_level: bool = False, sort_on: bool = True) -> Dict[str, Any]:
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

        try:
            # Prepare the prompt for extracting numeric values and generating the suggested expression
            if group_level:
                sub_prompt_type = "math_group_prompt"
            else:
                sub_prompt_type = "math_non_group_prompt"

            prompt_template_manager = PromptManager(self.logger)
            prompts = await prompt_template_manager.get_prompt(schema=schema_name, prompt_types=[sub_prompt_type, "math_prompt"])

            for prompt in prompts:
                if prompt.get("prompt_type") in ["math_group_prompt", "math_non_group_prompt"]:
                    input_format = prompt.get("prompt_template")
                elif prompt.get("prompt_type") == "math_prompt":
                    prompt_template = prompt.get("prompt_template")

            prompt = prompt_template.format(input_format=input_format, input_data=input_data)

        except Exception as e:
            self.logger.error(f"Error in math prompt generation, {str(e)}")
            traceback.print_exc()
            raise Exception(e)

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

            # SECURITY: Validate response data extraction to prevent potential SSRF/injection
            # Using validate_response_data ensures untrusted LLM output is safely extracted
            response_text = str(validate_response_data(response, "response", ""))
            response_dict = self.clean_json_response(response_text)
            # SECURITY: Validate response data extraction to prevent potential SSRF/injection
            # Using validate_response_data ensures untrusted LLM output is safely extracted
            suggested_expression = validate_response_data(response_dict, "suggested_expression", "")

            # Prepare local dictionary for pandas evaluation
            # Note: df1 and df2 should be passed as parameters to this function or available in scope
            df1 = dataframes["df_1"]
            df2 = dataframes["df_2"]

            self.logger.debug("dataframes before pre-processing:")
            self.logger.debug(f"df1: {df1.to_dict('records')}")
            self.logger.debug(f"df2: {df2.to_dict('records')}")

            # Sort columns alphabetically using sort_index
            df1 = df1.sort_index(axis=1)
            df2 = df2.sort_index(axis=1)

            # TODO: remove this hardcoding once the issue is fixed
            for col in ["Region", "REGION"]:
                df1.rename(columns={col: "RGN"}, inplace=True)
                df2.rename(columns={col: "RGN"}, inplace=True)

            for col in ["BUSINESS_UNIT"]:
                df1.rename(columns={col: "BU"}, inplace=True)
                df2.rename(columns={col: "BU"}, inplace=True)

            for col in ["QTR"]:
                df1.rename(columns={col: "QUARTER"}, inplace=True)
                df2.rename(columns={col: "QUARTER"}, inplace=True)

            for col in ["CHNL_GRPNG"]:
                df1.rename(columns={col: "CHANNEL"}, inplace=True)
                df2.rename(columns={col: "CHANNEL"}, inplace=True)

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
                self.logger.debug("DataFrames already properly aligned")
                common_non_float_cols = get_common_non_float_columns(df1, df2)

            self.logger.debug("dataframes after pre-processing:")
            self.logger.debug(f"df1: {df1.to_dict('records')}")
            self.logger.debug(f"df2: {df2.to_dict('records')}")

            local_dict = {
                "df1": df1,  # First DataFrame - possibly aligned
                "df2": df2,  # Second DataFrame - possibly aligned
                "pd": pd,  # pandas library
                "np": np,  # numpy for additional operations
            }

            # Safely evaluate the suggested pandas expression
            calculations = {}
            try:
                if suggested_expression and suggested_expression.strip():
                    expr = suggested_expression.strip()
                    self.logger.debug(f"Evaluating pandas expression: {expr}")
                    self.logger.debug(f"Available variables: {list(local_dict.keys())}")

                    # SECURITY: Use centralized expression validator from security_validator.py
                    # This prevents code injection by validating the expression structure
                    # before evaluation and restricting available operations to a safe allowlist
                    try:
                        result = validate_and_eval_expression(expr, local_dict)
                        self.logger.debug(f"Result for expression: {result}")
                    except ValueError as ve:
                        # Expression validation failed - contains forbidden operations
                        self.logger.error(f"Expression validation failed: {ve}")
                        calculations["custom_expression_error"] = f"Forbidden operation in expression: {str(ve)}"
                        calculations["custom_expression"] = []
                        return {
                            "original_data": input_data,
                            "dataframes_used": ["df1", "df2"],
                            "mathematical_analysis": {
                                "suggested_expression": suggested_expression,
                                "calculations": calculations,
                            },
                            "interpretation": "Expression validation failed - contains forbidden operations",
                            "llama_initialization-time": query_llama_time,
                            "pepgenx_math_time": llm_math_pepgenx_call_time,
                        }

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
                                results.append({"key": f"{idx}_{col}", "result": float(value)})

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

                            results.append({"key": key, "result": float(value)})

                    elif isinstance(result, (int, float, np.number)):
                        # Scalar result
                        if pd.isna(result) or not np.isfinite(result):
                            self.logger.warning(f"Non-finite scalar result: {result}")
                            result = float("inf")
                        results = [{"key": "result", "result": float(result)}]

                    else:
                        # Other types - try to convert
                        try:
                            if hasattr(result, "tolist"):
                                result_list = result.tolist()
                                if isinstance(result_list, list):
                                    results = []
                                    for i, val in enumerate(result_list):
                                        if pd.isna(val) or not np.isfinite(val):
                                            val = float("inf")
                                        results.append({"key": f"item_{i}", "result": float(val)})
                                else:
                                    results = [{"key": "result", "result": float(result_list)}]
                            else:
                                results = [{"key": "result", "result": str(result)}]
                        except Exception as convert_e:
                            self.logger.error(f"Error converting result type {type(result)}: {convert_e}")
                            results = [{"key": "result", "result": None, "error": f"Conversion error: {str(convert_e)}"}]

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
                        results_df["result"] = pd.to_numeric(results_df["result"], errors="coerce")
                        results_df = results_df.sort_values(by="result", ascending=False)

                    # Convert back to list of dictionaries
                    results = results_df.to_dict("records")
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
            self.logger.debug(f"LLM Math service error - Pepgenx API error in analyze_data: {e}")
            return {
                "original_data": input_data,
                "dataframes_used": list(dataframes.keys()) if dataframes else [],
                "mathematical_analysis": {
                    "suggested_expression": "",
                    "calculations": {"custom_expression": [], "custom_expression_error": str(e)},
                },
                "interpretation": f"Error occurred during analysis: {str(e)}",
                "llama_initialization-time": 0,
                "pepgenx_math_time": 0,
                "error": str(e),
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
                    pattern = rf"[`*]{0, 3}{key}[`*]{0, 3}\s*:?\s*\(([^)]+)\)[`*\n]{1, 3}"
                    match = re.search(pattern, text)

        if match:
            values_str = match.group(1).strip()
            if is_numeric:
                return [float(val.strip()) for val in values_str.split(",")]
            else:
                return [val.strip() for val in values_str.split(",")]
        return []
