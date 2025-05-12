import json
import re
import time
import numexpr as ne
import numpy as np
from app.services.query_llama import PepXLlama
from typing import Any, Dict, List


class UniversalDataAnalyzer:
    def __init__(self, logger):
        self.logger = logger
        """
        Initialize the Universal Data Analyzer
        """

    @staticmethod
    def clean_json_response(response):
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
            model="llama-3.3-70b-instruct",
            max_token=1000,
            temperature=0.7,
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

    async def analyze_data(self, auth_token: str, sql_outputs:str) -> Dict[str, Any]:
        """
        Analyze the data by extracting numeric values and generating a mathematical expression based on the query.
        """
        # Prepare the prompt for extracting numeric values and generating the suggested expression
        prompt = f"""
        You are an advanced data analyst.

        IMPORTANT: First read all instructions completely before generating a response. Your output must be a single valid JSON object without any backticks, commentary, newlines, or tab characters.
        
        **Input Format:**
        - `sql_outputs` contains sections labeled with "### Query Label: X" where X is a letter (A, B, etc.)
        - Each section has a Question and a Response containing answer of the question
        - `calculation_steps` is a list of mathematical expressions using these labels as variables for your reference

        **Task Overview:**
        1. Extract numeric values from sub_query answer.
        2. Understand the sub_query and reference calculation provided and generate a NumExpr-compatible expression.

        ---

        **Part 1: Extract Numeric Values**
        - Each `sql_outputs` object has a single top-level key (e.g., a question), and its value is a nested dictionary containing key-value pairs.
        - **ONLY consider the keys inside the nested dictionaries**, not the top-level question strings.
        - Identify all **unique keys** that appear in at least one of the two nested dictionaries.
        - If both nested dictionaries contain **exactly the same single key**, extract values directly, without aligning or adding zero-padding.
        - Otherwise, align by the full set of unique keys:
            - For each unique key, extract the value from both nested dictionaries.
            - If a key is **missing in one dictionary**, assign its value as `0` in that object.
            - Only consider **exact key matches** (e.g., "ABC 1" and "ABC 2" are distinct).
            - **Ignore any key if it is missing from both objects.**

        ---

        **Part 2: Generate Expression**
        - Based on the `query`, generate a **mathematical expression** using:
            - `val_0, val_1, ...` for `numeric_values1`
            - `val2_0, val2_1, ...` for `numeric_values2`
        - Use these specific rules for interpreting comparison queries:
            - For queries with "difference" or "vs." or "compared to" without any mention of percentages: Use ABSOLUTE difference `val_0 - val2_0`
            - For queries with "percentage difference", "percent difference", "growth", "variance", or "change rate": Use PERCENTAGE CHANGE formula `((val_0 - val2_0) / val2_0) * 100`
            - For queries asking for "ratio" or "proportion": Use simple division `val_0 / val2_0`
            - For queries with "as a percentage of" or "percent of" or "percentage of": Use PERCENTAGE COMPOSITION formula `(val_0 / val2_0) * 100`
            - For queries with "percentage" but none of the above specific patterns: Determine if the query is asking about:
                * How one value compares to another as a portion (use `(val_0 / val2_0) * 100`)
                * How much one value has changed from another (use `((val_0 - val2_0) / val2_0) * 100`)
            - If subtraction or division is needed, the first set (`val_`) is always the **minuend/dividend**.

        **Valid Expression Examples:**
        - `val_0 - val2_0,val_1 - val2_1,..`                     ← for direct/absolute difference
        - `((val_0 - val2_0) / val2_0) * 100, ((val_1 - val2_1) / val2_1) * 100, ...`  ← for percentage difference/growth/variance
        - `val_0 / val2_0, val_1 / val2_1, ...`                     ← for ratio

        - Avoid using `val2_ - val_` in percentage formulas.
        - Always multiply by 100 explicitly for percentage values.
        - If multiple operations are needed, create expressions for each.
        - Return the **full expression** without truncation.

        ---

        **Required Output Format:**
        You must respond with a valid JSON object containing exactly these four keys:
        1. "common_keys": array of all unique keys used for alignment (from the nested dictionaries only)
        2. "numeric_values1": array of values from the first object, aligned by key order
        3. "numeric_values2": array of values from the second object, using the same key order (use 0 for missing keys)
        4. "suggested_expression": array of string containing the NumExpr-compatible expression for every row

        Do NOT add any backticks, JSON formatting characters, or any commentary. The output should be a plain JSON object that can be loaded directly with json.loads() in Python.

        ---

        **Input Data:**  
        {sql_outputs}
        """

        start_time = time.time()

        try:
            llama = PepXLlama(
                bearer_token=auth_token,
                model="llama-3.3-70b-instruct",
                max_token=1000,
                temperature=0.7,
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
            response_text = str(response.get("response", ""))

            # Extract numeric_values_1, numeric_values_2, key_set and suggested expresison from response
            response_dict = self.clean_json_response(response_text)
            numeric_values_1 = response_dict.get("numeric_values1", [])
            numeric_values_2 = response_dict.get("numeric_values2", [])
            keys = response_dict.get("common_keys", [])
            suggested_expression = response_dict.get("suggested_expression", [])
            expressions = [expr.strip() for expr in suggested_expression]

            # # Extract numeric_values_1, numeric_values_2, and key_set using more flexible regex
            # numeric_values_1 = self._extract_values(response_text, "numeric_values_1")
            # numeric_values_2 = self._extract_values(response_text, "numeric_values_2")
            # keys = self._extract_values(response_text, "key_set", is_numeric=False)

            # # Extract the suggested expression from the response
            # suggested_expression_match = re.search(
            #     r"```expression\((.*?)\)```", response_text, re.DOTALL
            # )
            # suggested_expression = ""
            # if suggested_expression_match:
            #     suggested_expression = suggested_expression_match.group(1).strip()
            # else:
            #     # Try with single backticks if triple backticks pattern doesn't match
            #     single_ticks_match = re.search(
            #         r"`expression\((.*?)\)`", response_text, re.DOTALL
            #     )
            #     if single_ticks_match:
            #         suggested_expression = single_ticks_match.group(1).strip()
            #     else:
            #         # Generic expression pattern to match variety and frequency of ` and *
            #         generic_match = re.search(
            #             r"[`*]{0,3}expression[`*]{0,3}\s*:?\s*\((.*?)\)[`*\n]{1,3}", response_text, re.DOTALL
            #         )
            #         if generic_match:
            #             suggested_expression = generic_match.group(1).strip()

            # Prepare local dictionary for NumExpr
            local_dict = {f"val_{i}": val for i, val in enumerate(numeric_values_1)}
            local_dict.update(
                {f"val2_{i}": val for i, val in enumerate(numeric_values_2)}
            )

            # Handle empty arrays safely by providing default values
            np_array1 = np.array(numeric_values_1)
            np_array2 = np.array(numeric_values_2)

            local_dict.update(
                {
                    "np": np,
                    "values": np_array1,
                    "values2": np_array2,
                    "sum": np.sum(np_array1) if len(np_array1) > 0 else 0,
                    "sum2": np.sum(np_array2) if len(np_array2) > 0 else 0,
                    "max": np.max(np_array1) if len(np_array1) > 0 else 0,
                    "max2": np.max(np_array2) if len(np_array2) > 0 else 0,
                    "min": np.min(np_array1) if len(np_array1) > 0 else 0,
                    "min2": np.min(np_array2) if len(np_array2) > 0 else 0,
                }
            )

            # # Handle tuple case by converting to a string
            # if isinstance(suggested_expression, tuple):
            #     suggested_expression = ",".join(suggested_expression)

            # # Ensure it's a valid string
            # suggested_expression = str(suggested_expression).strip()

            # # Remove only the first '(' and the last ')' if they exist
            # if (
            #     suggested_expression.startswith("(")
            #     and suggested_expression.endswith(")")
            #     and suggested_expression.count("(") == 1
            #     and suggested_expression.count(")") == 1
            #     and "," in suggested_expression
            # ):  # Only if it looks like a tuple
            #     suggested_expression = suggested_expression[1:-1]

            # # Split expressions while handling spaces
            # expressions = [expr.strip() for expr in suggested_expression.split(",")]

            # Safely evaluate the suggested expression
            calculations = {}
            try:
                results = []
                # Only process expressions if there are matching keys and values and expressions are not empty
                if expressions and keys and len(expressions) == len(keys):
                    for expr, key in zip(expressions, keys):
                        expr = expr.strip()  # Remove whitespace
                        if expr:  # Only evaluate if the expression is not empty
                            result = ne.evaluate(
                                expr, local_dict=local_dict
                            )  # Safely evaluate
                            results.append(
                                {"key": key, "result": float(result)}
                            )  # Convert result to float
                        else:
                            self.logger.warning(
                                f"Empty expression found for key: {key}"
                            )
                            results.append(
                                {
                                    "key": key,
                                    "result": None,
                                    "error": "Empty expression",
                                }
                            )
                elif not expressions or all(not expr.strip() for expr in expressions):
                    self.logger.warning("No valid expressions found to evaluate")
                    calculations["custom_expression_error"] = (
                        "No valid expressions found"
                    )

                calculations["custom_expression"] = results  # Store list of results
            except Exception as e:
                self.logger.error(
                    f"Error evaluating expression '{suggested_expression}': {str(e)}"
                )
                calculations["custom_expression_error"] = str(e)

            self.logger.debug("^^^^^^^^^^^^")
            # Combine the response with the evaluated calculations
            return {
                "original_data": sql_outputs,
                "numeric_values_1": numeric_values_1,
                "numeric_values_2": numeric_values_2,
                "mathematical_analysis": {
                    "suggested_expression": suggested_expression,
                    "calculations": calculations,
                },
                "interpretation": response.get(
                    "response", "No detailed interpretation available."
                ),
                "llama_initialization-time": query_llama_time,
                "pepgenx_math_time": llm_math_pepgenx_call_time,
            }

        except Exception as e:
            self.logger.debug(
                f"LLM Math service error - Pepgenx API error in analyze_data: {e}"
            )
            raise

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
