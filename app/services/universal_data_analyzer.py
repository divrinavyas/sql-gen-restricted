import json
import re
import time
import numexpr as ne
import numpy as np
from app.services.query_llama import PepXLlama
from typing import Any, Dict, List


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
    

    async def _parse_mathematical_query(self, auth_token, query: str, numeric_values: List[float]) -> Dict[str, Any]:
        results = {
            "input_values": numeric_values,
            "query": query,
            "calculations": {},
            "suggested_expression": None
        }

        MATH_QUERY_PROMPT = """Convert the following natural language math query into a precise mathematical expression:

        Input Query: {question}

        Available Values: {values}

        Guidelines:
        - Use the variable names val_0, val_1, etc. to represent the available numeric values
        - Prefer NumExpr compatible syntax
        - If the query involves multiple operations, break it down step by step
        - Wrap the final expression in ```text(.*?)```
        - Include any necessary mathematical operations or comparisons

        Example Inputs:
        - "What is the sum of these values?"
        - "Calculate the percentage difference between the first and last value"
        - "Find the total after increasing the first value by 20%"

        Converted Expression:```text(.*?)```"""

        # Prepare the prompt for Pepgenx API
        prompt = MATH_QUERY_PROMPT.format(
            question=query,
            values=", ".join(map(str, numeric_values))
        )

        # Initialize the PepXLlama instance
        llama = PepXLlama(
            bearer_token=auth_token,
            model="llama-3.1-70b-instruct",
            max_token=500,
            temperature=0.7,
            top_n=1,
        )

        try:
            # Call the Pepgenx API
            summary_response = await llama.invoke(prompt)
            suggested_expression = str(summary_response.get('response', ''))

            # Extract expression from markdown code blocks if present
            code_block_match = re.search(r'```text(.*?)```', suggested_expression, re.DOTALL)
            if code_block_match:
                suggested_expression = code_block_match.group(1).strip()

            print('suggested_expression', suggested_expression)

            results["suggested_expression"] = suggested_expression

            # Prepare local dictionary for NumExpr
            local_dict = {f'val_{i}': val for i, val in enumerate(numeric_values)}
            local_dict.update({
                'np': np,
                'values': np.array(numeric_values),
                'sum': np.sum(numeric_values),
                'max': np.max(numeric_values),
                'min': np.min(numeric_values)
            })

            # Safely evaluate the suggested expression
            try:
                result = ne.evaluate(suggested_expression, local_dict=local_dict)
                results["calculations"]["custom_expression"] = float(result)
                print('the final results from parse is ', results)
                return results
            except Exception as e:
                results["calculations"]["custom_expression_error"] = str(e)

        except Exception as e:
            print('Error:', str(e))
        
        
    
    def define_functions(self):
        """
        Define function calling schema for data analysis
        
        :return: List of function definitions
        """
        return [
            {
                "name": "analyze_data_with_ai",
                "description": "Perform comprehensive analysis on numeric data based on user query",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "numeric_values": {
                            "type": "array",
                            "items": {"type": "number"},
                            "description": "List of numeric values extracted from the data"
                        },
                        "calculations": {
                            "type": "object",
                            "description": "Detailed mathematical calculations",
                            "additionalProperties": {
                                "type": ["number", "string"]
                            }
                        },
                        "interpretation": {
                            "type": "string",
                            "description": "Natural language interpretation of the data and calculations"
                        }
                    },
                    "required": [
                        "numeric_values", 
                        "calculations", 
                        "interpretation"
                    ]
                }
            }
        ]
    
    async def analyze_data(self, auth_token, data: Any, query: str) -> Dict[str, Any]:
        # Extract numeric values
        numeric_values = self._extract_numeric_values(data)
        print('the numerical values are', numeric_values)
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

            # Safely evaluate the suggested expression
            calculations = {}
            try:
                result = ne.evaluate(suggested_expression, local_dict=local_dict)
                calculations["custom_expression"] = float(result)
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
            print(f"LLM Math service error - Pepgenx API error in analyze_data: {e}")
            raise

# Example usage remains the same as in the previous implementation
# async def main():
    
#     # Initialize analyzer
#     analyzer = UniversalDataAnalyzer()
    
#     # Example 1: Financial Data
#     data = {
#         'What is the NOPBT for Europe in P10 YTD in 2024?':{'values': [1849017692.8743482]},
#         'What is the Net Revenue for Europe in P10 YTD in 2024?': {'values': [10093265498.465311]}
#     }
#     query = "How do you calculate NOPBT as a percentage of Net Revenue?"
    
#     examples = [
#         (data, query)
#     ]
    
#     ctr = 1
#     for data, query in examples:
#         try:
#             print(f"Example {ctr}:")
#             print(f"Input Data: {json.dumps(data)}")
#             print(f"Query: {query}")
#             result = await analyzer.analyze_data(data, query)
#             print("\nAnalysis Result:")
#             print(result["interpretation"])
#             print("*"*25)
#             print(json.dumps(result, indent=2))
#             print("*"*25)
#             ctr += 1
#         except Exception as e:
#             print(f"Error analyzing data: {e}")

# if __name__ == "__main__":
#     asyncio.run(main())