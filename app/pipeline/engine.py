from time import time
from app.services.backend_call_evaluator import BackendCallEvaluator, process_previous_messages
from app.services.backend_service import BackendService
from app.services.chat_history import ChatHistoryManager
from app.services.sql_execution import SQLExecutor
from app.services.summary_service import SummaryPromptBuilder

group_info = generate_group_info(groups_info, glossary, narrative_summary, logger)

class PipelineEngine:
    def __init__(self, settings,
                 user_query,
                 intent,
                 terms_and_types,
                 glossary,
                 state,
                 message,
                 user_id,
                 conversation_id,
                 schema_name,
                 message_id,
                 chat_title,
                 logger,
                 bearer_token,
                 ):

        self.settings = settings
        self.state = state
        self.user_query = user_query
        self.intent = intent
        self.terms_and_types = terms_and_types
        self.glossary = glossary
        self.message = message
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.schema_name = schema_name
        self.message_id = message_id
        self.chat_title = chat_title
        self.logger = logger
        self.bearer_token = bearer_token
        self.is_backend_call_needed = True
        self.rephrased_query = None
        self.messages = []
        self.block_time = {}

        # initialize services
        self.backend_service = BackendService(
            user_id=self.user_id,
            conversation_id=self.conversation_id,
            auth_token=self.bearer_token,
            logger=self.logger
        )
        self.sql_executor = SQLExecutor(
            user_id=self.user_id,
            conversation_id=self.conversation_id,
            auth_token=self.bearer_token,
            logger=self.logger
        )

        self.chat_history = ChatHistoryManager(
            userid=self.user_id,
            conversation_id=self.conversation_id,
            chat_title=self.chat_title,
            logger=self.logger,
        )

        self.summary_builder = SummaryPromptBuilder(
            user_query = self.user_query,
            user_id = self.user_id,
            intent=self.intent,
            logger = self.logger)

    def log_block_time(self, block_name, start_time):
        elapsed_time = time() - start_time
        self.block_time[block_name] = elapsed_time
        self.logger.info(f"{block_name} completed in {elapsed_time:.1f} seconds.")

    async def persist_user_message(self):
        start = time()
        # persist user message
        await self.chat_history.persist(
            role="user",
            message_id=self.message_id,
            content={
                "user_query": self.user_query,
                "rephrased_query": self.rephrased_query,
            },
            schema_name=self.schema_name,
        )
        self.logger.info(f"User message persisted: {self.user_query}. Time elapsed: {time() - start:.1f} seconds.")

    async def persist_assistant_response(self, ):
        start = time()
        # persist user message
        await self.chat_history.persist(
            role="assistant",
            message_id=self.message_id,
            content={
                "backend_response": backend_response.get("data"),
                "summary_response": summary_response.get("json_response", summary_response.get("response", "")),
                "groups_info": chat_history.serialize_group_info(groups_info),
                "narrative_summary": narrative_summary,
                "sql_outputs": chat_history.serialize_group_info(sql_outputs),
                "group_calculations_results": group_calculations_results,
            },
            schema_name=self.schema_name,
        )
        self.logger.info(f"User message persisted: {self.user_query}. Time elapsed: {time() - start:.1f} seconds.")

    async def evaluate_query(self):
        start = time()
        follow_up_needed = await BackendCallEvaluator.evaluate(
            query=self.user_query,
            logger=self.logger,
            auth_token=self.bearer_token,
            chat_history_instance=self.chat_history,
        )
        self.is_backend_call_needed = follow_up_needed.get("is_backend_call_needed", True)
        self.rephrased_query = follow_up_needed.get("rephrased_query", self.user_query)
        self.messages = follow_up_needed.get("messages", [])
        self.logger.info(f"Follow-up evaluator: {self.is_backend_call_needed}, Rephrased query: {self.rephrased_query}")
        self.log_block_time("Follow-up Evaluation", start)

    async def handle_follow_up_query(self):
        start = time()
        narrative_summary_group_prompt = []
        all_non_empty_group_calculation_results = []
        follow_up = True

        backend_response, groups_info, narrative_summary, sql_outputs, group_calculations_results = await process_previous_messages(
            messages=self.messages,
            rephrased_query=self.rephrased_query,
            auth_token=self.bearer_token,
            chat_history=self.chat_history,
            logger=self.logger,
        )
        if group_calculations_results:
            all_non_empty_group_calculation_results.append(
                f"Original_data:\n {group_calculations_results['original_data']}\n\nSuggested Mathematical Operation:{group_calculations_results['mathematical_analysis']['suggested_expression']}\n\nResult of Calculations:\n{group_calculations_results['mathematical_analysis']['custom_expression']}"
            )
        if isinstance(all_non_empty_group_calculation_results, list):
            all_non_empty_group_calculation_results = "\n\n".join(
                all_non_empty_group_calculation_results
            )
        narrative_summary_group_prompt = "\n\n---\n\n".join(
            narrative_summary_group_prompt
        )
        summary_response, summary_time = await self.summary_builder.generate_summary_response(
            groups_info=groups_info,
            narrative_summary=narrative_summary,
            follow_up=follow_up,
            framed_followup_query = self.rephrased_query,
            terms_and_types = self.terms_and_types,
            glossary = self.glossary,
            narrative_summary_group_prompt=narrative_summary_group_prompt,
            sql_outputs_section= all_non_empty_group_calculation_results)

        self.log_block_time("Follow-up Query response", start)
        return summary_response, summary_response

    async def run(self):
        # step 1: Evaluate if the backend call is needed
        await self.evaluate_query()

        # step 2: persist the chat history
        await self.persist_chat_history()

        # step 3: If backend call is needed, fetch the response from the backend service
        if self.is_backend_call_needed:
            start = time()
            # Call backend service
            response = await self.backend_service.fetch_backend_response(self.rephrased_query)
            self.logger.info(f"Backend service response: {response}. Time elapsed: {time() - start:.1f} seconds.")

        else:
            start = time()
            summary_response, summary_time = self.handle_follow_up_query()
            summary_response = await self.summary_builder.parse_summary_response(summary_response, follow_up=not self.is_backend_call_needed)
            self.logger.info(f"Follow-up query response: {summary_response}. Time elapsed: {time() - start:.1f} seconds.")


