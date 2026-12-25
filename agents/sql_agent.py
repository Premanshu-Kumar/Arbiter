"""
SQL Agent - Generates SQL queries using local LLM
"""
import re
from typing import Dict, Any
from agents.ollama_client import OllamaClient
from question_parser import build_sql, parse_question, parse_schema
from sandbox.safety import SQLSafetyValidator
import config


class SQLAgent:
    """Generates SQL queries for data analysis"""
    
    def __init__(self):
        self.ollama_client = OllamaClient()
    
    def generate_sql(
        self,
        question: str,
        schema: str,
        plan: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Generate SQL query based on question and schema
        
        Args:
            question: User's natural language question
            schema: Data schema information
            plan: Analysis plan from Jev Planner
        
        Returns:
            Generated SQL query with metadata
        """
        # Build the prompt
        prompt = self._build_sql_prompt(question, schema, plan)
        
        # Generate SQL using coding model
        try:
            sql_code = self.ollama_client.generate_code(
                prompt=prompt,
                model=config.CODER_MODEL,
                language="sql"
            )
            
            # Clean and validate the generated SQL
            cleaned_sql = self._clean_sql(sql_code)
            
            # Additional validation for empty SQL
            if not cleaned_sql or not cleaned_sql.strip():
                return {
                    "code": "",
                    "code_type": "sql",
                    "method": "SQL",
                    "success": False,
                    "error": "Generated SQL is empty",
                    "reasoning": "SQL generation returned empty code"
                }
            
            return {
                "code": cleaned_sql,
                "code_type": "sql",
                "method": "SQL",
                "success": True,
                "reasoning": "SQL generated successfully"
            }
            
        except Exception as e:
            return {
                "code": "",
                "code_type": "sql",
                "method": "SQL",
                "success": False,
                "error": str(e),
                "reasoning": f"SQL generation failed: {str(e)}"
            }
    
    def generate_sql_mock(self, question: str, schema: str, plan: Dict[str, Any]) -> Dict[str, Any]:
        """Mock SQL generation for testing without Ollama"""
        numeric, categorical = parse_schema(schema)
        intent = parse_question(question, numeric, categorical)
        return {
            "code": build_sql(intent, numeric),
            "code_type": "sql",
            "method": "SQL",
            "success": True,
            "reasoning": "Generated SQL with rule-based fallback"
        }
    
    def _build_sql_prompt(
        self,
        question: str,
        schema: str,
        plan: Dict[str, Any]
    ) -> str:
        """Build the prompt for SQL generation"""
        prompt = f"""Generate a DuckDB SQL query to answer this question:
Question: {question}

Database Schema:
{schema}

Analysis Requirements:
- Method: SQL
- Requires Aggregation: {plan.get('requires_aggregation', False)}
- Requires Time Series: {plan.get('requires_time_series', False)}
- Requires Filtering: {plan.get('requires_filtering', False)}
- Requires Sorting: {plan.get('requires_sorting', False)}

Important Rules:
1. Use DuckDB SQL syntax
2. Assume the table name is 'data'
3. Only use SELECT statements (no DROP, DELETE, UPDATE, INSERT, etc.)
4. Use appropriate aggregate functions (SUM, AVG, COUNT, etc.) when needed
5. Use GROUP BY for aggregations
6. Use ORDER BY for sorting
7. Use WHERE for filtering
8. Use DATE_TRUNC for time series analysis
9. Include column aliases for clarity
10. Return all rows (no LIMIT) unless specifically requested
11. Wrap column names in double quotes, exactly as written in the schema

Generate only the SQL query, no explanations.
"""
        return prompt
    
    def _clean_sql(self, sql: str) -> str:
        """Extract the SQL query from an LLM response"""
        sql = sql.strip()
        fenced = re.search(r"```(?:\w+)?\s*\n?(.*?)```", sql, re.DOTALL)
        if fenced:
            sql = fenced.group(1).strip()
        
        # Drop any explanation before the query
        start = re.search(r"^\s*(SELECT|WITH)\b", sql, re.IGNORECASE | re.MULTILINE)
        if start:
            sql = sql[start.start():]
        
        return sql.strip()
    
    def validate_sql(self, sql: str) -> tuple[bool, str]:
        """
        Validate the generated SQL for safety
        
        Returns:
            (is_valid, error_message)
        """
        return SQLSafetyValidator().validate(sql)
    
    def explain_sql(self, sql: str) -> str:
        """Generate a natural language explanation of the SQL query"""
        prompt = f"""Explain this SQL query in simple terms:
{sql}

Provide a brief explanation of what the query does.
"""
        
        try:
            explanation = self.ollama_client.generate(
                prompt=prompt,
                model=config.REASONING_MODEL,
                max_tokens=300
            )
            return explanation
        except Exception as e:
            return f"Could not generate explanation: {str(e)}"
    
    def suggest_columns(self, question: str, schema: str) -> list:
        """Suggest relevant columns based on the question"""
        numeric, categorical = parse_schema(schema)
        columns = numeric + categorical
        
        # Simple keyword matching
        question_lower = question.lower()
        relevant_columns = []
        
        for col in columns:
            col_lower = col.lower()
            # Check if column name or part of it appears in question
            if any(word in question_lower for word in col_lower.split("_")):
                relevant_columns.append(col)
        
        return relevant_columns if relevant_columns else columns[:5]
