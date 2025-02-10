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
        You are an advanced data analysis assistant. Your task is to analyze the given numeric data based on the calculation query and generate an accurate mathematical expression that can be directly used for computation.

        **Instructions:**
        1. **Correlate and Validate Data Before Expression Generation**:  
        - Ensure that the numeric values from `numeric_values` align with the corresponding keys in `data provided`.  
        - Match the keys or relevant variables across both objects before constructing the mathematical expression.  
        - If any key-value pair in `data provided` does not have a matching key in `numeric_values`, **skip that pair** and proceed with the matched data.

        2. **Convert the Given Natural Language Calculation Query into a Precise Mathematical Expression**:  
        - Ensure the expression is complete and follows NumExpr-compatible syntax.  
        - Use variable names `val_0, val_1, val_2, ...` to represent the numeric values extracted from the matched data.  
        - The number of variables should match exactly the number of correlated numeric values provided:
            - For each available and **matched** value in `numeric_values`, create a corresponding variable `val_0`, `val_1`, `val_2`, etc., up to `val_n-1` (where `n` is the number of matched values).  
        - Maintain the correct sequence of numeric values:  
            - **For calculations involving multiple years**, assign **val_0 to the most recent value (2024)** and **val_1 to the prior year value (2023)**.  
            - **For each 'Net Revenue by BU' query**, pair the most recent year's (2024) data with the prior year's (2023) data for each corresponding BU.  
            - For **growth-related calculations**, follow these rules:  
            - **Growth Rate Formula:** `(current - previous) / previous * 100`  
            - **Decline Rate Formula:** `(previous - current) / previous * 100`  
            - For percentage-related operations, include the multiplication by `100` explicitly.  
            - If the query involves multiple comparisons, generate expressions for each valid combination.  
        - Ensure that **only the required number of variables are used**, based on the number of correlated numeric values (no extra `val_*` variables should be created).

        3. **Strict Formatting Rules**:  
        - Wrap the final expression(s) in ```text(.*?)``` markdown tags.  
        - If there are multiple expressions, separate them using a comma `,`.  

        4. **Provide a Detailed Interpretation of Numeric Data and Calculations**:  
        - Explain the derived mathematical operations.  
        - Highlight the significance of the calculation.  
        - Provide insights based on the computed values.  

        ---  
        **Data Provided:**  
        {json.dumps(data)}  

        **Query:**  
        {query}  

        **Numeric Values:**  
        {numeric_values}  
        """


        print('prompt is', prompt)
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

            # Remove only the first '(' and the last ')' if they exist
            if suggested_expression.startswith("(") and suggested_expression.endswith(")"):
                suggested_expression = suggested_expression[1:-1]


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

            logger.info(f"suggested_expression for query {query} is: {suggested_expression}")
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
