#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
集成查询处理器
结合前置查询解析、CURL生成、SQLite转换和SQL补全功能
"""

import argparse
import json
import os
import tempfile
from datetime import datetime
from typing import Dict, List, Any
from query_processor import QueryProcessor, SQLiteConverter
from sql_completer import SQLCompleter, ResultPresenter


class IntegratedQueryProcessor:
    """集成查询处理器"""
    
    def __init__(self, config_path: str = "config/config.yaml"):
        self.query_processor = QueryProcessor(config_path)
        self.sqlite_converter = SQLiteConverter()
        self.result_presenter = ResultPresenter()
        self.current_db_path = None
        self._load_last_db_path()
    
    def _load_last_db_path(self):
        """加载上次的数据库路径"""
        try:
            db_path_file = os.path.join(tempfile.gettempdir(), "last_es_db_path.txt")
            if os.path.exists(db_path_file):
                with open(db_path_file, 'r') as f:
                    self.current_db_path = f.read().strip()
                    if not os.path.exists(self.current_db_path):
                        self.current_db_path = None
        except:
            self.current_db_path = None
    
    def _save_last_db_path(self, db_path: str):
        """保存数据库路径"""
        try:
            db_path_file = os.path.join(tempfile.gettempdir(), "last_es_db_path.txt")
            with open(db_path_file, 'w') as f:
                f.write(db_path)
        except:
            pass
        
    def process_complete_workflow(self, query_string: str, env: str = "dev", 
                               query_type: str = "system_exception",
                               execute_query: bool = True,
                               convert_to_sqlite: bool = True,
                               silent: bool = False,
                               indices_override: str = None,
                               start_time: str = None,
                               end_time: str = None,
                               time_range: str = None) -> Dict[str, Any]:
        """
        完整的处理流程
        
        Args:
            query_string: 用户输入的查询字符串
            env: 环境名称
            query_type: 查询类型
            execute_query: 是否执行查询
            convert_to_sqlite: 是否转换为SQLite
            silent: 是否静默模式
            
        Returns:
            完整处理结果
        """
        result = {
            "original_query": query_string,
            "env": env,
            "query_type": query_type,
            "stages": {},
            "final_db_path": None,
            "status": "success",
            "timestamp": datetime.now().isoformat()
        }
        
        try:
            # 阶段1: 前置查询解析
            if not silent:
                print("🚀 阶段1: 解析查询字符串...")
            parsed_result = self.query_processor.process_query(query_string, env, query_type)
            result["stages"]["parsing"] = parsed_result
            
            if parsed_result["status"] == "error":
                result["status"] = "error"
                result["error_message"] = parsed_result["message"]
                return result
            
            if not silent:
                print("✅ 查询解析完成")
                print(f"📋 解析后的ES查询:\n{json.dumps(parsed_result['parsed_query'], indent=2, ensure_ascii=False)}")
            
            # 阶段2: 执行查询（可选）
            if execute_query:
                if not silent:
                    print("\n🚀 阶段2: 执行ES查询...")
                
                cfg = self.query_processor.config
                query_config = cfg["query_types"][query_type]
                indices = indices_override if indices_override else ",".join(query_config["indices"]) 
                base_query = parsed_result["parsed_query"]
                merged_query = self._apply_time_range(base_query, start_time, end_time, time_range)
                query_result = self.query_processor.curl_generator.execute_request(
                    env,
                    indices,
                    merged_query,
                    query_config.get("size", 100)
                )
                result["stages"]["execution"] = {
                    "status": "success",
                    "result": query_result,
                    "curl_command": parsed_result["curl_command"]
                }
                
                if not silent:
                    print("✅ ES查询执行完成")
                
                # 阶段3: 转换为SQLite
                if convert_to_sqlite and query_result:
                    if not silent:
                        print("\n🚀 阶段3: 转换为SQLite数据库...")
                    
                    db_path = self.sqlite_converter.create_timestamped_db(
                        f"es_{env}_{query_type}"
                    )
                    
                    conversion_result = self.sqlite_converter.json_to_sqlite(
                        query_result, db_path, "query_results"
                    )
                    
                    result["stages"]["conversion"] = {
                        "status": "success",
                        "db_path": db_path,
                        "message": conversion_result
                    }
                    
                    result["final_db_path"] = db_path
                    self.current_db_path = db_path
                    self._save_last_db_path(db_path)
                    
                    if not silent:
                        print(f"✅ 数据已转换为SQLite: {db_path}")
                    
                    # 阶段4: SQL查询补全和展示
                    if not silent:
                        print("\n🚀 阶段4: SQL查询功能就绪...")
                    
                    completer = SQLCompleter(db_path)
                    table_info = completer.load_table_info()
                    
                    result["stages"]["sql_ready"] = {
                        "status": "success",
                        "tables": list(table_info.keys()),
                        "sample_queries": completer.generate_sample_queries()[:3]
                    }
                    
                    if not silent:
                        print("📊 可用的表:")
                        for table_name in table_info.keys():
                            print(f"  - {table_name}")
                    
                    if not silent:
                        print("\n💡 示例SQL查询:")
                        for query in result["stages"]["sql_ready"]["sample_queries"]:
                            print(f"  {query}")
            
            if not silent:
                print("\n" + "="*60)
                print("🎉 处理流程完成!")
                print("="*60)
            
        except Exception as e:
            result["status"] = "error"
            result["error_message"] = str(e)
            print(f"❌ 处理过程中出错: {e}")
        
        return result
    
    def _simulate_query_result(self) -> Dict[str, Any]:
        """模拟ES查询结果（用于演示）"""
        return {
            "hits": {
                "total": {"value": 5, "relation": "eq"},
                "hits": [
                    {
                        "_source": {
                            "@timestamp": "2024-01-15T10:30:00Z",
                            "appName": "test-app",
                            "level": "ERROR",
                            "message": "Database connection timeout",
                            "throwable": "java.sql.SQLException",
                            "host": "server-01"
                        }
                    },
                    {
                        "_source": {
                            "@timestamp": "2024-01-15T10:31:00Z", 
                            "appName": "auth-service",
                            "level": "WARN",
                            "message": "Authentication attempt failed",
                            "throwable": "SecurityException",
                            "host": "server-02"
                        }
                    },
                    {
                        "_source": {
                            "@timestamp": "2024-01-15T10:32:00Z",
                            "appName": "test-app", 
                            "level": "ERROR",
                            "message": "Null pointer exception",
                            "throwable": "NullPointerException",
                            "host": "server-01"
                        }
                    },
                    {
                        "_source": {
                            "@timestamp": "2024-01-15T10:33:00Z",
                            "appName": "api-gateway",
                            "level": "INFO", 
                            "message": "Request processed successfully",
                            "throwable": "-",
                            "host": "server-03"
                        }
                    },
                    {
                        "_source": {
                            "@timestamp": "2024-01-15T10:34:00Z",
                            "appName": "test-app",
                            "level": "DEBUG",
                            "message": "Debug information",
                            "throwable": "-",
                            "host": "server-01"
                        }
                    }
                ]
            },
            "aggregations": {
                "aggs_by_app": {
                    "buckets": [
                        {"key": "test-app", "doc_count": 3},
                        {"key": "auth-service", "doc_count": 1},
                        {"key": "api-gateway", "doc_count": 1}
                    ]
                }
            }
        }
    
    def execute_sql_query(self, sql_query: str, output_format: str = "table") -> Dict[str, Any]:
        """执行SQL查询"""
        if not self.current_db_path:
            return {
                "status": "error",
                "message": "没有可用的SQLite数据库，请先执行查询流程"
            }
        
        presenter = ResultPresenter()
        return presenter.present_sql_results(self.current_db_path, sql_query, output_format)

    def _apply_time_range(self, base_query: Dict[str, Any], start_time: str, end_time: str, time_range: str) -> Dict[str, Any]:
        cfg = self.query_processor.config
        g = None
        l = None
        if time_range and "time_ranges" in cfg and time_range in cfg["time_ranges"]:
            g = cfg["time_ranges"][time_range]
            l = "now"
        else:
            g = start_time
            l = end_time
        if not g and not l:
            return base_query
        r = {"@timestamp": {}}
        if g:
            r["@timestamp"]["gte"] = g
        if l:
            r["@timestamp"]["lte"] = l
        return {"bool": {"must": [base_query], "filter": [{"range": r}]}}
    
    def process_direct_output(self, query_string: str, env: str = "dev", 
                            query_type: str = "system_exception",
                            output_format: str = "table",
                            silent: bool = False,
                            indices_override: str = None,
                            start_time: str = None,
                            end_time: str = None,
                            time_range: str = None) -> Dict[str, Any]:
        """
        直接输出处理流程（不保存到数据库）
        
        Args:
            query_string: 查询字符串
            env: 环境名称
            query_type: 查询类型
            output_format: 输出格式
            silent: 是否静默模式
            
        Returns:
            处理结果
        """
        result = {
            "original_query": query_string,
            "env": env,
            "query_type": query_type,
            "output_format": output_format,
            "status": "success",
            "timestamp": datetime.now().isoformat()
        }
        
        try:
            # 阶段1: 前置查询解析
            if not silent:
                print("🚀 阶段1: 解析查询字符串...")
            parsed_result = self.query_processor.process_query(query_string, env, query_type)
            result["parsing"] = parsed_result
            
            if parsed_result["status"] == "error":
                result["status"] = "error"
                result["error_message"] = parsed_result["message"]
                return result
            
            if not silent:
                print("✅ 查询解析完成")
                print(f"📋 解析后的ES查询:\n{json.dumps(parsed_result['parsed_query'], indent=2, ensure_ascii=False)}")
            
            # 阶段2: 执行查询
            if not silent:
                print("\n🚀 阶段2: 执行ES查询...")
            
            cfg = self.query_processor.config
            query_config = cfg["query_types"][query_type]
            indices = indices_override if indices_override else ",".join(query_config["indices"]) 
            base_query = parsed_result["parsed_query"]
            merged_query = self._apply_time_range(base_query, start_time, end_time, time_range)
            query_result = self.query_processor.curl_generator.execute_request(
                env,
                indices,
                merged_query,
                query_config.get("size", 100)
            )
            result["execution"] = {
                "status": "success",
                "result": query_result,
                "curl_command": parsed_result["curl_command"]
            }
            
            if not silent:
                print("✅ ES查询执行完成")
            
            # 阶段3: 直接输出结果
            if not silent:
                print("\n🚀 阶段3: 格式化输出结果...")
            
            # 提取hits数据
            hits = query_result.get("hits", {}).get("hits", [])
            formatted_data = []
            for hit in hits:
                if "_source" in hit:
                    formatted_data.append(hit["_source"])
            
            # 根据输出格式处理
            presenter = ResultPresenter()
            
            if output_format == "csv":
                if formatted_data and formatted_data[0]:
                    columns = list(formatted_data[0].keys())
                    output_result = presenter._format_csv(formatted_data, columns)
                else:
                    output_result = "没有数据"
            elif output_format == "json":
                output_result = presenter._format_json(formatted_data)
            elif output_format == "db":
                output_result = f"查询: {query_string}\n环境: {env}\n类型: {query_type}\n返回行数: {len(formatted_data)}"
            else:  # table format
                if formatted_data:
                    output_result = presenter.format_results_table(formatted_data)
                else:
                    output_result = "没有数据"
            
            result["output"] = output_result
            result["row_count"] = len(formatted_data)
            
            if not silent:
                print("✅ 输出格式化完成")
                print(f"\n📊 查询结果 ({output_format}格式):")
                print("=" * 60)
                print(output_result)
            
        except Exception as e:
            result["status"] = "error"
            result["error_message"] = str(e)
            if not silent:
                print(f"❌ 处理过程中出错: {e}")
        
        return result
    
    def get_sql_suggestions(self, partial_sql: str) -> List[str]:
        """获取SQL补全建议"""
        if not self.current_db_path:
            return ["请先执行查询流程以启用SQL补全"]
        
        completer = SQLCompleter(self.current_db_path)
        completer.load_table_info()
        return completer.complete_sql_query(partial_sql)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="集成查询处理器")
    parser.add_argument("query", nargs="?", help="查询字符串")
    parser.add_argument("-e", "--env", default="dev", help="环境名称")
    parser.add_argument("-t", "--type", default="system_exception", help="查询类型")
    parser.add_argument("--no-execute", action="store_true", help="不执行查询")
    parser.add_argument("--no-convert", action="store_true", help="不转换为SQLite")
    parser.add_argument("--sql", help="执行SQL查询")
    parser.add_argument("--complete", help="SQL补全建议")
    parser.add_argument("--output", choices=["csv", "json", "table", "db"], default="table", 
                       help="输出格式: csv, json, table(默认), db")
    parser.add_argument("--file", help="将输出保存到指定文件")
    parser.add_argument("--silent", action="store_true", help="静默模式，跳过输出阶段的打印")
    parser.add_argument("--indices", help="覆盖索引，逗号分隔")
    parser.add_argument("--start", help="开始时间，如 2025-12-11T00:00:00Z 或 now-1h")
    parser.add_argument("--end", help="结束时间，如 2025-12-11T23:59:59Z 或 now")
    parser.add_argument("--timerange", help="使用预设时间范围，如 last_1_hour")
    
    args = parser.parse_args()
    
    processor = IntegratedQueryProcessor()
    
    # 如果请求SQL补全
    if args.complete:
        suggestions = processor.get_sql_suggestions(args.complete)
        print("💡 SQL补全建议:")
        for suggestion in suggestions:
            print(f"  - {suggestion}")
        return
    
    # 如果请求执行SQL查询
    if args.sql:
        # 创建带时间戳的数据库（精确到秒）
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        db_path = os.path.join(tempfile.gettempdir(), f"es_query_{timestamp}.db")
        
        # 执行完整查询流程但不显示中间过程
        workflow_result = processor.process_complete_workflow(
            args.query if args.query else "*",
            args.env,
            args.type,
            execute_query=True,
            convert_to_sqlite=True,
            silent=args.silent,
            indices_override=args.indices,
            start_time=args.start,
            end_time=args.end,
            time_range=args.timerange
        )
        
        if workflow_result["status"] == "success":
            # 执行SQL查询
            sql_result = processor.execute_sql_query(args.sql, args.output)
            
            if sql_result["status"] == "success":
                if not args.silent:
                    print(f"✅ SQL查询成功 (返回 {sql_result['total_rows']} 行)")
                    print()
                
                # 保存到文件（如果指定了--file参数）
                if args.file:
                    try:
                        with open(args.file, 'w', encoding='utf-8') as f:
                            f.write(sql_result["output"])
                        if not args.silent:
                            print(f"💾 输出已保存到文件: {args.file}")
                    except Exception as e:
                        print(f"❌ 保存文件失败: {e}")
                
                # 根据输出格式显示结果（除非静默模式）
                if not args.silent:
                    if args.output == "csv":
                        print(sql_result["output"])
                    elif args.output == "json":
                        print(sql_result["output"])
                    elif args.output == "db":
                        print(sql_result["output"])
                    else:  # table format
                        print(sql_result["output"])
            else:
                print(f"❌ SQL查询失败: {sql_result['message']}")
        else:
            print(f"❌ 查询流程失败: {workflow_result.get('error_message', '未知错误')}")
        return
    
    # 如果指定了输出格式但不带SQL查询，直接输出结果
    if args.output != "table" and args.query:
        result = processor.process_direct_output(
            args.query,
            args.env,
            args.type,
            args.output,
            args.silent,
            indices_override=args.indices,
            start_time=args.start,
            end_time=args.end,
            time_range=args.timerange
        )
        
        # 保存到文件（如果指定了--file参数）
        if args.file and result["status"] == "success":
            try:
                with open(args.file, 'w', encoding='utf-8') as f:
                    f.write(result["output"])
                if not args.silent:
                    print(f"💾 输出已保存到文件: {args.file}")
            except Exception as e:
                print(f"❌ 保存文件失败: {e}")
        
        # 输出摘要信息（除非静默模式）
        if not args.silent:
            print(f"\n📋 处理摘要:")
            print(f"   状态: {'✅ 成功' if result['status'] == 'success' else '❌ 失败'}")
            print(f"   环境: {result['env']}")
            print(f"   查询类型: {result['query_type']}")
            print(f"   输出格式: {result['output_format']}")
            print(f"   返回行数: {result.get('row_count', 0)}")
            
            if result['status'] == 'error':
                print(f"   错误信息: {result['error_message']}")
        return
    
    # 执行完整处理流程
    result = processor.process_complete_workflow(
        args.query,
        args.env,
        args.type,
        execute_query=not args.no_execute,
        convert_to_sqlite=not args.no_convert,
        silent=args.silent,
        indices_override=args.indices,
        start_time=args.start,
        end_time=args.end,
        time_range=args.timerange
    )
    
    # 输出摘要信息（除非静默模式）
    if not args.silent:
        print(f"\n📋 处理摘要:")
        print(f"   状态: {'✅ 成功' if result['status'] == 'success' else '❌ 失败'}")
        print(f"   环境: {result['env']}")
        print(f"   查询类型: {result['query_type']}")
        
        if result['final_db_path']:
            print(f"   SQLite数据库: {result['final_db_path']}")
        
        if result['status'] == 'error':
            print(f"   错误信息: {result['error_message']}")


if __name__ == "__main__":
    main()
