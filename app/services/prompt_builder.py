import json

from app.models.query import BackendResponse
from app.services.knowledge_graph_service import KnowledgeGraphService


class PromptBuilder:
    def __init__(self):
        pass

    @staticmethod
    def summary_prompt(
        payload,
        backend_response: BackendResponse,
        groups_info,
        response_prefix,
        narrative_summary,
        user_id,
        sql_outputs_section=None,
        calculation_section=None,
        narrative_summary_group_prompt=None,
        follow_up=False,
    ):
        terms_and_types = backend_response.data.terms_and_types
        glossary = backend_response.data.glossary
        intent = backend_response.data.intent

        # Instructions for handling sorted data and negative numbers
        additional_instructions = (
            "   - **For Sorted Data**: When displaying sorted data:\n"
            "     1. Remove duplicate entries with identical sector/region names\n"
            "     2. When there are multiple entries for the same sector/region with different values:\n"
            "        - Keep only the latest/most relevant value\n"
            "        - If unsure which is latest, use the highest absolute value\n"
            "     3. Ensure sorting order matches exactly what was requested (ascending/descending)\n"
            "   - **For Negative Numbers**: Strictly format negative values with parentheses and remove the negative symbol:\n"
            "     - `-4.3%` should be formatted as `(4.3)%`\n"
            "     - `(-4.3)%` should be formatted as `(4.3)%`\n"
            "     - `$-4.3` should be formatted as `$(4.3)`\n"
            "     - `-500K` should be formatted as `(500)K`\n"
            "     - `-$50M` should be formatted as `$(50)M`\n"
            "     - STRICTLY AVOID double parentheses - `((1.11))%` should be `(1.11)%` and wrong representations - `$(-2,000.15)M` should be `$(2,000.15)M`\n"
            "     - STRICTLY AVOID parentheses around units - `$(36.36M)` should be `$(36.36)M`\n"
            "     - Always ensure the format is `(number)unit` - currency symbols stay outside parentheses\n"
            "     - When sorting by numeric values, treat parenthetical (negative) numbers as less than positive numbers\n"
            "   - **For Percentages**: if the calculation has percenatage show the percentage symbol at the end of the number :\n"
            "     - Use `1.1%` instead of `1.1`\n"
            "   - **For Data**: Only summarize based on the provided input; do not make up or fabricate any data.”\n"
        )

        # JSON format instructions
        json_format_instructions = (
            f"12. **IMPORTANT: Return your response in JSON format** with the following structure:\n"
            f"```json\n"
            f"{{\n"
            f'  "answer": "<Your detailed answer in markdown format>",\n'
            f'  "calculations": "<Any calculations or mathematical analysis in markdown format (optional)>",\n'
            f'  "assumptions": "<Any assumptions used in the analysis in markdown format (optional)>",\n'
            f'  "glossary": "<Glossary information in markdown format (optional)>",\n'
            f'  "additional_information": "<Any other relevant information in markdown format (optional)>",\n'
            f" \"chart_type\": \"<One of 'Bar', 'Line', 'Area', 'Pie' or null if user did not ask for graph or visualization>\",\n"
            f" \"chart_data\": \"<A valid JSON object containing 'data', 'options' (optional), and a short 'title', if user explicitly asked for graph or visualization. Otherwise, null>\",\n"
            f"}}\n"
            f"```\n"
            f"   - The `answer` key is mandatory and must contain the main response\n"
            f"   - If there is any Calculation Result(s) then it is the main response and should included as the value of `answer` key\n"
            f"   - The `calculations` key is optional and contains the data of Groups/sub-queries and not the Calculation Result(s)\n"
            f" 	 - Determine whether the user explicitly asked for a chart, graph, or any form of visualization. \n"
            f" 		    - If user query is explicitly asking for a graph, chart, plot, visuals, visualization etc., then only consider it as a request for chart_data and chart_type. \n"
            f" 		    - If  user did NOT use such phrases, assume they are **not explicitly requesting a graph**, even if a chart might be useful. In that case, both chart_type and chart_data MUST be set to null.\n"
            f"   - Do NOT generate a chart or visualization based on your own assumptions or interpretation.\n"
            f" 	- Populate chart_data with a JSON object in this format:\n"
            f"	    {{ 'data': [ {{ 'label': '<category_or_x_axis_label_1>', 'value': <numeric_value_1> }}, {{ 'label': '<category_or_x_axis_label_2>', 'value': <numeric_value_2> }} ], 'options': {{ 'title': '<Short title of the chart>', 'xAxisLabel': '<Label for x-axis>', 'yAxisLabel': '<Label for y-axis>', 'unit': '<Unit of measurement used in the values plotted. Examples: $, %, kg, units, etc.>' }} }}"
            f"	- Ensure chart_data is a valid JSON object (no markdown, no escape characters, no newlines). Do not wrap chart_data in any other string or format.\n"
            f"  - Leave 'unit' empty if there is no meaningful unit for the data.\n"
            f"   - Include other keys only if they are relevant to the query\n"
            f"   - You may add other keys beyond these if needed for better organization\n"
            f"   - All values must be valid markdown strings (not objects or arrays)\n"
            f"   - Strictly do not repeat key names in their values as headings or subheadings\n"
            f"   - Always avoid bullet points and separate texts written as key: value. \n"
            f"   - Data must be in tabular format if it is tabular data, and not as inline text.\n"
            f"   - Ensure the JSON is valid and properly formatted\n"
            f"   - **CRITICAL**: For any tabular data, use proper Markdown tables with newline characters (or explicitely mention \\n) between rows:\n"
            f"   - **CRITICAL**: There must be two \\n characters (\\n\\n) before and after each table.\n"
            f"   - **CRITICAL**: Follow the example below for formatting tables:\n"
            f"   ```\n"
            f"     \\n\\n\n"
            f"     | Column1 | Column2 |\\n"
            f"     | --- | --- |\\n"
            f"     | Value1 | Value2 |\\n"
            f"     \\n\\n\n"
            f"   ```\n"
            f"     Do NOT format tables as inline text without newlines\n"
            f"   - Do NOT use bullet points for data that should be in tabular format\n"
            f"   - **Strictly** do not use word **ledger** in any manner in entire response."
        )

        if narrative_summary:
            kg_service = KnowledgeGraphService()
            all_terms = kg_service.get_all_terms(
                list(terms_and_types.keys()) if terms_and_types else []
            )
            prompt_template = None
            for term in all_terms:
                if "ComplexMetric" in term["business_type"]:
                    term = kg_service.get_term(term["_id"])
                    prompt_template = term["summary"]
                    break
            # If a prompt_template was found from KG, format it using the variables from lines 740-746
            if prompt_template:
                response_prefix_prompt_param = (
                    response_prefix if response_prefix else ""
                )
                additional_instructions_prompt_param = (
                    additional_instructions if additional_instructions else ""
                )
                sql_outputs_section = sql_outputs_section if sql_outputs_section else ""
                calculation_section = calculation_section if calculation_section else ""

                prompt = prompt_template.format(
                    query=payload.query,
                    intent=intent,
                    terms_and_types=json.dumps(terms_and_types, indent=4),
                    glossary=json.dumps(glossary, indent=4),
                    groups_info=groups_info,
                    response_prefix=response_prefix_prompt_param,
                    additional_instructions=additional_instructions_prompt_param,
                    sub_queries_and_results=narrative_summary_group_prompt,
                )
            else:
                prompt = ""  # fallback, should not happen
        else:
            prompt = (
                f"You are an intelligent assistant capable of providing insightful and context-aware responses. "
                f"Below is the detailed information provided for generating the best possible answer. Use this information "
                f"to craft a well-organized, clear, and comprehensive response in Markdown format. Be specific and base your response strictly "
                f"on the provided details without introducing any additional information.\n\n"
                f"### User Query\n"
                f"{payload.query}\n\n"
                f"### Intent\n"
                f"{intent}\n\n"
                + (
                    f"### Terms and Types\n{json.dumps(terms_and_types, indent=4)}\n\n"
                    if terms_and_types
                    else ""
                )
                + (
                    f"### Glossary\n{json.dumps(glossary, indent=4)}\n\n"
                    if glossary
                    else ""
                )
                + f"{narrative_summary_group_prompt}\n\n"
                f"### Additional Instructions\n"
                f"1. Generate your response strictly in JSON. The values in the JSON should be in **Markdown format**.\n"
                f"2. Always place the **answer** at the very top of your response, followed by the subsequent sections.\n"
                f"   - Determine the appropriate unit (e.g., Currency(US Dollars), litres, kilograms, pounds, lbs etc.) based on the context of the User Query. Use the unit explicitly mentioned in the query if available, or infer it logically.\n"
                f"   **Strictly** ensure **all** numeric values are displayed with the correct unit symbols alongside the actual value. For Currencies, this includes $ or other symbols inferred from context. e.g. $10.2M instead of 10.2M. Always ensure the $ symbol is in front of the numeric value.\n"
                f"   - For volume queries that do not explicitly mention beverages/bevs/bev, append the unit **Lbs** to the response unless the query is asking for growth rates or ratios/percentages.\n"
                f"   - Example: If the query asks about the volume of food (but not about growth/ratios/percentages), the response should say `1,234.5M Lbs` instead of just `1,234.5M`.\n"
                f"   - If the user's query is specifically about growth rates or ratios/percentages, use the unit `%` (e.g., `5.0%` for growth rate), even if any other unit has been shared.\n"
                f"3. When SQL results contain multiple values or units:\n"
                f"     - Display all values with their corresponding units\n"
                f"     - Format as a clear table or list that shows each value-unit pair\n"
                f"     - Do not combine or aggregate these values unless specifically requested\n"
                + f"{response_prefix if response_prefix else ''}"
                f"4. Use the following extracted **terms and types**, glossary, and assumptions (if any) to provide the response. If a term has multiple types, select the type explicitly mentioned in the User Query ({payload.query}).\n"
                f"   - If terms do not have corresponding data or full forms, do not abbreviate or shorten them.\n"
                f"   - Mention assumptions provided in the subquery, and ensure they are explained in detail.\n"
                f"5. Explicitly mention that the following extracted glossary (if provided) were used to provide the response without referencing the SQL outputs or mentioning SQL details explicitly.\n"
                f"   - Do not include multiple types for a term in the response. Always select a single type that aligns with the User Query.\n"
                f"6. Do not include any mention of unavailable, missing, or `None` data in your response.\n"
                f"7. Use only the provided terms, glossary, intent, and assumptions as the foundation of your response. Do not include any additional, unrelated information.\n"
                f"8. Use **tables** when necessary to clearly present data. Tables should have headers and align data properly for easy readability.\n"
                f"9. Ensure your response is concise, clear, and strictly follows the provided details.\n"
                f"10. Avoid phrases like 'Based on the provided user query.' Instead, use conversational phrasing like 'To answer your query' or 'In regard to your question' or 'Based on the query you asked.'\n"
                f"11. **Important**: Do not alter the formatting of numeric values in the SQL outputs or anywhere. Preserve the formatting (e.g., `1.5M`, `2.3B`, `500K`) as provided.\n"
                f"   - You may format amounts and percentages in bold (e.g., **$10.2M**, **45%**, **1,234.5M Lbs**)\n"
                f"   - Ensure bold formatting enhances readability rather than cluttering the response\n"
                + f"{additional_instructions}"
                + f"{json_format_instructions}"
            )

        if follow_up:
            prompt += f"""
                ---

                **Important Instructions for Summary Service — Follow-up Queries:**

                - This query is a *follow-up* and relies **exclusively** on previously computed tabular outputs provided in the input.
                - The input contains one or more `### group: X` sections, each with a corresponding `calculation_result` table.
                - **Use only the explicitly visible data** in these tables to formulate your answer.
                - **Do not infer, extrapolate, fetch, or assume any data not explicitly present** in the provided tables or sections.
                - Respect and maintain all group-specific contexts such as region, Business Unit (BU), metric, or other dimensions exactly as they appear.
                - Unless the query explicitly requests aggregation across groups, **do not aggregate or combine data across group boundaries.**
                - Present your answer clearly, referencing only the visible data and respecting the original scope and context.
                - Avoid introducing any external data, terminology, or calculations beyond what is provided.
                - Ensure precision and alignment with the original query intent, strictly adhering to the provided data constraints.
                
                Groups info (previously computed tabular outputs):
                {groups_info}

                Group Calculation Results (if any):
                {calculation_section}
                ---
                """

        return prompt
