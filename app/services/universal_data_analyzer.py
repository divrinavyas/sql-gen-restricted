import json
import re
import time
import numexpr as ne
import numpy as np
from app.services.query_llama import PepXLlama, Models
from typing import Any, Dict, List


class UniversalDataAnalyzer:
    def __init__(self, logger):
        self.logger = logger
        """
        Initialize the Universal Data Analyzer
        """

    async def analyze_data(
        self, auth_token, sql_outputs: List[Dict[str, Any]], query: str
    ) -> Dict[str, Any]:
        """
        Analyze the data by extracting numeric values and generating a mathematical expression based on the query.
        """
        # Prepare the prompt for extracting numeric values and generating the suggested expression
        prompt = f"""
        You are an advanced data analyst. Your task is to:
        1. Extract numeric values from the provided SQL outputs.
        2. Generate a mathematical expression based on the user query.

        **Instructions:**

        1. **Extract numeric values**:
            - **Identify common keys** that exist **in both objects** of `sql_outputs`. Any key that is present in only **one** object must be **completely ignored in both objects**. Do not assign zero or placeholder values to missing keys.
            - **Important:** Keys must have an **exact match** in both objects.  
                - **Do not** include keys that have partial matches. (For example, `ABC 1` and `ABC 2` are **not** the same key and must be treated as separate keys).

            - Extract numeric values in **two sets**:
                - **First Set (`numeric_values_1`)**: Extract numeric values from the **first object** of `sql_outputs` using only the identified common keys.
                - **Second Set (`numeric_values_2`)**: Extract numeric values from the **second object** of `sql_outputs`, and order the values in **exactly the same order** of keys in the first set (`numeric_values_1`).
                    - **Important**: The values in `numeric_values_2` must correspond to the **same keys** as in `numeric_values_1`, and the order of keys must **exactly match** the order in `numeric_values_1`.
                    - For example:
                        - If `numeric_values_1` has keys `[ABC, ABD, DEF, GHI]`, then `numeric_values_2` must have values for  **only matching keys in the exact same order**.
            - Provide the extracted **key_set** representing the order of numeric values.
            - **Important**: Return the extracted numeric values, key_set in the following **exact format**:
            ```numeric_values_1(float_number1, float_number2, ...)```
            ```numeric_values_2(float_number3, float_number4, ...)```
            ```key_set(key1, key2, ...)```

            - **Strict Exclusion Rule**: If a key does not exist in both objects, it must be **entirely omitted** sets and from the `key_set`.  
                - Example: If `numeric_values_1` contains `[ABC, ABD, DEF, GHI]`, then `numeric_values_2` must contain values **only for those same keys in the exact same order**.

        2. **Generate the suggested expression**:
        - Convert the given natural language query into a precise mathematical expression.
        - Ensure the expression is complete and follows NumExpr-compatible syntax.
        - Use variable names `val_0, val_1, val_2, ...` to represent the numeric values from `numeric_values_1`.
        - Use variable names `val2_0, val2_1, val2_2, ...` to represent the numeric values from `numeric_values_2`.
        - Always ensure that `numeric_values_1` appears first in any operation.
        - If subtraction or division is involved, `val_0, val_1, ...` (from `numeric_values_1`) must always be the minuend/dividend.
        - **Correct format**: 
            - If the query **explicitly** asks for a percentage change or relative difference, use the format:
                ```expression(((val_0 - val2_0) / val2_0) * 100)```
            - If the query **only asks for the difference**, use:
                ```expression(val_0 - val2_0)```
            - **Do not assume percentage-based calculations unless explicitly stated.**
        - **Incorrect format (DO NOT USE)**: `((val2_0 - val_0) / val_0) * 100`
        - For percentage-related operations, include the multiplication by `100` explicitly.
        - If the query involves multiple comparisons, generate expressions for each valid combination.
        -  **Important**: Return the suggested expression in the following **exact format**:
            ```expression(.*?)```
        - **Do not truncate the expression with ellipsis (`...`)**. Provide the **complete expression** even if it is long.

        **Example Queries:**
        - "What is the sum of these values?"
        - "Calculate the percentage difference between the first and last value."
        - "Find the total after increasing the first value by 20%."

        **Provide the results in the following format:**
        - Numeric Values (First Set): ```numeric_values_1(float_number1, float_number2, ...)```
        - Numeric Values (Second Set): ```numeric_values_2(float_number3, float_number4, ...)```
        - Key Set (common for both Numeric Values): ```key_set(key1, key2, ...)```
        - Suggested Expression: ```expression(.*?)```

        **Data:**
        {json.dumps(sql_outputs)}

        **Query:**
        {query}
        """
        
        start_time = time.time()

        try:
            llama = PepXLlama(
                bearer_token=auth_token,
                model=Models.LLAMA_INSTRUCT_3_3.value,
                max_token=1000,
                temperature=0.7,
                top_n=1,
                logger=self.logger,
            )
            query_llama_time = time.time() - start_time
            start_time = time.time()

            # Call Llama to get both numeric values and suggested expression
            self.logger.debug("**************")
            self.logger.debug(f"LLM Math query: {query}")
            self.logger.debug(f"LLM Math prompt: {prompt}")
            response = await llama.invoke(prompt)
            llm_math_pepgenx_call_time = time.time() - start_time

            # Ensure the response is a string
            response_text = str(response.get("response", ""))
            self.logger.debug(f"LLM Math response for query {query}: {response_text}")

            # Extract numeric_values_1, numeric_values_2, and key_set using more flexible regex
            numeric_values_1 = self._extract_values(response_text, "numeric_values_1")
            numeric_values_2 = self._extract_values(response_text, "numeric_values_2")
            keys = self._extract_values(response_text, "key_set", is_numeric=False)


            # Extract the suggested expression from the response
            suggested_expression_match = re.search(
                r"```expression\((.*?)\)```", response_text, re.DOTALL
            )
            suggested_expression = ""
            if suggested_expression_match:
                suggested_expression = suggested_expression_match.group(1).strip()
            else:
                # Try with single backticks if triple backticks pattern doesn't match
                single_ticks_match = re.search(
                    r"`expression\((.*?)\)`", response_text, re.DOTALL
                )
                if single_ticks_match:
                    suggested_expression = single_ticks_match.group(1).strip()
                else:
                    # Generic expression pattern to match variety and frequency of ` and *
                    generic_match = re.search(
                        r"[`*]{0,3}expression[`*]{0,3}\s*:?\s*\((.*?)\)[`*\n]{1,3}", response_text, re.DOTALL
                    )
                    if generic_match:
                        suggested_expression = generic_match.group(1).strip()
						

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

            # Handle tuple case by converting to a string
            if isinstance(suggested_expression, tuple):
                suggested_expression = ",".join(suggested_expression)

            # Ensure it's a valid string
            suggested_expression = str(suggested_expression).strip()

            # Remove only the first '(' and the last ')' if they exist
            if (
                suggested_expression.startswith("(")
                and suggested_expression.endswith(")")
                and suggested_expression.count("(") == 1
                and suggested_expression.count(")") == 1
                and "," in suggested_expression
            ):  # Only if it looks like a tuple
                suggested_expression = suggested_expression[1:-1]

            # Split expressions while handling spaces
            expressions = [expr.strip() for expr in suggested_expression.split(",")]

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

            self.logger.info(
                f"suggested_expression for query {query} is: {suggested_expression}"
            )

            self.logger.debug("^^^^^^^^^^^^")
            # Combine the response with the evaluated calculations
            return {
                "original_data": sql_outputs,
                "query": query,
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
                    pattern = rf"[`*]{0,3}{key}[`*]{0,3}\s*:?\s*\(([^)]+)\)[`*\n]{1,3}"
                    match = re.search(pattern, text)

        if match:
            values_str = match.group(1).strip()
            if is_numeric:
                return [float(val.strip()) for val in values_str.split(",")]
            else:
                return [val.strip() for val in values_str.split(",")]
        return []
