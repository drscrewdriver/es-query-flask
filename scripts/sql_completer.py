#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SQL查询补全和展示功能
用于将ES查询结果转换为SQL查询并进行智能补全
"""

import sqlite3
import re
from typing import Dict, List, Any, Tuple


class SQLCompleter:
    """SQL查询补全器"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.table_info = {}
        
    def load_table_info(self) -> Dict[str, Any]:
        """加载数据库表结构信息"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 获取所有表名
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]
            
            table_info = {}
            
            for table in tables:
                # 获取表结构
                cursor.execute(f"PRAGMA table_info({table})")
                columns = []
                for row in cursor.fetchall():
                    col_info = {
                        "name": row[1],
                        "type": row[2],
                        "not_null": row[3],
                        "default_value": row[4],
                        "primary_key": row[5]
                    }
                    columns.append(col_info)
                
                # 获取样本数据（前5行）
                cursor.execute(f"SELECT * FROM {table} LIMIT 5")
                sample_data = []
                column_names = [desc[0] for desc in cursor.description]
                
                for row in cursor.fetchall():
                    sample_data.append(dict(zip(column_names, row)))
                
                table_info[table] = {
                    "columns": columns,
                    "sample_data": sample_data,
                    "row_count": self._get_row_count(cursor, table)
                }
            
            conn.close()
            self.table_info = table_info
            return table_info
            
        except Exception as e:
            print(f"加载表信息失败: {e}")
            return {}
    
    def _get_row_count(self, cursor, table: str) -> int:
        """获取表的行数"""
        try:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            return cursor.fetchone()[0]
        except:
            return 0
    
    def complete_sql_query(self, partial_sql: str) -> List[str]:
        """
        补全SQL查询
        
        Args:
            partial_sql: 部分SQL查询
            
        Returns:
            补全建议列表
        """
        suggestions = []
        
        # 解析当前SQL状态
        sql_state = self._analyze_sql_state(partial_sql)
        
        # 根据当前状态提供补全建议
        if sql_state["stage"] == "select":
            suggestions.extend(self._suggest_select_clause(partial_sql, sql_state))
        elif sql_state["stage"] == "from":
            suggestions.extend(self._suggest_from_clause(partial_sql, sql_state))
        elif sql_state["stage"] == "where":
            suggestions.extend(self._suggest_where_clause(partial_sql, sql_state))
        elif sql_state["stage"] == "group_by":
            suggestions.extend(self._suggest_group_by_clause(partial_sql, sql_state))
        elif sql_state["stage"] == "order_by":
            suggestions.extend(self._suggest_order_by_clause(partial_sql, sql_state))
        
        return suggestions
    
    def _analyze_sql_state(self, sql: str) -> Dict[str, Any]:
        """分析SQL查询的当前状态"""
        sql = sql.upper().strip()
        
        state = {
            "stage": "start",
            "current_clause": "",
            "tables_mentioned": [],
            "columns_mentioned": [],
            "last_keyword": ""
        }
        
        # 检测SQL关键字
        keywords = ["SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "LIMIT"]
        
        for keyword in keywords:
            if keyword in sql:
                state["last_keyword"] = keyword
                
                if keyword == "SELECT":
                    state["stage"] = "select"
                elif keyword == "FROM":
                    state["stage"] = "from"
                elif keyword == "WHERE":
                    state["stage"] = "where"
                elif keyword == "GROUP BY":
                    state["stage"] = "group_by"
                elif keyword == "ORDER BY":
                    state["stage"] = "order_by"
        
        # 提取提到的表和列
        state["tables_mentioned"] = self._extract_tables(sql)
        state["columns_mentioned"] = self._extract_columns(sql)
        
        return state
    
    def _extract_tables(self, sql: str) -> List[str]:
        """从SQL中提取表名"""
        tables = []
        
        # 简单的表名提取（实际应用中需要更复杂的解析）
        from_match = re.search(r'FROM\s+(\w+)', sql, re.IGNORECASE)
        if from_match:
            tables.append(from_match.group(1))
        
        join_matches = re.findall(r'JOIN\s+(\w+)', sql, re.IGNORECASE)
        tables.extend(join_matches)
        
        return tables
    
    def _extract_columns(self, sql: str) -> List[str]:
        """从SQL中提取列名"""
        columns = []
        
        # 简单的列名提取
        select_match = re.search(r'SELECT\s+(.*?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if select_match:
            select_clause = select_match.group(1)
            column_matches = re.findall(r'\b(\w+)\b', select_clause)
            columns.extend(column_matches)
        
        return columns
    
    def _suggest_select_clause(self, sql: str, state: Dict[str, Any]) -> List[str]:
        """提供SELECT子句的补全建议"""
        suggestions = []
        
        # 如果还没有表信息，建议所有可能的列
        if not state["tables_mentioned"]:
            for table_name, table_data in self.table_info.items():
                for column in table_data["columns"]:
                    if column["name"] != "id":  # 排除id列
                        suggestions.append(f"{table_name}.{column['name']}")
        else:
            # 建议特定表的列
            for table_name in state["tables_mentioned"]:
                if table_name in self.table_info:
                    for column in self.table_info[table_name]["columns"]:
                        if column["name"] != "id":
                            suggestions.append(f"{table_name}.{column['name']}")
        
        # 添加聚合函数建议
        suggestions.extend(["COUNT(*)", "SUM(", "AVG(", "MAX(", "MIN(", "DISTINCT "])
        
        return suggestions
    
    def _suggest_from_clause(self, sql: str, state: Dict[str, Any]) -> List[str]:
        """提供FROM子句的补全建议"""
        return list(self.table_info.keys())
    
    def _suggest_where_clause(self, sql: str, state: Dict[str, Any]) -> List[str]:
        """提供WHERE子句的补全建议"""
        suggestions = []
        
        # 运算符建议
        operators = ["=", "!=", ">", "<", ">=", "<=", "LIKE", "IN", "BETWEEN", "IS NULL", "IS NOT NULL"]
        suggestions.extend(operators)
        
        # 列名建议
        if state["tables_mentioned"]:
            for table_name in state["tables_mentioned"]:
                if table_name in self.table_info:
                    for column in self.table_info[table_name]["columns"]:
                        suggestions.append(f"{table_name}.{column['name']}")
        
        return suggestions
    
    def _suggest_group_by_clause(self, sql: str, state: Dict[str, Any]) -> List[str]:
        """提供GROUP BY子句的补全建议"""
        return self._suggest_select_clause(sql, state)
    
    def _suggest_order_by_clause(self, sql: str, state: Dict[str, Any]) -> List[str]:
        """提供ORDER BY子句的补全建议"""
        suggestions = self._suggest_select_clause(sql, state)
        suggestions.extend(["ASC", "DESC"])
        return suggestions
    
    def generate_sample_queries(self) -> List[str]:
        """生成示例SQL查询"""
        sample_queries = []
        
        for table_name, table_data in self.table_info.items():
            # 基础查询
            columns = ", ".join([col["name"] for col in table_data["columns"] if col["name"] != "id"])
            
            sample_queries.append(f"SELECT {columns} FROM {table_name} LIMIT 10")
            
            # 计数查询
            sample_queries.append(f"SELECT COUNT(*) FROM {table_name}")
            
            # 带条件的查询
            if table_data["columns"]:
                first_col = table_data["columns"][1]["name"] if len(table_data["columns"]) > 1 else table_data["columns"][0]["name"]
                sample_queries.append(f"SELECT * FROM {table_name} WHERE {first_col} = 'value'")
        
        return sample_queries


class ResultPresenter:
    """结果展示器 - 支持多种输出格式"""
    
    def __init__(self):
        pass
    
    def present_sql_results(self, db_path: str, sql_query: str, output_format: str = "table") -> Dict[str, Any]:
        """展示SQL查询结果，支持多种输出格式"""
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # 执行查询
            cursor.execute(sql_query)
            
            # 获取结果
            results = cursor.fetchall()
            column_names = [desc[0] for desc in cursor.description]
            
            # 格式化结果
            formatted_results = []
            for row in results:
                formatted_results.append(dict(zip(column_names, row)))
            
            # 获取查询信息
            query_info = {
                "row_count": len(results),
                "columns": column_names,
                "execution_time": "N/A",  # SQLite不提供执行时间
                "query": sql_query
            }
            
            conn.close()
            
            # 根据输出格式处理结果
            output_result = self._format_output(formatted_results, output_format, query_info)
            
            return {
                "status": "success",
                "query_info": query_info,
                "results": formatted_results,
                "total_rows": len(results),
                "output": output_result
            }
            
        except Exception as e:
            return {
                "status": "error",
                "message": str(e),
                "query": sql_query
            }
    
    def _format_output(self, results: List[Dict[str, Any]], output_format: str, query_info: Dict[str, Any]) -> str:
        """根据格式格式化输出"""
        if output_format == "csv":
            return self._format_csv(results, query_info["columns"])
        elif output_format == "json":
            return self._format_json(results)
        elif output_format == "db":
            return self._format_db_info(query_info)
        else:  # table format
            return self.format_results_table(results)
    
    def _format_csv(self, results: List[Dict[str, Any]], columns: List[str]) -> str:
        """格式化为CSV"""
        import csv
        import io
        
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=columns, lineterminator='\n')
        
        # 写入表头
        writer.writeheader()
        
        # 写入数据
        for row in results:
            writer.writerow(row)
        
        return output.getvalue()
    
    def _format_json(self, results: List[Dict[str, Any]]) -> str:
        """格式化为JSON"""
        import json
        return json.dumps(results, indent=2, ensure_ascii=False)
    
    def _format_db_info(self, query_info: Dict[str, Any]) -> str:
        """格式化为数据库信息"""
        info = f"查询: {query_info['query']}\n"
        info += f"返回行数: {query_info['row_count']}\n"
        info += f"列: {', '.join(query_info['columns'])}"
        return info
    
    def format_results_table(self, results: List[Dict[str, Any]], max_rows: int = 20) -> str:
        """格式化结果为表格"""
        if not results:
            return "无结果"
        
        # 获取所有列名
        all_columns = set()
        for row in results:
            all_columns.update(row.keys())
        
        columns = sorted(all_columns)
        
        # 计算列宽
        col_widths = {}
        for col in columns:
            col_widths[col] = max(len(str(col)), *[len(str(row.get(col, ''))) for row in results[:max_rows]])
        
        # 构建表格
        output = []
        
        # 表头
        header = " | ".join([f"{col:<{col_widths[col]}}" for col in columns])
        separator = "-+-".join(["-" * col_widths[col] for col in columns])
        
        output.append(header)
        output.append(separator)
        
        # 数据行
        for i, row in enumerate(results[:max_rows]):
            row_data = []
            for col in columns:
                value = str(row.get(col, ''))
                if len(value) > 50:  # 截断长文本
                    value = value[:47] + "..."
                row_data.append(f"{value:<{col_widths[col]}}")
            
            output.append(" | ".join(row_data))
        
        # 添加行数信息
        if len(results) > max_rows:
            output.append(f"\n... 还有 {len(results) - max_rows} 行未显示")
        
        return "\n".join(output)


def main():
    """主函数 - 测试用"""
    import argparse
    
    parser = argparse.ArgumentParser(description="SQL查询补全和展示")
    parser.add_argument("db_path", help="SQLite数据库路径")
    parser.add_argument("--sql", help="SQL查询语句")
    parser.add_argument("--complete", help="部分SQL查询用于补全")
    
    args = parser.parse_args()
    
    # 创建补全器
    completer = SQLCompleter(args.db_path)
    table_info = completer.load_table_info()
    
    print("=" * 60)
    print("数据库表结构:")
    print("=" * 60)
    
    for table_name, info in table_info.items():
        print(f"表: {table_name} (行数: {info['row_count']})")
        print("  列:")
        for col in info["columns"]:
            print(f"    - {col['name']}: {col['type']}")
        print()
    
    # 如果提供了补全查询
    if args.complete:
        print("=" * 60)
        print("SQL补全建议:")
        print("=" * 60)
        suggestions = completer.complete_sql_query(args.complete)
        for suggestion in suggestions:
            print(f"  - {suggestion}")
    
    # 如果提供了完整SQL查询
    if args.sql:
        print("=" * 60)
        print("查询结果:")
        print("=" * 60)
        
        presenter = ResultPresenter()
        result = presenter.present_sql_results(args.db_path, args.sql)
        
        if result["status"] == "success":
            print(f"查询: {result['query_info']['query']}")
            print(f"返回行数: {result['total_rows']}")
            print()
            
            formatted_table = presenter.format_results_table(result["results"])
            print(formatted_table)
        else:
            print(f"查询失败: {result['message']}")
    
    # 生成示例查询
    print("=" * 60)
    print("示例SQL查询:")
    print("=" * 60)
    sample_queries = completer.generate_sample_queries()
    for query in sample_queries[:5]:  # 只显示前5个示例
        print(f"  - {query}")


if __name__ == "__main__":
    main()
