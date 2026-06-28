#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
系统异常查询工具
从config.yaml读取配置，执行system_exception查询并统计appName类型及出现次数
"""

import yaml
import requests
import json
import argparse
import sys
from datetime import datetime
from typing import Dict, Any, List, Optional
from query_processor import QueryParser


class ESSystemExceptionQuery:
    def __init__(self, config_path: str = "config/config.yaml"):
        """初始化查询器"""
        self.config_path = config_path
        self.config = self.load_config()
        self.session = None
        self.parser = QueryParser()
        
    def load_config(self) -> Dict[str, Any]:
        """加载配置文件"""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            print(f"错误: 找不到配置文件 {self.config_path}")
            sys.exit(1)
        except Exception as e:
            print(f"错误: 无法加载配置文件 {e}")
            sys.exit(1)
            
    def create_session(self, env: str = "dev") -> requests.Session:
        """创建HTTP会话"""
        session = requests.Session()
        
        # 获取环境配置
        if env not in self.config.get("environments", {}):
            raise ValueError(f"环境 '{env}' 未在配置文件中定义")
            
        env_config = self.config["environments"][env]
        
        # 设置认证信息
        session.auth = (env_config["username"], env_config["password"])
        
        # 设置超时时间
        self.timeout = env_config.get("timeout", 30)
        
        # 设置SSL验证
        if "ssl_verify" in env_config:
            session.verify = env_config["ssl_verify"]
            
        # 设置代理（如果有）
        if "proxy" in env_config:
            session.proxies = {
                "http": env_config["proxy"],
                "https": env_config["proxy"]
            }
            
        return session
        
    def get_time_range(self, time_range_key: str) -> tuple:
        """获取时间范围"""
        time_ranges = self.config.get("time_ranges", {})
        if time_range_key in time_ranges:
            end_time = "now"
            start_time = time_ranges[time_range_key]
            return start_time, end_time
        else:
            # 默认使用最近15分钟
            return "now-15m", "now"
            
    def build_query(self, exception_type: str = "Exception", 
                   exclude_exception: str = "BusinessException",
                   time_range: str = "last_15_minutes",
                   start_time: Optional[str] = None,
                   end_time: Optional[str] = None,
                   query_string: Optional[str] = None) -> Dict[str, Any]:
        """构建查询语句"""
        # 解析时间范围（优先使用显式 start/end）
        if not start_time and not end_time:
            start_time, end_time = self.get_time_range(time_range)
        
        # 如果提供了原始查询字符串，使用解析器生成查询
        if query_string:
            base_query = self.parser.parse_query(query_string)
            merged_query = self._apply_time_range(base_query, start_time, end_time)
            size_default = self.config.get("query_types", {}).get("system_exception", {}).get("size", 100)
            return {
                "query": merged_query,
                "size": size_default
            }
        
        # 否则使用系统异常模板
        query_templates = self.config.get("query_types", {})
        if "system_exception" not in query_templates:
            raise ValueError("配置文件中未找到system_exception查询类型")
        query_template = query_templates["system_exception"]
        
        params = {
            "start_time": start_time,
            "end_time": end_time,
            "exception_type": exception_type,
            "exclude_exception": exclude_exception
        }
        
        def replace_params(obj, params):
            if isinstance(obj, dict):
                return {k: replace_params(v, params) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [replace_params(item, params) for item in obj]
            elif isinstance(obj, str):
                try:
                    return obj.format(**params)
                except KeyError:
                    return obj
            else:
                return obj
        
        final_query = {
            "query": replace_params(query_template["query"], params),
            "sort": query_template.get("sort", []),
            "size": query_template.get("size", 100),
            "aggs": query_template.get("aggs", {})
        }
        return final_query

    def _apply_time_range(self, base_query: Dict[str, Any], start_time: Optional[str], end_time: Optional[str]) -> Dict[str, Any]:
        if not start_time and not end_time:
            return base_query
        range_filter = {"range": {"@timestamp": {}}}
        if start_time:
            range_filter["range"]["@timestamp"]["gte"] = start_time
        if end_time:
            range_filter["range"]["@timestamp"]["lte"] = end_time
        return {"bool": {"must": [base_query], "filter": [range_filter]}}
        
    def execute_query(self, env: str, indices: str, query: Dict[str, Any]) -> Dict[str, Any]:
        """执行查询"""
        if not self.session:
            self.session = self.create_session(env)
            
        # 获取环境配置
        env_config = self.config["environments"][env]
        host = env_config["host"]
        
        # 构建查询URL
        url = f"{host}/{indices}/_search"
        
        try:
            # 执行查询
            response = self.session.post(
                url,
                headers={"Content-Type": "application/json"},
                data=json.dumps(query, ensure_ascii=False).encode('utf-8'),
                timeout=self.timeout
            )
            
            # 检查响应状态
            response.raise_for_status()
            
            # 返回JSON结果
            return response.json()
            
        except requests.exceptions.RequestException as e:
            print(f"查询执行失败: {e}")
            sys.exit(1)
            
    def check_alert(self, result: Dict[str, Any], force_enabled: bool = False, threshold_override: Optional[int] = None) -> bool:
        """检查是否触发告警"""
        # 获取告警配置
        query_templates = self.config.get("query_types", {})
        if "system_exception" not in query_templates:
            return False
            
        alert_config = query_templates["system_exception"].get("alert", {})
        enabled = alert_config.get("enabled", False) or force_enabled
        if not enabled:
            return False
            
        threshold = threshold_override if threshold_override is not None else alert_config.get("threshold", 0)
        hit_count = result.get("hits", {}).get("total", {}).get("value", 0)
        
        return hit_count > threshold
        
    def send_dingding_alert(self, message: str) -> None:
        """发送钉钉告警"""
        try:
            # 获取钉钉配置
            alert_modes = self.config.get("alert_modes", {})
            dingding_config = alert_modes.get("dingding_base", {})
            
            if not dingding_config.get("enabled", False):
                print("钉钉告警未启用")
                return
                
            access_token = dingding_config.get("access_token")
            webhook_url = dingding_config.get("webhook_url")
            msgtype = dingding_config.get("msgtype", "text")
            at_all = dingding_config.get("at_all", False)
            at_mobiles = dingding_config.get("at_mobiles", [])
            
            if not access_token or not webhook_url:
                print("钉钉配置不完整，无法发送告警")
                return
                
            # 构建完整的webhook URL
            full_url = f"{webhook_url}?access_token={access_token}"
            
            # 构建消息体
            json_data = {
                "msgtype": msgtype,
                msgtype: {
                    "content": message
                }
            }
            
            # 添加@信息
            if at_all:
                json_data["at"] = {"isAtAll": True}
            elif at_mobiles:
                json_data["at"] = {"atMobiles": at_mobiles}
            
            # 发送请求
            headers = {'Content-Type': 'application/json;charset=utf-8'}
            response = requests.post(full_url, json=json_data, headers=headers)
            
            if response.status_code == 200:
                print("钉钉告警发送成功")
            else:
                print(f"钉钉告警发送失败: {response.status_code} - {response.text}")
                
        except Exception as e:
            print(f"发送钉钉告警时发生错误: {e}")
        
    def count_app_names(self, result: Dict[str, Any]) -> Dict[str, int]:
        """统计appName的种类和数量"""
        app_name_counts = {}
        
        # 获取命中记录
        hits = result.get("hits", {}).get("hits", [])
        
        for hit in hits:
            source = hit.get("_source", {})
            app_name = source.get("appName", "Unknown")
            
            # 统计appName出现次数
            if app_name in app_name_counts:
                app_name_counts[app_name] += 1
            else:
                app_name_counts[app_name] = 1
                
        return app_name_counts
        
    def format_output(self, result: Dict[str, Any]) -> str:
        """格式化输出结果"""
        output = []
        
        # 基本信息
        hit_count = result.get("hits", {}).get("total", {}).get("value", 0)
        output.append(f"查询结果: 共找到 {hit_count} 条记录")
        
        # 显示命中记录（最多显示前10条）
        hits = result.get("hits", {}).get("hits", [])
        if hits:
            output.append("\n详细记录:")
            output.append("-" * 80)
            for i, hit in enumerate(hits[:10]):
                source = hit.get("_source", {})
                timestamp = source.get("@timestamp", "N/A")
                throwable = source.get("throwable", "N/A")
                app_name = source.get("appName", "N/A")
                message = source.get("message", "")[:100] + "..." if len(source.get("message", "")) > 100 else source.get("message", "N/A")
                
                output.append(f"[{i+1}] 时间: {timestamp}")
                output.append(f"    异常类型: {throwable}")
                output.append(f"    应用名称: {app_name}")
                output.append(f"    消息: {message}")
                output.append("")
                
            if len(hits) > 10:
                output.append(f"... 还有 {len(hits) - 10} 条记录未显示")
                
        # 显示聚合统计（按appName分组）
        aggregations = result.get("aggregations", {})
        if aggregations:
            output.append("\n应用异常统计:")
            output.append("-" * 40)
            
            # 获取按应用分组的聚合结果
            aggs_by_app = aggregations.get("aggs_by_app", {})
            buckets = aggs_by_app.get("buckets", [])
            
            if buckets:
                for bucket in buckets:
                    app_name = bucket.get("key", "未知")
                    count = bucket.get("doc_count", 0)
                    output.append(f"{app_name}: {count} 次")
            else:
                output.append("无聚合统计数据")
                
        return "\n".join(output)
        
    def run(self, env: str = "dev", exception_type: str = "Exception",
            exclude_exception: str = "BusinessException", 
            time_range: str = "last_15_minutes", selector_name: str = None,
            start_time: Optional[str] = None, end_time: Optional[str] = None,
            query_string: Optional[str] = None, indices_override: Optional[str] = None,
            output_format: str = "table", file_path: Optional[str] = None,
            silent: bool = False, alert_enabled: bool = False, alert_threshold: Optional[int] = None):
        """运行查询"""
        try:
            self._cli_alert_enabled = alert_enabled
            self._cli_alert_threshold = alert_threshold
            if not silent:
                print("🚀 阶段1: 构建查询...")
            query = self.build_query(exception_type, exclude_exception, time_range, start_time, end_time, query_string)
            
            # 获取索引名称
            query_templates = self.config.get("query_types", {})
            indices = indices_override if indices_override else ",".join(query_templates["system_exception"]["indices"])
            
            if not silent:
                print(f"正在查询 {env} 环境...")
                print("\n🚀 阶段2: 执行ES查询...")
            result = self.execute_query(env, indices, query)
            
            alert_triggered = self.check_alert(
                result,
                force_enabled=getattr(self, "_cli_alert_enabled", False),
                threshold_override=getattr(self, "_cli_alert_threshold", None)
            )
            if alert_triggered:
                if not silent:
                    print("⚠️  告警: 异常数量超过阈值告警!")
                # 统计并显示appName信息
                app_name_counts = self.count_app_names(result)
                
                # 构建告警消息
                alert_message = "应用异常数量超过阈值告警!\n"
                alert_message += "\n应用名称统计:\n"
                alert_message += "-" * 30 + "\n"
                for app_name, count in app_name_counts.items():
                    alert_message += f"{app_name}: {count}\n"
                alert_message += "-" * 30
                
                # 获取告警模式配置
                selectors = self.config.get("selectors", {})
                alert_mode = "console"  # 默认值
                
                # 如果指定了选择器名称，使用该选择器
                if selector_name and selector_name in selectors:
                    selector_config = selectors[selector_name]
                    alert_mode = selector_config.get("alert_mode", "console")
                else:
                    # 否则查找与当前查询类型匹配的选择器
                    for sel_name, sel_config in selectors.items():
                        if sel_config.get("query_type") == "system_exception":
                            alert_mode = sel_config.get("alert_mode", "console")
                            break
                
                # 根据配置的告警模式处理告警
                if alert_mode == "dingding_base":
                    # 只发送钉钉告警
                    self.send_dingding_alert(alert_message)
                elif alert_mode == "both":
                    if not silent:
                        print(alert_message)
                    self.send_dingding_alert(alert_message)
                else:
                    if not silent:
                        print(alert_message)

            if not silent:
                print("\n🚀 阶段3: 格式化输出...")
            if output_format == "table":
                out = self.format_output(result)
            else:
                hits = result.get("hits", {}).get("hits", [])
                records = []
                for hit in hits:
                    s = hit.get("_source", {})
                    records.append({
                        "timestamp": s.get("@timestamp"),
                        "level": s.get("level"),
                        "thread": s.get("thread"),
                        "throwable": s.get("throwable"),
                        "appName": s.get("appName"),
                        "message": s.get("message"),
                    })
                if output_format == "json":
                    out = json.dumps(records, ensure_ascii=False, indent=2)
                else:
                    import csv
                    import io
                    buf = io.StringIO()
                    writer = csv.DictWriter(buf, fieldnames=["timestamp","level","thread","throwable","appName","message"])
                    writer.writeheader()
                    for r in records:
                        writer.writerow(r)
                    out = buf.getvalue()
            if file_path:
                try:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(out)
                    if not silent:
                        print(f"💾 输出已保存到文件: {file_path}")
                except Exception as e:
                    if not silent:
                        print(f"❌ 保存文件失败: {e}")
            if not silent:
                print(out)
            
        except Exception as e:
            import traceback
            print(f"查询过程中发生错误: {e}")
            print("详细错误信息:")
            traceback.print_exc()
            sys.exit(1)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="系统异常查询工具", allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="查询字符串（位置参数，支持 AND/OR/NOT 与 field:\"phrase\"）")
    parser.add_argument("-e", "--environment", default="dev", 
                        help="环境名称 (dev/test/prod)")
    parser.add_argument("--time-range", default="last_15_minutes",
                        help="时间范围")
    parser.add_argument("--start", help="开始时间，如 now-5m 或 2025-12-11T00:00:00Z")
    parser.add_argument("--end", help="结束时间，如 now 或 2025-12-11T23:59:59Z")
    parser.add_argument("--indices", help="覆盖索引，逗号分隔")
    parser.add_argument("--selector", 
                        help="指定选择器名称，使用特定选择器的配置")
    parser.add_argument("--output", choices=["table", "json", "csv"], default="table", help="输出格式")
    parser.add_argument("--file", help="将输出保存到指定文件")
    parser.add_argument("--silent", action="store_true", help="静默模式")
    parser.add_argument("--alert", action="store_true", help="启用告警（默认关闭）")
    parser.add_argument("--alert-threshold", type=int, help="告警阈值（命中数大于该值触发）")
    
    args = parser.parse_args()
    
    # 创建查询器并执行查询
    query_tool = ESSystemExceptionQuery()
    query_tool.run(
        env=args.environment,
        time_range=args.time_range,
        selector_name=args.selector,
        start_time=args.start,
        end_time=args.end,
        query_string=args.query,
        indices_override=args.indices,
        output_format=args.output,
        file_path=args.file,
        silent=args.silent,
        alert_enabled=args.alert,
        alert_threshold=args.alert_threshold
    )


if __name__ == "__main__":
    main()
