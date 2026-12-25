"""
Python Agent - Generates Python code using local LLM
"""
import re
from typing import Dict, Any
from agents.ollama_client import OllamaClient
from question_parser import build_python, parse_question, parse_schema
from sandbox.safety import PythonSafetyValidator
import config


class PythonAgent:
    """Generates Python code for data analysis"""
    
    def __init__(self):
        self.ollama_client = OllamaClient()
    
    def generate_python(
        self,
        question: str,
        schema: str,
        plan: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Generate Python code based on question and schema
        
        Args:
            question: User's natural language question
            schema: Data schema information
            plan: Analysis plan from Jev Planner
        
        Returns:
            Generated Python code with metadata
        """
        # Build the prompt
        prompt = self._build_python_prompt(question, schema, plan)
        
        # Generate Python using coding model
        try:
            python_code = self.ollama_client.generate_code(
                prompt=prompt,
                model=config.CODER_MODEL,
                language="python"
            )
            
            # Clean and validate the generated Python
            cleaned_python = self._clean_python(python_code)
            
            return {
                "code": cleaned_python,
                "code_type": "python",
                "method": "Python",
                "success": True,
                "reasoning": "Python code generated successfully"
            }
            
        except Exception as e:
            return {
                "code": "",
                "code_type": "python",
                "method": "Python",
                "success": False,
                "error": str(e),
                "reasoning": f"Python generation failed: {str(e)}"
            }
    
    def generate_python_mock(self, question: str, schema: str, plan: Dict[str, Any]) -> Dict[str, Any]:
        """Mock Python generation for testing without Ollama"""
        numeric, categorical = parse_schema(schema)
        intent = parse_question(question, numeric, categorical)
        return {
            "code": build_python(intent, numeric),
            "code_type": "python",
            "method": "Python",
            "success": True,
            "reasoning": "Generated Python with rule-based fallback"
        }
    
    def _build_python_prompt(
        self,
        question: str,
        schema: str,
        plan: Dict[str, Any]
    ) -> str:
        """Build the prompt for Python generation"""
        prompt = f"""Generate Python code using pandas to answer this question:
Question: {question}

Data Schema:
{schema}

Analysis Requirements:
- Method: Python
- Requires Aggregation: {plan.get('requires_aggregation', False)}
- Requires Time Series: {plan.get('requires_time_series', False)}
- Requires Filtering: {plan.get('requires_filtering', False)}
- Requires Sorting: {plan.get('requires_sorting', False)}

Important Rules:
1. Assume the data is in a pandas DataFrame called 'df'
2. Use pandas operations for filtering, grouping, and aggregation
3. Use df.groupby() for aggregations
4. Use df.sort_values() for sorting
5. Use df[df['column'].condition] for filtering
6. Use pd.to_datetime() for date operations
7. Use .resample() for time series analysis
8. Store the final answer in a variable called 'result' and print it using print()
9. Keep the code simple and readable
10. Don't use any external libraries besides pandas and numpy
11. Use bracket access for columns (df['col']) and don't read or write files

Generate only the Python code, no explanations.
"""
        return prompt
    
    def _clean_python(self, python: str) -> str:
        """Extract the Python code from an LLM response"""
        python = python.strip()
        fenced = re.search(r"```(?:\w+)?\s*\n?(.*?)```", python, re.DOTALL)
        if fenced:
            return fenced.group(1).strip()
        
        # Drop an explanatory first line such as "Here is the code:"
        if python.lower().startswith(("here is", "here's", "the python")):
            python = python.partition("\n")[2]
        
        return python.strip()
    
    def validate_python(self, python: str) -> tuple[bool, str]:
        """
        Validate the generated Python for safety
        
        Returns:
            (is_valid, error_message)
        """
        return PythonSafetyValidator().validate(python)
    
    def explain_python(self, python: str) -> str:
        """Generate a natural language explanation of the Python code"""
        prompt = f"""Explain this Python code in simple terms:
{python}

Provide a brief explanation of what the code does.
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
    
    def fix_python(self, python: str, error: str) -> str:
        """Fix Python code based on error message"""
        prompt = f"""Fix this Python code that has an error:
Code:
{python}

Error:
{error}

Provide the corrected code only, no explanations.
"""
        
        try:
            fixed_code = self.ollama_client.generate_code(
                prompt=prompt,
                model=config.CODER_MODEL,
                language="python"
            )
            return self._clean_python(fixed_code)
        except Exception as e:
            return python  # Return original if fix fails
    
    def suggest_libraries(self, question: str) -> list:
        """Suggest relevant pandas libraries/functions based on the question"""
        question_lower = question.lower()
        
        suggestions = [
            (["group", "aggregate", "sum", "average"], ["groupby", "agg", "sum", "mean", "count", "std"]),
            (["filter", "where", "only"], ["query", "loc", "isin", "between"]),
            (["time", "date", "trend"], ["to_datetime", "resample", "dt", "rolling"]),
            (["sort", "top", "bottom"], ["sort_values", "sort_index"]),
            (["join", "merge", "combine"], ["merge", "join", "concat"]),
            (["pivot", "reshape"], ["pivot", "pivot_table", "melt"]),
            (["statistic", "correlation", "describe"], ["describe", "corr", "cov", "value_counts"]),
        ]
        
        relevant = []
        for keywords, functions in suggestions:
            if any(keyword in question_lower for keyword in keywords):
                relevant.extend(functions)
        
        return relevant if relevant else ["head", "describe", "info"]
