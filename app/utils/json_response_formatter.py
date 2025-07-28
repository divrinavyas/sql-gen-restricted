import re
import json
import logging

def format_json_response(json_content, logger=None):
    """
    Format JSON response to ensure proper markdown formatting for all fields,
    especially for tabular data which needs proper line breaks.
    
    Args:
        json_content (dict): The JSON content to format
        logger (logging.Logger, optional): Logger for debugging
        
    Returns:
        dict: The formatted JSON content
    """
    if logger is None:
        logger = logging.getLogger(__name__)
    
    formatted_json = {}
    
    # Process each field in the JSON response
    for key, value in json_content.items():
        if isinstance(value, dict):
            # Convert chart_data dict to JSON string
            try:
                formatted_json[key] = json.dumps(value)
                logger.debug(f"Converted chart_data dict to JSON string")
            except (TypeError, ValueError) as e:
                logger.warning(f"Failed to convert chart_data to JSON string: {e}")
                formatted_json[key] = None
        elif isinstance(value, str):
            # Format tabular data properly if it exists in the string
            if '|' in value and '-|-' in value:
                # Identify table content and ensure proper line breaks
                formatted_json[key] = _format_table_content(value, logger)
            # Check for bullet lists that should be tables
            elif any(line.strip().startswith('- ') and ': ' in line for line in value.split('\n')):
                # Convert bullet lists with key-value pairs to tables
                formatted_json[key] = _convert_bullet_to_table(value, logger)
            else:
                formatted_json[key] = value
        else:
            formatted_json[key] = value
    
    return formatted_json

def _format_table_content(content, logger):
    """
    Format table content to ensure proper line breaks between rows.
    
    Args:
        content (str): The content containing table data
        logger (logging.Logger): Logger for debugging
        
    Returns:
        str: Properly formatted table content
    """
    try:
        table_lines = []
        non_table_lines = []
        in_table = False
        header_found = False
        
        for line in content.split('\n'):
            line = line.strip()
            if not line:
                if in_table:  # If empty line after a table, we're out of the table
                    in_table = False
                non_table_lines.append('')
                continue
                
            if '|' in line:
                # This might be part of a table
                if not in_table:
                    in_table = True
                    table_lines = []  # Start a new table
                
                table_lines.append(line)
                
                # Check if this is a header separator line (e.g., | --- | --- |)
                if not header_found and re.match(r'\s*\|(\s*[-]+\s*\|)+\s*', line):
                    header_found = True
            else:
                if in_table:  # If we were in a table but no longer see |, we're out
                    # Format the collected table with proper line breaks
                    formatted_table = '\n'.join(table_lines)
                    non_table_lines.append(formatted_table)
                    in_table = False
                non_table_lines.append(line)
        
        # Handle any remaining table
        if in_table and table_lines:
            formatted_table = '\n'.join(table_lines)
            non_table_lines.append(formatted_table)
        
        # Rebuild the value with properly formatted tables
        return '\n'.join(non_table_lines)
    except Exception as e:
        logger.error(f"Error formatting table content: {e}")
        return content

def _convert_bullet_to_table(content, logger):
    """
    Convert bullet list with key-value pairs to a markdown table.
    
    Args:
        content (str): The content containing bullet lists
        logger (logging.Logger): Logger for debugging
        
    Returns:
        str: Content with bullet lists converted to tables where appropriate
    """
    try:
        bullet_sections = []
        current_section = []
        
        for line in content.split('\n'):
            if not line.strip():
                if current_section:
                    bullet_sections.append(current_section)
                    current_section = []
                continue
            
            if line.strip().startswith('- ') and ': ' in line:
                current_section.append(line)
            else:
                if current_section:
                    bullet_sections.append(current_section)
                    current_section = []
                bullet_sections.append([line])
        
        if current_section:
            bullet_sections.append(current_section)
        
        # Process each section of bullet points
        formatted_sections = []
        for section in bullet_sections:
            if len(section) > 0 and all(': ' in line for line in section if line.strip().startswith('- ')):
                # This is a bullet list with key-value pairs that should be a table
                table_rows = []
                for line in section:
                    if line.strip().startswith('- '):
                        parts = line.strip()[2:].split(': ', 1)
                        if len(parts) == 2:
                            key_part, value_part = parts
                            table_rows.append(f"| {key_part} | {value_part} |")
                
                if table_rows:
                    # Add header and separator
                    table = ["| Key | Value |", "| --- | --- |"] + table_rows
                    formatted_sections.append('\n'.join(table))
                else:
                    formatted_sections.append('\n'.join(section))
            else:
                formatted_sections.append('\n'.join(section))
        
        return '\n\n'.join(formatted_sections)
    except Exception as e:
        logger.error(f"Error converting bullets to table: {e}")
        return content

def sanitize_and_parse_json_response(llm_response, logger=None):
    """
    Clean, sanitize, and parse a JSON response from an LLM.
    
    Args:
        llm_response (str): The raw response from the LLM
        logger (logging.Logger, optional): Logger for debugging
        
    Returns:
        tuple: (parsed_json, success_status)
    """
    if logger is None:
        logger = logging.getLogger(__name__)
        
    try:
        # Clean the response to handle potential markdown code blocks
        if "```json" in llm_response or "```" in llm_response:
            cleaned_response = re.sub(r"```(?:json)?\s*|\s*```", "", llm_response)
            cleaned_response = cleaned_response.strip()
            logger.debug("Cleaned JSON response from markdown code blocks")
        else:
            cleaned_response = llm_response
        
        # Clean control characters that can cause JSON decoding errors
        cleaned_response = re.sub(r'[\x00-\x1F\x7F]', ' ', cleaned_response)
        logger.debug("Removed control characters from JSON response")
        
        # Parse the cleaned response as JSON
        parsed_json = json.loads(cleaned_response)
        
        # Ensure "answer" key is present
        if "answer" not in parsed_json:
            logger.warning("LLM response missing required 'answer' key, setting default")
            parsed_json["answer"] = llm_response
            
        return parsed_json, True
    
    except json.JSONDecodeError as e:
        logger.error(f"JSON parsing failed: {e}")
        return {
            "answer": llm_response,
            "calculations": None,
            "assumptions": None,
            "glossary": None,
            "additional_information": None,
            "chart_type": None,
            "chart_data": None,
            "framed_query": None
        }, False
