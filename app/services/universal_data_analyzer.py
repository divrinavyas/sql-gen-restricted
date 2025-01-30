import json
import re
import time
import numexpr as ne
import numpy as np
from app.services.query_llama import PepXLlama
from typing import Any, Dict, List
from app.utils.logger import get_logger

logger = get_logger()

class UniversalDataAnalyzer:
    def __init__(self):
        """
        Initialize the Universal Data Analyzer
        """
    
    def _extract_numeric_values(self, data: Any) -> List[float]:
        """
        Recursively extract numeric values from any data structure
        
        :param data: Input data of any type
        :return: List of extracted numeric values
        """
        def _convert_to_numeric(value):
            # Handle various numeric string formats
            if isinstance(value, (int, float)):
                return value
            
            if isinstance(value, str):
                # Remove currency symbols, commas
                cleaned = re.sub(r'[,$]', '', value)
                try:
                    return float(cleaned)
                except ValueError:
                    return None
            
            return None
        
        def _recursive_extract(item):
            # Recursively extract numeric values
            if isinstance(item, (list, tuple)):
                return [val for subitem in item for val in _recursive_extract(subitem) if val is not None]
            
            if isinstance(item, dict):
                return [val for subvals in item.values() for val in _recursive_extract(subvals) if val is not None]
            
            numeric_val = _convert_to_numeric(item)
            return [numeric_val] if numeric_val is not None else []
        
        return _recursive_extract(data)
    

    async def analyze_data(self, auth_token, data: Any, query: str) -> Dict[str, Any]:
        # Extract numeric values
        numeric_values = self._extract_numeric_values(data)
        if not numeric_values:
            return {}
        
        # Combine mathematical query and data interpretation in one API call
        prompt = f"""
        You are an advanced data analysis assistant. 
        Perform the following tasks:
        1. Convert the given natural language query into a precise mathematical expression.
        2. Provide a detailed interpretation of numeric data, mathematical operations, and user queries.
        3. Explain the calculations, their significance, and any insights derived.

        Data: {json.dumps(data)}
        Query: {query}
        Numeric Values: {numeric_values}

        Guidelines for Expression Conversion:
        - Use the variable names val_0, val_1, etc., to represent the numeric values.
        - Use NumExpr-compatible syntax for mathematical expressions.
        - If the query involves multiple operations, break it down step by step.
        - Wrap the final expression in ```text(.*?)```.

        Example Queries:
        - "What is the sum of these values?"
        - "Calculate the percentage difference between the first and last value."
        - "Find the total after increasing the first value by 20%."

        Provide the results in the following format:
        - Suggested Expression: ```text(.*?)```
        - Calculations: (Include the results of the expression and any other operations)
        - Interpretation: (Explain the significance of the calculations)
        """
        start_time = time.time()

        try:
            llama = PepXLlama(
                bearer_token=auth_token,
                model="llama-3.1-70b-instruct",
                max_token=1000,
                temperature=0.7,
                top_n=1,
            )
            query_llama_time = time.time() - start_time
            start_time = time.time()

            response = await llama.invoke(prompt)
            llm_math_pepgenx_call_time = time.time() - start_time
            logger.info(f"the response from llm math call is {llm_math_pepgenx_call_time}")
            # Extract the suggested expression from the response
            suggested_expression = response.get('response', '')
            code_block_match = re.search(r'```text(.*?)```', suggested_expression, re.DOTALL)
            if code_block_match:
                suggested_expression = code_block_match.group(1).strip()

            # Prepare local dictionary for NumExpr
            local_dict = {f'val_{i}': val for i, val in enumerate(numeric_values)}
            local_dict.update({
                'np': np,
                'values': np.array(numeric_values),
                'sum': np.sum(numeric_values),
                'max': np.max(numeric_values),
                'min': np.min(numeric_values)
            })
            # Handle tuple case by converting to a string
            if isinstance(suggested_expression, tuple):
                suggested_expression = ",".join(suggested_expression)

            # Ensure it's a valid string
            suggested_expression = str(suggested_expression).strip()

            # Remove the first and last character only if they are parentheses
            if suggested_expression.startswith("(") and suggested_expression.endswith(")"):
                suggested_expression = suggested_expression[1:-1]  # Remove outer parentheses

            # Split expressions while handling spaces
            expressions = [expr.strip() for expr in suggested_expression.split(",")]

            # Safely evaluate the suggested expression
            calculations = {}
            try:
                results = []
                for expr in expressions:
                    expr = expr.strip()  # Remove whitespace
                    result = ne.evaluate(expr, local_dict=local_dict)  # Safely evaluate
                    results.append(float(result))  # Convert result to float

                calculations["custom_expression"] = results  # Store list of results
            except Exception as e:
                calculations["custom_expression_error"] = str(e)

            # Combine the response with the evaluated calculations
            return {
                "original_data": data,
                "query": query,
                "numeric_values": numeric_values,
                "mathematical_analysis": {
                    "suggested_expression": suggested_expression,
                    "calculations": calculations
                },
                "interpretation": response.get('response', 'No detailed interpretation available.'),
                "llama_initialization-time": query_llama_time,
                "pepgenx_math_time": llm_math_pepgenx_call_time
            }

        except Exception as e:
            logger.debug(f"LLM Math service error - Pepgenx API error in analyze_data: {e}")
            raise
