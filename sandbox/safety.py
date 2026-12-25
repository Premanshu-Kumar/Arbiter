"""
Safety Validators - AST validation and SQL/Python safety checks
"""
import ast
import re
from typing import Tuple, List, Set


class SQLSafetyValidator:
    """Validates SQL queries for security and safety"""
    
    # Blocked SQL keywords and operations
    BLOCKED_KEYWORDS = {
        'DROP', 'DELETE', 'UPDATE', 'INSERT', 'ALTER', 'CREATE',
        'TRUNCATE', 'GRANT', 'REVOKE', 'ATTACH', 'DETACH', 'EXECUTE',
        'CALL', 'COPY', 'EXPORT', 'IMPORT', 'INSTALL', 'LOAD', 'PRAGMA'
    }
    
    # Table functions that read files or run other queries
    BLOCKED_FUNCTIONS = re.compile(
        r'\b(read_\w+|\w+_scan|glob|query|query_table|getenv|sniff_csv)\s*\(',
        re.IGNORECASE
    )
    
    # String literals and quoted identifiers, whose content is only data
    QUOTED = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")
    
    # Allowed SQL operations (whitelist approach for safety)
    ALLOWED_KEYWORDS = {
        'SELECT', 'FROM', 'WHERE', 'GROUP', 'BY', 'ORDER', 'HAVING',
        'LIMIT', 'OFFSET', 'JOIN', 'LEFT', 'RIGHT', 'INNER', 'OUTER',
        'FULL', 'ON', 'AS', 'AND', 'OR', 'NOT', 'IN', 'EXISTS',
        'BETWEEN', 'LIKE', 'IS', 'NULL', 'DISTINCT', 'WITH', 'UNION',
        'ALL', 'INTERSECT', 'EXCEPT', 'CASE', 'WHEN', 'THEN', 'ELSE',
        'END', 'ASC', 'DESC', 'COUNT', 'SUM', 'AVG', 'MIN', 'MAX',
        'STDDEV', 'VARIANCE', 'ARRAY', 'ROW', 'STRUCT', 'MAP', 'LIST'
    }
    
    # Allowed functions for DuckDB
    ALLOWED_FUNCTIONS = {
        # Aggregate functions
        'count', 'sum', 'avg', 'mean', 'min', 'max', 'stddev', 'variance',
        'array_agg', 'string_agg', 'list', 'histogram',
        # Date/Time functions
        'date_trunc', 'extract', 'year', 'month', 'day', 'hour', 'minute', 'second',
        'current_date', 'current_time', 'current_timestamp',
        # String functions
        'lower', 'upper', 'trim', 'substring', 'replace', 'regexp_matches',
        'concat', 'length', 'strpos', 'split_part',
        # Mathematical functions
        'abs', 'round', 'floor', 'ceil', 'sqrt', 'power', 'log', 'exp',
        'sin', 'cos', 'tan', 'random',
        # Conditional functions
        'coalesce', 'nullif', 'ifnull', 'isnull',
        # Type conversion
        'cast', 'try_cast',
        # Window functions
        'row_number', 'rank', 'dense_rank', 'lag', 'lead', 'first_value', 'last_value'
    }
    
    # Suspicious patterns
    SUSPICIOUS_PATTERNS = [
        r'--',  # SQL comments
        r';\s*\w',  # Multiple statements
        r'/\*',  # Multi-line comments
        r'\*/',  # Multi-line comments
        r'\bxp_',  # Extended stored procedures
        r'\bsp_',  # System stored procedures
        r'@@',  # Global variables
    ]
    
    def __init__(self):
        self.blocked_keywords = self.BLOCKED_KEYWORDS
        self.allowed_keywords = self.ALLOWED_KEYWORDS
        self.allowed_functions = self.ALLOWED_FUNCTIONS
        self.suspicious_patterns = self.SUSPICIOUS_PATTERNS
    
    def validate(self, sql: str) -> Tuple[bool, str]:
        """
        Validate SQL query for safety
        
        Args:
            sql: SQL query to validate
        
        Returns:
            (is_valid, error_message)
        """
        # Column names such as "created_at" or text such as 'Drop-off' are data,
        # so only look at what is left outside the quotes.
        bare_sql = self.QUOTED.sub("''", sql).strip()
        
        # FROM 'file.csv' reads a file in DuckDB
        if re.search(r"\b(FROM|JOIN)\s+'", sql, re.IGNORECASE):
            return False, "File operation detected: reading from a file path"
        
        # Must be a SELECT statement (optionally starting with a CTE)
        if not re.match(r'\(*\s*(SELECT|WITH)\b', bare_sql, re.IGNORECASE):
            for keyword in sorted(self.blocked_keywords):
                if re.match(rf'{keyword}\b', bare_sql, re.IGNORECASE):
                    return False, f"Blocked SQL keyword detected: {keyword}"
            return False, "Query must start with SELECT"
        
        # Check for blocked keywords. "load" and friends can also be plain
        # column names, so only a statement position counts for them.
        for keyword in sorted(self.blocked_keywords):
            if re.search(rf'(?:^|[;()])\s*{keyword}\b', bare_sql, re.IGNORECASE):
                return False, f"Blocked SQL keyword detected: {keyword}"
        
        blocked = self.BLOCKED_FUNCTIONS.search(bare_sql)
        if blocked:
            return False, f"File operation detected: {blocked.group(1)}"
        
        # Check for suspicious patterns
        for pattern in self.suspicious_patterns:
            if re.search(pattern, bare_sql, re.IGNORECASE):
                return False, f"Suspicious pattern detected: {pattern}"
        
        # Check for multiple statements
        if ';' in bare_sql.rstrip().rstrip(';'):
            return False, "Multiple SQL statements detected"
        
        return True, ""
    
    def strip_comments(self, sql: str) -> str:
        """Remove SQL comments, leaving quoted text untouched"""
        pattern = re.compile(
            self.QUOTED.pattern + r"|(--[^\n]*|/\*.*?\*/)", re.DOTALL
        )
        return pattern.sub(lambda m: ' ' if m.group(1) else m.group(0), sql).strip()
    
    def sanitize_query(self, sql: str) -> str:
        """Sanitize SQL query by removing dangerous elements"""
        sql = self.strip_comments(sql)
        
        # Remove multiple statements (keep only first)
        first = re.match(rf"(?:{self.QUOTED.pattern}|[^;])*", sql, re.DOTALL)
        sql = first.group(0)
        
        return sql.strip()
    
    def check_query_complexity(self, sql: str) -> dict:
        """Analyze query complexity"""
        sql_upper = sql.upper()
        
        complexity = {
            "joins": sql_upper.count('JOIN'),
            "subqueries": sql_upper.count('SELECT') - 1,  # Subtract main SELECT
            "functions": sum(1 for func in self.allowed_functions if func.upper() + '(' in sql_upper),
            "where_clauses": sql_upper.count('WHERE'),
            "group_by": 1 if 'GROUP BY' in sql_upper else 0,
            "order_by": 1 if 'ORDER BY' in sql_upper else 0,
            "estimated_complexity": "simple"
        }
        
        # Estimate overall complexity
        complexity_score = (
            complexity["joins"] * 2 +
            complexity["subqueries"] * 3 +
            complexity["functions"] +
            complexity["where_clauses"] +
            complexity["group_by"] +
            complexity["order_by"]
        )
        
        if complexity_score <= 3:
            complexity["estimated_complexity"] = "simple"
        elif complexity_score <= 7:
            complexity["estimated_complexity"] = "moderate"
        else:
            complexity["estimated_complexity"] = "complex"
        
        return complexity


