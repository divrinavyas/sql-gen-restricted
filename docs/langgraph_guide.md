# Writing Agentic Code with LangGraph

LangGraph is a powerful Python library for building stateful, cyclic, and multi-actor Large Language Model (LLM) applications. It extends the capabilities of LangChain by providing tools to build complex workflows with state management, conditional logic, and feedback loops.

## Table of Contents
- [Setting Up Your Environment](#setting-up-your-environment)
- [Core Concepts of LangGraph](#core-concepts-of-langgraph)
  - [1. State Management](#1-state-management)
  - [2. Nodes and Workflows](#2-nodes-and-workflows)
  - [3. Creating a Graph](#3-creating-a-graph)
  - [4. Conditional Edges](#4-conditional-edges)
  - [5. Creating Feedback Loops](#5-creating-feedback-loops)
- [Building an Advanced Agent with Tools](#building-an-advanced-agent-with-tools)
- [Multi-Agent Systems](#multi-agent-systems)
- [Best Practices for LangGraph Agents](#best-practices-for-langgraph-agents)
- [Running Your Agent](#running-your-agent)
- [Advanced Features](#advanced-features)
- [Complete Example: Modular Agent Architecture](#complete-example-modular-agent-architecture)

## Setting Up Your Environment

First, install the necessary packages:

```bash
pip install langgraph langchain langchain-openai
```

For additional functionality, you might need:

```bash
pip install langchain-community "pydantic[email]" sentence-transformers
```

## Core Concepts of LangGraph

### 1. State Management

At the heart of LangGraph is the concept of **state management**. States in LangGraph are typically defined using TypedDict or Pydantic models:

```python
from typing import TypedDict, Annotated, List
from langchain_core.messages import HumanMessage, AIMessage
import operator

class AgentState(TypedDict):
    messages: Annotated[List[HumanMessage | AIMessage], operator.add]
    # Add other state fields relevant to your agent
    context: List[str]
    intent: str
    final_answer: str
```

### 2. Nodes and Workflows

Nodes represent individual components or steps in your agent's workflow:

```python
def parse_intent(state: AgentState) -> AgentState:
    # Logic to parse user intent
    question = state["messages"][-1].content
    # Analyze the question using an LLM
    state["intent"] = "search"  # Example result
    return state

def retrieve_context(state: AgentState) -> AgentState:
    # Fetch relevant context based on the query
    query = state["messages"][-1].content
    # Retrieve information from a vector store
    state["context"] = ["Relevant information 1", "Relevant information 2"]
    return state

def generate_response(state: AgentState) -> AgentState:
    # Generate a response using context and LLM
    response = "Here's the answer based on your question..."
    state["final_answer"] = response
    state["messages"].append(AIMessage(content=response))
    return state
```

### 3. Creating a Graph

Connect your nodes into a workflow using StateGraph:

```python
from langgraph.graph import StateGraph, END

# Create a new graph
graph = StateGraph(AgentState)

# Add nodes
graph.add_node("parse_intent", parse_intent)
graph.add_node("retrieve_context", retrieve_context)
graph.add_node("generate_response", generate_response)

# Add edges (simple sequential flow)
graph.add_edge("parse_intent", "retrieve_context")
graph.add_edge("retrieve_context", "generate_response")
graph.add_edge("generate_response", END)

# Set entry point
graph.set_entry_point("parse_intent")

# Compile the graph
agent = graph.compile()
```

### 4. Conditional Edges

For more complex workflows, use conditional edges to create dynamic paths:

```python
# Add conditional logic
def route_by_intent(state: AgentState):
    # Determine next step based on intent
    if state["intent"] == "search":
        return "retrieve_context"
    else:
        return "direct_response"

graph.add_conditional_edges(
    "parse_intent",
    route_by_intent,
    {
        "retrieve_context": "retrieve_context",
        "direct_response": "generate_response"
    }
)
```

### 5. Creating Feedback Loops

One of LangGraph's key strengths is handling cyclic workflows (agents that can iterate):

```python
def should_continue(state: AgentState):
    # Determine if the agent should continue refining its answer
    if "needs_refinement" in state and state["needs_refinement"]:
        return "refine_answer"
    else:
        return "finish"

graph.add_node("check_completeness", check_if_complete)
graph.add_node("refine_answer", refine_answer)

graph.add_conditional_edges(
    "check_completeness",
    should_continue,
    {
        "refine_answer": "refine_answer", 
        "finish": "finish"
    }
)
graph.add_edge("refine_answer", "check_completeness")
```

## Building an Advanced Agent with Tools

For more complex agents that can use tools:

```python
from langchain.tools import tool
from langgraph.prebuilt import create_react_agent

@tool
def search_tool(query: str) -> str:
    """Search for information online."""
    # Implement search functionality
    return f"Results for {query}"

@tool
def calculator(expression: str) -> str:
    """Calculate the result of a mathematical expression."""
    try:
        return str(eval(expression))
    except:
        return "Error in calculation"

# Create a ReAct agent with tools
tools = [search_tool, calculator]
agent_node = create_react_agent(llm, tools)

# Add to your graph
graph.add_node("agent", agent_node)
```

## Multi-Agent Systems

LangGraph excels at orchestrating multi-agent systems:

```python
# Define different specialized agents
research_agent = create_agent_node("research")
coding_agent = create_agent_node("coding")
review_agent = create_agent_node("review")

# Create supervisor agent
supervisor = create_supervisor_agent()

# Connect agents in the workflow
graph.add_node("supervisor", supervisor)
graph.add_node("research", research_agent)
graph.add_node("coding", coding_agent)
graph.add_node("review", review_agent)

# Define how agents interact and pass information
def route_task(state):
    # Routing logic based on task type
    task_type = state["task_type"]
    return task_type

graph.add_conditional_edges(
    "supervisor",
    route_task,
    {
        "research": "research",
        "coding": "coding",
        "review": "review"
    }
)

# All agents report back to supervisor
graph.add_edge("research", "supervisor")
graph.add_edge("coding", "supervisor")
graph.add_edge("review", "supervisor")
```

## Best Practices for LangGraph Agents

1. **Modular Design**: Organize your code into modules:
   - `state.py` - Define the agent's state
   - `prompts.py` - Manage prompt templates
   - `tools.py` - Define utility functions and tools
   - `nodes.py` - Implement individual workflow steps
   - `workflow.py` - Orchestrate the entire process

2. **Implement Guardrails**: Add safety checks for LLM outputs and operations

3. **Memory Management**: Use appropriate checkpointing for persistent state:
   ```python
   from langgraph.checkpoint.memory import MemorySaver
   checkpointer = MemorySaver()
   graph = workflow.compile(checkpointer=checkpointer)
   ```

4. **Error Handling**: Add retry logic for failed steps

5. **Testing**: Create test cases to validate your agent's behavior under different scenarios

## Running Your Agent

Once your graph is compiled, you can invoke it with an initial state:

```python
from langchain_core.messages import HumanMessage

# Initialize state
initial_state = AgentState(messages=[HumanMessage(content="What's the weather in New York?")])

# Execute the graph
result = graph.invoke(initial_state)

# Access final answer
print(result["final_answer"])
```

## Advanced Features

1. **Streaming Responses**:
   ```python
   for step in graph.stream(initial_state):
       print(f"Step: {step}")
   ```

2. **Thread Management** for concurrent users:
   ```python
   result = graph.invoke(initial_state, config={"configurable": {"thread_id": "user_123"}})
   ```

3. **Persistence** using various storage options:
   ```python
   from langgraph.checkpoint.dynamo import DynamoDBSaver
   checkpointer = DynamoDBSaver(table_name="agent-states")
   ```

## Complete Example: Modular Agent Architecture

Below is a comprehensive example showing a modular architecture for a more complex agent system:

```python
# state.py - Agent State Definition
from typing import TypedDict, Annotated, List
from langchain_core.messages import HumanMessage, AIMessage
import operator

class AgentState(TypedDict):
    messages: Annotated[List[HumanMessage | AIMessage], operator.add]
    intent: str
    confluence_context: List[str]
    databricks_context: List[str]
    generated_sql: str
    sql_attempts: int
    sql_error: str
    needs_clarification: bool
    final_answer: str
    rewritten_query: str

# prompts.py - Prompt Templates Management
from langchain.prompts import PromptTemplate

class PromptManager:
    def __init__(self):
        self.intent_template = PromptTemplate(
            input_variables=["question"],
            template="""Classify this question into one of: 'confluence', 'databricks', 'both', or 'ambiguous':
            Question: {question}
            Provide a one-word response: """
        )
        self.sql_generation_template = PromptTemplate(
            input_variables=["query", "metadata"],
            template="Generate a SQL query for '{query}' using metadata: {metadata}"
        )
        # Additional templates...
    
    def get_intent_prompt(self, question: str) -> str:
        return self.intent_template.format(question=question)
    
    # Additional prompt getters...

# nodes.py - Workflow Nodes
def parse_question(state: AgentState) -> AgentState:
    question = state["messages"][-1].content
    prompt = prompt_manager.get_intent_prompt(question)
    response = llm.invoke(prompt).content.strip()
    state["intent"] = response
    return state

def route_context(state: AgentState) -> AgentState:
    query = state["rewritten_query"]
    if state["intent"] in ["confluence", "both"]:
        results = confluence_store.similarity_search(query, k=5)
        state["confluence_context"] = [doc.page_content for doc in results]
    if state["intent"] in ["databricks", "both"]:
        results = databricks_store.similarity_search(query, k=5)
        state["databricks_context"] = [doc.page_content for doc in results]
    if state["intent"] == "ambiguous":
        state["needs_clarification"] = True
    return state

# ... additional nodes

# workflow.py - Main Workflow Orchestration
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

workflow = StateGraph(AgentState)

# Add nodes
workflow.add_node("parse_question", parse_question)
workflow.add_node("rewrite_query", rewrite_query_node)
workflow.add_node("route_context", route_context)
workflow.add_node("clarify_question", clarify_question)
workflow.add_node("generate_sql", generate_sql_node)
workflow.add_node("execute_sql", execute_sql_node)
workflow.add_node("generate_answer", generate_answer)

# Define edges
workflow.add_edge("parse_question", "rewrite_query")
workflow.add_edge("rewrite_query", "route_context")
workflow.add_edge("route_context", "clarify_question")

workflow.add_conditional_edges(
    "clarify_question",
    lambda state: "generate_sql" if state["intent"] in ["databricks", "both"] else "generate_answer",
    {"generate_sql": "generate_sql", "generate_answer": "generate_answer"}
)

workflow.add_edge("generate_sql", "execute_sql")
workflow.add_edge("execute_sql", "generate_answer")
workflow.add_edge("generate_answer", END)

# Set entry point
workflow.set_entry_point("parse_question")

# Compile with memory
checkpointer = MemorySaver()
graph = workflow.compile(checkpointer=checkpointer)

# main.py - Running the Agent
def run_agent(question: str, thread_id: str = "thread_1"):
    initial_state = AgentState(messages=[HumanMessage(content=question)])
    result = graph.invoke(initial_state, config={"configurable": {"thread_id": thread_id}})
    return result["messages"][-1].content

if __name__ == "__main__":
    print(run_agent("What is the process for onboarding in Confluence?"))
    print(run_agent("How many rows are in the sales table in Databricks?"))
    print(run_agent("What's the latest update on project X?"))
```

This modular structure separates concerns effectively:
- **State Management**: state.py defines the agent's state
- **Prompt Templates**: prompts.py manages all prompt templates
- **Workflow Nodes**: nodes.py implements individual workflow steps
- **Main Workflow**: workflow.py orchestrates the entire process
- **Execution**: main.py runs the agent with example queries

Each module has clear dependencies, avoiding circular imports, and the code is easier to maintain and extend.
