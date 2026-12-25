"""
Report Agent - Generates AI-powered analytical reports
"""
from typing import Dict, Any
from agents.ollama_client import OllamaClient
import config
import numbers
import os
import re
from datetime import datetime
import pandas as pd


def _result_text(result: Any, max_rows: int = 20) -> str:
    """The result as text for a prompt, shortened if it is long"""
    if isinstance(result, (pd.DataFrame, pd.Series)):
        text = result.head(max_rows).to_string()
        if len(result) > max_rows:
            text += f"\n(first {max_rows} of {len(result)} rows)"
    else:
        text = str(result)
    return text[:3000]


def _numbers(text: str) -> list:
    """(value, decimals) for each number in the text"""
    found = re.findall(r"\d[\d,]*(?:\.\d+)?", text)
    return [(float(n.replace(",", "")), len(n.partition(".")[2])) for n in found]


def only_known_numbers(text: str, result: Any, question: str) -> bool:
    """True if every number in the text comes from the result or the question.
    
    Small models like to invent figures. Rounded values are accepted.
    """
    source = question
    if isinstance(result, (pd.DataFrame, pd.Series)):
        source += f" {len(result)} " + result.to_csv()
    else:
        source += " " + str(result)
    known = [value for value, _ in _numbers(source)]
    return all(
        any(abs(round(k, decimals) - value) < 1e-9 for k in known)
        for value, decimals in _numbers(text)
    )