class PythonSafetyValidator:
    """Validates Python code using AST analysis for security"""
    
    # Blocked imports
    BLOCKED_IMPORTS = {
        'os', 'sys', 'subprocess', 'socket', 'requests', 'urllib',
        'http', 'ftplib', 'smtplib', 'telnetlib', 'pickle', 'shelve',
        'marshal', 'importlib', 'imp', 'ctypes', 'multiprocessing',
        'threading', 'signal', 'pty', 'fcntl', 'termios'
    }
    
    # Blocked built-in functions
    BLOCKED_BUILTINS = {
        'eval', 'exec', 'compile', '__import__', 'open', 'file',
        'input', 'raw_input', 'reload', 'exit', 'quit'
    }
    
    # Attributes that lead to files, modules or the interpreter. Every name
    # starting with an underscore is blocked as well.
    BLOCKED_ATTRIBUTES = {
        # modules reachable from pandas / numpy / the standard library
        'io', 'os', 'sys', 'core', 'util', 'compat', 'api', 'testing', 'lib',
        'ctypeslib', 'f2py', 'ma', 'modules', 'builtins', 'subprocess',
        # numpy file access
        'load', 'save', 'savez', 'savez_compressed', 'loadtxt', 'savetxt',
        'genfromtxt', 'fromfile', 'tofile', 'memmap', 'fromregex',
        # pandas file access and string evaluation
        'ExcelFile', 'ExcelWriter', 'HDFStore', 'eval',
        'to_csv', 'to_excel', 'to_pickle', 'to_parquet', 'to_feather',
        'to_hdf', 'to_sql', 'to_stata', 'to_orc', 'to_gbq', 'to_clipboard',
        'to_xml', 'to_iceberg', 'dump',
        # frame / code introspection
        'gi_frame', 'f_globals', 'f_locals', 'f_builtins', 'f_back',
        'tb_frame', 'cr_frame', 'ag_frame',
    }
    
    # These return text by default but write a file when given a path
    TEXT_EXPORTS = {'to_string', 'to_json', 'to_html', 'to_latex', 'to_markdown'}
    
    # Allowed modules for data analysis
    ALLOWED_MODULES = {
        'pandas', 'numpy', 'math', 'datetime', 'collections',
        'itertools', 'random', 'statistics', 'fractions', 'decimal'
    }
    
    def __init__(self):
        self.blocked_imports = self.BLOCKED_IMPORTS
        self.blocked_builtins = self.BLOCKED_BUILTINS
        self.blocked_attributes = self.BLOCKED_ATTRIBUTES
        self.allowed_modules = self.ALLOWED_MODULES
    
    def validate(self, code: str) -> Tuple[bool, str]:
        """
        Validate Python code using AST analysis
        
        Args:
            code: Python code to validate
        
        Returns:
            (is_valid, error_message)
        """
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, f"Syntax error: {str(e)}"
        
        for node in ast.walk(tree):
            error = self._check_node(node)
            if error:
                return False, error
        
        return True, ""
    
    def _is_blocked_attribute(self, name: str) -> bool:
        return (
            name.startswith('_')
            or name.startswith('read_')
            or name in self.blocked_attributes
        )
    
    def _check_node(self, node: ast.AST) -> str:
        """Return an error message if the node is not allowed"""
        if isinstance(node, ast.Import):
            for alias in node.names:
                if not self._is_allowed_module(alias.name):
                    return f"Blocked import detected: {alias.name}"
        
        elif isinstance(node, ast.ImportFrom):
            if node.level or not self._is_allowed_module(node.module or ''):
                return f"Blocked import detected: {node.module or '.'}"
            for alias in node.names:
                if alias.name == '*' or self._is_blocked_attribute(alias.name):
                    return f"Blocked import detected: {node.module}.{alias.name}"
        
        elif isinstance(node, ast.Name):
            if node.id in self.blocked_builtins:
                return f"Blocked function call: {node.id}"
            if node.id.startswith('__'):
                return f"Blocked attribute access: {node.id}"
        
        elif isinstance(node, ast.Attribute):
            if self._is_blocked_attribute(node.attr):
                if node.attr.startswith(('read_', 'to_')):
                    return f"File operation detected: {node.attr}"
                return f"Blocked attribute access: {node.attr}"
        
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            method = node.func.attr
            if method in self.TEXT_EXPORTS and (
                node.args or any(k.arg in (None, 'buf', 'path_or_buf') for k in node.keywords)
            ):
                return f"File operation detected: {method}"
            if method == 'query' and not self._is_plain_query(node):
                return "Blocked function call: query with method calls or variables"
        
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # df.agg("to_csv") calls a method by name; "{0.__class__}" reads attributes
            if node.value.startswith('__') and node.value.endswith('__') and len(node.value) > 4:
                return f"Blocked attribute access: {node.value}"
            if node.value.startswith(('to_', 'read_')) and (
                node.value in self.blocked_attributes or node.value in self.TEXT_EXPORTS
            ):
                return f"File operation detected: {node.value}"
            if re.search(r'\{[^{}]*\._', node.value):
                return "Blocked attribute access in format string"
        
        return ""
    
    @staticmethod
    def _is_plain_query(node: ast.Call) -> bool:
        """df.query() evaluates its text, so only allow plain comparisons"""
        if len(node.args) != 1 or any(k.arg is None for k in node.keywords):
            return False
        text = node.args[0]
        if not (isinstance(text, ast.Constant) and isinstance(text.value, str)):
            return False
        # Ignore quoted values and `column names`
        bare = re.sub(r"'[^']*'|\"[^\"]*\"|`[^`]*`", "''", text.value)
        return not re.search(r'[A-Za-z_]\w*\s*[.(\[]|\)\s*\.|\'\s*\.', re.sub(
            r'\b(and|or|not|in)\b', ' & ', bare))
    
    def _is_allowed_module(self, name: str) -> bool:
        """Whitelist check, including every part of a dotted path"""
        base, *rest = name.split('.')
        return base in self.allowed_modules and not any(
            self._is_blocked_attribute(part) for part in rest
        )
    
    def sanitize_code(self, code: str) -> str:
        """Remove dangerous elements from code (basic sanitization)"""
        # This is a basic sanitization - AST validation is still required
        lines = code.split('\n')
        safe_lines = []
        
        for line in lines:
            # Skip lines with dangerous patterns
            if any(pattern in line.lower() for pattern in ['import os', 'import sys', 'import subprocess']):
                continue
            if any(pattern in line.lower() for pattern in ['eval(', 'exec(', 'compile(']):
                continue
            safe_lines.append(line)
        
        return '\n'.join(safe_lines)
    
    def check_code_complexity(self, code: str) -> dict:
        """Analyze code complexity"""
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return {"error": "Invalid syntax"}
        
        complexity = {
            "functions": len([node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]),
            "classes": len([node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]),
            "loops": len([node for node in ast.walk(tree) if isinstance(node, (ast.For, ast.While))]),
            "imports": len([node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]),
            "calls": len([node for node in ast.walk(tree) if isinstance(node, ast.Call)]),
            "estimated_complexity": "simple"
        }
        
        # Estimate overall complexity
        complexity_score = (
            complexity["functions"] * 2 +
            complexity["classes"] * 3 +
            complexity["loops"] * 2 +
            complexity["imports"] +
            complexity["calls"] // 5
        )
        
        if complexity_score <= 5:
            complexity["estimated_complexity"] = "simple"
        elif complexity_score <= 15:
            complexity["estimated_complexity"] = "moderate"
        else:
            complexity["estimated_complexity"] = "complex"
        
        return complexity


class TimeoutHandler:
    """Handles execution timeouts"""
    
    def __init__(self, timeout_seconds: int):
        self.timeout_seconds = timeout_seconds
        self.timed_out = False
    
    def __enter__(self):
        # Set up signal handler for Unix systems
        try:
            import signal
            signal.signal(signal.SIGALRM, self._timeout_handler)
            signal.alarm(self.timeout_seconds)
        except (ImportError, AttributeError):
            # Windows doesn't have SIGALRM, will use threading approach
            pass
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        # Cancel alarm
        try:
            import signal
            signal.alarm(0)
        except (ImportError, AttributeError):
            pass
        return False
    
    def _timeout_handler(self, signum, frame):
        self.timed_out = True
        raise TimeoutError(f"Execution timed out after {self.timeout_seconds} seconds")
    
    def check_timeout(self):
        """Check if timeout occurred"""
        return self.timed_out
