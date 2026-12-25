"""
Safe Executor - Executes SQL and Python code in a sandboxed environment
"""
import builtins
import threading
import re

import duckdb
import numpy as np
import pandas as pd
from typing import Dict, Any, Optional
import config
from sandbox.safety import SQLSafetyValidator, PythonSafetyValidator


# Built-ins available to generated code. Anything not listed is unavailable.
SAFE_BUILTINS = [
    'abs', 'all', 'any', 'bool', 'dict', 'divmod', 'enumerate', 'filter',
    'float', 'format', 'frozenset', 'int', 'isinstance', 'iter', 'len', 'list',
    'map', 'max', 'min', 'next', 'pow', 'range', 'repr', 'reversed', 'round',
    'set', 'slice', 'sorted', 'str', 'sum', 'tuple', 'zip',
    'Exception', 'ValueError', 'TypeError', 'KeyError', 'IndexError',
    'AttributeError', 'ZeroDivisionError', 'StopIteration',
]


def open_sandboxed_connection() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB that cannot touch files, the network or Python variables."""
    return duckdb.connect(config={
        'enable_external_access': 'false',
        'python_enable_replacements': 'false',
        'lock_configuration': 'true',
    })


def _restricted_import(name, globals=None, locals=None, fromlist=(), level=0):
    """Import hook that only lets whitelisted modules through."""
    if level != 0 or name.split('.')[0] not in PythonSafetyValidator.ALLOWED_MODULES:
        raise ImportError(f"Blocked import: {name}")
    return builtins.__import__(name, globals, locals, fromlist, level)


def _to_frame(value: Any) -> Any:
    """Turn Series and indexed DataFrames into flat DataFrames."""
    if isinstance(value, pd.Series):
        name = value.name if value.name is not None else 'value'
        if name in value.index.names:
            name = f'{name}_value'
        value = value.to_frame(name=name)
    if isinstance(value, pd.DataFrame):
        labelled = any(n is not None for n in value.index.names)
        if labelled or not pd.api.types.is_integer_dtype(value.index.dtype):
            try:
                return value.reset_index()
            except ValueError:   # index name already used by a column
                return value
        return value.reset_index(drop=True)
    return value


class SafeExecutor:
    """Executes code safely with validation and timeout protection"""
    
    def __init__(self):
        self.sql_validator = SQLSafetyValidator()
        self.python_validator = PythonSafetyValidator()
        self.conn = None
        self.table_name = "data"
    
    def setup_duckdb(self, df: pd.DataFrame, table_name: str = "data") -> bool:
        """Setup DuckDB connection and register DataFrame"""
        try:
            self.close()
            self.conn = open_sandboxed_connection()
            self.conn.register(table_name, df)
            self.table_name = table_name
            return True
        except Exception as e:
            print(f"Error setting up DuckDB: {str(e)}")
            return False
    
    def execute_sql(
        self,
        sql: str,
        timeout: int = None
    ) -> Dict[str, Any]:
        """
        Execute SQL query safely
        
        Args:
            sql: SQL query to execute
            timeout: Execution timeout in seconds
        
        Returns:
            Execution result with metadata
        """
        timeout = timeout or config.EXECUTION_TIMEOUT
        
        # LLMs often add comments; they are harmless once removed
        sql = self.sql_validator.strip_comments(sql)
        
        # Validate SQL first
        is_valid, error = self.sql_validator.validate(sql)
        if not is_valid:
            return {
                "success": False,
                "error": error,
                "result": None,
                "reasoning": f"SQL validation failed: {error}"
            }
        
        # Execute with timeout
        try:
            result = self._execute_with_timeout(
                self._execute_sql_internal,
                sql,
                timeout=timeout
            )
            
            return {
                "success": True,
                "result": result,
                "error": None,
                "reasoning": "SQL executed successfully"
            }
            
        except TimeoutError:
            if self.conn:
                self.conn.interrupt()
            return {
                "success": False,
                "error": "Query execution timeout",
                "result": None,
                "reasoning": f"SQL execution exceeded timeout of {timeout} seconds"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "result": None,
                "reasoning": f"SQL execution failed: {str(e)}"
            }
    
    def _execute_sql_internal(self, sql: str) -> pd.DataFrame:
        """Internal SQL execution"""
        if self.conn is None:
            raise Exception("DuckDB connection not established")
        
        # Replace table name if needed (case-insensitive)
        if self.table_name != 'data':
            sql = re.sub(r'\b(FROM|JOIN)\s+data\b', rf'\1 {self.table_name}', sql, flags=re.IGNORECASE)
        
        result = self.conn.execute(sql).fetchdf()
        return result
    
    def execute_python(
        self,
        code: str,
        df: pd.DataFrame,
        timeout: int = None
    ) -> Dict[str, Any]:
        """
        Execute Python code safely
        
        Args:
            code: Python code to execute
            df: DataFrame to make available to the code
            timeout: Execution timeout in seconds
        
        Returns:
            Execution result with metadata
        """
        timeout = timeout or config.EXECUTION_TIMEOUT
        
        # Validate Python code first
        is_valid, error = self.python_validator.validate(code)
        if not is_valid:
            return {
                "success": False,
                "error": error,
                "result": None,
                "reasoning": f"Python validation failed: {error}"
            }
        
        # Execute with timeout
        try:
            result = self._execute_with_timeout(
                self._execute_python_internal,
                code,
                df,
                timeout=timeout
            )
            
            return {
                "success": True,
                "result": result,
                "error": None,
                "reasoning": "Python executed successfully"
            }
            
        except TimeoutError:
            return {
                "success": False,
                "error": "Code execution timeout",
                "result": None,
                "reasoning": f"Python execution exceeded timeout of {timeout} seconds"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "result": None,
                "reasoning": f"Python execution failed: {str(e)}"
            }
    
    def _execute_python_internal(self, code: str, df: pd.DataFrame) -> Any:
        """Internal Python execution with restricted environment"""
        printed = []
        
        def capture_print(*args, **kwargs):
            printed.append(args)
        
        safe_builtins = {name: getattr(builtins, name) for name in SAFE_BUILTINS}
        safe_builtins['print'] = capture_print
        safe_builtins['__import__'] = _restricted_import
        
        # One namespace, so that lambdas, functions and comprehensions can see
        # variables. The copy keeps generated code from changing the dataset.
        namespace = {
            '__builtins__': safe_builtins,
            '__name__': 'sandbox',
            'pd': pd,
            'np': np,
            'df': df.copy(),
        }
        
        try:
            exec(code, namespace)
        except Exception as e:
            raise Exception(f"Execution error: {type(e).__name__}: {e}") from e
        
        # Prefer tabular output: it can be validated, charted and exported
        tabular = (pd.DataFrame, pd.Series)
        for args in reversed(printed):
            if len(args) == 1 and isinstance(args[0], tabular):
                return _to_frame(args[0])
        
        result = namespace.get('result')
        if isinstance(result, tabular):
            return _to_frame(result)
        if printed:
            return [' '.join(str(arg) for arg in args) for args in printed]
        if result is not None:
            return [str(result)]
        return "Code executed successfully (no output)"
    
    def _execute_with_timeout(self, func, *args, **kwargs):
        """Execute function with timeout protection"""
        timeout = kwargs.pop('timeout', 30)  # Default 30 seconds
        result = []
        exception = []
        
        def target():
            try:
                result.append(func(*args))
            except Exception as e:
                exception.append(e)
        
        thread = threading.Thread(target=target)
        thread.daemon = True
        thread.start()
        thread.join(timeout)
        
        if thread.is_alive():
            raise TimeoutError("Execution timeout")
        
        if exception:
            raise exception[0]
        
        return result[0] if len(result) > 0 else None
    
    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()
            self.conn = None


class DuckDBExecutor:
    """Specialized executor for DuckDB SQL operations"""
    
    def __init__(self):
        self.conn = None
        self.validator = SQLSafetyValidator()
    
    def connect(self, df: pd.DataFrame, table_name: str = "data") -> bool:
        """Connect to DuckDB with DataFrame"""
        try:
            self.close()
            self.conn = open_sandboxed_connection()
            self.conn.register(table_name, df)
            return True
        except Exception as e:
            print(f"DuckDB connection error: {str(e)}")
            return False
    
    def execute_query(
        self,
        query: str,
        timeout: int = None
    ) -> Dict[str, Any]:
        """Execute SQL query with safety checks"""
        timeout = timeout or config.EXECUTION_TIMEOUT
        
        # Validate query
        is_valid, error = self.validator.validate(query)
        if not is_valid:
            return {
                "success": False,
                "error": error,
                "result": None
            }
        
        try:
            # Execute with timeout
            result = self._execute_with_timeout(query, timeout=timeout)
            
            return {
                "success": True,
                "result": result,
                "error": None,
                "row_count": len(result),
                "column_count": len(result.columns)
            }
            
        except TimeoutError:
            self.conn.interrupt()
            return {
                "success": False,
                "error": "Query timeout",
                "result": None
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "result": None
            }
    
    def _execute_with_timeout(self, query: str, timeout: int) -> pd.DataFrame:
        """Execute query with timeout"""
        result = []
        exception = []
        
        def target():
            try:
                result.append(self.conn.execute(query).fetchdf())
            except Exception as e:
                exception.append(e)
        
        thread = threading.Thread(target=target)
        thread.daemon = True
        thread.start()
        thread.join(timeout)
        
        if thread.is_alive():
            raise TimeoutError("Query execution timeout")
        
        if exception:
            raise exception[0]
        
        return result[0] if len(result) > 0 else pd.DataFrame()
    
    def get_table_info(self, table_name: str = "data") -> Dict[str, Any]:
        """Get information about the registered table"""
        try:
            # Get column info
            columns_info = self.conn.execute(f"DESCRIBE {table_name}").fetchdf()
            
            # Get row count
            row_count = self.conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
            
            return {
                "columns": columns_info.to_dict('records'),
                "row_count": row_count,
                "column_count": len(columns_info)
            }
        except Exception as e:
            return {
                "error": str(e),
                "columns": [],
                "row_count": 0,
                "column_count": 0
            }
    
    def close(self):
        """Close connection"""
        if self.conn:
            self.conn.close()
            self.conn = None
