"""
Critical Analysis Service for SQL Query and Output Evaluation.
This service provides comprehensive analysis of SQL queries and their execution outputs,
evaluating adherence to requirements and detecting errors or issues.
"""

import asyncio
import json
import time
import traceback
from typing import Any, Dict, List

from app.models.critical_analysis import AnalysisPromptData, CriticalAnalysisResult, SQLOutputAnalysis, SQLQueryAnalysis
from app.services.query_llama import PepXLlama


class CriticalAnalysisService:
    """
    Professional service class for performing critical analysis of SQL queries and outputs.

    This service evaluates:
    1. SQL query adherence to provided subquery, scenario, and report_type context
    2. SQL execution outputs for errors, failures, and empty results

    Uses LLM-powered analysis with prompts for accurate evaluation.
    """

    def __init__(self, auth_token: str, logger):
        """
        Initialize the Critical Analysis Service.

        Args:
            auth_token (str): Authentication token for LLM services
            logger: Logger instance for tracking operations
        """
        self.auth_token = auth_token
        self.logger = logger
        self.llm_client = None

    def _initialize_llm_client(self) -> PepXLlama:
        """
        Initialize LLM client with optimized settings for analysis tasks.

        Returns:
            PepXLlama: Configured LLM client instance
        """
        if not self.llm_client:
            self.llm_client = PepXLlama(
                bearer_token=self.auth_token,
                model="llama-3.3-70b-optimized",
                max_token=1500,
                temperature=0.1,  # Low temperature for consistent analysis
                top_n=1,
                logger=self.logger,
            )
        return self.llm_client

    def _create_sql_adherence_prompt(self, analysis_data: AnalysisPromptData, group_label: str) -> str:
        """
        Create a prompt for SQL query adherence analysis.

        Args:
            analysis_data (AnalysisPromptData): Data structure containing query context
            group_label (str): Label of the SQL query group for context

        Returns:
            str: Formatted prompt for LLM analysis
        """
        prompt = f"""
                You are an expert SQL analyst. Analyze whether a SQL query properly adheres to business requirements.

                CONTEXT:
                - SQL Identifier: Group_{group_label or "Unknown"}-Query_{analysis_data["sql_query_label"] or "Unknown"}
                - Subquery: {analysis_data["user_query"] or "Not provided"}
                - Business Scenario: {analysis_data["assumptions"]["SCENARIO"] or "Not specified"}
                - Report Type: {analysis_data["assumptions"]["REPORT_TYPE"] or "Not specified"}

                SQL TO ANALYZE:
                ```sql
                {analysis_data["sql_query"] or "No SQL provided"}
                ```

                EVALUATION CRITERIA:
                1. Does the SQL logically address the subquery intent?
                2. Are selected columns relevant to the business question?
                3. Does the query align with the specified scenario context?
                4. Are appropriate filters/conditions applied for the report type?
                5. Do not check for JOINS or SCHEMA related issues.
                6. Will the query produce actionable business insights?

                CRITICAL INSTRUCTION: Your response MUST be valid JSON only. No explanatory text before or after. In the output use SQL Identifier to reference the query analyzed.

                RESPONSE FORMAT:
                {{
                    "adherence_score": "PASS",
                    "analysis_details": "Brief explanation of assessment (2-3 sentences)",
                    "issues_found": ["List of specific issues if any"],
                    "recommendations": ["List of improvement suggestions if any"]
                }}

                SCORING:
                - PASS: Query fully meets requirements and follows best practices
                - PARTIAL: Query mostly correct but has minor issues or inefficiencies
                - FAIL: Query has significant problems or doesn't address requirements

                EXAMPLE VALID RESPONSE:
                {{
                    "adherence_score": "PASS",
                    "analysis_details": "Query effectively addresses the business requirements with appropriate filtering and joins.",
                    "issues_found": [],
                    "recommendations": ["Consider adding an index on the date column for better performance"]
                }}

                Important: Return ONLY the JSON object, no additional text, markdown formatting, or code blocks."""
        return prompt

    def _create_output_error_analysis_prompt(self, output_data: Dict[str, Any], group_label: str) -> str:
        """
        Create prompt for SQL output error analysis.

        Args:
            output_data (Dict[str, Any]): SQL execution output data
            group_label (str): Label of the SQL query group for context

        Returns:
            str: Formatted prompt for LLM analysis
        """
        status = output_data.get("status", "unknown")
        response = output_data.get("response")
        is_empty = output_data.get("is_empty", False)
        query_label = output_data.get("sql_query_label", "Unknown")
        user_query = output_data.get("user_query", "Not provided")

        prompt = f"""
            You are an expert database analyst. Analyze SQL execution results to identify errors and issues.

            EXECUTION CONTEXT:
            - Result Identifier: Group_{group_label}-Query_{query_label}
            - User Query: {user_query}
            - Status: {status}
            - Is Empty Result: {is_empty}
            - Response Content: {str(response)[:200] + "..." if response and len(str(response)) > 200 else str(response)}

            ANALYSIS TASKS:
            1. Evaluate execution status (success/failed/unknown)
            2. Identify error patterns and root causes
            3. Distinguish between "no data found" vs execution failure
            4. Assess business impact of any errors

            CRITICAL INSTRUCTION: Your response MUST be valid JSON only. No explanatory text before or after.

            RESPONSE FORMAT:
            {{
                "has_errors": true,
                "error_types": ["List of error categories"],
                "error_details": "Comprehensive explanation of issues identified",
                "impact_assessment": "How errors affect business results and reliability"
            }}

            ERROR CATEGORIES:
            - EXECUTION_FAILURE: Query failed to execute
            - SYNTAX_ERROR: SQL syntax problems
            - DATA_ACCESS_ERROR: Permission or connectivity issues
            - EMPTY_RESULT: No data returned (may or may not be an error)
            - TIMEOUT_ERROR: Query execution timeout
            - RESOURCE_ERROR: Insufficient resources or limits exceeded
            - DATA_QUALITY_ISSUE: Unexpected data patterns or values

            EXAMPLE VALID RESPONSE:
            {{
                "has_errors": false,
                "error_types": [],
                "error_details": "Query executed successfully and returned expected results.",
                "impact_assessment": "No negative impact on business operations or data quality."
            }}

            Important: Return ONLY the JSON object, no additional text, markdown formatting, or code blocks."""
        return prompt

    async def _analyze_sql_adherence_batch(self, output_data_list: List[Dict[str, Any]]) -> List[SQLQueryAnalysis]:
        """
        Analyze multiple SQL queries for adherence in parallel.

        Args:
            output_data_list (List[Dict[str, Any]]): List of SQL output data to analyze

        Returns:
            List[SQLQueryAnalysis]: List of analysis results
        """
        if not output_data_list:
            return []

        self.logger.info(f"Starting batch SQL adherence analysis for {len(output_data_list)} queries")

        # Create analysis tasks
        tasks = []
        for sql_group in output_data_list:
            group_label = sql_group["group_label"]
            for sql_data in sql_group["queries"]:
                task = self._analyze_single_sql_adherence(sql_data, group_label)
                tasks.append(task)

        # Execute all analyses in parallel - fail fast on errors
        results = await asyncio.gather(*tasks)

        self.logger.info(f"Completed batch SQL adherence analysis with {len(results)} results")
        return results

    async def _analyze_single_sql_adherence(self, sql_data: Any, group_label: str) -> SQLQueryAnalysis:
        """
        Analyze a single SQL query for adherence.

        Args:
            sql_data (Any): SQL query data to analyze
            group_label (str): Label of the SQL query group for context

        Returns:
            SQLQueryAnalysis: Analysis result
        """
        try:
            llm_client = self._initialize_llm_client()
            prompt = self._create_sql_adherence_prompt(sql_data, group_label)

            sql_identifier = f"Group_{group_label or 'Unknown'}-Query_{sql_data.get('sql_query_label', 'Unknown')}"
            self.logger.debug(f"Analyzing SQL adherence for subquery: {sql_identifier}...")

            # Get LLM analysis
            response = await llm_client.invoke(prompt)
            response_content = response.get("response", "")
            # Parse JSON response - fail fast on parsing errors
            try:
                # Method 1: Try direct JSON parsing first
                analysis_data = json.loads(response_content.strip())
            except json.JSONDecodeError:
                self.logger.error(f"No valid JSON found in response. Response content: {response_content[:500]}")
                raise ValueError("No valid JSON found in LLM response")

            # Create structured result
            return SQLQueryAnalysis(
                subquery=sql_data["user_query"],
                scenario=sql_data["assumptions"]["SCENARIO"],
                report_type=sql_data["assumptions"]["REPORT_TYPE"],
                sql=sql_data["sql_query"],
                adherence_score=analysis_data.get("adherence_score", "FAIL"),
                analysis_details=analysis_data.get("analysis_details", "Analysis completed"),
                issues_found=analysis_data.get("issues_found", []),
                recommendations=analysis_data.get("recommendations", []),
            )

        except Exception as e:
            self.logger.error(f"Error in SQL adherence analysis: {e}")
            return SQLQueryAnalysis(
                subquery=sql_data["user_query"],
                scenario=sql_data["assumptions"]["SCENARIO"],
                report_type=sql_data["assumptions"]["REPORT_TYPE"],
                sql=sql_data["sql_query"],
                adherence_score="FAIL",
                analysis_details=f"Technical analysis error: {str(e)}",
                issues_found=["Analysis system error"],
                recommendations=["Contact technical support"],
            )

    async def _analyze_output_errors_batch(self, output_data_list: List[Dict[str, Any]]) -> List[SQLOutputAnalysis]:
        """
        Analyze multiple SQL outputs for errors in parallel.

        Args:
            output_data_list (List[Dict[str, Any]]): List of SQL output data to analyze

        Returns:
            List[SQLOutputAnalysis]: List of analysis results
        """
        if not output_data_list:
            return []

        self.logger.info(f"Starting batch SQL output error analysis for {len(output_data_list)} outputs")

        # Create analysis tasks
        tasks = []
        for output_data in output_data_list:
            group_label = output_data["group_label"]
            for response_group in output_data["queries"]:
                task = self._analyze_single_output_errors(response_group, group_label)
                tasks.append(task)

        # Execute all analyses in parallel - fail fast on errors
        results = await asyncio.gather(*tasks)

        self.logger.info(f"Completed batch SQL output error analysis with {len(results)} results")
        return results

    async def _analyze_single_output_errors(self, output_data: Dict[str, Any], group_label: str) -> SQLOutputAnalysis:
        """
        Analyze a single SQL output for errors.

        Args:
            output_data (Dict[str, Any]): SQL output data to analyze
            group_label (str): Label of the SQL query group for context

        Returns:
            SQLOutputAnalysis: Analysis result
        """
        try:
            llm_client = self._initialize_llm_client()
            prompt = self._create_output_error_analysis_prompt(output_data, group_label)

            query_label = output_data.get("sql_query_label", "Unknown")
            self.logger.debug(f"Analyzing SQL output errors for query: {query_label}")

            # Get LLM analysis
            response = await llm_client.invoke(prompt)
            response_content = response.get("response", "")

            # Parse JSON response - fail fast on parsing errors
            try:
                analysis_data = json.loads(response_content.strip())
            except json.JSONDecodeError:
                self.logger.error(f"No valid JSON found in response. Response content: {response_content[:500]}")
                raise ValueError("No valid JSON found in LLM response")

            # Create structured result
            return SQLOutputAnalysis(
                query_label=output_data.get("sql_query_label", "Unknown"),
                user_query=output_data.get("user_query", "Unknown"),
                sql_query=output_data.get("sql_query", "Unknown"),
                has_errors=analysis_data.get("has_errors", False),
                error_types=analysis_data.get("error_types", []),
                error_details=analysis_data.get("error_details", "No detailed analysis available"),
                impact_assessment=analysis_data.get("impact_assessment", "Impact assessment not available"),
                status=output_data.get("status", "unknown"),
                is_empty=output_data.get("is_empty", False),
            )

        except Exception as e:
            self.logger.error(f"Error in SQL output error analysis: {e}")
            return SQLOutputAnalysis(
                query_label=output_data.get("sql_query_label", "Unknown"),
                user_query=output_data.get("user_query", "Unknown"),
                sql_query=output_data.get("sql_query", "Unknown"),
                has_errors=True,
                error_types=["ANALYSIS_SYSTEM_ERROR"],
                error_details=f"Critical error in analysis system: {str(e)}",
                impact_assessment="Cannot assess impact due to system error",
                status=output_data.get("status", "unknown"),
                is_empty=output_data.get("is_empty", False),
            )

    def _extract_sql_data_from_backend_response(self, backend_response) -> List[AnalysisPromptData]:
        """
        Extract SQL query data from backend response for analysis.

        Args:
            backend_response: Backend response object containing SQL query data

        Returns:
            List[AnalysisPromptData]: List of SQL data for analysis
        """
        sql_data_list = []

        try:
            sql_query_data = backend_response.data.sql_query
            if not sql_query_data or sql_query_data.get("code", 200) != 200:
                self.logger.warning("No valid SQL query data found in backend response")
                return sql_data_list

            sql_queries_groups = sql_query_data.get("response", {})
            scenario = backend_response.data.scenario

            for group_label, group_info in sql_queries_groups.items():
                sql_queries = group_info.get("sql_response", [])
                for query_obj in sql_queries:
                    if query_obj.get("type") == "sql":
                        sql_data = AnalysisPromptData(
                            subquery=query_obj.get("subquery", ""),
                            scenario=scenario,
                            report_type=group_info.get("REPORT_TYPE"),
                            sql=query_obj.get("sql", ""),
                            query_label=query_obj.get("label"),
                            user_query=query_obj.get("subquery"),
                        )
                        sql_data_list.append(sql_data)

            self.logger.info(f"Extracted {len(sql_data_list)} SQL queries for analysis")

        except Exception as e:
            self.logger.error(f"Error extracting SQL data from backend response: {e}")
            traceback.print_exc()

        return sql_data_list

    async def perform_critical_analysis(self, backend_response, sql_outputs: List[Dict[str, Any]]) -> CriticalAnalysisResult:
        """
        Perform comprehensive critical analysis of SQL queries and outputs.

        Args:
            backend_response: Backend response containing SQL query definitions
            sql_outputs (List[Dict[str, Any]]): List of SQL execution outputs

        Returns:
            CriticalAnalysisResult: Complete analysis results
        """
        start_time = time.time()
        self.logger.info("Starting comprehensive critical analysis")

        try:
            # Extract SQL query data for analysis
            sql_data_list = self._extract_sql_data_from_backend_response(backend_response)

            # Phase 1: Analyze SQL query adherence in parallel
            self.logger.info("Phase 1: Analyzing SQL query adherence")
            sql_query_analyses = await self._analyze_sql_adherence_batch(sql_outputs)

            # Phase 2: Analyze SQL output errors in parallel
            self.logger.info("Phase 2: Analyzing SQL output errors")
            sql_output_analyses = await self._analyze_output_errors_batch(sql_outputs)

            # Generate overall assessment
            overall_assessment = self._generate_overall_assessment(sql_query_analyses, sql_output_analyses)

            # Count issues
            critical_issues = sum(1 for analysis in sql_query_analyses if analysis.adherence_score == "FAIL")
            critical_issues += sum(1 for analysis in sql_output_analyses if analysis.has_errors)

            warnings = sum(1 for analysis in sql_query_analyses if analysis.adherence_score == "PARTIAL")

            # Generate high-level recommendations
            recommendations = self._generate_recommendations(sql_query_analyses, sql_output_analyses)

            # Create final result
            result = CriticalAnalysisResult(
                sql_query_analysis=sql_query_analyses,
                sql_output_analysis=sql_output_analyses,
                overall_assessment=overall_assessment,
                critical_issues_count=critical_issues,
                warnings_count=warnings,
                recommendations=recommendations,
                analysis_metadata={
                    "analysis_duration_seconds": round(time.time() - start_time, 2),
                    "queries_analyzed": len(sql_query_analyses),
                    "outputs_analyzed": len(sql_output_analyses),
                    "timestamp": time.time(),
                    "llm_model_used": "llama-3.3-70b-optimized",
                },
            )

            self.logger.info(f"Critical analysis completed in {result.analysis_metadata['analysis_duration_seconds']}s")
            self.logger.info(f"Results: {critical_issues} critical issues, {warnings} warnings")

            return result

        except Exception as e:
            self.logger.error(f"Critical error in analysis process: {e}")
            traceback.print_exc()
            # Re-raise the exception to fail fast during development
            raise

    def _generate_overall_assessment(self, sql_analyses: List[SQLQueryAnalysis], output_analyses: List[SQLOutputAnalysis]) -> str:
        """
        Generate an overall assessment based on all analyses.

        Args:
            sql_analyses (List[SQLQueryAnalysis]): SQL query analysis results
            output_analyses (List[SQLOutputAnalysis]): SQL output analysis results

        Returns:
            str: Overall assessment summary
        """
        total_queries = len(sql_analyses)
        total_outputs = len(output_analyses)

        if total_queries == 0 and total_outputs == 0:
            return "No data available for analysis"

        # Count SQL adherence results
        sql_pass = sum(1 for a in sql_analyses if a.adherence_score == "PASS")
        sql_partial = sum(1 for a in sql_analyses if a.adherence_score == "PARTIAL")
        sql_fail = sum(1 for a in sql_analyses if a.adherence_score == "FAIL")

        # Count output errors
        output_errors = sum(1 for a in output_analyses if a.has_errors)
        output_success = total_outputs - output_errors

        # Generate assessment
        assessment_parts = []

        if total_queries > 0:
            sql_quality = self._get_sql_quality_rating(sql_fail, sql_partial)
            assessment_parts.append(f"SQL Quality: {sql_quality} ({sql_pass} pass, {sql_partial} partial, {sql_fail} fail out of {total_queries})")

        if total_outputs > 0:
            execution_quality = self._get_execution_quality_rating(output_errors)
            assessment_parts.append(f"Execution Quality: {execution_quality} ({output_success} successful, {output_errors} errors out of {total_outputs})")

        # Overall recommendation
        overall = self._get_overall_recommendation(sql_fail, output_errors)

        return f"{overall}. {' | '.join(assessment_parts)}"

    def _get_sql_quality_rating(self, sql_fail: int, sql_partial: int) -> str:
        """Get SQL quality rating based on failure and partial counts."""
        if sql_fail == 0 and sql_partial <= 1:
            return "EXCELLENT"
        elif sql_fail <= 1:
            return "GOOD"
        else:
            return "POOR"

    def _get_execution_quality_rating(self, output_errors: int) -> str:
        """Get execution quality rating based on error count."""
        if output_errors == 0:
            return "EXCELLENT"
        elif output_errors <= 1:
            return "GOOD"
        else:
            return "POOR"

    def _get_overall_recommendation(self, sql_fail: int, output_errors: int) -> str:
        """Get overall system recommendation based on failures and errors."""
        if sql_fail == 0 and output_errors == 0:
            return "System is performing well with high-quality queries and reliable execution"
        elif sql_fail <= 1 and output_errors <= 1:
            return "System is performing adequately with minor issues that should be addressed"
        else:
            return "System has significant issues requiring immediate attention"

    def _generate_recommendations(self, sql_analyses: List[SQLQueryAnalysis], output_analyses: List[SQLOutputAnalysis]) -> List[str]:
        """
        Generate high-level recommendations based on analysis results.

        Args:
            sql_analyses (List[SQLQueryAnalysis]): SQL query analysis results
            output_analyses (List[SQLOutputAnalysis]): SQL output analysis results

        Returns:
            List[str]: List of actionable recommendations
        """
        recommendations = []

        # SQL-related recommendations
        sql_failures = [a for a in sql_analyses if a.adherence_score == "FAIL"]
        if sql_failures:
            recommendations.append(f"Review and fix {len(sql_failures)} SQL queries with adherence failures")

        sql_partials = [a for a in sql_analyses if a.adherence_score == "PARTIAL"]
        if sql_partials:
            recommendations.append(f"Optimize {len(sql_partials)} SQL queries with partial adherence")

        # Output-related recommendations
        error_outputs = [a for a in output_analyses if a.has_errors]
        if error_outputs:
            error_types = set()
            for analysis in error_outputs:
                error_types.update(analysis.error_types)
            recommendations.append(f"Address {len(error_outputs)} execution errors (types: {', '.join(list(error_types)[:3])})")

        # General recommendations
        if len(sql_analyses) > 0 and len(output_analyses) > 0:
            success_rate = (len([a for a in sql_analyses if a.adherence_score == "PASS"]) + len([a for a in output_analyses if not a.has_errors])) / (
                len(sql_analyses) + len(output_analyses)
            )

            if success_rate < 0.8:
                recommendations.append("Consider implementing additional validation and testing processes")

        if not recommendations:
            recommendations.append("System is performing well - maintain current quality standards")

        return recommendations

    def _has_critical_issues(self, analysis_result: CriticalAnalysisResult) -> bool:
        """
        Determine if there are critical issues in the analysis that warrant including critical_analysis in summary_response.

        Args:
            analysis_result (CriticalAnalysisResult): Structured analysis result

        Returns:
            bool: True if there are critical issues, False otherwise
        """
        # Check for SQL generation issues
        sql_gen_issues = any(analysis.adherence_score in ["FAIL", "PARTIAL", "ERROR", "UNKNOWN"] for analysis in analysis_result.sql_query_analysis)

        # Check for SQL execution errors
        sql_exec_issues = any(analysis.has_errors for analysis in analysis_result.sql_output_analysis)

        # Check for critical issues count
        has_critical_issues = analysis_result.critical_issues_count > 0 or analysis_result.warnings_count > 0

        return sql_gen_issues or sql_exec_issues or has_critical_issues

    def _format_analysis_as_text(self, analysis_result: CriticalAnalysisResult) -> str:
        """
        Format the critical analysis result as a comprehensive text summary.

        Args:
            analysis_result (CriticalAnalysisResult): Structured analysis result

        Returns:
            str: Formatted text summary of the analysis
        """
        lines = []

        # Header
        lines.append("=== CRITICAL ANALYSIS SUMMARY ===")
        lines.append("")

        # Overall Assessment
        lines.append(f"Overall Assessment: {analysis_result.overall_assessment}")
        lines.append("")

        # Key Metrics
        lines.append("Key Metrics:")
        lines.append(f"• Critical Issues: {analysis_result.critical_issues_count}")
        lines.append(f"• Warnings: {analysis_result.warnings_count}")
        lines.append(f"• Queries Analyzed: {analysis_result.analysis_metadata.get('queries_analyzed', 0)}")
        lines.append(f"• Outputs Analyzed: {analysis_result.analysis_metadata.get('outputs_analyzed', 0)}")
        lines.append("")

        # SQL Query Analysis Summary
        if analysis_result.sql_query_analysis:
            lines.append("SQL Query Analysis:")
            for i, sql_analysis in enumerate(analysis_result.sql_query_analysis, 1):
                lines.append(f"  {i}. {sql_analysis.subquery}")
                lines.append(f"     Status: {sql_analysis.adherence_score}")
                lines.append(f"     Details: {sql_analysis.analysis_details}")
                if sql_analysis.issues_found:
                    lines.append(f"     Issues: {', '.join(sql_analysis.issues_found)}")
                lines.append("")

        # SQL Output Analysis Summary
        if analysis_result.sql_output_analysis:
            error_outputs = [a for a in analysis_result.sql_output_analysis if a.has_errors]
            if error_outputs:
                lines.append("Execution Errors:")
                for i, output_analysis in enumerate(error_outputs, 1):
                    lines.append(f"  {i}. {output_analysis.query_label}")
                    lines.append(f"     Error Types: {', '.join(output_analysis.error_types)}")
                    lines.append(f"     Details: {output_analysis.error_details}")
                    lines.append("")

        # Recommendations
        if analysis_result.recommendations:
            lines.append("Recommendations:")
            for i, recommendation in enumerate(analysis_result.recommendations, 1):
                lines.append(f"  {i}. {recommendation}")
            lines.append("")

        return "\n".join(lines)

    def _map_critical_analysis_to_sql_outputs(
        self, sql_outputs: List[Dict[str, Any]], sql_query_analyses: List[SQLQueryAnalysis], sql_output_analyses: List[SQLOutputAnalysis] = None
    ) -> List[Dict[str, Any]]:
        """
        Map critical analysis results to corresponding SQL queries in sql_outputs.

        Args:
            sql_outputs (List[Dict[str, Any]]): SQL outputs with group and query structure
            sql_query_analyses (List[SQLQueryAnalysis]): Critical analysis results for SQL generation
            sql_output_analyses (List[SQLOutputAnalysis], optional): Critical analysis results for SQL execution

        Returns:
            List[Dict[str, Any]]: Updated sql_outputs with critical_analysis field containing both analyses
        """
        if sql_output_analyses is None:
            sql_output_analyses = []

        try:
            # Create mapping indexes for quick lookup
            # SQL Generation Analysis mapping
            generation_analysis_map = {}
            for analysis in sql_query_analyses:
                # Create a composite key using subquery and SQL query for unique identification
                key = f"{analysis.subquery.strip()[:100]}|{analysis.sql.strip()[:100]}"  # Truncate for safety
                generation_analysis_map[key] = {
                    "adherence_score": analysis.adherence_score,
                    "analysis_details": analysis.analysis_details,
                    "issues_found": analysis.issues_found,
                    "recommendations": analysis.recommendations,
                    "scenario": analysis.scenario,
                    "report_type": analysis.report_type,
                }

            # SQL Execution Analysis mapping
            execution_analysis_map = {}
            for analysis in sql_output_analyses:
                # Use query_label as the key for execution analysis
                execution_analysis_map[analysis.query_label] = {
                    "has_errors": analysis.has_errors,
                    "error_types": analysis.error_types,
                    "error_details": analysis.error_details,
                    "impact_assessment": analysis.impact_assessment,
                    "status": analysis.status,
                    "is_empty": analysis.is_empty,
                }

            # Update sql_outputs with critical analysis
            updated_sql_outputs = []
            for group in sql_outputs:
                updated_group = group.copy()
                updated_queries = []

                for query in group.get("queries", []):
                    updated_query = query.copy()

                    # Get SQL Generation Analysis
                    user_query = query.get("user_query", "").strip()
                    sql_query = query.get("sql_query", "").strip()
                    generation_key = f"{user_query[:100]}|{sql_query[:100]}"

                    sql_generation_analysis = generation_analysis_map.get(
                        generation_key,
                        {
                            "adherence_score": "UNKNOWN",
                            "analysis_details": "SQL Generation analysis not available for this query",
                            "issues_found": [],
                            "recommendations": [],
                            "scenario": None,
                            "report_type": None,
                        },
                    )

                    # Get SQL Execution Analysis
                    query_label = query.get("sql_query_label", "")
                    sql_execution_analysis = execution_analysis_map.get(
                        query_label,
                        {
                            "has_errors": False,
                            "error_types": [],
                            "error_details": "SQL Execution analysis not available for this query",
                            "impact_assessment": "Impact assessment not available",
                            "status": "unknown",
                            "is_empty": False,
                        },
                    )

                    # Create the combined critical analysis structure
                    updated_query["critical_analysis"] = {"sql_generation_analysis": sql_generation_analysis, "sql_execution_analysis": sql_execution_analysis}

                    if generation_key in generation_analysis_map:
                        self.logger.debug(f"Mapped SQL generation analysis for query: {query.get('sql_query_label', 'Unknown')}")

                    if query_label in execution_analysis_map:
                        self.logger.debug(f"Mapped SQL execution analysis for query: {query.get('sql_query_label', 'Unknown')}")

                    updated_queries.append(updated_query)

                updated_group["queries"] = updated_queries
                updated_sql_outputs.append(updated_group)

            self.logger.info(
                f"Successfully mapped critical analysis: {len(sql_query_analyses)} generation analyses and "
                f"{len(sql_output_analyses)} execution analyses across {len(updated_sql_outputs)} groups"
            )
            return updated_sql_outputs

        except Exception as e:
            self.logger.error(f"Error mapping critical analysis to sql_outputs: {e}")
            # Return original sql_outputs with empty critical analysis fields
            return self._add_empty_critical_analysis_to_sql_outputs(sql_outputs)

    def _add_empty_critical_analysis_to_sql_outputs(self, sql_outputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Add empty critical analysis structure to all queries in sql_outputs.

        Args:
            sql_outputs (List[Dict[str, Any]]): Original SQL outputs

        Returns:
            List[Dict[str, Any]]: SQL outputs with empty critical analysis fields
        """
        updated_sql_outputs = []
        for group in sql_outputs:
            updated_group = group.copy()
            updated_queries = []

            for query in group.get("queries", []):
                updated_query = query.copy()
                updated_query["critical_analysis"] = {
                    "sql_generation_analysis": {
                        "adherence_score": "ERROR",
                        "analysis_details": "SQL Generation analysis failed to process",
                        "issues_found": ["Analysis system error"],
                        "recommendations": ["Contact technical support"],
                        "scenario": None,
                        "report_type": None,
                    },
                    "sql_execution_analysis": {
                        "has_errors": True,
                        "error_types": ["ANALYSIS_SYSTEM_ERROR"],
                        "error_details": "SQL Execution analysis failed to process",
                        "impact_assessment": "Cannot assess impact due to system error",
                        "status": "error",
                        "is_empty": False,
                    },
                }
                updated_queries.append(updated_query)

            updated_group["queries"] = updated_queries
            updated_sql_outputs.append(updated_group)

        return updated_sql_outputs

    async def analyze_and_map_to_sql_outputs(self, backend_response, sql_outputs: List[Dict[str, Any]], user_query: str = None) -> tuple[List[Dict[str, Any]], str, bool]:
        """
        Perform critical analysis and map results to SQL outputs, returning both updated outputs and analysis summary.

        This method provides the complete critical analysis workflow including mapping analysis results
        to individual SQL queries in the sql_outputs structure.

        Args:
            backend_response: Backend response containing SQL query definitions
            sql_outputs (List[Dict[str, Any]]): List of SQL execution outputs
            user_query (str, optional): Original user query for additional context

        Returns:
            tuple[List[Dict[str, Any]], str, bool]: Updated sql_outputs with critical_analysis fields, analysis summary text, and boolean indicating if there are issues
        """
        self.logger.info(f"Starting critical analysis and mapping for user query: {user_query[:50] if user_query else 'N/A'}...")

        try:
            # Get the structured analysis result
            analysis_result = await self.perform_critical_analysis(backend_response, sql_outputs)

            # Map critical analysis to sql_outputs (both generation and execution analysis)
            updated_sql_outputs = self._map_critical_analysis_to_sql_outputs(sql_outputs, analysis_result.sql_query_analysis, analysis_result.sql_output_analysis)

            # Convert to formatted text summary
            analysis_summary = self._format_analysis_as_text(analysis_result)

            # Check if there are critical issues that warrant including critical_analysis in summary_response
            has_issues = self._has_critical_issues(analysis_result)

            self.logger.info("Successfully completed critical analysis and mapping")
            return updated_sql_outputs, analysis_summary, has_issues

        except Exception as e:
            self.logger.error(f"Critical analysis and mapping failed: {e}")
            # Return original sql_outputs with error analysis and error summary
            error_sql_outputs = self._add_empty_critical_analysis_to_sql_outputs(sql_outputs)
            error_summary = f"Critical Analysis Error: {str(e)}"
            return error_sql_outputs, error_summary, True  # Return True for has_issues since there was an error
