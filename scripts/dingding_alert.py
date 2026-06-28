#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
钉钉告警脚本
用于发送钉钉webhook告警消息
"""

import requests
import json
import sys
import os
import argparse
from typing import Dict, Any


def send_dingding_alert(webhook_url: str, access_token: str, message: str, 
                       msgtype: str = "text", at_all: bool = False, 
                       at_mobiles: list = None) -> Dict[str, Any]:
    """
    发送钉钉告警消息
    
    Args:
        webhook_url: 钉钉webhook基础URL
        access_token: 钉钉access_token
        message: 告警消息内容
        msgtype: 消息类型，默认为"text"
        at_all: 是否@所有人
        at_mobiles: 需要@的手机号列表
        
    Returns:
        钉钉API响应结果
    """
    if at_mobiles is None:
        at_mobiles = []
    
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
    
    try:
        response = requests.post(full_url, json=json_data, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"钉钉告警发送失败: {e}")
        if hasattr(e, 'response') and e.response is not None:
            print(f"响应内容: {e.response.text}")
        return {"errcode": -1, "errmsg": str(e)}


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='钉钉告警脚本')
    parser.add_argument('message', help='告警消息内容')
    parser.add_argument('--webhook-url', default='https://oapi.dingtalk.com/robot/send', 
                       help='钉钉webhook基础URL，默认为 https://oapi.dingtalk.com/robot/send')
    parser.add_argument('--access-token', required=True, 
                       help='钉钉access_token')
    parser.add_argument('--msgtype', default='text', choices=['text', 'markdown'], 
                       help='消息类型，默认为text')
    parser.add_argument('--at-all', action='store_true', 
                       help='是否@所有人')
    parser.add_argument('--at-mobiles', nargs='+', 
                       help='需要@的手机号列表，多个用空格分隔')
    
    args = parser.parse_args()
    
    # 发送钉钉告警
    result = send_dingding_alert(
        webhook_url=args.webhook_url,
        access_token=args.access_token,
        message=args.message,
        msgtype=args.msgtype,
        at_all=args.at_all,
        at_mobiles=args.at_mobiles
    )
    
    # 输出结果
    if result.get("errcode") == 0:
        print("钉钉告警发送成功")
        print(f"消息ID: {result.get('messageId', '未知')}")
    else:
        print(f"钉钉告警发送失败: {result.get('errmsg', '未知错误')}")
        sys.exit(1)


if __name__ == '__main__':
    main()