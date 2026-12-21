#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
手工发送测试邮件。只查看帮助请用 --help，直接执行会真实发信。
"""

import sys
import os

from dotenv import load_dotenv
load_dotenv()

from src.notification.email_sender import EmailSender
from config.config import EMAIL_CONFIG

__test__ = False  # 手工脚本，测试发现不能触发真实邮件

def test_email():
    """手工发送测试邮件。只查看帮助请用 --help，直接执行会真实发信。"""
    print("正在手工发送测试邮件。只查看帮助请用 --help，直接执行会真实发信。...")
    
    # 创建邮件发送器实例
    email_sender = EmailSender(EMAIL_CONFIG)
    
    # 发送测试邮件
    result = email_sender.send_test_email()
    
    if result:
        print("✅ 邮件发送成功！")
        print("邮件功能配置正确，您可以接收每日的股票分析报告。")
    else:
        print("❌ 邮件发送失败！")
        print("请检查以下配置：")
        print("1. .env 文件中的 EMAIL_ADDRESS 是否正确")
        print("2. .env 文件中的 EMAIL_PASSWORD 是否为SMTP授权码（不是登录密码）")
        print("3. .env 文件中的 TO_EMAIL 是否正确")
        print("4. QQ邮箱是否开启了IMAP/SMTP服务")
    
    return result

if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    sys.exit(0 if test_email() else 1)