class ReportAgent:
    """Generates comprehensive analytical reports"""
    
    def __init__(self):
        self.ollama_client = OllamaClient()
    
    def generate_report(
        self,
        question: str,
        plan: Dict[str, Any],
        result: Any,
        error: str = None,
        execution_details: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        Generate a comprehensive report
        
        Args:
            question: Original user question
            plan: Analysis plan used
            result: Analysis results
            error: Error message if execution failed
            execution_details: Details about code execution
        
        Returns:
            Generated report with metadata
        """
        try:
            # Generate different sections of the report
            executive_summary = self._generate_executive_summary(question, plan, result, error)
            key_insights = self._generate_key_insights(question, plan, result, error)
            methodology = self._generate_methodology(plan, execution_details)
            validation_status = self._generate_validation_status(error, execution_details)
            
            # Combine into full report
            full_report = self._combine_report_sections(
                executive_summary,
                key_insights,
                methodology,
                validation_status,
                question,
                plan
            )
            
            return {
                "success": True,
                "report": full_report,
                "executive_summary": executive_summary,
                "key_insights": key_insights,
                "methodology": methodology,
                "validation_status": validation_status,
                "reasoning": "Report generated successfully"
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "reasoning": f"Report generation failed: {str(e)}"
            }
    
    def _generate_executive_summary(
        self,
        question: str,
        plan: Dict[str, Any],
        result: Any,
        error: str
    ) -> str:
        """Generate executive summary of the analysis"""
        if error:
            return f"Analysis failed to complete. The system encountered an error while attempting to answer: '{question}'. Error: {error}"
        
        prompt = f"""Generate a concise executive summary (2-3 sentences) for this data analysis:
Question: {question}
Analysis Method: {plan.get('method', 'Unknown')}
Result:
{_result_text(result)}

State the answer to the question. Use only the numbers in the result, without currency signs or units, and don't guess at causes.
"""
        
        try:
            summary = self.ollama_client.generate(
                prompt=prompt,
                model=config.REASONING_MODEL,
                temperature=0.1,
                max_tokens=200
            ).strip()
            if summary and only_known_numbers(summary, result, question):
                return summary
        except Exception:
            pass   # e.g. Ollama is not running
        
        return "\n".join([f"Result for: {question}"] + [
            f"- {insight}" for insight in self._generate_key_insights(question, plan, result, error)
        ])
    
    def _generate_key_insights(
        self,
        question: str,
        plan: Dict[str, Any],
        result: Any,
        error: str
    ) -> list:
        """Generate key insights from the analysis"""
        if error:
            return ["Analysis failed due to execution error", "No insights could be generated"]
        
        # Computed from the result, not written by the model, so they are always true
        if not isinstance(result, pd.DataFrame):
            lines = result if isinstance(result, list) else [result]
            return [str(line) for line in lines[:5] if line is not None] or ["The analysis returned no result"]
        
        if result.empty:
            return ["No rows match the question"]
        if len(result) == 1:
            return [f"{column}: {self._format(value)}" for column, value in result.iloc[0].items()][:5]
        
        numeric = [col for col in result.select_dtypes(include="number") if result[col].notna().any()]
        labels = [col for col in result.columns if col not in result.select_dtypes(include="number")]
        insights = [f"Rows in the result: {len(result)}"]
        if numeric and labels:
            top = result.loc[result[numeric[0]].idxmax()]
            insights.insert(0, f"Highest {numeric[0]}: {top[labels[0]]} with {self._format(top[numeric[0]])}")
        for col in numeric[:3]:
            insights.append(f"{col} ranges from {self._format(result[col].min())} to {self._format(result[col].max())}")
        return insights
    
    @staticmethod
    def _format(value: Any) -> str:
        """Whole numbers without decimals, other numbers with at most four"""
        if isinstance(value, numbers.Real) and not isinstance(value, numbers.Integral) and pd.notna(value):
            return f"{value:.4f}".rstrip("0").rstrip(".")
        return str(value)
    
    def _generate_methodology(
        self,
        plan: Dict[str, Any],
        execution_details: Dict[str, Any] = None
    ) -> str:
        """Generate methodology section"""
        methodology_parts = [
            f"Analysis Method: {plan.get('method', 'Unknown')}",
            f"Confidence Score: {plan.get('confidence', 0.5):.2f}",
            f"Visualization: {plan.get('visualization', 'None')}",
        ]
        
        if plan.get('requires_aggregation'):
            methodology_parts.append("Data Aggregation: Applied")
        if plan.get('requires_filtering'):
            methodology_parts.append("Data Filtering: Applied")
        if plan.get('requires_time_series'):
            methodology_parts.append("Time Series Analysis: Applied")
        if plan.get('requires_sorting'):
            methodology_parts.append("Data Sorting: Applied")
        
        if execution_details:
            if execution_details.get('code_type'):
                methodology_parts.append(f"Code Type: {execution_details['code_type']}")
            if execution_details.get('execution_time'):
                methodology_parts.append(f"Execution Time: {execution_details['execution_time']:.2f}s")
        
        return "\n".join(methodology_parts)
    
    def _generate_validation_status(
        self,
        error: str,
        execution_details: Dict[str, Any] = None
    ) -> str:
        """Generate validation status section"""
        if error:
            return f"Status: FAILED\nError: {error}\nValidation: Execution error detected"
        
        validation_parts = ["Status: SUCCESS"]
        
        if execution_details:
            if execution_details.get('retry_count', 0) > 0:
                validation_parts.append(f"Retries Required: {execution_details['retry_count']}")
            else:
                validation_parts.append("Retries Required: 0")
            
            if execution_details.get('validated'):
                validation_parts.append("Result Validation: PASSED")
            else:
                validation_parts.append("Result Validation: SKIPPED")
        
        return "\n".join(validation_parts)
    
    def _combine_report_sections(
        self,
        executive_summary: str,
        key_insights: list,
        methodology: str,
        validation_status: str,
        question: str,
        plan: Dict[str, Any]
    ) -> str:
        """Combine all sections into a full report"""
        report_lines = [
            "# Data Analysis Report",
            f"\n**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"**Question:** {question}",
            f"**Analysis Method:** {plan.get('method', 'Unknown')}",
            "",
            "## Executive Summary",
            executive_summary,
            "",
            "## Key Insights",
        ]
        
        for insight in key_insights:
            report_lines.append(f"- {insight}")
        
        report_lines.extend([
            "",
            "## Methodology",
            methodology,
            "",
            "## Validation Status",
            validation_status,
            "",
            "---",
            "*Generated by Multi-Agent Data Analyst*"
        ])
        
        return "\n".join(report_lines)
    
    def format_as_html(self, report: str) -> str:
        """Convert markdown report to HTML"""
        # Simple markdown to HTML conversion
        html = report
        
        # Headers
        html = html.replace('# ', '<h1>').replace('\n', '</h1>\n', 1)
        html = html.replace('## ', '<h2>').replace('\n', '</h2>\n', 1)
        html = html.replace('### ', '<h3>').replace('\n', '</h3>\n', 1)
        
        # Bold
        html = html.replace('**', '<strong>')
        html = html.replace('</strong>', '</strong>')
        
        # Lists
        lines = html.split('\n')
        in_list = False
        html_lines = []
        
        for line in lines:
            if line.strip().startswith('- '):
                if not in_list:
                    html_lines.append('<ul>')
                    in_list = True
                html_lines.append(f'<li>{line.strip()[2:]}</li>')
            else:
                if in_list:
                    html_lines.append('</ul>')
                    in_list = False
                html_lines.append(line)
        
        if in_list:
            html_lines.append('</ul>')
        
        html = '\n'.join(html_lines)
        
        # Paragraphs
        html = html.replace('\n\n', '</p>\n<p>')
        html = f'<p>{html}</p>'
        
        return html
    
    def save_report(
        self,
        report: str,
        format: str = "markdown",
        filename: str = None
    ) -> str:
        """Save report to file"""
        if not filename:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"report_{timestamp}.{format}"
        
        filepath = os.path.join(config.REPORTS_DIR, filename)
        
        try:
            if format == "markdown":
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(report)
            elif format == "html":
                html_content = self.format_as_html(report)
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(html_content)
            else:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(report)
            
            return filepath
            
        except Exception as e:
            print(f"Error saving report: {str(e)}")
            return ""
    
    def generate_explanation(
        self,
        question: str,
        result: Any,
        code: str,
        code_type: str
    ) -> str:
        """Generate a natural language explanation of the analysis"""
        prompt = f"""Explain this data analysis in simple terms:
Question: {question}
Code Type: {code_type}
Code: {code[:500]}
Result:
{_result_text(result)}

Provide a clear explanation of what the analysis does and what the results mean.
"""
        
        try:
            explanation = self.ollama_client.generate(
                prompt=prompt,
                model=config.REASONING_MODEL,
                temperature=0.1,
                max_tokens=500
            )
            return explanation
        except Exception as e:
            return f"Analysis completed using {code_type} to answer the question."
