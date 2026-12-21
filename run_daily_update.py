"""保留本机 LaunchAgent 使用的入口。实现见 script.daily.run_daily_update。"""
from script.daily.run_daily_update import main


if __name__ == "__main__":
    raise SystemExit(main())
