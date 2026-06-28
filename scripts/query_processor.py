#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
查询处理器 - 前置查询解析和后处理系统
支持AND/OR/NOT逻辑解析，CURL请求生成，JSON到SQLite转换
"""

import re
import json
import sqlite3
import tempfile
import os
import subprocess
import requests
from datetime import datetime
from typing import Dict, List, Any, Tuple
import shlex


class QueryParser:
    """前置查询解析器 - 支持AND/OR/NOT逻辑"""
    
    def __init__(self):
        self.operators = ['AND', 'OR', 'NOT']
        
    def parse_query(self, query_string: str) -> Dict[str, Any]:
        """
        解析查询字符串，支持AND/OR/NOT逻辑
        
        Args:
            query_string: 查询字符串，如 "appName:test AND level:ERROR NOT message:timeout"
            
        Returns:
            Elasticsearch查询DSL
        """
        # 预处理查询字符串
        query_string = query_string.strip()
        
        # 如果查询字符串为空，返回空查询
        if not query_string:
            return {"match_all": {}}
        
        # 解析逻辑操作符
        return self._parse_logical_operators(query_string)
    
    def _parse_logical_operators(self, query_string: str) -> Dict[str, Any]:
        """解析逻辑操作符"""
        # 按操作符优先级解析：NOT > AND > OR
        
        # 首先解析NOT操作
        if ' NOT ' in query_string:
            parts = query_string.split(' NOT ', 1)
            left = self._parse_logical_operators(parts[0].strip())
            right = self._parse_logical_operators(parts[1].strip())
            return {
                "bool": {
                    "must": [left],
                    "must_not": [right]
                }
            }
        
        # 然后解析AND操作
        if ' AND ' in query_string:
            and_parts = []
            current_part = ""
            in_quotes = False
            
            # 处理带引号的字符串
            for char in query_string:
                if char == '"':
                    in_quotes = not in_quotes
                
                if char == ' ' and not in_quotes and current_part.endswith(' AND '):
                    and_parts.append(current_part[:-5].strip())
                    current_part = ""
                else:
                    current_part += char
            
            if current_part:
                and_parts.append(current_part.strip())
            
            if len(and_parts) > 1:
                must_clauses = [self._parse_logical_operators(part) for part in and_parts]
                return {"bool": {"must": must_clauses}}
        
        # 最后解析OR操作
        if ' OR ' in query_string:
            or_parts = []
            current_part = ""
            in_quotes = False
            
            for char in query_string:
                if char == '"':
                    in_quotes = not in_quotes
                
                if char == ' ' and not in_quotes and current_part.endswith(' OR '):
                    or_parts.append(current_part[:-4].strip())
                    current_part = ""
                else:
                    current_part += char
            
            if current_part:
                or_parts.append(current_part.strip())
            
            if len(or_parts) > 1:
                should_clauses = [self._parse_logical_operators(part) for part in or_parts]
                return {"bool": {"should": should_clauses, "minimum_should_match": 1}}
        
        # 如果没有操作符，解析单个字段查询
        return self._parse_single_field(query_string)
    
    def _parse_single_field(self, query_string: str) -> Dict[str, Any]:
        """解析单个字段查询"""
        # 处理带引号的精确匹配（全文）
        if query_string.startswith('"') and query_string.endswith('"'):
            return {"match_phrase": {"_all": query_string[1:-1]}}
        
        # 处理字段:值格式
        if ':' in query_string:
            field, value = query_string.split(':', 1)
            field = field.strip()
            value = value.strip()
            
            # 值为带引号的短语（支持字段:"短语"）
            if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
                return {"match_phrase": {field: value[1:-1]}}

            # 处理范围查询 [min TO max]
            if value.startswith('[') and value.endswith(']') and ' TO ' in value:
                range_parts = value[1:-1].split(' TO ')
                if len(range_parts) == 2:
                    gte, lte = range_parts[0].strip(), range_parts[1].strip()
                    return {"range": {field: {"gte": gte, "lte": lte}}}
            
            # 处理通配符查询
            if '*' in value or '?' in value:
                return {"wildcard": {field: value}}
            
            # 处理存在性检查
            if value == "*":
                return {"exists": {"field": field}}
            
            # 默认匹配查询
            return {"match": {field: value}}
        
        # 默认全文搜索
        return {"match": {"_all": query_string}}


class CurlGenerator:
    """CURL请求生成器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
    
    def generate_curl_command(self, env: str, indices: str, query: Dict[str, Any], 
                             size: int = 100) -> str:
        """生成CURL命令"""
        env_config = self.config["environments"][env]
        host = env_config["host"]
        username = env_config["username"]
        password = env_config["password"]
        
        # 构建查询URL
        url = f"{host}/{indices}/_search?size={size}"
        
        # 构建查询体（符合ES _search 的格式）
        query_body = json.dumps({"query": query}, indent=2, ensure_ascii=False)
        
        # 生成CURL命令
        curl_cmd = (
            f"curl -X POST '{url}' \\"
            f"  -H 'Content-Type: application/json' \\"
            f"  -u '{username}:{password}' \\"
            f"  -d '{query_body}'"
        )
        
        return curl_cmd
    
    def execute_curl(self, curl_command: str) -> Dict[str, Any]:
        """执行CURL命令并返回结果"""
        try:
            # 使用subprocess执行CURL命令
            result = subprocess.run(
                curl_command, 
                shell=True, 
                capture_output=True, 
                text=True, 
                timeout=30
            )
            
            if result.returncode == 0:
                return json.loads(result.stdout)
            else:
                raise Exception(f"CURL执行失败: {result.stderr}")
        except Exception as e:
            raise Exception(f"执行CURL命令时出错: {e}")

    def execute_request(self, env: str, indices: str, query: Dict[str, Any], size: int = 100) -> Dict[str, Any]:
        """使用requests直接执行ES查询并返回JSON结果"""
        env_config = self.config["environments"][env]
        host = env_config["host"]
        username = env_config["username"]
        password = env_config["password"]
        timeout = env_config.get("timeout", 30)
        verify = env_config.get("ssl_verify", True)

        url = f"{host}/{indices}/_search?size={size}"
        headers = {"Content-Type": "application/json"}

        try:
            resp = requests.post(
                url,
                headers=headers,
                auth=(username, password),
                json={"query": query},
                timeout=timeout,
                verify=verify
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            raise Exception(f"HTTP请求失败: {e}")


class SQLiteConverter:
    """JSON到SQLite转换器"""
    
    def __init__(self):
        self.temp_dir = tempfile.gettempdir()
    
    def create_timestamped_db(self, prefix: str = "es_query") -> str:
        """创建带时间戳的SQLite数据库文件"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        db_filename = f"{prefix}_{timestamp}.db"
        db_path = os.path.join(self.temp_dir, db_filename)
        
        return db_path
    
    def json_to_sqlite(self, data: Dict[str, Any], db_path: str, table_name: str = "query_results") -> str:
        """将JSON数据转换为SQLite数据库"""
        try:
            # 连接到SQLite数据库
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # 提取命中记录
            hits = data.get("hits", {}).get("hits", [])
            
            if not hits:
                return "无数据可转换"
            
            # 从第一个记录推断表结构
            first_hit = hits[0]["_source"]
            columns = self._infer_columns(first_hit)
            
            # 创建表
            create_table_sql = self._generate_create_table_sql(table_name, columns)
            cursor.execute(create_table_sql)
            
            # 插入数据
            insert_sql = self._generate_insert_sql(table_name, columns)
            
            for hit in hits:
                source = hit["_source"]
                values = [source.get(col, None) for col in columns]
                cursor.execute(insert_sql, values)
            
            # 提交事务
            conn.commit()
            conn.close()
            
            return f"数据已成功导入SQLite数据库: {db_path}"
            
        except Exception as e:
            return f"转换到SQLite时出错: {e}"
    
    def _infer_columns(self, data: Dict[str, Any]) -> List[str]:
        """推断列名"""
        columns = []
        
        def extract_columns(obj, prefix=""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    new_prefix = f"{prefix}_{key}" if prefix else key
                    extract_columns(value, new_prefix)
            elif isinstance(obj, list) and obj:
                extract_columns(obj[0], prefix)
            else:
                if prefix not in columns:
                    columns.append(prefix)
        
        extract_columns(data)
        return columns
    
    def _generate_create_table_sql(self, table_name: str, columns: List[str]) -> str:
        """生成创建表SQL"""
        column_defs = []
        
        for col in columns:
            # 简单的类型推断
            column_defs.append(f"'{col}' TEXT")
        
        return f"CREATE TABLE IF NOT EXISTS {table_name} (id INTEGER PRIMARY KEY, {', '.join(column_defs)})"
    
    def _generate_insert_sql(self, table_name: str, columns: List[str]) -> str:
        """生成插入SQL"""
        placeholders = ', '.join(['?'] * len(columns))
        column_names = ', '.join([f"'{col}'" for col in columns])
        return f"INSERT INTO {table_name} ({column_names}) VALUES ({placeholders})"


class QueryProcessor:
    """完整的查询处理器"""
    
    def __init__(self, config_path: str = "config/config.yaml"):
        self.config = self._load_config(config_path)
        self.parser = QueryParser()
        self.curl_generator = CurlGenerator(self.config)
        self.sqlite_converter = SQLiteConverter()
    
    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """加载配置文件"""
        import yaml
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except Exception as e:
            raise Exception(f"无法加载配置文件: {e}")
    
    def process_query(self, query_string: str, env: str = "dev", 
                     query_type: str = "system_exception") -> Dict[str, Any]:
        """
        处理完整查询流程
        
        Args:
            query_string: 用户输入的查询字符串
            env: 环境名称
            query_type: 查询类型
            
        Returns:
            处理结果
        """
        result = {
            "original_query": query_string,
            "parsed_query": None,
            "curl_command": None,
            "query_result": None,
            "sqlite_db_path": None,
            "status": "success",
            "message": ""
        }
        
        try:
            # 1. 解析查询字符串
            parsed_query = self.parser.parse_query(query_string)
            result["parsed_query"] = parsed_query
            
            # 2. 获取查询配置
            query_config = self.config["query_types"][query_type]
            indices = ",".join(query_config["indices"])
            
            # 3. 生成CURL命令
            curl_command = self.curl_generator.generate_curl_command(
                env, indices, parsed_query, query_config.get("size", 100)
            )
            result["curl_command"] = curl_command
            
            # 4. 执行查询（可选）
            # query_result = self.curl_generator.execute_curl(curl_command)
            # result["query_result"] = query_result
            
            # 5. 创建SQLite数据库（如果需要）
            # if query_result:
            #     db_path = self.sqlite_converter.create_timestamped_db()
            #     conversion_result = self.sqlite_converter.json_to_sqlite(query_result, db_path)
            #     result["sqlite_db_path"] = db_path
            #     result["conversion_message"] = conversion_result
            
            result["message"] = "查询处理完成"
            
        except Exception as e:
            result["status"] = "error"
            result["message"] = str(e)
        
        return result


def main():
    """主函数 - 测试用"""
    import argparse
    
    parser = argparse.ArgumentParser(description="查询处理器")
    parser.add_argument("query", help="查询字符串")
    parser.add_argument("-e", "--env", default="dev", help="环境名称")
    parser.add_argument("-t", "--type", default="system_exception", help="查询类型")
    
    args = parser.parse_args()
    
    processor = QueryProcessor()
    result = processor.process_query(args.query, args.env, args.type)
    
    print("=" * 60)
    print("查询处理结果:")
    print("=" * 60)
    print(f"原始查询: {result['original_query']}")
    print(f"解析后的查询: {json.dumps(result['parsed_query'], indent=2, ensure_ascii=False)}")
    print(f"CURL命令: {result['curl_command']}")
    print(f"状态: {result['status']}")
    print(f"消息: {result['message']}")


if __name__ == "__main__":
    main()
