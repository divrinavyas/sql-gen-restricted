import json
import string
import time
from typing import Tuple

import pandas as pd

from app.models.query import BackendResponse, QueryPayload, SummaryResponse
from app.services.prompt_builder import PromptBuilder
from app.services.query_llama import PepXLlama
from app.utils.json_response_formatter import (
    format_json_response, sanitize_and_parse_json_response)
from app.utils.markdown_utils import df_to_markdown, glossary_to_markdown
from app.utils.scaling import (apply_scaling, format_large_number,
                               get_scale_from_glossary)


class SummaryService:
    def __init__(
        self,
        user_id: str,
        payload: QueryPayload,
        auth_token: str,
        logger,
    ):
        self.user_id = user_id
        self.payload = payload
        self.auth_token = auth_token
        self.logger = logger

    async def generate(
        self,
        backend_response: BackendResponse,
        groups_info: list,
        narrative_summary: bool = False,
        sql_outputs_section=None,
        calculation_section=None,
        narrative_summary_group_prompt=None,
        follow_up=False,
    ) -> Tuple[SummaryResponse, float]:
        
        response_prefix = ""

        if not groups_info:
            # Continue with empty data - let the LLM handle the "no data" response
            self.logger.warning(
                "No groups_info provided"
                "continuing with summary generation for empty data case"
            )

        start_time = time.time()
        glossary = backend_response.data.glossary
        group_info = self.generate_group_info(groups_info, glossary, narrative_summary)

        # Remove SQL Queries for narrative summary queries
        if narrative_summary:
            for sql_output_section in sql_outputs_section:
                queries = sql_output_section.get("queries", [])
                sql_output_section["queries"] = [
                    {k: v for k, v in query.items() if k != "sql_query"}
                    for query in queries
                ]

        if self.payload.query.strip().lower().rstrip(
            string.punctuation
        ) != backend_response.data.framed_question.strip().lower().rstrip(
            string.punctuation
        ):
            response_prefix = (
                f'Make a new key in response "framed_query". This key is mandatory Its value is '
                f'"This response is based on the framed query: {backend_response.data.framed_question}"\n'
            )

        prompt = PromptBuilder.summary_prompt(
            self.payload,
            backend_response,
            group_info,
            response_prefix,
            narrative_summary,
            self.user_id,
            sql_outputs_section,
            calculation_section,
            narrative_summary_group_prompt,
            follow_up,
        )
        self.logger.debug(f"Final Summary Prompt for LLM: \n{prompt}")

        llama = PepXLlama(
            bearer_token=self.auth_token,
            max_token=500,
            temperature=0.5,
            top_n=1,
            logger=self.logger,
        )

        summary_response = await llama.invoke(prompt)
        summary_time = time.time() - start_time

        self.logger.debug(f"LLM Response: {summary_response.get('response', '')}")
        llm_text_response = summary_response.get("response", "")

        # Parse and sanitize the LLM response
        parsed_json, parse_success = sanitize_and_parse_json_response(
            llm_text_response, self.logger
        )
        self.logger.debug(f"sanitized Response: {parsed_json}")

        if parse_success:
            # Format all fields to ensure proper markdown formatting
            formatted_json = format_json_response(parsed_json, self.logger)
            formatted_json["glossary"] = glossary_to_markdown(glossary)
            self.logger.debug(f"Formatted Response: {formatted_json}")

            # Ensure sorting order is maintained in the answer
            if "answer" in formatted_json:
                time_related_keywords = ["day", "month", "period", "year", "quarter"]
                is_time_related = any(
                    keyword in formatted_json["answer"].lower()
                    for keyword in time_related_keywords
                )

                if not is_time_related:
                    lines = formatted_json["answer"].split("\n")
                    sections = []  # Will hold sections of text + tables
                    current_section = []  # Current section accumulator
                    current_table = []  # Current table accumulator
                    in_table = False
                    is_header = False
                    is_separator = False
                    table_context = ""  # Store text leading to a table for context

                    # First pass: split content into sections of text and tables, preserving context
                    for i, line in enumerate(lines):
                        if line.strip().startswith("|") and line.strip().endswith("|"):
                            # Possible table row
                            if not in_table:
                                in_table = True
                                # Store text context that comes before this table
                                if current_section:
                                    table_context = "\n".join(current_section)
                                    sections.append(
                                        {"type": "text", "content": current_section}
                                    )
                                    current_section = []
                                current_table = []

                            # Check if it's a table separator (| --- | --- |)
                            if "---" in line and in_table and len(current_table) == 1:
                                is_separator = True
                                current_table.append((None, None, line, "separator"))
                            elif len(current_table) == 0 or is_separator:
                                # This is a header or the first row after separator
                                is_header = True
                                current_table.append((None, None, line, "header"))
                                is_separator = False
                            else:
                                # This is a data row
                                try:
                                    parts = line.split("|")
                                    if len(parts) >= 3:
                                        region = parts[1].strip()
                                        value_text = parts[2].strip()
                                        # Extract numeric value
                                        value_str = (
                                            value_text.replace("$", "")
                                            .replace(",", "")
                                            .replace("(", "-")
                                            .replace(")", "")
                                            .replace("M", "")
                                        )
                                        try:
                                            value = float(value_str)
                                            current_table.append(
                                                (region, value, line, "data")
                                            )
                                        except ValueError:
                                            current_table.append(
                                                (region, None, line, "data")
                                            )
                                    else:
                                        current_table.append((None, None, line, "data"))
                                except Exception:
                                    current_table.append((None, None, line, "data"))
                        else:
                            # Not a table row
                            if in_table:
                                # End of table - add it to sections with its context
                                if current_table:
                                    sections.append(
                                        {
                                            "type": "table",
                                            "content": current_table,
                                            "context": table_context,
                                        }
                                    )
                                    table_context = ""
                                in_table = False
                                is_header = False
                            current_section.append(line)

                    # Add any remaining content
                    if in_table and current_table:
                        sections.append(
                            {
                                "type": "table",
                                "content": current_table,
                                "context": table_context,
                            }
                        )
                    elif current_section:
                        sections.append({"type": "text", "content": current_section})

                    if not follow_up:
                        # Second pass: process each section (preserving order)
                        sort_descending = (
                            "higher to lower" in self.payload.query.lower()
                            or "descending" in self.payload.query.lower()
                        )
                        processed_lines = []

                        # Process each section in order
                        for section in sections:
                            if section["type"] == "text":
                                # Add text sections directly
                                processed_lines.extend(section["content"])
                            else:
                                # Process table sections with sorting
                                table = section["content"]
                                headers = []
                                data_rows = []

                                for row in table:
                                    if row[3] in ["header", "separator"]:
                                        headers.append(row[2])
                                    else:
                                        data_rows.append(row)

                                # Sort data rows
                                sorted_data = sorted(
                                    data_rows,
                                    key=lambda x: (
                                        x[1] is None,
                                        (
                                            -x[1]
                                            if sort_descending and x[1] is not None
                                            else x[1]
                                        ),
                                    ),
                                )

                                # Combine headers and sorted data
                                processed_lines.extend(headers)
                                processed_lines.extend([row[2] for row in sorted_data])

                        # Update the formatted JSON answer
                        formatted_json["answer"] = "\n".join(processed_lines)

            summary_response["json_response"] = formatted_json
            self.logger.debug(
                f"Successfully parsed and formatted JSON response with keys: {list(formatted_json.keys())}"
            )
        else:
            # If JSON parsing fails, use the fallback response
            self.logger.warning(
                f"Using fallback response structure with original text as answer"
            )
            summary_response["json_response"] = (
                parsed_json  # This will be {"answer": llm_text_response}
            )

        summary_response = SummaryResponse(**summary_response["json_response"])
        return summary_response, summary_time

    def generate_group_info(self, groups_info, glossary, is_narrative_summary):
        output = "### SQL Outputs & Calculations\n"
        scale = get_scale_from_glossary(glossary)

        if not groups_info:
            # Handle empty groups case
            output += "\nNo data was returned from the database queries.\n"
            output += "This could be due to:\n"
            output += "- No matching records for the specified criteria\n"
            output += "- Filters that are too restrictive\n"
            output += "- Data not being available for the requested time period or dimensions\n"
        else:
            for group in groups_info:
                group_label = group.get("group_label", "Unknown Group")
                queries = group.get("queries", [])
                if is_narrative_summary:
                    queries = [
                        {k: v for k, v in query.items() if k != "sql_query"}
                        for query in queries
                    ]
                calc = group.get("calculation_result", {})
                math_analysis = calc.get("mathematical_analysis", {})
                expressions = math_analysis.get("suggested_expression", [])
                results = math_analysis.get("calculations", {}).get(
                    "custom_expression", []
                )
                if not results:
                    results = math_analysis.get("custom_expression", [])

                section = f"\n#### Group: {group_label}\n"

            if not queries:
                section += f"Performs group level calculation: {expressions}, where 1, 2, 3 ... are Group Labels.\n"
            else:
                for idx, query in enumerate(queries, 1):
                    # Check if this query has empty data
                    is_empty = query.get("is_empty", False)
                    status = query.get("status", "unknown")

                    # Use df_to_markdown utility for DataFrame conversion
                    raw_response = query.get("response", {})

                    if is_empty or (
                        isinstance(raw_response, pd.DataFrame) and raw_response.empty
                    ):
                        formatted_response = "No data found for this query."
                        response_str = json.dumps(formatted_response, indent=4)
                    elif isinstance(raw_response, pd.DataFrame):
                        raw_response = df_to_markdown(raw_response)
                        formatted_response = self.format_response_with_scaling(
                            raw_response, glossary, scale
                        )
                        response_str = json.dumps(formatted_response, indent=4)
                    elif isinstance(raw_response, list):
                        formatted_response = self.format_response_with_scaling(
                            raw_response, glossary, scale
                        )
                        response_str = json.dumps(formatted_response, indent=4)
                    else:
                        raw_response = str(raw_response)
                        formatted_response = self.format_response_with_scaling(
                            raw_response, glossary, scale
                        )
                        response_str = json.dumps(formatted_response, indent=4)

                    query_label = query.get("sql_query_label", f"Query {idx}")
                    user_query = query.get("user_query", "N/A")
                    assumptions = json.dumps(query.get("assumptions", {}), indent=4)

                    section += (
                        f"**{query_label}: Sub Query**: {user_query}\n"
                        f"**Assumptions**: {assumptions}\n"
                        f"**Answer**: {response_str}\n"
                        f"**Status**: {status}\n\n"
                    )

            if expressions or results:
                section += "##### Calculations\n"
                if expressions:
                    section += "Suggested Expression(s):\n"
                    if isinstance(expressions, list):
                        section += "\n".join(f"  - {e}" for e in expressions) + "\n"
                    elif isinstance(expressions, str):
                        section += f"  - {expressions}\n"
                if results:
                    section += "Calculation Result(s):\n"
                    for r in results:
                        if isinstance(r, dict) and "key" in r and "result" in r:
                            section += f"  - {r['key']}: {format_large_number(r['result'], scale)}\n"

            output += section

        res = f"""{output} 
        - Review the query breakdown by group and sub-query to understand the full context.
        - Pay close attention to assumptions used in each sub-query (e.g., SCENARIO, REPORT_TYPE).
        - Use the provided calculations and suggested expressions to derive key insights.If a calculation section is provided with results, make sure to include **all** relevant fields and values in your response."""

        return res

    def format_response_with_scaling(self, response, glossary, scale):
        formatted_response_scaled = {}

        # Check if the response is a markdown string representing a DataFrame
        if isinstance(response, str) and response.strip().startswith("|"):
            try:
                # Convert markdown string to pandas DataFrame without using StringIO
                lines = response.strip().split("\n")
                if len(lines) >= 2:  # Ensure we have at least header and separator
                    # Extract headers and rows
                    headers = [
                        header.strip()
                        for header in lines[0].split("|")
                        if header.strip()
                    ]
                    data_lines = lines[2:]  # Skip header and separator
                    data = []

                    # Process each data line, ensuring we capture empty cells properly
                    for line in data_lines:
                        cells = line.split("|")[
                            1:-1
                        ]  # Skip the first and last empty parts from split
                        # Ensure we have enough cells for all headers
                        row_data = [cell.strip() for cell in cells]
                        if len(row_data) == len(headers):
                            data.append(row_data)

                    # Create DataFrame directly from parsed headers and rows
                    df = pd.DataFrame(data, columns=headers)

                    # Apply scaling using the apply_scaling function
                    df = apply_scaling(df, glossary)

                    # Convert back to markdown
                    return df_to_markdown(df)
            except Exception as e:
                # If parsing fails, return the original string
                self.logger.error(f"Error processing markdown table: {e}")
                return response

        elif isinstance(response, dict):
            for key, value in response.items():
                if key == "values" and isinstance(value, list):
                    formatted_response_scaled[key] = [
                        (
                            format_large_number(v, scale)
                            if isinstance(v, (int, float))
                            else v
                        )
                        for v in value
                    ]
                else:
                    formatted_key = key

                    if isinstance(value, list):
                        formatted_response_scaled[formatted_key] = [
                            (
                                format_large_number(v, scale)
                                if isinstance(v, (int, float))
                                else v
                            )
                            for v in value
                        ]
                    elif isinstance(value, (int, float)):
                        formatted_response_scaled[formatted_key] = format_large_number(
                            value, scale
                        )
                    else:
                        formatted_response_scaled[formatted_key] = value
        elif isinstance(response, list):
            if isinstance(response[0], dict):
                formatted_response_scaled = []
                for item in response:
                    formatted_item = {
                        k: (
                            format_large_number(v, scale)
                            if isinstance(v, (int, float))
                            else v
                        )
                        for k, v in item.items()
                    }
                    formatted_response_scaled.append(formatted_item)

            else:
                formatted_response_scaled = [
                    format_large_number(v, scale) if isinstance(v, (int, float)) else v
                    for v in response
                ]

        return formatted_response_scaled if formatted_response_scaled else response
