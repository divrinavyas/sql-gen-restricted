import json
import traceback
from app.models.query import BackendResponse
from app.services.knowledge_graph_service import KnowledgeGraphService
from app.utils.prompt_periodic_update import PromptManager

class PromptBuilder:
    def __init__(self):
        pass

    @staticmethod
    async def summary_prompt(
        logger,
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

        try:
            prompt_template_manager = PromptManager(logger)
            prompts =   await prompt_template_manager.get_prompt(
                    schema=payload.schema_name,
                    prompt_types=["summary_additional_instructions_prompt","summary_json_format_instructions_prompt"]
            )

            for prompt in prompts:
                if prompt.get("prompt_type") == "summary_additional_instructions_prompt":
                    additional_instructions = prompt.get("prompt_template")
                elif prompt.get("prompt_type") == "summary_json_format_instructions_prompt":
                    json_format_instructions = prompt.get("prompt_template")

        except Exception as e:
            logger.error(f"Error in summary prompt generation, {str(e)}")
            traceback.print_exc()
            raise Exception(e)     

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
            try:
                prompt_template_manager = PromptManager(logger)
                prompt = await prompt_template_manager.get_prompt(
                    schema=payload.schema_name,
                    prompt_types=["summary_prompt"]
                )

                prompt_template = prompt[0].get("prompt_template")    

                prompt = prompt_template.format(
                    query=payload.query,
                    intent=intent,
                    terms_and_types=json.dumps(terms_and_types, indent=4) if terms_and_types else "",
                    glossary=json.dumps(glossary, indent=4) if glossary else "",
                    narrative_summary_group_prompt=narrative_summary_group_prompt,
                    response_prefix=response_prefix if response_prefix else "",
                    user_query=payload.query,
                    additional_instructions=additional_instructions,
                    json_format_instructions=json_format_instructions                   
                )

            except Exception as e:
                logger.error(f"Error in summary prompt generation, {str(e)}")
                traceback.print_exc()
                raise Exception(e)  

        if follow_up:
            try:
                prompt_template_manager = PromptManager(logger)
                prompts = await prompt_template_manager.get_prompt(
                    schema=payload.schema_name,
                    prompt_types=["summary_follow_up_prompt"]
                )
                prompt_template = prompts[0].get("prompt_template")

                follow_up_prompt = prompt_template.format(
                    groups_info=groups_info,
                    calculation_section=calculation_section
                )

            except Exception as e:
                logger.error(f"Error in summary follow up prompt generation, {str(e)}")
                traceback.print_exc()
                raise Exception(e)  

            prompt = prompt + "\n" +follow_up_prompt    

        return prompt
